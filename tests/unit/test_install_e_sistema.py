from __future__ import annotations

import importlib.metadata as metadata
import json
import shutil
import socket
import sys
import time
import urllib.error
from pathlib import Path
from typing import Any
import pytest
from hefesto_dualsense4unix.app.actions import atualizador as at
from hefesto_dualsense4unix.app.actions import pecas_do_atualizador as pa
from hefesto_dualsense4unix.interface import atualizacoes as tela
from hefesto_dualsense4unix.utils import repo_files
from collections.abc import Iterator
import structlog
from hefesto_dualsense4unix.profiles import schema
from hefesto_dualsense4unix.profiles.schema import Profile
from datetime import datetime
from datetime import timezone
from hefesto_dualsense4unix.integrations import proton_pin as pp
from hefesto_dualsense4unix.interface.pacotes import atualizacoes as gestos
import hashlib
import re
import subprocess
from packaging.version import Version
import importlib.util
import io
import lzma
import os
import pwd
import tarfile
import urllib.parse
from hefesto_dualsense4unix.integrations import kernel_cmdline as kc
from pydantic import ValidationError
from hefesto_dualsense4unix.utils import maquina as modulo
from hefesto_dualsense4unix.utils.maquina import MAQUINA_SCHEMA_VERSION
from hefesto_dualsense4unix.utils.maquina import MaquinaConfig
from hefesto_dualsense4unix.utils.maquina import caminho_da_maquina
from hefesto_dualsense4unix.utils.maquina import carregar_maquina
from hefesto_dualsense4unix.utils.maquina import gravar_maquina
from hefesto_dualsense4unix.profiles import loader
import fcntl
import termios
import stat
from types import SimpleNamespace
import evdev
from hefesto_dualsense4unix.broker import hidraw_broker as hb
from hefesto_dualsense4unix.cli import cmd_doctor
from hefesto_dualsense4unix.core import system_check
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.integrations.hidraw_broker_client import HidrawBrokerClient
from hefesto_dualsense4unix.utils import maquina
import signal
from collections.abc import Callable
import typer
from hefesto_dualsense4unix.app.actions import recarga_do_install as recarga
from hefesto_dualsense4unix.app.actions import troca_no_fim_do_jogo as troca
from hefesto_dualsense4unix.app.actions import versao_ao_abrir as va
from hefesto_dualsense4unix.integrations import fora_do_servico as fora
from hefesto_dualsense4unix.interface.pacotes import a09_sistema
from hefesto_dualsense4unix.utils.marca_do_parar import lembrar_o_parar
from hefesto_dualsense4unix.utils.xdg_paths import state_dir
from tests.unit.apoio_o_avanco_do_dev_so_com_commit_assinado import assinar_todo_commit
from tests.unit.apoio_o_avanco_do_dev_so_com_commit_assinado import gravar_a_lista
import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock
from hefesto_dualsense4unix.core import backend_pydualsense as backend_mod
from hefesto_dualsense4unix.core import o_dono_do_evento as ode
from hefesto_dualsense4unix.core import physical_report_reader as prr
from hefesto_dualsense4unix.core import relogio_da_conexao as rel
from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
from hefesto_dualsense4unix.core import evdev_reader
from hefesto_dualsense4unix.core.evdev_reader import InputDirWatch
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon import connection as conn
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import alto_falante as af
from hefesto_dualsense4unix.daemon.subsystems import bt_mic as mic
from hefesto_dualsense4unix.daemon.subsystems import ouvido_do_usb as ouvido
from hefesto_dualsense4unix.daemon.subsystems.chegada import Chegada
from hefesto_dualsense4unix.daemon.subsystems.chegada import PontasDaChegada
from hefesto_dualsense4unix.integrations import alto_falante_bt as afb
from hefesto_dualsense4unix.integrations import dicas_da_conexao as dicas
from hefesto_dualsense4unix.integrations import dualsense_bt_audio as bt_audio
from hefesto_dualsense4unix.integrations import o_cabo_em_espera as oce
from hefesto_dualsense4unix.interface import conexoes
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes as a08
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from tests.unit import apoio_o_avanco_do_dev_so_com_commit_assinado as assinado
from typer.testing import CliRunner
from hefesto_dualsense4unix.cli import ipc_client
from hefesto_dualsense4unix.cli.app import app
from hefesto_dualsense4unix.integrations import contratos_de_fora as cf
from hefesto_dualsense4unix.utils import o_que_se_baixa as tabela
from hefesto_dualsense4unix.integrations import reposicao_dos_lancadores as rl
from hefesto_dualsense4unix.app.actions import daemon_actions
from hefesto_dualsense4unix.utils import systemctl_do_usuario as porta
import types
import hefesto_dualsense4unix.utils.migrate_legacy_paths as mlp
from hefesto_dualsense4unix.utils import xdg_paths
from hefesto_dualsense4unix.daemon import service_install as si
from hefesto_dualsense4unix.daemon.service_install import SERVICE_NORMAL
from hefesto_dualsense4unix.daemon.service_install import ServiceInstaller
from hefesto_dualsense4unix.daemon.service_install import find_assets_dir


@pytest.fixture
def lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share"),
                     ("XDG_RUNTIME_DIR", "run")):
        (casa / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(casa / sub))
    monkeypatch.setenv("HOME", str(casa))
    for var in ("FLATPAK_ID", "APPIMAGE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(repo_files, "MARCA_DO_FLATPAK", tmp_path / "sem-flatpak-info")
    monkeypatch.setattr(repo_files, "PREFIXO_DO_DEB", tmp_path / "sem-opt")
    monkeypatch.setattr(pa, "MARCA_DO_OSTREE", tmp_path / "sem-ostree")
    return casa


@pytest.fixture
def trava_da_rede(monkeypatch: pytest.MonkeyPatch) -> None:
    def _recusar(*_a: object, **_k: object) -> None:
        raise OSError("o teste da instalação por pacote foi à rede")

    monkeypatch.setattr(socket.socket, "connect", _recusar)
    monkeypatch.setattr(socket, "getaddrinfo", _recusar)


@pytest.fixture
def raiz_sem_clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    raiz = tmp_path / "pacote"
    raiz.mkdir()
    (raiz / "pyproject.toml").write_text('version = "0.9.5.4"\n', encoding="utf-8")
    monkeypatch.setattr(pa, "RAIZ_DO_REPOSITORIO", raiz)
    monkeypatch.setattr(metadata, "version", lambda _n: "0.9.5.4")
    return raiz


def _rede_com_release(monkeypatch: pytest.MonkeyPatch, tag: str) -> list[str]:
    pedidos: list[str] = []

    def ler(url: str) -> bytes:
        pedidos.append(url)
        return json.dumps({"tag_name": tag, "published_at": "2026-11-18T09:00:00Z"}).encode()

    monkeypatch.setattr(pa, "_ler", ler)
    return pedidos


def _peca(ident: str) -> at.Peca:
    return next(p for p in pa.registro() if p.id == ident)


def _item(conferencia: dict[str, Any], ident: str) -> dict[str, Any]:
    return next(i for i in conferencia["pecas"] if i["id"] == ident)


@pytest.mark.usefixtures("lar")
@pytest.mark.usefixtures("trava_da_rede")
@pytest.mark.parametrize("marca, esperado", [
    ("appimage", "Baixe o AppImage novo na página da versão"),
    ("flatpak", "Baixe o .flatpak novo na página da versão"),
    ("deb", "Abra o .deb novo no instalador do sistema"),
    ("outra", repo_files.GESTO_DE_SUBIR["outra"]),
])
def test_sem_clone_a_release_maior_vira_nova_versao_com_o_gesto_da_forma(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, raiz_sem_clone: Path, marca: str,
        esperado: str) -> None:
    if marca == "appimage":
        monkeypatch.setenv("APPIMAGE", "/tmp/Hefesto.AppImage")
    elif marca == "flatpak":
        monkeypatch.setenv("FLATPAK_ID", "io.github.hefesto_team.hefesto_dualsense4unix")
    elif marca == "deb":
        monkeypatch.setattr(repo_files, "PREFIXO_DO_DEB", Path(sys.prefix))
    pedidos = _rede_com_release(monkeypatch, "v99.0.0")
    conferencia = at.conferir(rede=True, lista=[_peca("hefesto")])
    assert pedidos == [pa.API_DO_GITHUB.format(pa.REPO_DO_PRODUTO)]
    item = _item(conferencia, "hefesto")
    assert (item["estado"], item["de"], item["para"], item["gesto"]) == \
        (at.NOVA, "0.9.5.4", "99.0.0", esperado)
    assert at.novas(conferencia, so_marcadas=False) == []
    na_quarentena = {"idade_dias": 1, "sobe_em": time.time() + at.DIA_S}
    mapa = tela.html_do_mapa({"pecas": [{**item, "marcada": True, **na_quarentena}]})
    assert tela.NOVA_VERSAO in mapa and esperado in mapa
    assert "Publicada em" in mapa and "Sobe sozinha" not in mapa
    assert 'type="checkbox"' not in mapa and tela.SEM_REDE not in mapa
    assert tela.ids_para_atualizar({"pecas": [{**item, "marcada": True}]}) == []


@pytest.mark.usefixtures("lar")
@pytest.mark.usefixtures("trava_da_rede")
def test_sem_clone_a_release_igual_diz_atualizado_e_sem_rede_so_quando_a_consulta_falha(
        monkeypatch: pytest.MonkeyPatch, raiz_sem_clone: Path) -> None:
    _rede_com_release(monkeypatch, "v0.9.5.4")
    em_dia = _item(at.conferir(rede=True, lista=[_peca("hefesto")]), "hefesto")
    assert (em_dia["estado"], em_dia["gesto"]) == (at.EM_DIA, "")

    def sem_rede(_url: str) -> bytes:
        raise urllib.error.URLError("sem rota")

    monkeypatch.setattr(pa, "_ler", sem_rede)
    caiu = at.conferir(rede=True, lista=[_peca("hefesto")])
    assert _item(caiu, "hefesto")["estado"] == at.NAO_CONSULTADO
    assert tela.SEM_REDE in tela.html_do_mapa(caiu)


@pytest.mark.usefixtures("lar")
@pytest.mark.usefixtures("trava_da_rede")
def test_o_clone_segue_pelo_git_e_nao_pergunta_a_release(
        monkeypatch: pytest.MonkeyPatch, raiz_sem_clone: Path) -> None:
    (raiz_sem_clone / ".git").mkdir()
    monkeypatch.setattr(pa, "_ler", lambda _u: pytest.fail("o clone consultou a release"))
    vao = pa._vao()
    monkeypatch.setattr(vao, "_git", lambda _r, *_a, **_k: None)
    versoes = pa.versoes_do_hefesto(True)
    assert (versoes.publicada, versoes.gesto) == (None, "")
    assert repo_files.forma_da_instalacao(raiz_sem_clone) == repo_files.FORMA_CLONE
    assert repo_files.gesto_de_subir_a_versao_nova(repo_files.FORMA_CLONE) == ""


@pytest.mark.usefixtures("lar")
@pytest.mark.usefixtures("trava_da_rede")
def test_sem_apt_o_sistema_vira_a_linha_da_distribuicao_e_kernel_e_nvidia_somem(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda nome: None if nome.startswith("apt") else nome)
    monkeypatch.setattr(pa, "_saida", lambda _argv: None)
    monkeypatch.setattr(pa, "_ids_da_distro", lambda: ["nobara", "fedora"])
    monkeypatch.setattr(pa, "_nome_da_distro", lambda: "Fedora Linux 43")
    monkeypatch.setattr(pa, "_versao_da_distro", lambda: "43")
    monkeypatch.setattr(pa, "AJUDANTE", Path("/nao/existe"))
    assert pa.versoes_do_kernel(True).existe is False
    assert pa.versoes_da_nvidia(True).existe is False
    conferencia = at.conferir(rede=True, lista=[_peca("sistema")])
    item = _item(conferencia, "sistema")
    assert (item["estado"], item["rotulo"], item["reinstala"]) == (at.EM_DIA, "Pela distribuição",
                                                                   False)
    mapa = tela.html_do_mapa({"pecas": [{**item, "marcada": True}]})
    gesto = "Atualize pelo gerenciador da distribuição: sudo dnf upgrade"
    assert "Pela distribuição" in mapa and gesto in mapa and "Fedora Linux 43" in mapa
    assert 'type="checkbox"' not in mapa and 'class="mp-l"' in mapa
    assert 'class="mp-s"></span>' in mapa
    assert tela.ids_para_atualizar({"pecas": [{**item, "marcada": True}]}) == []


@pytest.mark.usefixtures("lar")
@pytest.mark.usefixtures("trava_da_rede")
def test_com_apt_mas_sem_o_ajudante_o_sistema_diz_apt_upgrade_e_o_kernel_some(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda nome: nome)
    monkeypatch.setattr(pa, "_saida", lambda _argv: None)
    monkeypatch.setattr(pa, "_ids_da_distro", lambda: ["ubuntu", "debian"])
    monkeypatch.setattr(pa, "AJUDANTE", Path("/nao/existe"))
    assert pa.versoes_do_kernel(True).existe is False
    assert pa.versoes_da_nvidia(True).existe is False
    assert pa.versoes_do_sistema(True).gesto.endswith("sudo apt upgrade")


@pytest.mark.usefixtures("lar")
@pytest.mark.usefixtures("trava_da_rede")
def test_distribuicao_sem_comando_conhecido_diz_so_o_gerenciador(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pa, "_ids_da_distro", lambda: ["voidlinux"])
    assert pa._gesto_do_sistema() == "Atualize pelo gerenciador da distribuição"


@pytest.mark.usefixtures("lar")
@pytest.mark.usefixtures("trava_da_rede")
def test_o_sistema_le_o_os_release_do_host_e_nao_manda_comando_ao_sistema_de_imagem(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    host, runtime = tmp_path / "host-os-release", tmp_path / "etc-os-release"
    host.write_text('ID=fedora\nPRETTY_NAME="Fedora Linux 43"\nVERSION_ID=43\n', encoding="utf-8")
    runtime.write_text('ID=org.freedesktop.platform\nPRETTY_NAME="Freedesktop SDK 24.08"\n'
                       "VERSION_ID=24.08\n", encoding="utf-8")
    monkeypatch.setattr(pa, "OS_RELEASE", (host, runtime))
    assert (pa._nome_da_distro(), pa._versao_da_distro()) == ("Fedora Linux 43", "43")
    assert pa._gesto_do_sistema().endswith("sudo dnf upgrade")
    monkeypatch.setattr(pa, "OS_RELEASE", (tmp_path / "fora-do-flatpak", runtime))
    assert pa._nome_da_distro() == "Freedesktop SDK 24.08"

    monkeypatch.setattr(pa, "OS_RELEASE", (host,))
    (tmp_path / "ostree-booted").touch()
    monkeypatch.setattr(pa, "MARCA_DO_OSTREE", tmp_path / "ostree-booted")
    assert pa._gesto_do_sistema() == "Atualize pelo gerenciador da distribuição"
    monkeypatch.setattr(pa, "MARCA_DO_OSTREE", tmp_path / "sem-ostree")
    host.write_text("ID=steamos\nID_LIKE=arch\n", encoding="utf-8")
    assert pa._gesto_do_sistema() == "Atualize pelo gerenciador da distribuição"


P1 = "aabbcc000001"


P2 = "aabbcc000002"


@pytest.fixture
def _memoria_limpa() -> Iterator[None]:
    guardada = dict(schema._MIGRACOES_JA_CONTADAS)
    sons = set(schema._SONS_JA_DESCARTADOS)
    schema._MIGRACOES_JA_CONTADAS.clear()
    schema._SONS_JA_DESCARTADOS.clear()
    yield
    schema._MIGRACOES_JA_CONTADAS.clear()
    schema._MIGRACOES_JA_CONTADAS.update(guardada)
    schema._SONS_JA_DESCARTADOS.clear()
    schema._SONS_JA_DESCARTADOS.update(sons)


def _carregar(nome: str, controles: dict[str, Any]) -> Profile:
    return Profile.model_validate(
        {"name": nome, "match": {"type": "any"}, "controllers": controles}
    )


def _linhas(captured: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e for e in captured if e.get("event") == "mascara_por_controle_virou_o_modo"]


@pytest.mark.usefixtures("_memoria_limpa")
def test_cem_cargas_do_mesmo_perfil_contam_uma_vez() -> None:
    controles = {P1: {"mascara": "xbox"}, P2: {"mascara": "xbox"}}
    with structlog.testing.capture_logs() as captured:
        for _ in range(100):
            perfil = _carregar("Jogo Fictício A", controles)
    assert len(_linhas(captured)) == 1
    assert perfil.mode.gamepad_flavor == "xbox"


@pytest.mark.usefixtures("_memoria_limpa")
def test_o_resultado_que_muda_conta_de_novo() -> None:
    with structlog.testing.capture_logs() as captured:
        _carregar("Jogo Fictício A", {P1: {"mascara": "xbox"}})
        _carregar("Jogo Fictício A", {P1: {"mascara": "xbox"}})
        _carregar("Jogo Fictício A", {P1: {"mascara": "nintendo"}})
    assert [e["modo"] for e in _linhas(captured)] == ["xbox", "nintendo"]


@pytest.mark.usefixtures("_memoria_limpa")
def test_cada_perfil_conta_a_sua() -> None:
    with structlog.testing.capture_logs() as captured:
        for nome in ("Um", "Dois", "Um", "Dois"):
            _carregar(nome, {P1: {"mascara": "dualsense"}})
    assert sorted(e["perfil"] for e in _linhas(captured)) == ["Dois", "Um"]


@pytest.mark.usefixtures("_memoria_limpa")
def test_o_som_sem_volume_descartado_conta_uma_vez_por_alvo() -> None:
    with structlog.testing.capture_logs() as captured:
        for _ in range(100):
            Profile.model_validate({
                "name": "Jogo Fictício A", "match": {"type": "any"}, "speaker": {"rota": 2},
                "controllers": {P2: {"speaker": {"rota": 3}}},
            })
    linhas = [e for e in captured if e.get("event") == "speaker_sem_volume_descartado"]
    assert [e.get("controles") for e in linhas] == [None, [P2]]


AGORA = datetime(2026, 11, 19, 12, 0, tzinfo=timezone.utc).timestamp()


@pytest.fixture
def lar_i3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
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


def _iso(segundos: float) -> str:
    return datetime.fromtimestamp(segundos, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _conferir_o_mangohud(monkeypatch: pytest.MonkeyPatch, dias: float) -> dict[str, Any]:
    release = {"tag_name": "v0.8.5", "published_at": _iso(AGORA - dias * at.DIA_S)}
    monkeypatch.setattr(pa, "_release", lambda _repo: release)
    monkeypatch.setattr(pa.shutil, "which", lambda _nome: None)
    peca = at.Peca("mangohud", "MangoHud", "dica", "todos", pa.versoes_do_mangohud)
    return at.conferir(rede=True, lista=[peca], agora=lambda: AGORA)


@pytest.mark.usefixtures("lar_i3")
@pytest.mark.parametrize(("dias", "quarentena", "sozinha"), [
    (1, 3, False), (4, 3, True), (1, 0, True), (0.01, 3, False)])
def test_a_subida_automatica_espera_a_quarentena_e_a_janela_nao(
        monkeypatch: pytest.MonkeyPatch, dias: float, quarentena: int, sozinha: bool) -> None:
    at.gravar_a_escolha(at.Escolha(sozinho=True, quarentena=quarentena))
    conferencia = _conferir_o_mangohud(monkeypatch, dias)
    item = conferencia["pecas"][0]
    assert item["estado"] == at.NOVA
    assert item["publicada_em"] == pytest.approx(AGORA - dias * at.DIA_S, abs=1)
    escolha = at.ler_a_escolha()
    assert at.novas(conferencia, escolha, sozinha_em=AGORA) == (["mangohud"] if sozinha else [])
    assert at.novas(conferencia, escolha) == ["mangohud"]
    assert at.novas(conferencia, escolha, so_marcadas=False) == ["mangohud"]


@pytest.mark.usefixtures("lar_i3")
def test_a_quarentena_de_fabrica_e_de_tres_dias_e_mora_no_atualizador_json() -> None:
    assert at.ler_a_escolha().quarentena == 3
    at.gravar_a_escolha(at.Escolha(quarentena=0))
    assert at.ler_a_escolha().quarentena == 0
    assert json.loads((at._config() / at.ARQUIVO_DA_ESCOLHA).read_text())["quarentena"] == 0


@pytest.mark.usefixtures("lar_i3")
def test_o_vigia_solta_a_fila_sozinha_e_o_rodar_leva_o_corte(
        monkeypatch: pytest.MonkeyPatch) -> None:
    abertos: list[list[str]] = []
    assert at.soltar(["proton"], abrir=lambda argv, **_k: abertos.append(list(argv)),
                     sozinha=True)
    assert abertos[-1][-2:] == ["--sozinha", "proton"]
    assert at.soltar(["proton"], abrir=lambda argv, **_k: abertos.append(list(argv)))
    assert "--sozinha" not in abertos[-1]
    assert at.conferir_ao_abrir.__kwdefaults__["soltar_"] is at.soltar_sozinha
    recebido: dict[str, Any] = {}
    monkeypatch.setattr(at, "rodar", lambda ids, **kw: recebido.update(kw, ids=ids) or 0)
    at.main(["--rodar", "--sozinha", "python"])
    assert recebido["ids"] == ["python"]
    assert recebido["corte"] == pytest.approx(time.time() - 3 * at.DIA_S, abs=60)
    at.main(["--rodar", "python"])
    assert recebido["corte"] is None


@pytest.mark.usefixtures("lar_i3")
def test_o_pip_da_subida_automatica_recebe_o_corte(monkeypatch: pytest.MonkeyPatch) -> None:
    chamados: list[list[str]] = []

    def saida(argv: list[str]) -> str:
        chamados.append(list(argv))
        return json.dumps([{"name": "evdev", "version": "1.9.3", "latest_version": "2.0.0"}])

    def pip(*args: str, **_k: Any) -> tuple[int, str]:
        chamados.append(list(args))
        return 0, ""

    monkeypatch.setattr(pa, "_saida", saida)
    monkeypatch.setattr(pa, "_pip", pip)
    monkeypatch.setattr(pa, "_dependencias_do_produto", lambda: ["evdev"])
    corte = AGORA - 3 * at.DIA_S
    pa._baixar_o_python(at.Passo(), {"corte": corte})
    lista, roda = chamados[0], chamados[1]
    assert lista[lista.index("--uploaded-prior-to") + 1] == "2026-11-16T12:00:00Z"
    assert roda[roda.index("--uploaded-prior-to") + 1] == "2026-11-16T12:00:00Z"
    chamados.clear()
    pa._baixar_o_python(at.Passo(), {})
    assert not any("--uploaded-prior-to" in c for c in chamados)


@pytest.mark.usefixtures("lar_i3")
def test_a_linha_mostra_a_idade_e_a_dica_a_data_de_subir_sozinha() -> None:
    agora = time.mktime((2026, 11, 19, 12, 0, 0, 0, 0, -1))
    publicada = time.mktime((2026, 11, 18, 9, 0, 0, 0, 0, -1))
    conferencia = {"pecas": [{"id": "proton", "nome": "GE-Proton", "estado": at.NOVA,
                              "dica": "Os jogos da Steam e do Heroic", "de": "11-7",
                              "para": "11-12", "publicada_em": publicada}]}
    vista = gestos._com_a_escolha(conferencia, at.Escolha(sozinho=True, quarentena=3),
                                  agora=agora)
    html = tela.html_do_mapa(vista)
    dica = "Publicada em 18/11 · Sobe sozinha em 21/11"
    assert (f'<span style="color:var(--texto-mudo);margin-right:12px" data-dica="{dica}">'
            f'1 dia</span>11-7') in html
    assert f'data-dica="Os jogos da Steam e do Heroic · 11-7 → 11-12 · {dica}"' in html
    desligada = tela.html_do_mapa(gestos._com_a_escolha(conferencia, at.Escolha(), agora=agora))
    assert 'data-dica="Publicada em 18/11">1 dia</span>' in desligada
    assert "Sobe sozinha" not in desligada
    em_dia = {"pecas": [{**vista["pecas"][0], "estado": at.EM_DIA}]}
    assert "1 dia" not in tela.html_do_mapa(em_dia)
    passou = gestos._com_a_escolha(conferencia, at.Escolha(sozinho=True, quarentena=3),
                                   agora=agora + 3 * at.DIA_S)
    assert "Sobe sozinha" not in tela.html_do_mapa(passou)
    assert ">4 dias</span>" in tela.html_do_mapa(passou)


@pytest.mark.usefixtures("lar_i3")
def test_o_vigia_do_proton_espera_a_quarentena_e_a_janela_baixa(tmp_path: Path) -> None:
    release = {"published_at": _iso(time.time() - at.DIA_S), "assets": [
        {"name": "GE-Proton11-12-x86_64.tar.gz", "browser_download_url": "https://x/t.tar.gz"},
        {"name": "GE-Proton11-12-x86_64.sha512sum", "browser_download_url": "https://x/s"}]}
    baixados: list[str] = []

    def ler(url: str) -> bytes:
        if url == pp.GE_ULTIMA_API:
            return json.dumps(release).encode()
        raise OSError("a soma não vem no teste")

    feito = pp.baixar_a_ultima_do_ge(tmp_path / "cache", ler=ler,
                                     baixar=lambda url, _d: baixados.append(url))
    assert feito.estado == "em_quarentena"
    assert "GE-Proton11-12-x86_64 sobe sozinha em" in feito.detalhe
    pedida = pp.baixar_a_ultima_do_ge(tmp_path / "cache", ler=ler, forcar=True,
                                      baixar=lambda url, _d: baixados.append(url))
    assert pedida.estado == "nao_consultado" and "sha512" in pedida.detalhe


def _release_de_fora(dias: float | None, tag: str) -> dict[str, Any]:
    publicada = {} if dias is None else {"published_at": _iso(time.time() - dias * at.DIA_S)}
    return {"tag_name": tag, **publicada, "assets": [
        {"name": f"MangoHud-{tag}.tar.gz", "browser_download_url": "https://x/m",
         "digest": "sha256:" + "0" * 64},
        {"name": f"umu-launcher-{tag}-zipapp.tar", "browser_download_url": "https://x/u",
         "digest": "sha256:" + "0" * 64},
        {"name": f"GE-Proton{tag}-x86_64.tar.gz", "browser_download_url": "https://x/t.tar.gz"},
        {"name": f"GE-Proton{tag}-x86_64.sha512sum", "browser_download_url": "https://x/s"}]}


@pytest.mark.usefixtures("lar_i3")
@pytest.mark.parametrize("dias", [1, None])
def test_o_download_da_subida_automatica_so_leva_o_que_passou_a_quarentena(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, dias: float | None) -> None:
    corte = time.time() - 3 * at.DIA_S
    baixados: list[str] = []
    monkeypatch.setattr(pa, "_baixar", lambda url, *_a, **_k: baixados.append(url))
    release = _release_de_fora(dias, "11-13")
    monkeypatch.setattr(pa, "_release", lambda _repo: release)

    def ler(url: str) -> bytes:
        if url == pp.GE_ULTIMA_API:
            return json.dumps(release).encode()
        raise OSError("a soma não vem no teste")

    real = pp.baixar_a_ultima_do_ge
    monkeypatch.setattr(pp, "baixar_a_ultima_do_ge",
                        lambda _cache, **kw: real(tmp_path / "cache", ler=ler, **kw))
    for baixar in (pa._baixar_o_mangohud, pa._baixar_o_umu, pa._baixar_o_proton):
        with pytest.raises(at.NadaAFazerError):
            baixar(at.Passo(), {"corte": corte})
    assert baixados == []
    pa._baixar_o_mangohud(at.Passo(), {})
    pa._baixar_o_umu(at.Passo(), {})
    assert baixados == ["https://x/m", "https://x/u"]
    with pytest.raises(at.EtapaFalhouError, match="sha512"):
        pa._baixar_o_proton(at.Passo(), {})
    release.update(_release_de_fora(4, "11-13"))
    pa._baixar_o_mangohud(at.Passo(), {"corte": corte})
    with pytest.raises(at.EtapaFalhouError, match="sha512"):
        pa._baixar_o_proton(at.Passo(), {"corte": corte})


@pytest.mark.usefixtures("lar_i3")
def test_o_recuo_do_pip_leva_o_corte_da_quarentena(monkeypatch: pytest.MonkeyPatch) -> None:
    chamados: list[list[str]] = []
    monkeypatch.setattr(pa, "_saida", lambda _argv: json.dumps(
        [{"name": "evdev", "version": "1.9.3", "latest_version": "2.0.0"},
         {"name": "pydantic", "version": "2.13.5", "latest_version": "2.14.3"}]))
    monkeypatch.setattr(pa, "_dependencias_do_produto", lambda: ["evdev", "pydantic"])

    def pip(*args: str, **_k: Any) -> tuple[int, str]:
        chamados.append(list(args))
        return (1, "o conjunto não monta") if len([a for a in args if "==" in a]) > 1 else (0, "")

    monkeypatch.setattr(pa, "_pip", pip)
    corte = AGORA - 3 * at.DIA_S
    pa._baixar_o_python(at.Passo(), {"corte": corte})
    rodas = [c for c in chamados if c[0] == "wheel"]
    assert len([c for c in rodas if "--no-deps" in c]) == 4
    assert all(c[c.index("--uploaded-prior-to") + 1] == "2026-11-16T12:00:00Z" for c in rodas)
    chamados.clear()
    shutil.rmtree(pa._pasta_do_python())
    pa._voltar_as_de_antes({"evdev": ["1.9.3", "2.0.0"]}, corte)
    pa._baixar_o_python(at.Passo(), {})
    assert chamados[0][-3:-1] == ["--uploaded-prior-to", "2026-11-16T12:00:00Z"]
    assert not any("--uploaded-prior-to" in c for c in chamados[1:])


RAIZ = Path(__file__).resolve().parents[2]


MODULOS = RAIZ / "assets" / "dkms"


NOME = "preparar-o-fonte.py"


def _somas() -> dict[str, str]:
    return {copia.parent.name: hashlib.sha256(copia.read_bytes()).hexdigest()
            for copia in sorted(MODULOS.glob(f"*/{NOME}"))}


def test_as_copias_sao_identicas() -> None:
    somas = _somas()
    assert len(somas) >= 2
    diferentes = {modulo: soma for modulo, soma in somas.items()
                  if soma != next(iter(somas.values()))}
    assert diferentes == {}, f"cópias que divergiram da de {next(iter(somas))}: {sorted(diferentes)}"


def test_todo_modulo_que_chama_tem_a_copia() -> None:
    chamam = sorted(conf.parent.name for conf in MODULOS.glob("*/dkms.conf")
                    if NOME in conf.read_text(encoding="utf-8", errors="replace"))
    assert chamam and chamam == sorted(set(chamam) & set(_somas()))


BOOTSTRAP = RAIZ / "scripts" / "dev_bootstrap.sh"


TEXTO_ENTRE_ASPAS = re.compile(r"""'[^']*'|"(?:[^"\\]|\\.)*\"""")


def _codigo_sem_texto(caminho: Path) -> list[tuple[int, str]]:
    return [(numero, re.sub(r"(^|\s)#.*", "", TEXTO_ENTRE_ASPAS.sub("", linha)))
            for numero, linha in enumerate(caminho.read_text(encoding="utf-8").splitlines(), 1)]


def test_o_caminho_de_quem_chega_nao_chama_sudo() -> None:
    chamadas = [f"{caminho.name}:{numero}: {codigo.strip()}"
                for caminho in (BOOTSTRAP, RAIZ / "run.sh")
                for numero, codigo in _codigo_sem_texto(caminho) if re.search(r"\bsudo\b", codigo)]
    assert chamadas == []


def _binario(pasta: Path, nome: str, corpo: str) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / nome).write_text(f"#!/bin/sh\n{corpo}\n", encoding="utf-8")
    (pasta / nome).chmod(0o755)


def _bootstrap(tmp_path: Path, *argumentos: str) -> subprocess.CompletedProcess[str]:
    binarios = tmp_path / "bin"
    livro = tmp_path / "livro-do-sudo"
    _binario(binarios, "pkg-config", "exit 1")
    _binario(binarios, "python3", f'printf "%s\\n" "$*" >> {tmp_path / "livro-do-python"}; exit 7')
    _binario(binarios, "sudo", f'printf "%s\\n" "$*" >> {livro}; exit 1')
    release = tmp_path / "os-release"
    release.write_text("ID=ubuntu\nID_LIKE=debian\n", encoding="utf-8")
    ambiente = {"PATH": f"{binarios}:/usr/bin:/bin", "HOME": str(tmp_path),
                "HEFESTO_DUALSENSE4UNIX_OS_RELEASE": str(release)}
    return subprocess.run(["bash", str(BOOTSTRAP), *argumentos], cwd=tmp_path, env=ambiente,
                          capture_output=True, text=True, timeout=60)


def test_sem_perguntar_o_que_falta_no_sistema_para_com_o_comando(tmp_path: Path) -> None:
    parado = _bootstrap(tmp_path, "--sem-perguntar")
    assert parado.returncode == 1
    assert "sudo apt install libhidapi-dev libhidapi-hidraw0 libudev-dev libxi-dev" in parado.stderr
    assert "[2/4]" not in parado.stdout and not (tmp_path / "livro-do-sudo").exists()
    segue = _bootstrap(tmp_path)
    assert "[2/4]" in segue.stdout and segue.returncode == 1, segue.stderr
    assert f"-m venv {RAIZ.resolve()}/.venv" in (tmp_path / "livro-do-python").read_text(encoding="utf-8")


def _o_passo_de_quem_chega() -> tuple[dict[str, Any], str]:
    import yaml

    trabalho = yaml.safe_load((RAIZ / ".github/workflows/ci.yml").read_text(encoding="utf-8"))["jobs"]["quem-chega"]
    return trabalho, next(passo["run"] for passo in trabalho["steps"] if "dev_bootstrap.sh" in passo.get("run", ""))


def test_o_ci_mede_do_clone_ao_teste_da_area_em_trinta_minutos() -> None:
    trabalho, roteiro = _o_passo_de_quem_chega()
    assert trabalho["timeout-minutes"] <= 30
    for pedaco in ("git clone", "dev_bootstrap.sh --with-tray --sem-perguntar",
                   "HEFESTO_DUALSENSE4UNIX_DEV_DURATION=20 xvfb-run -a ./run.sh --dev",
                   "rodar-a-suite.sh tests/unit/test_perfis.py", "-le 1800", "GITHUB_STEP_SUMMARY"):
        assert pedaco in roteiro
    assert "HEFESTO_NA_TELA" not in roteiro


def test_o_passo_que_pede_senha_reprova_o_ci_de_quem_chega(tmp_path: Path) -> None:
    _, roteiro = _o_passo_de_quem_chega()
    ferramentas = tmp_path / "ferramentas"
    ferramentas.mkdir()
    for nome in ("bash", "sh", "git", "awk", "find", "grep", "tee", "wc", "cat", "tail", "chmod", "mkdir",
                 "printf", "sleep", "touch", "env", "dirname", "basename", "sed", "cp", "rm", "ls", "kill"):
        if achado := shutil.which(nome, path="/usr/bin:/bin"):
            (ferramentas / nome).symlink_to(achado)
    assert not (ferramentas / "sudo").exists()
    origem = tmp_path / "origem"
    _binario(origem / "scripts", "dev_bootstrap.sh", "sudo apt install nada || true")
    _binario(origem / "scripts", "rodar-a-suite.sh", "exit 0")
    _binario(origem, "run.sh", "exit 0")
    _binario(tmp_path / "pc", "xvfb-run", 'shift; exec "$@"')
    ambiente = {"PATH": f"{tmp_path / 'pc'}:{ferramentas}", "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"}
    for comando in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "-c",
                    "commit.gpgsign=false", "commit", "-q", "-m", "origem"]):
        subprocess.run(["git", *comando], cwd=origem, env=ambiente, check=True, capture_output=True)
    temporario = tmp_path / "runner"
    temporario.mkdir()
    feito = subprocess.run(["bash", "-e", "-c", roteiro], cwd=origem, capture_output=True, text=True, timeout=120,
                           env={**ambiente, "RUNNER_TEMP": str(temporario), "GITHUB_WORKSPACE": str(origem)})
    assert feito.returncode != 0
    assert "um passo pediu senha" in feito.stdout and "apt install nada" in feito.stdout
    assert (temporario / "sem-senha" / "chamadas").read_text(encoding="utf-8").splitlines() == ["apt install nada"]


tomllib = pytest.importorskip("tomllib")


LIB = RAIZ / "scripts" / "lib" / "saude_da_venv.sh"


INSTALL = RAIZ / "install.sh"


LINHA = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;]+)")


PEDIDO = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:>=\s*([^\s;,]+))?")


def _canonico(nome: str) -> str:
    return re.sub(r"[-_.]+", "-", nome).lower()


def _trava() -> dict[str, list[str]]:
    achadas: dict[str, list[str]] = {}
    for linha in (RAIZ / "travas-python.txt").read_text(encoding="utf-8").splitlines():
        casou = LINHA.match(linha.strip())
        if casou:
            achadas.setdefault(_canonico(casou.group(1)), []).append(casou.group(2))
    return achadas


def _pedidos() -> list[str]:
    projeto = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extras = projeto["optional-dependencies"]
    return [*projeto["dependencies"], *extras["emulation"], *extras["cosmic"]]


def _nome(pedido: str) -> str:
    casou = PEDIDO.match(pedido)
    assert casou, pedido
    return _canonico(casou.group(1))


def test_toda_dependencia_de_execucao_esta_travada() -> None:
    trava = _trava()
    faltam = [p for p in _pedidos() if _nome(p) not in trava]
    assert faltam == []


def _imports_sem_guarda(arquivo: Path) -> Iterator[tuple[str, int]]:
    import ast

    arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
    guardados: set[int] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Try) and no.handlers:
            guardados.update(id(filho) for parte in no.body for filho in ast.walk(parte))
        if isinstance(no, ast.If):
            guardados.update(id(filho) for parte in no.body for filho in ast.walk(parte))
    for no in ast.walk(arvore):
        if id(no) in guardados:
            continue
        if isinstance(no, ast.Import):
            yield from ((a.name.split(".")[0], no.lineno) for a in no.names)
        elif isinstance(no, ast.ImportFrom) and no.level == 0 and no.module:
            yield no.module.split(".")[0], no.lineno


def test_todo_modulo_de_terceiro_dos_testes_e_scripts_esta_pedido_no_ci() -> None:
    projeto = tomllib.loads((RAIZ / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    fila = [_nome(p) for p in [*projeto["dependencies"], *projeto["optional-dependencies"]["dev"]]]
    pedidos = {_canonico(projeto["name"])}
    while fila:
        nome = fila.pop()
        if nome in pedidos:
            continue
        pedidos.add(nome)
        try:
            fila.extend(_nome(r) for r in metadata.requires(nome) or [] if "extra ==" not in r)
        except metadata.PackageNotFoundError:
            continue
    distribuicoes = metadata.packages_distributions()
    achados = []
    for pasta in ("tests", "scripts"):
        for arquivo in sorted((RAIZ / pasta).rglob("*.py")):
            for importado, linha in _imports_sem_guarda(arquivo):
                dono = {_canonico(d) for d in distribuicoes.get(importado, [])}
                if dono and importado not in sys.stdlib_module_names and not dono & pedidos:
                    achados.append(f"{arquivo.relative_to(RAIZ)}:{linha} {importado} ({', '.join(sorted(dono))})")
    assert achados == [], "o CI instala só as dependências e o dev; peça no dev ou guarde o import: " + str(achados)


def test_toda_linha_da_trava_e_nome_igual_a_versao() -> None:
    linhas = [
        linha.strip()
        for linha in (RAIZ / "travas-python.txt").read_text(encoding="utf-8").splitlines()
        if linha.strip() and not linha.lstrip().startswith("#")
    ]
    assert linhas
    assert [linha for linha in linhas if not LINHA.match(linha)] == []


def test_a_trava_nao_fica_abaixo_de_nenhum_piso() -> None:
    trava = _trava()
    pisos = [
        linha.strip()
        for linha in (RAIZ / "constraints.txt").read_text(encoding="utf-8").splitlines()
        if linha.strip() and not linha.startswith("#")
    ]
    for pedido in [*pisos, *_pedidos()]:
        casou = PEDIDO.match(pedido)
        assert casou, pedido
        if not casou.group(2):
            continue
        for versao in trava.get(_canonico(casou.group(1)), []):
            assert Version(versao) >= Version(casou.group(2)), pedido


def _rodar(tmp_path: Path, nasceu: str) -> str:
    chamadas = tmp_path / "chamadas.txt"
    pip = tmp_path / "pip"
    pip.write_text(f'#!/usr/bin/env bash\nprintf "%s\\n" "$*" >> "{chamadas}"\n', encoding="utf-8")
    pip.chmod(0o755)
    travas = tmp_path / "travas.txt"
    travas.write_text("rich==15.0.0\n", encoding="utf-8")
    subprocess.run(
        ["bash", "-c", f'source "{LIB}"; instalar_as_travas "{pip}" "{travas}" {nasceu} '
                       f'"{tmp_path / "registro.log"}"'],
        check=True, timeout=30)
    return chamadas.read_text(encoding="utf-8") if chamadas.exists() else ""


def test_a_venv_que_nasceu_recebe_a_trava_sem_resolver_de_novo(tmp_path: Path) -> None:
    chamada = _rodar(tmp_path, "1")
    assert "--no-deps -r" in chamada and "travas.txt" in chamada


def test_a_venv_que_ja_existia_nao_e_rebaixada(tmp_path: Path) -> None:
    assert _rodar(tmp_path, "0") == ""


def _trecho(comeca: str, acaba: str, inclui_o_fim: bool) -> str:
    linhas = INSTALL.read_text(encoding="utf-8").splitlines()
    inicio = next(i for i, linha in enumerate(linhas) if linha.startswith(comeca))
    fim = next(i for i in range(inicio + 1, len(linhas)) if linhas[i].startswith(acaba))
    return "\n".join(linhas[inicio:fim + (1 if inclui_o_fim else 0)])


BUILD_DEB = RAIZ / "scripts" / "build_deb.sh"
LANCA = RAIZ / "assets" / "hefesto-launch.sh"
_POR = re.compile(r'por_o_executavel "([^"]+)"(?: "([^"]+)")?(?: <<(\w+))?')
_SOLTO = re.compile(r"^(?!\s*_faria)(?!.*\bsudo\b).*(chmod (\+x|0?755)|install -D?m ?0?755)")


def _origem_do_install(texto: str, origem: str) -> Path:
    nome = re.fullmatch(r"\$\{(\w+)\}", origem)
    if nome and nome[1] != "LAUNCHER":
        origem = re.search(rf'readonly {nome[1]}="([^"]+)"', texto)[1]
    return Path(origem.replace("${ROOT_DIR}", str(RAIZ)))


def _rodado_pelo_python(alvo: str) -> bool:
    lanca = LANCA.read_text(encoding="utf-8")
    variaveis = re.findall(rf'(\w+)="[^"]*/{re.escape(Path(alvo).name)}"', lanca)
    return any(re.search(rf'python3 (-I )?"\${v}"', lanca) for v in variaveis)


def _executaveis_do_install(texto: str) -> list[tuple[str, str]]:
    linhas = texto.splitlines()
    achados: list[tuple[str, str]] = []
    for i, linha in enumerate(linhas):
        if "por_o_executavel()" in linha or linha.lstrip().startswith("_faria"):
            continue
        casou = _POR.search(linha)
        if not casou:
            continue
        destino, origem, marca = casou.groups()
        if marca:
            achados.append((destino, linhas[i + 1]))
        elif origem:
            fonte = _origem_do_install(texto, origem)
            primeira = fonte.read_text(encoding="utf-8").splitlines()[0]
            alvo = _origem_do_install(texto, destino).name
            if not primeira.startswith("#!") and fonte.suffix == ".py" and _rodado_pelo_python(alvo):
                primeira = "#!python3"
            achados.append((destino, primeira))
        else:
            abre = next(j for j in range(i, -1, -1) if linhas[j].strip() == "{")
            achados.append((destino, re.search(r"printf '([^']*)'", linhas[abre + 1])[1]))
    return achados


def test_todo_executavel_do_install_comeca_com_o_interpretador_e_troca_de_uma_vez() -> None:
    texto = INSTALL.read_text(encoding="utf-8")
    achados = _executaveis_do_install(texto)
    nomes = {Path(d).name for d, _ in achados}
    assert {"${LAUNCHER}", "${DESINSTALADOR_TARGET}", "${LAUNCH_WRAPPER_TARGET}", "hefesto-chave"} <= nomes
    assert [d for d, primeira in achados if not primeira.startswith("#!")] == []
    funcao = _trecho("por_o_executavel() {", "}", True)
    assert '.novo.$$' in funcao and 'mv -f "${novo}" "${destino}"' in funcao
    soltos = [linha.strip() for linha in texto.splitlines() if _SOLTO.search(linha)
              and "${novo}" not in linha]
    assert soltos == [], "executável escrito direto no caminho final, sem o .novo e o mv"


def test_os_lancadores_do_pacote_comecam_com_o_interpretador() -> None:
    texto = BUILD_DEB.read_text(encoding="utf-8")
    linhas = texto.splitlines()
    heredocs = []
    for i, linha in enumerate(linhas):
        casou = re.match(r'cat > "([^"]+)" <<(\w+)$', linha)
        if casou and re.search(rf'chmod 0?755 "{re.escape(casou[1])}"', texto):
            heredocs.append((casou[1], linhas[i + 1]))
    assert len(heredocs) >= 2
    assert [d for d, primeira in heredocs if not primeira.startswith("#!")] == []
    copiados = [RAIZ / f for f in re.findall(r'install -Dm755 "?([^\s"$]+)(?=["\s])', texto)]
    assert len(copiados) >= 4
    assert [f.name for f in copiados if not f.read_text(encoding="utf-8").startswith("#!")] == []


def test_o_lancador_gravado_executa_e_abre_a_janela(tmp_path: Path) -> None:
    raiz = tmp_path / "raiz"
    raiz.mkdir()
    chamadas = tmp_path / "chamadas.txt"
    run = raiz / "run.sh"
    run.write_text(f'#!/usr/bin/env bash\nprintf "%s\\n" "$*" > "{chamadas}"\n', encoding="utf-8")
    run.chmod(0o755)
    lancador = tmp_path / "lar" / ".local" / "bin" / "hefesto-dualsense4unix-gui"
    roteiro = "\n".join([
        "set -euo pipefail",
        f'ROOT_DIR="{raiz}" LAUNCHER="{lancador}"',
        _trecho("por_o_executavel() {", "}", True),
        _trecho("gravar_o_lancador() {", "}", True),
        "gravar_o_lancador",
    ])
    subprocess.run(["bash", "-c", roteiro], check=True, timeout=30, capture_output=True, text=True)
    assert [f.name for f in lancador.parent.iterdir()] == [lancador.name]
    subprocess.run([str(lancador), "--abre", "x"], check=True, timeout=30,
                   env={**os.environ, "HOME": str(tmp_path / "lar")})
    prazo = time.monotonic() + 10
    while not chamadas.exists() and time.monotonic() < prazo:
        time.sleep(0.05)
    assert chamadas.read_text(encoding="utf-8").split() == ["--gui", "--abre", "x"]


def _instalar(pasta: Path, ensaio: str, venv: str) -> tuple[str, str]:
    raiz = pasta / "raiz"
    raiz.mkdir(parents=True)
    (raiz / "travas-python.txt").write_text("rich==15.0.0\n", encoding="utf-8")
    da_venv = pasta / "venv"
    chamadas = pasta / "chamadas.txt"
    molde = f'#!/usr/bin/env bash\nprintf "%s\\n" "$*" >> "{chamadas}"\n'
    python = pasta / "python"
    python.write_text(
        f'#!/usr/bin/env bash\n[[ "$2" == venv ]] || exit 0\nd="${{@: -1}}"\nmkdir -p "$d/bin"\n'
        f"cat > \"$d/bin/pip\" <<'FIM'\n{molde}FIM\nchmod +x \"$d/bin/pip\"\n", encoding="utf-8")
    python.chmod(0o755)
    if venv != "ausente":
        (da_venv / "bin").mkdir(parents=True)
        (da_venv / "bin" / "pip").write_text(molde, encoding="utf-8")
        (da_venv / "bin" / "pip").chmod(0o755)
    if venv == "aberta":
        (da_venv / "pyvenv.cfg").write_text("home = /usr/bin\ninclude-system-site-packages = true\n", encoding="utf-8")
    doente = "printf 'doente\\n'; return 0" if venv == "doente" else "return 1"
    roteiro = "\n".join([
        "set -euo pipefail",
        f'source "{LIB}"',
        f"venv_doente() {{ {doente}; }}",
        "venv_fora_do_sistema() { return 1; }",
        '_faria() { printf "FARIA %s\\n" "$*"; }',
        'warn() { printf "AVISO %s\\n" "$*"; }',
        "die() { exit 9; }",
        "run_pkg() { return 0; }",
        f'DRY_RUN={ensaio} ROOT_DIR="{raiz}" VENV_DIR="{da_venv}" _VENV_PYTHON="{python}"',
        f'_ESTADO_DO_INSTALL="{pasta}"',
        _trecho("_VENV_NASCEU=0", 'if [[ "${DRY_RUN:-0}" -ne 1 && -f', False),
        _trecho('if [[ "${_VENV_NASCEU}" -eq 1', "fi", True),
    ])
    feito = subprocess.run(["bash", "-c", roteiro], check=True, timeout=30, capture_output=True, text=True)
    return feito.stdout, chamadas.read_text(encoding="utf-8") if chamadas.exists() else ""


@pytest.mark.parametrize(("venv", "trava"), [
    ("ausente", True), ("doente", True), ("aberta", True), ("sadia", False)])
def test_o_install_so_trava_a_venv_que_nasce(tmp_path: Path, venv: str, trava: bool) -> None:
    dito, chamada = _instalar(tmp_path / "ensaio", "1", venv)
    assert ("as versões travadas" in dito) is trava
    assert chamada == ""
    _, chamada = _instalar(tmp_path / "de-verdade", "0", venv)
    assert ("--no-deps -r" in chamada) is trava


CRIAM_A_VENV = [INSTALL, RAIZ / "scripts" / "dev_bootstrap.sh", BUILD_DEB, RAIZ / ".github" / "workflows" / "ci.yml"]


SONDA = """
import importlib.metadata, importlib.util, json, sys
def onde(nome):
    achado = importlib.util.find_spec(nome)
    return list(achado.submodule_search_locations or [achado.origin]) if achado else []
print(json.dumps({
    "gi": onde("gi"), "cairo": onde("cairo"), "Xlib": onde("Xlib"),
    "distribuicoes": [str(d.locate_file("")) for d in importlib.metadata.distributions()],
    "pacotes": [p for p in sys.path if p.rstrip("/").endswith("-packages")],
}))
"""


def _criar_a_venv(*argumentos: str) -> None:
    subprocess.run(["bash", "-c", f'source "{LIB}"; criar_a_venv "$@"', "_", *argumentos],
                   check=True, timeout=180, capture_output=True)


def _python_do_sistema() -> str:
    return subprocess.run(["bash", "-c", f'source "{LIB}"; python_do_sistema'],
                          check=True, capture_output=True, text=True).stdout.strip()


def _sondar(venv: Path) -> dict[str, list[str]]:
    ambiente = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    feito = subprocess.run([str(venv / "bin" / "python"), "-c", SONDA], check=True, timeout=60,
                           capture_output=True, text=True, env=ambiente)
    return json.loads(feito.stdout)


def _dentro(caminho: str, pasta: Path) -> bool:
    return Path(os.path.realpath(caminho)).is_relative_to(os.path.realpath(pasta))


def test_a_venv_nasce_isolada_e_do_sistema_ve_so_o_gi_e_o_cairo(tmp_path: Path) -> None:
    python = _python_do_sistema()
    tem_o_gi = subprocess.run([python, "-I", "-c", "import importlib.util as u; exit(u.find_spec('gi') is None)"],
                              timeout=30).returncode == 0
    venv = tmp_path / "venv"
    _criar_a_venv(str(venv), python)
    vista = _sondar(venv)
    assert vista["Xlib"] == []
    assert [d for d in vista["distribuicoes"] if not _dentro(d, venv)] == []
    assert [p for p in vista["pacotes"] if not _dentro(p, venv)] == []
    for nome in ("gi", "cairo"):
        assert all(_dentro(str(Path(p).parent), venv / "sistema") for p in vista[nome]), vista[nome]
    assert bool(vista["gi"]) is tem_o_gi


def test_a_venv_do_pacote_liga_o_gi_ao_caminho_dado_e_segue_ao_mudar_de_pasta(tmp_path: Path) -> None:
    origem = tmp_path / "dist-packages"
    for nome in ("gi", "cairo", "Xlib"):
        (origem / nome).mkdir(parents=True)
        (origem / nome / "__init__.py").write_text(f"QUEM = {nome!r}\n", encoding="utf-8")
    montada = tmp_path / "montagem" / "venv"
    _criar_a_venv("--copies", str(montada), _python_do_sistema(), str(origem))
    instalada = tmp_path / "opt" / "venv"
    instalada.parent.mkdir()
    montada.rename(instalada)
    vista = _sondar(instalada)
    ligados = vista["gi"] + vista["cairo"]
    assert len(ligados) == 2 and all(_dentro(str(Path(p).parent), instalada / "sistema") for p in ligados)
    assert all(_dentro(p, origem) for p in ligados)
    assert vista["Xlib"] == []


def test_toda_venv_nasce_pela_criar_a_venv_e_nada_abre_o_sistema_inteiro() -> None:
    for chamador in CRIAM_A_VENV:
        texto = chamador.read_text(encoding="utf-8")
        assert "criar_a_venv" in texto and not re.search(r"-m venv\b", texto), chamador.name
    nomes = subprocess.run(["git", "ls-files", "-z"], cwd=RAIZ, capture_output=True, check=True).stdout
    abrem = []
    for nome in filter(None, nomes.decode().split("\0")):
        caminho = RAIZ / nome
        if caminho == Path(__file__).resolve() or not caminho.is_file():
            continue
        texto = caminho.read_text(encoding="utf-8", errors="replace")
        if "--system-site-packages" in texto or re.search(r"sys\.path\.(append|insert)\([^)]*-packages", texto):
            abrem.append(nome)
    assert abrem == []


REGISTROS = RAIZ / "tests" / "fixtures" / "registro_do_pip"


@pytest.mark.parametrize(("registro", "causa"), [
    ("rede_nas_dependencias_de_construcao.txt", "rede"),
    ("rede_com_o_endereco_do_objeto.txt", "rede"),
    ("falta_o_compilador.txt", "compilacao"),
    ("rede_que_volta_e_falta_o_compilador.txt", "compilacao"),
    ("conflito.txt", "conflito"),
])
def test_a_causa_do_pip_e_a_do_registro(registro: str, causa: str) -> None:
    roteiro = f'{_trecho("_pip_a_causa() {", "}", True)}\n_pip_a_causa "{REGISTROS / registro}"'
    feito = subprocess.run(["bash", "-c", roteiro], check=True, timeout=30, capture_output=True, text=True)
    assert feito.stdout.strip() == causa


RECEITA = RAIZ / "scripts" / "hefesto_receita_nova.py"


AJUDANTE = RAIZ / "scripts" / "hefesto_atualizador_raiz.sh"


ASSETS_BZ = RAIZ / "assets" / "bluez-backport"


DEVICE_C = RAIZ / "tests" / "fixtures" / "bluez-5.87" / "device.c"


RECORTE_R7 = RAIZ / "tests" / "fixtures" / "bluez-5.88" / "recorte-r7"


INDICE = "https://www.kernel.org/pub/linux/bluetooth/"


ASSINADA = RAIZ / "tests" / "fixtures" / "receita-assinada"


DIGITAL_DE_TESTE = "3F76C5C83C4E42B67F80D68F5F2075CD29306BA5"


DIGITAL_DO_BLUEZ = "E932D120BC2AEC444E558F0106CA9F5D1DCF2659"


COM_GPGV = pytest.mark.skipif(shutil.which("gpgv") is None, reason="sem o gpgv")


@pytest.fixture
def casa_de_mentira(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "casa-xdg"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share"),
                     ("XDG_RUNTIME_DIR", "run")):
        (casa / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(casa / sub))
    monkeypatch.setenv("HOME", str(casa))
    return casa


def _receita() -> Any:
    spec = importlib.util.spec_from_file_location("hefesto_receita_nova", RECEITA)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["hefesto_receita_nova"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def _sha(dado: bytes) -> str:
    return hashlib.sha256(dado).hexdigest()


class Rede:
    def __init__(self, pasta: Path) -> None:
        self.pasta = pasta
        pasta.mkdir(parents=True, exist_ok=True)

    def por(self, url: str, dado: bytes | str) -> None:
        (self.pasta / urllib.parse.quote(url, safe="")).write_bytes(
            dado.encode() if isinstance(dado, str) else dado)


def _bluez_publicado(rede: Rede, publicada: str = "5.89", *, tar: str = "bluez-5.89.tar",
                     assinatura: str = "bluez-5.89.tar.sign", adulterar: bool = False) -> bytes:
    nome = f"bluez-{publicada}.tar.xz"
    cru = bytearray((ASSINADA / tar).read_bytes())
    if adulterar:
        cru[1024] ^= 0x20
    xz = lzma.compress(bytes(cru), format=lzma.FORMAT_XZ)
    rede.por(INDICE, f'<a href="bluez-5.88.tar.xz">x</a> <a href="{nome}">y</a>')
    rede.por(INDICE + nome, xz)
    rede.por(INDICE + f"bluez-{publicada}.tar.sign", (ASSINADA / assinatura).read_bytes())
    return xz


def _fixar_digitais(assets: Path, digitais: str) -> None:
    baseline = assets / "BASELINE"
    texto, trocas = re.subn(r"^CHAVES_DE_RELEASE=.*$", f"CHAVES_DE_RELEASE={digitais}",
                            baseline.read_text(), flags=re.MULTILINE)
    assert trocas == 1
    baseline.write_text(texto)


@pytest.fixture
def receita_bz(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Any, Path, Rede]:
    rn = _receita()
    receita = tmp_path / "receita"
    assets = receita / "assets" / "bluez-backport"
    shutil.copytree(ASSETS_BZ, assets)
    shutil.copy2(ASSINADA / "chaves-de-teste.asc", assets / "chaves-de-release.asc")
    _fixar_digitais(assets, DIGITAL_DE_TESTE)
    rede = Rede(tmp_path / "rede")
    monkeypatch.setenv("HEFESTO_RECEITA_REDE", str(rede.pasta))
    return rn, receita, rede


@pytest.mark.usefixtures("casa_de_mentira")
@COM_GPGV
def test_o_bluez_novo_se_reconstroi_com_a_serie_da_casa(receita_bz) -> None:
    rn, receita, rede = receita_bz
    velho = rn.ler_baseline((ASSETS_BZ / "BASELINE").read_text())
    ultima = int(velho["REVISAO_ULTIMA"])
    casa = [p for p in velho[f"PATCHES_R{ultima}"].split()
            if f"MARCA_{'-'.join(p.split('-')[:2])}" in velho]
    baseline = receita / "assets" / "bluez-backport" / "BASELINE"
    texto, trocas = re.subn(rf"^PATCHES_R{ultima}=.*$", f"PATCHES_R{ultima}={' '.join(casa)}",
                            baseline.read_text(), flags=re.MULTILINE)
    assert trocas == 1 and casa
    baseline.write_text(texto)
    xz = _bluez_publicado(rede)
    assert rn.receita_do_bluez(receita, receita / "fontes") == "5.89"
    base = rn.ler_baseline(baseline.read_text())
    nova = ultima + 1
    assert base["VERSAO_UPSTREAM"] == "5.89" and base["REVISAO_ULTIMA"] == str(nova)
    assert base["FONTE_UPSTREAM_SHA256"] == _sha(xz)
    assert base["VERSAO_BASE"] == "5.89-0ubuntu0.1"
    assert base[f"PATCHES_R{nova}"].split() == casa
    assert base[f"SHA256_DEVICE_C_R{nova}"] == velho[f"SHA256_DEVICE_C_R{ultima}"]
    entrada = (receita / "assets" / "bluez-backport" / "debian" / "changelog.hefesto").read_text()
    topo = entrada.split("\n -- ", 1)[0]
    assert entrada.startswith(f"bluez (5.89-0ubuntu0.1~hefesto24.04.{nova}) noble;")
    assert "Cobre a segurança da distro até: 5.72-0ubuntu5.8" in topo


@pytest.mark.usefixtures("casa_de_mentira")
@COM_GPGV
@pytest.mark.parametrize(("como", "diz"), [
    ({"adulterar": True}, "a assinatura não confere"),
    ({"assinatura": "bluez-5.89.tar.sign-da-estranha"}, "não está no chaveiro da casa"),
    ({"publicada": "5.90"}, "abre bluez-5.89, não bluez-5.90"),
])
def test_o_bluez_sem_a_assinatura_da_casa_nao_se_constroi(receita_bz, como: dict[str, Any],
                                                          diz: str) -> None:
    rn, receita, rede = receita_bz
    _bluez_publicado(rede, **como)
    with pytest.raises(rn.FonteNaoConfere, match=diz):
        rn.receita_do_bluez(receita, receita / "fontes")
    base = rn.ler_baseline((receita / "assets" / "bluez-backport" / "BASELINE").read_text())
    assert base["VERSAO_UPSTREAM"] == "5.88"


@pytest.mark.usefixtures("casa_de_mentira")
@COM_GPGV
def test_a_chave_do_chaveiro_sem_a_digital_fixada_nao_assina(receita_bz) -> None:
    rn, receita, rede = receita_bz
    _fixar_digitais(receita / "assets" / "bluez-backport", DIGITAL_DO_BLUEZ)
    _bluez_publicado(rede)
    with pytest.raises(rn.FonteNaoConfere, match="fora das digitais fixadas"):
        rn.receita_do_bluez(receita, receita / "fontes")


def _o_lar_inteiro(lar: Path) -> dict[str, tuple[int, int]]:
    return {str(c): (c.lstat().st_mtime_ns, c.lstat().st_size) for c in lar.rglob("*")}


@COM_GPGV
def test_o_gpgv_da_receita_roda_com_o_lar_proprio_e_nao_escreve_no_home(
        casa_de_mentira: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rn = _receita()
    antes = _o_lar_inteiro(casa_de_mentira)
    ambientes: list[dict[str, str]] = []
    rodar = subprocess.run

    def _espia(args: Any, **kw: Any) -> Any:
        ambientes.append(dict(kw.get("env") or {}))
        return rodar(args, **kw)

    monkeypatch.setattr(rn.subprocess, "run", _espia)
    pasta = tmp_path / "conferencia"
    digital = rn.conferir_assinatura(ASSINADA / "bluez-5.89.tar.sign", ASSINADA / "bluez-5.89.tar",
                                     ASSINADA / "chaves-de-teste.asc", {DIGITAL_DE_TESTE}, pasta)
    assert digital == DIGITAL_DE_TESTE
    assert [a.get("HOME") for a in ambientes] == [str(pasta / "gpgv")]
    assert _o_lar_inteiro(casa_de_mentira) == antes


@pytest.mark.usefixtures("casa_de_mentira")
@COM_GPGV
def test_a_assinatura_que_nao_confere_para_antes_da_receita(
        receita_bz, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rn, receita, rede = receita_bz
    _bluez_publicado(rede, adulterar=True)
    (receita / "scripts").mkdir()
    marca = tmp_path / "construiu"
    (receita / "scripts" / "construir_bluez_backport.sh").write_text(f'touch "{marca}"\n')
    assert rn.construir("bluez", receita, tmp_path / "obra") == rn.RC_FONTE
    assert "a fonte não confere" in capsys.readouterr().out and not marca.exists()


@pytest.mark.usefixtures("casa_de_mentira")
@COM_GPGV
def test_a_receita_do_bluez_nao_constroi_a_serie_nova_que_a_conferencia_nao_viu(
        receita_bz) -> None:
    rn, receita, rede = receita_bz
    _bluez_publicado(rede, publicada="6.0")
    with pytest.raises(rn.Revisar, match="série nova"):
        rn.receita_do_bluez(receita, receita / "fontes")
    assert not (receita / "fontes").exists(), "nada se baixa da série nova"
    base = rn.ler_baseline((receita / "assets" / "bluez-backport" / "BASELINE").read_text())
    assert base["VERSAO_UPSTREAM"] == "5.88"


@pytest.mark.usefixtures("casa_de_mentira")
@COM_GPGV
def test_o_patch_da_casa_que_nao_aplica_pede_revisao(receita_bz) -> None:
    rn, receita, rede = receita_bz
    _bluez_publicado(rede, tar="bluez-5.89-sem-a-serie.tar",
                     assinatura="bluez-5.89-sem-a-serie.tar.sign")
    with pytest.raises(rn.Revisar, match="hefesto-0001"):
        rn.receita_do_bluez(receita, receita / "fontes")


ASSETS_PW = RAIZ / "assets" / "pipewire-backport"


API_PW = "https://gitlab.freedesktop.org/api/v4/projects/pipewire%2F{}/releases?per_page=40"


@pytest.fixture
def receita_pw(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Any, Path, Rede]:
    rn = _receita()
    receita = tmp_path / "receita"
    shutil.copytree(ASSETS_PW, receita / "assets" / "pipewire-backport")
    rede = Rede(tmp_path / "rede")
    rede.por(API_PW.format("pipewire"), '[{"tag_name": "1.6.12"}, {"tag_name": "1.6.11"}]')
    rede.por(API_PW.format("wireplumber"), '[{"tag_name": "0.5.19"}]')
    monkeypatch.setenv("HEFESTO_RECEITA_REDE", str(rede.pasta))
    return rn, receita, rede


def _pipewire_publicado(rede: Rede) -> bytes:
    saida = io.BytesIO()
    with tarfile.open(fileobj=saida, mode="w:bz2") as tar:
        dado = b"metadata\n"
        info = tarfile.TarInfo("pipewire-1.6.12/src/modules/module-metadata/metadata.c")
        info.size = len(dado)
        tar.addfile(info, io.BytesIO(dado))
    rede.por("https://gitlab.freedesktop.org/pipewire/pipewire/-/archive/1.6.12/"
             "pipewire-1.6.12.tar.bz2", saida.getvalue())
    return saida.getvalue()


@pytest.mark.usefixtures("casa_de_mentira")
def test_o_som_novo_sem_a_soma_revisada_pede_revisao_e_nao_baixa(receita_pw) -> None:
    rn, receita, rede = receita_pw
    _pipewire_publicado(rede)
    with pytest.raises(rn.Revisar, match=r"pipewire 1\.6\.12") as erro:
        rn.receita_do_pipewire(receita, receita / "fontes")
    assert erro.value.o_que == "a versão nova"
    assert not (receita / "fontes").exists(), "sem a soma revisada, nada se baixa"


@pytest.mark.usefixtures("casa_de_mentira")
def test_o_som_novo_com_a_soma_revisada_que_nao_bate_nao_se_constroi(receita_pw) -> None:
    rn, receita, rede = receita_pw
    dado = _pipewire_publicado(rede)
    somas = receita / "assets" / "pipewire-backport" / "SOMAS-REVISADAS"
    somas.write_text(somas.read_text() + f"pipewire 1.6.12 {'0' * 64}\n")
    with pytest.raises(rn.FonteNaoConfere, match="a soma que a casa revisou"):
        rn.receita_do_pipewire(receita, receita / "fontes")
    somas.write_text(somas.read_text().replace("0" * 64, _sha(dado)))
    with pytest.raises(rn.Revisar) as erro:
        rn.receita_do_pipewire(receita, receita / "fontes")
    assert erro.value.o_que == "os patches", "com a soma que bate, a fonte passa e a série se tria"


@pytest.mark.usefixtures("casa_de_mentira")
@pytest.mark.skipif(shutil.which("patch") is None, reason="sem o patch")
def test_a_triagem_mantem_tira_e_para(tmp_path: Path) -> None:
    rn = _receita()
    arvore = tmp_path / "a"
    arvore.mkdir()
    (arvore / "x.c").write_text("um\ndois\ncinco\n")
    (arvore / "y.c").write_text("alfa\nBETA\ngama\n")
    fica = tmp_path / "fica.patch"
    fica.write_text("--- a/x.c\n+++ b/x.c\n@@ -1,3 +1,3 @@\n um\n-dois\n+DOIS\n cinco\n")
    sai = tmp_path / "sai.patch"
    sai.write_text("--- a/y.c\n+++ b/y.c\n@@ -1,3 +1,3 @@\n alfa\n-beta\n+BETA\n gama\n")
    quebra = tmp_path / "quebra.patch"
    quebra.write_text("--- a/y.c\n+++ b/y.c\n@@ -1,3 +1,3 @@\n zeta\n-eta\n+ETA\n teta\n")
    serie = [("fica", fica, True), ("sai", sai, False), ("quebra", quebra, False)]
    triagem = rn.triar(arvore, serie)
    assert (triagem.manter, triagem.sairam, triagem.revisar) == (["fica"], ["sai"], ["quebra"])
    assert (arvore / "x.c").read_text() == "um\nDOIS\ncinco\n"
    (arvore / "y.c").write_text("alfa\nBETA\ngama\n")
    da_casa = rn.triar(arvore, [("sai", sai, True)])
    assert da_casa.revisar == ["sai"], "o upstream levou um patch da casa: alguém olha"


def _serie_do_bluez(rn: Any) -> list[tuple[str, Path, bool]]:
    base = rn.ler_baseline((ASSETS_BZ / "BASELINE").read_text())
    return [(p, ASSETS_BZ / "patches" / p, f"MARCA_{'-'.join(p.split('-')[:2])}" in base)
            for p in base[f"PATCHES_R{base['REVISAO_ULTIMA']}"].split()]


def _fonte_do_recorte(destino: Path) -> Path:
    shutil.copytree(RECORTE_R7, destino)
    (destino / "profiles" / "input").mkdir(parents=True)
    shutil.copy2(DEVICE_C, destino / "profiles" / "input" / "device.c")
    return destino


@pytest.mark.usefixtures("casa_de_mentira")
@pytest.mark.skipif(shutil.which("patch") is None, reason="sem o patch")
def test_a_serie_da_revisao_7_se_tria_inteira_sobre_o_5_88(tmp_path: Path) -> None:
    rn = _receita()
    serie = _serie_do_bluez(rn)
    assert len([nome for nome, _, da_casa in serie if not da_casa]) == 27
    triagem = rn.triar(_fonte_do_recorte(tmp_path / "bluez-5.88"), serie)
    assert (triagem.manter, triagem.sairam, triagem.revisar) == ([n for n, _, _ in serie], [], [])


@pytest.mark.usefixtures("casa_de_mentira")
@COM_GPGV
def test_o_5_89_que_nao_deixa_conferir_os_do_upstream_para_na_casa(
        receita_bz: tuple[Any, Path, Rede]) -> None:
    """O-BLUEZ-DA-CASA-LEVA-AS-CURAS-DE-SEGURANCA-DEPOIS-DO-5-88-01: com a série inteira da
    revisão 7, o 5.89 em que os do upstream não aplicam nem saem ao contrário para no «revisar»:
    o atualizador não constrói uma revisão nova que perde as curas de segurança sem alguém olhar.
    Medido em 08/12 sobre o master 96e805a6b, o 5.89 mais provável: os commits depois do 5.88
    reescrevem as linhas de 12 dos 27, e a receita para do mesmo jeito."""
    rn, receita, rede = receita_bz
    _bluez_publicado(rede)
    with pytest.raises(rn.Revisar, match="hefesto-0015") as erro:
        rn.receita_do_bluez(receita, receita / "fontes")
    assert "hefesto-0001" not in str(erro.value)
    base = rn.ler_baseline((receita / "assets" / "bluez-backport" / "BASELINE").read_text())
    assert (base["VERSAO_UPSTREAM"], base["REVISAO_ULTIMA"]) == ("5.88", "7")


@pytest.mark.usefixtures("casa_de_mentira")
def test_as_versoes_publicadas_se_comparam_por_partes() -> None:
    rn = _receita()
    assert rn.ultima_do_bluez('bluez-5.9.tar.xz bluez-5.10.tar.xz bluez-5.10.tar.xz.sign') == "5.10"
    tags = [{"tag_name": t} for t in ("1.6.9", "1.6.12", "1.7.0", "1.6.10", "lixo")]
    assert rn.ultima_da_serie(tags, (1, 6)) == "1.6.12"
    assert pa.mesma_serie(["1.6.9", "1.6.12", "1.8.0"], "1.6.11") == ("1.6.12", "1.8.0")
    assert pa.mesma_serie(["1.6.9"], "1.6.11") == ("1.6.11", None)


def _receitas_falsas(base: Path, corpo_do_build: str) -> Path:
    receitas = base / "receitas"
    shutil.copytree(ASSETS_BZ, receitas / "assets" / "bluez-backport")
    (receitas / "scripts").mkdir(parents=True)
    script = receitas / "scripts" / "construir_bluez_backport.sh"
    script.write_text("#!/usr/bin/env bash\n" + corpo_do_build + "\n")
    return receitas


@pytest.mark.usefixtures("casa_de_mentira")
@pytest.mark.parametrize(("corpo", "rc", "diz"), [
    ('s="${HEFESTO_BLUEZ_CACHE}/bluez-backport"; mkdir -p "$s"; echo x > "$s/bluez_1_amd64.deb";'
     ' (cd "$s" && sha256sum bluez_1_amd64.deb > SHA256SUMS)', 0, "entregue: bluez"),
    ("exit 3", 3, "faltam dependências"),
    ("exit 5", 10, "a casa precisa revisar os patches"),
])
def test_a_receita_diz_o_que_a_construcao_deu(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                              capsys: pytest.CaptureFixture[str], corpo: str,
                                              rc: int, diz: str) -> None:
    rn = _receita()
    rede = Rede(tmp_path / "rede")
    rede.por(INDICE, '<a href="bluez-5.88.tar.xz">x</a>')
    monkeypatch.setenv("HEFESTO_RECEITA_REDE", str(rede.pasta))
    receitas = _receitas_falsas(tmp_path, corpo)
    assert rn.construir("bluez", receitas, tmp_path / "obra") == rc
    assert diz in capsys.readouterr().out
    if rc == 0:
        assert (tmp_path / "obra" / "entrega" / "SHA256SUMS").is_file()


class Lar:
    def __init__(self, base: Path) -> None:
        self.base = base
        self.bin = base / "bin"
        self.bin.mkdir()
        self.cache = base / "cache"
        self.cache.mkdir(mode=0o700)
        self.chamadas = base / "chamadas"
        self.receitas = base / "receitas"
        (self.receitas / "scripts").mkdir(parents=True)
        self.sufixos = base / "sufixos"
        self.sufixos.write_text("~hefesto24.04.\n+0~hefesto1\n")
        self.sufixos.chmod(0o644)
        self.instalados = base / "instalados"
        self.instalados.write_text("bluez\tii \t5.88-0ubuntu0.1~hefesto24.04.6\n"
                                   "libbluetooth3\tii \t5.88-0ubuntu0.1~hefesto24.04.6\n")
        self.duble("apt-get")
        self.duble("dpkg-query", f'cat "{self.instalados}"')
        self.duble("dpkg-deb", 'n="${2##*/}"; [ "$3" = Package ] && echo "${n%%_*}";'
                               ' v="${n#*_}"; [ "$3" = Version ] && echo "${v%_*}";'
                               ' [ "$3" = Source ] && sed -n "s/^Source: //p" "$2"; exit 0')
        self.receita("")

    def duble(self, nome: str, corpo: str = "") -> None:
        arq = self.bin / nome
        arq.write_text(f'#!/bin/sh\necho "{nome} $*" >> "{self.chamadas}"\n{corpo}\n')
        arq.chmod(0o755)

    def receita(self, entrega: str, rc: int = 0, ultima: str = "") -> None:
        script = self.receitas / "scripts" / "hefesto_receita_nova.py"
        script.write_text(
            "import os, sys, subprocess\n"
            "obra = sys.argv[sys.argv.index('--obra') + 1]\n"
            "e = os.path.join(obra, 'entrega')\n"
            "os.makedirs(e, exist_ok=True)\n"
            f"subprocess.run(['bash', '-c', {entrega!r}, '_', e], check=True)\n"
            f"print({ultima!r})\n"
            f"sys.exit({rc})\n")
        for caminho in (self.receitas, self.receitas / "scripts", script):
            caminho.chmod(0o755 if caminho.is_dir() else 0o644)

    def rodar(self, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        ambiente = {"PATH": f"{self.bin}:{os.environ['PATH']}", "HOME": str(self.base),
                    "HEFESTO_ATUALIZADOR_CACHE": str(self.cache),
                    "HEFESTO_ATUALIZADOR_RECEITAS": str(self.receitas),
                    "HEFESTO_ATUALIZADOR_SUFIXOS": str(self.sufixos),
                    "HEFESTO_ATUALIZADOR_DONO": pwd.getpwuid(os.getuid()).pw_name, **env}
        return subprocess.run(["bash", str(AJUDANTE), *args], env=ambiente, capture_output=True,
                              text=True, timeout=60, check=False)

    def lidas(self) -> list[str]:
        return self.chamadas.read_text().splitlines() if self.chamadas.exists() else []


ENTREGA_BOA = ('cd "$1" && for p in bluez_5.89-0ubuntu0.1~hefesto24.04.7_amd64.deb '
               'libbluetooth3_5.89-0ubuntu0.1~hefesto24.04.7_amd64.deb '
               'bluez-hcidump_5.89-0ubuntu0.1~hefesto24.04.7_amd64.deb; do'
               ' printf "Source: bluez (5.89)\\n%s\\n" "$p" > "$p"; done;'
               ' sha256sum *.deb > SHA256SUMS')


@pytest.fixture
def lar_i6(tmp_path: Path) -> Lar:
    if os.geteuid() == 0:
        pytest.skip("o ajudante como root usa os caminhos de verdade")
    return Lar(tmp_path)


@pytest.mark.usefixtures("casa_de_mentira")
def test_o_ajudante_constroi_e_instala_so_os_pacotes_da_maquina(lar_i6: Lar) -> None:
    lar_i6.receita(ENTREGA_BOA)
    feito = lar_i6.rodar("backport-construir", "bluez")
    assert feito.returncode == 0, feito.stderr
    novo = lar_i6.cache / "backports" / "bluez" / "novo"
    nomes = {p.name for p in novo.iterdir()}
    assert "SHA256SUMS" in nomes and len(nomes) == 4
    assert all(oct(p.stat().st_mode)[-3:] == "600" for p in novo.iterdir())
    feito = lar_i6.rodar("backport-instalar", "bluez")
    assert feito.returncode == 0, feito.stderr
    apt = [linha for linha in lar_i6.lidas() if linha.startswith("apt-get")]
    assert len(apt) == 1 and " install --no-install-recommends " in apt[0]
    assert "bluez_5.89" in apt[0] and "libbluetooth3_5.89" in apt[0]
    assert "hcidump" not in apt[0], "pacote que a máquina não tem não entra"
    assert (lar_i6.cache / "backports" / "bluez" / "atual").is_dir() and not novo.exists()


@pytest.mark.usefixtures("casa_de_mentira")
def test_a_subida_do_bluez_leva_o_dev_instalado_e_nao_remove_nada(lar_i6: Lar) -> None:
    with lar_i6.instalados.open("a") as instalados:
        instalados.write("libbluetooth-dev\tii \t5.88-0ubuntu0.1~hefesto24.04.6\n")
    lar_i6.receita(ENTREGA_BOA.replace("bluez-hcidump_", "libbluetooth-dev_"))
    assert lar_i6.rodar("backport-construir", "bluez").returncode == 0
    feito = lar_i6.rodar("backport-instalar", "bluez")
    assert feito.returncode == 0, feito.stderr
    apt = [linha for linha in lar_i6.lidas() if linha.startswith("apt-get")]
    assert len(apt) == 1 and "libbluetooth-dev_5.89" in apt[0], apt
    assert all(o in apt[0] for o in (
        " --no-remove ", "-o APT::Get::allow-downgrades=false",
        "-o APT::Get::allow-remove-essential=false",
        "-o APT::Get::allow-change-held-packages=false",
        "-o APT::Get::AllowUnauthenticated=false")), apt[0]


@pytest.mark.usefixtures("casa_de_mentira")
def test_o_portal_que_a_origem_ja_cura_sobe_na_versao_julgada_e_o_bluez_segue_segurado(
        lar_i6: Lar) -> None:
    de_cima = "1.12.0~1794000000~24.04~aaaaaaa"
    with lar_i6.instalados.open("a") as instalados:
        instalados.write("xdg-desktop-portal-cosmic\tii \t1.10.0~1780000000+0~hefesto1\n")
    lar_i6.duble("apt-cache", f'echo " xdg-desktop-portal-cosmic | {de_cima} | http://x noble/main"')
    lar_i6.duble("apt-mark", "exit 0")
    lar_i6.receita("", rc=9)
    feito = lar_i6.rodar("backport-construir", "portal")
    assert feito.returncode == 0, feito.stderr
    legivel = lar_i6.base / "legivel"
    feito = lar_i6.rodar("backport-instalar", "portal", HEFESTO_ATUALIZADOR_LEGIVEL=str(legivel))
    assert feito.returncode == 0, feito.stderr
    apt = [x for x in lar_i6.lidas() if x.startswith("apt-get")]
    assert len(apt) == 1 and apt[0].endswith(f" xdg-desktop-portal-cosmic={de_cima}"), apt
    assert " --no-remove " in apt[0] and "allow-change-held-packages=false" in apt[0]
    hold = [x for x in lar_i6.lidas() if x.startswith("apt-mark hold")]
    assert hold and "bluez" in hold[0] and "xdg-desktop-portal-cosmic" not in hold[0], hold
    lista = legivel / "portal-a-origem-ja-cura.txt"
    assert lista.read_text().splitlines() == [de_cima]
    assert oct(lista.stat().st_mode)[-3:] == "644"
    assert lar_i6.rodar("backport-instalar", "portal").returncode == 2, "o registro se consome"


@pytest.mark.usefixtures("casa_de_mentira")
def test_a_segunda_subida_guarda_a_anterior_que_volta_uma_vez(lar_i6: Lar) -> None:
    lar_i6.receita(ENTREGA_BOA)
    for _ in range(2):
        assert lar_i6.rodar("backport-construir", "bluez").returncode == 0
        assert lar_i6.rodar("backport-instalar", "bluez").returncode == 0
    feito = lar_i6.rodar("backport-voltar", "bluez")
    assert feito.returncode == 0, feito.stderr
    assert "--allow-downgrades" in lar_i6.lidas()[-1]
    assert lar_i6.rodar("backport-voltar", "bluez").returncode == 2, "a anterior volta uma vez só"


@pytest.mark.usefixtures("casa_de_mentira")
def test_a_construcao_que_pede_revisao_sai_com_o_porque(lar_i6: Lar) -> None:
    lar_i6.receita("true", rc=10, ultima="a casa precisa revisar os patches: hefesto-0001 não aplica")
    feito = lar_i6.rodar("backport-construir", "bluez")
    assert feito.returncode == 10
    assert feito.stdout.strip().splitlines()[-1].startswith("a casa precisa revisar os patches")
    assert not (lar_i6.cache / "backports" / "bluez" / "novo").exists()


@pytest.mark.usefixtures("casa_de_mentira")
def test_o_atalho_na_entrega_nao_se_copia(lar_i6: Lar, tmp_path: Path) -> None:
    segredo = tmp_path / "segredo"
    segredo.write_text("de outro dono\n")
    lar_i6.receita(f'ln -s "{segredo}" "$1/bluez_5.89-0ubuntu0.1~hefesto24.04.7_amd64.deb";'
                ' cd "$1" && sha256sum *.deb > SHA256SUMS')
    feito = lar_i6.rodar("backport-construir", "bluez")
    assert feito.returncode == 2
    assert not (lar_i6.cache / "backports" / "bluez" / "novo").exists()


@pytest.mark.usefixtures("casa_de_mentira")
def test_o_pacote_de_fora_da_casa_nao_se_instala(lar_i6: Lar) -> None:
    lar_i6.receita('cd "$1" && echo x > bluez_5.89-1ubuntu1_amd64.deb && sha256sum *.deb > SHA256SUMS')
    assert lar_i6.rodar("backport-construir", "bluez").returncode == 0
    feito = lar_i6.rodar("backport-instalar", "bluez")
    assert feito.returncode == 2 and "não são da casa" in feito.stderr
    assert not any(linha.startswith("apt-get") for linha in lar_i6.lidas())


@pytest.mark.usefixtures("casa_de_mentira")
def test_o_pacote_da_casa_de_outro_fonte_nao_se_instala(lar_i6: Lar) -> None:
    lar_i6.instalados.write_text(lar_i6.instalados.read_text() + "sudo\tii \t1.9.15p5-3ubuntu5\n")
    lar_i6.receita('cd "$1" && echo "Source: sudo" > sudo_1.9.99~hefesto24.04.7_amd64.deb'
                ' && echo bluez > bluez_5.89-0ubuntu0.1~hefesto24.04.7_amd64.deb'
                ' && sha256sum *.deb > SHA256SUMS')
    assert lar_i6.rodar("backport-construir", "bluez").returncode == 0
    feito = lar_i6.rodar("backport-instalar", "bluez")
    assert feito.returncode == 2 and "vem do fonte sudo, não do de bluez" in feito.stderr
    assert not any(linha.startswith("apt-get") for linha in lar_i6.lidas())


@pytest.mark.usefixtures("casa_de_mentira")
def test_a_entrega_que_e_atalho_nao_se_le(lar_i6: Lar, tmp_path: Path) -> None:
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "bluez_5.89-0ubuntu0.1~hefesto24.04.7_amd64.deb").write_text("Source: bluez\n")
    lar_i6.receita(f'cd "{fora}" && sha256sum *.deb > SHA256SUMS'
                f' && rmdir "$1" && ln -s "{fora}" "$1"')
    feito = lar_i6.rodar("backport-construir", "bluez")
    assert feito.returncode == 2 and "não é uma pasta da caixa" in feito.stderr
    assert not (lar_i6.cache / "backports" / "bluez" / "novo").exists()


@pytest.mark.usefixtures("casa_de_mentira")
def test_a_soma_trocada_depois_da_construcao_nao_se_instala(lar_i6: Lar) -> None:
    lar_i6.receita(ENTREGA_BOA)
    assert lar_i6.rodar("backport-construir", "bluez").returncode == 0
    alvo = (lar_i6.cache / "backports" / "bluez" / "novo"
            / "bluez_5.89-0ubuntu0.1~hefesto24.04.7_amd64.deb")
    alvo.write_text("trocado\n")
    feito = lar_i6.rodar("backport-instalar", "bluez")
    assert feito.returncode == 2 and "não confere" in feito.stderr


@pytest.mark.usefixtures("casa_de_mentira")
def test_receitas_que_outro_escreve_e_peca_fora_da_lista_se_recusam(lar_i6: Lar) -> None:
    lar_i6.receita(ENTREGA_BOA)
    (lar_i6.receitas / "scripts").chmod(0o777)
    feito = lar_i6.rodar("backport-construir", "bluez")
    assert feito.returncode == 2 and "receitas" in feito.stderr
    (lar_i6.receitas / "scripts").chmod(0o755)
    for args in (("backport-construir", "kernel"), ("backport-instalar",),
                 ("backport-voltar", "bluez", "x"), ("backport-construir", "../bluez")):
        assert lar_i6.rodar(*args).returncode == 2, args
    assert lar_i6.lidas() == []


def _versoes_com(monkeypatch: pytest.MonkeyPatch, instalados: dict[str, str],
                 respostas: dict[str, str]) -> None:
    monkeypatch.setattr(pa, "_instalados", lambda *pacotes: {
        p: v for p, v in instalados.items() if p in pacotes})
    monkeypatch.setattr(pa, "_ler", lambda url: respostas[url].encode())


@pytest.mark.usefixtures("casa_de_mentira")
def test_o_bluetooth_diz_a_curta_a_completa_e_a_serie_nova(monkeypatch: pytest.MonkeyPatch) -> None:
    casa = {"bluez": "5.88-0ubuntu0.1~hefesto24.04.6"}
    _versoes_com(monkeypatch, casa, {pa.INDICE_DO_BLUEZ: "bluez-5.88.tar.xz bluez-5.89.tar.xz"})
    v = pa.versoes_do_bluetooth(True)
    assert (v.instalada, v.publicada, v.tem_nova(), v.revisar) == ("5.88", "5.89", True, "")
    assert v.completa.startswith("5.88-0ubuntu0.1~hefesto24.04.6 → 5.89")
    _versoes_com(monkeypatch, casa, {pa.INDICE_DO_BLUEZ: "bluez-5.88.tar.xz bluez-6.0.tar.xz"})
    v = pa.versoes_do_bluetooth(True)
    assert pa.PRECISA_REVISAR in v.revisar
    peca = next(p for p in pa.registro() if p.id == "bluetooth")
    assert at._estado_da_peca(peca, v, at.Escolha()) == at.REVISAR
    _versoes_com(monkeypatch, {"bluez": "5.72-0ubuntu5.8"}, {})
    assert pa.versoes_do_bluetooth(True).existe is False, "sem o BlueZ da casa, o apt cuida"


@pytest.mark.usefixtures("casa_de_mentira")
def test_o_som_sobe_na_serie_e_a_serie_nova_pede_revisao(monkeypatch: pytest.MonkeyPatch,
                                                         tmp_path: Path) -> None:
    casa = {"pipewire": "1.6.11-0~hefesto24.04.1", "wireplumber": "0.5.19-0~hefesto24.04.1"}
    api = pa.API_DO_GITLAB.format
    _versoes_com(monkeypatch, casa, {
        api("pipewire"): '[{"tag_name": "1.6.12"}, {"tag_name": "1.8.0"}]',
        api("wireplumber"): '[{"tag_name": "0.5.19"}]'})
    v = pa.versoes_do_som(True)
    assert not v.tem_nova() and v.revisar == (
        f"PipeWire 1.6.12 sem a soma que a casa revisou: {pa.REVISAR_A_VERSAO_NOVA}")
    peca = next(p for p in pa.registro() if p.id == "som")
    assert at._estado_da_peca(peca, v, at.Escolha()) == at.REVISAR
    somas = tmp_path / "SOMAS-REVISADAS"
    somas.write_text(f"pipewire 1.6.12 {'a' * 64}\n")
    monkeypatch.setattr(pa, "SOMAS_REVISADAS_DO_SOM", somas)
    v = pa.versoes_do_som(True)
    assert (v.instalada, v.publicada, v.tem_nova(), v.revisar) == (
        "1.6.11 · 0.5.19", "1.6.12 · 0.5.19", True, "")
    _versoes_com(monkeypatch, casa, {
        api("pipewire"): '[{"tag_name": "1.8.0"}]', api("wireplumber"): "[]"})
    v = pa.versoes_do_som(True)
    assert "PipeWire 1.8.0" in v.revisar and pa.PRECISA_REVISAR in v.revisar


@pytest.mark.usefixtures("casa_de_mentira")
def test_o_portal_compara_pela_ordem_do_debian(monkeypatch: pytest.MonkeyPatch) -> None:
    _versoes_com(monkeypatch, {pa.PACOTE_DO_PORTAL: "1.11.0~1792525517~24.04~f448ddf+0~hefesto1"},
                 {})
    monkeypatch.setattr(pa, "_atualizar_a_lista_do_apt", lambda _rede: None)
    madison = (f" {pa.PACOTE_DO_PORTAL} | 1.11.0~1792525517~24.04~f448ddf+0~hefesto1 | dpkg\n"
               f" {pa.PACOTE_DO_PORTAL} | 1.12.0~1794000000~24.04~aaaaaaa | http://x noble/main\n"
               f" {pa.PACOTE_DO_PORTAL} | 1.11.0~1792525517~24.04~f448ddf | http://x noble/main\n")
    monkeypatch.setattr(pa, "_saida", lambda argv: madison if "madison" in argv else None)
    v = pa.versoes_do_portal(True)
    assert (v.instalada, v.publicada, v.tem_nova()) == ("1.11.0", "1.12.0", True)
    assert v.completa.endswith("1.12.0~1794000000~24.04~aaaaaaa, com a correção da casa")


@pytest.mark.usefixtures("casa_de_mentira")
def test_as_tres_pecas_da_casa_pedem_os_verbos_do_ajudante(monkeypatch: pytest.MonkeyPatch) -> None:
    pedidos: list[tuple[str, ...]] = []
    monkeypatch.setattr(pa, "_raiz", lambda acao, *args, passo=None: pedidos.append((acao, *args)))
    pecas = {p.id: p for p in pa.registro()}
    for ident, backport in (("bluetooth", "bluez"), ("som", "pipewire"), ("portal", "portal")):
        peca = pecas[ident]
        assert peca.volta == 1 and peca.baixar and peca.instalar and peca.voltar
        peca.baixar(at.Passo(), {})
        peca.voltar(peca.instalar(at.Passo(), {}) or {})
        assert pedidos[-3:] == [("backport-construir", backport), ("backport-instalar", backport),
                                ("backport-voltar", backport)]


@pytest.fixture
def gdk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, dict[str, bytes]]:
    from hefesto_dualsense4unix.integrations import receitas_de_ambiente as receitas

    dados = {"xgameruntime.dll": b"MZ nova peca", "gameinput.dll": b"MZ novo gameinput"}
    pino = tmp_path / "pino.txt"
    marca = pa.MARCA_DA_VERSAO_NO_PINO
    pino.write_text(f"name=peca-gdk-2\nurl=https://x/v{marca}/xgameruntime.dll\n"
                    f"sha256={_sha(dados['xgameruntime.dll'])}\n"
                    f"gameinput_url=https://x/v{marca}/gameinput.dll\n"
                    f"gameinput_sha256={_sha(dados['gameinput.dll'])}\n")
    monkeypatch.setattr(receitas, "PINO_DA_PECA", pino)
    casa = tmp_path / "casa"
    monkeypatch.setattr(receitas, "pasta_da_peca", lambda home=None: casa)
    monkeypatch.setattr(pa, "_cache", lambda: tmp_path / "cache")
    (casa / "x86_64-windows").mkdir(parents=True)
    (casa / "x86_64-windows" / "xgameruntime.dll").write_bytes(b"MZ velha")
    (casa / "nativa").mkdir()
    (casa / "nativa" / "gameinput.dll").write_bytes(b"MZ velho gameinput")
    return casa, dados


@pytest.mark.usefixtures("casa_de_mentira")
def test_o_gameinput_sobe_pelo_pino_e_volta(gdk, monkeypatch: pytest.MonkeyPatch) -> None:
    casa, dados = gdk
    baixados: list[str] = []

    def baixar(url: str, destino: Path, passo: at.Passo, sha256: str = "") -> None:
        baixados.append(url)
        dado = dados[destino.name]
        assert _sha(dado) == sha256
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(dado)

    monkeypatch.setattr(pa, "_baixar", baixar)
    antes = pa.versoes_da_gdk(False)
    assert (antes.instalada, antes.publicada, antes.tem_nova()) == ("antiga", "2", True)
    pa._baixar_a_gdk(at.Passo(), {})
    assert all(pa.MARCA_DA_VERSAO_NO_PINO not in url for url in baixados)
    anterior = pa._instalar_a_gdk(at.Passo(), {})
    depois = pa.versoes_da_gdk(False)
    assert (depois.instalada, depois.tem_nova()) == ("2", False)
    pa._voltar_a_gdk(anterior)
    assert (casa / "x86_64-windows" / "xgameruntime.dll").read_bytes() == b"MZ velha"
    assert (casa / "nativa" / "gameinput.dll").read_bytes() == b"MZ velho gameinput"


@pytest.mark.usefixtures("casa_de_mentira")
def test_o_gameinput_trocado_no_caminho_nao_se_instala(gdk, monkeypatch: pytest.MonkeyPatch,
                                                      tmp_path: Path) -> None:
    casa, _dados = gdk
    nova = tmp_path / "cache" / "gdk" / "nova"
    nova.mkdir(parents=True)
    (nova / "xgameruntime.dll").write_bytes(b"MZ trocada")
    (nova / "gameinput.dll").write_bytes(b"MZ trocado")
    with pytest.raises(at.EtapaFalhouError, match="não é o do pino"):
        pa._instalar_a_gdk(at.Passo(), {})
    assert (casa / "x86_64-windows" / "xgameruntime.dll").read_bytes() == b"MZ velha"


@pytest.mark.usefixtures("casa_de_mentira")
def test_a_conferencia_leva_a_completa_e_o_porque_da_revisao() -> None:
    def versoes(_rede: bool) -> at.Versoes:
        return at.Versoes("1.6.11", "1.6.11", completa="PipeWire 1.6.11-0~hefesto24.04.1",
                          revisar="pipewire 1.8.0 é série nova: a casa precisa revisar os patches")

    peca = at.Peca("som", "Som", "PipeWire", "No próximo início da sessão", versoes)
    item = at.conferir(rede=True, lista=[peca])["pecas"][0]
    assert item["estado"] == at.REVISAR and item["completa"].startswith("PipeWire 1.6.11")
    assert item["dica"].endswith("a casa precisa revisar os patches")


INSTALL_I6 = (RAIZ / "install.sh").read_text(encoding="utf-8")


RECEITA_BZ = (RAIZ / "scripts" / "construir_bluez_backport.sh").read_text(encoding="utf-8")


ALVO_BZ = "5.89-0ubuntu0.1~hefesto24.04.7"


def _fn(fonte: str, nome: str) -> str:
    inicio = fonte.index(f"{nome}() {{\n")
    return fonte[inicio:fonte.index("\n}\n", inicio) + 3]


def _sh(tmp_path: Path, script: str, **dubles: str) -> subprocess.CompletedProcess[str]:
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    for nome, corpo in dubles.items():
        (bin_ / nome).write_text(f"#!/bin/sh\n{corpo}\n", encoding="utf-8")
        (bin_ / nome).chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}"}
    return subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True,
                          timeout=30, check=False)


@pytest.mark.usefixtures("casa_de_mentira")
def test_a_simulacao_do_install_diz_o_que_o_bluez_tiraria(tmp_path: Path) -> None:
    feito = _sh(tmp_path, _fn(INSTALL_I6, "_bz_o_que_sairia") + "_bz_o_que_sairia a.deb\n",
                **{"apt-get": 'echo "Inst libbluetooth3 [5.88] (5.89 /a.deb)";'
                              ' echo "Remv libbluetooth-dev [5.88]";'
                              ' echo "Remv pipewire-build-deps [1.0]"'})
    assert feito.returncode == 0, feito.stderr
    assert feito.stdout.split() == ["libbluetooth-dev", "pipewire-build-deps"]


@pytest.mark.usefixtures("casa_de_mentira")
def test_o_install_leva_junto_o_pacote_da_entrega_que_a_maquina_tem(tmp_path: Path) -> None:
    sums = tmp_path / "SHA256SUMS"
    sums.write_text("".join(f"0  {p}_{ALVO_BZ}_amd64.deb\n" for p in (
        "libbluetooth3", "bluez", "bluez-cups", "libbluetooth-dev", "bluez-hcidump")))
    feito = _sh(tmp_path, _fn(INSTALL_I6, "_bz_outros_instalados")
                + f'_bz_outros_instalados "{sums}" "{ALVO_BZ}" amd64\n',
                **{"dpkg-query": 'case "$3" in libbluetooth-dev|bluez) printf "ii ";; esac'})
    assert feito.returncode == 0, feito.stderr
    assert feito.stdout.split() == ["libbluetooth-dev"]


@pytest.mark.usefixtures("casa_de_mentira")
def test_a_receita_do_bluez_entrega_todos_os_binarios_do_fonte(tmp_path: Path) -> None:
    obra, saida = tmp_path / "obra", tmp_path / "saida"
    obra.mkdir()
    for pacote in ("libbluetooth3", "bluez", "bluez-cups", "libbluetooth-dev", "bluez-obexd"):
        (obra / f"{pacote}_{ALVO_BZ}_amd64.deb").write_text(pacote, encoding="utf-8")
    script = (f'OBRA="{obra}"; SAIDA="{saida}"; ALVO="{ALVO_BZ}"; ARCH=amd64; PATCHES=""\n'
              'morra() { echo "$2" >&2; exit 1; }; diga() { :; }; origem() { :; }\n'
              + _fn(RECEITA_BZ, "debs_alvo") + _fn(RECEITA_BZ, "entregar") + "entregar\n")
    feito = _sh(tmp_path, script, **{"dpkg-deb": "exit 0"})
    assert feito.returncode == 0, feito.stderr
    somas = (saida / "SHA256SUMS").read_text(encoding="utf-8")
    assert f"libbluetooth-dev_{ALVO_BZ}_amd64.deb" in somas and len(somas.splitlines()) == 5
    assert (saida / f"bluez-obexd_{ALVO_BZ}_amd64.deb").is_file()


CMDLINE_AURORA = (
    "initrd=\\EFI\\Pop_OS\\initrd.img root=UUID=7c6a1403 ro "
    "systemd.show_status=false loglevel=0 mitigations=off nvidia-drm.modeset=1 "
    "quiet usbcore.autosuspend=-1 acpi_enforce_resources=lax splash "
    "pcie_aspm=off nvidia-drm.fbdev=1 usbcore.quirks=054c:0ce6:gn"
)


QUIRK_DO_CABO = "D-2012-O-QUIRK-DO-CABO-E-DO-HEFESTO-E-O-PAD-VIRTUAL-NASCE-SEM-ELE"


TOKEN_DO_HEFESTO = "usbcore.quirks=054c:0ce6:gn"


CMDLINE_VIRGEM = "quiet splash loglevel=0"


def _by_param(actions: list[kc.CmdlineAction]) -> dict[str, kc.CmdlineAction]:
    return {a.param: a for a in actions}


class TestMaquinaVirgem:
    def test_poe_o_autosuspend_e_o_quirk_do_cabo(self) -> None:
        plano = _by_param(kc.plan_cmdline(CMDLINE_VIRGEM))
        auto = plano[kc.AUTOSUSPEND_PARAM]
        assert (auto.op, auto.token, auto.owner) == (
            kc.OP_ADD, "usbcore.autosuspend=-1", kc.OWNER_HEFESTO)
        quirk = plano[kc.QUIRKS_PARAM]
        assert (quirk.op, quirk.token, quirk.owner) == (
            kc.OP_ADD, TOKEN_DO_HEFESTO, kc.OWNER_HEFESTO)

    def test_com_bateria_o_quirk_do_cabo_segue(self) -> None:
        plano = _by_param(kc.plan_cmdline(CMDLINE_VIRGEM, com_bateria=True))
        assert plano[kc.AUTOSUSPEND_PARAM].op == kc.OP_PULA
        assert plano[kc.QUIRKS_PARAM].token == TOKEN_DO_HEFESTO

    def test_simulacao_deixa_um_token_so(self) -> None:
        tokens = kc.parse_cmdline(CMDLINE_VIRGEM)
        final = kc.apply_plan(tokens, kc.plan_tokens(tokens))
        assert kc.tokens_for_param(final, kc.QUIRKS_PARAM) == [TOKEN_DO_HEFESTO]
        assert "usbcore.autosuspend=-1" in final


class TestAuroraJaProve:
    def test_autosuspend_de_terceiro_fica(self) -> None:
        auto = _by_param(kc.plan_cmdline(CMDLINE_AURORA))[kc.AUTOSUSPEND_PARAM]
        assert auto.op == kc.OP_NONE
        assert auto.owner == kc.OWNER_TERCEIRO
        assert auto.remove_tokens == ()

    def test_o_quirk_ja_posto_fica(self) -> None:
        quirk = _by_param(kc.plan_cmdline(CMDLINE_AURORA))[kc.QUIRKS_PARAM]
        assert (quirk.op, quirk.owner, quirk.token) == (
            kc.OP_NONE, kc.OWNER_TERCEIRO, TOKEN_DO_HEFESTO)


class TestOQuirkDoCaboEntra:
    def test_o_terceiro_fica_no_mesmo_token(self) -> None:
        quirk = _by_param(kc.plan_cmdline("quiet usbcore.quirks=0bda:8153:k"))[kc.QUIRKS_PARAM]
        assert quirk.op == kc.OP_REPLACE
        assert quirk.owner == kc.OWNER_COMPARTILHADO
        assert quirk.token == "usbcore.quirks=0bda:8153:k,054c:0ce6:gn"

    def test_dois_tokens_viram_um(self) -> None:
        tokens = ["usbcore.quirks=0bda:8153:k", "usbcore.quirks=054c:0df2:gn"]
        tira, poe = kc.plano_do_quirk(tokens)
        assert tira == tokens
        assert poe == ["usbcore.quirks=0bda:8153:k,054c:0df2:gn,054c:0ce6:gn"]

    def test_ja_posto_nao_toca(self) -> None:
        for tokens in ([TOKEN_DO_HEFESTO],
                       ["usbcore.quirks=0bda:8153:k,054c:0df2:gn,054c:0ce6:gn"]):
            assert kc.plano_do_quirk(tokens) == ([], []), tokens
            assert _by_param(kc.plan_tokens(tokens))[kc.QUIRKS_PARAM].op == kc.OP_NONE

    def test_a_flag_diferente_do_par_vira_a_nossa(self) -> None:
        tira, poe = kc.plano_do_quirk(["usbcore.quirks=054c:0ce6:g"])
        assert tira == ["usbcore.quirks=054c:0ce6:g"]
        assert poe == [TOKEN_DO_HEFESTO]

    def test_o_plano_nunca_reintroduz_banidos(self) -> None:
        for cmdline in (CMDLINE_VIRGEM, CMDLINE_AURORA, "usbcore.quirks=0bda:8153:k"):
            assert kc.forbidden_reintroductions(kc.plan_cmdline(cmdline)) == []
        poe = kc.CmdlineAction(kc.QUIRKS_PARAM, kc.OP_ADD, "usbcore.quirks=054c:0ce6:k")
        assert kc.forbidden_reintroductions([poe])

    def test_o_sysfs_ganha_o_que_falta_e_guarda_o_terceiro(self) -> None:
        assert kc.sysfs_com_o_hefesto("") == "054c:0ce6:gn"
        assert kc.sysfs_com_o_hefesto("0bda:8153:k") == "0bda:8153:k,054c:0ce6:gn"
        assert kc.sysfs_com_o_hefesto("054c:0df2:gn") == "054c:0df2:gn,054c:0ce6:gn"
        assert kc.sysfs_com_o_hefesto("054c:0ce6:g") == "054c:0ce6:gn"
        assert kc.sysfs_com_o_hefesto("0bda:8153:k,054c:0df2:gn,054c:0ce6:gn") is None


class TestAutosuspendDivergente:
    def test_valor_diferente_e_substituido(self) -> None:
        plano = _by_param(kc.plan_cmdline("quiet usbcore.autosuspend=2"))
        auto = plano[kc.AUTOSUSPEND_PARAM]
        assert auto.op == kc.OP_REPLACE
        assert auto.remove_tokens == ("usbcore.autosuspend=2",)
        assert auto.token == "usbcore.autosuspend=-1"
        assert auto.owner == kc.OWNER_HEFESTO


class TestUninstallStrip:
    def test_strip_de_token_compartilhado_preserva_terceiro(self) -> None:
        token = "usbcore.quirks=0bda:8153:k,054c:0ce6:gn"
        restante, mudou = kc.strip_quirks_token(token)
        assert mudou
        assert restante == "usbcore.quirks=0bda:8153:k"

    def test_strip_de_token_so_nosso_deleta_inteiro(self) -> None:
        for token in ("usbcore.quirks=054c:0ce6:gn", TOKEN_DO_HEFESTO):
            restante, mudou = kc.strip_quirks_token(token)
            assert mudou, token
            assert restante is None, token

    def test_strip_nao_toca_entrada_alterada_por_terceiro(self) -> None:
        restante, mudou = kc.strip_quirks_token("usbcore.quirks=054c:0ce6:xyz")
        assert not mudou
        assert restante == "usbcore.quirks=054c:0ce6:xyz"

    def test_a_devolucao_tira_so_o_nosso(self) -> None:
        tokens = ["quiet", "usbcore.quirks=0bda:8153:k,054c:0ce6:gn"]
        assert kc.plano_de_devolucao(tokens, "", kc.OWNER_COMPARTILHADO) == [
            ("del", tokens[1]), ("add", "usbcore.quirks=0bda:8153:k")]
        assert kc.plano_de_devolucao(tokens, "", kc.OWNER_TERCEIRO) == []


class TestRegistroDeDono:
    def test_chaves_do_estado_local(self) -> None:
        registro = {f"cmdline.{a.param}": a.owner for a in kc.plan_cmdline(CMDLINE_VIRGEM)}
        assert registro == {"cmdline.usbcore.autosuspend": "hefesto",
                            "cmdline.usbcore.quirks": "hefesto"}


MAPA_DO_USUARIO: dict[str, Any] = {
    "faces": [
        {"nome": "Frente", "portas": ["1", "2"]},
        {"nome": "Traseira", "portas": ["3", "4", "5", "6", "7", "8"]},
        {"nome": "Hub", "portas": ["9", "10", "11", "12", "13", "14", "15"]},
    ],
    "portas": {
        "1": {"caminho": "1-3"},
        "2": {"caminho": "1-6"},
        "4": {"caminho": "3-1"},
        "9": {"caminho": "3-1.2"},
        "13": {"caminho": "3-1.1.1"},
        "15a": {"caminho": "3-1.1.4", "filha_de": "15"},
    },
}


@pytest.fixture
def arquivo(tmp_path: Path) -> Path:
    caminho = caminho_da_maquina()
    assert tmp_path in caminho.parents, f"{caminho} escapou do tmp do ensaio"
    return caminho


def _documento(arquivo: Path) -> dict[str, Any]:
    return dict(json.loads(arquivo.read_text(encoding="utf-8")))


def test_o_mapa_vai_ao_disco_e_volta_igual(arquivo: Path) -> None:
    assert gravar_maquina({"mapa": MAPA_DO_USUARIO}) is True

    lido = carregar_maquina().mapa

    assert [face.nome for face in lido.faces] == ["Frente", "Traseira", "Hub"]
    assert lido.faces[2].portas == ["9", "10", "11", "12", "13", "14", "15"]
    assert lido.portas["15a"].caminho == "3-1.1.4"
    assert lido.portas["15a"].filha_de == "15", (
        "a entrada por extensão perdeu de quem é filha; sem isso o produto "
        "volta a dizer que o dongle está na porta do hub, que é onde ele NÃO "
        "está — o defeito que a extensão inteira existe para curar"
    )
    assert _documento(arquivo)["mapa"]["portas"]["15a"] == {
        "filha_de": "15",
        "nos": ["3-1.1-port4"],
    }


def test_quem_nunca_desenhou_nao_carrega_mapa_nenhum_no_arquivo(
    arquivo: Path,
) -> None:
    assert gravar_maquina({"mesa": {"altura_da_antena": "acima"}}) is True

    documento = _documento(arquivo)

    assert "mapa" not in documento, (
        "quem nunca desenhou a mesa passou a carregar um mapa vazio em disco: "
        f"{documento.get('mapa')!r}"
    )
    assert carregar_maquina().mapa.faces == [], "o mapa ausente deixou de nascer vazio"


def test_o_codigo_antigo_preserva_o_mapa(
    arquivo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert gravar_maquina({"mapa": MAPA_DO_USUARIO}) is True
    antes = _documento(arquivo)["mapa"]

    campos_sem_mapa = {
        nome: campo
        for nome, campo in MaquinaConfig.model_fields.items()
        if nome != "mapa"
    }
    monkeypatch.setattr(MaquinaConfig, "model_fields", campos_sem_mapa)

    assert gravar_maquina({"mesa": {"linha_de_visada": "livre"}}) is True

    documento = _documento(arquivo)
    assert "mapa" in documento, (
        "a versão que não conhece o campo APAGOU o desenho de quem usa na primeira "
        "gravação; um upgrade e um downgrade custariam o gabinete inteiro"
    )
    assert documento["mapa"] == antes, (
        f"o mapa voltou diferente do disco: {documento['mapa']!r} != {antes!r}"
    )
    assert documento["mesa"]["linha_de_visada"] == "livre"


def test_documento_da_v1_continua_sendo_lido(arquivo: Path) -> None:
    arquivo.write_text(
        json.dumps(
            {
                "version": 1,
                "mesa": {"altura_da_antena": "acima", "linha_de_visada": "livre"},
            }
        ),
        encoding="utf-8",
    )

    lido = carregar_maquina()

    assert lido.mesa.altura_da_antena == "acima", (
        "o documento da v1 deixou de ser lido: mesa.altura_da_antena voltou "
        f"como {lido.mesa.altura_da_antena!r}, e não como a pessoa declarou. "
        "É o que acontece na máquina de quem já declarou quando a versão sobe"
    )
    assert MAQUINA_SCHEMA_VERSION == 1, (
        "a versão do esquema subiu. Todo documento já gravado por aí passa a "
        "ser ilegível, e a gravação passa a dizer 'não gravei' para sempre — "
        "campo novo SEM bump é a migração"
    )
    assert lido.mapa.faces == [], "o mapa ausente devia nascer vazio, não sumir"


def test_mapa_corrompido_nao_leva_a_mesa_junto(arquivo: Path) -> None:
    arquivo.write_text(
        json.dumps(
            {
                "version": 1,
                "mesa": {"altura_da_antena": "abaixo"},
                "mapa": {"portas": {"15a": {"caminho": "um caminho torto"}}},
            }
        ),
        encoding="utf-8",
    )

    lido = carregar_maquina()

    assert lido.mesa.altura_da_antena == "abaixo", (
        "um mapa torto levou junto a declaração da mesa; o resgate campo-a-"
        "campo deixou de valer para o campo novo"
    )
    assert lido.mapa.portas == {}, "o mapa torto entrou mesmo assim"


_QUINZE: dict[str, Any] = {
    "faces": [
        {"nome": "Frente", "portas": ["1", "2"], "perto": True, "alto": False},
        {"nome": "Traseira", "portas": ["3", "4", "5", "6", "7", "8"],
         "perto": False, "alto": False},
        {"nome": "Hub", "portas": [str(n) for n in range(9, 16)],
         "perto": False, "alto": True},
    ],
    "portas": {str(n): {"caminho": f"9-{n}"} for n in range(1, 16)},
}


def _com_o_campo(numero: str, **campos: Any) -> dict[str, Any]:
    documento = json.loads(json.dumps({"version": 1, "mapa": _QUINZE}))
    documento["mapa"]["portas"][numero].update(campos)
    documento["mesa"] = {"altura_da_antena": "acima"}
    return documento


def test_o_campo_desconhecido_numa_entrada_nao_leva_o_mapa_junto(arquivo: Path) -> None:
    arquivo.write_text(json.dumps(_com_o_campo("3", campo_do_futuro=1)), encoding="utf-8")

    lido = carregar_maquina()

    assert len(lido.mapa.portas) == 15, (
        f"o campo novo da entrada 3 levou o mapa junto: {sorted(lido.mapa.portas)}")
    assert [f.nome for f in lido.mapa.faces] == ["Frente", "Traseira", "Hub"]
    assert lido.mapa.portas["3"].caminho == "9-3", "a entrada 3 perdeu o que era seu"
    assert lido.mesa.altura_da_antena == "acima"


def test_o_nome_comprido_demais_perde_so_o_nome(arquivo: Path) -> None:
    arquivo.write_text(json.dumps(_com_o_campo("3", nome="x" * 200)), encoding="utf-8")

    lido = carregar_maquina()

    assert len(lido.mapa.portas) == 15, sorted(lido.mapa.portas)
    assert lido.mapa.portas["3"].caminho == "9-3"
    assert getattr(lido.mapa.portas["3"], "nome", None) is None


def test_a_gravacao_de_um_campo_novo_nao_apaga_o_mapa_do_disco(arquivo: Path) -> None:
    arquivo.write_text(json.dumps(_com_o_campo("3", campo_do_futuro=1)), encoding="utf-8")

    resultado = modulo.gravar_maquina_com_descartes({"mesa": {"linha_de_visada": "livre"}})

    assert resultado.gravou
    documento = _documento(arquivo)
    assert len(documento["mapa"]["portas"]) == 15, sorted(documento["mapa"]["portas"])
    assert "campo_do_futuro" not in documento["mapa"]["portas"]["3"]
    assert (arquivo.parent / (arquivo.name + ".invalido")).exists()


@pytest.mark.parametrize(
    "caminho",
    [
        "um caminho torto",
        "3-1-1-4",
        "3.1.1.4",
        "-1",
        "3-",
        "/sys/bus/usb/devices/3-1.1.4",
    ],
)
def test_caminho_que_nao_e_do_kernel_nao_entra(caminho: str) -> None:
    with pytest.raises(ValidationError):
        MaquinaConfig.model_validate(
            {"version": 1, "mapa": {"portas": {"1": {"caminho": caminho}}}}
        )


@pytest.mark.parametrize("numero", ["", "1234", "15ab", "15A", "9 ", "a"])
def test_numero_de_entrada_torto_nao_entra(numero: str) -> None:
    with pytest.raises(ValidationError):
        MaquinaConfig.model_validate(
            {"version": 1, "mapa": {"portas": {numero: {"caminho": "1-3"}}}}
        )


def test_o_teto_de_faces_e_de_entradas_vale() -> None:
    with pytest.raises(ValidationError):
        MaquinaConfig.model_validate(
            {
                "version": 1,
                "mapa": {"faces": [{"nome": f"F{n}"} for n in range(9)]},
            }
        )
    with pytest.raises(ValidationError):
        MaquinaConfig.model_validate(
            {
                "version": 1,
                "mapa": {
                    "faces": [
                        {"nome": "Muitas", "portas": [str(n) for n in range(65)]}
                    ]
                },
            }
        )
    assert MaquinaConfig.model_validate({"version": 1, "mapa": MAPA_DO_USUARIO})


def test_o_esquema_nao_aceita_campo_que_ninguem_conhece() -> None:
    with pytest.raises(ValidationError):
        MaquinaConfig.model_validate(
            {
                "version": 1,
                "mapa": {"portas": {"1": {"caminho": "1-3", "painel": "frente"}}},
            }
        )


def test_o_modulo_nao_resolve_o_config_dir_no_topo(tmp_path: Path) -> None:
    assert tmp_path in modulo.caminho_da_maquina().parents


def _escreve(directory: Path, nome: str, dados: dict) -> Path:
    caminho = directory / f"{nome}.json"
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
    return caminho


def _le(caminho: Path) -> dict:
    return json.loads(caminho.read_text(encoding="utf-8"))


def test_preset_de_jogo_sem_modo_recebe_o_modo_jogo(tmp_path: Path) -> None:
    fps = _escreve(tmp_path, "fps", {"name": "FPS", "priority": 60, "mode": None})

    migrados = loader.migrate_modo_jogo_nos_presets(dest_dir=tmp_path)

    assert "fps.json" in migrados
    modo = _le(fps)["mode"]
    assert isinstance(modo, dict) and modo.get("kind") == "gamepad", (
        "preset de jogo sem modo é exatamente o que fazia o modo jogo não ligar"
    )


def test_modo_escolhido_pelo_usuario_nao_e_sobrescrito(tmp_path: Path) -> None:
    escolha = {"kind": "native"}
    fps = _escreve(tmp_path, "fps", {"name": "FPS", "priority": 60,
                                     "mode": dict(escolha)})

    loader.migrate_modo_jogo_nos_presets(dest_dir=tmp_path)

    assert _le(fps)["mode"] == escolha


def test_o_ramo_do_coop_local_esta_aposentado_e_relata(tmp_path: Path) -> None:
    import structlog.testing

    coop = _escreve(tmp_path, "coop_local", {"name": "Co-op local", "priority": 45,
                                             "mode": {"kind": "gamepad"}})

    with structlog.testing.capture_logs() as registros:
        loader.migrate_modo_jogo_nos_presets(dest_dir=tmp_path)

    assert _le(coop)["priority"] == 45, (
        "a migração aposentada escreveu prioridade sem asset de onde copiá-la"
    )
    assert [
        r for r in registros
        if r.get("event") == "migracao_aposentada_sem_asset"
        and r.get("arquivo") == "coop_local.json"
    ], (
        "a migração virou no-op SILENCIOSO. Eventos vistos: "
        f"{sorted({str(r.get('event')) for r in registros})}"
    )


def test_prioridade_ajustada_pelo_usuario_e_preservada(tmp_path: Path) -> None:
    coop = _escreve(tmp_path, "coop_local", {"name": "Co-op local", "priority": 92,
                                             "mode": {"kind": "gamepad"}})

    loader.migrate_modo_jogo_nos_presets(dest_dir=tmp_path)

    assert _le(coop)["priority"] == 92


def test_migracao_e_one_shot(tmp_path: Path) -> None:
    fps = _escreve(tmp_path, "fps", {"name": "FPS", "priority": 60, "mode": None})
    assert loader.migrate_modo_jogo_nos_presets(dest_dir=tmp_path) != []

    dados = _le(fps)
    dados["mode"] = {"kind": "desktop"}
    _escreve(tmp_path, "fps", dados)

    assert loader.migrate_modo_jogo_nos_presets(dest_dir=tmp_path) == []
    assert _le(fps)["mode"] == {"kind": "desktop"}


def test_perfil_ausente_nao_e_criado(tmp_path: Path) -> None:
    loader.migrate_modo_jogo_nos_presets(dest_dir=tmp_path)
    assert not (tmp_path / "fps.json").exists()


def test_arquivo_corrompido_nao_derruba_a_migracao(tmp_path: Path) -> None:
    (tmp_path / "acao.json").write_text("{ isto não é json", encoding="utf-8")
    fps = _escreve(tmp_path, "fps", {"name": "FPS", "priority": 60, "mode": None})

    migrados = loader.migrate_modo_jogo_nos_presets(dest_dir=tmp_path)

    assert "fps.json" in migrados
    assert _le(fps)["mode"] is not None


UID = 1000


TECLAS_DE_TECLADO = "fffffffffffffffe"


TECLAS_DE_CONTROLE = "7fff000000000000 0 0 0 0"


NOME_I10 = "Pedal de mentira ação"


FISICO = "usb-0000:00:14.0-9/input0"


CHAVE = maquina.chave_do_acionador("1234", "abcd", NOME_I10, FISICO)


CONTROLE = "aabbcc000002"


class _Mesa:
    def __init__(self, raiz: Path) -> None:
        self.sys = raiz / "sys" / "class" / "input"
        self.devices = raiz / "sys" / "devices"
        self.dev = raiz / "dev" / "input"
        self.sys.mkdir(parents=True)
        self.devices.mkdir(parents=True)
        self.dev.mkdir(parents=True)
        self.autorizados = raiz / "autorizados"
        self.autorizados.write_text(CHAVE + " 30,31\n", encoding="ascii")
        self.autorizados.chmod(0o644)

    def no(self, evento: str, *, nome: str = NOME_I10, fisico: str = FISICO, vendor: str = "1234",
           product: str = "abcd", teclas: str = TECLAS_DE_TECLADO, uinput: bool = False) -> str:
        casa = self.devices / ("virtual/input" if uinput else "pci0000:00/usb1") / evento
        dentro = casa / "device"
        (dentro / "id").mkdir(parents=True)
        (dentro / "capabilities").mkdir()
        (dentro / "name").write_text(nome + "\n", encoding="utf-8")
        (dentro / "phys").write_text(fisico + "\n", encoding="utf-8")
        (dentro / "id" / "vendor").write_text(vendor + "\n", encoding="utf-8")
        (dentro / "id" / "product").write_text(product + "\n", encoding="utf-8")
        (dentro / "capabilities" / "key").write_text(teclas + "\n", encoding="utf-8")
        (casa / "dev").write_text("0:0\n", encoding="ascii")
        (self.sys / evento).symlink_to(casa)
        caminho = self.dev / evento
        caminho.write_bytes(f"o nó {evento}".encode())
        caminho.chmod(0o600)
        return str(caminho)

    def ops(self) -> hb.FsAclOps:
        ops = hb.FsAclOps(dev_input_root=str(self.dev), sys_class_input=str(self.sys))
        ops._e_char_device = staticmethod(lambda _modo: True)
        return ops

    def broker(self) -> hb.BrokerState:
        def char(caminho: str) -> Any:
            os.stat(caminho)
            return SimpleNamespace(st_mode=stat.S_IFCHR | 0o600, st_rdev=os.makedev(0, 0))

        def validar(no: str, chave: str) -> str | None:
            motivo: str | None = hb.motivo_de_recusar_o_acionador(
                no, chave, dev_input_root=str(self.dev), sys_class_input=str(self.sys),
                stat_fn=char, lstat_fn=lambda c: os.lstat(c))
            return motivo

        return hb.BrokerState(allowed_uid=UID, ops=self.ops(), validator_acionador=validar,
                              dev_input_root=str(self.dev), sys_class_input=str(self.sys),
                              acionadores_path=str(self.autorizados),
                              log=lambda *_a, **_k: None, sleep_fn=lambda _s: None)


def _pedir(broker: hb.BrokerState, no: str, chave: str) -> tuple[dict[str, Any], int | None]:
    import json

    pedido = json.dumps({"cmd": "open", "node": no, "acionador": chave}).encode()
    resposta, fd = broker.handle_line(1, UID, pedido)
    return dict(resposta), fd


def test_a_chave_do_broker_e_a_que_o_daemon_declara(tmp_path: Path) -> None:
    mesa = _Mesa(tmp_path)
    for n, (nome, fisico, vendor) in enumerate((
            (NOME_I10, FISICO, "1234"), ("Teclado sem físico", "", "0x46d"), ("", "", ""))):
        mesa.no(f"event{n}", nome=nome, fisico=fisico, vendor=vendor)
    for aparelho in maquina.aparelhos_de_entrada(mesa.sys):
        assert hb.chave_do_acionador_no_sys(str(mesa.sys / aparelho.evento)) == aparelho.chave


def test_o_broker_serve_so_o_no_do_aparelho_declarado(tmp_path: Path) -> None:
    mesa = _Mesa(tmp_path)
    declarado = mesa.no("event3")
    outro = mesa.no("event5", nome="Teclado da casa", fisico="usb-0000:00:14.0-1/input0")
    broker = mesa.broker()

    resposta, fd = _pedir(broker, declarado, CHAVE)
    assert resposta["ok"] and resposta["state"] == "acionador", resposta
    assert fd is not None
    try:
        assert stat.S_ISSOCK(os.fstat(fd).st_mode), "o fd do evdev não pode sair do broker"
        assert fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDWR
    finally:
        os.close(fd)
        broker.soltar_os_retransmissores()

    resposta, fd = _pedir(broker, outro, CHAVE)
    assert fd is None
    assert resposta["error"] == "reject_nao_e_o_aparelho_declarado"

    for no in (declarado, outro):
        assert stat.S_IMODE(os.stat(no).st_mode) == 0o600, "o broker nunca abre o nó a ninguém"
        assert "system.posix_acl_access" not in os.listxattr(no)


@pytest.mark.parametrize(("como", "erro"), [
    ({"teclas": TECLAS_DE_CONTROLE}, "reject_controle_de_jogo"),
    ({"vendor": "054c"}, "reject_controle_de_jogo"),
    ({"uinput": True}, "reject_controle_de_jogo"),
    ({"teclas": "0"}, "reject_controle_de_jogo"),
])
def test_o_broker_recusa_controle_dualsense_uinput_e_no_sem_tecla(
        tmp_path: Path, como: dict[str, Any], erro: str) -> None:
    mesa = _Mesa(tmp_path)
    no = mesa.no("event7", **como)
    chave = maquina.chave_do_acionador(como.get("vendor", "1234"), "abcd", NOME_I10, FISICO)

    resposta, fd = _pedir(mesa.broker(), no, chave)

    assert fd is None
    assert resposta["error"] == erro


@pytest.mark.parametrize("pedido", [
    {"node": "/dev/input/../input/event3"}, {"node": "/dev/hidraw3"}, {"acionador": "nada"},
    {"acionador": None},
])
def test_o_broker_recusa_o_pedido_torto(tmp_path: Path, pedido: dict[str, Any]) -> None:
    mesa = _Mesa(tmp_path)
    no = mesa.no("event3")
    completo = {"node": no, "acionador": CHAVE, **pedido}

    resposta, fd = _pedir(mesa.broker(), completo["node"], completo["acionador"])

    assert fd is None and resposta["error"] == "reject_bad_path"


def test_o_no_que_troca_de_aparelho_entre_validar_e_abrir_sai_velho(tmp_path: Path) -> None:
    mesa = _Mesa(tmp_path)
    no = mesa.no("event3")
    (mesa.sys / "event3" / "device" / "name").write_text("Outro teclado\n", encoding="utf-8")

    with pytest.raises(hb.StaleNodeError):
        mesa.ops().open_acionador(no, "event3", CHAVE)


def test_o_cliente_pede_o_acionador_pela_chave(monkeypatch: pytest.MonkeyPatch) -> None:
    pedidos: list[dict[str, Any]] = []
    leitura, escrita = os.pipe()
    os.close(escrita)

    def responder(_self: Any, pedido: dict[str, Any]) -> tuple[dict[str, Any], list[int]]:
        pedidos.append(pedido)
        return {"ok": True, "cmd": "open", "state": "acionador"}, [leitura]

    monkeypatch.setattr(HidrawBrokerClient, "_request_with_fds", responder)
    fd, _motivo = HidrawBrokerClient("/nao/existe.sock").abrir_acionador("/dev/input/event3", CHAVE)

    assert fd == leitura
    os.close(leitura)
    assert pedidos == [{"cmd": "open", "node": "/dev/input/event3", "acionador": CHAVE}]


def _recusar(caminho: str, *_: Any, **__: Any) -> Any:
    raise PermissionError(13, "Permission denied", caminho)


class _Dispositivo:
    def __init__(self, fd: int, caminho: str) -> None:
        self.fd, self.path = fd, caminho
        self.fechado = False

    def read_one(self) -> Any:
        return None

    def close(self) -> None:
        self.fechado = True
        os.close(self.fd)


@pytest.fixture
def sem_permissao(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    mesa = _Mesa(tmp_path)
    mesa.no("event3")
    monkeypatch.setattr(maquina, "RAIZ_DAS_ENTRADAS", str(mesa.sys))
    monkeypatch.setattr(evdev, "InputDevice", _recusar)
    cena: dict[str, Any] = {"mesa": mesa, "pedidos": [], "serve": True, "abertos": []}

    def broker(no: str, chave: str) -> int | None:
        cena["pedidos"].append((no, chave))
        return os.open(os.devnull, os.O_RDONLY) if cena["serve"] else None

    def embrulhar(fd: int, caminho: str) -> _Dispositivo:
        dispositivo = _Dispositivo(fd, caminho)
        cena["abertos"].append(dispositivo)
        return dispositivo

    monkeypatch.setattr(maquina, "_pedir_o_acionador_ao_broker", broker)
    monkeypatch.setattr(maquina, "_aparelho_retransmitido", embrulhar)
    return cena


def test_o_no_que_o_sistema_recusa_se_pede_ao_broker_pela_chave(
        sem_permissao: dict[str, Any]) -> None:
    dispositivo = maquina.abrir_o_aparelho_de_entrada("event3")

    assert sem_permissao["pedidos"] == [("/dev/input/event3", CHAVE)]
    assert dispositivo is sem_permissao["abertos"][0]
    assert dispositivo.path == "/dev/input/event3"
    dispositivo.close()


def test_sem_o_broker_a_recusa_diz_a_frase_do_dono(sem_permissao: dict[str, Any]) -> None:
    sem_permissao["serve"] = False
    with pytest.raises(maquina.SemPermissaoDeLerError) as erro:
        maquina.abrir_o_aparelho_de_entrada("event3")
    assert str(erro.value) == maquina.FRASE_SEM_PERMISSAO_DE_LER
    assert erro.value.filename == "/dev/input/event3"


def test_o_broker_fora_do_ar_nao_levanta_nem_espera() -> None:
    assert maquina._pedir_o_acionador_ao_broker("/dev/input/event3", CHAVE)[0] is None


def test_a_ponte_le_o_declarado_pelo_broker_e_a_retirada_o_fecha(
        sem_permissao: dict[str, Any]) -> None:
    declarados = dict(maquina.MaquinaConfig.model_validate({"acionadores": {CHAVE: {
        "controle": CONTROLE, "teclas": {"28": "cross"}}}}).acionadores)
    ponte = gp.PonteDosAcionadores(raiz=sem_permissao["mesa"].sys, relogio=lambda: 0.0)

    ponte.andar(declarados, lambda: False)
    assert sem_permissao["pedidos"] == [("/dev/input/event3", CHAVE)]
    (dispositivo,) = sem_permissao["abertos"]
    assert not dispositivo.fechado

    ponte.andar({}, lambda: False)
    assert dispositivo.fechado


def test_o_recusado_nao_se_pede_ao_broker_a_cada_procura(sem_permissao: dict[str, Any]) -> None:
    sem_permissao["serve"] = False
    declarados = dict(maquina.MaquinaConfig.model_validate({"acionadores": {CHAVE: {
        "controle": CONTROLE, "teclas": {"28": "cross"}}}}).acionadores)
    relogio = {"t": 0.0}
    ponte = gp.PonteDosAcionadores(raiz=sem_permissao["mesa"].sys, relogio=lambda: relogio["t"])

    passo = gp.PROCURAR_O_ACIONADOR_A_CADA_S
    hora = 3600.0
    while relogio["t"] < hora:
        ponte.andar(declarados, lambda: False)
        relogio["t"] += passo
    pedidos = len(sem_permissao["pedidos"])
    assert 1 < pedidos <= 7 + hora / gp.REPEDIR_O_RECUSADO_ATE_S, pedidos
    assert all(p == ("/dev/input/event3", CHAVE) for p in sem_permissao["pedidos"])

    mesa = sem_permissao["mesa"]
    (mesa.sys / "event3").unlink()
    mesa.no("event7")
    ponte.andar(declarados, lambda: False)
    assert sem_permissao["pedidos"][pedidos:] == [("/dev/input/event7", CHAVE)]
    ponte.parar()


def test_a_frase_manda_ao_doctor_e_a_grupo_nenhum() -> None:
    frase = maquina.FRASE_SEM_PERMISSAO_DE_LER
    assert "doctor" in frase
    assert "grupo" not in frase and "usermod" not in frase and "sudo" not in frase


def _declaracao() -> dict[str, Any]:
    return dict(maquina.MaquinaConfig.model_validate({"acionadores": {CHAVE: {
        "nome": NOME_I10, "controle": CONTROLE, "teclas": {"28": "cross"}}}}).acionadores)


def test_sem_declaracao_o_doctor_da_info_e_nao_abre_nada(tmp_path: Path) -> None:
    mesa = _Mesa(tmp_path)
    mesa.no("event5", nome="Teclado da casa")

    def abrir(evento: str) -> Any:
        raise AssertionError(f"sem declaração, abriu {evento}")

    linha = system_check.permissao_de_ler_a_entrada(raiz=str(mesa.sys), abrir=abrir,
                                                     declarados={})

    assert linha == ("[INFO]", system_check.LINHA_SEM_ACIONADOR_DECLARADO)
    assert cmd_doctor._gravidade_das_linhas([linha]) == 0


def test_o_doctor_sem_declaracao_no_disco_sai_com_zero() -> None:
    assert cmd_doctor._print_bloco_entrada() == 0


def test_o_declarado_que_recusa_da_warn_com_o_que_conferir(tmp_path: Path) -> None:
    mesa = _Mesa(tmp_path)
    mesa.no("event3")
    mesa.no("event5", nome="Teclado da casa")
    abertos: list[str] = []

    def abrir(evento: str) -> Any:
        abertos.append(evento)
        raise maquina.SemPermissaoDeLerError(13, maquina.FRASE_SEM_PERMISSAO_DE_LER, evento)

    tag, mensagem = system_check.permissao_de_ler_a_entrada(
        raiz=str(mesa.sys), abrir=abrir, declarados=_declaracao())

    assert tag == "[WARN]"
    assert NOME_I10 in mensagem and system_check.LINHA_ACIONADOR_RECUSADO in mensagem
    assert "doctor" not in mensagem, "dentro do doctor, a linha não manda rodar o doctor"
    assert abertos == ["event3"], "só o declarado se mede"
    assert cmd_doctor._gravidade_das_linhas([(tag, mensagem)]) > 0


def test_o_declarado_que_abre_da_ok_e_fecha_na_hora(tmp_path: Path) -> None:
    mesa = _Mesa(tmp_path)
    mesa.no("event3")
    fechados: list[bool] = []

    def abrir(_evento: str) -> Any:
        return SimpleNamespace(close=lambda: fechados.append(True))

    linha = system_check.permissao_de_ler_a_entrada(
        raiz=str(mesa.sys), abrir=abrir, declarados=_declaracao())

    assert linha == ("[ OK ]", system_check.LINHA_LE_A_ENTRADA)
    assert fechados == [True], "o doctor nunca segura o aparelho aberto"


def test_o_declarado_fora_da_porta_da_info(tmp_path: Path) -> None:
    mesa = _Mesa(tmp_path)
    mesa.no("event5", nome="Teclado da casa")

    linha = system_check.permissao_de_ler_a_entrada(
        raiz=str(mesa.sys), abrir=_recusar, declarados=_declaracao())

    assert linha == ("[INFO]", system_check.LINHA_ACIONADOR_FORA)


ESPERA_S = troca.ESPERA_SEM_JOGO_S


GRAVA_AS_ESCOLHAS = '"--format=${FORMAT:-native}" "$@"'


def _git(pasta: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(pasta), *args], capture_output=True, text=True, check=True,
    ).stdout.strip()


def _a_linha_do_install(trecho: str) -> str:
    return next(
        linha for linha in (RAIZ / "install.sh").read_text(encoding="utf-8").splitlines()
        if trecho in linha
    )


class Tempo:
    def __init__(self) -> None:
        self.agora = 0.0

    def __call__(self) -> float:
        return self.agora

    def dormir(self, segundos: float) -> None:
        self.agora += segundos


class Casa:
    def __init__(self, base: Path, chave: Path) -> None:
        self.base = base
        self.livro = base / "livro-do-install"
        self.livro_do_sudo = base / "livro-do-sudo"
        self.quebra = base / "o-install-quebra"
        self.pulou = base / "o-install-pulou-o-root"
        self.dorme = base / "o-install-dorme"
        self.neto = base / "neto-do-install"
        self.fim = base / "o-trap-do-install-rodou"
        self.teimoso = base / "o-install-ignora-o-sigterm"
        self.ambiente = base / "ambiente-do-install"
        self.autor = base / "autor"
        self.autor.mkdir()
        subprocess.run(["git", "init", "-q", "-b", "dev", str(self.autor)], check=True)
        gravar_a_lista(self.autor, chave)
        self.inicio = self.publicar("README.md")
        instalador = self.autor / "install.sh"
        instalador.write_text(
            "#!/bin/bash\n"
            f"{_a_linha_do_install(va.MARCA_DO_INSTALL)}\n"
            f'printf \'%s\\n\' "$*" >> {self.livro}\n'
            f'printf \'%s|%s\\n\' "${{VIRTUAL_ENV:-}}" "$PATH" > {self.ambiente}\n'
            "echo 'a saída do install'\n"
            f"if [ -e {self.pulou} ]; then\n"
            '  mkdir -p "${XDG_STATE_HOME}/hefesto-dualsense4unix"\n'
            "  printf '%s\\n' 'sudo recusado — passo pulado' "
            '> "${XDG_STATE_HOME}/hefesto-dualsense4unix/install-pulou-root"\n'
            "fi\n"
            f"[ ! -e {self.quebra} ] || exit 7\n"
            f"[ ! -e {self.teimoso} ] || trap '' TERM\n"
            f"if [ -e {self.dorme} ]; then\n"
            f"  trap 'touch {self.fim}' EXIT\n"
            f"  sleep 60 & echo $! > {self.neto}; wait\n"
            "fi\n"
            "DRY_RUN=0\n"
            "FORMAT=native\n"
            f"{_a_linha_do_install(va.ANOTACAO_DO_INSTALL)}\n"
            f"{_a_linha_do_install(GRAVA_AS_ESCOLHAS)}\n",
            encoding="utf-8")
        instalador.chmod(0o755)
        self.commitar("install.sh")
        self.clone = base / "clone"
        subprocess.run(["git", "clone", "-q", "-b", "dev", str(self.autor), str(self.clone)],
                       check=True, capture_output=True)

    def commitar(self, caminho: str) -> str:
        _git(self.autor, "add", caminho)
        _git(self.autor, "commit", "-q", "-m", f"muda {caminho}")
        return _git(self.autor, "rev-parse", "HEAD")

    def publicar(self, caminho: str) -> str:
        arquivo = self.autor / caminho
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(f"{caminho}\n", encoding="utf-8")
        return self.commitar(caminho)

    def avancar(self, caminho: str = "scripts/novo.sh") -> str:
        alvo = self.publicar(caminho)
        _git(self.clone, "fetch", "-q", "origin", "dev")
        return alvo

    def anotar(self, *linhas: str) -> None:
        self.nota.write_text("".join(f"{linha}\n" for linha in linhas), encoding="utf-8")

    def install_a_mao_em_curso(self) -> subprocess.Popen[bytes]:
        self.dorme.touch()
        processo = subprocess.Popen([self.clone / "install.sh"], cwd=self.clone,
                                    start_new_session=True)
        marca = Path(os.environ["XDG_RUNTIME_DIR"]) / "hefesto-dualsense4unix" / va.MARCA_DO_INSTALL
        for _ in range(250):
            if marca.exists() and self.neto.exists():
                return processo
            time.sleep(0.02)
        raise AssertionError("o install de mentira não anotou o PID")

    def instalar_a_mao(self, *flags: str) -> None:
        subprocess.run([self.clone / "install.sh", *flags], check=True, cwd=self.clone)

    @property
    def nota(self) -> Path:
        return state_dir(ensure=True) / va.ANOTACAO_DO_INSTALL

    def rodadas(self) -> list[str]:
        return self.livro.read_text(encoding="utf-8").splitlines() if self.livro.exists() else []

    def chamadas_do_sudo(self) -> list[str]:
        if not self.livro_do_sudo.exists():
            return []
        return self.livro_do_sudo.read_text(encoding="utf-8").splitlines()


def _sudo_de_mentira(casa: Casa, bin_: Path, *, aceita: str) -> None:
    bin_.mkdir(exist_ok=True)
    binario = bin_ / "sudo"
    binario.write_text(
        "#!/bin/bash\n"
        f'printf \'%s\\n\' "$*" >> {casa.livro_do_sudo}\n'
        f'case "$*" in {aceita}) exit 0 ;; esac\n'
        "exit 1\n", encoding="utf-8")
    binario.chmod(0o755)


@pytest.fixture
def casa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Casa:
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_AUTHOR_NAME", "t")
    monkeypatch.setenv("GIT_AUTHOR_EMAIL", "t@t.t")
    monkeypatch.setenv("GIT_COMMITTER_NAME", "t")
    monkeypatch.setenv("GIT_COMMITTER_EMAIL", "t@t.t")
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "estado"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    monkeypatch.delenv("SUDO_ASKPASS", raising=False)
    (tmp_path / "run").mkdir()
    casa_ = Casa(tmp_path, assinar_todo_commit(tmp_path, monkeypatch))
    _sudo_de_mentira(casa_, tmp_path / "bin", aceita="'-n true'")
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:{os.environ['PATH']}")
    return casa_


def _sem_jogo() -> bool:
    return False


def _rodar_a_vigia(
    casa: Casa,
    jogo_aberto: Callable[[], bool] = _sem_jogo,
    tempo: Tempo | None = None,
    prazo_s: float | None = None,
) -> Tempo:
    tempo = tempo or Tempo()
    assert va.esperar_e_instalar(
        casa.clone, jogo_aberto=jogo_aberto, relogio=tempo, dormir=tempo.dormir, prazo_s=prazo_s,
    ) == 0
    return tempo


def _fechar_a_janela(casa: Casa, alvo: str) -> bool:
    pedidos: list[Any] = []

    def _instalar(_raiz: Path) -> None:
        _rodar_a_vigia(casa)

    avancou = va.aplicar(casa.clone, alvo, jogo_aberto=_sem_jogo, disparar=pedidos.append,
                         instalar=_instalar)
    assert pedidos == []
    return avancou


def test_a_faixa_que_pede_install_roda_uma_vez_so_e_a_nota_sai(casa: Casa) -> None:
    alvo = casa.avancar()
    assert _fechar_a_janela(casa, alvo)
    assert _git(casa.clone, "rev-parse", "HEAD") == alvo
    assert casa.rodadas() == ["--yes"]
    assert not casa.nota.exists()
    _rodar_a_vigia(casa)
    assert casa.rodadas() == ["--yes"], "a segunda vigia rodou o install de novo"


def test_duas_vigias_ao_mesmo_tempo_rodam_o_install_uma_vez_so(casa: Casa) -> None:
    casa.anotar("a..b")
    trava = va._a_trava_do_install()
    assert trava is not None
    try:
        _rodar_a_vigia(casa)
    finally:
        os.close(trava)
    assert casa.rodadas() == []
    assert casa.nota.exists()


def test_o_jogo_aberto_espera_e_o_install_roda_depois_de_fechado_de_vez(casa: Casa) -> None:
    casa.anotar("a..b")
    tempo = Tempo()
    fecha_em = 60.0
    quando: list[float] = []

    def _rodar(raiz: Path) -> str:
        quando.append(tempo.agora)
        return va._rodar_o_install(raiz)

    assert va.esperar_e_instalar(
        casa.clone, jogo_aberto=lambda: tempo.agora < fecha_em, rodar=_rodar, relogio=tempo,
        dormir=tempo.dormir,
    ) == 0
    assert len(quando) == 1 and quando[0] >= fecha_em + ESPERA_S
    assert casa.rodadas() == ["--yes"]


def test_o_jogo_que_nao_fecha_nao_roda_e_a_faixa_fica_sem_motivo(casa: Casa) -> None:
    casa.anotar("a..b")
    _rodar_a_vigia(casa, jogo_aberto=lambda: True, prazo_s=120.0)
    assert casa.rodadas() == []
    assert casa.nota.read_text(encoding="utf-8") == "a..b\n"
    assert va.pendencia_do_install() is None


def test_a_pergunta_do_jogo_se_repete_na_hora_de_rodar(casa: Casa) -> None:
    casa.anotar("a..b")
    tempo = Tempo()
    perguntas_depois_da_espera: list[float] = []

    def _jogo_que_abre_na_ultima_hora() -> bool:
        if tempo.agora < ESPERA_S:
            return False
        perguntas_depois_da_espera.append(tempo.agora)
        return len(perguntas_depois_da_espera) > 1

    _rodar_a_vigia(casa, jogo_aberto=_jogo_que_abre_na_ultima_hora, tempo=tempo, prazo_s=30.0)
    assert perguntas_depois_da_espera[:2] == [ESPERA_S, ESPERA_S]
    assert casa.rodadas() == []


def test_o_jogo_da_ultima_hora_recomeca_a_espera_e_o_install_roda_depois(casa: Casa) -> None:
    casa.anotar("a..b")
    tempo = Tempo()
    respostas = iter([False] * int(ESPERA_S / troca.PASSO_DA_VIGIA_S + 1) + [True])

    _rodar_a_vigia(casa, jogo_aberto=lambda: next(respostas, False), tempo=tempo)
    assert casa.rodadas() == ["--yes"]
    assert tempo.agora >= 2 * ESPERA_S


@pytest.mark.parametrize("gesto", ["voo", "suja", "ramo", "parado"])
def test_a_guarda_fechada_nao_roda_e_a_faixa_fica(casa: Casa, gesto: str) -> None:
    casa.anotar("a..b")
    if gesto == "voo":
        _git(casa.clone, "worktree", "add", "-q", "-b", "voo/um-conjunto",
             str(casa.base / "voo" / "um-conjunto"), "dev")
        (casa.clone / ".git" / va.MARCA_DE_VOO).write_text("um-conjunto\n", encoding="utf-8")
    elif gesto == "suja":
        (casa.clone / "README.md").write_text("trabalho\n", encoding="utf-8")
    elif gesto == "ramo":
        _git(casa.clone, "checkout", "-q", "-b", "trabalho")
    else:
        lembrar_o_parar(True)
    _rodar_a_vigia(casa)
    assert casa.rodadas() == []
    assert casa.nota.read_text(encoding="utf-8") == "a..b\n"
    assert va.pendencia_do_install() is None


def test_a_falha_deixa_a_nota_com_o_motivo_e_a_faixa(casa: Casa) -> None:
    casa.quebra.touch()
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    assert casa.nota.read_text(encoding="utf-8") == "a..b\nmotivo: o install saiu com o código 7\n"
    linha = va.pendencia_do_install()
    assert linha is not None and linha[0] == "[WARN]"
    assert "o install saiu com o código 7" in linha[1]


def test_o_install_que_nao_abre_deixa_o_motivo(casa: Casa) -> None:
    _git(casa.clone, "rm", "-q", "install.sh")
    _git(casa.clone, "commit", "-q", "-m", "sem o instalador")
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    assert "o install não abriu" in casa.nota.read_text(encoding="utf-8")


def _o_neto_morreu(casa: Casa) -> None:
    neto = int(casa.neto.read_text(encoding="utf-8"))
    for _ in range(100):
        if not Path(f"/proc/{neto}").exists():
            return
        time.sleep(0.02)
    raise AssertionError("o neto do install passou do teto")


def test_o_install_que_passa_do_teto_morre_com_os_filhos_e_deixa_o_motivo(
    casa: Casa, monkeypatch: pytest.MonkeyPatch,
) -> None:
    casa.dorme.touch()
    casa.anotar("a..b")
    monkeypatch.setattr(va, "TETO_DO_INSTALL_S", 0.4)
    monkeypatch.setattr(va, "FOLGA_DO_FIM_DO_INSTALL_S", 3.0)
    _rodar_a_vigia(casa)
    assert "passou de" in casa.nota.read_text(encoding="utf-8")
    _o_neto_morreu(casa)
    assert casa.fim.exists(), "sem o trap do install, a Steam fechada não reabre"


def test_o_install_que_ignora_o_sigterm_morre_no_fim_da_folga(
    casa: Casa, monkeypatch: pytest.MonkeyPatch,
) -> None:
    casa.dorme.touch()
    casa.teimoso.touch()
    casa.anotar("a..b")
    monkeypatch.setattr(va, "TETO_DO_INSTALL_S", 0.4)
    monkeypatch.setattr(va, "FOLGA_DO_FIM_DO_INSTALL_S", 0.4)
    _rodar_a_vigia(casa)
    assert "passou de" in casa.nota.read_text(encoding="utf-8")
    _o_neto_morreu(casa)


def test_sem_autorizacao_a_parte_do_usuario_roda_e_a_do_sistema_fica_pendente(
    casa: Casa, tmp_path: Path,
) -> None:
    _sudo_de_mentira(casa, tmp_path / "bin", aceita="nunca")
    casa.pulou.touch()
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    assert casa.rodadas() == ["--yes"]
    assert casa.chamadas_do_sudo() == []
    assert casa.nota.read_text(encoding="utf-8") == f"a..b\nmotivo: {va.SEM_AUTORIZACAO}\n"
    linha = va.pendencia_do_install()
    assert linha is not None and va.SEM_AUTORIZACAO in linha[1]


def test_o_install_que_falhou_diz_o_erro_real_mesmo_sem_autorizacao(
    casa: Casa, tmp_path: Path,
) -> None:
    _sudo_de_mentira(casa, tmp_path / "bin", aceita="nunca")
    casa.pulou.touch()
    casa.quebra.touch()
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    texto = casa.nota.read_text(encoding="utf-8")
    assert texto == "a..b\nmotivo: o install saiu com o código 7\n", texto
    assert va.SEM_AUTORIZACAO not in texto


def test_o_install_sem_passo_de_root_pulado_nao_deixa_nota_sem_autorizacao(
    casa: Casa, tmp_path: Path,
) -> None:
    _sudo_de_mentira(casa, tmp_path / "bin", aceita="nunca")
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    assert casa.rodadas() == ["--yes"]
    assert not casa.nota.exists()
    assert va.pendencia_do_install() is None


def test_o_pulo_de_um_install_antigo_nao_vale_para_o_install_de_agora(casa: Casa) -> None:
    velho = state_dir(ensure=True) / va.PULOS_DE_ROOT_DO_INSTALL
    velho.write_text("sudo recusado — passo de ontem\n", encoding="utf-8")
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    assert not casa.nota.exists()


def _o_install_de_verdade(corpo: str, home: Path, *, ensaio: bool = False) -> str:
    fonte = (RAIZ / "install.sh").read_text(encoding="utf-8")
    inicio = fonte.index("_PULOS_DE_ROOT=\"\"\n_PULOS_COMECARAM=0")
    fim = fonte.index("die()", inicio)
    comeco = fonte.index('if [[ "${DRY_RUN:-0}" -eq 0 ]]; then\n    _PULOS_DE_ROOT=')
    fim_do_comeco = fonte.index("\nfi\n", comeco) + 4
    final = next(
        linha for linha in fonte.splitlines()
        if linha.startswith('[[ -z "${_PULOS_DE_ROOT:-}"'))
    roteiro = (f"DRY_RUN={1 if ensaio else 0}\n{fonte[inicio:fim]}\n{fonte[comeco:fim_do_comeco]}\n"
               f"{corpo}\n{final}\n")
    ambiente = {"PATH": os.environ["PATH"], "HOME": str(home),
                "XDG_STATE_HOME": str(home / "estado")}
    return subprocess.run(["bash", "-c", roteiro], env=ambiente, capture_output=True, text=True,
                          check=True, timeout=20).stdout


def _os_pulos(home: Path) -> Path:
    return home / "estado" / "hefesto-dualsense4unix" / va.PULOS_DE_ROOT_DO_INSTALL


@pytest.mark.parametrize("aviso", [
    "sudo recusado — passo do portal da casa pulado (re-execute ./install.sh)",
    "sudo ausente — não consigo instalar pacote",
    "sudo indisponível/recusado — a economia de energia do Wi-Fi NÃO foi desligada; re-execute:",
    "sem o comando sudo: config do BlueZ e modprobe.d do btusb NÃO aplicados",
])
def test_o_install_grava_cada_passo_de_root_que_pulou(tmp_path: Path, aviso: str) -> None:
    _o_install_de_verdade(f'warn "{aviso}"\nwarn "um aviso qualquer"', tmp_path)
    assert _os_pulos(tmp_path).read_text(encoding="utf-8") == f"{aviso}\n"


def test_o_install_que_nao_pulou_nada_nao_deixa_o_arquivo(tmp_path: Path) -> None:
    _o_install_de_verdade('warn "o apt não leu a fonte — rode: sudo apt update"', tmp_path)
    assert not _os_pulos(tmp_path).exists()


def test_o_install_sem_pulo_apaga_o_arquivo_do_install_anterior(tmp_path: Path) -> None:
    _os_pulos(tmp_path).parent.mkdir(parents=True)
    _os_pulos(tmp_path).write_text("sudo recusado — passo de ontem\n", encoding="utf-8")
    _o_install_de_verdade('warn "um aviso qualquer"', tmp_path)
    assert not _os_pulos(tmp_path).exists()


def test_o_install_que_pulou_troca_o_arquivo_do_install_anterior(tmp_path: Path) -> None:
    _os_pulos(tmp_path).parent.mkdir(parents=True)
    _os_pulos(tmp_path).write_text("sudo recusado — passo de ontem\n", encoding="utf-8")
    _o_install_de_verdade('warn "sudo recusado — passo de hoje"', tmp_path)
    assert _os_pulos(tmp_path).read_text(encoding="utf-8") == "sudo recusado — passo de hoje\n"


def test_o_ensaio_nao_escreve_o_arquivo_dos_pulos(tmp_path: Path) -> None:
    _o_install_de_verdade('warn "sudo recusado — passo pulado"', tmp_path, ensaio=True)
    assert not (tmp_path / "estado").exists()


@pytest.mark.parametrize("aviso", [
    "sudo recusado — o modo desempenho pulado (re-execute ./install.sh --desempenho)",
    "sem root agora — a tabela de conectores da BIOS não foi lida (re-execute ./install.sh)",
])
def test_o_aviso_de_cada_porta_de_root_vira_pulo_gravado(tmp_path: Path, aviso: str) -> None:
    _o_install_de_verdade(f'warn "{aviso}"', tmp_path)
    assert _os_pulos(tmp_path).read_text(encoding="utf-8") == f"{aviso}\n"


TRES_PASSOS = ('SECONDS=0\nstep "1/11" "verificando"\nSECONDS=3\nstep "2/11" "o Python"\n'
               'SECONDS=40\n_anotar_o_tempo_do_passo "[doctor] conferência final"\n'
               'SECONDS=45\n_fechar_o_tempo_dos_passos\nstep "11d" "depois do fim"\n')


def _o_tempo(home: Path) -> Path:
    return home / "estado" / "hefesto-dualsense4unix" / "install-tempo-por-passo.tsv"


def _os_passos_medidos(home: Path) -> list[tuple[int, str]]:
    return [(int(s), passo) for s, passo in (
        linha.split("\t") for linha in _o_tempo(home).read_text(encoding="utf-8").splitlines())]


def test_o_install_grava_quanto_tempo_cada_passo_levou_sem_mudar_a_saida(tmp_path: Path) -> None:
    saida = _o_install_de_verdade(TRES_PASSOS, tmp_path)
    medidos = _os_passos_medidos(tmp_path)
    assert [p for _, p in medidos] == [
        "[1/11] verificando", "[2/11] o Python", "[doctor] conferência final"]
    assert all(abs(s - e) <= 1 for (s, _), e in zip(medidos, (3, 37, 5), strict=True))
    assert saida == "\n[1/11] verificando\n\n[2/11] o Python\n\n[11d] depois do fim\n"


def test_o_install_novo_troca_a_medida_do_anterior(tmp_path: Path) -> None:
    _o_tempo(tmp_path).parent.mkdir(parents=True)
    _o_tempo(tmp_path).write_text("999\t[3f-bis] de ontem\n", encoding="utf-8")
    _o_install_de_verdade('step "1/11" "hoje"\n_fechar_o_tempo_dos_passos', tmp_path)
    assert [p for _, p in _os_passos_medidos(tmp_path)] == ["[1/11] hoje"]


def test_o_ensaio_nao_grava_a_medida(tmp_path: Path) -> None:
    _o_install_de_verdade(TRES_PASSOS, tmp_path, ensaio=True)
    assert not (tmp_path / "estado").exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="o root escreve no arquivo sem permissão")
@pytest.mark.parametrize("quebra", ["estado-e-arquivo", "trava-no-meio"])
def test_o_estado_que_nao_se_escreve_nao_derruba_o_install(tmp_path: Path, quebra: str) -> None:
    if quebra == "estado-e-arquivo":
        (tmp_path / "estado").write_text("", encoding="utf-8")
    passos = TRES_PASSOS.replace(
        'SECONDS=3\n', 'SECONDS=3\nchmod a-w "${_TEMPO_DOS_PASSOS}"\n' if quebra == "trava-no-meio" else 'SECONDS=3\n')
    saida = _o_install_de_verdade(f"exec 2>&1\nset -euo pipefail\n{passos}echo seguiu", tmp_path)
    assert saida == "\n[1/11] verificando\n\n[2/11] o Python\n\n[11d] depois do fim\nseguiu\n"


@pytest.mark.skipif(os.geteuid() == 0, reason="o root escreve no arquivo sem permissão")
@pytest.mark.parametrize("quebra", ["pasta-sem-escrita", "trava-no-meio"])
def test_o_pulo_que_nao_se_escreve_nao_suja_a_tela(tmp_path: Path, quebra: str) -> None:
    pasta = tmp_path / "estado" / "hefesto-dualsense4unix"
    pasta.mkdir(parents=True)
    trava = 'chmod a-w "${_PULOS_DE_ROOT}"\n' if quebra == "trava-no-meio" else ""
    if quebra == "pasta-sem-escrita":
        pasta.chmod(0o500)
    try:
        saida = _o_install_de_verdade(
            f'exec 2>&1\nset -euo pipefail\n_TEMPO_DOS_PASSOS=""\nwarn "sudo recusado — um"\n{trava}'
            'warn "sudo recusado — dois"\necho seguiu', tmp_path)
    finally:
        pasta.chmod(0o700)
    assert saida == "      aviso: sudo recusado — um\n      aviso: sudo recusado — dois\nseguiu\n"


def test_todo_fim_do_install_fecha_a_medida_do_ultimo_passo() -> None:
    fonte = (RAIZ / "install.sh").read_text(encoding="utf-8")
    finais = [i for i in range(len(fonte)) if fonte.startswith(" Hefesto - DualSense4Unix instalado", i)]
    assert len(finais) == 2
    for fim in finais:
        trecho = fonte[fonte.rindex("exit 0", 0, fim):fim]
        assert "_fechar_o_tempo_dos_passos" in trecho
    doctor = fonte.index('if [[ "${RUN_DOCTOR}" -eq 1 ]]; then')
    assert fonte[doctor:fonte.index("\n", fonte.index("\n", doctor) + 1)].endswith(
        '_anotar_o_tempo_do_passo "[doctor] conferência final"')


@pytest.mark.skipif(os.geteuid() == 0, reason="o install de root sai antes de pedir sudo")
def test_o_askpass_do_sudo_conf_vale_sem_a_variavel(
    casa: Casa, tmp_path: Path,
) -> None:
    _sudo_de_mentira(casa, tmp_path / "bin", aceita="'-A -v'")
    fonte = (RAIZ / "install.sh").read_text(encoding="utf-8")
    inicio = fonte.index("acquire_sudo() {")
    fim = fonte.index("_cleanup_sudo_keepalive() {", inicio)
    roteiro = ("DRY_RUN=0\n_NEEDS_SUDO=1\n_start_sudo_keepalive() { echo KEEPALIVE; }\n"
               "warn() { echo \"AVISO $*\"; }\n"
               f"{fonte[inicio:fim]}\nacquire_sudo\n")
    ambiente = {"PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"}
    feito = subprocess.run(["bash", "-c", roteiro], env=ambiente, capture_output=True, text=True,
                           timeout=20, check=True, stdin=subprocess.DEVNULL)
    assert feito.stdout.strip() == "KEEPALIVE", feito.stdout
    assert casa.chamadas_do_sudo() == ["-n true", "-A -v"]


def test_o_install_nunca_leva_sudo_na_frente_nem_recebe_senha(casa: Casa) -> None:
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    assert casa.rodadas() == ["--yes"]
    assert casa.chamadas_do_sudo() == []
    fonte = (RAIZ / "src/hefesto_dualsense4unix/app/actions/versao_ao_abrir.py").read_text(
        encoding="utf-8")
    assert '"-S"' not in fonte


def test_o_install_nao_herda_o_interpretador_da_janela(
    casa: Casa, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("VIRTUAL_ENV", "/um/venv")
    monkeypatch.setenv("PATH", f"{casa.base / 'bin'}:/um/venv/bin:{os.environ['PATH']}")
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    virtual, _, caminho = casa.ambiente.read_text(encoding="utf-8").partition("|")
    assert virtual == ""
    assert "/um/venv/bin" not in caminho.split(":")


def test_a_saida_do_install_fica_no_registro_do_state(casa: Casa, tmp_path: Path) -> None:
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    registro = state_dir() / va.REGISTRO_DO_INSTALL
    assert "a saída do install" in registro.read_text(encoding="utf-8")
    assert state_dir().is_relative_to(tmp_path)


def test_a_faixa_nova_tenta_de_novo_e_o_motivo_velho_nao_fica(casa: Casa) -> None:
    casa.quebra.touch()
    assert _fechar_a_janela(casa, casa.avancar())
    assert "motivo:" in casa.nota.read_text(encoding="utf-8")
    casa.quebra.unlink()
    assert _fechar_a_janela(casa, casa.avancar("scripts/outro.sh"))
    assert casa.rodadas() == ["--yes", "--yes"]
    assert not casa.nota.exists()


def test_a_faixa_nova_que_nao_chegou_a_rodar_nao_fica_presa_no_motivo_velho(casa: Casa) -> None:
    casa.anotar("a..b", f"motivo: {va.SEM_AUTORIZACAO}")
    alvo = casa.avancar()
    assert va.aplicar(casa.clone, alvo, jogo_aberto=_sem_jogo, disparar=lambda _i: None,
                      instalar=lambda _r: None)
    assert va.pendencia_do_install() is None
    assert "motivo:" not in casa.nota.read_text(encoding="utf-8")
    soltos: list[Path] = []
    assert va.retomar_o_install(casa.clone, instalar=soltos.append)
    assert soltos == [casa.clone]


def test_a_vigia_que_acha_o_motivo_velho_deixa_um_motivo_so(casa: Casa) -> None:
    casa.anotar("a..b", "motivo: o install saiu com o código 7")
    casa.quebra.touch()
    _rodar_a_vigia(casa)
    assert casa.nota.read_text(encoding="utf-8").splitlines() == [
        "a..b", "motivo: o install saiu com o código 7"]


def test_a_nota_vazia_nao_e_fila(casa: Casa) -> None:
    casa.nota.write_text("", encoding="utf-8")
    soltos: list[Path] = []
    assert not va.retomar_o_install(casa.clone, instalar=soltos.append)
    _rodar_a_vigia(casa)
    assert soltos == [] and casa.rodadas() == []


def test_o_install_do_fecho_repete_as_escolhas_do_ultimo_install(casa: Casa) -> None:
    casa.instalar_a_mao("--yes", "--keep-steam-input", "--no-systemd")
    assert _fechar_a_janela(casa, casa.avancar())
    assert casa.rodadas()[-1] == "--yes --format=native --keep-steam-input --no-systemd"
    assert _fechar_a_janela(casa, casa.avancar("scripts/outro.sh"))
    assert casa.rodadas()[-1] == casa.rodadas()[-2]


def test_o_install_que_quebra_nao_troca_as_escolhas(casa: Casa) -> None:
    casa.instalar_a_mao("--keep-steam-input")
    casa.quebra.touch()
    with pytest.raises(subprocess.CalledProcessError):
        casa.instalar_a_mao("--no-udev")
    casa.quebra.unlink()
    assert _fechar_a_janela(casa, casa.avancar())
    assert casa.rodadas()[-1] == "--yes --format=native --keep-steam-input"


def test_a_janela_que_voltou_nao_fecha_no_install_e_o_proximo_fecho_retoma(
    casa: Casa, monkeypatch: pytest.MonkeyPatch,
) -> None:
    casa.anotar("a..b")
    monkeypatch.setattr(recarga, "janelas_abertas", lambda: [4242])
    _rodar_a_vigia(casa)
    assert casa.rodadas() == []
    assert casa.nota.read_text(encoding="utf-8") == "a..b\n"
    monkeypatch.setattr(recarga, "janelas_abertas", list)
    soltos: list[Path] = []
    assert va.retomar_o_install(casa.clone, instalar=soltos.append)
    _rodar_a_vigia(casa)
    assert casa.rodadas() == ["--yes"]


def test_o_install_a_mao_em_curso_nao_ganha_um_segundo_nem_o_avanco_da_arvore(casa: Casa) -> None:
    casa.anotar("a..b")
    alvo = casa.avancar()
    processo = casa.install_a_mao_em_curso()
    try:
        _rodar_a_vigia(casa)
        assert casa.rodadas() == [""]
        assert not va.aplicar(casa.clone, alvo, jogo_aberto=_sem_jogo,
                              disparar=lambda _i: None, instalar=lambda _r: None)
        assert _git(casa.clone, "rev-parse", "HEAD") != alvo
    finally:
        os.killpg(processo.pid, signal.SIGKILL)
        processo.wait()
    casa.dorme.unlink()
    assert not va._install_de_fora()
    _rodar_a_vigia(casa)
    assert casa.rodadas() == ["", "--yes"]


def test_a_segunda_falha_guarda_as_duas_faixas_e_um_motivo_so(casa: Casa) -> None:
    casa.quebra.touch()
    assert _fechar_a_janela(casa, casa.avancar())
    assert _fechar_a_janela(casa, casa.avancar("scripts/outro.sh"))
    linhas = casa.nota.read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 3
    assert [linha.startswith("motivo:") for linha in linhas] == [False, False, True]


def test_com_install_em_curso_a_janela_nao_avanca(casa: Casa) -> None:
    alvo = casa.avancar()
    topo = _git(casa.clone, "rev-parse", "HEAD")
    trava = va._a_trava_do_install()
    assert trava is not None
    try:
        assert not _fechar_a_janela(casa, alvo)
    finally:
        os.close(trava)
    assert _git(casa.clone, "rev-parse", "HEAD") == topo


def test_a_nota_sem_motivo_volta_no_fecho_da_janela(casa: Casa) -> None:
    casa.anotar("a..b")
    pedidos: list[Path] = []
    assert va.retomar_o_install(casa.clone, instalar=pedidos.append)
    assert pedidos == [casa.clone]


def test_a_nota_com_motivo_nao_volta_a_cada_fecho(casa: Casa) -> None:
    casa.anotar("a..b", "motivo: o install saiu com o código 7")
    pedidos: list[Path] = []
    assert not va.retomar_o_install(casa.clone, instalar=pedidos.append)
    assert pedidos == []


def test_sem_nota_ou_com_a_guarda_fechada_o_fecho_nao_solta_nada(casa: Casa) -> None:
    pedidos: list[Path] = []
    assert not va.retomar_o_install(casa.clone, instalar=pedidos.append)
    casa.anotar("a..b")
    (casa.clone / "README.md").write_text("trabalho\n", encoding="utf-8")
    assert not va.retomar_o_install(casa.clone, instalar=pedidos.append)
    assert pedidos == []


def _o_fim_da_janela(casa: Casa, monkeypatch: pytest.MonkeyPatch, alvo: str | None) -> list[str]:
    fins: list[Callable[[], None]] = []
    abertos: list[str] = []

    def _abrir(argv: Any, **_k: Any) -> None:
        abertos.append(argv[-1])

    monkeypatch.setattr(va.atexit, "register", fins.append)
    monkeypatch.setattr(va, "_a_suite_esta_rodando", lambda: False)
    monkeypatch.setattr(va, "baixar", lambda _r, **_k: alvo)
    monkeypatch.setattr(va, "_atualizacao_automatica", lambda: True)
    monkeypatch.setattr(troca, "_jogo_aberto", _sem_jogo)
    monkeypatch.setattr(fora, "abrir", _abrir)
    fio = va.baixar_ao_abrir(casa.clone)
    assert fio is not None
    fio.join(10)
    fins[0]()
    return abertos


def test_a_janela_que_fecha_sem_baixada_retoma_a_nota(
    casa: Casa, monkeypatch: pytest.MonkeyPatch,
) -> None:
    casa.anotar("a..b")
    assert _o_fim_da_janela(casa, monkeypatch, None) == [str(casa.clone)]


def test_a_janela_que_avanca_solta_o_install_uma_vez_so(
    casa: Casa, monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert _o_fim_da_janela(casa, monkeypatch, casa.avancar()) == [str(casa.clone)]


class _Abriu:
    def __init__(self) -> None:
        self.linhas: list[list[str]] = []

    def __call__(self, cmd: Any, _env: Any) -> subprocess.CompletedProcess[str]:
        self.linhas.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, "", "")


@pytest.mark.parametrize("herdaria", [None, "dentro do serviço hefesto-gui.service"])
def test_o_install_nasce_numa_unidade_propria_mesmo_com_a_janela_num_escopo_da_pessoa(
    casa: Casa, monkeypatch: pytest.MonkeyPatch, herdaria: str | None,
) -> None:
    abriu = _Abriu()
    monkeypatch.setattr(
        fora, "contexto_atual",
        lambda: fora.Contexto(gerenciador=True, herdaria=herdaria, oom_do_gerenciador=None))

    def _abrir(argv: Any, **kw: Any) -> Any:
        return fora.abrir(argv, executar=abriu, **kw)

    va.soltar_o_install(casa.clone, abrir=_abrir)
    assert len(abriu.linhas) == 1
    linha = abriu.linhas[0]
    assert linha[0] == "systemd-run"
    assert any(a.startswith("--unit=app-hefesto-install_ao_fechar-") for a in linha)
    assert linha[linha.index("--") + 1:][1:] == [
        "-m", va.MODULO, va.PEDIDO_DO_INSTALL, str(casa.clone)]


def test_sem_gerenciador_o_install_nasce_em_sessao_propria(
    casa: Casa, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pedidos: list[dict[str, Any]] = []

    def _popen(_argv: Any, **kw: Any) -> None:
        pedidos.append(kw)

    monkeypatch.setattr(
        fora, "contexto_atual",
        lambda: fora.Contexto(gerenciador=False, herdaria=None, oom_do_gerenciador=None))
    va.soltar_o_install(casa.clone, abrir=lambda argv, **kw: fora.abrir(argv, popen=_popen, **kw))
    assert [p["start_new_session"] for p in pedidos] == [True]


def test_a_suite_nunca_abre_o_install_de_verdade(
    casa: Casa, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def _explodir(*_a: Any, **_k: Any) -> None:
        raise AssertionError("a suíte abriu o install")

    monkeypatch.setattr(fora, "abrir", _explodir)
    va.soltar_o_install(casa.clone)


def test_a_linha_de_comando_da_vigia_chega_a_quem_espera(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pedidos: list[Path] = []
    monkeypatch.setattr(va, "esperar_e_instalar", lambda raiz: pedidos.append(raiz) or 0)
    assert va.main([va.PEDIDO_DO_INSTALL, str(tmp_path)]) == 0
    assert pedidos == [tmp_path]
    assert va.main([]) == 2


def _doctor_so_com_o_install(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    impressos: list[str] = []

    async def _sem_daemon() -> list[tuple[str, str]]:
        return []

    monkeypatch.setattr(cmd_doctor, "_find_doctor_sh", lambda: None)
    monkeypatch.setattr(cmd_doctor, "_avisar_ausente", lambda *_a: None)
    monkeypatch.setattr(cmd_doctor, "_daemon_checks", _sem_daemon)
    for bloco in ("_print_storm_block", "_print_bloco_perfis", "_print_bloco_contratos",
                  "_print_bloco_proton_fixado", "_print_bloco_entrada", "_print_bloco_janela_nativa", "_print_bloco_extensoes", "_print_bloco_steam_em_caixa",
                  "_print_bloco_receitas"):
        monkeypatch.setattr(cmd_doctor, bloco, lambda: 0)
    monkeypatch.setattr(cmd_doctor.console, "print", lambda texto="", **_k: impressos.append(texto))
    return impressos


def test_o_doctor_diz_o_motivo_e_avisa(casa: Casa, monkeypatch: pytest.MonkeyPatch) -> None:
    casa.anotar("a..b", f"motivo: {va.SEM_AUTORIZACAO}")
    impressos = _doctor_so_com_o_install(monkeypatch)
    with pytest.raises(typer.Exit) as saida:
        cmd_doctor.doctor_cmd()
    assert saida.value.exit_code == 1
    assert any(va.SEM_AUTORIZACAO in linha for linha in impressos)


def test_o_doctor_calado_sem_motivo(casa: Casa, monkeypatch: pytest.MonkeyPatch) -> None:
    casa.anotar("a..b")
    impressos = _doctor_so_com_o_install(monkeypatch)
    with pytest.raises(typer.Exit) as saida:
        cmd_doctor.doctor_cmd()
    assert saida.value.exit_code == 0
    assert not any("versão nova" in linha for linha in impressos)


def _exame_so_com_o_install(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, ...]]:
    monkeypatch.setattr(a09_sistema._exame, "storm_report", lambda **_k: [])
    monkeypatch.setattr(a09_sistema._exame, "controles_no_cabo", lambda _s: 0)
    monkeypatch.setattr(a09_sistema._daemon, "medir_guarda_do_steam_input", lambda: None)
    monkeypatch.setattr(a09_sistema, "_prontuario", lambda _p: None)
    monkeypatch.setattr(a09_sistema, "linha_do_som_do_sistema", lambda _s: None)
    monkeypatch.setattr(a09_sistema, "linha_da_sobreposicao_vulkan", lambda: None)
    monkeypatch.setattr(a09_sistema, "linhas_dos_perfis", lambda _p: [])
    linhas = a09_sistema._achados(None, False)
    assert linhas is not None
    return linhas


def test_a_aba_sistema_diz_o_motivo_no_tema_do_servico(
    casa: Casa, monkeypatch: pytest.MonkeyPatch,
) -> None:
    casa.anotar("a..b", f"motivo: {va.SEM_AUTORIZACAO}")
    linhas = _exame_so_com_o_install(monkeypatch)
    assert len(linhas) == 1
    selo, texto, tema = linhas[0]
    assert selo == "[WARN]" and tema == "serviço"
    assert va.SEM_AUTORIZACAO in texto


def test_a_linha_do_servico_diz_a_frase_curta_e_a_dica_o_motivo_e_o_gesto(
    casa: Casa, monkeypatch: pytest.MonkeyPatch,
) -> None:
    casa.anotar("a..b", f"motivo: {va.SEM_AUTORIZACAO}")
    exame = a09_sistema._tela.exame(_exame_so_com_o_install(monkeypatch))
    monkeypatch.setattr(a09_sistema, "linha_do_gamepad_por_jogador", lambda _s: {})
    linhas = a09_sistema._so_o_que_a_tela_mostra(exame, [], None)["linhas"]
    linha = next(a for a in linhas if a["tema"] == "serviço")
    assert linha["cls"] == "aviso"
    assert linha["txt"] == "A versão nova não terminou de entrar"
    assert va.SEM_AUTORIZACAO in linha["dica"] and "install" in linha["dica"]


def test_a_aba_sistema_calada_sem_motivo(casa: Casa, monkeypatch: pytest.MonkeyPatch) -> None:
    casa.anotar("a..b")
    assert _exame_so_com_o_install(monkeypatch) == []


ALVO = "/usr/local/lib/hefesto-dualsense4unix/atualizador-raiz"


@pytest.fixture
def lar_i12(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    casa = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share"),
                     ("XDG_RUNTIME_DIR", "run")):
        (casa / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(casa / sub))
    monkeypatch.setenv("HOME", str(casa))
    return casa


@pytest.fixture
def trava_da_rede_i12(monkeypatch: pytest.MonkeyPatch) -> Any:
    pedidos: list[object] = []

    def _resolver(host: object, *_a: object, **_k: object) -> list[object]:
        pedidos.append(host)
        raise OSError(f"o teste foi à rede: {host}")

    monkeypatch.setattr(socket, "getaddrinfo", _resolver)
    yield pedidos
    assert not pedidos, f"o teste foi à rede: {pedidos}"


def _peca_i12(diario: list[str], ident: str, *, de: str = "1.0", para: str = "1.0",
          falha_em: str = "", reinstala: bool = True, porque: str = "") -> at.Peca:
    def etapa(nome: str) -> Any:
        def fazer(passo: at.Passo, _dados: dict[str, Any]) -> dict[str, Any]:
            diario.append(f"{ident}:{nome}")
            passo.fracao(0.5)
            if nome == falha_em:
                raise at.EtapaFalhouError(f"{ident} quebrou no {nome}")
            return {nome: True}
        return fazer

    reinstalacao = at.Reinstalacao(etapa("baixar-de-novo"), etapa("reinstalar"), etapa("reaplicar"),
                                   lambda _v: porque) if reinstala else None
    return at.Peca(ident, ident.upper(), "dica", "todos", lambda _rede: at.Versoes(de, para),
                   etapa("baixar"), etapa("instalar"), etapa("aplicar"),
                   lambda _anterior: None, reinstalacao=reinstalacao)


def _rodar_i12(lista: list[at.Peca], ids: list[str], reinstalar: tuple[str, ...] = ()) -> int:
    at.conferir(rede=True, lista=lista)
    return at.rodar(ids, reinstalar=reinstalar, lista=lista, jogo_aberto=lambda: False,
                    reiniciar=lambda: True, reabrir=lambda: True, dormir=lambda _s: None)


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_a_peca_em_dia_marcada_reinstala_a_versao_de_agora() -> None:
    diario: list[str] = []
    lista = [_peca_i12(diario, "em-dia"), _peca_i12(diario, "nova", para="1.1")]
    assert _rodar_i12(lista, ["nova"], ("em-dia",)) == 0
    assert diario == ["em-dia:baixar-de-novo", "em-dia:reinstalar", "em-dia:reaplicar",
                      "nova:baixar", "nova:instalar", "nova:aplicar"]
    linhas = {p["id"]: p for p in at.ler_o_andamento()["pecas"]}
    assert linhas["em-dia"]["fazer"] == at.REINSTALAR and linhas["nova"]["fazer"] == at.SUBIR
    assert (linhas["em-dia"]["de"], linhas["em-dia"]["para"]) == ("1.0", "1.0")
    assert linhas["em-dia"]["selo"] == at.PRONTA
    anteriores = at.ler_as_anteriores()
    assert "em-dia" not in anteriores, "reinstalar não vira versão anterior"
    assert anteriores["nova"]["anterior"] == "1.0"


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_a_reinstalacao_que_quebra_falha_sem_trocar_a_anterior_e_a_fila_segue() -> None:
    diario: list[str] = []
    lista = [_peca_i12(diario, "a", falha_em="reinstalar"), _peca_i12(diario, "b")]
    at._gravar_json(at._estado() / at.ARQUIVO_DAS_ANTERIORES,
                    {"a": {"nome": "A", "agora": "1.0", "anterior": "0.9", "dados": {"x": 1}}})
    assert _rodar_i12(lista, [], ("a", "b")) == 1
    assert diario == ["a:baixar-de-novo", "a:reinstalar", "b:baixar-de-novo", "b:reinstalar",
                      "b:reaplicar"]
    linha = next(p for p in at.ler_o_andamento()["pecas"] if p["id"] == "a")
    assert linha["selo"] == at.FALHOU and linha["motivo"] == "a quebrou no reinstalar"
    assert at.ler_as_anteriores()["a"]["anterior"] == "0.9"


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_a_peca_em_dia_que_nao_se_reinstala_diz_por_que_e_sai_da_fila() -> None:
    diario: list[str] = []
    lista = [_peca_i12(diario, "sem", reinstala=False),
             _peca_i12(diario, "fora", porque="a entrega não é a versão de agora"),
             _peca_i12(diario, "sim")]
    itens = {i["id"]: i for i in at.conferir(rede=True, lista=lista)["pecas"]}
    assert (itens["sem"]["reinstala"], itens["sem"]["motivo"]) == (
        False, at.NAO_SE_REINSTALA)
    assert (itens["fora"]["reinstala"], itens["fora"]["motivo"]) == (
        False, "a entrega não é a versão de agora")
    assert (itens["sim"]["reinstala"], itens["sim"]["motivo"]) == (True, "")
    assert all("sem_reinstalar" not in item for item in itens.values()), "um nome só: motivo"
    assert _rodar_i12(lista, [], ("sem", "fora", "sim")) == 0
    assert diario == ["sim:baixar-de-novo", "sim:reinstalar", "sim:reaplicar"]
    assert [p["id"] for p in at.ler_o_andamento()["pecas"]] == ["sim"]


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_a_tela_le_reinstala_e_motivo_e_o_motor_distingue_pela_conferencia() -> None:
    diario: list[str] = []
    lista = [_peca_i12(diario, "em-dia"), _peca_i12(diario, "nova", para="1.1"),
             _peca_i12(diario, "fora", porque="a entrega não é a versão de agora")]
    escolha = at._config() / at.ARQUIVO_DA_ESCOLHA
    for item in at.conferir(rede=True, lista=lista)["pecas"]:
        assert isinstance(item["reinstala"], bool) and isinstance(item["motivo"], str), item
        assert item["reinstala"] is (item["motivo"] == ""), item
    assert _rodar_i12(lista, ["nova"], ("fora", "em-dia")) == 0
    assert not escolha.exists(), "a marca de reinstalar só vive na tela"
    assert {p["id"]: p["fazer"] for p in at.ler_o_andamento()["pecas"]} == {
        "em-dia": at.REINSTALAR, "nova": at.SUBIR}


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_a_pergunta_da_reinstalacao_so_vai_a_peca_em_dia() -> None:
    perguntas: list[str] = []
    peca = at.Peca("x", "X", "dica", "todos", lambda _r: at.Versoes("1.0", "1.1"),
                   reinstalacao=at.Reinstalacao(por_que_nao=lambda _v: perguntas.append("x") or ""))
    assert at.conferir(rede=True, lista=[peca])["pecas"][0]["estado"] == at.NOVA
    assert perguntas == []


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_a_peca_a_revisar_marcada_reinstala_a_de_agora_e_nunca_sobe() -> None:
    diario: list[str] = []
    perguntas: list[str] = []

    def _revisar(ident: str, porque: str) -> at.Peca:
        base = _peca_i12(diario, ident)
        assert base.reinstalacao is not None
        reinstalacao = at.Reinstalacao(
            base.reinstalacao.baixar, base.reinstalacao.instalar, base.reinstalacao.aplicar,
            lambda _v: perguntas.append(ident) or porque)
        return at.Peca(ident, ident.upper(), "dica", "todos",
                       lambda _r: at.Versoes("5.88", "6.0", revisar="série nova"),
                       base.baixar, base.instalar, base.aplicar, base.voltar,
                       reinstalacao=reinstalacao)

    lista = [_revisar("sim", ""), _revisar("sem", "sem a entrega desta máquina")]
    itens = {i["id"]: i for i in at.conferir(rede=True, lista=lista)["pecas"]}
    assert {i["estado"] for i in itens.values()} == {at.REVISAR}
    assert (itens["sim"]["reinstala"], itens["sem"]["reinstala"]) == (True, False)
    assert itens["sem"]["motivo"] == "sem a entrega desta máquina"
    assert perguntas == ["sim", "sem"]
    assert _rodar_i12(lista, [], ("sim", "sem")) == 0
    assert diario == ["sim:baixar-de-novo", "sim:reinstalar", "sim:reaplicar"]
    linha = at.ler_o_andamento()["pecas"][0]
    assert (linha["id"], linha["fazer"], linha["de"], linha["para"]) == (
        "sim", at.REINSTALAR, "5.88", "5.88")


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_o_atualizar_leva_so_a_versao_nova_e_a_peca_em_dia_nunca_se_reinstala() -> None:
    diario: list[str] = []
    lista = [_peca_i12(diario, "em-dia"), _peca_i12(diario, "nova", para="1.1"),
             _peca_i12(diario, "a-revisar", para="2.0")]
    itens = {i["id"]: i for i in at.conferir(rede=True, lista=lista)["pecas"]}
    assert (itens["em-dia"]["estado"], itens["em-dia"]["reinstala"]) == (at.EM_DIA, True)
    assert _rodar_i12(lista, ["em-dia", "nova"]) == 0
    assert diario == ["nova:baixar", "nova:instalar", "nova:aplicar"]
    assert [(p["id"], p["fazer"]) for p in at.ler_o_andamento()["pecas"]] == [("nova", at.SUBIR)]
    assert "em-dia: em_dia; o Atualizar não a reinstala" in at.caminho_do_registro().read_text(
        encoding="utf-8")


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_o_gesto_de_reinstalar_leva_so_a_peca_pedida_do_botao_ao_motor(
        monkeypatch: pytest.MonkeyPatch) -> None:
    diario: list[str] = []
    lista = [_peca_i12(diario, "a"), _peca_i12(diario, "b"), _peca_i12(diario, "nova", para="1.1")]
    abertos: list[list[str]] = []
    assert at.soltar(["nova"], reinstalar=["a"], abrir=lambda argv, **_k: abertos.append(argv))
    assert abertos[0][-4:] == ["--rodar", "nova", "--reinstalar", "a"]
    recebido: dict[str, Any] = {}
    with monkeypatch.context() as dentro:
        dentro.setattr(at, "rodar", lambda ids, **kw: recebido.update(kw, ids=ids) or 0)
        at.main(abertos[0][abertos[0].index("--rodar"):])
    assert (recebido["ids"], recebido["reinstalar"]) == (["nova"], ["a"])
    assert _rodar_i12(lista, [], ("a",)) == 0
    assert diario == ["a:baixar-de-novo", "a:reinstalar", "a:reaplicar"]
    assert [(p["id"], p["fazer"]) for p in at.ler_o_andamento()["pecas"]] == [("a", at.REINSTALAR)]
    registro = at.caminho_do_registro().read_text(encoding="utf-8")
    assert f"fila: a · {at.ROTULO_DE_REINSTALAR}" in registro
    assert f"a: 1.0 · {at.ROTULO_DA_REINSTALADA}" in registro
    assert f'<span class="mp-chip">{at.ROTULO_DA_REINSTALADA}</span>' in tela.html_do_andamento(
        at.ler_o_andamento(), rodando=False), "a linha, a fila e o registro dizem o mesmo"


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_a_peca_preparada_so_conta_e_ganha_o_visto_depois_da_troca() -> None:
    diario: list[str] = []
    vistos: list[tuple[str, int, str]] = []
    base = _peca_i12(diario, "py", para="1.1")
    depois = _peca_i12(diario, "outra", para="1.1")

    def olhar(passo: at.Passo, dados: dict[str, Any]) -> Any:
        andamento = at.ler_o_andamento()
        vistos.append((andamento["pecas"][0]["selo"], andamento["total"]["feitas"],
                       tela.html_do_andamento(andamento, rodando=True)))
        return depois.baixar(passo, dados) if depois.baixar else None

    lista = [at.Peca("py", "PY", "dica", "todos", base.versoes, base.baixar, base.instalar,
                     base.aplicar, base.voltar, reinicia_o_servico=False,
                     trocar=lambda _d: diario.append("py:trocar")),
             at.Peca("outra", "OUTRA", "dica", "todos", depois.versoes, olhar, depois.instalar,
                     depois.aplicar, depois.voltar, reinicia_o_servico=False)]
    assert _rodar_i12(lista, ["py", "outra"]) == 0
    assert diario[-1] == "py:trocar"
    selo, feitas, corpo = vistos[0]
    assert (selo, feitas) == (at.PREPARADA, 0), "preparada ainda não é feita"
    assert "ok" not in re.findall(r'class="mp-l ([a-z-]*)"', corpo), "sem visto antes da troca"
    assert f'<span class="mp-chip">{at.ROTULO_DA_PREPARADA}</span>' in corpo
    assert f"py: 1.0 -> 1.1 · {at.ROTULO_DA_PREPARADA}" in at.caminho_do_registro().read_text(
        encoding="utf-8")
    linha = at.ler_o_andamento()["pecas"][0]
    assert linha["selo"] == at.PRONTA and at.ler_o_andamento()["total"]["feitas"] == 3
    parada = {**at.ler_o_andamento(), "fase": at.ANDANDO, "pid": -1}
    parada["pecas"][0]["selo"] = at.PREPARADA
    at._gravar_json(at._estado() / at.ARQUIVO_DO_ANDAMENTO, parada)
    assert at.ler_o_andamento()["pecas"][0]["selo"] == at.FILA, "sem a troca, volta à fila"


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_o_parar_com_a_peca_preparada_nunca_a_deu_por_feita(
        monkeypatch: pytest.MonkeyPatch) -> None:
    diario: list[str] = []
    base = _peca_i12(diario, "py", para="1.1")
    depois = _peca_i12(diario, "outra", para="1.1")
    gravados: list[tuple[str, int]] = []
    gravar = at._gravar_json

    def espiar(caminho: Path, dado: dict[str, Any]) -> None:
        if caminho.name == at.ARQUIVO_DO_ANDAMENTO and dado.get("pecas"):
            gravados.append((dado["pecas"][0]["selo"], dado["total"]["feitas"]))
        gravar(caminho, dado)

    def parar(_passo: at.Passo, _dados: dict[str, Any]) -> Any:
        (at._runtime() / at.PEDIDO_DE_PARAR).touch()

    lista = [at.Peca("py", "PY", "dica", "todos", base.versoes, base.baixar, base.instalar,
                     base.aplicar, base.voltar, reinicia_o_servico=False,
                     trocar=lambda _d: diario.append("py:trocar")),
             at.Peca("outra", "OUTRA", "dica", "todos", depois.versoes, parar, depois.instalar,
                     depois.aplicar, depois.voltar, reinicia_o_servico=False)]
    monkeypatch.setattr(at, "_gravar_json", espiar)
    assert _rodar_i12(lista, ["py", "outra"]) == 2
    assert "py:trocar" not in diario
    assert at.PREPARADA in {s for s, _f in gravados}
    assert all(s != at.PRONTA and f == 0 for s, f in gravados), gravados
    fim = at.ler_o_andamento()
    assert (fim["pecas"][0]["selo"], fim["total"]["feitas"]) == (at.FILA, 0)
    corpo = tela.html_do_andamento(fim, rodando=False)
    assert "ok" not in re.findall(r'class="mp-l ([a-z-]*)"', corpo) and "0 de 3" in corpo
    assert "py: a fila parou antes da troca; fica como estava" in \
        at.caminho_do_registro().read_text(encoding="utf-8")


def test_a_contagem_do_andamento_conta_as_mesmas_linhas_que_a_lista_mostra() -> None:
    def linha(ident: str, selo: str) -> dict[str, Any]:
        return {"id": ident, "nome": ident.upper(), "de": "1", "para": "2", "etapas": {},
                "pct": 100 if selo == at.PRONTA else 0, "selo": selo, "motivo": "",
                "contagens": []}

    for reinicio in (at.FILA, at.PRONTA, at.ATUALIZADA, at.FALHOU):
        andamento: dict[str, Any] = {
            "inicio": 1.0, "fase": at.ANDANDO,
            "pecas": [linha("gdk", at.PRONTA), linha("python", at.PREPARADA),
                      linha("kernel", at.FILA), linha("sistema", at.FALHOU)],
            "reinicio": {"etapas": {}, "pct": 0, "selo": reinicio}}
        andamento["total"] = at.total(andamento)
        corpo = tela.html_do_andamento(andamento, rodando=True)
        mostradas = re.findall(r'<(?:div|label) class="mp-l(?: ([a-z-]*))?"', corpo)
        assert len(mostradas) == andamento["total"]["de"], (reinicio, mostradas)
        assert mostradas.count("ok") == andamento["total"]["feitas"], (reinicio, mostradas)
        assert f'{andamento["total"]["feitas"]} de {len(mostradas)}' in corpo
        assert andamento["total"]["falhas"] == 1, "a falha do serviço não pede Tentar de novo"


def _regra() -> set[tuple[str, ...]]:
    feito = subprocess.run(["bash", str(AJUDANTE), "regra-sudo", "fulana"], capture_output=True,
                           text=True, check=True, timeout=30)
    return {tuple(linha.strip().rstrip(", \\").split()[1:]) for linha in feito.stdout.splitlines()
            if linha.strip().startswith(ALVO)}


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_toda_reinstalacao_pede_ao_root_so_um_verbo_da_regra(
        monkeypatch: pytest.MonkeyPatch) -> None:
    pedidos: list[tuple[str, ...]] = []
    def _raiz(verbo: str, *args: str, **_k: object) -> str:
        pedidos.append((verbo, *args))
        return "reinstala: MangoHud-1.tar.gz"

    monkeypatch.setattr(pa, "_raiz", _raiz)
    pecas = {p.id: p for p in pa.registro()}
    assert all(p.reinstalacao is not None for p in pecas.values()), "toda peça é marcável"
    for ident in ("bluetooth", "som", "portal", "nvidia", "kernel", "dkms", "sistema", "mangohud"):
        r = pecas[ident].reinstalacao
        assert r is not None
        if r.por_que_nao is not None:
            assert r.por_que_nao(at.Versoes("1", "1")) == ""
        for etapa in (r.baixar, r.instalar, r.aplicar):
            if etapa is not None:
                etapa(at.Passo(), {})
    regra = _regra()
    assert pedidos and all(p in regra for p in pedidos), set(pedidos) - regra
    novos = {p[0] for p in pedidos}
    assert {"apt-baixar-de-novo", "apt-reinstalar", "apt-consertar", "dkms-reinstalar",
            "mangohud-reinstalavel", "mangohud-reinstalar", "backport-reinstalavel",
            "backport-reinstalar"} <= novos


class LarI12:
    def __init__(self, base: Path) -> None:
        self.base = base
        self.bin = base / "bin"
        self.bin.mkdir()
        self.chamadas = base / "chamadas"
        self.cache = base / "cache"
        self.cache.mkdir(mode=0o700)
        self.casa = base / "casa-root"
        self.casa.mkdir()
        self.src = base / "src"
        self.src.mkdir()
        self.modulos = base / "modules"
        self.sufixos = base / "sufixos"
        self.sufixos.write_text("~hefesto24.04.\n+0~hefesto1\n")
        self.sufixos.chmod(0o644)
        self.segurados = base / "segurados"
        self.segurados.write_text("")
        self.instalados = base / "instalados"
        self.instalar(
            ("nvidia-driver-595", "595.104.02-1pop1"), ("libnvidia-gl-595", "595.104.02-1pop1"),
            ("linux-system76", "7.2.15.76070215"),
            ("linux-image-7.2.15-76070215-generic", "7.2.15-76070215.2026"),
            ("linux-modules-7.2.15-76070215-generic", "7.2.15-76070215.2026"),
            ("linux-image-7.2.12-76070212-generic", "7.2.12-76070212.2026"),
            ("bluez", "5.88-0ubuntu0.1~hefesto24.04.6"),
            ("libbluetooth3", "5.88-0ubuntu0.1~hefesto24.04.6"))
        self.api = ""
        self.estado = ""
        for nome in ("apt-get", "dpkg", "dkms", "update-initramfs", "ldconfig"):
            self.duble(nome)
        self.destino = base / "raiz"
        self.destino.mkdir()
        self.duble("uname", "echo 7.2.15-76070215-generic")
        seg = self.segurados
        self.duble("apt-mark", f'acao="$1"; shift; case "$acao" in showhold) cat "{seg}" ;;'
                               f' hold) for p; do grep -qx "$p" "{seg}"'
                               f' || echo "$p" >> "{seg}"; done ;;'
                               f' unhold) for p; do grep -vx "$p" "{seg}" > "{seg}.t";'
                               f' mv "{seg}.t" "{seg}"; done ;; esac; exit 0')
        self.duble("dpkg-query", 'case "$*" in *Depends*) printf "linux-system76\\tii \\t'
                                 'linux-image-7.2.15-76070215-generic\\n"; exit 0 ;; esac\n'
                                 f'cat "{self.instalados}"')
        self.duble("dpkg-deb", 'n="${2##*/}"; [ "$3" = Package ] && echo "${n%%_*}";'
                               ' v="${n#*_}"; [ "$3" = Version ] && echo "${v%_*}";'
                               ' [ "$3" = Source ] && sed -n "s/^Source: //p" "$2"; exit 0')

    def instalar(self, *pacotes: tuple[str, str]) -> None:
        self.instalados.write_text("".join(f"{p}\tii \t{v}\n" for p, v in pacotes))

    def duble(self, nome: str, corpo: str = "") -> None:
        arq = self.bin / nome
        arq.write_text(f'#!/bin/sh\necho "{nome} $*" >> "{self.chamadas}"\n{corpo}\n')
        arq.chmod(0o755)

    def rodar(self, *args: str) -> subprocess.CompletedProcess[str]:
        ambiente = {"PATH": f"{self.bin}:{os.environ['PATH']}", "HOME": str(self.base),
                    "HEFESTO_ATUALIZADOR_CACHE": str(self.cache),
                    "HEFESTO_ATUALIZADOR_CASA": str(self.casa),
                    "HEFESTO_ATUALIZADOR_SRC": str(self.src),
                    "HEFESTO_ATUALIZADOR_MODULOS": str(self.modulos),
                    "HEFESTO_ATUALIZADOR_SUFIXOS": str(self.sufixos),
                    "HEFESTO_ATUALIZADOR_API": self.api,
                    "HEFESTO_ATUALIZADOR_ESTADO": self.estado,
                    "HEFESTO_ATUALIZADOR_DESTINO": str(self.destino),
                    "HEFESTO_ATUALIZADOR_DONO": pwd.getpwuid(os.getuid()).pw_name}
        return subprocess.run(["bash", str(AJUDANTE), *args], env=ambiente, capture_output=True,
                              text=True, timeout=60, check=False)

    def lidas(self, comeco: str = "") -> list[str]:
        linhas = self.chamadas.read_text().splitlines() if self.chamadas.exists() else []
        return [linha for linha in linhas if linha.startswith(comeco)]


@pytest.fixture
def raiz(tmp_path: Path) -> LarI12:
    if os.geteuid() == 0:
        pytest.skip("o ajudante como root usa os caminhos de verdade")
    (tmp_path / "lar-do-ajudante").mkdir()
    return LarI12(tmp_path / "lar-do-ajudante")


AUTENTICACAO = ("-o APT::Get::AllowUnauthenticated=false",
                "-o Acquire::AllowInsecureRepositories=false",
                "-o Acquire::AllowDowngradeToInsecureRepositories=false",
                " --no-remove ", "-o APT::Get::allow-downgrades=false",
                "-o APT::Get::allow-remove-essential=false",
                "-o APT::Get::allow-change-held-packages=false")


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_o_nvidia_e_o_kernel_reinstalam_so_a_versao_instalada_com_o_apt_assinado(
        raiz: LarI12) -> None:
    for args in (("apt-baixar-de-novo", "nvidia"), ("apt-reinstalar", "nvidia"),
                 ("apt-reinstalar", "kernel")):
        feito = raiz.rodar(*args)
        assert feito.returncode == 0, feito.stderr
    apt = raiz.lidas("apt-get")
    assert len(apt) == 3
    assert all(o in linha for linha in apt for o in AUTENTICACAO), apt
    assert apt[0].endswith(" -d install --reinstall --no-install-recommends "
                           "libnvidia-gl-595=595.104.02-1pop1 nvidia-driver-595=595.104.02-1pop1")
    assert " -d " not in apt[1] and "nvidia-driver-595=595.104.02-1pop1" in apt[1]
    assert apt[2].endswith(" install --reinstall --no-install-recommends "
                           "linux-image-7.2.15-76070215-generic=7.2.15-76070215.2026 "
                           "linux-modules-7.2.15-76070215-generic=7.2.15-76070215.2026")
    assert "7.2.12" not in apt[2] and "linux-system76" not in apt[2]


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_o_kernel_de_nome_estranho_e_o_grupo_vazio_nao_reinstalam(raiz: LarI12) -> None:
    raiz.duble("uname", "echo '7.2.15;rm'")
    feito = raiz.rodar("apt-reinstalar", "kernel")
    assert feito.returncode == 2 and "nome estranho" in feito.stderr
    raiz.instalar(("bluez", "5.88-0ubuntu0.1~hefesto24.04.6"))
    feito = raiz.rodar("apt-reinstalar", "nvidia")
    assert feito.returncode == 2 and "nada instalado" in feito.stderr
    assert raiz.lidas("apt-get") == []


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_os_verbos_da_reinstalacao_nao_aceitam_argumento_livre(raiz: LarI12) -> None:
    for args in (("apt-reinstalar", "sistema"), ("apt-reinstalar", "tudo"),
                 ("apt-baixar-de-novo", "curl"), ("apt-reinstalar",),
                 ("apt-reinstalar", "nvidia", "x"),
                 ("apt-reinstalar", "nvidia=1.0"), ("apt-consertar", "x"),
                 ("dkms-reinstalar", "--force"), ("mangohud-reinstalar", "0.8.5"),
                 ("backport-reinstalar", "../bluez"), ("backport-reinstalar", "kernel"),
                 ("backport-reinstalavel",), ("backport-reinstalar", "bluez", "x")):
        assert raiz.rodar(*args).returncode == 2, args
    assert raiz.lidas() == []


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_os_pacotes_do_sistema_consertam_o_apt(raiz: LarI12) -> None:
    feito = raiz.rodar("apt-consertar")
    assert feito.returncode == 0, feito.stderr
    assert raiz.lidas("dpkg ") == ["dpkg --force-confdef --force-confold --configure -a"]
    apt = raiz.lidas("apt-get")
    assert len(apt) == 1 and apt[0].endswith(" --no-install-recommends -f install")
    assert all(o in apt[0] for o in AUTENTICACAO)


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_os_modulos_se_recompilam_mesmo_instalados(raiz: LarI12) -> None:
    pasta = raiz.src / "hefesto-hid-playstation-1.0.0"
    pasta.mkdir()
    (pasta / "dkms.conf").write_text("PACKAGE_NAME=x\n")
    pasta.chmod(0o755)
    (pasta / "dkms.conf").chmod(0o644)
    (raiz.modulos / "7.2.15-76070215-generic" / "build").mkdir(parents=True)
    raiz.duble("dkms", '[ "$1" = status ] && echo "hefesto-hid-playstation/1.0.0: installed";'
                       ' exit 0')
    assert raiz.rodar("dkms-refazer").returncode == 0
    assert raiz.lidas("dkms build") == [] and raiz.lidas("dkms install") == []
    feito = raiz.rodar("dkms-reinstalar")
    assert feito.returncode == 0, feito.stderr
    k = "-m hefesto-hid-playstation -v 1.0.0 -k 7.2.15-76070215-generic"
    assert raiz.lidas("dkms build") == [f"dkms build --force {k}"]
    assert raiz.lidas("dkms install") == [f"dkms install --force {k}"]
    raiz.duble("dkms", '[ "$1" = build ] && exit 1; exit 0')
    feito = raiz.rodar("dkms-reinstalar")
    assert feito.returncode != 0
    assert len(raiz.lidas("dkms install")) == 1, "o build que quebra não instala por cima"


def _tar_do_mangohud(raiz: LarI12, nome: str) -> Path:
    pasta = raiz.casa / ".cache" / "hefesto-dualsense4unix" / "atualizador" / "mangohud"
    pasta.mkdir(parents=True, exist_ok=True)
    for velho in pasta.iterdir():
        velho.unlink()
    setup = f'#!/bin/sh\necho "setup $*" >> "{raiz.chamadas}"\necho {nome}\n'.encode()
    lib = nome.encode()
    interno = io.BytesIO()
    with tarfile.open(fileobj=interno, mode="w") as pacote:
        info = tarfile.TarInfo("./usr/lib/mangohud/lib64/libMangoHud.so")
        info.size, info.mode = len(lib), 0o644
        pacote.addfile(info, io.BytesIO(lib))
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for caminho, dado, modo in (("MangoHud/mangohud-setup.sh", setup, 0o755),
                                    ("MangoHud/MangoHud-package.tar", interno.getvalue(), 0o644)):
            info = tarfile.TarInfo(caminho)
            info.size, info.mode = len(dado), modo
            tar.addfile(info, io.BytesIO(dado))
    arq = pasta / nome
    arq.write_bytes(buf.getvalue())
    resposta = raiz.base / "release.json"
    resposta.write_text(json.dumps({"assets": [{
        "name": nome, "digest": f"sha256:{hashlib.sha256(arq.read_bytes()).hexdigest()}"}]}))
    raiz.duble("curl", f'cat "{resposta}"')
    raiz.api = "https://exemplo.invalid/release"
    return arq


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_o_mangohud_reinstala_so_o_que_o_ajudante_instalou_sem_perder_a_anterior(
        raiz: LarI12) -> None:
    for verbo in ("mangohud-reinstalavel", "mangohud-reinstalar"):
        feito = raiz.rodar(verbo)
        assert feito.returncode == 2 and "primeira subida" in feito.stderr, verbo
    velho = _tar_do_mangohud(raiz, "MangoHud-0.8.4.tar.gz").read_bytes()
    assert raiz.rodar("mangohud-instalar").returncode == 0
    novo = _tar_do_mangohud(raiz, "MangoHud-0.8.5.tar.gz").read_bytes()
    assert raiz.rodar("mangohud-instalar").returncode == 0
    _tar_do_mangohud(raiz, "MangoHud-0.8.6.tar.gz")
    pasta = raiz.cache / "mangohud"
    feito = raiz.rodar("mangohud-reinstalavel")
    assert feito.returncode == 0 and feito.stdout.strip() == "reinstala: MangoHud-0.8.5.tar.gz"
    feito = raiz.rodar("mangohud-reinstalar")
    assert feito.returncode == 0, feito.stderr
    assert "MangoHud-0.8.5.tar.gz" in feito.stdout
    assert (pasta / "atual.tar.gz").read_bytes() == novo, "o baixado de quem chama não entra"
    assert (pasta / "anterior.tar.gz").read_bytes() == velho, "a reinstalação não gira a anterior"
    assert len(raiz.lidas("ldconfig")) == 3 and not raiz.lidas("setup")
    assert (raiz.destino / "usr/lib/mangohud/lib64/libMangoHud.so").read_text() \
        == "MangoHud-0.8.5.tar.gz"
    assert len(raiz.lidas("curl")) == 2, "a reinstalação não vai à rede"
    assert raiz.rodar("mangohud-voltar").returncode == 0
    assert (pasta / "atual.nome").read_text().strip() == "MangoHud-0.8.4.tar.gz"
    (pasta / "atual.nome").write_text("MangoHud-0.8.4;rm.tar.gz\n")
    feito = raiz.rodar("mangohud-reinstalar")
    assert feito.returncode == 2 and "estragado" in feito.stderr
    assert len(raiz.lidas("ldconfig")) == 4 and not raiz.lidas("setup")


DEBS_DA_CASA = ("bluez_5.88-0ubuntu0.1~hefesto24.04.6_amd64.deb",
                "libbluetooth3_5.88-0ubuntu0.1~hefesto24.04.6_amd64.deb",
                "bluez-hcidump_5.88-0ubuntu0.1~hefesto24.04.6_amd64.deb")


def _entrega(raiz: LarI12, debs: tuple[str, ...] = DEBS_DA_CASA, fonte: str = "bluez") -> Path:
    atual = raiz.cache / "backports" / "bluez" / "atual"
    atual.mkdir(parents=True, mode=0o700)
    (raiz.cache / "backports").chmod(0o700)
    (raiz.cache / "backports" / "bluez").chmod(0o700)
    linhas = []
    for nome in debs:
        conteudo = f"Source: {fonte} (5.88)\n{nome}\n".encode()
        (atual / nome).write_bytes(conteudo)
        (atual / nome).chmod(0o600)
        linhas.append(f"{hashlib.sha256(conteudo).hexdigest()}  {nome}\n")
    (atual / "SHA256SUMS").write_text("".join(linhas))
    (atual / "SHA256SUMS").chmod(0o600)
    return atual


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_o_backport_reinstala_so_a_entrega_que_o_ajudante_instalou(raiz: LarI12) -> None:
    feito = raiz.rodar("backport-reinstalavel", "bluez")
    assert feito.returncode == 2 and "sem a entrega de bluez" in feito.stderr
    atual = _entrega(raiz)
    feito = raiz.rodar("backport-reinstalavel", "bluez")
    assert feito.returncode == 0, feito.stderr
    assert raiz.lidas("apt-get") == []
    feito = raiz.rodar("backport-reinstalar", "bluez")
    assert feito.returncode == 0, feito.stderr
    apt = raiz.lidas("apt-get")
    assert len(apt) == 1 and " install --reinstall --no-install-recommends " in apt[0]
    assert all(o in apt[0] for o in AUTENTICACAO)
    assert f"{atual}/bluez_5.88" in apt[0] and f"{atual}/libbluetooth3_5.88" in apt[0]
    assert "hcidump" not in apt[0], "o pacote que a máquina não tem não entra"
    assert sorted(p.name for p in atual.iterdir()) == sorted([*DEBS_DA_CASA, "SHA256SUMS"])
    assert not (atual.parent / "anterior").exists(), "reinstalar não gira a anterior"


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_a_entrega_de_outra_versao_nao_se_reinstala(raiz: LarI12) -> None:
    _entrega(raiz)
    raiz.instalar(("bluez", "5.89-0ubuntu0.1~hefesto24.04.7"),
                  ("libbluetooth3", "5.88-0ubuntu0.1~hefesto24.04.6"))
    for verbo in ("backport-reinstalavel", "backport-reinstalar"):
        feito = raiz.rodar(verbo, "bluez")
        assert feito.returncode == 2 and "não é a versão de agora" in feito.stderr, verbo
    assert raiz.lidas("apt-get") == []


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
@pytest.mark.parametrize(("estrago", "diz"), [
    ("soma", "não confere"), ("fonte", "não são da casa"), ("atalho", "sem a entrega"),
    ("dono", "sem a entrega")])
def test_a_entrega_estragada_nao_se_reinstala(raiz: LarI12, tmp_path: Path, estrago: str,
                                              diz: str) -> None:
    atual = _entrega(raiz, fonte="sudo" if estrago == "fonte" else "bluez")
    if estrago == "soma":
        (atual / DEBS_DA_CASA[0]).write_text("trocado\n")
    elif estrago == "atalho":
        fora = tmp_path / "fora"
        atual.rename(fora)
        atual.symlink_to(fora)
    elif estrago == "dono":
        atual.chmod(0o777)
    feito = raiz.rodar("backport-reinstalar", "bluez")
    assert feito.returncode == 2 and diz in feito.stderr, feito.stderr
    assert raiz.lidas("apt-get") == []


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_a_pergunta_ao_ajudante_diz_o_porque_sem_o_prefixo(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(pa, "AJUDANTE", tmp_path / "nao-existe")
    assert "rode o install" in pa._pergunta_da_raiz("backport-reinstalavel", "bluez")
    ajudante = tmp_path / "atualizador-raiz"
    ajudante.write_text("", encoding="utf-8")
    monkeypatch.setattr(pa, "AJUDANTE", ajudante)
    monkeypatch.setattr(pa, "_comando", lambda argv, **_k: (
        2, "atualizador-raiz: sem a entrega de bluez que este ajudante instalou"))
    assert pa._pergunta_da_raiz("backport-reinstalavel", "bluez") == \
        "sem a entrega de bluez que este ajudante instalou"
    monkeypatch.setattr(pa, "_comando", lambda argv, **_k: (1, "sudo: a password is required"))
    assert "rode o install" in pa._pergunta_da_raiz("backport-reinstalavel", "bluez")


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_o_nome_que_a_limpeza_removeu_chega_ao_registro(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    ajudante = tmp_path / "atualizador-raiz"
    ajudante.write_text("", encoding="utf-8")
    monkeypatch.setattr(pa, "AJUDANTE", ajudante)

    def comando(_argv: list[str], *, linha: Any = None, **_k: Any) -> tuple[int, str]:
        linha("removido: libtrocada2\n")
        return 0, "removido: libtrocada2"

    monkeypatch.setattr(pa, "_comando", comando)
    pa._limpar(at.Passo(), {})
    assert "removido: libtrocada2" in at.caminho_do_registro().read_text(encoding="utf-8")


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_o_python_reinstala_as_rodas_de_agora_numa_pasta_propria(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pa, "_rodas_de_agora", lambda: {"evdev": "1.9.3", "pydantic": "2.12.0"})
    da_subida = pa._pasta_do_python() / "antes" / "evdev-1.9.2.whl"
    da_subida.parent.mkdir(parents=True)
    da_subida.write_text("a anterior da subida")
    pedidos: list[tuple[str, ...]] = []
    monkeypatch.setattr(pa, "_pip", lambda *args, **_k: (pedidos.append(args), (0, ""))[1])
    monkeypatch.setattr(pa, "_o_produto_sobe", lambda: "")
    r = next(p for p in pa.registro() if p.id == "python").reinstalacao
    assert r is not None and r.baixar is not None and r.instalar is not None
    dados = r.baixar(at.Passo(), {}) or {}
    r.instalar(at.Passo(), dados)
    pasta = str(pa._pasta_da_reinstalacao_do_python())
    assert pedidos[0] == ("wheel", "--wheel-dir", pasta, "evdev==1.9.3", "pydantic==2.12.0")
    assert pedidos[1] == ("install", "--no-index", "--only-binary", ":all:", "--force-reinstall",
                          "--no-deps", "--find-links", pasta, "evdev==1.9.3", "pydantic==2.12.0")
    assert da_subida.read_text() == "a anterior da subida", "a volta da subida fica"
    monkeypatch.setattr(pa, "_o_produto_sobe", lambda: "ImportError: evdev")
    with pytest.raises(at.EtapaFalhouError, match="não sobe depois da reinstalação"):
        r.instalar(at.Passo(), dados)


def _tar_do_proton(caminho: Path, nome: str, conteudo: bytes) -> str:
    with tarfile.open(caminho, "w:gz") as tar:
        for arquivo, dado in (("proton", conteudo), ("version", b"1 GE\n")):
            info = tarfile.TarInfo(f"{nome}/{arquivo}")
            info.size, info.mode = len(dado), 0o755
            tar.addfile(info, io.BytesIO(dado))
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


@pytest.fixture
def proton(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, list[str]]:
    from hefesto_dualsense4unix.integrations import proton_pin as pp

    nome = "GE-Proton11-12"
    publicado = tmp_path / "publicado.tar.gz"
    sha = _tar_do_proton(publicado, nome, b"#!/bin/sh\necho bom\n")
    compat, cache = tmp_path / "steam" / "compatibilitytools.d", tmp_path / "cache-ge"
    (compat / nome).mkdir(parents=True)
    (compat / nome / "proton").write_text("quebrado")
    (compat / nome / "version").write_text("1 GE\n")
    conf = {"name": "GE-Proton11-7", "url": "https://x/11-7.tar.gz", "sha256": "a" * 64}
    monkeypatch.setattr(pp, "_load_conf", lambda _p: conf)
    monkeypatch.setattr(pp, "pino_que_vale", lambda _c, _d=None: nome)
    monkeypatch.setattr(pp, "default_compat_dir", lambda home=None: compat)
    monkeypatch.setattr(pp, "default_cache_dir", lambda home=None: cache)
    monkeypatch.setattr(pp, "_steam_gate", lambda: None)
    pp._gravar_registro(cache, {"name": nome, "url": "https://x/11-12.tar.gz", "sha256": sha})
    baixados: list[str] = []

    def baixar(url: str, destino: Path, _passo: at.Passo, _sha: str = "") -> None:
        baixados.append(url)
        destino.write_bytes(publicado.read_bytes())

    monkeypatch.setattr(pa, "_baixar", baixar)
    return compat / nome, publicado, baixados


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_o_proton_refaz_a_pasta_do_pino_que_vale(proton) -> None:
    pasta, _publicado, baixados = proton
    r = next(p for p in pa.registro() if p.id == "proton").reinstalacao
    assert r is not None and r.por_que_nao is not None and r.baixar and r.instalar
    assert r.por_que_nao(at.Versoes("11-12", "11-12")) == ""
    dados = r.baixar(at.Passo(), {}) or {}
    r.instalar(at.Passo(), dados)
    assert baixados == ["https://x/11-12.tar.gz"]
    assert (pasta / "proton").read_text() == "#!/bin/sh\necho bom\n"


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_o_proton_trocado_no_caminho_ou_com_a_steam_aberta_nao_se_refaz(
        proton, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations import proton_pin as pp

    pasta, publicado, _baixados = proton
    r = next(p for p in pa.registro() if p.id == "proton").reinstalacao
    assert r is not None and r.baixar and r.instalar
    dados = r.baixar(at.Passo(), {}) or {}
    monkeypatch.setattr(pp, "_steam_gate", lambda: "steam_aberta")
    with pytest.raises(at.EsperaError, match="a Steam está aberta") as espera:
        r.instalar(at.Passo(), dados)
    assert (pasta / "proton").read_text() == "quebrado"
    assert espera.value.livre() is False
    monkeypatch.setattr(pp, "_steam_gate", lambda: None)
    assert espera.value.livre() is True
    (pp.default_cache_dir() / "GE-Proton11-12.tar.gz").write_bytes(b"trocado")
    with pytest.raises(at.EtapaFalhouError):
        r.instalar(at.Passo(), dados)
    assert (pasta / "proton").read_text() == "quebrado"
    pp._gravar_registro(pp.default_cache_dir(), {"name": "GE-Proton11-11"})
    assert "soma guardada" in pa._proton_sem_reinstalar(at.Versoes())
    assert publicado.is_file()


def _tar_do_umu(caminho: Path) -> Path:
    with tarfile.open(caminho, "w") as tar:
        info = tarfile.TarInfo("umu/umu-run")
        dado = b"#!/bin/sh\necho bom\n"
        info.size, info.mode = len(dado), 0o755
        tar.addfile(info, io.BytesIO(dado))
    return caminho


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_o_umu_reinstala_a_tag_do_disco_sem_apagar_a_anterior(
        lar_i12: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for versao in ("1.4.3", "1.4.4"):
        dados = {"tar": str(_tar_do_umu(tmp_path / f"{versao}.tar")), "tag": versao}
        dados.update(pa._instalar_o_umu(at.Passo(), dados))
        pa._aplicar_o_umu(at.Passo(), dados)
    executavel = next((pa._pasta_do_umu() / "1.4.4").rglob("umu-run"))
    executavel.write_text("quebrado")
    zipapp = _tar_do_umu(tmp_path / "publicado.tar").read_bytes()
    nome = "umu-launcher-1.4.4-zipapp.tar"
    pedidas: list[str] = []

    def ler(url: str) -> bytes:
        pedidas.append(url)
        return json.dumps({"tag_name": "1.4.4", "assets": [{
            "name": nome, "browser_download_url": "https://x/umu.tar",
            "digest": f"sha256:{hashlib.sha256(zipapp).hexdigest()}"}]}).encode()

    monkeypatch.setattr(pa, "_ler", ler)
    monkeypatch.setattr(pa, "_baixar", lambda _u, destino, _p, _s="": (
        destino.parent.mkdir(parents=True, exist_ok=True), destino.write_bytes(zipapp)))
    r = next(p for p in pa.registro() if p.id == "umu").reinstalacao
    assert r is not None and r.por_que_nao is not None and r.baixar and r.instalar and r.aplicar
    assert r.por_que_nao(at.Versoes("1.4.4", "1.4.4")) == ""
    dados = r.baixar(at.Passo(), {}) or {}
    dados.update(r.instalar(at.Passo(), dados) or {})
    r.aplicar(at.Passo(), dados)
    assert pedidas == [pa.API_DA_TAG.format(pa.REPO_DO_UMU, "1.4.4")]
    casa = lar_i12 / ".local" / "bin" / "umu-run"
    assert "1.4.4" in str(casa.resolve()) and casa.resolve().read_text() == "#!/bin/sh\necho bom\n"
    assert (pa._pasta_do_umu() / "1.4.3").is_dir(), "a anterior da subida fica"
    casa.unlink()
    casa.write_text("#!/bin/sh\n")
    assert "não é o do Hefesto" in r.por_que_nao(at.Versoes("1.4.4", "1.4.4"))


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_o_mangohud_so_reinstala_o_que_o_ajudante_guardou_na_versao_instalada(
        monkeypatch: pytest.MonkeyPatch) -> None:
    r = next(p for p in pa.registro() if p.id == "mangohud").reinstalacao
    assert r is not None and r.por_que_nao is not None and r.baixar is None
    resposta = ("", "reinstala: MangoHud-v0.8.5.tar.gz")
    monkeypatch.setattr(pa, "_resposta_da_raiz", lambda acao, *a: resposta)
    assert r.por_que_nao(at.Versoes("0.8.5", "0.8.6")) == ""
    assert "não é a versão instalada" in r.por_que_nao(at.Versoes("0.8.4", "0.8.4"))
    assert "não está instalado" in r.por_que_nao(at.Versoes("", "0.8.5"))
    resposta = ("sem o MangoHud que este ajudante instalou", "")
    assert r.por_que_nao(at.Versoes("0.8.5", "0.8.5")) == resposta[0]


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_a_gdk_reinstala_pelo_pino_sem_trocar_a_anterior(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dados = {"xgameruntime.dll": b"MZ peca", "gameinput.dll": b"MZ gameinput"}
    pino = {"name": "peca-gdk-2", "url": "https://x/xgameruntime.dll",
            "sha256": hashlib.sha256(dados["xgameruntime.dll"]).hexdigest(),
            "gameinput_url": "https://x/gameinput.dll",
            "gameinput_sha256": hashlib.sha256(dados["gameinput.dll"]).hexdigest()}
    casa = tmp_path / "peca"
    monkeypatch.setattr(pa, "_pino_da_gdk", lambda: pino)
    monkeypatch.setattr(pa, "_pasta_da_gdk", lambda: casa)
    monkeypatch.setattr(pa, "_baixar", lambda url, destino, _p, _s="": (
        destino.parent.mkdir(parents=True, exist_ok=True),
        destino.write_bytes(dados[url.rsplit("/", 1)[-1]])))
    (casa / "x86_64-windows").mkdir(parents=True)
    (casa / "x86_64-windows" / "xgameruntime.dll").write_bytes(b"quebrada")
    anterior = pa._cache() / "gdk" / "anterior" / "xgameruntime.dll"
    anterior.parent.mkdir(parents=True)
    anterior.write_bytes(b"MZ de antes")
    r = next(p for p in pa.registro() if p.id == "gdk").reinstalacao
    assert r is not None and r.baixar and r.instalar
    r.baixar(at.Passo(), {})
    r.instalar(at.Passo(), {})
    assert (casa / "x86_64-windows" / "xgameruntime.dll").read_bytes() == b"MZ peca"
    assert anterior.read_bytes() == b"MZ de antes"


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_o_hefesto_reinstala_rodando_o_install_com_a_guarda_do_avanco(
        monkeypatch: pytest.MonkeyPatch) -> None:
    feito: list[str] = []

    class Vao:
        INSTALL_EM_CURSO = "install em curso"
        ESPERAS = ("trabalho em voo", "jogo aberto", INSTALL_EM_CURSO)

        def __init__(self) -> None:
            self.motivo = ""
            self.nota: list[str] = []
            self.em_curso = False

        def por_que_nao(self, _raiz: Path) -> str:
            return self.motivo

        def _install_em_curso(self) -> bool:
            return self.em_curso

        def _instalar(self, _raiz: Path, _rodar_i12: Any) -> None:
            feito.append("install")

        def _rodar_o_install(self, _raiz: Path) -> str:
            return ""

        def _linhas_da_nota(self) -> list[str]:
            return self.nota

        def _motivo_da_nota(self, linhas: list[str]) -> str:
            return linhas[0] if linhas else ""

    vao = Vao()
    monkeypatch.setattr(pa, "_vao", lambda: vao)
    r = next(p for p in pa.registro() if p.id == "hefesto").reinstalacao
    assert r is not None and r.instalar is not None and r.baixar is None
    r.instalar(at.Passo(), {})
    assert feito == ["install"]
    vao.motivo = "árvore com mudança"
    with pytest.raises(at.EtapaFalhouError, match="árvore com mudança"):
        r.instalar(at.Passo(), {})
    assert feito == ["install"]
    vao.motivo, vao.em_curso = "", True
    with pytest.raises(at.EsperaError, match="install em curso") as espera:
        r.instalar(at.Passo(), {})
    assert espera.value.livre() is False
    assert feito == ["install"]
    vao.em_curso, vao.nota = False, ["o install saiu com o código 1"]
    with pytest.raises(at.EtapaFalhouError, match="código 1"):
        r.instalar(at.Passo(), {})


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_a_subida_pelo_apt_leva_as_travas_da_reinstalacao(raiz: LarI12) -> None:
    for args in (("apt-baixar", "nvidia"), ("apt-instalar", "nvidia"), ("apt-baixar", "kernel"),
                 ("apt-baixar", "sistema"), ("apt-instalar", "sistema")):
        feito = raiz.rodar(*args)
        assert feito.returncode == 0, (args, feito.stderr)
    apt = raiz.lidas("apt-get")
    assert len(apt) == 5, apt
    assert all(o in linha for linha in apt for o in AUTENTICACAO), apt
    assert all(" full-upgrade" in linha for linha in apt[3:]), apt
    raiz.estado = str(raiz.base / "estado")
    assert raiz.rodar("apt-instalar", "nvidia").returncode == 0
    raiz.duble("apt-get", 'case "$*" in "-s autoremove") echo "Remv libtrocada2 [1]" ;;'
                          ' "-s remove libtrocada2") echo "Remv libtrocada2 [1]" ;; esac')
    feito = raiz.rodar("apt-limpar")
    assert feito.returncode == 0, feito.stderr
    limpar = raiz.lidas("apt-get")[-1]
    assert limpar.endswith(" remove libtrocada2") and "--purge" not in limpar
    assert all(o in limpar for o in AUTENTICACAO if o != " --no-remove "), limpar


SEGURA_O_SISTEMA = "bluez libbluetooth3 linux-system76 nvidia-driver-595 libnvidia-gl-595"


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_o_hold_do_ajudante_que_morreu_se_solta_no_proximo_verbo(raiz: LarI12) -> None:
    import fcntl
    import signal

    raiz.estado = str(raiz.base / "estado")
    raiz.duble("apt-get", "kill -KILL $PPID")
    morto = raiz.rodar("apt-instalar", "sistema")
    assert morto.returncode != 0
    assert raiz.lidas("apt-mark hold") == [f"apt-mark hold {SEGURA_O_SISTEMA}"]
    assert raiz.lidas("apt-mark unhold") == [], "morto no meio: o hold ficou"
    registro = Path(raiz.estado) / "segurados-pelo-ajudante"
    assert registro.read_text().split() == SEGURA_O_SISTEMA.split()
    raiz.duble("apt-get")
    with (Path(raiz.estado) / "hold.trava").open("w") as trava:
        def _estourou(_sinal: int, _quadro: object) -> None:
            raise TimeoutError("a trava do hold seguiu presa 30 s depois do verbo morto")

        anterior = signal.signal(signal.SIGALRM, _estourou)
        signal.alarm(30)
        try:
            fcntl.flock(trava, fcntl.LOCK_EX)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, anterior)
        assert raiz.rodar("apt-lista").returncode == 0
        assert raiz.lidas("apt-mark unhold") == [], "outro ajudante vivo: o hold é dele"
    feito = raiz.rodar("apt-lista")
    assert feito.returncode == 0, feito.stderr
    assert raiz.lidas("apt-mark unhold") == [f"apt-mark unhold {SEGURA_O_SISTEMA}"]
    assert "bluez libbluetooth3" in feito.stdout
    assert not registro.exists()
    assert raiz.rodar("apt-instalar", "sistema").returncode == 0
    assert raiz.lidas("apt-mark unhold")[-1] == f"apt-mark unhold {SEGURA_O_SISTEMA}"
    assert not registro.exists(), "a subida que acaba solta e apaga o registro"
    assert raiz.segurados.read_text() == "", "o apt-mark de mentira solta o que segurou"


@pytest.mark.usefixtures("lar_i12")
@pytest.mark.usefixtures("trava_da_rede_i12")
def test_o_hold_orfao_se_solta_quando_o_apt_orfao_acaba_no_meio_do_proximo_verbo(
        raiz: LarI12) -> None:
    import time

    raiz.estado = str(raiz.base / "estado")
    raiz.duble("apt-get", "kill -KILL $PPID")
    assert raiz.rodar("apt-instalar", "sistema").returncode != 0
    assert raiz.segurados.read_text().split() == SEGURA_O_SISTEMA.split()
    raiz.duble("apt-get")
    orfao = subprocess.Popen(["flock", str(Path(raiz.estado) / "hold.trava"), "sleep", "2"])
    try:
        time.sleep(0.5)
        feito = raiz.rodar("apt-instalar", "sistema")
    finally:
        orfao.wait(timeout=30)
    assert feito.returncode == 0, feito.stderr
    assert "soltos do ajudante que saiu no meio: bluez libbluetooth3" in feito.stdout, feito.stdout
    assert raiz.segurados.read_text() == "", "nada fica segurado depois da subida"
    assert not (Path(raiz.estado) / "segurados-pelo-ajudante").exists()


MACS = [f"aa:bb:cc:00:00:0{n}" for n in range(1, 5)]


PRAZO_DO_EVENTO_S = 1.0


PASSO_S = 0.005


PASSADAS_DO_LACO = 8


ESPERA_DA_VOLTA_S = 0.8


PRAZO_S = 6.0


TETO_S = 0.1


PRESO_S = 0.3


RECUO_LONGO_S = 3.0


_DERRUBAR_REAL = oce.derrubar_o_radio


def _esperar(pronto: Callable[[], bool], prazo_s: float = PRAZO_S) -> bool:
    fim = time.monotonic() + prazo_s
    while not pronto():
        if time.monotonic() >= fim:
            return False
        time.sleep(PASSO_S)
    return True


async def _esperar_no_laco(pronto: Callable[[], bool], prazo_s: float = PRAZO_S) -> bool:
    fim = time.monotonic() + prazo_s
    while not pronto():
        if time.monotonic() >= fim:
            return False
        await asyncio.sleep(PASSO_S)
    return True


def _aberturas_prontas(ctl: PyDualSenseController) -> bool:
    return all(a.pronta.is_set() for a in list(ctl._abrindo.values()))


@pytest.fixture
def _sem_o_inventario_do_input_de_verdade(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(evdev_reader, "discover_gamepads", lambda **_k: [])


@pytest.fixture()
def teto_curto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(backend_mod, "TETO_DA_ABERTURA_NA_VOLTA_SEC", TETO_S)


class Controle:
    def __init__(self, ligado: bool) -> None:
        self.ligado = ligado
        self.connects: list[float] = []
        self.primary_uniq = None

    def connect(self) -> None:
        self.connects.append(time.monotonic())

    def is_connected(self) -> bool:
        return self.ligado

    def get_transport(self) -> str:
        return "usb"


def _daemon(controle: Any) -> tuple[SimpleNamespace, ThreadPoolExecutor]:
    fios = ThreadPoolExecutor(2)
    parar = asyncio.Event()

    async def _bloqueante(funcao: Any, *args: Any) -> Any:
        return await asyncio.get_running_loop().run_in_executor(fios, funcao, *args)

    daemon = SimpleNamespace(
        controller=controle,
        bus=EventBus(),
        store=None,
        _stop_event=parar,
        _is_stopping=parar.is_set,
        _run_blocking=_bloqueante,
        _arm_input_grace=lambda: None,
        is_native_mode=lambda: False,
        _tasks=[],
    )
    return daemon, fios


@pytest.fixture
def raizes(tmp_path: Path) -> Iterator[Path]:
    nos = tmp_path / "dev"
    entradas = nos / "input"
    entradas.mkdir(parents=True)
    while ode.armado():
        ode.desarmar()
    assert ode.armar(entradas=str(entradas), nos=str(nos)), "o inotify não armou"
    try:
        yield nos
    finally:
        while ode.armado():
            ode.desarmar()


async def _nasce_e_mede(nos: Path, *, online: bool, nome: str) -> float:
    controle = Controle(online)
    daemon, fios = _daemon(controle)
    watch = InputDirWatch(root=str(nos / "input"))
    tarefa = asyncio.create_task(conn.reconnect_loop(daemon, input_watch=watch))
    assert await _esperar_no_laco(lambda: len(controle.connects) >= 1), "a volta não começou"
    antes = len(controle.connects)
    comeco = time.monotonic()
    (nos / "input" / nome).write_text("")
    await _esperar_no_laco(lambda: len(controle.connects) != antes, 8.0)
    gasto = time.monotonic() - comeco
    daemon._stop_event.set()
    tarefa.cancel()
    await asyncio.gather(tarefa, return_exceptions=True)
    fios.shutdown(wait=False)
    return gasto


@pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")
class TestAVoltaAcordaPeloEvento:
    @pytest.mark.parametrize("online", [False, True], ids=["sem-controle", "com-controle"])
    def test_o_no_que_nasce_acorda_a_volta_sem_esperar_o_passo(
        self, raizes: Path, online: bool
    ) -> None:
        gasto = asyncio.run(_nasce_e_mede(raizes, online=online, nome="event7"))
        assert gasto < PRAZO_DO_EVENTO_S, (
            f"o nó nasceu e a volta levou {gasto:.2f} s: dormiu o passo, sem ouvir o inotify"
        )

    def test_o_netlink_toca_o_mesmo_sino(self) -> None:
        async def _ensaio() -> bool:
            daemon = SimpleNamespace()
            daemon._sino_da_volta = conn.SinoDaVolta(asyncio.get_running_loop())
            ouvido._avisar_a_volta(
                daemon, b"bind@/x\0ACTION=bind\0SUBSYSTEM=hid\0DRIVER=playstation\0"
            )
            return await daemon._sino_da_volta.esperar(None, PRAZO_DO_EVENTO_S)

        assert asyncio.run(_ensaio())

    def test_o_netlink_nao_toca_com_o_que_nao_e_controle_nem_barramento(self) -> None:
        async def _ensaio() -> bool:
            daemon = SimpleNamespace()
            daemon._sino_da_volta = conn.SinoDaVolta(asyncio.get_running_loop())
            ouvido._avisar_a_volta(daemon, b"add@/x\0ACTION=add\0SUBSYSTEM=net\0")
            return await daemon._sino_da_volta.esperar(None, 0.05)

        assert not asyncio.run(_ensaio())

    def test_o_usb_entrou_chega_ao_relogio_pela_porta(self) -> None:
        rel.RELOGIO.limpar()
        linhas: list[dict[str, Any]] = []
        relogio = rel.RelogioDaConexao(dizer=lambda _nome, **campos: linhas.append(campos))
        ouvido.RELOGIO, velho = relogio, ouvido.RELOGIO
        try:
            ouvido._avisar_a_volta(
                SimpleNamespace(),
                b"add@/d/3-4.1.3\0ACTION=add\0SUBSYSTEM=usb\0DEVTYPE=usb_device\0"
                b"PRODUCT=54c/ce6/100\0DEVPATH=/devices/usb3/3-4/3-4.1/3-4.1.3\0",
            )
        finally:
            ouvido.RELOGIO = velho
        assert "3-4.1.3" in relogio._usb

    def test_o_inotify_acorda_mesmo_quando_outro_fio_drenou_antes(self, raizes: Path) -> None:
        async def _ensaio() -> bool:
            controle = Controle(False)
            daemon, fios = _daemon(controle)
            desfazer = conn._armar_o_sino(daemon)
            try:
                (raizes / "input" / "event9").write_text("")
                dono = ode.dono_armado()
                assert dono is not None
                await asyncio.to_thread(dono.drenar)
                return await daemon._sino_da_volta.esperar(None, PRAZO_DO_EVENTO_S)
            finally:
                desfazer()
                fios.shutdown(wait=False)

        assert asyncio.run(_ensaio())

    def test_a_volta_solta_o_inotify_antes_de_o_dono_fechar(self, raizes: Path) -> None:
        async def _ensaio() -> None:
            daemon, fios = _daemon(Controle(False))
            dono = ode.dono_armado()
            assert dono is not None
            desfazer = conn._armar_o_sino(daemon)
            assert dono._ouvintes
            desfazer()
            assert not dono._ouvintes
            assert daemon._sino_da_volta is None
            assert not asyncio.get_running_loop().remove_reader(dono.descritor)
            fios.shutdown(wait=False)

        asyncio.run(_ensaio())

    def test_o_passo_de_reserva_continua_sem_evento(self) -> None:
        async def _ensaio() -> bool:
            daemon, fios = _daemon(Controle(True))
            daemon._sino_da_volta = conn.SinoDaVolta(asyncio.get_running_loop())
            comeco = time.monotonic()
            tocou = await conn._wait_or_stop(daemon, 0.05)
            fios.shutdown(wait=False)
            assert 0.04 <= time.monotonic() - comeco < 0.5
            return tocou

        assert asyncio.run(_ensaio()) is False


class Vpad:
    player = 1

    def set_motion_streaming(self, _ligado: bool) -> None:
        return None


@pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")
class TestOLeitorNaoDormeORecuo:
    @pytest.fixture(autouse=True)
    def _recuo_longo(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(prr, "_BACKOFF_START_S", RECUO_LONGO_S)
        monkeypatch.setattr(prr, "_BACKOFF_MAX_S", RECUO_LONGO_S)

    def _leitor(self) -> tuple[prr.PhysicalReportReader, dict[str, Any], threading.Event]:
        estado: dict[str, Any] = {"no": None}
        aberto = threading.Event()
        leitor_r, escritor = os.pipe()
        self._fds = (leitor_r, escritor)

        def abrir(_caminho: str) -> int:
            aberto.set()
            return os.dup(leitor_r)

        leitor = prr.PhysicalReportReader(
            lambda: estado["no"], Vpad(), opener=abrir, jogo_aberto=lambda: True
        )
        return leitor, estado, aberto

    def _no_recuo_longo(self, leitor: prr.PhysicalReportReader) -> None:
        leitor.start()
        assert _esperar(lambda: leitor._em_recuo), "o leitor não entrou no recuo"

    def teardown_method(self) -> None:
        for fd in getattr(self, "_fds", ()):
            os.close(fd)

    @pytest.mark.parametrize("corte", ["request_reopen", "acordar_quem_recua"])
    def test_o_pedido_corta_o_recuo(self, corte: str) -> None:
        leitor, estado, aberto = self._leitor()
        self._no_recuo_longo(leitor)
        estado["no"] = "/dev/hidraw9"
        comeco = time.monotonic()
        if corte == "request_reopen":
            leitor.request_reopen("primary_changed")
        else:
            prr.acordar_quem_recua()
        assert aberto.wait(1.0), "o recuo dormiu inteiro, surdo ao pedido"
        leitor.stop()
        assert time.monotonic() - comeco < 1.5

    def test_o_stop_corta_o_recuo(self) -> None:
        leitor, _estado, _aberto = self._leitor()
        self._no_recuo_longo(leitor)
        comeco = time.monotonic()
        leitor.stop()
        assert time.monotonic() - comeco < 1.0

    def test_o_aviso_que_cruza_a_entrada_do_recuo_nao_se_perde(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        leitor, _estado, _aberto = self._leitor()
        visto: list[bool] = []

        def contar() -> int:
            visto.append(leitor._em_recuo)
            return 1

        monkeypatch.setattr(prr, "_chamadas_do_acordar", contar)
        assert leitor._esperar_o_recuo(5.0, 0) == prr._BACKOFF_START_S
        assert visto[0], "o aviso entre a conferência e o recuo dormiria o recuo inteiro"

    def test_acordar_nao_mexe_em_quem_esta_lendo(self) -> None:
        leitor, estado, aberto = self._leitor()
        estado["no"] = "/dev/hidraw9"
        leitor.start()
        assert aberto.wait(1.0)
        aberto.clear()
        prr.acordar_quem_recua()
        assert not aberto.wait(0.3), "o aviso do recuo reabriu um leitor que lia"
        leitor.stop()


class _Handle:
    def __init__(self, path: bytes) -> None:
        self._pinned_path = path
        self.closed = False
        self.conType = SimpleNamespace(name="USB")
        self.state = SimpleNamespace()
        self.connected = True

    def close(self) -> None:
        self.closed = True


def _backend(
    chaves: list[tuple[str, bytes, bool]],
    demora: dict[bytes, float],
    *,
    com_volta: bool = True,
) -> tuple[PyDualSenseController, dict[bytes, _Handle]]:
    ctl = PyDualSenseController()
    ctl._enumerate_device_keys = lambda: chaves  # type: ignore[method-assign]
    if com_volta:
        ctl.ouvir_as_aberturas(lambda: None)
    abertos: dict[bytes, _Handle] = {}

    def abrir(path: bytes, *, is_edge: bool) -> _Handle:
        del is_edge
        time.sleep(demora.get(path, 0.02))
        abertos[path] = _Handle(path)
        return abertos[path]

    ctl._open_one = abrir  # type: ignore[method-assign]
    return ctl, abertos


def _quatro() -> list[tuple[str, bytes, bool]]:
    return [(mac, f"/ensaio/hidraw{n}".encode(), False) for n, mac in enumerate(MACS)]


@pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")
@pytest.mark.usefixtures("teto_curto")
class TestUmControleNaoSeguraOsOutros:
    @pytest.mark.parametrize("preso", range(4), ids=[f"preso-P{n + 1}" for n in range(4)])
    def test_um_init_preso_nao_atrasa_os_outros_tres(self, preso: int) -> None:
        chaves = _quatro()
        ctl, _abertos = _backend(chaves, {chaves[preso][1]: PRESO_S})
        ctl.connect()
        vivos = set(ctl._handles)
        assert vivos == {mac for mac, _p, _e in chaves} - {chaves[preso][0]}, (
            "um init preso segurou a volta"
        )
        assert ctl.falta_abrir_alguem()
        ctl.disconnect()

    def test_o_preso_entra_na_volta_seguinte_e_a_abertura_toca_o_sino(self) -> None:
        chaves = _quatro()
        ctl, _abertos = _backend(chaves, {chaves[2][1]: PRESO_S})
        toques: list[float] = []
        ctl.ouvir_as_aberturas(lambda: toques.append(time.monotonic()))
        ctl.connect()
        assert MACS[2] not in ctl._handles
        _esperar(lambda: len(toques) >= 1 and _aberturas_prontas(ctl))
        assert len(toques) == 1, "só a abertura deixada em voo acorda a volta"
        ctl.connect()
        assert set(ctl._handles) == set(MACS)
        assert not ctl.falta_abrir_alguem()
        ctl.disconnect()

    def test_cada_abertura_corre_no_proprio_fio(self) -> None:
        chaves = _quatro()
        ctl, _abertos = _backend(chaves, dict.fromkeys((p for _m, p, _e in chaves), TETO_S * 0.8))
        em_voo: list[int] = [0]
        pico: list[int] = [0]
        trava = threading.Lock()
        aberta = ctl._open_one

        def contar(path: bytes, *, is_edge: bool) -> _Handle:
            with trava:
                em_voo[0] += 1
                pico[0] = max(pico[0], em_voo[0])
            try:
                return aberta(path, is_edge=is_edge)
            finally:
                with trava:
                    em_voo[0] -= 1

        ctl._open_one = contar  # type: ignore[method-assign]
        ctl.connect()
        assert pico[0] == len(chaves), "abriu em série"
        assert set(ctl._handles) == set(MACS)
        ctl.disconnect()

    def test_o_controle_que_saiu_enquanto_abria_nao_fica_aberto(self) -> None:
        chaves = _quatro()[:2]
        ctl, abertos = _backend(chaves, {chaves[1][1]: TETO_S * 2})
        ctl.connect()
        ctl._enumerate_device_keys = lambda: chaves[:1]  # type: ignore[method-assign]
        assert _esperar(lambda: _aberturas_prontas(ctl) and chaves[1][1] in abertos)
        ctl.connect()
        assert set(ctl._handles) == {MACS[0]}
        assert abertos[chaves[1][1]].closed
        ctl.disconnect()

    def test_o_disconnect_fecha_o_que_estava_em_voo(self) -> None:
        chaves = _quatro()[:1]
        ctl, abertos = _backend(chaves, {chaves[0][1]: PRESO_S})
        ctl.connect()
        assert not ctl._handles
        ctl.disconnect()
        ctl._abrindo.clear()
        assert _esperar(lambda: chaves[0][1] in abertos and abertos[chaves[0][1]].closed), (
            "a abertura órfã vazou o handle"
        )

    def test_sem_volta_o_connect_espera_quem_abre(self) -> None:
        chaves = _quatro()[:2]
        ctl, _abertos = _backend(chaves, {chaves[1][1]: PRESO_S}, com_volta=False)
        ctl.connect()
        assert set(ctl._handles) == set(MACS[:2]), (
            "a CLI e o boot não têm volta seguinte para colher quem passou do teto"
        )
        assert not ctl.falta_abrir_alguem()
        ctl.disconnect()

    def test_a_abertura_que_termina_no_meio_da_espera_nao_derruba_o_connect(self) -> None:
        class Vira(threading.Event):
            def __init__(self) -> None:
                super().__init__()
                self.perguntas = 0

            def is_set(self) -> bool:
                self.perguntas += 1
                return self.perguntas > 1

        ctl = PyDualSenseController()
        ctl.ouvir_as_aberturas(lambda: None)
        pronta = backend_mod._Abertura("a", b"/a")
        pronta.pronta.set()
        virando = backend_mod._Abertura("b", b"/b", pronta=Vira())
        ctl._abrindo = {"a": pronta, "b": virando}
        ctl._esperar_as_aberturas()

    def test_quem_saiu_nao_apaga_a_falta_de_quem_ficou(self) -> None:
        chaves = _quatro()[:2]
        ctl, _abertos = _backend(chaves, dict.fromkeys((p for _m, p, _e in chaves), PRESO_S))
        terminaram: list[bytes] = []

        def abrir(path: bytes, *, is_edge: bool) -> _Handle:
            del is_edge
            time.sleep(PRESO_S)
            terminaram.append(path)
            if path == chaves[0][1]:
                raise OSError("sem permissão")
            return _Handle(path)

        ctl._open_one = abrir  # type: ignore[method-assign]
        ctl.connect()
        ctl._enumerate_device_keys = lambda: chaves[:1]  # type: ignore[method-assign]
        assert _esperar(lambda: len(terminaram) == 2 and _aberturas_prontas(ctl))
        ctl.connect()
        assert ctl.falta_abrir_alguem(), "o que saiu calou a tentativa de quem ficou"
        ctl.disconnect()

    def test_a_abertura_que_falha_fica_pendente_e_vai_ao_diario(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        chaves = _quatro()[:1]
        ctl, _abertos = _backend(chaves, {})

        def explode(_path: bytes, *, is_edge: bool) -> _Handle:
            del is_edge
            raise OSError("sem permissão")

        ctl._open_one = explode  # type: ignore[method-assign]
        ctl.connect()
        assert not ctl._handles
        assert ctl.falta_abrir_alguem()

    @pytest.mark.parametrize("online", [False, True], ids=["sem-controle", "com-outro-controle"])
    def test_a_volta_tenta_de_novo_sem_esperar_o_passo_cego(self, online: bool) -> None:
        class ControleQueFalha(Controle):
            def falta_abrir_alguem(self) -> bool:
                return len(self.connects) < 3

        async def _ensaio() -> list[float]:
            controle = ControleQueFalha(online)
            daemon, fios = _daemon(controle)
            tarefa = asyncio.create_task(
                conn.reconnect_loop(daemon, input_watch=InputDirWatch(root="/nao-existe"))
            )
            await _esperar_no_laco(lambda: len(controle.connects) >= 3, 3.0)
            daemon._stop_event.set()
            tarefa.cancel()
            await asyncio.gather(tarefa, return_exceptions=True)
            fios.shutdown(wait=False)
            return controle.connects

        assert len(asyncio.run(_ensaio())) >= 3, "a tentativa dormiu o passo de 5 s"


@pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")
class TestOKernelAindaCria:
    def _sysfs(self, tmp_path: Path, *, uniq: str, driver: str) -> Path:
        aparelho = tmp_path / "hid"
        aparelho.mkdir()
        (aparelho / "uevent").write_text(f"HID_ID=0003:0000054C:00000CE6\nHID_UNIQ={uniq}\n")
        alvo = tmp_path / driver
        alvo.mkdir()
        (aparelho / "driver").symlink_to(alvo)
        no = tmp_path / "hidraw3"
        no.mkdir()
        (no / "device").symlink_to(aparelho)
        return tmp_path

    def test_sem_endereco_com_o_driver_a_meio_o_no_ainda_nao_e_controle(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        raiz = self._sysfs(tmp_path, uniq="", driver="playstation")
        monkeypatch.setattr(backend_mod.usb_pai, "RAIZ_HIDRAW", str(raiz))
        assert backend_mod._o_kernel_ainda_cria(b"/dev/hidraw3")

    def test_com_endereco_o_no_esta_pronto(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        raiz = self._sysfs(tmp_path, uniq=MACS[0], driver="playstation")
        monkeypatch.setattr(backend_mod.usb_pai, "RAIZ_HIDRAW", str(raiz))
        assert not backend_mod._o_kernel_ainda_cria(b"/dev/hidraw3")

    def test_sem_o_driver_do_controle_segue_o_fallback_de_sempre(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        raiz = self._sysfs(tmp_path, uniq="", driver="hid-generic")
        monkeypatch.setattr(backend_mod.usb_pai, "RAIZ_HIDRAW", str(raiz))
        assert not backend_mod._o_kernel_ainda_cria(b"/dev/hidraw3")

    def test_sysfs_ausente_nao_inventa_probe(self) -> None:
        assert not backend_mod._o_kernel_ainda_cria(b"/ensaio/hidraw0")


@pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")
class TestOCaboQueEspera:
    def _vigia_com(self, cabo: oce.CaboEmEspera) -> oce.VigiaDoCabo:
        vigia = oce.VigiaDoCabo()
        vigia.observar_os_cabos([cabo], 0.0)
        return vigia

    def _daemon_da_mesa(
        self, vigia: oce.VigiaDoCabo, mesa: list[dict[str, Any]], iniciadas: list[str]
    ) -> SimpleNamespace:
        controle = SimpleNamespace(
            describe_controllers=lambda: mesa,
            iniciar_troca_de_transporte=lambda par, motivo: iniciadas.append(par) or True,
        )
        return SimpleNamespace(
            controller=controle,
            _vigia_do_cabo_em_espera=vigia,
            is_native_mode=lambda: False,
        )

    def test_desistir_nao_prende_o_cabo_ate_o_replug(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        mac = MACS[0].replace(":", "")
        cabo = oce.CaboEmEspera("0003:054C:0CE6.0001", uniq=MACS[0])
        monkeypatch.setattr(oce, "cabos_em_espera", lambda: [cabo])
        monkeypatch.setattr(oce, "impedimentos_da_troca", lambda: [])
        vigia = oce.VigiaDoCabo()
        mesa: list[dict[str, Any]] = []
        iniciadas: list[str] = []
        daemon = self._daemon_da_mesa(vigia, mesa, iniciadas)

        assert conn._quem_passa_para_o_cabo(daemon, 1.0) == []
        assert vigia.esperando()[cabo.instancia] == oce.MOTIVO_SEM_GEMEO

        mesa.append({"connected": True, "uniq": mac, "transport": "bt", "battery_state": None})
        pedidos = conn._quem_passa_para_o_cabo(daemon, 2.0)
        assert [par for _cabo, par, _fonte in pedidos] == [mac], (
            "o gêmeo entrou na mesa e o cabo seguiu resolvido até sair da tomada"
        )
        assert cabo.instancia not in vigia.esperando()

    def test_o_teto_vence_e_o_mesmo_cabo_tenta_de_novo(self) -> None:
        mac = MACS[1].replace(":", "")
        cabo = oce.CaboEmEspera("0003:054C:0CE6.0002", uniq=MACS[1])
        vigia = self._vigia_com(cabo)
        vigia.derrubou(mac, 10.0)
        no_radio = {mac: None}
        cedo = vigia.decidir(cabo, no_radio=no_radio, agora=20.0)
        assert cedo.par is None and cedo.motivo == oce.MOTIVO_JA_DERRUBADO
        tarde = vigia.decidir(cabo, no_radio=no_radio, agora=10.0 + oce.TETO_POR_CONTROLE_S)
        assert tarde.par == mac

    def test_quem_espera_acorda_a_volta_no_prazo_e_uma_vez(self) -> None:
        cabo = oce.CaboEmEspera("0003:054C:0CE6.0003", uniq=None)
        vigia = self._vigia_com(cabo)
        vigia.adiar(cabo.instancia, oce.MOTIVO_SEM_GEMEO, 1.0)
        vigia.ultima_olhada = 2.0
        assert not vigia.quer_olhar_de_novo(3.0)
        prazo = 1.0 + oce.REOLHAR_QUEM_ESPERA_S
        assert vigia.quer_olhar_de_novo(prazo)
        vigia.ultima_olhada = prazo
        assert not vigia.quer_olhar_de_novo(prazo + 1.0)

    def test_o_cabo_que_sai_leva_o_motivo_junto(self) -> None:
        cabo = oce.CaboEmEspera("0003:054C:0CE6.0004", uniq=None)
        vigia = self._vigia_com(cabo)
        vigia.adiar(cabo.instancia, oce.MOTIVO_SEM_GEMEO, 1.0)
        vigia.observar_os_cabos([], 2.0)
        assert vigia.esperando() == {}

    def test_o_cabo_recusado_acorda_a_volta_pelo_proprio_cabo(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        hid = tmp_path / "0003:054C:0CE6.0005"
        hid.mkdir()
        (hid / "driver").write_text("playstation")
        monkeypatch.setattr(oce, "RAIZ_DO_BARRAMENTO_HID", str(tmp_path))
        daemon = SimpleNamespace(
            controller=SimpleNamespace(iniciar_troca_de_transporte=lambda *_a, **_k: True)
        )
        assert conn._um_cabo_ficou_sem_driver(daemon) is False
        (hid / "driver").unlink()
        assert conn._um_cabo_ficou_sem_driver(daemon) is True


@pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")
class TestOCaboQueEsperaApareceNaTela:
    def test_o_motivo_chega_a_tela_em_palavra_de_tela(self) -> None:
        vigia = oce.VigiaDoCabo()
        vigia.adiar("0003:054C:0CE6.0001", oce.MOTIVO_SEM_GEMEO, 1.0)
        vigia.adiar("0003:054C:0CE6.0002", oce.MOTIVO_MODO_NATIVO, 1.0)
        assert vigia.para_a_tela() == [
            {"instancia": "0003:054C:0CE6.0001", "motivo": "sem_gemeo"},
            {"instancia": "0003:054C:0CE6.0002", "motivo": "modo_nativo"},
        ]

    @pytest.mark.parametrize(
        "motivo",
        [
            "sem_gemeo", "modo_nativo", "sem_a_regra", "ja_derrubado", "sem_endereco",
            "o_radio_nao_soltou", "",
        ],
    )
    def test_o_cartao_tem_poucas_palavras_e_nenhuma_banida(self, motivo: str) -> None:
        dica = dicas.dica_do_cabo_em_espera("0003:054C:0CE6.0001", motivo)
        assert len(dica.titulo.split()) <= dicas.PALAVRAS_NO_TITULO
        assert dica.porque
        assert "mesa" not in f"{dica.titulo} {dica.porque}".lower()

    def test_todo_motivo_que_a_vigia_diz_tem_frase_propria(self) -> None:
        for motivo in oce._PORQUE_DA_TELA.values():
            assert motivo in dicas.PORQUE_DO_CABO, f"{motivo} cairia na frase genérica"

    def test_o_cabo_sem_endereco_nao_afirma_um_bluetooth_que_nao_ha(self) -> None:
        vigia = oce.VigiaDoCabo()
        cabo = oce.CaboEmEspera("0003:054C:0CE6.0007", uniq="")
        vigia.observar_os_cabos([cabo], 0.0)
        decisao = vigia.decidir(cabo, no_radio={}, agora=oce.ESPERA_PARA_SER_ORFAO_S)
        assert decisao.desistir and decisao.motivo == oce.MOTIVO_SEM_ENDERECO
        vigia.adiar(cabo.instancia, decisao.motivo, 1.0)
        assert vigia.para_a_tela()[0]["motivo"] == "sem_endereco"
        assert "Bluetooth" not in dicas.PORQUE_DO_CABO["sem_endereco"]
        assert "Bluetooth" not in dicas.PORQUE_DO_CABO_SEM_MOTIVO

    def test_quem_o_bluez_recusou_ate_o_fim_aparece_e_sem_martelo(self) -> None:
        vigia = oce.VigiaDoCabo()
        cabo = oce.CaboEmEspera("0003:054C:0CE6.0008", uniq=MACS[0])
        vigia.observar_os_cabos([cabo], 0.0)
        for _vez in range(oce.RECUSAS_ANTES_DE_DESISTIR):
            tenta = vigia.recusado(cabo.instancia, 0.0)
        assert not tenta
        assert vigia.observar_os_cabos([cabo], 600.0) == [], "o laço virou martelo"
        assert vigia.para_a_tela() == [
            {"instancia": cabo.instancia, "motivo": "o_radio_nao_soltou"}
        ]
        vigia.observar_os_cabos([], 601.0)
        assert vigia.para_a_tela() == []

    def test_a_aba_monta_um_cartao_por_cabo(self) -> None:
        cena = {"cabos_esperando": [{"instancia": "0003:054C:0CE6.0001", "motivo": "sem_gemeo"}]}
        cartoes = a08._a_dica_do_cabo(cena)
        assert [c.chave for c in cartoes] == ["cabo-em-espera:0003:054C:0CE6.0001"]
        assert a08._a_dica_do_cabo({}) == []

    def test_o_motivo_vai_no_hover_do_cartao(self) -> None:
        painel = dicas.montar([dicas.dica_do_cabo_em_espera("0003:054C:0CE6.0001", "sem_gemeo")])
        html = conexoes.html_das_dicas(painel)
        assert dicas.TITULO_DO_CABO_EM_ESPERA in html
        assert dicas.PORQUE_DO_CABO["sem_gemeo"] in html


class BlueZLento:
    def __init__(self, demora: float) -> None:
        self.demora = demora
        self.pedidos: list[str] = []
        self.trava_comum_do_radio = threading.Lock()

    def aparelhos(self) -> list[SimpleNamespace]:
        return [
            SimpleNamespace(endereco=m, conectado=True, caminho=f"/bluez/{m}") for m in MACS
        ]

    def desconectar(self, caminho: str, quem: str) -> SimpleNamespace:
        del quem
        with self.trava_comum_do_radio:
            self.pedidos.append(caminho)
            time.sleep(self.demora)
        return SimpleNamespace(feita=True, mensagem="", erro="")


@pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")
class TestATrocaNaoSeguraAVolta:
    def _mesa(self, quantos: int) -> tuple[Any, list[oce.CaboEmEspera], list[str]]:
        macs = [m.replace(":", "") for m in MACS[:quantos]]
        mesa = [
            {"connected": True, "uniq": mac, "transport": "bt", "battery_state": None}
            for mac in macs
        ]
        cabos = [
            oce.CaboEmEspera(f"0003:054C:0CE6.000{n}", uniq=MACS[n]) for n in range(quantos)
        ]
        iniciadas: list[str] = []
        controle = SimpleNamespace(
            describe_controllers=lambda: mesa,
            iniciar_troca_de_transporte=lambda par, motivo: iniciadas.append(par) or True,
            cancelar_troca_de_transporte=lambda par, motivo: None,
        )
        daemon = SimpleNamespace(controller=controle, is_native_mode=lambda: False)
        return daemon, cabos, iniciadas

    @pytest.mark.parametrize("quantos", [1, 2, 3, 4])
    def test_todos_trocam_na_mesma_volta(
        self, quantos: int, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        daemon, cabos, iniciadas = self._mesa(quantos)
        monkeypatch.setattr(oce, "cabos_em_espera", lambda: cabos)
        monkeypatch.setattr(oce, "impedimentos_da_troca", lambda: [])
        bluez = BlueZLento(0.05)
        monkeypatch.setattr(
            oce, "derrubar_o_radio", lambda uniq, leitor=None: _derruba(bluez, uniq)
        )

        async def _ensaio() -> list[int]:
            conn._passar_os_cabos_sem_segurar_a_volta(daemon)
            return await asyncio.gather(*daemon._trocas_em_fundo)

        assert asyncio.run(_ensaio()) == [quantos] and len(iniciadas) == quantos
        assert len(bluez.pedidos) == quantos

    def test_a_volta_segue_enquanto_o_bluez_responde(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        daemon, cabos, iniciadas = self._mesa(1)
        monkeypatch.setattr(oce, "cabos_em_espera", lambda: cabos)
        monkeypatch.setattr(oce, "impedimentos_da_troca", lambda: [])
        bluez = BlueZLento(0.4)
        monkeypatch.setattr(
            oce, "derrubar_o_radio", lambda uniq, leitor=None: _derruba(bluez, uniq)
        )

        async def _ensaio() -> tuple[float, int]:
            daemon._sino_da_volta = conn.SinoDaVolta(asyncio.get_running_loop())
            comeco = time.monotonic()
            conn._passar_os_cabos_sem_segurar_a_volta(daemon)
            gasto = time.monotonic() - comeco
            assert await daemon._sino_da_volta.esperar(None, 2.0), "a troca não acordou a volta"
            await conn._soltar_a_troca_em_fundo(daemon)
            return gasto, len(iniciadas)

        gasto, marcadas = asyncio.run(_ensaio())
        assert marcadas == 1, "a troca tem de estar marcada antes de a volta olhar a mesa"
        assert len(bluez.pedidos) == 1, "o `Disconnect` não chegou ao BlueZ"
        assert gasto < 0.1, f"a volta ficou parada {gasto:.2f} s no Disconnect"


def _derruba(bluez: BlueZLento, uniq: str) -> tuple[bool, str]:
    return _DERRUBAR_REAL(uniq, leitor=bluez)


class _Pontas:
    def __init__(self, *, com_rota: bool = True, na_mesa: tuple[str, ...] = tuple(MACS)) -> None:
        self.com_rota = com_rota
        self.toques: list[str] = []
        self.cliques: list[str] = []
        self.pinturas: list[str] = []
        self.pontas = PontasDaChegada(
            pode=lambda: True,
            conectados=lambda: frozenset(na_mesa),
            jogo_escreve=lambda _u, _c: False,
            nota=lambda _u: 150,
            cor=lambda _u: (10, 20, 30),
            pintar=lambda uniq, _rgb: self.pinturas.append(uniq),
            devolver_a_luz=lambda: None,
            tocar=self._tocar,
            clicar=self.cliques.append,
            soltar_o_clique=lambda _u: None,
            dormir=lambda _s: None,
        )

    def _tocar(self, uniq: str, *_resto: Any) -> bool:
        if self.com_rota:
            self.toques.append(uniq)
        return self.com_rota


@pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")
class TestAChegadaRespondeNaHora:
    def test_o_toque_sai_na_borda_e_a_luz_e_o_clique_esperam_o_sossego(self) -> None:
        pontas = _Pontas()
        chegada = Chegada(pontas.pontas)
        chegada.chegou(MACS[0])
        assert chegada.responder() == 1
        assert pontas.toques == [MACS[0]]
        assert pontas.pinturas == [] and pontas.cliques == []
        feito = chegada.tocar()
        assert pontas.toques == [MACS[0]], "o Toque tocou duas vezes na mesma Chegada"
        assert feito[MACS[0]]["toque"] and pontas.cliques == [MACS[0]] and pontas.pinturas

    def test_sem_rota_o_toque_espera_a_haptica_subir(self) -> None:
        pontas = _Pontas(com_rota=False)
        chegada = Chegada(pontas.pontas)
        chegada.chegou(MACS[1])
        assert chegada.responder() == 0
        assert chegada.falta_o_toque
        pontas.com_rota = True
        assert chegada.responder() == 1
        assert not chegada.falta_o_toque

    @pytest.mark.parametrize("quantos", [1, 2, 3, 4])
    def test_cada_controle_tem_a_propria_resposta(self, quantos: int) -> None:
        pontas = _Pontas()
        chegada = Chegada(pontas.pontas)
        for mac in MACS[:quantos]:
            chegada.chegou(mac)
        assert chegada.responder() == quantos
        assert pontas.toques == MACS[:quantos]

    def test_quem_sai_e_volta_antes_do_sossego_sente_o_toque_de_novo(self) -> None:
        pontas = _Pontas()
        chegada = Chegada(pontas.pontas)
        chegada.chegou(MACS[0])
        assert chegada.responder() == 1
        chegada.chegou(MACS[0])
        assert chegada.falta_o_toque, "uma conexão nova ficou sem o Toque"
        assert chegada.responder() == 1

    def test_a_volta_chama_a_primeira_resposta(self) -> None:
        pontas = _Pontas()
        chegada = Chegada(pontas.pontas)
        chegada.chegou(MACS[0])

        async def _ensaio() -> None:
            daemon, fios = _daemon(Controle(True))
            daemon._chegada = chegada
            await conn.responder_a_chegada(daemon)
            fios.shutdown(wait=False)

        asyncio.run(_ensaio())
        assert pontas.toques == [MACS[0]]


class _Gerenciador:
    def dormir(self, _s: float) -> bool:
        return False


@pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")
class TestOSomAcordaComAMesa:
    def test_a_mesa_que_muda_acorda_som_microfone_e_leitores(self) -> None:
        chamadas: list[str] = []
        daemon = SimpleNamespace(
            _alto_falante_subsystem=SimpleNamespace(
                _acordar_a_volta=lambda quem: chamadas.append(f"som:{quem}")
            ),
            _bt_mic_subsystem=SimpleNamespace(
                acordar_a_volta=lambda quem: chamadas.append(f"mic:{quem}")
            ),
        )
        conn.avisar_que_a_mesa_mudou(daemon)  # type: ignore[arg-type]
        assert chamadas == ["som:mesa", "mic:mesa"]

    def test_a_troca_de_transporte_conta_como_mudanca_da_mesa(self) -> None:
        assert conn._avisar_quem_conectou(
            {"k": MACS[0]},
            {"k": MACS[0]},
            {"k": "bt"},
            {"k": "usb"},
        )

    def test_a_mesa_parada_nao_acorda_ninguem(self) -> None:
        assert not conn._avisar_quem_conectou(
            {"k": MACS[0]},
            {"k": MACS[0]},
            {"k": "usb"},
            {"k": "usb"},
        )

    def test_a_volta_do_som_acorda_sem_esperar_o_relogio(self) -> None:
        sub = af.AltoFalanteSubsystem.__new__(af.AltoFalanteSubsystem)
        sub._acordar = threading.Event()
        sub._parar = threading.Event()
        sub._acordar_a_volta("mesa")
        comeco = time.monotonic()
        assert sub._esperar_a_mesa_do_som(_Gerenciador()) is False
        assert time.monotonic() - comeco < PRAZO_DO_EVENTO_S

    def test_a_placa_que_nasce_acorda_a_volta_do_som(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        sub = af.AltoFalanteSubsystem.__new__(af.AltoFalanteSubsystem)
        sub._acordar = threading.Event()
        sub._parar = threading.Event()
        sub._placas_vistas = frozenset()
        monkeypatch.setattr(
            sub, "_as_placas_de_agora", lambda: frozenset({"alsa_output.usb-Sony_DualSense"})
        )
        monkeypatch.setattr(sub, "_a_mesa_do_som_mudou", lambda: False)
        sub._acordar.set()
        comeco = time.monotonic()
        assert sub._esperar_a_mesa_do_som(_Gerenciador()) is False
        assert time.monotonic() - comeco < PRAZO_DO_EVENTO_S

    def test_a_volta_do_microfone_acorda_sem_esperar_o_relogio(self) -> None:
        sub = mic.BtMicSubsystem()
        sub.acordar_a_volta("mesa")
        comeco = time.monotonic()
        sub._dormir(_Gerenciador())
        assert time.monotonic() - comeco < PRAZO_DO_EVENTO_S


@pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")
class TestORelogioDaConexao:
    def _relogio(self) -> tuple[rel.RelogioDaConexao, list[dict[str, Any]], dict[str, float]]:
        linhas: list[dict[str, Any]] = []
        agora = {"t": 100.0}
        relogio = rel.RelogioDaConexao(
            relogio=lambda: agora["t"], dizer=lambda _nome, **campos: linhas.append(campos)
        )
        return relogio, linhas, agora

    def test_uma_linha_com_cada_etapa_do_cabo(self) -> None:
        relogio, linhas, agora = self._relogio()
        relogio.usb_entrou("3-4.1.3")
        agora["t"] = 101.0
        relogio.marcar(MACS[0], rel.ABERTO, transporte="usb", no="3-4.1.3")
        agora["t"] = 101.2
        relogio.marcar(MACS[0], rel.CONECTADO, transporte="usb")
        for etapa in (rel.MOVIMENTO, rel.HAPTICA, rel.SOM, rel.MICROFONE):
            relogio.marcar(MACS[0], etapa)
        assert not linhas
        agora["t"] = 102.5
        relogio.marcar(MACS[0], rel.CHEGADA)
        assert len(linhas) == 1
        linha = linhas[0]
        assert linha["usb_entrou"] == 0 and linha["aberto"] == 1000
        assert linha["conectado"] == 1200 and linha["chegada"] == 2500
        assert linha["total_ms"] == 2500 and linha["faltam"] == []
        assert linha["uniq"] == "aa:bb:cc:00:00:01"

    def test_quatro_controles_nao_se_misturam(self) -> None:
        relogio, linhas, agora = self._relogio()
        for n, mac in enumerate(MACS):
            relogio.usb_entrou(f"3-{n}")
            agora["t"] += 0.5
            relogio.marcar(mac, rel.ABERTO, transporte="bt" if n % 2 else "usb", no=f"3-{n}")
        for mac in reversed(MACS):
            relogio.marcar(mac, rel.CONECTADO)
            for etapa in (rel.MOVIMENTO, rel.HAPTICA, rel.SOM, rel.MICROFONE, rel.CHEGADA):
                relogio.marcar(mac, etapa)
        assert len(linhas) == 4
        assert {linha["transporte"] for linha in linhas} == {"usb", "bt"}
        assert all(linha["faltam"] == [] for linha in linhas)

    def test_a_troca_nao_espera_a_chegada(self) -> None:
        relogio, linhas, _agora = self._relogio()
        relogio.marcar(MACS[0], rel.O_CABO_CHEGOU)
        relogio.marcar(MACS[0], rel.CONECTADO, transporte="usb")
        for etapa in (rel.MOVIMENTO, rel.HAPTICA, rel.SOM, rel.MICROFONE):
            relogio.marcar(MACS[0], etapa)
        assert len(linhas) == 1 and linhas[0]["faltam"] == []

    def test_no_teto_a_linha_sai_com_o_que_faltou(self) -> None:
        relogio, linhas, agora = self._relogio()
        relogio.marcar(MACS[0], rel.CONECTADO, transporte="bt")
        agora["t"] += rel.TETO_DAS_PECAS_S
        assert relogio.varrer() == 1
        assert linhas[0]["faltam"] == [rel.MOVIMENTO, rel.MICROFONE, rel.CHEGADA]

    def test_peca_sem_conexao_aberta_nao_abre_relogio(self) -> None:
        relogio, linhas, _agora = self._relogio()
        relogio.marcar(MACS[0], rel.MOVIMENTO)
        assert relogio.varrer() == 0 and not linhas

    def test_a_tentativa_que_falhou_antes_de_abrir_aparece_na_linha(self) -> None:
        relogio, linhas, _agora = self._relogio()
        relogio.marcar(MACS[0], rel.TENTATIVA_FALHOU)
        relogio.marcar(MACS[0], rel.TENTATIVA_FALHOU)
        assert relogio.varrer() == 0 and not linhas
        relogio.marcar(MACS[0], rel.ABERTO, transporte="bt")
        relogio.marcar(MACS[0], rel.CONECTADO)
        for etapa in (rel.MOVIMENTO, rel.MICROFONE, rel.CHEGADA):
            relogio.marcar(MACS[0], etapa)
        assert linhas[0]["falhas"] == 2

    def test_a_tentativa_que_falhou_aparece_na_linha(self) -> None:
        relogio, linhas, _agora = self._relogio()
        relogio.marcar(MACS[0], rel.ABERTO, transporte="bt")
        relogio.marcar(MACS[0], rel.TENTATIVA_FALHOU)
        relogio.marcar(MACS[0], rel.CONECTADO)
        for etapa in (rel.MOVIMENTO, rel.MICROFONE, rel.CHEGADA):
            relogio.marcar(MACS[0], etapa)
        assert linhas[0]["falhas"] == 1


class _HandleDeTransporte(_Handle):
    def __init__(self, path: bytes, transporte: str) -> None:
        super().__init__(path)
        self.conType = SimpleNamespace(name=transporte.upper())


MESAS = {
    "4-cabos": ("usb", "usb", "usb", "usb"),
    "3-cabos-1-radio": ("usb", "usb", "usb", "bt"),
    "2-e-2": ("usb", "bt", "usb", "bt"),
    "1-cabo-3-radios": ("bt", "bt", "usb", "bt"),
    "4-radios": ("bt", "bt", "bt", "bt"),
}


@pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")
@pytest.mark.usefixtures("teto_curto")
class TestOsQuatroJuntos:
    async def _plugar(
        self, transportes: tuple[str, ...], preso: int, monkeypatch: pytest.MonkeyPatch
    ) -> tuple[list[tuple[str, float]], PyDualSenseController, float, bool, int]:
        chaves = _quatro()
        ctl = PyDualSenseController()
        ctl._enumerate_device_keys = lambda: chaves  # type: ignore[method-assign]
        por_no = dict(zip((p for _m, p, _e in chaves), transportes, strict=True))
        no_preso = chaves[preso][1]
        solto = threading.Event()
        preso_abriu: list[bool] = []

        def abrir(path: bytes, *, is_edge: bool) -> _HandleDeTransporte:
            del is_edge
            if path == no_preso:
                solto.wait(PRAZO_S)
                preso_abriu.append(True)
            return _HandleDeTransporte(path, por_no[path])

        ctl._open_one = abrir  # type: ignore[method-assign]
        daemon, fios = _daemon(ctl)
        daemon._hidraw_broker_executor = fios

        async def _nada(*_a: Any, **_k: Any) -> int:
            return 0

        for nome in ("vigiar_escritor_cru", "carimbar_o_nascimento", "restore_last_profile",
                     "reaplicar_som_em_todos_os_alvos", "reapply_speaker_after_connect",
                     "reapply_mic_after_connect"):
            monkeypatch.setattr(conn, nome, _nada)
        monkeypatch.setattr(conn, "anunciar_a_chegada", lambda *_a, **_k: 0)
        fila = daemon.bus.subscribe(conn.EventTopic.CONTROLLER_CONNECTED)
        comeco = time.monotonic()
        tarefa = asyncio.create_task(
            conn.reconnect_loop(daemon, input_watch=InputDirWatch(root="/nao-existe"))
        )
        chegaram: list[tuple[str, float]] = []
        solto_em = 0.0
        preso_abriu_antes = False

        async def colher(quantos: int) -> None:
            while len(chegaram) < quantos and time.monotonic() - comeco < PRAZO_S:
                try:
                    evento = await asyncio.wait_for(fila.get(), PASSO_S * 10)
                except asyncio.TimeoutError:
                    continue
                chegaram.append((str(evento["uniq"]), time.monotonic() - comeco))

        await colher(3)
        antes_de_soltar = len(chegaram)
        preso_abriu_antes = bool(preso_abriu)
        solto_em = time.monotonic() - comeco
        solto.set()
        await colher(4)
        daemon._stop_event.set()
        tarefa.cancel()
        await asyncio.gather(tarefa, return_exceptions=True)
        fios.shutdown(wait=False)
        return chegaram, ctl, solto_em, preso_abriu_antes, antes_de_soltar

    @pytest.mark.parametrize("nome", list(MESAS))
    @pytest.mark.parametrize("preso", [0, 3], ids=["preso-P1", "preso-P4"])
    def test_um_preso_nao_segura_os_outros_e_entra_depois(
        self, nome: str, preso: int, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        rel.RELOGIO.limpar()
        chegaram, ctl, solto_em, preso_abriu_antes, antes_de_soltar = asyncio.run(
            self._plugar(MESAS[nome], preso, monkeypatch)
        )
        ctl.disconnect()
        conexoes_abertas = dict(rel.RELOGIO._abertas)
        rel.RELOGIO.limpar()
        for mac, transporte in zip(MACS, MESAS[nome], strict=True):
            conexao = conexoes_abertas[mac.replace(":", "")]
            assert {rel.ABERTO, rel.CONECTADO} <= set(conexao.marcas)
            assert conexao.transporte == transporte
        assert antes_de_soltar == 3, f"o preso segurou os outros: {chegaram}"
        assert len({uniq for uniq, _t in chegaram}) == 4, f"faltou controle: {chegaram}"
        assert not preso_abriu_antes, "o preso abriu antes de ser solto"
        assert chegaram[3][1] >= solto_em, f"o preso não pode ter chegado antes: {chegaram}"
        assert chegaram[3][1] - solto_em < ESPERA_DA_VOLTA_S, (
            f"a abertura que terminou não acordou a volta: {chegaram}"
        )


class ControleDaTroca(Controle):
    def __init__(self) -> None:
        super().__init__(True)
        self.iniciadas: list[str] = []

    def describe_controllers(self) -> list[dict[str, Any]]:
        return [{"connected": True, "uniq": MACS[0].replace(":", ""), "transport": "bt"}]

    def iniciar_troca_de_transporte(self, par: str, *, motivo: str) -> bool:
        del motivo
        self.iniciadas.append(par)
        return True


@pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")
class TestAVoltaDeVerdade:
    def test_a_volta_nao_para_no_disconnect(self, monkeypatch: pytest.MonkeyPatch) -> None:
        cabo = oce.CaboEmEspera("0003:054C:0CE6.0001", uniq=MACS[0])
        monkeypatch.setattr(oce, "cabos_em_espera", lambda: [cabo])
        monkeypatch.setattr(oce, "impedimentos_da_troca", lambda: [])
        solto = threading.Event()

        def derrubar(_uniq: str, leitor: Any = None) -> tuple[bool, str]:
            del leitor
            solto.wait(2.0)
            return True, ""

        monkeypatch.setattr(oce, "derrubar_o_radio", derrubar)

        async def _ensaio() -> tuple[float, ControleDaTroca]:
            controle = ControleDaTroca()
            daemon, fios = _daemon(controle)
            depois: list[float] = []
            original = conn._avisar_quem_conectou

            def _anotar(*args: Any) -> bool:
                depois.append(time.monotonic())
                return original(*args)

            monkeypatch.setattr(conn, "_avisar_quem_conectou", _anotar)
            tarefa = asyncio.create_task(
                conn.reconnect_loop(daemon, input_watch=InputDirWatch(root="/nao-existe"))
            )
            await _esperar_no_laco(lambda: bool(depois), 1.5)
            gasto = (depois[0] if depois else time.monotonic()) - controle.connects[0]
            solto.set()
            daemon._stop_event.set()
            tarefa.cancel()
            await asyncio.gather(tarefa, return_exceptions=True)
            fios.shutdown(wait=False)
            return gasto, controle

        gasto, controle = asyncio.run(_ensaio())
        assert controle.iniciadas == [MACS[0].replace(":", "")]
        assert gasto < 1.0, f"a volta ficou {gasto:.2f} s presa no Disconnect"

    def test_o_hid_que_perde_o_driver_acorda_a_espera_da_volta(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        cabos: list[oce.CaboEmEspera] = []
        monkeypatch.setattr(oce, "cabos_em_espera", lambda: list(cabos))

        async def _ensaio() -> tuple[bool, float]:
            daemon, fios = _daemon(ControleDaTroca())
            daemon._sino_da_volta = conn.SinoDaVolta(asyncio.get_running_loop())
            watch = InputDirWatch(root="/nao-existe")
            watch.poll()
            espera = asyncio.create_task(conn._wait_online_or_hotplug(daemon, watch))
            for _ in range(PASSADAS_DO_LACO):
                await asyncio.sleep(0)
            comeco = time.monotonic()
            cabos.append(oce.CaboEmEspera("0003:054C:0CE6.0001", uniq=MACS[0]))
            daemon._sino_da_volta.tocar("inotify")
            voltou = await asyncio.wait_for(espera, 3.0)
            fios.shutdown(wait=False)
            return voltou, time.monotonic() - comeco

        voltou, gasto = asyncio.run(_ensaio())
        assert voltou and gasto < 0.8, "a recusa do kernel dormiu o passo da volta"

    def test_a_espera_da_volta_varre_o_relogio(self, monkeypatch: pytest.MonkeyPatch) -> None:
        varridas: list[int] = []
        monkeypatch.setattr(rel.RELOGIO, "varrer", lambda: varridas.append(1) or 0)
        monkeypatch.setattr(conn, "TETO_DA_VOLTA_PELO_EVENTO_SEC", 0.1)
        monkeypatch.setattr(conn, "RECONNECT_ONLINE_CHECK_INTERVAL_SEC", 0.1)

        async def _ensaio() -> None:
            daemon, fios = _daemon(Controle(True))
            await conn._wait_online_or_hotplug(daemon, InputDirWatch(root="/nao-existe"))
            fios.shutdown(wait=False)

        asyncio.run(_ensaio())
        assert varridas, "a conexão que não fecha nunca sairia no diário"

    def test_o_toque_da_chegada_sai_antes_do_sossego(self) -> None:
        pontas = _Pontas(na_mesa=(MACS[0].replace(":", ""),))

        class ControleDaMesa(Controle):
            def __init__(self) -> None:
                super().__init__(False)
                self.handles: dict[str, str] = {}

            def connect(self) -> None:
                super().connect()
                if len(self.connects) > 1:
                    self.ligado = True
                    self.handles = {"k": MACS[0].replace(":", "")}

            def alvos_conectados(self) -> dict[str, str]:
                return self.handles

        async def _ensaio() -> float | None:
            controle = ControleDaMesa()
            daemon, fios = _daemon(controle)
            daemon._chegada = Chegada(pontas.pontas)
            tarefa = asyncio.create_task(
                conn.reconnect_loop(daemon, input_watch=InputDirWatch(root="/nao-existe"))
            )
            assert await _esperar_no_laco(lambda: len(controle.connects) >= 1)
            conn.acordar_a_volta(daemon, "abertura")
            comeco = time.monotonic()
            await _esperar_no_laco(lambda: bool(pontas.toques), 2.5)
            gasto = time.monotonic() - comeco if pontas.toques else None
            daemon._stop_event.set()
            tarefa.cancel()
            await asyncio.gather(tarefa, return_exceptions=True)
            fios.shutdown(wait=False)
            return gasto

        gasto = asyncio.run(_ensaio())
        assert gasto is not None and gasto < 1.0, f"o Toque esperou o sossego: {gasto}"
        assert pontas.pinturas == [], "a luz não espera menos que a rajada"

    def test_quem_chega_toca_o_sino_para_o_toque_nao_esperar_o_passo(self) -> None:
        async def _ensaio() -> bool:
            daemon, fios = _daemon(Controle(True))
            daemon._chegada = Chegada(_Pontas().pontas)
            daemon._sino_da_volta = conn.SinoDaVolta(asyncio.get_running_loop())
            assert conn.anunciar_a_chegada(daemon, {}, {"k": MACS[0]}) == 1
            tocou = await daemon._sino_da_volta.esperar(None, 0.05)
            fios.shutdown(wait=False)
            return tocou

        assert asyncio.run(_ensaio())

    def test_a_mesa_que_muda_na_volta_acorda_quem_esperava(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        avisos: list[int] = []
        monkeypatch.setattr(conn, "avisar_que_a_mesa_mudou", lambda _d: avisos.append(1))

        class ControleQueEntra(Controle):
            def alvos_conectados(self) -> dict[str, str]:
                return {"k": MACS[0]} if len(self.connects) > 1 else {}

        async def _ensaio() -> None:
            controle = ControleQueEntra(True)
            daemon, fios = _daemon(controle)
            tarefa = asyncio.create_task(
                conn.reconnect_loop(daemon, input_watch=InputDirWatch(root="/nao-existe"))
            )
            assert await _esperar_no_laco(lambda: len(controle.connects) >= 1)
            conn.acordar_a_volta(daemon, "abertura")
            await _esperar_no_laco(lambda: bool(avisos), 1.5)
            daemon._stop_event.set()
            tarefa.cancel()
            await asyncio.gather(tarefa, return_exceptions=True)
            fios.shutdown(wait=False)

        rel.RELOGIO.limpar()
        asyncio.run(_ensaio())
        rel.RELOGIO.limpar()
        assert avisos, "o controle entrou e som, microfone e movimento seguiram dormindo"


@pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")
class TestCadaPecaCarimbaORelogio:
    def _aberto(self, monkeypatch: pytest.MonkeyPatch, modulo: Any) -> rel.RelogioDaConexao:
        relogio = rel.RelogioDaConexao(dizer=lambda *_a, **_k: None)
        monkeypatch.setattr(modulo, "RELOGIO", relogio)
        relogio.marcar(MACS[0], rel.ABERTO, transporte="usb")
        return relogio

    def _marcas(self, relogio: rel.RelogioDaConexao) -> set[str]:
        return set(relogio._abertas[MACS[0].replace(":", "")].marcas)

    def test_a_rota_do_som(self, monkeypatch: pytest.MonkeyPatch) -> None:
        relogio = self._aberto(monkeypatch, afb)
        no = afb.SinkVirtualPipeWire(uniq=MACS[0], runner=lambda _argv: "42\n")
        assert no._subir_o_fio(["pactl", "load-module", "module-loopback", "source=a", "sink=b"])
        assert rel.SOM in self._marcas(relogio)

    def test_o_leitor_de_movimento(self, monkeypatch: pytest.MonkeyPatch) -> None:
        relogio = self._aberto(monkeypatch, prr)
        monkeypatch.setattr(prr, "uniq_do_hidraw", lambda _caminho: MACS[0])
        leitor_r, escritor = os.pipe()
        aberto = threading.Event()

        def abrir(_caminho: str) -> int:
            aberto.set()
            return os.dup(leitor_r)

        leitor = prr.PhysicalReportReader(
            lambda: "/dev/hidraw9", Vpad(), opener=abrir, jogo_aberto=lambda: True
        )
        try:
            leitor.start()
            assert aberto.wait(1.0)
            _esperar(lambda: rel.MOVIMENTO in self._marcas(relogio), 1.0)
        finally:
            leitor.stop()
            os.close(leitor_r)
            os.close(escritor)
        assert rel.MOVIMENTO in self._marcas(relogio)

    def test_a_haptica_do_cabo(self, monkeypatch: pytest.MonkeyPatch) -> None:
        relogio = self._aberto(monkeypatch, af)
        monkeypatch.setattr(afb, "sinks_com_motores", lambda _pergunta: [])
        sub = af.AltoFalanteSubsystem(daemon=None)
        sub._cabo = SimpleNamespace(aparelhos=lambda: {"placa-1": object()})

        def casar(*_args: Any) -> None:
            sub._aparelho_de = {MACS[0]: "placa-1", MACS[1]: "placa-2"}

        sub._casar_o_cabo = casar  # type: ignore[method-assign]
        sub._casar_as_pontes([])
        assert rel.HAPTICA in self._marcas(relogio)

    def test_o_microfone_do_cabo(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from hefesto_dualsense4unix.integrations import canal_do_microfone as canal
        from hefesto_dualsense4unix.integrations import eleicao_de_microfone as ele

        relogio = self._aberto(monkeypatch, mic)
        monkeypatch.setattr(bt_audio, "pactl_mudo", lambda: False)
        monkeypatch.setattr(ele, "fontes_de_captura_agora", lambda: ["alsa_input.dualsense"])
        monkeypatch.setattr(ele, "casamento_usb_agora", lambda _u: None)
        monkeypatch.setattr(canal, "de_pe", dict)
        monkeypatch.setattr(canal, "abrir", lambda *_a, **_k: SimpleNamespace(nome="canal"))
        monkeypatch.setattr(
            "hefesto_dualsense4unix.integrations.fontes_de_captura.escolher_fonte",
            lambda *_a: "alsa_input.dualsense",
        )
        monkeypatch.setattr(
            "hefesto_dualsense4unix.integrations.fontes_de_captura.sem_os_nos_nossos",
            lambda fontes: fontes,
        )
        sub = mic.BtMicSubsystem(registro=mic.RegistroDePedidosDeCanal())
        sub.uniqs_na_mesa = lambda: frozenset({MACS[0]})  # type: ignore[method-assign]
        sub._abrir_os_canais_do_cabo([MACS[0]])
        assert rel.MICROFONE in self._marcas(relogio)

    def test_o_microfone_do_radio(self, monkeypatch: pytest.MonkeyPatch) -> None:
        relogio = self._aberto(monkeypatch, mic)
        monkeypatch.setattr(bt_audio, "nos_dualsense_bluetooth", lambda: [])
        sub = mic.BtMicSubsystem(registro=mic.RegistroDePedidosDeCanal())
        sub._gerenciador = SimpleNamespace(
            pontes={MACS[0]: object()}, reconciliar=lambda _a: None, dormir=lambda _s: True
        )
        sub._registro.novidade.set()
        sub._loop()
        assert rel.MICROFONE in self._marcas(relogio)


@pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")
class TestOCaboQueEsperaChegaATela:
    def test_o_modo_nativo_e_a_regra_que_falta_tambem_aparecem(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        cabo = oce.CaboEmEspera("0003:054C:0CE6.0001", uniq=MACS[0])
        monkeypatch.setattr(oce, "cabos_em_espera", lambda: [cabo])
        controle = ControleDaTroca()
        daemon = SimpleNamespace(controller=controle, is_native_mode=lambda: True)
        assert conn._quem_passa_para_o_cabo(daemon, 1.0) == []
        vigia = conn.vigia_do_cabo_de(daemon)
        assert vigia.esperando()[cabo.instancia] == oce.MOTIVO_MODO_NATIVO
        daemon.is_native_mode = lambda: False
        monkeypatch.setattr(oce, "impedimentos_da_troca", lambda: ["sem a regra"])
        assert conn._quem_passa_para_o_cabo(daemon, 2.0) == []
        assert vigia.esperando()[cabo.instancia] == oce.MOTIVO_SEM_A_REGRA

    def test_o_estado_do_daemon_leva_o_cabo_que_espera(self, tmp_path: Path) -> None:
        vigia = oce.VigiaDoCabo()
        vigia.adiar("0003:054C:0CE6.0001", oce.MOTIVO_SEM_GEMEO, 1.0)
        ctl = PyDualSenseController()
        servidor = IpcServer(
            controller=ctl,
            store=StateStore(),
            profile_manager=ProfileManager(controller=ctl, store=StateStore()),
            socket_path=tmp_path / "h.sock",
            daemon=None,
        )
        servidor.daemon = MagicMock(_vigia_do_cabo_em_espera=vigia, _last_state=None)
        chamada = getattr(servidor, "_handle_daemon_" + "state" + "_full")
        resposta = asyncio.run(chamada({}))
        assert resposta["cabos_esperando"] == [
            {"instancia": "0003:054C:0CE6.0001", "motivo": "sem_gemeo"}
        ]

    def test_a_cena_das_conexoes_leva_o_cabo_que_espera(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from hefesto_dualsense4unix.integrations.mesa_de_radio import Mesa
        from hefesto_dualsense4unix.interface import pacotes
        from hefesto_dualsense4unix.interface.pacotes import em_fundo
        from hefesto_dualsense4unix.utils.maquina import MaquinaConfig

        monkeypatch.setattr(em_fundo, "_FUNDO", {})
        for nome in ("_ABERTO", "_CENA_NA_TELA", "_NIVEL_NA_TELA"):
            monkeypatch.setattr(a08, nome, {})
        monkeypatch.setattr(em_fundo, "LER_NA_HORA", True)
        monkeypatch.setattr(a08, "_mesa_do_radio", lambda recarregar=False: Mesa())
        monkeypatch.setattr(em_fundo, "ler_o_bluez", lambda: ((), ()))
        monkeypatch.setattr(a08, "_ler_a_maquina", lambda: (MaquinaConfig(), {}))
        monkeypatch.setattr(a08, "_ler_o_wifi", lambda: None)
        monkeypatch.setattr(a08, "_ler_os_zumbis", lambda: {})
        espera = [{"instancia": "0003:054C:0CE6.0001", "motivo": "sem_gemeo"}]
        cena = a08.cena_do_radio(
            pacotes.Contexto(
                state={"controllers": [], "cabos_esperando": espera}, mesa=[], conectados=[]
            )
        )
        assert cena["cabos_esperando"] == espera


@pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")
class TestOEnumerarNaoAbreOQueOKernelAindaCria:
    def test_o_no_a_meio_da_probe_fica_de_fora_e_os_outros_seguem(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        lista = [
            SimpleNamespace(
                vendor_id=0x054C, product_id=0x0CE6, path=b"/dev/hidraw1", serial_number=""
            ),
            SimpleNamespace(
                vendor_id=0x054C, product_id=0x0CE6, path=b"/dev/hidraw2", serial_number=MACS[0]
            ),
        ]
        monkeypatch.setattr(backend_mod, "_hidraws_da_sony", lambda: lista)
        monkeypatch.setattr(backend_mod, "_is_virtual_hidraw", lambda _p: False)
        monkeypatch.setattr(
            backend_mod, "_o_kernel_ainda_cria", lambda path: path == b"/dev/hidraw1"
        )
        chaves = PyDualSenseController._enumerate_device_keys()
        assert [key for key, _p, _e in chaves] == [MACS[0]]


RAIZ_DO_REPO = Path(__file__).resolve().parents[2]


PARTIDA_COM_O_QUIRK = "quiet usbcore.quirks=0bda:8153:k,054c:0ce6:gn splash"


PARTIDA_SEM_O_QUIRK = "quiet usbcore.quirks=0bda:8153:k splash"


SYSFS_COM_O_QUIRK = "0bda:8153:k,054c:0ce6:gn\n"


def _maquina_do_quirk(raiz: Path, backend: str, partida: str = PARTIDA_SEM_O_QUIRK,
                      sysfs: str = "0bda:8153:k\n") -> tuple[list[str], Path]:
    bin_dir = raiz / "bin"
    bin_dir.mkdir(parents=True)
    for nome in ("python3", "grep", "cut", "tr", "cat", "sed", "head"):
        alvo = sys.executable if nome == "python3" else shutil.which(nome)
        assert alvo, nome
        (bin_dir / nome).symlink_to(alvo)
    diario = raiz / "kernelstub.log"
    (bin_dir / "kernelstub").write_text(
        f'#!{shutil.which("bash")}\nprintf "%s\\n" "$*" >> {diario}\n', encoding="utf-8")
    (bin_dir / "kernelstub").chmod(0o755)
    etc = raiz / "etc"
    lugares = {
        "kernelstub": etc / "kernelstub/configuration",
        "grub": etc / "default/grub",
        "systemd-boot": etc / "kernel/cmdline",
    }
    arquivo = lugares[backend]
    arquivo.parent.mkdir(parents=True)
    if backend == "kernelstub":
        arquivo.write_text(json.dumps(
            {"user": {"kernel_options": partida.split()}}), encoding="utf-8")
    elif backend == "grub":
        arquivo.write_text(f'GRUB_CMDLINE_LINUX_DEFAULT="{partida}"\n', encoding="utf-8")
    else:
        arquivo.write_text(partida + "\n", encoding="utf-8")
    sysq = raiz / "sys/module/usbcore/parameters/quirks"
    sysq.parent.mkdir(parents=True)
    sysq.write_text(sysfs, encoding="ascii")
    (raiz / "proc").mkdir()
    (raiz / "proc/cmdline").write_text(partida + "\n", encoding="utf-8")
    argumentos = ["--raiz", str(raiz), "--kernelstub-conf", str(lugares["kernelstub"]),
                  "--grub-conf", str(lugares["grub"]),
                  "--kernel-cmdline", str(lugares["systemd-boot"]), "--sysfs", str(sysq)]
    return argumentos, arquivo


def _tokens_da_partida(arquivo: Path, backend: str, raiz: Path) -> list[str]:
    if backend == "kernelstub":
        return [ln.split(" ", 1)[1] for ln in
                (raiz / "kernelstub.log").read_text(encoding="utf-8").splitlines()]
    texto = arquivo.read_text(encoding="utf-8")
    return texto.split('"')[1].split() if backend == "grub" else texto.split()


def _sysfs(raiz: Path) -> str:
    return (raiz / "sys/module/usbcore/parameters/quirks").read_text(encoding="ascii")


@pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")
class TestOQuirkDoCaboFicaNaPartida:
    @pytest.mark.parametrize("backend", ["kernelstub", "grub", "systemd-boot"])
    def test_a_partida_ganha_o_quirk_e_guarda_o_terceiro(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str], backend: str,
    ) -> None:
        argumentos, arquivo = _maquina_do_quirk(tmp_path, backend)
        monkeypatch.setenv("PATH", str(tmp_path / "bin"))
        antes = arquivo.read_text(encoding="utf-8")
        assert kc.main(["quirk-ver", *argumentos]) == 0
        visto = capsys.readouterr().out
        assert arquivo.read_text(encoding="utf-8") == antes, "o quirk-ver não escreve"
        assert _sysfs(tmp_path) == "0bda:8153:k\n", "o quirk-ver não escreve"
        assert f"falta\t{backend}\t" in visto and "sysfs\t" in visto, visto

        tira, poe = kc.plano_do_quirk(PARTIDA_SEM_O_QUIRK.split())
        assert (tira, poe) == (["usbcore.quirks=0bda:8153:k"],
                               ["usbcore.quirks=0bda:8153:k,054c:0ce6:gn"])
        pedido = [x for t in tira for x in ("--tira", t)] + ["--poe", poe[0]]
        assert kc.main(["escrever", "--backend", backend, *pedido, *argumentos]) == 0
        tokens = _tokens_da_partida(arquivo, backend, tmp_path)
        if backend == "kernelstub":
            assert sorted(tokens) == sorted([*tira, *poe]), tokens
        else:
            assert tokens == PARTIDA_COM_O_QUIRK.split(), tokens

    def test_o_sysfs_ganha_o_quirk_sem_reiniciar(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        argumentos, _arquivo = _maquina_do_quirk(tmp_path, "grub")
        monkeypatch.setenv("PATH", str(tmp_path / "bin"))
        assert kc.main(["quirk-sysfs", *argumentos]) == 0
        assert _sysfs(tmp_path) == SYSFS_COM_O_QUIRK

    def _rodar_o_passo_do_install(self, raiz: Path, argumentos: list[str], ensaio: bool) -> str:
        texto = (RAIZ_DO_REPO / "install.sh").read_text(encoding="utf-8")
        funcao = re.search(r"^por_o_quirk_do_usb_neste_boot\(\) \{\n.*?^\}\n", texto,
                           re.S | re.M)
        assert funcao is not None, "o passo que põe o quirk no sysfs saiu do install.sh"
        assert re.search(r"^    por_o_quirk_do_usb_neste_boot$", texto, re.M), (
            "o install não chama mais o passo que põe o quirk no sysfs")
        extras = " ".join(f"'{a}'" for a in [*argumentos, "--proc-cmdline",
                                              str(raiz / "proc/cmdline")])
        roteiro = (
            "warn() { printf 'aviso: %s\\n' \"$*\"; }\n"
            "_faria_root() { printf 'FARIA: %s\\n' \"$*\"; }\n"
            "sudo() { [[ \"$1\" == -n ]] && shift; \"$@\"; }\n"
            f"python3() {{ command python3 \"$@\" {extras}; }}\n"
            + funcao.group(0) + "por_o_quirk_do_usb_neste_boot\n"
        )
        env = {"PATH": str(raiz / "bin"), "ROOT_DIR": str(RAIZ_DO_REPO),
               "DRY_RUN": "1" if ensaio else "0"}
        return subprocess.run([shutil.which("bash") or "/bin/bash", "-c", roteiro],
                              capture_output=True, text=True, timeout=60, check=True,
                              env=env).stdout

    def test_o_install_poe_no_sysfs_e_o_ensaio_so_diz(self, tmp_path: Path) -> None:
        argumentos, _arquivo = _maquina_do_quirk(tmp_path, "grub")

        ensaio = self._rodar_o_passo_do_install(tmp_path, argumentos, ensaio=True)
        assert "FARIA: pôr o usbcore.quirks do Hefesto neste boot" in ensaio, ensaio
        assert _sysfs(tmp_path) == "0bda:8153:k\n"

        feito = self._rodar_o_passo_do_install(tmp_path, argumentos, ensaio=False)
        assert "neste boot:" in feito and "aviso" not in feito, feito
        assert _sysfs(tmp_path) == SYSFS_COM_O_QUIRK

        de_novo = self._rodar_o_passo_do_install(tmp_path, argumentos, ensaio=False)
        assert "já vale neste boot" in de_novo, de_novo

    def test_o_install_nunca_tira_o_quirk_do_cabo(self) -> None:
        install = (RAIZ_DO_REPO / "install.sh").read_text(encoding="utf-8")
        assert "quirk-remover" not in install, QUIRK_DO_CABO
        assert "tirar_o_quirk" not in install, QUIRK_DO_CABO
        assert re.search(r'step "3e-quirk" "o usbcore.quirks do Hefesto vale já', install)

    def test_o_produto_poe_o_gn_do_cabo_em_toda_partida(self) -> None:
        assert kc.HEFESTO_QUIRK_IDS == ("054c:0ce6:gn",)
        for partida in ("quiet", PARTIDA_COM_O_QUIRK, PARTIDA_SEM_O_QUIRK,
                        "usbcore.quirks=054c:0ce6:g", "usbcore.quirks=054c:0df2:gn"):
            for com_bateria in (False, True):
                tokens = partida.split()
                final = kc.apply_plan(tokens, kc.plan_tokens(tokens, com_bateria=com_bateria))
                quirks = kc.tokens_for_param(final, kc.QUIRKS_PARAM)
                assert len(quirks) == 1, (partida, final)
                entradas = quirks[0].split("=", 1)[1].split(",")
                assert "054c:0ce6:gn" in entradas, (partida, final)
                if "0bda:8153:k" in partida:
                    assert "0bda:8153:k" in entradas, (partida, final)

    def test_a_cura_do_snd_usb_audio_segue_ligada_por_padrao(self) -> None:
        install = (RAIZ_DO_REPO / "install.sh").read_text(encoding="utf-8")
        assert re.search(r"^SKIP_SND_QUIRK=0$", install, re.M)
        assert 'bash "${ROOT_DIR}/scripts/install_snd_quirk.sh"' in install
        conf = (RAIZ_DO_REPO / "assets/modprobe/hefesto-dualsense-storm.conf").read_text(
            encoding="utf-8")
        for par in ("054c:0ce6", "054c:0df2"):
            assert f"{par}:ignore_ctl_error|ctl_msg_delay_1m" in conf, conf

    def _rodar_um_trecho(self, raiz: Path, argumentos: list[str], trecho: str,
                         ensaio: bool = False) -> str:
        extras = " ".join(f"'{a}'" for a in [*argumentos, "--proc-cmdline",
                                              str(raiz / "proc/cmdline")])
        roteiro = (
            "warn() { printf 'aviso: %s\\n' \"$*\"; }\n"
            "info() { printf 'info: %s\\n' \"$*\"; }\n"
            "pass() { printf 'ok: %s\\n' \"$*\"; }\n"
            "log() { printf 'log: %s\\n' \"$*\"; }\n"
            "_faria() { printf 'FARIA: %s\\n' \"$*\"; }\n"
            "conselho_de_instalacao() { printf 'rode o install'; }\n"
            "so_no_checkout() { :; }\n"
            "sudo() { [[ \"$1\" == -n ]] && shift; \"$@\"; }\n"
            f"python3() {{ command python3 \"$@\" {extras}; }}\n" + trecho
        )
        env = {"PATH": str(raiz / "bin"), "ROOT_DIR": str(RAIZ_DO_REPO), "HOME": str(raiz),
               "DRY_RUN": "1" if ensaio else "0"}
        return subprocess.run([shutil.which("bash") or "/bin/bash", "-c", roteiro],
                              capture_output=True, text=True, timeout=60, check=True,
                              env=env).stdout

    def test_o_carregador_que_nao_abre_nao_cala(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        argumentos, arquivo = _maquina_do_quirk(tmp_path, "kernelstub")
        arquivo.write_text("{quebrado", encoding="utf-8")
        monkeypatch.setenv("PATH", str(tmp_path / "bin"))
        assert kc.main(["quirk-ver", *argumentos]) != 0
        visto = capsys.readouterr().out
        assert "falhou\t" in visto and "nenhum\t" not in visto, visto
        dito = self._rodar_o_doctor(tmp_path)
        assert "aviso: não consegui conferir" in dito and "ok: " not in dito, dito

    def test_sem_carregador_conhecido_o_doctor_manda_por_a_mao(self, tmp_path: Path) -> None:
        _argumentos, arquivo = _maquina_do_quirk(tmp_path, "systemd-boot")
        arquivo.unlink()
        dito = self._rodar_o_doctor(tmp_path)
        assert "aviso: DEFEITO: falta" in dito and "ponha à mão" in dito, dito
        (tmp_path / "proc/cmdline").write_text(PARTIDA_COM_O_QUIRK + "\n", encoding="utf-8")
        (tmp_path / "sys/module/usbcore/parameters/quirks").write_text(
            SYSFS_COM_O_QUIRK, encoding="ascii")
        assert self._rodar_o_doctor(tmp_path).startswith("ok: "), "posto à mão vale"

    def _rodar_o_doctor(self, raiz: Path) -> str:
        texto = (RAIZ_DO_REPO / "scripts/doctor.sh").read_text(encoding="utf-8")
        funcao = re.search(r"^check_cmdline_quirk\(\) \{\n.*?^\}\n", texto, re.S | re.M)
        assert funcao is not None, "o doctor não confere mais o usbcore.quirks do cabo"
        assert re.search(r"^    check_cmdline_quirk$", texto, re.M)
        lugares = {
            "HEFESTO_DOCTOR_KERNELSTUB": raiz / "etc/kernelstub/configuration",
            "HEFESTO_DOCTOR_GRUB": raiz / "etc/default/grub",
            "HEFESTO_DOCTOR_KERNEL_CMDLINE": raiz / "etc/kernel/cmdline",
            "HEFESTO_DOCTOR_SYS": raiz / "sys",
            "HEFESTO_DOCTOR_CMDLINE": raiz / "proc/cmdline",
        }
        exportes = "".join(f"export {nome}='{valor}'\n" for nome, valor in lugares.items())
        return self._rodar_um_trecho(
            raiz, [], exportes + funcao.group(0) + "check_cmdline_quirk\n"
        ).replace("--proc-cmdline", "")

    def test_o_doctor_acusa_a_ausencia_e_aceita_a_presenca(self, tmp_path: Path) -> None:
        _args, arquivo = _maquina_do_quirk(tmp_path, "grub")
        dito = self._rodar_o_doctor(tmp_path)
        assert "aviso: DEFEITO: falta" in dito and " em grub " in dito, dito
        assert "não vale neste boot" in dito, dito

        arquivo.write_text(f'GRUB_CMDLINE_LINUX_DEFAULT="{PARTIDA_COM_O_QUIRK}"\n',
                           encoding="utf-8")
        dito = self._rodar_o_doctor(tmp_path)
        assert "falta" not in dito and "não vale neste boot" in dito, dito

        (tmp_path / "sys/module/usbcore/parameters/quirks").write_text(
            SYSFS_COM_O_QUIRK, encoding="ascii")
        dito = self._rodar_o_doctor(tmp_path)
        assert dito.startswith("ok: ") and "aviso" not in dito, dito

    def _trecho_do_uninstall(self) -> str:
        texto = (RAIZ_DO_REPO / "uninstall.sh").read_text(encoding="utf-8")
        trecho = re.search(r"^_quirk_dono=.*?(?=^CMDLINE_OWNERS_FILE=)", texto, re.S | re.M)
        assert trecho is not None, "o uninstall não tira mais o usbcore.quirks do Hefesto"
        return trecho.group(0)

    def test_o_uninstall_tira_so_o_nosso_e_o_ensaio_so_diz(self, tmp_path: Path) -> None:
        trecho = self._trecho_do_uninstall()
        argumentos, arquivo = _maquina_do_quirk(
            tmp_path, "systemd-boot", PARTIDA_COM_O_QUIRK, SYSFS_COM_O_QUIRK)
        antes = arquivo.read_text(encoding="utf-8")

        ensaio = self._rodar_um_trecho(tmp_path, argumentos, trecho, ensaio=True)
        assert "FARIA: " in ensaio and "quirk-remover" in ensaio, ensaio
        assert arquivo.read_text(encoding="utf-8") == antes
        assert _sysfs(tmp_path) == SYSFS_COM_O_QUIRK

        feito = self._rodar_um_trecho(tmp_path, argumentos, trecho)
        assert "log: tirei o usbcore.quirks do Hefesto" in feito, feito
        assert arquivo.read_text(encoding="utf-8").split() == PARTIDA_SEM_O_QUIRK.split()
        assert _sysfs(tmp_path) == "0bda:8153:k\n"

        assert self._rodar_um_trecho(tmp_path, argumentos, trecho) == ""

    def test_o_uninstall_deixa_o_quirk_que_ja_era_de_outro_dono(self, tmp_path: Path) -> None:
        argumentos, arquivo = _maquina_do_quirk(
            tmp_path, "systemd-boot", PARTIDA_COM_O_QUIRK, SYSFS_COM_O_QUIRK)
        registro = tmp_path / ".local/state/hefesto-dualsense4unix/cmdline-owners.conf"
        registro.parent.mkdir(parents=True)
        registro.write_text("cmdline.usbcore.quirks=terceiro\n", encoding="utf-8")
        antes = arquivo.read_text(encoding="utf-8")
        feito = self._rodar_um_trecho(tmp_path, argumentos, self._trecho_do_uninstall())
        assert "fica" in feito, feito
        assert arquivo.read_text(encoding="utf-8") == antes
        assert _sysfs(tmp_path) == SYSFS_COM_O_QUIRK


class _KernelDoVhci:
    def __init__(self, raiz: Path, monkeypatch: pytest.MonkeyPatch, ignora_a_janela: bool):
        self.plataforma = raiz / "sys/devices/platform"
        self.quirks = raiz / "sys/module/usbcore/parameters/quirks"
        self.quirks.parent.mkdir(parents=True)
        self.quirks.write_text(SYSFS_COM_O_QUIRK, encoding="ascii")
        self.vhci = self.plataforma / "vhci_hcd.0"
        (self.vhci / "usb5").mkdir(parents=True)
        (self.plataforma / "usbip-vudc.0").mkdir()
        for no in (self.vhci / "attach", self.vhci / "detach",
                   self.plataforma / "usbip-vudc.0/usbip_sockfd"):
            no.write_text("", encoding="ascii")
        (self.vhci / "status").write_text(
            "hub port sta spd dev      sockfd local_busid\n"
            "hs  0000 004 000 00000000 000000 0-0\n", encoding="ascii")
        self.ignora_a_janela = ignora_a_janela
        self.vistos: list[str] = []
        original = hb._escrever_attr

        def _escrever(caminho: str, valor: str | bytes) -> None:
            original(caminho, valor)
            if caminho == str(self.vhci / "attach"):
                self._enumerar()
            elif caminho == str(self.quirks):
                self.vistos.append(self.quirks.read_text(encoding="ascii").strip())

        monkeypatch.setattr(hb, "_escrever_attr", _escrever)

    def _enumerar(self) -> None:
        texto = SYSFS_COM_O_QUIRK if self.ignora_a_janela else self.quirks.read_text("ascii")
        atrasa = any(e.startswith("054c:0ce6:") and "n" in e.split(":")[2]
                     for e in texto.strip().split(","))
        (self.vhci / "usb5/5-1").mkdir()
        (self.vhci / "usb5/5-1/quirks").write_text(
            "0x2040\n" if atrasa else "0x0\n", encoding="ascii")
        (self.vhci / "status").write_text(
            "hub port sta spd dev      sockfd local_busid\n"
            "hs  0000 006 003 00000000 000007 5-1\n", encoding="ascii")

    def ops(self) -> hb.PadUsbOps:
        raizes = hb.RaizesDoPad(configfs=str(self.plataforma.parent / "config"),
                                plataforma=str(self.plataforma),
                                classe_udc=str(self.plataforma.parent / "udc"),
                                dev=str(self.plataforma.parent / "dev"))
        return hb.PadUsbOps(raizes)


def test_o_pad_virtual_nasce_sem_o_atraso_e_o_quirk_volta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    kernel = _KernelDoVhci(tmp_path, monkeypatch, ignora_a_janela=False)
    assert kernel.ops().ligar("usbip-vudc.0", 0, (0x054C, 0x0CE6)) == 0
    assert (kernel.vhci / "usb5/5-1/quirks").read_text(encoding="ascii") == "0x0\n", (
        QUIRK_DO_CABO)
    assert kernel.vistos[0] == "0bda:8153:k", "o par do pad sai na ligação"
    entradas = kernel.quirks.read_text(encoding="ascii").strip().split(",")
    assert sorted(entradas) == sorted(SYSFS_COM_O_QUIRK.strip().split(","))
    assert (kernel.vhci / "detach").read_text(encoding="ascii") == ""


def test_o_pad_que_nasce_com_o_atraso_sai_e_o_daemon_lembra(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.integrations import hidraw_broker_client as hbc
    from hefesto_dualsense4unix.integrations import pad_usb
    from hefesto_dualsense4unix.integrations import uhid_gamepad

    kernel = _KernelDoVhci(tmp_path, monkeypatch, ignora_a_janela=True)
    with pytest.raises(hb.PadUsbComAtrasoError):
        kernel.ops().ligar("usbip-vudc.0", 0, (0x054C, 0x0CE6))
    assert (kernel.vhci / "detach").read_text(encoding="ascii") == "0"
    assert sorted(kernel.quirks.read_text(encoding="ascii").strip().split(",")) == sorted(
        SYSFS_COM_O_QUIRK.strip().split(","))

    monkeypatch.setattr(pad_usb, "_PARES_DO_GADGET_COM_ATRASO", set())
    monkeypatch.setattr(uhid_gamepad, "fake_mode_enabled", lambda: False)
    monkeypatch.setattr(pad_usb, "anotar_sem_porta", lambda *_a: None)
    assert uhid_gamepad.QUIRK_DO_PAR is pad_usb.o_gadget_do_par_atrasa
    assert not uhid_gamepad.QUIRK_DO_PAR((0x054C, 0x0CE6)), "o quirk global não cala o gadget"

    class _Recusa:
        def montar_pad_usb(self, *_a: Any) -> tuple[None, dict[str, str]]:
            return None, {"error": "pad_usb_com_atraso"}

        def close(self) -> None:
            pass

    monkeypatch.setattr(hbc, "HidrawBrokerClient", _Recusa)
    serial = "hefesto-pad-01-aabbcc0000ff"
    try:
        assert uhid_gamepad._pedir_ao_broker(serial, b"", "aa:bb:cc:00:00:ff",
                                             (0x054C, 0x0CE6)) is None
    finally:
        uhid_gamepad._esquecer_a_recusa_do_serial(serial)
    assert uhid_gamepad.QUIRK_DO_PAR((0x054C, 0x0CE6))
    assert not uhid_gamepad.QUIRK_DO_PAR((0x054C, 0x0DF2))


def test_a_unit_do_broker_deixa_escrever_onde_a_ligacao_do_pad_escreve() -> None:
    unit = (RAIZ_DO_REPO / "assets/systemd/hefesto-hidraw-broker.service").read_text(encoding="utf-8")
    assert re.search(r"^ProtectKernelTunables=yes$", unit, re.M), "sem a trava, a régua não mede nada"
    abertos = [p.lstrip("-") for linha in re.findall(r"^ReadWritePaths=(.+)$", unit, re.M)
               for p in linha.split()]
    plataforma = "/sys/devices/platform"
    ops = hb.PadUsbOps(hb.RaizesDoPad(plataforma=plataforma))
    for escrito in (ops._quirks_do_usbcore(), f"{plataforma}/vhci_hcd.0/attach",
                    f"{plataforma}/vhci_hcd.0/detach"):
        assert any(escrito == p or escrito.startswith(p + "/") for p in abertos), (
            escrito, abertos, QUIRK_DO_CABO)


def test_o_quirk_que_o_broker_nao_tira_vira_atraso_e_o_pad_sai(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import errno

    kernel = _KernelDoVhci(tmp_path, monkeypatch, ignora_a_janela=False)
    escrever = hb._escrever_attr

    def _so_leitura(caminho: str, valor: str | bytes) -> None:
        if caminho == str(kernel.quirks):
            raise OSError(errno.EROFS, "sistema de arquivos só de leitura")
        escrever(caminho, valor)

    monkeypatch.setattr(hb, "_escrever_attr", _so_leitura)
    with pytest.raises(hb.PadUsbComAtrasoError):
        kernel.ops().ligar("usbip-vudc.0", 0, (0x054C, 0x0CE6))
    assert (kernel.vhci / "detach").read_text(encoding="ascii") == "0", QUIRK_DO_CABO
    assert kernel.quirks.read_text(encoding="ascii") == SYSFS_COM_O_QUIRK


CasaI14 = assinado.Casa


casa_i14 = assinado.casa


base = assinado.base


_chave = assinado._chave


_git_i14 = assinado._git


@pytest.fixture
def lar_i14(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    pasta = tmp_path / "casa"
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_CACHE_HOME", ".cache"),
                     ("XDG_DATA_HOME", ".local/share")):
        (pasta / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(pasta / sub))
    monkeypatch.setenv("HOME", str(pasta))
    return pasta


@pytest.fixture
def sem_rede(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[object]]:
    pedidos: list[object] = []
    conectar = socket.socket.connect

    def _conectar(sock: socket.socket, endereco: Any) -> None:
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            pedidos.append(endereco)
            raise OSError(f"o teste foi à rede: {endereco}")
        conectar(sock, endereco)

    monkeypatch.setattr(socket.socket, "connect", _conectar)
    yield pedidos
    assert not pedidos, f"o teste foi à rede: {pedidos}"


DA_CASA: Any = object()


def _publicar_versao(casa_i14: CasaI14, versao: str, caminho: str, *, bump: bool = True) -> str:
    if bump:
        casa_i14.escrever("pyproject.toml", f'version = "{versao}"\n')
    return casa_i14.publicar(casa_i14.chave, caminho, f"{versao}\n")


def _etiquetar(casa_i14: CasaI14, nome: str, chave: Path | None) -> None:
    if chave is None:
        _git_i14(casa_i14.autor, "tag", "-a", "-m", nome, nome)
    else:
        _git_i14(casa_i14.autor, "-c", "gpg.format=ssh", "-c", f"user.signingkey={chave}",
             "tag", "-s", "-m", nome, nome)
    _git_i14(casa_i14.autor, "push", "-q", "origin", nome)


def _versao(casa_i14: CasaI14, versao: str, chave: Any = DA_CASA, caminho: str = "src/um.py",
            *, bump: bool = True) -> str:
    commit = _publicar_versao(casa_i14, versao, caminho, bump=bump)
    _etiquetar(casa_i14, f"v{versao}", casa_i14.chave if chave is DA_CASA else chave)
    return commit


def _baixar(casa_i14: CasaI14, canal: str, segurada: str = "") -> str | None:
    return va.baixar(casa_i14.clone, jogo_aberto=lambda: False, canal=canal, segurada=segurada)


def _avancar(casa_i14: CasaI14, alvo: str) -> list[str]:
    pedidos: list[str] = []
    assert va.aplicar(casa_i14.clone, alvo, jogo_aberto=lambda: False,
                      disparar=lambda _i: pedidos.append("serviço"),
                      instalar=lambda _r: pedidos.append("install"))
    return pedidos


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_o_canal_publicado_vai_a_tag_e_o_dev_vai_a_ponta(casa_i14: CasaI14) -> None:
    publicada = _versao(casa_i14, "1.0.0")
    ponta = casa_i14.publicar(casa_i14.chave, "src/dois.py")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) == publicada
    assert va.ler_a_baixa()["tag"] == "v1.0.0"
    assert _baixar(casa_i14, at.CANAL_DEV) == ponta
    assert "tag" not in va.ler_a_baixa()


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_a_tag_mais_nova_vale_por_partes_e_nao_por_texto(casa_i14: CasaI14) -> None:
    _versao(casa_i14, "0.9.5.9")
    nova = _versao(casa_i14, "0.9.5.10")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) == nova
    assert va.ler_a_baixa()["tag"] == "v0.9.5.10"


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_a_tag_antiga_sem_assinatura_de_numero_maior_nao_esconde_a_nova(casa_i14: CasaI14) -> None:
    _etiquetar(casa_i14, "v4.0.0", None)
    _git_i14(casa_i14.autor, "tag", "v3.12.0")
    _git_i14(casa_i14.autor, "push", "-q", "origin", "v3.12.0")
    nova = _versao(casa_i14, "0.9.5.8")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) == nova
    assert va.ler_a_baixa()["tag"] == "v0.9.5.8"
    _avancar_para(casa_i14, nova)
    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is None
    assert va.ler_a_baixa()["veredito"] == va.ATUAL


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_o_clone_na_tag_ou_a_frente_da_tag_nao_volta_nem_baixa(
        casa_i14: CasaI14) -> None:
    publicada = _versao(casa_i14, "1.0.0")
    _avancar_para(casa_i14, publicada)
    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is None
    assert va.ler_a_baixa()["veredito"] == va.ATUAL

    ponta = casa_i14.publicar(casa_i14.chave, "src/dois.py")
    _avancar_para(casa_i14, ponta)
    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is None
    assert casa_i14.topo() == ponta
    assert va.ler_a_baixa()["veredito"] == va.ATUAL


def _avancar_para(casa_i14: CasaI14, alvo: str) -> None:
    _git_i14(casa_i14.clone, "fetch", "-q", "origin", "dev")
    _avancar(casa_i14, alvo)


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_a_tag_sem_assinatura_nao_esconde_a_assinada_mais_velha(casa_i14: CasaI14) -> None:
    velha = _versao(casa_i14, "1.0.0")
    _versao(casa_i14, "1.1.0", None, "src/dois.py")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) == velha
    assert va.ler_a_baixa()["tag"] == "v1.0.0"


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_so_com_tag_sem_assinatura_ou_de_chave_de_fora_o_clone_fica_como_esta(
        casa_i14: CasaI14, base: Path) -> None:
    antes = casa_i14.topo()
    _versao(casa_i14, "1.0.0", None)
    _versao(casa_i14, "1.1.0", _chave(base, "de-fora"), "src/dois.py")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is None
    assert casa_i14.topo() == antes
    baixa = va.ler_a_baixa()
    assert baixa["veredito"] == va.SEM_A_ASSINATURA
    pendencia = va.pendencia_do_install()
    assert pendencia is not None and va.SEM_ASSINATURA in pendencia[1]


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_a_tag_leve_nao_tem_assinatura_e_nao_vale(casa_i14: CasaI14) -> None:
    _publicar_versao(casa_i14, "1.0.0", "src/um.py")
    _git_i14(casa_i14.autor, "tag", "v1.0.0")
    _git_i14(casa_i14.autor, "push", "-q", "origin", "v1.0.0")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is None
    assert va.ler_a_baixa()["veredito"] == va.SEM_A_ASSINATURA


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_a_tag_assinada_que_volta_com_nome_de_outra_nao_vale(casa_i14: CasaI14) -> None:
    publicada = _versao(casa_i14, "1.0.0")
    _git_i14(casa_i14.autor, "push", "-q", "origin", "refs/tags/v1.0.0:refs/tags/v2.0.0")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) == publicada
    assert va.ler_a_baixa()["tag"] == "v1.0.0"


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_o_commit_da_faixa_sem_assinatura_segura_a_tag(casa_i14: CasaI14) -> None:
    antes = casa_i14.topo()
    casa_i14.publicar(None, "src/solto.py")
    _etiquetar(casa_i14, "v1.0.0", casa_i14.chave)

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is None
    assert casa_i14.topo() == antes
    assert va.ler_a_baixa()["veredito"] == va.SEM_A_ASSINATURA


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_sem_tag_publicada_o_clone_diz_que_nao_ha_versao(casa_i14: CasaI14) -> None:
    casa_i14.publicar(casa_i14.chave, "src/um.py")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is None
    baixa = va.ler_a_baixa()
    assert baixa["veredito"] == va.SEM_PUBLICADA
    assert "versão publicada" in baixa["motivo"]


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_a_tag_que_o_remoto_apagou_deixa_de_valer(casa_i14: CasaI14) -> None:
    _versao(casa_i14, "1.0.0")
    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is not None
    _git_i14(casa_i14.autor, "push", "-q", "origin", ":refs/tags/v1.0.0")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is None
    assert va.ler_a_baixa()["veredito"] == va.SEM_PUBLICADA


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_a_versao_segurada_nao_volta_ate_sair_outra(casa_i14: CasaI14) -> None:
    _versao(casa_i14, "1.0.0")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO, "1.0.0") is None
    assert va.ler_a_baixa()["segurada"] is True
    nova = _versao(casa_i14, "1.1.0", caminho="src/dois.py")
    assert _baixar(casa_i14, at.CANAL_PUBLICADO, "1.0.0") == nova


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_o_padrao_e_as_versoes_publicadas_e_o_dev_se_escolhe(lar_i14: Path) -> None:
    assert at.ler_a_escolha().canal == at.CANAL_PUBLICADO == at.CANAL_PADRAO
    assert va.o_canal() == at.CANAL_PUBLICADO

    at.mudar_a_escolha(canal=at.CANAL_DEV)
    assert va.o_canal() == at.CANAL_DEV
    at.mudar_a_escolha(canal="de-outro-mundo", sozinho=True)
    assert va.o_canal() == at.CANAL_DEV
    arquivo = at._config() / at.ARQUIVO_DA_ESCOLHA
    assert json.loads(arquivo.read_text(encoding="utf-8"))["canal"] == at.CANAL_DEV
    arquivo.write_text(json.dumps({"canal": "de-outro-mundo"}), encoding="utf-8")
    assert at.ler_a_escolha().canal == at.CANAL_PUBLICADO


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_o_gesto_de_linha_de_comando_le_e_muda_o_canal(
        capsys: pytest.CaptureFixture[str]) -> None:
    assert at.main(["--canal"]) == 0
    assert capsys.readouterr().out.strip() == at.CANAL_PUBLICADO
    assert at.main(["--canal", "dev"]) == 0
    assert capsys.readouterr().out.strip() == at.CANAL_DEV
    assert at.main(["--canal", "outro"]) == 2
    assert at.ler_a_escolha().canal == at.CANAL_DEV


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_a_janela_e_a_fila_baixam_pelo_canal_escolhido(
        casa_i14: CasaI14, monkeypatch: pytest.MonkeyPatch) -> None:
    visto: list[str] = []
    def _baixar_falso(_raiz: Path, **k: Any) -> None:
        visto.append(k["canal"])

    monkeypatch.setattr(va, "baixar", _baixar_falso)
    monkeypatch.setattr(va, "_a_suite_esta_rodando", lambda: False)
    monkeypatch.setattr("atexit.register", lambda _f: None)
    monkeypatch.setattr(pa, "RAIZ_DO_REPOSITORIO", casa_i14.clone)
    monkeypatch.setattr(va, "por_que_nao", lambda *_a, **_k: "")

    for canal in (at.CANAL_PUBLICADO, at.CANAL_DEV):
        at.mudar_a_escolha(canal=canal)
        fio = va.baixar_ao_abrir(casa_i14.clone)
        assert fio is not None
        fio.join(5)
        with pytest.raises(at.EtapaFalhouError):
            pa._baixar_o_hefesto(at.Passo(), {})
    assert visto == [at.CANAL_PUBLICADO, at.CANAL_PUBLICADO, at.CANAL_DEV, at.CANAL_DEV]


def _a_peca(casa_i14: CasaI14, monkeypatch: pytest.MonkeyPatch) -> at.Peca:
    monkeypatch.setattr(pa, "RAIZ_DO_REPOSITORIO", casa_i14.clone)
    return next(p for p in pa.registro() if p.id == "hefesto")


def _a_peca_volta(casa_i14: CasaI14, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    peca = _a_peca(casa_i14, monkeypatch)
    feitos: list[str] = []
    def _instalar_falso(_raiz: Path) -> str:
        feitos.append("install")
        return ""

    def _reiniciar_falso() -> bool:
        feitos.append("serviço")
        return True

    monkeypatch.setattr(va, "_rodar_o_install", _instalar_falso)
    monkeypatch.setattr(va, "_install_em_curso", lambda: False)
    monkeypatch.setattr(va, "_jogo_aberto", lambda: False)
    monkeypatch.setattr(at, "_reiniciar_o_servico", _reiniciar_falso)
    assert at.voltar("hefesto", lista=[peca], jogo_aberto=lambda: False) == ""
    return feitos


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_o_hefesto_volta_a_versao_de_antes_e_a_que_saiu_fica_segurada(
        casa_i14: CasaI14, monkeypatch: pytest.MonkeyPatch) -> None:
    primeira = _versao(casa_i14, "1.0.0", caminho="src/um.py")
    _avancar_para(casa_i14, primeira)
    segunda = _versao(casa_i14, "1.1.0", caminho="install.sh")
    assert _baixar(casa_i14, at.CANAL_PUBLICADO) == segunda
    _avancar_para(casa_i14, segunda)
    peca = _a_peca(casa_i14, monkeypatch)
    anterior = at.anteriores_a_mostrar([peca])["hefesto"]
    assert (anterior["anterior"], anterior["agora"]) == ("1.0.0", "1.1.0")

    feitos = _a_peca_volta(casa_i14, monkeypatch)

    assert casa_i14.topo() == primeira
    assert feitos == ["install"]
    assert at.ler_a_escolha().seguradas["hefesto"] == "1.1.0"
    assert "hefesto" not in at.anteriores_a_mostrar([peca])
    assert va.baixar(casa_i14.clone, jogo_aberto=lambda: False, canal=at.CANAL_PUBLICADO) is None
    assert va.ler_a_baixa()["segurada"] is True
    terceira = _versao(casa_i14, "1.2.0", caminho="src/tres.py")
    assert _baixar(casa_i14, at.CANAL_PUBLICADO, "1.1.0") == terceira


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_o_voltar_so_pede_o_servico_quando_a_faixa_so_mexe_no_servico(
        casa_i14: CasaI14, monkeypatch: pytest.MonkeyPatch) -> None:
    primeira = _versao(casa_i14, "1.0.0", caminho="src/um.py")
    _avancar_para(casa_i14, primeira)
    segunda = _versao(casa_i14, "1.1.0", caminho="src/dois.py", bump=False)
    _avancar_para(casa_i14, segunda)

    assert _a_peca_volta(casa_i14, monkeypatch) == ["serviço"]
    assert casa_i14.topo() == primeira


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_o_voltar_guarda_a_configuracao_quando_a_faixa_mexe_em_perfis(
        casa_i14: CasaI14, lar_i14: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    perfil = at._config() / "profiles" / "meu.json"
    perfil.parent.mkdir(parents=True)
    perfil.write_text('{"nome": "meu"}\n', encoding="utf-8")
    primeira = _versao(casa_i14, "1.0.0")
    _avancar_para(casa_i14, primeira)
    segunda = _versao(casa_i14, "1.1.0", caminho="src/hefesto_dualsense4unix/profiles/novo.json")
    _avancar_para(casa_i14, segunda)
    copias = va._estado_da_baixa().parent / va.PASTA_DAS_COPIAS
    guardadas = len(list(copias.iterdir())) if copias.is_dir() else 0

    _a_peca_volta(casa_i14, monkeypatch)

    assert len(list(copias.iterdir())) == guardadas + 1
    assert casa_i14.topo() == primeira


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_o_voltar_recusa_com_jogo_aberto(casa_i14: CasaI14, monkeypatch: pytest.MonkeyPatch) -> None:
    _avancar_para(casa_i14, _versao(casa_i14, "1.0.0"))
    segunda = _versao(casa_i14, "1.1.0", caminho="src/dois.py")
    _avancar_para(casa_i14, segunda)
    peca = _a_peca(casa_i14, monkeypatch)

    assert at.voltar("hefesto", lista=[peca], jogo_aberto=lambda: True) == "há um jogo aberto"
    assert casa_i14.topo() == segunda


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_no_canal_do_dev_o_voltar_nao_se_oferece(
        casa_i14: CasaI14, monkeypatch: pytest.MonkeyPatch) -> None:
    _avancar_para(casa_i14, _versao(casa_i14, "1.0.0"))
    _avancar_para(casa_i14, _versao(casa_i14, "1.1.0", caminho="src/dois.py"))
    peca = _a_peca(casa_i14, monkeypatch)
    assert "hefesto" in at.anteriores_a_mostrar([peca])

    at.mudar_a_escolha(canal=at.CANAL_DEV)

    assert "hefesto" not in at.anteriores_a_mostrar([peca])
    assert at.voltar("hefesto", lista=[peca], jogo_aberto=lambda: False) == "sem versão anterior"


@pytest.mark.usefixtures("lar_i14")
@pytest.mark.usefixtures("sem_rede")
def test_a_anterior_so_vale_enquanto_o_clone_esta_no_commit_que_o_avanco_trouxe(
        casa_i14: CasaI14, monkeypatch: pytest.MonkeyPatch) -> None:
    _avancar_para(casa_i14, _versao(casa_i14, "1.0.0"))
    segunda = _versao(casa_i14, "1.1.0", caminho="src/dois.py")
    _avancar_para(casa_i14, segunda)
    peca = _a_peca(casa_i14, monkeypatch)
    assert "hefesto" in at.anteriores_a_mostrar([peca])

    ponta = casa_i14.publicar(casa_i14.chave, "src/tres.py")
    _git_i14(casa_i14.clone, "fetch", "-q", "origin", "dev")
    _git_i14(casa_i14.clone, "merge", "-q", "--ff-only", ponta)

    assert "hefesto" not in at.anteriores_a_mostrar([peca])
    with pytest.raises(ValueError, match="sem versão anterior"):
        va.voltar_a(casa_i14.clone, jogo_aberto=lambda: False)
    assert casa_i14.topo() == ponta


QUIRK = "usbcore.quirks=0bda:8153:k"


GRUB_UBUNTU = (
    "GRUB_DEFAULT=0\n"
    "GRUB_TIMEOUT=5\n"
    'GRUB_CMDLINE_LINUX_DEFAULT="quiet splash"\n'
    'GRUB_CMDLINE_LINUX=""\n'
)


GRUB_FEDORA = (
    "GRUB_TIMEOUT=5\n"
    'GRUB_DISTRIBUTOR="$(sed \'s, release .*$,,g\' /etc/system-release)"\n'
    'GRUB_CMDLINE_LINUX="rhgb quiet"\n'
    "GRUB_ENABLE_BLSCFG=true\n"
)


KERNEL_CMDLINE = "root=UUID=0000-forjado rw quiet\n"


class _Maquina:
    def __init__(self, raiz: Path, comandos: tuple[str, ...]) -> None:
        self.raiz = raiz
        self.lugares = kc.Lugares.da_raiz(raiz)
        self.comandos = {nome: f"/usr/sbin/{nome}" for nome in comandos}
        self.rodou: list[list[str]] = []

    def which(self, nome: str) -> str | None:
        return self.comandos.get(nome)

    def rodar(self, comando: list[str]) -> int:
        self.rodou.append(comando)
        if comando[0].endswith("/kernelstub"):
            conf = self.lugares.kernelstub
            data = json.loads(conf.read_text(encoding="utf-8"))
            opcoes = data["user"]["kernel_options"]
            if comando[1] == "--delete-options":
                opcoes[:] = [o for o in opcoes if o != comando[2]]
            else:
                opcoes.append(comando[2])
            conf.write_text(json.dumps(data), encoding="utf-8")
        return 0

    def ler(self) -> kc.Carregador:
        return kc.ler_o_carregador(self.lugares, self.which)

    def escrever(self, tira: list[str], poe: list[str]) -> kc.Escrita:
        return kc.escrever(self.ler(), tira, poe, self.lugares, self.which, self.rodar)


def _escrito(caminho: Path, texto: str) -> Path:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(texto, encoding="utf-8")
    return caminho


def _ubuntu(tmp_path: Path) -> tuple[_Maquina, Path]:
    maquina = _Maquina(tmp_path, ("update-grub",))
    return maquina, _escrito(maquina.lugares.grub, GRUB_UBUNTU)


def _fedora_bls(tmp_path: Path) -> tuple[_Maquina, Path]:
    maquina = _Maquina(tmp_path, ("grubby", "grub2-mkconfig"))
    (tmp_path / "boot/loader/entries").mkdir(parents=True)
    _escrito(tmp_path / "boot/grub2/grub.cfg", "")
    return maquina, _escrito(maquina.lugares.grub, GRUB_FEDORA)


def _fedora_sem_bls(tmp_path: Path) -> tuple[_Maquina, Path]:
    maquina = _Maquina(tmp_path, ("grub2-mkconfig",))
    _escrito(tmp_path / "boot/grub2/grub.cfg", "")
    return maquina, _escrito(maquina.lugares.grub, GRUB_FEDORA)


def _systemd_boot(tmp_path: Path) -> tuple[_Maquina, Path]:
    maquina = _Maquina(tmp_path, ("kernel-install",))
    for versao in ("6.9.1-forjado", "6.10.0-forjado"):
        _escrito(tmp_path / "usr/lib/modules" / versao / "vmlinuz", "")
    return maquina, _escrito(maquina.lugares.kernel_cmdline, KERNEL_CMDLINE)


def _pop(tmp_path: Path) -> tuple[_Maquina, Path]:
    maquina = _Maquina(tmp_path, ("kernelstub",))
    conf = {"user": {"kernel_options": ["quiet", "splash", "loglevel=0"]}}
    return maquina, _escrito(maquina.lugares.kernelstub, json.dumps(conf))


ARVORES = {
    "ubuntu-grub": (_ubuntu, kc.BACKEND_GRUB),
    "fedora-grubby": (_fedora_bls, kc.BACKEND_GRUB),
    "fedora-grub2-mkconfig": (_fedora_sem_bls, kc.BACKEND_GRUB),
    "systemd-boot": (_systemd_boot, kc.BACKEND_SYSTEMD_BOOT),
    "pop-kernelstub": (_pop, kc.BACKEND_KERNELSTUB),
}


def _plano(tokens: tuple[str, ...]) -> tuple[list[str], list[str]]:
    tira: list[str] = []
    poe: list[str] = []
    for acao in kc.plan_tokens(tokens):
        if acao.op in (kc.OP_ADD, kc.OP_REPLACE):
            tira.extend(acao.remove_tokens)
            poe.append(acao.token)
    return tira, poe


def _conteudo(arquivo: Path) -> object:
    texto = arquivo.read_text(encoding="utf-8")
    return json.loads(texto) if arquivo.name == "configuration" else texto


@pytest.mark.parametrize("arvore", sorted(ARVORES))
def test_o_plano_escrito_e_revertido_deixa_o_arquivo_como_estava(
    tmp_path: Path, arvore: str,
) -> None:
    montar, backend = ARVORES[arvore]
    maquina, arquivo = montar(tmp_path)
    antes = _conteudo(arquivo)
    carregador = maquina.ler()
    assert carregador.backend == backend, carregador

    tira, poe = _plano(carregador.tokens)
    assert poe == [kc.AUTOSUSPEND_TOKEN, TOKEN_DO_HEFESTO], poe
    escrita = maquina.escrever(tira, poe)
    assert escrita.falhas == () and escrita.avisos == (), escrita
    depois = maquina.ler()
    assert kc.AUTOSUSPEND_TOKEN in depois.tokens and TOKEN_DO_HEFESTO in depois.tokens, depois
    assert _plano(depois.tokens) == ([], []), "a segunda volta do plano tem de ser no-op"

    maquina.escrever(poe, tira)
    if arvore.startswith("fedora"):
        antes = f'{antes}GRUB_CMDLINE_LINUX_DEFAULT=""\n'
    assert _conteudo(arquivo) == antes, f"{arvore}: o revertido não voltou ao que estava"


def test_o_grub_do_ubuntu_regenera_pelo_update_grub_e_so_mexe_na_linha_dele(
    tmp_path: Path,
) -> None:
    maquina, arquivo = _ubuntu(tmp_path)
    maquina.escrever([], [QUIRK])
    assert maquina.rodou == [["/usr/sbin/update-grub"]]
    linhas = arquivo.read_text(encoding="utf-8").splitlines()
    assert linhas[2] == f'GRUB_CMDLINE_LINUX_DEFAULT="quiet splash {QUIRK}"', linhas
    assert [linhas[0], linhas[1], linhas[3]] == ["GRUB_DEFAULT=0", "GRUB_TIMEOUT=5",
                                                 'GRUB_CMDLINE_LINUX=""']


def test_o_fedora_com_bls_regenera_pelo_grubby_em_todo_kernel(tmp_path: Path) -> None:
    maquina, arquivo = _fedora_bls(tmp_path)
    maquina.escrever([], [QUIRK])
    assert maquina.rodou == [["/usr/sbin/grubby", "--update-kernel=ALL", f"--args={QUIRK}"]]
    assert f'GRUB_CMDLINE_LINUX_DEFAULT="{QUIRK}"' in arquivo.read_text(encoding="utf-8")
    maquina.rodou.clear()
    maquina.escrever([QUIRK], [])
    assert maquina.rodou == [["/usr/sbin/grubby", "--update-kernel=ALL",
                              f"--remove-args={QUIRK}"]]


def test_o_fedora_sem_grubby_regenera_o_grub_cfg_que_existe(tmp_path: Path) -> None:
    maquina, _ = _fedora_sem_bls(tmp_path)
    maquina.escrever([], [QUIRK])
    assert maquina.rodou == [["/usr/sbin/grub2-mkconfig", "-o",
                              str(tmp_path / "boot/grub2/grub.cfg")]]


def test_o_systemd_boot_leva_o_cmdline_a_cada_kernel_pelo_kernel_install(
    tmp_path: Path,
) -> None:
    maquina, arquivo = _systemd_boot(tmp_path)
    maquina.escrever([], [QUIRK])
    assert arquivo.read_text(encoding="utf-8") == f"root=UUID=0000-forjado rw quiet {QUIRK}\n"
    modulos = tmp_path / "usr/lib/modules"
    assert maquina.rodou == [
        ["/usr/sbin/kernel-install", "add", v, str(modulos / v / "vmlinuz")]
        for v in ("6.10.0-forjado", "6.9.1-forjado")
    ]


def test_o_kernelstub_escreve_pelos_proprios_comandos(tmp_path: Path) -> None:
    maquina, _ = _pop(tmp_path)
    velho = "usbcore.quirks=054c:0ce6:gn"
    maquina.escrever([], [velho])
    maquina.rodou.clear()
    maquina.escrever([velho], [QUIRK])
    assert maquina.rodou == [["/usr/sbin/kernelstub", "--delete-options", velho],
                             ["/usr/sbin/kernelstub", "--add-options", QUIRK]]


def test_o_kernelstub_vem_antes_do_grub_e_sem_nenhum_e_none(tmp_path: Path) -> None:
    maquina, _ = _pop(tmp_path)
    _escrito(maquina.lugares.grub, GRUB_UBUNTU)
    assert maquina.ler().backend == kc.BACKEND_KERNELSTUB
    assert [c.backend for c in kc.carregadores_presentes(maquina.lugares, maquina.which)] == [
        kc.BACKEND_KERNELSTUB, kc.BACKEND_GRUB]
    vazia = _Maquina(tmp_path / "vazia", ("kernelstub", "update-grub"))
    assert vazia.ler() == kc.Carregador(kc.BACKEND_NENHUM)
    with pytest.raises(ValueError, match="desconhecido"):
        kc.escrever(vazia.ler(), [], [QUIRK], vazia.lugares, vazia.which, vazia.rodar)


def test_sem_comando_de_regenerar_o_grub_avisa_em_vez_de_calar(tmp_path: Path) -> None:
    maquina = _Maquina(tmp_path, ())
    _escrito(maquina.lugares.grub, GRUB_UBUNTU)
    escrita = maquina.escrever([], [QUIRK])
    assert maquina.rodou == []
    assert escrita.avisos and "regenere o grub.cfg" in escrita.avisos[0], escrita


def test_a_linha_de_comando_escreve_no_carregador_que_o_plano_pediu(tmp_path: Path) -> None:
    grub = _escrito(tmp_path / "etc/default/grub", GRUB_UBUNTU)
    argumentos = ["--raiz", str(tmp_path), "--grub-conf", str(grub),
                  "--kernelstub-conf", str(tmp_path / "nao-ha"),
                  "--kernel-cmdline", str(tmp_path / "nao-ha")]
    assert kc.main(["escrever", "--backend", kc.BACKEND_SYSTEMD_BOOT, "--poe", QUIRK,
                    *argumentos]) == 2
    assert QUIRK not in grub.read_text(encoding="utf-8")


def _heredoc_do_passo_3e() -> str:
    texto = INSTALL.read_text(encoding="utf-8")
    m = re.search(r"_cmdline_plan=\"\$\(python3 - [^\n]*<<'PYEOF'\n(?P<py>.*?)\nPYEOF\n",
                  texto, re.S)
    assert m is not None, "o python do passo 3e saiu do install.sh"
    return m["py"]


@pytest.mark.parametrize(("arvore", "backend"), [
    ("ubuntu-grub", "grub"), ("systemd-boot", "systemd-boot"), ("pop-kernelstub", "kernelstub"),
])
def test_o_passo_3e_le_cada_carregador_pelo_dono(
    tmp_path: Path, arvore: str, backend: str,
) -> None:
    montar, _ = ARVORES[arvore]
    maquina, _ = montar(tmp_path)
    codigo = _heredoc_do_passo_3e()
    for caminho, falso in (("/etc/kernelstub/configuration", maquina.lugares.kernelstub),
                           ("/etc/default/grub", maquina.lugares.grub),
                           ("/etc/kernel/cmdline", maquina.lugares.kernel_cmdline)):
        assert f'"{caminho}"' in codigo, caminho
        codigo = codigo.replace(f'"{caminho}"', f'"{falso}"')
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    if backend == "kernelstub":
        (bin_dir / "kernelstub").write_text("#!/bin/sh\n", encoding="utf-8")
        (bin_dir / "kernelstub").chmod(0o755)
    r = subprocess.run([sys.executable, "-", str(RAIZ), "0"], input=codigo,
                       capture_output=True, text=True, timeout=60, check=True,
                       env={"PATH": str(bin_dir)})
    assert f"backend={backend}" in r.stdout.splitlines(), r.stdout
    planos = [ln.split("\t") for ln in r.stdout.splitlines() if ln.startswith("plan\t")]
    assert {p[1]: p[3] for p in planos} == {kc.AUTOSUSPEND_PARAM: kc.AUTOSUSPEND_TOKEN,
                                            kc.QUIRKS_PARAM: TOKEN_DO_HEFESTO}, planos


def test_o_kernelstub_quebrado_nao_cai_no_grub(tmp_path: Path) -> None:
    maquina = _Maquina(tmp_path, ("kernelstub", "update-grub"))
    _escrito(maquina.lugares.kernelstub, "{ quebrado")
    grub = _escrito(maquina.lugares.grub, GRUB_UBUNTU)
    with pytest.raises(ValueError):
        maquina.ler()
    with pytest.raises(ValueError):
        kc.carregadores_presentes(maquina.lugares, maquina.which)
    assert grub.read_text(encoding="utf-8") == GRUB_UBUNTU


ENTRADA_DO_ARCH = "title Arch Linux\nlinux /vmlinuz-linux\noptions root=UUID=0000-forjado rw\n"


def test_o_systemd_boot_sem_etc_kernel_cmdline_diz_a_entrada_exata(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    nada = str(tmp_path / "nao-ha")
    for nome in ("arch.conf", "arch-fallback.conf"):
        _escrito(tmp_path / "boot/loader/entries" / nome, ENTRADA_DO_ARCH)
    onde = ("na linha options de /boot/loader/entries/arch-fallback.conf, "
            "/boot/loader/entries/arch.conf (systemd-boot)")
    codigo = _heredoc_do_passo_3e()
    for caminho in ("/etc/kernelstub/configuration", "/etc/default/grub", "/etc/kernel/cmdline"):
        codigo = codigo.replace(f'"{caminho}"', f'"{nada}"')
    assert 'raiz=Path("/")' in codigo
    codigo = codigo.replace('raiz=Path("/")', f'raiz=Path("{tmp_path}")')
    plano = subprocess.run([sys.executable, "-", str(RAIZ), "0"], input=codigo,
                           capture_output=True, text=True, timeout=60, check=True,
                           env={"PATH": ""}).stdout
    aviso = next(linha.strip() for linha in INSTALL.read_text(encoding="utf-8").splitlines()
                 if "carregador de boot desconhecido" in linha and "warn " in linha)
    dito = subprocess.run(
        [shutil.which("bash") or "/bin/bash", "-c", 'warn() { printf "%s\\n" "$*"; }\n' + aviso],
        capture_output=True, text=True, timeout=60, check=True,
        env={"PATH": "/usr/bin:/bin", "_cmdline_plan": plano,
             "_param": kc.AUTOSUSPEND_PARAM, "_token": kc.AUTOSUSPEND_TOKEN},
    ).stdout
    assert f"ponha à mão {onde}: {kc.AUTOSUSPEND_TOKEN}" in dito, dito + plano
    _escrito(tmp_path / "proc/cmdline", "root=UUID=0000-forjado usbcore.quirks=054c:0ce6:gn\n")
    argumentos = ["--raiz", str(tmp_path), "--grub-conf", nada, "--kernelstub-conf", nada,
                  "--kernel-cmdline", nada, "--sysfs", nada]
    assert kc.main(["quirk-remover", *argumentos]) == 0
    assert kc.main(["ler", *argumentos]) == 0
    saida = capsys.readouterr().out
    assert f"tire à mão {onde}: " in saida and f"manual={onde}" in saida, saida
    vazia = kc.Lugares.da_raiz(tmp_path / "vazia")
    assert "na linha options de <ESP>/loader/entries/<entrada>.conf" in kc.onde_por_a_mao(vazia)
    trancada = tmp_path / "trancada/boot/efi/loader/entries"
    _escrito(trancada / "pop.conf", ENTRADA_DO_ARCH)
    trancada.chmod(0)
    try:
        sem_leitura = kc.onde_por_a_mao(kc.Lugares.da_raiz(tmp_path / "trancada"))
    finally:
        trancada.chmod(0o755)
    assert "<ESP>/loader/entries/<entrada>.conf" in sem_leitura, sem_leitura


COMECO = 'if [[ "${KEEP_CONFIG}" -eq 0 ]]; then\n    backup_dir='


FIM = '\nelse\n    log "configs preservadas'


PRELUDIO = """
log() { :; }
KEEP_CONFIG=0
LISTAS_GUARDADAS_DE=()
LISTAS_GUARDADAS_PARA=()
_cfg_do_xdg="${HOME}/.config"
_dados_do_xdg="${HOME}/.local/share"
_cache_do_xdg="${XDG_CACHE_HOME:-${HOME}/.cache}"
"""


def _bloco() -> str:
    texto = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    inicio = texto.index(COMECO)
    return texto[inicio:texto.index(FIM, inicio)] + "\nfi\n"


def _rodar_i16(lar: Path, cache_do_xdg: Path | None = None) -> Path:
    ambiente = {"HOME": str(lar), "PATH": os.environ["PATH"]}
    if cache_do_xdg is not None:
        ambiente["XDG_CACHE_HOME"] = str(cache_do_xdg)
    subprocess.run(["bash", "-c", PRELUDIO + _bloco()], check=True, timeout=60, env=ambiente)
    backups = sorted((lar / ".config").glob("hefesto-dualsense4unix.backup-*"))
    assert len(backups) == 1
    return backups[0]


def _montar(tmp_path: Path) -> Path:
    lar = tmp_path / "lar"
    config = lar / ".config" / "hefesto-dualsense4unix"
    cache = lar / ".cache" / "hefesto-dualsense4unix"
    config.mkdir(parents=True)
    (config / "perfil.json").write_text("{}", encoding="utf-8")
    (cache / "proton").mkdir(parents=True)
    (cache / "proton" / "GE-Proton11-7-x86_64.tar.gz").write_bytes(b"x" * 65536)
    (cache / "bluez-obra" / "bluez-5.88").mkdir(parents=True)
    (cache / "bluez-obra" / "bluez-5.88" / "main.o").write_bytes(b"x" * 65536)
    (cache / "bluez-backport").mkdir()
    (cache / "bluez-backport" / "VERSOES-ANTERIORES.txt").write_text("bluez 5.72\n", encoding="utf-8")
    return lar


def test_o_backup_guarda_a_config_e_do_cache_so_o_manifesto(tmp_path: Path) -> None:
    lar = _montar(tmp_path)
    backup = _rodar_i16(lar)
    guardados = sorted(str(p.relative_to(backup)) for p in backup.rglob("*") if p.is_file())
    assert guardados == [
        ".cache_hefesto-dualsense4unix/bluez-backport/VERSOES-ANTERIORES.txt",
        ".config_hefesto-dualsense4unix/perfil.json",
    ]


def test_o_cache_e_a_config_saem_do_lugar(tmp_path: Path) -> None:
    lar = _montar(tmp_path)
    _rodar_i16(lar)
    assert not (lar / ".cache" / "hefesto-dualsense4unix").exists()
    assert not (lar / ".config" / "hefesto-dualsense4unix").exists()


def test_o_cache_fora_do_lugar_de_costume_tambem_nao_vai_para_o_backup(tmp_path: Path) -> None:
    lar = _montar(tmp_path)
    outro = lar / "disco" / "cache"
    do_xdg = outro / "hefesto-dualsense4unix"
    (do_xdg / "pipewire-obra").mkdir(parents=True)
    (do_xdg / "pipewire-obra" / "main.o").write_bytes(b"x" * 65536)
    (do_xdg / "pipewire-backport").mkdir()
    (do_xdg / "pipewire-backport" / "VERSOES-ANTERIORES.txt").write_text("pipewire 1.0\n",
                                                                          encoding="utf-8")
    backup = _rodar_i16(lar, cache_do_xdg=outro)
    guardados = sorted(str(p.relative_to(backup)) for p in backup.rglob("*") if p.is_file())
    assert guardados == [
        ".cache_hefesto-dualsense4unix/bluez-backport/VERSOES-ANTERIORES.txt",
        ".config_hefesto-dualsense4unix/perfil.json",
        "disco_cache_hefesto-dualsense4unix/pipewire-backport/VERSOES-ANTERIORES.txt",
    ]
    assert not do_xdg.exists()
    assert not (lar / ".cache" / "hefesto-dualsense4unix").exists()


INICIO_DO_ESTADO = 'for _estado in "${ESTADOS_DO_HEFESTO[@]}"; do\n    [[ -d "${_estado}" ]] || continue\n'


FIM_DO_ESTADO = '\nif [[ -d "${HOME}/.local/share/hefesto-dualsense4unix" ]]'


def test_o_catalogo_da_vitrine_sai_sem_ir_ao_backup(tmp_path: Path) -> None:
    texto = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    inicio = texto.index(INICIO_DO_ESTADO)
    bloco = texto[inicio:texto.index(FIM_DO_ESTADO, inicio)]
    lar = tmp_path / "lar"
    estado = lar / ".local" / "state" / "hefesto-dualsense4unix"
    (estado / "vitrine").mkdir(parents=True)
    (estado / "vitrine" / "vitrine.json").write_bytes(b"x" * 262144)
    (estado / "vitrine" / "vitrine.json.minisig").write_text("assinatura", encoding="utf-8")
    (estado / "sem-dono.json").write_text("{}", encoding="utf-8")
    backup_dir = lar / ".config" / "hefesto-dualsense4unix.backup-1"
    preludio = (PRELUDIO + f'backup_dir="{backup_dir}"\n'
                f'ESTADOS_DO_HEFESTO=("{estado}")\n')
    subprocess.run(["bash", "-c", preludio + bloco], check=True, timeout=60,
                   env={"HOME": str(lar), "PATH": os.environ["PATH"]})
    guardados = sorted(str(p.relative_to(backup_dir)) for p in backup_dir.rglob("*") if p.is_file())
    assert guardados == [".local_state_hefesto-dualsense4unix/sem-dono.json"]
    assert not (estado / "vitrine").exists()


DEPOIS_DO_DIARIO_DO_KERNEL = 'rm -f "${_kw}"\n        fi\n    done\nfi\n'


FIM_DO_QUE_O_INSTALL_ESCREVEU = 'rmdir "${ESTADO_DO_RADIO}" 2>/dev/null || true\n'


O_QUE_O_INSTALL_ESCREVE = ("install-pulou-root", "install-tempo-por-passo.tsv", "install-pip.log",
                           "install-escolhas")


def _desinstalar_o_estado(lar: Path, estado_do_xdg: Path) -> None:
    texto = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    inicio = texto.index(DEPOIS_DO_DIARIO_DO_KERNEL) + len(DEPOIS_DO_DIARIO_DO_KERNEL)
    bloco = texto[inicio:texto.index(FIM_DO_QUE_O_INSTALL_ESCREVEU, inicio)
                  + len(FIM_DO_QUE_O_INSTALL_ESCREVEU)]
    preludio = (f'ESTADO_DO_RADIO="{estado_do_xdg}"\n'
                f'ESTADOS_DO_HEFESTO=("{estado_do_xdg}" "{lar}/.local/state/hefesto-dualsense4unix")\n')
    subprocess.run(["bash", "-c", preludio + bloco], check=True, timeout=60,
                   env={"HOME": str(lar), "PATH": os.environ["PATH"]})


def test_o_estado_que_o_install_escreveu_sai_e_a_pasta_vazia_junto(tmp_path: Path) -> None:
    lar = tmp_path / "lar"
    estados = (tmp_path / "estado-do-xdg" / "hefesto-dualsense4unix",
               lar / ".local" / "state" / "hefesto-dualsense4unix")
    for estado in estados:
        estado.mkdir(parents=True)
        for nome in O_QUE_O_INSTALL_ESCREVE:
            (estado / nome).write_text("x\n", encoding="utf-8")
    _desinstalar_o_estado(lar, estados[0])
    assert [e for e in estados if e.exists()] == []


def test_o_dado_de_quem_usa_fica_na_pasta_de_estado(tmp_path: Path) -> None:
    lar = tmp_path / "lar"
    estado = lar / ".local" / "state" / "hefesto-dualsense4unix"
    estado.mkdir(parents=True)
    (estado / "install-tempo-por-passo.tsv").write_text("3\t[1/11] x\n", encoding="utf-8")
    (estado / "memoria_dos_jogos.json").write_text("{}", encoding="utf-8")
    _desinstalar_o_estado(lar, estado)
    assert sorted(p.name for p in estado.iterdir()) == ["memoria_dos_jogos.json"]


def test_todo_arquivo_que_o_install_escreve_no_estado_tem_quem_o_tire() -> None:
    install = (RAIZ / "install.sh").read_text(encoding="utf-8")
    uninstall = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    nomes = set(re.findall(
        r"(?:state\}?/hefesto-dualsense4unix|_ESTADO_DO_INSTALL\})/([A-Za-z0-9._-]+)", install))
    assert {"install-pulou-root", "install-tempo-por-passo.tsv"} <= nomes
    sem_dono = sorted(n for n in nomes if not n.startswith("install-") and n not in uninstall)
    assert sem_dono == []
    assert 'rm -f "${_estado}"/install-*' in uninstall


MINUTO = 60.0


def test_seiscentas_paradas_em_dezesseis_minutos_avisam() -> None:
    linha = cmd_doctor._linha_do_atraso(
        {"poll.laco.lentas": 626, "poll.laco.pior_us": 690_100, "poll.laco.lenta.sleep": 690_100},
        vida_s=16 * MINUTO,
    )
    assert linha is not None
    assert linha[0] == "[WARN]", linha
    assert "626 paradas acima de 100 ms" in linha[1]
    assert "por minuto em 16,0 min de serviço" in linha[1]
    assert "janelas e bandejas abertas e as extensões" in linha[1]


def test_tres_paradas_em_uma_hora_ficam_ok() -> None:
    linha = cmd_doctor._linha_do_atraso({"poll.laco.lentas": 3}, vida_s=60 * MINUTO)
    assert linha is not None and linha[0] == "[ OK ]", linha


def _tag_do_atraso(paradas: int, vida_s: float | None) -> str:
    linha = cmd_doctor._linha_do_atraso({"poll.laco.lentas": paradas}, vida_s=vida_s)
    assert linha is not None
    return linha[0]


def test_as_paradas_da_subida_nao_acusam_e_sem_a_vida_so_informa() -> None:
    assert _tag_do_atraso(4, 2 * MINUTO) == "[ OK ]"
    assert _tag_do_atraso(626, None) == "[INFO]"
    assert _tag_do_atraso(0, None) == "[ OK ]"


def test_as_esperas_da_fila_contam_na_taxa() -> None:
    linha = cmd_doctor._linha_do_atraso(
        {"poll.laco.lentas": 0, "poll.pool.lentas": 300}, vida_s=20 * MINUTO
    )
    assert linha is not None and linha[0] == "[WARN]", linha


def test_o_tique_com_parte_pesada_acima_do_orcamento_avisa() -> None:
    def linha(medidos: int, estouros: int) -> tuple[str, str] | None:
        return cmd_doctor._linha_do_tique(
            {"poll.tique.medidos": medidos, "poll.tique.estouros": estouros}
        )

    pesado, leve, pouco_medido = linha(47687, 1786), linha(47687, 3), linha(100, 40)
    assert pesado is not None and pesado[0] == "[WARN]", pesado
    assert pesado[1].startswith("tique do laço: 1786 de 47687 acima de 16,7 ms")
    assert leve is not None and leve[0] == "[ OK ]", leve
    assert pouco_medido is not None and pouco_medido[0] == "[ OK ]", pouco_medido


class _Cliente:
    def __init__(self, contadores: dict[str, Any]) -> None:
        self._contadores = contadores

    async def __aenter__(self) -> _Cliente:
        return self

    async def __aexit__(self, *_a: Any) -> None:
        return None

    async def call(self, metodo: str, *_a: Any, **_k: Any) -> dict[str, Any]:
        if metodo == "daemon.state_full":
            return {"counters": self._contadores}
        return {"profiles": []} if metodo == "profile.list" else {"paused": False}


def _as_linhas_do_daemon(
    monkeypatch: pytest.MonkeyPatch, contadores: dict[str, Any], vida_s: float | None
) -> tuple[list[tuple[str, str]], list[int]]:
    chamadas: list[int] = []

    def vida() -> float | None:
        chamadas.append(1)
        return vida_s

    monkeypatch.setattr(ipc_client.IpcClient, "connect", lambda *_a, **_k: _Cliente(contadores))
    monkeypatch.setattr(cmd_doctor, "_vida_do_servico_s", vida)
    return asyncio.run(cmd_doctor._daemon_checks()), chamadas


def test_o_doctor_le_a_vida_da_unit_so_quando_ha_parada(monkeypatch: pytest.MonkeyPatch) -> None:
    linhas, chamadas = _as_linhas_do_daemon(
        monkeypatch, {"poll.laco.lentas": 626, "poll.pool.lentas": 0}, vida_s=16 * MINUTO
    )
    do_atraso = [(t, m) for t, m in linhas if m.startswith("atraso do serviço")]
    assert do_atraso and do_atraso[0][0] == "[WARN]", linhas
    assert chamadas == [1]
    linhas, chamadas = _as_linhas_do_daemon(monkeypatch, {"poll.laco.lentas": 0}, vida_s=None)
    assert chamadas == []
    assert [t for t, m in linhas if m.startswith("atraso do serviço")] == ["[ OK ]"]


def test_a_vida_ilegivel_diz_o_motivo_e_nao_acusa(monkeypatch: pytest.MonkeyPatch) -> None:
    def _sem_systemctl() -> float | None:
        raise FileNotFoundError("systemctl")

    monkeypatch.setattr(
        ipc_client.IpcClient, "connect", lambda *_a, **_k: _Cliente({"poll.laco.lentas": 626})
    )
    monkeypatch.setattr(cmd_doctor, "_vida_do_servico_s", _sem_systemctl)
    linhas = asyncio.run(cmd_doctor._daemon_checks())
    assert ("[INFO]", "vida do serviço ilegível (FileNotFoundError)") in linhas
    do_atraso = [(t, m) for t, m in linhas if m.startswith("atraso do serviço")]
    assert do_atraso == [("[INFO]", do_atraso[0][1])], linhas
    assert do_atraso[0][1].endswith("sem a vida do serviço, sem taxa")


def _o_sh_de_mentira(pasta: Path, falhas: int, avisos: int, rc: int) -> Path:
    sh = pasta / "doctor.sh"
    sh.write_text(
        "printf '[WARN] um aviso do script\\n'\n"
        'if [ -n "${HEFESTO_DOCTOR_CONTAGEM:-}" ]; then\n'
        f'  echo "{falhas} {avisos}" > "$HEFESTO_DOCTOR_CONTAGEM"\n'
        "else\n"
        f"  echo ' Diagnóstico: tudo OK ({avisos} aviso(s))'\n"
        "fi\n"
        f"exit {rc}\n",
        encoding="utf-8",
    )
    return sh


def _o_doctor_com(
    monkeypatch: pytest.MonkeyPatch,
    pasta: Path,
    *,
    do_script: tuple[int, int, int],
    do_daemon: list[tuple[str, str]],
    args: tuple[str, ...] = (),
) -> Any:
    async def _checks() -> list[tuple[str, str]]:
        return do_daemon

    monkeypatch.setattr(cmd_doctor, "_find_doctor_sh", lambda: _o_sh_de_mentira(pasta, *do_script))
    for bloco in (
        "_print_storm_block",
        "_print_bloco_contratos",
        "_print_bloco_proton_fixado",
        "_print_bloco_receitas",
        "_print_bloco_entrada",
        "_print_bloco_registro",
        "_print_bloco_extensoes",
        "_print_bloco_install",
    ):
        monkeypatch.setattr(cmd_doctor, bloco, lambda: 0)
    monkeypatch.setattr(cmd_doctor, "_print_bloco_perfis", lambda: False)
    monkeypatch.setattr(cmd_doctor, "_daemon_checks", _checks)
    return CliRunner().invoke(app, ["doctor", *args])


def _linhas_i17(saida: str) -> list[str]:
    return [linha for linha in saida.splitlines() if linha.strip()]


def test_o_veredito_e_uma_linha_so_no_fim_e_soma_o_script_e_os_blocos(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    r = _o_doctor_com(
        monkeypatch, tmp_path, do_script=(0, 12, 0), do_daemon=[("[WARN]", "um aviso do bloco")]
    )
    linhas = _linhas_i17(r.output)
    assert r.exit_code == 1
    assert linhas[-1] == "Diagnóstico: 13 avisos, nenhuma falha. Código de saída 1: só avisos."
    assert not any("tudo OK" in linha for linha in linhas), r.output
    assert sum(linha.startswith("Diagnóstico:") for linha in linhas) == 1


def test_um_aviso_so_nos_blocos_diz_um_aviso(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    r = _o_doctor_com(
        monkeypatch, tmp_path, do_script=(0, 0, 0), do_daemon=[("[WARN]", "um aviso do bloco")]
    )
    ultima = _linhas_i17(r.output)[-1]
    assert ultima == "Diagnóstico: 1 aviso, nenhuma falha. Código de saída 1: só avisos."


def test_aviso_so_do_script_entra_na_conta_e_nao_muda_o_codigo(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    r = _o_doctor_com(monkeypatch, tmp_path, do_script=(0, 2, 0), do_daemon=[("[ OK ]", "x")])
    assert r.exit_code == 0
    ultima = _linhas_i17(r.output)[-1]
    assert ultima.startswith("Diagnóstico: 2 avisos, nenhuma falha. Código de saída 0")


def test_aviso_so_dos_perfis_nao_e_dito_como_do_script(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    r = _o_doctor_com(monkeypatch, tmp_path, do_script=(0, 0, 0), do_daemon=[("[ OK ]", "x")])
    assert r.exit_code == 0

    def _perfis_com_aviso() -> bool:
        cmd_doctor._bloco("perfis", [("[WARN]", "perfil sem jogo")])
        return False

    monkeypatch.setattr(cmd_doctor, "_print_bloco_perfis", _perfis_com_aviso)
    r = CliRunner().invoke(app, ["doctor"])
    assert r.exit_code == 0
    assert _linhas_i17(r.output)[-1] == (
        "Diagnóstico: 1 aviso, nenhuma falha. Código de saída 0: esses avisos não mudam o código."
    )


def test_falha_do_script_e_do_bloco_somam_e_o_codigo_e_dois(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    r = _o_doctor_com(
        monkeypatch, tmp_path, do_script=(1, 2, 1), do_daemon=[("[FAIL]", "serviço parado")]
    )
    assert r.exit_code == 2
    assert _linhas_i17(r.output)[-1] == "Diagnóstico: 2 falhas e 2 avisos. Código de saída 2: há falha."


def test_sem_aviso_nem_falha_o_codigo_e_zero(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    r = _o_doctor_com(monkeypatch, tmp_path, do_script=(0, 0, 0), do_daemon=[("[ OK ]", "x")])
    assert r.exit_code == 0
    assert _linhas_i17(r.output)[-1] == "Diagnóstico: nenhum aviso e nenhuma falha. Código de saída 0."


def test_o_json_segue_so_a_lista_dos_blocos(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    r = _o_doctor_com(
        monkeypatch, tmp_path, do_script=(0, 0, 0), do_daemon=[("[WARN]", "x")], args=("--json",)
    )
    assert json.loads(r.stdout)[0]["mensagem"] == "x"


def test_o_script_so_imprime_o_veredito_dele_rodado_sozinho() -> None:
    texto = (RAIZ / "scripts" / "doctor.sh").read_text(encoding="utf-8")
    fecho = texto[texto.rindex('if [[ -n "${HEFESTO_DOCTOR_CONTAGEM:-}" ]]; then') :]
    fecho = fecho[: fecho.index("\n}\n")]
    antes, _fi, depois = fecho.partition("else")
    assert "Diagnóstico:" not in antes
    assert re.search(r"Diagnóstico: tudo OK", depois)
    assert 'printf \'%d %d\\n\' "${FAILS}" "${WARNS}"' in antes


def _amb(
    tmp_path: Path, saidas: dict[str, tuple[int, str]], env: dict[str, str] | None = None
) -> cf.Ambiente:
    def rodar(argv):
        return saidas.get(argv[0], cf.Falta("sem a ferramenta"))

    return cf.Ambiente(rodar=rodar, home=tmp_path / "home", env=env or {}, raiz=tmp_path / "raiz")


def test_bluez_que_nao_responde_nomeia_contrato_e_comando(tmp_path):
    amb = _amb(tmp_path, {"busctl": (1, "")})
    linhas = cf.linhas_do_doctor(amb, [c for c in cf.CONTRATOS if c.id == "bluez-dbus"])
    ((tag, msg),) = linhas
    assert tag == "[WARN]"
    assert "bluez-dbus" in msg and "busctl --system tree org.bluez" in msg


def test_bluez_que_responde_e_ok(tmp_path):
    amb = _amb(tmp_path, {"busctl": (0, "/org/bluez\n/org/bluez/hci0\n")})
    ((tag, _),) = cf.linhas_do_doctor(amb, [c for c in cf.CONTRATOS if c.id == "bluez-dbus"])
    assert tag == "[ OK ]"


def test_pactl_sem_json_quebra_o_contrato_do_som(tmp_path):
    amb = _amb(tmp_path, {"pactl": (0, "Server String: x\n")})
    ((tag, msg),) = cf.linhas_do_doctor(
        amb, [c for c in cf.CONTRATOS if c.id == "pipewire-pactl-json"]
    )
    assert tag == "[WARN]" and "pipewire-pactl-json" in msg and "pactl --format=json info" in msg


def test_pactl_com_json_e_ok(tmp_path):
    amb = _amb(tmp_path, {"pactl": (0, '{"server_name": "PipeWire"}')})
    ((tag, _),) = cf.linhas_do_doctor(
        amb, [c for c in cf.CONTRATOS if c.id == "pipewire-pactl-json"]
    )
    assert tag == "[ OK ]"


def test_dono_ausente_e_info_e_nao_defeito(tmp_path):
    amb = _amb(tmp_path, {})
    tags = {
        c.id: cf.linhas_do_doctor(amb, [c])[0][0]
        for c in cf.CONTRATOS
        if c.id
        in (
            "bluez-dbus",
            "pipewire-wpctl",
            "steam-localconfig",
            "proton-de-terceiros",
            "cosmic-config",
        )
    }
    assert set(tags.values()) == {"[INFO]"}


def test_nos_do_kernel_faltando_nomeia_o_no(tmp_path):
    amb = _amb(tmp_path, {})
    ((tag, msg),) = cf.linhas_do_doctor(amb, [c for c in cf.CONTRATOS if c.id == "kernel-nos"])
    assert tag == "[WARN]" and "/dev/uinput" in msg and "ls -l" in msg


def test_nos_do_kernel_presentes_e_ok(tmp_path):
    raiz = tmp_path / "raiz"
    for o_rel in ("dev/uinput", "dev/uhid"):
        (raiz / o_rel).parent.mkdir(parents=True, exist_ok=True)
        (raiz / o_rel).write_text("")
    (raiz / "dev/input").mkdir(parents=True, exist_ok=True)
    (raiz / "sys/class/hidraw").mkdir(parents=True, exist_ok=True)
    ((tag, _),) = cf.linhas_do_doctor(
        _amb(tmp_path, {}), [c for c in cf.CONTRATOS if c.id == "kernel-nos"]
    )
    assert tag == "[ OK ]"


def test_localconfig_sem_a_raiz_quebra(tmp_path):
    conf = tmp_path / "home/.steam/steam/userdata/1/config/localconfig.vdf"
    conf.parent.mkdir(parents=True)
    conf.write_text('"Outra"\n{\n}\n', encoding="utf-8")
    ((tag, msg),) = cf.linhas_do_doctor(
        _amb(tmp_path, {}), [c for c in cf.CONTRATOS if c.id == "steam-localconfig"]
    )
    assert tag == "[WARN]" and "steam-localconfig" in msg
    conf.write_text('"UserLocalConfigStore"\n{\n}\n', encoding="utf-8")
    ((tag, _),) = cf.linhas_do_doctor(
        _amb(tmp_path, {}), [c for c in cf.CONTRATOS if c.id == "steam-localconfig"]
    )
    assert tag == "[ OK ]"


def test_os_jogos_de_fora_que_nao_abrem_quebram_o_contrato_da_steam(tmp_path):
    steam = [c for c in cf.CONTRATOS if c.id == "steam-localconfig"]
    assert "cfg:shortcuts.vdf" in steam[0].cobre
    for conta in ("1", "2"):
        pasta = tmp_path / f"home/.steam/steam/userdata/{conta}/config"
        pasta.mkdir(parents=True)
        (pasta / "localconfig.vdf").write_text('"UserLocalConfigStore"\n{\n}\n', encoding="utf-8")
    de_fora = tmp_path / "home/.steam/steam/userdata/2/config/shortcuts.vdf"
    ((tag, _),) = cf.linhas_do_doctor(_amb(tmp_path, {}), steam)
    assert tag == "[ OK ]"
    de_fora.write_bytes(b"\x00shortcuts\x00\x08\x08")
    ((tag, _),) = cf.linhas_do_doctor(_amb(tmp_path, {}), steam)
    assert tag == "[ OK ]"
    de_fora.write_bytes(b"\x00shortcuts\x00\x00")
    ((tag, msg),) = cf.linhas_do_doctor(_amb(tmp_path, {}), steam)
    assert tag == "[WARN]" and "steam-localconfig" in msg and "shortcuts.vdf" in msg
    de_fora.write_bytes(b"texto que a Steam nunca escreveria")
    ((tag, msg),) = cf.linhas_do_doctor(_amb(tmp_path, {}), steam)
    assert tag == "[WARN]" and "shortcuts.vdf" in msg


def test_proton_sem_executavel_quebra(tmp_path):
    pasta = tmp_path / "home/.steam/steam/compatibilitytools.d/GE-Proton11-8"
    pasta.mkdir(parents=True)
    (pasta / "compatibilitytool.vdf").write_text("x")
    ((tag, msg),) = cf.linhas_do_doctor(
        _amb(tmp_path, {}), [c for c in cf.CONTRATOS if c.id == "proton-de-terceiros"]
    )
    assert tag == "[WARN]" and "GE-Proton11-8" in msg
    (pasta / "proton").write_text("#!/bin/sh\n")
    ((tag, _),) = cf.linhas_do_doctor(
        _amb(tmp_path, {}), [c for c in cf.CONTRATOS if c.id == "proton-de-terceiros"]
    )
    assert tag == "[ OK ]"


def test_cosmic_so_pergunta_na_sessao_cosmic(tmp_path):
    ((tag, _),) = cf.linhas_do_doctor(
        _amb(tmp_path, {}, {"XDG_CURRENT_DESKTOP": "GNOME"}),
        [c for c in cf.CONTRATOS if c.id == "cosmic-config"],
    )
    assert tag == "[INFO]"
    ((tag, _),) = cf.linhas_do_doctor(
        _amb(tmp_path, {}, {"XDG_CURRENT_DESKTOP": "COSMIC"}),
        [c for c in cf.CONTRATOS if c.id == "cosmic-config"],
    )
    assert tag == "[WARN]"


def test_o_doctor_imprime_o_bloco(capsys, monkeypatch):
    from hefesto_dualsense4unix.cli import cmd_doctor

    monkeypatch.setattr(
        cf, "linhas_do_doctor", lambda *a, **k: [("[WARN]", "o contrato x-y quebrou")]
    )
    cmd_doctor._print_bloco_contratos()
    saida = capsys.readouterr().out
    assert "contratos de fora" in saida and "o contrato x-y quebrou" in saida


def test_ferramenta_que_nao_existe_e_falta_com_motivo_e_nao_silencio():
    saida = cf.rodar_de_verdade(["ferramenta-que-nao-existe-hefesto"])
    assert isinstance(saida, cf.Falta) and saida.motivo


def test_pactl_com_rc_diferente_de_zero_diz_o_rc(tmp_path):
    amb = _amb(tmp_path, {"pactl": (3, "")})
    ((tag, msg),) = cf.linhas_do_doctor(
        amb, [c for c in cf.CONTRATOS if c.id == "pipewire-pactl-json"]
    )
    assert tag == "[WARN]" and "rc=3" in msg


def test_ferramenta_que_existe_e_nao_responde_quebra_e_nao_e_ausencia(tmp_path):
    def rodar(argv):
        return cf.Falta("TimeoutExpired: 3 s", ausente=False)

    amb = cf.Ambiente(rodar=rodar, home=tmp_path, env={}, raiz=tmp_path)
    for ident in ("bluez-dbus", "pipewire-pactl-json", "pipewire-wpctl", "systemd-usuario"):
        ((tag, msg),) = cf.linhas_do_doctor(amb, [c for c in cf.CONTRATOS if c.id == ident])
        assert tag == "[WARN]" and ident in msg and "TimeoutExpired" in msg


def test_rodar_de_verdade_separa_ausente_de_quem_nao_responde(monkeypatch):
    monkeypatch.setattr(cf, "ESPERA_S", 0.2)
    sem = cf.rodar_de_verdade(["ferramenta-que-nao-existe-hefesto"])
    assert isinstance(sem, cf.Falta) and sem.ausente
    lenta = cf.rodar_de_verdade(["sleep", "10"])
    assert isinstance(lenta, cf.Falta) and not lenta.ausente


def _sony(tmp_path, saidas):
    return cf.linhas_do_doctor(
        _amb(tmp_path, saidas), [c for c in cf.CONTRATOS if c.id == "kernel-driver-sony"]
    )[0]


def test_driver_sony_sem_controle_desde_o_boot_e_ok_se_o_kernel_o_tem(tmp_path):
    ko = "/lib/modules/x/kernel/drivers/hid/hid-playstation.ko.zst\n"
    tag, _ = _sony(tmp_path, {"modinfo": (0, ko)})
    assert tag == "[ OK ]"
    tag, msg = _sony(tmp_path, {"modinfo": (1, "")})
    assert tag == "[WARN]" and "kernel-driver-sony" in msg and "modinfo" in msg
    tag, _ = _sony(tmp_path, {})
    assert tag == "[INFO]"
    (tmp_path / "raiz/sys/bus/hid/drivers/playstation").mkdir(parents=True)
    tag, _ = _sony(tmp_path, {"modinfo": (1, "")})
    assert tag == "[ OK ]"


CONTA = "contaficticia"


HOME = f"/home/{CONTA}"


ENDERECO = "aa:bb:cc:dd:ee:ff"


ENDERECO_NA_PERNA = f"{ENDERECO[:8]}:00:00:ff"


FORMAS_DO_ENDERECO = (
    "aa:bb:cc:dd:ee:ff",
    "aa-bb-cc-dd-ee-ff",
    "dev_AA_BB_CC_DD_EE_FF",
    "aabbccddeeff",
)


_O_MIOLO = re.compile(r"dd[:\-_.]?ee", re.IGNORECASE)


def _o_sh_de_mentira_i19(pasta: Path) -> Path:
    corpo = ["#!/usr/bin/env bash"]
    corpo += [f"printf '[WARN] controle %s sem pareamento\\n' '{f}'" for f in FORMAS_DO_ENDERECO]
    corpo += [
        f"printf '[FAIL] sem a pasta {HOME}/.config/hefesto (conta %s)\\n' '{CONTA}'",
        f"printf '[INFO] %s\\n' 'o stderr do script também: {ENDERECO}' >&2",
        "exit 1",
    ]
    sh = pasta / "doctor.sh"
    sh.write_text("\n".join(corpo) + "\n", encoding="utf-8")
    return sh


@pytest.fixture
def conta(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setenv("HOME", HOME)
    monkeypatch.setenv("LOGNAME", CONTA)
    monkeypatch.setenv("USER", CONTA)
    sh = _o_sh_de_mentira_i19(tmp_path)
    monkeypatch.setattr(cmd_doctor, "_find_doctor_sh", lambda: sh)
    return sh


def _rodar_o_sh(capfd: pytest.CaptureFixture[str], para_colar: bool) -> tuple[int, str]:
    cmd_doctor._SAIDA.para_colar = para_colar
    try:
        rc = cmd_doctor._rodar_o_doctor_sh(fix=False, quiet=False)
    finally:
        cmd_doctor._SAIDA.para_colar = False
    saida = capfd.readouterr()
    return rc, saida.out + saida.err


def test_a_saida_de_colar_do_doctor_sh_nao_traz_endereco_nem_conta(
    conta: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    rc, saida = _rodar_o_sh(capfd, para_colar=True)
    assert rc == cmd_doctor._GRAVIDADE_FAIL
    assert not _O_MIOLO.search(saida), saida
    assert CONTA not in saida, saida
    assert HOME not in saida, saida
    assert "~/.config/hefesto" in saida
    assert saida.count(ENDERECO_NA_PERNA) == 2, saida
    assert "o stderr do script também" in saida


def test_sem_a_opcao_a_saida_segue_igual(conta: Path, capfd: pytest.CaptureFixture[str]) -> None:
    rc, saida = _rodar_o_sh(capfd, para_colar=False)
    assert rc == cmd_doctor._GRAVIDADE_FAIL
    for forma in FORMAS_DO_ENDERECO:
        assert forma in saida
    assert f"{HOME}/.config/hefesto" in saida
    assert CONTA in saida


def test_os_blocos_em_python_saem_na_mascara(
    conta: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    linhas = [
        ("[WARN]", f"o controle {ENDERECO} está no bond de {HOME}/.local/state"),
        ("[ OK ]", f"conta {CONTA}"),
    ]
    cmd_doctor._SAIDA.para_colar = True
    try:
        cmd_doctor._bloco("bloco de teste", linhas)
        cmd_doctor._SAIDA.como_json = True
        cmd_doctor._bloco("bloco de teste", linhas)
    finally:
        cmd_doctor._SAIDA.para_colar = False
        cmd_doctor._SAIDA.como_json = False
        achados = cmd_doctor._SAIDA.achados
        cmd_doctor._SAIDA.achados = []
    texto = capsys.readouterr().out
    em_json = json.dumps(achados)
    for saida in (texto, em_json):
        assert not _O_MIOLO.search(saida), saida
        assert CONTA not in saida and HOME not in saida, saida
    assert ENDERECO_NA_PERNA in texto
    assert "~/.local/state" in texto


def test_a_opcao_chega_ao_comando(monkeypatch: pytest.MonkeyPatch) -> None:
    pedidos: dict[str, Any] = {}
    monkeypatch.setattr(cmd_doctor, "doctor_cmd", lambda **kw: pedidos.update(kw))
    resultado = CliRunner().invoke(app, ["doctor", "--para-colar"])
    assert resultado.exit_code == 0, resultado.output
    assert pedidos["para_colar"] is True
    CliRunner().invoke(app, ["doctor"])
    assert pedidos["para_colar"] is False


def _triagem() -> Any:
    spec = importlib.util.spec_from_file_location(
        "triagem_do_doctor_para_colar", RAIZ / "scripts" / "github" / "triagem.py"
    )
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["triagem_do_doctor_para_colar"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def _corpo(doctor: str) -> str:
    campo = f"### Saída do doctor\n\n```shell\n{doctor}\n```"
    return f"### O que aconteceu\n\nx\n\n{campo}\n\n### Mais\n\ny"


def test_a_triagem_pede_para_editar_a_issue_com_endereco_inteiro() -> None:
    t = _triagem()
    cru = f"[WARN] o controle {ENDERECO} está pela metade e o resto da saida"
    for acao in ("opened", "edited"):
        d = t.decidir(_corpo(cru), ["bug"], acao)
        assert d == {"adicionar": [t.ROTULO], "remover": [], "comentar": True, "endereco": True}
    assert "--para-colar" in t.COMENTARIO_DO_ENDERECO
    assert "edite a issue" in t.COMENTARIO_DO_ENDERECO


def test_a_triagem_aceita_a_saida_mascarada_e_tira_o_rotulo_depois_da_edicao() -> None:
    t = _triagem()
    mascarada = f"[WARN] o controle {ENDERECO_NA_PERNA} está pela metade e o resto da saida"
    assert t.decidir(_corpo(mascarada), ["bug"], "opened") == {
        "adicionar": [], "remover": [], "comentar": False,
    }
    assert t.decidir(_corpo(mascarada), ["bug", t.ROTULO], "edited") == {
        "adicionar": [], "remover": [t.ROTULO], "comentar": False,
    }
    cru = f"[WARN] o controle {ENDERECO} está pela metade e o resto da saida"
    assert t.decidir(_corpo(cru), ["bug", t.ROTULO], "edited") == {
        "adicionar": [], "remover": [], "comentar": False,
    }


def test_o_comentario_da_triagem_pede_o_doctor_de_colar() -> None:
    t = _triagem()
    assert "doctor --para-colar" in t.COMENTARIO


def test_o_shellcheck_recebe_um_arquivo_por_chamada(tmp_path: Path) -> None:
    registro = tmp_path / "chamadas"
    falso = tmp_path / "shellcheck"
    falso.write_text('#!/bin/sh\nshift 2\necho "$#" >> "$REGISTRO"\n', encoding="utf-8")
    falso.chmod(0o755)
    ambiente = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "REGISTRO": str(registro)}
    feito = subprocess.run(
        ["bash", "scripts/portoes.sh", "--so", "shellcheck"],
        cwd=RAIZ, env=ambiente, capture_output=True, text=True, timeout=120, check=False,
    )
    assert feito.returncode == 0, feito.stdout + feito.stderr
    chamadas = registro.read_text(encoding="utf-8").split()
    assert len(chamadas) > 10 and set(chamadas) == {"1"}


MARCA = re.compile(r'urlopen\(|urlretrieve\(|(?<![\w-])curl +-|(?<![\w-])wget +-|"wheel", "--wheel-dir"'
                   r'|source --download-only')


ONDE = ("src", "scripts", "assets", "install.sh", "uninstall.sh")


PROPRIO = "src/hefesto_dualsense4unix/utils/o_que_se_baixa.py"


def _arquivos() -> list[Path]:
    achados: list[Path] = []
    for nome in ONDE:
        alvo = RAIZ / nome
        if alvo.is_file():
            achados.append(alvo)
        else:
            achados += [p for p in sorted(alvo.rglob("*"))
                        if p.is_file() and p.suffix in (".py", ".sh")]
    return achados


def _que_baixam() -> set[str]:
    return {str(p.relative_to(RAIZ)) for p in _arquivos()
            if str(p.relative_to(RAIZ)) != PROPRIO
            and MARCA.search(p.read_text(encoding="utf-8", errors="replace"))}


def test_todo_arquivo_que_baixa_esta_na_tabela() -> None:
    na_tabela = {b.baixa[0] for b in tabela.BAIXADOS}
    assert sorted(_que_baixam() - na_tabela) == []


def test_cada_entrada_aponta_para_codigo_que_existe() -> None:
    for b in tabela.BAIXADOS:
        for arquivo, trecho in (b.baixa, *([b.apaga] if b.apaga else [])):
            texto = (RAIZ / arquivo).read_text(encoding="utf-8", errors="replace")
            assert trecho and trecho in texto, f"{b.nome}: «{trecho}» não está em {arquivo}"


def test_nada_baixado_fica_sem_dono_e_sem_prazo() -> None:
    for b in tabela.BAIXADOS:
        assert b.raiz in tabela.RAIZES, b.nome
        assert b.prazo.strip(), f"{b.nome}: sem prazo"
        assert b.apaga or b.fica_porque.strip(), f"{b.nome}: ninguém apaga e não diz por que fica"
        assert not (b.sobra and b.apaga is None), f"{b.nome}: sobra sem quem apague"


def test_os_nomes_nao_se_repetem() -> None:
    nomes = [b.nome for b in tabela.BAIXADOS]
    assert len(nomes) == len(set(nomes))


def test_o_baixado_no_estado_sai_pelo_nome_e_nao_cai_no_backup() -> None:
    from hefesto_dualsense4unix.mods.vitrine import PASTA_DA_VITRINE

    desinstalar = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    no_estado = [b for b in tabela.BAIXADOS if b.raiz == "estado"]
    assert PASTA_DA_VITRINE in {b.caminho for b in no_estado}
    for b in tabela.BAIXADOS:
        assert not b.apaga or "nenhum passo o nomeia" not in b.apaga[1], b.nome
    for b in no_estado:
        assert f"\n                {b.caminho})\n" in desinstalar, f"{b.nome}: a limpeza não o nomeia"


_RAIZ = Path(__file__).resolve().parents[2]


def test_com_jogo_aberto_a_frase_diz_que_os_controles_do_jogo_ficam() -> None:
    frase = rl.frase_do_recibo(rl.Recibo(barrado_por_jogo=True))
    assert "sem tirar os controles do jogo" in frase
    assert "próximo" not in frase
    assert frase == "Tem jogo aberto: o serviço voltou sem tirar os controles do jogo."


def test_com_jogo_aberto_o_recibo_nao_vira_recado_na_tela() -> None:
    assert rl.Recibo(barrado_por_jogo=True).falhou is False


@pytest.mark.parametrize("recibo,frase", [
    (rl.Recibo(), "Nenhum lançador estava aberto — não havia o que repor."),
    (rl.Recibo(estavam_abertos=("Steam",), repostos=("Steam",)), "Fechei e reabri: Steam."),
])
def test_sem_jogo_a_frase_nao_muda(recibo: rl.Recibo, frase: str) -> None:
    assert rl.frase_do_recibo(recibo) == frase


def test_a_frase_com_jogo_aberto_so_vale_com_o_deposito_e_a_graca() -> None:
    from hefesto_dualsense4unix.broker import hidraw_broker

    unit = (_RAIZ / "assets" / "hefesto-dualsense4unix.service").read_text(encoding="utf-8")
    linhas = {
        chave.strip(): valor.strip()
        for chave, _, valor in (
            linha.partition("=") for linha in unit.splitlines()
            if linha and not linha.startswith("#") and "=" in linha
        )
    }
    assert int(linhas.get("FileDescriptorStoreMax", "0")) >= 12
    assert linhas.get("FileDescriptorStorePreserve") == "restart"
    assert hidraw_broker.GRACA_DO_PAD_USB_S >= 15.0


RAIZ_I23 = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"


TETO = 12


def _arquivos_com_systemctl() -> list[str]:
    return sorted(
        str(arquivo.relative_to(RAIZ_I23))
        for arquivo in RAIZ_I23.rglob("*.py")
        if '"systemctl"' in arquivo.read_text(encoding="utf-8", errors="replace")
    )


def test_o_systemctl_nao_ganha_arquivo_novo():
    achados = _arquivos_com_systemctl()
    assert len(achados) <= TETO, achados


def test_o_teto_acompanha_a_queda():
    assert len(_arquivos_com_systemctl()) == TETO, "baixe o TETO para o número medido"


def test_as_acoes_e_o_doctor_so_chamam_pela_porta():
    for o_modulo in (daemon_actions, cmd_doctor):
        texto = Path(o_modulo.__file__).read_text(encoding="utf-8")
        assert '"systemctl"' not in texto, o_modulo.__name__


@pytest.fixture
def pedidos(monkeypatch):
    vistos: list[tuple[list[str], dict]] = []

    def rodar(argv, **opcoes):
        vistos.append((list(argv), opcoes))
        return subprocess.CompletedProcess(argv, 0, stdout="7\n", stderr="")

    monkeypatch.setattr(porta.subprocess, "run", rodar)
    return vistos


def test_a_porta_poe_o_usuario_o_prazo_e_o_texto(pedidos):
    feito = porta.systemctl_do_usuario(["is-active", "x.service"], prazo=2.5)
    assert feito.stdout == "7\n"
    argv, opcoes = pedidos[0]
    assert argv == ["systemctl", "--user", "is-active", "x.service"]
    assert opcoes == {"capture_output": True, "text": True, "check": False, "timeout": 2.5}


def test_o_invoke_guarda_o_prazo_por_verbo_e_o_estouro(pedidos, monkeypatch):
    daemon_actions.invoke_systemctl(["restart", "x.service"], capture=True)
    argv, opcoes = pedidos[0]
    assert argv == ["systemctl", "--user", "restart", "x.service"]
    assert opcoes["timeout"] == daemon_actions.prazo_do_systemctl(["restart"])
    assert opcoes["capture_output"] is True

    def estoura(argv, **_opcoes):
        raise subprocess.TimeoutExpired(argv, 1.0)

    monkeypatch.setattr(porta.subprocess, "run", estoura)
    feito = daemon_actions.invoke_systemctl(["status"])
    assert feito is not None and feito.returncode == daemon_actions.PRAZO_ESTOURADO_RC

    def falta(argv, **_opcoes):
        raise FileNotFoundError("systemctl")

    monkeypatch.setattr(porta.subprocess, "run", falta)
    assert daemon_actions.invoke_systemctl(["status"]) is None


def test_o_doctor_le_as_voltas_pela_porta(pedidos):
    cmd_doctor._linha_das_voltas_sozinho()
    argv, opcoes = pedidos[0]
    assert argv[:3] == ["systemctl", "--user", "show"]
    assert "--property=NRestarts" in argv
    assert opcoes["timeout"] == cmd_doctor._PRAZO_DO_SYSTEMCTL_S


def test_a_guarda_do_steam_input_se_mede_pela_porta(pedidos):
    daemon_actions.medir_guarda_do_steam_input()
    argv, opcoes = pedidos[0]
    assert argv[:4] == ["systemctl", "--user", "show", daemon_actions.GUARDA_STEAM_INPUT_TIMER]
    assert opcoes["timeout"] == 5


def _lar(tmp_path, monkeypatch):
    antigo = tmp_path / "antigo"
    (antigo / "profiles").mkdir(parents=True)
    novo = tmp_path / "novo"
    novo.mkdir()
    monkeypatch.setattr(
        mlp,
        "_LEGACY",
        types.SimpleNamespace(user_config_dir=str(antigo), user_data_dir=str(tmp_path / "d")),
    )
    monkeypatch.setattr(xdg_paths, "config_dir", lambda ensure=False: novo)
    monkeypatch.setattr(xdg_paths, "data_dir", lambda ensure=False: tmp_path / "dn")
    return antigo, novo


def test_a_segunda_subida_nao_traz_de_volta_o_que_se_apagou(tmp_path, monkeypatch):
    antigo, novo = _lar(tmp_path, monkeypatch)
    (antigo / "profiles" / "fps.json").write_text("{}", encoding="utf-8")
    (antigo / "native_mode.flag").write_text("x", encoding="utf-8")

    assert sorted(mlp.migrate_legacy_paths()["config"]) == ["native_mode.flag", "profiles/fps.json"]
    (novo / "profiles" / "fps.json").unlink()
    (novo / "native_mode.flag").unlink()

    assert mlp.migrate_legacy_paths() == {}
    assert not (novo / "profiles" / "fps.json").exists()
    assert not (novo / "native_mode.flag").exists()


def test_a_marca_nasce_mesmo_sem_nada_a_copiar(tmp_path, monkeypatch):
    antigo, novo = _lar(tmp_path, monkeypatch)
    assert mlp.migrate_legacy_paths() == {}
    (antigo / "session.json").write_text("{}", encoding="utf-8")
    assert mlp.migrate_legacy_paths() == {}
    assert not (novo / "session.json").exists()


def test_nome_desconhecido_de_outra_ferramenta_nao_se_copia(tmp_path, monkeypatch):
    antigo, novo = _lar(tmp_path, monkeypatch)
    (antigo / "autoria-vedados").write_text("x", encoding="utf-8")
    (antigo / "biblioteca-vedada").mkdir()
    (antigo / "biblioteca-vedada" / "a.json").write_text("{}", encoding="utf-8")
    (antigo / "profiles" / "notas.txt").write_text("x", encoding="utf-8")
    (antigo / "maquina.json").write_text("{}", encoding="utf-8")

    assert mlp.migrate_legacy_paths() == {"config": ["maquina.json"]}
    assert sorted(p.name for p in novo.iterdir() if not p.name.startswith(".")) == ["maquina.json"]


def test_o_que_o_produto_grava_e_e_de_quem_usa_viaja_e_o_que_o_install_refaz_nao(
    tmp_path, monkeypatch
):
    antigo, novo = _lar(tmp_path, monkeypatch)
    for nome in ("controllers.json", "gui_preferences.json", "zeros-dos-sensores.json",
                 "opcoes_por_jogo.txt", "gabinete.json"):
        (antigo / nome).write_text("{}", encoding="utf-8")

    assert sorted(mlp.migrate_legacy_paths()["config"]) == [
        "controllers.json", "gui_preferences.json", "opcoes_por_jogo.txt",
        "zeros-dos-sensores.json",
    ]
    assert not (novo / "gabinete.json").exists()


COPIAS = (
    "pyproject.toml",
    ".github/repositorio.yml",
    "scripts/check_version_consistency.py",
    "scripts/release/_comum.py",
    "scripts/release/versao.py",
    "scripts/github/aplicar.py",
)


def _rodar_i25(arvore: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, *args], cwd=arvore, capture_output=True, text=True,
                          check=False, timeout=60)


def _marcos_repetidos(texto: str, numero: str) -> str:
    blocos = re.split(r"(?m)^(?=  - titulo:)", texto)
    return "".join(re.sub(r"\d+(?:\.\d+){2,3}", numero, b) if re.search(r"recebe: (feita|aberta)\b", b)
                   else b for b in blocos)


@pytest.fixture
def arvore(tmp_path: Path) -> Path:
    raiz = tmp_path / "arvore"
    for o_rel in COPIAS:
        (raiz / o_rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(RAIZ / o_rel, raiz / o_rel)
    pyproject = raiz / "pyproject.toml"
    pyproject.write_text(re.sub(r'(?m)^version\s*=\s*"[^"]+"', 'version = "0.9.5.7"',
                                pyproject.read_text(encoding="utf-8"), count=1), encoding="utf-8")
    repo = raiz / ".github/repositorio.yml"
    repo.write_text(_marcos_repetidos(repo.read_text(encoding="utf-8"), "0.9.5.7"), encoding="utf-8")
    return raiz


def _titulos(arvore: Path) -> dict[str, list[str]]:
    import yaml

    dados = yaml.safe_load((arvore / ".github/repositorio.yml").read_text(encoding="utf-8"))
    achados: dict[str, list[str]] = {}
    for m in dados["milestones"]:
        if m.get("recebe") in ("feita", "aberta"):
            achados.setdefault(m["recebe"], []).append(str(m["titulo"]))
    return achados


def test_a_regua_reprova_o_marco_fora_da_conta_da_versao(arvore: Path) -> None:
    assert _titulos(arvore) == {"feita": ["0.9.5.7"], "aberta": ["0.9.5.7"]}
    r = _rodar_i25(arvore, "scripts/check_version_consistency.py")
    assert r.returncode == 1, r.stdout + r.stderr
    assert "`feita`" in r.stdout and "0.9.5.8" in r.stdout
    assert "`aberta`" in r.stdout and "0.9.5.9" in r.stdout


def test_gravar_a_versao_grava_os_marcos_da_serie_e_a_regua_aceita(arvore: Path) -> None:
    r = _rodar_i25(arvore, "scripts/release/versao.py", "--raiz", str(arvore), "gravar", "0.9.5.8",
               "--data", "2026-12-14")
    assert r.returncode == 0, r.stdout + r.stderr
    assert _titulos(arvore) == {"feita": ["0.9.5.9"], "aberta": ["0.9.5.10"]}
    texto = (arvore / ".github/repositorio.yml").read_text(encoding="utf-8")
    assert "sai na versão 0.9.5.9." in texto and "para a versão 0.9.5.10." in texto
    r = _rodar_i25(arvore, "scripts/check_version_consistency.py")
    assert r.returncode == 0, r.stdout + r.stderr


def test_acertar_os_marcos_cura_o_arquivo_com_titulo_repetido(arvore: Path) -> None:
    for args in (("init", "-q"), ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                                  "--allow-empty", "-m", "base"), ("tag", "v0.9.5.7")):
        subprocess.run(["git", "-C", str(arvore), *args], check=True, capture_output=True)
    r = _rodar_i25(arvore, "scripts/github/aplicar.py", "--acertar-os-marcos",
               "--arquivo", str(arvore / ".github/repositorio.yml"), "--tags-de", str(arvore))
    assert r.returncode == 0, r.stdout + r.stderr
    assert _titulos(arvore) == {"feita": ["0.9.5.8"], "aberta": ["0.9.5.9"]}
    assert _rodar_i25(arvore, "scripts/check_version_consistency.py").returncode == 0


@pytest.fixture
def isolated_systemd_user(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    xdg_config = tmp_path / "config"
    xdg_config.mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_config))
    monkeypatch.setattr(
        si, "executavel_do_produto", lambda: Path("/opt/hefesto/bin/hefesto-dualsense4unix")
    )
    return xdg_config / "systemd" / "user"


class DummyResult:
    def __init__(self, stdout: str = "") -> None:
        self.stdout = stdout
        self.returncode = 0


@pytest.fixture
def dummy_systemctl(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    calls: list[list[str]] = []

    def fake_run(cmd, check=True, capture_output=True, text=True, **kwargs):
        calls.append(list(cmd))
        return DummyResult(stdout="active (running)\n")

    monkeypatch.setattr(si.subprocess, "run", fake_run)
    monkeypatch.setattr(si.shutil, "which", lambda _n: "/usr/bin/systemctl")
    return calls


def test_find_assets_dir_retorna_path_existente():
    assets = find_assets_dir()
    assert (assets / SERVICE_NORMAL).exists()


def test_install_copia_unit_sem_enable_por_default(
    isolated_systemd_user: Path, dummy_systemctl: list
):
    installer = ServiceInstaller()
    dst = installer.install()
    assert dst.name == SERVICE_NORMAL
    assert dst.parent == isolated_systemd_user
    assert dst.exists()
    assert "ExecStart=/opt/hefesto/bin/hefesto-dualsense4unix daemon start" in dst.read_text(
        encoding="utf-8"
    )

    cmds = [" ".join(c) for c in dummy_systemctl]
    assert any("daemon-reload" in c for c in cmds)
    assert not any(f"enable {SERVICE_NORMAL}" in c for c in cmds)


def test_install_enable_opt_in(
    isolated_systemd_user: Path, dummy_systemctl: list
):
    installer = ServiceInstaller()
    installer.install(enable=True)

    cmds = [" ".join(c) for c in dummy_systemctl]
    assert any(f"enable {SERVICE_NORMAL}" in c for c in cmds)


def test_uninstall_remove_arquivo(isolated_systemd_user: Path, dummy_systemctl: list):
    isolated_systemd_user.mkdir(parents=True, exist_ok=True)
    (isolated_systemd_user / SERVICE_NORMAL).write_text("stub")

    installer = ServiceInstaller()
    removed = installer.uninstall()
    assert len(removed) == 1
    assert not (isolated_systemd_user / SERVICE_NORMAL).exists()


def test_uninstall_sem_nada_instalado(isolated_systemd_user: Path, dummy_systemctl: list):
    installer = ServiceInstaller()
    removed = installer.uninstall()
    assert removed == []


def test_start_stop_restart_status(isolated_systemd_user: Path, dummy_systemctl: list):
    installer = ServiceInstaller()
    installer.start()
    installer.stop()
    installer.restart()
    isolated_systemd_user.mkdir(parents=True, exist_ok=True)
    (isolated_systemd_user / SERVICE_NORMAL).write_text("dummy")
    text = installer.status_text()
    assert "active" in text

    cmds = [" ".join(c) for c in dummy_systemctl]
    assert any(f"start {SERVICE_NORMAL}" in c for c in cmds)
    assert any(f"stop {SERVICE_NORMAL}" in c for c in cmds)
    assert any(f"restart {SERVICE_NORMAL}" in c for c in cmds)


def test_status_text_unit_nao_instalada_retorna_mensagem_clara(
    isolated_systemd_user: Path, dummy_systemctl: list
):
    installer = ServiceInstaller()
    text = installer.status_text()
    assert "não instalada" in text
    assert "install-service" in text


def test_status_text_concatena_stdout_e_stderr(
    isolated_systemd_user: Path, monkeypatch: pytest.MonkeyPatch
):
    isolated_systemd_user.mkdir(parents=True, exist_ok=True)
    (isolated_systemd_user / SERVICE_NORMAL).write_text("dummy")

    class DualOutputResult:
        def __init__(self) -> None:
            self.stdout = "active (running)"
            self.stderr = "warning: unit deprecated"
            self.returncode = 0

    def fake_run(cmd, check=True, capture_output=True, text=True, **kwargs):
        return DualOutputResult()

    monkeypatch.setattr(si.subprocess, "run", fake_run)
    monkeypatch.setattr(si.shutil, "which", lambda _n: "/usr/bin/systemctl")
    installer = ServiceInstaller()
    text = installer.status_text()
    assert "active (running)" in text
    assert "warning: unit deprecated" in text
    assert "[stderr]" in text


def test_detect_installed_unit(
    isolated_systemd_user: Path,
    dummy_systemctl: list,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
):
    from hefesto_dualsense4unix.daemon import service_install as si_mod
    fake_dirs = [tmp_path / "fake-usr-lib", tmp_path / "fake-etc"]
    monkeypatch.setattr(si_mod, "SYSTEM_UNIT_DIRS", fake_dirs)

    installer = ServiceInstaller()
    assert installer.detect_installed_unit() is None

    isolated_systemd_user.mkdir(parents=True, exist_ok=True)
    (isolated_systemd_user / SERVICE_NORMAL).write_text("stub")
    assert installer.detect_installed_unit() == "hefesto-dualsense4unix"


def test_dry_run_nao_copia(isolated_systemd_user: Path, dummy_systemctl: list):
    installer = ServiceInstaller(dry_run=True)
    installer.install()
    assert not (isolated_systemd_user / SERVICE_NORMAL).exists()


def test_find_assets_dir_respeita_env_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fake = tmp_path / "fake_assets"
    fake.mkdir()
    (fake / SERVICE_NORMAL).write_text("stub")
    monkeypatch.setenv("HEFESTO_DUALSENSE4UNIX_ASSETS_DIR", str(fake))

    assert find_assets_dir() == fake


O_DESEMPENHO_VALE_EM_TODO_PC = "D-2112-O-DESEMPENHO-VALE-EM-TODO-PC"
CAMADA_DE_MAQUINA = RAIZ / "scripts" / "lib" / "camada_de_maquina.sh"
PERGUNTOU = "PERGUNTOU-O-DESEMPENHO"


def _funcao_do_bash(texto: str, nome: str) -> str:
    inicio = texto.index(f"\n{nome}() {{") + 1
    return texto[inicio:texto.index("\n}\n", inicio) + 3]


def _sys_de_energia(raiz: Path, bateria: bool) -> Path:
    fonte = raiz / "class" / "power_supply" / ("BAT1" if bateria else "ACAD")
    fonte.mkdir(parents=True)
    (fonte / "type").write_text("Battery\n" if bateria else "Mains\n")
    (fonte / "scope").write_text("System\n")
    return raiz


def _decidir_o_desempenho(sys_de_mentira: Path, pedido: str, auto_yes: int = 1) -> str:
    roteiro = (f'ROOT_DIR="{RAIZ}"; DESEMPENHO_PEDIDO="{pedido}"; AUTO_YES={auto_yes}\n'
               f'ask_yn() {{ echo "{PERGUNTOU}"; REPLY=n; }}\n'
               f'source "{CAMADA_DE_MAQUINA}"\n'
               '_desempenho_decidir </dev/null\necho "QUER=${_DESEMPENHO_QUER}"\n')
    ambiente = {"PATH": os.environ["PATH"], "HEFESTO_DESEMPENHO_SYS": str(sys_de_mentira)}
    return subprocess.run(["bash", "-c", roteiro], env=ambiente, capture_output=True, text=True,
                          check=True, timeout=30).stdout


@pytest.mark.parametrize("bateria", [True, False], ids=["notebook", "desktop"])
@pytest.mark.parametrize("pedido", ["", "sim"])
@pytest.mark.parametrize("auto_yes", [0, 1])
def test_o_desempenho_vale_em_todo_pc_sem_pergunta(
        bateria: bool, pedido: str, auto_yes: int, tmp_path: Path) -> None:
    saida = _decidir_o_desempenho(_sys_de_energia(tmp_path, bateria), pedido, auto_yes)
    assert "QUER=sim" in saida, (O_DESEMPENHO_VALE_EM_TODO_PC, saida)
    assert PERGUNTOU not in saida, (f"{O_DESEMPENHO_VALE_EM_TODO_PC}: o install perguntou", saida)
    assert "--sem-desempenho" in saida, f"a linha não diz como recusar: {saida}"
    assert "Para desfazer: bash " in saida and "desempenho.sh remover" in saida, (
        f"{O_DESEMPENHO_VALE_EM_TODO_PC}: o --sem-desempenho não desfaz o que já se gravou", saida)


@pytest.mark.parametrize("bateria", [True, False], ids=["notebook", "desktop"])
def test_o_sem_desempenho_segue_sendo_a_saida(bateria: bool, tmp_path: Path) -> None:
    saida = _decidir_o_desempenho(_sys_de_energia(tmp_path, bateria), "sem")
    assert "QUER=sem" in saida and PERGUNTOU not in saida, saida


def test_o_ensaio_do_install_no_notebook_diz_que_aplicaria_o_desempenho(tmp_path: Path) -> None:
    fonte = (RAIZ / "install.sh").read_text(encoding="utf-8")
    funcoes = "".join(_funcao_do_bash(fonte, nome) for nome in (
        "_faria", "_faria_root", "_ensaio_camada"))
    roteiro = (f'ROOT_DIR="{RAIZ}"; SKIP_UDEV=0; DESEMPENHO_PEDIDO=""; AUTO_YES=1\n'
               f'ask_yn() {{ echo "{PERGUNTOU}"; REPLY=n; }}\n'
               f'source "{CAMADA_DE_MAQUINA}"\n'
               "_distro_so_leitura() { return 1; }\n"
               "_nao_faria() { printf '      não faria:   %s\\n' \"$*\"; }\n"
               f"{funcoes}_ensaio_camada desempenho </dev/null\n")
    ambiente = {"PATH": os.environ["PATH"],
                "HEFESTO_DESEMPENHO_SYS": str(_sys_de_energia(tmp_path, True))}
    saida = subprocess.run(["bash", "-c", roteiro], env=ambiente, capture_output=True, text=True,
                           check=True, timeout=30).stdout
    assert "FARIA (root) gravar /etc/systemd/system/hefesto-desempenho.service" in saida, (
        O_DESEMPENHO_VALE_EM_TODO_PC, saida)
    assert PERGUNTOU not in saida, saida


OS_FILHOS_PEDEM_PELO_ASKPASS = "D-2112-OS-FILHOS-DO-UNINSTALL-PEDEM-PELO-MESMO-ASKPASS"
SUDO_SEM_TERMINAL = r"""#!/bin/bash
raiz="${RAIZ_DE_MENTIRA:?}" a=0 n=0
while [[ "${1:-}" == -* ]]; do
    case "$1" in -A) a=1 ;; -n) n=1 ;; -v) ;; *) echo "sudo de mentira: $1" >&2; exit 64 ;; esac
    shift
done
if { : </dev/tty; } 2>/dev/null; then chave=tty; else chave="pai-${PPID}"; fi
printf '%s a=%s n=%s %s\n' "${chave}" "${a}" "${n}" "$*" >> "${raiz}/chamadas"
if [[ ! -e "${raiz}/selos/${chave}" ]]; then
    [[ "${n}" -eq 0 ]] || { echo "sudo: uma senha é necessária" >&2; exit 1; }
    if [[ "${a}" -eq 0 ]]; then
        echo "sudo: a terminal is required to read the password; either use the -S option to read from standard input or configure an askpass helper" >&2
        exit 1
    fi
    [[ "$("${SUDO_ASKPASS:?}")" == senha-certa ]] || exit 1
    mkdir -p "${raiz}/selos" && : > "${raiz}/selos/${chave}"
fi
[[ $# -gt 0 ]] || exit 0
for arg in "$@"; do
    case "${arg}" in /etc/*|/usr/*|/var/*|/run/*|/boot/*|/sys/*)
        echo "FORA DA RAIZ: ${arg}" >> "${raiz}/chamadas"; exit 99 ;;
    esac
done
exec "$@"
"""
_DO_SISTEMA = re.compile(
    r"(?<![\w.}/-])/(etc|run|var/lib|usr/local/lib|usr/share/polkit-1|usr/share/alsa)/")
_GANCHO_DA_UCM = "Sony Interactive Entertainment DualSense Wireless Controller at usb-0000:00:14.0-.conf"


def _trecho_do_desinstalar(texto: str, comeco: str, fim: str = r"^fi\n") -> str:
    achado = re.search(f"^{comeco}.*?{fim}", texto, re.S | re.M)
    assert achado is not None, f"o uninstall.sh não tem mais o trecho {comeco!r}"
    return achado.group(0)


def _maquina_instalada(raiz: Path) -> dict[str, Path]:
    unidades = raiz / "etc/systemd/system"
    lib = raiz / "usr/local/lib/hefesto-dualsense4unix"
    for pasta in (unidades, lib, raiz / "etc/modules-load.d", raiz / "etc/bluetooth", raiz / "bin"):
        pasta.mkdir(parents=True, exist_ok=True)
    pecas = {
        "desempenho": unidades / "hefesto-desempenho.service",
        "servico": unidades / "hefesto-hidraw-broker.service",
        "socket": unidades / "hefesto-hidraw-broker.socket",
        "binario": lib / "hefesto-hidraw-broker",
        "velho": raiz / "etc/modules-load.d/hefesto.conf",
        "bluez": raiz / "etc/bluetooth/main.conf",
        "ucm_verbo": raiz / "usr/share/alsa/ucm2/USB-Audio/Hefesto/DualSense-HiFi.conf",
        "ucm_gancho": raiz / "usr/share/alsa/ucm2/conf.d/USB-Audio" / _GANCHO_DA_UCM,
    }
    for nome, molde in (("ucm_verbo", "DualSense-HiFi.conf"), ("ucm_gancho", "DualSense-gancho.conf")):
        pecas[nome].parent.mkdir(parents=True, exist_ok=True)
        pecas[nome].write_bytes((RAIZ / "assets/ucm" / molde).read_bytes())
    pecas["desempenho"].write_text("[Service]\nExecStart=/bin/true\n", encoding="utf-8")
    for nome in ("servico", "socket"):
        pecas[nome].write_text(
            (RAIZ / f"assets/systemd/{pecas[nome].name}").read_text(encoding="utf-8"),
            encoding="utf-8")
    pecas["binario"].write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    pecas["binario"].chmod(0o755)
    pecas["velho"].write_text("uinput\n", encoding="utf-8")
    pecas["bluez"].write_text(
        "[General]\nName=casa\n\n" + (RAIZ / "assets/bluetooth/hefesto-bt.block").read_text(
            encoding="utf-8"), encoding="utf-8")
    registro = raiz / ".local/state/hefesto-dualsense4unix/broker-owner.conf"
    registro.parent.mkdir(parents=True)
    registro.write_text("".join(
        f"{pecas[n]}={hashlib.sha256(pecas[n].read_bytes()).hexdigest()}\n"
        for n in ("binario", "servico", "socket")), encoding="utf-8")
    sudo = raiz / "bin/sudo"
    sudo.write_text(SUDO_SEM_TERMINAL, encoding="utf-8")
    pedir = raiz / "bin/pedir-a-senha"
    pedir.write_text("#!/bin/sh\necho senha-certa\n", encoding="utf-8")
    for falso in ("systemctl", "udevadm", "gpasswd", "groupdel"):
        (raiz / "bin" / falso).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    (raiz / "bin/disparo-do-udev").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    for exe in (raiz / "bin").iterdir():
        exe.chmod(0o755)
    return pecas


def _o_sudo_do_roteiro(texto: str) -> list[str]:
    fonte = re.findall(r'^source "\$\{ROOT_DIR\}/scripts/lib/o_sudo_dos_filhos\.sh"\n', texto, re.M)
    return [*fonte, _trecho_do_desinstalar(
        texto, r'SUDO_KEEPALIVE_PID=""', r"^trap _cleanup_sudo_keepalive EXIT\n"),
        "_start_sudo_keepalive() { :; }\nacquire_sudo\n"]


def _rodar_na_raiz_de_mentira(raiz: Path, trechos: list[str], terminal: bool
                              ) -> subprocess.CompletedProcess[str]:
    roteiro = ("set -euo pipefail\nlog() { printf '[uninstall] %s\\n' \"$*\"; }\nwarn() { log \"$*\"; }\n"
               f"DRY_RUN=0 _NEEDS_SUDO=1 REMOVE_UDEV=1 KEEP_CONFIG=0 ROOT_DIR='{RAIZ}'\n"
               + _DO_SISTEMA.sub(lambda m: f"{raiz}/{m.group(1)}/", "".join(trechos)))
    tmp = raiz / "tmp"
    tmp.mkdir(exist_ok=True)
    ambiente = {
        "PATH": f"{raiz / 'bin'}:/usr/bin:/bin", "HOME": str(raiz), "TMPDIR": str(tmp),
        "RAIZ_DE_MENTIRA": str(raiz), "SUDO_ASKPASS": str(raiz / "bin/pedir-a-senha"),
        "HEFESTO_DESEMPENHO_RAIZ": str(raiz), "HEFESTO_DESEMPENHO_SUDO": "sudo",
        "HEFESTO_BT_ETC": str(raiz / "etc/bluetooth"), "LC_ALL": "C.UTF-8",
        "HEFESTO_UCM_RAIZ": str(raiz / "usr/share/alsa/ucm2"),
    }
    ucm = raiz / "usr/share/alsa/ucm2"
    if ucm.is_dir():
        ucm.chmod(0o555)
    mestre, escravo = os.openpty()

    def _com_terminal() -> None:
        os.setsid()
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)

    try:
        if terminal:
            return subprocess.run(["bash", "-c", roteiro], env=ambiente, capture_output=True,
                                  text=True, timeout=60, stdin=escravo, preexec_fn=_com_terminal)
        return subprocess.run(["bash", "-c", roteiro], env=ambiente, capture_output=True,
                              text=True, timeout=60, start_new_session=True,
                              stdin=subprocess.DEVNULL)
    finally:
        os.close(escravo)
        os.close(mestre)
        if ucm.is_dir():
            ucm.chmod(0o755)


def _desinstalar_na_raiz_de_mentira(raiz: Path, terminal: bool = False
                                    ) -> subprocess.CompletedProcess[str]:
    texto = (RAIZ / "uninstall.sh").read_text(encoding="utf-8")
    trechos = [
        *_o_sudo_do_roteiro(texto),
        f"DISPARO_DO_UDEV='{raiz}/bin/disparo-do-udev'\n",
        _trecho_do_desinstalar(texto, r"_pendencias_do_udev=\(\)"),
        _trecho_do_desinstalar(texto, r"UCM_VERBO="),
        _trecho_do_desinstalar(texto, r"if \[\[ -e /etc/systemd/system/hefesto-desempenho\.service"),
        _trecho_do_desinstalar(texto, r"if sudo -n true 2>/dev/null; then\n    log \"removendo config do BlueZ"),
        _trecho_do_desinstalar(texto, r"BROKER_BIN="),
        'command -v sudo > "${RAIZ_DE_MENTIRA}/o-sudo-do-filho"\n',
    ]
    return _rodar_na_raiz_de_mentira(raiz, trechos, terminal)


def test_o_uninstall_sem_terminal_tira_o_broker_o_desempenho_o_bluez_e_o_nome_velho(
        tmp_path: Path) -> None:
    pecas = _maquina_instalada(tmp_path)
    feito = _desinstalar_na_raiz_de_mentira(tmp_path)
    dito = feito.stdout + feito.stderr
    assert feito.returncode == 0, dito
    ficaram = sorted(n for n, p in pecas.items() if n != "bluez" and p.exists())
    assert not ficaram, (OS_FILHOS_PEDEM_PELO_ASKPASS, ficaram, dito)
    assert "# >>> hefesto" not in pecas["bluez"].read_text(encoding="utf-8"), dito
    chamadas = (tmp_path / "chamadas").read_text(encoding="utf-8")
    for recado in ("ERRO", "NÃO removido", "a terminal is required", "FORA DA RAIZ"):
        assert recado not in dito + chamadas, (OS_FILHOS_PEDEM_PELO_ASKPASS, recado, dito)
    assert f"a=1 n=0 rm -f {pecas['desempenho']}" in chamadas, (
        "o filho não passou pelo sudo", chamadas)
    assert not (tmp_path / "tmp").exists() or not any((tmp_path / "tmp").iterdir()), (
        "o caminho do askpass dos filhos ficou no TMPDIR depois do uninstall")


def test_o_uninstall_preserva_a_unidade_editada_e_o_nome_velho_alheio(tmp_path: Path) -> None:
    pecas = _maquina_instalada(tmp_path)
    with pecas["servico"].open("a", encoding="utf-8") as unidade:
        unidade.write("# mexido à mão\n")
    pecas["velho"].write_text("uinput\nvhci-hcd\n", encoding="utf-8")
    feito = _desinstalar_na_raiz_de_mentira(tmp_path)
    dito = feito.stdout + feito.stderr
    assert pecas["servico"].exists() and pecas["velho"].exists(), dito
    assert not pecas["socket"].exists() and not pecas["binario"].exists(), dito
    assert f"{pecas['servico'].as_posix()} mudou desde o install" in dito, dito


def test_com_terminal_o_sudo_dos_filhos_segue_o_de_sempre(tmp_path: Path) -> None:
    pecas = _maquina_instalada(tmp_path)
    feito = _desinstalar_na_raiz_de_mentira(tmp_path, terminal=True)
    dito = feito.stdout + feito.stderr
    assert feito.returncode == 0, dito
    assert (tmp_path / "o-sudo-do-filho").read_text().strip() == str(tmp_path / "bin/sudo"), dito
    assert not pecas["desempenho"].exists() and not pecas["servico"].exists(), dito


def test_o_install_sem_terminal_da_aos_filhos_o_mesmo_askpass(tmp_path: Path) -> None:
    _maquina_instalada(tmp_path)
    texto = (RAIZ / "install.sh").read_text(encoding="utf-8")
    feito = _rodar_na_raiz_de_mentira(
        tmp_path, [*_o_sudo_do_roteiro(texto), "bash -c 'sudo true; :'\n"], terminal=False)
    dito = feito.stdout + feito.stderr
    assert feito.returncode == 0, (OS_FILHOS_PEDEM_PELO_ASKPASS, dito)
    assert "a terminal is required" not in dito, dito
    assert not any((tmp_path / "tmp").iterdir()), "o caminho do askpass dos filhos ficou no TMPDIR"
