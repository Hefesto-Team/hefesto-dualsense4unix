from __future__ import annotations

import itertools
import pathlib
import re
import sys
from typing import Any
import pytest
from hefesto_dualsense4unix.interface.pacotes import Contexto
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as conexoes
from hefesto_dualsense4unix.utils.maquina import MaquinaConfig
import json
from pathlib import Path
from hefesto_dualsense4unix.integrations import entrada_a_entrada as ee
from hefesto_dualsense4unix.integrations import mapa_das_portas as junta
from hefesto_dualsense4unix.integrations.lugar_declarado import declarar_a_maquina
from hefesto_dualsense4unix.integrations.mesa_de_radio import Adaptador
from hefesto_dualsense4unix.utils import maquina as utils_maquina
from hefesto_dualsense4unix.utils.maquina import caminho_da_maquina
from hefesto_dualsense4unix.utils.maquina import carregar_maquina
from hefesto_dualsense4unix.utils.maquina import lugar_de
from tests.unit.test_cabo_e_portas import BOOT_1
from tests.unit.test_cabo_e_portas import DONGLE_BT
from tests.unit.test_cabo_e_portas import DUALSENSE
from tests.unit.test_cabo_e_portas import HUB
from tests.unit.test_cabo_e_portas import PCI_A
from tests.unit.test_cabo_e_portas import PCI_B
from tests.unit.test_cabo_e_portas import Gabinete
import dataclasses
from hefesto_dualsense4unix.interface import onde
import time
from collections.abc import Iterator
from hefesto_dualsense4unix.integrations import bluez_dbus as bd
from hefesto_dualsense4unix.integrations import central_do_radio as cr
from hefesto_dualsense4unix.integrations import diario_do_radio
from tests.unit import radio_de_mentira as rm
from tests.unit.radio_de_mentira import AZUL
from tests.unit.radio_de_mentira import QUARTO
from tests.unit.radio_de_mentira import ROXO
from tests.unit.radio_de_mentira import SALA
from tests.unit.radio_de_mentira import VARANDA
from tests.unit.radio_de_mentira import VERDE
from tests.unit.radio_de_mentira import VERMELHO
import itertools
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08_aprovado
from tests.unit.apoio_a_conexoes_cabe_na_tela import _no_webkit
from tests.conftest import exigir_gi_real
import shutil
import subprocess
from hefesto_dualsense4unix.integrations import arranjo_da_mesa as motor
from hefesto_dualsense4unix.interface import pagina_do_mapa
from tests.unit import mesa_do_mockup as mock
import math
from hefesto_dualsense4unix.cli.cmd_doctor import _linhas_do_firmware
from hefesto_dualsense4unix.core import curva_do_analogico as curva
from hefesto_dualsense4unix.core.backend_pydualsense import LIMITE_DA_VIBRACAO_V2
from hefesto_dualsense4unix.core.backend_pydualsense import conselho_do_firmware
import os
import threading
from collections.abc import Callable
from collections.abc import Sequence
from tests.unit.apoio_o_conectar_pareia_no_adaptador_escolhido import Ensaio
from tests.unit.apoio_o_conectar_pareia_no_adaptador_escolhido import id_da_tela
from tests.unit.apoio_o_conectar_pareia_no_adaptador_escolhido import preparar_a_tela
from tests.unit.apoio_o_conectar_pareia_no_adaptador_escolhido import preparar_o_diario
from tests.unit.apoio_o_radio_parado_nao_acorda_com_uma_pergunta import Banca
from tests.unit.apoio_o_radio_parado_nao_acorda_com_uma_pergunta import _ha_o_barramento
from hefesto_dualsense4unix.integrations.censo_do_barramento import Censo
from hefesto_dualsense4unix.utils.maquina import entrada_do_lugar
from tests.unit.test_cabo_e_portas import MOUSE
from tests.unit.test_cabo_e_portas import TECLADO as TECLADO_DO_FIO


"""A-08-MOSTRA-O-DESENHO-DO-CONTROLE-E-O-HUB-PERGUNTA-A-ENTRADA-01, item 1: o desenho no quadrado.

A decisão de 08/10/2026: os SVGs dos modelos que já estão no repositório vão para o quadrado de cada
controle.
A linha do controle de fora ganha o desenho do modelo (desenho nosso: a arte que a casa já trazia
não tem origem nem licença registradas) e o nome do modelo vai para a dica do quadrado, não para o
corpo da linha.

O que se mede, com cabo e com rádio e com quatro externos na mesma lista:

* cada forma que tem desenho (Pro Controller, Xbox, 8BitDo) leva UM quadrado `<svg><use>` apontando
  para um símbolo que EXISTE no sprite da página, e o nome do modelo mora só no `title` do quadrado;
* o que não tem desenho próprio (o Joy-Con, a HORI) leva o contorno genérico: o Joy-Con é Nintendo,
  mas não tem a forma do Pro Controller, e a tela não afirma um modelo que ninguém desenhou;
* os quatro desenhos são nossos: só traçado, sem nada de fora, e são eles que a página leva.

Item 2, o «Acrescentar hub» com dono (a face B-hub): o botão abre a pergunta curta (em qual entrada,
nome opcional, Acrescentar/Cancelar) e o ato real é da `LogicaDoMapa`, que grava pelo mesmo caminho
dos outros gestos do mapa (`machine_declare`, o gabinete inteiro).

Item 3, a maiúscula e o texto que vira dica (o laço da régua da primeira letra, com as telas abertas
por âncora, é o `test_todo_texto_que_abre_uma_linha_comeca_com_maiuscula.py`); item 4, o mouse sem
faixa pede o aparelho no Bluetooth.
"""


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
def _sem_o_maquina_json_do_usuario(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.interface import mesa_viva

    monkeypatch.setattr(mesa_viva, "_declaracao_do_disco",
                        lambda: MaquinaConfig.model_validate({}))


def _externo(base: dict[str, Any], bus: str, ordem: int) -> dict[str, Any]:
    return {**base, "bus": bus, "uniq": f"aa:bb:cc:00:00:{ordem:02x}",
            "player_slot": ordem + 2}


def _linhas(*externos: dict[str, Any]) -> list[str]:
    ctx = Contexto(state={"connected": True}, mesa=[], conectados=[], externos=list(externos))
    html = conexoes._html_dos_externos(ctx)
    return re.findall(r'<div class="ext-linha".*?</div>', html, re.S)


@pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
@pytest.mark.parametrize("bus", ["usb", "bluetooth"])
@pytest.mark.parametrize("base", [PRO, XBOX, SN30], ids=["pro", "xbox", "sn30"])
def test_cada_modelo_tem_o_seu_desenho_no_quadrado_no_cabo_e_no_radio(
        base: dict[str, Any], bus: str) -> None:
    (linha,) = _linhas(_externo(base, bus, 1))
    quadrados = re.findall(r'<span class="ext-desenho"[^>]*>(.*?)</span>', linha, re.S)
    assert len(quadrados) == 1
    simbolo = SIMBOLO[f"{base['vid']}:{base['pid']}"]
    assert f'<svg aria-hidden="true"><use href="#{simbolo}"/></svg>' in quadrados[0]
    assert re.match(r'<div class="ext-linha"[^>]*><span class="ext-desenho"', linha)


@pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
@pytest.mark.parametrize("vp", ["057e:2009", "045e:028e"])
def test_o_nome_do_modelo_mora_na_dica_do_quadrado_e_nao_no_corpo_da_linha(vp: str) -> None:
    base = PRO if vp == "057e:2009" else XBOX
    (linha,) = _linhas(_externo(base, "usb", 1))
    assert f'title="{MODELO[vp]}"' in linha and f'aria-label="{MODELO[vp]}"' in linha
    sem_atributos = re.sub(r"<[^>]+>", "|", linha)
    assert MODELO[vp] not in sem_atributos


@pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
def test_o_que_nao_tem_desenho_proprio_leva_o_generico_e_quatro_externos_cabem_em_quatro_linhas(
        ) -> None:
    linhas = _linhas(_externo(PRO, "bluetooth", 1), _externo(XBOX, "usb", 2),
                     _externo(SN30, "bluetooth", 3), _externo(HORI, "usb", 4))
    assert len(linhas) == 4
    simbolos = [re.findall(r'<use href="#([^"]+)"/>', x) for x in linhas]
    assert simbolos == [["ext-pro"], ["ext-xbox"], ["ext-8bitdo"], ["ext-generico"]]


@pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
@pytest.mark.parametrize("bus", ["usb", "bluetooth"])
def test_o_joy_con_nao_ganha_o_desenho_do_pro_controller(bus: str) -> None:
    (linha,) = _linhas(_externo(JOYCON, bus, 1))
    assert '<use href="#ext-generico"/>' in linha
    assert 'title="Joy-Con (E)"' in linha


GABINETE = {
    "faces": [{"nome": "Traseira", "portas": ["1", "2"], "perto": False, "alto": False},
              {"nome": "Frontal", "portas": ["3"], "perto": True, "alto": False}],
    "portas": {"1": {"caminho": None}, "2": {"caminho": None}, "3": {"caminho": None}},
}


class _Ponte:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, tuple, dict]] = []

    def __getattr__(self, nome: str):
        def registrar(*args: Any, **kwargs: Any):
            self.chamadas.append((nome, args, kwargs))
            return True
        return registrar


@pytest.fixture
def logica(monkeypatch: pytest.MonkeyPatch):
    from hefesto_dualsense4unix.interface.logica_do_mapa import LogicaDoMapa
    from hefesto_dualsense4unix.utils.maquina import MapaDaMesa

    nova = LogicaDoMapa(MapaDaMesa.model_validate(GABINETE))
    monkeypatch.setattr(conexoes, "_LOGICA", nova, raising=False)
    return nova


def _gesto(nome: str):
    from hefesto_dualsense4unix.interface import pacotes

    fn = pacotes.gesto_da_pagina("08-conexoes.html", nome)
    assert fn is not None
    return fn


def _ctx() -> Contexto:
    return Contexto(state={"active_profile": "regua"}, mesa=[], conectados=[], estados={})


def _o_mapa_vivo() -> str:
    return conexoes._html_do_mapa()


@pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
def test_o_hub_acrescentado_nasce_filha_da_entrada_escolhida_com_o_nome(logica) -> None:
    assert logica.acrescentar_hub("2", "Hub da mesa") == "2a"
    assert logica.portas["2a"] == {"caminho": None, "filha_de": "2", "nome": "Hub da mesa"}
    assert logica.acrescentar_hub("3", "") == "3a" and "nome" not in logica.portas["3a"]
    assert logica.acrescentar_hub("1", "Entrada 1") == "1a" and "nome" not in logica.portas["1a"]


@pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
def test_nome_acima_do_limite_recusa_e_nao_acrescenta_nada(logica) -> None:
    from hefesto_dualsense4unix.utils.rotulo_da_entrada import MAXIMO_DO_NOME_DA_ENTRADA

    logica.perguntar_o_hub()
    assert logica.acrescentar_hub("2", "x" * (MAXIMO_DO_NOME_DA_ENTRADA + 1)) == ""
    assert "2a" not in logica.portas and logica.perguntando_o_hub is True


@pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
def test_hub_so_nas_entradas_de_numero_sem_neta(logica) -> None:
    assert logica.entradas_para_o_hub() == ["1", "2", "3"]
    assert logica.acrescentar_hub("2a") == "" and logica.acrescentar_hub("9") == ""


@pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
def test_o_gesto_abre_a_pergunta_sem_falar_com_o_daemon(logica) -> None:
    p = _Ponte()
    _gesto("novo-hub")(_ctx(), {}, p)
    assert logica.perguntando_o_hub is True and p.chamadas == []
    html = _o_mapa_vivo()
    assert 'aria-expanded="true"' in html and 'id="hub-pergunta"' in html
    assert re.findall(r'<option value="(\d+)">', html) == ["1", "2", "3"]


@pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
def test_o_cancelar_fecha_a_pergunta_e_nao_grava(logica) -> None:
    p = _Ponte()
    _gesto("novo-hub")(_ctx(), {}, p)
    _gesto("novo-hub-cancelar")(_ctx(), {}, p)
    assert logica.perguntando_o_hub is False and p.chamadas == []
    assert "hub-pergunta" not in _o_mapa_vivo() and not logica.filhas_de("2")


@pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
def test_o_acrescentar_grava_o_gabinete_inteiro_com_o_hub_dentro(logica) -> None:
    p = _Ponte()
    _gesto("novo-hub")(_ctx(), {}, p)
    _gesto("novo-hub-gravar")(
        _ctx(), {"forma": {"hub-entrada": "2", "hub-nome": "Hub da mesa"}}, p)
    assert [c[0] for c in p.chamadas] == ["machine_declare"]
    mapa = p.chamadas[0][1][0]["mapa"]
    assert mapa["faces"] and mapa["portas"]["2a"] == {
        "caminho": None, "filha_de": "2", "nome": "Hub da mesa"}
    assert logica.perguntando_o_hub is False
    html = _o_mapa_vivo()
    assert "hub-pergunta" not in html and "Hub da mesa" in html
    assert "Ligado na <b>Entrada 2</b>" in html


@pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
def test_o_hub_diz_a_entrada_com_o_nome_que_o_usuario_deu(logica) -> None:
    logica.portas["2"]["nome"] = "Meio"
    logica.acrescentar_hub("2", "Hub da mesa")
    html = _o_mapa_vivo()
    assert "Ligado na <b>entrada Meio</b>" in html and "<b>Entrada 2</b>" not in html


@pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
def test_o_acrescentar_recusa_dizendo_e_nao_grava(logica) -> None:
    from hefesto_dualsense4unix.utils.rotulo_da_entrada import MAXIMO_DO_NOME_DA_ENTRADA

    p = _Ponte()
    _gesto("novo-hub")(_ctx(), {}, p)
    for forma in ({}, {"hub-entrada": "2", "hub-nome": "x" * (MAXIMO_DO_NOME_DA_ENTRADA + 1)},
                  {"hub-entrada": "9", "hub-nome": ""}):
        with pytest.raises((ValueError, RuntimeError)) as caiu:
            _gesto("novo-hub-gravar")(_ctx(), {"forma": forma}, p)
        assert len(str(caiu.value).strip()) >= 20
    assert p.chamadas == [] and logica.perguntando_o_hub is True


@pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
def test_sem_entrada_no_desenho_a_pergunta_recusa_dizendo(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.interface.logica_do_mapa import LogicaDoMapa
    from hefesto_dualsense4unix.utils.maquina import MapaDaMesa

    monkeypatch.setattr(conexoes, "_LOGICA", LogicaDoMapa(MapaDaMesa()), raising=False)
    with pytest.raises(RuntimeError, match="entrada"):
        _gesto("novo-hub")(_ctx(), {}, _Ponte())


@pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
def test_o_quadrado_do_mapa_abre_cada_frase_com_maiuscula() -> None:
    from hefesto_dualsense4unix.interface.conexoes import html_do_mapa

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


@pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
def test_o_mapa_sem_face_diz_uma_frase_curta_e_a_explicacao_vai_na_dica() -> None:
    from hefesto_dualsense4unix.interface.conexoes import html_do_mapa
    from hefesto_dualsense4unix.interface.logica_do_mapa import DICA_SEM_FACE, ROTULO_SEM_FACE

    html = html_do_mapa([], quem_esta={}, extensoes={}, veredito_de=lambda n, e: ("", "", ""),
                        rotulos={"vazia": "", "por_extensao": "", "nova_entrada": ""},
                        dicas={"esticada": "", "enumera": "", "nova_entrada": "", "novo_hub": ""})
    assert ROTULO_SEM_FACE in html and DICA_SEM_FACE not in html.split("title=")[0]
    assert f'title="{DICA_SEM_FACE}"' in html
    assert ROTULO_SEM_FACE.count(".") == 1


@pytest.mark.usefixtures("_sem_o_maquina_json_do_usuario")
def test_o_mouse_que_nao_achou_a_faixa_pede_um_aparelho_no_bluetooth(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import copy

    from hefesto_dualsense4unix.integrations import receptor_sem_fio
    from hefesto_dualsense4unix.interface import aba08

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


@pytest.fixture()
def disco(tmp_path: Path) -> Path:
    alvo = caminho_da_maquina()
    assert alvo.is_relative_to(tmp_path)
    return alvo


@pytest.fixture()
def mesa(tmp_path: Path) -> Gabinete:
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


def _fluxo(gabinete: Gabinete) -> ee.MapearAsPortas:
    return ee.MapearAsPortas(
        ler=gabinete.ler,
        entradas=gabinete.entradas,
        storm=STORM,
        adaptadores=lambda: (Adaptador(interface="hci9"),),
    )


def _mapear_tres(gabinete: Gabinete, fluxo: ee.MapearAsPortas) -> None:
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


def test_o_mesmo_controle_de_porta_em_porta_mapeia_cada_uma(
    mesa: Gabinete, disco: Path
) -> None:
    gravacoes: list[dict[str, Any]] = []

    def contar(declaracao: Any) -> Any:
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
    assert faces == {
        ee.LUGAR_FRENTE: ["1"],
        ee.LUGAR_TRASEIRA: ["2"],
        ee.LUGAR_HUB: ["3"],
    }
    assert documento.mapa.portas["1"].nos == ["usb1-port5"]
    assert documento.mapa.portas["2"].nos == ["usb1-port1", "usb2-port1"]
    assert documento.mapa.portas["3"].nos == ["3-4-port2", "4-4-port2"]
    assert documento.mapa.portas["1"].lugar == lugar_de(PCI_A, "5")
    assert documento.mapa.portas["1"].nome == "Frente de baixo"
    assert documento.mapa.portas["3"].lugar == lugar_de(PCI_B, "4.2")
    assert documento.mapa.portas["3"].nome == "Hub da mesa"
    assert fluxo.estado()["feitas"] == 3


def test_o_controle_que_ja_estava_no_cabo_nao_e_a_porta_da_vez(
    mesa: Gabinete, disco: Path
) -> None:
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


def test_o_usuario_tira_o_controle_antes_de_gravar_e_a_porta_continua_a_da_vez(
    mesa: Gabinete, disco: Path
) -> None:
    fluxo = _fluxo(mesa)
    fluxo.comecar()
    mesa.plugar(1, "5", DUALSENSE)
    fluxo.olhar()
    mesa.tirar("1-5")
    foto = fluxo.olhar()
    assert foto["porta"] is not None and foto["porta"]["ocupada"] is False

    assert fluxo.gravar(nome="Frente", lugar=ee.LUGAR_FRENTE).gravou
    assert carregar_maquina().mapa.portas["1"].caminho == "1-5"


def test_cada_porta_diz_o_que_o_metal_e(mesa: Gabinete, disco: Path) -> None:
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


def test_a_raiz_desviada_nao_le_o_log_desta_maquina(mesa: Gabinete) -> None:
    mapa = ee.ler_o_mapa(
        maquina=MaquinaConfig(), raiz_usb=str(mesa.lista), adaptadores=()
    )
    assert {p.aparelho for p in mapa.portas} == {"3-2", "3-4", "3-4.1"}
    assert {p.controlador for p in mapa.portas} == {PCI_B}
    assert all(p.storm is None for p in mapa.portas)


def _sem(documento: dict[str, Any], *caminhos: tuple[str, ...]) -> dict[str, Any]:
    copia = json.loads(json.dumps(documento))
    for caminho in caminhos:
        alvo = copia
        for chave in caminho[:-1]:
            alvo = alvo[chave]
        alvo.pop(caminho[-1], None)
    return copia


def test_a_revisita_so_troca_o_que_o_usuario_trocou(mesa: Gabinete, disco: Path) -> None:
    fluxo = _fluxo(mesa)
    _mapear_tres(mesa, fluxo)
    antes = json.loads(disco.read_text(encoding="utf-8"))

    assert fluxo.gravar(chave="1", nome="Frente").gravou
    depois = json.loads(disco.read_text(encoding="utf-8"))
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
    antes = json.loads(disco.read_text(encoding="utf-8"))
    assert fluxo.gravar(chave="3", nome="Hub do monitor", lugar=ee.LUGAR_MONITOR).gravou
    depois = json.loads(disco.read_text(encoding="utf-8"))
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


def test_a_revisita_nao_apaga_o_que_o_laco_de_antes_gravou(
    mesa: Gabinete, disco: Path
) -> None:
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


def test_o_lugar_e_universal_e_o_do_usuario_continua_aceito(mesa: Gabinete, disco: Path) -> None:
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


def test_a_porta_que_o_usuario_so_nomeou_e_do_mapa_e_se_renomeia(
    mesa: Gabinete, disco: Path
) -> None:
    lugar_do_dongle = lugar_de(PCI_B, "4.1")
    fluxo = _fluxo(mesa)
    fluxo.comecar()
    assert fluxo.gravar(chave=lugar_do_dongle, nome="Dongle azul").gravou
    mesa.tirar("3-4.1")

    mapa = ee.ler_o_mapa(
        censo=mesa.ler(), entradas=mesa.entradas(), storm=STORM, adaptadores=()
    )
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


def test_so_o_nome_nao_desfaz_o_nao_alcanco(mesa: Gabinete, disco: Path) -> None:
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


def test_o_encaixe_que_o_kernel_nao_sabe_nao_vira_dongle(tmp_path: Path) -> None:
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

    mapa = ee.ler_o_mapa(
        maquina=MaquinaConfig(), raiz_usb=str(gabinete.lista), adaptadores=()
    )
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


def test_renomear_pela_lista_nao_troca_a_testemunha(mesa: Gabinete, disco: Path) -> None:
    fluxo = _fluxo(mesa)
    _mapear_tres(mesa, fluxo)
    mesa.plugar(2, "1", PENDRIVE)
    assert declarar_a_maquina({"mapa": {"fora": [lugar_de(PCI_A, "1")]}}).gravou
    antes = json.loads(disco.read_text(encoding="utf-8"))

    assert fluxo.gravar(chave="2", nome="Atrás, a de cima").gravou
    assert fluxo.gravar(chave="2", lugar=ee.LUGAR_TOPO).gravou
    depois = json.loads(disco.read_text(encoding="utf-8"))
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
    from hefesto_dualsense4unix.interface import pacotes

    return pacotes


@pytest.fixture
def a08():
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    return a08_conexoes


class PonteDeMentira:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, tuple, dict]] = []

    def __getattr__(self, nome: str):
        def registrar(*args: Any, **kwargs: Any):
            self.chamadas.append((nome, args, kwargs))
            return True

        return registrar


class AparelhoDeMentira:
    def __init__(self, especie: str, grau: str) -> None:
        self.especie = especie
        self.grau = grau


class CensoDeMentira:
    def __init__(self, por_no: dict[str, AparelhoDeMentira]) -> None:
        self._por_no = por_no

    def aparelho(self, no: str) -> AparelhoDeMentira | None:
        return self._por_no.get(no)


def _rotulos(a08) -> dict[str, str]:
    para_id, _ = a08._tipos_de_radio()
    assert para_id
    return para_id


def _com_o_censo(a08, monkeypatch, por_no: dict[str, tuple[str, str]]) -> None:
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


def _declarou(ponte: PonteDeMentira) -> list[dict[str, Any]]:
    return [c[1][0] for c in ponte.chamadas if c[0] == "machine_declare"]


@pytest.fixture
def um_vizinho(a08, monkeypatch):
    monkeypatch.setattr(a08, "_CENA_NA_TELA", {"vizinhos": [{"id": "3554:fa09"}]})
    monkeypatch.setattr(a08, "_reler_a_declaracao", lambda: None)


def _clicar(pac, a08, ponte, valor: str) -> None:
    fn = pac.gesto_da_pagina(PAGINA, "vizinho-o-que-e")
    assert fn is not None
    ctx = pac.Contexto(state={"active_profile": "regua"}, mesa=[],
                       conectados=[], estados={})
    fn(ctx, {"alvo": "3554:fa09", "valor": valor, "evento": "click"}, ponte)


def test_o_gesto_nao_grava_a_sugestao_como_resposta_do_usuario(pac, a08, um_vizinho):
    ponte = PonteDeMentira()
    sugerida = a08._pergunta_sugerida("Teclado", a08._a_pergunta())
    _clicar(pac, a08, ponte, sugerida)
    assert _declarou(ponte) == [{"mesa": {"radios": {"3554:fa09": {"tipo": None}}}}]


def test_o_gesto_nao_recusa_calado_na_sugestao(pac, a08, um_vizinho):
    ponte = PonteDeMentira()
    for rotulo in _rotulos(a08):
        _clicar(pac, a08, ponte, a08._pergunta_sugerida(rotulo, a08._a_pergunta()))


def test_a_resposta_do_usuario_continua_gravando(pac, a08, um_vizinho):
    ponte = PonteDeMentira()
    _clicar(pac, a08, ponte, "Webcam")
    assert _declarou(ponte) == [{"mesa": {"radios": {"3554:fa09": {"tipo": "webcam"}}}}]


def test_a_palavra_que_nao_e_da_lista_continua_recusando(pac, a08, um_vizinho):
    ponte = PonteDeMentira()
    with pytest.raises(ValueError):
        _clicar(pac, a08, ponte, "Fone sem fio da TV")
    assert _declarou(ponte) == []


def test_o_toque_no_selo_so_abre_e_o_rotulo_de_fora_da_tela_recusa(pac, a08, um_vizinho):
    ponte = PonteDeMentira()
    fn = pac.gesto_da_pagina(PAGINA, "vizinho-o-que-e")
    ctx = pac.Contexto(state={}, mesa=[], conectados=[], estados={})
    assert fn(ctx, {"alvo": "3554:fa09", "valor": "", "evento": "click"}, ponte) == {
        "armou": True}
    with pytest.raises(ValueError):
        fn(ctx, {"alvo": "046d:08e5", "valor": "Webcam", "evento": "click"}, ponte)
    assert _declarou(ponte) == []


def test_a_pagina_tem_o_selo_e_o_painel_de_cada_vizinho():
    import re

    from hefesto_dualsense4unix.interface import onde

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    selos = set(re.findall(
        r'<button class="rotulo vizinho"[^>]*data-gesto="vizinho-o-que-e" '
        r'data-alvo="([^"]+)"', html))
    paineis = set(re.findall(
        r'<template class="painel-molde" data-painel="o-que-e" data-alvo="([^"]+)"', html))
    assert selos
    assert selos == paineis
    assert re.search(r'data-gesto="vizinho-o-que-e" data-alvo="[^"]+" value="Webcam"',
                     html)


@pytest.fixture()
def pacote():
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    return a08_conexoes


@pytest.fixture()
def cena():
    from hefesto_dualsense4unix.integrations.exame_da_mesa import Item
    from hefesto_dualsense4unix.integrations.ordens_da_mesa import (
        DERIVADO_DA_CONTA,
        MEDIDO_AQUI,
        Linha,
        Ordem,
    )

    def ordem(chave: str) -> Ordem:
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

    from hefesto_dualsense4unix.integrations.exame_da_mesa import (
        ESTADO_ATENCAO,
        ESTADO_CERTO,
        ESTADO_NAO_SEI,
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


def _coluna(pacote, cena) -> str:
    pacote._ORDENS_NA_TELA = tuple(i.ordem for i in cena)
    return pacote._html_das_dicas(cena, None)


def _com_destino(cena, destino: str):  # type: ignore[no-untyped-def]
    return [dataclasses.replace(i, ordem=dataclasses.replace(i.ordem, destino=destino))
            if i.ordem is not None else i for i in cena]


def test_a_coluna_nao_traz_procedencia_nem_ganho(pacote, cena) -> None:
    from hefesto_dualsense4unix.integrations.exame_da_mesa import ESTADO_CERTO
    from hefesto_dualsense4unix.integrations.ordens_da_mesa import (
        MEDIDO_AQUI,
        TEXTO_DO_SELO,
    )

    curas = [i.cura for i in cena
             if i.ordem is None and i.cura and i.estado != ESTADO_CERTO]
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


def test_toda_ordem_aberta_tem_a_sua_linha(pacote, cena) -> None:
    abertas = [i.ordem.acao for i in cena if i.ordem is not None]
    for destino in ("", "Entrada 9"):
        coluna = _coluna(pacote, _com_destino(cena, destino))
        assert all(acao in coluna for acao in abertas)
        assert 'class="mais"' not in coluna


def test_o_mais_n_cala_quando_tudo_cabe(pacote, cena) -> None:
    tres = [i for i in cena if i.estado != "certo"][:3]
    assert "mais-dicas" not in _coluna(pacote, tres)


def test_os_quatro_que_mais_pesam_aparecem_e_o_resto_espera_sem_mais_n(pacote, cena) -> None:
    nao_certos = [i for i in cena if i.estado != "certo"]
    assert len(nao_certos) == 4
    mais = [dataclasses.replace(i, chave=f"{i.chave}-2") for i in nao_certos]
    coluna = _coluna(pacote, [*nao_certos, *mais])
    assert coluna.count('<section class="cartao-dica') == 4
    assert "mais-dicas" not in coluna and "mais 4" not in coluna


def test_a_coluna_sem_a_lista_continua_sendo_so_o_card(pacote) -> None:
    pacote._ORDENS_NA_TELA = ()
    assert "cd-cura" not in pacote._html_das_dicas()


def _a_dica_do_mapa(html: str) -> str:
    inicio = html.index('id="mapear-entradas"')
    achado = re.search(r'<span class="tn-tit" data-dica="([^"]*)"', html[inicio:])
    if not achado:
        achado = re.search(r'<span class="dica"[^>]*>(.*?)</span></span>', html[inicio:], re.S)
    assert achado
    return achado.group(1)


def test_o_rodape_do_mapa_nao_manda_apertar_o_aplicar() -> None:
    from hefesto_dualsense4unix.interface import onde

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    assert _a_dica_do_mapa(html)
    assert "clicar em Aplicar" not in html


def test_a_frase_do_clique_e_dica_e_nao_corpo_da_tela() -> None:
    from hefesto_dualsense4unix.interface.logica_do_mapa import EXPLICACAO
    from hefesto_dualsense4unix.interface import aba08, onde

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    assert _a_dica_do_mapa(html) == aba08.DICA_DO_MAPEAR
    assert 'class="tn-frase mm-aplicar"' not in html
    assert f'<div class="tn-frase">{EXPLICACAO}</div>' not in html


def test_o_rodape_do_mapa_vem_do_dono() -> None:
    import pathlib

    from hefesto_dualsense4unix.interface.logica_do_mapa import GRAVA_NO_CLIQUE
    from hefesto_dualsense4unix.interface import aba08, onde

    for publicado in (False, True):
        pagina = onde.pagina("08-conexoes.html", publicado=publicado)
        html = pagina.read_text(encoding="utf-8")
        if publicado and 'class="tn-frase mm-aplicar"' in html:
            continue
        assert _a_dica_do_mapa(html)

    fonte = pathlib.Path(aba08.__file__).read_text(encoding="utf-8")
    assert GRAVA_NO_CLIQUE not in fonte
    assert aba08.MAPA["GRAVA_NO_CLIQUE"] == GRAVA_NO_CLIQUE


def test_o_exame_nao_manda_procurar_um_botao_que_nao_existe() -> None:
    from hefesto_dualsense4unix.interface import aba08, onde

    def citam(html: str) -> list[str]:
        dicas = re.findall(r'title="([^"]*)"', html)
        dicas += re.findall(r'data-campo="achado-explica"[^>]*>(.*?)</span>', html)
        assert dicas
        return [d for d in dicas if aba08.VER_IGNORADAS in d]

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    assert not citam(html)
    mordida = html.replace('title="', f'title="{aba08.VER_IGNORADAS} ', 1)
    assert citam(mordida)


def test_a_frase_nova_diz_o_que_o_produto_faz() -> None:
    from hefesto_dualsense4unix.interface import onde
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    assert html.count(a08_conexoes.VOLTA_QUANDO) >= 2
    assert "A linha fica apagada aqui" not in html


def test_o_campo_do_nome_do_adaptador_tem_gesto(pacote) -> None:
    from hefesto_dualsense4unix.interface.pacotes import GESTOS

    assert ("08-conexoes.html", pacote.GESTO_DO_APELIDO) in GESTOS
    cartao = pacote.html_do_lugar(
        {"id": "E8473A000009", "lugar": "pci-0000:00:14.0-usb-0:1.2", "nome": "",
         "entrada": "Entrada 1.2"}, {"lugares": [], "aparelhos": []})
    campo = re.search(r'<input class="lugar-nome[^"]*"[^>]*>', cartao)
    assert campo
    assert f'data-gesto="{pacote.GESTO_DO_APELIDO}"' in campo.group(0)
    assert 'data-alvo="E8473A000009"' in campo.group(0)


def test_renomear_recusa_dizendo_sem_o_alvo(pacote) -> None:
    from hefesto_dualsense4unix.interface.pacotes import GESTOS

    gesto = GESTOS[("08-conexoes.html", pacote.GESTO_DO_APELIDO)]
    with pytest.raises(ValueError):
        gesto(None, {"texto": "Sala"}, None)


def test_renomear_nao_escreve_quando_o_nome_nao_mudou(pacote, monkeypatch) -> None:
    from hefesto_dualsense4unix.interface.pacotes import GESTOS

    chamou: list[tuple[str, str]] = []

    class _Feito:
        gravou = True

    def _escreveu(endereco: str, nome: str) -> _Feito:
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


def test_o_escritor_do_nome_chama_o_dono_com_a_assinatura_dele(
    pacote, monkeypatch
) -> None:
    from hefesto_dualsense4unix.integrations import entrada_a_entrada

    visto: dict[str, object] = {}

    def _falso(endereco, nome, **kw):
        visto.update(endereco=endereco, nome=nome, **kw)
        return entrada_a_entrada.NomeDado(endereco, nome, True, "")

    monkeypatch.setattr(entrada_a_entrada, "dar_nome_ao_adaptador", _falso)
    monkeypatch.setattr(pacote, "_reler_a_declaracao", lambda: None)
    feito = pacote._gravar_o_nome("E8:47:3A:00:00:09", "Sala do fundo")
    assert feito.gravou
    assert visto == {"endereco": "E8:47:3A:00:00:09", "nome": "Sala do fundo"}


@pytest.fixture()
def mesa_linhas(pacote):
    antes = (pacote._conferencias, pacote._EXTRAS, dict(pacote._DISPENSADAS),
             pacote._ORDENS_NA_TELA)

    def por(itens, dispensadas=None):
        pacote._conferencias = lambda: []
        pacote._EXTRAS = tuple(itens)
        pacote._DISPENSADAS = dict(dispensadas or {})
        pacote._ORDENS_NA_TELA = tuple(getattr(i, "ordem", None) for i in itens)

    yield por
    (pacote._conferencias, pacote._EXTRAS,
     pacote._DISPENSADAS, pacote._ORDENS_NA_TELA) = antes


def _dispensa_a_primeira(cena) -> dict[str, str]:
    ordem = next(i.ordem for i in cena if i.ordem is not None)
    return {ordem.chave: ordem.arranjo}


def test_a_ordem_calada_continua_na_tira(pacote, cena, mesa_linhas) -> None:
    mesa_linhas(cena, _dispensa_a_primeira(cena))
    tira = pacote._itens_da_tela()
    assert len(tira) == len(cena)
    caladas = [i.chave for i in tira if pacote._ordem_calada(i.ordem)]
    assert caladas == [next(i.chave for i in cena if i.ordem is not None)]


def test_a_ordem_calada_com_arranjo_vazio_nao_cala(pacote, cena, mesa_linhas) -> None:
    import dataclasses

    item = next(i for i in cena if i.ordem is not None)
    sem_assinatura = dataclasses.replace(item.ordem, arranjo="")
    mesa_linhas([dataclasses.replace(item, ordem=sem_assinatura)],
         {sem_assinatura.chave: ""})
    tira = pacote._itens_da_tela()
    assert len(tira) == 1
    assert not pacote._ordem_calada(tira[0].ordem)


def test_a_ordem_que_voltou_deixa_de_estar_calada(pacote, cena, mesa_linhas) -> None:
    dispensada = _dispensa_a_primeira(cena)
    mesa_linhas(cena, dispensada)
    antes = [pacote._ordem_calada(i.ordem) for i in pacote._itens_da_tela()]
    assert antes.count(True) == 1

    pacote._DISPENSADAS[next(iter(dispensada))] = ""
    depois = [pacote._ordem_calada(i.ordem) for i in pacote._itens_da_tela()]
    assert len(depois) == len(antes)
    assert not any(depois)


def test_o_desenho_esmaece_a_dica_calada_e_o_botao_de_voltar_responde(pacote, cena, mesa_linhas) -> None:
    from hefesto_dualsense4unix.interface import onde

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    assert re.search(r"\.cartao-dica\.calada[^{]*\{[^}]*opacity", html)
    assert not re.search(r"\.cartao-dica\.calada[^{]*\{[^}]*display:none", html)
    mesa_linhas(cena, _dispensa_a_primeira(cena))
    coluna = _coluna(pacote, cena)
    calada = re.search(r'<section class="cartao-dica [^"]*calada.*?</section>', coluna, re.S)
    assert calada
    assert 'data-gesto="ignorar"' in calada.group(0) and ">Mostrar</button>" in calada.group(0)
    assert f'title="{pacote.DICA_DO_DESFAZER}"' in calada.group(0)


def test_a_dica_do_ignorar_vem_do_produto() -> None:
    from hefesto_dualsense4unix.interface import onde
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as p

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    botoes = re.findall(r'<button class="cd-x"[^>]*>', html)
    assert botoes
    for b in botoes:
        assert 'data-gesto="ignorar"' in b
        assert f'data-dica="{p.DICA_DO_IGNORAR}"' in b
    assert "sai desta lista" not in html


def test_o_mesmo_gesto_desfaz(pacote, cena, mesa_linhas) -> None:
    from hefesto_dualsense4unix.interface.pacotes import GESTOS

    mesa_linhas(cena, {})
    gravado: list[dict] = []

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


def test_o_desfazer_passa_no_esquema_do_disco() -> None:
    from hefesto_dualsense4unix.utils.maquina import MesaDeclarada

    mesa_linhas = MesaDeclarada.model_validate(
        {"ordens_dispensadas": {"dongle_atras_de_hub": {"quando": "", "arranjo": ""}}})
    assert mesa_linhas.ordens_dispensadas["dongle_atras_de_hub"].arranjo == ""


def test_a_recusa_do_disco_nao_cala_a_linha(pacote, cena, mesa_linhas) -> None:
    from hefesto_dualsense4unix.interface.pacotes import GESTOS

    mesa_linhas(cena, {})

    class _PonteQueRecusa:
        def machine_declare(self, carga):
            return (False, "não consegui gravar agora")

    gesto = GESTOS[("08-conexoes.html", "ignorar")]
    posicao = next(i for i, item in enumerate(cena) if item.ordem is not None)
    with pytest.raises(RuntimeError):
        gesto(None, {"v": str(posicao)}, _PonteQueRecusa())
    assert not pacote._ordem_calada(cena[posicao].ordem)


def test_o_ignorar_numa_conferencia_continua_recusando_dizendo(pacote, cena, mesa_linhas) -> None:
    from hefesto_dualsense4unix.interface.pacotes import GESTOS

    mesa_linhas(cena, {})
    posicao = next(i for i, item in enumerate(cena) if item.ordem is None)
    with pytest.raises(RuntimeError):
        GESTOS[("08-conexoes.html", "ignorar")](None, {"v": str(posicao)}, None)


def test_o_veredito_continua_cego_para_a_calada(pacote, cena, mesa_linhas) -> None:
    mesa_linhas(cena, {})
    falando = pacote._veredito_do_exame(pacote._itens_da_tela())
    mesa_linhas(cena, _dispensa_a_primeira(cena))
    calada = pacote._veredito_do_exame(pacote._itens_da_tela())
    assert falando and calada
    assert falando != calada


def _ctx_de_alvo(pacote, indice, quantos=2):
    from hefesto_dualsense4unix.interface import mesa_viva
    from hefesto_dualsense4unix.interface.pacotes import Contexto

    controles = [
        {"uniq": f"aa:bb:cc:00:00:{n:02x}", "connected": True, "index": n,
         "transport": "usb", "player_slot": quantos - n}
        for n in range(quantos)
    ]
    estado = {"controllers": controles, "output_target_index": indice}
    mesa_linhas = mesa_viva.mesa_do_estado(estado, {})
    return Contexto(state=estado, mesa=mesa_linhas, conectados=controles), mesa_linhas


def test_o_alvo_de_saida_e_lido_de_volta_do_daemon(pacote) -> None:
    ctx, mesa_linhas = _ctx_de_alvo(pacote, indice=0)
    esperado = next(m["pref"] for m in mesa_linhas
                    if m["uniq"] == ctx.state["controllers"][0]["uniq"])
    assert pacote._pref_do_alvo(ctx) == esperado
    marcado = pacote._alvo_de_saida(ctx)
    lugares = [pacote.TODOS_NA_TELA, *sorted(pacote.TODOS_OS_LUGARES)]
    assert len(marcado) == len(lugares)
    acesos = [onde for onde, v in zip(lugares, marcado, strict=True) if v == "sim"]
    assert acesos == [esperado]


def test_o_alvo_todos_marca_o_primeiro_radio(pacote) -> None:
    ctx, _ = _ctx_de_alvo(pacote, indice=None)
    marcado = pacote._alvo_de_saida(ctx)
    assert marcado[0] == "sim"
    assert not any(marcado[1:])


def test_um_alvo_que_o_estado_nao_traduz_nao_marca_nada(pacote) -> None:
    ctx, _ = _ctx_de_alvo(pacote, indice=97)
    assert pacote._pref_do_alvo(ctx) == ""
    assert not any(pacote._alvo_de_saida(ctx))


def test_a_lista_do_alvo_vai_em_todo_tique_inclusive_vazia(pacote) -> None:
    ctx, _ = _ctx_de_alvo(pacote, indice=0)
    ctx.state.pop("output_target_index")
    assert pacote._alvo_de_saida(ctx) == ["", "", "", "", ""]
    carga = pacote.pacote(ctx)
    assert "alvo-aberto" in carga
    assert not any(carga["alvo-aberto"])


def test_o_desenho_tem_um_endereco_por_radio_do_acordeao() -> None:
    from hefesto_dualsense4unix.interface import onde
    from hefesto_dualsense4unix.interface.pacotes import TODOS_OS_LUGARES

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    quantos = html.count('data-campo="alvo-aberto" data-hef-alvo="marcado"')
    assert quantos == len(TODOS_OS_LUGARES) + 1
    assert html.count('data-hef-alvo="marcado" checked') <= 1


def test_o_aviso_do_controle_nao_adotado_vem_do_dono(pacote) -> None:
    from hefesto_dualsense4unix.app.actions.status_actions import (
        texto_de_controle_nao_adotado,
    )

    st = {"controles_sem_driver": {"quantidade": 2, "ids": ["x", "y"]}}
    assert pacote._frase_do_sem_driver(st) == texto_de_controle_nao_adotado(st)
    assert pacote._frase_do_sem_driver(st).strip()


def test_sem_controle_orfao_a_linha_do_aviso_some(pacote) -> None:
    nada = str(pacote._monta().NADA_A_DIZER)
    assert pacote._frase_do_sem_driver({}) == nada
    assert pacote._frase_do_sem_driver(
        {"controles_sem_driver": {"quantidade": 0, "ids": []}}) == nada


def test_o_aviso_do_radio_fragil_nomeia_os_controles(pacote) -> None:
    from hefesto_dualsense4unix.app.actions.home_actions import (
        NATIVE_BT_FRAGIL_TEXT,
        texto_native_bt_fragil,
    )

    st = {"native_bt_fragil": True, "native_bt_fragil_controles": [2, 3]}
    assert pacote._frase_do_radio_fragil(st) == texto_native_bt_fragil([2, 3])
    assert "2" in pacote._frase_do_radio_fragil(st)
    sem_nomes = {"native_bt_fragil": True, "native_bt_fragil_controles": []}
    assert pacote._frase_do_radio_fragil(sem_nomes) == NATIVE_BT_FRAGIL_TEXT


def test_sem_radio_fragil_a_linha_some(pacote) -> None:
    nada = str(pacote._monta().NADA_A_DIZER)
    assert pacote._frase_do_radio_fragil({}) == nada
    assert pacote._frase_do_radio_fragil({"native_bt_fragil": False}) == nada


def test_as_ressalvas_tem_endereco_na_pagina() -> None:
    from hefesto_dualsense4unix.interface import onde

    html = onde.pagina("08-conexoes.html").read_text(encoding="utf-8")
    for campo in ("sem-driver", "radio-fragil"):
        achado = re.search(rf'<div class="ressalva" data-campo="{campo}"[^>]*>', html)
        assert achado
        assert 'data-hef-alvo="html"' in achado.group(0)
    for saiu in ("hub-em-comum", "gabinete-contagens"):
        assert f'data-campo="{saiu}"' not in html


PAGINA_parar = (onde.PUBLICADO / "08-conexoes.html").read_text(encoding="utf-8")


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


@pytest.fixture()
def diario(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv(diario_do_radio.ENV_TRAVA, str(tmp_path / "radio.lock"))
    caminho = tmp_path / "radio-diario.jsonl"
    monkeypatch.setenv(diario_do_radio.ENV_DIARIO, str(caminho))
    return caminho


@pytest.fixture()
def relogio() -> rm.Relogio:
    return rm.Relogio()


def _mundo(controles: int, adaptadores: int = 3) -> rm.RadioDeMentira:
    radio = rm.RadioDeMentira(adaptadores=(SALA, QUARTO, VARANDA)[:adaptadores])
    for aparelho in QUATRO[:controles]:
        radio.pareado(SALA, aparelho)
    return radio


def _dono(mundo: rm.RadioDeMentira) -> bd.DonoVivo:
    vivo = bd.DonoVivo(mundo)
    assert vivo.ligar()
    return vivo


def _central(dono: bd.LeitorDoBluez, mundo: rm.RadioDeMentira, relogio: rm.Relogio,
             **extra: Any) -> cr.CentralDoRadio:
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


@pytest.fixture()
def mesa_lista(diario: Path, relogio: rm.Relogio) -> Iterator[Any]:
    abertos: list[bd.DonoVivo] = []

    def montar(controles: int, adaptadores: int = 3) -> tuple[Any, ...]:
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
    mesa_lista: Any, relogio: rm.Relogio, controles: int, adaptadores: int
) -> None:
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
    mesa_lista: Any, relogio: rm.Relogio
) -> None:
    mundo, _dono, _ = mesa_lista(1)
    mundo.segurar_ps_create(VERMELHO)
    assert mundo.gestos_perdidos == [VERMELHO]
    assert mundo.onde_esta(rm.uniq(VERMELHO)) == SALA

    mundo.desligar(VERMELHO)
    mundo.segurar_ps_create(VERMELHO)
    assert mundo.fisicos[VERMELHO].pareando is True


def test_o_controle_nao_volta_sozinho_para_a_origem(mesa_lista: Any, relogio: rm.Relogio) -> None:
    mundo, dono, _ = mesa_lista(2)
    voltou: list[str] = []

    def onde_esta(u: str) -> str:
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


def test_um_adaptador_so_nao_tem_para_onde_mover(mesa_lista: Any, relogio: rm.Relogio) -> None:
    mundo, _dono, central = mesa_lista(4, adaptadores=1)

    feito = central.mover(AZUL, SALA)

    assert (feito.estado, feito.motivo) == (cr.CHEGOU, cr.MOTIVO_JA_ESTAVA)
    assert mundo.chamadas == [] and mundo.lapides == []
    assert central.mover(AZUL).motivo == cr.MOTIVO_SEM_DESTINO


def test_o_teclado_se_move_sem_desenho_de_dualsense(mesa_lista: Any, relogio: rm.Relogio) -> None:
    mundo, dono, central = mesa_lista(1)
    mundo.pareado(SALA, TECLADO, classe=rm.CLASSE_DE_TECLADO)
    dono._fotografar()
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(TECLADO))

    feito = central.mover(TECLADO, QUARTO)

    assert (feito.estado, feito.e_controle) == (cr.CHEGOU, False)
    assert feito.publicar()["classe"] == rm.CLASSE_DE_TECLADO
    assert feito.publicar()["modalias"] == ""
    assert mundo.objeto(QUARTO, TECLADO)["Connected"] is True
    assert mundo.lapides == [(SALA, TECLADO)]
    assert mundo.onde_esta(rm.uniq(VERMELHO)) == SALA


@pytest.mark.parametrize("controles", [1, 2, 3, 4])
def test_o_conectar_mostra_chegando_quem_volta_pelo_pareamento_antigo(
    mesa_lista: Any, relogio: rm.Relogio, controles: int
) -> None:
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


def test_o_conectar_ainda_pareia_quem_segura_ps_create(mesa_lista: Any, relogio: rm.Relogio) -> None:
    mundo, _dono, central = mesa_lista(3)
    mundo.fisicos[ROXO] = rm.Fisico(ROXO, rm.CLASSE_DE_CONTROLE)
    rm.o_usuario_pareia(relogio, mundo, central, ROXO)

    feito = central.conectar(QUARTO)

    assert (feito.estado, feito.motivo, feito.aparelho) == (cr.CHEGOU, "", ROXO)
    assert mundo.onde_esta(rm.uniq(ROXO)) == QUARTO


def test_o_nome_que_o_usuario_deu_vai_junto_no_mover(diario: Path, relogio: rm.Relogio) -> None:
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
    assert not [e for e in mundo.escritas if e[2] == "Alias"
                and e[0] == rm.no_de(VARANDA, AZUL)]
    dono.fechar()


def _no_ar(u: str, adaptador: str, ponte: str | None = None) -> dict[str, Any]:
    return {"uniq": rm.uniq(u), "transport": "bt", "connected": True,
            "adaptador": adaptador, "ponte_do_radio": ponte}


def _plano(controles: list[dict[str, Any]], adaptadores: tuple[str, ...],
           n_max: int | None = None) -> Any:
    from hefesto_dualsense4unix.integrations import plano_de_radio

    planos = plano_de_radio.plano_por_adaptador(
        controles, adaptadores=adaptadores, n_max=n_max, listar=lambda _p: [],
        raiz="/nao/existe")
    return plano_de_radio.ordem_de_redistribuicao(planos)


def test_quatro_num_adaptador_so_pedem_equilibrar_ate_dois_um_um() -> None:
    tres = (SALA, QUARTO, VARANDA)
    mesa_lista = [_no_ar(u, SALA) for u in QUATRO]
    primeira = _plano(mesa_lista, tres)
    assert primeira is not None
    assert (primeira.origem, primeira.destino, primeira.controle) == (
        SALA, QUARTO, rm.uniq(ROXO))
    assert primeira.modo == ""
    assert (primeira.pontes_na_origem_depois, primeira.pontes_no_destino_depois) == (0, 0)

    mesa_lista = [_no_ar(u, SALA) for u in QUATRO[:3]] + [_no_ar(ROXO, QUARTO)]
    segunda = _plano(mesa_lista, tres)
    assert segunda is not None
    assert (segunda.origem, segunda.destino, segunda.controle) == (
        SALA, VARANDA, rm.uniq(VERDE))

    mesa_lista = [_no_ar(VERMELHO, SALA), _no_ar(AZUL, SALA), _no_ar(ROXO, QUARTO),
            _no_ar(VERDE, VARANDA)]
    assert _plano(mesa_lista, tres) is None


@pytest.mark.parametrize(("na_sala", "no_quarto", "propoe"), [
    (1, 0, False), (2, 0, True), (2, 1, False), (3, 0, True), (3, 1, True),
    (4, 0, True), (2, 2, False),
])
def test_dois_adaptadores_equilibram_pela_diferenca(
    na_sala: int, no_quarto: int, propoe: bool
) -> None:
    mesa_lista = ([_no_ar(u, SALA) for u in QUATRO[:na_sala]]
            + [_no_ar(u, QUARTO) for u in QUATRO[na_sala:na_sala + no_quarto]])
    ordem = _plano(mesa_lista, (SALA, QUARTO))
    assert (ordem is not None) is propoe


def test_um_adaptador_so_nao_propoe_nada() -> None:
    assert _plano([_no_ar(u, SALA) for u in QUATRO], (SALA,)) is None


def test_quem_sai_para_equilibrar_e_o_ultimo_sem_som() -> None:
    mesa_lista = [_no_ar(VERMELHO, SALA), _no_ar(AZUL, SALA), _no_ar(VERDE, SALA),
            _no_ar(ROXO, SALA, "som")]
    ordem = _plano(mesa_lista, (SALA, QUARTO))
    assert ordem is not None and ordem.controle == rm.uniq(VERDE)


def test_as_pontes_alem_do_limite_continuam_na_frente() -> None:
    mesa_lista = [_no_ar(VERMELHO, SALA, "som"), _no_ar(AZUL, SALA, "som"),
            _no_ar(VERDE, SALA, "haptica"), _no_ar(ROXO, SALA)]
    ordem = _plano(mesa_lista, (SALA, QUARTO, VARANDA), n_max=2)
    assert ordem is not None
    assert (ordem.controle, ordem.modo) == (rm.uniq(VERDE), "haptica")
    assert ordem.pontes_na_origem_depois == 2


def test_a_central_publica_a_proposta_de_equilibrar(mesa_lista: Any, relogio: rm.Relogio) -> None:
    *_, central = mesa_lista(4)
    publicado = central.publicar([_no_ar(u, SALA) for u in QUATRO])
    assert publicado["proposta"] is not None
    assert publicado["proposta"]["controle"] == rm.uniq(ROXO)
    assert publicado["proposta"]["destino"] == QUARTO


PCI = "0000:00:14.0"


ADAPTADORES_DA_TELA = ("aa:bb:cc:00:00:09", "aa:bb:cc:00:00:15", "aa:bb:cc:00:00:21")


LUGARES_DA_TELA = (f"pci-{PCI}-usb-0:1.2", f"pci-{PCI}-usb-0:4.1.4", f"pci-{PCI}-usb-0:4.1.3")


NOMES_DA_TELA = ("Esquerda", "Direita", "Centro")


def _id(endereco: str) -> str:
    return endereco.replace(":", "").upper()


def _objeto(adaptador: int, aparelho: str, **kw: Any) -> Any:
    from hefesto_dualsense4unix.integrations.bluez_dbus import AparelhoDoBluez

    no = f"/org/bluez/hci{adaptador}/dev_{aparelho.upper().replace(':', '_')}"
    return AparelhoDoBluez(no, f"/org/bluez/hci{adaptador}", aparelho.upper(), **kw)


@pytest.fixture()
def a08_lista(monkeypatch: pytest.MonkeyPatch) -> Any:
    from hefesto_dualsense4unix.interface.pacotes import em_fundo
    from hefesto_dualsense4unix.integrations.mesa_de_radio import Mesa
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    monkeypatch.setattr(em_fundo, "LER_NA_HORA", True)
    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    monkeypatch.setattr(a08_conexoes, "_ABERTO", {})
    monkeypatch.setattr(a08_conexoes, "_FECHADOS", set())
    monkeypatch.setattr(a08_conexoes, "_CENA_NA_TELA", {})
    monkeypatch.setattr(a08_conexoes, "_SALA_NA_TELA", {})
    monkeypatch.setattr(a08_conexoes, "_CHEGADAS", {})
    monkeypatch.setattr(a08_conexoes, "_mesa_do_radio", lambda recarregar=False: Mesa())
    return a08_conexoes


def _montar(a08_lista: Any, monkeypatch: pytest.MonkeyPatch, *, adaptadores: int = 3,
            aparelhos: tuple[Any, ...] = ()) -> None:
    from hefesto_dualsense4unix.interface.pacotes import em_fundo
    from hefesto_dualsense4unix.integrations.bluez_dbus import AdaptadorDoBluez
    from hefesto_dualsense4unix.utils.maquina import MaquinaConfig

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


def _estado(onde: dict[str, int], *, pontes: dict[str, str] | None = None,
            central: dict[str, Any] | None = None) -> dict[str, Any]:
    pontes = pontes or {}
    return {
        "controllers": [
            {"uniq": rm.uniq(c), "transport": "bt", "connected": True,
             "adaptador": ADAPTADORES_DA_TELA[i], "hz_movimento": 150.0, "hz_voz": 0.0,
             "ponte_do_radio": pontes.get(c), "audio": {"mic_mudo": True}}
            for c, i in onde.items()],
        "radio_central": central or {"movimentos": [], "proposta": None},
    }


def _ctx_lista(estado: dict[str, Any], jogadores: dict[str, int] | None = None) -> Any:
    from hefesto_dualsense4unix.interface.pacotes import Contexto

    cores = {VERMELHO: ("cosmic-red", "Cosmic Red"), AZUL: ("white", "White"),
             VERDE: ("", ""), ROXO: ("galactic-purple", "Galactic Purple")}
    jogadores = jogadores or {c: n for n, c in enumerate(QUATRO, start=1)}
    mesa_lista = [{"uniq": rm.uniq(c), "cor": cores[c][0], "nome": cores[c][1],
             "jogador": jogadores[c]}
            for c in QUATRO if any(e["uniq"] == rm.uniq(c) for e in estado["controllers"])]
    return Contexto(state=estado, conectados=list(estado["controllers"]), mesa=mesa_lista)


def _cena(a08_lista: Any, estado: dict[str, Any], **kw: Any) -> dict[str, Any]:
    ctx = _ctx_lista(estado, **kw)
    a08_lista.campos_do_radio(ctx)
    return dict(a08_lista._CENA_NA_TELA)


def _linha(a08_lista: Any, cena: dict[str, Any], quem: str) -> str:
    ap = next(a for a in cena["aparelhos"] if a["id"].replace(":", "").lower()
              == quem.replace(":", "").lower())
    return str(a08_lista.html_da_linha(ap, cena))


@pytest.mark.parametrize("quantos", [1, 2, 3, 4])
def test_a_lotacao_conta_as_pontes_e_nao_os_controles(
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch, quantos: int
) -> None:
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
    direita = next(lug for lug in com_som["lugares"]
                   if lug["id"] == _id(ADAPTADORES_DA_TELA[1]))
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
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch, quantos: int
) -> None:
    from hefesto_dualsense4unix.integrations import plano_de_radio

    _montar(a08_lista, monkeypatch)
    onde = {c: 1 for c in QUATRO[:quantos]}
    controles = _estado(onde)["controllers"]
    planos = plano_de_radio.plano_por_adaptador(
        controles, adaptadores=ADAPTADORES_DA_TELA, listar=lambda _p: [], raiz="/nao/existe")
    ordem = plano_de_radio.ordem_de_redistribuicao(planos)
    assert ordem is not None
    cena = _cena(a08_lista, _estado(onde, central={"movimentos": [], "proposta": ordem.publicar()}))

    destino = _id(ordem.destino)
    assert cena["proposta"] == {"controle": ordem.controle, "destino": destino}
    cartao = a08_lista.html_do_lugar(next(lug for lug in cena["lugares"] if lug["id"] == destino),
                               cena)
    assert 'class="lampada"' in cartao
    moldes = a08_lista.html_dos_moldes(cena)
    assert f'class="balao-molde" data-controle="{ordem.controle}"' in moldes
    assert (f'data-alvo="{ordem.controle}" data-destino="{destino}" data-sim="Mover"'
            in moldes)
    assert a08_lista.equilibrar_radio(None, {}, None) == {"armou": True}


def test_sem_proposta_o_equilibrar_treme(a08_lista: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    _montar(a08_lista, monkeypatch)
    cena = _cena(a08_lista, _estado({VERMELHO: 0, AZUL: 0, VERDE: 1, ROXO: 2}))
    assert cena["proposta"] is None
    assert "lampada" not in a08_lista.html_da_sala(cena)
    with pytest.raises(RuntimeError):
        a08_lista.equilibrar_radio(None, {}, None)


def _esperando(aparelho: str, destino: int, **kw: Any) -> dict[str, Any]:
    return {"aparelho": aparelho, "destino": ADAPTADORES_DA_TELA[destino],
            "estado": "esperando", "passo": "gesto", "motivo": "", "origens": [],
            "quando": time.time(), **kw}


def test_o_teclado_esperando_nao_pede_ps_create_nem_veste_dualsense(
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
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
def test_cada_controle_diz_o_gesto_do_modelo_dele(a08_lista: Any, modalias: str, gesto: str) -> None:
    ap = {"tipo": "controle", "modalias": modalias}
    assert a08_lista.gesto_de_parear(ap) == gesto
    fala = a08_lista._como_se_pareia(ap)
    if gesto:
        assert gesto.removeprefix("Segure ") in fala
    else:
        assert "PS" not in fala and "ponha o controle para parear" in fala


def test_o_outro_aparelho_nao_vira_o_outro(a08_lista: Any) -> None:
    assert a08_lista._como_se_pareia({"tipo": "outro"}) == "Depois, ponha o aparelho para parear."
    assert a08_lista._como_se_pareia({"tipo": "caixa"}) == "Depois, ponha a caixa de som para parear."


def test_o_teclado_de_baixo_consumo_tem_o_desenho_do_teclado(
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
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


def test_o_vizinho_que_o_sistema_reconhece_mostra_o_desenho_dele(a08_lista: Any) -> None:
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


def test_o_nome_segue_o_controle_e_o_numero_segue_o_daemon(
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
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


def test_renomear_escreve_o_nome_em_todo_adaptador_que_conhece_o_controle(
    diario: Path, monkeypatch: pytest.MonkeyPatch, a08_lista: Any
) -> None:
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
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _montar(a08_lista, monkeypatch)
    chegou = {"aparelho": ROXO, "destino": ADAPTADORES_DA_TELA[0], "estado": "chegou",
              "passo": "fim", "motivo": cr.MOTIVO_PELO_PAREAMENTO_ANTIGO, "origens": [],
              "e_controle": True, "quando": time.time()}
    cena = _cena(a08_lista, _estado({VERMELHO: 0, ROXO: 0},
                              central={"movimentos": [chegou], "proposta": None}))
    esquerda = next(lug for lug in cena["lugares"]
                    if lug["id"] == _id(ADAPTADORES_DA_TELA[0]))
    assert esquerda["chegou"] == [ROXO]
    assert f'data-chegou="{ROXO}"' in a08_lista.html_do_lugar(esquerda, cena)


def test_com_um_adaptador_so_a_caixa_nasce_e_fica_aberta(
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _montar(a08_lista, monkeypatch, adaptadores=1)
    cena = _cena(a08_lista, _estado({VERMELHO: 0, AZUL: 0}))
    unico = cena["lugares"][0]
    aberta = re.compile(r'^<div class="lugar cor-[a-z]+ aberto"')
    assert aberta.match(a08_lista.html_do_lugar(unico, cena))
    a08_lista.abrir_adaptador(None, {"alvo": unico["id"]}, None)
    cena = _cena(a08_lista, _estado({VERMELHO: 0, AZUL: 0}))
    assert aberta.match(a08_lista.html_do_lugar(cena["lugares"][0], cena))

    def abertas(c: dict[str, Any]) -> list[bool]:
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
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch, onde: dict[str, int], adaptadores: int
) -> None:
    onde = {c: i for c, i in onde.items() if i < adaptadores}
    _montar(a08_lista, monkeypatch, adaptadores=adaptadores)
    cena = _cena(a08_lista, _estado(onde))
    com_controle = {_id(ADAPTADORES_DA_TELA[i]) for i in onde.values()}
    ids = [str(lug["id"]) for lug in cena["lugares"]]
    esperado = next((i for i in ids if i in com_controle), cena["destino_da_central"])
    assert a08_lista.o_lugar_aberto(cena) == esperado
    assert a08_lista.lugares_fechados(cena) == frozenset(ids) - {esperado}
    assert cena["destino_do_conectar"] == cena["destino_da_central"]


def test_a_ordem_que_o_usuario_arrasta_fica_gravada(
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.utils.maquina import carregar_maquina, ordem_dos_adaptadores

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


def test_a_ordem_de_antes_vale_ate_o_usuario_arrastar_de_novo(
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.app import gui_prefs
    from hefesto_dualsense4unix.utils.maquina import carregar_maquina, ordem_dos_adaptadores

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


def test_a_caixa_unica_nao_tem_seta_e_as_varias_se_arrastam(
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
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
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch, quantos: int, adaptadores: int
) -> None:
    _montar(a08_lista, monkeypatch, adaptadores=adaptadores)
    for cheio in range(adaptadores):
        cena = _cena(a08_lista, _estado({c: cheio for c in QUATRO[:quantos]}))
        assert cena["destino_do_conectar"] != _id(ADAPTADORES_DA_TELA[cheio])


def test_com_a_janela_aberta_o_chip_e_o_da_janela_e_o_outro_recusa(
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.interface.pacotes import em_fundo
    from hefesto_dualsense4unix.integrations.bluez_dbus import AdaptadorDoBluez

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
    a08_lista.escolher_adaptador(None, {"alvo": _id(centro)}, ponte)
    assert len(ponte.pedidos) == 1


class _PonteDaCentralOcupada:
    def __init__(self) -> None:
        self.pedidos: list[dict[str, Any]] = []

    def resultado(self, metodo: str, timeout: float | None = None, **params: Any) -> Any:
        assert metodo == "radio.mover"
        self.pedidos.append(dict(params))
        return {"status": "ocupado", "movimento": {"estado": "nao_chegou", "motivo": "ocupado"}}


@pytest.mark.parametrize("destino", [0, 1, 2])
def test_a_caixa_de_quem_espera_o_gesto_abre_sozinha(
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch, destino: int
) -> None:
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
def test_o_teclado_de_baixo_consumo_se_move_como_teclado(
    mesa_lista: Any, relogio: rm.Relogio, controles: int
) -> None:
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
def test_o_controle_que_o_daemon_nao_le_chega_pelo_hid_phys(
    mesa_lista: Any, relogio: rm.Relogio, modalias: str, caminho: str
) -> None:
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
    assert (feito.estado, feito.aparelho, feito.destino) == (
        cr.CHEGOU, OUTRO_CONTROLE, QUARTO)
    assert feito.e_controle is True
    assert not central.em_curso


def test_o_dualsense_sem_movimento_medido_continua_esperando(
    mesa_lista: Any, relogio: rm.Relogio
) -> None:
    mundo, _dono, central = mesa_lista(2)
    central._movimento = lambda _u: None
    relogio.agendar(2.0, lambda: mundo.segurar_ps_create(VERMELHO))

    feito = central.mover(VERMELHO, QUARTO)

    assert mundo.onde_esta(rm.uniq(VERMELHO)) == QUARTO
    assert (feito.estado, feito.motivo) == (cr.ESPERANDO, cr.MOTIVO_SEM_CONFIRMACAO)


def test_o_teclado_de_baixo_consumo_esperando_tem_o_desenho_do_teclado(
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    _montar(a08_lista, monkeypatch)
    central = {"movimentos": [_esperando(TECLADO_LE, 2, e_controle=False, classe=None,
                                         icone="input-keyboard", modalias="", nome="")],
               "proposta": None}
    cena = _cena(a08_lista, _estado({VERMELHO: 0}, central=central))
    linha = _linha(a08_lista, cena, TECLADO_LE)
    assert "#rd-teclado" in linha and "#rd-ds" not in linha
    assert "PS + Create" not in linha
    assert "ponha o teclado para parear" in linha


@pytest.mark.parametrize("quantos", [2, 3, 4])
def test_a_lampada_aparece_sem_o_usuario_abrir_caixa_nenhuma(
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch, quantos: int
) -> None:
    from hefesto_dualsense4unix.integrations import plano_de_radio

    _montar(a08_lista, monkeypatch)
    onde = {c: 1 for c in QUATRO[:quantos]}
    planos = plano_de_radio.plano_por_adaptador(
        _estado(onde)["controllers"], adaptadores=ADAPTADORES_DA_TELA,
        listar=lambda _p: [], raiz="/nao/existe")
    ordem = plano_de_radio.ordem_de_redistribuicao(planos)
    assert ordem is not None
    estado = _estado(onde, central={"movimentos": [], "proposta": ordem.publicar()})
    cena = _cena(a08_lista, estado)

    destino = _id(ordem.destino)
    assert not cena["fechados"]
    cartao = a08_lista.html_do_lugar(next(lug for lug in cena["lugares"] if lug["id"] == destino),
                               cena)
    assert 'class="lampada"' in cartao
    dicas = a08_lista._html_das_dicas([], cena)
    assert f'data-destino="{destino}"' in dicas and ">Mover</button>" in dicas

    outro = _id(ADAPTADORES_DA_TELA[1])
    assert outro != destino
    if a08_lista.o_lugar_aberto(cena) == outro:
        a08_lista.abrir_adaptador(None, {"alvo": outro}, None)
    else:
        a08_lista.abrir_adaptador(None, {"alvo": outro}, None)
        a08_lista.abrir_adaptador(None, {"alvo": outro}, None)
    cena = _cena(a08_lista, estado)
    assert a08_lista.o_lugar_aberto(cena) == "" and outro in a08_lista.lugares_fechados(cena)
    cartao = a08_lista.html_do_lugar(next(lug for lug in cena["lugares"] if lug["id"] == destino),
                               cena)
    assert 'class="lampada"' in cartao


PAGINA_aprovado = onde.PUBLICADO / "08-conexoes.html"


VISTA = (1212, 809)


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


SALA_aprovado = r"""(function(){
  return JSON.stringify(Array.prototype.map.call(document.querySelectorAll('.radio .sala > .lugar'),
    function(l){ var r = l.getBoundingClientRect();
      return {aberto: l.classList.contains('aberto'), topo: r.top, fundo: r.bottom, esq: r.left,
              grupo: !!document.querySelector('.radio .ar-grupo[data-grupo="' + l.dataset.id + '"]')
                && document.querySelector('.radio .ar-grupo[data-grupo="' + l.dataset.id + '"]')
                   .getBoundingClientRect().height > 0}; }));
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
def lido() -> list:
    if not PAGINA_aprovado.exists():
        pytest.skip("a 08 não foi gerada")
    respostas = _no_webkit(PAGINA_aprovado, VISTA, [SECOES, ABRIR, POUSAR, ESTADO, REPINTAR, ESTADO, NO_VAO,
                                         GESTAO, DIAGNOSTICO, SEM_MOUSE, SOB_A_FONTE, SALA_aprovado, SETA,
                                         SETAS])
    return [json.loads(r) if isinstance(r, str) and r.startswith(("{", "[")) else r
            for r in [*respostas[1:], respostas[0]]]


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


def test_os_adaptadores_nascem_em_sanfona_um_sobre_o_outro(lido):
    sala = lido[10]
    assert len(sala) > 1
    assert [c["aberto"] for c in sala].count(True) == 1 and all(c["grupo"] for c in sala)
    for cima, baixo in itertools.pairwise(sala):
        assert baixo["topo"] >= cima["fundo"] and baixo["esq"] == cima["esq"]


def test_a_seta_abre_so_a_propria_caixa_e_fecha_as_outras(lido):
    segunda, primeira, nenhuma = ([c["aberto"] for c in sala] for sala in lido[11])
    n = len(segunda)
    assert segunda == [False, True] + [False] * (n - 2)
    assert primeira == [True] + [False] * (n - 1)
    assert nenhuma == [False] * n


AVISO = r"""(function(){
  var l = document.querySelector('.letreiro'), t = l.querySelector('.lt-trilho');
  var c = l.getBoundingClientRect(), p = t.querySelector('.cartao-dica').getBoundingClientRect();
  var a = t.getAnimations().filter(function(x){ return x.animationName === 'lt-corre'; })[0];
  return JSON.stringify({caixa: c.width, esq: p.left - c.left, dir: p.right - c.left,
                         dentro: Math.min(p.right, c.right) - Math.max(p.left, c.left),
                         largura: p.width, tempo: a ? a.currentTime : null});
})()"""


FECHAR_E_REABRIR = ("(function(){ document.getElementById('cx8-3').checked = true;"
                    " void document.querySelector('.letreiro').offsetWidth; return 'fechada'; })()")


def _na_entrada(fracao: float) -> str:
    return r"""(function(){
  var l = document.querySelector('.letreiro'), t = l.querySelector('.lt-trilho');
  var a = t.getAnimations().filter(function(x){ return x.animationName === 'lt-corre'; })[0];
  var dur = a.effect.getComputedTiming().duration;
  a.currentTime = dur * (parseFloat(getComputedStyle(t).paddingLeft) - FRACAO * l.clientWidth)
                  / t.offsetWidth;
  var campo = document.querySelector('[data-campo="dicas"]');
  window.__hef.pintar({mesa: {dicas: campo.innerHTML.replace('</h4>', '</h4> ')}});
  return 'repintou';
})()""".replace("FRACAO", str(fracao))


ENTRADAS = (0.6, 0.92)


@pytest.fixture(scope="module")
def avisos() -> list:
    if not PAGINA_aprovado.exists():
        pytest.skip("a 08 não foi gerada")
    passos = [AVISO, FECHAR_E_REABRIR, GESTAO, AVISO]
    for fracao in ENTRADAS:
        passos += [_na_entrada(fracao), AVISO]
    respostas = _no_webkit(PAGINA_aprovado, VISTA, passos)
    return [json.loads(r) if isinstance(r, str) and r.startswith("{") else r for r in respostas]


@pytest.mark.parametrize("vez", [0, 3], ids=["ao-abrir-a-aba", "ao-reabrir-a-gestao"])
def test_a_faixa_dos_avisos_nunca_nasce_vazia(avisos, vez):
    aviso = avisos[vez]
    assert aviso["dentro"] >= min(aviso["largura"], aviso["caixa"]) / 2


@pytest.mark.parametrize("i", range(len(ENTRADAS)), ids=["cabe", "ainda-entrando"])
def test_a_repintura_dos_avisos_segue_de_onde_estava(avisos, i):
    aviso = avisos[5 + 2 * i]
    assert aviso["esq"] >= (ENTRADAS[i] - 0.1) * aviso["caixa"]


SOB_O_MOUSE_SEGUE_O_MESMO_AVISO = "D-1912-O-LETREIRO-REDUZIDO-SEGUE-O-MESMO-AVISO-NA-REPINTURA"
A_PAUSA_E_GUARDADA_PELO_SCRIPT = "D-2012-A-PAUSA-DO-LETREIRO-E-GUARDADA-PELO-SCRIPT-E-NAO-PELO-HOVER"


LER = r"""function(){
  var l = document.querySelector('.letreiro'), t = l.querySelector('.lt-trilho');
  var cartoes = Array.prototype.slice.call(t.querySelectorAll(':scope > .cartao-dica'));
  var vez = cartoes.filter(function(c){ return getComputedStyle(c).visibility === 'visible'; });
  var relogios = t.getAnimations({subtree: true}).map(function(a){
    return {nome: a.animationName, tempo: a.currentTime, estado: a.playState}; });
  var andam = relogios.filter(function(r){
    return r.nome === 'lt-corre' || r.nome === 'lt-relogio' || r.nome.indexOf('lt-vez-') === 0; });
  var caixa = l.getBoundingClientRect(), meio = caixa.left + caixa.width / 2, onde = {}, no_meio = null;
  cartoes.forEach(function(c){
    var r = c.getBoundingClientRect();
    onde[c.getAttribute('data-dica-id')] = r.left - caixa.left;
    if(r.left <= meio && meio < r.right) no_meio = c.getAttribute('data-dica-id');
  });
  return {t: performance.now(), onde: onde, no_meio: no_meio, n: cartoes.length,
    parado: andam.length > 0 && andam.every(function(r){ return r.estado === 'paused'; }),
    vez: vez.map(function(c){ return c.getAttribute('data-dica-id'); }), relogios: relogios,
    reduzido: matchMedia('(prefers-reduced-motion: reduce)').matches};
}"""

LER_O_LETREIRO = "JSON.stringify((" + LER + ")())"

SEM_O_HOVER = r"""(function(){
  var tirou = 0;
  function varrer(regras){
    for(var i = regras.length - 1; i >= 0; i--){
      var r = regras[i];
      if(r.cssRules && !r.selectorText){ varrer(r.cssRules); continue; }
      if(!r.selectorText || r.selectorText.indexOf('.letreiro:hover') < 0) continue;
      var resto = r.selectorText.split(',').filter(function(s){ return s.indexOf(':hover') < 0; });
      tirou++;
      if(resto.length) r.selectorText = resto.join(','); else r.parentRule
        ? r.parentRule.deleteRule(i) : r.parentStyleSheet.deleteRule(i);
    }
  }
  Array.prototype.forEach.call(document.styleSheets, function(f){ varrer(f.cssRules); });
  return String(tirou);
})()"""

ONDE_POR_O_MOUSE = r"""(function(nome){
  var l = document.querySelector('.letreiro');
  l.scrollIntoView({block: 'center'});
  var c = l.getBoundingClientRect(), y = c.top + c.height / 2;
  if(nome === 'botao'){
    var b = Array.prototype.filter.call(l.querySelectorAll('.cd-botao'), function(e){
      var r = e.getBoundingClientRect();
      return r.width && r.left >= c.left && r.right <= c.right && getComputedStyle(e).visibility === 'visible';
    })[0];
    if(b){ var r = b.getBoundingClientRect(); return JSON.stringify([r.left + r.width / 2, y]); }
  }
  if(nome === 'vao'){
    for(var x = c.left + 3; x < c.right - 3; x += 3){
      var e = document.elementFromPoint(x, y);
      if(e && l.contains(e) && !e.closest('.cartao-dica')) return JSON.stringify([x, y]);
    }
    return JSON.stringify([c.left + 3, y]);
  }
  return JSON.stringify([c.left + c.width / 2, y]);
})('%s')"""

REPINTAR_OS_AVISOS = r"""(function(vez){
  var campo = document.querySelector('[data-campo="dicas"]');
  var base = window.__avisos = window.__avisos || campo.innerHTML;
  var molde = document.createElement('template');
  molde.innerHTML = base;
  var l = molde.content.querySelector('.letreiro'), t = l.querySelector('.lt-trilho');
  var cs = Array.prototype.slice.call(t.children);
  l.removeAttribute('data-lt-parado');
  if(vez === 1) cs[1].querySelector('h4 .t').textContent += ' de novo, mais perto';
  if(vez === 2){ t.removeChild(cs[3]); cs = cs.slice(0, 3); }
  if(vez === 3){ t.appendChild(cs[0]); cs = cs.slice(1).concat([cs[0]]); }
  cs.forEach(function(c, i){ c.style.setProperty('--lt-i', i); });
  l.className = 'letreiro lt-n' + cs.length;
  l.style.setProperty('--lt-n', cs.length);
  l.style.setProperty('--lt-dur', [43, 46, 35, 41][vez] + 's');
  var ler = LER, fim = performance.now() + 900, calados = ['pointerover', 'pointermove', 'pointerout',
    'pointerenter', 'pointerleave', 'mouseover', 'mousemove', 'mouseout', 'mouseenter', 'mouseleave'];
  function calar(ev){ ev.stopImmediatePropagation(); }
  calados.forEach(function(n){ window.addEventListener(n, calar, true); });
  window.__amostras = [];
  function amostrar(){
    window.__amostras.push(ler());
    if(performance.now() < fim) requestAnimationFrame(amostrar);
    else calados.forEach(function(n){ window.removeEventListener(n, calar, true); });
  }
  window.__hef.pintar({mesa: {dicas: molde.innerHTML}});
  requestAnimationFrame(amostrar);
  return 'repintou';
})(%d)""".replace("LER", LER, 1)

PONTOS_SOB_O_MOUSE = ("meio", "botao", "vao")
REPINTURAS_EM_CADA_PONTO = (1, 3, 2, 1, 3)


def _o_letreiro_sob_o_mouse(reduzido: bool) -> list[dict]:
    exigir_gi_real("abre a aba 8 num WebKit e passa o mouse de verdade sobre o letreiro")
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import Gdk, GLib, Gtk, WebKit2

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")
    from hefesto_dualsense4unix.interface import hefesto_vivo

    ajuste = Gtk.Settings.get_default()
    animava = ajuste.get_property("gtk-enable-animations")
    ajuste.set_property("gtk-enable-animations", not reduzido)
    view, janela = WebKit2.WebView(), Gtk.OffscreenWindow()
    janela.set_default_size(*VISTA)
    view.set_size_request(*VISTA)
    janela.add(view)
    janela.show_all()
    lidos: list[dict] = []
    tirados: list[int] = []
    passos: list[tuple[str, Any]] = [
        ("js", hefesto_vivo.BOOTSTRAP), ("esperar", 1500), ("js", GESTAO), ("esperar", 400),
        ("sem-hover", None)]
    for ponto in PONTOS_SOB_O_MOUSE:
        passos += [("mouse", ponto), ("esperar", 300), ("ler", (ponto, "parado"))]
        for vez in REPINTURAS_EM_CADA_PONTO:
            passos += [("js", REPINTAR_OS_AVISOS % vez), ("esperar", 1000),
                       ("amostras", (ponto, f"repintura-{vez}"))]
    passos += [("mouse", "fora"), ("esperar", 700), ("ler", ("fora", "fora")),
               ("mouse", "meio"), ("esperar", 300), ("ler", ("volta", "parado")),
               ("sair", None), ("esperar", 500), ("ler", ("janela", "saiu")),
               ("js", REPINTAR_OS_AVISOS % 1), ("esperar", 1000), ("amostras", ("janela", "repintura-1"))]
    ultimo: list[float] = []

    def mouse(x: float, y: float, tipos: tuple[Any, ...] = ()) -> None:
        ultimo[:] = [x, y]
        ponteiro = Gdk.Display.get_default().get_default_seat().get_pointer()
        for tipo in tipos or (Gdk.EventType.ENTER_NOTIFY, Gdk.EventType.MOTION_NOTIFY):
            ev = Gdk.Event.new(tipo)
            campo = ev.motion if tipo == Gdk.EventType.MOTION_NOTIFY else ev.crossing
            campo.window, campo.send_event = view.get_window(), 1
            campo.x, campo.y, campo.x_root, campo.y_root = x, y, x, y
            campo.time = Gdk.CURRENT_TIME
            ev.set_device(ponteiro)
            view.event(ev)

    def js(codigo: str, depois: Any) -> None:
        def respondeu(v: Any, res: Any, _u: Any = None) -> None:
            depois(v.evaluate_javascript_finish(res).to_string())
        view.evaluate_javascript(codigo, -1, None, None, None, respondeu, None)

    def guardar(r: str, ponto: str, quando: str) -> None:
        lido = json.loads(r)
        for x in lido if isinstance(lido, list) else [lido]:
            lidos.append({**x, "ponto": ponto, "quando": quando})
        seguinte()

    def pousar(r: str) -> None:
        mouse(*json.loads(r))
        GLib.idle_add(seguinte)

    def seguinte(*_a: Any) -> bool:
        if not passos:
            Gtk.main_quit()
            return False
        tipo, arg = passos.pop(0)
        if tipo == "esperar":
            GLib.timeout_add(arg, seguinte)
        elif tipo == "js":
            js(arg, seguinte)
        elif tipo == "sem-hover":
            js(SEM_O_HOVER, lambda r: (tirados.append(int(r)), seguinte()))
        elif tipo == "ler":
            js(LER_O_LETREIRO, lambda r, a=arg: guardar(r, *a))
        elif tipo == "amostras":
            js("JSON.stringify(window.__amostras)", lambda r, a=arg: guardar(r, *a))
        elif tipo == "sair":
            mouse(-2.0, ultimo[1], tipos=(Gdk.EventType.LEAVE_NOTIFY,))
            GLib.idle_add(seguinte)
        elif arg == "fora":
            mouse(4.0, 4.0)
            GLib.idle_add(seguinte)
        else:
            js(ONDE_POR_O_MOUSE % arg, pousar)
        return False

    def carregou(_v: Any, evento: Any) -> None:
        if evento == WebKit2.LoadEvent.FINISHED:
            GLib.idle_add(seguinte)

    view.connect("load-changed", carregou)
    teto: list[int] = []

    def estourou() -> bool:
        teto.clear()
        Gtk.main_quit()
        return False

    teto.append(GLib.timeout_add(90_000, estourou))
    view.load_uri(PAGINA_aprovado.as_uri())
    try:
        Gtk.main()
    finally:
        for fonte in teto:
            GLib.source_remove(fonte)
        janela.destroy()
        ajuste.set_property("gtk-enable-animations", animava)
    assert not passos, f"a medida parou no meio, faltando {passos[:1]}"
    assert tirados and tirados[0] >= 1 + reduzido, "o :hover do letreiro não foi tirado da folha"
    return lidos


def _parado_sob_o_mouse_no_tempo(lidos: list[dict], reduzido: bool) -> tuple[list[dict], dict]:
    parados = [p for p in lidos if p["ponto"] in PONTOS_SOB_O_MOUSE]
    saiu = next(p for p in lidos if p["ponto"] == "fora")
    assert all(p["reduzido"] == reduzido for p in lidos)
    soltos = [(p["ponto"], p["quando"], round(p["t"])) for p in parados if not p["parado"]]
    assert not soltos, (
        f"o letreiro andou sob o mouse parado, sem o :hover ({A_PAUSA_E_GUARDADA_PELO_SCRIPT}): "
        f"{soltos[:6]} de {len(parados)} quadros")
    for ponto in PONTOS_SOB_O_MOUSE:
        quadros = [p for p in parados if p["ponto"] == ponto]
        repintados = {p["quando"] for p in quadros if p["quando"].startswith("repintura-")}
        assert len(repintados) >= 3 and len(quadros) >= 5 * len(REPINTURAS_EM_CADA_PONTO), (
            f"no ponto {ponto}: {len(quadros)} quadros em {sorted(repintados)}")
        assert quadros[-1]["t"] - quadros[0]["t"] > 4000, f"no ponto {ponto} a medida durou pouco"
    assert {p["n"] for p in parados} >= {3, 4}, "as repinturas não trocaram o número de avisos"
    assert not saiu["parado"], "o letreiro não voltou a andar depois que o mouse saiu"
    voltou = [p for p in lidos if p["ponto"] == "volta"]
    assert voltou and all(p["parado"] for p in voltou), "o mouse voltou e o letreiro não parou"
    fora_da_janela = [(p["quando"], round(p["t"])) for p in lidos if p["ponto"] == "janela" and p["parado"]]
    assert len([p for p in lidos if p["ponto"] == "janela"]) > 5 and not fora_da_janela, (
        f"o mouse saiu da janela e o letreiro seguiu parado: {fora_da_janela[:6]}")
    return parados, saiu


def test_o_letreiro_fica_parado_sob_o_mouse_nas_repinturas_e_segue_quando_ele_sai():
    if not PAGINA_aprovado.exists():
        pytest.skip("a 08 não foi gerada")
    parados, saiu = _parado_sob_o_mouse_no_tempo(_o_letreiro_sob_o_mouse(reduzido=False), False)
    pulos = [(d["ponto"], d["quando"], a["no_meio"], a["onde"][a["no_meio"]], d["onde"][a["no_meio"]])
             for a, d in itertools.pairwise(parados)
             if a["no_meio"] in d["onde"] and a["ponto"] == d["ponto"]
             and abs(d["onde"][a["no_meio"]] - a["onde"][a["no_meio"]]) >= 1.5]
    assert not pulos, f"a repintura moveu o aviso sob o mouse: {pulos[:4]}"
    ultimo = parados[-1]["no_meio"]
    assert ultimo and ultimo in saiu["onde"]
    assert saiu["onde"][ultimo] < parados[-1]["onde"][ultimo] - 15, (
        "o letreiro não seguiu depois que o mouse saiu")


def test_no_movimento_reduzido_o_aviso_da_vez_fica_sob_o_mouse_nas_repinturas():
    if not PAGINA_aprovado.exists():
        pytest.skip("a 08 não foi gerada")
    parados, saiu = _parado_sob_o_mouse_no_tempo(_o_letreiro_sob_o_mouse(reduzido=True), True)
    assert all(len(p["vez"]) == 1 for p in parados)
    trocas = [(d["ponto"], d["quando"], a["vez"], d["vez"]) for a, d in itertools.pairwise(parados)
              if a["vez"][0] in d["onde"] and d["vez"] != a["vez"]]
    assert not trocas, (
        f"a repintura trocou o aviso sob o mouse ({SOB_O_MOUSE_SEGUE_O_MESMO_AVISO}): {trocas[:4]}")
    vezes = [r for r in saiu["relogios"] if r["nome"].startswith("lt-vez-")]
    assert vezes and all(r["estado"] == "running" for r in vezes)
    assert min(r["tempo"] for r in vezes) > max(
        r["tempo"] for r in parados[-1]["relogios"] if r["nome"].startswith("lt-vez-"))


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


def _o_controle_da_tarde(ponte: str | None, sem_ponte: str = SEM_PONTE) -> dict:
    return {"id": "aa:bb:cc:00:00:c1", "tipo": "controle", "lugar": "L1", "nome": "Azul",
            "rotulo": "Player 1", "cor": "#7eb8d4", "mic": True, "ponte": ponte,
            "haptica_no_ar": ponte is not None, "pede_ponte": True, "sem_ponte": sem_ponte,
            "alem": False, "esperando": False, "fixo": False, "luz": True, "hz_mov": 250.0,
            "hz_voz": 100.0, "sinal": -40}


def _a_cena_da_tarde(ponte: str | None, sem_ponte: str = SEM_PONTE) -> dict:
    return {"lugares": [{"id": "L1", "nome": "Esquerda"}],
            "aparelhos": [_o_controle_da_tarde(ponte, sem_ponte)], "evitados": [],
            "canais_medidos": {"L1": True}, "vizinhos": [], "wifi": [], "portas": [],
            "procurando": a08_aprovado.PROCURAR_DESLIGADO}


def test_o_controle_sem_ponte_ocupa_a_vaga_a_espera_e_diz_por_que():
    cena = _a_cena_da_tarde(None)
    lugar = a08_aprovado.html_do_lugar(cena["lugares"][0], cena)
    assert re.search(r'<i class="aguarda" style="--p:#7eb8d4">', lugar)
    assert "jogo" not in a08_aprovado.fala_da_lotacao(cena["lugares"][0], cena)
    assert re.search(r'class="coluna som off aguarda"[^>]*title="[^"]*Nada tocando neste controle agora', lugar)
    assert "ar-ponte" not in a08_aprovado.html_dos_canais(cena)


FRASE_DO_CABECALHO = re.compile(
    r"Leva \d+ com som e vibração|Quem pesa aqui|à espera do jogo|Entrada \d|Dentro da máquina"
    r"|porta-do-lugar|class=\"leva|onda-detalhe")


def _topos(html: str) -> list[str]:
    return re.findall(r'<div class="lugar-topo".*?(?=<div class="aparelhos")', html, re.S)


def test_o_cabecalho_do_adaptador_fica_sem_texto_nem_detalhe():
    from hefesto_dualsense4unix.interface import aba08

    desenho = aba08.CENA_DO_RADIO
    assert any(lug.get("entrada") for lug in desenho["lugares"])
    assert desenho.get("storm")
    cenas = (_a_cena_da_tarde(None), desenho)
    topos = [t for c in cenas for t in _topos(a08_aprovado.html_da_sala(c))]
    assert len(topos) == sum(len(c["lugares"]) for c in cenas)
    for topo in topos:
        assert not FRASE_DO_CABECALHO.search(topo)
        assert 'class="lugar-nome' in topo and 'class="lotacao' in topo
    for lug in desenho["lugares"]:
        assert "jogo" not in a08_aprovado.fala_da_lotacao(lug, desenho)
    if not PAGINA_aprovado.exists():
        pytest.skip("a página 08 não foi gerada")
    pagina = PAGINA_aprovado.read_text(encoding="utf-8")
    assert _topos(pagina)
    for topo in _topos(pagina):
        assert not FRASE_DO_CABECALHO.search(topo)
    assert ".leva" not in pagina and "porta-do-lugar" not in pagina


def test_o_porque_da_ponte_sai_escapado_no_titulo_da_coluna_e_do_mapa():
    cena = _a_cena_da_tarde(None, '"><img src=x onerror=alert(1)>')
    lugar = a08_aprovado.html_do_lugar(cena["lugares"][0], cena)
    mapa = a08_aprovado.html_dos_canais(cena)
    assert "<img" not in lugar and "<img" not in mapa
    assert lugar.count("&quot;&gt;&lt;img src=x onerror=alert(1)&gt;") == 2


def test_a_ponte_que_espera_o_ar_do_adaptador_nao_diz_nada_na_coluna():
    cena = _a_cena_da_tarde(None, "")
    cena["aparelhos"][0]["sem_ar"] = True
    lugar = a08_aprovado.html_do_lugar(cena["lugares"][0], cena)
    for coluna, rotulo in (("som", "Som"), ("vibra", "Vibração")):
        achado = re.search(rf'class="coluna {coluna} off aguarda"[^>]*title="([^"]*)"', lugar)
        assert achado
        assert achado.group(1) == rotulo
    assert "Nada tocando" not in lugar and "já tem" not in lugar
    assert "pergunta-molde" not in a08_aprovado.html_da_sala(cena)


def test_com_a_ponte_de_pe_as_colunas_acendem_e_o_mapa_do_ar_fica_sem_icones():
    cena = _a_cena_da_tarde("som")
    lugar = a08_aprovado.html_do_lugar(cena["lugares"][0], cena)
    assert "ar-ponte" not in a08_aprovado.html_dos_canais(cena)
    assert '<i class="aguarda"' not in lugar and 'class="coluna som"' in lugar


def test_a_vaga_parada_diz_zero_e_nada_tocando_e_a_de_pe_mostra_os_quadros_por_segundo():
    from hefesto_dualsense4unix.daemon.subsystems.alto_falante import AltoFalanteSubsystem

    motivo = AltoFalanteSubsystem._motivo_da_ponte_ociosa("aa:bb:cc:00:00:c1", object(), False)
    assert motivo == SEM_PONTE and "jogo" not in motivo
    assert a08_aprovado.por_que_sem_ponte({}) == "Nada tocando neste controle agora"
    parada = _a_cena_da_tarde(None, motivo)
    campos = a08_aprovado.campos_da_secao(parada)
    assert (campos["hz-som"], campos["hz-vibra"]) == (["0 Hz"], ["0 Hz"])
    lugar = a08_aprovado.html_do_lugar(parada["lugares"][0], parada, com_hz=True)
    for coluna in ("som", "vibra"):
        assert re.search(rf'class="coluna {coluna} off aguarda"[^>]*'
                         rf'title="[^"]*: Nada tocando neste controle agora"[^>]*>.*?'
                         rf'<span class="hz"[^>]*>0 Hz</span>', lugar)
    de_pe = _a_cena_da_tarde("som")
    de_pe["aparelhos"][0].update(hz_ponte=77.6, ponte_cedendo=False)
    campos = a08_aprovado.campos_da_secao(de_pe)
    assert (campos["hz-som"], campos["hz-vibra"]) == (["78 Hz"], ["78 Hz"])


def test_nenhuma_regra_do_radio_pinta_de_vermelho():
    from hefesto_dualsense4unix.interface import aba08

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


def cena_procurando_com_seis(adaptadores: int) -> dict:
    from hefesto_dualsense4unix.interface import aba08

    base = aba08.CENA_CRUA_DO_RADIO
    lugares = [{**base["lugares"][0], "id": f"L{i + 1}", "lugar": f"L{i + 1}"} for i in range(adaptadores)]
    lugares[0]["conectando"] = True
    perto = [{"id": f"aa:bb:cc:00:01:{i:02x}", "adaptador": "L1", "nome": nome, "tipo": "outro",
              "desenho": desenho, "forca": -50 - 5 * i, "conhecido": False}
             for i, (nome, desenho) in enumerate(SEIS_DE_PERTO)]
    return {**base, "lugares": lugares, "aparelhos": [], "proposta": None, "enlaces": {},
            "evitados": [], "canais_medidos": {lug["id"]: True for lug in lugares}, "perto": perto,
            "procurando": a08_aprovado.PROCURAR_LIGADO, "aberto": "L1", "destino_do_conectar": "L1"}


@pytest.mark.parametrize("vista", [VISTA, (950, 809)], ids=["1212", "950"])
@pytest.mark.parametrize("adaptadores", [1, 2, 3])
def test_com_o_conectar_aberto_so_a_lista_rola_e_o_procurar_fica_ao_lado_do_segure(adaptadores, vista):
    if not PAGINA_aprovado.exists():
        pytest.skip("a 08 não foi gerada")
    campos = {k: v for k, v in a08_aprovado.campos_da_secao(cena_procurando_com_seis(adaptadores)).items()
              if isinstance(v, (str, list))}
    passo = f"(function(){{ ({APLICAR})({json.dumps(campos)}); return {O_PAINEL_COM_A_LISTA}; }})()"
    lido = _no_webkit(PAGINA_aprovado, vista, [passo])[0]
    lido = json.loads(lido) if isinstance(lido, str) else lido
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


@pytest.mark.parametrize("vista", [VISTA, (950, 809)], ids=["1212", "950"])
def test_os_quatro_botoes_do_procurar_cabem_numa_linha_so(vista):
    if not PAGINA_aprovado.exists():
        pytest.skip("a 08 não foi gerada")
    campos = {k: v for k, v in a08_aprovado.campos_da_secao(cena_procurando_com_seis(2)).items()
              if isinstance(v, (str, list))}
    passo = f"(function(){{ ({APLICAR})({json.dumps(campos)}); return {OS_QUATRO_BOTOES}; }})()"
    lido = _no_webkit(PAGINA_aprovado, vista, [passo])[0]
    botoes = json.loads(lido) if isinstance(lido, str) else lido
    assert len(botoes) == 4
    assert max(b["meio"] for b in botoes) - min(b["meio"] for b in botoes) < 4
    assert all(b["dentro"] and b["inteiro"] for b in botoes)
    assert [b["esquerda"] for b in botoes] == sorted(b["esquerda"] for b in botoes)


def _a_linha_do_wifi(mhz: int, largura: int) -> str:
    cena = cena_procurando_com_seis(1)
    cena["wifi"] = [{"no": "", "mhz": mhz, "largura": largura, "chave": "pci:0000:03:00.0"}]
    canais = a08_aprovado.html_dos_canais(cena)
    pedacos = [p for p in canais.split('<div class="ar-linha"') if p.startswith(' data-id="wifi-pci-0000-03-00-0"')]
    assert len(pedacos) == 1
    return pedacos[0]


def test_na_rede_de_5_ghz_a_linha_do_wifi_pinta_a_rede_na_faixa_dela():
    linha = _a_linha_do_wifi(5180, 80)
    faixa = linha.split('<div class="ar-faixa')[1].split("</div>")[0]
    assert faixa.startswith(' banda" data-banda="5 GHz"')
    pintadas = re.findall(r'<i class="b" title="([^"]*)"', faixa)
    assert len(pintadas) == 8 and all(t.startswith("5 GHz · canal 36 · ") for t in pintadas)
    assert pintadas[0].endswith("5170 MHz") and pintadas[-1].endswith("5240 MHz")
    assert faixa.count("<i ") == a08_aprovado.CANAIS_DO_BT
    assert f'<p class="od-banda">{a08_aprovado.fala_fora_do_2_4("5 GHz")}</p>' in linha


def test_na_rede_de_2_4_ghz_a_linha_do_wifi_pinta_so_a_rede_no_ar_do_controle():
    linha = _a_linha_do_wifi(2437, 20)
    faixa = linha.split('<div class="ar-faixa')[1].split("</div>")[0]
    assert 'data-banda' not in faixa and "od-banda" not in linha
    assert len(re.findall(r'<i class="b"', faixa)) == 21


def test_a_linha_do_wifi_nao_pinta_rede_vizinha():
    from hefesto_dualsense4unix.integrations import faixa_do_wifi

    assert "vizinhas" not in {f.name for f in dataclasses.fields(faixa_do_wifi.RedeSemFio)}
    cena = cena_procurando_com_seis(1)
    cena["wifi"] = [{"no": "", "mhz": 5180, "largura": 80, "chave": "pci:0000:03:00.0",
                     "vizinhas": [{"mhz": 2412, "largura": 20}]}]
    linha = a08_aprovado.html_dos_canais(cena)
    assert '<i class="v"' not in linha and "vizinha" not in linha


def test_os_radios_de_fora_tem_secao_propria_e_cada_bloco_o_trilho_da_cor_do_grupo():
    from hefesto_dualsense4unix.interface import aba08

    cena = cena_procurando_com_seis(1)
    cena["wifi"] = [{"no": "", "mhz": 5180, "largura": 80, "chave": "pci:0000:03:00.0"}]
    canais = a08_aprovado.html_dos_canais(cena)
    blocos = re.findall(r'<div class="(ar-grupo|ar-do)([^"]*)"', canais)
    assert blocos[-2:] == [("ar-grupo", f" cor-{a08_aprovado.COR_DAS_OUTRAS_CONEXOES}"),
                           ("ar-do", f" outros cor-{a08_aprovado.COR_DAS_OUTRAS_CONEXOES}")]
    assert f"<b>{a08_aprovado.OUTRAS_CONEXOES}</b>" in canais.split('class="ar-do outros')[0].rsplit("ar-grupo", 1)[1]
    assert all(" cor-" in classe for tipo, classe in blocos if tipo == "ar-do")
    assert len({classe for tipo, classe in blocos if tipo == "ar-do"}) == len([b for b in blocos if b[0] == "ar-do"])
    assert a08_aprovado.COR_DAS_OUTRAS_CONEXOES not in (*a08_aprovado.CORES_DOS_ADAPTADORES,
                                                       a08_aprovado.COR_DO_QUINTO_EM_DIANTE)
    css = re.sub(r"\s+", "", aba08.CSS_DA_SECAO_DO_RADIO)
    assert ".radio.ar-do{border-left:2pxsolidvar(--cor-do-grupo" in css
    assert "dashed" not in css.split(".radio.ar-grupo{")[1].split("}")[0]


def _o_diario_com_quedas(instantes: list[float]) -> str:
    nasceu = "usb 1-6: New USB device found, idVendor=2357, idProduct=012d, bcdDevice= 2.10"
    linhas = [f"[    1.000000] nucleo kernel: {nasceu}"]
    for t in instantes:
        linhas.append(f"[{t:12.6f}] nucleo kernel: usb 1-6: USB disconnect, device number 5")
        linhas.append(f"[{t + 2:12.6f}] nucleo kernel: {nasceu}")
    return "\n".join(linhas)


def test_o_wifi_caindo_olha_as_ultimas_24_horas_e_diz_a_ultima():
    from hefesto_dualsense4unix.integrations import dicas_da_conexao, queda_do_wifi

    hora, chave = 3600.0, "usb:2357:012d"
    agora = 40 * hora
    de_ontem = [hora + 70.0 * i for i in range(24)]
    assert queda_do_wifi.quedas_do_diario(_o_diario_com_quedas(de_ontem), agora) == {}
    de_hoje = [agora - 5 * hora, agora - 3 * hora, agora - hora]
    contadas = queda_do_wifi.quedas_do_diario(_o_diario_com_quedas(de_ontem + de_hoje), agora)[chave]
    assert (contadas.n, contadas.ultima_min) == (3, 60)
    cena = cena_procurando_com_seis(1)
    cena["wifi"] = a08_aprovado._o_wifi_com_as_quedas(
        [{"no": "", "mhz": 5180, "largura": 80, "chave": chave}], {chave: contadas})
    dica, = a08_aprovado._a_dica_do_wifi(cena)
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
    faixa = a08_aprovado.html_do_agora_das_extensoes(O_AGORA_DA_EXTENSAO)
    assert "Starlight Blue" not in faixa and "Nova Pink" not in faixa
    assert "Lâmpada de mentira" in faixa
    hapticas = a08_aprovado.hapticas_por_jogador(O_AGORA_DA_EXTENSAO)
    assert hapticas == {1: True, 2: False}
    c, eu = {"transport": "bt", "battery_pct": 80}, {"jogador": 1}
    selos = {n: a08_aprovado.selos_do_cartao(c, eu, {}, None, haptica=hapticas.get(n)) for n in (1, 2, 3)}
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
                         r'<use href="#rd-vibra"/>', a08_aprovado.selos_do_cartao(ligada, eu, {}, None))
        for apagada in ({**ligada, "haptica_pct": 0}, {**ligada, "haptica_alcanca": False},
                        {"transport": via, "battery_pct": 80}):
            assert "Háptica" not in a08_aprovado.selos_do_cartao(apagada, eu, {}, None)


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
    if not PAGINA_aprovado.exists():
        pytest.skip("a 08 não foi gerada")
    lido = _no_webkit(PAGINA_aprovado, VISTA, [O_CONECTAR_ABERTO])[0]
    medida = json.loads(lido) if isinstance(lido, str) else lido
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
    from hefesto_dualsense4unix.interface import aba08

    eu = {"jogador": 1}
    for via in ("usb", "bt"):
        lido = a08_aprovado.selos_do_cartao({"transport": via, "battery_pct": 65}, eu, {}, None)
        assert re.search(r'<span class="gc-selo on com-numero"[^>]*data-dica="Bateria: 65%"><svg'
                         r'.*?</svg><span class="gc-pct">65%</span></span>', lido)
        sem = a08_aprovado.selos_do_cartao({"transport": via, "battery_pct": None}, eu, {}, None)
        assert 'gc-pct' not in sem and a08_aprovado.TRAVESSAO_DA_LINHA not in sem
        assert 'class="gc-selo" role="img" aria-label="Bateria: sem leitura"' in sem
    for c in aba08.MESA:
        if c.get("conectado", True):
            bat = aba08.DA_CONTROLES[c["pref"]]["bat"]
            assert f'<span class="gc-pct">{bat}%</span>' in aba08._selos_da_cena(c)


def test_o_desenho_da_bateria_enche_na_proporcao_do_valor_e_avisa_quando_esta_baixa():
    eu = {"jogador": 1}
    larguras = {}
    for carga in (15, 19, 20, 65, 100):
        lido = a08_aprovado.selos_do_cartao({"transport": "bt", "battery_pct": carga}, eu, {}, None)
        selo = re.search(r'<span class="(gc-selo[^"]*)"[^>]*data-dica="Bateria: [^"]*">(.*?)</svg>', lido)
        assert selo
        miolo = re.search(r'<rect class="gc-carga"[^>]* width="([\d.]+)"', selo.group(2))
        assert miolo
        larguras[carga] = float(miolo.group(1))
        assert (" baixa" in selo.group(1)) == (carga < a08_aprovado.BATERIA_BAIXA)
    for carga, largura in larguras.items():
        assert abs(largura - a08_aprovado.MIOLO_DA_BATERIA * carga / 100) < 0.06
    assert larguras[15] < larguras[65] < larguras[100]
    sem = a08_aprovado.selos_do_cartao({"transport": "bt", "battery_pct": None}, eu, {}, None)
    assert "gc-carga" not in sem and " baixa" not in sem
    visto = re.search(r'data-dica="Visto como: [^"]*">(.*?)</svg>', sem).group(1)
    assert '<rect x="3" y="4.5" width="18" height="12"' in visto


@pytest.mark.parametrize("vista", [VISTA, (950, 809)], ids=["1212", "950"])
def test_o_numero_da_bateria_cabe_no_cartao_numa_linha_so_com_a_cor_do_icone(vista):
    if not PAGINA_aprovado.exists():
        pytest.skip("a 08 não foi gerada")
    pior = a08_aprovado.selos_do_cartao({"transport": "bt", "battery_pct": 100}, {"jogador": 1}, {}, None,
                               haptica=True)
    lido = _no_webkit(PAGINA_aprovado, vista, [f"({A_BATERIA_NO_CARTAO})({json.dumps(pior)})"])[0]
    cartoes = json.loads(lido) if isinstance(lido, str) else lido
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


@pytest.mark.parametrize("vista", [VISTA, (950, 809)], ids=["1212", "950"])
def test_a_legenda_do_mapa_fica_a_esquerda_do_equilibrar_do_tamanho_dele(vista):
    if not PAGINA_aprovado.exists():
        pytest.skip("a 08 não foi gerada")
    lido = _no_webkit(PAGINA_aprovado, vista, [A_LEGENDA_NA_FILA])[0]
    lido = json.loads(lido) if isinstance(lido, str) else lido
    assert lido["na_fila"] and lido["linhas_da_legenda"] == 0
    chip, eq, cx = lido["chip"], lido["eq"], lido["cx"]
    assert chip["d"] <= eq["x"] and abs(chip["y"] - eq["y"]) < 1
    assert abs(chip["a"] - eq["a"]) < 1 and abs(chip["l"] - eq["l"]) < 1 and abs(eq["l"] - cx["l"]) < 1
    assert (lido["antes"], lido["depois"]) == ("false", "true")


O_LETREIRO = r"""(function(){
  var l = document.querySelector('.dicas .letreiro'), d = l.closest('.dicas');
  var r = l.getBoundingClientRect(), botoes = l.querySelectorAll('.cd-botao');
  var dentro = Array.prototype.every.call(botoes, function(b){
    var q = b.getBoundingClientRect(); return q.top >= r.top && q.bottom <= r.bottom; });
  return JSON.stringify({altura: r.height, vao: parseFloat(getComputedStyle(d).marginBottom),
    botoes: botoes.length, dentro: dentro, borda: getComputedStyle(l).borderTopColor});
})()"""


@pytest.mark.parametrize("vista", [VISTA, (950, 809)], ids=["1212", "950"])
def test_o_letreiro_do_pedido_e_baixo_e_os_botoes_cabem_nele(vista):
    if not PAGINA_aprovado.exists():
        pytest.skip("a 08 não foi gerada")
    lido = _no_webkit(PAGINA_aprovado, vista, [O_LETREIRO])[0]
    lido = json.loads(lido) if isinstance(lido, str) else lido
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


def cena_com_quatro_no_aberto() -> dict:
    from hefesto_dualsense4unix.interface import aba08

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


@pytest.mark.parametrize("teto, conta", [(1, "1 controle"), (2, "2 controles")])
def test_a_pergunta_do_adaptador_cheio_conta_os_controles_como_o_governador(teto, conta):
    from hefesto_dualsense4unix.integrations.radio_da_mesa import quantos_com_som
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as cx

    cena = {**cena_com_quatro_no_aberto(), "teto_publicado": {"L1": teto, "L2": teto}}
    pedido = {"uniq": cena["aparelhos"][0]["id"], "lugar": "L2", "tipo": "som"}
    frase = f"{conta} com som ou vibração"
    assert quantos_com_som(teto) == frase
    com_vaga = cx._moldes_de_pergunta({**cena, "pedido": {**pedido, "vagas": ["L1"]}})
    sem_vaga = cx._moldes_de_pergunta({**cena, "pedido": {**pedido, "vagas": []}})
    assert f"já tem {frase}.<br>Mover" in com_vaga
    assert f"Todas as entradas já têm {frase}.<br>Ligar" in sem_vaga


def test_com_o_letreiro_e_o_adaptador_cheio_so_a_lista_dele_rola_e_o_miolo_cabe():
    if not PAGINA_aprovado.exists():
        pytest.skip("a 08 não foi gerada")
    campos = {k: v for k, v in a08_aprovado.campos_da_secao(cena_com_quatro_no_aberto()).items()
              if isinstance(v, (str, list))}
    passo = f"(function(){{ ({APLICAR})({json.dumps(campos)}); return 1; }})()"
    lido = _no_webkit(PAGINA_aprovado, VISTA, [passo, "1", A_LISTA_ABERTA])[-1]
    lido = json.loads(lido) if isinstance(lido, str) else lido
    assert lido["letreiro"] and lido["linhas"] == 4
    assert lido["miolo_pede"] <= lido["miolo_tem"] + 1
    assert lido["lista_pede"] > lido["lista_tem"] and lido["primeira_inteira"]
    assert 0 < lido["barra"] <= 8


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


@pytest.mark.parametrize("vista", [VISTA, (950, 809)], ids=["1212", "950"])
@pytest.mark.parametrize("haptica", [True, None], ids=["seis", "cinco"])
def test_os_icones_do_cartao_ocupam_a_largura_da_linha_sem_mudar_a_altura(vista, haptica):
    if not PAGINA_aprovado.exists():
        pytest.skip("a 08 não foi gerada")
    for bateria in (100, None):
        selos = a08_aprovado.selos_do_cartao({"transport": "bt", "battery_pct": bateria}, {"jogador": 1}, {}, None,
                                    haptica=haptica)
        lido = _no_webkit(PAGINA_aprovado, vista, [f"({A_FILA_NA_LARGURA})({json.dumps(selos)})"])[0]
        cartoes = json.loads(lido) if isinstance(lido, str) else lido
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
                assert c["pct_ao_lado"] and abs(c["pct"] / c["icone"] - 2 / 3) < 0.05


def test_o_quadrado_cheio_sem_aparelho_nao_diz_vazia() -> None:
    from hefesto_dualsense4unix.interface.conexoes import html_do_mapa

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


def _mesa() -> motor.Mesa:
    return mock.mesa(
        mapa={**mock.MAPA, ENTRADA_DO_PENDRIVE: CAMINHO_DO_PENDRIVE},
        leitura={**mock.LEITURA_AGORA, "pen": CAMINHO_DO_PENDRIVE},
        aparelhos=(*mock.APARELHOS, PENDRIVE_classe),
    )


def test_o_plano_python_deixa_o_pendrive_na_entrada_dele_nas_quatro_variantes() -> None:
    mesa = _mesa()
    for variante in motor.VARIANTES:
        plano = motor.planejar(mesa, variante.opcoes)
        assert plano.plano.get(ENTRADA_DO_PENDRIVE) == "pen"
        assert plano.motivo["pen"].ganho == 0 and not plano.motivo["pen"].forcado
        receita = motor.receita(mesa, variante.opcoes)
        titulos = " ".join(m.titulo.lower() for m in receita)
        assert "pendrive" not in titulos and "armazenamento" not in titulos


def test_a_entrada_do_pendrive_nao_vira_a_vaga_de_ninguem() -> None:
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


def _a_gemea_js(tmp_path: Path) -> dict[str, Any]:
    pagina = tmp_path / "pagina.html"
    pagina.write_text(pagina_do_mapa.pagina(), encoding="utf-8")
    harness = tmp_path / "harness.js"
    harness.write_text(_HARNESS, encoding="utf-8")
    feito = subprocess.run(
        [shutil.which("node") or "node", str(harness), str(pagina),
         ENTRADA_DO_PENDRIVE, CAMINHO_DO_PENDRIVE],
        capture_output=True, text=True, timeout=120, check=False,
    )
    assert feito.returncode == 0
    return dict(json.loads(feito.stdout))


@pytest.mark.skipif(shutil.which("node") is None, reason="node não está nesta máquina")
def test_o_motor_da_pagina_tambem_deixa_o_pendrive_e_concorda_com_o_python(
    tmp_path: Path,
) -> None:
    js = _a_gemea_js(tmp_path)
    mesa = _mesa()
    assert set(js) == {v.id for v in motor.VARIANTES}
    for variante in motor.VARIANTES:
        do_js = js[variante.id]
        assert do_js["plano"].get(ENTRADA_DO_PENDRIVE) == "pen"
        em_python = motor.planejar(mesa, variante.opcoes).plano
        assert do_js["plano"] == dict(em_python)
        assert not [t for t in do_js["receita"] if "endrive" in t or "rmazenamento" in t]


def test_a_pagina_publicada_tem_a_reserva() -> None:
    reserva = "if (ordem.indexOf(a.classe) !== -1) return;"
    assert reserva in pagina_do_mapa.pagina()
    assert reserva in pagina_do_mapa.pagina()


DECISAO = "D-2409-O-HEFESTO-NUNCA-GRAVA-A-CALIBRACAO"


def _repouso_a(bytes_de_desvio: int, n: int = 60) -> list[tuple[int, int]]:
    return [(curva.CENTRO + bytes_de_desvio, curva.CENTRO)] * n


def test_o_repouso_a_6_por_cento_propoe_zona_morta_de_8() -> None:
    desvio = curva.desvio_do_repouso(_repouso_a(7))
    assert desvio is not None and 5.0 <= desvio <= 6.0
    assert curva.proposta_de_zona_morta(desvio) == 8
    assert curva.proposta_de_zona_morta(6.0) == 8


def test_o_analogico_centrado_nao_propoe_nada() -> None:
    centrado = [(128, 128), (129, 128), (128, 127), (127, 128)] * 20
    desvio = curva.desvio_do_repouso(centrado)
    assert desvio is not None and desvio < curva.LIMIAR_DO_DESVIO
    assert curva.proposta_de_zona_morta(desvio) is None


def test_o_limiar_separa_o_que_se_propoe_do_que_nao() -> None:
    assert curva.proposta_de_zona_morta(curva.LIMIAR_DO_DESVIO - 0.01) is None
    assert curva.proposta_de_zona_morta(curva.LIMIAR_DO_DESVIO) == (
        math.ceil(curva.LIMIAR_DO_DESVIO) + curva.MARGEM_DA_ZONA_MORTA)


def test_a_proposta_nunca_passa_do_teto_da_faixa() -> None:
    assert curva.proposta_de_zona_morta(80.0) == curva.FAIXA_DA_ZONA_MORTA[1]


def test_sem_amostra_nao_ha_medida_nem_proposta() -> None:
    assert curva.desvio_do_repouso([]) is None
    assert curva.proposta_de_zona_morta(None) is None


def test_o_toque_solto_no_meio_do_repouso_nao_contamina_a_medida() -> None:
    amostras = _repouso_a(1, 100) + [(255, 128)] * 3
    desvio = curva.desvio_do_repouso(amostras)
    assert desvio is not None and desvio < curva.LIMIAR_DO_DESVIO


def test_a_proposta_cobre_o_repouso_quando_aplicada_como_zona_morta() -> None:
    amostras = _repouso_a(7)
    zona = curva.proposta_de_zona_morta(curva.desvio_do_repouso(amostras))
    assert zona is not None
    moldada = curva.Curva(zona_interna=zona / 100.0)
    assert {curva.moldar(moldada, x, y) for x, y in amostras} == {(curva.CENTRO, curva.CENTRO)}


def test_o_curso_do_gatilho_e_o_maior_valor_visto() -> None:
    assert curva.curso_do_gatilho([]) == 0
    assert curva.curso_do_gatilho([0, 40, 200, 90]) == 200
    assert curva.curso_do_gatilho([0, 300]) == curva.GATILHO_NO_FIM


def test_os_botoes_vistos_contam_so_os_do_teste() -> None:
    vistos, total = curva.botoes_vistos([{"cross", "l1"}, {"cross"}, {"touchpad", "ps"}])
    assert (vistos, total) == (3, len(curva.BOTOES_DO_TESTE)) and total == 17


@pytest.mark.parametrize("lida", [LIMITE_DA_VIBRACAO_V2, LIMITE_DA_VIBRACAO_V2 + 1, 0x0300])
def test_firmware_no_limite_ou_acima_nao_aconselha(lida: int) -> None:
    assert conselho_do_firmware(lida, edge=False) is None


@pytest.mark.parametrize("lida", [LIMITE_DA_VIBRACAO_V2 - 1, 0x0100])
def test_firmware_abaixo_do_limite_mostra_o_conselho(lida: int) -> None:
    conselho = conselho_do_firmware(lida, edge=False)
    assert conselho is not None
    assert f"0x{lida:04x}" in conselho and "PS5" in conselho and "nunca atualiza" in conselho


def test_o_edge_e_a_versao_nao_lida_nunca_aconselham() -> None:
    assert conselho_do_firmware(0x0001, edge=True) is None
    assert conselho_do_firmware(None, edge=False) is None


def test_o_doctor_diz_o_mesmo_conselho_do_teste() -> None:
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
def a08_inteiro() -> Any:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.pacotes.a08_conexoes`, que carrega o GTK")
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    a08_conexoes._TESTE = None
    yield a08_conexoes
    a08_conexoes._TESTE = None


def _entrada(uniq: str, via: str, *, lx: int = 128, rx: int = 128, l2: int = 0, r2: int = 0,
             botoes: tuple[str, ...] = (), dedos: int | None = None, **mais: Any) -> dict[str, Any]:
    inputs: dict[str, Any] = {"lx": lx, "ly": 128, "rx": rx, "ry": 128, "l2_raw": l2,
                              "r2_raw": r2, "buttons": list(botoes)}
    if dedos is not None:
        inputs["touchpad"] = {"pontos": [{"x": 100 * i, "y": 100} for i in range(dedos)]}
    return {"uniq": uniq, "transport": via, "connected": True, "inputs": inputs, **mais}


def _ctx_inteiro(a08_inteiro: Any, *entradas: dict[str, Any]) -> Any:
    from hefesto_dualsense4unix.interface.pacotes import Contexto

    nomes = {P1: ("Cosmic Red", "cosmic-red"), P2: ("Starlight Blue", "starlight-blue")}
    mesa = [{"uniq": e["uniq"], "pref": f"p{i}", "nome": nomes[e["uniq"]][0],
             "cor": nomes[e["uniq"]][1], "via": e["transport"].upper()}
            for i, e in enumerate(entradas, 1)]
    return Contexto(state={}, mesa=mesa, conectados=list(entradas))


def _valores(ficha: Any) -> dict[str, str]:
    return {ln.rotulo or ln.gesto: ln.valor for ln in ficha.linhas}


@pytest.mark.parametrize(("uniq", "via"), [(P1, "usb"), (P2, "bt")])
def test_a_janela_mede_o_repouso_e_propoe_a_zona_morta_em_qualquer_controle(
        a08_inteiro: Any, uniq: str, via: str) -> None:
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


def test_antes_dos_tres_segundos_o_desvio_e_travessao_e_nunca_zero(a08_inteiro: Any) -> None:
    a08_inteiro.comecar_o_teste(P1, agora=0.0)
    a08_inteiro.acumular_o_teste(_entrada(P1, "usb", lx=135), 0.5)
    valores = _valores(a08_inteiro.ficha_do_teste(a08_inteiro._TESTE, _entrada(P1, "usb"), "x", agora=1.0))
    assert valores["Analógico esquerdo"] == a08_inteiro.TRAVESSAO_DA_LINHA
    assert "teste-zona-morta" not in valores


def test_o_que_se_mexe_depois_do_repouso_nao_entra_no_desvio(a08_inteiro: Any) -> None:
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


def test_sem_leitura_do_controle_nada_vira_zero(a08_inteiro: Any) -> None:
    a08_inteiro.comecar_o_teste(P1, agora=0.0)
    a08_inteiro.acumular_o_teste({"uniq": P1, "inputs": None}, 0.1)
    valores = _valores(a08_inteiro.ficha_do_teste(a08_inteiro._TESTE, {"uniq": P1}, "x", agora=9.0))
    nada = a08_inteiro.TRAVESSAO_DA_LINHA
    for rotulo in ("Analógico esquerdo", "Analógico direito", "Gatilhos", "Botões", "Touchpad",
                   "Bateria", "Firmware"):
        assert valores[rotulo] == nada


def test_dois_dedos_no_touchpad_se_marcam(a08_inteiro: Any) -> None:
    a08_inteiro.comecar_o_teste(P1, agora=0.0)
    a08_inteiro.acumular_o_teste(_entrada(P1, "bt", dedos=1), 0.1)
    assert _valores(a08_inteiro.ficha_do_teste(a08_inteiro._TESTE, {}, "x", 0.2))["Touchpad"] == "—"
    a08_inteiro.acumular_o_teste(_entrada(P1, "bt", dedos=2), 0.3)
    a08_inteiro.acumular_o_teste(_entrada(P1, "bt", dedos=0), 0.4)
    assert _valores(a08_inteiro.ficha_do_teste(a08_inteiro._TESTE, {}, "x", 0.5))["Touchpad"] == "Dois dedos"


def test_a_zona_que_ja_cobre_o_desvio_nao_se_propoe_de_novo(a08_inteiro: Any) -> None:
    a08_inteiro.comecar_o_teste(P1, agora=0.0)
    for t in range(30):
        a08_inteiro.acumular_o_teste(_entrada(P1, "usb", rx=135), t * 0.1)
    ficha = a08_inteiro.ficha_do_teste(a08_inteiro._TESTE, {}, "x", 4.0, zona_atual=8)
    assert ficha.zona_morta is None
    assert "teste-zona-morta" not in _valores(ficha)


def test_o_firmware_da_janela_so_mostra_a_versao(a08_inteiro: Any) -> None:
    ficha = a08_inteiro.ficha_do_teste(None, {"firmware": LIMITE_DA_VIBRACAO_V2 - 1}, "x", 0)
    antigo = _valores(ficha)
    novo = _valores(a08_inteiro.ficha_do_teste(None, {"firmware": LIMITE_DA_VIBRACAO_V2}, "x", 0))
    edge = _valores(a08_inteiro.ficha_do_teste(None, {"firmware": 1, "edge": True}, "x", 0))
    linha = next(ln for ln in ficha.linhas if ln.rotulo == "Firmware")
    assert not linha.aviso and not linha.dica
    assert antigo["Firmware"] == f"0x{LIMITE_DA_VIBRACAO_V2 - 1:04x}"
    assert novo["Firmware"] == f"0x{LIMITE_DA_VIBRACAO_V2:04x}"
    assert edge["Firmware"] == "0x0001"


def test_os_campos_vivos_seguem_o_controle_escolhido_no_rotulo_do_plastico(a08_inteiro: Any) -> None:
    ctx = _ctx_inteiro(a08_inteiro, _entrada(P1, "usb", battery_pct=80), _entrada(P2, "bt", battery_pct=64))
    a08_inteiro.comecar_o_teste(P2, agora=0.0)
    campos = a08_inteiro.campos_do_teste(ctx, agora=0.1)
    assert '<option value="aabbcc000002" selected>Starlight Blue</option>' in campos["teste-quem"]
    assert '<option value="aabbcc000001">Cosmic Red</option>' in campos["teste-quem"]
    assert campos["teste-desenho"] == "starlight-blue"
    assert "<b>64%</b>" in campos["teste-lista"]
    assert "aa:bb:cc" not in campos["teste-lista"]


class _PonteDoInteiro:
    def __init__(self, resposta: Any = None) -> None:
        self.chamadas: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.resposta = resposta if resposta is not None else {"status": "ok"}

    def __getattr__(self, nome: str) -> Any:
        def chamar(*args: Any, **kwargs: Any) -> Any:
            self.chamadas.append((nome, args, kwargs))
            if nome == "resultado":
                return self.resposta
            return (True, None) if nome.endswith("_checked") else True
        return chamar


def _medido(a08_inteiro: Any, uniq: str, x: int) -> Any:
    ctx = _ctx_inteiro(a08_inteiro, _entrada(P1, "usb"), _entrada(P2, "bt"))
    a08_inteiro.testar_controle(ctx, {"uniq": uniq}, _PonteDoInteiro())
    a08_inteiro._TESTE.desde -= 10
    for _ in range(20):
        a08_inteiro.acumular_o_teste(_entrada(uniq, "bt", lx=x), a08_inteiro._TESTE.desde + 1)
    return ctx


def test_a_zona_morta_vai_a_peca_do_controle_medido_pelo_perfil(
        a08_inteiro: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a08_inteiro, "_zona_morta_de_agora", lambda ctx, uniq: 0)
    ctx = _medido(a08_inteiro, P2, 135)
    p = _PonteDoInteiro()
    a08_inteiro.teste_zona_morta(ctx, {"valor": "40"}, p)
    assert p.chamadas == [("resultado", ("perfil.analogicos.set",),
                           {"zona_morta": 8, "uniq": P2})]


def test_a_zona_morta_recusada_diz_o_motivo(a08_inteiro: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a08_inteiro, "_zona_morta_de_agora", lambda ctx, uniq: 0)
    ctx = _medido(a08_inteiro, P1, 135)
    with pytest.raises(RuntimeError, match="sem perfil"):
        a08_inteiro.teste_zona_morta(ctx, {}, _PonteDoInteiro({"status": "sem_perfil", "motivo": "sem perfil"}))


def test_o_analogico_centrado_nao_grava_zona_morta(a08_inteiro: Any,
                                                   monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a08_inteiro, "_zona_morta_de_agora", lambda ctx, uniq: 0)
    ctx = _medido(a08_inteiro, P1, 128)
    p = _PonteDoInteiro()
    with pytest.raises(RuntimeError):
        a08_inteiro.teste_zona_morta(ctx, {}, p)
    assert p.chamadas == []


def test_vibrar_toca_o_esquerdo_depois_o_direito_e_devolve_ao_jogo(
        a08_inteiro: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a08_inteiro, "_dormir_no_teste", lambda s: None)
    ctx = _medido(a08_inteiro, P2, 128)
    p = _PonteDoInteiro()
    a08_inteiro.teste_motores(ctx, {}, p)
    forca = a08_inteiro.FORCA_DO_TESTE_DOS_MOTORES
    assert p.chamadas == [
        ("rumble_set_checked", (0, forca), {"uniq": P2}),
        ("rumble_set_checked", (forca, 0), {"uniq": P2}),
        ("rumble_stop_checked", (), {"uniq": P2}),
        ("rumble_passthrough", (True,), {"uniq": P2}),
    ]


def test_a_ficha_copiada_nao_leva_o_endereco(a08_inteiro: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.utils import area_de_transferencia

    copiado: list[str] = []
    monkeypatch.setattr(area_de_transferencia, "por", lambda t: copiado.append(t) or True)
    monkeypatch.setattr(a08_inteiro, "_zona_morta_de_agora", lambda ctx, uniq: 0)
    ctx = _medido(a08_inteiro, P2, 135)
    a08_inteiro.teste_copiar(ctx, {}, _PonteDoInteiro())
    assert copiado and "Starlight Blue" in copiado[0]
    assert "Analógico esquerdo: Desvio de 6%" in copiado[0]
    assert "aa:bb:cc" not in copiado[0].lower() and "aabbcc" not in copiado[0].lower()


def test_a_leitura_torta_nao_entra_na_medida(a08_inteiro: Any) -> None:
    a08_inteiro.comecar_o_teste(P1, agora=0.0)
    torta = _entrada(P1, "usb")
    torta["inputs"]["lx"] = "135"
    a08_inteiro.acumular_o_teste(torta, 0.1)
    torta["inputs"]["lx"] = True
    a08_inteiro.acumular_o_teste(torta, 0.2)
    assert not a08_inteiro._TESTE.leu and a08_inteiro._TESTE.repouso_e == []


MESA = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")


NOMES = ("Cosmic Red", "Starlight Blue", "White", "Galactic Purple")


@pytest.fixture
def a08_mede() -> Any:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.pacotes.a08_conexoes`, que carrega o GTK")
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    a08_conexoes._DIAGNOSTICO = None
    a08_conexoes._TESTE = None
    yield a08_conexoes
    a08_conexoes._DIAGNOSTICO = None
    a08_conexoes._TESTE = None


def _entrada_mede(uniq: str, via: str, *, lx: int = 128, rx: int = 128, l2: int = 0, r2: int = 0,
             **mais: Any) -> dict[str, Any]:
    inputs = {"lx": lx, "ly": 128, "rx": rx, "ry": 128, "l2_raw": l2, "r2_raw": r2,
              "buttons": []}
    return {"uniq": uniq, "transport": via, "connected": True, "inputs": inputs, **mais}


def _ctx_mede(*entradas: dict[str, Any]) -> Any:
    from hefesto_dualsense4unix.interface.pacotes import Contexto

    mesa = [{"uniq": e["uniq"], "pref": f"p{MESA.index(e['uniq']) + 1}",
             "nome": NOMES[MESA.index(e["uniq"])], "cor": "", "via": e["transport"].upper()}
            for e in entradas]
    return Contexto(state={}, mesa=mesa, conectados=list(entradas))


def _completa(uniq: str, via: str, **mais: Any) -> dict[str, Any]:
    base = {"firmware": LIMITE_DA_VIBRACAO_V2 - 1, "battery_pct": 80,
            "battery_state": "descarregando", "hz_movimento": 250.0, "haptica_alcanca": True,
            "lightbar_rgb": [0, 0, 255], "speaker": {"muted": False}}
    base.update(mais)
    return _entrada_mede(uniq, via, **base)


def _procurar(a08_mede: Any, uniq: str, via: str, *, lx: int = 128, l2: int = 255,
              **mais: Any) -> Any:
    a08_mede.comecar_o_diagnostico(uniq, agora=0.0)
    entrada = _completa(uniq, via, lx=lx, l2=l2, r2=l2, **mais)
    for t in range(30):
        a08_mede.acumular_o_diagnostico(entrada, t * 0.1)
    return a08_mede.ficha_do_diagnostico(a08_mede._DIAGNOSTICO, entrada, "x", agora=3.5)


def _por_titulo(ficha: Any) -> dict[str, Any]:
    return {i.titulo: i for i in ficha.itens}


@pytest.mark.parametrize("via", ["usb", "bt"])
@pytest.mark.parametrize("uniq", MESA)
def test_a_procura_e_a_mesma_em_todo_lugar_cabo_e_radio(a08_mede: Any, uniq: str, via: str) -> None:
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


def test_o_modo_do_jogo_nao_muda_a_procura(a08_mede: Any) -> None:
    dualsense = _procurar(a08_mede, MESA[0], "bt", lx=135, mascara="DualSense")
    xbox = _procurar(a08_mede, MESA[0], "bt", lx=135, mascara="Xbox",
                     o_que_o_jogo_ve={"modelo": "xbox"})
    assert dualsense.itens == xbox.itens


def test_o_que_nao_se_leu_nunca_entra_em_tudo_certo(a08_mede: Any) -> None:
    ficha = a08_mede.ficha_do_diagnostico(None, {}, "x", agora=10.0)
    estados = {i.titulo: i.estado for i in ficha.itens}
    certos = [t for t, e in estados.items() if e == a08_mede.CERTO_NO_DIAGNOSTICO]
    assert certos == []
    assert estados["Firmware"] == a08_mede.A_CONFERIR
    assert estados["Bateria"] == a08_mede.A_CONFERIR
    assert estados["Conexão"] == a08_mede.A_CONFERIR
    html = a08_mede.html_do_diagnostico_da_ficha(ficha)
    assert "Tudo certo" not in html and "Para conferir" in html


def test_antes_dos_tres_segundos_ainda_se_procura(a08_mede: Any) -> None:
    a08_mede.comecar_o_diagnostico(MESA[1], agora=0.0)
    entrada = _completa(MESA[1], "bt", firmware=LIMITE_DA_VIBRACAO_V2, lx=135)
    a08_mede.acumular_o_diagnostico(entrada, 0.5)
    ficha = a08_mede.ficha_do_diagnostico(a08_mede._DIAGNOSTICO, entrada, "x", agora=1.0)
    assert ficha.procurando and a08_mede.resumo_do_diagnostico(ficha) == a08_mede.PROCURANDO
    assert _por_titulo(ficha)["Analógico esquerdo"].estado == a08_mede.A_CONFERIR
    assert ficha.zona_morta is None


def test_o_gatilho_que_nao_foi_ate_o_fim_se_confere_e_nao_se_aprova(a08_mede: Any) -> None:
    ficha = _procurar(a08_mede, MESA[2], "usb", l2=0)
    itens = _por_titulo(ficha)
    assert itens["Gatilhos"].estado == a08_mede.A_CONFERIR
    assert itens["Analógicos"].estado == a08_mede.CERTO_NO_DIAGNOSTICO
    assert "gatilhos" not in itens["Analógicos"].titulo


def test_a_zona_que_ja_cobre_o_desvio_nao_pede_correcao(a08_mede: Any) -> None:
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
def test_o_firmware_so_se_mostra_nunca_avisa(a08_mede: Any, lida: int, edge: bool) -> None:
    ficha = a08_mede.ficha_do_diagnostico(None, {"firmware": lida, "edge": edge}, "x", 0)
    item = _por_titulo(ficha)["Firmware"]
    assert (item.texto, item.estado) == (f"0x{lida:04x}", a08_mede.CERTO_NO_DIAGNOSTICO)
    assert not item.botao and not item.gesto
    assert not [i for i in ficha.avisos if "irmware" in i.titulo]
    html = a08_mede.html_do_diagnostico_da_ficha(ficha)
    for frase in ("Anterior ao", "Há a 0x", "mais nova", "Como atualizar",
                  "PlayStation Accessories"):
        assert frase not in html


def test_a_tabela_da_versao_mais_nova_e_o_gesto_do_firmware_nao_existem_mais(a08_mede: Any) -> None:
    import pathlib

    from hefesto_dualsense4unix.interface import pacotes

    raiz = pathlib.Path(__file__).resolve().parents[2]
    assert not (raiz / "docs" / "data" / "firmware-do-controle.csv").exists()
    assert not hasattr(a08_mede, "firmware_mais_novo_conhecido")
    assert ("08-conexoes.html", "diagnostico-firmware") not in pacotes.GESTOS


def test_a_bateria_acabando_avisa_e_a_que_carrega_nao(a08_mede: Any) -> None:
    acabando = a08_mede.ficha_do_diagnostico(
        None, {"battery_pct": 20, "battery_state": "descarregando", "transport": "bt"}, "x", 0)
    no_cabo = a08_mede.ficha_do_diagnostico(
        None, {"battery_pct": 20, "battery_state": "carregando", "transport": "usb"}, "x", 0)
    assert _por_titulo(acabando)["Bateria"].estado == a08_mede.AVISO
    assert _por_titulo(no_cabo)["Bateria"].estado == a08_mede.CERTO_NO_DIAGNOSTICO
    assert _por_titulo(no_cabo)["Bateria"].texto == "20%, carregando"


def test_o_radio_que_engasga_e_a_haptica_que_nao_chega_avisam(a08_mede: Any) -> None:
    ficha = a08_mede.ficha_do_diagnostico(
        None, {"transport": "bt", "hz_movimento": 40.0, "haptica_alcanca": False,
               "lightbar_disputada": True}, "x", 0)
    itens = _por_titulo(ficha)
    assert itens["Conexão"].estado == a08_mede.AVISO
    assert itens["Háptica"].estado == a08_mede.AVISO
    assert itens["Luz"].estado == a08_mede.AVISO
    assert itens["Motores"].gesto == "diagnostico-motores"


class _PonteDoMede:
    def __init__(self, resposta: Any = None) -> None:
        self.chamadas: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.resposta = resposta if resposta is not None else {"status": "ok"}

    def __getattr__(self, nome: str) -> Any:
        def chamar(*args: Any, **kwargs: Any) -> Any:
            self.chamadas.append((nome, args, kwargs))
            if nome == "resultado":
                return self.resposta
            return (True, None) if nome.endswith("_checked") else True
        return chamar


def _examinado(a08_mede: Any, uniq: str, x: int) -> Any:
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
def test_corrigir_grava_a_zona_da_medida_na_peca_do_examinado(
        a08_mede: Any, monkeypatch: pytest.MonkeyPatch, uniq: str) -> None:
    monkeypatch.setattr(a08_mede, "_zona_morta_de_agora", lambda ctx, u: 0)
    ctx = _examinado(a08_mede, uniq, 135)
    p = _PonteDoMede()
    a08_mede.diagnostico_corrigir(ctx, {"valor": "40"}, p)
    assert p.chamadas == [("resultado", ("perfil.analogicos.set",),
                           {"zona_morta": 8, "uniq": uniq})]


def test_corrigir_sem_desvio_nao_grava(a08_mede: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a08_mede, "_zona_morta_de_agora", lambda ctx, u: 0)
    ctx = _examinado(a08_mede, MESA[3], 128)
    p = _PonteDoMede()
    with pytest.raises(RuntimeError):
        a08_mede.diagnostico_corrigir(ctx, {}, p)
    assert p.chamadas == []


def test_o_clique_solto_no_cartao_recusa(a08_mede: Any) -> None:
    with pytest.raises(ValueError, match="em qual controle"):
        a08_mede.diagnostico(_ctx_mede(_completa(MESA[0], "usb")), {}, _PonteDoMede())


def test_testar_a_mao_abre_o_teste_no_controle_examinado(a08_mede: Any) -> None:
    ctx = _examinado(a08_mede, MESA[2], 128)
    a08_mede.testar_controle(ctx, {}, _PonteDoMede())
    assert a08_mede._TESTE is not None and a08_mede._TESTE.uniq == MESA[2]


def test_testar_a_mao_sem_diagnostico_aberto_recusa(a08_mede: Any) -> None:
    with pytest.raises(ValueError, match="em qual controle"):
        a08_mede.testar_controle(_ctx_mede(_completa(MESA[0], "usb")), {}, _PonteDoMede())


def test_procurar_de_novo_zera_a_medida_do_mesmo_controle(a08_mede: Any) -> None:
    ctx = _examinado(a08_mede, MESA[1], 135)
    a08_mede.diagnostico_de_novo(ctx, {}, _PonteDoMede())
    m = a08_mede._DIAGNOSTICO
    assert m.uniq == MESA[1] and not m.leu and m.repouso_e == []


def test_o_seletor_troca_o_examinado_e_a_procura_comeca_do_zero(a08_mede: Any) -> None:
    ctx = _examinado(a08_mede, MESA[0], 135)
    a08_mede.diagnostico_quem(ctx, {"valor": "aabbcc000004"}, _PonteDoMede())
    assert a08_mede._DIAGNOSTICO.uniq == MESA[3] and not a08_mede._DIAGNOSTICO.leu
    campos = a08_mede.campos_do_diagnostico(ctx, agora=a08_mede._DIAGNOSTICO.desde + 0.1)
    assert '<option value="aabbcc000004" selected>Galactic Purple · BT</option>' in campos[
        "diagnostico-quem"]
    assert a08_mede._DIAGNOSTICO.leu
    assert "aa:bb:cc" not in campos["diagnostico-lista"]


def test_vibrar_do_diagnostico_toca_os_dois_motores_do_examinado(
        a08_mede: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a08_mede, "_dormir_no_teste", lambda s: None)
    ctx = _examinado(a08_mede, MESA[1], 128)
    p = _PonteDoMede()
    a08_mede.diagnostico_motores(ctx, {}, p)
    forca = a08_mede.FORCA_DO_TESTE_DOS_MOTORES
    assert p.chamadas == [
        ("rumble_set_checked", (0, forca), {"uniq": MESA[1]}),
        ("rumble_set_checked", (forca, 0), {"uniq": MESA[1]}),
        ("rumble_stop_checked", (), {"uniq": MESA[1]}),
        ("rumble_passthrough", (True,), {"uniq": MESA[1]}),
    ]


def test_o_resultado_copiado_nao_leva_o_endereco(a08_mede: Any,
                                                 monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.utils import area_de_transferencia

    copiado: list[str] = []
    monkeypatch.setattr(area_de_transferencia, "por", lambda t: copiado.append(t) or True)
    monkeypatch.setattr(a08_mede, "_zona_morta_de_agora", lambda ctx, u: 0)
    ctx = _examinado(a08_mede, MESA[1], 135)
    a08_mede.diagnostico_copiar(ctx, {}, _PonteDoMede())
    assert copiado and copiado[0].startswith("Diagnóstico · Starlight Blue")
    assert "Analógico esquerdo: Parado, marca 6% de desvio" in copiado[0]
    assert "aa:bb:cc" not in copiado[0].lower() and "aabbcc" not in copiado[0].lower()


def test_o_resultado_copiado_passa_pela_mascara_mesmo_com_endereco_no_nome(
        a08_mede: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.utils import area_de_transferencia

    copiado: list[str] = []
    monkeypatch.setattr(area_de_transferencia, "por", lambda t: copiado.append(t) or True)
    monkeypatch.setattr(a08_mede, "_zona_morta_de_agora", lambda ctx, u: 0)
    ctx = _examinado(a08_mede, MESA[1], 135)
    ctx.mesa[1]["nome"] = "Starlight Blue 02:fe:00:12:34:56"
    a08_mede.diagnostico_copiar(ctx, {}, _PonteDoMede())
    assert copiado and "Starlight Blue" in copiado[0]
    assert "12:34:56" not in copiado[0] and "02:fe:00:12" not in copiado[0].lower()


def test_a_procura_de_um_controle_nunca_le_os_outros_da_mesa(a08_mede: Any) -> None:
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


def _ate(condicao: Callable[[], Any], teto: float = TETO_S) -> None:
    fim = time.monotonic() + teto
    while time.monotonic() < fim:
        if condicao():
            return
        time.sleep(0.01)
    raise AssertionError("a condição não chegou no prazo")


class MundoParado(rm.RadioDeMentira):
    def __init__(self, *, quebrado: bool = False, **extra: Any) -> None:
        super().__init__(**extra)
        self.bluez_de_pe = False
        self.quebrado = quebrado
        self.pedidos = 0
        self.ativacoes = 0

    def chamar(self, destino: str, caminho: str, interface: str, metodo: str, assinatura: str,
               argumentos: Sequence[Any], *, espera: float) -> bd.Escrita:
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
    def __init__(self, a08_radio: Any, monkeypatch: pytest.MonkeyPatch, mundo: MundoParado,
                 relogio: rm.Relogio, transportes: tuple[str, ...] = ()) -> None:
        super().__init__(a08_radio, monkeypatch, mundo, relogio)
        self.parado = mundo
        self.transportes = transportes
        self.ar: dict[str, Any] = {}
        monkeypatch.setattr(bd, "dono", lambda: self.dono)
        monkeypatch.setattr(a08_radio, "_ler_se_o_radio_parou", lambda: not self.dono.responde())

    def estado(self) -> dict[str, Any]:
        estado = super().estado()
        estado["controllers"] = [
            {"uniq": f"aa:bb:cc:00:00:0{n}", "transport": transporte, "connected": True,
             "hz_movimento": 150.0, "hz_voz": 0.0, "audio": {"mic_mudo": True}}
            for n, transporte in enumerate(self.transportes, 1)]
        if self.ar:
            estado["radio_ar"] = self.ar
        return estado

    def tique(self) -> dict[str, Any]:
        from hefesto_dualsense4unix.interface.pacotes import em_fundo

        em_fundo.esquecer("bluez-parado")
        return super().tique()

    def moldes(self) -> str:
        return str(self.tique()["radio-moldes"])

    def chips(self) -> int:
        return self.moldes().count('data-gesto="escolher-adaptador"')


@pytest.fixture()
def diario_radio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    return preparar_o_diario(tmp_path, monkeypatch)


@pytest.fixture()
def a08_radio(monkeypatch: pytest.MonkeyPatch) -> Any:
    tela = preparar_a_tela(monkeypatch)
    monkeypatch.setattr(tela, "_O_ACORDAR", {"falhou": False, "ligou_em": None})
    return tela


@pytest.fixture()
def montar(diario_radio: Path, a08_radio: Any, monkeypatch: pytest.MonkeyPatch
           ) -> Iterator[Callable[..., EnsaioParado]]:
    vivos: list[EnsaioParado] = []

    def fazer(transportes: tuple[str, ...] = (), *, quebrado: bool = False,
              com_adaptador: bool = True) -> EnsaioParado:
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


@pytest.mark.parametrize("transportes", MESAS.values(), ids=MESAS.keys())
def test_a_volta_da_tela_sem_clique_nao_acorda_nada(
    montar: Callable[..., EnsaioParado], transportes: tuple[str, ...]
) -> None:
    ensaio = montar(transportes)
    for _ in range(5):
        ensaio.tique()
    assert ensaio.parado.pedidos == 0


@pytest.mark.parametrize("transportes", MESAS.values(), ids=MESAS.keys())
def test_o_conectar_pede_a_ativacao_uma_vez_e_a_gaveta_abre_com_a_resposta(
    montar: Callable[..., EnsaioParado], transportes: tuple[str, ...]
) -> None:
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


def test_a_ativacao_fica_no_diario_do_radio(
    montar: Callable[..., EnsaioParado], diario_radio: Path
) -> None:
    ensaio = montar()
    ensaio.tique()
    ensaio.gesto("conectar-aparelho")
    linhas = [json.loads(linha) for linha in diario_radio.read_text(encoding="utf-8").splitlines()]
    assert [(linha.get("chamada"), linha.get("quem")) for linha in linhas
            if linha.get("chamada") == bd.ACORDAR] == [(bd.ACORDAR, "tela")]


@pytest.mark.parametrize("atraso_s", [0.0, 0.3], ids=["sem-atraso", "atraso-de-0.3s"])
@pytest.mark.parametrize("transportes", MESAS.values(), ids=MESAS.keys())
def test_o_procurar_acorda_e_liga_a_busca_no_adaptador_que_chegou(
    montar: Callable[..., EnsaioParado], a08_radio: Any, monkeypatch: pytest.MonkeyPatch,
    transportes: tuple[str, ...], atraso_s: float
) -> None:
    monkeypatch.setattr(a08_radio, "PRAZO_DOS_ADAPTADORES_S", TETO_S * 3)
    ensaio = montar(transportes)
    if atraso_s:
        central = ensaio.central
        no_fio, pela_chave = central._no_fio, central._pela_chave
        chamador: dict[str, int] = {}

        def no_fio_do_chamador(*args: Any, **kwargs: Any) -> Any:
            chamador["fio"] = threading.get_ident()
            return no_fio(*args, **kwargs)

        def pela_chave_depois_da_demora(chave: str) -> Any:
            if chamador.get("fio") == threading.get_ident():
                chamador.clear()
                time.sleep(atraso_s)
            return pela_chave(chave)

        monkeypatch.setattr(central, "_no_fio", no_fio_do_chamador)
        monkeypatch.setattr(central, "_pela_chave", pela_chave_depois_da_demora)
    ensaio.tique()
    assert ensaio.a08._CENA_NA_TELA["destino_do_conectar"] == ""
    parar = threading.Event()

    def voltas_da_tela() -> None:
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
    def abrir_a_janela(self) -> str:
        return "recusada"

    def candidatos(self) -> tuple[Any, ...]:
        return ()

    def parear(self, endereco: str) -> Any:
        raise AssertionError(f"a janela que não abriu não pareia {endereco}")

    def fechar(self) -> None:
        return None


@pytest.mark.parametrize("transportes", MESAS.values(), ids=MESAS.keys())
def test_a_busca_de_antes_nao_responde_pelo_procurar_cuja_janela_nao_abriu(
    montar: Callable[..., EnsaioParado], monkeypatch: pytest.MonkeyPatch,
    transportes: tuple[str, ...]
) -> None:
    ensaio = montar(transportes)
    ensaio.parado.chamar(bd.BARRAMENTO_DBUS, "", "", bd.ACORDAR, "su", (bd.SERVICO, 0),
                         espera=1.0)
    _ate(lambda: ensaio.dono.responde() and ensaio.dono.adaptadores())
    central = ensaio.central
    assert central.ligar_a_busca(True)["status"] == "ok"
    ensaio.esperar_a_central()
    assert central._busca_publicada() is None
    monkeypatch.setattr(central, "_abrir_janela", lambda *_args: JanelaQueNaoAbre())
    resposta = central.ligar_a_busca(True)
    assert resposta["status"] != "ok"
    assert resposta["busca"] is None


def test_desligar_a_busca_nao_acorda(montar: Callable[..., EnsaioParado], a08_radio: Any) -> None:
    ensaio = montar()
    ensaio.tique()
    a08_radio._CENA_NA_TELA["procurando"] = a08_radio.PROCURAR_LIGADO
    assert ensaio.gesto("radio-procurar") == {"armou": True}
    assert ensaio.parado.pedidos == 0
    assert [p["ligada"] for m, p in ensaio.ponte.chamadas if m == "radio.busca.set"] == [False]


@pytest.mark.parametrize("gesto", ["conectar-aparelho", "radio-procurar"])
@pytest.mark.parametrize("transportes", MESAS.values(), ids=MESAS.keys())
def test_a_ativacao_que_falha_diz_na_linha_e_o_clique_tenta_de_novo(
    montar: Callable[..., EnsaioParado], a08_radio: Any, gesto: str, transportes: tuple[str, ...]
) -> None:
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


def test_o_radio_que_volta_por_fora_limpa_a_linha(
    montar: Callable[..., EnsaioParado], a08_radio: Any
) -> None:
    ensaio = montar(quebrado=True)
    ensaio.tique()
    with pytest.raises(RuntimeError):
        ensaio.gesto("conectar-aparelho")
    ensaio.parado.quebrado = False
    ensaio.parado.chamar(bd.BARRAMENTO_DBUS, "", "", bd.ACORDAR, "su", (bd.SERVICO, 0), espera=1.0)
    _ate(ensaio.dono.responde)
    assert a08_radio.BLUETOOTH_NAO_LIGOU not in ensaio.moldes()


def test_ligou_sem_adaptador_a_gaveta_espera_e_depois_diz(
    montar: Callable[..., EnsaioParado], a08_radio: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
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
    montar: Callable[..., EnsaioParado], a08_radio: Any, monkeypatch: pytest.MonkeyPatch,
    com_o_kernel: bool
) -> None:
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


def test_o_clique_que_acorda_manda_a_proxima_volta_reler(
    montar: Callable[..., EnsaioParado]
) -> None:
    from hefesto_dualsense4unix.interface.pacotes import em_fundo

    ensaio = montar()
    for chave in ("bluez", "bluez-parado"):
        em_fundo.em_fundo(chave, lambda: "antes", 999.0)
    ensaio.gesto("conectar-aparelho")
    for chave in ("bluez", "bluez-parado"):
        assert em_fundo.em_fundo(chave, lambda: "depois", 999.0) == "depois"


def test_o_clique_novo_troca_a_frase_da_falha_pelo_pulso(
    montar: Callable[..., EnsaioParado], a08_radio: Any
) -> None:
    ensaio = montar(quebrado=True)
    ensaio.tique()
    with pytest.raises(RuntimeError):
        ensaio.gesto("conectar-aparelho")
    assert a08_radio._a_resposta_do_acordar(True, False) == {"frase": a08_radio.BLUETOOTH_NAO_LIGOU}
    ensaio.parado.quebrado = False
    ensaio.gesto("conectar-aparelho")
    assert a08_radio._a_resposta_do_acordar(True, False) == {"pulso": True}


def test_o_adaptador_que_chegou_encerra_a_espera_do_clique(
    montar: Callable[..., EnsaioParado], a08_radio: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    ensaio = montar()
    ensaio.tique()
    ensaio.gesto("conectar-aparelho")
    _ate(ensaio.dono.responde)
    assert ensaio.chips() == len(rm.HCIS)
    monkeypatch.setattr(a08_radio, "PRAZO_DOS_ADAPTADORES_S", 0.0)
    monkeypatch.setattr(a08_radio, "_ler_se_o_radio_parou", lambda: True)
    assert a08_radio.BLUETOOTH_NAO_LIGOU not in ensaio.moldes()


def test_sem_o_servico_na_tela_o_procurar_recusa_sem_acordar(
    montar: Callable[..., EnsaioParado], a08_radio: Any
) -> None:
    ensaio = montar()
    ensaio.tique()
    a08_radio._CENA_NA_TELA["procurando"] = a08_radio.TRAVESSAO_DO_PROCURAR
    with pytest.raises(RuntimeError, match=a08_radio.PROCURAR_RECUSA):
        ensaio.gesto("radio-procurar")
    assert ensaio.parado.pedidos == 0


def test_com_o_adaptador_do_kernel_na_tela_o_clique_acorda_do_mesmo_jeito(
    montar: Callable[..., EnsaioParado], a08_radio: Any
) -> None:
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
def test_todo_caminho_ate_o_radio_acorda_antes_de_pedir(
    montar: Callable[..., EnsaioParado], a08_radio: Any, pedido: Any
) -> None:
    ensaio = montar()
    ensaio.tique()
    ordem: list[str] = []

    class Ponte:
        def resultado(self, metodo: str, **_params: Any) -> dict[str, Any]:
            ordem.append(f"{metodo}, ativações: {ensaio.parado.ativacoes}")
            return {"status": "recusado"}

    with pytest.raises(RuntimeError):
        pedido(a08_radio, Ponte())
    assert ordem and ordem[0].endswith("ativações: 1")


def test_com_o_bluez_de_pe_o_clique_nao_pede_nada(
    diario_radio: Path, a08_radio: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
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
def banca(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Banca]:
    preparar_o_diario(tmp_path, monkeypatch)
    viva = Banca(tmp_path)
    monkeypatch.setenv("PATH", f"{viva.binarios}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(bd, "a_suite_esta_rodando", lambda: False)
    monkeypatch.setattr(bd, "fake_mode_enabled", lambda: False)
    try:
        yield viva
    finally:
        viva.fechar()


def _o_ativador_toma_o_nome(banca: Banca) -> None:
    script = banca.pasta / "bluetoothd.py"
    script.write_text(_O_BLUETOOTHD.format(raiz=str(RAIZ_radio)), encoding="utf-8")
    (banca.pasta / "ativador.sh").write_text(
        f'#!/bin/sh\necho ativado >> "{banca.marca}"\nexec "{sys.executable}" "{script}"\n',
        encoding="utf-8")


def _gio(banca: Banca) -> tuple[bd.DonoVivo, bd.BarramentoGio]:
    barramento = bd.BarramentoGio(banca.endereco)
    assert barramento.abrir()
    dono = bd.DonoVivo(barramento)
    assert dono.ligar()
    return dono, barramento


@_ha_o_barramento
def test_pelo_busctl_a_pergunta_nao_ativa_e_o_acordar_ativa_uma_vez(banca: Banca) -> None:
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
def test_pelo_gio_o_acordar_vai_sem_tocar_no_org_bluez_e_o_dono_percebe(banca: Banca) -> None:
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
def test_a_ativacao_que_o_sistema_recusa_volta_como_nao_feita(banca: Banca, pelo: str) -> None:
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
def test_a_leitura_da_tela_ve_o_radio_parado_sem_o_ativar(
    banca: Banca, monkeypatch: pytest.MonkeyPatch, a08_radio: Any
) -> None:
    _o_ativador_toma_o_nome(banca)
    leitor = bd.PeloBusctl()
    monkeypatch.setattr(bd, "dono", lambda: leitor)
    for _ in range(3):
        assert a08_radio._ler_se_o_radio_parou() is True
    assert banca.ativacoes() == 0
    assert leitor.acordar(quem="tela").feita
    assert a08_radio._ler_se_o_radio_parou() is False


def test_sob_a_suite_a_leitura_da_tela_nao_olha_o_sistema(a08_radio: Any) -> None:
    assert a08_radio._ler_se_o_radio_parou() is None
    assert a08_radio._acordar_o_radio() is False


def test_a_suite_nao_acorda_o_bluez_da_maquina(tmp_path: Path) -> None:
    feito = bd.PeloBusctl().acordar(quem="tela")
    assert not feito.feita
    assert feito.erro == bd.RECUSA_DA_SUITE


TETO_S_fio = 0.05


SONO_S = 6.0


TETO_DO_PACOTE_S = 1.0


class Portao:
    def __init__(self, ler: Callable[[], Any]) -> None:
        self._ler = ler
        self._aberto = threading.Event()
        self._aberto.set()
        self.entrou = threading.Event()
        self._conta = threading.Lock()
        self.leituras = 0

    def segurar(self) -> None:
        self.entrou.clear()
        self._aberto.clear()

    def soltar(self) -> None:
        self._aberto.set()

    def __call__(self) -> Any:
        with self._conta:
            self.leituras += 1
        self.entrou.set()
        self._aberto.wait(SONO_S)
        return self._ler()


def _pac() -> Any:
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    return a08_conexoes


def _esperar(pergunta: Callable[[], Any], prazo: float = 3.0) -> Any:
    fim = time.monotonic() + prazo
    while True:
        resposta = pergunta()
        if resposta or time.monotonic() > fim:
            return resposta
        time.sleep(0.01)


def _medir(
    chamar: Callable[[], Any], vezes: int = 10, teto: float = TETO_S_fio
) -> tuple[list[float], Any]:
    custos, ultimo = [], None
    for _ in range(vezes):
        t0 = time.perf_counter()
        ultimo = chamar()
        custos.append(time.perf_counter() - t0)
        if custos[-1] >= teto:
            break
    return custos, ultimo


def _pousou(dono: Any) -> bool:
    return _esperar(lambda: not dono._voo.no_ar())


@pytest.fixture()
def gabinete(tmp_path: Path) -> Gabinete:
    return Gabinete(tmp_path / "sys", BOOT_1)


def _fluxo_fio(gabinete: Gabinete, portao: Portao) -> ee.MapearAsPortas:
    return ee.MapearAsPortas(
        ler=portao, entradas=gabinete.entradas, storm={}, adaptadores=lambda: ()
    )


def test_o_tique_do_mapear_volta_na_hora_com_o_sys_preso(
    gabinete: Gabinete, disco: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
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
def test_terminar_nao_espera_o_sys(gabinete: Gabinete, disco: Path, gesto: str) -> None:
    gabinete.plugar(1, "5", DUALSENSE)
    portao = Portao(gabinete.ler)
    fluxo = _fluxo_fio(gabinete, portao)
    assert fluxo.comecar()["estado"] == ee.NA_PORTA

    def ler_preso() -> None:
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


def test_o_tique_da_cerimonia_volta_na_hora_com_o_sys_preso(
    gabinete: Gabinete, disco: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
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


def test_a_cerimonia_fecha_sem_esperar_o_sys(gabinete: Gabinete, disco: Path) -> None:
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


def test_o_censo_da_aba_nao_e_lido_no_fio_da_janela(
    gabinete: Gabinete, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.interface.pacotes import em_fundo
    pac = _pac()
    from hefesto_dualsense4unix.integrations import censo_do_barramento

    lido = gabinete.ler()
    assert isinstance(lido, Censo) and lido.aparelhos
    portao = Portao(lambda: lido)
    monkeypatch.setattr(censo_do_barramento, "ler_o_barramento", lambda *_a, **_k: portao())
    monkeypatch.setattr(pac, "_CENSO", None)
    monkeypatch.setattr(em_fundo, "LER_NA_HORA", False)
    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    monkeypatch.setattr(em_fundo, "_FUNDO_EM_VOO", set())
    monkeypatch.setattr(em_fundo, "_GERACAO", {})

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


def test_a_leitura_que_passa_do_folego_esconde_a_porta_de_antes(
    gabinete: Gabinete, disco: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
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


def test_o_salvar_vai_para_onde_o_controle_esta(gabinete: Gabinete, disco: Path) -> None:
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

    def nome_de(lugar: str) -> str | None:
        entrada = entrada_do_lugar(documento, lugar)
        return None if entrada is None else ee.nome_da_entrada(entrada, maquina=documento)

    assert nome_de(lugar_de(PCI_A, "5")) == "Frente de baixo"
    assert nome_de(lugar_de(PCI_A, "3")) == "Frente de cima"
    assert fluxo.foto_sem_esperar()["porta"]["aparelho"] == "1-3"
    fluxo.parar()


def _ctx_fio() -> Any:
    from hefesto_dualsense4unix.interface.pacotes import Contexto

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
    return Contexto(state={"controllers": conectados}, mesa=mesa, conectados=conectados,
                    estados={})


def test_o_tique_inteiro_da_08_nao_espera_o_barramento(
    gabinete: Gabinete, disco: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.interface.pacotes import em_fundo
    pac = _pac()
    from hefesto_dualsense4unix.integrations import censo_do_barramento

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
    monkeypatch.setattr(em_fundo, "LER_NA_HORA", False)
    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    monkeypatch.setattr(em_fundo, "_FUNDO_EM_VOO", set())
    monkeypatch.setattr(em_fundo, "_GERACAO", {})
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


def test_a_leitura_de_antes_de_reabrir_nao_e_a_primeira_da_vez_nova(
    gabinete: Gabinete, disco: Path
) -> None:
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


def test_ja_chega_durante_o_comecar_nao_reabre_a_cerimonia(
    gabinete: Gabinete, disco: Path
) -> None:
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
def test_a_resposta_dada_antes_vale_para_a_pergunta_do_clique(
    gabinete: Gabinete, disco: Path, depois: str
) -> None:
    gabinete.plugar(1, "3", TECLADO_DO_FIO)
    gabinete.plugar(1, "4", MOUSE)
    portao = Portao(gabinete.ler)
    laco = ee.LacoDaEntrada(ler=portao, entradas=gabinete.entradas)
    foto = laco.comecar()
    assert (foto["pergunta"]["caminho"], foto["total"]) == ("1-3", 2)

    respostas: list[Any] = []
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


def test_o_salvar_antes_da_primeira_foto_nao_apaga_o_71(gabinete: Gabinete, disco: Path) -> None:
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


class PonteDosSete:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, tuple, dict]] = []

    def __getattr__(self, nome: str):
        def registrar(*args: Any, **kwargs: Any):
            self.chamadas.append((nome, args, kwargs))
            return True
        return registrar


@pytest.fixture
def gabinete_de_ensaio(a08, monkeypatch):
    from hefesto_dualsense4unix.interface.logica_do_mapa import LogicaDoMapa
    from hefesto_dualsense4unix.utils.maquina import MapaDaMesa

    monkeypatch.setattr(a08, "_LOGICA",
                        LogicaDoMapa(MapaDaMesa.model_validate(GABINETE_sete)),
                        raising=False)


def _gesto_sete(pac, nome: str):
    fn = pac.gesto_da_pagina(PAGINA, nome)
    assert fn is not None
    return fn


def _ctx_sete(pac):
    return pac.Contexto(state={"active_profile": "regua"}, mesa=[],
                        conectados=CONECTADOS, estados={})


@pytest.mark.usefixtures("gabinete_de_ensaio")
@pytest.mark.parametrize("nome", DO_GABINETE)
def test_o_clique_sem_o_argumento_do_botao_recusa_dizendo(pac, nome) -> None:
    p = PonteDosSete()
    with pytest.raises((ValueError, RuntimeError)) as caiu:
        _gesto_sete(pac, nome)(_ctx_sete(pac), dict(CEGO), p)

    frase = str(caiu.value).strip()
    assert len(frase) >= 20
    assert p.chamadas == []


@pytest.mark.usefixtures("gabinete_de_ensaio")
def test_escolher_aparelho_guarda_na_mao_e_nao_fala_com_o_daemon(pac, a08) -> None:
    p = PonteDosSete()
    _gesto_sete(pac, "escolher-aparelho")(
        _ctx_sete(pac), {**CEGO, **DIRIGIDO["escolher-aparelho"]}, p)

    assert a08._LOGICA.escolhido == "3-1.1.4"
    assert p.chamadas == []


@pytest.mark.usefixtures("gabinete_de_ensaio")
@pytest.mark.parametrize("nome", ["tirar-daqui", "nova-entrada",
                                  "nova-extensao", "nova-face"])
def test_os_quatro_que_gravam_mandam_o_gabinete_inteiro(pac, nome) -> None:
    p = PonteDosSete()
    _gesto_sete(pac, nome)(_ctx_sete(pac), {**CEGO, **DIRIGIDO[nome]}, p)

    assert [c[0] for c in p.chamadas] == ["machine_declare"]
    documento = p.chamadas[0][1][0]
    assert set(documento) == {"mapa"}
    assert documento["mapa"]["faces"]


@pytest.mark.usefixtures("gabinete_de_ensaio")
def test_o_gesto_de_dois_tempos_grava_no_segundo(pac) -> None:
    p = PonteDosSete()
    _gesto_sete(pac, "escolher-aparelho")(
        _ctx_sete(pac), {**CEGO, "caminho": "3-1.1.4"}, p)
    assert p.chamadas == []

    _gesto_sete(pac, "escolher-entrada")(_ctx_sete(pac), {**CEGO, "entrada": "1"}, p)
    assert [c[0] for c in p.chamadas] == ["machine_declare"]
    portas = p.chamadas[0][1][0]["mapa"]["portas"]
    assert portas["1"]["caminho"] == "3-1.1.4"
    assert not portas["2"]["caminho"]


@pytest.mark.usefixtures("gabinete_de_ensaio")
def test_escolher_entrada_sem_o_primeiro_tempo_recusa_dizendo(pac) -> None:
    p = PonteDosSete()
    with pytest.raises(RuntimeError) as caiu:
        _gesto_sete(pac, "escolher-entrada")(_ctx_sete(pac), {**CEGO, "entrada": "1"}, p)
    assert "dois tempos" in str(caiu.value)
    assert p.chamadas == []


@pytest.mark.usefixtures("gabinete_de_ensaio")
@pytest.mark.parametrize("nome", DO_GABINETE)
def test_os_seis_do_gabinete_estao_declarados_sem_eco(a08, nome) -> None:
    assert nome in a08.SEM_ECO


@pytest.mark.usefixtures("gabinete_de_ensaio")
def test_todo_sem_eco_desta_aba_tem_razao_escrita(a08) -> None:
    razoes = a08.RAZAO_DO_SEM_ECO
    assert set(a08.SEM_ECO) == set(razoes)
    mudos = [nome for nome, razao in razoes.items() if len(razao.split()) < 4]
    assert mudos == []


@pytest.mark.usefixtures("gabinete_de_ensaio")
def test_nenhum_dos_sete_e_o_monte_c(pac, a08) -> None:
    mentirosos = []
    for nome in DO_GABINETE:
        p = PonteDosSete()
        try:
            _gesto_sete(pac, nome)(_ctx_sete(pac), {**CEGO, **DIRIGIDO[nome]}, p)
        except (ValueError, RuntimeError):
            continue
        if not p.chamadas and nome not in a08.SEM_ECO:
            mentirosos.append(nome)
    assert mentirosos == []


CHAVE_DO_DONGLE = "1a86:e429"


def _sem_mapa() -> dict[str, tuple[int, ...] | None]:
    return {}


def _ate_o_ponha(d: Any, t0: float = 0.0) -> float:
    from hefesto_dualsense4unix.integrations import receptor_sem_fio as rsf

    d.iniciar(CHAVE_DO_DONGLE, t0)
    d.andar(t0 + 1, _sem_mapa, False)
    d.andar(t0 + 1 + rsf.ESPERA_ATE_O_MAPA_SOLTAR_S, _sem_mapa, False)
    assert d.passo == rsf.PASSO_PONHA
    return t0 + 1 + rsf.ESPERA_ATE_O_MAPA_SOLTAR_S


def _passos(logs: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    return [(e["de"], e["passo"], e["motivo"]) for e in logs if e["event"] == "descoberta_passo"]


def test_o_receptor_que_nao_volta_espera_longa_e_cancela_dizendo_por_que() -> None:
    import structlog
    from hefesto_dualsense4unix.integrations import receptor_sem_fio as rsf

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


def test_o_receptor_que_nao_sai_cancela_com_a_causa_dele() -> None:
    from hefesto_dualsense4unix.integrations import receptor_sem_fio as rsf

    d = rsf.Descoberta()
    d.iniciar(CHAVE_DO_DONGLE, 0.0)
    d.andar(rsf.ESPERA_LONGA_S, _sem_mapa, True)
    assert d.longa and d.passo == rsf.PASSO_TIRE
    d.andar(rsf.ESPERA_DO_GESTO_S, _sem_mapa, True)
    assert (d.passo, d.causa) == (rsf.PASSO_NADA, rsf.CAUSA_NAO_SAIU)


def test_o_botao_cancelar_nao_deixa_causa_e_o_recomeco_limpa_a_espera() -> None:
    from hefesto_dualsense4unix.integrations import receptor_sem_fio as rsf

    d = rsf.Descoberta()
    t = _ate_o_ponha(d)
    d.andar(t + rsf.ESPERA_LONGA_S, _sem_mapa, False)
    d.cancelar(t + 30)
    assert (d.passo, d.causa, d.longa) == ("", "", False)
    d.iniciar(CHAVE_DO_DONGLE, 500.0)
    assert (d.passo, d.causa, d.longa, d.desde) == (rsf.PASSO_TIRE, "", False, 500.0)


def test_cada_troca_de_passo_vai_ao_diario_do_comeco_ao_fim() -> None:
    import structlog
    from hefesto_dualsense4unix.integrations import receptor_sem_fio as rsf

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


def _no_ponha_na_tela(a08_lista: Any, monkeypatch: pytest.MonkeyPatch, radios: tuple[Any, ...]
                      ) -> Any:
    from hefesto_dualsense4unix.integrations import receptor_sem_fio as rsf
    from hefesto_dualsense4unix.integrations.mesa_de_radio import Mesa

    _montar(a08_lista, monkeypatch)
    mesa = Mesa(radios=radios)
    monkeypatch.setattr(a08_lista, "_mesa_do_radio", lambda recarregar=False: mesa)
    monkeypatch.setattr(a08_lista, "_WIFI_NO_GESTO", {})
    d = rsf.Descoberta()
    monkeypatch.setattr(a08_lista, "_DESCOBERTA", d)
    _ate_o_ponha(d, time.monotonic() - 100)
    return d


def test_o_receptor_que_volta_noutra_porta_anda_para_a_medida(
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.integrations import receptor_sem_fio as rsf
    from hefesto_dualsense4unix.integrations.mesa_de_radio import RadioUsb

    outra_porta = RadioUsb(no="/sys/bus/usb/devices/3-2", vid="1a86", pid="e429", busnum=3,
                           devpath="2")
    d = _no_ponha_na_tela(a08_lista, monkeypatch, (outra_porta,))
    _cena(a08_lista, _estado({}))
    assert d.passo == rsf.PASSO_MEDINDO_COM


def test_a_leitura_pendurada_passa_do_teto_e_nao_vale_o_valor_velho(
    a08_lista: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    import structlog
    from hefesto_dualsense4unix.integrations import receptor_sem_fio as rsf
    from hefesto_dualsense4unix.integrations.mesa_de_radio import RadioUsb
    from hefesto_dualsense4unix.interface.pacotes import em_fundo

    velho = RadioUsb(no="/sys/bus/usb/devices/1-4", vid="1a86", pid="e429", busnum=1,
                     devpath="4")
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


def test_o_voo_que_pendura_tem_idade_e_some_quando_a_leitura_volta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.interface.pacotes import em_fundo

    monkeypatch.setattr(em_fundo, "LER_NA_HORA", False)
    monkeypatch.setattr(em_fundo, "_FUNDO", {})
    monkeypatch.setattr(em_fundo, "_FUNDO_EM_VOO", set())
    monkeypatch.setattr(em_fundo, "_VOO_DESDE", {})
    monkeypatch.setattr(em_fundo, "_GERACAO", {})
    solta = threading.Event()
    assert em_fundo.em_fundo("pendura", lambda: solta.wait(5) and "lido", 0.0) is None
    try:
        assert _esperar(lambda: em_fundo.pendurada("pendura", 0.0))
        assert em_fundo.pendurada("pendura", 60.0) is None
    finally:
        solta.set()
    assert _esperar(lambda: "pendura" not in em_fundo._FUNDO_EM_VOO)
    assert em_fundo.pendurada("pendura", 0.0) is None and not em_fundo._VOO_DESDE


def _textos_da_lista(no: Any) -> set[str]:
    import ast

    saida: set[str] = set()
    for e in no.elts:
        for f in e.elts if isinstance(e, ast.Tuple | ast.List) else (e,):
            if isinstance(f, ast.Constant) and isinstance(f.value, str):
                saida.add(f.value)
    return saida


def test_os_tipos_de_radio_moram_numa_tupla_so() -> None:
    import ast
    from typing import get_args

    from hefesto_dualsense4unix.interface import dados_do_mapa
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
        for no in ast.walk(ast.parse(p.read_text(encoding="utf-8")))
        if isinstance(no, ast.Tuple | ast.List | ast.Set)
        and any(m <= _textos_da_lista(no) for m in marcas))
    assert copias == []


TIPOS_NA_PERGUNTA = ("Wi-Fi", "Teclado", "Mouse", "Controle", "Volante", "Fone", "Caixa de som",
                     "Microfone", "Webcam", "Receptor 2.4G", "Celular", "Relógio", "Balança",
                     "Pulseira", "Pessoal", "Outro aparelho", "Não sei")
GLIFO_NA_PERGUNTA = {"Controle": "ds", "Volante": "volante", "Microfone": "mic",
                     "Receptor 2.4G": "receptor", "Balança": "balanca", "Pulseira": "pulseira",
                     "Pessoal": "pessoal", "Outro aparelho": "cubo", "Não sei": "ajuda"}


def _botoes_da_grade(html: str) -> list[tuple[str, str, str, str]]:
    return re.findall(r'<button class="btn" data-gesto="vizinho-o-que-e" data-alvo="E1" '
                      r'value="([^"]+)"><svg class="i ?([^"]*)" aria-hidden="true">'
                      r'<use href="#rd-([^"]+)"/></svg><span>([^<]+)</span></button>', html)


def test_o_painel_o_que_e_traz_os_dezessete_tipos_na_ordem_com_o_glifo_de_cada_um() -> None:
    grade = a08_aprovado.grade_do_o_que_e("E1")
    botoes = _botoes_da_grade(grade)
    assert [b[0] for b in botoes] == [b[3] for b in botoes] == list(TIPOS_NA_PERGUNTA)
    glifos = {valor: glifo for valor, _classe, glifo, _rotulo in botoes}
    assert {k: glifos[k] for k in GLIFO_NA_PERGUNTA} == GLIFO_NA_PERGUNTA
    assert [c for v, c, _g, _r in botoes if c] == ["ds"] and botoes[3][0] == "Controle"
    assert len(set(glifos.values())) == len(glifos)
    pagina = PAGINA_aprovado.read_text(encoding="utf-8")
    assert grade in pagina
    assert [g for g in glifos.values() if f'<symbol id="rd-{g}"' not in pagina] == []


def test_o_tipo_novo_grava_e_a_declaracao_o_aceita(pac, a08, um_vizinho) -> None:
    ponte = PonteDeMentira()
    _clicar(pac, a08, ponte, "Pessoal")
    _clicar(pac, a08, ponte, "Outro aparelho")
    _clicar(pac, a08, ponte, "Receptor 2.4G")
    assert [d["mesa"]["radios"]["3554:fa09"]["tipo"] for d in _declarou(ponte)] == [
        "pessoal", "outro", "receptor"]
    for tipo, _rotulo in utils_maquina.TIPOS_DE_RADIO:
        assert utils_maquina.RadioDeclarado(tipo=tipo).tipo == tipo


def test_o_outro_aparelho_usa_o_cubo_e_o_nao_sei_o_ponto_de_interrogacao() -> None:
    a08 = a08_aprovado
    assert (a08.glifo_do_tipo("outro"), a08.glifo_do_tipo("nao_sei"), a08.glifo_do_tipo("")) == (
        "cubo", "ajuda", "ajuda")
    assert a08.nome_do_tipo("outro") == "Outro aparelho"
    assert a08.nome_do_grupo({"tipo": "outro"}) == ("Outro aparelho", "do_usuario", "cubo")
    assert a08.nome_do_grupo({"tipo": "relogio"})[0] == "Relógio"
    linha = a08._a_faixa_do_aparelho({"enlaces": {}}, "L1", {"id": "aa:bb:cc:00:01:01",
                                                            "tipo": "outro"})
    assert linha.nome == "Outro aparelho"
    assert 'href="#rd-cubo"' in a08._lista_dos_que_perdem([(linha, 5)])


def test_o_radio_declarado_controle_ou_receptor_entra_na_regua_sem_quebrar() -> None:
    a08 = a08_aprovado
    cena = {"vizinhos": [{"id": "E9", "tipo": "controle"}, {"id": "E8", "tipo": "receptor"}]}
    linhas = {o.id: (o, rot) for o, rot in a08._os_outros_radios(cena)}
    assert linhas["E9"][0].tipo == "gamepad" and 'href="#rd-ds"' in linhas["E9"][1]
    assert linhas["E8"][0].sem_faixa == a08.faixas_do_ar.NAO_DESCOBERTA
    assert a08._se_descobre({"id": "E8", "tipo": "receptor"})


def test_a_barra_dos_canais_diz_quantos_de_79() -> None:
    a08 = a08_aprovado
    linha = dataclasses.make_dataclass("L", ["tipo", "nome"])("teclado", "Teclado")
    lista = a08._lista_dos_que_perdem([(linha, 5), (linha, 1), (linha, 79)])
    assert re.findall(r'--parte:(\d+)%"><i></i></span>(\d+) de (\d+) canais', lista) == [
        ("6", "5", "79"), ("4", "1", "79"), ("100", "79", "79")]
    assert "\u2212" not in lista and a08.CANAIS_DO_BT == 79


def _descoberta_em_campos(d: Any) -> dict[str, str]:
    import unittest.mock

    with unittest.mock.patch.object(a08_aprovado, "_DESCOBERTA", d), \
            unittest.mock.patch.object(a08_aprovado, "_WIFI_NO_GESTO", {}):
        return {k: v for k, v in a08_aprovado.campos_da_descoberta({"vizinhos": []}).items()}


def test_a_fala_muda_aos_20_s_e_o_prazo_deixa_a_causa_nos_campos() -> None:
    from hefesto_dualsense4unix.integrations import receptor_sem_fio as rsf

    d = rsf.Descoberta()
    t = _ate_o_ponha(d)
    d.andar(t + rsf.ESPERA_LONGA_S - 1, _sem_mapa, False)
    assert _descoberta_em_campos(d)["descoberta-longa"] == ""
    d.andar(t + rsf.ESPERA_LONGA_S, _sem_mapa, False)
    assert _descoberta_em_campos(d)["descoberta-longa"] == "sim"
    d.andar(t + rsf.ESPERA_DO_GESTO_S, _sem_mapa, False)
    campos = _descoberta_em_campos(d)
    assert (campos["descoberta-passo"], campos["descoberta-causa"], campos["descoberta-alvo"],
            campos["descoberta-fim"], campos["descoberta-longa"]) == (
        rsf.PASSO_NADA, rsf.CAUSA_NAO_VOLTOU, CHAVE_DO_DONGLE, "", "")



def test_o_wifi_no_prazo_nao_fala_do_encaixe_da_usb(monkeypatch) -> None:
    from hefesto_dualsense4unix.integrations import receptor_sem_fio as rsf

    a08 = a08_aprovado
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
  return JSON.stringify({aberta: ve(cx), falas: lista('.df-fala'), botoes: lista('.tn-rod .btn')});
})()"""


def _a_janela_em(campos: dict[str, str]) -> str:
    return f"(function(){{ ({APLICAR})({json.dumps(campos)}); return {LER_A_JANELA_DA_FAIXA}; }})()"


def test_a_janela_da_faixa_fala_aos_20_s_e_fica_aberta_no_prazo_com_a_causa() -> None:
    from hefesto_dualsense4unix.integrations import receptor_sem_fio as rsf

    if not PAGINA_aprovado.exists():
        pytest.skip("a 08 não foi gerada")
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
    antes, longa, nao_voltou, nao_saiu = (
        json.loads(r) if isinstance(r, str) else r for r in _no_webkit(PAGINA_aprovado, VISTA, passos))
    assert antes["falas"] == ["Ponha o receptor de volta | Na mesma entrada USB."]
    assert longa["falas"] == ["Nada chegou ainda | Encaixe até o fim. Qualquer entrada USB serve."]
    assert antes["botoes"] == longa["botoes"] == ["Cancelar"]
    assert nao_voltou["aberta"] and nao_saiu["aberta"]
    assert nao_voltou["falas"] == ["Não chegou nada | Confira o encaixe ou use outra entrada."]
    assert nao_saiu["falas"] == ["Ele não saiu da USB | Puxe o receptor até o fim."]
    assert nao_voltou["botoes"] == nao_saiu["botoes"] == ["Tentar de novo", "Pronto"]


def test_o_tentar_de_novo_recomeca_mesmo_com_o_receptor_fora(pac, a08, monkeypatch) -> None:
    from hefesto_dualsense4unix.integrations import receptor_sem_fio as rsf

    d = rsf.Descoberta()
    t = _ate_o_ponha(d, time.monotonic() - 1000)
    d.andar(t + rsf.ESPERA_DO_GESTO_S, _sem_mapa, False)
    visto = {"id": CHAVE_DO_DONGLE, "receptor": True, "tipo": "teclado"}
    monkeypatch.setattr(a08, "_DESCOBERTA", d)
    monkeypatch.setattr(a08, "_WIFI_NO_GESTO", {})
    monkeypatch.setattr(a08, "_VISTO_NO_GESTO", {CHAVE_DO_DONGLE: visto})
    assert a08._o_receptor_tirado([]) == visto
    monkeypatch.setattr(a08, "_CENA_NA_TELA", {"vizinhos": [], "descobrindo_ausente": visto})
    tentar = a08.campos_da_descoberta({"vizinhos": [], "descobrindo_ausente": visto})
    assert tentar["descoberta-quem"] == "Teclado"
    fn = pac.gesto_da_pagina(PAGINA, "receptor-descobrir")
    fn(pac.Contexto(state={}, mesa=[], conectados=[], estados={}),
       {"alvo": tentar["descoberta-alvo"], "evento": "click"}, PonteDeMentira())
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
    cabe: caixa.top >= m.top - 1 && caixa.bottom <= m.bottom + 1});
})()"""


@pytest.mark.parametrize("vista", [VISTA, (950, 809)], ids=["1212", "950"])
def test_a_grade_do_o_que_e_cabe_sem_rolar_em_duas_colunas_iguais(vista) -> None:
    if not PAGINA_aprovado.exists():
        pytest.skip("a 08 não foi gerada")
    lido = _no_webkit(PAGINA_aprovado, vista, [ABRIR_O_QUE_E])[0]
    lido = json.loads(lido) if isinstance(lido, str) else lido
    assert lido["aberto"] and lido["botoes"] == len(TIPOS_NA_PERGUNTA)
    assert lido["colunas"] == 2 and len(lido["larguras"]) == 1
    assert lido["corpo_pede"] <= lido["corpo_tem"] + 1
    assert lido["painel_pede"] <= lido["painel_tem"] + 1
    assert lido["dentro"] and lido["inteiros"] and lido["cabe"], json.dumps(lido)


FOLHA_CLARA_DE_TESTE = (":root{--app-bg:#eef0f5 !important;--panel:#ffffff !important;--elevated:#f5f6fa !important;"
                        "--border-sutil:#e1e4ec !important;--fg:#1c1e29 !important;--texto-suave:#383c4c !important;"
                        "--texto-mudo:#545a70 !important}")


def _plasticos_conhecidos() -> dict[str, str]:
    import csv

    from hefesto_dualsense4unix.integrations import cor_do_plastico

    with open(cor_do_plastico.TABELA_DAS_CORES, encoding="utf-8") as f:
        ids = sorted({linha["id"] for linha in csv.DictReader(f)})
    cores = {i: a08_aprovado._hex_do_plastico(i) for i in ids}
    return {i: c for i, c in cores.items() if c}


def _medir_os_glifos(folha: str, cores: dict[str, str]) -> str:
    glifos = "".join(f'<li data-mk="{i}">{a08_aprovado._silhueta({"cor": c})}</li>' for i, c in cores.items())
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


def _rgb(css: str) -> tuple[int, int, int]:
    r, g, b = (int(float(x)) for x in re.findall(r"[\d.]+", css)[:3])
    return r, g, b


def test_o_minimo_do_contorno_e_o_mesmo_da_borda_do_plastico() -> None:
    from hefesto_dualsense4unix.integrations import cor_do_plastico
    from hefesto_dualsense4unix.interface import janela

    js = (pathlib.Path(a08_aprovado.__file__).parents[1] / "base-comum.js").read_text(encoding="utf-8")
    assert float(re.search(r"const MINIMO = ([\d.]+);", js).group(1)) == cor_do_plastico.RAZAO_DA_BORDA
    assert "__hefContorno" in janela.CONTORNAR_DE_NOVO

    class Folhas:
        def remove_all_style_sheets(self) -> None:
            return None

    class Ponte:
        def __init__(self) -> None:
            self.ucm = Folhas()
            self.rodados: list[str] = []

        def _por_as_folhas(self) -> None:
            return None

        def rodar(self, js: str) -> None:
            self.rodados.append(js)

    ponte = Ponte()
    janela.PonteDaTela.trocar_o_tema(ponte, "", None)
    assert ponte.rodados == [janela.CONTORNAR_DE_NOVO]


@pytest.mark.parametrize("tema", ["escuro", "claro"])
def test_o_controle_de_toda_cor_conhecida_aparece_nos_dois_temas(tema) -> None:
    from hefesto_dualsense4unix.integrations.cor_do_plastico import RAZAO_DA_BORDA
    from hefesto_dualsense4unix.utils.color_contrast import razao_contraste

    if not PAGINA_aprovado.exists():
        pytest.skip("a 08 não foi gerada")
    cores = _plasticos_conhecidos()
    assert {"white", "cosmic-red", "starlight-blue"} <= set(cores)
    lido = _no_webkit(PAGINA_aprovado, VISTA, [_medir_os_glifos(FOLHA_CLARA_DE_TESTE if tema == "claro" else "", cores)])[0]
    glifos = json.loads(lido) if isinstance(lido, str) else lido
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
