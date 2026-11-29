"""O movimento do físico chega ao jogo pelo cabo: giro, acelerômetro e calibração, byte a byte.

O-MOVIMENTO-CHEGA-AO-JOGO-PELO-CABO-01. A cadeia medida no aparelho (o físico manda ao daemon, o
pad virtual leva o giro e o acelerômetro, a calibração 0x05 do jogo é a do físico) vira régua: um
report cru do cabo (0x01) e um do rádio (0x31, com CRC) entram no `PhysicalReportReader` de
verdade, e o `UhidDualSense` de verdade entrega ao jogo os doze bytes de giro e acelerômetro
iguais aos do físico, andando de um report para o outro, do P1 ao P4 (o leitor e o pad são os
mesmos para o P1 e para cada secundário do co-op). O fio do uhid é um pipe.

MORDIDAS: sem espelhar a janela de movimento no corpo do report o jogo lê o neutro e a régua
reprova; com a calibração do físico trocada pela canônica a régua reprova.
"""

from __future__ import annotations

import contextlib
import os
import struct
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.ds_output_report import BT_INPUT_CRC_SEED, bt_crc32
from hefesto_dualsense4unix.core.physical_report_reader import (
    CONTADOR_DE_REPORT_OFFSET,
    INPUT_REPORT_BT_SIZE,
    MOTION_WINDOW_LEN,
    PhysicalReportReader,
)
from hefesto_dualsense4unix.daemon.subsystems.gamepad import read_primary_calibration
from hefesto_dualsense4unix.integrations import uhid_gamepad as uhid

_PRODUTOS = {"dualsense": 0x0CE6, "edge": 0x0DF2}
_GIRO_E_ACELEROMETRO = slice(1 + 15, 1 + 15 + 12)
_CARIMBO = slice(1 + 15 + 12, 1 + 15 + 16)
_CALIBRACAO_DO_FISICO = bytes([0x05]) + bytes(range(0xA0, 0xA0 + 40))
_CALIBRACAO_CANONICA = bytes([0x05]) + bytes(range(40))


class _Relogio:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


def _report(transporte: str, contador: int, giro_e_acel: bytes, carimbo: int) -> bytes:
    """Report cru com o contador do aparelho, os 12 bytes de movimento e o carimbo do sensor."""
    janela = bytearray(MOTION_WINDOW_LEN)
    janela[0:12] = giro_e_acel
    janela[12:16] = carimbo.to_bytes(4, "little")
    if transporte == "cabo":
        cru = bytearray(64)
        cru[0], base = 0x01, 1
        cru[53] = 0x29
    else:
        cru = bytearray(INPUT_REPORT_BT_SIZE)
        cru[0], cru[1], base = 0x31, 0x01, 2
    cru[base : base + 6] = bytes([0x80, 0x80, 0x80, 0x80, 0, 0])
    inicio = base + CONTADOR_DE_REPORT_OFFSET
    cru[inicio : inicio + 4] = contador.to_bytes(4, "little")
    cru[base + 15 : base + 15 + MOTION_WINDOW_LEN] = janela
    if transporte != "cabo":
        cru[-4:] = bt_crc32(cru[:-4], seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    return bytes(cru)


class _Fio:
    """O pad virtual no pipe do uhid, o leitor do físico e o que o jogo leu."""

    def __init__(self, produto: int, calibracao: bytes | None = None, jogador: int = 1) -> None:
        self.relogio = _Relogio()
        self._leitura, self._escrita = os.pipe()
        os.set_blocking(self._leitura, False)
        os.set_blocking(self._escrita, False)
        self.pad = uhid.UhidDualSense(
            player=jogador,
            product=produto,
            calibration_0x05=calibracao,
            time_fn=self.relogio,
            sleep_fn=lambda _s: None,
        )
        self.pad._fd = self._escrita
        self.pad.set_motion_streaming(True)
        self.pad._game_open = True
        self.leitor = PhysicalReportReader(lambda: None, self.pad, time_fn=self.relogio)

    def chega(self, report: bytes) -> None:
        self.relogio.agora += 0.004
        self.leitor._processar(report, self.relogio.agora)

    def o_jogo_leu(self) -> list[bytes]:
        lidos: list[bytes] = []
        with contextlib.suppress(BlockingIOError):
            pedaco = os.read(self._leitura, 65536)
            i = 0
            while i + 6 <= len(pedaco):
                tipo, tamanho = struct.unpack_from("<IH", pedaco, i)
                assert tipo == uhid.UHID_INPUT2
                lidos.append(pedaco[i + 6 : i + 6 + tamanho])
                i += 6 + tamanho
        return [r for r in lidos if any(r[_CARIMBO])]

    def fechar(self) -> None:
        self.pad._fd = None
        for fd in (self._leitura, self._escrita):
            with contextlib.suppress(OSError):
                os.close(fd)


@pytest.fixture
def abrir() -> Iterator[type[_Fio]]:
    abertos: list[_Fio] = []

    class _Aberto(_Fio):
        def __init__(
            self, produto: int, calibracao: bytes | None = None, jogador: int = 1,
        ) -> None:
            super().__init__(produto, calibracao, jogador)
            abertos.append(self)

    yield _Aberto
    for fio in abertos:
        fio.fechar()


_GIRO_A = bytes([0x10, 0x01, 0x20, 0x02, 0x30, 0x03, 0x40, 0x04, 0x50, 0x05, 0x60, 0x06])
_GIRO_B = bytes([0x11, 0x81, 0x21, 0x82, 0x31, 0x83, 0x41, 0x84, 0x51, 0x85, 0x61, 0x86])


@pytest.mark.parametrize("jogador", [1, 2, 3, 4])
@pytest.mark.parametrize("produto", sorted(_PRODUTOS))
@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_o_giro_e_o_acelerometro_do_fisico_chegam_ao_jogo_e_andam(
    abrir: type[_Fio], produto: str, transporte: str, jogador: int,
) -> None:
    fio = abrir(_PRODUTOS[produto], jogador=jogador)
    fio.chega(_report(transporte, 1, bytes(12), 4000))
    fio.o_jogo_leu()
    fio.chega(_report(transporte, 2, _GIRO_A, 5250))
    fio.chega(_report(transporte, 3, _GIRO_B, 6500))
    lidos = fio.o_jogo_leu()
    assert [r[_GIRO_E_ACELEROMETRO] for r in lidos] == [_GIRO_A, _GIRO_B]
    assert _GIRO_A != _GIRO_B


def _blueprint() -> dict[str, Any]:
    return {
        "descriptor": bytes([0x05, 0x01, 0x09, 0x05, 0xA1, 0x01]),
        "features": {
            0x05: _CALIBRACAO_CANONICA,
            0x09: bytes([0x09]) + bytes.fromhex("aabbcc000001") + bytes(13),
            0x20: bytes([0x20]) + bytes(63),
        },
    }


def _daemon_com_o_fisico(calibracao: bytes | None) -> Any:
    controle = SimpleNamespace(read_calibration=lambda: calibracao)
    return SimpleNamespace(controller=controle)


@pytest.mark.parametrize("produto", sorted(_PRODUTOS))
def test_a_calibracao_que_o_jogo_le_e_a_do_fisico_lida_pelo_daemon(produto: str) -> None:
    lida = read_primary_calibration(_daemon_com_o_fisico(_CALIBRACAO_DO_FISICO))
    pad = uhid.UhidDualSense(
        player=1, product=_PRODUTOS[produto], blueprint=_blueprint(), calibration_0x05=lida,
    )
    assert pad._features_com_mac_proprio()[0x05] == _CALIBRACAO_DO_FISICO


def test_o_fisico_sem_calibracao_deixa_o_jogo_com_a_canonica() -> None:
    lida = read_primary_calibration(_daemon_com_o_fisico(None))
    pad = uhid.UhidDualSense(player=1, blueprint=_blueprint(), calibration_0x05=lida)
    assert pad._features_com_mac_proprio()[0x05] == _CALIBRACAO_CANONICA
