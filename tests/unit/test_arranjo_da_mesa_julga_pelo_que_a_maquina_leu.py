"""D-2511-O-ARRANJO-JULGA-PELO-QUE-ESTA-MAQUINA-LEU-E-RESPONDEU: o arranjo julga pelo que leu.

O motor trazia duas frases da máquina de teste de 24/08 como se fossem leitura desta: o dongle no
«hub» do barramento ganhava +60 e «no alto do rack», o do gabinete ficava «na altura da
escrivaninha», e a linha do Wi-Fi no hub escrevia os caminhos `4-1` e `4-1.1` de lá. A altura vem
da resposta de quem usa (`mesa.altura_da_antena`), e o caminho, da leitura.

MORDIDAS: devolver `p.onde == "hub"` à regra do dongle, o literal «alto do rack» ao veredito ou
os caminhos de 24/08 à linha do Wi-Fi reprova o caso que o nomeia.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import arranjo_da_mesa as motor
from hefesto_dualsense4unix.integrations import censo_do_barramento as censo
from hefesto_dualsense4unix.integrations import mapa_das_portas
from hefesto_dualsense4unix.interface import arranjo_desta_maquina
from tests.unit import mesa_do_mockup as mock
from tests.unit.test_arranjo_da_mesa_bate_com_o_mockup import (
    _mesa,
    _receita_do_ouro,
    _veredito,
    como_o_mockup_planeja,
    como_o_mockup_receita,
    ouro,
)

ALTURAS = ("acima", "abaixo", None)
PALAVRAS_DE_24_08 = ("rack", "escrivaninha", "5000M", "4-1")


def _julga_o_dongle(entrada: str, altura: str | None) -> motor.Veredito | None:
    mesa = _mesa(altura=altura)
    achada = motor.por_num(mesa.faces, entrada)
    assert achada is not None
    return motor.julgar(achada, "bt", mesa)


def _texto_de_tudo(altura: str | None) -> str:
    mesa = _mesa(altura=altura)
    partes: list[str] = []
    for entrada in motor.todas_as_entradas(mesa.faces):
        veredito = motor.julgar(entrada, "bt", mesa)
        if veredito is not None:
            partes.append(veredito.porque)
    for movimento in motor.receita(mesa):
        partes.append(movimento.titulo)
        partes.extend(linha.texto for linha in movimento.linhas)
    partes.extend(motor.consequencias(mesa))
    plano = motor.planejar(mesa)
    for motivo in plano.motivo.values():
        partes.extend(razao.texto for razao in motivo.razoes)
    return "\n".join(partes)


@pytest.mark.parametrize("altura", ALTURAS, ids=str)
def test_o_motor_diz_o_mesmo_do_javascript_em_cada_resposta(altura: str | None) -> None:
    """D-2511-O-ARRANJO-JULGA-PELO-QUE-ESTA-MAQUINA-LEU-E-RESPONDEU: porte e página iguais.

    O ouro vem da página do mapa rodada em `node` com a altura trocada: plano, receita, o que
    se perde e o veredito de quatro entradas livres dizem o mesmo no Python e no JavaScript.
    """
    mesa = _mesa(altura=altura)
    chave = f"altura/{'null' if altura is None else altura}"
    assert como_o_mockup_planeja(motor.planejar(mesa)) == ouro(f"{chave}/planejar")
    assert como_o_mockup_receita(motor.receita(mesa)) == _receita_do_ouro(f"{chave}/receita")
    assert motor.consequencias(mesa) == ouro(f"{chave}/consequencias")
    for n in ("3", "5", "11", "13"):
        assert _veredito(_julga_o_dongle(n, altura)) == ouro(f"{chave}/julgar/{n}")


def test_sem_resposta_o_hub_do_barramento_nao_ganha_o_alto_nem_a_frase() -> None:
    """D-2511-O-ARRANJO-JULGA-PELO-QUE-ESTA-MAQUINA-LEU-E-RESPONDEU: sem resposta, sem altura.

    Com `altura_da_antena=None` o dongle numa entrada do hub não ganha os +60 nem «Melhor
    lugar», e nenhuma frase do arranjo traz o rack, a escrivaninha ou os caminhos de 24/08.
    """
    for entrada in ("3", "11", "13"):
        veredito = _julga_o_dongle(entrada, None)
        assert veredito is not None
        assert (veredito.v, veredito.texto, veredito.porque) == (
            "serve", "Serve", motor.FRASE_SEM_ALTURA), entrada
    assert not any(
        razao.texto == motor.FRASE_DA_ALTURA["acima"]
        for motivo in motor.planejar(_mesa(altura=None)).motivo.values()
        for razao in motivo.razoes
    )
    texto = _texto_de_tudo(None)
    for palavra in PALAVRAS_DE_24_08:
        assert palavra not in texto, palavra


def test_com_a_resposta_a_frase_segue_o_que_foi_respondido() -> None:
    """D-2511-O-ARRANJO-JULGA-PELO-QUE-ESTA-MAQUINA-LEU-E-RESPONDEU: a frase repete a resposta.

    Toda entrada livre, hub ou gabinete, diz «Serve» com a frase da resposta (desenho A): a
    resposta vale para todas, e não faz de nenhuma a melhor; `acima` conta o +60 entre as razões.
    """
    for entrada in ("3", "11", "13"):
        abaixo = _julga_o_dongle(entrada, "abaixo")
        acima = _julga_o_dongle(entrada, "acima")
        assert abaixo is not None and acima is not None
        assert (abaixo.v, abaixo.porque) == ("serve", motor.FRASE_DA_ALTURA["abaixo"])
        assert (acima.v, acima.porque) == ("serve", motor.FRASE_DA_ALTURA["acima"])
    assert "abaixo da cabeça" in " ".join(motor.consequencias(_mesa(altura="abaixo")))
    assert "cabeça" not in " ".join(motor.consequencias(_mesa(altura="acima")))
    razoes = [
        razao.texto
        for motivo in motor.planejar(_mesa(altura="acima")).motivo.values()
        for razao in motivo.razoes
    ]
    assert motor.FRASE_DA_ALTURA["acima"] in razoes


def test_o_wifi_num_hub_traz_o_caminho_lido_aqui_e_nao_o_de_24_08() -> None:
    """D-2511-O-ARRANJO-JULGA-PELO-QUE-ESTA-MAQUINA-LEU-E-RESPONDEU: o caminho é o da leitura."""
    mapa: dict[str, Any] = {**mock.MAPA, "11": "7-2.3"}
    leitura = {**mock.LEITURA_ANTES, "wifi": "7-2.3"}
    mesa = _mesa(mapa=mapa, leitura=leitura)
    linhas = [
        linha for movimento in motor.receita(mesa) for linha in movimento.linhas
        if "no hub" in linha.texto and "tráfego" in linha.texto
    ]
    assert linhas, "o Wi-Fi no hub não gerou a linha de hoje"
    assert any("7-2.3" in linha.texto and linha.selo == motor.SELO_MEDIDO for linha in linhas)
    for linha in linhas:
        assert "4-1" not in linha.texto and "5000M" not in linha.texto, linha.texto


def test_o_wifi_num_hub_sem_caminho_lido_perde_os_numeros_e_o_selo_medido() -> None:
    """D-2511-O-ARRANJO-JULGA-PELO-QUE-ESTA-MAQUINA-LEU-E-RESPONDEU: sem leitura, sem «medido»."""
    mesa = _mesa(mapa={**mock.MAPA, "11": "7-2.3"}, leitura={
        chave: caminho for chave, caminho in mock.LEITURA_ANTES.items() if chave != "wifi"})
    aparelho = next(a for a in mesa.aparelhos if a.classe == "wifi")
    linha = motor._linha_de_hoje(mesa, aparelho, "11")
    assert linha.selo == motor.SELO_DERIVADO
    assert "<code>" not in linha.texto and "5000M" not in linha.texto


def test_o_exemplo_da_pagina_e_o_mapa_sao_a_mesma_resposta() -> None:
    """D-2511-O-ARRANJO-JULGA-PELO-QUE-ESTA-MAQUINA-LEU-E-RESPONDEU: a mesa do exemplo responde."""
    assert mock.ALTURA_DO_EXEMPLO == "abaixo"
    assert mock.mesa().altura == "abaixo"
    assert motor.Mesa(aparelhos=(), faces=(), mapa={}, leitura={}).altura is None


SEM_SUPERSPEED = ("wifi-usb2", "hub-usb2")
LEITURAS = {"agora": mock.LEITURA_AGORA, "antes": mock.LEITURA_ANTES}
ENTRADAS_DO_HUB = ("3", "10", "11", "12", "13", "14")
NA_MAO = ("wifi", "bt", "mouse")


def _hub_a_480(face: motor.Face) -> motor.Face:
    def abaixa(e: motor.Entrada) -> motor.Entrada:
        if e.onde != "hub":
            return e
        return replace(e, usb=2, filho=None if e.filho is None else abaixa(e.filho))

    return replace(face, entradas=tuple(abaixa(e) for e in face.entradas))


def _mesa_sem_superspeed(como: str, leitura: str, wifi_usb: int | None = 2) -> motor.Mesa:
    """A mesa da página viva com o Wi-Fi USB 2 sabido, sem velocidade sabida («wifi-sem-usb»), ou
    com o hub só de entradas USB 2."""
    aparelhos = mock.APARELHOS
    faces = mock.FACES_DA_PAGINA_VIVA
    if como == "wifi-sem-usb":
        wifi_usb = None
    if como in ("wifi-usb2", "wifi-sem-usb"):
        aparelhos = tuple(
            replace(a, usb=wifi_usb) if a.classe == "wifi" else a for a in aparelhos)
    else:
        faces = tuple(_hub_a_480(f) for f in faces)
    return mock.mesa(aparelhos=aparelhos, faces=faces, leitura=LEITURAS[leitura])


def _tudo_o_que_o_mapa_diz(mesa: motor.Mesa) -> str:
    partes: list[str] = []
    for entrada in motor.todas_as_entradas(mesa.faces):
        for mao in NA_MAO:
            veredito = motor.julgar(entrada, mao, mesa)
            if veredito is not None:
                partes.append(veredito.porque)
    for movimento in motor.receita(mesa):
        partes.append(movimento.titulo)
        partes.extend(linha.texto for linha in movimento.linhas)
    partes.extend(motor.consequencias(mesa))
    for motivo in motor.planejar(mesa).motivo.values():
        partes.extend(razao.texto for razao in motivo.razoes)
    return "\n".join(partes)


@pytest.mark.parametrize("leitura", sorted(LEITURAS))
@pytest.mark.parametrize("como", (*SEM_SUPERSPEED, "wifi-sem-usb"))
def test_sem_superspeed_no_hub_o_motor_diz_o_mesmo_do_javascript(como: str, leitura: str) -> None:
    """D-2811-O-WIFI-NO-HUB-SO-E-RUIDO-QUANDO-O-HUB-E-SUPERSPEED: porte e página iguais.

    O ouro vem da página rodada em `node` com o adaptador Wi-Fi USB 2 sabido, sem velocidade
    sabida, ou com o hub de entradas USB 2: plano, receita, o que se perde e o veredito das
    entradas livres do hub e do PC.
    """
    mesa = _mesa_sem_superspeed(como, leitura)
    chave = f"{como}/{leitura}"
    assert como_o_mockup_planeja(motor.planejar(mesa)) == ouro(f"{chave}/planejar")
    assert como_o_mockup_receita(motor.receita(mesa)) == _receita_do_ouro(f"{chave}/receita")
    assert motor.consequencias(mesa) == ouro(f"{chave}/consequencias")
    for n in ENTRADAS_DO_HUB:
        achada = motor.por_num(mesa.faces, n)
        assert achada is not None
        for mao in NA_MAO:
            assert _veredito(motor.julgar(achada, mao, mesa)) == ouro(
                f"{chave}/julgar/{n}/{mao}"), (n, mao)


@pytest.mark.parametrize("leitura", sorted(LEITURAS))
@pytest.mark.parametrize("como", SEM_SUPERSPEED)
def test_wifi_no_hub_sem_superspeed_nao_diz_superspeed_nem_5_gbps_nem_irradia(
    como: str, leitura: str,
) -> None:
    """D-2811-O-WIFI-NO-HUB-SO-E-RUIDO-QUANDO-O-HUB-E-SUPERSPEED: sem enlace de 5 Gbps no hub,
    nenhuma frase do mapa acusa o ruído de 2,4 GHz do tráfego do Wi-Fi."""
    texto = _tudo_o_que_o_mapa_diz(_mesa_sem_superspeed(como, leitura))
    for palavra in ("SuperSpeed", "5 Gbps", "irradia"):
        assert palavra not in texto, (como, leitura, palavra)


def test_wifi_sem_velocidade_sabida_segue_podendo_ser_superspeed() -> None:
    """D-2811-O-WIFI-NO-HUB-SO-E-RUIDO-QUANDO-O-HUB-E-SUPERSPEED: sem a velocidade do adaptador o
    mapa segue como antes (pode ser USB 3); só o USB 2 sabido perde o veredito de ruído."""
    texto = _tudo_o_que_o_mapa_diz(_mesa_sem_superspeed("wifi-usb2", "antes", wifi_usb=None))
    for palavra in ("SuperSpeed", "5 Gbps", "irradia"):
        assert palavra in texto, palavra


@pytest.mark.parametrize("n", ("10", "12", "14"))
def test_wifi_usb3_lido_a_480m_numa_entrada_usb2_segue_fora_do_hub(n: str) -> None:
    """O Archer T3U numa entrada preta da frente enumera a 480M: o censo não sabe se ele é USB 3,
    e a entrada azul do hub segue «Evite» para ele, nunca «Serve, que ele não usa»."""
    leitura = {**mock.LEITURA_ANTES, "wifi": "1-3", "mouse": "4-9"}
    aparelhos = tuple(replace(a, usb=None) if a.classe == "wifi" else a for a in mock.APARELHOS)
    mesa = mock.mesa(aparelhos=aparelhos, leitura=leitura)
    assert motor.entrada_de_em(motor.alocacao(mesa.mapa, mesa.leitura), "wifi") == "1"
    entrada = motor.por_num(mesa.faces, n)
    assert entrada is not None and entrada.usb == 3
    veredito = motor.julgar(entrada, "wifi", mesa)
    assert veredito is not None and veredito.v == "ruim" and "5 Gbps" in veredito.porque


_NOS_DO_FIRMWARE = {
    "1": ["usb9-port4"],
    "7": ["usb9-port6", "usb10-port2"],
}


def _ensaio_com_o_wifi(caminho: str, mbps: float) -> motor.Aparelho:
    from hefesto_dualsense4unix.utils.maquina import FaceDeclarada, MapaDaMesa, PortaDeclarada

    mapa = MapaDaMesa(
        faces=[FaceDeclarada(nome="Traseira", portas=["1", "7"])],
        portas={n: PortaDeclarada(nos=nos) for n, nos in _NOS_DO_FIRMWARE.items()},
    )
    lido = censo.Censo(
        aparelhos=(censo.Aparelho(
            no=f"/sys/{caminho}", nome_do_kernel=caminho, produto="Adaptador",
            classe="ff", subclasse="ff", protocolo="ff", ligado_como="wifi",
            velocidade_mbps=mbps),),
        barramentos=(
            censo.Barramento(no="/sys/usb9", nome_do_kernel="usb9", velocidade_mbps=480.0),
            censo.Barramento(no="/sys/usb10", nome_do_kernel="usb10", velocidade_mbps=5000.0),
        ),
    )
    ensaio = mapa_das_portas.mesa_do_motor(mapa, lido)
    usb = {e.n: e.usb for f in ensaio.mesa.faces for e in f.entradas}
    assert usb == {"1": 2, "7": 3}, usb
    (wifi,) = [a for a in ensaio.mesa.aparelhos if a.classe == "wifi"]
    return wifi


@pytest.mark.parametrize(
    ("caminho", "mbps", "alcanca"),
    [("10-2", 5000.0, 3), ("9-6", 480.0, 2), ("9-4", 480.0, None), ("9-9", 480.0, None),
     ("9-6", 0.0, None)],
    ids=["usb3-lido", "480m-na-entrada-usb3", "480m-na-entrada-usb2", "480m-fora-das-entradas",
         "nao-lido"],
)
def test_o_enlace_abaixo_de_5_gbps_so_prova_usb2_numa_entrada_usb3(
    caminho: str, mbps: float, alcanca: int | None,
) -> None:
    """D-2811-O-WIFI-NO-HUB-SO-E-RUIDO-QUANDO-O-HUB-E-SUPERSPEED: a entrada USB 2 limita o enlace,
    e o adaptador USB 3 ali enumera a 480M; só a entrada USB 3 prova que ele é USB 2."""
    assert _ensaio_com_o_wifi(caminho, mbps).usb == alcanca


def test_wifi_usb3_em_entrada_usb3_do_hub_segue_como_antes() -> None:
    """D-2811-O-WIFI-NO-HUB-SO-E-RUIDO-QUANDO-O-HUB-E-SUPERSPEED: o caso do ruído de verdade."""
    mesa = _mesa(leitura=mock.LEITURA_ANTES)
    texto = _tudo_o_que_o_mapa_diz(mesa)
    for frase in ("SuperSpeed", "5 Gbps", "irradia"):
        assert frase in texto, frase
    livre = motor.por_num(mesa.faces, "12")
    assert livre is not None
    dongle = motor.julgar(livre, "bt", mesa)
    assert dongle is not None and dongle.v == "ruim" and "SuperSpeed" in dongle.porque


def test_o_dongle_ao_lado_do_wifi_sem_superspeed_nao_leva_o_menos_120() -> None:
    """D-2811-O-WIFI-NO-HUB-SO-E-RUIDO-QUANDO-O-HUB-E-SUPERSPEED: a regra «sem o Wi-Fi usando o
    SuperSpeed do mesmo hub» tira 120 pontos só quando há SuperSpeed."""
    dongle = next(a for a in mock.APARELHOS if a.classe == "bt")
    com = _mesa(leitura=mock.LEITURA_ANTES)
    sem = _mesa_sem_superspeed("wifi-usb2", "antes")
    notas = []
    for mesa in (com, sem):
        entrada = motor.por_num(mesa.faces, "12")
        assert entrada is not None
        aloc = motor.alocacao(mesa.mapa, mesa.leitura)
        notas.append(motor.nota_de(mesa, dongle, entrada, {}, [], aloc).n)
    assert notas[1] - notas[0] == 120, notas


@pytest.mark.parametrize("como", SEM_SUPERSPEED)
def test_so_o_wifi_usb3_numa_entrada_usb3_do_hub_e_superspeed_no_hub(como: str) -> None:
    """D-2811-O-WIFI-NO-HUB-SO-E-RUIDO-QUANDO-O-HUB-E-SUPERSPEED: o predicado do motor."""
    base = _mesa(leitura=mock.LEITURA_ANTES)
    assert motor._superspeed_no_hub(base, {}, motor.alocacao(base.mapa, base.leitura))
    mesa = _mesa_sem_superspeed(como, "antes")
    assert not motor._superspeed_no_hub(mesa, {}, motor.alocacao(mesa.mapa, mesa.leitura))


def test_o_censo_leva_a_velocidade_do_adaptador_ate_o_aparelho_do_motor() -> None:
    """D-2811-O-WIFI-NO-HUB-SO-E-RUIDO-QUANDO-O-HUB-E-SUPERSPEED: 5000M é USB 3, o que enumerou
    abaixo é USB 2, e velocidade não lida é «não sei», nunca USB 3."""
    achados = {
        mbps: mapa_das_portas._aparelho_do_motor(
            censo.Aparelho(no="1-4", nome_do_kernel="1-4", produto="Adaptador",
                           velocidade_mbps=mbps, e_hub=False)).usb
        for mbps in (5000.0, 10000.0, 480.0, 12.0, 0.0)
    }
    assert achados == {5000.0: 3, 10000.0: 3, 480.0: 2, 12.0: 2, 0.0: None}


def test_a_pagina_viva_recebe_a_velocidade_do_adaptador() -> None:
    """D-2811-O-WIFI-NO-HUB-SO-E-RUIDO-QUANDO-O-HUB-E-SUPERSPEED: o `usb` chega ao JavaScript."""
    com = arranjo_desta_maquina._aparelho(
        motor.Aparelho("wifi", "Wi-Fi", "Adaptador", "wifi", usb=2), "wifi")
    sem = arranjo_desta_maquina._aparelho(
        motor.Aparelho("wifi", "Wi-Fi", "Adaptador", "wifi"), "wifi")
    assert com["usb"] == 2
    assert "usb" not in sem
