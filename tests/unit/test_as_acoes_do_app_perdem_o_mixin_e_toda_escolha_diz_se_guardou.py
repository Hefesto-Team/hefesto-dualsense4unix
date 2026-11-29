"""As ações do app perdem o mixin e toda escolha diz se guardou (AS-ACOES-DO-APP-...-01).

Duas metades. A primeira: o `DaemonActionsMixin` saiu; o que a aba Sistema usa são funções do
módulo `daemon_actions`, e as três sobras sem leitor (`_toast_light`, `_toast_profile`,
`_VPAD_MARCA_NO_NOME`) não existem mais. A segunda: todo pedido ao serviço que grava escolha da
sessão responde `guardado`, pelo gravador único `session._gravando`: com a pasta de configuração
sem escrita, `guardado: false`; com a pasta boa, `true`.

MORDIDAS: tirar o `@diz_se_guardou` de um handler faz o caso dele reprovar; devolver ao
`session._gravando` o silêncio (sem `_anotar_a_falha`) reprova todos os casos de falha; voltar
qualquer um dos nomes que saíram reprova a lista de nomes.
"""
from __future__ import annotations

import asyncio
import io
import os
import socket
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from rich.console import Console
from structlog.testing import capture_logs

from hefesto_dualsense4unix.app import ipc_bridge
from hefesto_dualsense4unix.app.actions import daemon_actions
from hefesto_dualsense4unix.cli import chamada_ao_servico, cmd_native
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin, diz_se_guardou
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.utils import session, xdg_paths

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "hefesto_dualsense4unix"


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


class _Perfis:
    def activate(self, name: str, origin: str = "manual", relatorio: dict | None = None) -> Any:
        session.save_last_profile(name)
        session.save_active_marker(name)
        return SimpleNamespace(name=name)


class _Daemon:
    """O daemon que grava a escolha pelo gravador único, como os subsistemas de verdade."""

    def __init__(self) -> None:
        self.config = SimpleNamespace(
            gamepad_flavor="dualsense", mouse_emulation_enabled=False,
            mouse_speed=5, mouse_scroll_speed=5, coop_enabled=True,
        )
        self._paused = False
        self._native = False

    def pause(self) -> None:
        Daemon.pause(self)

    def resume(self) -> None:
        Daemon.resume(self)

    def is_native_mode(self) -> bool:
        return self._native

    def set_native_mode(self, enabled: bool, **_k: Any) -> bool:
        self._native = enabled
        session.save_native_mode(enabled)
        return enabled

    def set_mouse_emulation(self, enabled: bool, **_k: Any) -> bool:
        session.save_mouse_emulation(enabled, 5, 5)
        return True

    def set_keyboard_emulation(self, enabled: bool) -> bool:
        session.save_keyboard_emulation(enabled)
        return True

    def set_gamepad_emulation(self, enabled: bool, **_k: Any) -> bool:
        session.save_gamepad_emulation(enabled, "xbox" if enabled else None)
        return True

    def escolher_o_modo_unico(self, *_a: Any, **_k: Any) -> str:
        session.save_gamepad_emulation(True, "xbox")
        return "aplicado"

    def set_coop_enabled(self, enabled: bool, **_k: Any) -> bool:
        session.save_coop_enabled(enabled)
        return enabled

    def definir_a_navegacao_interna(self, **_k: Any) -> dict[str, Any]:
        session.save_navegacao_interna(True, "interna")
        return {"interna_ligada": True, "tipo": "interna"}

    def definir_o_big_picture(self, ligado: bool, **_k: Any) -> dict[str, Any]:
        session.save_big_picture(ligado)
        return {"ligado": ligado}

    def aplicar_o_arranjo_do_desktop(self, **_k: Any) -> dict[str, Any]:
        session.save_arranjo_do_desktop(session.ARRANJO_NAVEGACAO)
        return {"arranjo": session.ARRANJO_NAVEGACAO}

    def definir_o_status_da_navegacao(self, enabled: bool, **_k: Any) -> dict[str, Any]:
        session.save_mouse_emulation(enabled, 5, 5)
        session.save_keyboard_emulation(enabled)
        return {"mouse": True, "teclado": True, "perfil": None, "gravado": False}


class _Handlers(IpcHandlersMixin):
    def __init__(self) -> None:
        self.store = StateStore()
        self.daemon = _Daemon()
        self.profile_manager = _Perfis()

    def _mouse_emulation_payload(self) -> dict[str, Any]:
        return {}

    def _keyboard_emulation_payload(self) -> dict[str, Any]:
        return {}


PEDIDOS: dict[str, tuple[str, dict[str, Any]]] = {
    "profile.switch": ("_handle_profile_switch", {"name": "Perfil"}),
    "daemon.pause": ("_handle_daemon_pause", {}),
    "daemon.resume": ("_handle_daemon_resume", {}),
    "native.mode.set": ("_handle_native_mode_set", {"enabled": True, "origin": "manual"}),
    "mouse.emulation.set": ("_handle_mouse_emulation_set", {"enabled": True}),
    "keyboard.emulation.set": ("_handle_keyboard_emulation_set", {"enabled": True}),
    "gamepad.emulation.set": ("_handle_gamepad_emulation_set", {"enabled": False}),
    "coop.set": ("_handle_coop_set", {"enabled": True}),
    "navegacao.interna.set": ("_handle_navegacao_interna_set", {"ligada": True}),
    "navegacao.big_picture.set": ("_handle_navegacao_big_picture_set", {"ligado": True}),
    "desktop.arranjo.apply": ("_handle_desktop_arranjo_apply", {"origin": "manual"}),
    "desktop.status.set": ("_handle_desktop_status_set", {"enabled": True}),
}


def _pedir(método: str, pre: bool = False) -> dict[str, Any]:
    nome, params = PEDIDOS[método]
    h = _Handlers()
    if pre and método == "daemon.resume":
        h.daemon._paused = True
    return asyncio.run(getattr(h, nome)(params))


@pytest.mark.parametrize("método", sorted(PEDIDOS))
def test_com_a_pasta_boa_o_pedido_responde_guardado_verdadeiro(método: str) -> None:
    resposta = _pedir(método, pre=True)
    assert resposta["guardado"] is True


@pytest.mark.parametrize("método", sorted(PEDIDOS))
def test_sem_escrita_o_pedido_responde_guardado_falso_e_avisa(
    método: str, pasta_sem_escrita: None
) -> None:
    with capture_logs() as registro:
        resposta = _pedir(método, pre=True)
    assert resposta["guardado"] is False
    assert any(linha["log_level"] == "warning" for linha in registro)


@pytest.mark.skipif(os.geteuid() == 0, reason="o root escreve em pasta só de leitura")
@pytest.mark.parametrize("método", sorted(PEDIDOS))
def test_com_a_pasta_so_de_leitura_de_verdade_o_pedido_diz_que_nao_guardou(método: str) -> None:
    """Retomar e co-op só apagam marca: sem marca a apagar nada falha, então a marca vem antes."""
    pasta = xdg_paths.config_dir(ensure=True)
    if método == "daemon.resume":
        session.save_paused_state(True)
    if método == "coop.set":
        (pasta / session._COOP_DISABLED_FLAG_FILE).write_text("1\n", encoding="utf-8")
    pasta.chmod(0o500)
    try:
        resposta = _pedir(método, pre=True)
    finally:
        pasta.chmod(0o700)
    assert resposta["guardado"] is False


def test_o_pedido_que_nao_gravou_nada_nao_inventa_falha() -> None:
    h = _Handlers()
    h.daemon.set_coop_enabled = lambda enabled, **_k: True
    resposta = asyncio.run(h._handle_coop_set({"enabled": True}))
    assert resposta["guardado"] is True


def test_a_falha_de_um_pedido_nao_vaza_para_o_seguinte(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with monkeypatch.context() as m:
        def _nao_escreve(*_a: object, **_k: object) -> Path:
            raise OSError("sem escrita")

        m.setattr(session, "config_dir", _nao_escreve)
        assert _pedir("coop.set")["guardado"] is False
    assert _pedir("coop.set")["guardado"] is True


def test_o_que_o_handler_ja_disse_sobre_o_guardado_fica() -> None:
    class _H:
        @diz_se_guardou
        async def _handle(self, params: dict[str, Any]) -> dict[str, Any]:
            session.save_last_profile("x")
            return {"status": "ok", "guardado": "do-handler"}

    assert asyncio.run(_H()._handle({}))["guardado"] == "do-handler"


def test_o_pedido_que_nao_devolve_dicionario_passa_intacto() -> None:
    class _H:
        @diz_se_guardou
        async def _handle(self, params: dict[str, Any]) -> list[int]:
            return [1]

    assert asyncio.run(_H()._handle({})) == [1]


NOMES_QUE_SAIRAM = {
    "DaemonActionsMixin": (SRC, ROOT / "tests" / "unit"),
    "_VPAD_MARCA_NO_NOME": (SRC, ROOT / "tests" / "unit"),
    "_toast_light": (SRC,),
    "_toast_profile": (SRC,),
}


@pytest.mark.parametrize("nome", sorted(NOMES_QUE_SAIRAM))
def test_o_que_saiu_nao_volta(nome: str) -> None:
    onde: list[str] = []
    for raiz in NOMES_QUE_SAIRAM[nome]:
        for arquivo in raiz.rglob("*.py"):
            if arquivo.name == Path(__file__).name:
                continue
            if nome in arquivo.read_text(encoding="utf-8"):
                onde.append(str(arquivo.relative_to(ROOT)))
    assert onde == []


def test_a_aba_sistema_chama_as_funcoes_do_modulo() -> None:
    for funcao in ("invoke_systemctl", "daemon_status", "read_daemon_pid", "is_service_active",
                   "systemctl_status_text", "find_repo_file", "daemon_pid_alive"):
        assert callable(getattr(daemon_actions, funcao))
    assert not hasattr(daemon_actions, "DaemonActionsMixin")


def _saida() -> tuple[Console, io.StringIO]:
    buffer = io.StringIO()
    return Console(file=buffer, width=200, force_terminal=False), buffer


@pytest.mark.parametrize(("guardado", "diz"), [(False, True), (True, False)])
def test_a_linha_de_comando_diz_que_vale_so_ate_reiniciar(
    monkeypatch: pytest.MonkeyPatch, guardado: bool, diz: bool
) -> None:
    corpo = {"status": "ok", "enabled": True, "guardado": guardado}
    monkeypatch.setattr(
        ipc_bridge, "pedir_ao_servico",
        lambda *_a, **_k: ipc_bridge.Desfecho(ipc_bridge.ATENDEU, corpo),
    )
    console, buffer = _saida()
    resposta = chamada_ao_servico.chamar("coop.set", {"enabled": True}, console_do_comando=console)
    assert resposta == corpo
    assert ("vale só até reiniciar" in buffer.getvalue()) is diz


@pytest.mark.parametrize(("guardado", "diz"), [(False, True), (True, False)])
def test_o_modo_nativo_pela_linha_de_comando_diz_o_mesmo(
    monkeypatch: pytest.MonkeyPatch, guardado: bool, diz: bool
) -> None:
    monkeypatch.setattr(
        ipc_bridge, "_run_call",
        lambda *_a, **_k: {"status": "ok", "native_mode": True, "guardado": guardado},
    )
    console, buffer = _saida()
    monkeypatch.setattr(cmd_native, "console", console)
    cmd_native._call_sync("native.mode.set", {"enabled": True})
    assert ("vale só até reiniciar" in buffer.getvalue()) is diz


def test_o_perfil_ativado_pela_linha_de_comando_diz_o_mesmo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    corpo = {"active_profile": "Perfil", "guardado": False}
    monkeypatch.setattr(
        ipc_bridge, "pedir_ao_servico",
        lambda *_a, **_k: ipc_bridge.Desfecho(ipc_bridge.ATENDEU, corpo),
    )
    console, buffer = _saida()
    desfecho = ipc_bridge.pedir_ao_servico("profile.switch", {"name": "Perfil"})
    chamada_ao_servico.sair_se_o_servico_vive(console, desfecho)
    assert "vale só até reiniciar" in buffer.getvalue()


DELEGAM: dict[str, str] = {"_handle_gamepad_mask_set": "_handle_gamepad_emulation_set"}


def _handlers_que_dizem_se_guardou() -> set[str]:
    linhas = (SRC / "daemon" / "ipc_handlers.py").read_text(encoding="utf-8").splitlines()
    achados: set[str] = set()
    for i, linha in enumerate(linhas):
        if linha.strip() == "@diz_se_guardou":
            seguinte = linhas[i + 1].strip()
            achados.add(seguinte.split("def ", 1)[1].split("(", 1)[0])
    return achados


def _metodos_do_servidor() -> dict[str, str]:
    import re

    texto = (SRC / "daemon" / "ipc_server.py").read_text(encoding="utf-8")
    return dict(re.findall(r'"([\w.]+)": self\.(_handle_\w+),', texto))


def test_todo_handler_que_diz_se_guardou_tem_o_caso_dele() -> None:
    assert _handlers_que_dizem_se_guardou() == {nome for nome, _p in PEDIDOS.values()}


def test_o_contrato_lista_os_pedidos_que_dizem_se_guardou() -> None:
    import re

    decorados = _handlers_que_dizem_se_guardou()
    fonte = (SRC / "daemon" / "ipc_handlers.py").read_text(encoding="utf-8")
    for quem, para in DELEGAM.items():
        corpo = fonte.split(f"async def {quem}(", 1)[1].split("\n    async def ", 1)[0]
        assert f"self.{para}(" in corpo
    esperado = {
        metodo for metodo, handler in _metodos_do_servidor().items()
        if handler in decorados or DELEGAM.get(handler) in decorados
    }
    contrato = (ROOT / "docs" / "protocol" / "ipc-unix-socket.md").read_text(encoding="utf-8")
    secao = contrato.split("### `guardado`", 1)[1].split("\n### ", 1)[0]
    lista = re.search(r"Todo pedido que grava escolha da sessão \(([^)]*)\)", secao)
    assert lista is not None
    listados = {m.strip() for m in lista.group(1).replace("\n", " ").split(",")}
    assert listados == esperado
