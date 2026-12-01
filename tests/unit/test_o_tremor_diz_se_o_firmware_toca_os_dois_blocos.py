"""O tremor do acelerômetro diz se o firmware toca os dois blocos ``0x12`` do degrau do meio.

O-DEGRAU-DO-MEIO-E-A-FRASE-DA-FAIXA-SE-LIGAM-DEPOIS-DA-B9-02: a B9 de
``scripts/ensaios/a_ponte_com_dois_quadros.py`` ganha ``--tremor``, a resposta do aparelho ao lado
da resposta da mão. Nenhum teste aqui abre aparelho: o ``0x31`` é forjado e o fd é um par de
soquetes que guarda a fronteira de cada relatório, como o hidraw.
"""
from __future__ import annotations

import importlib.util
import math
import socket
import struct
import sys
import time
from pathlib import Path
from types import ModuleType

import pytest

_RAIZ = Path(__file__).resolve().parents[2]


def _carregar() -> ModuleType:
    caminho = _RAIZ / "scripts" / "ensaios" / "a_ponte_com_dois_quadros.py"
    spec = importlib.util.spec_from_file_location("_tremor_dois_quadros", caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


dois = _carregar()

HZ_DO_ACELEROMETRO = 250.0
AMOSTRAS_POR_BLOCO = 32
TAXA_DO_BLOCO = 3000.0


def _relatorio(x: int, y: int, z: int, *, ident: int = 0x31) -> bytes:
    corpo = bytearray(78)
    corpo[0] = ident
    struct.pack_into("<hhh", corpo, dois.POSICAO_DO_ACELEROMETRO, x, y, z)
    return bytes(corpo)


def _senoide(segundos: float, *, amplitude: int, hz: float = 120.0,
             tocando: float = 1.0) -> list[tuple[int, int, int]]:
    """O acelerômetro lendo a háptica; ``tocando`` < 1 cala o fim de cada período do relatório."""
    periodo = 2 * AMOSTRAS_POR_BLOCO / TAXA_DO_BLOCO
    saida = []
    for n in range(int(segundos * HZ_DO_ACELEROMETRO)):
        t = n / HZ_DO_ACELEROMETRO
        ligado = (t % periodo) < tocando * periodo
        valor = round(amplitude * math.sin(2 * math.pi * hz * t)) if ligado else 0
        saida.append((valor, 8192 + valor, 0))
    return saida


def test_o_acelerometro_sai_do_0x31_e_de_nenhum_outro() -> None:
    assert dois.acel_do_relatorio(_relatorio(10, -20, 8192)) == (10, -20, 8192)
    assert dois.acel_do_relatorio(_relatorio(10, -20, 8192, ident=0x01)) is None
    assert dois.acel_do_relatorio(_relatorio(10, -20, 8192)[:20]) is None


def test_o_acelerometro_e_o_byte_23_do_0x31_e_nao_o_giroscopio() -> None:
    """A referência canônica (seção 6): no corpo sem ID, o giroscópio em 15-20 e o acelerômetro em
    21-26; o ``0x31`` do rádio põe o ID e a tag na frente, e o acelerômetro cai no byte 23."""
    corpo = bytearray(78)
    corpo[0], corpo[1] = 0x31, 0x40
    struct.pack_into("<hhh", corpo, 2 + 15, 111, 222, 333)
    struct.pack_into("<hhh", corpo, 23, -7, 8190, 12)
    assert dois.acel_do_relatorio(bytes(corpo)) == (-7, 8190, 12)


def test_a_gravidade_parada_nao_e_tremor() -> None:
    parado = [(0, 8192, 0)] * 50
    assert dois.tremor(parado) == 0.0


def test_a_mao_que_se_mexe_devagar_pesa_pouco_perto_da_haptica() -> None:
    mao = [(round(400 * math.sin(2 * math.pi * 2.0 * n / HZ_DO_ACELEROMETRO)), 8192, 0)
           for n in range(500)]
    haptica = _senoide(2.0, amplitude=400)
    assert dois.tremor(mao) < dois.tremor(haptica) / 10


def test_sem_duas_amostras_o_tremor_e_nao_sei() -> None:
    assert dois.tremor([]) is None
    assert dois.tremor([(1, 2, 3)]) is None


def test_um_bloco_so_cai_na_faixa_e_os_dois_na_razao_de_cima() -> None:
    inteiro = dois.tremor(_senoide(8.0, amplitude=300))
    metade = dois.tremor(_senoide(8.0, amplitude=300, tocando=0.5))
    assert inteiro and metade
    baixo, alto = dois.FAIXA_DE_UM_BLOCO_SO
    assert baixo <= metade / inteiro <= alto
    assert inteiro / inteiro >= dois.RAZAO_QUE_TOCA_OS_DOIS


def _rodada(numero: int, arranjo: str, mg: float | None) -> object:
    return dois.Rodada(numero, arranjo, "", 0, 0.0, mg)


@pytest.mark.parametrize(
    ("um", "dois_mg", "esperado"),
    [
        (40.0, 39.0, "toca os dois blocos"),
        (40.0, 28.0, "toca um bloco só"),
        (40.0, 2.0, "não toca"),
        (2.0, 2.0, "não sei"),
        (40.0, 32.0, "não sei"),
    ],
)
def test_o_veredito_le_a_razao_das_medianas(um: float, dois_mg: float, esperado: str) -> None:
    rodadas = [_rodada(1, dois.ARRANJO_UM, um), _rodada(2, dois.ARRANJO_DOIS, dois_mg),
               _rodada(3, dois.ARRANJO_UM, um), _rodada(4, dois.ARRANJO_DOIS, dois_mg)]
    assert dois.veredito_do_firmware(rodadas, repouso=1.0).startswith(esperado)


def test_sem_repouso_ou_sem_leitura_o_veredito_e_nao_sei() -> None:
    rodadas = [_rodada(1, dois.ARRANJO_UM, 40.0), _rodada(2, dois.ARRANJO_DOIS, None)]
    assert dois.veredito_do_firmware(rodadas, repouso=1.0).startswith("não sei")
    assert dois.veredito_do_firmware(rodadas[:1], repouso=None).startswith("não sei")


class _SensorDeMentira:
    def __init__(self, valores: list[float]) -> None:
        self.valores = valores
        self.comecos = 0

    def comecar(self) -> None:
        self.comecos += 1

    def parar(self) -> float | None:
        return self.valores.pop(0)


def test_cada_rodada_leva_o_tremor_medido_enquanto_a_escrita_corre() -> None:
    relogio = [0.0]

    def agora() -> float:
        return relogio[0]

    def dormir(s: float) -> None:
        relogio[0] += s

    sensor = _SensorDeMentira([30.0, 31.0])
    rodadas = dois.rodar(
        [dois.ARRANJO_UM, dois.ARRANJO_DOIS], dois.Escritor(), lambda b: len(b),
        segundos=0.1, perguntar=lambda _p: "igual", avisar=lambda _m: None,
        relogio=agora, dormir=dormir, sensor=sensor,
    )
    assert [r.tremor_mg for r in rodadas] == [30.0, 31.0]
    assert sensor.comecos == 2
    assert "tremor 30 mg" in dois.linhas_curtas(rodadas)[0]


def test_sem_sensor_a_rodada_segue_como_antes() -> None:
    relogio = [0.0]
    rodadas = dois.rodar(
        [dois.ARRANJO_UM], dois.Escritor(), lambda b: len(b), segundos=0.05,
        perguntar=lambda _p: "", avisar=lambda _m: None,
        relogio=lambda: relogio[0], dormir=lambda s: relogio.__setitem__(0, relogio[0] + s),
    )
    assert rodadas[0].tremor_mg is None
    assert "tremor" not in dois.linhas_curtas(rodadas)[0]


def test_o_sensor_so_conta_o_que_chega_entre_comecar_e_parar() -> None:
    lado_do_controle, lado_do_sensor = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    sensor = dois.SensorDeTremor(lado_do_sensor.detach())
    sensor.iniciar()
    try:
        lado_do_controle.send(_relatorio(5000, 0, 0))
        time.sleep(0.3)
        sensor.comecar()
        lado_do_controle.send(_relatorio(0, 8192, 0))
        lado_do_controle.send(_relatorio(0, 8192, 0, ident=0x01))
        lado_do_controle.send(_relatorio(82, 8192, 0))
        prazo = time.monotonic() + 3.0
        medido = None
        while time.monotonic() < prazo:
            time.sleep(0.05)
            with sensor._trava:
                if len(sensor._amostras) >= 2:
                    break
        medido = sensor.parar()
    finally:
        sensor.fechar()
        lado_do_controle.close()
    assert medido == pytest.approx(82 * 1000.0 / 8192, rel=1e-6)
