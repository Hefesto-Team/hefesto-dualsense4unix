"""O serviço confere a versão nova sem a janela (O-SERVICO-CONFERE-A-VERSAO-NOVA-SEM-A-JANELA-01).

Decisão provada: D-2911-O-SERVICO-CONFERE-A-VERSAO-NOVA-SEM-A-JANELA. A bandeja, que sobe no
login, chama o tique ``conferir_sem_a_janela`` do atualizador pelo prazo da escolha: a mesma
passada do vigia da abertura, sem baixar com jogo aberto. O relógio é de mentira.

MORDIDAS: tirar o ``GLib.timeout_add_seconds`` do tique da bandeja reprova o teste do tique;
soltar a fila sem perguntar pelo jogo reprova o do jogo aberto; tirar a conferência recente
reprova o da dispensa.
"""
from __future__ import annotations

import inspect
import socket
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("o serviço que confere a versão nova sem a janela")

from hefesto_dualsense4unix.app import tray
from hefesto_dualsense4unix.app.actions import atualizador as at

AGORA = 1_800_000_000.0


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


class _Conferencias:
    def __init__(self) -> None:
        self.chamadas = 0
        self.em = 0.0

    def __call__(self, rede: bool = True, **_k: Any) -> dict[str, Any]:
        self.chamadas += 1
        self.em = AGORA
        conferencia = {"em": self.em, "rede": rede, "pecas": [
            {"id": "mangohud", "estado": at.NOVA, "marcada": True, "publicada_em": 1.0}]}
        at._gravar_json(at._estado() / at.ARQUIVO_DA_CONFERENCIA, conferencia)
        return conferencia


@pytest.fixture
def conferencias(monkeypatch: pytest.MonkeyPatch) -> _Conferencias:
    falsa = _Conferencias()
    monkeypatch.setattr(at, "conferir", falsa)
    return falsa


def _sem_jogo() -> bool:
    return False


def _soltas() -> tuple[list[list[str]], Any]:
    registro: list[list[str]] = []

    def _soltar(ids: Any) -> bool:
        registro.append(list(ids))
        return True

    return registro, _soltar


def test_vencido_o_prazo_confere_sem_a_janela_e_solta_a_fila(
        conferencias: _Conferencias) -> None:
    """Prova da D-2911-O-SERVICO-CONFERE-A-VERSAO-NOVA-SEM-A-JANELA."""
    at.mudar_a_escolha(sozinho=True, perguntada_em=AGORA - 8 * at.DIA_S)
    soltas, soltar = _soltas()
    assert at.conferir_sem_a_janela(soltar_=soltar, agora=lambda: AGORA, jogo_aberto=_sem_jogo)
    assert conferencias.chamadas == 1
    assert soltas == [["mangohud"]]
    assert at.ler_a_escolha().perguntada_em == AGORA


def test_sem_a_atualizacao_automatica_so_confere_e_nada_se_solta(
        conferencias: _Conferencias) -> None:
    at.mudar_a_escolha(sozinho=False, perguntada_em=AGORA - 8 * at.DIA_S)
    soltas, soltar = _soltas()
    assert at.conferir_sem_a_janela(soltar_=soltar, agora=lambda: AGORA, jogo_aberto=_sem_jogo)
    assert conferencias.chamadas == 1
    assert soltas == []


def test_com_jogo_aberto_nada_se_confere_nem_se_baixa(conferencias: _Conferencias) -> None:
    at.mudar_a_escolha(sozinho=True, perguntada_em=AGORA - 8 * at.DIA_S)
    soltas, soltar = _soltas()
    assert not at.conferir_sem_a_janela(
        soltar_=soltar, agora=lambda: AGORA, jogo_aberto=lambda: True)
    assert conferencias.chamadas == 0
    assert soltas == []


def test_dentro_do_prazo_nada_roda(conferencias: _Conferencias) -> None:
    at.mudar_a_escolha(sozinho=True, perguntada_em=AGORA - 1 * at.DIA_S)
    soltas, soltar = _soltas()
    assert not at.conferir_sem_a_janela(
        soltar_=soltar, agora=lambda: AGORA, jogo_aberto=_sem_jogo)
    assert conferencias.chamadas == 0
    assert soltas == []


def test_com_a_fila_rodando_nada_se_confere(
        conferencias: _Conferencias, monkeypatch: pytest.MonkeyPatch) -> None:
    at.mudar_a_escolha(sozinho=True, perguntada_em=AGORA - 8 * at.DIA_S)
    monkeypatch.setattr(at, "em_curso", lambda: True)
    soltas, soltar = _soltas()
    assert not at.conferir_sem_a_janela(
        soltar_=soltar, agora=lambda: AGORA, jogo_aberto=_sem_jogo)
    assert conferencias.chamadas == 0
    assert soltas == []


def test_a_pergunta_pelo_jogo_que_falha_vale_jogo_aberto(conferencias: _Conferencias) -> None:
    at.mudar_a_escolha(sozinho=True, perguntada_em=AGORA - 8 * at.DIA_S)

    def _cai() -> bool:
        raise OSError("sem resposta")

    soltas, soltar = _soltas()
    assert not at.conferir_sem_a_janela(soltar_=soltar, agora=lambda: AGORA, jogo_aberto=_cai)
    assert conferencias.chamadas == 0
    assert soltas == []


def test_conferencia_recente_dentro_do_prazo_dispensa_a_do_tique(
        conferencias: _Conferencias) -> None:
    at.mudar_a_escolha(sozinho=False, perguntada_em=AGORA - 8 * at.DIA_S)
    _, soltar = _soltas()
    assert at.conferir_sem_a_janela(soltar_=soltar, agora=lambda: AGORA, jogo_aberto=_sem_jogo)
    assert not at.conferir_sem_a_janela(
        soltar_=soltar, agora=lambda: AGORA + 3600, jogo_aberto=_sem_jogo)
    assert conferencias.chamadas == 1
    assert at.conferir_sem_a_janela(
        soltar_=soltar, agora=lambda: AGORA + 8 * at.DIA_S, jogo_aberto=_sem_jogo)
    assert conferencias.chamadas == 2


def test_a_bandeja_arma_o_tique_e_o_tique_chama_o_atualizador(
        monkeypatch: pytest.MonkeyPatch) -> None:
    fonte = inspect.getsource(tray.AppTray._start_deferred)
    assert "GLib.timeout_add_seconds(CONFERENCIA_SEC, self._tick_da_conferencia)" in fonte
    assert "self._primeira_conferencia" in fonte
    chamadas: list[str] = []
    monkeypatch.setattr(at, "conferir_sem_a_janela", lambda: chamadas.append("tique") or True)

    class _FioNoAto:
        def __init__(self, *, target: Any, **_k: Any) -> None:
            self._alvo = target

        def start(self) -> None:
            self._alvo()

    monkeypatch.setattr(tray.threading, "Thread", _FioNoAto)
    assert tray.AppTray._tick_da_conferencia(SimpleNamespace()) is True
    assert chamadas == ["tique"]


def test_o_tique_que_levanta_nao_derruba_a_bandeja(monkeypatch: pytest.MonkeyPatch) -> None:
    def _cai() -> bool:
        raise RuntimeError("rede caiu")

    monkeypatch.setattr(at, "conferir_sem_a_janela", _cai)

    class _FioNoAto:
        def __init__(self, *, target: Any, **_k: Any) -> None:
            self._alvo = target

        def start(self) -> None:
            self._alvo()

    monkeypatch.setattr(tray.threading, "Thread", _FioNoAto)
    assert tray.AppTray._tick_da_conferencia(SimpleNamespace()) is True
