from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import entrada_a_entrada as ee
from hefesto_dualsense4unix.integrations import mapa_das_portas as junta
from hefesto_dualsense4unix.integrations.lugar_declarado import declarar_a_maquina
from hefesto_dualsense4unix.integrations.mesa_de_radio import Adaptador
from hefesto_dualsense4unix.utils import maquina as utils_maquina
from hefesto_dualsense4unix.utils.maquina import (
    MaquinaConfig,
    caminho_da_maquina,
    carregar_maquina,
    lugar_de,
)
from tests.unit.test_entrada_a_entrada_02_as_telas_aprovadas import (
    BOOT_1,
    DONGLE_BT,
    DUALSENSE,
    HUB,
    PCI_A,
    PCI_B,
    Gabinete,
)


STORM = {"3-4.1": 5}

PENDRIVE = ("aa01", "0001", ("08", "06", "50"))


@pytest.fixture()
def disco(tmp_path: Path) -> Path:
    alvo = caminho_da_maquina()
    assert alvo.is_relative_to(tmp_path), f"o maquina.json da régua não está desviado: {alvo}"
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
        assert gravacao.gravou, gravacao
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
    assert len(gravacoes) == 3, "cada gesto é UMA gravação: número, face, lugar e nome juntos"
    assert all(set(g) == {"mapa"} for g in gravacoes), gravacoes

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
    assert foto["porta"]["nos"] == ["3-4-port3", "4-4-port3"], (
        "a porta da vez é a que APARECEU, não a primeira da leitura"
    )
    assert fluxo.olhar()["porta"]["nos"] == ["3-4-port3", "4-4-port3"]

    sozinho = Gabinete(mesa.raiz.parent / "outra", BOOT_1)
    sozinho.plugar(1, "3", DUALSENSE)
    assert _fluxo(sozinho).comecar()["porta"]["aparelho"] == "1-3", (
        "com UM controle já encaixado, a porta dele é a da vez"
    )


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
    assert dongle is not None and placa is not None, "a ocupada sem número também é porta"
    assert dongle.numero is None and dongle.chave == dongle.lugar
    assert (dongle.bluetooth, dongle.storm, dongle.hub) == (junta.BLUETOOTH_DONGLE, 5, "3-4")
    assert placa.bluetooth == junta.BLUETOOTH_DA_PLACA
    assert mapa.bluetooth_sem_porta == 1, "o adaptador sem USB é o da placa"

    assert fluxo.estado()["portas"] == mapa.como_dicionario()["portas"], (
        "a tela e os leitores leem a MESMA coisa pelo mesmo nome"
    )


def test_a_raiz_desviada_nao_le_o_log_desta_maquina(mesa: Gabinete) -> None:
    mapa = ee.ler_o_mapa(
        maquina=MaquinaConfig(), raiz_usb=str(mesa.lista), adaptadores=()
    )
    assert {p.aparelho for p in mapa.portas} == {"3-2", "3-4", "3-4.1"}, (
        "a raiz desviada tem de LER o /sys de mentira — lista vazia passaria calada"
    )
    assert {p.controlador for p in mapa.portas} == {PCI_B}
    assert all(p.storm is None for p in mapa.portas), "outra raiz: o -71 é não medido"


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
    ), "renomear mexeu em mais do que o nome"

    assert fluxo.gravar(chave="2", lugar=ee.LUGAR_TOPO).gravou
    faces = {f.nome: f.portas for f in carregar_maquina().mapa.faces}
    assert faces[ee.LUGAR_TOPO] == ["2"] and faces[ee.LUGAR_FRENTE] == ["1"]
    assert faces[ee.LUGAR_HUB] == ["3"]
    assert faces[ee.LUGAR_TRASEIRA] == [], "a face de antes fica, vazia — é o desenho do mapa"

    mesa.plugar(1, "5", DUALSENSE)
    foto = fluxo.olhar()
    assert (foto["porta"]["numero"], foto["porta"]["nome"]) == ("1", "Frente")
    assert fluxo.gravar(lugar=ee.LUGAR_LATERAL).gravou
    documento = carregar_maquina()
    assert documento.mapa.portas["1"].nome == "Frente", "mudar o lugar não apaga o nome"
    assert documento.mapa.portas["1"].lugar == lugar_1, "a revisita não troca o número"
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
    assert faces_depois == faces_antes, "a revisita apagou as outras faces"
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
        assert depois.mapa.portas[numero] == porta, numero
    hub_antes = next(f for f in antes.mapa.faces if f.nome == ee.FACE_HUB)
    hub_depois = next(f for f in depois.mapa.faces if f.nome == ee.FACE_HUB)
    assert hub_depois == hub_antes


def test_o_lugar_e_universal_e_o_do_usuario_continua_aceito(mesa: Gabinete, disco: Path) -> None:
    assert len(set(ee.LUGARES_DA_PORTA)) == len(ee.LUGARES_DA_PORTA) == 7
    for antigo in (ee.FACE_FRENTE, ee.FACE_ATRAS, ee.FACE_HUB):
        assert antigo in ee.LUGARES_DA_PORTA, "a grafia de antes fica, ou a face da porta fica órfã"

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
    assert not documento.mapa.faces, "sem o «onde fica», o produto não inventa face pela porta"
    assert fluxo.gravar(lugar=ee.FACE_ESCRIVANINHA).gravou, "a quarta resposta de antes"
    assert carregar_maquina().mapa.portas["1"].nome == "só o nome, porta nova"
    assert fluxo.estado()["lugares"] == [*ee.LUGARES_DA_PORTA, ee.FACE_ESCRIVANINHA], (
        "a face que a porta já tem continua escolhível para a próxima porta"
    )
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
    assert dongle is not None, "a porta que só foi nomeada sumiu do mapa"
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
    assert (sem_no.ocupada, sem_no.usb, sem_no.storm) == (None, "", None), (
        "o hub desligado: nada foi lido, e não sei não é zero"
    )
    assert [p.lugar for p in mapa.portas].count(lugar_do_dongle) == 1

    assert fluxo.gravar(chave=lugar_do_dongle, nome="Dongle da TV").gravou
    documento = carregar_maquina()
    assert documento.mapa.portas["1"].nome == "Dongle da TV"
    assert documento.mapa.portas["1"].lugar == lugar_do_dongle
    assert not documento.mapa.faces, "renomear não inventa face"


def test_so_o_nome_nao_desfaz_o_nao_alcanco(mesa: Gabinete, disco: Path) -> None:
    vaga = lugar_de(PCI_B, "4.3")
    fluxo = _fluxo(mesa)
    fluxo.comecar()
    assert declarar_a_maquina({"mapa": {"fora": [vaga]}}).gravou
    assert fluxo.gravar(chave=vaga, nome="Atrás do hub").gravou
    documento = carregar_maquina()
    assert documento.mapa.fora == [vaga], "só o nome desfez o «Não alcanço»"
    numero = utils_maquina.entrada_do_lugar(documento, vaga)
    assert numero is not None and documento.mapa.portas[numero].nome == "Atrás do hub"
    assert not documento.mapa.faces, "o nome não inventa face"
    porta = ee.ler_o_mapa(
        censo=mesa.ler(), entradas=mesa.entradas(), storm=STORM, adaptadores=()
    ).porta(vaga)
    assert porta is not None and porta.fora and porta.nome == "Atrás do hub", porta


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
    assert (sem_saber.e_bluetooth, sem_saber.bluetooth) == (True, ""), (
        "entrada unknown: o produto não sabe se é da placa ou dongle"
    )
    assert atras_do_hub.bluetooth == junta.BLUETOOTH_DONGLE, (
        "o hub numa entrada hotplug foi encaixado de fora — o que pende dele é dongle"
    )
    assert no_hub_de_fora.bluetooth == junta.BLUETOOTH_DONGLE
    no_hub_interno = mapa.porta(lugar_de(PCI_A, "3.1"))
    assert no_hub_interno is not None and no_hub_interno.bluetooth == "", (
        "o hub interno hospeda o rádio da placa E o painel da frente: não sei"
    )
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
    ), "a revisita pela lista trocou o caminho da porta"
    lugar_2 = lugar_de(PCI_A, "1")
    assert carregar_maquina().mapa.portas["2"].caminho == "1-1"
    assert depois["mapa"]["portas"]["2"]["lugar"] == lugar_2
    assert depois["mapa"]["portas"]["2"]["nome"] == "Atrás, a de cima"
    assert depois["mapa"]["fora"] == [lugar_2], "renomear desfez o «Não alcanço»"

    mesa.plugar(4, "3", PENDRIVE)
    assert fluxo.gravar(chave=lugar_de(PCI_B, "3"), lugar=ee.LUGAR_LATERAL).gravou
    documento = carregar_maquina()
    numero = utils_maquina.entrada_do_lugar(documento, lugar_de(PCI_B, "3"))
    assert numero is not None and documento.mapa.portas[numero].caminho == "3-3"
