"""O systemd e o pid do daemon, de mentira, para as réguas das abas e da bandeja.

`daemon_actions` tem as funções que falam com o `systemctl --user` e com quem segura a vez do
daemon. A régua que não pode tocar a máquina entrega a `instalar` um dublê com os métodos
de que precisa (os nomes de antes, com o sublinhado), e as funções do módulo passam a falar com ele.
O que o dublê não declara levanta no teste, em vez de ir ao `systemctl` de quem roda.
"""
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

_REAIS: dict[str, Callable[..., Any]] = {
    novo: getattr(daemon_actions, novo) for novo in _FUNCOES.values()
}

_PROPRIOS: list[pytest.MonkeyPatch] = []
_ATUAL: list[Any] = []


def atual() -> Any:
    """O dublê que `instalar` pôs por último."""
    return _ATUAL[-1]


def real(nome: str) -> Callable[..., Any]:
    """A função de verdade de `daemon_actions`, para o dublê que só troca parte do serviço."""
    return _REAIS[nome]


def _nao_previsto(nome: str) -> Callable[..., Any]:
    def _levanta(*_a: Any, **_k: Any) -> Any:
        raise AssertionError(f"o dublê do serviço não prevê `{nome}`")

    return _levanta


def instalar(
    janela: Any, monkeypatch: pytest.MonkeyPatch | None = None, *, so_o_que_declara: bool = False
) -> Any:
    """Faz as funções de `daemon_actions` falarem com `janela`; devolve a própria `janela`.

    Sem `monkeypatch`, o desfazer é de `desinstalar()`. Com `so_o_que_declara`, o que o dublê não
    traz segue sendo a função de verdade, em vez de levantar.
    """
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
    """Devolve as funções de `daemon_actions` ao que eram antes de `instalar`."""
    while _PROPRIOS:
        _PROPRIOS.pop().undo()
