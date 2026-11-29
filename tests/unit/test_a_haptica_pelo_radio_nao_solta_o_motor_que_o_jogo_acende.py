"""A-HAPTICA-PELO-RADIO-NAO-SOLTA-O-MOTOR-QUE-O-JOGO-ACENDE-01: o 0x10 da háptica não diz o motor.

Decisão proposta (29/11/2026, por delegação, a validar):
``D-2911-O-0X10-DA-HAPTICA-NAO-DIZ-O-MOTOR``: o ``0x10`` do quadro com háptica leva só o
que a háptica pede e nunca os bits, nem os bytes, do motor que o ``0x31`` do jogo acendeu.

**A causa, lida no fonte e na doc (a medida no aparelho fica para quem usa):** o quadro com
háptica leva o ``0x10`` (sem ele a háptica cala, ensaio de 03/10) e o ``common`` que quem
chama der ia inteiro ao fio, com os bits de vibração e os bytes de motor. Qual bit a
háptica exige e se o ``0x10`` só com ele solta o motor se mede no aparelho.

**A cura:** o ``0x10`` do quadro com háptica passa por :func:`estado_da_haptica`.

Sem aparelho: o PCM é de mentira, o hidraw é um cano. Endereços da faixa forjada ``02:fe``.
"""

from __future__ import annotations

import os
import struct
import time
from collections.abc import Callable

import pytest

from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from hefesto_dualsense4unix.integrations import dualsense_bt_audio as bta

TAG_ESTADO = af.tag_tlv(bta.BLOCO_SET_STATE)
FLAGS_DO_MOTOR = rep.VALID_FLAG0_COMPATIBLE_VIBRATION | rep.VALID_FLAG0_HAPTICS_SELECT

SOM = struct.pack("<2h", 9000, -9000) * (af.BYTES_DE_PCM_POR_QUADRO // 4)
MOTORES = struct.pack("<4h", 0, 0, 20000, -20000) * af.QUADROS_POR_BLOCO_HAPTICO
JOGADORES = tuple(f"02fe0000001{n}" for n in range(1, 5))


class _Opus:
    def codificar(self, _pcm: bytes) -> bytes:
        return b"\x01" * af.BYTES_POR_QUADRO_OPUS


def _fonte(blocos: list[bytes]) -> Callable[[int], bytes]:
    fila = list(blocos)

    def _ler(_quantos: int) -> bytes:
        return fila.pop(0) if fila else b""

    return _ler


def _estado(report: bytes) -> bytes | None:
    pos = af.POS_TAG_CONTROLE_COMBINADO
    fim = len(report) - af.CRC_BYTES
    while pos < fim and report[pos]:
        tamanho = report[pos + 1]
        if report[pos] == TAG_ESTADO:
            return bytes(report[pos + 2 : pos + 2 + tamanho])
        pos += 2 + tamanho
    return None


def _relatorios(bomba: af.BombaDeSomPeloRadio) -> list[bytes]:
    saida: list[bytes] = []
    while (report := bomba.um_report()) is not None:
        if report:
            saida.append(report)
    return saida


def _common_do_jogo() -> bytes:
    """O ``common`` com rota e volume e, por cima, o motor aceso do jeito do ``0x31``."""
    common = bytearray(af.common_de_audio())
    common[0] |= FLAGS_DO_MOTOR
    common[rep.COMMON_VALID_FLAG2] |= rep.VALID_FLAG2_COMPATIBLE_VIBRATION2
    common[2] = 0xC8
    common[3] = 0x96
    return bytes(common)


def _com_haptica(common: bytes | None, quadros: int = 6) -> list[bytes]:
    bomba = af.BombaDeSomPeloRadio(
        fonte=_fonte([SOM] * quadros),
        fonte_haptica=_fonte([MOTORES] * quadros),
        codificador=_Opus(),
        so_com_sinal=True,
        common=common,
    )
    return _relatorios(bomba)


def _diz_o_motor(estado: bytes) -> bool:
    return bool(
        estado[0] & FLAGS_DO_MOTOR
        or estado[rep.COMMON_VALID_FLAG2] & rep.VALID_FLAG2_COMPATIBLE_VIBRATION2
        or estado[2]
        or estado[3]
    )


def test_o_common_do_jogo_perde_o_motor_no_quadro_com_haptica() -> None:
    """D-2911-O-0X10-DA-HAPTICA-NAO-DIZ-O-MOTOR:
    MORDIDA: devolva ``self.common`` em ``_o_estado_do_quadro`` e veja o motor no fio."""
    relatorios = _com_haptica(_common_do_jogo())
    assert len(relatorios) == 6
    for report in relatorios:
        estado = _estado(report)
        assert estado is not None, "a háptica sem o 0x10 cala (ensaio de 03/10)"
        assert not _diz_o_motor(estado)


def test_o_resto_do_common_segue_como_veio() -> None:
    """Tirar o motor não apaga a rota, o volume e o pré-amp que quem chama pediu."""
    dado = _common_do_jogo()
    estado = _estado(_com_haptica(dado)[0])
    assert estado is not None
    esperado = bytearray(dado)
    esperado[0] &= ~FLAGS_DO_MOTOR & 0xFF
    esperado[rep.COMMON_VALID_FLAG2] &= ~rep.VALID_FLAG2_COMPATIBLE_VIBRATION2 & 0xFF
    esperado[2] = esperado[3] = 0
    assert estado[: rep.COMMON_LEN] == bytes(esperado)
    assert estado[rep.COMMON_SPEAKER_VOLUME] == dado[rep.COMMON_SPEAKER_VOLUME]
    assert estado[rep.COMMON_AUDIO_PATH] == dado[rep.COMMON_AUDIO_PATH]


def test_sem_common_o_0x10_da_haptica_segue_neutro() -> None:
    for report in _com_haptica(None):
        assert _estado(report) == bytes(af.LEN_ESTADO_COMBINADO)


def test_o_quadro_so_de_som_leva_o_common_dado_como_veio() -> None:
    """O contrato do ``common`` dado em todo quadro fica: só a háptica o limpa do motor."""
    dado = _common_do_jogo()
    bomba = af.BombaDeSomPeloRadio(
        fonte=_fonte([SOM] * 3), codificador=_Opus(), so_com_sinal=True, common=dado
    )
    estados = [_estado(r) for r in _relatorios(bomba)]
    assert [(e or b"")[: rep.COMMON_LEN] for e in estados] == [dado] * 3


def test_o_estado_da_haptica_nao_muda_o_que_recebeu() -> None:
    dado = bytearray(_common_do_jogo())
    antes = bytes(dado)
    af.estado_da_haptica(bytes(dado))
    assert bytes(dado) == antes


def test_o_estado_da_haptica_recusa_se_nao_e_de_um_common() -> None:
    with pytest.raises(ValueError):
        af.estado_da_haptica(b"\x01" * 3)


@pytest.mark.parametrize("uniq", JOGADORES)
def test_a_ponte_de_cada_jogador_com_haptica_nao_diz_o_motor(uniq: str) -> None:
    """A ponte de P1 a P4, lida no cano: o ``0x10`` da háptica sai sem o motor.

    Guarda, não mordida: a ponte de produção não recebe ``common`` e o seu ``0x10`` já era
    neutro antes da cura; este caso passa com e sem a cura e prende o neutro de cada jogador.
    """
    leitura, escrita = os.pipe()
    try:
        ponte = af.PonteDeSomPorRadio(
            uniq=uniq,
            abrir_hidraw=lambda: escrita,
            fonte_de_pcm=_fonte([SOM] * 8),
            fonte_de_haptica=_fonte([MOTORES] * 8),
        )
        assert ponte.subir() is True, ponte.motivo
        prazo = time.monotonic() + 5.0
        while not ponte.terminou_sozinha() and time.monotonic() < prazo:
            time.sleep(0.01)
        assert ponte.terminou_sozinha(), "a fonte secou e a ponte não desceu"
        ponte.descer()
        os.set_blocking(leitura, False)
        cru = b""
        while True:
            try:
                pedaco = os.read(leitura, 65536)
            except BlockingIOError:
                break
            if not pedaco:
                break
            cru += pedaco
    finally:
        os.close(leitura)
    tamanho = af.TAMANHO_DO_DEGRAU[af.DEGRAU_COMBINADO]
    relatorios = [cru[i : i + tamanho] for i in range(0, len(cru), tamanho)]
    estados = [_estado(r) for r in relatorios]
    com_estado = [e for e in estados if e is not None]
    assert com_estado, "a háptica foi ao fio sem o 0x10"
    assert not [e for e in com_estado if _diz_o_motor(e)]
