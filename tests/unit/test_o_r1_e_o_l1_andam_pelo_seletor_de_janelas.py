from __future__ import annotations

import sys
import types
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.subsystems import mouse as sub_mouse
from hefesto_dualsense4unix.integrations.uinput_keyboard import UinputKeyboardDevice

P3 = "aa:bb:cc:00:00:03"


class _Uinput(types.ModuleType):
    def __init__(self) -> None:
        super().__init__("uinput")
        self.saiu: list[tuple[str, int]] = []

    def __getattr__(self, nome: str) -> Any:
        if nome.startswith(("KEY_", "BTN_", "REL_")):
            return nome
        raise AttributeError(nome)

    def Device(self, caps: Any, name: str = "") -> Any:  # noqa: N802
        mod = self

        class _Dev:
            def emit(self, ev: Any, valor: int, syn: bool = True) -> None:
                mod.saiu.append((ev, valor))

            def syn(self) -> None:
                pass

            def destroy(self) -> None:
                pass

        return _Dev()


@pytest.fixture
def uinput(monkeypatch: pytest.MonkeyPatch) -> _Uinput:
    mod = _Uinput()
    monkeypatch.setitem(sys.modules, "uinput", mod)
    return mod


def _teclado() -> UinputKeyboardDevice:
    teclado = UinputKeyboardDevice()
    assert teclado.start()
    return teclado


def _toques_do_tab_com_o_shift(eventos: list[tuple[str, int]]) -> list[bool]:
    shift = False
    saida: list[bool] = []
    for tecla, valor in eventos:
        if tecla == "KEY_LEFTSHIFT":
            shift = bool(valor)
        elif tecla == "KEY_TAB" and valor == 1:
            saida.append(shift)
    return saida


def test_r1_de_pe_e_l1_tocado_duas_vezes_volta_duas_janelas(uinput: _Uinput) -> None:
    teclado = _teclado()
    teclado.dispatch(frozenset({"r1"}))
    teclado.dispatch(frozenset({"r1", "l1"}))
    teclado.dispatch(frozenset({"r1"}))
    teclado.dispatch(frozenset({"r1", "l1"}))
    teclado.dispatch(frozenset({"r1"}))
    teclado.dispatch(frozenset())
    alt = [valor for tecla, valor in uinput.saiu if tecla == "KEY_LEFTALT"]
    assert alt == [1, 0], f"o Alt não ficou preso do começo ao fim: {alt}"
    assert uinput.saiu[-1] == ("KEY_LEFTALT", 0), "o Alt não foi solto por último"
    assert _toques_do_tab_com_o_shift(uinput.saiu) == [False, True, True], uinput.saiu
    shift = [valor for tecla, valor in uinput.saiu if tecla == "KEY_LEFTSHIFT"]
    assert shift == [1, 0, 1, 0]


def test_l1_de_pe_e_r1_tocado_duas_vezes_avanca_duas_janelas(uinput: _Uinput) -> None:
    teclado = _teclado()
    teclado.dispatch(frozenset({"l1"}))
    teclado.dispatch(frozenset({"l1", "r1"}))
    teclado.dispatch(frozenset({"l1"}))
    teclado.dispatch(frozenset({"l1", "r1"}))
    teclado.dispatch(frozenset({"l1"}))
    shift_antes_de_soltar = [v for t, v in uinput.saiu if t == "KEY_LEFTSHIFT"][-1]
    teclado.dispatch(frozenset())
    assert _toques_do_tab_com_o_shift(uinput.saiu) == [True, False, False], uinput.saiu
    assert [v for t, v in uinput.saiu if t == "KEY_LEFTALT"] == [1, 0]
    assert shift_antes_de_soltar == 1, "o Shift do L1 não voltou depois do toque do R1"
    assert uinput.saiu[-1] == ("KEY_LEFTALT", 0)
    for tecla in ("KEY_LEFTALT", "KEY_LEFTSHIFT", "KEY_TAB"):
        valores = [v for t, v in uinput.saiu if t == tecla]
        assert valores.count(1) == valores.count(0), (tecla, valores)


def test_a_tecla_final_so_fica_solta_no_fim(uinput: _Uinput) -> None:
    teclado = _teclado()
    teclado.dispatch(frozenset({"r1"}))
    teclado.dispatch(frozenset({"r1", "l1"}))
    teclado.dispatch(frozenset({"r1"}))
    teclado.dispatch(frozenset())
    tab = [valor for tecla, valor in uinput.saiu if tecla == "KEY_TAB"]
    assert tab == [1, 0, 1, 0], f"o Tab não foi retocado e solto: {tab}"
    assert [tecla for tecla, _ in uinput.saiu[-2:]] == ["KEY_TAB", "KEY_LEFTALT"]


def test_o_r1_sozinho_e_o_l1_sozinho_seguem_como_antes(uinput: _Uinput) -> None:
    teclado = _teclado()
    teclado.dispatch(frozenset({"r1"}))
    teclado.dispatch(frozenset())
    assert uinput.saiu == [
        ("KEY_LEFTALT", 1), ("KEY_TAB", 1), ("KEY_TAB", 0), ("KEY_LEFTALT", 0)]
    uinput.saiu.clear()
    teclado.dispatch(frozenset({"l1"}))
    teclado.dispatch(frozenset())
    assert uinput.saiu == [
        ("KEY_LEFTALT", 1), ("KEY_LEFTSHIFT", 1), ("KEY_TAB", 1),
        ("KEY_TAB", 0), ("KEY_LEFTSHIFT", 0), ("KEY_LEFTALT", 0)]


def test_a_tecla_de_botao_sem_modificador_segue_presa_e_dividida(uinput: _Uinput) -> None:
    teclado = UinputKeyboardDevice(bindings={"cross": ("KEY_A",), "triangle": ("KEY_A",)})
    assert teclado.start()
    teclado.dispatch(frozenset({"cross"}))
    teclado.dispatch(frozenset({"cross", "triangle"}))
    teclado.dispatch(frozenset({"triangle"}))
    assert uinput.saiu == [("KEY_A", 1)]
    teclado.dispatch(frozenset())
    assert uinput.saiu == [("KEY_A", 1), ("KEY_A", 0)]


def test_o_shift_nao_e_tecla_final(uinput: _Uinput) -> None:
    teclado = UinputKeyboardDevice(bindings={
        "cross": ("KEY_LEFTCTRL", "KEY_LEFTSHIFT"), "circle": ("KEY_LEFTALT", "KEY_LEFTSHIFT")})
    assert teclado.start()
    teclado.dispatch(frozenset({"cross"}))
    teclado.dispatch(frozenset({"cross", "circle"}))
    assert [v for t, v in uinput.saiu if t == "KEY_LEFTSHIFT"] == [1]


def test_o_l1_de_outro_controle_tambem_volta(
    uinput: _Uinput, monkeypatch: pytest.MonkeyPatch
) -> None:
    tabela = sub_mouse.TabelaNoJogo(
        {"r1": "KEY_LEFTALT+KEY_TAB", "l1": "KEY_LEFTALT+KEY_LEFTSHIFT+KEY_TAB"},
        None, ligada=True)
    daemon: Any = types.SimpleNamespace(
        config=types.SimpleNamespace(mouse_speed=6, mouse_scroll_speed=1, poll_hz=60),
        controller=None, store=None, _tabela_no_jogo=tabela, _teclado_so_no_jogo=False,
        _teclado_sempre=False, _estava_no_jogo=False, _keyboard_device=None,
        _emulation_suppressed=False, _suppress_from_profile=False,
        _hotkey_manager=None, _navegacao_interna=None)
    estado = types.SimpleNamespace(
        raw_lx=128, raw_ly=128, raw_rx=128, raw_ry=128, l2_raw=0, r2_raw=0)
    do_p3 = {"l1": frozenset[str]()}
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.subsystems.poll.gatilhos_de_cada_controle",
        lambda d: {P3: (do_p3["l1"], 0, 0)})
    sub_mouse.despachar_no_jogo(daemon, estado, frozenset({"r1"}), no_jogo=True)
    for _ in range(2):
        do_p3["l1"] = frozenset({"l1"})
        sub_mouse.despachar_no_jogo(daemon, estado, frozenset({"r1"}), no_jogo=True)
        do_p3["l1"] = frozenset()
        sub_mouse.despachar_no_jogo(daemon, estado, frozenset({"r1"}), no_jogo=True)
    sub_mouse.despachar_no_jogo(daemon, estado, frozenset(), no_jogo=True)
    teclas = [(t, v) for t, v in uinput.saiu if t.startswith("KEY_")]
    assert _toques_do_tab_com_o_shift(teclas) == [False, True, True], teclas
