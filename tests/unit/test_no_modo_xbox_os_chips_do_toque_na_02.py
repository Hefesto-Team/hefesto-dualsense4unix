from __future__ import annotations

import inspect
from typing import Any

import pytest

_P1, _P2, _P4 = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:04"


def _ponte_que_anota(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, Any]]:
    from hefesto_dualsense4unix.app import ipc_bridge

    pedidos: list[tuple[str, Any]] = []

    def _safe_call(method: str, params: Any = None) -> tuple[bool, Any]:
        pedidos.append((method, params))
        return True, {"status": "ok"}

    monkeypatch.setattr(ipc_bridge, "_safe_call", _safe_call)
    return pedidos


def test_a_ponte_leva_o_toque(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.app import ipc_bridge

    pedidos = _ponte_que_anota(monkeypatch)
    ipc_bridge.mira_set_detalhado(toque="zonas", uniq=_P2)
    ipc_bridge.mira_set_detalhado(toque="nenhum", uniq=_P2)
    assert pedidos == [
        ("mira.set", {"toque": "zonas", "uniq": _P2}),
        ("mira.set", {"toque": "nenhum", "uniq": _P2}),
    ]


def test_os_chamadores_de_hoje_mandam_o_mesmo_corpo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.app import ipc_bridge

    pedidos = _ponte_que_anota(monkeypatch)
    ipc_bridge.mira_set_detalhado(ligada=True, uniq=_P1)
    ipc_bridge.mira_set_detalhado(sensibilidade_h=9, uniq=_P1)
    assert ipc_bridge.mira_set_detalhado(uniq=_P1) is None
    assert pedidos == [
        ("mira.set", {"ligada": True, "uniq": _P1}),
        ("mira.set", {"sensibilidade_h": 9, "uniq": _P1}),
    ]
    padrao = inspect.signature(ipc_bridge.mira_set_detalhado).parameters
    assert "inclinacao" not in padrao
    assert padrao["toque"].default is None
