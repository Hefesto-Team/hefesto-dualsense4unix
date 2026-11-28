"""O teclado ligado pela tela recebe a tabela do perfil.

O-TECLADO-LIGADO-PELA-TELA-RECEBE-A-TABELA-DO-PERFIL-01. Ligar a Função do teclado pela tela
(`keyboard.emulation.set`, `desktop.status.set`) cria um teclado virtual com os mapeamentos de
fábrica, e nada levava a ele a tabela do perfil ativo: só o `_ligar_o_teclado_do_perfil` o fazia.
Quem pôs uma tecla num botão, desligou e religou a Função do teclado, ficava sem a escolha até a
próxima ativação do perfil.

O instrumento é o daemon real (só o nascimento do teclado troca o `uinput` por um nó de mentira que
grava `(tecla, valor)`) e o `UinputKeyboardDevice` do produto: o direcional para cima, apertado,
emite a tecla do perfil (o teclado de fábrica não tem o direcional: as setas são do mouse).

MORDIDA: tirar o `_levar_a_tabela_ao_teclado_novo` do `set_keyboard_emulation` deixa o direcional
sem a tecla do perfil e reprova.
"""
from __future__ import annotations

import sys
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.integrations.uinput_keyboard import (
    SUPPORTED_KEYS,
    UinputKeyboardDevice,
)
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils.session import ARRANJO_NAVEGACAO, ARRANJO_POINT_AND_CLICK

NOME = "Perfil do F11"
_CODIGOS = tuple(SUPPORTED_KEYS)


class _No:
    """O nó de mentira: guarda `(tecla, valor)` na ordem em que o produto emite."""

    def __init__(self) -> None:
        self.eventos: list[tuple[str, int]] = []

    def emit(self, ev: tuple[int, int], valor: int, syn: bool = True) -> None:
        self.eventos.append((_CODIGOS[ev[1]], valor))

    def syn(self) -> None:
        return None

    def destroy(self) -> None:
        return None


class _Mouse:
    """O mouse virtual de mentira: guarda o que o perfil lhe entregou."""

    def __init__(self) -> None:
        self.acoes: list[Any] = []

    def set_button_actions(self, *args: Any) -> None:
        self.acoes.append(args)


class _Daemon(Daemon):
    """O daemon real; só o nascimento do teclado usa o `uinput` de mentira."""

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.nos: list[_No] = []

    def _start_keyboard_emulation(self) -> bool:
        if self._keyboard_device is None and self.config.keyboard_emulation_enabled:
            teclado = UinputKeyboardDevice()
            assert teclado.start()
            self._keyboard_device = teclado
        return self._keyboard_device is not None

    def _stop_keyboard_emulation(self) -> None:
        if self._keyboard_device is not None:
            self._keyboard_device.stop()
        self._keyboard_device = None

    def set_mouse_emulation(self, *args: Any, **kwargs: Any) -> bool:
        return True

    def set_emulation_suppressed(self, *args: Any, **kwargs: Any) -> bool:
        return True


@pytest.fixture
def nos(monkeypatch: pytest.MonkeyPatch) -> list[_No]:
    criados: list[_No] = []

    def _device(*_a: object, **_k: object) -> _No:
        criados.append(_No())
        return criados[-1]

    mod = SimpleNamespace(Device=_device)
    for i, nome in enumerate(_CODIGOS):
        setattr(mod, nome, (1, i))
    monkeypatch.setitem(sys.modules, "uinput", mod)
    return criados


def _perfil(tecla: str) -> None:
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.profiles.schema import Profile

    loader.save_profile(Profile.model_validate({
        "name": NOME, "match": {"type": "any"}, "button_actions": {"dpad_up": tecla},
    }))


def _daemon(ativo: str | None = NOME, arranjo: str = ARRANJO_NAVEGACAO) -> _Daemon:
    d = _Daemon(
        controller=FakeController(transport="usb"),
        config=DaemonConfig(keyboard_emulation_enabled=False),
    )
    d._mouse_device = _Mouse()
    d._arranjo_do_desktop = arranjo
    if ativo is not None:
        d.store.set_active_profile(ativo)
    return d


def _o_direcional_emite(d: _Daemon, no: _No) -> list[tuple[str, int]]:
    d._keyboard_device.dispatch(frozenset({"dpad_up"}))
    d._keyboard_device.dispatch(frozenset())
    return [e for e in no.eventos if e[1] == 1]


def test_religar_a_funcao_do_teclado_pela_tela_traz_a_tecla_do_perfil(nos: list[_No]) -> None:
    """Perfil com `dpad_up=KEY_F11`: ligar, desligar e religar, e o direcional emite só F11."""
    _perfil("KEY_F11")
    d = _daemon()

    assert d.set_keyboard_emulation(True)
    assert d.set_keyboard_emulation(False)
    assert d.set_keyboard_emulation(True)

    assert len(nos) == 2
    assert _o_direcional_emite(d, nos[-1]) == [("KEY_F11", 1)]


def test_a_primeira_ligada_pela_tela_tambem_leva_a_tabela(nos: list[_No]) -> None:
    _perfil("KEY_F10")
    d = _daemon()

    assert d.set_keyboard_emulation(True)

    assert _o_direcional_emite(d, nos[-1]) == [("KEY_F10", 1)]


def test_o_status_da_navegacao_liga_o_teclado_com_a_tabela_do_perfil(nos: list[_No]) -> None:
    _perfil("KEY_F9")
    d = _daemon()

    desfecho = d.definir_o_status_da_navegacao(True, origin="manual")

    assert desfecho["teclado"] is True
    assert _o_direcional_emite(d, nos[-1]) == [("KEY_F9", 1)]


def test_sem_perfil_ativo_o_teclado_nasce_com_o_de_fabrica_e_nao_quebra(nos: list[_No]) -> None:
    d = _daemon(ativo=None)

    assert d.set_keyboard_emulation(True)

    assert _o_direcional_emite(d, nos[-1]) == []
    assert d._keyboard_device.bindings


def test_no_point_and_click_o_teclado_religado_volta_com_a_tabela_dele(nos: list[_No]) -> None:
    """O arranjo no Point and click manda no desktop: a tabela dele cobre a do perfil."""
    _perfil("KEY_F11")
    d = _daemon(arranjo=ARRANJO_POINT_AND_CLICK)

    d.set_keyboard_emulation(True)
    d.set_keyboard_emulation(False)
    d.set_keyboard_emulation(True)

    assert _o_direcional_emite(d, nos[-1]) == [("KEY_UP", 1)]


def test_o_key_bindings_do_perfil_tambem_chega_ao_teclado_religado(nos: list[_No]) -> None:
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.profiles.schema import Profile

    loader.save_profile(Profile.model_validate({
        "name": NOME, "match": {"type": "any"}, "key_bindings": {"options": ["KEY_F11"]},
    }))
    d = _daemon()
    d.set_keyboard_emulation(True)
    d.set_keyboard_emulation(False)
    d.set_keyboard_emulation(True)

    d._keyboard_device.dispatch(frozenset({"options"}))

    assert [e for e in nos[-1].eventos if e[1] == 1] == [("KEY_F11", 1)]


def test_o_teclado_que_ja_estava_ligado_nao_recebe_a_tabela_de_novo(nos: list[_No]) -> None:
    _perfil("KEY_F11")
    d = _daemon()
    d.set_keyboard_emulation(True)
    d._keyboard_device.set_bindings({})

    d.set_keyboard_emulation(True)

    assert d._keyboard_device.bindings == {}


def test_o_teclado_ligado_pelo_reload_da_config_tambem_recebe_a_tabela(nos: list[_No]) -> None:
    """A outra porta que liga o teclado (`daemon.reload` com `keyboard_emulation_enabled`) leva
    a tabela do perfil como a tela. MORDIDA: tirar a cura do `reload_config` reprova."""
    from dataclasses import replace

    _perfil("KEY_F11")
    d = _daemon()

    d.reload_config(replace(d.config, keyboard_emulation_enabled=True))

    assert len(nos) == 1
    assert _o_direcional_emite(d, nos[-1]) == [("KEY_F11", 1)]
