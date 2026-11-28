"""O cursor do toque escreve no mouse um fio por vez.

O-CURSOR-DO-TOQUE-ESCREVE-NO-MOUSE-UM-FIO-POR-VEZ-01. O repasse do primeiro controle roda no fio da
entrada (`gamepad.aplicar_o_toque`, o giro) e o laço do serviço escreve nos mesmos nós de mouse
(`UinputMouseDevice.dispatch`, `CursorDoToque.conferir`): sem trava, dois fios intercalam `REL_X`,
`REL_Y`, o clique e o `syn` do mesmo report, e o fechamento do nó corre no meio de uma escrita.

O nó é de mentira (nunca o uinput de verdade): cada `emit` dorme um instante para o outro fio ter
onde entrar, e anota o fio que escreveu. Entre dois `syn`, toda escrita é de um fio só; o nó
fechado nunca recebe escrita.

MORDIDA: tirar o `_um_escritor_por_vez` dos métodos (ou a trava dele) reprova as quatro provas.
"""
from __future__ import annotations

import sys
import threading
import time
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations.uinput_mouse import CursorDoToque, UinputMouseDevice

_ATRASO_S = 0.0003
_VOLTAS = 120


class _No:
    """O nó de mentira: guarda `(fio, evento, valor)` na ordem e recusa escrita depois do fim."""

    def __init__(self) -> None:
        self.eventos: list[tuple[int, str, int]] = []
        self.destruido = False
        self.escritas_depois_do_fim = 0

    def emit(self, ev: str, valor: int, syn: bool = True) -> None:
        if self.destruido:
            self.escritas_depois_do_fim += 1
            raise OSError("nó fechado")
        time.sleep(_ATRASO_S)
        self.eventos.append((threading.get_ident(), ev, valor))
        if syn:
            self.syn()

    def syn(self) -> None:
        if self.destruido:
            self.escritas_depois_do_fim += 1
            raise OSError("nó fechado")
        time.sleep(_ATRASO_S)
        self.eventos.append((threading.get_ident(), "SYN", 0))

    def destroy(self) -> None:
        self.destruido = True


@pytest.fixture
def no(monkeypatch: pytest.MonkeyPatch) -> _No:
    criado = _No()
    mod = SimpleNamespace(
        Device=lambda *_a, **_k: criado,
        REL_X="REL_X", REL_Y="REL_Y", REL_WHEEL="REL_WHEEL", REL_HWHEEL="REL_HWHEEL",
        BTN_LEFT="BTN_LEFT", BTN_RIGHT="BTN_RIGHT", BTN_MIDDLE="BTN_MIDDLE",
        KEY_UP="KEY_UP", KEY_DOWN="KEY_DOWN", KEY_LEFT="KEY_LEFT", KEY_RIGHT="KEY_RIGHT",
        KEY_ENTER="KEY_ENTER", KEY_ESC="KEY_ESC",
    )
    monkeypatch.setitem(sys.modules, "uinput", mod)
    return criado


def _reports(no: _No) -> list[list[tuple[int, str, int]]]:
    """Os reports: o que sai entre um `syn` e o seguinte."""
    reports: list[list[tuple[int, str, int]]] = []
    atual: list[tuple[int, str, int]] = []
    for evento in no.eventos:
        if evento[1] == "SYN":
            reports.append(atual)
            atual = []
        else:
            atual.append(evento)
    assert not atual, "escrita sem o `syn` que fecha o report"
    return reports


def _dois_fios(a: Any, b: Any) -> list[BaseException]:
    """Roda os dois fios juntos e devolve o que cada um levantou."""
    erros: list[BaseException] = []

    def _guardando(alvo: Any) -> Any:
        def corpo() -> None:
            try:
                alvo()
            except BaseException as exc:
                erros.append(exc)

        return corpo

    fios = [threading.Thread(target=_guardando(a)), threading.Thread(target=_guardando(b))]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join(30)
        assert not fio.is_alive()
    return erros


def _um_fio_por_report(no: _No) -> None:
    reports = _reports(no)
    assert reports, "nada foi escrito"
    misturados = [r for r in reports if len({fio for fio, _e, _v in r}) > 1]
    assert not misturados, (
        f"{len(misturados)} de {len(reports)} reports misturam dois fios, o primeiro: "
        f"{[(e, v) for _f, e, v in misturados[0]]}")


def test_o_cursor_do_toque_mexido_por_dois_fios_nao_mistura_o_report(no: _No) -> None:
    """O fio da entrada move o cursor e o do laço o confere e clica: o report é de um fio só."""
    cursor = CursorDoToque()
    assert cursor.start()

    def entrada() -> None:
        for i in range(_VOLTAS):
            cursor.mover(1.0 + (i % 3), 1.0, peca="p1", agora=float(i))

    def laco() -> None:
        for i in range(_VOLTAS):
            cursor.clicar("p1", i % 2 == 0, agora=float(i))

    erros = _dois_fios(entrada, laco)

    assert erros == [], erros
    _um_fio_por_report(no)


def test_o_giro_do_fio_da_entrada_e_o_tique_do_laco_nao_misturam_o_report_do_mouse(
    no: _No,
) -> None:
    mouse = UinputMouseDevice()
    assert mouse.start()

    def entrada() -> None:
        for i in range(_VOLTAS):
            mouse.emit_gyro_move(2.0, 2.0, now=float(i))

    def laco() -> None:
        for i in range(_VOLTAS):
            apertado = frozenset({"cross"}) if i % 2 == 0 else frozenset()
            mouse.dispatch(
                lx=255, ly=255, rx=128, ry=128, l2=0, r2=0, buttons=apertado, now=float(i))

    erros = _dois_fios(entrada, laco)

    assert erros == [], erros
    _um_fio_por_report(no)


def test_fechar_o_cursor_do_toque_no_meio_da_escrita_do_outro_fio_nao_escreve_no_no_fechado(
    no: _No,
) -> None:
    cursor = CursorDoToque()
    assert cursor.start()

    def entrada() -> None:
        for i in range(_VOLTAS):
            cursor.mover(3.0, 3.0, agora=float(i))

    def laco() -> None:
        time.sleep(0.02)
        cursor.stop()

    erros = _dois_fios(entrada, laco)

    assert erros == [], f"o fio da entrada caiu com o nó fechado no meio: {erros!r}"
    assert no.destruido
    assert no.escritas_depois_do_fim == 0, "o nó fechado recebeu escrita do outro fio"


def test_fechar_o_mouse_no_meio_da_escrita_do_outro_fio_nao_escreve_no_no_fechado(
    no: _No,
) -> None:
    mouse = UinputMouseDevice()
    assert mouse.start()

    def entrada() -> None:
        for i in range(_VOLTAS):
            mouse.emit_gyro_move(3.0, 3.0, now=float(i))

    def laco() -> None:
        time.sleep(0.02)
        mouse.stop()

    erros = _dois_fios(entrada, laco)

    assert erros == [], f"o fio da entrada caiu com o nó fechado no meio: {erros!r}"
    assert no.destruido
    assert no.escritas_depois_do_fim == 0, "o nó fechado recebeu escrita do outro fio"
