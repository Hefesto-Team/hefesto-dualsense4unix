from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from hefesto_dualsense4unix.app.actions import daemon_actions

_FUNCOES: dict[str, str] = {
    "_daemon_status": "daemon_status",
    "_systemctl_status_text": "systemctl_status_text",
    "_systemctl_oneline": "systemctl_oneline",
    "_find_repo_file": "find_repo_file",
    "_invoke_systemctl": "invoke_systemctl",
    "_read_daemon_pid": "read_daemon_pid",
    "_is_service_active": "is_service_active",
    "_daemon_pid_alive": "daemon_pid_alive",
}


_PROPRIOS: list[pytest.MonkeyPatch] = []
_ATUAL: list[Any] = []


def atual() -> Any:
    return _ATUAL[-1]


def _nao_previsto(nome: str) -> Callable[..., Any]:
    def _levanta(*_a: Any, **_k: Any) -> Any:
        raise AssertionError(f"o dublê do serviço não prevê `{nome}`")

    return _levanta


def instalar(
    janela: Any, monkeypatch: pytest.MonkeyPatch | None = None, *, so_o_que_declara: bool = False
) -> Any:
    _ATUAL.append(janela)
    mp = monkeypatch if monkeypatch is not None else pytest.MonkeyPatch()
    if monkeypatch is None:
        _PROPRIOS.append(mp)
    for velho, novo in _FUNCOES.items():
        alvo = getattr(janela, velho, None)
        if alvo is None and so_o_que_declara:
            continue
        mp.setattr(daemon_actions, novo, alvo if alvo is not None else _nao_previsto(velho))
    return janela


def desinstalar() -> None:
    while _PROPRIOS:
        _PROPRIOS.pop().undo()
