"""A queda de um gadget não segura a trava da entrada (A-QUEDA-DE-UM-GADGET-...-ENTRADA-01).

O pad cujo gadget caiu (ou não enumerou) desce ao uhid no ``pump_ff``, que o repasse chama com a
trava da entrada na mão; a descida esperava o fio do gadget sair (``join`` de até 1,5 s). Aqui o
fio do P2 leva 300 ms para sair: o repasse do P3, pelo fio da entrada, não pode esperar por ele.

MORDIDAS: a descida sem esperar o fio acordado sair (o ``join`` de volta debaixo da trava); o
report do pad que caiu de volta à fila do gadget velho; o ``ms`` tirado do aviso.
"""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.subsystems.gamepad import trava_da_entrada
from tests.unit.test_o_gadget_que_desce_no_tique_fala_com_o_broker_fora_dele import (
    _ate_a_queda,
    _fechar,
    _mesa,
)
from tests.unit.test_o_pad_que_nasce_pede_o_gadget_fora_do_tique import (
    QUEDAS,
    _guardar_o_lado_do_jogo,
)

UM_TIQUE_S = 0.017
SAIDA_LENTA_S = 0.3
JOGADORES = (1, 2, 3, 4)


class _Diario:
    """O logger da mesa, que também guarda os campos de cada linha."""

    def __init__(self, real: Any) -> None:
        self.real = real
        self.linhas: list[tuple[str, dict[str, Any]]] = []

    def __getattr__(self, nivel: str) -> Any:
        alvo = getattr(self.real, nivel)

        def anotar(evento: str, *args: Any, **kw: Any) -> Any:
            self.linhas.append((evento, kw))
            return alvo(evento, *args, **kw)

        return anotar

    def campos(self, evento: str) -> list[dict[str, Any]]:
        return [kw for nome, kw in self.linhas if nome == evento]


def _o_fio_do_p2_sai_devagar(m: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    original = m.ug._fio_do_gadget

    def lento(pad: Any) -> Any:
        atender = original(pad)
        if pad.player != 2:
            return atender

        def devagar(fd: int, despertador: int, pare: threading.Event) -> None:
            try:
                atender(fd, despertador, pare)
            finally:
                time.sleep(SAIDA_LENTA_S)

        return devagar

    monkeypatch.setattr(m.ug, "_fio_do_gadget", lento)


def _repasse(m: Any, pads: list[Any], trava: Any) -> float:
    """O tique do repasse: o report e o ``pump_ff`` de cada pad, com a trava da entrada."""
    m.relogio[0] += 0.1
    antes = time.perf_counter()
    with trava:
        for pad in pads:
            pad.send_report(m.ug._report_neutro(pad))
            pad.pump_ff()
            _guardar_o_lado_do_jogo(m)
    return time.perf_counter() - antes


@pytest.mark.parametrize("queda", QUEDAS)
def test_o_fio_da_entrada_repassa_o_p3_enquanto_o_p2_desce(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, queda: str
) -> None:
    m = _mesa(monkeypatch, tmp_path)
    _o_fio_do_p2_sai_devagar(m, monkeypatch)
    diario = _Diario(m.ug.logger)
    monkeypatch.setattr(m.ug, "logger", diario)
    trava = trava_da_entrada(SimpleNamespace())
    pads: list[Any] = []
    try:
        pads = _ate_a_queda(m, JOGADORES, 2, queda)
        p2, p3 = pads[1], pads[2]
        velho, gadget_velho = p2._fd, p2._gadget
        escritos_no_velho: list[int] = []
        escrever = os.write

        def vigiado(fd: int, dados: Any) -> int:
            if fd == velho and p2._gadget is gadget_velho and p2._fd == velho:
                escritos_no_velho.append(fd)
            return escrever(fd, dados)

        monkeypatch.setattr(os, "write", vigiado)
        bombeando = threading.Event()
        bombear = p2.pump_ff

        def p2_bombeia() -> None:
            bombeando.set()
            bombear()

        monkeypatch.setattr(p2, "pump_ff", p2_bombeia)
        do_p3: list[float] = []

        def fio_da_entrada() -> None:
            assert bombeando.wait(5.0)
            antes = time.perf_counter()
            with trava:
                p3.send_report(m.ug._report_neutro(p3))
            do_p3.append(time.perf_counter() - antes)

        fio = threading.Thread(target=fio_da_entrada, name="fio-da-entrada-de-mentira")
        fio.start()
        tiques = [_repasse(m, pads, trava)]
        fio.join(5.0)
        assert do_p3, "o fio da entrada não repassou o P3"
        assert do_p3[0] < UM_TIQUE_S, (
            f"o repasse do P3 esperou {do_p3[0] * 1000:.1f} ms pela queda do P2"
        )

        fim = time.monotonic() + 2.0
        while p2._gadget is not None and time.monotonic() < fim:
            tiques.append(_repasse(m, pads, trava))
            time.sleep(0.01)
        assert p2._gadget is None and p2.is_active(), "o P2 não voltou ao uhid em 2 s"
        assert max(tiques) < UM_TIQUE_S, (
            f"um tique do repasse levou {max(tiques) * 1000:.1f} ms com o P2 descendo"
        )
        assert p2.send_report(m.ug._report_neutro(p2)), "o P2 não repassa no device novo"
        assert not escritos_no_velho, "report do P2 foi ao fd do gadget que caiu"
        assert len(gadget_velho.fila) <= 1

        aviso = "pad_usb_desceu_ao_uhid"
        campos = diario.campos(aviso)
        assert len(campos) == 1, diario.linhas
        assert campos[0]["motivo"] == queda and campos[0]["player"] == 2
        assert campos[0]["ms"] < UM_TIQUE_S * 1000
        assert m.ug.CONTAGEM["queda_lenta"] == 0
        if queda == "nao_enumerou":
            assert "ms" in diario.campos("pad_usb_nao_enumerou_fica_o_uhid")[0]
    finally:
        _fechar(m, pads)


def test_a_descida_lenta_conta_e_diz_quanto_durou(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    m = _mesa(monkeypatch, tmp_path)
    diario = _Diario(m.ug.logger)
    monkeypatch.setattr(m.ug, "logger", diario)
    pads: list[Any] = []
    try:
        pads = _ate_a_queda(m, JOGADORES, 2, "nao_enumerou")
        p2 = pads[1]
        criar = p2._criar_o_device

        def criar_devagar(*args: Any, **kw: Any) -> bool:
            time.sleep(0.03)
            return bool(criar(*args, **kw))

        monkeypatch.setattr(p2, "_criar_o_device", criar_devagar)
        antes = m.ug.CONTAGEM["queda_lenta"]
        fim = time.monotonic() + 2.0
        while p2._gadget is not None and time.monotonic() < fim:
            p2.pump_ff()
            time.sleep(0.01)
        assert p2._gadget is None
        campos = diario.campos("pad_usb_desceu_ao_uhid")
        assert len(campos) == 1 and campos[0]["ms"] >= 30
        assert m.ug.CONTAGEM["queda_lenta"] == antes + 1
    finally:
        _fechar(m, pads)
