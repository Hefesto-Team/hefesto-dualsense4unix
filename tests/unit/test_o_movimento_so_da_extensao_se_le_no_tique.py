from __future__ import annotations

import os
import struct
from collections.abc import Iterator
from pathlib import Path

import pytest

from hefesto_dualsense4unix.core.evdev_reader import (
    DUALSENSE_GYRO_RES_PER_DEG_S,
    MotionSensorReader,
)
from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub

pytest.importorskip("evdev")
from evdev import ecodes

UNIQ = "aabbcc000021"
FORMATO = "llHHi"
TAMANHO = struct.calcsize(FORMATO)


class _Evento:
    __slots__ = ("code", "sec", "type", "usec", "value")

    def __init__(self, sec: int, usec: int, tipo: int, code: int, value: int) -> None:
        self.sec, self.usec, self.type, self.code, self.value = sec, usec, tipo, code, value


class _NoDeMentira:
    def __init__(self, fd: int) -> None:
        self.fd = fd

    def read(self) -> Iterator[_Evento]:
        dados = os.read(self.fd, TAMANHO * 64)
        for i in range(0, len(dados) - TAMANHO + 1, TAMANHO):
            yield _Evento(*struct.unpack_from(FORMATO, dados, i))


def _relatos(escrita: int, giros: list[int]) -> None:
    for n, giro in enumerate(giros):
        quadro = (
            (ecodes.EV_ABS, ecodes.ABS_RX, giro),
            (ecodes.EV_ABS, ecodes.ABS_RY, -giro),
            (ecodes.EV_SYN, ecodes.SYN_REPORT, 0),
        )
        os.write(escrita, b"".join(
            struct.pack(FORMATO, 100, n * 4000, tipo, codigo, valor)
            for tipo, codigo, valor in quadro
        ))


@pytest.fixture
def montagem() -> Iterator[tuple[SensorHub, MotionSensorReader, _NoDeMentira, int]]:
    leitura, escrita = os.pipe()
    os.set_blocking(leitura, False)
    leitor = MotionSensorReader(device_path=Path("/dev/input/mentira"), target_uniq=UNIQ)
    leitor._SELECT_TIMEOUT_S = 0.01
    leitor._wake_r, leitor._wake_w = leitor._novo_wake_pipe()
    no = _NoDeMentira(leitura)
    leitor._active_dev = no
    hub = SensorHub(
        auto_manutencao=False,
        descobrir_motion=dict,
        descobrir_touch=dict,
        descobrir_gamepad=dict,
    )
    hub._motion[UNIQ] = leitor
    yield hub, leitor, no, escrita
    leitor.stop()
    os.close(leitura)
    os.close(escrita)


def test_quem_so_serve_a_extensao_nao_acorda_por_relato_e_le_tudo_no_tique(montagem) -> None:
    hub, leitor, no, escrita = montagem
    hub.pedir_o_movimento(UNIQ)
    hub.reconciliar()
    _relatos(escrita, [80, 160, 240])

    assert no.fd not in leitor._wait_ready(no), (
        "o fio do leitor acordou pelo relato, mas o único consumidor é a extensão, que lê no tique"
    )
    visto = hub.movimento_visto(UNIQ)
    assert visto is not None
    assert visto[0][:2] == (
        240 / DUALSENSE_GYRO_RES_PER_DEG_S,
        -240 / DUALSENSE_GYRO_RES_PER_DEG_S,
    )
    assert leitor._taxa_ultimo_kernel == pytest.approx(100.008)


def test_quem_pede_ao_vivo_acorda_o_fio_na_hora_e_le_o_que_estava_pendente(montagem) -> None:
    hub, leitor, no, escrita = montagem
    hub.pedir_o_movimento(UNIQ)
    hub.reconciliar()
    _relatos(escrita, [80, 160])

    giro = hub.velocidade_do_movimento(UNIQ)

    assert giro is not None and giro[0] == 160 / DUALSENSE_GYRO_RES_PER_DEG_S
    _relatos(escrita, [320])
    assert no.fd in leitor._wait_ready(no)
    hub.reconciliar()
    assert no.fd in leitor._wait_ready(no)
