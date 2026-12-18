from __future__ import annotations

from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from tests.unit.apoio_a_haptica_por_audio_e_o_alto_falante_chegam_ao_radio import (
    FORJA,
    MESA,
    MOTOR,
    VOZ,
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


class _Gravador:
    def __init__(self) -> None:
        self.colhido = False
        self.returncode: int | None = None

    def terminate(self) -> None:
        self.colhido = True
        self.returncode = 0

    def wait(self, timeout: float | None = None) -> int:
        return 0


def _com_gravadores(sala: Mesa, monkeypatch: pytest.MonkeyPatch) -> dict[str, list[_Gravador]]:
    abertos: dict[str, list[_Gravador]] = {}

    def _fonte(id_do_no: str, **_: Any) -> tuple[Any, Any, str]:
        fonte = sala.fonte(id_do_no)
        fonte.fechada = False
        gravador = _Gravador()
        abertos.setdefault(id_do_no, []).append(gravador)
        return fonte, gravador, ""

    monkeypatch.setattr(af, "fonte_do_monitor_do_no", _fonte)
    return abertos


def _o_som_toca_e_a_ponte_sobe(sala: Mesa, uniq: str) -> Any:
    caixa = af.nome_do_sink(uniq)
    sala.fonte(caixa).quadro = VOZ
    sala.servidor.tocar(caixa, FORJA)
    sala.volta()
    if uniq not in sala.sub._pontes:
        sala.esperar(caixa, True)
        sala.volta()
    return sala.ponte(uniq)


@pytest.mark.parametrize("nativo", [False, True], ids=["xbox", "nativo"])
@pytest.mark.parametrize("uniq", MESA, ids=["p1", "p2", "p3", "p4"])
def test_a_ponte_troca_a_haptica_sem_calar_o_som(
    sala: Mesa, monkeypatch: pytest.MonkeyPatch, nativo: bool, uniq: str
) -> None:
    gravadores = _com_gravadores(sala, monkeypatch)
    sala.sub._daemon = _daemon(nativo=nativo)
    ponte = _o_som_toca_e_a_ponte_sobe(sala, uniq)
    bomba = ponte._bomba
    assert ponte.le_a_haptica is False
    sala.esperar_o_fio(uniq, som=True, haptica=False)

    _o_jogo_toca_nos_motores(sala, (uniq,))
    sala.volta()
    assert sala.ponte(uniq) is ponte and ponte.esta_de_pe() and ponte._bomba is bomba, (
        "a ponte desceu para ganhar a háptica: o som do controle cala nesse intervalo"
    )
    assert ponte.le_a_haptica is True
    sala.esperar_o_fio(uniq, som=True, haptica=True)
    do_endpoint = ponte._gravador_da_haptica
    assert do_endpoint is gravadores[no_do(uniq)][-1] and do_endpoint.colhido is False

    sala.servidor.fluxos = [(s, c) for s, c in sala.servidor.fluxos if s != no_do(uniq)]
    sala.volta()
    assert sala.ponte(uniq) is ponte and ponte.esta_de_pe() and ponte._bomba is bomba, (
        "a ponte desceu para soltar a háptica: o som do controle cala nesse intervalo"
    )
    assert ponte.le_a_haptica is False
    assert do_endpoint.colhido is True, "o gravador da háptica solta ficou sem dono"
    sala.esperar_o_fio(uniq, som=True, haptica=False)
    assert ponte._gravador_da_haptica is None
    assert ponte._gravador.colhido is False, "a troca da háptica colheu o gravador do som"


def test_a_troca_que_a_bomba_nao_aplica_sai_da_fila_e_nada_muda(
    sala: Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    uniq = MESA[0]
    sala.sub._daemon = _daemon(nativo=False)
    ponte = _o_som_toca_e_a_ponte_sobe(sala, uniq)
    bomba = ponte._bomba
    monkeypatch.setattr(bomba, "_aplicar_as_trocas_da_haptica", lambda: None)
    novo = _Gravador()
    feito = ponte.trocar_a_haptica(
        fonte=sala.fonte(no_do(uniq)), gravador=novo, no=no_do(uniq), esperar_s=0.05
    )
    assert feito is False
    assert not bomba._trocas_da_haptica, "o pedido recusado ficou na fila da bomba"
    assert ponte.le_a_haptica is False and bomba.fonte_haptica is None
    assert novo.colhido is False, "quem pediu a troca é que colhe o gravador recusado"
    sala.esperar_o_fio(uniq, som=True, haptica=False)
