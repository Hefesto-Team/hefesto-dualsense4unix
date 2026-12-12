from __future__ import annotations

from tests.conftest import exigir_gi_real

exigir_gi_real("o botão da trava do Proton")

import contextlib
import sys
import types

import pytest


def _install_gi_stubs() -> None:
    existente = sys.modules.get("gi")
    if existente is None or getattr(existente, "__spec__", None) is not None:
        try:
            import gi

            gi.require_version("Gtk", "3.0")
            from gi.repository import Gtk  # noqa: F401

            return
        except Exception:  # pragma: no cover
            pass

    gi_mod = sys.modules.get("gi") or types.ModuleType("gi")
    gi_mod.require_version = lambda _n, _v: None  # type: ignore[attr-defined]
    repo_mod = sys.modules.get("gi.repository") or types.ModuleType(
        "gi.repository"
    )
    gtk_mod = sys.modules.get("gi.repository.Gtk") or types.ModuleType(
        "gi.repository.Gtk"
    )
    glib_mod = sys.modules.get("gi.repository.GLib") or types.ModuleType(
        "gi.repository.GLib"
    )

    for cls_name in (
        "Builder", "Window", "Button", "MessageDialog", "TextView",
        "TextBuffer", "Label", "Box",
    ):
        if not hasattr(gtk_mod, cls_name):
            setattr(gtk_mod, cls_name, type(cls_name, (), {}))
    if not hasattr(gtk_mod, "ResponseType"):
        gtk_mod.ResponseType = type(  # type: ignore[attr-defined]
            "ResponseType", (), {"OK": -5, "CANCEL": -6, "DELETE_EVENT": -4}
        )
    if not hasattr(gtk_mod, "MessageType"):
        gtk_mod.MessageType = type(  # type: ignore[attr-defined]
            "MessageType", (), {"QUESTION": 2}
        )
    if not hasattr(gtk_mod, "ButtonsType"):
        gtk_mod.ButtonsType = type(  # type: ignore[attr-defined]
            "ButtonsType", (), {"NONE": 0}
        )

    glib_mod.timeout_add = lambda *_a, **_kw: 0  # type: ignore[attr-defined]
    glib_mod.timeout_add_seconds = lambda *_a, **_kw: 0  # type: ignore[attr-defined]
    glib_mod.source_remove = lambda *_a, **_kw: None  # type: ignore[attr-defined]
    glib_mod.idle_add = lambda fn, *a, **kw: fn(*a, **kw)  # type: ignore[attr-defined]
    repo_mod.Gtk = gtk_mod  # type: ignore[attr-defined]
    repo_mod.GLib = glib_mod  # type: ignore[attr-defined]

    sys.modules["gi"] = gi_mod
    sys.modules["gi.repository"] = repo_mod
    sys.modules["gi.repository.Gtk"] = gtk_mod
    sys.modules["gi.repository.GLib"] = glib_mod


_install_gi_stubs()

from hefesto_dualsense4unix.app.actions.daemon_actions import (
    format_proton_lock_result,
)

_PP_MODNAME = "hefesto_dualsense4unix.integrations.proton_pin"


class TestFormatDoResultado:
    def test_contagens_int_com_tool(self) -> None:
        msg = format_proton_lock_result(
            {"locked": 3, "skipped": 1, "errors": 0, "tool": "GE-Proton10-34"}
        )
        assert "3 jogo(s)" in msg
        assert "GE-Proton10-34" in msg
        assert "backup" in msg
        assert "1 jogo(s) ficaram como estavam" in msg
        assert "falharam" not in msg

    def test_listas_no_lugar_de_contagens(self) -> None:
        msg = format_proton_lock_result(
            {"locked": ["42", "77"], "skipped": [], "errors": ["99"]}
        )
        assert "2 jogo(s)" in msg
        assert "1 jogo(s) falharam" in msg

    def test_applied_e_sinonimo_de_locked(self) -> None:
        msg = format_proton_lock_result({"applied": 2, "errors": 0})
        assert "2 jogo(s)" in msg
        assert "Pronto" in msg

    def test_nada_a_mudar(self) -> None:
        msg = format_proton_lock_result(
            {"locked": 0, "skipped": 0, "errors": 0}
        )
        assert "Nada a mudar" in msg

    def test_so_erros_nao_diz_pronto(self) -> None:
        msg = format_proton_lock_result(
            {"locked": 0, "skipped": 0, "errors": 2}
        )
        assert "Pronto" not in msg
        assert "2 jogo(s) falharam" in msg

    @pytest.mark.parametrize("torto", [None, "ok", 7, ["lista"]])
    def test_resposta_fora_do_contrato_e_recusa_honesta(
        self, torto: object
    ) -> None:
        msg = format_proton_lock_result(torto)
        assert "Pronto" not in msg
        assert "Não consegui travar o Proton" in msg

    def test_campos_ausentes_viram_zero(self) -> None:
        assert "Nada a mudar" in format_proton_lock_result({})

    def test_bool_nao_conta_como_int(self) -> None:
        assert "Nada a mudar" in format_proton_lock_result({"locked": True})

    def test_tool_nao_string_e_ignorada(self) -> None:
        msg = format_proton_lock_result({"locked": 1, "tool": 10})
        assert "1 jogo(s)" in msg
        assert "10" not in msg.replace("1 jogo", "")


class TestModuloRealExpoeOSimbolo:
    def test_proton_pin_real_expoe_lock_proton_for_all_games(self) -> None:
        import importlib

        pp_real = importlib.import_module(_PP_MODNAME)
        lock_fn = getattr(pp_real, "lock_proton_for_all_games", None)
        assert lock_fn is not None, "o botão da GUI chama exatamente este nome"
        assert callable(lock_fn)


_DISPLAY_OK = False
with contextlib.suppress(Exception):
    import gi as _gi

    _gi.require_version("Gdk", "3.0")
    _gi.require_version("Gtk", "3.0")
    from gi.repository import Gdk as _Gdk

    _DISPLAY_OK = _Gdk.Display.get_default() is not None


