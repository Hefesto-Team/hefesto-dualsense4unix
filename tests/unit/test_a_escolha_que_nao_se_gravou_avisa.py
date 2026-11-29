"""A escolha que não se gravou avisa que vale só até reiniciar (A-ESCOLHA-QUE-NAO-SE-GRAVOU-...-01).

Toda marca da sessão passa pelo gravador único (``session._gravando``): devolve se gravou e, se
não, avisa em ``warning`` com o erro. O ``freestyle.set`` responde ``guardado`` lendo de volta o
que o próximo início do serviço vai ler, e a linha de comando diz «vale só até reiniciar».

MORDIDAS: voltar o ``logger.debug`` no ``_gravando`` reprova o aviso; tirar o ``guardado`` da
resposta do ``freestyle.set`` reprova o handler e a linha de comando; devolver ``None`` em um
``save_*`` reprova a lista.
"""
from __future__ import annotations

import asyncio
import os
import socket
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from structlog.testing import capture_logs
from typer.testing import CliRunner

from hefesto_dualsense4unix.cli import cmd_freestyle
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.profiles.manager import ligar_o_freestyle
from hefesto_dualsense4unix.utils import session, xdg_paths

SAVES: dict[str, Callable[[], Any]] = {
    "save_last_profile": lambda: session.save_last_profile("Perfil"),
    "save_active_marker": lambda: session.save_active_marker("Perfil"),
    "save_paused_state": lambda: session.save_paused_state(True),
    "save_freestyle_ligado": lambda: session.save_freestyle_ligado(True),
    "save_native_mode": lambda: session.save_native_mode(True),
    "save_mouse_emulation": lambda: session.save_mouse_emulation(True, 5, 5),
    "save_keyboard_emulation": lambda: session.save_keyboard_emulation(True),
    "save_navegacao_interna": lambda: session.save_navegacao_interna(True, "interna"),
    "save_big_picture": lambda: session.save_big_picture(True),
    "save_plugins_enabled": lambda: session.save_plugins_enabled(True),
    "save_metrics_enabled": lambda: session.save_metrics_enabled(True),
    "save_gamepad_emulation": lambda: session.save_gamepad_emulation(True, "xbox"),
    "save_gamepad_caminho": lambda: session.save_gamepad_caminho("xbox", origem="teste"),
    "save_coop_enabled": lambda: session.save_coop_enabled(True),
    "save_arranjo_do_desktop": lambda: session.save_arranjo_do_desktop(session.ARRANJO_NAVEGACAO),
}


@pytest.fixture(autouse=True)
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share"),
                     ("XDG_RUNTIME_DIR", "run")):
        (casa / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(casa / sub))
    monkeypatch.setenv("HOME", str(casa))

    def _sem_rede(host: object, *_a: object, **_k: object) -> list[object]:
        raise OSError(f"o teste foi à rede: {host}")

    monkeypatch.setattr(socket, "getaddrinfo", _sem_rede)
    return casa


@pytest.fixture
def pasta_sem_escrita(monkeypatch: pytest.MonkeyPatch) -> None:
    def _nao_escreve(*_a: object, **_k: object) -> Path:
        raise OSError("pasta de configuração sem escrita")

    monkeypatch.setattr(session, "config_dir", _nao_escreve)
    monkeypatch.setattr(xdg_paths, "config_dir", _nao_escreve)


@pytest.mark.parametrize("nome", sorted(SAVES))
def test_com_a_pasta_gravavel_cada_gravador_diz_que_gravou(nome: str) -> None:
    assert SAVES[nome]() is True


@pytest.mark.parametrize("nome", sorted(SAVES))
def test_sem_escrita_cada_gravador_diz_que_nao_gravou_e_avisa(
    nome: str, pasta_sem_escrita: None
) -> None:
    with capture_logs() as registro:
        resultado = SAVES[nome]()
    assert resultado is False
    avisos = [linha for linha in registro if linha["log_level"] == "warning"]
    assert len(avisos) == 1
    assert "sem escrita" in avisos[0]["err"]


def test_o_arranjo_fora_da_lista_nao_grava_e_diz_que_nao() -> None:
    assert session.save_arranjo_do_desktop("arranjo-que-nao-existe") is False


class _Handlers(IpcHandlersMixin):
    """O mixin de verdade; o perfil que o Freestyle ativa é o do escritor único."""

    def __init__(self) -> None:
        self.store = StateStore()
        self.profile_manager = None
        self.daemon = None

    async def _handle_profile_switch(self, params: dict[str, Any]) -> dict[str, Any]:
        ligar_o_freestyle(self.store, True)
        return {"active_profile": params["name"]}

    async def _o_que_volta_sem_o_freestyle(self) -> dict[str, Any]:
        ligar_o_freestyle(self.store, False)
        return {"active_profile": None}


def test_o_freestyle_set_diz_guardado_quando_o_disco_guarda() -> None:
    h = _Handlers()
    ligou = asyncio.run(h._handle_freestyle_set({"ligado": True}))
    assert (ligou["freestyle_ligado"], ligou["guardado"]) == (True, True)
    desligou = asyncio.run(h._handle_freestyle_set({"ligado": False}))
    assert (desligou["freestyle_ligado"], desligou["guardado"]) == (False, True)


def test_o_freestyle_set_diz_que_nao_guardou_quando_a_escrita_falha(
    pasta_sem_escrita: None,
) -> None:
    h = _Handlers()
    with capture_logs() as registro:
        resposta = asyncio.run(h._handle_freestyle_set({"ligado": True}))
    assert resposta["status"] == "ok"
    assert (resposta["freestyle_ligado"], resposta["guardado"]) == (True, False)
    assert any(linha["event"] == "freestyle_ligado_nao_salvou" for linha in registro)


@pytest.mark.skipif(os.geteuid() == 0, reason="o root escreve em pasta só de leitura")
@pytest.mark.parametrize("ligado", [True, False])
def test_com_a_pasta_so_de_leitura_de_verdade_o_freestyle_set_diz_que_nao_guardou(
    ligado: bool,
) -> None:
    h = _Handlers()
    asyncio.run(h._handle_freestyle_set({"ligado": not ligado}))
    pasta = xdg_paths.config_dir()
    pasta.chmod(0o500)
    try:
        resposta = asyncio.run(h._handle_freestyle_set({"ligado": ligado}))
    finally:
        pasta.chmod(0o700)
    assert resposta["guardado"] is False


@pytest.mark.parametrize(("guardado", "diz"), [(False, True), (True, False)])
def test_a_linha_de_comando_diz_que_vale_so_ate_reiniciar(
    monkeypatch: pytest.MonkeyPatch, guardado: bool, diz: bool
) -> None:
    from hefesto_dualsense4unix.app import ipc_bridge

    corpo = {"status": "ok", "freestyle_ligado": True, "guardado": guardado}
    monkeypatch.setattr(
        ipc_bridge, "pedir_ao_servico",
        lambda *_a, **_k: ipc_bridge.Desfecho(ipc_bridge.ATENDEU, corpo),
    )
    resultado = CliRunner().invoke(cmd_freestyle.app, ["on"], env={"COLUMNS": "200"})
    assert resultado.exit_code == 0
    assert ("vale só até reiniciar" in resultado.output) is diz
