from __future__ import annotations

from collections import Counter
import csv
import dataclasses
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
from hefesto_dualsense4unix.app.actions import (
    atualizador as at, daemon_actions, pecas_do_atualizador as pa, prova_da_versao as prova, recarga_do_install as recarga,
    troca_no_fim_do_jogo as troca, versao_ao_abrir as va,
)
from hefesto_dualsense4unix.interface import atualizacoes as tela, conexoes, pacotes
from hefesto_dualsense4unix.utils import (
    catalogo_do_tripode as catalogo, estimulos, maquina, maquina as modulo, memoria_dos_controles as memoria, o_que_se_baixa as tabela, repo_files,
    systemctl_do_usuario as porta, xdg_paths,
)
import structlog
from hefesto_dualsense4unix.profiles import loader, schema
from hefesto_dualsense4unix.profiles.schema import Profile
from datetime import datetime, timezone
from hefesto_dualsense4unix.integrations import (
    alto_falante_bt as afb, canal_do_microfone, casos_conhecidos as casos, contratos_de_fora as cf,
    dicas_da_conexao as dicas, dualsense_bt_audio as bt_audio, eleicao_de_microfone as ele,
    fora_do_servico as fora, hidraw_broker_client as hbc, kernel_cmdline as kc,
    o_cabo_em_espera as oce, pad_usb, proton_pin as pp, receitas_de_ambiente as receitas,
    reposicao_dos_lancadores as rl, uhid_gamepad,
)
from hefesto_dualsense4unix.interface.pacotes import (
    a08_conexoes as a08, a09_sistema, atualizacoes as gestos, em_fundo,
)
import fnmatch
import hashlib
import re
import subprocess
from packaging.requirements import Requirement
from packaging.version import Version
import importlib.util
import io
import lzma
import os
import pwd
import tarfile
import urllib.parse
from pydantic import ValidationError
from hefesto_dualsense4unix.utils.maquina import (
    MAQUINA_SCHEMA_VERSION, caminho_da_maquina, carregar_maquina, gravar_maquina, MaquinaConfig,
)
import fcntl
import termios
import stat
from types import SimpleNamespace
import evdev
from hefesto_dualsense4unix.broker import hidraw_broker, hidraw_broker as hb
from hefesto_dualsense4unix.cli import cmd_doctor, ipc_client
from hefesto_dualsense4unix.core import (
    backend_pydualsense as backend_mod, evdev_reader, o_dono_do_evento as ode,
    physical_report_reader as prr, relogio_da_conexao as rel, system_check,
)
from hefesto_dualsense4unix.daemon.subsystems import (
    alto_falante as af, bt_mic as mic, gamepad as gp, ouvido_do_usb as ouvido,
)
from hefesto_dualsense4unix.integrations.hidraw_broker_client import HidrawBrokerClient
import signal
import typer
from hefesto_dualsense4unix.utils.leitura_do_diario import ler_o_diario
from hefesto_dualsense4unix.utils.logging_config import (
    EVENTOS_DE_ESTADO_NORMAL, caminho_do_registro,
)
from hefesto_dualsense4unix.utils.marca_do_parar import lembrar_o_parar
from hefesto_dualsense4unix.utils.xdg_paths import state_dir
from tests.unit.apoio_o_avanco_do_dev_so_com_commit_assinado import (
    assinar_todo_commit, gravar_a_lista,
)
import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock
from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
from hefesto_dualsense4unix.core.evdev_reader import InputDirWatch
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon import (
    connection as conn, service_install as si, service_install as si_mod,
)
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems.chegada import Chegada, PontasDaChegada
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from tests.unit import apoio_o_avanco_do_dev_so_com_commit_assinado as assinado
from tests.unit.apoio_o_ensaio_do_gadget import vudc_que_responde
from typer.testing import CliRunner
from hefesto_dualsense4unix.cli.app import app
import types
import hefesto_dualsense4unix.utils.migrate_legacy_paths as mlp
from hefesto_dualsense4unix.daemon.service_install import (
    SERVICE_NORMAL, find_assets_dir, ServiceInstaller,
)
from hefesto_dualsense4unix.integrations.mesa_de_radio import Mesa
from hefesto_dualsense4unix.mods.instalador import Entrada
from hefesto_dualsense4unix.mods.vitrine import PASTA_DA_VITRINE
import ast
from tests.conftest import exigir_caixa_do_bwrap
import errno


def _texto(caminho):
    return caminho.read_text(encoding="utf-8")


def _gravar(caminho, texto):
    return caminho.write_text(texto, encoding="utf-8")


def _xdg(casa, monkeypatch):
    for var, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_STATE_HOME", ".local/state"),
                     ("XDG_CACHE_HOME", ".cache"), ("XDG_DATA_HOME", ".local/share"),
                     ("XDG_RUNTIME_DIR", "run")):
        (casa / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(var, str(casa / sub))
    monkeypatch.setenv("HOME", str(casa))
    return casa


@pytest.fixture
def lar(tmp_path, monkeypatch):
    casa = _xdg(tmp_path / "casa", monkeypatch)
    for var in ("FLATPAK_ID", "APPIMAGE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setattr(repo_files, "MARCA_DO_FLATPAK", tmp_path / "sem-flatpak-info")
    monkeypatch.setattr(repo_files, "PREFIXO_DO_DEB", tmp_path / "sem-opt")
    monkeypatch.setattr(pa, "MARCA_DO_OSTREE", tmp_path / "sem-ostree")
    return casa


@pytest.fixture
def trava_da_rede(monkeypatch):
    def _recusar(*_a: object, **_k: object):
        raise OSError("o teste da instalação por pacote foi à rede")

    monkeypatch.setattr(socket.socket, "connect", _recusar)
    monkeypatch.setattr(socket, "getaddrinfo", _recusar)


@pytest.fixture
def raiz_sem_clone(tmp_path, monkeypatch):
    raiz = tmp_path / "pacote"
    raiz.mkdir()
    _gravar(raiz / "pyproject.toml", 'version = "0.9.5.4"\n')
    monkeypatch.setattr(pa, "RAIZ_DO_REPOSITORIO", raiz)
    monkeypatch.setattr(metadata, "version", lambda _n: "0.9.5.4")
    return raiz


def _rede_com_release(monkeypatch, tag):
    pedidos = []

    def ler(url):
        pedidos.append(url)
        return json.dumps({"tag_name": tag, "published_at": "2026-11-18T09:00:00Z"}).encode()

    monkeypatch.setattr(pa, "_ler", ler)
    return pedidos


def _peca(ident):
    return next(p for p in pa.registro() if p.id == ident)


def _item(conferencia, ident):
    return next(i for i in conferencia["pecas"] if i["id"] == ident)


_com_memoria_limpa = pytest.mark.usefixtures("_memoria_limpa")
_i12 = pytest.mark.usefixtures("lar", "trava_da_rede_i12")
_i14 = pytest.mark.usefixtures("lar", "sem_rede")
_com_lar_e_trava = pytest.mark.usefixtures("lar", "trava_da_rede")
_com_lar_i3 = pytest.mark.usefixtures("lar_i3")
_na_casa = pytest.mark.usefixtures("casa_de_mentira")
_sem_inventario = pytest.mark.usefixtures("_sem_o_inventario_do_input_de_verdade")


@_com_lar_e_trava
@pytest.mark.parametrize("marca, esperado", [
    ("appimage", "Baixe o AppImage novo na página da versão"),
    ("flatpak", "Baixe o .flatpak novo na página da versão"),
    ("deb", "Abra o .deb novo no instalador do sistema"),
    ("outra", repo_files.GESTO_DE_SUBIR["outra"]),
])
def test_sem_clone_a_release_maior_vira_nova_versao_com_o_gesto_da_forma(
        monkeypatch, tmp_path, raiz_sem_clone, marca,
        esperado):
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


@_com_lar_e_trava
def test_sem_clone_a_release_igual_diz_atualizado_e_sem_rede_so_quando_a_consulta_falha(
        monkeypatch, raiz_sem_clone):
    _rede_com_release(monkeypatch, "v0.9.5.4")
    em_dia = _item(at.conferir(rede=True, lista=[_peca("hefesto")]), "hefesto")
    assert (em_dia["estado"], em_dia["gesto"]) == (at.EM_DIA, "")

    def sem_rede(_url):
        raise urllib.error.URLError("sem rota")

    monkeypatch.setattr(pa, "_ler", sem_rede)
    caiu = at.conferir(rede=True, lista=[_peca("hefesto")])
    assert _item(caiu, "hefesto")["estado"] == at.NAO_CONSULTADO
    assert tela.SEM_REDE in tela.html_do_mapa(caiu)


@_com_lar_e_trava
def test_o_clone_segue_pelo_git_e_nao_pergunta_a_release(monkeypatch, raiz_sem_clone):
    (raiz_sem_clone / ".git").mkdir()
    monkeypatch.setattr(pa, "_ler", lambda _u: pytest.fail("o clone consultou a release"))
    vao = pa._vao()
    monkeypatch.setattr(vao, "_git", lambda _r, *_a, **_k: None)
    versoes = pa.versoes_do_hefesto(True)
    assert (versoes.publicada, versoes.gesto) == (None, "")
    assert repo_files.forma_da_instalacao(raiz_sem_clone) == repo_files.FORMA_CLONE
    assert repo_files.gesto_de_subir_a_versao_nova(repo_files.FORMA_CLONE) == ""


@_com_lar_e_trava
def test_sem_apt_o_sistema_vira_a_linha_da_distribuicao_e_kernel_e_nvidia_somem(monkeypatch):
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
    assert (item["estado"], item["rotulo"]) == (at.EM_DIA, "Pela distribuição")
    assert at._o_que_fazer(_peca("sistema"), item, True) == ""
    mapa = tela.html_do_mapa({"pecas": [{**item, "marcada": True}]})
    gesto = "Atualize pelo gerenciador da distribuição: sudo dnf upgrade"
    assert "Pela distribuição" in mapa and gesto in mapa and "Fedora Linux 43" in mapa
    assert 'type="checkbox"' not in mapa and 'class="mp-l"' in mapa
    assert 'class="mp-s"></span>' in mapa
    assert tela.ids_para_atualizar({"pecas": [{**item, "marcada": True}]}) == []


@_com_lar_e_trava
def test_com_apt_mas_sem_o_ajudante_o_sistema_diz_apt_upgrade_e_o_kernel_some(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda nome: nome)
    monkeypatch.setattr(pa, "_saida", lambda _argv: None)
    monkeypatch.setattr(pa, "_ids_da_distro", lambda: ["ubuntu", "debian"])
    monkeypatch.setattr(pa, "AJUDANTE", Path("/nao/existe"))
    assert pa.versoes_do_kernel(True).existe is False
    assert pa.versoes_da_nvidia(True).existe is False
    assert pa.versoes_do_sistema(True).gesto.endswith("sudo apt upgrade")


@_com_lar_e_trava
def test_distribuicao_sem_comando_conhecido_diz_so_o_gerenciador(monkeypatch):
    monkeypatch.setattr(pa, "_ids_da_distro", lambda: ["voidlinux"])
    assert pa._gesto_do_sistema() == "Atualize pelo gerenciador da distribuição"


@_com_lar_e_trava
def test_o_sistema_le_o_os_release_do_host_e_nao_manda_comando_ao_sistema_de_imagem(
        monkeypatch, tmp_path):
    host, runtime = tmp_path / "host-os-release", tmp_path / "etc-os-release"
    _gravar(host, 'ID=fedora\nPRETTY_NAME="Fedora Linux 43"\nVERSION_ID=43\n')
    _gravar(runtime, 'ID=org.freedesktop.platform\nPRETTY_NAME="Freedesktop SDK 24.08"\n'
                       "VERSION_ID=24.08\n")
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
    _gravar(host, "ID=steamos\nID_LIKE=arch\n")
    assert pa._gesto_do_sistema() == "Atualize pelo gerenciador da distribuição"


P1 = "aabbcc000001"


P2 = "aabbcc000002"


@pytest.fixture
def _memoria_limpa():
    guardada = dict(schema._MIGRACOES_JA_CONTADAS)
    sons = set(schema._SONS_JA_DESCARTADOS)
    schema._MIGRACOES_JA_CONTADAS.clear()
    schema._SONS_JA_DESCARTADOS.clear()
    yield
    schema._MIGRACOES_JA_CONTADAS.clear()
    schema._MIGRACOES_JA_CONTADAS.update(guardada)
    schema._SONS_JA_DESCARTADOS.clear()
    schema._SONS_JA_DESCARTADOS.update(sons)


def _carregar(nome, controles):
    return Profile.model_validate(
        {"name": nome, "match": {"type": "any"}, "controllers": controles}
    )


def _linhas(captured):
    return [e for e in captured if e.get("event") == "mascara_por_controle_virou_o_modo"]


@_com_memoria_limpa
def test_cem_cargas_do_mesmo_perfil_contam_uma_vez():
    controles = {P1: {"mascara": "xbox"}, P2: {"mascara": "xbox"}}
    with structlog.testing.capture_logs() as captured:
        for _ in range(100):
            perfil = _carregar("Jogo Fictício A", controles)
    assert len(_linhas(captured)) == 1
    assert perfil.mode.gamepad_flavor == "xbox"


@_com_memoria_limpa
def test_o_resultado_que_muda_conta_de_novo():
    with structlog.testing.capture_logs() as captured:
        _carregar("Jogo Fictício A", {P1: {"mascara": "xbox"}})
        _carregar("Jogo Fictício A", {P1: {"mascara": "xbox"}})
        _carregar("Jogo Fictício A", {P1: {"mascara": "nintendo"}})
    assert [e["modo"] for e in _linhas(captured)] == ["xbox", "nintendo"]


@_com_memoria_limpa
def test_cada_perfil_conta_a_sua():
    with structlog.testing.capture_logs() as captured:
        for nome in ("Um", "Dois", "Um", "Dois"):
            _carregar(nome, {P1: {"mascara": "dualsense"}})
    assert sorted(e["perfil"] for e in _linhas(captured)) == ["Dois", "Um"]


@_com_memoria_limpa
def test_o_som_sem_volume_descartado_conta_uma_vez_por_alvo():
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
def lar_i3(tmp_path, monkeypatch):
    casa = _xdg(tmp_path / "casa", monkeypatch)

    def _sem_rede(host, *_a: object, **_k: object):
        raise OSError(f"o teste foi à rede: {host}")

    monkeypatch.setattr(socket, "getaddrinfo", _sem_rede)
    return casa


def _iso(segundos):
    return datetime.fromtimestamp(segundos, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _conferir_o_mangohud(monkeypatch, dias):
    release = {"tag_name": "v0.8.5", "published_at": _iso(AGORA - dias * at.DIA_S)}
    monkeypatch.setattr(pa, "_release", lambda _repo: release)
    monkeypatch.setattr(pa.shutil, "which", lambda _nome: None)
    peca = at.Peca("mangohud", "MangoHud", "dica", "todos", pa.versoes_do_mangohud)
    return at.conferir(rede=True, lista=[peca], agora=lambda: AGORA)


@_com_lar_i3
@pytest.mark.parametrize(("dias", "quarentena", "sozinha"), [
    (13, 3, False), (13, 0, False), (15, 3, True), (15, 20, False)])
def test_a_subida_automatica_espera_a_quarentena_e_a_janela_nao(
        monkeypatch, dias, quarentena, sozinha):
    at.gravar_a_escolha(at.Escolha(sozinho=True, quarentena=quarentena))
    conferencia = _conferir_o_mangohud(monkeypatch, dias)
    item = conferencia["pecas"][0]
    assert item["estado"] == at.NOVA
    assert item["publicada_em"] == pytest.approx(AGORA - dias * at.DIA_S, abs=1)
    escolha = at.ler_a_escolha()
    assert at.novas(conferencia, escolha, sozinha_em=AGORA) == (["mangohud"] if sozinha else [])
    assert at.novas(conferencia, escolha) == ["mangohud"]
    assert at.novas(conferencia, escolha, so_marcadas=False) == ["mangohud"]


@_com_lar_i3
def test_a_quarentena_e_de_14_dias_e_a_guardada_menor_se_le_como_14():
    assert at.ler_a_escolha().quarentena == 14
    for guardada, lida in ((3, 14), (0, 14), (None, 14), ("x", 14), (20, 20)):
        at._gravar_json(at._config() / at.ARQUIVO_DA_ESCOLHA, {"quarentena": guardada})
        assert at.ler_a_escolha().quarentena == lida


A_REGRA_E_UMA = "D-3012-TODA-PECA-ESPERA-OS-MESMOS-14-DIAS-E-A-SEM-DATA-NAO-SOBE-SOZINHA"


@_com_lar_i3
@pytest.mark.parametrize(("dias", "sobe"), [(None, False), (13.99, False), (14.01, True)])
def test_toda_peca_espera_os_mesmos_14_dias_e_a_sem_data_so_sobe_no_clique(
        monkeypatch, dias, sobe):
    at._gravar_json(at._config() / at.ARQUIVO_DA_ESCOLHA,
                    {"sozinho": True, "dias": 7, "quarentena": 3})
    nova = at.Versoes("1", "2", publicada_em=0.0 if dias is None else AGORA - dias * at.DIA_S)
    lista = [dataclasses.replace(p, versoes=lambda _rede: nova) for p in pa.registro()]
    todas = [p.id for p in lista]
    assert {"nvidia", "kernel", "sistema", "python", "hefesto", "proton"} <= set(todas)
    monkeypatch.setattr(at, "pecas", lambda: lista)
    soltas = []
    for vigia in (at._conferir_e_soltar, lambda soltar_, agora: at.conferir_sem_a_janela(
            soltar_=soltar_, agora=agora, jogo_aberto=lambda: False)):
        soltas.clear()
        (at._estado() / at.ARQUIVO_DA_CONFERENCIA).unlink(missing_ok=True)
        assert vigia(lambda ids: bool(soltas.extend(ids)), lambda: AGORA)
        assert soltas == (todas if sobe else []), A_REGRA_E_UMA
        assert at.novas(at.ler_a_conferencia()) == todas
    vista = gestos._com_a_escolha(at.ler_a_conferencia(), at.ler_a_escolha(), agora=AGORA)
    assert ("Sobe sozinha em" in tela.html_do_mapa(vista)) is (dias == 13.99)


@_com_lar_i3
def test_o_vigia_solta_a_fila_sozinha_e_o_rodar_leva_o_corte(monkeypatch):
    abertos = []
    assert at.soltar(["proton"], abrir=lambda argv, **_k: abertos.append(list(argv)), sozinha=True)
    assert abertos[-1][-2:] == ["--sozinha", "proton"]
    assert at.soltar(["proton"], abrir=lambda argv, **_k: abertos.append(list(argv)))
    assert "--sozinha" not in abertos[-1]
    assert at.conferir_ao_abrir.__kwdefaults__["soltar_"] is at.soltar_sozinha
    recebido = {}
    monkeypatch.setattr(at, "rodar", lambda ids, **kw: recebido.update(kw, ids=ids) or 0)
    at.main(["--rodar", "--sozinha", "python"])
    assert recebido["ids"] == ["python"]
    assert recebido["corte"] == pytest.approx(time.time() - 14 * at.DIA_S, abs=60)
    at.main(["--rodar", "python"])
    assert recebido["corte"] is None


@_com_lar_i3
def test_o_pip_da_subida_automatica_recebe_o_corte(monkeypatch):
    chamados = []

    def saida(argv):
        chamados.append(list(argv))
        return json.dumps([{"name": "evdev", "version": "1.9.3", "latest_version": "2.0.0"}])

    def pip(*args: str, **_k: Any):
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


@_com_lar_i3
def test_a_linha_mostra_a_idade_e_a_dica_a_data_de_subir_sozinha():
    agora = time.mktime((2026, 11, 19, 12, 0, 0, 0, 0, -1))
    publicada = time.mktime((2026, 11, 18, 9, 0, 0, 0, 0, -1))
    conferencia = {"pecas": [{"id": "proton", "nome": "GE-Proton", "estado": at.NOVA,
                              "dica": "Os jogos da Steam e do Heroic", "de": "11-7",
                              "para": "11-12", "publicada_em": publicada}]}
    vista = gestos._com_a_escolha(conferencia, at.Escolha(sozinho=True, quarentena=3), agora=agora)
    html = tela.html_do_mapa(vista)
    dica = "Publicada em 18/11 · Sobe sozinha em 02/12"
    assert (f'<span style="color:var(--texto-mudo);margin-right:12px" data-dica="{dica}">'
            f'1 dia</span>11-7') in html
    assert f'data-dica="Os jogos da Steam e do Heroic · 11-7 → 11-12 · {dica}"' in html
    desligada = tela.html_do_mapa(gestos._com_a_escolha(conferencia, at.Escolha(), agora=agora))
    assert 'data-dica="Publicada em 18/11">1 dia</span>' in desligada
    assert "Sobe sozinha" not in desligada
    em_dia = {"pecas": [{**vista["pecas"][0], "estado": at.EM_DIA}]}
    assert "1 dia" not in tela.html_do_mapa(em_dia)
    passou = gestos._com_a_escolha(conferencia, at.Escolha(sozinho=True, quarentena=3),
                                   agora=agora + 14 * at.DIA_S)
    assert "Sobe sozinha" not in tela.html_do_mapa(passou)
    assert ">15 dias<" in tela.html_do_mapa(passou)


def _release_de_fora(dias, tag):
    publicada = {} if dias is None else {"published_at": _iso(time.time() - dias * at.DIA_S)}
    return {"tag_name": tag, **publicada, "assets": [
        {"name": f"MangoHud-{tag}.tar.gz", "browser_download_url": "https://x/m",
         "digest": "sha256:" + "0" * 64},
        {"name": f"umu-launcher-{tag}-zipapp.tar", "browser_download_url": "https://x/u",
         "digest": "sha256:" + "0" * 64},
        {"name": f"GE-Proton{tag}-x86_64.tar.gz", "browser_download_url": "https://x/t.tar.gz"},
        {"name": f"GE-Proton{tag}-x86_64.sha512sum", "browser_download_url": "https://x/s"}]}


@_com_lar_i3
@pytest.mark.parametrize("dias", [1, None])
def test_o_download_da_subida_automatica_so_leva_o_que_passou_a_quarentena(
        monkeypatch, tmp_path, dias):
    corte = time.time() - 3 * at.DIA_S
    baixados = []
    monkeypatch.setattr(pa, "_baixar", lambda url, *_a, **_k: baixados.append(url))
    release = _release_de_fora(dias, "11-13")
    monkeypatch.setattr(pa, "_release", lambda _repo: release)

    def ler(url):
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


@_com_lar_i3
def test_o_recuo_do_pip_leva_o_corte_da_quarentena(monkeypatch):
    chamados = []
    monkeypatch.setattr(pa, "_saida", lambda _argv: json.dumps(
        [{"name": "evdev", "version": "1.9.3", "latest_version": "2.0.0"},
         {"name": "pydantic", "version": "2.13.5", "latest_version": "2.14.3"}]))
    monkeypatch.setattr(pa, "_dependencias_do_produto", lambda: ["evdev", "pydantic"])

    def pip(*args: str, **_k: Any):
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


def _somas():
    return {copia.parent.name: hashlib.sha256(copia.read_bytes()).hexdigest()
            for copia in sorted(MODULOS.glob(f"*/{NOME}"))}


def test_as_copias_sao_identicas():
    somas = _somas()
    assert len(somas) >= 2
    diferentes = {modulo: soma for modulo, soma in somas.items()
                  if soma != next(iter(somas.values()))}
    assert diferentes == {}


def test_todo_modulo_que_chama_tem_a_copia():
    chamam = sorted(conf.parent.name for conf in MODULOS.glob("*/dkms.conf")
                    if NOME in conf.read_text(encoding="utf-8", errors="replace"))
    assert chamam and chamam == sorted(set(chamam) & set(_somas()))


KERNEL_NOVO = "9.9.9-1-generic"


def _num_kernel_que_a_casa_nao_conhece(tmp_path, modulo: str, make: str):
    pasta = tmp_path / "fonte"
    shutil.copytree(MODULOS / modulo, pasta)
    conf = (pasta / "dkms.conf").read_text(encoding="utf-8")
    nome = re.search(r'BUILT_MODULE_NAME\[0\]="([^"]+)"', conf)[1]
    alvo = next(linha[6:] for linha in sorted((pasta / "patch").glob("*.patch"))[0].read_text().splitlines()
                if linha.startswith("+++ b/")).split("\t")[0]
    raiz = tmp_path / "modules" / KERNEL_NOVO
    fabrica = raiz / "kernel" / alvo.rsplit("/", 1)[0] / f"{nome}.ko"
    fabrica.parent.mkdir(parents=True)
    fabrica.write_bytes(b"de fabrica")
    (raiz / "build").mkdir()
    (raiz / "build" / "Makefile").write_text("", encoding="utf-8")
    binarios = tmp_path / "bin"
    _binario(binarios, "modinfo", "exit 1")
    _binario(binarios, "make", f"""case "$*" in *kernelversion*) echo 9.9.9; exit 0;; esac
for a in "$@"; do case "$a" in M=*) pasta="${{a#M=}}";; esac; done
{make}
: > "$pasta/{nome}.ko\"""")
    veredito = tmp_path / "veredito"
    veredito.mkdir()
    feito = subprocess.run(
        [sys.executable, str(pasta / NOME), KERNEL_NOVO, str(raiz / "build"), str(veredito)],
        capture_output=True, text=True, timeout=60, check=False,
        env={"PATH": f"{binarios}:/usr/bin:/bin", "HOME": str(tmp_path),
             "HEFESTO_DKMS_MODULES_ROOT": str(tmp_path / "modules"),
             "HEFESTO_DKMS_FONTE_DA_DISTRO": str(tmp_path / "nada*"),
             "HEFESTO_DKMS_STABLE_URL": f"file://{tmp_path}/sem-rede/{{tag}}/{{caminho}}"})
    estado = (veredito / f"fonte-{KERNEL_NOVO}.txt").read_text(encoding="utf-8").split("\n")[0]
    return feito.returncode, estado, pasta


def test_no_kernel_novo_o_f_hid_do_vizinho_mais_perto_serve_se_compila_limpo(tmp_path):
    rc, estado, pasta = _num_kernel_que_a_casa_nao_conhece(tmp_path, "usb-f-hid", ":")
    por_kernel = MODULOS / "usb-f-hid" / "fonte-por-kernel"
    mais_novo = max((p for p in por_kernel.iterdir() if p.is_dir()),
                    key=lambda p: [int(n) for n in re.findall(r"\d+", p.name)])
    assert (rc, estado) == (0, "vizinho")
    assert (pasta / "f_hid.c").read_bytes() == (mais_novo / "f_hid.c").read_bytes()


@pytest.mark.parametrize("make", [
    'echo "f_hid.c:10:3: warning: incompatible pointer type"', "exit 2"])
def test_o_vizinho_que_nao_compila_limpo_deixa_o_de_fabrica(tmp_path, make):
    rc, estado, _ = _num_kernel_que_a_casa_nao_conhece(tmp_path, "usb-f-hid", make)
    assert rc == 77 and estado not in ("vizinho", "cache", "fabrica")


def test_o_driver_que_fala_com_aparelho_nao_usa_o_fonte_do_vizinho(tmp_path):
    rc, estado, _ = _num_kernel_que_a_casa_nao_conhece(tmp_path, "hid-nintendo", ":")
    assert rc == 77 and estado not in ("vizinho", "cache", "fabrica")


def _do_baseline(texto):
    return dict(par.split("=", 1) for par in texto.split())


@pytest.mark.parametrize("build", ["7.2.6-76070206", "7.2.15-76070215", "7.3.9-76070309"])
def test_o_driver_nintendo_do_kernel_sai_da_serie_e_do_fonte_de_fabrica_dele(tmp_path, build):
    pasta = tmp_path / "hid-nintendo"
    shutil.copytree(MODULOS / "hid-nintendo", pasta)
    linhas = _texto(pasta / "patch" / "BASELINE").splitlines()
    pino = next(_do_baseline(linha) for linha in linhas if linha.startswith(f"POR_KERNEL={build} "))
    validados = next(linha for linha in linhas if linha.startswith("KERNELS_VALIDADOS="))
    feito = subprocess.run(
        [sys.executable, str(pasta / NOME), f"{build}-generic", str(tmp_path / "sem-headers")],
        capture_output=True, text=True, timeout=60, check=False,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)})
    assert feito.returncode == 0 and f"o fonte conferido de {build}" in feito.stdout
    assert build in validados.partition("=")[2].split()
    fonte = pasta / "hid-nintendo.c"

    def soma(caminho):
        return hashlib.sha256(caminho.read_bytes()).hexdigest()

    assert (soma(fonte), soma(pasta / "hid-ids.h")) == (pino["SHA256_PATCHED_C"], pino["SHA256_HID_IDS_H"])
    por_kernel = pasta / "fonte-por-kernel"
    herda = por_kernel / build / "herda.txt"
    serie = por_kernel / (_texto(herda).strip() if herda.is_file() else build) / "patch"
    for patch in sorted(serie.glob("*.patch"), reverse=True):
        subprocess.run(["patch", "-R", "-F0", "--batch", str(fonte), str(patch)],
                       capture_output=True, text=True, timeout=60, check=True)
    assert soma(fonte) == pino["SHA256_VANILLA_C"]


def test_a_reinstalacao_repoe_o_modulo_nos_outros_kernels_que_o_tinham(tmp_path):
    livro = tmp_path / "livro"
    for kernel in ("7.2", "7.3"):
        (tmp_path / "modules" / kernel / "build").mkdir(parents=True)
    _binario(tmp_path / "bin", "sudo", f'printf "%s\\n" "$*" >> {livro}')
    subprocess.run(
        ["bash", "-c", f'source "{RAIZ}/scripts/dkms_lib.sh"; '
         '_dkms_repor_nos_outros_kernels hefesto-x 1.0.0 7.3 7.2 7.3 6.9'],
        capture_output=True, text=True, timeout=60, check=True,
        env={"PATH": f"{tmp_path / 'bin'}:/usr/bin:/bin", "HOME": str(tmp_path),
             "HEFESTO_DKMS_MODULES_ROOT": str(tmp_path / "modules")})
    assert _texto(livro).splitlines() == ["dkms install hefesto-x/1.0.0 -k 7.2 --force"]


def _install_de_modulo_que_falha(tmp_path, dkms, depmod, depois=""):
    livro, indice = tmp_path / "livro", tmp_path / "indice"
    da_casa, de_fabrica, fonte = tmp_path / "x-da-casa.ko", tmp_path / "x.ko", tmp_path / "fonte"
    for ko in (da_casa, de_fabrica, fonte / "dkms.conf"):
        ko.parent.mkdir(exist_ok=True)
        _gravar(ko, "")
    _gravar(indice, str(da_casa))
    for kernel in ("7.2", "7.3"):
        (tmp_path / "modules" / kernel / "build").mkdir(parents=True)
    binarios = tmp_path / "bin"
    _binario(binarios, "sudo", f'printf "%s\\n" "$*" >> {livro}\n[ "$1" = chown ] || exec "$@"')
    _binario(binarios, "dkms", f'tira() {{ rm -f {da_casa}; echo {da_casa} > {indice}; }}\n{dkms}')
    _binario(binarios, "depmod", depmod.format(indice=indice, de_fabrica=de_fabrica))
    _binario(binarios, "modinfo", f"cat {indice}")
    feito = subprocess.run(
        ["bash", "-c", f'source "{RAIZ}/scripts/dkms_lib.sh"; dkms_install_patched_module hefesto-x 1.0.0 {fonte} x; {depois}'],
        capture_output=True, text=True, timeout=60, check=True,
        env={"PATH": f"{binarios}:/usr/bin:/bin", "HOME": str(tmp_path), "HEFESTO_DKMS_KERNEL": "7.3",
             "HEFESTO_EFIVARS_ROOT": str(tmp_path / "efivars"),
             "HEFESTO_DKMS_SRC_ROOT": str(tmp_path / "src"), "HEFESTO_DKMS_TREE": str(tmp_path / "dkms"),
             "HEFESTO_DKMS_MODULES_ROOT": str(tmp_path / "modules")})
    chamadas = [linha for linha in _texto(livro).splitlines() if re.match(r"dkms (remove|build|install)|depmod", linha)]
    return chamadas, feito.stdout, _texto(indice).strip() == str(de_fabrica)


@pytest.mark.parametrize("depmod, avisa", [
    ("echo {de_fabrica} > {indice}", "in-tree continua"), ("echo '(builtin)' > {indice}", "in-tree continua"),
    ("exit 1", "ficou sem carregar no kernel 7.3")])
def test_o_install_do_modulo_que_falha_devolve_o_indice_ao_de_fabrica(tmp_path, depmod, avisa):
    chamadas, saida, _ = _install_de_modulo_que_falha(
        tmp_path, '[ "$1" = install ] || exit 0\ntira\nexit 6', depmod,
        "_dkms_repor_nos_outros_kernels hefesto-x 1.0.0 7.3 7.2")
    assert [linha for linha in chamadas if not linha.startswith(("dkms remove", "dkms build"))] == [
        "dkms install hefesto-x/1.0.0 -k 7.3 --force", "depmod -a 7.3",
        "dkms install hefesto-x/1.0.0 -k 7.2 --force", "depmod -a 7.2"]
    aviso = next(linha for linha in saida.splitlines() if "dkms install falhou" in linha)
    assert avisa in aviso and ("in-tree continua" in aviso) is (avisa == "in-tree continua")


def test_o_fonte_novo_que_nao_compila_deixa_o_de_fabrica_no_indice(tmp_path):
    chamadas, saida, no_indice = _install_de_modulo_que_falha(
        tmp_path,
        f'[ "$1" != status ] || [ -e {tmp_path}/tirado ] || printf "x, %s, x86_64: installed\\n" 7.2 7.3\n'
        f'[ "$1" != remove ] || {{ tira; : > {tmp_path}/tirado; }}\n[ "$1" != build ]',
        "echo {de_fabrica} > {indice}")
    assert chamadas == ["dkms remove hefesto-x/1.0.0 --all", "depmod -a 7.2", "depmod -a 7.3",
                        "dkms build hefesto-x/1.0.0 -k 7.3"]
    assert no_indice and "in-tree continua" in saida


BOOTSTRAP = RAIZ / "scripts" / "dev_bootstrap.sh"


TEXTO_ENTRE_ASPAS = re.compile(r"""'[^']*'|"(?:[^"\\]|\\.)*\"""")


def _codigo_sem_texto(caminho):
    return [(numero, re.sub(r"(^|\s)#.*", "", TEXTO_ENTRE_ASPAS.sub("", linha)))
            for numero, linha in enumerate(_texto(caminho).splitlines(), 1)]


def test_o_caminho_de_quem_chega_nao_chama_sudo():
    chamadas = [f"{caminho.name}:{numero}: {codigo.strip()}"
                for caminho in (BOOTSTRAP, RAIZ / "run.sh")
                for numero, codigo in _codigo_sem_texto(caminho) if re.search(r"\bsudo\b", codigo)]
    assert chamadas == []


def _binario(pasta, nome, corpo):
    pasta.mkdir(parents=True, exist_ok=True)
    _gravar(pasta / nome, f"#!/bin/sh\n{corpo}\n")
    (pasta / nome).chmod(0o755)


def _bootstrap(tmp_path, *argumentos: str):
    binarios = tmp_path / "bin"
    livro = tmp_path / "livro-do-sudo"
    _binario(binarios, "pkg-config", "exit 1")
    _binario(binarios, "python3", f'printf "%s\\n" "$*" >> {tmp_path / "livro-do-python"}; exit 7')
    _binario(binarios, "sudo", f'printf "%s\\n" "$*" >> {livro}; exit 1')
    release = tmp_path / "os-release"
    _gravar(release, "ID=ubuntu\nID_LIKE=debian\n")
    ambiente = {"PATH": f"{binarios}:/usr/bin:/bin", "HOME": str(tmp_path),
                "HEFESTO_DUALSENSE4UNIX_OS_RELEASE": str(release)}
    return subprocess.run(["bash", str(BOOTSTRAP), *argumentos], cwd=tmp_path, env=ambiente,
                          capture_output=True, text=True, timeout=60)


def test_sem_perguntar_o_que_falta_no_sistema_para_com_o_comando(tmp_path):
    parado = _bootstrap(tmp_path, "--sem-perguntar")
    assert parado.returncode == 1
    assert "sudo apt install libhidapi-dev libhidapi-hidraw0 libudev-dev libxi-dev" in parado.stderr
    assert "[2/4]" not in parado.stdout and not (tmp_path / "livro-do-sudo").exists()
    segue = _bootstrap(tmp_path)
    assert "[2/4]" in segue.stdout and segue.returncode == 1
    assert f"-m venv {RAIZ.resolve()}/.venv" in _texto(tmp_path / "livro-do-python")


def _o_passo_de_quem_chega():
    import yaml

    trabalho = yaml.safe_load(_texto(RAIZ / ".github/workflows/ci.yml"))["jobs"]["quem-chega"]
    return trabalho, next(passo["run"] for passo in trabalho["steps"] if "dev_bootstrap.sh" in passo.get("run", ""))


def test_o_ci_mede_do_clone_ao_teste_da_area_em_trinta_minutos():
    trabalho, roteiro = _o_passo_de_quem_chega()
    assert trabalho["timeout-minutes"] <= 30
    for pedaco in ("git clone", "dev_bootstrap.sh --with-tray --sem-perguntar",
                   "HEFESTO_DUALSENSE4UNIX_DEV_DURATION=20 xvfb-run -a ./run.sh --dev",
                   "rodar-a-suite.sh tests/unit/test_perfis.py", "-le 1800", "GITHUB_STEP_SUMMARY"):
        assert pedaco in roteiro
    assert "HEFESTO_NA_TELA" not in roteiro


def test_o_passo_que_pede_senha_reprova_o_ci_de_quem_chega(tmp_path):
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
    assert _texto(temporario / "sem-senha" / "chamadas").splitlines() == ["apt install nada"]


def test_o_vigia_do_socket_de_quem_chega_acha_o_socket_quando_o_find_sai_com_erro(tmp_path):
    _, roteiro = _o_passo_de_quem_chega()
    vigia = roteiro[roteiro.index("( while :; do") + 1:roteiro.index(") &")]
    _binario(tmp_path / "pc", "find", "echo /tmp/lar/hefesto-dualsense4unix-dev.sock; exit 1")
    subprocess.run(["bash", "-c", "set -uo pipefail\n" + vigia], timeout=10, check=True,
                   env={"PATH": f"{tmp_path / 'pc'}:/usr/bin:/bin", "RUNNER_TEMP": str(tmp_path)})
    assert (tmp_path / "socket-visto").exists()


tomllib = pytest.importorskip("tomllib")


LIB = RAIZ / "scripts" / "lib" / "saude_da_venv.sh"


INSTALL = RAIZ / "install.sh"


LINHA = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;]+)")


PEDIDO = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:>=\s*([^\s;,]+))?")


def _canonico(nome):
    return re.sub(r"[-_.]+", "-", nome).lower()


def _trava():
    achadas = {}
    for linha in _texto(RAIZ / "travas-python.txt").splitlines():
        casou = LINHA.match(linha.strip())
        if casou:
            achadas.setdefault(_canonico(casou.group(1)), []).append(casou.group(2))
    return achadas


def _pedidos():
    projeto = tomllib.loads(_texto(RAIZ / "pyproject.toml"))["project"]
    extras = projeto["optional-dependencies"]
    return [*projeto["dependencies"], *extras["emulation"], *extras["cosmic"]]


def _nome(pedido):
    casou = PEDIDO.match(pedido)
    assert casou
    return _canonico(casou.group(1))


def test_toda_dependencia_de_execucao_esta_travada():
    trava = _trava()
    faltam = [p for p in _pedidos() if _nome(p) not in trava]
    assert faltam == []


def _imports_sem_guarda(arquivo):
    arvore = ast.parse(_texto(arquivo))
    guardados = set()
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


def test_todo_modulo_de_terceiro_dos_testes_e_scripts_esta_pedido_no_ci():
    projeto = tomllib.loads(_texto(RAIZ / "pyproject.toml"))["project"]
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
    assert achados == []


def test_toda_linha_da_trava_e_nome_igual_a_versao():
    linhas = [
        linha.strip()
        for linha in _texto(RAIZ / "travas-python.txt").splitlines()
        if linha.strip() and not linha.lstrip().startswith("#")
    ]
    assert linhas
    assert [linha for linha in linhas if not LINHA.match(linha)] == []


def test_a_trava_nao_fica_abaixo_de_nenhum_piso():
    trava = _trava()
    pisos = [
        linha.strip()
        for linha in _texto(RAIZ / "constraints.txt").splitlines()
        if linha.strip() and not linha.startswith("#")
    ]
    for pedido in [*pisos, *_pedidos()]:
        casou = PEDIDO.match(pedido)
        assert casou
        if not casou.group(2):
            continue
        for versao in trava.get(_canonico(casou.group(1)), []):
            assert Version(versao) >= Version(casou.group(2))


def test_a_preparacao_instala_as_versoes_travadas_e_o_gi_da_biblioteca_que_ela_confere():
    texto = _texto(BOOTSTRAP)
    pedido = next(linha for linha in texto.splitlines() if linha.startswith("pip install") and " -e " in linha)
    assert '-c "${RAIZ}/constraints.txt" -c "${RAIZ}/travas-python.txt"' in pedido
    assert "pkg-config --exists gobject-introspection-1.0" in texto
    (gi,) = tomllib.loads(_texto(RAIZ / "pyproject.toml"))["project"]["optional-dependencies"]["tray"]
    assert [v for v in ("3.48.2", "3.50.2", "3.51.0", "3.58.2") if Requirement(gi).specifier.contains(v)] == [
        "3.48.2", "3.50.2"]


def _rodar(tmp_path, nasceu):
    chamadas = tmp_path / "chamadas.txt"
    pip = tmp_path / "pip"
    _gravar(pip, f'#!/usr/bin/env bash\nprintf "%s\\n" "$*" >> "{chamadas}"\n')
    pip.chmod(0o755)
    travas = tmp_path / "travas.txt"
    _gravar(travas, "rich==15.0.0\n")
    subprocess.run(
        ["bash", "-c", f'source "{LIB}"; instalar_as_travas "{pip}" "{travas}" {nasceu} '
                       f'"{tmp_path / "registro.log"}"'],
        check=True, timeout=30)
    return _texto(chamadas) if chamadas.exists() else ""


def test_a_venv_que_nasceu_recebe_a_trava_sem_resolver_de_novo(tmp_path):
    chamada = _rodar(tmp_path, "1")
    assert "--no-deps -r" in chamada and "travas.txt" in chamada


def test_a_venv_que_ja_existia_nao_e_rebaixada(tmp_path):
    assert _rodar(tmp_path, "0") == ""


def _trecho(comeca, acaba, inclui_o_fim):
    linhas = _texto(INSTALL).splitlines()
    inicio = next(i for i, linha in enumerate(linhas) if linha.startswith(comeca))
    fim = next(i for i in range(inicio + 1, len(linhas)) if linhas[i].startswith(acaba))
    return "\n".join(linhas[inicio:fim + (1 if inclui_o_fim else 0)])


BUILD_DEB = RAIZ / "scripts" / "build_deb.sh"
LANCA = RAIZ / "assets" / "hefesto-launch.sh"
RECIBO_LIB = RAIZ / "scripts/lib/recibo_do_install.sh"
_POR = re.compile(r'(?:cria_arquivo "(?P<origem>[^"]+)"|cria_conteudo) "(?P<destino>[^"]+)" 755(?: <<(?P<marca>\w+))?')
_SOLTO = re.compile(r"^(?!\s*_faria)(?!.*\bsudo\b).*(chmod (\+x|0?755)|install -D?m ?0?755)")


def _origem_do_install(texto, origem):
    nome = re.fullmatch(r"\$\{(\w+)\}", origem)
    if nome and nome[1] != "LAUNCHER":
        origem = re.search(rf'readonly {nome[1]}="([^"]+)"', texto)[1]
    return Path(origem.replace("${ROOT_DIR}", str(RAIZ)))


def _rodado_pelo_python(alvo):
    lanca = _texto(LANCA)
    variaveis = re.findall(rf'(\w+)="[^"]*/{re.escape(Path(alvo).name)}"', lanca)
    return any(re.search(rf'python3 (-I )?"\${v}"', lanca) for v in variaveis)


def _executaveis_do_install(texto):
    linhas = texto.splitlines()
    achados = []
    for i, linha in enumerate(linhas):
        casou = _POR.search(linha)
        if not casou:
            continue
        origem, destino, marca = casou.group("origem", "destino", "marca")
        if marca:
            achados.append((destino, linhas[i + 1]))
        elif origem:
            fonte = _origem_do_install(texto, origem)
            primeira = _texto(fonte).splitlines()[0]
            alvo = _origem_do_install(texto, destino).name
            if not primeira.startswith("#!") and fonte.suffix == ".py" and _rodado_pelo_python(alvo):
                primeira = "#!python3"
            achados.append((destino, primeira))
        else:
            achados.append((destino, re.search(r"printf '([^']*)'", linhas[i + 1])[1]))
    return achados


def test_todo_executavel_do_install_comeca_com_o_interpretador_e_troca_de_uma_vez():
    texto = _texto(INSTALL)
    achados = _executaveis_do_install(texto)
    nomes = {Path(d).name for d, _ in achados}
    assert {"${LAUNCHER}", "${DESINSTALADOR_TARGET}", "${LAUNCH_WRAPPER_TARGET}", "hefesto-chave"} <= nomes
    assert [d for d, primeira in achados if not primeira.startswith("#!")] == []
    soltos = [linha.strip() for linha in texto.splitlines() if _SOLTO.search(linha)
              and "${novo}" not in linha]
    assert soltos == []


def test_os_lancadores_do_pacote_comecam_com_o_interpretador():
    texto = _texto(BUILD_DEB)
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
    assert [f.name for f in copiados if not _texto(f).startswith("#!")] == []


def test_o_lancador_gravado_executa_e_abre_a_janela(tmp_path):
    raiz = tmp_path / "raiz"
    raiz.mkdir()
    chamadas = tmp_path / "chamadas.txt"
    run = raiz / "run.sh"
    _gravar(run, f'#!/usr/bin/env bash\nprintf "%s\\n" "$*" > "{chamadas}"\n')
    run.chmod(0o755)
    lancador = tmp_path / "lar" / ".local" / "bin" / "hefesto-dualsense4unix-gui"
    lancador.parent.mkdir(parents=True)
    _gravar(lancador, "velho")
    aberto = lancador.open(encoding="utf-8")
    roteiro = "\n".join([
        "set -euo pipefail",
        f'ROOT_DIR="{raiz}" LAUNCHER="{lancador}"',
        f'source "{RECIBO_LIB}"',
        _trecho("gravar_o_lancador() {", "}", True),
        "gravar_o_lancador",
    ])
    subprocess.run(["bash", "-c", roteiro], check=True, timeout=30, capture_output=True, text=True,
                   env={**os.environ, "HOME": str(tmp_path / "lar"), "XDG_STATE_HOME": str(tmp_path / "estado")})
    with aberto:
        assert aberto.read() == "velho"
    assert [f.name for f in lancador.parent.iterdir()] == [lancador.name]
    subprocess.run([str(lancador), "--abre", "x"], check=True, timeout=30,
                   env={**os.environ, "HOME": str(tmp_path / "lar")})
    prazo = time.monotonic() + 10
    while not chamadas.exists() and time.monotonic() < prazo:
        time.sleep(0.05)
    assert _texto(chamadas).split() == ["--gui", "--abre", "x"]


def _instalar(pasta, ensaio, venv):
    raiz = pasta / "raiz"
    raiz.mkdir(parents=True)
    _gravar(raiz / "travas-python.txt", "rich==15.0.0\n")
    da_venv = pasta / "venv"
    chamadas = pasta / "chamadas.txt"
    molde = f'#!/usr/bin/env bash\nprintf "%s\\n" "$*" >> "{chamadas}"\n'
    python = pasta / "python"
    _gravar(python, f'#!/usr/bin/env bash\n[[ "$2" == venv ]] || exit 0\nd="${{@: -1}}"\nmkdir -p "$d/bin"\n'
        f"cat > \"$d/bin/pip\" <<'FIM'\n{molde}FIM\nchmod +x \"$d/bin/pip\"\n")
    python.chmod(0o755)
    if venv != "ausente":
        (da_venv / "bin").mkdir(parents=True)
        _gravar(da_venv / "bin" / "pip", molde)
        (da_venv / "bin" / "pip").chmod(0o755)
    if venv == "aberta":
        _gravar(da_venv / "pyvenv.cfg", "home = /usr/bin\ninclude-system-site-packages = true\n")
    doente = "printf 'doente\\n'; return 0" if venv == "doente" else "return 1"
    roteiro = "\n".join([
        "set -euo pipefail",
        f'source "{LIB}"', f'source "{RECIBO_LIB}"',
        f"venv_doente() {{ {doente}; }}",
        "venv_fora_do_sistema() { return 1; }",
        '_faria() { printf "FARIA %s\\n" "$*"; }',
        'warn() { printf "AVISO %s\\n" "$*"; }',
        "die() { exit 9; }",
        "run_pkg() { return 0; }",
        f'DRY_RUN={ensaio} ROOT_DIR="{raiz}" VENV_DIR="{da_venv}" _VENV_PYTHON="{python}"',
        f'_VENV_DA_VEZ="{da_venv}" VENV_NOVA="{raiz}/build/.venv"',
        f'_ESTADO_DO_INSTALL="{pasta}"',
        _trecho("_VENV_NASCEU=0", 'if [[ "${DRY_RUN:-0}" -ne 1 && -f', False),
        _trecho('if [[ "${_VENV_NASCEU}" -eq 1 && -r', "fi", True),
    ])
    feito = subprocess.run(["bash", "-c", roteiro], check=True, timeout=30, capture_output=True, text=True)
    return feito.stdout, _texto(chamadas) if chamadas.exists() else ""


@pytest.mark.parametrize(("venv", "trava"), [
    ("ausente", True), ("doente", True), ("aberta", False), ("sadia", False)])
def test_o_install_so_trava_a_venv_que_nasce(tmp_path, venv, trava):
    dito, chamada = _instalar(tmp_path / "ensaio", "1", venv)
    assert ("as versões travadas" in dito) is trava
    assert chamada == ""
    _, chamada = _instalar(tmp_path / "de-verdade", "0", venv)
    assert ("--no-deps -r" in chamada) is trava


PIP_DE_MENTIRA = '''import json, os, sys
aqui = os.environ["PIP_DE_MENTIRA"]
if "-e" in sys.argv:
    cfg = open(os.path.join(sys.prefix, "pyvenv.cfg")).read()
    fora = [p for p in sys.path if "-packages" in p and not p.startswith(sys.prefix + os.sep)]
    json.dump({"casa": sys.prefix, "fora": fora, "aberta": "= true" in cfg}, open(aqui, "w"))
    if os.environ["PIP_FALHA"] == "1":
        sys.exit("fatal error: falta o compilador")
    comando = os.path.join(sys.prefix, "bin", "hefesto")
    with open(comando, "w") as f:
        f.write(f"#!{sys.executable}\\nimport sys\\nprint(sys.prefix)\\n")
    os.chmod(comando, 0o755)
'''


def _passo_da_venv(raiz, estado, falha="0", ensaio="0", presa=False, preparo=False):
    real, venv, visto = _python_do_sistema(), raiz / ".venv", raiz / "visto.json"
    (raiz / "pip").mkdir(parents=True)
    _gravar(raiz / "pip" / "__main__.py", PIP_DE_MENTIRA)
    python = raiz / "python"
    _gravar(python, f'''#!/usr/bin/env bash
[[ "$1 $2" == "-m venv" ]] || exec "{real}" "$@"
"{real}" -m venv --without-pip "${{@:3}}" || exit 1
for site in "${{@: -1}}"/lib/python3*/site-packages; do cp -r "{raiz}/pip" "$site/"; done
''')
    python.chmod(0o755)
    antes = None
    if estado != "ausente":
        subprocess.run([str(python), "-m", "venv", "--system-site-packages", str(venv)], check=True, timeout=60)
        if estado == "doente":
            cfg = venv / "pyvenv.cfg"
            _gravar(cfg, re.sub(r"(?m)^version.*$", "version = 3.1.0", _texto(cfg)))
        _gravar(venv / "marcador", "a de antes")
        antes = _texto(venv / "pyvenv.cfg")
    if presa:
        (venv / "presa").mkdir()
        _gravar(venv / "presa" / "arquivo", "x")
        (venv / "presa").chmod(0o555)
    roteiro = "\n".join([
        "set -euo pipefail", f'source "{LIB}"', f'source "{RECIBO_LIB}"', "WITH_DEV=0 AUTO_YES=1 _RC_PACOTE_A_MEIO=75",
        f'DRY_RUN={ensaio} ROOT_DIR="{raiz}" _VENV_PYTHON="{python}"',
        _trecho("readonly VENV_DIR=", "readonly APP_ID", False),
        _trecho('_FALTA_NA_VENV=""', "_garantir_deps_de_sistema() {", False),
        '_faria() { printf "FARIA %s\\n" "$*"; }\nwarn() { printf "AVISO %s\\n" "$*"; }',
        'die() { printf "MORREU %s\\n" "$*"; exit 1; }\nok() { :; }\nask_yn() { REPLY=y; }',
        "for f in _a_venv_abre_o_gtk _garantir_deps_de_sistema _dep_presente run_pkg comando_manual_pkg; do",
        '    eval "$f() { :; }"', "done",
        _trecho("_VENV_NASCEU=0", 'step "3/11"', False)])
    if preparo:
        (raiz / "scripts" / "lib").mkdir(parents=True)
        for nome in ("dev_bootstrap.sh", "lib/saude_da_venv.sh"):
            _gravar(raiz / "scripts" / nome, _texto(RAIZ / "scripts" / nome))
        (raiz / "bin").mkdir()
        (raiz / "bin" / "python3").symlink_to(python)
        roteiro = f'bash "{raiz}/scripts/dev_bootstrap.sh"'
    feito = subprocess.run(["bash", "-c", roteiro], timeout=120, capture_output=True, text=True, env={
        "PATH": f"{raiz}/bin:{os.environ['PATH']}", "HOME": str(raiz / "lar"), "PIP_DE_MENTIRA": str(visto), "PIP_FALHA": falha})
    return SimpleNamespace(
        rc=feito.returncode, dito=feito.stdout + feito.stderr, venv=venv, antes=antes,
        visto=json.loads(_texto(visto)) if visto.exists() else {}, de_antes=(venv / "marcador").exists(),
        cfg=_texto(venv / "pyvenv.cfg") if venv.exists() else None, sobra=(raiz / "build").exists())


def test_a_venv_aberta_se_fecha_no_lugar_e_so_depois_do_pip(tmp_path):
    certo = _passo_da_venv(tmp_path / "certo", "aberta")
    assert certo.rc == 0 and certo.de_antes and not certo.sobra, certo.dito
    assert certo.visto == {"casa": str(certo.venv), "fora": [], "aberta": True}
    assert certo.cfg == certo.antes.replace("= true", "= false") != certo.antes
    assert (certo.venv / "sistema").is_dir() and list(certo.venv.glob("lib/python3*/site-packages/hefesto_do_sistema.pth"))
    reguas = f'source "{LIB}"; p="$(python_do_sistema)"; v="{certo.venv}"; ' \
        'venv_doente "$v" "$p" || venv_fora_do_sistema "$v" "$p" || venv_aberta_ao_sistema "$v"'
    assert subprocess.run(["bash", "-c", reguas], timeout=30, check=False).returncode == 1
    falhou = _passo_da_venv(tmp_path / "falhou", "aberta", falha="1")
    assert falhou.rc == 1 and "ao compilar" in falhou.dito
    assert falhou.de_antes and falhou.cfg == falhou.antes


def test_a_preparacao_so_fecha_a_venv_aberta_depois_do_pip(tmp_path):
    falhou = _passo_da_venv(tmp_path / "falhou", "aberta", falha="1", preparo=True)
    assert falhou.rc == 1 and falhou.visto and falhou.cfg == falhou.antes, falhou.dito
    certo = _passo_da_venv(tmp_path / "certo", "aberta", preparo=True)
    assert certo.rc == 0 and certo.visto["fora"] == [] and certo.de_antes, certo.dito
    assert certo.cfg == certo.antes.replace("= true", "= false")
    assert (certo.venv / "sistema").is_dir()


def test_a_venv_refeita_so_troca_de_lugar_depois_do_pip(tmp_path):
    falhou = _passo_da_venv(tmp_path / "falhou", "doente", falha="1")
    assert falhou.rc == 1 and "segue no lugar" in falhou.dito
    assert falhou.de_antes and falhou.cfg == falhou.antes and not (tmp_path / "falhou/build/.venv").exists()
    certo = _passo_da_venv(tmp_path / "certo", "doente")
    assert certo.rc == 0 and not certo.de_antes and not certo.sobra, certo.dito
    assert certo.visto["casa"].endswith("/build/.venv")
    onde = subprocess.run([str(certo.venv / "bin/hefesto")], timeout=30, capture_output=True, text=True, check=True)
    assert onde.stdout.strip() == str(certo.venv)
    assert "/build/" not in certo.cfg + "".join(_texto(f) for f in (certo.venv / "bin").glob("[ah]*"))
    nova = _passo_da_venv(tmp_path / "nova", "ausente", falha="1")
    assert nova.rc == 1 and nova.cfg is None
    presa = _passo_da_venv(tmp_path / "presa", "doente", presa=True)
    assert presa.rc == 0 and not presa.de_antes and presa.cfg != presa.antes, presa.dito


@pytest.mark.parametrize(("estado", "diz"), [
    ("ausente", "depois de o pip terminar"), ("doente", "depois de o pip terminar"), ("aberta", "sem apagar nada")])
def test_o_ensaio_diz_o_que_faria_com_a_venv_e_nao_mexe_nela(tmp_path, estado, diz):
    ensaio = _passo_da_venv(tmp_path / "raiz", estado, ensaio="1")
    assert ensaio.rc == 0 and diz in ensaio.dito and "APAGAR" not in ensaio.dito
    assert ensaio.cfg == ensaio.antes and ensaio.visto == {} and not ensaio.sobra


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


def _criar_a_venv(*argumentos: str):
    return subprocess.run(["bash", "-c", f'source "{LIB}"; criar_a_venv "$@"', "_", *argumentos],
                          check=True, timeout=180, capture_output=True, text=True)


def _python_do_sistema():
    return subprocess.run(["bash", "-c", f'source "{LIB}"; python_do_sistema'],
                          check=True, capture_output=True, text=True).stdout.strip()


def _sondar(venv):
    ambiente = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    feito = subprocess.run([str(venv / "bin" / "python"), "-c", SONDA], check=True, timeout=60,
                           capture_output=True, text=True, env=ambiente)
    return json.loads(feito.stdout)


def _dentro(caminho, pasta):
    return Path(os.path.realpath(caminho)).is_relative_to(os.path.realpath(pasta))


def test_a_venv_nasce_isolada_e_do_sistema_ve_so_o_gi_e_o_cairo(tmp_path):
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
        assert all(_dentro(str(Path(p).parent), venv / "sistema") for p in vista[nome])
    assert bool(vista["gi"]) is tem_o_gi


def test_a_venv_do_pacote_liga_o_gi_ao_caminho_dado_e_segue_ao_mudar_de_pasta(tmp_path):
    origem = tmp_path / "dist-packages"
    for nome in ("gi", "cairo", "Xlib"):
        (origem / nome).mkdir(parents=True)
        _gravar(origem / nome / "__init__.py", f"QUEM = {nome!r}\n")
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


GI_DE_MENTIRA = {
    "cairo/__init__.py": "",
    "gi/__init__.py": "def require_version(*a):\n    pass\n",
    "gi/repository.py": "class WebKit2:\n    get_major_version = staticmethod(lambda: 2)\n"
                        "class _Svg:\n    get_name = staticmethod(lambda: 'svg')\n"
                        "class GdkPixbuf:\n    class Pixbuf:\n        get_formats = staticmethod(lambda: [_Svg])\n",
}


def test_a_venv_enxerga_o_gi_e_o_cairo_que_chegam_depois_dela(tmp_path):
    sistema, venv, molde = tmp_path / "sis", tmp_path / "venv", tmp_path / "molde"
    subprocess.run([_python_do_sistema(), "-m", "venv", "--without-pip", str(sistema)], check=True, timeout=60)
    python = sistema / "bin" / "python"
    pacotes = next((sistema / "lib").glob("python3*")) / "site-packages"
    for nome, texto in GI_DE_MENTIRA.items():
        (molde / nome).parent.mkdir(parents=True, exist_ok=True)
        _gravar(molde / nome, texto)
    assert "sem gi cairo" in _criar_a_venv(str(venv), str(python)).stderr
    assert _sondar(venv)["gi"] == []

    def instalar(pacote="", meio="", ensaio=0):
        roteiro = "\n".join([
            "set -euo pipefail",
            f'source "{LIB}"',
            'warn() { printf "AVISO %s\\n" "$*"; }',
            'die() { printf "MORREU %s\\n" "$*"; exit 9; }',
            "ask_yn() { REPLY=y; }",
            'comando_manual_pkg() { printf "gerente %s" "$*"; }',
            f'chega() {{ [[ -z "$1" ]] || cp -r "{molde}/$1" "{pacotes}/"; }}',
            f'run_pkg() {{ printf "PACOTE %s\\n" "$1"; chega "{pacote}"; }}',
            f'AUTO_YES=1 DRY_RUN={ensaio} _VENV_DA_VEZ="{venv}" _VENV_PYTHON="{python}" _RC_PACOTE_A_MEIO=75',
            _trecho('_FALTA_NA_VENV=""', "_garantir_deps_de_sistema() {", False),
            _trecho('_PY_DO_GTK="${_VENV_DA_VEZ}', "_garantir_deps_de_sistema", False),
            '_dep_presente svg && _dep_presente webkit && printf "CONFERIDO\\n"',
            f'chega "{meio}"',
            _trecho("unset _btmic_faltando", "fi", True),
        ])
        feito = subprocess.run(["bash", "-c", roteiro], timeout=60, capture_output=True, text=True)
        return feito.returncode, feito.stdout, re.findall(r"^PACOTE (\S+)", feito.stdout, re.M)

    codigo, dito, _ = instalar()
    assert codigo == 9 and "segue sem o gi" in dito and "GTK3 instalado" not in dito
    codigo, dito, pedidos = instalar(pacote="gi")
    assert codigo == 0 and "CONFERIDO" in dito and pedidos == ["python-gi", "python-gi-cairo"]
    assert "AVISO a .venv ficou sem cairo" in dito
    _, dito, pedidos = instalar(ensaio=1)
    assert pedidos == ["python-gi-cairo"] and "AVISO" not in dito
    (venv / "sistema" / "gi").unlink()
    _, dito, pedidos = instalar(meio="cairo")
    assert pedidos == [] and "CONFERIDO" in dito and "AVISO" not in dito
    (venv / "sistema" / "cairo").unlink()
    shutil.rmtree(pacotes / "cairo")
    _, dito, pedidos = instalar(pacote="cairo")
    assert pedidos == ["python-gi-cairo"] and "AVISO" not in dito
    _criar_a_venv(str(venv), str(venv / "bin" / "python"))
    ligados = _sondar(venv)["gi"] + _sondar(venv)["cairo"]
    assert len(ligados) == 2 and all(_dentro(str(Path(p).parent), venv / "sistema") for p in ligados)
    assert "passou a enxergar" not in instalar()[1]


def test_toda_venv_nasce_pela_criar_a_venv_e_nada_abre_o_sistema_inteiro():
    for chamador in CRIAM_A_VENV:
        texto = _texto(chamador)
        assert "criar_a_venv" in texto and not re.search(r"-m venv\b", texto)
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
    ("falta_um_desenho_da_tela.txt", "tela"),
    ("outro_roteiro_que_caiu.txt", "outra"),
])
def test_a_causa_do_pip_e_a_do_registro(registro, causa):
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
def casa_de_mentira(tmp_path, monkeypatch):
    return _xdg(tmp_path / "casa-xdg", monkeypatch)


def _receita():
    spec = importlib.util.spec_from_file_location("hefesto_receita_nova", RECEITA)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["hefesto_receita_nova"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def _sha(dado):
    return hashlib.sha256(dado).hexdigest()


class Rede:
    def __init__(self, pasta):
        self.pasta = pasta
        pasta.mkdir(parents=True, exist_ok=True)

    def por(self, url, dado):
        (self.pasta / urllib.parse.quote(url, safe="")).write_bytes(
            dado.encode() if isinstance(dado, str) else dado)


def _bluez_publicado(rede, publicada="5.89", *, tar="bluez-5.89.tar",
                     assinatura="bluez-5.89.tar.sign", adulterar=False):
    nome = f"bluez-{publicada}.tar.xz"
    cru = bytearray((ASSINADA / tar).read_bytes())
    if adulterar:
        cru[1024] ^= 0x20
    xz = lzma.compress(bytes(cru), format=lzma.FORMAT_XZ)
    rede.por(INDICE, f'<a href="bluez-5.88.tar.xz">x</a> <a href="{nome}">y</a>')
    rede.por(INDICE + nome, xz)
    rede.por(INDICE + f"bluez-{publicada}.tar.sign", (ASSINADA / assinatura).read_bytes())
    return xz


def _fixar_digitais(assets, digitais):
    baseline = assets / "BASELINE"
    texto, trocas = re.subn(r"^CHAVES_DE_RELEASE=.*$", f"CHAVES_DE_RELEASE={digitais}",
                            baseline.read_text(), flags=re.MULTILINE)
    assert trocas == 1
    baseline.write_text(texto)


@pytest.fixture
def receita_bz(tmp_path, monkeypatch):
    rn = _receita()
    receita = tmp_path / "receita"
    assets = receita / "assets" / "bluez-backport"
    shutil.copytree(ASSETS_BZ, assets)
    shutil.copy2(ASSINADA / "chaves-de-teste.asc", assets / "chaves-de-release.asc")
    _fixar_digitais(assets, DIGITAL_DE_TESTE)
    rede = Rede(tmp_path / "rede")
    monkeypatch.setenv("HEFESTO_RECEITA_REDE", str(rede.pasta))
    return rn, receita, rede


@_na_casa
@COM_GPGV
def test_o_bluez_novo_se_reconstroi_com_a_serie_da_casa(receita_bz):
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


@_na_casa
@COM_GPGV
@pytest.mark.parametrize(("como", "diz"), [
    ({"adulterar": True}, "a assinatura não confere"),
    ({"assinatura": "bluez-5.89.tar.sign-da-estranha"}, "não está no chaveiro da casa"),
    ({"publicada": "5.90"}, "abre bluez-5.89, não bluez-5.90"),
])
def test_o_bluez_sem_a_assinatura_da_casa_nao_se_constroi(receita_bz, como, diz):
    rn, receita, rede = receita_bz
    _bluez_publicado(rede, **como)
    with pytest.raises(rn.FonteNaoConfere, match=diz):
        rn.receita_do_bluez(receita, receita / "fontes")
    base = rn.ler_baseline((receita / "assets" / "bluez-backport" / "BASELINE").read_text())
    assert base["VERSAO_UPSTREAM"] == "5.88"


@_na_casa
@COM_GPGV
def test_a_chave_do_chaveiro_sem_a_digital_fixada_nao_assina(receita_bz):
    rn, receita, rede = receita_bz
    _fixar_digitais(receita / "assets" / "bluez-backport", DIGITAL_DO_BLUEZ)
    _bluez_publicado(rede)
    with pytest.raises(rn.FonteNaoConfere, match="fora das digitais fixadas"):
        rn.receita_do_bluez(receita, receita / "fontes")


def _o_lar_inteiro(lar):
    return {str(c): (c.lstat().st_mtime_ns, c.lstat().st_size) for c in lar.rglob("*")}


@COM_GPGV
def test_o_gpgv_da_receita_roda_com_o_lar_proprio_e_nao_escreve_no_home(
        casa_de_mentira, tmp_path, monkeypatch):
    rn = _receita()
    antes = _o_lar_inteiro(casa_de_mentira)
    ambientes = []
    rodar = subprocess.run

    def _espia(args, **kw: Any):
        ambientes.append(dict(kw.get("env") or {}))
        return rodar(args, **kw)

    monkeypatch.setattr(rn.subprocess, "run", _espia)
    pasta = tmp_path / "conferencia"
    digital = rn.conferir_assinatura(ASSINADA / "bluez-5.89.tar.sign", ASSINADA / "bluez-5.89.tar",
                                     ASSINADA / "chaves-de-teste.asc", {DIGITAL_DE_TESTE}, pasta)
    assert digital == DIGITAL_DE_TESTE
    assert [a.get("HOME") for a in ambientes] == [str(pasta / "gpgv")]
    assert _o_lar_inteiro(casa_de_mentira) == antes


@_na_casa
@COM_GPGV
def test_a_assinatura_que_nao_confere_para_antes_da_receita(receita_bz, tmp_path, capsys):
    rn, receita, rede = receita_bz
    _bluez_publicado(rede, adulterar=True)
    (receita / "scripts").mkdir()
    marca = tmp_path / "construiu"
    (receita / "scripts" / "construir_bluez_backport.sh").write_text(f'touch "{marca}"\n')
    assert rn.construir("bluez", receita, tmp_path / "obra") == rn.RC_FONTE
    assert "a fonte não confere" in capsys.readouterr().out and not marca.exists()


@_na_casa
@COM_GPGV
def test_a_receita_do_bluez_nao_constroi_a_serie_nova_que_a_conferencia_nao_viu(receita_bz):
    rn, receita, rede = receita_bz
    _bluez_publicado(rede, publicada="6.0")
    with pytest.raises(rn.Revisar, match="série nova"):
        rn.receita_do_bluez(receita, receita / "fontes")
    assert not (receita / "fontes").exists()
    base = rn.ler_baseline((receita / "assets" / "bluez-backport" / "BASELINE").read_text())
    assert base["VERSAO_UPSTREAM"] == "5.88"


@_na_casa
@COM_GPGV
def test_o_patch_da_casa_que_nao_aplica_pede_revisao(receita_bz):
    rn, receita, rede = receita_bz
    _bluez_publicado(rede, tar="bluez-5.89-sem-a-serie.tar",
                     assinatura="bluez-5.89-sem-a-serie.tar.sign")
    with pytest.raises(rn.Revisar, match="hefesto-0001"):
        rn.receita_do_bluez(receita, receita / "fontes")


ASSETS_PW = RAIZ / "assets" / "pipewire-backport"


API_PW = "https://gitlab.freedesktop.org/api/v4/projects/pipewire%2F{}/releases?per_page=40"


@pytest.fixture
def receita_pw(tmp_path, monkeypatch):
    rn = _receita()
    receita = tmp_path / "receita"
    shutil.copytree(ASSETS_PW, receita / "assets" / "pipewire-backport")
    rede = Rede(tmp_path / "rede")
    rede.por(API_PW.format("pipewire"), '[{"tag_name": "1.6.12"}, {"tag_name": "1.6.11"}]')
    rede.por(API_PW.format("wireplumber"), '[{"tag_name": "0.5.19"}]')
    monkeypatch.setenv("HEFESTO_RECEITA_REDE", str(rede.pasta))
    return rn, receita, rede


def _pipewire_publicado(rede):
    saida = io.BytesIO()
    with tarfile.open(fileobj=saida, mode="w:bz2") as tar:
        dado = b"metadata\n"
        info = tarfile.TarInfo("pipewire-1.6.12/src/modules/module-metadata/metadata.c")
        info.size = len(dado)
        tar.addfile(info, io.BytesIO(dado))
    rede.por("https://gitlab.freedesktop.org/pipewire/pipewire/-/archive/1.6.12/"
             "pipewire-1.6.12.tar.bz2", saida.getvalue())
    return saida.getvalue()


@_na_casa
def test_o_som_novo_sem_a_soma_revisada_pede_revisao_e_nao_baixa(receita_pw):
    rn, receita, rede = receita_pw
    _pipewire_publicado(rede)
    with pytest.raises(rn.Revisar, match=r"pipewire 1\.6\.12") as erro:
        rn.receita_do_pipewire(receita, receita / "fontes")
    assert erro.value.o_que == "a versão nova"
    assert not (receita / "fontes").exists()


@_na_casa
def test_o_som_novo_com_a_soma_revisada_que_nao_bate_nao_se_constroi(receita_pw):
    rn, receita, rede = receita_pw
    dado = _pipewire_publicado(rede)
    somas = receita / "assets" / "pipewire-backport" / "SOMAS-REVISADAS"
    somas.write_text(somas.read_text() + f"pipewire 1.6.12 {'0' * 64}\n")
    with pytest.raises(rn.FonteNaoConfere, match="a soma que a casa revisou"):
        rn.receita_do_pipewire(receita, receita / "fontes")
    somas.write_text(somas.read_text().replace("0" * 64, _sha(dado)))
    with pytest.raises(rn.Revisar) as erro:
        rn.receita_do_pipewire(receita, receita / "fontes")
    assert erro.value.o_que == "os patches"


@_na_casa
@pytest.mark.skipif(shutil.which("patch") is None, reason="sem o patch")
def test_a_triagem_mantem_tira_e_para(tmp_path):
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
    assert da_casa.revisar == ["sai"]


def _serie_do_bluez(rn):
    base = rn.ler_baseline((ASSETS_BZ / "BASELINE").read_text())
    return [(p, ASSETS_BZ / "patches" / p, f"MARCA_{'-'.join(p.split('-')[:2])}" in base)
            for p in base[f"PATCHES_R{base['REVISAO_ULTIMA']}"].split()]


def _fonte_do_recorte(destino):
    shutil.copytree(RECORTE_R7, destino)
    (destino / "profiles" / "input").mkdir(parents=True)
    shutil.copy2(DEVICE_C, destino / "profiles" / "input" / "device.c")
    return destino


@_na_casa
@pytest.mark.skipif(shutil.which("patch") is None, reason="sem o patch")
def test_a_serie_da_revisao_7_se_tria_inteira_sobre_o_5_88(tmp_path):
    rn = _receita()
    serie = _serie_do_bluez(rn)
    assert len([nome for nome, _, da_casa in serie if not da_casa]) == 27
    triagem = rn.triar(_fonte_do_recorte(tmp_path / "bluez-5.88"), serie)
    assert (triagem.manter, triagem.sairam, triagem.revisar) == ([n for n, _, _ in serie], [], [])


@_na_casa
@COM_GPGV
def test_o_5_89_que_nao_deixa_conferir_os_do_upstream_para_na_casa(receita_bz):
    rn, receita, rede = receita_bz
    _bluez_publicado(rede)
    with pytest.raises(rn.Revisar, match="hefesto-0015") as erro:
        rn.receita_do_bluez(receita, receita / "fontes")
    assert "hefesto-0001" not in str(erro.value)
    base = rn.ler_baseline((receita / "assets" / "bluez-backport" / "BASELINE").read_text())
    assert (base["VERSAO_UPSTREAM"], base["REVISAO_ULTIMA"]) == ("5.88", "7")


@_na_casa
def test_as_versoes_publicadas_se_comparam_por_partes():
    rn = _receita()
    assert rn.ultima_do_bluez('bluez-5.9.tar.xz bluez-5.10.tar.xz bluez-5.10.tar.xz.sign') == "5.10"
    tags = [{"tag_name": t} for t in ("1.6.9", "1.6.12", "1.7.0", "1.6.10", "lixo")]
    assert rn.ultima_da_serie(tags, (1, 6)) == "1.6.12"
    assert pa.mesma_serie(["1.6.9", "1.6.12", "1.8.0"], "1.6.11") == ("1.6.12", "1.8.0")
    assert pa.mesma_serie(["1.6.9"], "1.6.11") == ("1.6.11", None)


def _receitas_falsas(base, corpo_do_build):
    receitas = base / "receitas"
    shutil.copytree(ASSETS_BZ, receitas / "assets" / "bluez-backport")
    (receitas / "scripts").mkdir(parents=True)
    script = receitas / "scripts" / "construir_bluez_backport.sh"
    script.write_text("#!/usr/bin/env bash\n" + corpo_do_build + "\n")
    return receitas


@_na_casa
@pytest.mark.parametrize(("corpo", "rc", "diz"), [
    ('s="${HEFESTO_BLUEZ_CACHE}/bluez-backport"; mkdir -p "$s"; echo x > "$s/bluez_1_amd64.deb";'
     ' (cd "$s" && sha256sum bluez_1_amd64.deb > SHA256SUMS)', 0, "entregue: bluez"),
    ("exit 3", 3, "faltam dependências"),
    ("exit 5", 10, "a casa precisa revisar os patches"),
])
def test_a_receita_diz_o_que_a_construcao_deu(tmp_path, monkeypatch, capsys, corpo, rc, diz):
    rn = _receita()
    rede = Rede(tmp_path / "rede")
    rede.por(INDICE, '<a href="bluez-5.88.tar.xz">x</a>')
    monkeypatch.setenv("HEFESTO_RECEITA_REDE", str(rede.pasta))
    receitas = _receitas_falsas(tmp_path, corpo)
    assert rn.construir("bluez", receitas, tmp_path / "obra") == rc
    assert diz in capsys.readouterr().out
    if rc == 0:
        assert (tmp_path / "obra" / "entrega" / "SHA256SUMS").is_file()


_DPKG_DEB = ('n="${2##*/}"; [ "$3" = Package ] && echo "${n%%_*}";'
             ' v="${n#*_}"; [ "$3" = Version ] && echo "${v%_*}";'
             ' [ "$3" = Source ] && sed -n "s/^Source: //p" "$2"; exit 0')


class Lar:
    def __init__(self, base):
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
        self.duble("dpkg-deb", _DPKG_DEB)
        self.receita("")

    def duble(self, nome, corpo=""):
        arq = self.bin / nome
        arq.write_text(f'#!/bin/sh\necho "{nome} $*" >> "{self.chamadas}"\n{corpo}\n')
        arq.chmod(0o755)

    def receita(self, entrega, rc=0, ultima=""):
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

    def rodar(self, *args: str, **env: str):
        ambiente = {"PATH": f"{self.bin}:{os.environ['PATH']}", "HOME": str(self.base),
                    "HEFESTO_ATUALIZADOR_CACHE": str(self.cache),
                    "HEFESTO_ATUALIZADOR_RECEITAS": str(self.receitas),
                    "HEFESTO_ATUALIZADOR_SUFIXOS": str(self.sufixos),
                    "HEFESTO_ATUALIZADOR_DONO": pwd.getpwuid(os.getuid()).pw_name, **env}
        return subprocess.run(["bash", str(AJUDANTE), *args], env=ambiente, capture_output=True,
                              text=True, timeout=60, check=False)

    def lidas(self, comeco=""):
        linhas = self.chamadas.read_text().splitlines() if self.chamadas.exists() else []
        return [linha for linha in linhas if linha.startswith(comeco)]


ENTREGA_BOA = ('cd "$1" && for p in bluez_5.89-0ubuntu0.1~hefesto24.04.7_amd64.deb '
               'libbluetooth3_5.89-0ubuntu0.1~hefesto24.04.7_amd64.deb '
               'bluez-hcidump_5.89-0ubuntu0.1~hefesto24.04.7_amd64.deb; do'
               ' printf "Source: bluez (5.89)\\n%s\\n" "$p" > "$p"; done;'
               ' sha256sum *.deb > SHA256SUMS')


@pytest.fixture
def lar_i6(tmp_path):
    if os.geteuid() == 0:
        pytest.skip("o ajudante como root usa os caminhos de verdade")
    return Lar(tmp_path)


@_na_casa
def test_o_ajudante_constroi_e_instala_so_os_pacotes_da_maquina(lar_i6):
    lar_i6.receita(ENTREGA_BOA)
    feito = lar_i6.rodar("backport-construir", "bluez")
    assert feito.returncode == 0
    novo = lar_i6.cache / "backports" / "bluez" / "novo"
    nomes = {p.name for p in novo.iterdir()}
    assert "SHA256SUMS" in nomes and len(nomes) == 4
    assert all(oct(p.stat().st_mode)[-3:] == "600" for p in novo.iterdir())
    feito = lar_i6.rodar("backport-instalar", "bluez")
    assert feito.returncode == 0
    apt = [linha for linha in lar_i6.lidas() if linha.startswith("apt-get")]
    assert len(apt) == 1 and " install --no-install-recommends " in apt[0]
    assert "bluez_5.89" in apt[0] and "libbluetooth3_5.89" in apt[0]
    assert "hcidump" not in apt[0]
    assert (lar_i6.cache / "backports" / "bluez" / "atual").is_dir() and not novo.exists()


@_na_casa
def test_a_subida_do_bluez_leva_o_dev_instalado_e_nao_remove_nada(lar_i6):
    with lar_i6.instalados.open("a") as instalados:
        instalados.write("libbluetooth-dev\tii \t5.88-0ubuntu0.1~hefesto24.04.6\n")
    lar_i6.receita(ENTREGA_BOA.replace("bluez-hcidump_", "libbluetooth-dev_"))
    assert lar_i6.rodar("backport-construir", "bluez").returncode == 0
    feito = lar_i6.rodar("backport-instalar", "bluez")
    assert feito.returncode == 0
    apt = [linha for linha in lar_i6.lidas() if linha.startswith("apt-get")]
    assert len(apt) == 1 and "libbluetooth-dev_5.89" in apt[0]
    assert all(o in apt[0] for o in (
        " --no-remove ", "-o APT::Get::allow-downgrades=false",
        "-o APT::Get::allow-remove-essential=false",
        "-o APT::Get::allow-change-held-packages=false",
        "-o APT::Get::AllowUnauthenticated=false"))


@_na_casa
def test_o_portal_que_a_origem_ja_cura_sobe_na_versao_julgada_e_o_bluez_segue_segurado(lar_i6):
    de_cima = "1.12.0~1794000000~24.04~aaaaaaa"
    with lar_i6.instalados.open("a") as instalados:
        instalados.write("xdg-desktop-portal-cosmic\tii \t1.10.0~1780000000+0~hefesto1\n")
    lar_i6.duble("apt-cache", f'echo " xdg-desktop-portal-cosmic | {de_cima} | http://x noble/main"')
    lar_i6.duble("apt-mark", "exit 0")
    lar_i6.receita("", rc=9)
    feito = lar_i6.rodar("backport-construir", "portal")
    assert feito.returncode == 0
    legivel = lar_i6.base / "legivel"
    feito = lar_i6.rodar("backport-instalar", "portal", HEFESTO_ATUALIZADOR_LEGIVEL=str(legivel))
    assert feito.returncode == 0
    apt = [x for x in lar_i6.lidas() if x.startswith("apt-get")]
    assert len(apt) == 1 and apt[0].endswith(f" xdg-desktop-portal-cosmic={de_cima}")
    assert " --no-remove " in apt[0] and "allow-change-held-packages=false" in apt[0]
    hold = [x for x in lar_i6.lidas() if x.startswith("apt-mark hold")]
    assert hold and "bluez" in hold[0] and "xdg-desktop-portal-cosmic" not in hold[0]
    lista = legivel / "portal-a-origem-ja-cura.txt"
    assert lista.read_text().splitlines() == [de_cima]
    assert oct(lista.stat().st_mode)[-3:] == "644"
    assert lar_i6.rodar("backport-instalar", "portal").returncode == 2


@_na_casa
def test_a_segunda_subida_guarda_a_anterior_que_volta_uma_vez(lar_i6):
    lar_i6.receita(ENTREGA_BOA)
    for _ in range(2):
        assert lar_i6.rodar("backport-construir", "bluez").returncode == 0
        assert lar_i6.rodar("backport-instalar", "bluez").returncode == 0
    feito = lar_i6.rodar("backport-voltar", "bluez")
    assert feito.returncode == 0
    assert "--allow-downgrades" in lar_i6.lidas()[-1]
    assert lar_i6.rodar("backport-voltar", "bluez").returncode == 2


@_na_casa
def test_a_construcao_que_pede_revisao_sai_com_o_porque(lar_i6):
    lar_i6.receita("true", rc=10, ultima="a casa precisa revisar os patches: hefesto-0001 não aplica")
    feito = lar_i6.rodar("backport-construir", "bluez")
    assert feito.returncode == 10
    assert feito.stdout.strip().splitlines()[-1].startswith("a casa precisa revisar os patches")
    assert not (lar_i6.cache / "backports" / "bluez" / "novo").exists()


@_na_casa
def test_o_atalho_na_entrega_nao_se_copia(lar_i6, tmp_path):
    segredo = tmp_path / "segredo"
    segredo.write_text("de outro dono\n")
    lar_i6.receita(f'ln -s "{segredo}" "$1/bluez_5.89-0ubuntu0.1~hefesto24.04.7_amd64.deb";'
                ' cd "$1" && sha256sum *.deb > SHA256SUMS')
    feito = lar_i6.rodar("backport-construir", "bluez")
    assert feito.returncode == 2
    assert not (lar_i6.cache / "backports" / "bluez" / "novo").exists()


@_na_casa
def test_o_pacote_de_fora_da_casa_nao_se_instala(lar_i6):
    lar_i6.receita('cd "$1" && echo x > bluez_5.89-1ubuntu1_amd64.deb && sha256sum *.deb > SHA256SUMS')
    assert lar_i6.rodar("backport-construir", "bluez").returncode == 0
    feito = lar_i6.rodar("backport-instalar", "bluez")
    assert feito.returncode == 2 and "não são da casa" in feito.stderr
    assert not any(linha.startswith("apt-get") for linha in lar_i6.lidas())


@_na_casa
def test_o_pacote_da_casa_de_outro_fonte_nao_se_instala(lar_i6):
    lar_i6.instalados.write_text(lar_i6.instalados.read_text() + "sudo\tii \t1.9.15p5-3ubuntu5\n")
    lar_i6.receita('cd "$1" && echo "Source: sudo" > sudo_1.9.99~hefesto24.04.7_amd64.deb'
                ' && echo bluez > bluez_5.89-0ubuntu0.1~hefesto24.04.7_amd64.deb'
                ' && sha256sum *.deb > SHA256SUMS')
    assert lar_i6.rodar("backport-construir", "bluez").returncode == 0
    feito = lar_i6.rodar("backport-instalar", "bluez")
    assert feito.returncode == 2 and "vem do fonte sudo, não do de bluez" in feito.stderr
    assert not any(linha.startswith("apt-get") for linha in lar_i6.lidas())


@_na_casa
def test_a_entrega_que_e_atalho_nao_se_le(lar_i6, tmp_path):
    fora = tmp_path / "fora"
    fora.mkdir()
    (fora / "bluez_5.89-0ubuntu0.1~hefesto24.04.7_amd64.deb").write_text("Source: bluez\n")
    lar_i6.receita(f'cd "{fora}" && sha256sum *.deb > SHA256SUMS'
                f' && rmdir "$1" && ln -s "{fora}" "$1"')
    feito = lar_i6.rodar("backport-construir", "bluez")
    assert feito.returncode == 2 and "não é uma pasta da caixa" in feito.stderr
    assert not (lar_i6.cache / "backports" / "bluez" / "novo").exists()


@_na_casa
def test_a_soma_trocada_depois_da_construcao_nao_se_instala(lar_i6):
    lar_i6.receita(ENTREGA_BOA)
    assert lar_i6.rodar("backport-construir", "bluez").returncode == 0
    alvo = (lar_i6.cache / "backports" / "bluez" / "novo"
            / "bluez_5.89-0ubuntu0.1~hefesto24.04.7_amd64.deb")
    alvo.write_text("trocado\n")
    feito = lar_i6.rodar("backport-instalar", "bluez")
    assert feito.returncode == 2 and "não confere" in feito.stderr


@_na_casa
def test_receitas_que_outro_escreve_e_peca_fora_da_lista_se_recusam(lar_i6):
    lar_i6.receita(ENTREGA_BOA)
    (lar_i6.receitas / "scripts").chmod(0o777)
    feito = lar_i6.rodar("backport-construir", "bluez")
    assert feito.returncode == 2 and "receitas" in feito.stderr
    (lar_i6.receitas / "scripts").chmod(0o755)
    for args in (("backport-construir", "kernel"), ("backport-instalar",),
                 ("backport-voltar", "bluez", "x"), ("backport-construir", "../bluez")):
        assert lar_i6.rodar(*args).returncode == 2
    assert lar_i6.lidas() == []


def _versoes_com(monkeypatch, instalados, respostas):
    monkeypatch.setattr(pa, "_instalados", lambda *pacotes: {
        p: v for p, v in instalados.items() if p in pacotes})
    monkeypatch.setattr(pa, "_ler", lambda url: respostas[url].encode())


@_na_casa
def test_o_bluetooth_diz_a_curta_a_completa_e_a_serie_nova(monkeypatch):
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
    assert pa.versoes_do_bluetooth(True).existe is False


@_na_casa
def test_o_som_sobe_na_serie_e_a_serie_nova_pede_revisao(monkeypatch, tmp_path):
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


@_na_casa
def test_o_portal_compara_pela_ordem_do_debian(monkeypatch):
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


@_na_casa
def test_as_tres_pecas_da_casa_pedem_os_verbos_do_ajudante(monkeypatch):
    pedidos = []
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
def gdk(tmp_path, monkeypatch):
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


@_na_casa
def test_o_gameinput_sobe_pelo_pino_e_volta(gdk, monkeypatch):
    casa, dados = gdk
    baixados = []

    def baixar(url, destino, passo, sha256=""):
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


@_na_casa
def test_o_gameinput_trocado_no_caminho_nao_se_instala(gdk, monkeypatch, tmp_path):
    casa, _dados = gdk
    nova = tmp_path / "cache" / "gdk" / "nova"
    nova.mkdir(parents=True)
    (nova / "xgameruntime.dll").write_bytes(b"MZ trocada")
    (nova / "gameinput.dll").write_bytes(b"MZ trocado")
    with pytest.raises(at.EtapaFalhouError, match="não é o do pino"):
        pa._instalar_a_gdk(at.Passo(), {})
    assert (casa / "x86_64-windows" / "xgameruntime.dll").read_bytes() == b"MZ velha"


@_na_casa
def test_a_conferencia_leva_a_completa_e_o_porque_da_revisao():
    def versoes(_rede):
        return at.Versoes("1.6.11", "1.6.11", completa="PipeWire 1.6.11-0~hefesto24.04.1",
                          revisar="pipewire 1.8.0 é série nova: a casa precisa revisar os patches")

    peca = at.Peca("som", "Som", "PipeWire", "No próximo início da sessão", versoes)
    item = at.conferir(rede=True, lista=[peca])["pecas"][0]
    assert item["estado"] == at.REVISAR and item["completa"].startswith("PipeWire 1.6.11")
    assert item["dica"].endswith("a casa precisa revisar os patches")


INSTALL_I6 = _texto(RAIZ / "install.sh")


RECEITA_BZ = _texto(RAIZ / "scripts" / "construir_bluez_backport.sh")


ALVO_BZ = "5.89-0ubuntu0.1~hefesto24.04.7"


def _fn(fonte, nome):
    inicio = fonte.index(f"{nome}() {{\n")
    return fonte[inicio:fonte.index("\n}\n", inicio) + 3]


def _sh(tmp_path, script, **dubles: str):
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    for nome, corpo in dubles.items():
        _gravar(bin_ / nome, f"#!/bin/sh\n{corpo}\n")
        (bin_ / nome).chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}"}
    return subprocess.run(["bash", "-c", script], env=env, capture_output=True, text=True,
                          timeout=30, check=False)


@_na_casa
def test_a_simulacao_do_install_diz_o_que_o_bluez_tiraria(tmp_path):
    feito = _sh(tmp_path, _fn(INSTALL_I6, "_bz_o_que_sairia") + "_bz_o_que_sairia a.deb\n",
                **{"apt-get": 'echo "Inst libbluetooth3 [5.88] (5.89 /a.deb)";'
                              ' echo "Remv libbluetooth-dev [5.88]";'
                              ' echo "Remv pipewire-build-deps [1.0]"'})
    assert feito.returncode == 0
    assert feito.stdout.split() == ["libbluetooth-dev", "pipewire-build-deps"]


@_na_casa
def test_o_install_leva_junto_o_pacote_da_entrega_que_a_maquina_tem(tmp_path):
    sums = tmp_path / "SHA256SUMS"
    sums.write_text("".join(f"0  {p}_{ALVO_BZ}_amd64.deb\n" for p in (
        "libbluetooth3", "bluez", "bluez-cups", "libbluetooth-dev", "bluez-hcidump")))
    feito = _sh(tmp_path, _fn(INSTALL_I6, "_bz_outros_instalados")
                + f'_bz_outros_instalados "{sums}" "{ALVO_BZ}" amd64\n',
                **{"dpkg-query": 'case "$3" in libbluetooth-dev|bluez) printf "ii ";; esac'})
    assert feito.returncode == 0
    assert feito.stdout.split() == ["libbluetooth-dev"]


@_na_casa
def test_a_receita_do_bluez_entrega_todos_os_binarios_do_fonte(tmp_path):
    obra, saida = tmp_path / "obra", tmp_path / "saida"
    obra.mkdir()
    for pacote in ("libbluetooth3", "bluez", "bluez-cups", "libbluetooth-dev", "bluez-obexd"):
        _gravar(obra / f"{pacote}_{ALVO_BZ}_amd64.deb", pacote)
    script = (f'OBRA="{obra}"; SAIDA="{saida}"; ALVO="{ALVO_BZ}"; ARCH=amd64; PATCHES=""\n'
              'morra() { echo "$2" >&2; exit 1; }; diga() { :; }; origem() { :; }\n'
              + _fn(RECEITA_BZ, "debs_alvo") + _fn(RECEITA_BZ, "entregar") + "entregar\n")
    feito = _sh(tmp_path, script, **{"dpkg-deb": "exit 0"})
    assert feito.returncode == 0
    somas = _texto(saida / "SHA256SUMS")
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


def _by_param(actions):
    return {a.param: a for a in actions}


class TestMaquinaVirgem:
    def test_poe_o_autosuspend_e_o_quirk_do_cabo(self):
        plano = _by_param(kc.plan_cmdline(CMDLINE_VIRGEM))
        auto = plano[kc.AUTOSUSPEND_PARAM]
        assert (auto.op, auto.token, auto.owner) == (
            kc.OP_ADD, "usbcore.autosuspend=-1", kc.OWNER_HEFESTO)
        quirk = plano[kc.QUIRKS_PARAM]
        assert (quirk.op, quirk.token, quirk.owner) == (
            kc.OP_ADD, TOKEN_DO_HEFESTO, kc.OWNER_HEFESTO)

    def test_com_bateria_o_quirk_do_cabo_segue(self):
        plano = _by_param(kc.plan_cmdline(CMDLINE_VIRGEM, com_bateria=True))
        assert plano[kc.AUTOSUSPEND_PARAM].op == kc.OP_PULA
        assert plano[kc.QUIRKS_PARAM].token == TOKEN_DO_HEFESTO

    def test_simulacao_deixa_um_token_so(self):
        tokens = kc.parse_cmdline(CMDLINE_VIRGEM)
        final = kc.apply_plan(tokens, kc.plan_tokens(tokens))
        assert kc.tokens_for_param(final, kc.QUIRKS_PARAM) == [TOKEN_DO_HEFESTO]
        assert "usbcore.autosuspend=-1" in final


class TestAuroraJaProve:
    def test_autosuspend_de_terceiro_fica(self):
        auto = _by_param(kc.plan_cmdline(CMDLINE_AURORA))[kc.AUTOSUSPEND_PARAM]
        assert auto.op == kc.OP_NONE
        assert auto.owner == kc.OWNER_TERCEIRO
        assert auto.remove_tokens == ()

    def test_o_quirk_ja_posto_fica(self):
        quirk = _by_param(kc.plan_cmdline(CMDLINE_AURORA))[kc.QUIRKS_PARAM]
        assert (quirk.op, quirk.owner, quirk.token) == (
            kc.OP_NONE, kc.OWNER_TERCEIRO, TOKEN_DO_HEFESTO)


class TestOQuirkDoCaboEntra:
    def test_o_terceiro_fica_no_mesmo_token(self):
        quirk = _by_param(kc.plan_cmdline("quiet usbcore.quirks=0bda:8153:k"))[kc.QUIRKS_PARAM]
        assert quirk.op == kc.OP_REPLACE
        assert quirk.owner == kc.OWNER_COMPARTILHADO
        assert quirk.token == "usbcore.quirks=0bda:8153:k,054c:0ce6:gn"

    def test_dois_tokens_viram_um(self):
        tokens = ["usbcore.quirks=0bda:8153:k", "usbcore.quirks=054c:0df2:gn"]
        tira, poe = kc.plano_do_quirk(tokens)
        assert tira == tokens
        assert poe == ["usbcore.quirks=0bda:8153:k,054c:0df2:gn,054c:0ce6:gn"]

    def test_ja_posto_nao_toca(self):
        for tokens in ([TOKEN_DO_HEFESTO],
                       ["usbcore.quirks=0bda:8153:k,054c:0df2:gn,054c:0ce6:gn"]):
            assert kc.plano_do_quirk(tokens) == ([], [])
            assert _by_param(kc.plan_tokens(tokens))[kc.QUIRKS_PARAM].op == kc.OP_NONE

    def test_a_flag_diferente_do_par_vira_a_nossa(self):
        tira, poe = kc.plano_do_quirk(["usbcore.quirks=054c:0ce6:g"])
        assert tira == ["usbcore.quirks=054c:0ce6:g"]
        assert poe == [TOKEN_DO_HEFESTO]

    def test_o_plano_nunca_reintroduz_banidos(self):
        for cmdline in (CMDLINE_VIRGEM, CMDLINE_AURORA, "usbcore.quirks=0bda:8153:k"):
            assert kc.forbidden_reintroductions(kc.plan_cmdline(cmdline)) == []
        poe = kc.CmdlineAction(kc.QUIRKS_PARAM, kc.OP_ADD, "usbcore.quirks=054c:0ce6:k")
        assert kc.forbidden_reintroductions([poe])

    def test_o_sysfs_ganha_o_que_falta_e_guarda_o_terceiro(self):
        assert kc.sysfs_com_o_hefesto("") == "054c:0ce6:gn"
        assert kc.sysfs_com_o_hefesto("0bda:8153:k") == "0bda:8153:k,054c:0ce6:gn"
        assert kc.sysfs_com_o_hefesto("054c:0df2:gn") == "054c:0df2:gn,054c:0ce6:gn"
        assert kc.sysfs_com_o_hefesto("054c:0ce6:g") == "054c:0ce6:gn"
        assert kc.sysfs_com_o_hefesto("0bda:8153:k,054c:0df2:gn,054c:0ce6:gn") is None


class TestAutosuspendDivergente:
    def test_valor_diferente_e_substituido(self):
        plano = _by_param(kc.plan_cmdline("quiet usbcore.autosuspend=2"))
        auto = plano[kc.AUTOSUSPEND_PARAM]
        assert auto.op == kc.OP_REPLACE
        assert auto.remove_tokens == ("usbcore.autosuspend=2",)
        assert auto.token == "usbcore.autosuspend=-1"
        assert auto.owner == kc.OWNER_HEFESTO


class TestUninstallStrip:
    def test_strip_de_token_compartilhado_preserva_terceiro(self):
        token = "usbcore.quirks=0bda:8153:k,054c:0ce6:gn"
        restante, mudou = kc.strip_quirks_token(token)
        assert mudou
        assert restante == "usbcore.quirks=0bda:8153:k"

    def test_strip_de_token_so_nosso_deleta_inteiro(self):
        for token in ("usbcore.quirks=054c:0ce6:gn", TOKEN_DO_HEFESTO):
            restante, mudou = kc.strip_quirks_token(token)
            assert mudou
            assert restante is None

    def test_strip_nao_toca_entrada_alterada_por_terceiro(self):
        restante, mudou = kc.strip_quirks_token("usbcore.quirks=054c:0ce6:xyz")
        assert not mudou
        assert restante == "usbcore.quirks=054c:0ce6:xyz"

    def test_a_devolucao_tira_so_o_nosso(self):
        tokens = ["quiet", "usbcore.quirks=0bda:8153:k,054c:0ce6:gn"]
        assert kc.plano_de_devolucao(tokens, "", kc.OWNER_COMPARTILHADO) == [
            ("del", tokens[1]), ("add", "usbcore.quirks=0bda:8153:k")]
        assert kc.plano_de_devolucao(tokens, "", kc.OWNER_TERCEIRO) == []


class TestRegistroDeDono:
    def test_chaves_do_estado_local(self):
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
def arquivo(tmp_path):
    caminho = caminho_da_maquina()
    assert tmp_path in caminho.parents
    return caminho


def _documento(arquivo):
    return dict(json.loads(_texto(arquivo)))


def test_o_mapa_vai_ao_disco_e_volta_igual(arquivo):
    assert gravar_maquina({"mapa": MAPA_DO_USUARIO}) is True

    lido = carregar_maquina().mapa

    assert [face.nome for face in lido.faces] == ["Frente", "Traseira", "Hub"]
    assert lido.faces[2].portas == ["9", "10", "11", "12", "13", "14", "15"]
    assert lido.portas["15a"].caminho == "3-1.1.4"
    assert lido.portas["15a"].filha_de == "15"
    assert _documento(arquivo)["mapa"]["portas"]["15a"] == {
        "filha_de": "15",
        "nos": ["3-1.1-port4"],
    }


def test_quem_nunca_desenhou_nao_carrega_mapa_nenhum_no_arquivo(arquivo):
    assert gravar_maquina({"mesa": {"altura_da_antena": "acima"}}) is True

    documento = _documento(arquivo)

    assert "mapa" not in documento
    assert carregar_maquina().mapa.faces == []


def test_o_codigo_antigo_preserva_o_mapa(arquivo, monkeypatch):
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
    assert "mapa" in documento
    assert documento["mapa"] == antes
    assert documento["mesa"]["linha_de_visada"] == "livre"


def test_documento_da_v1_continua_sendo_lido(arquivo):
    _gravar(arquivo, json.dumps(
            {
                "version": 1,
                "mesa": {"altura_da_antena": "acima", "linha_de_visada": "livre"},
            }
        ))

    lido = carregar_maquina()

    assert lido.mesa.altura_da_antena == "acima"
    assert MAQUINA_SCHEMA_VERSION == 1
    assert lido.mapa.faces == []


def test_mapa_corrompido_nao_leva_a_mesa_junto(arquivo):
    _gravar(arquivo, json.dumps(
            {
                "version": 1,
                "mesa": {"altura_da_antena": "abaixo"},
                "mapa": {"portas": {"15a": {"caminho": "um caminho torto"}}},
            }
        ))

    lido = carregar_maquina()

    assert lido.mesa.altura_da_antena == "abaixo"
    assert lido.mapa.portas == {}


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


def _com_o_campo(numero, **campos: Any):
    documento = json.loads(json.dumps({"version": 1, "mapa": _QUINZE}))
    documento["mapa"]["portas"][numero].update(campos)
    documento["mesa"] = {"altura_da_antena": "acima"}
    return documento


def test_o_campo_desconhecido_numa_entrada_nao_leva_o_mapa_junto(arquivo):
    _gravar(arquivo, json.dumps(_com_o_campo("3", campo_do_futuro=1)))

    lido = carregar_maquina()

    assert len(lido.mapa.portas) == 15
    assert [f.nome for f in lido.mapa.faces] == ["Frente", "Traseira", "Hub"]
    assert lido.mapa.portas["3"].caminho == "9-3"
    assert lido.mesa.altura_da_antena == "acima"


def test_o_nome_comprido_demais_perde_so_o_nome(arquivo):
    _gravar(arquivo, json.dumps(_com_o_campo("3", nome="x" * 200)))

    lido = carregar_maquina()

    assert len(lido.mapa.portas) == 15
    assert lido.mapa.portas["3"].caminho == "9-3"
    assert getattr(lido.mapa.portas["3"], "nome", None) is None


def test_a_gravacao_de_um_campo_novo_nao_apaga_o_mapa_do_disco(arquivo):
    _gravar(arquivo, json.dumps(_com_o_campo("3", campo_do_futuro=1)))

    resultado = modulo.gravar_maquina_com_descartes({"mesa": {"linha_de_visada": "livre"}})

    assert resultado.gravou
    documento = _documento(arquivo)
    assert len(documento["mapa"]["portas"]) == 15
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
def test_caminho_que_nao_e_do_kernel_nao_entra(caminho):
    with pytest.raises(ValidationError):
        MaquinaConfig.model_validate(
            {"version": 1, "mapa": {"portas": {"1": {"caminho": caminho}}}}
        )


@pytest.mark.parametrize("numero", ["", "1234", "15ab", "15A", "9 ", "a"])
def test_numero_de_entrada_torto_nao_entra(numero):
    with pytest.raises(ValidationError):
        MaquinaConfig.model_validate(
            {"version": 1, "mapa": {"portas": {numero: {"caminho": "1-3"}}}}
        )


def test_o_teto_de_faces_e_de_entradas_vale():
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


def test_o_esquema_nao_aceita_campo_que_ninguem_conhece():
    with pytest.raises(ValidationError):
        MaquinaConfig.model_validate(
            {
                "version": 1,
                "mapa": {"portas": {"1": {"caminho": "1-3", "painel": "frente"}}},
            }
        )


def test_o_modulo_nao_resolve_o_config_dir_no_topo(tmp_path):
    assert tmp_path in modulo.caminho_da_maquina().parents


def _escreve(directory, nome, dados):
    caminho = directory / f"{nome}.json"
    _gravar(caminho, json.dumps(dados, ensure_ascii=False, indent=2) + "\n")
    return caminho


def _le(caminho):
    return json.loads(_texto(caminho))


def test_preset_de_jogo_sem_modo_recebe_o_modo_jogo(tmp_path):
    fps = _escreve(tmp_path, "fps", {"name": "FPS", "priority": 60, "mode": None})

    migrados = loader.migrate_modo_jogo_nos_presets(dest_dir=tmp_path)

    assert "fps.json" in migrados
    modo = _le(fps)["mode"]
    assert isinstance(modo, dict) and modo.get("kind") == "gamepad"


def test_modo_escolhido_pelo_usuario_nao_e_sobrescrito(tmp_path):
    escolha = {"kind": "native"}
    fps = _escreve(tmp_path, "fps", {"name": "FPS", "priority": 60, "mode": dict(escolha)})

    loader.migrate_modo_jogo_nos_presets(dest_dir=tmp_path)

    assert _le(fps)["mode"] == escolha


def test_o_ramo_do_coop_local_esta_aposentado_e_relata(tmp_path):
    import structlog.testing

    coop = _escreve(tmp_path, "coop_local", {"name": "Co-op local", "priority": 45,
                                             "mode": {"kind": "gamepad"}})

    with structlog.testing.capture_logs() as registros:
        loader.migrate_modo_jogo_nos_presets(dest_dir=tmp_path)

    assert _le(coop)["priority"] == 45
    assert [
        r for r in registros
        if r.get("event") == "migracao_aposentada_sem_asset"
        and r.get("arquivo") == "coop_local.json"
    ]


def test_prioridade_ajustada_pelo_usuario_e_preservada(tmp_path):
    coop = _escreve(tmp_path, "coop_local", {"name": "Co-op local", "priority": 92,
                                             "mode": {"kind": "gamepad"}})

    loader.migrate_modo_jogo_nos_presets(dest_dir=tmp_path)

    assert _le(coop)["priority"] == 92


def test_migracao_e_one_shot(tmp_path):
    fps = _escreve(tmp_path, "fps", {"name": "FPS", "priority": 60, "mode": None})
    assert loader.migrate_modo_jogo_nos_presets(dest_dir=tmp_path) != []

    dados = _le(fps)
    dados["mode"] = {"kind": "desktop"}
    _escreve(tmp_path, "fps", dados)

    assert loader.migrate_modo_jogo_nos_presets(dest_dir=tmp_path) == []
    assert _le(fps)["mode"] == {"kind": "desktop"}


def test_perfil_ausente_nao_e_criado(tmp_path):
    loader.migrate_modo_jogo_nos_presets(dest_dir=tmp_path)
    assert not (tmp_path / "fps.json").exists()


def test_arquivo_corrompido_nao_derruba_a_migracao(tmp_path):
    _gravar(tmp_path / "acao.json", "{ isto não é json")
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
    def __init__(self, raiz):
        self.sys = raiz / "sys" / "class" / "input"
        self.devices = raiz / "sys" / "devices"
        self.dev = raiz / "dev" / "input"
        self.sys.mkdir(parents=True)
        self.devices.mkdir(parents=True)
        self.dev.mkdir(parents=True)
        self.autorizados = raiz / "autorizados"
        self.autorizados.write_text(CHAVE + " 30,31\n", encoding="ascii")
        self.autorizados.chmod(0o644)

    def no(self, evento, *, nome=NOME_I10, fisico=FISICO, vendor="1234",
           product="abcd", teclas=TECLAS_DE_TECLADO, uinput=False):
        casa = self.devices / ("virtual/input" if uinput else "pci0000:00/usb1") / evento
        dentro = casa / "device"
        (dentro / "id").mkdir(parents=True)
        (dentro / "capabilities").mkdir()
        _gravar(dentro / "name", nome + "\n")
        _gravar(dentro / "phys", fisico + "\n")
        _gravar(dentro / "id" / "vendor", vendor + "\n")
        _gravar(dentro / "id" / "product", product + "\n")
        _gravar(dentro / "capabilities" / "key", teclas + "\n")
        (casa / "dev").write_text("0:0\n", encoding="ascii")
        (self.sys / evento).symlink_to(casa)
        caminho = self.dev / evento
        caminho.write_bytes(f"o nó {evento}".encode())
        caminho.chmod(0o600)
        return str(caminho)

    def ops(self):
        ops = hb.FsAclOps(dev_input_root=str(self.dev), sys_class_input=str(self.sys))
        ops._e_char_device = staticmethod(lambda _modo: True)
        return ops

    def broker(self):
        def char(caminho):
            os.stat(caminho)
            return SimpleNamespace(st_mode=stat.S_IFCHR | 0o600, st_rdev=os.makedev(0, 0))

        def validar(no, chave):
            motivo: str | None = hb.motivo_de_recusar_o_acionador(
                no, chave, dev_input_root=str(self.dev), sys_class_input=str(self.sys),
                stat_fn=char, lstat_fn=lambda c: os.lstat(c))
            return motivo

        return hb.BrokerState(allowed_uid=UID, ops=self.ops(), validator_acionador=validar,
                              dev_input_root=str(self.dev), sys_class_input=str(self.sys),
                              acionadores_path=str(self.autorizados),
                              log=lambda *_a, **_k: None, sleep_fn=lambda _s: None)


def _pedir(broker, no, chave):
    pedido = json.dumps({"cmd": "open", "node": no, "acionador": chave}).encode()
    resposta, fd = broker.handle_line(1, UID, pedido)
    return dict(resposta), fd


def test_a_chave_do_broker_e_a_que_o_daemon_declara(tmp_path):
    mesa = _Mesa(tmp_path)
    for n, (nome, fisico, vendor) in enumerate((
            (NOME_I10, FISICO, "1234"), ("Teclado sem físico", "", "0x46d"), ("", "", ""))):
        mesa.no(f"event{n}", nome=nome, fisico=fisico, vendor=vendor)
    for aparelho in maquina.aparelhos_de_entrada(mesa.sys):
        assert hb.chave_do_acionador_no_sys(str(mesa.sys / aparelho.evento)) == aparelho.chave


def test_o_broker_serve_so_o_no_do_aparelho_declarado(tmp_path):
    mesa = _Mesa(tmp_path)
    declarado = mesa.no("event3")
    outro = mesa.no("event5", nome="Teclado da casa", fisico="usb-0000:00:14.0-1/input0")
    broker = mesa.broker()

    resposta, fd = _pedir(broker, declarado, CHAVE)
    assert resposta["ok"] and resposta["state"] == "acionador"
    assert fd is not None
    try:
        assert stat.S_ISSOCK(os.fstat(fd).st_mode)
        assert fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDWR
    finally:
        os.close(fd)
        broker.soltar_os_retransmissores()

    resposta, fd = _pedir(broker, outro, CHAVE)
    assert fd is None
    assert resposta["error"] == "reject_nao_e_o_aparelho_declarado"

    for no in (declarado, outro):
        assert stat.S_IMODE(os.stat(no).st_mode) == 0o600
        assert "system.posix_acl_access" not in os.listxattr(no)


@pytest.mark.parametrize(("como", "erro"), [
    ({"teclas": TECLAS_DE_CONTROLE}, "reject_controle_de_jogo"),
    ({"vendor": "054c"}, "reject_controle_de_jogo"),
    ({"uinput": True}, "reject_controle_de_jogo"),
    ({"teclas": "0"}, "reject_controle_de_jogo"),
])
def test_o_broker_recusa_controle_dualsense_uinput_e_no_sem_tecla(tmp_path, como, erro):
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
def test_o_broker_recusa_o_pedido_torto(tmp_path, pedido):
    mesa = _Mesa(tmp_path)
    no = mesa.no("event3")
    completo = {"node": no, "acionador": CHAVE, **pedido}

    resposta, fd = _pedir(mesa.broker(), completo["node"], completo["acionador"])

    assert fd is None and resposta["error"] == "reject_bad_path"


def test_o_no_que_troca_de_aparelho_entre_validar_e_abrir_sai_velho(tmp_path):
    mesa = _Mesa(tmp_path)
    no = mesa.no("event3")
    _gravar(mesa.sys / "event3" / "device" / "name", "Outro teclado\n")

    with pytest.raises(hb.StaleNodeError):
        mesa.ops().open_acionador(no, "event3", CHAVE)


def test_o_cliente_pede_o_acionador_pela_chave(monkeypatch):
    pedidos = []
    leitura, escrita = os.pipe()
    os.close(escrita)

    def responder(_self, pedido):
        pedidos.append(pedido)
        return {"ok": True, "cmd": "open", "state": "acionador"}, [leitura]

    monkeypatch.setattr(HidrawBrokerClient, "_request_with_fds", responder)
    fd, _motivo = HidrawBrokerClient("/nao/existe.sock").abrir_acionador("/dev/input/event3", CHAVE)

    assert fd == leitura
    os.close(leitura)
    assert pedidos == [{"cmd": "open", "node": "/dev/input/event3", "acionador": CHAVE}]


def _recusar(caminho, *_: Any, **__: Any):
    raise PermissionError(13, "Permission denied", caminho)


class _Dispositivo:
    def __init__(self, fd, caminho):
        self.fd, self.path = fd, caminho
        self.fechado = False

    def read_one(self):
        return None

    def close(self):
        self.fechado = True
        os.close(self.fd)


@pytest.fixture
def sem_permissao(tmp_path, monkeypatch):
    mesa = _Mesa(tmp_path)
    mesa.no("event3")
    monkeypatch.setattr(maquina, "RAIZ_DAS_ENTRADAS", str(mesa.sys))
    monkeypatch.setattr(evdev, "InputDevice", _recusar)
    cena: dict[str, Any] = {"mesa": mesa, "pedidos": [], "serve": True, "abertos": []}

    def broker(no, chave):
        cena["pedidos"].append((no, chave))
        return os.open(os.devnull, os.O_RDONLY) if cena["serve"] else None

    def embrulhar(fd, caminho):
        dispositivo = _Dispositivo(fd, caminho)
        cena["abertos"].append(dispositivo)
        return dispositivo

    monkeypatch.setattr(maquina, "_pedir_o_acionador_ao_broker", broker)
    monkeypatch.setattr(maquina, "_aparelho_retransmitido", embrulhar)
    return cena


def test_o_no_que_o_sistema_recusa_se_pede_ao_broker_pela_chave(sem_permissao):
    dispositivo = maquina.abrir_o_aparelho_de_entrada("event3")

    assert sem_permissao["pedidos"] == [("/dev/input/event3", CHAVE)]
    assert dispositivo is sem_permissao["abertos"][0]
    assert dispositivo.path == "/dev/input/event3"
    dispositivo.close()


def test_sem_o_broker_a_recusa_diz_a_frase_do_dono(sem_permissao):
    sem_permissao["serve"] = False
    with pytest.raises(maquina.SemPermissaoDeLerError) as erro:
        maquina.abrir_o_aparelho_de_entrada("event3")
    assert str(erro.value) == maquina.FRASE_SEM_PERMISSAO_DE_LER
    assert erro.value.filename == "/dev/input/event3"


def test_o_broker_fora_do_ar_nao_levanta_nem_espera():
    assert maquina._pedir_o_acionador_ao_broker("/dev/input/event3", CHAVE)[0] is None


def test_a_ponte_le_o_declarado_pelo_broker_e_a_retirada_o_fecha(sem_permissao):
    declarados = dict(maquina.MaquinaConfig.model_validate({"acionadores": {CHAVE: {
        "controle": CONTROLE, "teclas": {"28": "cross"}}}}).acionadores)
    ponte = gp.PonteDosAcionadores(raiz=sem_permissao["mesa"].sys, relogio=lambda: 0.0)

    ponte.andar(declarados, lambda: False)
    assert sem_permissao["pedidos"] == [("/dev/input/event3", CHAVE)]
    (dispositivo,) = sem_permissao["abertos"]
    assert not dispositivo.fechado

    ponte.andar({}, lambda: False)
    assert dispositivo.fechado


def test_o_recusado_nao_se_pede_ao_broker_a_cada_procura(sem_permissao):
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
    assert 1 < pedidos <= 7 + hora / gp.REPEDIR_O_RECUSADO_ATE_S
    assert all(p == ("/dev/input/event3", CHAVE) for p in sem_permissao["pedidos"])

    mesa = sem_permissao["mesa"]
    (mesa.sys / "event3").unlink()
    mesa.no("event7")
    ponte.andar(declarados, lambda: False)
    assert sem_permissao["pedidos"][pedidos:] == [("/dev/input/event7", CHAVE)]
    ponte.parar()


def test_a_frase_manda_ao_doctor_e_a_grupo_nenhum():
    frase = maquina.FRASE_SEM_PERMISSAO_DE_LER
    assert "doctor" in frase
    assert "grupo" not in frase and "usermod" not in frase and "sudo" not in frase


def _declaracao():
    return dict(maquina.MaquinaConfig.model_validate({"acionadores": {CHAVE: {
        "nome": NOME_I10, "controle": CONTROLE, "teclas": {"28": "cross"}}}}).acionadores)


def test_sem_declaracao_o_doctor_da_info_e_nao_abre_nada(tmp_path):
    mesa = _Mesa(tmp_path)
    mesa.no("event5", nome="Teclado da casa")

    def abrir(evento):
        raise AssertionError(f"sem declaração, abriu {evento}")

    linha = system_check.permissao_de_ler_a_entrada(raiz=str(mesa.sys), abrir=abrir, declarados={})

    assert linha == ("[INFO]", system_check.LINHA_SEM_ACIONADOR_DECLARADO)
    assert cmd_doctor._gravidade_das_linhas([linha]) == 0


def test_o_doctor_sem_declaracao_no_disco_sai_com_zero():
    assert cmd_doctor._print_bloco_entrada() == 0


def test_o_declarado_que_recusa_da_warn_com_o_que_conferir(tmp_path):
    mesa = _Mesa(tmp_path)
    mesa.no("event3")
    mesa.no("event5", nome="Teclado da casa")
    abertos = []

    def abrir(evento):
        abertos.append(evento)
        raise maquina.SemPermissaoDeLerError(13, maquina.FRASE_SEM_PERMISSAO_DE_LER, evento)

    tag, mensagem = system_check.permissao_de_ler_a_entrada(
        raiz=str(mesa.sys), abrir=abrir, declarados=_declaracao())

    assert tag == "[WARN]"
    assert NOME_I10 in mensagem and system_check.LINHA_ACIONADOR_RECUSADO in mensagem
    assert "doctor" not in mensagem
    assert abertos == ["event3"]
    assert cmd_doctor._gravidade_das_linhas([(tag, mensagem)]) > 0


def test_o_declarado_que_abre_da_ok_e_fecha_na_hora(tmp_path):
    mesa = _Mesa(tmp_path)
    mesa.no("event3")
    fechados = []

    def abrir(_evento):
        return SimpleNamespace(close=lambda: fechados.append(True))

    linha = system_check.permissao_de_ler_a_entrada(
        raiz=str(mesa.sys), abrir=abrir, declarados=_declaracao())

    assert linha == ("[ OK ]", system_check.LINHA_LE_A_ENTRADA)
    assert fechados == [True]


def test_o_declarado_fora_da_porta_da_info(tmp_path):
    mesa = _Mesa(tmp_path)
    mesa.no("event5", nome="Teclado da casa")

    linha = system_check.permissao_de_ler_a_entrada(
        raiz=str(mesa.sys), abrir=_recusar, declarados=_declaracao())

    assert linha == ("[INFO]", system_check.LINHA_ACIONADOR_FORA)


ESPERA_S = troca.ESPERA_SEM_JOGO_S


GRAVA_AS_ESCOLHAS = '"--format=${FORMAT:-native}" "$@"'


def _git(pasta, *args: str):
    return subprocess.run(
        ["git", "-C", str(pasta), *args], capture_output=True, text=True, check=True,
    ).stdout.strip()


def _a_linha_do_install(trecho):
    return next(linha for linha in _texto(RAIZ / "install.sh").splitlines() if trecho in linha)


class Tempo:
    def __init__(self):
        self.agora = 0.0

    def __call__(self):
        return self.agora

    def dormir(self, segundos):
        self.agora += segundos


class Casa:
    def __init__(self, base, chave):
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
        _gravar(instalador, "#!/bin/bash\n"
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
            f"{_a_linha_do_install(GRAVA_AS_ESCOLHAS)}\n")
        instalador.chmod(0o755)
        self.commitar("install.sh")
        self.clone = base / "clone"
        subprocess.run(["git", "clone", "-q", "-b", "dev", str(self.autor), str(self.clone)],
                       check=True, capture_output=True)

    def commitar(self, caminho):
        _git(self.autor, "add", caminho)
        _git(self.autor, "commit", "-q", "-m", f"muda {caminho}")
        return _git(self.autor, "rev-parse", "HEAD")

    def publicar(self, caminho):
        arquivo = self.autor / caminho
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        _gravar(arquivo, f"{caminho}\n")
        return self.commitar(caminho)

    def avancar(self, caminho="scripts/novo.sh"):
        alvo = self.publicar(caminho)
        _git(self.clone, "fetch", "-q", "origin", "dev")
        return alvo

    def anotar(self, *linhas: str):
        _gravar(self.nota, "".join(f"{linha}\n" for linha in linhas))

    def install_a_mao_em_curso(self):
        self.dorme.touch()
        processo = subprocess.Popen([self.clone / "install.sh"], cwd=self.clone,
                                    start_new_session=True)
        marca = Path(os.environ["XDG_RUNTIME_DIR"]) / "hefesto-dualsense4unix" / va.MARCA_DO_INSTALL
        for _ in range(250):
            if marca.exists() and self.neto.exists():
                return processo
            time.sleep(0.02)
        raise AssertionError("o install de mentira não anotou o PID")

    def instalar_a_mao(self, *flags: str):
        subprocess.run([self.clone / "install.sh", *flags], check=True, cwd=self.clone)

    @property
    def nota(self):
        return state_dir(ensure=True) / va.ANOTACAO_DO_INSTALL

    def rodadas(self):
        return _texto(self.livro).splitlines() if self.livro.exists() else []

    def chamadas_do_sudo(self):
        if not self.livro_do_sudo.exists():
            return []
        return _texto(self.livro_do_sudo).splitlines()


def _sudo_de_mentira(casa, bin_, *, aceita):
    bin_.mkdir(exist_ok=True)
    binario = bin_ / "sudo"
    _gravar(binario, "#!/bin/bash\n"
        f'printf \'%s\\n\' "$*" >> {casa.livro_do_sudo}\n'
        f'case "$*" in {aceita}) exit 0 ;; esac\n'
        "exit 1\n")
    binario.chmod(0o755)


@pytest.fixture
def casa(tmp_path, monkeypatch):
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


def _sem_jogo():
    return False


def _rodar_a_vigia(casa, jogo_aberto=_sem_jogo, tempo=None, prazo_s=None):
    tempo = tempo or Tempo()
    assert va.esperar_e_instalar(
        casa.clone, jogo_aberto=jogo_aberto, relogio=tempo, dormir=tempo.dormir, prazo_s=prazo_s,
    ) == 0
    return tempo


def _fechar_a_janela(casa, alvo):
    pedidos = []

    def _instalar(_raiz):
        _rodar_a_vigia(casa)

    avancou = va.aplicar(casa.clone, alvo, jogo_aberto=_sem_jogo, disparar=pedidos.append,
                         instalar=_instalar)
    assert pedidos == []
    return avancou


def test_a_faixa_que_pede_install_roda_uma_vez_so_e_a_nota_sai(casa):
    alvo = casa.avancar()
    assert _fechar_a_janela(casa, alvo)
    assert _git(casa.clone, "rev-parse", "HEAD") == alvo
    assert casa.rodadas() == ["--yes"]
    assert not casa.nota.exists()
    _rodar_a_vigia(casa)
    assert casa.rodadas() == ["--yes"]


def test_duas_vigias_ao_mesmo_tempo_rodam_o_install_uma_vez_so(casa):
    casa.anotar("a..b")
    trava = va._a_trava_do_install()
    assert trava is not None
    try:
        _rodar_a_vigia(casa)
    finally:
        os.close(trava)
    assert casa.rodadas() == []
    assert casa.nota.exists()


def test_o_jogo_aberto_espera_e_o_install_roda_depois_de_fechado_de_vez(casa):
    casa.anotar("a..b")
    tempo = Tempo()
    fecha_em = 60.0
    quando = []

    def _rodar(raiz):
        quando.append(tempo.agora)
        return va._rodar_o_install(raiz)

    assert va.esperar_e_instalar(
        casa.clone, jogo_aberto=lambda: tempo.agora < fecha_em, rodar=_rodar, relogio=tempo,
        dormir=tempo.dormir,
    ) == 0
    assert len(quando) == 1 and quando[0] >= fecha_em + ESPERA_S
    assert casa.rodadas() == ["--yes"]


def test_o_jogo_que_nao_fecha_nao_roda_e_a_faixa_fica_sem_motivo(casa):
    casa.anotar("a..b")
    _rodar_a_vigia(casa, jogo_aberto=lambda: True, prazo_s=120.0)
    assert casa.rodadas() == []
    assert _texto(casa.nota) == "a..b\n"
    assert va.pendencia_do_install() is None


def test_a_pergunta_do_jogo_se_repete_na_hora_de_rodar(casa):
    casa.anotar("a..b")
    tempo = Tempo()
    perguntas_depois_da_espera = []

    def _jogo_que_abre_na_ultima_hora():
        if tempo.agora < ESPERA_S:
            return False
        perguntas_depois_da_espera.append(tempo.agora)
        return len(perguntas_depois_da_espera) > 1

    _rodar_a_vigia(casa, jogo_aberto=_jogo_que_abre_na_ultima_hora, tempo=tempo, prazo_s=30.0)
    assert perguntas_depois_da_espera[:2] == [ESPERA_S, ESPERA_S]
    assert casa.rodadas() == []


def test_o_jogo_da_ultima_hora_recomeca_a_espera_e_o_install_roda_depois(casa):
    casa.anotar("a..b")
    tempo = Tempo()
    respostas = iter([False] * int(ESPERA_S / troca.PASSO_DA_VIGIA_S + 1) + [True])

    _rodar_a_vigia(casa, jogo_aberto=lambda: next(respostas, False), tempo=tempo)
    assert casa.rodadas() == ["--yes"]
    assert tempo.agora >= 2 * ESPERA_S


@pytest.mark.parametrize("gesto", ["voo", "suja", "ramo", "parado"])
def test_a_guarda_fechada_nao_roda_e_a_faixa_fica(casa, gesto):
    casa.anotar("a..b")
    if gesto == "voo":
        _git(casa.clone, "worktree", "add", "-q", "-b", "voo/um-conjunto",
             str(casa.base / "voo" / "um-conjunto"), "dev")
        _gravar(casa.clone / ".git" / va.MARCA_DE_VOO, "um-conjunto\n")
    elif gesto == "suja":
        _gravar(casa.clone / "README.md", "trabalho\n")
    elif gesto == "ramo":
        _git(casa.clone, "checkout", "-q", "-b", "trabalho")
    else:
        lembrar_o_parar(True)
    _rodar_a_vigia(casa)
    assert casa.rodadas() == []
    assert _texto(casa.nota) == "a..b\n"
    assert va.pendencia_do_install() is None


def test_a_falha_deixa_a_nota_com_o_motivo_e_a_faixa(casa):
    casa.quebra.touch()
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    assert _texto(casa.nota) == "a..b\nmotivo: o install saiu com o código 7\n"
    linha = va.pendencia_do_install()
    assert linha is not None and linha[0] == "[WARN]"
    assert "o install saiu com o código 7" in linha[1]


def test_o_install_que_nao_abre_deixa_o_motivo(casa):
    _git(casa.clone, "rm", "-q", "install.sh")
    _git(casa.clone, "commit", "-q", "-m", "sem o instalador")
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    assert "o install não abriu" in _texto(casa.nota)


def _o_neto_morreu(casa):
    neto = int(_texto(casa.neto))
    for _ in range(100):
        if not Path(f"/proc/{neto}").exists():
            return
        time.sleep(0.02)
    raise AssertionError("o neto do install passou do teto")


def test_o_install_que_passa_do_teto_morre_com_os_filhos_e_deixa_o_motivo(casa, monkeypatch):
    casa.dorme.touch()
    casa.anotar("a..b")
    monkeypatch.setattr(va, "TETO_DO_INSTALL_S", 0.4)
    monkeypatch.setattr(va, "FOLGA_DO_FIM_DO_INSTALL_S", 3.0)
    _rodar_a_vigia(casa)
    assert "passou de" in _texto(casa.nota)
    _o_neto_morreu(casa)
    assert casa.fim.exists()


def test_o_install_que_ignora_o_sigterm_morre_no_fim_da_folga(casa, monkeypatch):
    casa.dorme.touch()
    casa.teimoso.touch()
    casa.anotar("a..b")
    monkeypatch.setattr(va, "TETO_DO_INSTALL_S", 0.4)
    monkeypatch.setattr(va, "FOLGA_DO_FIM_DO_INSTALL_S", 0.4)
    _rodar_a_vigia(casa)
    assert "passou de" in _texto(casa.nota)
    _o_neto_morreu(casa)


def test_sem_autorizacao_a_parte_do_usuario_roda_e_a_do_sistema_fica_pendente(casa, tmp_path):
    _sudo_de_mentira(casa, tmp_path / "bin", aceita="nunca")
    casa.pulou.touch()
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    assert casa.rodadas() == ["--yes"]
    assert casa.chamadas_do_sudo() == []
    assert _texto(casa.nota) == f"a..b\nmotivo: {va.SEM_AUTORIZACAO}\n"
    linha = va.pendencia_do_install()
    assert linha is not None and va.SEM_AUTORIZACAO in linha[1]


def test_o_install_que_falhou_diz_o_erro_real_mesmo_sem_autorizacao(casa, tmp_path):
    _sudo_de_mentira(casa, tmp_path / "bin", aceita="nunca")
    casa.pulou.touch()
    casa.quebra.touch()
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    texto = _texto(casa.nota)
    assert texto == "a..b\nmotivo: o install saiu com o código 7\n"
    assert va.SEM_AUTORIZACAO not in texto


def test_o_install_sem_passo_de_root_pulado_nao_deixa_nota_sem_autorizacao(casa, tmp_path):
    _sudo_de_mentira(casa, tmp_path / "bin", aceita="nunca")
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    assert casa.rodadas() == ["--yes"]
    assert not casa.nota.exists()
    assert va.pendencia_do_install() is None


def test_o_pulo_de_um_install_antigo_nao_vale_para_o_install_de_agora(casa):
    velho = state_dir(ensure=True) / va.PULOS_DE_ROOT_DO_INSTALL
    _gravar(velho, "sudo recusado — passo de ontem\n")
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    assert not casa.nota.exists()


def _o_install_de_verdade(corpo, home, *, ensaio=False):
    fonte = _texto(RAIZ / "install.sh")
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


def _os_pulos(home):
    return home / "estado" / "hefesto-dualsense4unix" / va.PULOS_DE_ROOT_DO_INSTALL


@pytest.mark.parametrize("aviso", [
    "sudo recusado — passo do portal da casa pulado (re-execute ./install.sh)",
    "sudo ausente — não consigo instalar pacote",
    "sudo indisponível/recusado — a economia de energia do Wi-Fi NÃO foi desligada; re-execute:",
    "sem o comando sudo: config do BlueZ e modprobe.d do btusb NÃO aplicados",
])
def test_o_install_grava_cada_passo_de_root_que_pulou(tmp_path, aviso):
    _o_install_de_verdade(f'warn "{aviso}"\nwarn "um aviso qualquer"', tmp_path)
    assert _texto(_os_pulos(tmp_path)) == f"{aviso}\n"


def test_o_install_que_nao_pulou_nada_nao_deixa_o_arquivo(tmp_path):
    _o_install_de_verdade('warn "o apt não leu a fonte — rode: sudo apt update"', tmp_path)
    assert not _os_pulos(tmp_path).exists()


def test_o_install_sem_pulo_apaga_o_arquivo_do_install_anterior(tmp_path):
    _os_pulos(tmp_path).parent.mkdir(parents=True)
    _gravar(_os_pulos(tmp_path), "sudo recusado — passo de ontem\n")
    _o_install_de_verdade('warn "um aviso qualquer"', tmp_path)
    assert not _os_pulos(tmp_path).exists()


def test_o_install_que_pulou_troca_o_arquivo_do_install_anterior(tmp_path):
    _os_pulos(tmp_path).parent.mkdir(parents=True)
    _gravar(_os_pulos(tmp_path), "sudo recusado — passo de ontem\n")
    _o_install_de_verdade('warn "sudo recusado — passo de hoje"', tmp_path)
    assert _texto(_os_pulos(tmp_path)) == "sudo recusado — passo de hoje\n"


def test_o_ensaio_nao_escreve_o_arquivo_dos_pulos(tmp_path):
    _o_install_de_verdade('warn "sudo recusado — passo pulado"', tmp_path, ensaio=True)
    assert not (tmp_path / "estado").exists()


@pytest.mark.parametrize("aviso", [
    "sudo recusado — o modo desempenho pulado (re-execute ./install.sh --desempenho)",
    "sem root agora — a tabela de conectores da BIOS não foi lida (re-execute ./install.sh)",
])
def test_o_aviso_de_cada_porta_de_root_vira_pulo_gravado(tmp_path, aviso):
    _o_install_de_verdade(f'warn "{aviso}"', tmp_path)
    assert _texto(_os_pulos(tmp_path)) == f"{aviso}\n"


TRES_PASSOS = ('SECONDS=0\nstep "1/11" "verificando"\nSECONDS=3\nstep "2/11" "o Python"\n'
               'SECONDS=40\n_anotar_o_tempo_do_passo "[doctor] conferência final"\n'
               'SECONDS=45\n_fechar_o_tempo_dos_passos\nstep "11d" "depois do fim"\n')


def _o_tempo(home):
    return home / "estado" / "hefesto-dualsense4unix" / "install-tempo-por-passo.tsv"


def _os_passos_medidos(home):
    return [(int(s), passo) for s, passo in (
        linha.split("\t") for linha in _texto(_o_tempo(home)).splitlines())]


def test_o_install_grava_quanto_tempo_cada_passo_levou_sem_mudar_a_saida(tmp_path):
    saida = _o_install_de_verdade(TRES_PASSOS, tmp_path)
    medidos = _os_passos_medidos(tmp_path)
    assert [p for _, p in medidos] == [
        "[1/11] verificando", "[2/11] o Python", "[doctor] conferência final"]
    assert all(abs(s - e) <= 1 for (s, _), e in zip(medidos, (3, 37, 5), strict=True))
    assert saida == "\n[1/11] verificando\n\n[2/11] o Python\n\n[11d] depois do fim\n"


def test_o_install_novo_troca_a_medida_do_anterior(tmp_path):
    _o_tempo(tmp_path).parent.mkdir(parents=True)
    _gravar(_o_tempo(tmp_path), "999\t[3f-bis] de ontem\n")
    _o_install_de_verdade('step "1/11" "hoje"\n_fechar_o_tempo_dos_passos', tmp_path)
    assert [p for _, p in _os_passos_medidos(tmp_path)] == ["[1/11] hoje"]


def test_o_ensaio_nao_grava_a_medida(tmp_path):
    _o_install_de_verdade(TRES_PASSOS, tmp_path, ensaio=True)
    assert not (tmp_path / "estado").exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="o root escreve no arquivo sem permissão")
@pytest.mark.parametrize("quebra", ["estado-e-arquivo", "trava-no-meio"])
def test_o_estado_que_nao_se_escreve_nao_derruba_o_install(tmp_path, quebra):
    if quebra == "estado-e-arquivo":
        _gravar(tmp_path / "estado", "")
    passos = TRES_PASSOS.replace(
        'SECONDS=3\n', 'SECONDS=3\nchmod a-w "${_TEMPO_DOS_PASSOS}"\n' if quebra == "trava-no-meio" else 'SECONDS=3\n')
    saida = _o_install_de_verdade(f"exec 2>&1\nset -euo pipefail\n{passos}echo seguiu", tmp_path)
    assert saida == "\n[1/11] verificando\n\n[2/11] o Python\n\n[11d] depois do fim\nseguiu\n"


@pytest.mark.skipif(os.geteuid() == 0, reason="o root escreve no arquivo sem permissão")
@pytest.mark.parametrize("quebra", ["pasta-sem-escrita", "trava-no-meio"])
def test_o_pulo_que_nao_se_escreve_nao_suja_a_tela(tmp_path, quebra):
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


def test_todo_fim_do_install_fecha_a_medida_do_ultimo_passo():
    fonte = _texto(RAIZ / "install.sh")
    finais = [i for i in range(len(fonte)) if fonte.startswith(" Hefesto - DualSense4Unix instalado", i)]
    assert len(finais) == 2
    for fim in finais:
        trecho = fonte[fonte.rindex("exit 0", 0, fim):fim]
        assert "_fechar_o_tempo_dos_passos" in trecho
    doctor = fonte.index('if [[ "${RUN_DOCTOR}" -eq 1 ]]; then')
    assert fonte[doctor:fonte.index("\n", fonte.index("\n", doctor) + 1)].endswith(
        '_anotar_o_tempo_do_passo "[doctor] conferência final"')


@pytest.mark.skipif(os.geteuid() == 0, reason="o install de root sai antes de pedir sudo")
def test_o_askpass_do_sudo_conf_vale_sem_a_variavel(casa, tmp_path):
    _sudo_de_mentira(casa, tmp_path / "bin", aceita="'-A -v'")
    fonte = _texto(RAIZ / "install.sh")
    inicio = fonte.index("acquire_sudo() {")
    fim = fonte.index("_cleanup_sudo_keepalive() {", inicio)
    roteiro = ("DRY_RUN=0\n_NEEDS_SUDO=1\n_start_sudo_keepalive() { echo KEEPALIVE; }\n"
               "warn() { echo \"AVISO $*\"; }\n"
               f"{fonte[inicio:fim]}\nacquire_sudo\n")
    ambiente = {"PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"}
    feito = subprocess.run(["bash", "-c", roteiro], env=ambiente, capture_output=True, text=True,
                           timeout=20, check=True, stdin=subprocess.DEVNULL)
    assert feito.stdout.strip() == "KEEPALIVE"
    assert casa.chamadas_do_sudo() == ["-n true", "-A -v"]


def test_o_install_nunca_leva_sudo_na_frente_nem_recebe_senha(casa):
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    assert casa.rodadas() == ["--yes"]
    assert casa.chamadas_do_sudo() == []
    fonte = _texto(RAIZ / "src/hefesto_dualsense4unix/app/actions/versao_ao_abrir.py")
    assert '"-S"' not in fonte


def test_o_install_nao_herda_o_interpretador_da_janela(casa, monkeypatch):
    monkeypatch.setenv("VIRTUAL_ENV", "/um/venv")
    monkeypatch.setenv("PATH", f"{casa.base / 'bin'}:/um/venv/bin:{os.environ['PATH']}")
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    virtual, _, caminho = _texto(casa.ambiente).partition("|")
    assert virtual == ""
    assert "/um/venv/bin" not in caminho.split(":")


def test_a_saida_do_install_fica_no_registro_do_state(casa, tmp_path):
    casa.anotar("a..b")
    _rodar_a_vigia(casa)
    registro = state_dir() / va.REGISTRO_DO_INSTALL
    assert "a saída do install" in _texto(registro)
    assert state_dir().is_relative_to(tmp_path)


def test_a_faixa_nova_tenta_de_novo_e_o_motivo_velho_nao_fica(casa):
    casa.quebra.touch()
    assert _fechar_a_janela(casa, casa.avancar())
    assert "motivo:" in _texto(casa.nota)
    casa.quebra.unlink()
    assert _fechar_a_janela(casa, casa.avancar("scripts/outro.sh"))
    assert casa.rodadas() == ["--yes", "--yes"]
    assert not casa.nota.exists()


def test_a_faixa_nova_que_nao_chegou_a_rodar_nao_fica_presa_no_motivo_velho(casa):
    casa.anotar("a..b", f"motivo: {va.SEM_AUTORIZACAO}")
    alvo = casa.avancar()
    assert va.aplicar(casa.clone, alvo, jogo_aberto=_sem_jogo, disparar=lambda _i: None,
                      instalar=lambda _r: None)
    assert va.pendencia_do_install() is None
    assert "motivo:" not in _texto(casa.nota)
    soltos = []
    assert va.retomar_o_install(casa.clone, instalar=soltos.append)
    assert soltos == [casa.clone]


def test_a_vigia_que_acha_o_motivo_velho_deixa_um_motivo_so(casa):
    casa.anotar("a..b", "motivo: o install saiu com o código 7")
    casa.quebra.touch()
    _rodar_a_vigia(casa)
    assert _texto(casa.nota).splitlines() == ["a..b", "motivo: o install saiu com o código 7"]


def test_a_nota_vazia_nao_e_fila(casa):
    _gravar(casa.nota, "")
    soltos = []
    assert not va.retomar_o_install(casa.clone, instalar=soltos.append)
    _rodar_a_vigia(casa)
    assert soltos == [] and casa.rodadas() == []


def test_o_install_do_fecho_repete_as_escolhas_do_ultimo_install(casa):
    casa.instalar_a_mao("--yes", "--keep-steam-input", "--no-systemd")
    assert _fechar_a_janela(casa, casa.avancar())
    assert casa.rodadas()[-1] == "--yes --format=native --keep-steam-input --no-systemd"
    assert _fechar_a_janela(casa, casa.avancar("scripts/outro.sh"))
    assert casa.rodadas()[-1] == casa.rodadas()[-2]


def test_o_install_que_quebra_nao_troca_as_escolhas(casa):
    casa.instalar_a_mao("--keep-steam-input")
    casa.quebra.touch()
    with pytest.raises(subprocess.CalledProcessError):
        casa.instalar_a_mao("--no-udev")
    casa.quebra.unlink()
    assert _fechar_a_janela(casa, casa.avancar())
    assert casa.rodadas()[-1] == "--yes --format=native --keep-steam-input"


def test_a_janela_que_voltou_nao_fecha_no_install_e_o_proximo_fecho_retoma(casa, monkeypatch):
    casa.anotar("a..b")
    monkeypatch.setattr(recarga, "janelas_abertas", lambda: [4242])
    _rodar_a_vigia(casa)
    assert casa.rodadas() == []
    assert _texto(casa.nota) == "a..b\n"
    monkeypatch.setattr(recarga, "janelas_abertas", list)
    soltos = []
    assert va.retomar_o_install(casa.clone, instalar=soltos.append)
    _rodar_a_vigia(casa)
    assert casa.rodadas() == ["--yes"]


def test_o_install_a_mao_em_curso_nao_ganha_um_segundo_nem_o_avanco_da_arvore(casa):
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


def test_a_segunda_falha_guarda_as_duas_faixas_e_um_motivo_so(casa):
    casa.quebra.touch()
    assert _fechar_a_janela(casa, casa.avancar())
    assert _fechar_a_janela(casa, casa.avancar("scripts/outro.sh"))
    linhas = _texto(casa.nota).splitlines()
    assert len(linhas) == 3
    assert [linha.startswith("motivo:") for linha in linhas] == [False, False, True]


def test_com_install_em_curso_a_janela_nao_avanca(casa):
    alvo = casa.avancar()
    topo = _git(casa.clone, "rev-parse", "HEAD")
    trava = va._a_trava_do_install()
    assert trava is not None
    try:
        assert not _fechar_a_janela(casa, alvo)
    finally:
        os.close(trava)
    assert _git(casa.clone, "rev-parse", "HEAD") == topo


def test_a_nota_sem_motivo_volta_no_fecho_da_janela(casa):
    casa.anotar("a..b")
    pedidos = []
    assert va.retomar_o_install(casa.clone, instalar=pedidos.append)
    assert pedidos == [casa.clone]


def test_a_nota_com_motivo_nao_volta_a_cada_fecho(casa):
    casa.anotar("a..b", "motivo: o install saiu com o código 7")
    pedidos = []
    assert not va.retomar_o_install(casa.clone, instalar=pedidos.append)
    assert pedidos == []


def test_sem_nota_ou_com_a_guarda_fechada_o_fecho_nao_solta_nada(casa):
    pedidos = []
    assert not va.retomar_o_install(casa.clone, instalar=pedidos.append)
    casa.anotar("a..b")
    _gravar(casa.clone / "README.md", "trabalho\n")
    assert not va.retomar_o_install(casa.clone, instalar=pedidos.append)
    assert pedidos == []


def _o_fim_da_janela(casa, monkeypatch, alvo):
    fins = []
    abertos = []

    def _abrir(argv, **_k: Any):
        abertos.append(argv[-1])

    monkeypatch.setattr(va.atexit, "register", fins.append)
    monkeypatch.setattr(va, "_a_suite_esta_rodando", lambda: False)
    monkeypatch.setattr(va, "baixar", lambda _r, **_k: alvo)
    monkeypatch.setattr(va, "_sobe_sozinha", lambda _r: True)
    monkeypatch.setattr(troca, "_jogo_aberto", _sem_jogo)
    monkeypatch.setattr(fora, "abrir", _abrir)
    fio = va.baixar_ao_abrir(casa.clone)
    assert fio is not None
    fio.join(10)
    fins[0]()
    return abertos


def test_a_janela_que_fecha_sem_baixada_retoma_a_nota(casa, monkeypatch):
    casa.anotar("a..b")
    assert _o_fim_da_janela(casa, monkeypatch, None) == [str(casa.clone)]


def test_a_janela_que_avanca_solta_o_install_uma_vez_so(casa, monkeypatch):
    monkeypatch.setattr(prova, "ESPERA_DA_CARGA_S", 0)
    alvo = casa.avancar()
    assert _o_fim_da_janela(casa, monkeypatch, alvo) == [alvo, str(casa.clone)]


class _Abriu:
    def __init__(self):
        self.linhas: list[list[str]] = []

    def __call__(self, cmd, _env):
        self.linhas.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, "", "")


@pytest.mark.parametrize("herdaria", [None, "dentro do serviço hefesto-gui.service"])
def test_o_install_nasce_numa_unidade_propria_mesmo_com_a_janela_num_escopo_da_pessoa(
    casa, monkeypatch, herdaria,
):
    abriu = _Abriu()
    monkeypatch.setattr(
        fora, "contexto_atual",
        lambda: fora.Contexto(gerenciador=True, herdaria=herdaria, oom_do_gerenciador=None))

    def _abrir(argv, **kw: Any):
        return fora.abrir(argv, executar=abriu, **kw)

    va.soltar_o_install(casa.clone, abrir=_abrir)
    assert len(abriu.linhas) == 1
    linha = abriu.linhas[0]
    assert linha[0] == "systemd-run"
    assert any(a.startswith("--unit=app-hefesto-install_ao_fechar-") for a in linha)
    assert linha[linha.index("--") + 1:][1:] == [
        "-m", va.MODULO, va.PEDIDO_DO_INSTALL, str(casa.clone)]


def test_sem_gerenciador_o_install_nasce_em_sessao_propria(casa, monkeypatch):
    pedidos = []

    def _popen(_argv, **kw: Any):
        pedidos.append(kw)

    monkeypatch.setattr(
        fora, "contexto_atual",
        lambda: fora.Contexto(gerenciador=False, herdaria=None, oom_do_gerenciador=None))
    va.soltar_o_install(casa.clone, abrir=lambda argv, **kw: fora.abrir(argv, popen=_popen, **kw))
    assert [p["start_new_session"] for p in pedidos] == [True]


def test_a_suite_nunca_abre_o_install_de_verdade(casa, monkeypatch):
    def _explodir(*_a: Any, **_k: Any):
        raise AssertionError("a suíte abriu o install")

    monkeypatch.setattr(fora, "abrir", _explodir)
    va.soltar_o_install(casa.clone)


def test_a_linha_de_comando_da_vigia_chega_a_quem_espera(tmp_path, monkeypatch):
    pedidos = []
    monkeypatch.setattr(va, "esperar_e_instalar", lambda raiz: pedidos.append(raiz) or 0)
    assert va.main([va.PEDIDO_DO_INSTALL, str(tmp_path)]) == 0
    assert pedidos == [tmp_path]
    assert va.main([]) == 2


def _doctor_so_com_o_install(monkeypatch):
    impressos = []

    async def _sem_daemon():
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


def test_o_doctor_diz_o_motivo_e_avisa(casa, monkeypatch):
    casa.anotar("a..b", f"motivo: {va.SEM_AUTORIZACAO}")
    impressos = _doctor_so_com_o_install(monkeypatch)
    with pytest.raises(typer.Exit) as saida:
        cmd_doctor.doctor_cmd()
    assert saida.value.exit_code == 1
    assert any(va.SEM_AUTORIZACAO in linha for linha in impressos)


def test_o_doctor_calado_sem_motivo(casa, monkeypatch):
    casa.anotar("a..b")
    impressos = _doctor_so_com_o_install(monkeypatch)
    with pytest.raises(typer.Exit) as saida:
        cmd_doctor.doctor_cmd()
    assert saida.value.exit_code == 0
    assert not any("versão nova" in linha for linha in impressos)


def _exame_so_com_o_install(monkeypatch):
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


def test_a_aba_sistema_diz_o_motivo_no_tema_do_servico(casa, monkeypatch):
    casa.anotar("a..b", f"motivo: {va.SEM_AUTORIZACAO}")
    linhas = _exame_so_com_o_install(monkeypatch)
    assert len(linhas) == 1
    selo, texto, tema = linhas[0]
    assert selo == "[WARN]" and tema == "serviço"
    assert va.SEM_AUTORIZACAO in texto


def test_a_linha_do_servico_diz_a_frase_curta_e_a_dica_o_motivo_e_o_gesto(casa, monkeypatch):
    casa.anotar("a..b", f"motivo: {va.SEM_AUTORIZACAO}")
    exame = a09_sistema._tela.exame(_exame_so_com_o_install(monkeypatch))
    monkeypatch.setattr(a09_sistema, "linha_do_gamepad_por_jogador", lambda _s: {})
    linhas = a09_sistema._so_o_que_a_tela_mostra(exame, [], None)["linhas"]
    linha = next(a for a in linhas if a["tema"] == "serviço")
    assert linha["cls"] == "aviso"
    assert linha["txt"] == "A versão nova não terminou de entrar"
    assert va.SEM_AUTORIZACAO in linha["dica"] and "install" in linha["dica"]


def test_a_aba_sistema_calada_sem_motivo(casa, monkeypatch):
    casa.anotar("a..b")
    assert _exame_so_com_o_install(monkeypatch) == []


ALVO = "/usr/local/lib/hefesto-dualsense4unix/atualizador-raiz"




@pytest.fixture
def trava_da_rede_i12(monkeypatch):
    pedidos = []

    def _resolver(host, *_a: object, **_k: object):
        pedidos.append(host)
        raise OSError(f"o teste foi à rede: {host}")

    monkeypatch.setattr(socket, "getaddrinfo", _resolver)
    yield pedidos
    assert not pedidos


def _peca_i12(diario, ident, *, de="1.0", para="1.0", falha_em="", reinstala=True, porque=""):
    def etapa(nome):
        def fazer(passo, _dados):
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


def _rodar_i12(lista, ids, reinstalar=()):
    at.conferir(rede=True, lista=lista)
    return at.rodar(ids, reinstalar=reinstalar, lista=lista, jogo_aberto=lambda: False,
                    reiniciar=lambda: True, reabrir=lambda: True, dormir=lambda _s: None)


@_i12
def test_a_peca_em_dia_marcada_reinstala_a_versao_de_agora():
    diario = []
    lista = [_peca_i12(diario, "em-dia"), _peca_i12(diario, "nova", para="1.1")]
    assert _rodar_i12(lista, ["nova"], ("em-dia",)) == 0
    assert diario == ["em-dia:baixar-de-novo", "em-dia:reinstalar", "em-dia:reaplicar",
                      "nova:baixar", "nova:instalar", "nova:aplicar"]
    linhas = {p["id"]: p for p in at.ler_o_andamento()["pecas"]}
    assert linhas["em-dia"]["fazer"] == at.REINSTALAR and linhas["nova"]["fazer"] == at.SUBIR
    assert (linhas["em-dia"]["de"], linhas["em-dia"]["para"]) == ("1.0", "1.0")
    assert linhas["em-dia"]["selo"] == at.PRONTA
    anteriores = at.ler_as_anteriores()
    assert "em-dia" not in anteriores
    assert anteriores["nova"]["anterior"] == "1.0"


@_i12
def test_a_reinstalacao_que_quebra_falha_sem_trocar_a_anterior_e_a_fila_segue():
    diario = []
    lista = [_peca_i12(diario, "a", falha_em="reinstalar"), _peca_i12(diario, "b")]
    at._gravar_json(at._estado() / at.ARQUIVO_DAS_ANTERIORES,
                    {"a": {"nome": "A", "agora": "1.0", "anterior": "0.9", "dados": {"x": 1}}})
    assert _rodar_i12(lista, [], ("a", "b")) == 1
    assert diario == ["a:baixar-de-novo", "a:reinstalar", "b:baixar-de-novo", "b:reinstalar",
                      "b:reaplicar"]
    linha = next(p for p in at.ler_o_andamento()["pecas"] if p["id"] == "a")
    assert linha["selo"] == at.FALHOU and linha["motivo"] == "a quebrou no reinstalar"
    assert at.ler_as_anteriores()["a"]["anterior"] == "0.9"


@_i12
def test_a_peca_em_dia_que_nao_se_reinstala_diz_por_que_e_sai_da_fila():
    diario = []
    lista = [_peca_i12(diario, "sem", reinstala=False),
             _peca_i12(diario, "fora", porque="a entrega não é a versão de agora"),
             _peca_i12(diario, "sim")]
    assert _rodar_i12(lista, [], ("sem", "fora", "sim")) == 0
    assert diario == ["sim:baixar-de-novo", "sim:reinstalar", "sim:reaplicar"]
    registro = _texto(at.caminho_do_registro())
    assert f"sem: não se reinstala ({at.NAO_SE_REINSTALA})" in registro
    assert "fora: não se reinstala (a entrega não é a versão de agora)" in registro
    assert [p["id"] for p in at.ler_o_andamento()["pecas"]] == ["sim"]


@_i12
def test_a_conferencia_nao_guarda_a_reinstalacao_e_a_tela_segue_igual():
    diario = []
    lista = [_peca_i12(diario, "em-dia"), _peca_i12(diario, "nova", para="1.1"),
             _peca_i12(diario, "fora", porque="a entrega não é a versão de agora")]
    escolha = at._config() / at.ARQUIVO_DA_ESCOLHA
    agora = at.conferir(rede=True, lista=lista)
    assert all(not {"reinstala", "motivo"} & set(item) for item in agora["pecas"])
    antes = {**agora, "pecas": [{**i, "reinstala": True, "motivo": "x"} for i in agora["pecas"]]}
    assert tela.html_do_mapa(antes) == tela.html_do_mapa(agora)
    assert tela.html_da_pergunta(antes, {}, jogo_aberto=False) == tela.html_da_pergunta(
        agora, {}, jogo_aberto=False)
    assert _rodar_i12(lista, ["nova"], ("fora", "em-dia")) == 0
    assert not escolha.exists()
    assert {p["id"]: p["fazer"] for p in at.ler_o_andamento()["pecas"]} == {
        "em-dia": at.REINSTALAR, "nova": at.SUBIR}


@_i12
def test_a_conferencia_nunca_pergunta_pela_reinstalacao():
    perguntas = []
    lista = [at.Peca(e, e, "dica", "todos", lambda _r, v=v: at.Versoes("1.0", v),
                     reinstalacao=at.Reinstalacao(por_que_nao=lambda _v: perguntas.append(1) or ""))
             for e, v in ((at.NOVA, "1.1"), (at.EM_DIA, "1.0"))]
    assert all(i["estado"] == i["id"] for i in at.conferir(rede=True, lista=lista)["pecas"])
    assert perguntas == []


@_i12
def test_a_peca_a_revisar_marcada_reinstala_a_de_agora_e_nunca_sobe():
    diario = []
    perguntas = []

    def _revisar(ident, porque):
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
    assert perguntas == []
    assert _rodar_i12(lista, [], ("sim", "sem")) == 0
    assert perguntas == ["sim", "sem"]
    assert diario == ["sim:baixar-de-novo", "sim:reinstalar", "sim:reaplicar"]
    linha = at.ler_o_andamento()["pecas"][0]
    assert (linha["id"], linha["fazer"], linha["de"], linha["para"]) == (
        "sim", at.REINSTALAR, "5.88", "5.88")


@_i12
def test_o_atualizar_leva_so_a_versao_nova_e_a_peca_em_dia_nunca_se_reinstala():
    diario = []
    lista = [_peca_i12(diario, "em-dia"), _peca_i12(diario, "nova", para="1.1"),
             _peca_i12(diario, "a-revisar", para="2.0")]
    itens = {i["id"]: i for i in at.conferir(rede=True, lista=lista)["pecas"]}
    assert itens["em-dia"]["estado"] == at.EM_DIA
    assert _rodar_i12(lista, ["em-dia", "nova"]) == 0
    assert diario == ["nova:baixar", "nova:instalar", "nova:aplicar"]
    assert [(p["id"], p["fazer"]) for p in at.ler_o_andamento()["pecas"]] == [("nova", at.SUBIR)]
    assert "em-dia: em_dia; o Atualizar não a reinstala" in _texto(at.caminho_do_registro())


@_i12
def test_a_linha_de_comando_reinstala_so_a_peca_pedida(monkeypatch):
    diario = []
    lista = [_peca_i12(diario, "a"), _peca_i12(diario, "b"), _peca_i12(diario, "nova", para="1.1")]
    recebido = {}
    with monkeypatch.context() as dentro:
        dentro.setattr(at, "rodar", lambda ids, **kw: recebido.update(kw, ids=ids) or 0)
        at.main(["--rodar", "nova", "--reinstalar", "a"])
    assert (recebido["ids"], recebido["reinstalar"]) == (["nova"], ["a"])
    assert _rodar_i12(lista, [], ("a",)) == 0
    assert diario == ["a:baixar-de-novo", "a:reinstalar", "a:reaplicar"]
    assert [(p["id"], p["fazer"]) for p in at.ler_o_andamento()["pecas"]] == [("a", at.REINSTALAR)]
    registro = _texto(at.caminho_do_registro())
    assert f"fila: a · {at.ROTULO_DE_REINSTALAR}" in registro
    assert f"a: 1.0 · {at.ROTULO_DA_REINSTALADA}" in registro
    assert f'<span class="mp-chip">{at.ROTULO_DA_REINSTALADA}</span>' in tela.html_do_andamento(
        at.ler_o_andamento(), rodando=False)


@_i12
def test_a_peca_preparada_so_conta_e_ganha_o_visto_depois_da_troca():
    diario = []
    vistos = []
    base = _peca_i12(diario, "py", para="1.1")
    depois = _peca_i12(diario, "outra", para="1.1")

    def olhar(passo, dados):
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
    assert (selo, feitas) == (at.PREPARADA, 0)
    assert "ok" not in re.findall(r'class="mp-l ([a-z-]*)"', corpo)
    assert f'<span class="mp-chip">{at.ROTULO_DA_PREPARADA}</span>' in corpo
    assert f"py: 1.0 -> 1.1 · {at.ROTULO_DA_PREPARADA}" in _texto(at.caminho_do_registro())
    linha = at.ler_o_andamento()["pecas"][0]
    assert linha["selo"] == at.PRONTA and at.ler_o_andamento()["total"]["feitas"] == 3
    parada = {**at.ler_o_andamento(), "fase": at.ANDANDO, "pid": -1}
    parada["pecas"][0]["selo"] = at.PREPARADA
    at._gravar_json(at._estado() / at.ARQUIVO_DO_ANDAMENTO, parada)
    assert at.ler_o_andamento()["pecas"][0]["selo"] == at.FILA


@_i12
def test_o_parar_com_a_peca_preparada_nunca_a_deu_por_feita(monkeypatch):
    diario = []
    base = _peca_i12(diario, "py", para="1.1")
    depois = _peca_i12(diario, "outra", para="1.1")
    gravados = []
    gravar = at._gravar_json

    def espiar(caminho, dado):
        if caminho.name == at.ARQUIVO_DO_ANDAMENTO and dado.get("pecas"):
            gravados.append((dado["pecas"][0]["selo"], dado["total"]["feitas"]))
        gravar(caminho, dado)

    def parar(_passo, _dados):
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
    assert all(s != at.PRONTA and f == 0 for s, f in gravados)
    fim = at.ler_o_andamento()
    assert (fim["pecas"][0]["selo"], fim["total"]["feitas"]) == (at.FILA, 0)
    corpo = tela.html_do_andamento(fim, rodando=False)
    assert "ok" not in re.findall(r'class="mp-l ([a-z-]*)"', corpo) and "0 de 3" in corpo
    assert "py: a fila parou antes da troca; fica como estava" in \
        _texto(at.caminho_do_registro())


def test_a_contagem_do_andamento_conta_as_mesmas_linhas_que_a_lista_mostra():
    def linha(ident, selo):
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
        assert len(mostradas) == andamento["total"]["de"]
        assert mostradas.count("ok") == andamento["total"]["feitas"]
        assert f'{andamento["total"]["feitas"]} de {len(mostradas)}' in corpo
        assert andamento["total"]["falhas"] == 1


def _regra():
    feito = subprocess.run(["bash", str(AJUDANTE), "regra-sudo", "fulana"], capture_output=True,
                           text=True, check=True, timeout=30)
    return {tuple(linha.strip().rstrip(", \\").split()[1:]) for linha in feito.stdout.splitlines()
            if linha.strip().startswith(ALVO)}


@_i12
def test_toda_reinstalacao_pede_ao_root_so_um_verbo_da_regra(monkeypatch):
    pedidos = []
    def _raiz(verbo, *args: str, **_k: object):
        pedidos.append((verbo, *args))
        return "reinstala: MangoHud-1.tar.gz"

    monkeypatch.setattr(pa, "_raiz", _raiz)
    pecas = {p.id: p for p in pa.registro()}
    assert all(p.reinstalacao is not None for p in pecas.values())
    for ident in ("bluetooth", "som", "portal", "nvidia", "kernel", "dkms", "sistema", "mangohud"):
        r = pecas[ident].reinstalacao
        assert r is not None
        if r.por_que_nao is not None:
            assert r.por_que_nao(at.Versoes("1", "1")) == ""
        for etapa in (r.baixar, r.instalar, r.aplicar):
            if etapa is not None:
                etapa(at.Passo(), {})
    regra = _regra()
    assert pedidos and all(p in regra for p in pedidos)
    novos = {p[0] for p in pedidos}
    assert {"apt-baixar-de-novo", "apt-reinstalar", "apt-consertar", "dkms-reinstalar",
            "mangohud-reinstalavel", "mangohud-reinstalar", "backport-reinstalavel",
            "backport-reinstalar"} <= novos


class LarI12(Lar):
    def __init__(self, base):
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
        self.duble("dpkg-deb", _DPKG_DEB)

    def instalar(self, *pacotes: tuple[str, str]):
        self.instalados.write_text("".join(f"{p}\tii \t{v}\n" for p, v in pacotes))

    def rodar(self, *args: str):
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


@pytest.fixture
def raiz(tmp_path):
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


@_i12
def test_o_nvidia_e_o_kernel_reinstalam_so_a_versao_instalada_com_o_apt_assinado(raiz):
    for args in (("apt-baixar-de-novo", "nvidia"), ("apt-reinstalar", "nvidia"),
                 ("apt-reinstalar", "kernel")):
        feito = raiz.rodar(*args)
        assert feito.returncode == 0
    apt = raiz.lidas("apt-get")
    assert len(apt) == 3
    assert all(o in linha for linha in apt for o in AUTENTICACAO)
    assert apt[0].endswith(" -d install --reinstall --no-install-recommends "
                           "libnvidia-gl-595=595.104.02-1pop1 nvidia-driver-595=595.104.02-1pop1")
    assert " -d " not in apt[1] and "nvidia-driver-595=595.104.02-1pop1" in apt[1]
    assert apt[2].endswith(" install --reinstall --no-install-recommends "
                           "linux-image-7.2.15-76070215-generic=7.2.15-76070215.2026 "
                           "linux-modules-7.2.15-76070215-generic=7.2.15-76070215.2026")
    assert "7.2.12" not in apt[2] and "linux-system76" not in apt[2]


@_i12
def test_o_kernel_de_nome_estranho_e_o_grupo_vazio_nao_reinstalam(raiz):
    raiz.duble("uname", "echo '7.2.15;rm'")
    feito = raiz.rodar("apt-reinstalar", "kernel")
    assert feito.returncode == 2 and "nome estranho" in feito.stderr
    raiz.instalar(("bluez", "5.88-0ubuntu0.1~hefesto24.04.6"))
    feito = raiz.rodar("apt-reinstalar", "nvidia")
    assert feito.returncode == 2 and "nada instalado" in feito.stderr
    assert raiz.lidas("apt-get") == []


@_i12
def test_os_verbos_da_reinstalacao_nao_aceitam_argumento_livre(raiz):
    for args in (("apt-reinstalar", "sistema"), ("apt-reinstalar", "tudo"),
                 ("apt-baixar-de-novo", "curl"), ("apt-reinstalar",),
                 ("apt-reinstalar", "nvidia", "x"),
                 ("apt-reinstalar", "nvidia=1.0"), ("apt-consertar", "x"),
                 ("dkms-reinstalar", "--force"), ("mangohud-reinstalar", "0.8.5"),
                 ("backport-reinstalar", "../bluez"), ("backport-reinstalar", "kernel"),
                 ("backport-reinstalavel",), ("backport-reinstalar", "bluez", "x")):
        assert raiz.rodar(*args).returncode == 2
    assert raiz.lidas() == []


@_i12
def test_os_pacotes_do_sistema_consertam_o_apt(raiz):
    feito = raiz.rodar("apt-consertar")
    assert feito.returncode == 0
    assert raiz.lidas("dpkg ") == ["dpkg --force-confdef --force-confold --configure -a"]
    apt = raiz.lidas("apt-get")
    assert len(apt) == 1 and apt[0].endswith(" --no-install-recommends -f install")
    assert all(o in apt[0] for o in AUTENTICACAO)


@_i12
def test_os_modulos_se_recompilam_mesmo_instalados(raiz):
    pasta = raiz.src / "hefesto-hid-playstation-1.0.0"
    pasta.mkdir()
    (pasta / "dkms.conf").write_text("PACKAGE_NAME=x\n")
    pasta.chmod(0o755)
    (pasta / "dkms.conf").chmod(0o644)
    (raiz.modulos / "7.2.15-76070215-generic" / "build").mkdir(parents=True)
    raiz.duble("depmod")
    raiz.duble("dkms", '[ "$1" = status ] && echo "hefesto-hid-playstation/1.0.0: installed";'
                       ' exit 0')
    assert raiz.rodar("dkms-refazer").returncode == 0
    assert raiz.lidas("dkms build") == [] and raiz.lidas("dkms install") == []
    feito = raiz.rodar("dkms-reinstalar")
    assert feito.returncode == 0
    k = "-m hefesto-hid-playstation -v 1.0.0 -k 7.2.15-76070215-generic"
    assert raiz.lidas("dkms build") == [f"dkms build --force {k}"]
    assert raiz.lidas("dkms install") == [f"dkms install --force {k}"]
    assert raiz.lidas("depmod") == []
    raiz.duble("dkms", '[ "$1" = build ] && exit 1; exit 0')
    feito = raiz.rodar("dkms-reinstalar")
    assert feito.returncode != 0
    assert len(raiz.lidas("dkms install")) == 1
    assert raiz.lidas("depmod") == ["depmod -a 7.2.15-76070215-generic"]


def _tar_do_mangohud(raiz, nome):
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


@_i12
def test_o_mangohud_reinstala_so_o_que_o_ajudante_instalou_sem_perder_a_anterior(raiz):
    for verbo in ("mangohud-reinstalavel", "mangohud-reinstalar"):
        feito = raiz.rodar(verbo)
        assert feito.returncode == 2 and "primeira subida" in feito.stderr
    velho = _tar_do_mangohud(raiz, "MangoHud-0.8.4.tar.gz").read_bytes()
    assert raiz.rodar("mangohud-instalar").returncode == 0
    novo = _tar_do_mangohud(raiz, "MangoHud-0.8.5.tar.gz").read_bytes()
    assert raiz.rodar("mangohud-instalar").returncode == 0
    _tar_do_mangohud(raiz, "MangoHud-0.8.6.tar.gz")
    pasta = raiz.cache / "mangohud"
    feito = raiz.rodar("mangohud-reinstalavel")
    assert feito.returncode == 0 and feito.stdout.strip() == "reinstala: MangoHud-0.8.5.tar.gz"
    feito = raiz.rodar("mangohud-reinstalar")
    assert feito.returncode == 0
    assert "MangoHud-0.8.5.tar.gz" in feito.stdout
    assert (pasta / "atual.tar.gz").read_bytes() == novo
    assert (pasta / "anterior.tar.gz").read_bytes() == velho
    assert len(raiz.lidas("ldconfig")) == 3 and not raiz.lidas("setup")
    assert (raiz.destino / "usr/lib/mangohud/lib64/libMangoHud.so").read_text() \
        == "MangoHud-0.8.5.tar.gz"
    assert len(raiz.lidas("curl")) == 2
    assert raiz.rodar("mangohud-voltar").returncode == 0
    assert (pasta / "atual.nome").read_text().strip() == "MangoHud-0.8.4.tar.gz"
    (pasta / "atual.nome").write_text("MangoHud-0.8.4;rm.tar.gz\n")
    feito = raiz.rodar("mangohud-reinstalar")
    assert feito.returncode == 2 and "estragado" in feito.stderr
    assert len(raiz.lidas("ldconfig")) == 4 and not raiz.lidas("setup")


DEBS_DA_CASA = ("bluez_5.88-0ubuntu0.1~hefesto24.04.6_amd64.deb",
                "libbluetooth3_5.88-0ubuntu0.1~hefesto24.04.6_amd64.deb",
                "bluez-hcidump_5.88-0ubuntu0.1~hefesto24.04.6_amd64.deb")


def _entrega(raiz, debs=DEBS_DA_CASA, fonte="bluez"):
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


@_i12
def test_o_backport_reinstala_so_a_entrega_que_o_ajudante_instalou(raiz):
    feito = raiz.rodar("backport-reinstalavel", "bluez")
    assert feito.returncode == 2 and "sem a entrega de bluez" in feito.stderr
    atual = _entrega(raiz)
    feito = raiz.rodar("backport-reinstalavel", "bluez")
    assert feito.returncode == 0
    assert raiz.lidas("apt-get") == []
    feito = raiz.rodar("backport-reinstalar", "bluez")
    assert feito.returncode == 0
    apt = raiz.lidas("apt-get")
    assert len(apt) == 1 and " install --reinstall --no-install-recommends " in apt[0]
    assert all(o in apt[0] for o in AUTENTICACAO)
    assert f"{atual}/bluez_5.88" in apt[0] and f"{atual}/libbluetooth3_5.88" in apt[0]
    assert "hcidump" not in apt[0]
    assert sorted(p.name for p in atual.iterdir()) == sorted([*DEBS_DA_CASA, "SHA256SUMS"])
    assert not (atual.parent / "anterior").exists()


@_i12
def test_a_entrega_de_outra_versao_nao_se_reinstala(raiz):
    _entrega(raiz)
    raiz.instalar(("bluez", "5.89-0ubuntu0.1~hefesto24.04.7"),
                  ("libbluetooth3", "5.88-0ubuntu0.1~hefesto24.04.6"))
    for verbo in ("backport-reinstalavel", "backport-reinstalar"):
        feito = raiz.rodar(verbo, "bluez")
        assert feito.returncode == 2 and "não é a versão de agora" in feito.stderr
    assert raiz.lidas("apt-get") == []


@_i12
@pytest.mark.parametrize(("estrago", "diz"), [
    ("soma", "não confere"), ("fonte", "não são da casa"), ("atalho", "sem a entrega"),
    ("dono", "sem a entrega")])
def test_a_entrega_estragada_nao_se_reinstala(raiz, tmp_path, estrago, diz):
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
    assert feito.returncode == 2 and diz in feito.stderr
    assert raiz.lidas("apt-get") == []


@_i12
def test_a_pergunta_ao_ajudante_diz_o_porque_sem_o_prefixo(monkeypatch, tmp_path):
    monkeypatch.setattr(pa, "AJUDANTE", tmp_path / "nao-existe")
    assert "rode o install" in pa._pergunta_da_raiz("backport-reinstalavel", "bluez")
    ajudante = tmp_path / "atualizador-raiz"
    _gravar(ajudante, "")
    monkeypatch.setattr(pa, "AJUDANTE", ajudante)
    monkeypatch.setattr(pa, "_comando", lambda argv, **_k: (
        2, "atualizador-raiz: sem a entrega de bluez que este ajudante instalou"))
    assert pa._pergunta_da_raiz("backport-reinstalavel", "bluez") == \
        "sem a entrega de bluez que este ajudante instalou"
    monkeypatch.setattr(pa, "_comando", lambda argv, **_k: (1, "sudo: a password is required"))
    assert "rode o install" in pa._pergunta_da_raiz("backport-reinstalavel", "bluez")


@_i12
def test_o_nome_que_a_limpeza_removeu_chega_ao_registro(monkeypatch, tmp_path):
    ajudante = tmp_path / "atualizador-raiz"
    _gravar(ajudante, "")
    monkeypatch.setattr(pa, "AJUDANTE", ajudante)

    def comando(_argv, *, linha=None, **_k: Any):
        linha("removido: libtrocada2\n")
        return 0, "removido: libtrocada2"

    monkeypatch.setattr(pa, "_comando", comando)
    pa._limpar(at.Passo(), {})
    assert "removido: libtrocada2" in _texto(at.caminho_do_registro())


@_i12
def test_o_python_reinstala_as_rodas_de_agora_numa_pasta_propria(monkeypatch):
    monkeypatch.setattr(pa, "_rodas_de_agora", lambda: {"evdev": "1.9.3", "pydantic": "2.12.0"})
    da_subida = pa._pasta_do_python() / "antes" / "evdev-1.9.2.whl"
    da_subida.parent.mkdir(parents=True)
    da_subida.write_text("a anterior da subida")
    pedidos = []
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
    assert da_subida.read_text() == "a anterior da subida"
    monkeypatch.setattr(pa, "_o_produto_sobe", lambda: "ImportError: evdev")
    with pytest.raises(at.EtapaFalhouError, match="não sobe depois da reinstalação"):
        r.instalar(at.Passo(), dados)


def _tar_do_proton(caminho, nome, conteudo):
    with tarfile.open(caminho, "w:gz") as tar:
        for arquivo, dado in (("proton", conteudo), ("version", b"1 GE\n")):
            info = tarfile.TarInfo(f"{nome}/{arquivo}")
            info.size, info.mode = len(dado), 0o755
            tar.addfile(info, io.BytesIO(dado))
    return hashlib.sha256(caminho.read_bytes()).hexdigest()


@pytest.fixture
def proton(tmp_path, monkeypatch):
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
    baixados = []

    def baixar(url, destino, _passo, _sha=""):
        baixados.append(url)
        destino.write_bytes(publicado.read_bytes())

    monkeypatch.setattr(pa, "_baixar", baixar)
    return compat / nome, publicado, baixados


@_i12
def test_o_proton_refaz_a_pasta_do_pino_que_vale(proton):
    pasta, _publicado, baixados = proton
    r = next(p for p in pa.registro() if p.id == "proton").reinstalacao
    assert r is not None and r.por_que_nao is not None and r.baixar and r.instalar
    assert r.por_que_nao(at.Versoes("11-12", "11-12")) == ""
    dados = r.baixar(at.Passo(), {}) or {}
    r.instalar(at.Passo(), dados)
    assert baixados == ["https://x/11-12.tar.gz"]
    assert (pasta / "proton").read_text() == "#!/bin/sh\necho bom\n"


@_i12
def test_o_proton_trocado_no_caminho_ou_com_a_steam_aberta_nao_se_refaz(proton, monkeypatch):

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


def _tar_do_umu(caminho):
    with tarfile.open(caminho, "w") as tar:
        info = tarfile.TarInfo("umu/umu-run")
        dado = b"#!/bin/sh\necho bom\n"
        info.size, info.mode = len(dado), 0o755
        tar.addfile(info, io.BytesIO(dado))
    return caminho


@_i12
def test_o_umu_reinstala_a_tag_do_disco_sem_apagar_a_anterior(lar, tmp_path, monkeypatch):
    for versao in ("1.4.3", "1.4.4"):
        dados = {"tar": str(_tar_do_umu(tmp_path / f"{versao}.tar")), "tag": versao}
        dados.update(pa._instalar_o_umu(at.Passo(), dados))
        pa._aplicar_o_umu(at.Passo(), dados)
    executavel = next((pa._pasta_do_umu() / "1.4.4").rglob("umu-run"))
    executavel.write_text("quebrado")
    zipapp = _tar_do_umu(tmp_path / "publicado.tar").read_bytes()
    nome = "umu-launcher-1.4.4-zipapp.tar"
    pedidas = []

    def ler(url):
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
    casa = lar / ".local" / "bin" / "umu-run"
    assert "1.4.4" in str(casa.resolve()) and casa.resolve().read_text() == "#!/bin/sh\necho bom\n"
    assert (pa._pasta_do_umu() / "1.4.3").is_dir()
    casa.unlink()
    casa.write_text("#!/bin/sh\n")
    assert "não é o do Hefesto" in r.por_que_nao(at.Versoes("1.4.4", "1.4.4"))


@_i12
def test_o_mangohud_so_reinstala_o_que_o_ajudante_guardou_na_versao_instalada(monkeypatch):
    r = next(p for p in pa.registro() if p.id == "mangohud").reinstalacao
    assert r is not None and r.por_que_nao is not None and r.baixar is None
    resposta = ("", "reinstala: MangoHud-v0.8.5.tar.gz")
    monkeypatch.setattr(pa, "_resposta_da_raiz", lambda acao, *a: resposta)
    assert r.por_que_nao(at.Versoes("0.8.5", "0.8.6")) == ""
    assert "não é a versão instalada" in r.por_que_nao(at.Versoes("0.8.4", "0.8.4"))
    assert "não está instalado" in r.por_que_nao(at.Versoes("", "0.8.5"))
    resposta = ("sem o MangoHud que este ajudante instalou", "")
    assert r.por_que_nao(at.Versoes("0.8.5", "0.8.5")) == resposta[0]


@_i12
def test_a_gdk_reinstala_pelo_pino_sem_trocar_a_anterior(tmp_path, monkeypatch):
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


@_i12
def test_o_hefesto_reinstala_rodando_o_install_com_a_guarda_do_avanco(monkeypatch):
    feito = []

    class Vao:
        INSTALL_EM_CURSO = "install em curso"
        ESPERAS = ("trabalho em voo", "jogo aberto", INSTALL_EM_CURSO)

        def __init__(self):
            self.motivo = ""
            self.nota: list[str] = []
            self.em_curso = False

        def por_que_nao(self, _raiz):
            return self.motivo

        def _install_em_curso(self):
            return self.em_curso

        def _instalar(self, _raiz, _rodar_i12):
            feito.append("install")

        def _rodar_o_install(self, _raiz):
            return ""

        def _linhas_da_nota(self):
            return self.nota

        def _motivo_da_nota(self, linhas):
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


@_i12
def test_a_subida_pelo_apt_leva_as_travas_da_reinstalacao(raiz):
    for args in (("apt-baixar", "nvidia"), ("apt-instalar", "nvidia"), ("apt-baixar", "kernel"),
                 ("apt-baixar", "sistema"), ("apt-instalar", "sistema")):
        feito = raiz.rodar(*args)
        assert feito.returncode == 0
    apt = raiz.lidas("apt-get")
    assert len(apt) == 5
    assert all(o in linha for linha in apt for o in AUTENTICACAO)
    assert all(" full-upgrade" in linha for linha in apt[3:])
    raiz.estado = str(raiz.base / "estado")
    assert raiz.rodar("apt-instalar", "nvidia").returncode == 0
    raiz.duble("apt-get", 'case "$*" in "-s autoremove") echo "Remv libtrocada2 [1]" ;;'
                          ' "-s remove libtrocada2") echo "Remv libtrocada2 [1]" ;; esac')
    feito = raiz.rodar("apt-limpar")
    assert feito.returncode == 0
    limpar = raiz.lidas("apt-get")[-1]
    assert limpar.endswith(" remove libtrocada2") and "--purge" not in limpar
    assert all(o in limpar for o in AUTENTICACAO if o != " --no-remove ")


SEGURA_O_SISTEMA = "bluez libbluetooth3 linux-system76 nvidia-driver-595 libnvidia-gl-595"


@_i12
def test_o_hold_do_ajudante_que_morreu_se_solta_no_proximo_verbo(raiz):
    raiz.estado = str(raiz.base / "estado")
    raiz.duble("apt-get", "kill -KILL $PPID")
    morto = raiz.rodar("apt-instalar", "sistema")
    assert morto.returncode != 0
    assert raiz.lidas("apt-mark hold") == [f"apt-mark hold {SEGURA_O_SISTEMA}"]
    assert raiz.lidas("apt-mark unhold") == []
    registro = Path(raiz.estado) / "segurados-pelo-ajudante"
    assert registro.read_text().split() == SEGURA_O_SISTEMA.split()
    raiz.duble("apt-get")
    with (Path(raiz.estado) / "hold.trava").open("w") as trava:
        def _estourou(_sinal, _quadro):
            raise TimeoutError("a trava do hold seguiu presa 30 s depois do verbo morto")

        anterior = signal.signal(signal.SIGALRM, _estourou)
        signal.alarm(30)
        try:
            fcntl.flock(trava, fcntl.LOCK_EX)
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, anterior)
        assert raiz.rodar("apt-lista").returncode == 0
        assert raiz.lidas("apt-mark unhold") == []
    feito = raiz.rodar("apt-lista")
    assert feito.returncode == 0
    assert raiz.lidas("apt-mark unhold") == [f"apt-mark unhold {SEGURA_O_SISTEMA}"]
    assert "bluez libbluetooth3" in feito.stdout
    assert not registro.exists()
    assert raiz.rodar("apt-instalar", "sistema").returncode == 0
    assert raiz.lidas("apt-mark unhold")[-1] == f"apt-mark unhold {SEGURA_O_SISTEMA}"
    assert not registro.exists()
    assert raiz.segurados.read_text() == ""


@_i12
def test_o_hold_orfao_se_solta_quando_o_apt_orfao_acaba_no_meio_do_proximo_verbo(raiz):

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
    assert feito.returncode == 0
    assert "soltos do ajudante que saiu no meio: bluez libbluetooth3" in feito.stdout
    assert raiz.segurados.read_text() == ""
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


def _esperar(pronto, prazo_s=PRAZO_S):
    fim = time.monotonic() + prazo_s
    while not pronto():
        if time.monotonic() >= fim:
            return False
        time.sleep(PASSO_S)
    return True


async def _esperar_no_laco(pronto, prazo_s=PRAZO_S):
    fim = time.monotonic() + prazo_s
    while not pronto():
        if time.monotonic() >= fim:
            return False
        await asyncio.sleep(PASSO_S)
    return True


def _aberturas_prontas(ctl):
    return all(a.pronta.is_set() for a in list(ctl._abrindo.values()))


@pytest.fixture
def _sem_o_inventario_do_input_de_verdade(monkeypatch):
    monkeypatch.setattr(evdev_reader, "discover_gamepads", lambda **_k: [])


@pytest.fixture()
def teto_curto(monkeypatch):
    monkeypatch.setattr(backend_mod, "TETO_DA_ABERTURA_NA_VOLTA_SEC", TETO_S)


class Controle:
    def __init__(self, ligado):
        self.ligado = ligado
        self.connects: list[float] = []
        self.primary_uniq = None

    def connect(self):
        self.connects.append(time.monotonic())

    def is_connected(self):
        return self.ligado

    def get_transport(self):
        return "usb"


def _daemon(controle):
    fios = ThreadPoolExecutor(2)
    parar = asyncio.Event()

    async def _bloqueante(funcao, *args: Any):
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
def raizes(tmp_path):
    nos = tmp_path / "dev"
    entradas = nos / "input"
    entradas.mkdir(parents=True)
    while ode.armado():
        ode.desarmar()
    assert ode.armar(entradas=str(entradas), nos=str(nos))
    try:
        yield nos
    finally:
        while ode.armado():
            ode.desarmar()


async def _parar(daemon, tarefa, fios):
    daemon._stop_event.set()
    tarefa.cancel()
    await asyncio.gather(tarefa, return_exceptions=True)
    fios.shutdown(wait=False)


async def _nasce_e_mede(nos, *, online, nome):
    controle = Controle(online)
    daemon, fios = _daemon(controle)
    watch = InputDirWatch(root=str(nos / "input"))
    tarefa = asyncio.create_task(conn.reconnect_loop(daemon, input_watch=watch))
    assert await _esperar_no_laco(lambda: len(controle.connects) >= 1)
    antes = len(controle.connects)
    comeco = time.monotonic()
    (nos / "input" / nome).write_text("")
    await _esperar_no_laco(lambda: len(controle.connects) != antes, 8.0)
    gasto = time.monotonic() - comeco
    await _parar(daemon, tarefa, fios)
    return gasto


@_sem_inventario
class TestAVoltaAcordaPeloEvento:
    @pytest.mark.parametrize("online", [False, True], ids=["sem-controle", "com-controle"])
    def test_o_no_que_nasce_acorda_a_volta_sem_esperar_o_passo(self, raizes, online):
        gasto = asyncio.run(_nasce_e_mede(raizes, online=online, nome="event7"))
        assert gasto < PRAZO_DO_EVENTO_S

    def test_o_netlink_toca_o_mesmo_sino(self):
        async def _ensaio():
            daemon = SimpleNamespace()
            daemon._sino_da_volta = conn.SinoDaVolta(asyncio.get_running_loop())
            ouvido._avisar_a_volta(
                daemon, b"bind@/x\0ACTION=bind\0SUBSYSTEM=hid\0DRIVER=playstation\0"
            )
            return await daemon._sino_da_volta.esperar(None, PRAZO_DO_EVENTO_S)

        assert asyncio.run(_ensaio())

    def test_o_netlink_nao_toca_com_o_que_nao_e_controle_nem_barramento(self):
        async def _ensaio():
            daemon = SimpleNamespace()
            daemon._sino_da_volta = conn.SinoDaVolta(asyncio.get_running_loop())
            ouvido._avisar_a_volta(daemon, b"add@/x\0ACTION=add\0SUBSYSTEM=net\0")
            return await daemon._sino_da_volta.esperar(None, 0.05)

        assert not asyncio.run(_ensaio())

    def test_o_usb_entrou_chega_ao_relogio_pela_porta(self):
        rel.RELOGIO.limpar()
        linhas = []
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

    @pytest.mark.parametrize("obra", ["escritor", "carimbo", "som", "reocultar"])
    def test_quem_chega_no_meio_da_volta_abre_sem_esperar_a_obra_do_anterior(
        self, raizes, monkeypatch, obra
    ):
        solta = threading.Event()
        diario: list[tuple[str, Any]] = []
        controle = Controle(True)
        alvos = {"p1": "aa:bb:cc:00:00:01"}

        def _demorar(quem):
            diario.append(("comeca", quem))
            solta.wait(PRAZO_S)
            diario.append(("acaba", quem))

        async def _obra(_daemon, *, uniq=None, forcar=True):
            await asyncio.to_thread(_demorar, uniq)

        monkeypatch.setattr(conn, "alvos_conectados_de", lambda _d: dict(alvos))
        if obra == "escritor":
            monkeypatch.setattr(conn, "vigiar_escritor_cru", _obra)
        elif obra == "carimbo":
            monkeypatch.setattr(conn, "carimbar_o_nascimento", _obra)
        elif obra == "som":
            monkeypatch.setattr(conn, "reapply_speaker_after_connect", _obra)
        else:
            from hefesto_dualsense4unix.daemon.subsystems import gamepad

            monkeypatch.setattr(gamepad, "rehide_physical_hidraw", lambda _d: _demorar(None))

        async def _ensaio():
            daemon, fios = _daemon(controle)
            tarefa = asyncio.create_task(conn.reconnect_loop(
                daemon, input_watch=InputDirWatch(root=str(raizes / "input"))))
            try:
                assert await _esperar_no_laco(lambda: controle.connects)
                if obra == "som":
                    await asyncio.sleep(0.3)
                    alvos["p3"] = "aa:bb:cc:00:00:03"
                    (raizes / "hidraw3").write_text("")
                assert await _esperar_no_laco(lambda: diario)
                await asyncio.sleep(0.2)
                antes = len(controle.connects)
                alvos["p2"] = "aa:bb:cc:00:00:02"
                (raizes / "hidraw2").write_text("")
                abriu = await _esperar_no_laco(lambda: len(controle.connects) > antes, 2.0)
                sozinha = [passo for passo, _quem in diario]
                solta.set()
                quantas = 4 if obra == "som" else 2
                assert await _esperar_no_laco(lambda: len(diario) >= quantas)
                return abriu, sozinha
            finally:
                solta.set()
                await _parar(daemon, tarefa, fios)

        abriu, sozinha = asyncio.run(_ensaio())
        assert abriu, "quem chegou esperou a obra do anterior para abrir"
        assert sozinha == ["comeca"], diario
        assert [passo for passo, _quem in diario[:4]] == ["comeca", "acaba"] * (len(diario[:4]) // 2)
        if obra == "som":
            assert [quem for _passo, quem in diario[::2]] == [alvos["p3"], alvos["p2"]]

    def test_com_alguem_na_porta_a_espera_devolve_a_volta_antes_das_vigias(
        self, raizes, monkeypatch
    ):
        vigiou: list[bool] = []

        async def _vigiar(_daemon):
            vigiou.append(True)
            _daemon._stop_event.set()

        monkeypatch.setattr(conn, "vigiar_o_sequestro", _vigiar)

        async def _ensaio(chega):
            daemon, fios = _daemon(Controle(True))
            daemon._porta_da_volta = conn.PortaDaVolta(str(raizes))
            daemon._porta_da_volta.comecar_a_volta()
            if chega:
                (raizes / "hidraw2").write_text("")
                ode.dono_armado().drenar()
            abre = await conn._wait_online_or_hotplug(
                daemon, InputDirWatch(root=str(raizes / "input")))
            fios.shutdown(wait=False)
            return abre

        assert asyncio.run(_ensaio(True)) is True
        assert vigiou == []
        assert asyncio.run(_ensaio(False)) is False
        assert vigiou == [True]

    def test_o_inotify_acorda_mesmo_quando_outro_fio_drenou_antes(self, raizes):
        async def _ensaio():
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

    def test_a_volta_solta_o_inotify_antes_de_o_dono_fechar(self, raizes):
        async def _ensaio():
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

    def test_o_passo_de_reserva_continua_sem_evento(self):
        async def _ensaio():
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

    def set_motion_streaming(self, _ligado):
        return None


@_sem_inventario
class TestOLeitorNaoDormeORecuo:
    @pytest.fixture(autouse=True)
    def _recuo_longo(self, monkeypatch):
        monkeypatch.setattr(prr, "_BACKOFF_START_S", RECUO_LONGO_S)
        monkeypatch.setattr(prr, "_BACKOFF_MAX_S", RECUO_LONGO_S)

    def _leitor(self):
        estado: dict[str, Any] = {"no": None}
        aberto = threading.Event()
        leitor_r, escritor = os.pipe()
        self._fds = (leitor_r, escritor)

        def abrir(_caminho):
            aberto.set()
            return os.dup(leitor_r)

        leitor = prr.PhysicalReportReader(
            lambda: estado["no"], Vpad(), opener=abrir, jogo_aberto=lambda: True
        )
        return leitor, estado, aberto

    def _no_recuo_longo(self, leitor):
        leitor.start()
        assert _esperar(lambda: leitor._em_recuo)

    def teardown_method(self):
        for fd in getattr(self, "_fds", ()):
            os.close(fd)

    @pytest.mark.parametrize("corte", ["request_reopen", "acordar_quem_recua"])
    def test_o_pedido_corta_o_recuo(self, corte):
        leitor, estado, aberto = self._leitor()
        self._no_recuo_longo(leitor)
        estado["no"] = "/dev/hidraw9"
        comeco = time.monotonic()
        if corte == "request_reopen":
            leitor.request_reopen("primary_changed")
        else:
            prr.acordar_quem_recua()
        assert aberto.wait(1.0)
        leitor.stop()
        assert time.monotonic() - comeco < 1.5

    def test_o_stop_corta_o_recuo(self):
        leitor, _estado, _aberto = self._leitor()
        self._no_recuo_longo(leitor)
        comeco = time.monotonic()
        leitor.stop()
        assert time.monotonic() - comeco < 1.0

    def test_o_aviso_que_cruza_a_entrada_do_recuo_nao_se_perde(self, monkeypatch):
        leitor, _estado, _aberto = self._leitor()
        visto = []

        def contar():
            visto.append(leitor._em_recuo)
            return 1

        monkeypatch.setattr(prr, "_chamadas_do_acordar", contar)
        assert leitor._esperar_o_recuo(5.0, 0) == prr._BACKOFF_START_S
        assert visto[0]

    def test_acordar_nao_mexe_em_quem_esta_lendo(self):
        leitor, estado, aberto = self._leitor()
        estado["no"] = "/dev/hidraw9"
        leitor.start()
        assert aberto.wait(1.0)
        aberto.clear()
        prr.acordar_quem_recua()
        assert not aberto.wait(0.3)
        leitor.stop()


class _Handle:
    def __init__(self, path):
        self._pinned_path = path
        self.closed = False
        self.conType = SimpleNamespace(name="USB")
        self.state = SimpleNamespace()
        self.connected = True

    def close(self):
        self.closed = True


def _backend(chaves, demora, *, com_volta=True):
    ctl = PyDualSenseController()
    ctl._enumerate_device_keys = lambda: chaves  # type: ignore[method-assign]
    if com_volta:
        ctl.ouvir_as_aberturas(lambda: None)
    abertos = {}

    def abrir(path, *, is_edge):
        del is_edge
        time.sleep(demora.get(path, 0.02))
        abertos[path] = _Handle(path)
        return abertos[path]

    ctl._open_one = abrir  # type: ignore[method-assign]
    return ctl, abertos


def _quatro():
    return [(mac, f"/ensaio/hidraw{n}".encode(), False) for n, mac in enumerate(MACS)]


@_sem_inventario
@pytest.mark.usefixtures("teto_curto")
class TestUmControleNaoSeguraOsOutros:
    @pytest.mark.parametrize("preso", range(4), ids=[f"preso-P{n + 1}" for n in range(4)])
    def test_um_init_preso_nao_atrasa_os_outros_tres(self, preso):
        chaves = _quatro()
        ctl, _abertos = _backend(chaves, {chaves[preso][1]: PRESO_S})
        ctl.connect()
        vivos = set(ctl._handles)
        assert vivos == {mac for mac, _p, _e in chaves} - {chaves[preso][0]}
        assert ctl.falta_abrir_alguem()
        ctl.disconnect()

    def test_o_preso_entra_na_volta_seguinte_e_a_abertura_toca_o_sino(self):
        chaves = _quatro()
        ctl, _abertos = _backend(chaves, {chaves[2][1]: PRESO_S})
        toques = []
        ctl.ouvir_as_aberturas(lambda: toques.append(time.monotonic()))
        ctl.connect()
        assert MACS[2] not in ctl._handles
        _esperar(lambda: len(toques) >= 1 and _aberturas_prontas(ctl))
        assert len(toques) == 1
        ctl.connect()
        assert set(ctl._handles) == set(MACS)
        assert not ctl.falta_abrir_alguem()
        ctl.disconnect()

    def test_cada_abertura_corre_no_proprio_fio(self):
        chaves = _quatro()
        ctl, _abertos = _backend(chaves, dict.fromkeys((p for _m, p, _e in chaves), TETO_S * 0.8))
        em_voo: list[int] = [0]
        pico: list[int] = [0]
        trava = threading.Lock()
        aberta = ctl._open_one

        def contar(path, *, is_edge):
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
        assert pico[0] == len(chaves)
        assert set(ctl._handles) == set(MACS)
        ctl.disconnect()

    def test_o_controle_que_saiu_enquanto_abria_nao_fica_aberto(self):
        chaves = _quatro()[:2]
        ctl, abertos = _backend(chaves, {chaves[1][1]: TETO_S * 2})
        ctl.connect()
        ctl._enumerate_device_keys = lambda: chaves[:1]  # type: ignore[method-assign]
        assert _esperar(lambda: _aberturas_prontas(ctl) and chaves[1][1] in abertos)
        ctl.connect()
        assert set(ctl._handles) == {MACS[0]}
        assert abertos[chaves[1][1]].closed
        ctl.disconnect()

    def test_o_disconnect_fecha_o_que_estava_em_voo(self):
        chaves = _quatro()[:1]
        ctl, abertos = _backend(chaves, {chaves[0][1]: PRESO_S})
        ctl.connect()
        assert not ctl._handles
        ctl.disconnect()
        ctl._abrindo.clear()
        assert _esperar(lambda: chaves[0][1] in abertos and abertos[chaves[0][1]].closed)

    def test_sem_volta_o_connect_espera_quem_abre(self):
        chaves = _quatro()[:2]
        ctl, _abertos = _backend(chaves, {chaves[1][1]: PRESO_S}, com_volta=False)
        ctl.connect()
        assert set(ctl._handles) == set(MACS[:2])
        assert not ctl.falta_abrir_alguem()
        ctl.disconnect()

    def test_a_abertura_que_termina_no_meio_da_espera_nao_derruba_o_connect(self):
        class Vira(threading.Event):
            def __init__(self):
                super().__init__()
                self.perguntas = 0

            def is_set(self):
                self.perguntas += 1
                return self.perguntas > 1

        ctl = PyDualSenseController()
        ctl.ouvir_as_aberturas(lambda: None)
        pronta = backend_mod._Abertura("a", b"/a")
        pronta.pronta.set()
        virando = backend_mod._Abertura("b", b"/b", pronta=Vira())
        ctl._abrindo = {"a": pronta, "b": virando}
        ctl._esperar_as_aberturas()

    def test_quem_saiu_nao_apaga_a_falta_de_quem_ficou(self):
        chaves = _quatro()[:2]
        ctl, _abertos = _backend(chaves, dict.fromkeys((p for _m, p, _e in chaves), PRESO_S))
        terminaram = []

        def abrir(path, *, is_edge):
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
        assert ctl.falta_abrir_alguem()
        ctl.disconnect()

    def test_a_abertura_que_falha_fica_pendente_e_vai_ao_diario(self, caplog):
        chaves = _quatro()[:1]
        ctl, _abertos = _backend(chaves, {})

        def explode(_path, *, is_edge):
            del is_edge
            raise OSError("sem permissão")

        ctl._open_one = explode  # type: ignore[method-assign]
        ctl.connect()
        assert not ctl._handles
        assert ctl.falta_abrir_alguem()

    @pytest.mark.parametrize("online", [False, True], ids=["sem-controle", "com-outro-controle"])
    def test_a_volta_tenta_de_novo_sem_esperar_o_passo_cego(self, online):
        class ControleQueFalha(Controle):
            def falta_abrir_alguem(self):
                return len(self.connects) < 3

        async def _ensaio():
            controle = ControleQueFalha(online)
            daemon, fios = _daemon(controle)
            tarefa = asyncio.create_task(
                conn.reconnect_loop(daemon, input_watch=InputDirWatch(root="/nao-existe"))
            )
            await _esperar_no_laco(lambda: len(controle.connects) >= 3, 3.0)
            await _parar(daemon, tarefa, fios)
            return controle.connects

        assert len(asyncio.run(_ensaio())) >= 3


@_sem_inventario
class TestOKernelAindaCria:
    def _sysfs(self, tmp_path, *, uniq, driver):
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
        self, tmp_path, monkeypatch
    ):
        raiz = self._sysfs(tmp_path, uniq="", driver="playstation")
        monkeypatch.setattr(backend_mod.usb_pai, "RAIZ_HIDRAW", str(raiz))
        assert backend_mod._o_kernel_ainda_cria(b"/dev/hidraw3")

    def test_com_endereco_o_no_esta_pronto(self, tmp_path, monkeypatch):
        raiz = self._sysfs(tmp_path, uniq=MACS[0], driver="playstation")
        monkeypatch.setattr(backend_mod.usb_pai, "RAIZ_HIDRAW", str(raiz))
        assert not backend_mod._o_kernel_ainda_cria(b"/dev/hidraw3")

    def test_sem_o_driver_do_controle_segue_o_fallback_de_sempre(self, tmp_path, monkeypatch):
        raiz = self._sysfs(tmp_path, uniq="", driver="hid-generic")
        monkeypatch.setattr(backend_mod.usb_pai, "RAIZ_HIDRAW", str(raiz))
        assert not backend_mod._o_kernel_ainda_cria(b"/dev/hidraw3")

    def test_sysfs_ausente_nao_inventa_probe(self):
        assert not backend_mod._o_kernel_ainda_cria(b"/ensaio/hidraw0")


@_sem_inventario
class TestOCaboQueEspera:
    def _vigia_com(self, cabo):
        vigia = oce.VigiaDoCabo()
        vigia.observar_os_cabos([cabo], 0.0)
        return vigia

    def _daemon_da_mesa(self, vigia, mesa, iniciadas):
        controle = SimpleNamespace(
            describe_controllers=lambda: mesa,
            iniciar_troca_de_transporte=lambda par, motivo: iniciadas.append(par) or True,
        )
        return SimpleNamespace(
            controller=controle,
            _vigia_do_cabo_em_espera=vigia,
            is_native_mode=lambda: False,
        )

    def test_desistir_nao_prende_o_cabo_ate_o_replug(self, monkeypatch):
        mac = MACS[0].replace(":", "")
        cabo = oce.CaboEmEspera("0003:054C:0CE6.0001", uniq=MACS[0])
        monkeypatch.setattr(oce, "cabos_em_espera", lambda: [cabo])
        monkeypatch.setattr(oce, "impedimentos_da_troca", lambda: [])
        vigia = oce.VigiaDoCabo()
        mesa = []
        iniciadas = []
        daemon = self._daemon_da_mesa(vigia, mesa, iniciadas)

        assert conn._quem_passa_para_o_cabo(daemon, 1.0) == []
        assert vigia.esperando()[cabo.instancia] == oce.MOTIVO_SEM_GEMEO

        mesa.append({"connected": True, "uniq": mac, "transport": "bt", "battery_state": None})
        pedidos = conn._quem_passa_para_o_cabo(daemon, 2.0)
        assert [par for _cabo, par, _fonte in pedidos] == [mac]
        assert cabo.instancia not in vigia.esperando()

    def test_o_teto_vence_e_o_mesmo_cabo_tenta_de_novo(self):
        mac = MACS[1].replace(":", "")
        cabo = oce.CaboEmEspera("0003:054C:0CE6.0002", uniq=MACS[1])
        vigia = self._vigia_com(cabo)
        vigia.derrubou(mac, 10.0)
        no_radio = {mac: None}
        cedo = vigia.decidir(cabo, no_radio=no_radio, agora=20.0)
        assert cedo.par is None and cedo.motivo == oce.MOTIVO_JA_DERRUBADO
        tarde = vigia.decidir(cabo, no_radio=no_radio, agora=10.0 + oce.TETO_POR_CONTROLE_S)
        assert tarde.par == mac

    def test_quem_espera_acorda_a_volta_no_prazo_e_uma_vez(self):
        cabo = oce.CaboEmEspera("0003:054C:0CE6.0003", uniq=None)
        vigia = self._vigia_com(cabo)
        vigia.adiar(cabo.instancia, oce.MOTIVO_SEM_GEMEO, 1.0)
        vigia.ultima_olhada = 2.0
        assert not vigia.quer_olhar_de_novo(3.0)
        prazo = 1.0 + oce.REOLHAR_QUEM_ESPERA_S
        assert vigia.quer_olhar_de_novo(prazo)
        vigia.ultima_olhada = prazo
        assert not vigia.quer_olhar_de_novo(prazo + 1.0)

    def test_o_cabo_que_sai_leva_o_motivo_junto(self):
        cabo = oce.CaboEmEspera("0003:054C:0CE6.0004", uniq=None)
        vigia = self._vigia_com(cabo)
        vigia.adiar(cabo.instancia, oce.MOTIVO_SEM_GEMEO, 1.0)
        vigia.observar_os_cabos([], 2.0)
        assert vigia.esperando() == {}

    def test_o_cabo_recusado_acorda_a_volta_pelo_proprio_cabo(self, tmp_path, monkeypatch):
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


@_sem_inventario
class TestOCaboQueEsperaApareceNaTela:
    def test_o_motivo_chega_a_tela_em_palavra_de_tela(self):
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
    def test_o_cartao_tem_poucas_palavras_e_nenhuma_banida(self, motivo):
        dica = dicas.dica_do_cabo_em_espera("0003:054C:0CE6.0001", motivo)
        assert len(dica.titulo.split()) <= dicas.PALAVRAS_NO_TITULO
        assert dica.porque
        assert "mesa" not in f"{dica.titulo} {dica.porque}".lower()

    def test_todo_motivo_que_a_vigia_diz_tem_frase_propria(self):
        for motivo in oce._PORQUE_DA_TELA.values():
            assert motivo in dicas.PORQUE_DO_CABO

    def test_o_cabo_sem_endereco_nao_afirma_um_bluetooth_que_nao_ha(self):
        vigia = oce.VigiaDoCabo()
        cabo = oce.CaboEmEspera("0003:054C:0CE6.0007", uniq="")
        vigia.observar_os_cabos([cabo], 0.0)
        decisao = vigia.decidir(cabo, no_radio={}, agora=oce.ESPERA_PARA_SER_ORFAO_S)
        assert decisao.desistir and decisao.motivo == oce.MOTIVO_SEM_ENDERECO
        vigia.adiar(cabo.instancia, decisao.motivo, 1.0)
        assert vigia.para_a_tela()[0]["motivo"] == "sem_endereco"
        assert "Bluetooth" not in dicas.PORQUE_DO_CABO["sem_endereco"]
        assert "Bluetooth" not in dicas.PORQUE_DO_CABO_SEM_MOTIVO

    def test_quem_o_bluez_recusou_ate_o_fim_aparece_e_sem_martelo(self):
        vigia = oce.VigiaDoCabo()
        cabo = oce.CaboEmEspera("0003:054C:0CE6.0008", uniq=MACS[0])
        vigia.observar_os_cabos([cabo], 0.0)
        for _vez in range(oce.RECUSAS_ANTES_DE_DESISTIR):
            tenta = vigia.recusado(cabo.instancia, 0.0)
        assert not tenta
        assert vigia.observar_os_cabos([cabo], 600.0) == []
        assert vigia.para_a_tela() == [
            {"instancia": cabo.instancia, "motivo": "o_radio_nao_soltou"}
        ]
        vigia.observar_os_cabos([], 601.0)
        assert vigia.para_a_tela() == []

    def test_a_aba_monta_um_cartao_por_cabo(self):
        cena = {"cabos_esperando": [{"instancia": "0003:054C:0CE6.0001", "motivo": "sem_gemeo"}]}
        cartoes = a08._a_dica_do_cabo(cena)
        assert [c.chave for c in cartoes] == ["cabo-em-espera:0003:054C:0CE6.0001"]
        assert a08._a_dica_do_cabo({}) == []

    def test_o_motivo_vai_no_hover_do_cartao(self):
        painel = dicas.montar([dicas.dica_do_cabo_em_espera("0003:054C:0CE6.0001", "sem_gemeo")])
        html = conexoes.html_das_dicas(painel)
        assert dicas.TITULO_DO_CABO_EM_ESPERA in html
        assert dicas.PORQUE_DO_CABO["sem_gemeo"] in html


class BlueZLento:
    def __init__(self, demora):
        self.demora = demora
        self.pedidos: list[str] = []
        self.trava_comum_do_radio = threading.Lock()

    def aparelhos(self):
        return [SimpleNamespace(endereco=m, conectado=True, caminho=f"/bluez/{m}") for m in MACS]

    def desconectar(self, caminho, quem):
        del quem
        with self.trava_comum_do_radio:
            self.pedidos.append(caminho)
            time.sleep(self.demora)
        return SimpleNamespace(feita=True, mensagem="", erro="")


@_sem_inventario
class TestATrocaNaoSeguraAVolta:
    def _mesa(self, quantos):
        macs = [m.replace(":", "") for m in MACS[:quantos]]
        mesa = [
            {"connected": True, "uniq": mac, "transport": "bt", "battery_state": None}
            for mac in macs
        ]
        cabos = [oce.CaboEmEspera(f"0003:054C:0CE6.000{n}", uniq=MACS[n]) for n in range(quantos)]
        iniciadas = []
        controle = SimpleNamespace(
            describe_controllers=lambda: mesa,
            iniciar_troca_de_transporte=lambda par, motivo: iniciadas.append(par) or True,
            cancelar_troca_de_transporte=lambda par, motivo: None,
        )
        daemon = SimpleNamespace(controller=controle, is_native_mode=lambda: False)
        return daemon, cabos, iniciadas

    @pytest.mark.parametrize("quantos", [1, 2, 3, 4])
    def test_todos_trocam_na_mesma_volta(self, quantos, monkeypatch):
        daemon, cabos, iniciadas = self._mesa(quantos)
        monkeypatch.setattr(oce, "cabos_em_espera", lambda: cabos)
        monkeypatch.setattr(oce, "impedimentos_da_troca", lambda: [])
        bluez = BlueZLento(0.05)
        monkeypatch.setattr(
            oce, "derrubar_o_radio", lambda uniq, leitor=None: _derruba(bluez, uniq)
        )

        async def _ensaio():
            conn._passar_os_cabos_sem_segurar_a_volta(daemon)
            return await asyncio.gather(*daemon._trocas_em_fundo)

        assert asyncio.run(_ensaio()) == [quantos] and len(iniciadas) == quantos
        assert len(bluez.pedidos) == quantos

    def test_a_volta_segue_enquanto_o_bluez_responde(self, monkeypatch):
        daemon, cabos, iniciadas = self._mesa(1)
        monkeypatch.setattr(oce, "cabos_em_espera", lambda: cabos)
        monkeypatch.setattr(oce, "impedimentos_da_troca", lambda: [])
        bluez = BlueZLento(0.4)
        monkeypatch.setattr(
            oce, "derrubar_o_radio", lambda uniq, leitor=None: _derruba(bluez, uniq)
        )

        async def _ensaio():
            daemon._sino_da_volta = conn.SinoDaVolta(asyncio.get_running_loop())
            comeco = time.monotonic()
            conn._passar_os_cabos_sem_segurar_a_volta(daemon)
            gasto = time.monotonic() - comeco
            assert await daemon._sino_da_volta.esperar(None, 2.0)
            await conn._soltar_a_troca_em_fundo(daemon)
            return gasto, len(iniciadas)

        gasto, marcadas = asyncio.run(_ensaio())
        assert marcadas == 1
        assert len(bluez.pedidos) == 1
        assert gasto < 0.1


def _derruba(bluez, uniq):
    return _DERRUBAR_REAL(uniq, leitor=bluez)


class _Pontas:
    def __init__(self, *, com_rota=True, na_mesa=tuple(MACS)):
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

    def _tocar(self, uniq, *_resto: Any):
        if self.com_rota:
            self.toques.append(uniq)
        return self.com_rota


@_sem_inventario
class TestAChegadaRespondeNaHora:
    def test_o_toque_sai_na_borda_e_a_luz_e_o_clique_esperam_o_sossego(self):
        pontas = _Pontas()
        chegada = Chegada(pontas.pontas)
        chegada.chegou(MACS[0])
        assert chegada.responder() == 1
        assert pontas.toques == [MACS[0]]
        assert pontas.pinturas == [] and pontas.cliques == []
        feito = chegada.tocar()
        assert pontas.toques == [MACS[0]]
        assert feito[MACS[0]]["toque"] and pontas.cliques == [MACS[0]] and pontas.pinturas

    def test_sem_rota_o_toque_espera_a_haptica_subir(self):
        pontas = _Pontas(com_rota=False)
        chegada = Chegada(pontas.pontas)
        chegada.chegou(MACS[1])
        assert chegada.responder() == 0
        assert chegada.falta_o_toque
        pontas.com_rota = True
        assert chegada.responder() == 1
        assert not chegada.falta_o_toque

    @pytest.mark.parametrize("quantos", [1, 2, 3, 4])
    def test_cada_controle_tem_a_propria_resposta(self, quantos):
        pontas = _Pontas()
        chegada = Chegada(pontas.pontas)
        for mac in MACS[:quantos]:
            chegada.chegou(mac)
        assert chegada.responder() == quantos
        assert pontas.toques == MACS[:quantos]

    def test_quem_sai_e_volta_antes_do_sossego_sente_o_toque_de_novo(self):
        pontas = _Pontas()
        chegada = Chegada(pontas.pontas)
        chegada.chegou(MACS[0])
        assert chegada.responder() == 1
        chegada.chegou(MACS[0])
        assert chegada.falta_o_toque
        assert chegada.responder() == 1

    def test_a_volta_chama_a_primeira_resposta(self):
        pontas = _Pontas()
        chegada = Chegada(pontas.pontas)
        chegada.chegou(MACS[0])

        async def _ensaio():
            daemon, fios = _daemon(Controle(True))
            daemon._chegada = chegada
            await conn.responder_a_chegada(daemon)
            fios.shutdown(wait=False)

        asyncio.run(_ensaio())
        assert pontas.toques == [MACS[0]]


class _Gerenciador:
    def dormir(self, _s):
        return False


@_sem_inventario
class TestOSomAcordaComAMesa:
    def test_a_mesa_que_muda_acorda_som_microfone_e_leitores(self):
        chamadas = []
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

    def test_a_troca_de_transporte_conta_como_mudanca_da_mesa(self):
        assert conn._avisar_quem_conectou({"k": MACS[0]}, {"k": MACS[0]}, {"k": "bt"}, {"k": "usb"})

    def test_a_mesa_parada_nao_acorda_ninguem(self):
        assert not conn._avisar_quem_conectou(
            {"k": MACS[0]},
            {"k": MACS[0]},
            {"k": "usb"},
            {"k": "usb"},
        )

    def test_a_volta_do_som_acorda_sem_esperar_o_relogio(self):
        sub = af.AltoFalanteSubsystem.__new__(af.AltoFalanteSubsystem)
        sub._acordar = threading.Event()
        sub._parar = threading.Event()
        sub._acordar_a_volta("mesa")
        comeco = time.monotonic()
        assert sub._esperar_a_mesa_do_som(_Gerenciador()) is False
        assert time.monotonic() - comeco < PRAZO_DO_EVENTO_S

    def test_a_placa_que_nasce_acorda_a_volta_do_som(self, monkeypatch):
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

    def test_a_volta_do_microfone_acorda_sem_esperar_o_relogio(self):
        sub = mic.BtMicSubsystem()
        sub.acordar_a_volta("mesa")
        comeco = time.monotonic()
        sub._dormir(_Gerenciador())
        assert time.monotonic() - comeco < PRAZO_DO_EVENTO_S


@_sem_inventario
class TestORelogioDaConexao:
    def _relogio(self):
        linhas = []
        agora = {"t": 100.0}
        relogio = rel.RelogioDaConexao(
            relogio=lambda: agora["t"], dizer=lambda _nome, **campos: linhas.append(campos)
        )
        return relogio, linhas, agora

    def test_uma_linha_com_cada_etapa_do_cabo(self):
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

    def test_quatro_controles_nao_se_misturam(self):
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

    def test_a_troca_nao_espera_a_chegada(self):
        relogio, linhas, _agora = self._relogio()
        relogio.marcar(MACS[0], rel.O_CABO_CHEGOU)
        relogio.marcar(MACS[0], rel.CONECTADO, transporte="usb")
        for etapa in (rel.MOVIMENTO, rel.HAPTICA, rel.SOM, rel.MICROFONE):
            relogio.marcar(MACS[0], etapa)
        assert len(linhas) == 1 and linhas[0]["faltam"] == []

    def test_no_teto_a_linha_sai_com_o_que_faltou(self):
        relogio, linhas, agora = self._relogio()
        relogio.marcar(MACS[0], rel.CONECTADO, transporte="bt")
        agora["t"] += rel.TETO_DAS_PECAS_S
        assert relogio.varrer() == 1
        assert linhas[0]["faltam"] == [rel.MOVIMENTO, rel.MICROFONE, rel.CHEGADA]

    def test_peca_sem_conexao_aberta_nao_abre_relogio(self):
        relogio, linhas, _agora = self._relogio()
        relogio.marcar(MACS[0], rel.MOVIMENTO)
        assert relogio.varrer() == 0 and not linhas

    def test_a_tentativa_que_falhou_antes_de_abrir_aparece_na_linha(self):
        relogio, linhas, _agora = self._relogio()
        relogio.marcar(MACS[0], rel.TENTATIVA_FALHOU)
        relogio.marcar(MACS[0], rel.TENTATIVA_FALHOU)
        assert relogio.varrer() == 0 and not linhas
        relogio.marcar(MACS[0], rel.ABERTO, transporte="bt")
        relogio.marcar(MACS[0], rel.CONECTADO)
        for etapa in (rel.MOVIMENTO, rel.MICROFONE, rel.CHEGADA):
            relogio.marcar(MACS[0], etapa)
        assert linhas[0]["falhas"] == 2

    def test_a_tentativa_que_falhou_aparece_na_linha(self):
        relogio, linhas, _agora = self._relogio()
        relogio.marcar(MACS[0], rel.ABERTO, transporte="bt")
        relogio.marcar(MACS[0], rel.TENTATIVA_FALHOU)
        relogio.marcar(MACS[0], rel.CONECTADO)
        for etapa in (rel.MOVIMENTO, rel.MICROFONE, rel.CHEGADA):
            relogio.marcar(MACS[0], etapa)
        assert linhas[0]["falhas"] == 1


class _HandleDeTransporte(_Handle):
    def __init__(self, path, transporte):
        super().__init__(path)
        self.conType = SimpleNamespace(name=transporte.upper())


MESAS = {
    "4-cabos": ("usb", "usb", "usb", "usb"),
    "3-cabos-1-radio": ("usb", "usb", "usb", "bt"),
    "2-e-2": ("usb", "bt", "usb", "bt"),
    "1-cabo-3-radios": ("bt", "bt", "usb", "bt"),
    "4-radios": ("bt", "bt", "bt", "bt"),
}


@_sem_inventario
@pytest.mark.usefixtures("teto_curto")
class TestOsQuatroJuntos:
    async def _plugar(self, transportes, preso, monkeypatch):
        chaves = _quatro()
        ctl = PyDualSenseController()
        ctl._enumerate_device_keys = lambda: chaves  # type: ignore[method-assign]
        por_no = dict(zip((p for _m, p, _e in chaves), transportes, strict=True))
        no_preso = chaves[preso][1]
        solto = threading.Event()
        preso_abriu = []

        def abrir(path, *, is_edge):
            del is_edge
            if path == no_preso:
                solto.wait(PRAZO_S)
                preso_abriu.append(True)
            return _HandleDeTransporte(path, por_no[path])

        ctl._open_one = abrir  # type: ignore[method-assign]
        daemon, fios = _daemon(ctl)
        daemon._hidraw_broker_executor = fios

        async def _nada(*_a: Any, **_k: Any):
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
        chegaram = []
        solto_em = 0.0
        preso_abriu_antes = False

        async def colher(quantos):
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
        await _parar(daemon, tarefa, fios)
        return chegaram, ctl, solto_em, preso_abriu_antes, antes_de_soltar

    @pytest.mark.parametrize("nome", list(MESAS))
    @pytest.mark.parametrize("preso", [0, 3], ids=["preso-P1", "preso-P4"])
    def test_um_preso_nao_segura_os_outros_e_entra_depois(self, nome, preso, monkeypatch):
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
        assert antes_de_soltar == 3
        assert len({uniq for uniq, _t in chegaram}) == 4
        assert not preso_abriu_antes
        assert chegaram[3][1] >= solto_em
        assert chegaram[3][1] - solto_em < ESPERA_DA_VOLTA_S


class ControleDaTroca(Controle):
    def __init__(self):
        super().__init__(True)
        self.iniciadas: list[str] = []

    def describe_controllers(self):
        return [{"connected": True, "uniq": MACS[0].replace(":", ""), "transport": "bt"}]

    def iniciar_troca_de_transporte(self, par, *, motivo):
        del motivo
        self.iniciadas.append(par)
        return True


@_sem_inventario
class TestAVoltaDeVerdade:
    def test_a_volta_nao_para_no_disconnect(self, monkeypatch):
        cabo = oce.CaboEmEspera("0003:054C:0CE6.0001", uniq=MACS[0])
        monkeypatch.setattr(oce, "cabos_em_espera", lambda: [cabo])
        monkeypatch.setattr(oce, "impedimentos_da_troca", lambda: [])
        solto = threading.Event()

        def derrubar(_uniq, leitor=None):
            del leitor
            solto.wait(2.0)
            return True, ""

        monkeypatch.setattr(oce, "derrubar_o_radio", derrubar)

        async def _ensaio():
            controle = ControleDaTroca()
            daemon, fios = _daemon(controle)
            depois = []
            original = conn._avisar_quem_conectou

            def _anotar(*args: Any):
                depois.append(time.monotonic())
                return original(*args)

            monkeypatch.setattr(conn, "_avisar_quem_conectou", _anotar)
            tarefa = asyncio.create_task(
                conn.reconnect_loop(daemon, input_watch=InputDirWatch(root="/nao-existe"))
            )
            await _esperar_no_laco(lambda: bool(depois), 1.5)
            gasto = (depois[0] if depois else time.monotonic()) - controle.connects[0]
            solto.set()
            await _parar(daemon, tarefa, fios)
            return gasto, controle

        gasto, controle = asyncio.run(_ensaio())
        assert controle.iniciadas == [MACS[0].replace(":", "")]
        assert gasto < 1.0

    def test_o_hid_que_perde_o_driver_acorda_a_espera_da_volta(self, monkeypatch):
        cabos = []
        monkeypatch.setattr(oce, "cabos_em_espera", lambda: list(cabos))

        async def _ensaio():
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
        assert voltou and gasto < 0.8

    def test_a_espera_da_volta_varre_o_relogio(self, monkeypatch):
        varridas = []
        monkeypatch.setattr(rel.RELOGIO, "varrer", lambda: varridas.append(1) or 0)
        monkeypatch.setattr(conn, "TETO_DA_VOLTA_PELO_EVENTO_SEC", 0.1)
        monkeypatch.setattr(conn, "RECONNECT_ONLINE_CHECK_INTERVAL_SEC", 0.1)

        async def _ensaio():
            daemon, fios = _daemon(Controle(True))
            await conn._wait_online_or_hotplug(daemon, InputDirWatch(root="/nao-existe"))
            fios.shutdown(wait=False)

        asyncio.run(_ensaio())
        assert varridas

    def test_o_toque_da_chegada_sai_antes_do_sossego(self):
        pontas = _Pontas(na_mesa=(MACS[0].replace(":", ""),))

        class ControleDaMesa(Controle):
            def __init__(self):
                super().__init__(False)
                self.handles: dict[str, str] = {}

            def connect(self):
                super().connect()
                if len(self.connects) > 1:
                    self.ligado = True
                    self.handles = {"k": MACS[0].replace(":", "")}

            def alvos_conectados(self):
                return self.handles

        async def _ensaio():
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
            await _parar(daemon, tarefa, fios)
            return gasto

        gasto = asyncio.run(_ensaio())
        assert gasto is not None and gasto < 1.0
        assert pontas.pinturas == []

    def test_quem_chega_toca_o_sino_para_o_toque_nao_esperar_o_passo(self):
        async def _ensaio():
            daemon, fios = _daemon(Controle(True))
            daemon._chegada = Chegada(_Pontas().pontas)
            daemon._sino_da_volta = conn.SinoDaVolta(asyncio.get_running_loop())
            assert conn.anunciar_a_chegada(daemon, {}, {"k": MACS[0]}) == 1
            tocou = await daemon._sino_da_volta.esperar(None, 0.05)
            fios.shutdown(wait=False)
            return tocou

        assert asyncio.run(_ensaio())

    def test_a_mesa_que_muda_na_volta_acorda_quem_esperava(self, monkeypatch):
        avisos = []
        monkeypatch.setattr(conn, "avisar_que_a_mesa_mudou", lambda _d: avisos.append(1))

        class ControleQueEntra(Controle):
            def alvos_conectados(self):
                return {"k": MACS[0]} if len(self.connects) > 1 else {}

        async def _ensaio():
            controle = ControleQueEntra(True)
            daemon, fios = _daemon(controle)
            tarefa = asyncio.create_task(
                conn.reconnect_loop(daemon, input_watch=InputDirWatch(root="/nao-existe"))
            )
            assert await _esperar_no_laco(lambda: len(controle.connects) >= 1)
            conn.acordar_a_volta(daemon, "abertura")
            await _esperar_no_laco(lambda: bool(avisos), 1.5)
            await _parar(daemon, tarefa, fios)

        rel.RELOGIO.limpar()
        asyncio.run(_ensaio())
        rel.RELOGIO.limpar()
        assert avisos


@_sem_inventario
class TestCadaPecaCarimbaORelogio:
    def _aberto(self, monkeypatch, modulo):
        relogio = rel.RelogioDaConexao(dizer=lambda *_a, **_k: None)
        monkeypatch.setattr(modulo, "RELOGIO", relogio)
        relogio.marcar(MACS[0], rel.ABERTO, transporte="usb")
        return relogio

    def _marcas(self, relogio):
        return set(relogio._abertas[MACS[0].replace(":", "")].marcas)

    def test_a_rota_do_som(self, monkeypatch):
        relogio = self._aberto(monkeypatch, afb)
        no = afb.SinkVirtualPipeWire(uniq=MACS[0], runner=lambda _argv: "42\n")
        assert no._subir_o_fio(["pactl", "load-module", "module-loopback", "source=a", "sink=b"])
        assert rel.SOM in self._marcas(relogio)

    def test_o_leitor_de_movimento(self, monkeypatch):
        relogio = self._aberto(monkeypatch, prr)
        monkeypatch.setattr(prr, "uniq_do_hidraw", lambda _caminho: MACS[0])
        leitor_r, escritor = os.pipe()
        aberto = threading.Event()

        def abrir(_caminho):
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

    def test_a_haptica_do_cabo(self, monkeypatch):
        relogio = self._aberto(monkeypatch, af)
        monkeypatch.setattr(afb, "sinks_com_motores", lambda _pergunta: [])
        sub = af.AltoFalanteSubsystem(daemon=None)
        sub._cabo = SimpleNamespace(aparelhos=lambda: {"placa-1": object()})

        def casar(*_args: Any):
            sub._aparelho_de = {MACS[0]: "placa-1", MACS[1]: "placa-2"}

        sub._casar_o_cabo = casar  # type: ignore[method-assign]
        sub._casar_as_pontes([])
        assert rel.HAPTICA in self._marcas(relogio)

    def test_o_microfone_do_cabo(self, monkeypatch):
        relogio = self._aberto(monkeypatch, mic)
        monkeypatch.setattr(bt_audio, "pactl_mudo", lambda: False)
        monkeypatch.setattr(ele, "fontes_de_captura_agora", lambda: ["alsa_input.dualsense"])
        monkeypatch.setattr(ele, "casamento_usb_agora", lambda _u: None)
        monkeypatch.setattr(canal_do_microfone, "de_pe", dict)
        monkeypatch.setattr(canal_do_microfone, "abrir", lambda *_a, **_k: SimpleNamespace(nome="canal"))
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

    def test_o_microfone_do_radio(self, monkeypatch):
        relogio = self._aberto(monkeypatch, mic)
        monkeypatch.setattr(bt_audio, "nos_dualsense_bluetooth", lambda: [])
        sub = mic.BtMicSubsystem(registro=mic.RegistroDePedidosDeCanal())
        sub._gerenciador = SimpleNamespace(
            pontes={MACS[0]: object()}, reconciliar=lambda _a: None, dormir=lambda _s: True
        )
        sub._registro.novidade.set()
        sub._loop()
        assert rel.MICROFONE in self._marcas(relogio)


@_sem_inventario
class TestOCaboQueEsperaChegaATela:
    def test_o_modo_nativo_e_a_regra_que_falta_tambem_aparecem(self, monkeypatch):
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

    def test_o_estado_do_daemon_leva_o_cabo_que_espera(self, tmp_path):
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

    def test_a_cena_das_conexoes_leva_o_cabo_que_espera(self, monkeypatch):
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


@_sem_inventario
class TestOEnumerarNaoAbreOQueOKernelAindaCria:
    def test_o_no_a_meio_da_probe_fica_de_fora_e_os_outros_seguem(self, monkeypatch):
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


FONTE_DO_QUIRK = "src/hefesto_dualsense4unix/integrations/kernel_cmdline.py"


OUTROS_QUIRKS = ("054c:0ce6:gk", "054c:0df2:gn")


FUNCOES_DO_QUIRK_NO_DOCTOR = ("_python_do_produto", "_kernel_cmdline_do_produto", "_quirk_do_cabo")


def _maquina_do_quirk(raiz, backend, partida=PARTIDA_SEM_O_QUIRK, sysfs="0bda:8153:k\n"):
    bin_dir = raiz / "bin"
    bin_dir.mkdir(parents=True)
    for nome in ("python3", "grep", "cut", "tr", "cat", "sed", "head"):
        alvo = sys.executable if nome == "python3" else shutil.which(nome)
        assert alvo
        (bin_dir / nome).symlink_to(alvo)
    diario = raiz / "kernelstub.log"
    _gravar(bin_dir / "kernelstub", f'#!{shutil.which("bash")}\nprintf "%s\\n" "$*" >> {diario}\n')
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
        _gravar(arquivo, json.dumps({"user": {"kernel_options": partida.split()}}))
    elif backend == "grub":
        _gravar(arquivo, f'GRUB_CMDLINE_LINUX_DEFAULT="{partida}"\n')
    else:
        _gravar(arquivo, partida + "\n")
    sysq = raiz / "sys/module/usbcore/parameters/quirks"
    sysq.parent.mkdir(parents=True)
    sysq.write_text(sysfs, encoding="ascii")
    (raiz / "proc").mkdir()
    _gravar(raiz / "proc/cmdline", partida + "\n")
    argumentos = ["--raiz", str(raiz), "--kernelstub-conf", str(lugares["kernelstub"]),
                  "--grub-conf", str(lugares["grub"]),
                  "--kernel-cmdline", str(lugares["systemd-boot"]), "--sysfs", str(sysq)]
    return argumentos, arquivo


def _tokens_da_partida(arquivo, backend, raiz):
    if backend == "kernelstub":
        return [ln.split(" ", 1)[1] for ln in _texto(raiz / "kernelstub.log").splitlines()]
    texto = _texto(arquivo)
    return texto.split('"')[1].split() if backend == "grub" else texto.split()


def _sysfs(raiz):
    return (raiz / "sys/module/usbcore/parameters/quirks").read_text(encoding="ascii")


@_sem_inventario
class TestOQuirkDoCaboFicaNaPartida:
    @pytest.mark.parametrize("backend", ["kernelstub", "grub", "systemd-boot"])
    def test_a_partida_ganha_o_quirk_e_guarda_o_terceiro(
        self, tmp_path, monkeypatch,
        capsys, backend,
    ):
        argumentos, arquivo = _maquina_do_quirk(tmp_path, backend)
        monkeypatch.setenv("PATH", str(tmp_path / "bin"))
        antes = _texto(arquivo)
        assert kc.main(["quirk-ver", *argumentos]) == 0
        visto = capsys.readouterr().out
        assert _texto(arquivo) == antes
        assert _sysfs(tmp_path) == "0bda:8153:k\n"
        assert f"falta\t{backend}\t" in visto and "sysfs\t" in visto

        tira, poe = kc.plano_do_quirk(PARTIDA_SEM_O_QUIRK.split())
        assert (tira, poe) == (["usbcore.quirks=0bda:8153:k"],
                               ["usbcore.quirks=0bda:8153:k,054c:0ce6:gn"])
        pedido = [x for t in tira for x in ("--tira", t)] + ["--poe", poe[0]]
        assert kc.main(["escrever", "--backend", backend, *pedido, *argumentos]) == 0
        tokens = _tokens_da_partida(arquivo, backend, tmp_path)
        if backend == "kernelstub":
            assert sorted(tokens) == sorted([*tira, *poe])
        else:
            assert tokens == PARTIDA_COM_O_QUIRK.split()

    def test_o_sysfs_ganha_o_quirk_sem_reiniciar(self, tmp_path, monkeypatch):
        argumentos, _arquivo = _maquina_do_quirk(tmp_path, "grub")
        monkeypatch.setenv("PATH", str(tmp_path / "bin"))
        assert kc.main(["quirk-sysfs", *argumentos]) == 0
        assert _sysfs(tmp_path) == SYSFS_COM_O_QUIRK

    def _rodar_o_passo_do_install(self, raiz, argumentos, ensaio):
        texto = _texto(RAIZ_DO_REPO / "install.sh")
        funcao = re.search(r"^por_o_quirk_do_usb_neste_boot\(\) \{\n.*?^\}\n", texto, re.S | re.M)
        assert funcao is not None
        assert re.search(r"^    por_o_quirk_do_usb_neste_boot$", texto, re.M)
        return self._rodar_um_trecho(raiz, argumentos,
                                     funcao.group(0) + "por_o_quirk_do_usb_neste_boot\n", ensaio)

    def test_o_install_poe_no_sysfs_e_o_ensaio_so_diz(self, tmp_path):
        argumentos, _arquivo = _maquina_do_quirk(tmp_path, "grub")

        ensaio = self._rodar_o_passo_do_install(tmp_path, argumentos, ensaio=True)
        assert "FARIA: pôr o usbcore.quirks do Hefesto neste boot" in ensaio
        assert _sysfs(tmp_path) == "0bda:8153:k\n"

        feito = self._rodar_o_passo_do_install(tmp_path, argumentos, ensaio=False)
        assert "neste boot:" in feito and "aviso" not in feito
        assert _sysfs(tmp_path) == SYSFS_COM_O_QUIRK

        de_novo = self._rodar_o_passo_do_install(tmp_path, argumentos, ensaio=False)
        assert "já vale neste boot" in de_novo

    def test_o_install_nunca_tira_o_quirk_do_cabo(self):
        install = _texto(RAIZ_DO_REPO / "install.sh")
        assert "quirk-remover" not in install
        assert "tirar_o_quirk" not in install
        assert re.search(r'step "3e-quirk" "o usbcore.quirks do Hefesto vale já', install)

    def test_o_produto_poe_o_gn_do_cabo_em_toda_partida(self):
        assert kc.HEFESTO_QUIRK_IDS == ("054c:0ce6:gn",)
        for partida in ("quiet", PARTIDA_COM_O_QUIRK, PARTIDA_SEM_O_QUIRK,
                        "usbcore.quirks=054c:0ce6:g", "usbcore.quirks=054c:0df2:gn"):
            for com_bateria in (False, True):
                tokens = partida.split()
                final = kc.apply_plan(tokens, kc.plan_tokens(tokens, com_bateria=com_bateria))
                quirks = kc.tokens_for_param(final, kc.QUIRKS_PARAM)
                assert len(quirks) == 1
                entradas = quirks[0].split("=", 1)[1].split(",")
                assert "054c:0ce6:gn" in entradas
                if "0bda:8153:k" in partida:
                    assert "0bda:8153:k" in entradas

    def test_a_cura_do_snd_usb_audio_segue_ligada_por_padrao(self):
        install = _texto(RAIZ_DO_REPO / "install.sh")
        assert re.search(r"^SKIP_SND_QUIRK=0$", install, re.M)
        assert 'bash "${ROOT_DIR}/scripts/install_snd_quirk.sh"' in install
        conf = _texto(RAIZ_DO_REPO / "assets/modprobe/hefesto-dualsense-storm.conf")
        for par in ("054c:0ce6", "054c:0df2"):
            assert f"{par}:ignore_ctl_error|ctl_msg_delay_1m" in conf

    def _rodar_um_trecho(self, raiz, argumentos, trecho, ensaio=False, produto=RAIZ_DO_REPO):
        extras = " ".join(f"'{a}'" for a in [*argumentos, "--proc-cmdline",
                                              str(raiz / "proc/cmdline")])
        roteiro = (
            "warn() { printf 'aviso: %s\\n' \"$*\"; }\n"
            "info() { printf 'info: %s\\n' \"$*\"; }\n"
            "pass() { printf 'ok: %s\\n' \"$*\"; }\n"
            "log() { printf 'log: %s\\n' \"$*\"; }\n"
            "_faria() { printf 'FARIA: %s\\n' \"$*\"; }\n"
            "_faria_root() { printf 'FARIA: %s\\n' \"$*\"; }\n"
            "conselho_de_instalacao() { printf 'rode o install'; }\n"
            "so_no_checkout() { :; }\n"
            "sudo() { [[ \"$1\" == -n ]] && shift; \"$@\"; }\n"
            f"python3() {{ command python3 \"$@\" {extras}; }}\n" + trecho
        )
        env = {"PATH": str(raiz / "bin"), "ROOT_DIR": str(produto), "HOME": str(raiz),
               "DRY_RUN": "1" if ensaio else "0"}
        return subprocess.run([shutil.which("bash") or "/bin/bash", "-c", roteiro],
                              capture_output=True, text=True, timeout=60, check=True,
                              env=env).stdout

    def test_o_carregador_que_nao_abre_nao_cala(self, tmp_path, monkeypatch, capsys):
        argumentos, arquivo = _maquina_do_quirk(tmp_path, "kernelstub")
        _gravar(arquivo, "{quebrado")
        monkeypatch.setenv("PATH", str(tmp_path / "bin"))
        assert kc.main(["quirk-ver", *argumentos]) != 0
        visto = capsys.readouterr().out
        assert "falhou\t" in visto and "nenhum\t" not in visto
        dito = self._rodar_o_doctor(tmp_path)
        assert "aviso: não consegui conferir" in dito and "ok: " not in dito

    def test_sem_carregador_conhecido_o_doctor_manda_por_a_mao(self, tmp_path):
        _argumentos, arquivo = _maquina_do_quirk(tmp_path, "systemd-boot")
        arquivo.unlink()
        dito = self._rodar_o_doctor(tmp_path)
        assert "aviso: DEFEITO: falta" in dito and "ponha à mão" in dito
        _gravar(tmp_path / "proc/cmdline", PARTIDA_COM_O_QUIRK + "\n")
        (tmp_path / "sys/module/usbcore/parameters/quirks").write_text(
            SYSFS_COM_O_QUIRK, encoding="ascii")
        assert self._rodar_o_doctor(tmp_path).startswith("ok: ")

    def _funcoes(self, script, *nomes):
        texto = _texto(RAIZ_DO_REPO / "scripts" / script)
        return "".join(achado.group(0) for nome in nomes if (achado := re.search(
            rf"^{nome}\(\) \{{\n.*?^\}}\n", texto, re.S | re.M))).replace("/opt/", "/nao-existe/opt/")

    def _rodar_o_doctor(self, raiz, produto=RAIZ_DO_REPO, antes="", exame="check_cmdline_quirk"):
        funcoes = self._funcoes(
            "doctor.sh", *FUNCOES_DO_QUIRK_NO_DOCTOR, "_doctor_tem_bateria", exame)
        assert f"{exame}() {{" in funcoes
        assert re.search(rf"^    {exame}$", _texto(RAIZ_DO_REPO / "scripts/doctor.sh"), re.M)
        lugares = {
            "HEFESTO_DOCTOR_KERNELSTUB": raiz / "etc/kernelstub/configuration",
            "HEFESTO_DOCTOR_GRUB": raiz / "etc/default/grub",
            "HEFESTO_DOCTOR_KERNEL_CMDLINE": raiz / "etc/kernel/cmdline",
            "HEFESTO_DOCTOR_SYS": raiz / "sys",
            "HEFESTO_DOCTOR_CMDLINE": raiz / "proc/cmdline",
        }
        exportes = "".join(f"export {nome}='{valor}'\n" for nome, valor in lugares.items())
        return self._rodar_um_trecho(
            raiz, [], exportes + funcoes + antes + exame + "\n", produto=produto
        ).replace("--proc-cmdline", "")

    def test_o_doctor_acusa_a_ausencia_e_aceita_a_presenca(self, tmp_path):
        _args, arquivo = _maquina_do_quirk(tmp_path, "grub")
        dito = self._rodar_o_doctor(tmp_path)
        assert "aviso: DEFEITO: falta" in dito and " em grub " in dito
        assert "não vale neste boot" in dito

        _gravar(arquivo, f'GRUB_CMDLINE_LINUX_DEFAULT="{PARTIDA_COM_O_QUIRK}"\n')
        dito = self._rodar_o_doctor(tmp_path)
        assert "falta" not in dito and "não vale neste boot" in dito

        (tmp_path / "sys/module/usbcore/parameters/quirks").write_text(
            SYSFS_COM_O_QUIRK, encoding="ascii")
        dito = self._rodar_o_doctor(tmp_path)
        assert dito.startswith("ok: ") and "aviso" not in dito

    def _produto_com_outro_quirk(self, raiz, pacote):
        fonte = _texto(RAIZ_DO_REPO / FONTE_DO_QUIRK)
        outra = fonte.replace('HEFESTO_QUIRK_IDS: tuple[str, ...] = ("054c:0ce6:gn",)',
                              f"HEFESTO_QUIRK_IDS: tuple[str, ...] = {OUTROS_QUIRKS!r}")
        assert outra != fonte
        produto = raiz / "produto"
        produto.mkdir()
        if not pacote:
            _escrito(produto / FONTE_DO_QUIRK, outra)
            return produto
        modulos = raiz / "modulos"
        modulo = _escrito(modulos / Path(FONTE_DO_QUIRK).relative_to("src"), outra)
        for pasta in (modulo.parent, modulo.parent.parent):
            _gravar(pasta / "__init__.py", "")
        python = raiz / ".local/share/hefesto-dualsense4unix/venv/bin/python"
        _escrito(python, f"#!{shutil.which('bash')}\n"
                        f"PYTHONPATH='{modulos}' exec '{sys.executable}' \"$@\"\n")
        python.chmod(0o755)
        return produto

    @pytest.mark.parametrize("pacote", [False, True])
    def test_o_doctor_diz_o_quirk_pela_fonte_do_produto(self, tmp_path, pacote):
        _args, arquivo = _maquina_do_quirk(tmp_path, "grub", PARTIDA_COM_O_QUIRK, SYSFS_COM_O_QUIRK)
        produto = self._produto_com_outro_quirk(tmp_path, pacote)
        outro = "usbcore.quirks=" + ",".join(OUTROS_QUIRKS)

        dito = self._rodar_o_doctor(tmp_path, produto)
        assert f"aviso: DEFEITO: falta o {outro} em grub" in dito
        assert f"aviso: DEFEITO: o {outro} não vale neste boot" in dito
        assert "054c:0ce6:gn" not in dito and "ok: " not in dito

        _escrito(arquivo, f'GRUB_CMDLINE_LINUX_DEFAULT="{outro}"\n')
        (tmp_path / "sys/module/usbcore/parameters/quirks").write_text(
            ",".join(OUTROS_QUIRKS) + "\n", encoding="ascii")
        assert self._rodar_o_doctor(tmp_path, produto).startswith(f"ok: {outro} na linha")

    @pytest.mark.parametrize("pacote", [False, True])
    def test_o_doctor_le_o_carregador_pela_fonte_do_produto(self, tmp_path, pacote):
        _args, arquivo = _maquina_do_quirk(tmp_path, "grub")
        (tmp_path / "bin/wc").symlink_to(shutil.which("wc"))
        produto = self._produto_com_outro_quirk(tmp_path, pacote)
        _gravar(arquivo, '#GRUB_CMDLINE_LINUX_DEFAULT="usbcore.autosuspend=-1"\n'
                         'GRUB_CMDLINE_LINUX_DEFAULT="quiet"\n')
        dito = self._rodar_o_doctor(tmp_path, produto, exame="check_cmdline_platform")
        assert "usbcore.autosuspend=-1 ausente — rode o install" in dito
        arquivo.unlink()
        dito = self._rodar_o_doctor(tmp_path, produto, exame="check_cmdline_platform")
        assert "ponha à mão no arquivo do seu carregador" in dito

    def test_sem_o_python_do_produto_o_doctor_diz_que_nao_conferiu(self, tmp_path):
        _maquina_do_quirk(tmp_path, "grub")
        dito = self._rodar_o_doctor(tmp_path, tmp_path / "vazio", "python3() { return 127; }\n")
        assert dito.startswith("aviso: não consegui conferir o usbcore.quirks do Hefesto")
        assert "ok: " not in dito and "DEFEITO" not in dito

    @pytest.mark.parametrize("no_cabo", ["check_usb_dropout", "suggest_port"])
    def test_as_frases_do_71_dizem_o_quirk_pela_fonte_do_produto(self, tmp_path, no_cabo):
        _maquina_do_quirk(tmp_path, "grub")
        produto = self._produto_com_outro_quirk(tmp_path, pacote=False)
        aparelho = tmp_path / "sys/bus/usb/devices/1-4"
        _escrito(aparelho / "idVendor", "054c\n")
        _escrito(aparelho / "busnum", "1\n")
        for nome in ("readlink", "tail", "basename", "awk", "sort"):
            (tmp_path / "bin" / nome).symlink_to(shutil.which(nome))
        diario = "journalctl() { echo 'usb 1-4: device descriptor read/64, error -71'; }\n"
        funcoes = self._funcoes(
            "doctor.sh", *FUNCOES_DO_QUIRK_NO_DOCTOR, "usb_pci_controller", "pci_label",
            "bus_to_label", no_cabo).replace("/sys/bus", f"{tmp_path}/sys/bus")
        dito = self._rodar_um_trecho(tmp_path, [], funcoes + diario + no_cabo, produto=produto)
        assert "o usbcore.quirks=" + ",".join(OUTROS_QUIRKS) + " com a cura" in dito
        sem = self._rodar_um_trecho(
            tmp_path, [], funcoes + diario + "python3() { return 127; }\n" + no_cabo,
            produto=tmp_path / "vazio")
        assert "o usbcore.quirks do Hefesto com a cura" in sem

    @pytest.mark.parametrize("pacote", [False, True])
    def test_o_conserto_do_microfone_confere_o_quirk_pela_fonte_do_produto(self, tmp_path, pacote):
        _maquina_do_quirk(tmp_path, "grub")
        produto = self._produto_com_outro_quirk(tmp_path, pacote)
        _escrito(tmp_path / "sys/module/snd_usb_audio/parameters/quirk_flags",
                "054c:0ce6:ignore_ctl_error\n")
        funcoes = (
            f"export HEFESTO_SYS_MODULE='{tmp_path}/sys/module'\nset -euo pipefail\n"
            "_marca_do_gesto_gravar() { :; }\n_arma_dropins_do_mic() { echo armado; }\n"
            "unmute_dualsense_routes() { :; }\nrestart_wireplumber() { :; }\n"
            + self._funcoes("fix_wireplumber_default_source.sh", "_quirk_do_produto",
                            "cura_do_storm_ativa", "enable_mic_dualsense")
        ).replace("/etc/modprobe.d", f"{tmp_path}/etc/modprobe.d")

        def _ligar(quirks, produto=produto, antes=""):
            (tmp_path / "sys/module/usbcore/parameters/quirks").write_text(
                quirks + "\n", encoding="ascii")
            dito = self._rodar_um_trecho(
                tmp_path, [], funcoes + antes + "enable_mic_dualsense 2>&1\n", produto=produto)
            assert dito.endswith("armado\n")
            return dito

        assert "AVISO: ligar o mic" in _ligar("054c:0ce6:gn")
        assert "AVISO: ligar o mic" in _ligar(OUTROS_QUIRKS[0])
        assert _ligar("0bda:8153:k," + ",".join(OUTROS_QUIRKS)) == "armado\n"
        sem = _ligar("", tmp_path / "vazio", "HOME=/nao-existe\npython3() { return 127; }\n")
        assert "não consegui conferir o usbcore.quirks do Hefesto" in sem
        assert "AVISO: ligar o mic" not in sem

        (tmp_path / "sys/module/snd_usb_audio/parameters/quirk_flags").unlink()
        assert "AVISO: ligar o mic" in _ligar(",".join(OUTROS_QUIRKS))
        _escrito(tmp_path / "etc/modprobe.d/hefesto-dualsense-storm.conf", "options snd_usb_audio\n")
        assert _ligar(",".join(OUTROS_QUIRKS)) == "armado\n"

    def test_nenhum_script_repete_o_valor_do_quirk_do_produto(self):
        repetem = [
            str(script.relative_to(RAIZ_DO_REPO))
            for script in sorted((RAIZ_DO_REPO / "scripts").rglob("*"))
            if script.suffix in (".sh", ".py") and any(quirk in _texto(script) for quirk in kc.HEFESTO_QUIRK_IDS)
        ]
        assert repetem == []

    def _trecho_do_uninstall(self):
        texto = _texto(RAIZ_DO_REPO / "uninstall.sh")
        trecho = re.search(r"^_quirk_dono=.*?(?=^CMDLINE_OWNERS_FILE=)", texto, re.S | re.M)
        assert trecho is not None
        return trecho.group(0)

    def test_o_uninstall_tira_so_o_nosso_e_o_ensaio_so_diz(self, tmp_path):
        trecho = self._trecho_do_uninstall()
        argumentos, arquivo = _maquina_do_quirk(
            tmp_path, "systemd-boot", PARTIDA_COM_O_QUIRK, SYSFS_COM_O_QUIRK)
        antes = _texto(arquivo)

        ensaio = self._rodar_um_trecho(tmp_path, argumentos, trecho, ensaio=True)
        assert "FARIA: " in ensaio and "quirk-remover" in ensaio
        assert _texto(arquivo) == antes
        assert _sysfs(tmp_path) == SYSFS_COM_O_QUIRK

        feito = self._rodar_um_trecho(tmp_path, argumentos, trecho)
        assert "log: tirei o usbcore.quirks do Hefesto" in feito
        assert _texto(arquivo).split() == PARTIDA_SEM_O_QUIRK.split()
        assert _sysfs(tmp_path) == "0bda:8153:k\n"

        assert self._rodar_um_trecho(tmp_path, argumentos, trecho) == ""

    def test_o_uninstall_deixa_o_quirk_que_ja_era_de_outro_dono(self, tmp_path):
        argumentos, arquivo = _maquina_do_quirk(
            tmp_path, "systemd-boot", PARTIDA_COM_O_QUIRK, SYSFS_COM_O_QUIRK)
        registro = tmp_path / ".local/state/hefesto-dualsense4unix/cmdline-owners.conf"
        registro.parent.mkdir(parents=True)
        _gravar(registro, "cmdline.usbcore.quirks=terceiro\n")
        antes = _texto(arquivo)
        feito = self._rodar_um_trecho(tmp_path, argumentos, self._trecho_do_uninstall())
        assert "fica" in feito
        assert _texto(arquivo) == antes
        assert _sysfs(tmp_path) == SYSFS_COM_O_QUIRK


class _KernelDoVhci:
    def __init__(self, raiz, monkeypatch, ignora_a_janela):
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

        def _escrever(caminho, valor):
            original(caminho, valor)
            if caminho.endswith("/usbip_sockfd"):
                vudc_que_responde(socket.socket(fileno=os.dup(int(valor))))
            elif caminho == str(self.vhci / "attach"):
                self._enumerar()
            elif caminho == str(self.quirks):
                self.vistos.append(self.quirks.read_text(encoding="ascii").strip())

        monkeypatch.setattr(hb, "_escrever_attr", _escrever)

    def _enumerar(self):
        texto = SYSFS_COM_O_QUIRK if self.ignora_a_janela else self.quirks.read_text("ascii")
        atrasa = any(e.startswith("054c:0ce6:") and "n" in e.split(":")[2]
                     for e in texto.strip().split(","))
        (self.vhci / "usb5/5-1").mkdir()
        (self.vhci / "usb5/5-1/quirks").write_text(
            "0x2040\n" if atrasa else "0x0\n", encoding="ascii")
        (self.vhci / "status").write_text(
            "hub port sta spd dev      sockfd local_busid\n"
            "hs  0000 006 003 00000000 000007 5-1\n", encoding="ascii")

    def ops(self):
        raizes = hb.RaizesDoPad(configfs=str(self.plataforma.parent / "config"),
                                plataforma=str(self.plataforma),
                                classe_udc=str(self.plataforma.parent / "udc"),
                                dev=str(self.plataforma.parent / "dev"))
        return hb.PadUsbOps(raizes)


def test_o_pad_virtual_nasce_sem_o_atraso_e_o_quirk_volta(tmp_path, monkeypatch):
    kernel = _KernelDoVhci(tmp_path, monkeypatch, ignora_a_janela=False)
    assert kernel.ops().ligar("usbip-vudc.0", 0, (0x054C, 0x0CE6)) == 0
    assert (kernel.vhci / "usb5/5-1/quirks").read_text(encoding="ascii") == "0x0\n"
    assert kernel.vistos[0] == "0bda:8153:k"
    entradas = kernel.quirks.read_text(encoding="ascii").strip().split(",")
    assert sorted(entradas) == sorted(SYSFS_COM_O_QUIRK.strip().split(","))
    assert (kernel.vhci / "detach").read_text(encoding="ascii") == ""


def test_o_pad_que_nasce_com_o_atraso_sai_e_o_daemon_lembra(tmp_path, monkeypatch):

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
    assert not uhid_gamepad.QUIRK_DO_PAR((0x054C, 0x0CE6))

    class _Recusa:
        def montar_pad_usb(self, *_a: Any):
            return None, {"error": "pad_usb_com_atraso"}

        def close(self):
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


def test_a_unit_do_broker_deixa_escrever_onde_a_ligacao_do_pad_escreve():
    unit = _texto(RAIZ_DO_REPO / "assets/systemd/hefesto-hidraw-broker.service")
    assert re.search(r"^ProtectKernelTunables=yes$", unit, re.M)
    abertos = [p.lstrip("-") for linha in re.findall(r"^ReadWritePaths=(.+)$", unit, re.M)
               for p in linha.split()]
    plataforma = "/sys/devices/platform"
    ops = hb.PadUsbOps(hb.RaizesDoPad(plataforma=plataforma))
    for escrito in (ops._quirks_do_usbcore(), f"{plataforma}/vhci_hcd.0/attach",
                    f"{plataforma}/vhci_hcd.0/detach"):
        assert any(escrito == p or escrito.startswith(p + "/") for p in abertos)


def test_o_quirk_que_o_broker_nao_tira_vira_atraso_e_o_pad_sai(tmp_path, monkeypatch):

    kernel = _KernelDoVhci(tmp_path, monkeypatch, ignora_a_janela=False)
    escrever = hb._escrever_attr

    def _so_leitura(caminho, valor):
        if caminho == str(kernel.quirks):
            raise OSError(errno.EROFS, "sistema de arquivos só de leitura")
        escrever(caminho, valor)

    monkeypatch.setattr(hb, "_escrever_attr", _so_leitura)
    with pytest.raises(hb.PadUsbComAtrasoError):
        kernel.ops().ligar("usbip-vudc.0", 0, (0x054C, 0x0CE6))
    assert (kernel.vhci / "detach").read_text(encoding="ascii") == "0"
    assert kernel.quirks.read_text(encoding="ascii") == SYSFS_COM_O_QUIRK


CasaI14 = assinado.Casa


casa_i14 = assinado.casa


base = assinado.base


_chave = assinado._chave


_git_i14 = assinado._git




@pytest.fixture
def sem_rede(monkeypatch):
    pedidos = []
    conectar = socket.socket.connect

    def _conectar(sock, endereco):
        if sock.family in (socket.AF_INET, socket.AF_INET6):
            pedidos.append(endereco)
            raise OSError(f"o teste foi à rede: {endereco}")
        conectar(sock, endereco)

    monkeypatch.setattr(socket.socket, "connect", _conectar)
    yield pedidos
    assert not pedidos


DA_CASA: Any = object()


def _publicar_versao(casa_i14, versao, caminho, *, bump=True):
    if bump:
        casa_i14.escrever("pyproject.toml", f'version = "{versao}"\n')
    return casa_i14.publicar(casa_i14.chave, caminho, f"{versao}\n")


def _etiquetar(casa_i14, nome, chave):
    if chave is None:
        _git_i14(casa_i14.autor, "tag", "-a", "-m", nome, nome)
    else:
        _git_i14(casa_i14.autor, "-c", "gpg.format=ssh", "-c", f"user.signingkey={chave}",
             "tag", "-s", "-m", nome, nome)
    _git_i14(casa_i14.autor, "push", "-q", "origin", nome)


def _versao(casa_i14, versao, chave=DA_CASA, caminho="src/um.py", *, bump=True):
    commit = _publicar_versao(casa_i14, versao, caminho, bump=bump)
    _etiquetar(casa_i14, f"v{versao}", casa_i14.chave if chave is DA_CASA else chave)
    return commit


def _baixar(casa_i14, canal, segurada=""):
    return va.baixar(casa_i14.clone, jogo_aberto=lambda: False, canal=canal, segurada=segurada)


def _avancar(casa_i14, alvo):
    pedidos = []
    assert va.aplicar(casa_i14.clone, alvo, jogo_aberto=lambda: False,
                      disparar=lambda _i: pedidos.append("serviço"),
                      instalar=lambda _r: pedidos.append("install"))
    return pedidos


@_i14
def test_o_canal_publicado_vai_a_tag_e_o_dev_vai_a_ponta(casa_i14):
    publicada = _versao(casa_i14, "1.0.0")
    ponta = casa_i14.publicar(casa_i14.chave, "src/dois.py")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) == publicada
    assert va.ler_a_baixa()["tag"] == "v1.0.0"
    assert _baixar(casa_i14, at.CANAL_DEV) == ponta
    assert "tag" not in va.ler_a_baixa()


@_i14
def test_a_tag_mais_nova_vale_por_partes_e_nao_por_texto(casa_i14):
    _versao(casa_i14, "0.9.5.9")
    nova = _versao(casa_i14, "0.9.5.10")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) == nova
    assert va.ler_a_baixa()["tag"] == "v0.9.5.10"


@_i14
def test_a_tag_antiga_sem_assinatura_de_numero_maior_nao_esconde_a_nova(casa_i14):
    _etiquetar(casa_i14, "v4.0.0", None)
    _git_i14(casa_i14.autor, "tag", "v3.12.0")
    _git_i14(casa_i14.autor, "push", "-q", "origin", "v3.12.0")
    nova = _versao(casa_i14, "0.9.5.8")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) == nova
    assert va.ler_a_baixa()["tag"] == "v0.9.5.8"
    _avancar_para(casa_i14, nova)
    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is None
    assert va.ler_a_baixa()["veredito"] == va.ATUAL


@_i14
def test_o_clone_na_tag_ou_a_frente_da_tag_nao_volta_nem_baixa(casa_i14):
    publicada = _versao(casa_i14, "1.0.0")
    _avancar_para(casa_i14, publicada)
    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is None
    assert va.ler_a_baixa()["veredito"] == va.ATUAL

    ponta = casa_i14.publicar(casa_i14.chave, "src/dois.py")
    _avancar_para(casa_i14, ponta)
    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is None
    assert casa_i14.topo() == ponta
    assert va.ler_a_baixa()["veredito"] == va.ATUAL


def _avancar_para(casa_i14, alvo):
    _git_i14(casa_i14.clone, "fetch", "-q", "origin", "dev")
    _avancar(casa_i14, alvo)


@_i14
def test_a_tag_sem_assinatura_nao_esconde_a_assinada_mais_velha(casa_i14):
    velha = _versao(casa_i14, "1.0.0")
    _versao(casa_i14, "1.1.0", None, "src/dois.py")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) == velha
    assert va.ler_a_baixa()["tag"] == "v1.0.0"


@_i14
def test_so_com_tag_sem_assinatura_ou_de_chave_de_fora_o_clone_fica_como_esta(casa_i14, base):
    antes = casa_i14.topo()
    _versao(casa_i14, "1.0.0", None)
    _versao(casa_i14, "1.1.0", _chave(base, "de-fora"), "src/dois.py")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is None
    assert casa_i14.topo() == antes
    baixa = va.ler_a_baixa()
    assert baixa["veredito"] == va.SEM_A_ASSINATURA
    pendencia = va.pendencia_do_install()
    assert pendencia is not None and va.SEM_ASSINATURA in pendencia[1]


@_i14
def test_a_tag_leve_nao_tem_assinatura_e_nao_vale(casa_i14):
    _publicar_versao(casa_i14, "1.0.0", "src/um.py")
    _git_i14(casa_i14.autor, "tag", "v1.0.0")
    _git_i14(casa_i14.autor, "push", "-q", "origin", "v1.0.0")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is None
    assert va.ler_a_baixa()["veredito"] == va.SEM_A_ASSINATURA


@_i14
def test_a_tag_assinada_que_volta_com_nome_de_outra_nao_vale(casa_i14):
    publicada = _versao(casa_i14, "1.0.0")
    _git_i14(casa_i14.autor, "push", "-q", "origin", "refs/tags/v1.0.0:refs/tags/v2.0.0")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) == publicada
    assert va.ler_a_baixa()["tag"] == "v1.0.0"


@_i14
def test_o_commit_da_faixa_sem_assinatura_segura_a_tag(casa_i14):
    antes = casa_i14.topo()
    casa_i14.publicar(None, "src/solto.py")
    _etiquetar(casa_i14, "v1.0.0", casa_i14.chave)

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is None
    assert casa_i14.topo() == antes
    assert va.ler_a_baixa()["veredito"] == va.SEM_A_ASSINATURA


@_i14
def test_sem_tag_publicada_o_clone_diz_que_nao_ha_versao(casa_i14):
    casa_i14.publicar(casa_i14.chave, "src/um.py")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is None
    baixa = va.ler_a_baixa()
    assert baixa["veredito"] == va.SEM_PUBLICADA
    assert "versão publicada" in baixa["motivo"]


@_i14
def test_a_tag_que_o_remoto_apagou_deixa_de_valer(casa_i14):
    _versao(casa_i14, "1.0.0")
    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is not None
    _git_i14(casa_i14.autor, "push", "-q", "origin", ":refs/tags/v1.0.0")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO) is None
    assert va.ler_a_baixa()["veredito"] == va.SEM_PUBLICADA


@_i14
def test_a_versao_segurada_nao_volta_ate_sair_outra(casa_i14):
    _versao(casa_i14, "1.0.0")

    assert _baixar(casa_i14, at.CANAL_PUBLICADO, "1.0.0") is None
    assert va.ler_a_baixa()["segurada"] is True
    nova = _versao(casa_i14, "1.1.0", caminho="src/dois.py")
    assert _baixar(casa_i14, at.CANAL_PUBLICADO, "1.0.0") == nova


@_i14
def test_o_padrao_e_as_versoes_publicadas_e_o_dev_se_escolhe(lar):
    assert at.ler_a_escolha().canal == at.CANAL_PUBLICADO == at.CANAL_PADRAO
    assert va.o_canal() == at.CANAL_PUBLICADO

    at.mudar_a_escolha(canal=at.CANAL_DEV)
    assert va.o_canal() == at.CANAL_DEV
    at.mudar_a_escolha(canal="de-outro-mundo", sozinho=True)
    assert va.o_canal() == at.CANAL_DEV
    arquivo = at._config() / at.ARQUIVO_DA_ESCOLHA
    assert json.loads(_texto(arquivo))["canal"] == at.CANAL_DEV
    _gravar(arquivo, json.dumps({"canal": "de-outro-mundo"}))
    assert at.ler_a_escolha().canal == at.CANAL_PUBLICADO


@_i14
def test_o_gesto_de_linha_de_comando_le_e_muda_o_canal(capsys):
    assert at.main(["--canal"]) == 0
    assert capsys.readouterr().out.strip() == at.CANAL_PUBLICADO
    assert at.main(["--canal", "dev"]) == 0
    assert capsys.readouterr().out.strip() == at.CANAL_DEV
    assert at.main(["--canal", "outro"]) == 2
    assert at.ler_a_escolha().canal == at.CANAL_DEV


@_i14
def test_a_janela_e_a_fila_baixam_pelo_canal_escolhido(casa_i14, monkeypatch):
    visto = []
    def _baixar_falso(_raiz, **k: Any):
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


def _a_peca(casa_i14, monkeypatch):
    monkeypatch.setattr(pa, "RAIZ_DO_REPOSITORIO", casa_i14.clone)
    return next(p for p in pa.registro() if p.id == "hefesto")


@_i14
@pytest.mark.parametrize(("canal", "dias", "marcada", "entra"), [
    (at.CANAL_PUBLICADO, 13, True, False), (at.CANAL_PUBLICADO, 15, True, True),
    (at.CANAL_PUBLICADO, 15, False, False), (at.CANAL_DEV, 15, True, False)])
def test_o_hefesto_espera_os_mesmos_14_dias_da_tag_na_fila_e_ao_fechar_a_janela(
        casa_i14, monkeypatch, capsys, canal, dias, marcada, entra):
    agora = int(time.time())
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"{agora - 30 * 86400} +0000")
    antes, nova = casa_i14.topo(), _publicar_versao(casa_i14, "1.0.0", "src/um.py")
    monkeypatch.setenv("GIT_COMMITTER_DATE", f"{agora - dias * 86400} +0000")
    _etiquetar(casa_i14, "v1.0.0", casa_i14.chave)
    peca = _a_peca(casa_i14, monkeypatch)
    at.gravar_a_escolha(at.Escolha(sozinho=True, canal=canal, marcadas={"hefesto": marcada}))
    fins = []
    monkeypatch.setattr(va.atexit, "register", fins.append)
    monkeypatch.setattr(va, "_a_suite_esta_rodando", lambda: False)
    monkeypatch.setattr(prova, "ESPERA_DA_CARGA_S", 0)
    monkeypatch.setattr(fora, "abrir", lambda *_a, **_k: None)
    va.baixar_ao_abrir(casa_i14.clone).join(10)
    assert "fechar" not in capsys.readouterr().out
    conferencia = at.conferir(lista=[peca])
    assert at.novas(conferencia, so_marcadas=False) == ["hefesto"]
    assert at.novas(conferencia, sozinha_em=agora) == (["hefesto"] if entra else [])
    corte = {"corte": at.corte_da_quarentena(agora)}
    if canal != at.CANAL_DEV and dias > 13:
        assert pa._baixar_o_hefesto(at.Passo(), corte) == {"alvo": nova}
    else:
        with pytest.raises(at.NadaAFazerError):
            pa._baixar_o_hefesto(at.Passo(), corte)
    fins[0]()
    assert casa_i14.topo() == (nova if entra else antes)


def _a_peca_volta(casa_i14, monkeypatch):
    peca = _a_peca(casa_i14, monkeypatch)
    feitos = []
    def _instalar_falso(_raiz):
        feitos.append("install")
        return ""

    def _reiniciar_falso():
        feitos.append("serviço")
        return True

    monkeypatch.setattr(va, "_rodar_o_install", _instalar_falso)
    monkeypatch.setattr(va, "_install_em_curso", lambda: False)
    monkeypatch.setattr(va, "_jogo_aberto", lambda: False)
    monkeypatch.setattr(at, "_reiniciar_o_servico", _reiniciar_falso)
    assert at.voltar("hefesto", lista=[peca], jogo_aberto=lambda: False) == ""
    return feitos


@_i14
def test_o_hefesto_volta_a_versao_de_antes_e_a_que_saiu_fica_segurada(casa_i14, monkeypatch):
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


@_i14
def test_o_voltar_so_pede_o_servico_quando_a_faixa_so_mexe_no_servico(casa_i14, monkeypatch):
    primeira = _versao(casa_i14, "1.0.0", caminho="src/um.py")
    _avancar_para(casa_i14, primeira)
    segunda = _versao(casa_i14, "1.1.0", caminho="src/dois.py", bump=False)
    _avancar_para(casa_i14, segunda)

    assert _a_peca_volta(casa_i14, monkeypatch) == ["serviço"]
    assert casa_i14.topo() == primeira


def _as_extensoes(**quais):
    pasta = at._config() / "mods"
    shutil.rmtree(pasta, ignore_errors=True)
    for i, (_de, opcao) in quais.items():
        (pasta / i).mkdir(parents=True)
        _gravar(pasta / i / "opcoes", opcao)
    _gravar(pasta.with_suffix(".json"), json.dumps({"mods": [{"de": "outra forma"}, *(
        Entrada(id=i, nome=opcao, versao=v, origem="local", endereco="/x", instalada_em=v).model_dump()
        for i, (v, opcao) in quais.items())]}))


def _na_versao_que_migra(casa_i14):
    perfil = at._config() / "profiles" / "meu.json"
    perfil.parent.mkdir(parents=True)
    _gravar(perfil, "antes")
    _as_extensoes(parada=("1", "antes"), subiu=("1", "antes"), saiu=("1", "antes"))
    primeira = _versao(casa_i14, "1.0.0")
    _avancar_para(casa_i14, primeira)
    segunda = _versao(casa_i14, "1.1.0", caminho="src/hefesto_dualsense4unix/profiles/novo.json")
    _avancar_para(casa_i14, segunda)
    for _ in range(va.COPIAS_GUARDADAS + 1):
        va.guardar_a_configuracao(segunda)
    _gravar(perfil, "agora")
    _gravar(at._config() / ".migrado", "1")
    _as_extensoes(parada=("1", "agora"), subiu=("2", "agora"), nova=("1", "agora"))
    return primeira, segunda


def _copias_da_configuracao(commit):
    return sorted((at._estado() / va.PASTA_DAS_COPIAS).glob(f"*-{commit[:va.CURTO]}"))


def _arvore_da_configuracao():
    return {str(p.relative_to(at._config())): _texto(p)
            for p in at._config().rglob("*") if p.is_file()}


@_i14
def test_o_voltar_devolve_a_configuracao_de_antes_e_guarda_a_de_agora(
        casa_i14, lar, monkeypatch):
    primeira, segunda = _na_versao_que_migra(casa_i14)
    _gravar(at._config() / at.ARQUIVO_DA_ESCOLHA, '{"seguradas": {"mangohud": "0.9"}}')
    trava = at._config() / "maquina.json.lock"
    trava.touch()
    no_da_trava = trava.stat().st_ino

    _a_peca_volta(casa_i14, monkeypatch)

    assert casa_i14.topo() == primeira
    arvore = _arvore_da_configuracao()
    *extensoes, estranha = json.loads(arvore.pop("mods.json"))["mods"]
    del arvore[at.ARQUIVO_DA_ESCOLHA]
    assert arvore == {
        "profiles/meu.json": "antes", trava.name: "", "mods/parada/opcoes": "antes",
        "mods/subiu/opcoes": "agora", "mods/nova/opcoes": "agora"}
    assert [(e["id"], e["versao"], e["nome"]) for e in extensoes] == [
        ("parada", "1", "antes"), ("subiu", "2", "agora"), ("nova", "1", "agora")]
    assert estranha == {"de": "outra forma"}
    assert at.ler_a_escolha().seguradas == {"mangohud": "0.9", "hefesto": "1.1.0"}
    assert trava.stat().st_ino == no_da_trava
    for commit, texto in ((segunda, "agora"), (primeira, "antes")):
        assert _texto(_copias_da_configuracao(commit)[-1] / "profiles" / "meu.json") == texto


@_i14
@pytest.mark.parametrize("falha", ["o git não volta", "a reposição para", "sem a cópia"])
def test_a_volta_que_falha_deixa_a_configuracao_como_estava(
        casa_i14, lar, monkeypatch, falha):
    primeira, segunda = _na_versao_que_migra(casa_i14)
    agora = _arvore_da_configuracao()
    git, renomear = va._git, Path.rename

    def _sem_reset(raiz, *args, **k):
        return None if args[0] == "reset" else git(raiz, *args, **k)

    def _para_no_perfil(de, para):
        if de.name == "profiles" and de.parent.name == "antes":
            raise OSError
        return renomear(de, para)

    if falha == "o git não volta":
        monkeypatch.setattr(va, "_git", _sem_reset)
    elif falha == "a reposição para":
        monkeypatch.setattr(Path, "rename", _para_no_perfil)
    else:
        for copia in _copias_da_configuracao(primeira):
            shutil.rmtree(copia)
    monkeypatch.setattr(va, "_install_em_curso", lambda: False)

    try:
        va.voltar_a(casa_i14.clone, jogo_aberto=lambda: False, disparar=lambda _i: None)
    except ValueError as erro:
        assert "a volta não coube" in str(erro)

    assert casa_i14.topo() == (segunda if falha == "o git não volta" else primeira)
    assert _arvore_da_configuracao() == agora
    assert not (at._config() / va.PREPARO_DA_VOLTA).exists()


@_i14
def test_o_voltar_recusa_com_jogo_aberto(casa_i14, monkeypatch):
    _avancar_para(casa_i14, _versao(casa_i14, "1.0.0"))
    segunda = _versao(casa_i14, "1.1.0", caminho="src/dois.py")
    _avancar_para(casa_i14, segunda)
    peca = _a_peca(casa_i14, monkeypatch)

    assert at.voltar("hefesto", lista=[peca], jogo_aberto=lambda: True) == "há um jogo aberto"
    assert casa_i14.topo() == segunda


@_i14
def test_no_canal_do_dev_o_voltar_nao_se_oferece(casa_i14, monkeypatch):
    _avancar_para(casa_i14, _versao(casa_i14, "1.0.0"))
    _avancar_para(casa_i14, _versao(casa_i14, "1.1.0", caminho="src/dois.py"))
    peca = _a_peca(casa_i14, monkeypatch)
    assert "hefesto" in at.anteriores_a_mostrar([peca])

    at.mudar_a_escolha(canal=at.CANAL_DEV)

    assert "hefesto" not in at.anteriores_a_mostrar([peca])
    assert at.voltar("hefesto", lista=[peca], jogo_aberto=lambda: False) == "sem versão anterior"


@_i14
def test_a_anterior_so_vale_enquanto_o_clone_esta_no_commit_que_o_avanco_trouxe(
        casa_i14, monkeypatch):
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
    def __init__(self, raiz, comandos):
        self.raiz = raiz
        self.lugares = kc.Lugares.da_raiz(raiz)
        self.comandos = {nome: f"/usr/sbin/{nome}" for nome in comandos}
        self.rodou: list[list[str]] = []

    def which(self, nome):
        return self.comandos.get(nome)

    def rodar(self, comando):
        self.rodou.append(comando)
        if comando[0].endswith("/kernelstub"):
            conf = self.lugares.kernelstub
            data = json.loads(_texto(conf))
            opcoes = data["user"]["kernel_options"]
            if comando[1] == "--delete-options":
                opcoes[:] = [o for o in opcoes if o != comando[2]]
            else:
                opcoes.append(comando[2])
            _gravar(conf, json.dumps(data))
        return 0

    def ler(self):
        return kc.ler_o_carregador(self.lugares, self.which)

    def escrever(self, tira, poe):
        return kc.escrever(self.ler(), tira, poe, self.lugares, self.which, self.rodar)


def _escrito(caminho, texto):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    _gravar(caminho, texto)
    return caminho


def _ubuntu(tmp_path):
    maquina = _Maquina(tmp_path, ("update-grub",))
    return maquina, _escrito(maquina.lugares.grub, GRUB_UBUNTU)


def _fedora_bls(tmp_path):
    maquina = _Maquina(tmp_path, ("grubby", "grub2-mkconfig"))
    (tmp_path / "boot/loader/entries").mkdir(parents=True)
    _escrito(tmp_path / "boot/grub2/grub.cfg", "")
    return maquina, _escrito(maquina.lugares.grub, GRUB_FEDORA)


def _fedora_sem_bls(tmp_path):
    maquina = _Maquina(tmp_path, ("grub2-mkconfig",))
    _escrito(tmp_path / "boot/grub2/grub.cfg", "")
    return maquina, _escrito(maquina.lugares.grub, GRUB_FEDORA)


def _systemd_boot(tmp_path):
    maquina = _Maquina(tmp_path, ("kernel-install",))
    for versao in ("6.9.1-forjado", "6.10.0-forjado"):
        _escrito(tmp_path / "usr/lib/modules" / versao / "vmlinuz", "")
    return maquina, _escrito(maquina.lugares.kernel_cmdline, KERNEL_CMDLINE)


def _pop(tmp_path):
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


def _plano(tokens):
    tira = []
    poe = []
    for acao in kc.plan_tokens(tokens):
        if acao.op in (kc.OP_ADD, kc.OP_REPLACE):
            tira.extend(acao.remove_tokens)
            poe.append(acao.token)
    return tira, poe


def _conteudo(arquivo):
    texto = _texto(arquivo)
    return json.loads(texto) if arquivo.name == "configuration" else texto


@pytest.mark.parametrize("arvore", sorted(ARVORES))
def test_o_plano_escrito_e_revertido_deixa_o_arquivo_como_estava(tmp_path, arvore):
    montar, backend = ARVORES[arvore]
    maquina, arquivo = montar(tmp_path)
    antes = _conteudo(arquivo)
    carregador = maquina.ler()
    assert carregador.backend == backend

    tira, poe = _plano(carregador.tokens)
    assert poe == [kc.AUTOSUSPEND_TOKEN, TOKEN_DO_HEFESTO]
    escrita = maquina.escrever(tira, poe)
    assert escrita.falhas == () and escrita.avisos == ()
    depois = maquina.ler()
    assert kc.AUTOSUSPEND_TOKEN in depois.tokens and TOKEN_DO_HEFESTO in depois.tokens
    assert _plano(depois.tokens) == ([], [])

    maquina.escrever(poe, tira)
    if arvore.startswith("fedora"):
        antes = f'{antes}GRUB_CMDLINE_LINUX_DEFAULT=""\n'
    assert _conteudo(arquivo) == antes


def test_o_grub_do_ubuntu_regenera_pelo_update_grub_e_so_mexe_na_linha_dele(tmp_path):
    maquina, arquivo = _ubuntu(tmp_path)
    maquina.escrever([], [QUIRK])
    assert maquina.rodou == [["/usr/sbin/update-grub"]]
    linhas = _texto(arquivo).splitlines()
    assert linhas[2] == f'GRUB_CMDLINE_LINUX_DEFAULT="quiet splash {QUIRK}"'
    assert [linhas[0], linhas[1], linhas[3]] == ["GRUB_DEFAULT=0", "GRUB_TIMEOUT=5",
                                                 'GRUB_CMDLINE_LINUX=""']


def test_o_fedora_com_bls_regenera_pelo_grubby_em_todo_kernel(tmp_path):
    maquina, arquivo = _fedora_bls(tmp_path)
    maquina.escrever([], [QUIRK])
    assert maquina.rodou == [["/usr/sbin/grubby", "--update-kernel=ALL", f"--args={QUIRK}"]]
    assert f'GRUB_CMDLINE_LINUX_DEFAULT="{QUIRK}"' in _texto(arquivo)
    maquina.rodou.clear()
    maquina.escrever([QUIRK], [])
    assert maquina.rodou == [["/usr/sbin/grubby", "--update-kernel=ALL", f"--remove-args={QUIRK}"]]


def test_o_fedora_sem_grubby_regenera_o_grub_cfg_que_existe(tmp_path):
    maquina, _ = _fedora_sem_bls(tmp_path)
    maquina.escrever([], [QUIRK])
    assert maquina.rodou == [["/usr/sbin/grub2-mkconfig", "-o",
                              str(tmp_path / "boot/grub2/grub.cfg")]]


def test_o_systemd_boot_leva_o_cmdline_a_cada_kernel_pelo_kernel_install(tmp_path):
    maquina, arquivo = _systemd_boot(tmp_path)
    maquina.escrever([], [QUIRK])
    assert _texto(arquivo) == f"root=UUID=0000-forjado rw quiet {QUIRK}\n"
    modulos = tmp_path / "usr/lib/modules"
    assert maquina.rodou == [
        ["/usr/sbin/kernel-install", "add", v, str(modulos / v / "vmlinuz")]
        for v in ("6.10.0-forjado", "6.9.1-forjado")
    ]


def test_o_kernelstub_escreve_pelos_proprios_comandos(tmp_path):
    maquina, _ = _pop(tmp_path)
    velho = "usbcore.quirks=054c:0ce6:gn"
    maquina.escrever([], [velho])
    maquina.rodou.clear()
    maquina.escrever([velho], [QUIRK])
    assert maquina.rodou == [["/usr/sbin/kernelstub", "--delete-options", velho],
                             ["/usr/sbin/kernelstub", "--add-options", QUIRK]]


def test_o_kernelstub_vem_antes_do_grub_e_sem_nenhum_e_none(tmp_path):
    maquina, _ = _pop(tmp_path)
    _escrito(maquina.lugares.grub, GRUB_UBUNTU)
    assert maquina.ler().backend == kc.BACKEND_KERNELSTUB
    assert [c.backend for c in kc.carregadores_presentes(maquina.lugares, maquina.which)] == [
        kc.BACKEND_KERNELSTUB, kc.BACKEND_GRUB]
    vazia = _Maquina(tmp_path / "vazia", ("kernelstub", "update-grub"))
    assert vazia.ler() == kc.Carregador(kc.BACKEND_NENHUM)
    with pytest.raises(ValueError, match="desconhecido"):
        kc.escrever(vazia.ler(), [], [QUIRK], vazia.lugares, vazia.which, vazia.rodar)


def test_sem_comando_de_regenerar_o_grub_avisa_em_vez_de_calar(tmp_path):
    maquina = _Maquina(tmp_path, ())
    _escrito(maquina.lugares.grub, GRUB_UBUNTU)
    escrita = maquina.escrever([], [QUIRK])
    assert maquina.rodou == []
    assert escrita.avisos and "regenere o grub.cfg" in escrita.avisos[0]


def test_a_linha_de_comando_escreve_no_carregador_que_o_plano_pediu(tmp_path):
    grub = _escrito(tmp_path / "etc/default/grub", GRUB_UBUNTU)
    argumentos = ["--raiz", str(tmp_path), "--grub-conf", str(grub),
                  "--kernelstub-conf", str(tmp_path / "nao-ha"),
                  "--kernel-cmdline", str(tmp_path / "nao-ha")]
    assert kc.main(["escrever", "--backend", kc.BACKEND_SYSTEMD_BOOT, "--poe", QUIRK,
                    *argumentos]) == 2
    assert QUIRK not in _texto(grub)


def _heredoc_do_passo_3e():
    texto = _texto(INSTALL)
    m = re.search(r"_cmdline_plan=\"\$\(python3 -I - [^\n]*<<'PYEOF'\n(?P<py>.*?)\nPYEOF\n",
                  texto, re.S)
    assert m is not None
    return m["py"]


@pytest.mark.parametrize(("arvore", "backend"), [
    ("ubuntu-grub", "grub"), ("systemd-boot", "systemd-boot"), ("pop-kernelstub", "kernelstub"),
])
def test_o_passo_3e_le_cada_carregador_pelo_dono(tmp_path, arvore, backend):
    montar, _ = ARVORES[arvore]
    maquina, _ = montar(tmp_path)
    codigo = _heredoc_do_passo_3e()
    for caminho, falso in (("/etc/kernelstub/configuration", maquina.lugares.kernelstub),
                           ("/etc/default/grub", maquina.lugares.grub),
                           ("/etc/kernel/cmdline", maquina.lugares.kernel_cmdline)):
        assert f'"{caminho}"' in codigo
        codigo = codigo.replace(f'"{caminho}"', f'"{falso}"')
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    if backend == "kernelstub":
        _gravar(bin_dir / "kernelstub", "#!/bin/sh\n")
        (bin_dir / "kernelstub").chmod(0o755)
    r = subprocess.run([sys.executable, "-", str(RAIZ), "0"], input=codigo,
                       capture_output=True, text=True, timeout=60, check=True,
                       env={"PATH": str(bin_dir)})
    assert f"backend={backend}" in r.stdout.splitlines()
    planos = [ln.split("\t") for ln in r.stdout.splitlines() if ln.startswith("plan\t")]
    assert {p[1]: p[3] for p in planos} == {kc.AUTOSUSPEND_PARAM: kc.AUTOSUSPEND_TOKEN,
                                            kc.QUIRKS_PARAM: TOKEN_DO_HEFESTO}


def test_o_kernelstub_quebrado_nao_cai_no_grub(tmp_path):
    maquina = _Maquina(tmp_path, ("kernelstub", "update-grub"))
    _escrito(maquina.lugares.kernelstub, "{ quebrado")
    grub = _escrito(maquina.lugares.grub, GRUB_UBUNTU)
    with pytest.raises(ValueError):
        maquina.ler()
    with pytest.raises(ValueError):
        kc.carregadores_presentes(maquina.lugares, maquina.which)
    assert _texto(grub) == GRUB_UBUNTU


ENTRADA_DO_ARCH = "title Arch Linux\nlinux /vmlinuz-linux\noptions root=UUID=0000-forjado rw\n"


def test_o_systemd_boot_sem_etc_kernel_cmdline_diz_a_entrada_exata(tmp_path, capsys):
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
    aviso = next(linha.strip() for linha in _texto(INSTALL).splitlines()
                 if "carregador de boot desconhecido" in linha and "warn " in linha)
    dito = subprocess.run(
        [shutil.which("bash") or "/bin/bash", "-c", 'warn() { printf "%s\\n" "$*"; }\n' + aviso],
        capture_output=True, text=True, timeout=60, check=True,
        env={"PATH": "/usr/bin:/bin", "_cmdline_plan": plano,
             "_param": kc.AUTOSUSPEND_PARAM, "_token": kc.AUTOSUSPEND_TOKEN},
    ).stdout
    assert f"ponha à mão {onde}: {kc.AUTOSUSPEND_TOKEN}" in dito
    _escrito(tmp_path / "proc/cmdline", "root=UUID=0000-forjado usbcore.quirks=054c:0ce6:gn\n")
    argumentos = ["--raiz", str(tmp_path), "--grub-conf", nada, "--kernelstub-conf", nada,
                  "--kernel-cmdline", nada, "--sysfs", nada]
    assert kc.main(["quirk-remover", *argumentos]) == 0
    assert kc.main(["ler", *argumentos]) == 0
    saida = capsys.readouterr().out
    assert f"tire à mão {onde}: " in saida and f"manual={onde}" in saida
    vazia = kc.Lugares.da_raiz(tmp_path / "vazia")
    assert "na linha options de <ESP>/loader/entries/<entrada>.conf" in kc.onde_por_a_mao(vazia)
    trancada = tmp_path / "trancada/boot/efi/loader/entries"
    _escrito(trancada / "pop.conf", ENTRADA_DO_ARCH)
    trancada.chmod(0)
    try:
        sem_leitura = kc.onde_por_a_mao(kc.Lugares.da_raiz(tmp_path / "trancada"))
    finally:
        trancada.chmod(0o755)
    assert "<ESP>/loader/entries/<entrada>.conf" in sem_leitura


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


def _bloco():
    texto = _texto(RAIZ / "uninstall.sh")
    inicio = texto.index(COMECO)
    return texto[inicio:texto.index(FIM, inicio)] + "\nfi\n"


def _rodar_i16(lar, cache_do_xdg=None):
    ambiente = {"HOME": str(lar), "PATH": os.environ["PATH"]}
    if cache_do_xdg is not None:
        ambiente["XDG_CACHE_HOME"] = str(cache_do_xdg)
    subprocess.run(["bash", "-c", PRELUDIO + _bloco()], check=True, timeout=60, env=ambiente)
    backups = sorted((lar / ".config").glob("hefesto-dualsense4unix.backup-*"))
    assert len(backups) == 1
    return backups[0]


def _montar(tmp_path):
    lar = tmp_path / "lar"
    config = lar / ".config" / "hefesto-dualsense4unix"
    cache = lar / ".cache" / "hefesto-dualsense4unix"
    config.mkdir(parents=True)
    _gravar(config / "perfil.json", "{}")
    (cache / "proton").mkdir(parents=True)
    (cache / "proton" / "GE-Proton11-7-x86_64.tar.gz").write_bytes(b"x" * 65536)
    (cache / "bluez-obra" / "bluez-5.88").mkdir(parents=True)
    (cache / "bluez-obra" / "bluez-5.88" / "main.o").write_bytes(b"x" * 65536)
    (cache / "bluez-backport").mkdir()
    _gravar(cache / "bluez-backport" / "VERSOES-ANTERIORES.txt", "bluez 5.72\n")
    return lar


def test_o_backup_guarda_a_config_e_do_cache_so_o_manifesto(tmp_path):
    lar = _montar(tmp_path)
    backup = _rodar_i16(lar)
    guardados = sorted(str(p.relative_to(backup)) for p in backup.rglob("*") if p.is_file())
    assert guardados == [
        ".cache_hefesto-dualsense4unix/bluez-backport/VERSOES-ANTERIORES.txt",
        ".config_hefesto-dualsense4unix/perfil.json",
    ]


def test_o_cache_e_a_config_saem_do_lugar(tmp_path):
    lar = _montar(tmp_path)
    _rodar_i16(lar)
    assert not (lar / ".cache" / "hefesto-dualsense4unix").exists()
    assert not (lar / ".config" / "hefesto-dualsense4unix").exists()


def test_o_cache_fora_do_lugar_de_costume_tambem_nao_vai_para_o_backup(tmp_path):
    lar = _montar(tmp_path)
    outro = lar / "disco" / "cache"
    do_xdg = outro / "hefesto-dualsense4unix"
    (do_xdg / "pipewire-obra").mkdir(parents=True)
    (do_xdg / "pipewire-obra" / "main.o").write_bytes(b"x" * 65536)
    (do_xdg / "pipewire-backport").mkdir()
    _gravar(do_xdg / "pipewire-backport" / "VERSOES-ANTERIORES.txt", "pipewire 1.0\n")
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


FIM_DO_ESTADO = '\ntirar_o_lar_do_install\n'


def test_o_catalogo_da_vitrine_sai_sem_ir_ao_backup(tmp_path):
    texto = _texto(RAIZ / "uninstall.sh")
    inicio = texto.index(INICIO_DO_ESTADO)
    bloco = texto[inicio:texto.index(FIM_DO_ESTADO, inicio)]
    lar = tmp_path / "lar"
    estado = lar / ".local" / "state" / "hefesto-dualsense4unix"
    (estado / "vitrine").mkdir(parents=True)
    (estado / "vitrine" / "vitrine.json").write_bytes(b"x" * 262144)
    _gravar(estado / "vitrine" / "vitrine.json.minisig", "assinatura")
    _gravar(estado / "sem-dono.json", "{}")
    backup_dir = lar / ".config" / "hefesto-dualsense4unix.backup-1"
    preludio = (PRELUDIO + f'backup_dir="{backup_dir}"\n'
                f'ESTADOS_DO_HEFESTO=("{estado}")\n')
    subprocess.run(["bash", "-c", preludio + bloco], check=True, timeout=60,
                   env={"HOME": str(lar), "PATH": os.environ["PATH"]})
    guardados = sorted(str(p.relative_to(backup_dir)) for p in backup_dir.rglob("*") if p.is_file())
    assert guardados == [".local_state_hefesto-dualsense4unix/sem-dono.json"]
    assert not (estado / "vitrine").exists()


DEPOIS_DO_DIARIO_DO_KERNEL = 'rm -f "${_kw}"\n        fi\n    done\nfi\n'


@pytest.mark.parametrize("guarda", [0, 1])
def test_o_registro_de_estimulos_e_o_diario_do_usb_so_saem_com_a_configuracao(guarda, tmp_path):
    texto = _texto(RAIZ / "uninstall.sh")
    inicio = texto.index('if [[ "${KEEP_CONFIG}" -eq 0 ]]; then\n    _kernel_log=')
    bloco = texto[inicio:texto.index(DEPOIS_DO_DIARIO_DO_KERNEL, inicio) + len(DEPOIS_DO_DIARIO_DO_KERNEL)]
    (estado := tmp_path / "estado").mkdir()
    arquivos = [*estimulos.geracoes_dos_estimulos(estado / estimulos.NOME_DOS_ESTIMULOS),
                *(estado / n for n in ("usb-diario.jsonl", "usb-diario.jsonl.1", "usb-vistos.json", "de-outro"))]
    for arquivo in arquivos:
        arquivo.touch()
    subprocess.run(["bash", "-euc", f'{PRELUDIO}KEEP_CONFIG={guarda} ESTADO_DO_RADIO="{estado}"\n{bloco}'],
                   check=True, timeout=60, env={"HOME": str(tmp_path), "PATH": os.environ["PATH"]})
    assert sorted(estado.iterdir()) == sorted(arquivos if guarda else arquivos[-1:])


def test_o_prazo_escrito_do_registro_de_estimulos_e_o_que_o_registro_cumpre():
    (linha,) = [b for b in tabela.CRIADOS_EM_USO if b.caminho == estimulos.NOME_DOS_ESTIMULOS]
    assert re.findall(r"(\d+) (KiB|dias)", linha.prazo) == [
        (str(estimulos.TETO_DOS_ESTIMULOS >> 10), "KiB"), (str(estimulos.PRAZO_DOS_ESTIMULOS_DIAS), "dias")]
    assert memoria.CLASSIFICACAO[estimulos.NOME_DOS_ESTIMULOS][0] == memoria.CASA


FIM_DO_QUE_O_INSTALL_ESCREVEU = 'rmdir "${ESTADO_DO_RADIO}" 2>/dev/null || true\n'


O_QUE_O_INSTALL_ESCREVE = ("install-pulou-root", "install-tempo-por-passo.tsv", "install-pip.log",
                           "install-escolhas")


def _desinstalar_o_estado(lar, estado_do_xdg):
    texto = _texto(RAIZ / "uninstall.sh")
    inicio = texto.index(DEPOIS_DO_DIARIO_DO_KERNEL) + len(DEPOIS_DO_DIARIO_DO_KERNEL)
    bloco = texto[inicio:texto.index(FIM_DO_QUE_O_INSTALL_ESCREVEU, inicio)
                  + len(FIM_DO_QUE_O_INSTALL_ESCREVEU)]
    preludio = (f'ESTADO_DO_RADIO="{estado_do_xdg}"\n'
                f'ESTADOS_DO_HEFESTO=("{estado_do_xdg}" "{lar}/.local/state/hefesto-dualsense4unix")\n')
    subprocess.run(["bash", "-c", preludio + bloco], check=True, timeout=60,
                   env={"HOME": str(lar), "PATH": os.environ["PATH"]})


def test_o_estado_que_o_install_escreveu_sai_e_a_pasta_vazia_junto(tmp_path):
    lar = tmp_path / "lar"
    estados = (tmp_path / "estado-do-xdg" / "hefesto-dualsense4unix",
               lar / ".local" / "state" / "hefesto-dualsense4unix")
    for estado in estados:
        estado.mkdir(parents=True)
        for nome in O_QUE_O_INSTALL_ESCREVE:
            _gravar(estado / nome, "x\n")
    _desinstalar_o_estado(lar, estados[0])
    assert [e for e in estados if e.exists()] == []


def test_o_dado_de_quem_usa_fica_na_pasta_de_estado(tmp_path):
    lar = tmp_path / "lar"
    estado = lar / ".local" / "state" / "hefesto-dualsense4unix"
    estado.mkdir(parents=True)
    _gravar(estado / "install-tempo-por-passo.tsv", "3\t[1/11] x\n")
    _gravar(estado / "memoria_dos_jogos.json", "{}")
    _desinstalar_o_estado(lar, estado)
    assert sorted(p.name for p in estado.iterdir()) == ["memoria_dos_jogos.json"]


def test_todo_arquivo_que_o_install_escreve_no_estado_tem_quem_o_tire():
    install = _texto(RAIZ / "install.sh")
    uninstall = _texto(RAIZ / "uninstall.sh")
    nomes = set(re.findall(
        r"(?:state\}?/hefesto-dualsense4unix|_ESTADO_DO_INSTALL\})/([A-Za-z0-9._-]+)", install))
    assert {"install-pulou-root", "install-tempo-por-passo.tsv"} <= nomes
    sem_dono = sorted(n for n in nomes if not n.startswith("install-") and n not in uninstall)
    assert sem_dono == []
    assert 'rm -f "${_estado}"/install-*' in uninstall


LAR_DO_INSTALL = RAIZ / "scripts/lib/o_lar_do_install.sh"
SOBRAS_QUE_O_LAR_TIRA = (
    ".config/systemd/user/hefesto-steam-input-guard.path.d/caminhos.conf",
    ".config/systemd/user/hefesto-steam-input-guard.service.d/ritmo.conf",
    ".local/share/hefesto-dualsense4unix/bin/__pycache__/x.pyc",
    ".cache/hefesto-dualsense4unix/proton/x/y.tar")
FICA_COM_OUTRO_DONO = (".local/state/hefesto-dualsense4unix", ".config/hefesto-dualsense4unix",
                       ".config/wireplumber")


def _o_lar(casa, *gesto, cache=None, cwd=None):
    return subprocess.run(["bash", "-c", f'source "{LAR_DO_INSTALL}"; "$@"', "_", *gesto], cwd=cwd,
                          env={**os.environ, "HOME": str(casa), "XDG_CACHE_HOME": str(cache or casa / ".cache")},
                          capture_output=True, text=True, check=True).stdout.split()


def test_o_python_de_trecho_dos_scripts_nao_le_a_pasta_de_onde_se_roda():
    nomes = subprocess.run(["git", "ls-files", "*.sh"], cwd=RAIZ, capture_output=True, text=True, check=True).stdout
    soltos = {f for f in nomes.split() if not f.startswith("tests/")
              for linha in _texto(RAIZ / f).splitlines()
              if re.search(r"\bpython3 (-c|-)([ \"']|$)", linha) and "env -C / python3" not in linha}
    assert soltos == {"scripts/build_appimage.sh", "scripts/build_flatpak.sh"}


PC_DE_MENTIRA = {
    "os-release": 'ID=pop\nID_LIKE="ubuntu debian"\nVERSION_ID="24.04"\nPRETTY_NAME="Pop!_OS 24.04 LTS"\n',
    "dpkg-query": """#!/bin/sh
for pacote; do :; done
case "$pacote" in
    libpipewire-0.3-modules | wireplumber) echo 'ii |0.1~mentira' ;;
    *) exec /usr/bin/dpkg-query "$@" ;;
esac
""",
    "dpkg": """#!/bin/sh
case "$1 $2 $3" in '--compare-versions 0.1~mentira lt') exit 0 ;; esac
exec /usr/bin/dpkg "$@"
""",
}


def _ensaiar(lar, script, *argumentos):
    exigir_caixa_do_bwrap()
    uid = os.getuid()
    pc = lar.parent / "pc-de-mentira"
    pc.mkdir(exist_ok=True)
    for nome, texto in PC_DE_MENTIRA.items():
        (pc / nome).write_text(texto)
        (pc / nome).chmod(0o755)
    ensaio = subprocess.run(
        ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp", "--tmpfs",
         "/run", "--dir", "/run/systemd/system", "--dir", f"/run/user/{uid}", "--setenv", "XDG_RUNTIME_DIR", f"/run/user/{uid}", "--ro-bind",
         str(RAIZ), str(RAIZ), "--chdir", str(RAIZ), "--bind", str(lar), str(lar), "--setenv", "HOME", str(lar),
         "--ro-bind", str(pc), str(pc), "--setenv", "PATH", f"{pc}:{os.environ['PATH']}",
         "--setenv", "HEFESTO_OS_RELEASE", str(pc / "os-release"),
         *(f for v in ("XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME",
                       "DBUS_SESSION_BUS_ADDRESS", "WAYLAND_DISPLAY", "DISPLAY") for f in ("--unsetenv", v)),
         "--unshare-pid", "--unshare-net", "--unshare-ipc", "--die-with-parent", "--new-session",
         "bash", script, "--dry-run", *argumentos], stdin=subprocess.DEVNULL, capture_output=True, text=True,
        timeout=300, check=False)
    assert ensaio.returncode == 0, ensaio.stdout[-2000:] + ensaio.stderr[-2000:]
    return ensaio.stdout


@pytest.fixture(scope="module")
def ensaio_do_install(tmp_path_factory):
    lar = tmp_path_factory.mktemp("ensaio") / "lar"
    lar.mkdir()
    return lar, _ensaiar(lar, "install.sh")


def _linhas_do(verbo, saida):
    return [linha.split("\t")[1:] for linha in saida.splitlines() if linha.startswith(f"{verbo}\t")]


RAIZES_DO_SISTEMA = ("/etc/", "/usr/local/", "/var/lib/hefesto-", "/usr/share/polkit-1/actions/org.hefesto.")


def test_o_ensaio_do_install_diz_cada_caminho_que_criaria_e_nao_escreve(ensaio_do_install):
    lar, saida = ensaio_do_install
    criaria = _linhas_do("CRIA", saida)
    assert len(criaria) > 100 and list(lar.iterdir()) == []
    assert [c for _, c, _ in criaria if not c.startswith((f"{lar}/", *RAIZES_DO_SISTEMA))] == []
    assert {t for _, _, t in criaria} == {"arquivo", "pasta", "link", "cache"}
    contas = dict(re.findall(r"^   (\w+) +(\d+)$", saida, re.M))
    por_raiz = Counter(r for r, _, _ in criaria)
    assert contas == {r: str(n) for r, n in por_raiz.items()}
    assert set(por_raiz) >= {"bin", "aplicativos", "icones", "dados", "estado", "autostart", "unidades", "sistema"}


CRIADOR = re.compile(
    r"(?:^|&& |\|\| |\{ |\| |! |; |\()(?:sudo )?(?:mkdir|install -|cp|ln|mv|tee|touch|sed -i|convert \")"
    r"|(?<![\d&-])>>? ?\"(?!/dev/null)")
CRIA_FORA_DOS_VERBOS = {
    "${_PULOS_DE_ROOT": "diário install-*, que o desinstalar tira pelo nome",
    "${_TEMPO_DOS_PASSOS": "diário install-*, que o desinstalar tira pelo nome",
    "install-escolhas": "diário install-*, que o desinstalar tira pelo nome",
    "${_PIP_REGISTRO}": "diário install-*, que o desinstalar tira pelo nome",
    "install-pip-atualizacao.log": "diário install-*, que o desinstalar tira pelo nome",
    '> "$_tmp"': "temporário do run_pkg",
    "install-em-curso": "fica no /run e some com a sessão",
    '"${pasta}" || return 0': "fica no /run e some com a sessão",
    "${arquivo}.$$.tmp": "fica no /run e some com a sessão",
    "${VENV_NOVA%/*}": "a build/ da árvore, fora do lar",
    'sudo tee "$2"': "parâmetro do kernel no sysfs, pelo _no_sysfs",
    '"${novo}': "a obra do repositório do PipeWire, que o anota_efeito anota pronta",
    "${obra}": "temporário da obra do repositório do PipeWire",
    "${gnupg}": "temporário da obra do repositório do PipeWire",
    '> "${log}"': "registro do construtor, que o anota_efeito anota",
    "${_lar}/.cache": "lar temporário da prova do GStreamer",
    "convert \"${ICON_SRC}\"": "ícone do ImageMagick, que o anota_efeito anota",
    "Autostart": "o rascunho do autostart, que o cria_arquivo publica",
    "${_guard_tmp}": "temporário da unidade do vigia",
}


def _codigo_do_install():
    linhas = [linha.strip() for linha in _texto(INSTALL).splitlines()]
    return [linha for linha in linhas if not re.match(r"(warn|_faria|_faria_root|_nao_faria|step|die) ", linha)
            and "|| warn \"  sudo" not in linha]


def test_nenhuma_linha_do_install_cria_caminho_fora_dos_verbos_do_recibo():
    criam = [linha for linha in _codigo_do_install() if CRIADOR.search(linha)]
    assert [linha for linha in criam if not any(e in linha for e in CRIA_FORA_DOS_VERBOS)] == []
    assert [e for e in CRIA_FORA_DOS_VERBOS if not any(e in linha for linha in criam)] == []
    assert len(CRIA_FORA_DOS_VERBOS) <= 19


FILHOS_DO_INSTALL = ("lib/camada_de_maquina.sh", "install_udev.sh", "install_fonts.sh", "install_osk.sh",
                     "install_snd_quirk.sh", "bluez_config.sh", "fix_wireplumber_default_source.sh", "desempenho.sh")
ANOTADO = "o anota_efeito anota depois de escrito"
CRIA_FORA_NOS_FILHOS = {
    "${_arq}": "fica no /run e some com a sessão",
    "_tmp}": "temporário",
    "${tmp}": "temporário",
    "${_saida}": "temporário",
    "${devolvido}": "temporário",
    '"${origem}" > "${destino}"': "temporário do bluez_config.sh",
    "/sys/": "parâmetro do kernel no sysfs",
    "${_g}/UDC": "o gadget no configfs, que some no desligar",
    '"$SYSFS"': "parâmetro do kernel no sysfs",
    "${MAIN_CONF}": "o arquivo é da pessoa; o bluez_config.sh tira o bloco",
    '"${backup}"': "a cópia do main.conf da pessoa, que fica",
    "${_novo}": ANOTADO,
    "${alvo}": ANOTADO,
    '"$CONF"': ANOTADO,
    '"${destino}" 2>/dev/null || return 1': ANOTADO,
    '"${destino}" || return 1': ANOTADO,
    "cria_pasta() {": "a volta para quando a biblioteca não vem no pacote",
    '"${dst}"': ANOTADO,
    ".bak\"": ANOTADO,
    '"$rotas"': "o arquivo é do WirePlumber",
    "${MARCA_MIC_DST}": ANOTADO,
    "${ARQ_UNIT}": ANOTADO,
    "${ARQ_WANTS}": "o _anotar do desempenho.sh anota depois",
}


def test_os_filhos_do_install_criam_pelos_verbos_do_recibo():
    criador = re.compile(CRIADOR.pattern.replace("(?:sudo )?", "(?:sudo |_r |as_root |_como_root )?"))
    criam = [linha for f in FILHOS_DO_INSTALL for linha in map(str.strip, _texto(RAIZ / "scripts" / f).splitlines())
             if criador.search(linha) and not re.match(r"(warn|_diz|_dizer|log|info) ", linha)]
    assert [linha for linha in criam if not any(e in linha for e in CRIA_FORA_NOS_FILHOS)] == []
    assert [e for e in CRIA_FORA_NOS_FILHOS if not any(e in linha for linha in criam)] == []


def test_o_que_um_comando_de_fora_cria_ganha_linha_no_recibo():
    codigo = _codigo_do_install()
    de_fora = [i for i, linha in enumerate(codigo) if re.search(
        r"systemctl --user enable |&& (gtk-update-icon-cache|update-desktop-database) -q", linha)]
    assert len(de_fora) >= 8
    assert [codigo[i] for i in de_fora if not any("anota_efeito" in c for c in codigo[i:i + 13])] == []


def _pelo_recibo(casa, gesto, **ambiente):
    return subprocess.run(["bash", "-c", f'set -euo pipefail; source "{RECIBO_LIB}"\n{gesto}'],
                          env={**{k: v for k, v in os.environ.items() if k != "XDG_STATE_HOME"},
                               "HOME": str(casa), **ambiente},
                          capture_output=True, text=True, check=False, timeout=60)


GESTO_DOS_VERBOS = """
printf 'um\\n' > "$HOME/origem"
cria_arquivo "$HOME/origem" "$HOME/.local/bin/um" 755
cria_conteudo "$HOME/.config/autostart/dois.desktop" 644 <<< dois
cria_link "$HOME/.local/bin/um" "$HOME/.local/bin/tres"
cria_pasta "$HOME/.local/share/hefesto-dualsense4unix/quatro/cinco"
printf '[Install]\\nWantedBy=default.target\\n' > "$HOME/seis.service"
mkdir -p "$HOME/.config/systemd/user/default.target.wants"
ln -s "$HOME/seis.service" "$HOME/.config/systemd/user/default.target.wants/seis.service"
anota_efeito_do_enable "$HOME/.config/systemd/user" "$HOME/seis.service"
"""


def test_os_verbos_criam_anotam_o_sha_e_o_recibo_troca_de_uma_vez(tmp_path):
    casa = tmp_path / "lar"
    casa.mkdir()
    recibo = casa / ".local/state/hefesto-dualsense4unix/recibo-do-install.tsv"
    feito = _pelo_recibo(casa, GESTO_DOS_VERBOS)
    assert feito.returncode == 0, feito.stderr
    linhas = {c.removeprefix(f"{casa}/"): (t, r, s) for t, r, c, s in
              (linha.split("\t") for linha in _texto(recibo).splitlines())}

    def sha(texto):
        return hashlib.sha256(texto.encode()).hexdigest()

    assert linhas[".local/bin/um"] == ("arquivo", "bin", sha("um\n"))
    assert linhas[".config/autostart/dois.desktop"] == ("arquivo", "autostart", sha("dois\n"))
    assert linhas[".local/bin/tres"] == ("link", "bin", sha(f"{casa}/.local/bin/um\n"))
    assert linhas[".local/share/hefesto-dualsense4unix/quatro/cinco"] == ("pasta", "dados", "-")
    assert linhas[".local/state/hefesto-dualsense4unix"][0] == "pasta"
    assert linhas[".config/systemd/user/default.target.wants/seis.service"][:2] == ("link", "unidades")
    assert (casa / ".local/bin/um").stat().st_mode & 0o777 == 0o755
    assert not [c for c in casa.rglob("*") if ".novo." in c.name]

    antes, aberto = recibo.stat().st_ino, (casa / ".local/bin/um").open()
    segundo = _pelo_recibo(casa, 'printf "outro\\n" > "$HOME/origem"\n'
                                 'cria_arquivo "$HOME/origem" "$HOME/.local/bin/um" 755\n'
                                 'rm "$HOME/.config/autostart/dois.desktop"\nfechar_o_recibo')
    assert segundo.returncode == 0, segundo.stderr
    fechado = [linha.split("\t") for linha in _texto(recibo).splitlines()]
    assert aberto.read() == "um\n" and _texto(casa / ".local/bin/um") == "outro\n"
    aberto.close()
    assert recibo.stat().st_ino != antes and [f.name for f in recibo.parent.iterdir()] == [recibo.name]
    caminhos = [c for _, _, c, _ in fechado]
    assert len(caminhos) == len(set(caminhos)) == len(linhas) - 1
    assert [s for _, _, c, s in fechado if c.endswith("/bin/um")] == [sha("outro\n")]


def test_no_ensaio_os_verbos_dizem_e_nao_criam(tmp_path):
    casa = tmp_path / "lar"
    casa.mkdir()
    (casa / "origem").write_text("um\n")
    dito = _pelo_recibo(casa, 'cria_arquivo "$HOME/origem" "$HOME/.local/bin/um" 755\n'
                              'cria_arquivo sudo "$HOME/origem" /etc/udev/rules.d/99-de-mentira.rules 644\n'
                              'cria_conteudo "$HOME/.config/x" 644 <<< x\ncria_link a "$HOME/b"\nfechar_o_recibo',
                        DRY_RUN="1")
    assert dito.returncode == 0, dito.stderr
    assert [(r, c.removeprefix(f"{casa}/")) for r, c, _ in _linhas_do("CRIA", dito.stdout)] == [
        ("dados", ".local"), ("bin", ".local/bin"), ("bin", ".local/bin/um"),
        ("udev", "/etc/udev/rules.d/99-de-mentira.rules"), ("dados", ".config"), ("dados", ".config/x"),
        ("dados", "b")]
    assert [c.name for c in casa.iterdir()] == ["origem"]


def test_o_que_o_install_poe_no_lar_esta_no_inventario_do_desinstalar(ensaio_do_install):
    lar, saida = ensaio_do_install
    inventario = _o_lar(lar, "o_lar_do_install")
    vistos = set()
    for linha in saida.splitlines():
        if "FARIA" not in linha or "apagar" in linha:
            continue
        for achado in re.findall(re.escape(str(lar)) + r"/([^\s:()]+)", linha):
            chave = re.fullmatch(r"(.*)\{([^}]*)\}(.*)", achado.rstrip(",."))
            vistos.update([chave[1] + meio + chave[3] for meio in chave[2].split(",")] if chave
                          else [achado.rstrip(",.")])
    fora = [c for c in sorted(vistos) if not c.startswith(FICA_COM_OUTRO_DONO) and not any(
        e.startswith(c) if c.endswith("/") else
        fnmatch.fnmatch(c, e.rstrip("/")) or (e.endswith("/") and c.startswith(e)) for e in inventario)]
    assert len(vistos) > 30 and fora == []


def test_o_desinstalar_tira_o_inventario_inteiro_e_so_o_registro_fica(tmp_path, monkeypatch):
    lar = tmp_path / "lar"
    compat = ".steam/steam/compatibilitytools.d/"
    ficam = [".cache/hefesto-dualsense4unix/pipewire-backport/VERSOES-ANTERIORES.txt",
             ".config/systemd/user/de-outro.service", ".local/bin/de-outro",
             f"{compat}Proton-de-mentira/.hefesto-proton-pin.json", f"{compat}de-outro/version"]
    (lar / ".steam/steam/steamapps").mkdir(parents=True)
    for relativo in [*_o_lar(lar, "o_lar_do_install"), *SOBRAS_QUE_O_LAR_TIRA, *ficam]:
        alvo = lar / relativo.replace("*", "x") / ("dentro" if relativo.endswith("/") else "")
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_text("x")
    cache = tmp_path / "cache-do-xdg"
    for relativo in ("hefesto-dualsense4unix/proton/x.tar", "hefesto-dualsense4unix/a/VERSOES-ANTERIORES.txt",
                     "de-outro/fica"):
        (cache / relativo).parent.mkdir(parents=True, exist_ok=True)
        (cache / relativo).write_text("x")
    _o_lar(lar, "tirar_o_lar_do_install", cache=cache)
    assert sorted(str(c.relative_to(lar)) for c in lar.rglob("*") if not c.is_dir()) == ficam
    assert sorted(str(c.relative_to(cache)) for c in cache.rglob("*") if not c.is_dir()) == [
        "de-outro/fica", "hefesto-dualsense4unix/a/VERSOES-ANTERIORES.txt"]
    (tmp_path / "json.py").write_text("raise SystemExit\n")
    (sem_pacotes := tmp_path / "bin/python3").parent.mkdir()
    sem_pacotes.write_text(f'#!/bin/sh\nexec "{sys.executable}" -S "$@"\n')
    sem_pacotes.chmod(0o755)
    monkeypatch.setenv("PATH", str(sem_pacotes.parent), prepend=os.pathsep)
    assert _o_lar(lar, "os_proton_que_ficam", str(RAIZ), cwd=tmp_path) == [str(lar / compat / "Proton-de-mentira")]
    assert _texto(RAIZ / "uninstall.sh").count("tirar_o_lar_do_install") == 2
    assert 'mapfile -t _protons_que_ficam < <(os_proton_que_ficam "${ROOT_DIR}")' in _texto(RAIZ / "uninstall.sh")
    assert 'ICON_SIZES="${TAMANHOS_DO_ICONE[*]}"' in _texto(RAIZ / "install.sh")


def _desinstalar_pelo_recibo(casa, gesto, bin_de_mentira, **ambiente):
    chamadas = bin_de_mentira.parent / "chamadas"
    bin_de_mentira.mkdir(exist_ok=True)
    for nome in ("sudo", "systemctl"):
        (bin_de_mentira / nome).write_text(f'#!/bin/sh\necho "{nome} $*" >> "{chamadas}"\n')
        (bin_de_mentira / nome).chmod(0o755)
    feito = _pelo_recibo(casa, f'source "{LAR_DO_INSTALL}"\n{gesto}', XDG_CACHE_HOME=str(casa / ".cache"),
                         PATH=f"{bin_de_mentira}:{os.environ['PATH']}", **ambiente)
    assert feito.returncode == 0, feito.stderr
    return feito.stdout, _texto(chamadas) if chamadas.exists() else ""


def _recibo_das_linhas(lar, criaria):
    recibo = lar / ".local/state/hefesto-dualsense4unix/recibo-do-install.tsv"
    recibo.parent.mkdir(parents=True)
    recibo.write_text("".join(f"{t}\t{r}\t{c}\t-\n" for r, c, t in criaria))
    return recibo


def _na_tabela(lar, caminho):
    raizes = {"estado": ".local/state/hefesto-dualsense4unix", "cache": ".cache/hefesto-dualsense4unix",
              "dados": ".local/share/hefesto-dualsense4unix", "config": ".config/hefesto-dualsense4unix", "lar": "."}
    donos = [str(lar / raizes[b.raiz] / b.caminho) for b in (*tabela.BAIXADOS, *tabela.CRIADOS_EM_USO)
             if b.raiz in raizes]
    return any(fnmatch.fnmatch(caminho, d) or d.startswith(f"{caminho}/") for d in donos)


def _o_apaga_cobre_o_cria(lar, criaria, saida):
    apaga = {c for _, c in _linhas_do("APAGA", saida)}
    cria = {c for _, c, _ in criaria}
    assert sorted(cria - apaga) == [
        f"{lar}/.cache/hefesto-dualsense4unix/pipewire-backport/VERSOES-ANTERIORES.txt"]
    assert [c for c in sorted(apaga - cria) if not _na_tabela(lar, c)] == []


def test_cada_caminho_que_o_install_criaria_tem_a_linha_do_desinstalar(ensaio_do_install, tmp_path):
    lar, saida = ensaio_do_install
    casa = tmp_path / "lar"
    criaria = [[r, c.replace(str(lar), str(casa)), t] for r, c, t in _linhas_do("CRIA", saida)]
    _recibo_das_linhas(casa, criaria)
    dito, chamadas = _desinstalar_pelo_recibo(
        casa, "ler_o_recibo; tirar_pelo_recibo; tirar_as_pastas_do_recibo", tmp_path / "bin", DRY_RUN="1")
    _o_apaga_cobre_o_cria(casa, criaria, dito)
    assert chamadas == "" and {t for _, _, t in criaria} >= {"link", "cache"}
    assert {"/etc/udev/rules.d/71-uhid.rules", "/etc/sudoers.d/49-hefesto-placa"} <= {c for _, c, _ in criaria}


def test_o_par_de_ensaios_do_install_e_do_desinstalar_fecha(ensaio_do_install):
    lar, saida = ensaio_do_install
    criaria = _linhas_do("CRIA", saida)
    try:
        _recibo_das_linhas(lar, criaria)
        for relativo in SOBRAS_QUE_O_LAR_TIRA:
            (lar / relativo).parent.mkdir(parents=True, exist_ok=True)
            (lar / relativo).write_text("x")
        antes = sorted(lar.rglob("*"))
        dito = _ensaiar(lar, "uninstall.sh")
        assert sorted(lar.rglob("*")) == antes
    finally:
        for pasta in lar.iterdir():
            shutil.rmtree(pasta)
    _o_apaga_cobre_o_cria(lar, criaria, dito)


GESTO_DO_INSTALL = GESTO_DOS_VERBOS + """
for i in a b; do cria_conteudo "$HOME/.local/share/hefesto-dualsense4unix/glyphs/$i.svg" 644 <<< $i; done
cria_conteudo "$HOME/.local/share/icons/hicolor/16x16/apps/hefesto.png" 644 <<< x
touch "$HOME/.local/share/icons/hicolor/icon-theme.cache"
anota_efeito cache "$HOME/.local/share/icons/hicolor/icon-theme.cache"
cria_conteudo "$HOME/.cache/hefesto-dualsense4unix/x/VERSOES-ANTERIORES.txt" 644 <<< x
fechar_o_recibo
"""


@pytest.mark.parametrize("forca", ["", "--forca"])
def test_o_desinstalar_tira_o_que_tem_o_sha_do_recibo_e_deixa_e_cita_o_que_mudou(tmp_path, forca):
    casa = tmp_path / "lar"
    de_antes = [casa / ".config/systemd/user", casa / ".local/share"]
    for pasta in de_antes:
        pasta.mkdir(parents=True)
    assert _pelo_recibo(casa, GESTO_DO_INSTALL).returncode == 0
    recibo = casa / ".local/state/hefesto-dualsense4unix/recibo-do-install.tsv"
    alheio = tmp_path / "de-outro"
    alheio.write_text("fica")
    with recibo.open("a") as linhas:
        linhas.write(f"arquivo\tsistema\t{alheio}\t-\narquivo\tdados\t{casa}/x/../../de-outro\t-\n")
    mudado = casa / ".local/share/hefesto-dualsense4unix/glyphs/a.svg"
    mudado.write_text("mudei\n")
    (mudado.parents[1] / "mods").mkdir()
    (casa / ".config/autostart/dois.desktop").write_text("a janela liga e desliga\n")
    dito, chamadas = _desinstalar_pelo_recibo(
        casa, f"ler_o_recibo {forca}; tirar_pelo_recibo; tirar_o_lar_do_install\n"
              "tirar_as_pastas_do_recibo; os_que_mudaram", tmp_path / "bin")
    ficam = {"origem", "seis.service", ".cache/hefesto-dualsense4unix/x/VERSOES-ANTERIORES.txt"}
    if forca:
        assert dito == ""
    else:
        ficam |= {str(mudado.relative_to(casa)), str(recibo.relative_to(casa))}
        assert dito.split() == [str(mudado)]
        assert [linha.split("\t")[2] for linha in _texto(recibo).splitlines()] == [
            str(mudado.parents[1]), str(mudado.parent), str(mudado)]
    assert {str(c.relative_to(casa)) for c in casa.rglob("*") if not c.is_dir()} == ficam and alheio.exists()
    vazias = sorted(c for c in casa.rglob("*") if c.is_dir() and not list(c.iterdir()))
    assert vazias == (de_antes if forca else de_antes[:1])
    assert chamadas == "systemctl --user disable seis.service\n"


def test_o_sistema_so_perde_o_que_o_desinstalar_conhece_e_nao_mudou(tmp_path):
    casa = tmp_path / "lar"
    casa.mkdir()
    _, chamadas = _desinstalar_pelo_recibo(
        casa, "MUDARAM[/etc/hefesto-b]=1; tirar_do_sistema /etc/hefesto-a /etc/hefesto-b\n"
              "tirar_do_sistema /etc/hefesto-b", tmp_path / "bin")
    assert chamadas == "sudo rm -f /etc/hefesto-a\n"


def _fonte_do_pipewire(tmp_path, estraga="", ensaio=0):
    texto = _texto(RAIZ / "install.sh")
    trecho = texto[texto.index("_pw_entrega_confere() {"):texto.index("install_pipewire_da_casa() {")]
    repo, fonte, chave = tmp_path / "repo", tmp_path / "apt/casa.sources", tmp_path / "chaves/casa.gpg"
    for arquivo in (repo / "InRelease", fonte, chave):
        arquivo.parent.mkdir(exist_ok=True)
        arquivo.write_text("x")
    somas = ""
    for nome in ("libpipewire_1.0-2_amd64.deb", "wireplumber_0.5-2_amd64.deb"):
        (repo / nome).write_text(nome)
        somas += f"{hashlib.sha256(nome.encode()).hexdigest()}  {nome}\n"
    (repo / "SHA256SUMS").write_text(somas)
    estragos = {"deb": lambda: (repo / nome).write_text("trocado"), "fonte": fonte.unlink, "chave": chave.unlink,
                "assinatura": (repo / "InRelease").unlink, "vazio": lambda: (repo / "SHA256SUMS").write_text("\n")}
    estragos.get(estraga, lambda: None)()
    marca = tmp_path / "construiu"
    (construtor := tmp_path / "construtor.sh").write_text(f'touch "{marca}"\nexit 1\n')
    pw = "1.0-3" if estraga == "revisão" else "1.0-2"
    feito = _pelo_recibo(tmp_path / "lar", f"""
{trecho}
warn() {{ echo "AVISO $*"; }}
_faria() {{ echo "FARIA $*"; }}
_faria_root() {{ echo "FARIA $*"; }}
sudo() {{ echo "SUDO $*"; return 1; }}
_pw_versao_ii() {{ echo '1.0-2~hefesto1'; }}
_pw_da_casa_serve_aqui() {{ return 0; }}
_pw_fonte_no_curado "{construtor}" "$HOME/cache" "$HOME/cache/pipewire-backport" "$HOME/cache/log" {pw} 0.5-2
""", _PW_REPO=str(repo), _PW_FONTE=str(fonte), _PW_CHAVE=str(chave), DRY_RUN=str(ensaio))
    assert feito.returncode == 0 and "SUDO" not in feito.stdout, feito.stdout + feito.stderr
    return feito.stdout, marca.exists()


@pytest.mark.parametrize("ensaio", [0, 1])
def test_o_pipewire_ja_publicado_e_inteiro_nao_se_constroi_de_novo(tmp_path, ensaio):
    (tmp_path / "lar").mkdir()
    dito, construiu = _fonte_do_pipewire(tmp_path, ensaio=ensaio)
    assert not construiu and "já é fonte do apt" in dito and not re.search("AVISO|FARIA", dito)


@pytest.mark.parametrize("estraga", ["deb", "fonte", "chave", "assinatura", "vazio", "revisão"])
def test_o_pipewire_publicado_pela_metade_ou_velho_volta_ao_construtor(tmp_path, estraga):
    (tmp_path / "lar").mkdir()
    dito, construiu = _fonte_do_pipewire(tmp_path, estraga)
    assert construiu and "já é fonte do apt" not in dito


def test_o_desinstalar_segue_sem_o_registro_da_linha_de_partida(tmp_path):
    linha = re.search(r"(?m)^_quirk_de=.*$", _texto(RAIZ / "uninstall.sh"))[0]
    feito = subprocess.run(["bash", "-c", f"set -euo pipefail\n{linha}\necho segue"], capture_output=True, text=True,
                           env={**os.environ, "HOME": str(tmp_path)}, check=False)
    assert (feito.returncode, feito.stdout) == (0, "segue\n")


@pytest.mark.parametrize("instalado", [False, True])
def test_perguntar_pelo_flatpak_antigo_nao_cria_o_repositorio_dele(tmp_path, instalado):
    dados, binario = tmp_path / "lar/.local/share", tmp_path / "bin/flatpak"
    dados.mkdir(parents=True)
    binario.parent.mkdir()
    binario.write_text(f'#!/bin/sh\nmkdir -p "{dados}/flatpak/repo"\necho "$*"\n')
    binario.chmod(0o755)
    if instalado:
        (dados / "flatpak/app/br.andrefarias.Hefesto").mkdir(parents=True)
    tira = _texto(RAIZ / "uninstall.sh")
    tira = tira[tira.index("HEFESTO_FLATPAK_APP_IDS=("):tira.index('    _fp_home="${HOME}/.var/app/')]
    tira = tira[:tira.rindex("for _fp_id in")].replace(">/dev/null 2>&1", "")
    avisa = _trecho("APP_ID_FLATPAK_ANTIGO=", "fi", True)
    limpo = {k: v for k, v in os.environ.items() if k not in ("XDG_DATA_HOME", "FLATPAK_USER_DIR")}
    feito = subprocess.run(["bash", "-c", f"set -euo pipefail\nlog() {{ :; }}\n{tira}\n{avisa}"], capture_output=True,
                           text=True, check=True, env={**limpo, "HOME": str(tmp_path / "lar"),
                                                       "PATH": f"{binario.parent}:{os.environ['PATH']}"})
    gestos = re.findall(r"uninstall --user (?:-y )?br\S+", feito.stdout)
    assert gestos == ["uninstall --user -y br.andrefarias.Hefesto", "uninstall --user br.andrefarias.Hefesto"][:2 * instalado]
    assert (dados / "flatpak").exists() is instalado


def test_o_desinstalar_nao_espera_a_pergunta_surda_ao_adaptador(tmp_path):
    surdo = tmp_path / "btmgmt"
    surdo.write_text("#!/bin/sh\ntrap '' TERM\nexec sleep 25\n")
    surdo.chmod(0o755)
    linha = re.search(r"(?m)^ *mapfile -t _hcis < <\(timeout .*btmgmt info.*$", _texto(RAIZ / "uninstall.sh"))[0]
    feito = subprocess.run(["bash", "-c", f"set -euo pipefail\n{linha.replace(' 5 btmgmt', ' 0.2 btmgmt')}\necho segue"],
                           capture_output=True, text=True, timeout=12, check=False,
                           env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"})
    assert feito.stdout == "segue\n"


OS_QUE_O_ROOT_CONHECE = f'source "{LAR_DO_INSTALL}"\nprintf "%s\\n" "${{ROOT_PELO_RECIBO[@]}}"'
CAMADAS = re.findall(r'(?m)^    "install_\w+_host:([\w-]+)"$', INSTALL.read_text(encoding="utf-8"))


def test_todo_arquivo_que_o_install_poe_no_sistema_o_desinstalar_conhece(tmp_path):
    texto = _texto(RAIZ / "install.sh").replace("\\\n", " ")
    linhas = re.findall(r"(?m)^.*(?:\bcria_\w+|\banota_efeito|\blocal |^_PW_\w+=).*$", texto)
    poe = {c for linha in linhas for c in re.findall(r"(?<![\w.}])/(?:etc|var/lib)/[\w./-]*hefesto[\w.-]*", linha)}
    do_install = len(poe)
    dito = _pelo_recibo(tmp_path, f'ROOT_DIR="{RAIZ}"; source "{CAMADA_DE_MAQUINA}"\n'
                        'o_que_o_filho_cria "${ROOT_DIR}/scripts/install_udev.sh" --disable-usb-audio\n'
                        + "\n".join(f"o_que_a_camada_cria {c}" for c in CAMADAS), DRY_RUN="1")
    assert dito.returncode == 0, dito.stderr
    poe |= {c for r, c, t in _linhas_do("CRIA", dito.stdout) if r in ("udev", "sistema") and (
        t != "pasta" or c.endswith("/receitas"))}
    conhece = _pelo_recibo(tmp_path, OS_QUE_O_ROOT_CONHECE).stdout.split()
    assert do_install > 6 and len(poe) > 60 and sorted(poe - set(conhece)) == []
    filhos = "".join(_texto(RAIZ / "scripts" / f) for f in FILHOS_DO_INSTALL)
    assert [c for c in conhece if c not in poe and c.rsplit("/", 1)[1] not in filhos] == []
    assert len(conhece) == len(set(conhece))


MAQUINA_DE_MENTIRA = """
umask 077
for u in bt-ponte placa atualizador; do printf 'x\\n' > "$TMPDIR/$u"; done
bash "$ROOT_DIR/scripts/install_udev.sh" > /dev/null
source "$ROOT_DIR/scripts/lib/camada_de_maquina.sh"
for u in bt-ponte placa atualizador; do _gravar_regra_do_sudo "$TMPDIR/$u" "/etc/sudoers.d/49-hefesto-$u"; done
_instalar_as_receitas_do_atualizador /usr/local/lib/hefesto-dualsense4unix/receitas
for c in broker trava-do-radio bt-res bt-agent bt-ponte placa atualizador dkms-nintendo dkms-uhid \\
         dkms-playstation wifi-usb; do
    o_que_a_camada_cria "$c"
done
cria_pasta sudo /var/lib/hefesto-dualsense4unix/bt-bonds 700
fechar_o_recibo
"""


def _numa_maquina_de_mentira(tmp_path, gesto, **ambiente):
    raiz, lar, arvore, binarios = (tmp_path / n for n in ("raiz", "lar", "arvore", "bin"))
    if not arvore.exists():
        for pasta in (lar, arvore, binarios, raiz / "etc/NetworkManager", raiz / "etc/sudoers.d", tmp_path / "tmp"):
            pasta.mkdir(parents=True)
        for nome in ("assets", "src"):
            (arvore / nome).symlink_to(RAIZ / nome)
        for fonte in [*(RAIZ / "scripts").glob("*.sh"), *(RAIZ / "scripts").glob("*.py"),
                      *(RAIZ / "scripts/lib").glob("*.sh")]:
            (alvo := arvore / fonte.relative_to(RAIZ)).parent.mkdir(parents=True, exist_ok=True)
            alvo.write_text(_DO_SISTEMA.sub(lambda m: f"{raiz}/{m[1]}/", _texto(fonte)))
        for nome, corpo in {"sudo": 'while [ "${1#-}" != "$1" ]; do shift; done\n'
                                    'n=$#; while [ "$n" -gt 0 ]; do a=$1; shift; n=$((n - 1)); case "$a" in -o|-g) shift;'
                                    ' n=$((n - 1)) ;; *) set -- "$@" "$a" ;; esac; done\n'
                                    'echo "$*" >> "$CHAMADAS"\ncase "$1" in install|rm|rmdir|mv|cp|chmod|test|sha256sum|true)'
                                    ' exec "$@" ;; esac\n',
                            "install": f'for a; do case "$a" in "{raiz}"/*) mkdir -p "${{a%/*}}" ;; esac; done\n'
                                       'PATH=/usr/bin:/bin\nexec install "$@"\n',
                            **dict.fromkeys(("systemctl", "udevadm", "modprobe", "visudo", "groupadd"), "exit 0\n")}.items():
            (binarios / nome).write_text(f"#!/bin/sh\n{corpo}")
            (binarios / nome).chmod(0o755)
    gesto = _DO_SISTEMA.sub(lambda m: f"{raiz}/{m[1]}/", gesto)
    feito = subprocess.run(["bash", "-c", f"set -euo pipefail\n{gesto}"], capture_output=True, text=True,
                           check=False, timeout=120, env={
                               "PATH": f"{binarios}:/usr/bin:/bin", "HOME": str(lar), "ROOT_DIR": str(arvore),
                               "TMPDIR": str(tmp_path / "tmp"), "CHAMADAS": str(tmp_path / "chamadas"),
                               "LC_ALL": "C.UTF-8", "HEFESTO_NM_ETC": str(raiz / "etc/NetworkManager"), **ambiente})
    assert feito.returncode == 0, feito.stdout + feito.stderr
    return raiz, lar / ".local/state/hefesto-dualsense4unix/recibo-do-install.tsv", feito.stdout


DESINSTALAR_PELO_RECIBO = """
source "$ROOT_DIR/scripts/lib/recibo_do_install.sh"
source "$ROOT_DIR/scripts/lib/o_lar_do_install.sh"
ler_o_recibo
""" + "".join(re.findall(r"(?m)^ *(sudo rm -rf /usr/local/lib/hefesto-dualsense4unix/receitas .*\n)", _texto(RAIZ / "uninstall.sh")))


def test_o_que_os_filhos_criam_no_sistema_e_o_que_o_recibo_diz_e_o_desinstalar_devolve(tmp_path):
    raiz, recibo, _ = _numa_maquina_de_mentira(tmp_path, MAQUINA_DE_MENTIRA)
    linhas = [linha.split("\t") for linha in _texto(recibo).splitlines()]
    no_recibo = {c: t for t, r, c, _ in linhas if r in ("udev", "sistema")}
    receitas = raiz / "usr/local/lib/hefesto-dualsense4unix/receitas"
    apareceu = {str(c) for c in raiz.rglob("*") if receitas not in c.parents} - {
        str(raiz / p) for p in ("etc", "etc/NetworkManager", "etc/sudoers.d")}
    assert len(apareceu) > 60 and apareceu == set(no_recibo) - {str(raiz)}
    modos = {c: (raiz / c).stat().st_mode & 0o777 for c in (
        "etc/udev/rules.d", "etc/udev/rules.d/71-uhid.rules", "etc/sudoers.d/49-hefesto-placa",
        "usr/local/lib/hefesto-dualsense4unix", "usr/local/lib/hefesto-dualsense4unix/acionador-raiz",
        "var/lib/hefesto-dualsense4unix", "var/lib/hefesto-dualsense4unix/bt-bonds")}
    assert list(modos.values()) == [0o755, 0o644, 0o440, 0o755, 0o755, 0o755, 0o700]
    alheio = raiz / "etc/udev/rules.d/60-de-outro.rules"
    _gravar(alheio, "de outro\n")
    with recibo.open("a") as mais:
        mais.write(f"arquivo\tudev\t{alheio}\t-\npasta\tsistema\t{tmp_path / 'bin'}\t-\n")
    mudada = raiz / "etc/udev/rules.d/71-uhid.rules"
    with mudada.open("a") as regra:
        regra.write("# minha\n")
    _, _, dito = _numa_maquina_de_mentira(tmp_path, DESINSTALAR_PELO_RECIBO + (
        "tirar_pelo_recibo; tirar_as_pastas_do_recibo; os_que_mudaram"))
    assert dito.split() == [str(mudada)]
    assert {c for c in raiz.rglob("*") if not c.is_dir()} == {alheio, mudada}
    vazias = sorted(c.name for c in raiz.rglob("*") if c.is_dir() and not list(c.iterdir()))
    assert vazias == ["NetworkManager", "sudoers.d"]


def test_a_pasta_do_meio_nasce_aberta_com_o_install_que_segue_o_umask(tmp_path):
    ajudante = re.search(r"(?ms)^_build_install_cmd\(\) \{.*?^\}$", _texto(RAIZ / "scripts/install-host-udev.sh"))[0]
    raiz, _, _ = _numa_maquina_de_mentira(tmp_path, f"""umask 022
mkdir -p /usr/share/alsa/ucm2 "$TMPDIR/sys/bus/usb/devices" "$TMPDIR/sys/0000:00:14.0/usb1"
echo conf.d > /usr/share/alsa/ucm2/ucm.conf
ln -s ../../../0000:00:14.0/usb1 "$TMPDIR/sys/bus/usb/devices/usb1"
umask 077
bash "$ROOT_DIR/scripts/install_ucm_dualsense.sh" --raiz-ucm /usr/share/alsa/ucm2 --sysfs "$TMPDIR/sys" > /dev/null
RULES=() RULES_DEST=/etc/udev/rules.d REGRA_DO_NO_VELHA=velha DISPARO_SH=/dev/null BROKER_SESSION_UID=0
MODLOAD_SRC= SNDQUIRK_SRC= BTUSB_SRC= HIDNINTENDO_SRC= HIDPLAYSTATION_SRC= BROKER_INSTALL_OK=0 BTRES_INSTALL_OK=1
BTRES_SCRIPTS_SRC="$ROOT_DIR/scripts" BTRES_UNIT_SRC="$ROOT_DIR/assets/systemd"
{ajudante}
bash -c "$(_build_install_cmd)" > /dev/null
""")
    nossas = ("usr/share/alsa/ucm2/USB-Audio/Hefesto", "usr/share/alsa/ucm2/conf.d/USB-Audio",
              "usr/local/lib/hefesto-dualsense4unix", "var/lib/hefesto-dualsense4unix",
              "var/lib/hefesto-dualsense4unix/bt-bonds")
    assert [(raiz / c).stat().st_mode & 0o777 for c in nossas] == [0o755] * 4 + [0o700]


def test_com_as_regras_do_udev_mantidas_os_alvos_delas_ficam(tmp_path):
    raiz, _, _ = _numa_maquina_de_mentira(tmp_path, MAQUINA_DE_MENTIRA)
    _numa_maquina_de_mentira(tmp_path, DESINSTALAR_PELO_RECIBO + (
        "ficam_com_o_udev; tirar_pelo_recibo; tirar_as_pastas_do_recibo"))
    casa = "usr/local/lib/hefesto-dualsense4unix"
    ficou = {str(c.relative_to(raiz)) for c in raiz.rglob("*") if not c.is_dir()}
    regras = {c for c in ficou if c.startswith("etc/udev/rules.d/")}
    assert len(regras) == 16 and ficou - regras == {
        f"{casa}/bt_nosniff_now.sh", f"{casa}/bt_bonds_snapshot.sh", "etc/modules-load.d/hefesto-dualsense4unix.conf",
        "etc/systemd/system/hefesto-bt-bonds-snapshot.service"}
    assert (raiz / "var/lib/hefesto-dualsense4unix").is_dir()


def test_a_regra_do_sudo_numa_pasta_que_a_conta_nao_le_entra_no_recibo_e_sai(tmp_path):
    abre = 'chmod 755 /etc/sudoers.d 2>/dev/null || true\n'
    fecha = 'chmod 000 /etc/sudoers.d\nsudo() { chmod 755 /etc/sudoers.d; command sudo "$@"; local r=$?; ' \
            '[[ ! -d /etc/sudoers.d ]] || chmod 000 /etc/sudoers.d; return "$r"; }\n'
    regra = "/etc/sudoers.d/49-hefesto-placa"
    raiz, recibo, _ = _numa_maquina_de_mentira(
        tmp_path, 'source "$ROOT_DIR/scripts/lib/recibo_do_install.sh"\n'
                  f'sudo install -Dm440 "$ROOT_DIR/scripts/install_udev.sh" {regra}\n{fecha}'
                  f'[[ ! -e {regra} ]]\nanota_efeito arquivo {regra}\nfechar_o_recibo\n{abre}')
    tipo, _, caminho, sha = _texto(recibo).splitlines()[-1].split("\t")
    assert (tipo, caminho) == ("arquivo", f"{raiz}{regra}") and re.fullmatch("[0-9a-f]{64}", sha)
    _numa_maquina_de_mentira(tmp_path, fecha + DESINSTALAR_PELO_RECIBO + f"tirar_pelo_recibo\n{abre}")
    assert not (raiz / regra[1:]).exists()
    assert _texto(RAIZ / "uninstall.sh").count("if existe_no_disco /etc/sudoers.d/49-hefesto-") == 3


@pytest.mark.parametrize("recibo, le", [
    ("", False), ("arquivo\tbin\tCASA/.local/bin/um", False), ("arquivo\tbin\tCASA/.local/bin/um\t12ab", False),
    ("arquivo\tbin\tCASA/.local/bin/dois\t-\narquivo\tbin\tCASA/.local/bin/um\t12ab", True),
    ("formato\t9\nnovidade\tbin\tCASA/.local/bin/um\t-\tmais\n", False)])
def test_recibo_ausente_cortado_ou_de_outra_versao_limpa_como_a_lista_a_mao(tmp_path, recibo, le):
    casa = tmp_path / "lar"
    alvos = [casa / ".local/bin/hefesto-dualsense4unix", casa / ".config/autostart/hefesto-dualsense4unix-tray.desktop"]
    for alvo in alvos:
        alvo.parent.mkdir(parents=True)
        alvo.write_text("x")
    arquivo = casa / ".local/state/hefesto-dualsense4unix/recibo-do-install.tsv"
    arquivo.parent.mkdir(parents=True)
    arquivo.write_text(recibo.replace("CASA", str(casa)))
    dito, _ = _desinstalar_pelo_recibo(
        casa, 'ler_o_recibo && echo leu || echo velho\ntirar_pelo_recibo; tirar_o_lar_do_install\n'
              'tirar_as_pastas_do_recibo; os_que_mudaram', tmp_path / "bin")
    assert dito.split() == ["leu" if le else "velho"]
    assert not [a for a in alvos if a.exists()]


def test_o_install_que_volta_depois_de_um_recibo_cortado_nao_estraga_a_linha_nova(tmp_path):
    casa = tmp_path / "lar"
    recibo = casa / ".local/state/hefesto-dualsense4unix/recibo-do-install.tsv"
    recibo.parent.mkdir(parents=True)
    recibo.write_text(f"arquivo\tbin\t{casa}/.local/bin/um\t{'a' * 20}")
    assert _pelo_recibo(casa, 'cria_conteudo "$HOME/.local/bin/um" 644 <<< um\n'
                              'cria_conteudo "$HOME/.local/bin/dois" 644 <<< dois').returncode == 0
    dito, _ = _desinstalar_pelo_recibo(casa, "ler_o_recibo; os_que_mudaram; tirar_pelo_recibo\n"
                                         "tirar_as_pastas_do_recibo", tmp_path / "bin")
    assert dito == "" and not (casa / ".local/bin").exists()


def test_a_regra_do_no_mudada_a_mao_fica_aberta_quando_o_broker_sai():
    texto = _texto(RAIZ / "uninstall.sh")
    ramo = texto[texto.index('log "removendo udev rules + modules-load'):texto.index("_nome_velho=/etc")]
    assert re.search(r"tirar_do_sistema /etc/udev.*if mudou_depois_do_install /etc/udev/rules\.d/73-hefesto-ps5-controller"
                     r"\.rules; then\n +_abrir_a_regra_do_no_que_fica\n", ramo, re.S)
    assert '[[ "${REMOVE_UDEV}" -eq 1 ]] || ficam_com_o_udev\n' in texto


def test_sem_recibo_o_desinstalar_diz_que_segue_o_caminho_velho(tmp_path):
    casa = tmp_path / "lar"
    casa.mkdir()
    dito, _ = _desinstalar_pelo_recibo(casa, 'ler_o_recibo || echo "${RECIBO_DESDE_A_VERSAO}"', tmp_path / "bin")
    assert re.fullmatch(r"\d+(\.\d+){2,3}\n", dito)
    texto = _texto(RAIZ / "uninstall.sh")
    assert "sigo pelo caminho velho" in texto and 'ler_o_recibo "${FORCA}"' in texto
    chama = [texto.index(f"\n{g}\n") for g in (
        "tirar_pelo_recibo", "tirar_o_lar_do_install", "tirar_as_pastas_do_recibo")]
    assert chama == sorted(chama)


MINUTO = 60.0


def test_seiscentas_paradas_em_dezesseis_minutos_avisam():
    linha = cmd_doctor._linha_do_atraso(
        {"poll.laco.lentas": 626, "poll.laco.pior_us": 690_100, "poll.laco.lenta.sleep": 690_100},
        vida_s=16 * MINUTO,
    )
    assert linha is not None
    assert linha[0] == "[WARN]"
    assert "626 paradas acima de 100 ms" in linha[1]
    assert "por minuto em 16,0 min de serviço" in linha[1]
    assert "janelas e bandejas abertas e as extensões" in linha[1]


def test_tres_paradas_em_uma_hora_ficam_ok():
    linha = cmd_doctor._linha_do_atraso({"poll.laco.lentas": 3}, vida_s=60 * MINUTO)
    assert linha is not None and linha[0] == "[ OK ]"


def _tag_do_atraso(paradas, vida_s):
    linha = cmd_doctor._linha_do_atraso({"poll.laco.lentas": paradas}, vida_s=vida_s)
    assert linha is not None
    return linha[0]


def test_as_paradas_da_subida_nao_acusam_e_sem_a_vida_so_informa():
    assert _tag_do_atraso(4, 2 * MINUTO) == "[ OK ]"
    assert _tag_do_atraso(626, None) == "[INFO]"
    assert _tag_do_atraso(0, None) == "[ OK ]"


def test_as_esperas_da_fila_contam_na_taxa():
    linha = cmd_doctor._linha_do_atraso(
        {"poll.laco.lentas": 0, "poll.pool.lentas": 300}, vida_s=20 * MINUTO
    )
    assert linha is not None and linha[0] == "[WARN]"


def test_o_tique_com_parte_pesada_acima_do_orcamento_avisa():
    def linha(medidos, estouros):
        return cmd_doctor._linha_do_tique(
            {"poll.tique.medidos": medidos, "poll.tique.estouros": estouros}
        )

    pesado, leve, pouco_medido = linha(47687, 1786), linha(47687, 3), linha(100, 40)
    assert pesado is not None and pesado[0] == "[WARN]"
    assert pesado[1].startswith("tique do laço: 1786 de 47687 acima de 16,7 ms")
    assert leve is not None and leve[0] == "[ OK ]"
    assert pouco_medido is not None and pouco_medido[0] == "[ OK ]"


class _Cliente:
    def __init__(self, contadores):
        self._contadores = contadores

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_a: Any):
        return None

    async def call(self, metodo, *_a: Any, **_k: Any):
        if metodo == "daemon.state_full":
            return {"counters": self._contadores}
        return {"profiles": []} if metodo == "profile.list" else {"paused": False}


def _as_linhas_do_daemon(monkeypatch, contadores, vida_s):
    chamadas = []

    def vida():
        chamadas.append(1)
        return vida_s

    monkeypatch.setattr(ipc_client.IpcClient, "connect", lambda *_a, **_k: _Cliente(contadores))
    monkeypatch.setattr(cmd_doctor, "_vida_do_servico_s", vida)
    return asyncio.run(cmd_doctor._daemon_checks()), chamadas


def test_o_doctor_le_a_vida_da_unit_so_quando_ha_parada(monkeypatch):
    linhas, chamadas = _as_linhas_do_daemon(
        monkeypatch, {"poll.laco.lentas": 626, "poll.pool.lentas": 0}, vida_s=16 * MINUTO
    )
    do_atraso = [(t, m) for t, m in linhas if m.startswith("atraso do serviço")]
    assert do_atraso and do_atraso[0][0] == "[WARN]"
    assert chamadas == [1]
    linhas, chamadas = _as_linhas_do_daemon(monkeypatch, {"poll.laco.lentas": 0}, vida_s=None)
    assert chamadas == []
    assert [t for t, m in linhas if m.startswith("atraso do serviço")] == ["[ OK ]"]


def test_a_vida_ilegivel_diz_o_motivo_e_nao_acusa(monkeypatch):
    def _sem_systemctl():
        raise FileNotFoundError("systemctl")

    monkeypatch.setattr(
        ipc_client.IpcClient, "connect", lambda *_a, **_k: _Cliente({"poll.laco.lentas": 626})
    )
    monkeypatch.setattr(cmd_doctor, "_vida_do_servico_s", _sem_systemctl)
    linhas = asyncio.run(cmd_doctor._daemon_checks())
    assert ("[INFO]", "vida do serviço ilegível (FileNotFoundError)") in linhas
    do_atraso = [(t, m) for t, m in linhas if m.startswith("atraso do serviço")]
    assert do_atraso == [("[INFO]", do_atraso[0][1])]
    assert do_atraso[0][1].endswith("sem a vida do serviço, sem taxa")


def _o_sh_de_mentira(pasta, falhas, avisos, rc):
    sh = pasta / "doctor.sh"
    _gravar(sh, "printf '[WARN] um aviso do script\\n'\n"
        'if [ -n "${HEFESTO_DOCTOR_CONTAGEM:-}" ]; then\n'
        f'  echo "{falhas} {avisos}" > "$HEFESTO_DOCTOR_CONTAGEM"\n'
        "else\n"
        f"  echo ' Diagnóstico: tudo OK ({avisos} aviso(s))'\n"
        "fi\n"
        f"exit {rc}\n")
    return sh


def _o_doctor_com(monkeypatch, pasta, *, do_script, do_daemon, args=()):
    async def _checks():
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


def _linhas_i17(saida):
    return [linha for linha in saida.splitlines() if linha.strip()]


def test_o_veredito_e_uma_linha_so_no_fim_e_soma_o_script_e_os_blocos(monkeypatch, tmp_path):
    r = _o_doctor_com(
        monkeypatch, tmp_path, do_script=(0, 12, 0), do_daemon=[("[WARN]", "um aviso do bloco")]
    )
    linhas = _linhas_i17(r.output)
    assert r.exit_code == 1
    assert linhas[-1] == "Diagnóstico: 13 avisos, nenhuma falha. Código de saída 1: só avisos."
    assert not any("tudo OK" in linha for linha in linhas)
    assert sum(linha.startswith("Diagnóstico:") for linha in linhas) == 1


def test_um_aviso_so_nos_blocos_diz_um_aviso(monkeypatch, tmp_path):
    r = _o_doctor_com(
        monkeypatch, tmp_path, do_script=(0, 0, 0), do_daemon=[("[WARN]", "um aviso do bloco")]
    )
    ultima = _linhas_i17(r.output)[-1]
    assert ultima == "Diagnóstico: 1 aviso, nenhuma falha. Código de saída 1: só avisos."


def test_aviso_so_do_script_entra_na_conta_e_nao_muda_o_codigo(monkeypatch, tmp_path):
    r = _o_doctor_com(monkeypatch, tmp_path, do_script=(0, 2, 0), do_daemon=[("[ OK ]", "x")])
    assert r.exit_code == 0
    ultima = _linhas_i17(r.output)[-1]
    assert ultima.startswith("Diagnóstico: 2 avisos, nenhuma falha. Código de saída 0")


def test_aviso_so_dos_perfis_nao_e_dito_como_do_script(monkeypatch, tmp_path):
    r = _o_doctor_com(monkeypatch, tmp_path, do_script=(0, 0, 0), do_daemon=[("[ OK ]", "x")])
    assert r.exit_code == 0

    def _perfis_com_aviso():
        cmd_doctor._bloco("perfis", [("[WARN]", "perfil sem jogo")])
        return False

    monkeypatch.setattr(cmd_doctor, "_print_bloco_perfis", _perfis_com_aviso)
    r = CliRunner().invoke(app, ["doctor"])
    assert r.exit_code == 0
    assert _linhas_i17(r.output)[-1] == (
        "Diagnóstico: 1 aviso, nenhuma falha. Código de saída 0: esses avisos não mudam o código."
    )


def test_falha_do_script_e_do_bloco_somam_e_o_codigo_e_dois(monkeypatch, tmp_path):
    r = _o_doctor_com(
        monkeypatch, tmp_path, do_script=(1, 2, 1), do_daemon=[("[FAIL]", "serviço parado")]
    )
    assert r.exit_code == 2
    assert _linhas_i17(r.output)[-1] == "Diagnóstico: 2 falhas e 2 avisos. Código de saída 2: há falha."


def test_sem_aviso_nem_falha_o_codigo_e_zero(monkeypatch, tmp_path):
    r = _o_doctor_com(monkeypatch, tmp_path, do_script=(0, 0, 0), do_daemon=[("[ OK ]", "x")])
    assert r.exit_code == 0
    assert _linhas_i17(r.output)[-1] == "Diagnóstico: nenhum aviso e nenhuma falha. Código de saída 0."


def test_o_json_segue_so_a_lista_dos_blocos(monkeypatch, tmp_path):
    r = _o_doctor_com(
        monkeypatch, tmp_path, do_script=(0, 0, 0), do_daemon=[("[WARN]", "x")], args=("--json",)
    )
    do_daemon = [a["mensagem"] for a in json.loads(r.stdout) if a["bloco"] == "daemon (via IPC)"]
    assert do_daemon == ["x"]


def test_o_script_so_imprime_o_veredito_dele_rodado_sozinho():
    texto = _texto(RAIZ / "scripts" / "doctor.sh")
    fecho = texto[texto.rindex('if [[ -n "${HEFESTO_DOCTOR_CONTAGEM:-}" ]]; then') :]
    fecho = fecho[: fecho.index("\n}\n")]
    antes, _fi, depois = fecho.partition("else")
    assert "Diagnóstico:" not in antes
    assert re.search(r"Diagnóstico: tudo OK", depois)
    assert 'printf \'%d %d\\n\' "${FAILS}" "${WARNS}"' in antes


def _amb(tmp_path, saidas, env=None):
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
    _gravar(conf, '"Outra"\n{\n}\n')
    ((tag, msg),) = cf.linhas_do_doctor(
        _amb(tmp_path, {}), [c for c in cf.CONTRATOS if c.id == "steam-localconfig"]
    )
    assert tag == "[WARN]" and "steam-localconfig" in msg
    _gravar(conf, '"UserLocalConfigStore"\n{\n}\n')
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
        _gravar(pasta / "localconfig.vdf", '"UserLocalConfigStore"\n{\n}\n')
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


def _o_sh_de_mentira_i19(pasta):
    corpo = ["#!/usr/bin/env bash"]
    corpo += [f"printf '[WARN] controle %s sem pareamento\\n' '{f}'" for f in FORMAS_DO_ENDERECO]
    corpo += [
        f"printf '[FAIL] sem a pasta {HOME}/.config/hefesto (conta %s)\\n' '{CONTA}'",
        f"printf '[INFO] %s\\n' 'o stderr do script também: {ENDERECO}' >&2",
        "exit 1",
    ]
    sh = pasta / "doctor.sh"
    _gravar(sh, "\n".join(corpo) + "\n")
    return sh


@pytest.fixture
def conta(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", HOME)
    monkeypatch.setenv("LOGNAME", CONTA)
    monkeypatch.setenv("USER", CONTA)
    sh = _o_sh_de_mentira_i19(tmp_path)
    monkeypatch.setattr(cmd_doctor, "_find_doctor_sh", lambda: sh)
    return sh


def _rodar_o_sh(capfd, para_colar):
    cmd_doctor._SAIDA.para_colar = para_colar
    try:
        rc = cmd_doctor._rodar_o_doctor_sh(fix=False, quiet=False)
    finally:
        cmd_doctor._SAIDA.para_colar = False
    saida = capfd.readouterr()
    return rc, saida.out + saida.err


def test_a_saida_de_colar_do_doctor_sh_nao_traz_endereco_nem_conta(conta, capfd):
    rc, saida = _rodar_o_sh(capfd, para_colar=True)
    assert rc == cmd_doctor._GRAVIDADE_FAIL
    assert not _O_MIOLO.search(saida)
    assert CONTA not in saida
    assert HOME not in saida
    assert "~/.config/hefesto" in saida
    assert saida.count(ENDERECO_NA_PERNA) == 2
    assert "o stderr do script também" in saida


def test_sem_a_opcao_a_saida_segue_igual(conta, capfd):
    rc, saida = _rodar_o_sh(capfd, para_colar=False)
    assert rc == cmd_doctor._GRAVIDADE_FAIL
    for forma in FORMAS_DO_ENDERECO:
        assert forma in saida
    assert f"{HOME}/.config/hefesto" in saida
    assert CONTA in saida


BUSCTL_DOS_REBATIZADOS = """#!/bin/bash
[[ $1 == tree ]] && exec printf '/org/bluez/hci0/dev_AA_BB_CC_00_00_0%s\\n' 1 2 3 4
grep "^${3##*_} $5 " "${0%/*}/aparelhos" | cut -d' ' -f3-
"""


REBATIZADOS = """01 Name s "Pro Controller"
01 Alias s "Rio Manso"
01 RSSI n -50
02 Name s "DualSense Wireless Controller"
02 Alias s "DualSense da Lua"
02 RSSI n -80
02 Trusted b false
03 Alias s "Mar Alto"
03 Icon s "input-gaming"
03 Paired b true
04 Name s "Fone"
04 Alias s "Wireless Controller de mentira"
04 Icon s "audio-headset"
04 Trusted b false
""" + "".join(f"0{n} Connected b true\n" for n in (1, 2, 3, 4))


def test_o_exame_diz_o_nome_de_fabrica_do_controle_rebatizado(tmp_path, monkeypatch, capfd):
    script = _texto(RAIZ / "scripts/doctor.sh")
    funcoes = [re.search(rf"^{nome}\(\) \{{\n.*?^\}}\n", script, re.S | re.M).group(0) for nome in (
        "_dbus_bt_device_paths", "_dbus_bt_prop", "_bt_adaptadores", "_bt_e_da_linhagem",
        "_bt_nome_do_controle", "_bt_hospeda_linhagem", "check_bt_radio")]
    falas = [f"{nome}() {{ echo \"[{tag}] $*\"; }}\n" for nome, tag in (
        ("pass", " OK "), ("info", "INFO"), ("warn", "WARN"), ("fail", "FAIL"))]
    _gravar(tmp_path / "doctor.sh", "".join([
        *re.findall(r"^(?:OUIS|NOMES)_\w+=\(.*\)\n", script, re.M), *falas, *funcoes, "check_bt_radio\n",
        "_bt_hospeda_linhagem hci0 && echo o adaptador hospeda um Pro\n",
        "_bt_nome_do_controle aa:bb:cc:00:00:01\n"]))
    _gravar(tmp_path / "aparelhos", REBATIZADOS)
    for nome, corpo in (("busctl", BUSCTL_DOS_REBATIZADOS), ("hciconfig", "#!/bin/bash\n")):
        _gravar(tmp_path / nome, corpo)
        (tmp_path / nome).chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    monkeypatch.setenv("HEFESTO_BT_SYSFS_ROOT", str(tmp_path))
    monkeypatch.setattr(cmd_doctor, "_find_doctor_sh", lambda: tmp_path / "doctor.sh")
    _rc, saida = _rodar_o_sh(capfd, para_colar=True)
    assert "[ OK ] sinal do Pro Controller: RSSI -50 dBm" in saida
    assert "[WARN] sinal fraco do DualSense Wireless Controller (" in saida
    assert "[WARN] DualSense Wireless Controller (" in saida
    assert "[FAIL] controle (" in saida
    assert saida.endswith("o adaptador hospeda um Pro\nPro Controller\n")
    assert not [n for n in ("Rio Manso", "da Lua", "Mar Alto", "Fone", "de mentira") if n in saida]


def test_os_blocos_em_python_saem_na_mascara(conta, capsys):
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
        assert not _O_MIOLO.search(saida)
        assert CONTA not in saida and HOME not in saida
    assert ENDERECO_NA_PERNA in texto
    assert "~/.local/state" in texto


def test_a_opcao_chega_ao_comando(monkeypatch):
    pedidos = {}
    monkeypatch.setattr(cmd_doctor, "doctor_cmd", lambda **kw: pedidos.update(kw))
    resultado = CliRunner().invoke(app, ["doctor", "--para-colar"])
    assert resultado.exit_code == 0
    assert pedidos["para_colar"] is True
    CliRunner().invoke(app, ["doctor"])
    assert pedidos["para_colar"] is False


def _triagem():
    spec = importlib.util.spec_from_file_location(
        "triagem_do_doctor_para_colar", RAIZ / "scripts" / "github" / "triagem.py"
    )
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules["triagem_do_doctor_para_colar"] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def _corpo(doctor, rotulo="Saída do doctor"):
    campo = f"### {rotulo}\n\n```shell\n{doctor}\n```"
    return f"### O que aconteceu\n\nx\n\n{campo}\n\n### Mais\n\ny"


def test_a_triagem_pede_para_editar_a_issue_com_endereco_inteiro():
    t = _triagem()
    cru = f"[WARN] o controle {ENDERECO} está pela metade e o resto da saida"
    for acao in ("opened", "edited"):
        d = t.decidir(_corpo(cru), ["bug"], acao)
        assert d == {"adicionar": [t.ROTULO], "remover": [], "comentar": True, "endereco": True}
    assert "--para-colar" in t.COMENTARIO_DO_ENDERECO
    assert "edite a issue" in t.COMENTARIO_DO_ENDERECO


def test_a_triagem_aceita_a_saida_mascarada_e_tira_o_rotulo_depois_da_edicao():
    t = _triagem()
    mascarada = f"[WARN] o controle {ENDERECO_NA_PERNA} está pela metade e o resto da saida"
    assert t.decidir(_corpo(mascarada), ["bug"], "opened") == {
        "adicionar": [], "remover": [], "comentar": False,
    }
    assert t.decidir(_corpo(mascarada), ["bug", t.ROTULO], "edited") == {
        "adicionar": [], "remover": [t.ROTULO], "comentar": False,
    }
    for formulario in ("bug", "jogo"):
        texto = (RAIZ / f".github/ISSUE_TEMPLATE/{formulario}.yml").read_text(encoding="utf-8")
        rotulo = re.search(rf"label: ({t.CAMPO}.*)", texto)[1]
        assert t.decidir(_corpo(mascarada, rotulo), ["bug"], "opened")["adicionar"] == []
    cru = f"[WARN] o controle {ENDERECO} está pela metade e o resto da saida"
    assert t.decidir(_corpo(cru), ["bug", t.ROTULO], "edited") == {
        "adicionar": [], "remover": [], "comentar": False,
    }


def test_o_comentario_da_triagem_pede_o_doctor_de_colar():
    t = _triagem()
    assert "doctor --para-colar" in t.COMENTARIO


def test_o_shellcheck_recebe_um_arquivo_por_chamada(tmp_path):
    registro = tmp_path / "chamadas"
    falso = tmp_path / "shellcheck"
    _gravar(falso, '#!/bin/sh\nshift 2\necho "$#" >> "$REGISTRO"\n')
    falso.chmod(0o755)
    ambiente = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "REGISTRO": str(registro)}
    feito = subprocess.run(
        ["bash", "scripts/portoes.sh", "--so", "shellcheck"],
        cwd=RAIZ, env=ambiente, capture_output=True, text=True, timeout=120, check=False,
    )
    assert feito.returncode == 0
    chamadas = _texto(registro).split()
    assert len(chamadas) > 10 and set(chamadas) == {"1"}


MARCA = re.compile(r'urlopen\(|urlretrieve\(|(?<![\w-])curl +-|(?<![\w-])wget +-|"wheel", "--wheel-dir"'
                   r'|source --download-only')


ONDE = ("src", "scripts", "assets", "install.sh", "uninstall.sh")


PROPRIO = "src/hefesto_dualsense4unix/utils/o_que_se_baixa.py"
DA_BANCADA = {"scripts/bancada/vm.sh", "scripts/bancada/pacotes.py"}
SO_NO_GITHUB = {"scripts/ci/robo.py"}


def _arquivos():
    achados = []
    for nome in ONDE:
        alvo = RAIZ / nome
        if alvo.is_file():
            achados.append(alvo)
        else:
            achados += [p for p in sorted(alvo.rglob("*"))
                        if p.is_file() and p.suffix in (".py", ".sh")]
    return achados


def _que_baixam():
    return {str(p.relative_to(RAIZ)) for p in _arquivos()
            if str(p.relative_to(RAIZ)) != PROPRIO
            and MARCA.search(p.read_text(encoding="utf-8", errors="replace"))}


def test_todo_arquivo_que_baixa_esta_na_tabela():
    na_tabela = {b.baixa[0] for b in tabela.BAIXADOS}
    assert _que_baixam() - na_tabela == DA_BANCADA | SO_NO_GITHUB


def test_cada_entrada_aponta_para_codigo_que_existe():
    for b in (*tabela.BAIXADOS, *tabela.CRIADOS_EM_USO):
        for arquivo, trecho in (b.baixa, *([b.apaga] if b.apaga else [])):
            texto = (RAIZ / arquivo).read_text(encoding="utf-8", errors="replace")
            assert trecho and trecho in texto


def test_nada_baixado_fica_sem_dono_e_sem_prazo():
    for b in (*tabela.BAIXADOS, *tabela.CRIADOS_EM_USO):
        assert b.raiz in tabela.RAIZES
        assert b.prazo.strip()
        assert b.apaga or b.fica_porque.strip()
        assert not (b.sobra and b.apaga is None)


SEM_LINHA_PROPRIA = {
    "mora na pasta de configuração, que o --purge-config leva inteira ao backup": """
        controllers.json controller_masks.json maquina.json zeros-dos-sensores.json session.json active_profile.txt
        ultimo_jogo.json paused.flag freestyle_ligado.flag session-antes-da-escolha.json autoswitch_locked.flag
        native_mode.flag mouse_emulation.flag keyboard_emulation.flag navegacao_interna.flag arranjo_do_desktop.json
        big_picture.flag plugins.flag metrics.flag gamepad_emulation.flag gamepad_disabled.flag gamepad_caminho.flag
        coop_disabled.flag coop_enabled.flag DESLIGADO-pela-chave.flag gui_preferences.json
        launch_dialog_dismissed.json jogos_fora_do_pino.txt jogos_sem_wrapper.txt lista_de_exclusao.json
        camadas_da_steam_fora.env opcoes_por_jogo.txt steam_input_apps.txt mods.json mods-de-fabrica.json opcoes.json
        por-jogo.json opcoes-de-agora.json atalhos-dos-lancadores.json atualizador.json memoria_dos_jogos.json
        peso_da_mira_dos_jogos.json""",
    "mora na pasta de execução, que some no fim da sessão, ou na de reserva, no cache que o --purge-config apaga": """
        dono-do-p1 teclado-na-tela.json daemon.pid radio.lock cosmic_tray_warned.flag bandeja.vez abrir-do-lancador
        runtime mods.sock mods-estado.json vigia-do-laco.json""",
    "mora dentro de uma pasta que tem linha": """
        freestyle.json meu_perfil.json personalizado.json vitrine.json desfazer.log diario.log preparo.log
        python-sem-roda.json python-provado.txt LICENCA-DA-ORIGEM.txt caminhos.conf ritmo.conf
        .hefesto-proton-pin.json""",
    "é peça do install, que o recibo e o desinstalar tiram": """
        51-hefesto-dualsense-no-default-source.conf 54-hefesto-dualsense-alto-falante-nunca-dorme.conf
        55-hefesto-quem-ve-o-que.conf hefesto-btusb-no-autosuspend.conf DualSense-HiFi.conf""",
    "o produto não o grava no PC de quem usa": """
        indice.json hefesto-mod.json winevulkan.json PROVA-DA-FOTO.txt DualSense-PS5-HiFi.conf""",
}


def test_todo_arquivo_que_a_memoria_conhece_tem_linha_com_dono_ou_motivo():
    linhas = [b.caminho for b in (*tabela.BAIXADOS, *tabela.CRIADOS_EM_USO)]
    conhecidos = {Path(nome).name for nome in memoria.CLASSIFICACAO}
    isentos = [nome for nomes in SEM_LINHA_PROPRIA.values() for nome in nomes.split()]
    com_linha = {n for n in conhecidos if any(fnmatch.fnmatch(n, c) or n in c.split("/") for c in linhas)}
    assert conhecidos - com_linha == set(isentos) and len(isentos) == len(set(isentos))


PASTA_DE_ESTADO = r"(?:xdg_paths\.)?(?:state_dir|pasta_de_estado)\([^()]*\)"


def _que_o_codigo_grava_no_estado():
    vistos = set()
    for arquivo in (a for a in _arquivos() if a.name != "uninstall.sh" and "bancada" not in a.parts):
        texto = arquivo.read_text(encoding="utf-8", errors="replace")
        casas = "|".join([PASTA_DE_ESTADO, *(rf"\b{v}" for v in re.findall(rf"(\w+) = {PASTA_DE_ESTADO}\n", texto))])
        for literal, constante in re.findall(rf'(?:{casas})\)? / (?:"([^"]+)"|(\w+))', texto):
            vistos.add(literal or re.search(rf'^{constante}\b.*= "([^"]+)"', texto, re.M)[1])
        vistos |= set(re.findall(r"(?:STATE_HOME|\.local/state)[^\s\"/]*(?:/state\})?/hefesto-dualsense4unix/([\w.-]+)", texto))
        if arquivo.name == "storm_watch.sh":
            vistos |= set(re.findall(r"\$\{STATE_DIR\}/([\w.-]+)", texto))
    return vistos


def test_todo_arquivo_de_estado_que_o_codigo_grava_tem_linha_com_dono():
    vistos = _que_o_codigo_grava_no_estado()
    assert {"interface.log", "saida-de-reserva", "cmdline-owners.conf", "kernel-watch.religar"} <= vistos
    linhas = [b.caminho for b in (*tabela.BAIXADOS, *tabela.CRIADOS_EM_USO) if b.raiz == "estado"]
    assert {n for n in vistos if not any(fnmatch.fnmatch(n.removesuffix(".1"), c) for c in linhas)} == set()


def test_os_nomes_nao_se_repetem():
    nomes = [b.nome for b in (*tabela.BAIXADOS, *tabela.CRIADOS_EM_USO)]
    assert len(nomes) == len(set(nomes))


def test_o_baixado_no_estado_sai_pelo_nome_e_nao_cai_no_backup():
    desinstalar = _texto(RAIZ / "uninstall.sh")
    no_estado = [b for b in tabela.BAIXADOS if b.raiz == "estado"]
    assert PASTA_DA_VITRINE in {b.caminho for b in no_estado}
    for b in tabela.BAIXADOS:
        assert not b.apaga or "nenhum passo o nomeia" not in b.apaga[1]
    for b in no_estado:
        assert f"\n                {b.caminho})\n" in desinstalar


_RAIZ = Path(__file__).resolve().parents[2]


def test_com_jogo_aberto_a_frase_diz_que_os_controles_do_jogo_ficam():
    frase = rl.frase_do_recibo(rl.Recibo(barrado_por_jogo=True))
    assert "sem tirar os controles do jogo" in frase
    assert "próximo" not in frase
    assert frase == "Tem jogo aberto: o serviço voltou sem tirar os controles do jogo."


def test_com_jogo_aberto_o_recibo_nao_vira_recado_na_tela():
    assert rl.Recibo(barrado_por_jogo=True).falhou is False


@pytest.mark.parametrize("recibo,frase", [
    (rl.Recibo(), "Nenhum lançador estava aberto — não havia o que repor."),
    (rl.Recibo(estavam_abertos=("Steam",), repostos=("Steam",)), "Fechei e reabri: Steam."),
])
def test_sem_jogo_a_frase_nao_muda(recibo, frase):
    assert rl.frase_do_recibo(recibo) == frase


def test_a_frase_com_jogo_aberto_so_vale_com_o_deposito_e_a_graca():
    unit = _texto(_RAIZ / "assets" / "hefesto-dualsense4unix.service")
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


def _arquivos_com_systemctl():
    return sorted(
        str(arquivo.relative_to(RAIZ_I23))
        for arquivo in RAIZ_I23.rglob("*.py")
        if '"systemctl"' in arquivo.read_text(encoding="utf-8", errors="replace")
    )


def test_o_systemctl_nao_ganha_arquivo_novo():
    achados = _arquivos_com_systemctl()
    assert len(achados) <= TETO


def test_o_teto_acompanha_a_queda():
    assert len(_arquivos_com_systemctl()) == TETO


def test_as_acoes_e_o_doctor_so_chamam_pela_porta():
    for o_modulo in (daemon_actions, cmd_doctor):
        texto = _texto(Path(o_modulo.__file__))
        assert '"systemctl"' not in texto


@pytest.fixture
def pedidos(monkeypatch):
    vistos = []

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
    _gravar(antigo / "profiles" / "fps.json", "{}")
    _gravar(antigo / "native_mode.flag", "x")

    assert sorted(mlp.migrate_legacy_paths()["config"]) == ["native_mode.flag", "profiles/fps.json"]
    (novo / "profiles" / "fps.json").unlink()
    (novo / "native_mode.flag").unlink()

    assert mlp.migrate_legacy_paths() == {}
    assert not (novo / "profiles" / "fps.json").exists()
    assert not (novo / "native_mode.flag").exists()


def test_a_marca_nasce_mesmo_sem_nada_a_copiar(tmp_path, monkeypatch):
    antigo, novo = _lar(tmp_path, monkeypatch)
    assert mlp.migrate_legacy_paths() == {}
    _gravar(antigo / "session.json", "{}")
    assert mlp.migrate_legacy_paths() == {}
    assert not (novo / "session.json").exists()


def test_nome_desconhecido_de_outra_ferramenta_nao_se_copia(tmp_path, monkeypatch):
    antigo, novo = _lar(tmp_path, monkeypatch)
    _gravar(antigo / "autoria-vedados", "x")
    (antigo / "biblioteca-vedada").mkdir()
    _gravar(antigo / "biblioteca-vedada" / "a.json", "{}")
    _gravar(antigo / "profiles" / "notas.txt", "x")
    _gravar(antigo / "maquina.json", "{}")

    assert mlp.migrate_legacy_paths() == {"config": ["maquina.json"]}
    assert sorted(p.name for p in novo.iterdir() if not p.name.startswith(".")) == ["maquina.json"]


def test_o_que_o_produto_grava_e_e_de_quem_usa_viaja_e_o_que_o_install_refaz_nao(
    tmp_path, monkeypatch
):
    antigo, novo = _lar(tmp_path, monkeypatch)
    for nome in ("controllers.json", "gui_preferences.json", "zeros-dos-sensores.json",
                 "opcoes_por_jogo.txt", "gabinete.json"):
        _gravar(antigo / nome, "{}")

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


def _rodar_i25(arvore, *args: str):
    return subprocess.run([sys.executable, *args], cwd=arvore, capture_output=True, text=True,
                          check=False, timeout=60)


def _marcos_repetidos(texto, numero):
    blocos = re.split(r"(?m)^(?=  - titulo:)", texto)
    return "".join(re.sub(r"\d+(?:\.\d+){2,3}", numero, b) if re.search(r"recebe: (feita|aberta)\b", b)
                   else b for b in blocos)


@pytest.fixture
def arvore(tmp_path):
    raiz = tmp_path / "arvore"
    for o_rel in COPIAS:
        (raiz / o_rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(RAIZ / o_rel, raiz / o_rel)
    pyproject = raiz / "pyproject.toml"
    _gravar(pyproject, re.sub(r'(?m)^version\s*=\s*"[^"]+"', 'version = "0.9.5.7"',
                                _texto(pyproject), count=1))
    repo = raiz / ".github/repositorio.yml"
    _gravar(repo, re.sub(r'(?m)^(  serie: ).*$', r'\g<1>"0.9.5"', _marcos_repetidos(_texto(repo), "0.9.5.7")))
    return raiz


def _titulos(arvore):
    import yaml

    dados = yaml.safe_load(_texto(arvore / ".github/repositorio.yml"))
    achados = {}
    for m in dados["milestones"]:
        if m.get("recebe") in ("feita", "aberta"):
            achados.setdefault(m["recebe"], []).append(str(m["titulo"]))
    return achados


def test_a_regua_reprova_o_marco_fora_da_conta_da_versao(arvore):
    assert _titulos(arvore) == {"feita": ["0.9.5.7"], "aberta": ["0.9.5.7"]}
    r = _rodar_i25(arvore, "scripts/check_version_consistency.py")
    assert r.returncode == 1
    assert "`feita`" in r.stdout and "0.9.5.8" in r.stdout
    assert "`aberta`" in r.stdout and "0.9.5.9" in r.stdout


def test_gravar_a_versao_grava_os_marcos_da_serie_e_a_regua_aceita(arvore):
    r = _rodar_i25(arvore, "scripts/release/versao.py", "--raiz", str(arvore), "gravar", "0.9.5.8",
               "--data", "2026-12-14")
    assert r.returncode == 0
    assert _titulos(arvore) == {"feita": ["0.9.5.9"], "aberta": ["0.9.5.10"]}
    texto = _texto(arvore / ".github/repositorio.yml")
    assert "sai na versão 0.9.5.9." in texto and "para a versão 0.9.5.10." in texto
    r = _rodar_i25(arvore, "scripts/check_version_consistency.py")
    assert r.returncode == 0


def test_acertar_os_marcos_cura_o_arquivo_com_titulo_repetido(arvore):
    for args in (("init", "-q"), ("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                                  "--allow-empty", "-m", "base"), ("tag", "v0.9.5.7")):
        subprocess.run(["git", "-C", str(arvore), *args], check=True, capture_output=True)
    r = _rodar_i25(arvore, "scripts/github/aplicar.py", "--acertar-os-marcos",
               "--arquivo", str(arvore / ".github/repositorio.yml"), "--tags-de", str(arvore))
    assert r.returncode == 0
    assert _titulos(arvore) == {"feita": ["0.9.5.8"], "aberta": ["0.9.5.9"]}
    assert _rodar_i25(arvore, "scripts/check_version_consistency.py").returncode == 0


@pytest.fixture
def isolated_systemd_user(tmp_path, monkeypatch):
    xdg_config = tmp_path / "config"
    xdg_config.mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(xdg_config))
    monkeypatch.setattr(
        si, "executavel_do_produto", lambda: Path("/opt/hefesto/bin/hefesto-dualsense4unix")
    )
    return xdg_config / "systemd" / "user"


class DummyResult:
    def __init__(self, stdout=""):
        self.stdout = stdout
        self.returncode = 0


@pytest.fixture
def dummy_systemctl(monkeypatch):
    calls = []

    def fake_run(cmd, check=True, capture_output=True, text=True, **kwargs):
        calls.append(list(cmd))
        return DummyResult(stdout="active (running)\n")

    monkeypatch.setattr(si.subprocess, "run", fake_run)
    monkeypatch.setattr(si.shutil, "which", lambda _n: "/usr/bin/systemctl")
    return calls


def test_find_assets_dir_retorna_path_existente():
    assets = find_assets_dir()
    assert (assets / SERVICE_NORMAL).exists()


def test_install_copia_unit_sem_enable_por_default(isolated_systemd_user, dummy_systemctl):
    installer = ServiceInstaller()
    dst = installer.install()
    assert dst.name == SERVICE_NORMAL
    assert dst.parent == isolated_systemd_user
    assert dst.exists()
    assert "ExecStart=/opt/hefesto/bin/hefesto-dualsense4unix daemon start" in _texto(dst)

    cmds = [" ".join(c) for c in dummy_systemctl]
    assert any("daemon-reload" in c for c in cmds)
    assert not any(f"enable {SERVICE_NORMAL}" in c for c in cmds)


def test_install_enable_opt_in(isolated_systemd_user, dummy_systemctl):
    installer = ServiceInstaller()
    installer.install(enable=True)

    cmds = [" ".join(c) for c in dummy_systemctl]
    assert any(f"enable {SERVICE_NORMAL}" in c for c in cmds)


def test_uninstall_remove_arquivo(isolated_systemd_user, dummy_systemctl):
    isolated_systemd_user.mkdir(parents=True, exist_ok=True)
    (isolated_systemd_user / SERVICE_NORMAL).write_text("stub")

    installer = ServiceInstaller()
    removed = installer.uninstall()
    assert len(removed) == 1
    assert not (isolated_systemd_user / SERVICE_NORMAL).exists()


def test_uninstall_sem_nada_instalado(isolated_systemd_user, dummy_systemctl):
    installer = ServiceInstaller()
    removed = installer.uninstall()
    assert removed == []


def test_start_stop_restart_status(isolated_systemd_user, dummy_systemctl):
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
    isolated_systemd_user, dummy_systemctl
):
    installer = ServiceInstaller()
    text = installer.status_text()
    assert "não instalada" in text
    assert "install-service" in text


def test_status_text_concatena_stdout_e_stderr(isolated_systemd_user, monkeypatch):
    isolated_systemd_user.mkdir(parents=True, exist_ok=True)
    (isolated_systemd_user / SERVICE_NORMAL).write_text("dummy")

    class DualOutputResult:
        def __init__(self):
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


def test_detect_installed_unit(isolated_systemd_user, dummy_systemctl, monkeypatch, tmp_path):
    fake_dirs = [tmp_path / "fake-usr-lib", tmp_path / "fake-etc"]
    monkeypatch.setattr(si_mod, "SYSTEM_UNIT_DIRS", fake_dirs)

    installer = ServiceInstaller()
    assert installer.detect_installed_unit() is None

    isolated_systemd_user.mkdir(parents=True, exist_ok=True)
    (isolated_systemd_user / SERVICE_NORMAL).write_text("stub")
    assert installer.detect_installed_unit() == "hefesto-dualsense4unix"


def test_dry_run_nao_copia(isolated_systemd_user, dummy_systemctl):
    installer = ServiceInstaller(dry_run=True)
    installer.install()
    assert not (isolated_systemd_user / SERVICE_NORMAL).exists()


def test_find_assets_dir_respeita_env_override(tmp_path, monkeypatch):
    fake = tmp_path / "fake_assets"
    fake.mkdir()
    (fake / SERVICE_NORMAL).write_text("stub")
    monkeypatch.setenv("HEFESTO_DUALSENSE4UNIX_ASSETS_DIR", str(fake))

    assert find_assets_dir() == fake


O_DESEMPENHO_VALE_EM_TODO_PC = "D-2112-O-DESEMPENHO-VALE-EM-TODO-PC"
CAMADA_DE_MAQUINA = RAIZ / "scripts" / "lib" / "camada_de_maquina.sh"
PERGUNTOU = "PERGUNTOU-O-DESEMPENHO"


def _funcao_do_bash(texto, nome):
    inicio = texto.index(f"\n{nome}() {{") + 1
    return texto[inicio:texto.index("\n}\n", inicio) + 3]


def _sys_de_energia(raiz, bateria):
    fonte = raiz / "class" / "power_supply" / ("BAT1" if bateria else "ACAD")
    fonte.mkdir(parents=True)
    (fonte / "type").write_text("Battery\n" if bateria else "Mains\n")
    (fonte / "scope").write_text("System\n")
    return raiz


def _decidir_o_desempenho(sys_de_mentira, pedido, auto_yes=1):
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
def test_o_desempenho_vale_em_todo_pc_sem_pergunta(bateria, pedido, auto_yes, tmp_path):
    saida = _decidir_o_desempenho(_sys_de_energia(tmp_path, bateria), pedido, auto_yes)
    assert "QUER=sim" in saida
    assert PERGUNTOU not in saida
    assert "--sem-desempenho" in saida
    assert "Para desfazer: bash " in saida and "desempenho.sh remover" in saida


@pytest.mark.parametrize("bateria", [True, False], ids=["notebook", "desktop"])
def test_o_sem_desempenho_segue_sendo_a_saida(bateria, tmp_path):
    saida = _decidir_o_desempenho(_sys_de_energia(tmp_path, bateria), "sem")
    assert "QUER=sem" in saida and PERGUNTOU not in saida


def test_o_ensaio_do_install_no_notebook_diz_que_aplicaria_o_desempenho(tmp_path):
    fonte = _texto(RAIZ / "install.sh")
    funcoes = "".join(_funcao_do_bash(fonte, nome) for nome in (
        "_faria", "_faria_root", "_ensaio_camada"))
    roteiro = (f'ROOT_DIR="{RAIZ}"; SKIP_UDEV=0; DESEMPENHO_PEDIDO=""; AUTO_YES=1\n'
               f'ask_yn() {{ echo "{PERGUNTOU}"; REPLY=n; }}\n'
               f'source "{CAMADA_DE_MAQUINA}"\n'
               "DRY_RUN=1\n_distro_so_leitura() { return 1; }\n"
               "_nao_faria() { printf '      não faria:   %s\\n' \"$*\"; }\n"
               f"{funcoes}_ensaio_camada desempenho </dev/null\n")
    ambiente = {"PATH": os.environ["PATH"],
                "HEFESTO_DESEMPENHO_SYS": str(_sys_de_energia(tmp_path, True))}
    saida = subprocess.run(["bash", "-c", roteiro], env=ambiente, capture_output=True, text=True,
                           check=True, timeout=30).stdout
    assert "FARIA (root) gravar /etc/systemd/system/hefesto-desempenho.service" in saida
    assert PERGUNTOU not in saida


O_BLUETOOTH_NAO_DORME_EM_NENHUM_PC = "D-2612-O-BLUETOOTH-NAO-DORME-EM-NENHUM-PC"
CONF_DO_BTUSB = "hefesto-btusb-no-autosuspend.conf"


def _sys_com_bluetooth(raiz, bateria, btusb=True):
    _sys_de_energia(raiz, bateria)
    aparelho = raiz / "devices" / "1-4"
    (aparelho / "power").mkdir(parents=True)
    (aparelho / "power" / "control").write_text("auto\n")
    if btusb:
        (aparelho / "1-4:1.0").mkdir()
        driver = raiz / "bus" / "usb" / "drivers" / "btusb"
        driver.mkdir(parents=True)
        (driver / "1-4:1.0").symlink_to(aparelho / "1-4:1.0")
        (raiz / "module" / "btusb" / "parameters").mkdir(parents=True)
        (raiz / "module" / "btusb" / "parameters" / "enable_autosuspend").write_text("Y\n")
    return raiz


def _rodar_o_passo_do_bluetooth(raiz, *, ensaio=0, sem_udev=0, sudo=True):
    fonte = _texto(INSTALL)
    passo = fonte[fonte.index("\n_BTUSB_A_MAO=") + 1:fonte.index("\n_wifi_ferramenta() {")]
    dado = 'sudo() { [[ "$1" != -n ]] || shift; "$@"; }\n' if sudo else ""
    roteiro = (f'ROOT_DIR="{RAIZ}"; DRY_RUN={ensaio}; SKIP_UDEV={sem_udev}\n'
               f'source "{CAMADA_DE_MAQUINA}"\n'
               f'cria_arquivo() {{ [[ "${{DRY_RUN}}" -eq 1 ]] || cp "$2" "{raiz}/${{3##*/}}"; }}\n'
               "bash() { :; }\nstep() { :; }\nwarn() { echo \"aviso: $*\"; }\n"
               '_faria_root() { echo "FARIA (root) $*"; }\n'
               f"{dado}{passo}\n")
    ferramentas = raiz / "ferramentas"
    ferramentas.mkdir(exist_ok=True)
    for nome in ("cat", "cp", "tee", "awk", "sed", "grep", "uname", "dirname", "readlink"):
        if not (ferramentas / nome).exists():
            (ferramentas / nome).symlink_to(shutil.which(nome))
    return subprocess.run(
        [shutil.which("bash"), "-euo", "pipefail", "-c", roteiro], capture_output=True, text=True, check=True, timeout=30,
        env={"PATH": str(ferramentas), "HOME": str(raiz), "HEFESTO_BTUSB_SYS": str(raiz),
             "HEFESTO_DESEMPENHO_SYS": str(raiz)}).stdout


def _estado_do_bluetooth(raiz):
    return (_texto(raiz / "module/btusb/parameters/enable_autosuspend").strip(),
            _texto(raiz / "devices/1-4/power/control").strip(), (raiz / CONF_DO_BTUSB).exists())


@pytest.mark.parametrize("bateria", [True, False], ids=["notebook", "desktop"])
def test_o_install_tira_a_economia_do_bluetooth_em_todo_pc(bateria, tmp_path):
    raiz = _sys_com_bluetooth(tmp_path, bateria)
    ensaio = _rodar_o_passo_do_bluetooth(raiz, ensaio=1)
    assert f"FARIA (root) gravar /etc/modprobe.d/{CONF_DO_BTUSB}" in ensaio and "não gravar" not in ensaio
    assert _estado_do_bluetooth(raiz) == ("Y", "auto", False)
    assert "aviso" not in _rodar_o_passo_do_bluetooth(raiz)
    assert _estado_do_bluetooth(raiz) == ("0", "on", True)


def test_o_install_sem_adaptador_usb_grava_a_regra_e_nao_falha(tmp_path):
    raiz = _sys_com_bluetooth(tmp_path, True, btusb=False)
    dito = _rodar_o_passo_do_bluetooth(raiz)
    assert "nenhum adaptador Bluetooth USB em uso agora" in dito and "aviso" not in dito
    assert (raiz / CONF_DO_BTUSB).exists()


@pytest.mark.parametrize("como", [{"sem_udev": 1}, {"sudo": False}], ids=["no-udev", "sem-sudo"])
def test_o_install_que_pula_o_bluetooth_diz_o_comando_exato(como, tmp_path):
    raiz = _sys_com_bluetooth(tmp_path, True)
    dito = _rodar_o_passo_do_bluetooth(raiz, **como)
    fonte = f"{RAIZ}/assets/modprobe.d/{CONF_DO_BTUSB}"
    assert f"install -Dm644 {fonte} /etc/modprobe.d/{CONF_DO_BTUSB}\n" in dito
    assert _estado_do_bluetooth(raiz) == ("Y", "auto", False)


@pytest.mark.parametrize(("nosso", "fica"), [(True, "padrão"), (False, "0")], ids=["nosso", "de-outro"])
def test_o_uninstall_devolve_a_economia_do_bluetooth_ao_kernel(nosso, fica, tmp_path):
    raiz = _sys_com_bluetooth(tmp_path, True)
    parametro = raiz / "module/btusb/parameters/enable_autosuspend"
    parametro.write_text("0")
    if nosso:
        (raiz / CONF_DO_BTUSB).write_text("options btusb enable_autosuspend=0\n")
    fonte = _texto(RAIZ / "uninstall.sh")
    trecho = fonte[fonte.index("        _btusb_conf="):fonte.index("        if mudou_depois_do_install /etc/udev")]
    camada = tmp_path / "scripts" / "lib"
    camada.mkdir(parents=True)
    (camada / CAMADA_DE_MAQUINA.name).write_text("padrao_do_kernel_btusb_autosuspend() { printf padrão; }\n")
    roteiro = ('sudo() { "$@"; }; log() { echo "$*"; }; tirar_do_sistema() { :; }\n'
               "mudou_depois_do_install() { return 1; }\n" + trecho.replace("/etc/modprobe.d", str(raiz)))
    subprocess.run(["bash", "-euo", "pipefail", "-c", roteiro], check=True, timeout=30,
                   env={"PATH": os.environ["PATH"], "ROOT_DIR": str(tmp_path), "HEFESTO_BTUSB_SYS": str(raiz)})
    assert _texto(parametro) == fica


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


def _trecho_do_desinstalar(texto, comeco, fim=r"^fi\n"):
    achado = re.search(f"^{comeco}.*?{fim}", texto, re.S | re.M)
    assert achado is not None
    return achado.group(0)


def _maquina_instalada(raiz):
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
    _gravar(pecas["desempenho"], "[Service]\nExecStart=/bin/true\n")
    for nome in ("servico", "socket"):
        _gravar(pecas[nome], _texto(RAIZ / f"assets/systemd/{pecas[nome].name}"))
    _gravar(pecas["binario"], "#!/bin/sh\nexit 0\n")
    pecas["binario"].chmod(0o755)
    _gravar(pecas["velho"], "uinput\n")
    _gravar(pecas["bluez"], "[General]\nName=casa\n\n" + _texto(RAIZ / "assets/bluetooth/hefesto-bt.block"))
    registro = raiz / ".local/state/hefesto-dualsense4unix/broker-owner.conf"
    registro.parent.mkdir(parents=True)
    _gravar(registro, "".join(
        f"{pecas[n]}={hashlib.sha256(pecas[n].read_bytes()).hexdigest()}\n"
        for n in ("binario", "servico", "socket")))
    sudo = raiz / "bin/sudo"
    _gravar(sudo, SUDO_SEM_TERMINAL)
    pedir = raiz / "bin/pedir-a-senha"
    _gravar(pedir, "#!/bin/sh\necho senha-certa\n")
    for falso in ("systemctl", "udevadm", "gpasswd", "groupdel"):
        _gravar(raiz / "bin" / falso, "#!/bin/sh\nexit 0\n")
    _gravar(raiz / "bin/disparo-do-udev", "#!/bin/sh\nexit 1\n")
    for exe in (raiz / "bin").iterdir():
        exe.chmod(0o755)
    return pecas


def _o_sudo_do_roteiro(texto):
    fonte = re.findall(r'^source "\$\{ROOT_DIR\}/scripts/lib/o_sudo_dos_filhos\.sh"\n', texto, re.M)
    return [*fonte, _trecho_do_desinstalar(
        texto, r'SUDO_KEEPALIVE_PID=""', r"^trap _cleanup_sudo_keepalive EXIT\n"),
        "_start_sudo_keepalive() { :; }\nacquire_sudo\n"]


def _rodar_na_raiz_de_mentira(raiz, trechos, terminal, **mais):
    roteiro = (f'set -euo pipefail\nsource "{LAR_DO_INSTALL}"\n'
               "log() { printf '[uninstall] %s\\n' \"$*\"; }\nwarn() { log \"$*\"; }\n"
               f"DRY_RUN=0 _NEEDS_SUDO=1 REMOVE_UDEV=1 KEEP_CONFIG=0 ROOT_DIR='{RAIZ}'\n"
               + _DO_SISTEMA.sub(lambda m: f"{raiz}/{m.group(1)}/", "".join(trechos)))
    tmp = raiz / "tmp"
    tmp.mkdir(exist_ok=True)
    ambiente = {
        "PATH": f"{raiz / 'bin'}:/usr/bin:/bin", "HOME": str(raiz), "TMPDIR": str(tmp),
        "RAIZ_DE_MENTIRA": str(raiz), "SUDO_ASKPASS": str(raiz / "bin/pedir-a-senha"),
        "HEFESTO_DESEMPENHO_RAIZ": str(raiz), "HEFESTO_DESEMPENHO_SUDO": "sudo",
        "HEFESTO_BT_ETC": str(raiz / "etc/bluetooth"), "LC_ALL": "C.UTF-8",
        "HEFESTO_UCM_RAIZ": str(raiz / "usr/share/alsa/ucm2"), **mais,
    }
    ucm = raiz / "usr/share/alsa/ucm2"
    if ucm.is_dir():
        ucm.chmod(0o555)
    mestre, escravo = os.openpty()

    def _com_terminal():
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


def _desinstalar_na_raiz_de_mentira(raiz, terminal=False):
    texto = _texto(RAIZ / "uninstall.sh")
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


def test_o_uninstall_sem_terminal_tira_o_broker_o_desempenho_o_bluez_e_o_nome_velho(tmp_path):
    pecas = _maquina_instalada(tmp_path)
    feito = _desinstalar_na_raiz_de_mentira(tmp_path)
    dito = feito.stdout + feito.stderr
    assert feito.returncode == 0
    ficaram = sorted(n for n, p in pecas.items() if n != "bluez" and p.exists())
    assert not ficaram
    assert "# >>> hefesto" not in _texto(pecas["bluez"])
    chamadas = _texto(tmp_path / "chamadas")
    for recado in ("ERRO", "NÃO removido", "a terminal is required", "FORA DA RAIZ"):
        assert recado not in dito + chamadas
    assert f"a=1 n=0 rm -f {pecas['desempenho']}" in chamadas
    assert not (tmp_path / "tmp").exists() or not any((tmp_path / "tmp").iterdir())


def test_o_uninstall_preserva_a_unidade_editada_e_o_nome_velho_alheio(tmp_path):
    pecas = _maquina_instalada(tmp_path)
    with pecas["servico"].open("a", encoding="utf-8") as unidade:
        unidade.write("# mexido à mão\n")
    _gravar(pecas["velho"], "uinput\nvhci-hcd\n")
    feito = _desinstalar_na_raiz_de_mentira(tmp_path)
    dito = feito.stdout + feito.stderr
    assert pecas["servico"].exists() and pecas["velho"].exists()
    assert not pecas["socket"].exists() and not pecas["binario"].exists()
    assert f"{pecas['servico'].as_posix()} mudou desde o install" in dito


def test_o_uninstall_so_apaga_os_tres_caminhos_do_broker(tmp_path):
    pecas = _maquina_instalada(tmp_path)
    alheio = tmp_path / "alheio.txt"
    _gravar(alheio, "de outro dono\n")
    with (tmp_path / ".local/state/hefesto-dualsense4unix/broker-owner.conf").open("a", encoding="utf-8") as registro:
        registro.write(f"{alheio}={hashlib.sha256(alheio.read_bytes()).hexdigest()}")
    feito = _desinstalar_na_raiz_de_mentira(tmp_path)
    assert feito.returncode == 0 and alheio.exists()
    assert f"ignorado no registro de posse: '{alheio}'" in feito.stdout
    assert not [n for n in ("binario", "servico", "socket") if pecas[n].exists()]


def test_com_terminal_o_sudo_dos_filhos_segue_o_de_sempre(tmp_path):
    pecas = _maquina_instalada(tmp_path)
    feito = _desinstalar_na_raiz_de_mentira(tmp_path, terminal=True)
    assert feito.returncode == 0
    assert (tmp_path / "o-sudo-do-filho").read_text().strip() == str(tmp_path / "bin/sudo")
    assert not pecas["desempenho"].exists() and not pecas["servico"].exists()


def test_o_install_sem_terminal_da_aos_filhos_o_mesmo_askpass(tmp_path):
    _maquina_instalada(tmp_path)
    texto = _texto(RAIZ / "install.sh")
    feito = _rodar_na_raiz_de_mentira(
        tmp_path, [*_o_sudo_do_roteiro(texto), "bash -c 'sudo true; :'\n"], terminal=False)
    dito = feito.stdout + feito.stderr
    assert feito.returncode == 0
    assert "a terminal is required" not in dito
    assert not any((tmp_path / "tmp").iterdir())


@pytest.mark.parametrize("recusa, fim", [("", ""), ("", "kill -TERM $$\n"), ("", "kill -HUP $$\n"), ("modo", ""), ("roda", "")])
def test_o_desvio_do_sudo_nao_mora_no_tmp_nem_fica_em_quem_o_install_deixa_vivo(tmp_path, recusa, fim):
    _maquina_instalada(tmp_path)
    sessao = tmp_path / "sessao"
    sessao.mkdir()
    sessao.chmod(0o777 if recusa == "modo" else 0o700)
    vivo = '#!/bin/sh\necho "$PATH" >> "$RAIZ_DE_MENTIRA/vivos"\n'
    for nome, corpo in (("bin/python3", vivo), ("venv/bin/python", vivo), (
            "bin/chmod", '#!/bin/sh\ncase "$*" in *"$SEM_RODAR"*) exit 0 ;; esac\nexec /bin/chmod "$@"\n')):
        (tmp_path / nome).parent.mkdir(parents=True, exist_ok=True)
        _gravar(tmp_path / nome, corpo)
        (tmp_path / nome).chmod(0o755)
    texto = _texto(RAIZ / "install.sh")
    feito = _rodar_na_raiz_de_mentira(tmp_path, [
        *_o_sudo_do_roteiro(texto),
        'source "${ROOT_DIR}/scripts/lib/a_steam_fechada_uma_vez.sh"\ncumprir_a_troca() { :; }\n'
        f"VENV_DIR='{tmp_path}/venv' LAUNCH_MIGRATE_PY=x _steam_fechada_por_nos=1\n",
        _trecho_do_desinstalar(texto, r'if \[\[ "\$\{DRY_RUN:-0\}" -eq 1 \]\]; then\n    _faria "fechar e reabrir'),
        _trecho_do_desinstalar(texto, " +trap '_cleanup_sudo_keepalive; reabrir_a_steam_se_fechei", r"\n"),
        '_fora_do_desvio python3\ncommand -v sudo > "${RAIZ_DE_MENTIRA}/o-sudo-do-filho"\n',
        fim,
    ], terminal=False, XDG_RUNTIME_DIR=str(sessao), WAYLAND_DISPLAY="mentira",
        SEM_RODAR=f"{sessao}/" if recusa == "roda" else "nenhum")
    sessao.chmod(0o700)
    desvio = Path(_texto(tmp_path / "o-sudo-do-filho").strip()).parent
    assert fim or feito.returncode == 0
    assert desvio.parent == (tmp_path if recusa else sessao) and not desvio.exists()
    assert not list(sessao.iterdir())
    herdado, direto, no_fim = _texto(tmp_path / "vivos").splitlines()
    assert desvio.name.lstrip(".").startswith(fora.MARCA_DO_DESVIO_DO_SUDO)
    assert str(desvio) in herdado and "sudo-dos-filhos" not in direto + no_fim
    abertos = []
    for contexto in (fora.Contexto(False, None, None), fora.Contexto(True, "nice 5", 0)):
        fora.abrir(["x"], env={"PATH": herdado}, contexto=contexto,
                   popen=lambda argv, **mais: abertos.append(mais["env"]["PATH"]),
                   executar=lambda cmd, env: abertos.append(f"{cmd} {env}") or subprocess.CompletedProcess(cmd, 0, "", ""))
    assert len(abertos) == 2 and "/usr/bin" in abertos[0] and "sudo-dos-filhos" not in "".join(abertos)


def test_so_quem_nasce_direto_do_shell_leva_o_prefixo_de_fora_do_desvio():
    nascem = {a.name for a in (RAIZ / "scripts").glob("*.sh") if re.search(r"\b(setsid|nohup)\b", _texto(a))}
    linhas = [linha for nome in ("install.sh", "uninstall.sh") for linha in _texto(RAIZ / nome).splitlines()
              if re.search(r'(disable_steam_input\.sh|_STEAM_INPUT_SCRIPT\})" --', linha)]
    assert nascem == {"disable_steam_input.sh", "rodar-a-suite.sh"}
    assert len(linhas) == 2 and all("_fora_do_desvio bash " in linha for linha in linhas)


_NA_FRENTE_DO_PATH = re.compile(r'''\b(?:PYTHON)?PATH["'\]]*\s*[:=]\s*f?["']?([^:"'\n]*)''')
_PASTA_TEMPORARIA = re.compile(r'/tmp\b|TMPDIR|tempfile\.|gettempdir|mktemp\b(?![^)\n]*"\$)')
_INSTRUMENTOS = ("scripts/bancada/", "scripts/rodar-a-suite.sh", "scripts/troca_de_area.py", "scripts/design_telas.py",
                 "src/hefesto_dualsense4unix/interface/hefesto_vivo.py")


def _temporarias_na_frente_do_path(texto):
    linhas, achadas = texto.splitlines(), []
    for linha in linhas:
        fila, vistos = _NA_FRENTE_DO_PATH.findall(linha), set()
        for _ in range(3):
            if any(_PASTA_TEMPORARIA.search(trecho) for trecho in fila):
                achadas.append(linha.strip())
                break
            nomes = {n for trecho in fila for n in re.findall(r"[A-Za-z_]\w*", trecho)} - vistos
            vistos |= nomes
            fila = [outra for outra in linhas for n in nomes
                    if re.search(rf"(?<![\w.]){n}\s*=(?!=)|\b(for|as) {n}\b", outra)]
    return achadas


def test_nenhuma_pasta_temporaria_vai_a_frente_do_path_nem_do_pythonpath():
    arquivos = [RAIZ / "install.sh", RAIZ / "uninstall.sh", *(RAIZ / "scripts").rglob("*.sh"),
                *(RAIZ / "scripts").rglob("*.py"), *(RAIZ / "src").rglob("*.py")]
    achadas = {nome: linhas for nome, linhas in (
        (str(a.relative_to(RAIZ)), _temporarias_na_frente_do_path(_texto(a))) for a in arquivos)
        if linhas and not nome.startswith(_INSTRUMENTOS)}
    assert not achadas


def test_o_atalho_antigo_sai_pelo_nome_exato_e_o_vizinho_fica(tmp_path):
    texto = _texto(RAIZ / "uninstall.sh")
    inicio = texto.index("_atalho_antigo=")
    bloco = texto[inicio:texto.index("\nfi\n", inicio) + 4]
    pasta = tmp_path / ".local/share/applications"
    pasta.mkdir(parents=True)
    antigo = bytes((100, 115, 120)).decode() + "-dualsense.desktop"
    vizinhos = ["-dualsense.desktop", "outro-dualsense.desktop", f"meu-{antigo}", f"{antigo}.bak"]
    for nome in (antigo, *vizinhos):
        (pasta / nome).touch()
    subprocess.run(["bash", "-euc", "sudo() { :; }\n" + bloco], check=True, timeout=60,
                   env={"HOME": str(tmp_path), "PATH": os.environ["PATH"]})
    assert sorted(p.name for p in pasta.iterdir()) == sorted(vizinhos)


def _reiniciar_pelo_install(tmp_path: Path, estados: list[str]) -> tuple[str, list[str]]:
    texto = _texto(RAIZ / "install.sh")
    funcoes = []
    for nome in ("_o_daemon_ficou_no_ar", "_devolver_o_daemon_ao_ar", "_reiniciar_o_daemon"):
        inicio = texto.index(f"{nome}() {{\n")
        funcoes.append(texto[inicio:texto.index("\n}\n", inicio) + 3])
    fila, pedidos = tmp_path / "estados", tmp_path / "pedidos"
    fila.write_text("\n".join(estados) + "\n", encoding="utf-8")
    roteiro = "\n".join([
        "set -euo pipefail",
        *funcoes,
        f"""systemctl() {{
            printf '%s\\n' "$2" >> "{pedidos}"
            [[ "$2" == show ]] || return 0
            local visto; visto="$(head -n1 "{fila}")"
            [[ "$(wc -l < "{fila}")" -gt 1 ]] && sed -i 1d "{fila}"
            printf 'Result=success\\nConditionResult=yes\\nActiveState=%s\\nSubState=%s\\n' ${{visto}}
        }}""",
        'timeout() { shift; "$@"; }',
        "anotar_o_pedido_ao_servico() { :; }",
        "DAEMON_UNIT_NAME=de-mentira.service PRAZO_DO_DAEMON_NO_AR_S=5 VISTO_NO_DAEMON=''",
        "PRAZO_DA_CONFERENCIA_S=1 PASSO_DA_CONFERENCIA_S=0.05",
        'if _reiniciar_o_daemon; then echo "NO AR"; else echo "FORA ${VISTO_NO_DAEMON}"; fi',
    ])
    feito = subprocess.run(
        ["bash", "-c", roteiro], capture_output=True, text=True, check=True, timeout=30)
    return feito.stdout, pedidos.read_text(encoding="utf-8").split()


def test_o_install_so_diz_no_ar_com_o_servico_rodando(tmp_path: Path) -> None:
    saida, pedidos = _reiniciar_pelo_install(tmp_path, ["inactive dead"])
    assert "NO AR" not in saida, "o restart devolveu 0 com o serviço parado e o install disse no ar"
    assert "FORA ActiveState=inactive ConditionResult=yes Result=success SubState=dead" in saida
    assert "start" in pedidos, "o install não tentou subir de novo o serviço que não ficou"


def test_o_install_espera_o_servico_que_ainda_sobe(tmp_path: Path) -> None:
    saida, pedidos = _reiniciar_pelo_install(
        tmp_path, ["activating start", "activating start", "active running"])
    assert saida == "NO AR\n"
    assert "start" not in pedidos


def test_o_install_nao_aceita_o_servico_que_sobe_e_cai(tmp_path: Path) -> None:
    saida, _pedidos = _reiniciar_pelo_install(
        tmp_path, ["active running", "failed failed"])
    assert "NO AR" not in saida


def _desligar_o_que_sobrou(tmp_path: Path, p: int, preso: bool = False) -> tuple[list[str], list[str], str]:
    gadget = tmp_path / "gadgets" / f"hefesto-pad-{p}"
    (gadget / "strings/0x409").mkdir(parents=True)
    (gadget / "strings/0x409/serialnumber").write_text(f"hefesto-pad-0{p + 1}-02fe00000001\n")
    (gadget / "UDC").write_text(f"usbip-vudc.{p}\n")
    aparelhos = [tmp_path / f"vhci/usb3/3-{n + 1}" for n in range(4)]
    for n, aparelho in enumerate(aparelhos):
        aparelho.mkdir(parents=True)
        (aparelho / "serial").write_text(f"hefesto-pad-0{n + 1}-02fe00000001\n")
        (aparelho / "authorized").write_text("1")
    ordem, bin_ = tmp_path / "ordem", tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "tee").write_text(
        f'#!/bin/bash\necho "${{1##*/}}" >> "{ordem}"\n'
        f'if [[ {int(preso)} -eq 1 && "$1" == */authorized ]]; then exec sleep 20; fi\ncat > "$1"\n')
    (bin_ / "tee").chmod(0o755)
    roteiro = "\n".join([
        f'ROOT_DIR="{RAIZ}"', f'source "{CAMADA_DE_MAQUINA}"', 'warn() { echo "AVISO $*"; }',
        'sudo() { "$@"; }', f'_usb_f_hid_desmontar_o_que_sobrou "{tmp_path / "gadgets"}"',
    ])
    feito = subprocess.run(
        ["bash", "-c", roteiro], capture_output=True, text=True, check=True, timeout=30,
        env={"PATH": f"{bin_}:{os.environ['PATH']}", "HEFESTO_VHCI_SYS": str(tmp_path / "vhci")})
    return ordem.read_text().split(), [(a / "authorized").read_text() for a in aparelhos], feito.stdout


@pytest.mark.parametrize("p", range(4))
def test_o_install_solta_o_aparelho_antes_de_desligar_o_pad_que_sobrou(tmp_path: Path, p: int) -> None:
    ordem, autorizados, saida = _desligar_o_que_sobrou(tmp_path, p)
    assert ordem == ["authorized", "UDC"]
    assert autorizados == ["0" if n == p else "1" for n in range(4)]
    assert "AVISO" not in saida


def test_o_aparelho_preso_no_kernel_nao_prende_o_install(tmp_path: Path) -> None:
    comeco = time.monotonic()
    ordem, _autorizados, saida = _desligar_o_que_sobrou(tmp_path, 0, preso=True)
    assert time.monotonic() - comeco < 12
    assert ordem == ["authorized", "UDC"]
    assert "AVISO o kernel não soltou o aparelho do hefesto-pad-0" in saida


LIGOU_O_CONTROLE = "controller_connected transport=bt uniq=aa:bb:cc:00:00:01"
SUBIU_O_SERVICO = "daemon_starting version=1.0"


def _buraco(vezes: int, transporte: str = "bt", no: int = 0) -> str:
    return (f"entrada_buraco_minuto janela_s=60 path=b'/dev/hidraw{no}' pior_ms=180 "
            f"transporte={transporte} vezes={vezes}")


def _diario_de_casos(arquivo: Path, *eventos: tuple[int, str]) -> Path:
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text("".join(
        f"2026-12-28T10:{minuto:02}:00.000001 [info     ] {evento}\n" for minuto, evento in eventos))
    return arquivo


@pytest.mark.parametrize(("eventos", "estado", "vezes"), [
    ([(0, SUBIU_O_SERVICO), (1, LIGOU_O_CONTROLE), (2, _buraco(10))], casos.APARECEU, 10),
    ([(0, SUBIU_O_SERVICO), (1, LIGOU_O_CONTROLE), (2, _buraco(6, "usb")), (6, _buraco(5, "usb"))],
     casos.APARECEU, 11),
    ([(5, _buraco(12))], casos.APARECEU, 12),
    ([(0, SUBIU_O_SERVICO), (1, LIGOU_O_CONTROLE), (2, _buraco(9))], casos.NAO_ACONTECEU, 9),
    ([(0, SUBIU_O_SERVICO), (1, LIGOU_O_CONTROLE), (2, _buraco(5)), (7, _buraco(5))],
     casos.NAO_ACONTECEU, 5),
    ([(1, LIGOU_O_CONTROLE), *((2, _buraco(6, meio, no)) for no, meio in enumerate(("bt", "usb") * 2))],
     casos.NAO_ACONTECEU, 6),
    ([(1, LIGOU_O_CONTROLE), (2, _buraco(3)), (3, _buraco(7, no=3)), (4, _buraco(4, no=3))],
     casos.APARECEU, 11),
    ([(0, SUBIU_O_SERVICO), (1, LIGOU_O_CONTROLE)], casos.NAO_ACONTECEU, 0),
    ([(0, LIGOU_O_CONTROLE), (1, _buraco(40)), (2, SUBIU_O_SERVICO)], casos.NINGUEM_MEDIU, 0),
    ([], casos.NINGUEM_MEDIU, 0),
])
def test_o_caso_do_buraco_conta_as_vezes_na_janela_e_separa_quem_nao_mediu(
    tmp_path: Path, eventos: list[tuple[int, str]], estado: str, vezes: int,
) -> None:
    diario = _diario_de_casos(tmp_path / "servico.log", *eventos)
    ficha = next(f for f in casos.ler_as_fichas() if f.evento == "entrada_buraco_minuto")
    [resposta] = casos.responder(lambda: ler_o_diario(diario), [ficha])
    assert (resposta.estado, resposta.vezes) == (estado, vezes)


def test_sem_diario_ninguem_mediu_e_a_ficha_sem_limiar_dispara_na_primeira_vez(tmp_path: Path) -> None:
    tabela = tmp_path / "casos.csv"
    tabela.write_text("id,tipo,evento,com,limiar,janela_s,cenario,curado_em,frase,o_que_fazer\n"
                      "caso-900,curado,um_evento,,,,x,9.9,F.,O.\n")
    fichas = casos.ler_as_fichas(tabela)
    arquivo = tmp_path / "servico.log"
    assert casos.responder(lambda: ler_o_diario(arquivo), fichas)[0].estado == casos.NINGUEM_MEDIU
    _diario_de_casos(arquivo, (0, SUBIU_O_SERVICO))
    assert casos.responder(lambda: ler_o_diario(arquivo), fichas)[0].estado == casos.NAO_ACONTECEU
    _diario_de_casos(arquivo, (0, SUBIU_O_SERVICO), (1, "um_evento"))
    assert casos.linhas_do_doctor(arquivo, tabela) == [(
        "[WARN]", "caso-900: F. Foi 1 vez, até 2026-12-28 10:01. Curado na versão 9.9. O que fazer: O.",
        "caso-900")]


def _o_diario_leva(evento: str) -> bool:
    emite = re.compile(rf"""\.(?:info|warning|error|critical|exception)\(\s*["']{re.escape(evento)}["']""")
    return evento not in EVENTOS_DE_ESTADO_NORMAL and any(
        emite.search(_texto(fonte)) for fonte in sorted(RAIZ_I23.rglob("*.py")))


def test_toda_ficha_de_caso_tem_numero_evento_que_o_diario_leva_e_roteiro_na_bancada() -> None:
    fichas = casos.ler_as_fichas()
    numeros = [ficha.id for ficha in fichas]
    assert numeros and len(set(numeros)) == len(numeros)
    for ficha in fichas:
        assert re.fullmatch(r"caso-\d{3}", ficha.id)
        assert ficha.tipo in (casos.CONDICAO, casos.CURADO)
        assert ficha.frase and ficha.o_que_fazer
        assert _o_diario_leva(ficha.evento), f"{ficha.id}: o diário não leva {ficha.evento}"
        assert not ficha.com or _o_diario_leva(ficha.com), f"{ficha.id}: o diário não leva {ficha.com}"
        roteiro = RAIZ / "scripts/bancada/cenarios" / f"{ficha.cenario}.json"
        assert roteiro.is_file(), f"{ficha.id}: a bancada não tem {ficha.cenario}"
        if ficha.tipo == casos.CURADO:
            assert ficha.curado_em, f"{ficha.id}: curado sem dizer em que versão"
            assert "guarda" in json.loads(_texto(roteiro)), f"{ficha.id}: o roteiro não guarda a cura"


def _os_casos_no_doctor(monkeypatch, pasta: Path, *eventos: tuple[int, str]) -> list[dict[str, str]]:
    _diario_de_casos(caminho_do_registro(), *eventos)
    r = _o_doctor_com(monkeypatch, pasta, do_script=(0, 0, 0), do_daemon=[], args=("--json",))
    assert r.exit_code == int(any(achado["tag"] == "WARN" for achado in json.loads(r.stdout)))
    return [achado for achado in json.loads(r.stdout) if achado["bloco"] == "casos conhecidos"]


def test_o_doctor_diz_o_numero_do_caso_a_frase_e_o_que_fazer(monkeypatch, tmp_path: Path) -> None:
    ficha = casos.ler_as_fichas()[0]
    [achado] = _os_casos_no_doctor(
        monkeypatch, tmp_path, (0, SUBIU_O_SERVICO), (1, LIGOU_O_CONTROLE), (2, _buraco(44)))
    assert (achado["tag"], achado["id"]) == ("WARN", ficha.id)
    assert achado["mensagem"] == (
        f"{ficha.id}: {ficha.frase} Foram 44 vezes em 5 min, até 2026-12-28 10:02. "
        f"O que fazer: {ficha.o_que_fazer}")
    escrito = _o_doctor_com(monkeypatch, tmp_path, do_script=(0, 0, 0), do_daemon=[])
    assert f"[WARN] {achado['mensagem']}" in escrito.output


def test_sem_caso_o_doctor_diz_desde_quando_mede_e_sem_controle_que_ninguem_mediu(
    monkeypatch, tmp_path: Path,
) -> None:
    [sadio] = _os_casos_no_doctor(
        monkeypatch, tmp_path, (0, SUBIU_O_SERVICO), (3, LIGOU_O_CONTROLE), (4, _buraco(1)))
    assert sadio == {"bloco": "casos conhecidos", "tag": "OK",
                     "mensagem": "nenhum caso conhecido apareceu; medindo desde 2026-12-28 10:03"}
    [sem_medida] = _os_casos_no_doctor(monkeypatch, tmp_path, (0, SUBIU_O_SERVICO))
    assert sem_medida == {"bloco": "casos conhecidos", "tag": "INFO",
                          "mensagem": "caso-001: ninguém mediu desde 2026-12-28 10:00"}


def test_a_tabela_dos_casos_que_falta_vira_aviso_e_o_para_colar_esconde_a_pasta(
    monkeypatch, tmp_path: Path, capsys,
) -> None:
    casa = tmp_path / "casa"
    monkeypatch.setenv("HOME", str(casa))
    monkeypatch.setattr(cmd_doctor._SAIDA, "para_colar", True)
    monkeypatch.setattr(casos, "encontrar_arquivo_do_repo", lambda _nome: casa / "nada.csv")
    assert cmd_doctor._print_bloco_casos() == 1
    escrito = capsys.readouterr().out
    assert "não deu para ler ~/nada.csv" in escrito
    assert str(casa) not in escrito


O_CANAL_PUBLICADO_SE_CONFERE = "D-2812-NO-PC-DE-QUEM-USA-A-ATUALIZACAO-SE-CONFERE-SEM-MEXER-E-VOLTA-SOZINHA"
A_PIORA_E_O_DOBRO = "D-2912-A-PIORA-AOS-POUCOS-E-O-DOBRO-DA-BASE-ACIMA-DO-PISO-DO-DOUTOR"
NO_AR = prova.Servico("active", "success", 0, "200", 900.0)
TAXAS = {"estouros": 0.01, "paradas": 0.2, "nascimentos": 0.1}


class _PcDaProva:
    def __init__(self, servico=lambda _t: NO_AR, *, controle=lambda _t: True, por_min=(36, 0.2, 0.1),
                 responde=lambda _t: True, le=lambda _t: True, trocando=lambda _t: False, parado=False, erros=0):
        self.t, self.sonos = 0.0, 0
        self.como, self.controle, self.por_min = servico, controle, por_min
        self.responde, self.le, self.trocando = responde, le, trocando
        self.parado, self.erros = parado, erros

    def dormir(self, segundos):
        self.t += segundos
        self.sonos += 1
        assert self.sonos < 10_000

    def estado(self):
        if not self.responde(self.t):
            return None
        estouros, paradas, nascimentos = (round(n * self.t / 60) for n in self.por_min)
        return {"controllers": [{"connected": False}, {"connected": self.controle(self.t)}],
                "counters": {"poll.tique.medidos": round(self.t * 60), "poll.tique.estouros": estouros,
                             "poll.tique.ultimo_ms": round(time.time() - 100 * (not self.le(self.t))) * 1000,
                             "poll.laco.lentas": paradas, "vpad.nascimentos": nascimentos}}

    def maquina(self):
        return prova.Maquina(
            servico=lambda: self.como(self.t), estado=self.estado,
            erros=lambda ate: 0 if ate else self.erros, trocando=lambda: self.trocando(self.t),
            parado=lambda: self.parado, relogio=lambda: self.t, dormir=self.dormir)


def _a_provar(**base):
    registro = {"antes": "a", "alvo": "b", "de": "1.0.0", "para": "1.1.0", "em": 1000.0, "prova": {
        "veredito": "", "base": {"de_pe": True, "subida": "100", "minutos": 60.0, "taxas": TAXAS, **base}}}
    _gravar(va._arquivo_da_anterior(), json.dumps(registro))


def _o_veredito(pc):
    prova.provar(pc.maquina())
    julgada = va.ler_a_anterior()["prova"]
    assert julgada["veredito"] in _texto(at.caminho_do_registro())
    return julgada


@pytest.mark.parametrize("como, veredito, motivo, forte", [
    ({}, prova.MELHOR_OU_IGUAL, "", None),
    ({"controle": lambda _t: False}, prova.NAO_MEDIDO, "sem dez minutos de controle ligado", None),
    ({"controle": lambda t: t < 300}, prova.NAO_MEDIDO, "sem dez minutos de controle ligado", None),
    ({"servico": lambda t: dataclasses.replace(NO_AR, voltas=int(t > 300))},
     prova.PIOR, "o serviço reiniciou sozinho", True),
    ({"servico": lambda t: NO_AR if t < 300 else prova.Servico("failed", "signal", 0, "200")},
     prova.PIOR, "o serviço caiu e não voltou", True),
    ({"responde": lambda t: t < 300}, prova.PIOR, "o laço do serviço parou", True),
    ({"le": lambda t: t < 300}, prova.PIOR, "o laço do serviço parou", True),
    ({"responde": lambda t: not 300 < t < 340}, prova.MELHOR_OU_IGUAL, "", None),
    ({"por_min": (36, 3, 0.1)}, prova.PIOR, "piorou aos poucos: paradas", False),
    ({"por_min": (360, 0.2, 0.1)}, prova.PIOR, "piorou aos poucos: estouros", False),
    ({"por_min": (36, 0.45, 0.1)}, prova.MELHOR_OU_IGUAL, "", None),
    ({"erros": 40}, prova.PIOR, "piorou aos poucos: erros", False),
    ({"servico": lambda _t: prova.Servico("failed", "exit-code", 3, "")},
     prova.NAO_SUBIU, "o serviço ficou em failed", True),
    ({"servico": lambda _t: dataclasses.replace(NO_AR, subida="100")},
     prova.NAO_MEDIDO, "o serviço ainda roda a versão de antes", None),
    ({"servico": lambda _t: prova.Servico("inactive", "success")},
     prova.NAO_MEDIDO, "o serviço está parado", None),
    ({"parado": True}, prova.NAO_MEDIDO, "o serviço está parado a pedido", None),
])
def test_a_prova_da_versao_da_um_de_quatro_vereditos(lar, como, veredito, motivo, forte):
    assert A_PIORA_E_O_DOBRO.startswith("D-2912-")
    _a_provar()
    julgada = _o_veredito(_PcDaProva(**como))
    assert (julgada["veredito"], julgada["motivo"], julgada.get("forte")) == (veredito, motivo, forte)
    assert julgada["base"]["taxas"] == TAXAS


def test_a_prova_conta_so_o_tempo_com_controle_e_espera_a_troca_acabar(lar):
    _a_provar()
    pc = _PcDaProva(lambda t: NO_AR if t >= 900 else dataclasses.replace(NO_AR, subida="100"),
                    trocando=lambda t: t < 900, controle=lambda t: t >= 2000)
    assert _o_veredito(pc)["com_controle_min"] == 10.0
    assert 2600 <= pc.t < 2700


def test_o_reinicio_pedido_no_meio_da_prova_nao_conta_como_queda(lar):
    _a_provar()
    pc = _PcDaProva(lambda t: NO_AR if t < 300 else dataclasses.replace(NO_AR, subida="300"))
    assert _o_veredito(pc)["veredito"] == prova.MELHOR_OU_IGUAL


def test_sem_a_linha_de_base_a_prova_diz_nao_medido(lar):
    _a_provar(taxas={})
    assert _o_veredito(_PcDaProva())["veredito"] == prova.NAO_MEDIDO
    _a_provar(taxas={**TAXAS, "paradas": 0.4})
    assert _o_veredito(_PcDaProva(por_min=(36, 0.7, 0.1)))["veredito"] == prova.MELHOR_OU_IGUAL


def test_a_versao_que_chega_no_meio_da_prova_toma_o_lugar_da_outra(lar):
    _a_provar()

    def _servico(t):
        if t == 300:
            _a_provar(subida="200")
            nova = va.ler_a_anterior()
            _gravar(va._arquivo_da_anterior(), json.dumps({**nova, "alvo": "c", "para": "1.2.0"}))
        return NO_AR if t < 300 else dataclasses.replace(NO_AR, subida="300")

    assert _o_veredito(_PcDaProva(_servico))["veredito"] == prova.MELHOR_OU_IGUAL
    assert va.ler_a_anterior()["para"] == "1.2.0"
    assert "a prova da versão 1.1.0" not in _texto(at.caminho_do_registro())


@_i14
@pytest.mark.parametrize("canal, caminho, espera", [
    (at.CANAL_PUBLICADO, "src/dois.py", True), (at.CANAL_PUBLICADO, "install.sh", True),
    (at.CANAL_PUBLICADO, "LEIA.md", False), (at.CANAL_DEV, "src/dois.py", False)])
def test_o_avanco_guarda_a_linha_de_base_de_antes_da_troca_e_solta_a_prova(
        casa_i14, monkeypatch, canal, caminho, espera):
    assert O_CANAL_PUBLICADO_SE_CONFERE.startswith("D-2812-")
    _avancar_para(casa_i14, _versao(casa_i14, "1.0.0"))
    at.mudar_a_escolha(canal=canal)
    alvo = casa_i14.publicar(casa_i14.chave, caminho)
    topos, soltas = [], []

    def _base():
        topos.append(casa_i14.topo())
        return {"de_pe": True, "subida": "100", "taxas": TAXAS}

    a_nova, soltar = prova.a_prova_nova, prova.soltar
    monkeypatch.setattr(prova, "a_prova_nova", lambda *a: a_nova(*a, base=_base))
    carga = []

    def _abrir(argv, **k):
        soltas.append((casa_i14.topo(), argv, k))

    def _carregar(_s):
        carga.append(casa_i14.topo())
        if len(carga) == 3:
            carga.append(prova._a_trava())

    monkeypatch.setattr(prova, "soltar", lambda alvo: soltar(alvo, abrir=_abrir, dormir=_carregar))
    antes = casa_i14.topo()
    _avancar_para(casa_i14, alvo)

    registro = va.ler_a_anterior()
    assert prova.pendente(registro) is espera
    if not espera:
        assert (topos, soltas) == ([], [])
        assert prova.frase(registro).startswith(prova.NAO_MEDIDO)
        return
    assert (topos, registro["prova"]["base"]["taxas"]) == ([antes], TAXAS)
    [(topo, argv, opcoes)] = soltas
    assert (topo, argv[1:]) == (antes, ["-m", at.MODULO, at.PEDIDO_DE_PROVAR, alvo])
    assert opcoes["contexto"].herdaria
    assert carga[:3] == [antes] * 3 and len(carga) == 4
    os.close(carga[3])


def test_o_comando_da_prova_diz_nao_medido_sem_versao_guardada(lar, capsys):
    assert at.main([at.PEDIDO_DE_PROVAR]) == 0
    assert capsys.readouterr().out == "não medido: sem versão anterior guardada\n"


def test_a_linha_de_base_sai_da_unidade_e_dos_contadores_do_servico():
    def _systemctl(args, *, prazo):
        assert args[0] == "show" and prazo
        subida = round((time.monotonic() - 120) * 1e6)
        return SimpleNamespace(stdout=f"ActiveState=active\nResult=success\nNRestarts=2\n"
                                      f"ActiveEnterTimestampMonotonic={subida}\n")

    pc = _PcDaProva()
    pc.t = 3600.0
    maquina = dataclasses.replace(pc.maquina(), servico=lambda: prova.ler_o_servico(_systemctl))
    base = prova.linha_de_base(maquina)
    assert (base["de_pe"], base["voltas"], base["minutos"], base["taxas"]) == (True, 2, 2.0, TAXAS)
    pc.t = 240.0
    assert prova.linha_de_base(maquina)["taxas"] == {}
    fora = prova.linha_de_base(dataclasses.replace(maquina, servico=lambda: None))
    assert (fora["de_pe"], fora["taxas"]) == (False, {})


@pytest.fixture
def na_versao_nova(casa_i14, monkeypatch):
    primeira = _versao(casa_i14, "1.0.0", caminho="src/um.py")
    _avancar_para(casa_i14, primeira)
    _avancar_para(casa_i14, _versao(casa_i14, "1.1.0", caminho="install.sh"))
    peca = _a_peca(casa_i14, monkeypatch)
    casa_i14.instalar = lambda _raiz, _como: None
    monkeypatch.setattr(va, "_instalar", lambda raiz, como: casa_i14.instalar(raiz, como))

    def _voltar(pc, jogo=lambda _t: False):
        registro = va.ler_a_anterior()
        registro["prova"] = {"veredito": "", "base": {
            "de_pe": True, "subida": "100", "minutos": 60.0, "taxas": TAXAS}}
        _gravar(va._arquivo_da_anterior(), json.dumps(registro))
        prova.provar(pc.maquina())
        pedidas = []

        def _uma(ident):
            pedidas.append(pc.t)
            return at.voltar(ident, lista=[peca], jogo_aberto=lambda: jogo(pc.t))

        prova.voltar_sozinho(pc.maquina(), voltar=_uma, jogo_aberto=lambda: jogo(pc.t))
        return pedidas

    casa_i14.primeira, casa_i14.voltar_sozinho = primeira, _voltar
    return casa_i14


QUEDA = {"servico": lambda _t: prova.Servico("failed", "exit-code", 3, "")}
REINICIO = {"servico": lambda _t: dataclasses.replace(NO_AR, voltas=1)}
MUDO = {"responde": lambda _t: False}


@_i14
@pytest.mark.parametrize("como", [QUEDA, REINICIO, MUDO])
def test_o_sinal_forte_volta_a_versao_uma_vez_e_segura_a_que_saiu(na_versao_nova, como):
    pc = _PcDaProva(**como)
    assert len(na_versao_nova.voltar_sozinho(pc)) == 1
    assert na_versao_nova.topo() == na_versao_nova.primeira
    assert at.ler_a_escolha().seguradas["hefesto"] == "1.1.0"
    assert va.baixar(na_versao_nova.clone, jogo_aberto=lambda: False, canal=at.CANAL_PUBLICADO) is None
    assert "hefesto: a versão 1.1.0 saiu sozinha: o " in _texto(at.caminho_do_registro())
    assert not prova.soltar(abrir=lambda *_a, **_k: pytest.fail("a volta soltou outra prova"))


@_i14
@pytest.mark.parametrize("como", [{"por_min": (36, 3, 0.1)}, {"controle": lambda _t: False}, {}])
def test_sem_sinal_forte_a_versao_nova_fica(na_versao_nova, como):
    nova = na_versao_nova.topo()
    assert na_versao_nova.voltar_sozinho(_PcDaProva(**como)) == []
    assert na_versao_nova.topo() == nova
    assert "hefesto" not in at.ler_a_escolha().seguradas


@_i14
def test_com_jogo_aberto_a_volta_espera_o_jogo_fechar(na_versao_nova):
    pc = _PcDaProva(**REINICIO)
    [quando] = na_versao_nova.voltar_sozinho(pc, jogo=lambda t: t < 7200)
    assert 7200 + troca.ESPERA_SEM_JOGO_S <= quando < 7230
    assert na_versao_nova.topo() == na_versao_nova.primeira


@_i14
def test_a_volta_que_nao_termina_o_install_segura_a_versao_ruim(na_versao_nova, monkeypatch):
    monkeypatch.setattr(va, "_motivo_da_nota", lambda _linhas: va.SEM_AUTORIZACAO)
    assert len(na_versao_nova.voltar_sozinho(_PcDaProva(**REINICIO))) == 1
    assert na_versao_nova.topo() == na_versao_nova.primeira
    assert at.ler_a_escolha().seguradas["hefesto"] == "1.1.0"


def test_a_volta_recusada_nao_se_repete_e_a_passageira_tenta_de_novo(lar):
    _a_provar()
    prova.provar(_PcDaProva(**REINICIO).maquina())
    respostas = [at.ATUALIZACAO_RODANDO, va.INSTALL_EM_CURSO, va.TRABALHO_EM_VOO]
    pc = _PcDaProva()
    prova.voltar_sozinho(pc.maquina(), voltar=lambda _i: respostas.pop(0), jogo_aberto=lambda: False)
    assert (respostas, va.ler_a_anterior()["prova"]["volta"]) == ([], va.TRABALHO_EM_VOO)
    assert not prova.soltar(abrir=lambda *_a, **_k: pytest.fail("a volta recusada se repetiu"))


def test_o_servico_que_ja_nao_estava_de_pe_nao_faz_a_versao_voltar(lar):
    _a_provar(de_pe=False)
    prova.provar(_PcDaProva(**REINICIO).maquina())
    prova.voltar_sozinho(_PcDaProva().maquina(), voltar=lambda _i: pytest.fail("voltou"),
                         jogo_aberto=lambda: False)


def test_o_pc_que_religou_retoma_a_volta_que_esperava(lar):
    _a_provar()
    prova.provar(_PcDaProva(**REINICIO).maquina())
    soltas = []
    assert prova.soltar(abrir=lambda argv, **_k: soltas.append(argv[-1]))
    assert soltas == [at.PEDIDO_DE_PROVAR]


O_CODIGO_DE_ANTES = """
import json, sys, time
from types import SimpleNamespace
from hefesto_dualsense4unix.app.actions import atualizador as at, prova_da_versao as prova
prova.carregar()
antes = set(sys.modules)
from hefesto_dualsense4unix.app.actions import pecas_do_atualizador as pa
from hefesto_dualsense4unix.app.actions import troca_no_fim_do_jogo as troca, versao_ao_abrir as va
from hefesto_dualsense4unix.utils import xdg_paths
from pathlib import Path
xdg_paths.state_dir = lambda ensure=False: Path(sys.argv[2])
pa.RAIZ_DO_REPOSITORIO, t = Path(sys.argv[1]), [0.0]
perguntar = troca._jogo_aberto
troca._jogo_aberto = lambda *_a: bool(perguntar()) and False
troca.aplicar.__kwdefaults__.update(
    rodar=lambda _c: True, pedir_ao_broker=lambda: True, jogo_aberto=lambda: False)
unidade = "ActiveState=active\\nNRestarts=1\\nActiveEnterTimestampMonotonic=200\\n"
maquina = prova.Maquina(
    servico=lambda: prova.ler_o_servico(lambda *_a, **_k: SimpleNamespace(stdout=unidade)),
    relogio=lambda: t[0], dormir=lambda s: t.__setitem__(0, t[0] + s))
prova.linha_de_base(maquina)
conta = prova._Conta(dict.fromkeys(prova.CONTADORES, 36000), prova.JANELA_S)
prova._comparar(va.ler_a_anterior(), conta, maquina, 600.0)
prova.provar(maquina, alvo=va.ler_a_anterior()["alvo"])
prova.voltar_sozinho(maquina, voltar=at.voltar, jogo_aberto=at._jogo_aberto)
at._reiniciar_o_servico()
casa = "hefesto_dualsense4unix"
print(json.dumps(sorted(m for m in set(sys.modules) - antes if m.startswith(casa))))
"""


@_i14
def test_a_prova_carrega_o_codigo_de_antes_e_nao_le_o_da_versao_nova(na_versao_nova):
    registro = va.ler_a_anterior()
    registro["prova"] = {"veredito": "", "base": {"de_pe": True, "subida": "100", "minutos": 60.0, "taxas": TAXAS}}
    _gravar(va._arquivo_da_anterior(), json.dumps(registro))
    va._nota_do_install().unlink()
    feito = subprocess.run([sys.executable, "-c", O_CODIGO_DE_ANTES, str(na_versao_nova.clone),
                            str(va._arquivo_da_anterior().parent)],
                           capture_output=True, text=True, timeout=120)
    assert feito.returncode == 0, feito.stderr
    assert na_versao_nova.topo() == na_versao_nova.primeira
    assert " ".join(json.loads(feito.stdout.splitlines()[-1])) == ""
    assert "integrations.hidraw_broker_client" in " ".join(prova.O_QUE_A_PROVA_USA)


def test_a_prova_solta_antes_do_avanco_espera_o_registro_dele(lar):
    pc = _PcDaProva()

    def _dormir(segundos):
        pc.dormir(segundos)
        if pc.t >= 30 and not va.ler_a_anterior():
            _a_provar()

    maquina = dataclasses.replace(pc.maquina(), dormir=_dormir)
    assert prova.provar(maquina, alvo="b")
    assert va.ler_a_anterior()["prova"]["veredito"] == prova.MELHOR_OU_IGUAL
    pc.t = 0.0
    assert prova.provar(maquina, alvo="que não entrou") and 120 <= pc.t < 130


def test_a_versao_que_chega_com_a_volta_esperando_e_provada_no_mesmo_processo(lar, monkeypatch):
    voltas = []

    def _volta():
        voltas.append(1)
        if len(voltas) == 1:
            _a_provar()

    maquina = _PcDaProva().maquina()
    monkeypatch.setattr(prova, "Maquina", lambda: maquina)
    monkeypatch.setattr(prova, "voltar_sozinho", _volta)
    assert prova.main() == 0
    assert (len(voltas), va.ler_a_anterior()["prova"]["veredito"]) == (2, prova.MELHOR_OU_IGUAL)


def test_o_install_que_espera_a_vez_segura_a_prova(lar, monkeypatch):
    monkeypatch.setattr(prova, "troca_pendente", lambda: False)
    assert not prova.troca_em_curso()
    va._anotar_o_install("a" * 40, "b" * 40)
    assert prova.troca_em_curso()
    va._gravar_a_nota("a..b", f"{va.PREFIXO_DO_MOTIVO}o install saiu com o código 1")
    assert not prova.troca_em_curso()


def test_o_registro_de_antes_da_prova_diz_por_que_nao_mediu():
    assert prova.frase({"antes": "a", "alvo": "b"}) == \
        "não medido: a versão de antes não guardava a linha de base"


def test_o_reinicio_do_servico_limpa_a_falha_que_o_laco_de_quedas_deixou(monkeypatch):
    rodados = []

    def _rodar(cmd, **_k):
        rodados.append(cmd)
        return SimpleNamespace(returncode=int("reset-failed" in cmd))

    monkeypatch.setattr(troca.subprocess, "run", _rodar)
    assert troca.aplicar(["daemon"], jogo_aberto=lambda: False) == ["daemon"]
    assert rodados == [["systemctl", "--user", verbo, troca.UNIT_DO_DAEMON]
                       for verbo in ("reset-failed", "restart")]


CSVS_DO_TRIPODE = (catalogo.MAPA, catalogo.RECIBOS, catalogo.DEFEITOS)


def _plantar(caminho: Path, texto: str) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    _gravar(caminho, texto)


def _os_alvos_do_pacote() -> dict[str, Any]:
    return tomllib.loads(_texto(RAIZ / "pyproject.toml"))["tool"]["hatch"]["build"]["targets"]


@pytest.mark.parametrize("arquivo", CSVS_DO_TRIPODE)
def test_o_catalogo_e_os_recibos_do_tripode_vao_na_roda_e_na_fonte(arquivo: str) -> None:
    alvos = _os_alvos_do_pacote()
    assert alvos["wheel"]["shared-data"].get(arquivo) == f"share/hefesto-dualsense4unix/{arquivo}"
    assert arquivo in alvos["sdist"]["only-include"]


def test_o_catalogo_do_tripode_se_le_igual_na_arvore_e_no_instalado(lar, tmp_path, monkeypatch) -> None:
    da_arvore = catalogo.ler_o_catalogo()
    colunas = [campo.name for campo in dataclasses.fields(catalogo.Chave) if campo.name != "recibos"]
    esperadas = [[x[c] for c in colunas] for x in csv.DictReader(io.StringIO(_texto(RAIZ / catalogo.MAPA)))]
    lidas = [[getattr(chave, c) for c in colunas] for chave in da_arvore.chaves]
    assert [[" ".join(v) if isinstance(v, tuple) else v for v in linha] for linha in lidas] == esperadas
    do_recibo = {campo.name for campo in dataclasses.fields(catalogo.Recibo)}
    assert do_recibo <= {*_texto(RAIZ / catalogo.RECIBOS).splitlines()[0].split(",")}
    prefixo = tmp_path / "instalado"
    destinos = _os_alvos_do_pacote()["wheel"]["shared-data"]
    for arquivo in CSVS_DO_TRIPODE:
        _plantar(prefixo / destinos[arquivo], _texto(RAIZ / arquivo))
    monkeypatch.setattr(repo_files, "__file__", str(prefixo / "lib/python3/site-packages/h/utils/repo_files.py"))
    monkeypatch.setattr(sys, "prefix", str(prefixo))
    assert repo_files.encontrar_arquivo_do_repo(catalogo.MAPA) == prefixo / destinos[catalogo.MAPA]
    assert catalogo.ler_o_catalogo() == da_arvore and da_arvore.veio


def test_cada_chave_do_tripode_traz_o_recibo_da_mesma_instalacao(tmp_path: Path) -> None:
    pacote, velha = tmp_path / "pacote", tmp_path / "velha"
    assert not catalogo.ler_o_catalogo([pacote, velha]).veio
    _plantar(pacote / catalogo.MAPA, "chave,classe,estado,pares,modos,transportes,cenarios,falta,conferida\n"
                                    "luz,recurso,Fiel,Fiel 1,xbox,radio,a b,,radio: 2026-12-29\nsom,recurso,Falta,Falta 1,xbox,cabo,c,,\n")
    cabeca = "cenario,soma,lado,estado,voltas,data,onde\n"
    _plantar(velha / catalogo.RECIBOS, f"{cabeca}c,0,depois,passou,3,2026-12-01,velha\n")

    def _recibos() -> list[tuple[str, str, list[str]]]:
        lido = catalogo.ler_o_catalogo([pacote, velha])
        assert lido.veio
        return [(c.chave, c.estado, [f"{r.cenario} {r.lado} {r.estado}" for r in c.recibos]) for c in lido.chaves]

    sem_recibo = [("luz", "Fiel", []), ("som", "Falta", [])]
    assert _recibos() == sem_recibo
    for vazio in ("", cabeca):
        _plantar(pacote / catalogo.RECIBOS, vazio)
        assert _recibos() == sem_recibo
    _plantar(pacote / catalogo.RECIBOS, f"{cabeca}b,0,antes,mordeu,3,2026-12-29,pc\nb,0,depois,passou,3,2026-12-29,pc\n")
    assert _recibos() == [("luz", "Fiel", ["b antes mordeu", "b depois passou"]), ("som", "Falta", [])]
    luz = catalogo.ler_o_catalogo([pacote]).chaves[0]
    assert luz.conferida == "radio: 2026-12-29"
    assert luz.recibos[0] == catalogo.Recibo("b", "antes", "mordeu", "3", "2026-12-29", "pc", "", "", "")


_O_DIARIO_DE_CAMPO = Path(__file__).resolve().parents[2] / "scripts/campo/enviar-diario.sh"


def test_o_diario_de_campo_pesa_o_servico_e_a_janela_e_nao_pesa_no_jogo(tmp_path: Path) -> None:
    lar, arvore, bin_, dkms = (tmp_path / n for n in ("lar", "arvore", "bin", "dkms"))
    for pasta in (lar / ".local/state/hefesto-casa", arvore / "scripts", bin_,
                  dkms / "hefesto-usb-f-hid", dkms / "so-a-fonte"):
        pasta.mkdir(parents=True)
    (dkms / "hefesto-usb-f-hid/kernel-7.2-x86_64").symlink_to("1.0.0/7.2/x86_64")
    chamados, gasto = tmp_path / "chamados", tmp_path / "gasto"
    falsos = {
        "systemctl": f"""case "$*" in *is-active*) echo active ;; *show*) cat "{gasto}" ;; esac""",
        "dkms": f"echo dkms >> {chamados}", "hostname": "echo pc-de-teste", "journalctl": "echo 'AA:BB:CC:12:34:FF caiu'",
        "wpctl": ":", "lsmod": ":", "pgrep": "exit 1",
    }
    for nome, corpo in falsos.items():
        (bin_ / nome).write_text(f"#!/bin/sh\n{corpo}\n")
        (bin_ / nome).chmod(0o755)
    (arvore / "scripts/doctor.sh").write_text(f"echo doctor >> {chamados}; echo tudo certo\n")
    (arvore / "scripts/jogo-aberto.sh").write_text('[ "$JOGO_ABERTO" = 1 ]\n')
    (lar / ".local/state/hefesto-casa/diario-de-campo.url").write_text(str(tmp_path / "remoto.git"))
    ambiente = {"HOME": str(lar), "PATH": f"{bin_}:/usr/bin:/bin", "HEFESTO_ARVORE": str(arvore),
                "HEFESTO_RAIZ_DKMS": str(dkms), "GIT_CONFIG_NOSYSTEM": "1"}
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(tmp_path / "remoto.git")], check=True)
    subprocess.run(["git", "init", "-q", str(arvore)], check=True)
    for chave, valor in (("user.name", "teste"), ("user.email", "teste@exemplo")):
        subprocess.run(["git", "-C", str(arvore), "config", chave, valor], check=True)

    def volta(segundos: tuple[int, int], *, jogo: bool) -> tuple[Path, list[float]]:
        gasto.write_text("".join(
            f"Id={unidade}\nActiveEnterTimestamp=hoje\nCPUUsageNSec={s * 10**9}\nMemoryCurrent={m}\nMemoryPeak={m}\n\n"
            for unidade, s, m in (("hefesto-dualsense4unix.service", segundos[0], 210 << 20),
                                  ("app-hefesto-janela.scope", segundos[1], "[not set]"))))
        feito = subprocess.run(["bash", str(_O_DIARIO_DE_CAMPO)], timeout=60, capture_output=True, text=True,
                               env={**ambiente, "JOGO_ABERTO": str(int(jogo))})
        assert "registro de pc-de-teste" in feito.stdout, feito.stderr
        pasta = next((lar / ".local/state/hefesto-casa/diario-de-campo/pc-de-teste").iterdir())
        return pasta, [float(s) for s in re.findall(r"processador ([\d.]+) s;", (pasta / "estado.txt").read_text())]

    pasta, antes = volta((100, 7), jogo=True)
    estado = (pasta / "estado.txt").read_text()
    assert "hefesto-dualsense4unix.service: processador 100.000 s; memória 210 MB, pico 210 MB; desde hoje" in estado
    assert "app-hefesto-janela.scope: processador 7.000 s; memória sem medida" in estado
    assert "hefesto-usb-f-hid/1.0.0/7.2/x86_64\nso-a-fonte: em nenhum kernel\n" in estado
    assert (pasta / "servico.txt").read_text() == "AA:BB:CC:00:00:FF caiu\n"
    assert not chamados.exists()
    _pasta, depois = volta((160, 9), jogo=False)
    assert [d - a for a, d in zip(antes, depois, strict=True)] == [60.0, 2.0]
    assert chamados.read_text() == "doctor\n"
    os.utime(pasta / "doctor.txt", (0, 0))
    volta((161, 9), jogo=True)
    assert chamados.read_text() == "doctor\n" and (pasta / "doctor.txt").read_text() == "tudo certo\n"
    volta((162, 9), jogo=False)
    assert chamados.read_text() == "doctor\ndoctor\n"
