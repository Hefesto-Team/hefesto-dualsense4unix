"""O-ADAPTADOR-NAO-TRAVA-AO-CANCELAR-A-BUSCA-01 — a busca fecha pelo stdin e para uma vez."""

from __future__ import annotations

import dataclasses
import os
import subprocess
import threading
import time
from pathlib import Path
from typing import ClassVar

import pytest

from hefesto_dualsense4unix.integrations import gesto_de_pareamento as gp
from hefesto_dualsense4unix.integrations.bluez_dbus import Escrita
from hefesto_dualsense4unix.integrations.conexao_zumbi import PedidoAPonte
from tests.unit.barramento_de_mentira import ADAPTADOR, PONTE, ainda_varrendo, ambiente, montar


@pytest.fixture()
def barramento(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    raiz = montar(tmp_path)
    for chave in ("SUDO_UID", "SUDO_USER"):
        monkeypatch.delenv(chave, raising=False)
    for chave, valor in ambiente(raiz).items():
        if os.environ.get(chave) != valor:
            monkeypatch.setenv(chave, valor)
    temporarios = tmp_path / "tmp-da-ponte"
    temporarios.mkdir()
    monkeypatch.setenv("TMPDIR", str(temporarios))
    return raiz


def _como_do_root(pedido: PedidoAPonte, sinais: list[int]) -> subprocess.Popen[str]:
    """A ponte de verdade sem o ``sudo``, com o sinal recusado como o do processo do root."""
    processo = gp._abrir_de_verdade(dataclasses.replace(pedido, argv=("bash", *pedido.argv[3:])))

    def recusar(sinal: int) -> None:
        sinais.append(sinal)
        raise PermissionError(1, "Operation not permitted")

    processo.send_signal = recusar  # type: ignore[method-assign,assignment]
    return processo


def test_fechar_encerra_a_ponte_do_root_pelo_stdin_e_pelo_trap(
    barramento: Path, tmp_path: Path
) -> None:
    """O-ADAPTADOR-NAO-TRAVA-AO-CANCELAR-A-BUSCA-01: sem sinal, o EOF fecha a busca em 2 s."""
    sinais: list[int] = []
    janela = gp.JanelaDeBusca(
        ADAPTADOR, 60, caminho=str(PONTE), abrir=lambda pedido: _como_do_root(pedido, sinais)
    )
    assert janela.abrir_a_janela() == ""
    limite = time.monotonic() + 5.0
    while not ainda_varrendo(barramento) and time.monotonic() < limite:
        time.sleep(0.05)
    assert ainda_varrendo(barramento), "a janela de mentira nem abriu"
    processo = janela._processo
    assert processo is not None

    comeco = time.monotonic()
    janela.fechar()
    while processo.poll() is None and time.monotonic() - comeco < 5.0:
        time.sleep(0.05)
    decorrido = time.monotonic() - comeco

    assert processo.poll() is not None and decorrido < 2.0, f"a ponte durou {decorrido:.1f} s"
    assert not ainda_varrendo(barramento), "a ponte saiu e o bluetoothctl seguiu varrendo"
    assert list((tmp_path / "tmp-da-ponte").iterdir()) == [], "o trap não apagou os temporários"
    assert sinais == [], "o fechar mandou sinal a um processo do root"


class _RelogioDeMentira:
    """O ``threading.Timer`` que nunca dispara sozinho: o teste decide quando é o fim."""

    vivos: ClassVar[list[_RelogioDeMentira]] = []

    def __init__(self, intervalo: float, funcao: object) -> None:
        self.intervalo = intervalo
        self.funcao = funcao
        self.daemon = False
        self.iniciado = False
        self.cancelado = False
        _RelogioDeMentira.vivos.append(self)

    def start(self) -> None:
        self.iniciado = True

    def cancel(self) -> None:
        self.cancelado = True

    def disparar(self) -> None:
        assert callable(self.funcao)
        self.funcao()


class _DonoDeMentira:
    """O dono do BlueZ que só conta: quantos ``StartDiscovery`` e quantos ``StopDiscovery``."""

    atende_o_proprio_pareamento = True

    def __init__(self) -> None:
        self.eventos: list[str] = []

    def caminho_do_adaptador(self, endereco: str) -> str:
        return "/org/bluez/hci0"

    def comecar_busca(self, no: str, *, quem: str = "") -> Escrita:
        self.eventos.append("StartDiscovery")
        return Escrita(feita=True)

    def parar_busca(self, no: str, *, quem: str = "") -> Escrita:
        self.eventos.append("StopDiscovery")
        return Escrita(feita=True)

    def aparelhos(self, *, adaptador: str = "") -> tuple[()]:
        return ()


@pytest.fixture()
def relogios(monkeypatch: pytest.MonkeyPatch) -> list[_RelogioDeMentira]:
    _RelogioDeMentira.vivos = []
    monkeypatch.setattr(threading, "Timer", _RelogioDeMentira)
    return _RelogioDeMentira.vivos


def _janela_do_dono(dono: _DonoDeMentira, segundos: int) -> gp.JanelaDeBusca:
    janela = gp.JanelaDeBusca(ADAPTADOR, segundos, dono=dono)  # type: ignore[arg-type]
    assert janela.pelo_dono
    assert janela.abrir_a_janela() == ""
    return janela


def test_a_busca_do_dono_so_para_ao_fim_do_tempo_da_janela_e_uma_vez(
    relogios: list[_RelogioDeMentira],
) -> None:
    """O-ADAPTADOR-NAO-TRAVA-AO-CANCELAR-A-BUSCA-01: nenhum Stop antes do fim, um só no fim."""
    dono = _DonoDeMentira()
    janela = _janela_do_dono(dono, 30)

    assert dono.eventos == ["StartDiscovery"], "a busca foi cancelada antes do fim da janela"
    assert [r.intervalo for r in relogios] == [30], "o relógio não é o tempo da janela"
    assert relogios[0].iniciado

    relogios[0].disparar()
    janela.fechar()
    janela.fechar()

    assert dono.eventos == ["StartDiscovery", "StopDiscovery"], "mais de um cancelamento"


def test_fechar_antes_do_fim_cancela_uma_vez_e_apaga_o_relogio(
    relogios: list[_RelogioDeMentira],
) -> None:
    """O-ADAPTADOR-NAO-TRAVA-AO-CANCELAR-A-BUSCA-01: o fechar cedo para uma vez, sem relógio."""
    dono = _DonoDeMentira()
    janela = _janela_do_dono(dono, 30)

    janela.fechar()
    assert relogios[0].cancelado, "o relógio ficou de pé para cancelar a busca outra vez"
    relogios[0].disparar()
    janela.fechar()

    assert dono.eventos == ["StartDiscovery", "StopDiscovery"], "mais de um cancelamento"


def test_a_janela_que_nao_abriu_nao_cancela_a_busca_de_ninguem(
    relogios: list[_RelogioDeMentira],
) -> None:
    """O-ADAPTADOR-NAO-TRAVA-AO-CANCELAR-A-BUSCA-01: sem ``StartDiscovery``, nenhum ``Stop``."""
    dono = _DonoDeMentira()
    janela = gp.JanelaDeBusca(ADAPTADOR, 30, dono=dono)  # type: ignore[arg-type]

    janela.fechar()

    assert dono.eventos == [] and relogios == []
