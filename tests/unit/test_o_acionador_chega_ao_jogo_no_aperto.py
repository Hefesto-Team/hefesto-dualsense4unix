from __future__ import annotations

import os
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from evdev import ecodes

from hefesto_dualsense4unix.core import evdev_reader
from tests.unit.test_os_acionadores_usb_entram_como_botoes import (
    MASCARAS,
    PEDAL,
    TECLA_1,
    UNIQS,
    _Acionador,
    _botao_do_pad,
    _Mesa,
    _No,
    _pad,
)

BURACO = SimpleNamespace(type=ecodes.EV_SYN, code=ecodes.SYN_DROPPED, value=0)
FIM_DO_QUADRO = SimpleNamespace(type=ecodes.EV_SYN, code=ecodes.SYN_REPORT, value=0)


class _NoQueGuarda(_No):

    def __init__(self, cruz: int) -> None:
        super().__init__()
        self.cruz = cruz
        self.cruzes: list[int] = []
        self.gatilhos: list[int] = []

    def write(self, tipo: int, codigo: int, valor: int) -> None:
        if tipo == ecodes.EV_KEY and codigo == self.cruz:
            self.cruzes.append(valor)
        elif tipo == ecodes.EV_ABS and codigo == ecodes.ABS_Z and valor != self.l2:
            self.gatilhos.append(valor)
        super().write(tipo, codigo, valor)


class _AcionadorDoKernel(_Acionador):

    def __init__(self) -> None:
        super().__init__()
        self.ativas: list[int] = []

    def active_keys(self) -> list[int]:
        return list(self.ativas)

    def chegar(self, *eventos: Any) -> None:
        for ev in eventos:
            self.fila.append(ev)
            os.write(self._escreve, b"!")


def _guardar(pad: Any) -> _NoQueGuarda:
    no = _NoQueGuarda(cast(int, getattr(ecodes, _botao_do_pad(pad, "cross"))))
    pad._device = no
    return no


@pytest.fixture
def mesa_de(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    criadas: list[_Mesa] = []

    def montar(mascara: str, jogador: int) -> tuple[_Mesa, list[_NoQueGuarda]]:
        mesa = _Mesa(monkeypatch, tmp_path / f"m{len(criadas)}", mascara, UNIQS[jogador])
        aparelho = _AcionadorDoKernel()
        mesa.acionador = aparelho
        criadas.append(mesa)
        return mesa, [_guardar(pad) for pad in mesa.pads]

    yield montar
    for mesa in criadas:
        mesa.ponte.parar()


@pytest.fixture
def despertador() -> Any:
    acordou = threading.Event()
    evdev_reader.definir_o_despertador(acordou.set)
    yield acordou
    evdev_reader.definir_o_despertador(None)


def _tocar(mesa: _Mesa, codigo: int, vezes: int = 1) -> None:
    for _ in range(vezes):
        mesa.acionador.apertar(codigo)
        mesa.acionador.apertar(codigo, 0)


@pytest.mark.parametrize("mascara", MASCARAS)
@pytest.mark.parametrize("jogador", range(4))
def test_o_toque_na_mesma_leitura_da_um_quadro_com_o_botao_e_o_seguinte_sem(
    mesa_de: Any, mascara: str, jogador: int,
) -> None:
    mesa, nos = mesa_de(mascara, jogador)
    mesa.tique()
    _tocar(mesa, TECLA_1)
    mesa.tique()
    assert [no.cruzes for no in nos] == [[1] if n == jogador else [] for n in range(4)], (
        "o toque curto vai ao pad do controle dele, num quadro")
    mesa.tique()
    assert [no.cruzes for no in nos] == [[1, 0] if n == jogador else [] for n in range(4)]
    assert mesa.com_a_cruz() == [False] * 4


@pytest.mark.parametrize("mascara", MASCARAS)
@pytest.mark.parametrize("jogador", range(4))
def test_o_toque_no_pedal_do_l2_da_o_gatilho_cheio_num_quadro_so(
    mesa_de: Any, mascara: str, jogador: int,
) -> None:
    mesa, nos = mesa_de(mascara, jogador)
    mesa.tique()
    nos[jogador].gatilhos.clear()
    _tocar(mesa, PEDAL)
    mesa.tique()
    assert [no.l2 for no in nos] == [255 if n == jogador else 0 for n in range(4)]
    mesa.tique()
    assert [no.l2 for no in nos] == [0] * 4
    assert nos[jogador].gatilhos == [255, 0]


@pytest.mark.parametrize("jogador", range(4))
def test_o_aperto_acorda_a_entrega_sem_esperar_a_volta_do_laco(
    mesa_de: Any, despertador: threading.Event, jogador: int,
) -> None:
    mesa, _nos = mesa_de("dualsense", jogador)
    mesa.tique()
    despertador.clear()
    mesa.acionador.apertar(TECLA_1)
    assert despertador.wait(2.0), "o fio da ponte lê o aperto e acorda quem entrega ao jogo"
    assert mesa.ponte.apertados(UNIQS[jogador]) == frozenset({"cross"}), (
        "a leitura do fio já vale, sem a volta do laço")


def test_o_toque_entregue_pede_o_quadro_que_o_solta(
    mesa_de: Any, despertador: threading.Event,
) -> None:
    mesa, nos = mesa_de("xbox", 1)
    mesa.tique()
    _tocar(mesa, TECLA_1)
    mesa.ponte._fio.parar()  # type: ignore[union-attr]
    mesa.ponte._fio = None
    despertador.clear()
    mesa.tique()
    assert nos[1].cruzes == [1]
    assert despertador.is_set(), "o quadro do toque acorda o seguinte, que solta o botão"


@pytest.mark.parametrize("jogador", range(4))
def test_dois_toques_na_mesma_leitura_viram_um_quadro(mesa_de: Any, jogador: int) -> None:
    mesa, nos = mesa_de("dualsense", jogador)
    mesa.tique()
    _tocar(mesa, TECLA_1, vezes=2)
    mesa.tique()
    mesa.tique()
    assert nos[jogador].cruzes == [1, 0]


def test_o_toque_de_antes_do_pad_nascer_nao_chega(mesa_de: Any) -> None:
    mesa, nos = mesa_de("dualsense", 0)
    pad = mesa.daemon._gamepad_device
    mesa.daemon._gamepad_device = None
    mesa.tique()
    _tocar(mesa, TECLA_1)
    mesa.tique()
    mesa.daemon._gamepad_device = pad
    mesa.tique()
    assert nos[0].cruzes == []


@pytest.mark.parametrize("jogador", (1, 2, 3))
def test_o_toque_do_pad_que_saiu_nao_vai_ao_pad_novo(mesa_de: Any, jogador: int) -> None:
    mesa, _nos = mesa_de("xbox", jogador)
    mesa.tique()
    _tocar(mesa, TECLA_1)
    novo, _no = _pad("xbox")
    guardado = _guardar(novo)
    mesa.coop._players[UNIQS[jogador]].vpad = novo
    mesa.tique()
    assert guardado.cruzes == []


@pytest.mark.parametrize("jogador", range(4))
def test_o_toque_no_assentamento_nao_chega(mesa_de: Any, jogador: int) -> None:
    mesa, nos = mesa_de("dualsense", jogador)
    mesa.tique()
    _tocar(mesa, TECLA_1)
    mesa.daemon._input_ready_at = 1.0
    mesa.tique()
    assert nos[jogador].cruzes == []
    mesa.acionador.apertar(TECLA_1)
    mesa.tique()
    assert nos[jogador].cruzes == [1], "o que está seguro depois do assentamento chega"


@pytest.mark.parametrize("jogador", range(4))
def test_o_buraco_rele_o_kernel_e_nao_inventa_aperto(mesa_de: Any, jogador: int) -> None:
    mesa, nos = mesa_de("dualsense", jogador)
    aparelho = cast(_AcionadorDoKernel, mesa.acionador)
    mesa.tique()
    aparelho.chegar(BURACO, SimpleNamespace(type=ecodes.EV_KEY, code=TECLA_1, value=1),
                    FIM_DO_QUADRO)
    mesa.tique()
    mesa.tique()
    assert nos[jogador].cruzes == [], "o aperto perdido no buraco não vira toque"
    aparelho.ativas = [TECLA_1]
    aparelho.chegar(BURACO, FIM_DO_QUADRO)
    mesa.tique()
    assert nos[jogador].cruzes == [1], "o que o kernel diz seguro depois do buraco vale"
