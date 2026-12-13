from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import launch_env as le
from hefesto_dualsense4unix.integrations import leitor_do_estado as leitor
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.utils import xdg_paths
from tests.unit import test_o_arme_do_lancamento_nao_le_o_disco_no_laco as laco
from tests.unit import apoio_o_jogo_so_nasce_com_o_ambiente_do_proprio_arme as arme
from tests.unit.test_o_jogo_da_extensao_recebe_o_ambiente_do_jogo import _Servico
from tests.unit.apoio_o_jogo_seguinte_veste_a_propria_roupa import (  # noqa: F401
    JOGO_A,
    _hermetico,
)
from tests.unit.apoio_o_jogo_seguinte_veste_a_propria_roupa import _Mesa as _MesaDoDaemon

_RAIZ = Path(__file__).resolve().parents[2]
_WRAPPER = _RAIZ / "assets" / "hefesto-launch.sh"
_LEITOR = _RAIZ / "src" / "hefesto_dualsense4unix" / "integrations" / "leitor_do_estado.py"
JOGO = "jogo:heroic:jogo-a"
_SONDA = (
    'printf "IGNORE=%s|HIDAPI=%s|JOGO=%s\\n" '
    '"$SDL_GAMECONTROLLER_IGNORE_DEVICES" "$SDL_JOYSTICK_HIDAPI" "${HEFESTO_JOGO:-}"'
)
_UM_DAEMON: Any = object()
_TORTAS = ("jogo:Heroic:x", "jogo:heroic:a/b", "jogo:heroic:", "steam_app_1", "jogo:heroic:a b",
           "", 7, ["jogo:heroic:jogo-a"], True)


@pytest.fixture
def sem_escrevente(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(le, "_ESCREVENTE", None)
    yield
    escrevente = le._ESCREVENTE
    if escrevente is not None:
        le.desarmar_o_escrevente(escrevente)


@pytest.fixture
def runtime() -> Iterator[Path]:
    base = arme._runtime()
    yield base
    shutil.rmtree(base, ignore_errors=True)


def _do_ambiente(texto: str) -> list[str]:
    return [linha for linha in texto.splitlines()
            if linha and not linha.startswith("#") and linha.split("=", 1)[0] in le.ENV_ALLOWLIST]


@pytest.mark.parametrize("modo", ["dualsense", "xbox"])
def test_o_status_com_a_chave_responde_o_padrao_da_foto_sem_armar(
    sem_escrevente: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, modo: str,
) -> None:
    arme._a_mesa_do_lancamento(tmp_path, monkeypatch, arme._perfil(None), em_disco=[], lenta_s=0.0)
    arme._marker(tmp_path)
    daemon: Any = arme._Mesa(flavor=modo)
    bloco = le.o_ambiente_no_status(daemon, {"jogo": JOGO})
    assert bloco, "o status com a chave não respondeu o ambiente"
    ambiente = bloco["ambiente"]
    assert ambiente["jogo"] == JOGO and ambiente["receita"] == []
    laco._MATERIALIZAR(daemon)
    padrao = _do_ambiente((tmp_path / "default.env").read_text(encoding="utf-8"))
    assert padrao, "premissa: o padrão tem linhas"
    assert ambiente["linhas"] == padrao, f"{ambiente['linhas']} != {padrao}"
    assert daemon.aplicados == [], "o status da chave armou o jogo da Steam do marcador"
    assert getattr(daemon, "_launch_env_entregue", None) is None, "registrou a entrega da Steam"


def test_a_steam_vence_a_chave_no_status(
    sem_escrevente: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    arme._a_mesa_do_lancamento(tmp_path, monkeypatch, arme._perfil(None), em_disco=[], lenta_s=0.0)
    daemon: Any = arme._Mesa(flavor="dualsense")
    bloco = le.o_ambiente_no_status(daemon, {"appid": arme.APPID, "jogo": "torta"})
    assert bloco["ambiente"]["appid"] == arme.APPID


@pytest.mark.parametrize("torta", _TORTAS, ids=repr)
def test_a_chave_fora_da_forma_e_o_erro_do_appid_invalido(torta: Any) -> None:
    with pytest.raises(ValueError, match="appid"):
        le.o_ambiente_no_status(_UM_DAEMON, {"appid": 0})
    with pytest.raises(ValueError, match="jogo"):
        le.o_ambiente_no_status(_UM_DAEMON, {"jogo": torta})


def test_sem_pedido_ou_sem_daemon_o_status_segue_sem_o_bloco() -> None:
    assert le.o_ambiente_no_status(_UM_DAEMON, {}) == {}
    assert le.o_ambiente_no_status(None, {"jogo": JOGO}) == {}


@pytest.fixture
def casa_do_laco(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    perfis = tmp_path / "perfis"
    perfis.mkdir()
    monkeypatch.setattr(xdg_paths, "profiles_dir", lambda ensure=False: perfis)
    monkeypatch.setattr(loader, "profiles_dir", lambda ensure=False: perfis)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.steam_launch_options.steam_input_allowlist_path",
        lambda: tmp_path / "steam_input_apps.txt",
    )
    monkeypatch.setattr(le, "materialize_launch_env", laco._MATERIALIZAR)
    monkeypatch.setattr(le, "steam_input_appids", laco._ALLOWLIST)
    return SimpleNamespace(pasta=tmp_path, perfis=perfis)


@pytest.mark.parametrize("pedido", [{"jogo": JOGO}, {"appid": JOGO_A}], ids=["jogo", "appid"])
def test_o_status_da_chave_nao_le_o_disco_no_laco(
    casa_do_laco: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, pedido: dict[str, Any],
) -> None:
    fios: list[int] = []

    def receitas() -> dict[str, dict[str, str]]:
        fios.append(threading.get_ident())
        return {}

    monkeypatch.setattr(le, "_receitas_dos_jogos", receitas)
    mesa = _MesaDoDaemon(monkeypatch, "usb", 0)

    async def corrida() -> tuple[list[str], dict[str, Any], int]:
        laco_vivo = asyncio.get_running_loop()
        def devolver(acao: Any) -> None:
            laco_vivo.call_soon_threadsafe(acao)

        escrevente = le.armar_o_escrevente(devolver, laco_vivo)
        servidor = laco._servidor(mesa, casa_do_laco)
        daemon: Any = mesa.d
        try:
            caderno = le.CadernoDoLancamento(laco_vivo, lambda: None, 60.0, daemon=daemon)
            daemon._caderno_do_lancamento = caderno
            while caderno.folha() is None:
                await asyncio.sleep(0.005)
            await asyncio.sleep(0)
            laco._ESPIA.vistos = []
            fios.clear()
            laco._ESPIA.fio = threading.get_ident()
            try:
                bloco = servidor._agendar_arming_do_launch(
                    pedido, await servidor._receitas_do_pedido(pedido),
                    await servidor._folha_do_pedido(pedido))
            finally:
                laco._ESPIA.fio = None
        finally:
            if escrevente is not None:
                await asyncio.to_thread(le.desarmar_o_escrevente, escrevente)
        return laco._ESPIA.vistos, bloco, threading.get_ident()

    monkeypatch.setattr(os, "stat", laco._ESPIA.stat)
    vistos, bloco, do_laco = asyncio.run(corrida())
    monkeypatch.setattr(os, "stat", laco._STAT)
    assert bloco.get("ambiente", {}).get("linhas"), f"o status não respondeu o ambiente: {bloco}"
    assert vistos == [], f"o status leu o disco no fio do laço: {vistos}"
    assert fios and do_laco not in fios, "as receitas não foram lidas fora do laço"


def _o_wrapper_da_chave(
    runtime: Path, state_home: Path, comando: list[str], extra: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    mudos = runtime / "game-mode-mudo"
    mudos.mkdir(exist_ok=True)
    lar = runtime / "lar"
    lar.mkdir(exist_ok=True)
    for nome in ("system76-power", "busctl", "dbus-send", "systemd-run"):
        falso = mudos / nome
        falso.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        falso.chmod(0o755)
    env = {
        "PATH": f"{mudos}:{os.environ.get('PATH', '/usr/bin:/bin')}",
        "HOME": str(lar),
        "XDG_CONFIG_HOME": str(lar / ".config"),
        "XDG_RUNTIME_DIR": str(runtime),
        "XDG_STATE_HOME": str(state_home),
        "HEFESTO_JOGO": JOGO,
        "HEFESTO_PLACA_ACORDADA": str(runtime / "sem-placa"),
        "HEFESTO_SYSFS": str(runtime / "sys-vazio"),
        **(extra or {}),
    }
    return subprocess.run(["sh", str(_WRAPPER), *comando], env=env, capture_output=True,
                          text=True, timeout=30, check=False)


def test_o_hefesto_launch_da_chave_nasce_com_o_ambiente_do_servico(
    sem_escrevente: None, runtime: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
    from hefesto_dualsense4unix.daemon.state_store import StateStore
    from hefesto_dualsense4unix.profiles.manager import ProfileManager
    from hefesto_dualsense4unix.testing import FakeController

    state_home = tmp_path / "state"
    arme._a_mesa_do_lancamento(
        arme._env_dir(state_home), monkeypatch, arme._perfil(None), lenta_s=0.0)
    fc = FakeController(transport="usb")
    fc.connect()
    store = StateStore()
    daemon = arme._Mesa(store, flavor="dualsense")
    server = IpcServer(
        controller=fc, store=store, profile_manager=ProfileManager(controller=fc, store=store),
        socket_path=arme._sock(runtime), daemon=daemon)
    no_ar = arme._ServidorNoFio(server)
    try:
        feito = _o_wrapper_da_chave(runtime, state_home, ["sh", "-c", _SONDA])
    finally:
        no_ar.parar()
    assert feito.returncode == 0, feito.stderr
    assert arme._fonte(state_home)["fonte"] == "daemon", arme._fonte(state_home)
    assert feito.stdout.strip() == "IGNORE=0x054c/0x0ce6,0x28de/0x11ff|HIDAPI=|JOGO=", feito.stdout


@pytest.fixture
def servico(runtime: Path) -> Iterator[_Servico]:
    servico = _Servico(arme._sock(runtime))
    yield servico
    servico.parar()


def test_o_servico_sem_ambiente_volta_a_fonte_ao_arquivo(
    servico: _Servico, runtime: Path, tmp_path: Path) -> None:
    state_home = tmp_path / "state"
    (arme._env_dir(state_home) / "default.env").write_text("SDL_JOYSTICK_HIDAPI=0\n",
                                                           encoding="utf-8")
    feito = _o_wrapper_da_chave(runtime, state_home, ["sh", "-c", _SONDA])
    assert servico.pedidos == [{"jogo": JOGO}]
    assert arme._fonte(state_home)["fonte"] == "arquivo"
    assert feito.stdout.strip() == "IGNORE=|HIDAPI=0|JOGO="


def test_a_chave_nao_chega_ao_comando_nem_ao_hefesto_launch_seguinte(
    servico: _Servico, runtime: Path, tmp_path: Path) -> None:
    segundo = f'sh {_WRAPPER} sh -c \'printf "SEGUNDO=%s\\n" "${{HEFESTO_JOGO:-}}"\''
    comando = ["sh", "-c", f'printf "PRIMEIRO=%s\\n" "${{HEFESTO_JOGO:-}}"; {segundo}']
    feito = _o_wrapper_da_chave(runtime, tmp_path / "state", comando)
    assert feito.returncode == 0, feito.stderr
    assert feito.stdout.split() == ["PRIMEIRO=", "SEGUNDO="], feito.stdout
    assert servico.pedidos == [{"jogo": JOGO}], (
        f"o hefesto-launch de dentro pediu com a chave herdada: {servico.pedidos}")


def test_so_o_leitor_do_estado_recebe_a_chave_e_sem_a_pasta_abre_direto(
    servico: _Servico, runtime: Path, tmp_path: Path) -> None:
    lar = runtime / "lar"
    bin_ = lar / ".local" / "share" / "hefesto-dualsense4unix" / "bin"
    bin_.mkdir(parents=True)
    shutil.copyfile(_LEITOR, bin_ / "hefesto-leitor-do-estado")
    config = lar / ".config" / "hefesto-dualsense4unix"
    config.mkdir(parents=True)
    (config / leitor.ARQUIVO_DAS_CHAVES).write_text(
        json.dumps({JOGO: {"ligada": True, "anticheat": ""}}), encoding="utf-8")
    feito = _o_wrapper_da_chave(runtime, tmp_path / "state", ["sh", "-c", _SONDA])
    assert feito.returncode == 0, feito.stderr
    assert f"leitor_sem_pasta_do_jogo: {JOGO}" in feito.stderr, (
        f"o leitor não recebeu a chave: {feito.stderr!r}")
    assert feito.stdout.strip().endswith("|JOGO="), feito.stdout


def test_o_leitor_conhece_a_chave_e_a_steam_vence() -> None:
    assert leitor.jogo_do_ambiente({"HEFESTO_JOGO": JOGO}) == JOGO
    assert leitor.jogo_do_ambiente({"HEFESTO_JOGO": JOGO, "SteamAppId": "42"}) == "steam_app_42"
    assert leitor.jogo_do_ambiente({"HEFESTO_JOGO": JOGO, "SteamAppId": "0"}) == JOGO
    assert leitor.jogo_do_ambiente({"HEFESTO_JOGO": "steam_app_7"}) == ""
    assert leitor.jogo_do_ambiente({}) == ""


class _ExecError(Exception):
    ...


class _ForkError(Exception):
    ...


@pytest.fixture
def pai(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    vistos: list[dict[str, str]] = []
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "rt"))
    for nome in ("SteamAppId", "STEAM_COMPAT_INSTALL_PATH", "HEFESTO_JOGO"):
        monkeypatch.delenv(nome, raising=False)

    def execvp(_arq: str, _argv: list[str]) -> None:
        vistos.append(dict(os.environ))
        raise _ExecError

    def fork() -> int:
        vistos.append(dict(os.environ))
        raise _ForkError

    monkeypatch.setattr(os, "execvp", execvp)
    monkeypatch.setattr(os, "fork", fork)

    def ligar(jogo: str) -> None:
        chaves = leitor.ChavesDaMemoria(leitor.arquivo_das_chaves())
        chaves.gravar(jogo, True)

    return SimpleNamespace(vistos=vistos, ligar=ligar)


def test_a_chave_ligada_sem_a_pasta_abre_direto_e_diz_por_que(
    pai: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    pai.ligar(JOGO)
    monkeypatch.setenv("HEFESTO_JOGO", JOGO)
    with caplog.at_level(logging.WARNING, logger=leitor.logger.name), pytest.raises(_ExecError):
        leitor._ser_pai(["jogo"])
    assert "leitor_sem_pasta_do_jogo" in caplog.text
    assert "HEFESTO_JOGO" not in pai.vistos[-1], "a variável chegou ao jogo"


@pytest.mark.parametrize("existe", [True, False], ids=["pasta-que-existe", "pasta-que-nao-existe"])
def test_a_pasta_da_steam_nao_e_a_do_jogo_de_fora(
    pai: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture, existe: bool,
) -> None:
    pasta = tmp_path / "jogo"
    if existe:
        pasta.mkdir()
    pai.ligar(JOGO)
    monkeypatch.setenv("HEFESTO_JOGO", JOGO)
    monkeypatch.setenv("STEAM_COMPAT_INSTALL_PATH", str(pasta))
    with caplog.at_level(logging.WARNING, logger=leitor.logger.name), pytest.raises(_ExecError):
        leitor._ser_pai(["jogo"])
    assert "leitor_sem_pasta_do_jogo" in caplog.text
    assert "HEFESTO_JOGO" not in pai.vistos[-1]


def test_a_steam_com_a_pasta_segue_de_pai_sem_a_variavel(
    pai: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pasta = tmp_path / "jogo"
    pasta.mkdir()
    pai.ligar("steam_app_42")
    monkeypatch.setenv("SteamAppId", "42")
    monkeypatch.setenv("HEFESTO_JOGO", JOGO)
    monkeypatch.setenv("STEAM_COMPAT_INSTALL_PATH", str(pasta))
    with pytest.raises(_ForkError):
        leitor._ser_pai(["jogo"])
    assert "HEFESTO_JOGO" not in pai.vistos[-1]


def test_o_jogo_da_steam_tambem_nasce_sem_a_variavel(
    pai: SimpleNamespace, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SteamAppId", "42")
    monkeypatch.setenv("HEFESTO_JOGO", JOGO)
    with pytest.raises(_ExecError):
        leitor._ser_pai(["jogo"])
    assert "HEFESTO_JOGO" not in pai.vistos[-1]
