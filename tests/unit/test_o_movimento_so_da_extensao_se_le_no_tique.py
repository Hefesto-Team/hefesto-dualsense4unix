from __future__ import annotations

import os
import struct
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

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
    def __init__(self, fd: int, escrita: int) -> None:
        self.fd = fd
        self.escrita = escrita
        self.no_kernel: dict[int, int] = {}

    def read(self) -> Iterator[_Evento]:
        dados = os.read(self.fd, TAMANHO * 64)
        for i in range(0, len(dados) - TAMANHO + 1, TAMANHO):
            yield _Evento(*struct.unpack_from(FORMATO, dados, i))

    def absinfo(self, code: int) -> SimpleNamespace:
        return SimpleNamespace(value=self.no_kernel.get(code, 0), resolution=0)

    def relatos(self, giros: list[int]) -> None:
        for n, giro in enumerate(giros):
            quadro = (
                (ecodes.EV_ABS, ecodes.ABS_RX, giro),
                (ecodes.EV_ABS, ecodes.ABS_RY, -giro),
                (ecodes.EV_SYN, ecodes.SYN_REPORT, 0),
            )
            os.write(self.escrita, b"".join(
                struct.pack(FORMATO, 100, n * 4000, tipo, codigo, valor)
                for tipo, codigo, valor in quadro
            ))
            self.no_kernel.update({ecodes.ABS_RX: giro, ecodes.ABS_RY: -giro})

    def pendente(self) -> bool:
        try:
            return bool(os.read(self.fd, TAMANHO))
        except BlockingIOError:
            return False


@pytest.fixture
def montagem() -> Iterator[tuple[SensorHub, MotionSensorReader, _NoDeMentira]]:
    leitura, escrita = os.pipe()
    os.set_blocking(leitura, False)
    leitor = MotionSensorReader(device_path=Path("/dev/input/mentira"), target_uniq=UNIQ)
    leitor._SELECT_TIMEOUT_S = 0.01
    leitor._wake_r, leitor._wake_w = leitor._novo_wake_pipe()
    no = _NoDeMentira(leitura, escrita)
    leitor._active_dev = no
    hub = SensorHub(
        auto_manutencao=False,
        descobrir_motion=dict,
        descobrir_touch=dict,
        descobrir_gamepad=dict,
    )
    hub._motion[UNIQ] = leitor
    yield hub, leitor, no
    leitor.stop()
    os.close(leitura)
    if no.escrita >= 0:
        os.close(no.escrita)


def _giro(valor: int) -> tuple[float, float]:
    return valor / DUALSENSE_GYRO_RES_PER_DEG_S, -valor / DUALSENSE_GYRO_RES_PER_DEG_S


def test_quem_so_serve_a_extensao_nao_le_o_relato_e_tira_a_foto_do_kernel(montagem) -> None:
    hub, leitor, no = montagem
    hub.pedir_o_movimento(UNIQ)
    hub.reconciliar()
    no.relatos([80, 160, 240])

    assert no.fd not in leitor._wait_ready(no), (
        "o fio do leitor acordou pelo relato, mas o único consumidor é a extensão, que lê no tique"
    )
    visto = hub.movimento_visto(UNIQ)
    assert visto is not None and visto[0][:2] == _giro(240)
    assert leitor._taxa_ultimo_kernel is None, "o tique processou relato a relato em vez da foto"
    assert no.pendente()


def test_quem_pede_ao_vivo_le_na_hora_e_descarta_o_relato_velho(montagem) -> None:
    hub, leitor, no = montagem
    hub.pedir_o_movimento(UNIQ)
    hub.reconciliar()
    no.relatos([80, 160])
    epoca = leitor._epoca

    giro = hub.velocidade_do_movimento(UNIQ)

    assert giro is not None and giro[:2] == _giro(160)
    assert not no.pendente()
    assert leitor._epoca == epoca + 1
    no.relatos([320])
    assert no.fd in leitor._wait_ready(no)
    hub.reconciliar()
    assert no.fd in leitor._wait_ready(no)


def test_o_controle_que_sai_no_tique_acorda_o_fio(montagem) -> None:
    hub, leitor, no = montagem
    hub.pedir_o_movimento(UNIQ)
    hub.reconciliar()
    os.close(no.escrita)
    no.escrita = -1

    assert no.fd in leitor._wait_ready(no)


def test_quem_chega_durante_a_reconciliacao_segue_ao_vivo(montagem, monkeypatch) -> None:
    hub, leitor, _no = montagem
    hub.pedir_o_movimento(UNIQ)
    hub.reconciliar()
    original = hub._reconciliar_grabs

    def chega_no_meio(desligados: set[str]) -> None:
        hub.velocidade_do_movimento(UNIQ)
        original(desligados)

    monkeypatch.setattr(hub, "_reconciliar_grabs", chega_no_meio)
    hub._demanda.clear()
    hub.reconciliar()

    assert leitor._no_tique is False
