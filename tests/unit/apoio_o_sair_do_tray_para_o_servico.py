from __future__ import annotations

from typing import Any

import pytest

from tests.unit import test_tray_a_listinha as base

ROTULO = "Sair"

gtk_de_mentira = base.gtk_de_mentira


class _Indicador:
    @staticmethod
    def new(*_a: Any) -> _Indicador:
        return _Indicador()

    class _Ns:
        class IndicatorStatus:
            ACTIVE = 1

    _hefesto_ns = _Ns

    def set_status(self, _s: Any) -> None:
        pass

    def set_title(self, _t: str) -> None:
        pass

    def set_menu(self, _m: Any) -> None:
        pass


@pytest.fixture
def sincrono(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.app import ipc_bridge

    def _run(fn: Any, ok: Any, falha: Any = None) -> None:
        try:
            resultado = fn()
        except Exception as erro:
            if falha is not None:
                falha(erro)
            return
        ok(resultado)

    monkeypatch.setattr(ipc_bridge, "run_in_thread", _run)


def _tray_montado(mod: Any, monkeypatch: pytest.MonkeyPatch, **extras: Any) -> Any:
    saidas: list[str] = []
    tray = mod.AppTray(
        on_show_window=lambda: None,
        on_quit=lambda: saidas.append("on_quit"),
        on_list_profiles=lambda: [],
        on_switch_profile=lambda _n: True,
        **extras,
    )
    tray.saidas = saidas
    monkeypatch.setattr(mod.AppTray, "_resolve_indicator",
                        staticmethod(lambda _gi: (_Indicador, "cat")))
    monkeypatch.setattr(mod.AppTray, "_preferred_icon", staticmethod(lambda: "x"))
    monkeypatch.setattr(mod.AppTray, "_ensinar_o_caminho_do_icone", lambda self, _i: None)
    monkeypatch.setattr(mod.AppTray, "_tick_refresh", lambda self: True)
    monkeypatch.setattr(mod.AppTray, "_render_profiles", lambda self, _p: None)
    monkeypatch.setattr(mod, "GLib", type("G", (), {
        "timeout_add_seconds": staticmethod(lambda *_a: 0),
        "timeout_add": staticmethod(lambda *_a: 0),
    }))
    monkeypatch.setattr(mod, "_desktop_is_cosmic", lambda: False)
    monkeypatch.setattr(base._Item, "set_submenu", lambda self, _m: None, raising=False)
    assert tray._start_deferred() is True
    return tray


def _sair(tray: Any) -> Any:
    itens = [i for i in tray._menu.itens if i.get_label() == ROTULO]
    assert len(itens) == 1, "o item Sair tem de existir uma vez só"
    return itens[0]


