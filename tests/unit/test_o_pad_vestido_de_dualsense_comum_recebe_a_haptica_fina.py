"""O-PAD-VESTIDO-DE-DUALSENSE-COMUM-RECEBE-A-HAPTICA-FINA-DO-JOGO-01, item 3: sem porta, em info.

Sem a porta USB própria pela quirk ``n`` do usbcore para o par (``quirk_do_par``), o pad vestido de
DualSense comum fica no uhid: é o estado esperado nessa máquina, e o diário o diz uma vez por
motivo, em ``info``, para cada um dos quatro controles, no cabo e no rádio. Os itens 1 e 2 da cura
esperam a medida do fluxo de 4 canais do jogo, que pede um jogo aberto.

A MORDIDA (executada, com o md5 conferido na volta): a linha devolvida a ``warning`` reprova.
"""

from __future__ import annotations

from typing import Any

import pytest
import structlog

from hefesto_dualsense4unix.integrations import pad_usb
from tests.unit.test_todo_pad_tem_porta_propria import (  # noqa: F401
    _TODOS,
    _chega,
    _ditos,
    mesa,
)

QUIRK = "quirk_do_par"
REPETIU = "o pad sem porta repetiu o aviso a cada volta"


@pytest.mark.parametrize("uniq", _TODOS, ids=["p1-cabo", "p2-radio", "p3-cabo", "p4-radio"])
def test_o_pad_sem_porta_pela_quirk_se_diz_uma_vez_em_info(
    mesa: Any,  # noqa: F811
    uniq: str,
) -> None:
    controle = _chega(mesa, uniq)
    pad_usb.anotar_sem_porta(uniq, QUIRK)
    with structlog.testing.capture_logs() as registros:
        for _ in range(3):
            mesa.volta(controle)

    ditos = _ditos(registros, "haptica_sem_porta_propria")
    assert [(r["uniq"], r["motivo"], r["log_level"]) for r in ditos] == [
        (uniq, QUIRK, "info")
    ], REPETIU


def test_os_quatro_sem_porta_dizem_cada_um_uma_linha(mesa: Any) -> None:  # noqa: F811
    controles = [_chega(mesa, uniq) for uniq in _TODOS]
    for uniq in _TODOS:
        pad_usb.anotar_sem_porta(uniq, QUIRK)
    with structlog.testing.capture_logs() as registros:
        for _ in range(3):
            mesa.volta(*controles)

    ditos = _ditos(registros, "haptica_sem_porta_propria")
    assert sorted((r["uniq"], r["log_level"]) for r in ditos) == sorted(
        (uniq, "info") for uniq in _TODOS
    ), REPETIU
