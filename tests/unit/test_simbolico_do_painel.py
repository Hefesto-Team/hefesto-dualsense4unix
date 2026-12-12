from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

RAIZ = Path(__file__).resolve().parents[2]

SIMBOLICO = RAIZ / "assets" / "simbolico" / "hefesto-dualsense4unix-symbolic.svg"


@pytest.fixture(scope="module")
def svg() -> str:
    return SIMBOLICO.read_text(encoding="utf-8")


def _tray_com_tema(monkeypatch: pytest.MonkeyPatch, instalados: set[str]):
    import hefesto_dualsense4unix.app.tray as apptray_mod

    tema = SimpleNamespace(has_icon=lambda nome: nome in instalados)
    monkeypatch.setattr(
        apptray_mod,
        "Gtk",
        SimpleNamespace(IconTheme=SimpleNamespace(get_default=lambda: tema)),
    )
    return apptray_mod


def test_preferred_icon_pede_o_simbolico_quando_ele_existe(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "COSMIC")
    monkeypatch.delenv("XDG_SESSION_DESKTOP", raising=False)
    mod = _tray_com_tema(
        monkeypatch, {"hefesto-dualsense4unix-symbolic", "hefesto-dualsense4unix"}
    )
    assert mod.AppTray._preferred_icon() == "hefesto-dualsense4unix-symbolic"


def test_preferred_icon_pede_o_colorido_no_gnome(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "pop:GNOME")
    monkeypatch.delenv("XDG_SESSION_DESKTOP", raising=False)
    mod = _tray_com_tema(
        monkeypatch, {"hefesto-dualsense4unix-symbolic", "hefesto-dualsense4unix"}
    )
    assert mod.AppTray._preferred_icon() == "hefesto-dualsense4unix"


def test_preferred_icon_na_duvida_mantem_o_simbolico(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.delenv("XDG_CURRENT_DESKTOP", raising=False)
    monkeypatch.delenv("XDG_SESSION_DESKTOP", raising=False)
    mod = _tray_com_tema(
        monkeypatch, {"hefesto-dualsense4unix-symbolic", "hefesto-dualsense4unix"}
    )
    assert mod.AppTray._preferred_icon() == "hefesto-dualsense4unix-symbolic"


def test_preferred_icon_cai_no_colorido_em_instalacao_antiga(
    monkeypatch: pytest.MonkeyPatch,
):
    mod = _tray_com_tema(monkeypatch, {"hefesto-dualsense4unix"})
    assert mod.AppTray._preferred_icon() == "hefesto-dualsense4unix"


def test_preferred_icon_cai_no_generico_sem_nada_instalado(
    monkeypatch: pytest.MonkeyPatch,
):
    mod = _tray_com_tema(monkeypatch, set())
    assert mod.AppTray._preferred_icon() == "input-gaming"


def test_preferred_icon_sem_tema_nenhum(monkeypatch: pytest.MonkeyPatch):
    import hefesto_dualsense4unix.app.tray as apptray_mod

    monkeypatch.setattr(
        apptray_mod,
        "Gtk",
        SimpleNamespace(IconTheme=SimpleNamespace(get_default=lambda: None)),
    )
    assert apptray_mod.AppTray._preferred_icon() == "input-gaming"
