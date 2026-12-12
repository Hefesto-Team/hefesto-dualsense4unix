from __future__ import annotations

from typing import Any

import pytest

from tests.unit.apoio_a_haptica_por_audio_e_o_alto_falante_chegam_ao_radio import (
    FORJA,
    MESA,
    MOTOR,
    Mesa,
    no_do,
)


def _daemon(*, nativo: bool) -> Any:
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
    from hefesto_dualsense4unix.testing import FakeController

    daemon = Daemon(controller=FakeController(), config=DaemonConfig())
    daemon._native_mode = nativo
    assert daemon.is_native_mode() is nativo
    return daemon


@pytest.fixture
def sala(monkeypatch: pytest.MonkeyPatch) -> Any:
    m = Mesa(monkeypatch)
    yield m
    m.fechar()


def _o_jogo_toca_nos_motores(sala: Mesa, quem: tuple[str, ...]) -> None:
    for uniq in quem:
        sala.fonte(no_do(uniq)).quadro = MOTOR
        sala.servidor.tocar(no_do(uniq), FORJA)


@pytest.mark.parametrize("n", [2, 3, 4], ids=["dois", "três", "quatro"])
def test_no_nativo_a_ponte_de_todo_controle_no_radio_vai_a_haptica(sala: Mesa, n: int) -> None:
    quem = MESA[:n]
    sala.sub._daemon = _daemon(nativo=True)
    _o_jogo_toca_nos_motores(sala, quem)
    sala.volta()
    for uniq in quem:
        assert sala.leva(uniq) is True, (
            f"no Nativo a ponte do lugar {MESA.index(uniq) + 1} não foi à háptica: "
            f"{sala.leva(uniq)!r}"
        )
    for uniq in quem:
        sala.esperar(no_do(uniq), True)
    sala.volta()
    for uniq in quem:
        assert sala.leva(uniq) is True


@pytest.mark.parametrize("nativo", [False, True], ids=["xbox", "nativo"])
def test_em_todo_modo_a_ponte_de_todo_controle_no_radio_vai_a_haptica(
    sala: Mesa, nativo: bool
) -> None:
    sala.sub._daemon = _daemon(nativo=nativo)
    _o_jogo_toca_nos_motores(sala, MESA[:2])
    sala.volta()
    for uniq in MESA[:2]:
        assert sala.leva(uniq) is True, f"nativo={nativo}: a ponte de {uniq} não foi à háptica"
