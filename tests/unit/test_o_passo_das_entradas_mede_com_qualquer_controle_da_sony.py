"""O passo das entradas USB — D-3011-AS-ENTRADAS-SE-MEDEM-COM-QUALQUER-CONTROLE-DA-SONY.

Qualquer controle da Sony marca a entrada (DualSense, Edge, DualShock 4) e nenhum outro aparelho; o
aviso chega depois de meio minuto sem controle novo; a entrada que não respondeu fica guardada com
nome e face, sem endereço do sistema, num arquivo que continua lendo o que já estava gravado; e o
«Serve» / «Vale evitar» sai da medida da própria entrada.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hefesto_dualsense4unix.integrations import entrada_a_entrada as ee
from hefesto_dualsense4unix.integrations.arranjo_da_mesa import julgar_o_controle_no_cabo
from hefesto_dualsense4unix.integrations.censo_do_barramento import Aparelho
from hefesto_dualsense4unix.integrations.mesa_de_radio import Adaptador
from hefesto_dualsense4unix.utils.maquina import caminho_da_maquina, carregar_maquina
from tests.unit.test_entrada_a_entrada_02_as_telas_aprovadas import (
    BOOT_1,
    DUALSENSE,
    Gabinete,
)

EDGE = ("054c", "0df2", ("03", "00", "00"))
DUALSHOCK_4_ANTIGO = ("054c", "05c4", ("03", "00", "00"))
DUALSHOCK_4_NOVO = ("054c", "09cc", ("03", "00", "00"))
ADAPTADOR_SEM_FIO_DO_DUALSHOCK_4 = ("054c", "0ba0", ("03", "00", "00"))
OUTRO_APARELHO_DA_SONY = ("054c", "0cda", ("01", "01", "00"))
DUALSENSE_DE_OUTRA_MARCA = ("1234", "0ce6", ("03", "00", "00"))


@pytest.fixture()
def disco(tmp_path: Path) -> Path:
    alvo = caminho_da_maquina()
    assert alvo.is_relative_to(tmp_path), f"o maquina.json da régua não está desviado: {alvo}"
    return alvo


@pytest.fixture()
def mesa(tmp_path: Path) -> Gabinete:
    return Gabinete(tmp_path / "sys", BOOT_1)


class Relogio:
    def __init__(self) -> None:
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora

    def passa(self, segundos: float) -> None:
        self.agora += segundos


def _fluxo(mesa: Gabinete, relogio: Relogio | None = None) -> ee.MapearAsPortas:
    return ee.MapearAsPortas(
        ler=mesa.ler,
        entradas=mesa.entradas,
        storm={},
        adaptadores=lambda: (Adaptador(interface="hci9"),),
        relogio=relogio or Relogio(),
    )


@pytest.mark.parametrize(
    "controle", [DUALSENSE, EDGE, DUALSHOCK_4_ANTIGO, DUALSHOCK_4_NOVO],
    ids=["dualsense", "edge", "dualshock4-v1", "dualshock4-v2"],
)
def test_todo_controle_da_sony_marca_a_entrada(mesa: Gabinete, disco: Path, controle) -> None:
    fluxo = _fluxo(mesa)
    assert fluxo.comecar()["estado"] == ee.ESPERANDO
    nome = mesa.plugar(1, "2", controle)
    foto = fluxo.olhar()
    assert foto["estado"] == ee.NA_PORTA
    assert foto["porta"]["aparelho"] == nome
    assert foto["porta"]["e_dualsense"] is True


@pytest.mark.parametrize(
    "aparelho",
    [ADAPTADOR_SEM_FIO_DO_DUALSHOCK_4, OUTRO_APARELHO_DA_SONY, DUALSENSE_DE_OUTRA_MARCA],
    ids=["adaptador-do-dualshock4", "outro-aparelho-da-sony", "outra-marca"],
)
def test_outro_aparelho_nunca_marca_a_entrada(mesa: Gabinete, disco: Path, aparelho) -> None:
    fluxo = _fluxo(mesa)
    fluxo.comecar()
    mesa.plugar(1, "2", aparelho)
    foto = fluxo.olhar()
    assert foto["estado"] == ee.ESPERANDO
    assert foto["porta"] is None


def test_o_aparelho_diz_se_e_controle_da_sony() -> None:
    assert Aparelho(no="a", nome_do_kernel="1-1", vid="054C", pid="0DF2").e_controle_da_sony
    assert not Aparelho(no="a", nome_do_kernel="1-1", vid="054c", pid="0ba0").e_controle_da_sony
    assert not Aparelho(no="a", nome_do_kernel="1-1", vid="057e", pid="2009").e_controle_da_sony


def test_o_aviso_chega_com_meio_minuto_sem_controle_novo(mesa: Gabinete, disco: Path) -> None:
    relogio = Relogio()
    fluxo = _fluxo(mesa, relogio)
    fluxo.comecar()
    assert fluxo.foto_sem_esperar()["calada"] is False
    relogio.passa(ee.ESPERA_SEM_CONTROLE_S - 1)
    assert fluxo.foto_sem_esperar()["calada"] is False
    relogio.passa(1)
    assert fluxo.foto_sem_esperar()["calada"] is True
    assert fluxo.olhar()["calada"] is True


def test_o_controle_que_chega_apaga_o_aviso_e_a_contagem_recomeca_na_proxima(
    mesa: Gabinete, disco: Path
) -> None:
    relogio = Relogio()
    fluxo = _fluxo(mesa, relogio)
    fluxo.comecar()
    relogio.passa(40)
    assert fluxo.olhar()["calada"] is True
    mesa.plugar(1, "2", DUALSENSE)
    foto = fluxo.olhar()
    assert foto["estado"] == ee.NA_PORTA and foto["calada"] is False
    relogio.passa(120)
    assert fluxo.olhar()["calada"] is False, "com a entrada na mão, ninguém espera controle novo"
    assert fluxo.gravar(nome="Frente", lugar=ee.LUGAR_FRENTE).gravou
    fluxo.esperar_de_novo()
    foto = fluxo.foto_sem_esperar()
    assert foto["estado"] == ee.ESPERANDO and foto["porta"] is None
    assert foto["calada"] is False
    relogio.passa(ee.ESPERA_SEM_CONTROLE_S)
    assert fluxo.foto_sem_esperar()["calada"] is True


def test_tentar_de_novo_recomeca_o_meio_minuto(mesa: Gabinete, disco: Path) -> None:
    relogio = Relogio()
    fluxo = _fluxo(mesa, relogio)
    fluxo.comecar()
    relogio.passa(45)
    assert fluxo.foto_sem_esperar()["calada"] is True
    fluxo.esperar_de_novo()
    assert fluxo.foto_sem_esperar()["calada"] is False
    relogio.passa(29)
    assert fluxo.foto_sem_esperar()["calada"] is False


def test_parado_nao_ha_aviso(mesa: Gabinete, disco: Path) -> None:
    relogio = Relogio()
    fluxo = _fluxo(mesa, relogio)
    fluxo.comecar()
    relogio.passa(60)
    fluxo.parar()
    assert fluxo.foto_sem_esperar()["calada"] is False


def test_a_entrada_sem_resposta_guarda_nome_e_face_sem_endereco(
    mesa: Gabinete, disco: Path
) -> None:
    fluxo = _fluxo(mesa)
    fluxo.comecar()
    gravacao = fluxo.anotar_sem_resposta(nome="Lateral, a do leitor", lugar=ee.LUGAR_LATERAL)
    assert gravacao.gravou, gravacao
    assert gravacao.lugar == ""
    bruto = json.loads(disco.read_text(encoding="utf-8"))
    porta = bruto["mapa"]["portas"][gravacao.entrada]
    assert porta == {"nome": "Lateral, a do leitor", "sem_resposta": True}
    assert "lugar" not in porta and "nos" not in porta
    documento = carregar_maquina()
    assert documento.mapa.portas[gravacao.entrada].sem_resposta is True
    faces = {face.nome: face.portas for face in documento.mapa.faces}
    assert faces[ee.LUGAR_LATERAL] == [gravacao.entrada]
    assert fluxo.estado()["feitas"] == 1
    assert fluxo.foto_sem_esperar()["estado"] == ee.ESPERANDO


def test_o_mapa_diz_quem_ficou_sem_resposta(mesa: Gabinete, disco: Path) -> None:
    fluxo = _fluxo(mesa)
    fluxo.comecar()
    gravacao = fluxo.anotar_sem_resposta(nome="Lateral", lugar=ee.LUGAR_LATERAL)
    mapa = ee.ler_o_mapa(
        maquina=carregar_maquina(), censo=mesa.ler(), entradas=mesa.entradas(), storm={},
        adaptadores=(),
    )
    porta = mapa.porta(gravacao.entrada)
    assert porta is not None
    assert porta.sem_resposta is True and porta.nome == "Lateral" and porta.nos == ()
    assert porta.como_dicionario()["sem_resposta"] is True


def test_anotar_o_mesmo_nome_de_novo_e_a_mesma_entrada(mesa: Gabinete, disco: Path) -> None:
    fluxo = _fluxo(mesa)
    fluxo.comecar()
    primeira = fluxo.anotar_sem_resposta(nome="Lateral", lugar=ee.LUGAR_LATERAL)
    segunda = fluxo.anotar_sem_resposta(nome="  lateral ", lugar=ee.LUGAR_TOPO)
    assert segunda.entrada == primeira.entrada
    documento = carregar_maquina()
    assert list(documento.mapa.portas) == [primeira.entrada]
    faces = {face.nome: face.portas for face in documento.mapa.faces if face.portas}
    assert faces == {ee.LUGAR_TOPO: [primeira.entrada]}


def test_a_primeira_medida_de_verdade_adota_o_numero_e_apaga_o_sinal(
    mesa: Gabinete, disco: Path
) -> None:
    fluxo = _fluxo(mesa)
    fluxo.comecar()
    anotada = fluxo.anotar_sem_resposta(nome="Lateral", lugar=ee.LUGAR_LATERAL)
    mesa.plugar(1, "3", EDGE)
    assert fluxo.olhar()["estado"] == ee.NA_PORTA
    gravacao = fluxo.gravar(nome="Lateral", lugar=ee.LUGAR_LATERAL)
    assert gravacao.gravou, gravacao
    assert gravacao.entrada == anotada.entrada
    porta = carregar_maquina().mapa.portas[anotada.entrada]
    assert porta.sem_resposta is None
    assert porta.lugar and porta.nos
    bruto = json.loads(disco.read_text(encoding="utf-8"))
    assert "sem_resposta" not in bruto["mapa"]["portas"][anotada.entrada]
    assert len(carregar_maquina().mapa.portas) == 1


def test_uma_entrada_medida_com_outro_nome_nao_adota_a_sem_resposta(
    mesa: Gabinete, disco: Path
) -> None:
    fluxo = _fluxo(mesa)
    fluxo.comecar()
    anotada = fluxo.anotar_sem_resposta(nome="Lateral", lugar=ee.LUGAR_LATERAL)
    mesa.plugar(1, "3", DUALSENSE)
    fluxo.olhar()
    gravacao = fluxo.gravar(nome="Atrás", lugar=ee.LUGAR_TRASEIRA)
    assert gravacao.gravou and gravacao.entrada != anotada.entrada
    assert carregar_maquina().mapa.portas[anotada.entrada].sem_resposta is True


def test_o_arquivo_gravado_antes_do_campo_continua_valendo(disco: Path) -> None:
    disco.write_text(
        json.dumps(
            {
                "version": 1,
                "mapa": {
                    "faces": [{"nome": ee.LUGAR_FRENTE, "portas": ["1"]}],
                    "portas": {"1": {"nome": "Frente", "usb": 3}},
                },
            }
        ),
        encoding="utf-8",
    )
    porta = carregar_maquina().mapa.portas["1"]
    assert porta.nome == "Frente" and porta.sem_resposta is None


def test_o_veredito_serve_so_com_a_entrada_direta_e_sem_quedas() -> None:
    serve = julgar_o_controle_no_cabo(em_hub=False, quedas=0)
    assert (serve.v, serve.texto) == ("serve", "Serve")
    assert julgar_o_controle_no_cabo(em_hub=False, quedas=None).v == "serve"
    no_hub = julgar_o_controle_no_cabo(em_hub=True, quedas=0)
    assert (no_hub.v, no_hub.texto) == ("evite", "Vale evitar")
    com_queda = julgar_o_controle_no_cabo(em_hub=False, quedas=3)
    assert (com_queda.v, com_queda.texto) == ("evite", "Vale evitar")
    assert "3 quedas" in com_queda.porque
