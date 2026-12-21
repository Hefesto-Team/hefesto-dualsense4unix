from __future__ import annotations

import asyncio
import json
import os
import pathlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any
import pytest
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.daemon import launch_env
from hefesto_dualsense4unix.daemon.subsystems import identidade_do_jogo as ij
from hefesto_dualsense4unix.daemon.subsystems.autoswitch import AnunciadorDoJogo
from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
from hefesto_dualsense4unix.integrations import jogos_locais
from hefesto_dualsense4unix.mods import instalador
from hefesto_dualsense4unix.mods import opcoes
from hefesto_dualsense4unix.mods.instalador import Lugares
from hefesto_dualsense4unix.mods.instalador import instalar
from hefesto_dualsense4unix.mods.manifesto import CHAVE_DE_JOGO
from hefesto_dualsense4unix.mods.manifesto import Manifesto
from hefesto_dualsense4unix.mods.manifesto import chave_do_jogo
from hefesto_dualsense4unix.mods.manifesto import ler_manifesto
from hefesto_dualsense4unix.mods.manifesto import loja_da_chave
from hefesto_dualsense4unix.mods.manifesto import pedidos_do_sim
from hefesto_dualsense4unix.profiles.loader import regra_do_jogo
from hefesto_dualsense4unix.profiles.loader import save_profile
from hefesto_dualsense4unix.profiles.schema import Profile
from tests.unit.apoio_as_modificacoes_rodam_fora_do_daemon import curto  # noqa: F401
from tests.unit.apoio_o_jogo_sem_appid_tambem_esta_em_cena import MESAS
from tests.unit.apoio_o_jogo_sem_appid_tambem_esta_em_cena import _servico
import hashlib
import sqlite3
import structlog
import yaml
from hefesto_dualsense4unix.integrations import audio_ks_dualsense as ks
from hefesto_dualsense4unix.integrations import camadas_vulkan as cv
from hefesto_dualsense4unix.integrations import cura_por_estrada as cpe
from hefesto_dualsense4unix.integrations import lista_de_exclusao as lx
from tests.unit.apoio_a_cura_do_engasgo_alcanca_todos_os_prefixos import EPIC
from tests.unit.apoio_a_cura_do_engasgo_alcanca_todos_os_prefixos import _registro as _registro_com_camadas
from tests.unit.apoio_o_censo_responde_como_o_lancador_responde import plantar_o_registro
from tests.unit import a_exclusao_de_antes as antiga
import shutil
import subprocess
import sys
import time
from collections.abc import Iterator
from tests.unit.apoio_a_lista_de_exclusao_tem_um_escritor_por_vez import _PONTE
from tests.unit.apoio_a_lista_de_exclusao_tem_um_escritor_por_vez import _SEGURA_A_TRAVA
from tests.unit.apoio_a_lista_de_exclusao_tem_um_escritor_por_vez import _ambiente
from tests.unit.apoio_a_lista_de_exclusao_tem_um_escritor_por_vez import _esperar_o_arquivo
from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07
from hefesto_dualsense4unix.interface.pacotes import a09_sistema as a09
import logging
from hefesto_dualsense4unix.integrations import a_roupa_do_jogo as rj
from hefesto_dualsense4unix.integrations import opcoes_por_jogo as opj
from hefesto_dualsense4unix.integrations import sentinela_do_wrapper as sdw
from hefesto_dualsense4unix.integrations import steam_input_ponte as ponte
from hefesto_dualsense4unix.integrations import steam_launch_options as slo
from hefesto_dualsense4unix.integrations import vigia_do_jogo_novo as vigia
import re
from hefesto_dualsense4unix.daemon import launch_env as le
from hefesto_dualsense4unix.daemon.subsystems import gamepad
from hefesto_dualsense4unix.profiles.schema import MatchCriteria
from hefesto_dualsense4unix.profiles.schema import ProfileModeConfig
from tests.unit.apoio_o_jogo_so_nasce_com_o_ambiente_do_proprio_arme import APPID
from tests.unit.apoio_o_jogo_so_nasce_com_o_ambiente_do_proprio_arme import LENTA_S
from tests.unit.apoio_o_jogo_so_nasce_com_o_ambiente_do_proprio_arme import TETO_S
from tests.unit.apoio_o_jogo_so_nasce_com_o_ambiente_do_proprio_arme import _a_mesa_do_lancamento
from tests.unit.apoio_o_jogo_so_nasce_com_o_ambiente_do_proprio_arme import _env_dir
from tests.unit.apoio_o_jogo_so_nasce_com_o_ambiente_do_proprio_arme import _marker
from tests.unit.apoio_o_jogo_so_nasce_com_o_ambiente_do_proprio_arme import _Mesa
from tests.unit.apoio_o_jogo_so_nasce_com_o_ambiente_do_proprio_arme import _runtime
from tests.unit.apoio_o_jogo_so_nasce_com_o_ambiente_do_proprio_arme import _ServidorNoFio
from tests.unit.apoio_o_jogo_so_nasce_com_o_ambiente_do_proprio_arme import _sock
import socket
import tempfile
import threading
from collections.abc import Sequence
from hefesto_dualsense4unix.integrations import fora_do_servico
from hefesto_dualsense4unix.integrations.steam_launch_options import WRAPPER_HOME_RELPATH
from hefesto_dualsense4unix.mods import porta as porta_mod
from tests.unit.test_extensoes import JOGO_E32 as JOGO_DO_HOOKSHOT
from tests.unit.test_extensoes import _entrar_e32 as _entrar
from tests.unit.test_extensoes import _porta_e32 as _porta
from tests.unit.test_extensoes import lancador  # noqa: F401
import struct
import hefesto_dualsense4unix as _pacote
from hefesto_dualsense4unix.integrations import ficha_declarada as fd
from hefesto_dualsense4unix.integrations.prontuario_dos_jogos import _tabela
from hefesto_dualsense4unix.integrations.prontuario_dos_jogos import levantar_censo
import importlib
from types import ModuleType
from hefesto_dualsense4unix.interface import desenho_dos_lancadores as desenho
from tests.conftest import exigir_caixa_do_bwrap
from hefesto_dualsense4unix.integrations import quem_o_jogo_le
from hefesto_dualsense4unix.profiles.steam_app import e_janela_de_lancador
import dataclasses
from hefesto_dualsense4unix.integrations import prontuario_dos_jogos as pdj
from hefesto_dualsense4unix.integrations import receitas_de_ambiente as rda
from hefesto_dualsense4unix.integrations import reposicao_dos_lancadores as rl
import stat
from hefesto_dualsense4unix.integrations import proton_pin as pp
from hefesto_dualsense4unix.utils import arquivo_de_terceiro as dono
from tests.unit.test_proton_e_video import conf  # noqa: F401
from tests.unit.test_proton_e_video import lar_p8  # noqa: F401
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import _jogo
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import _pino_na
from tests.unit.apoio_o_pino_chega_a_qualquer_computador import _steam_de_verdade
from hefesto_dualsense4unix.daemon.lifecycle import ORIGEM_EXCLUSAO
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.integrations import proton_pin
from hefesto_dualsense4unix.integrations import sentinela_do_wrapper as sw
from hefesto_dualsense4unix.profiles import loader as loader_module
from hefesto_dualsense4unix.profiles.autoswitch import AutoSwitcher
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils import session
from tests.unit.apoio_hefesto_launch_wrapper import _PROBE
from tests.unit.apoio_hefesto_launch_wrapper import _FakeDaemon
from tests.unit.apoio_hefesto_launch_wrapper import _path_sem_game_mode
from tests.unit.apoio_hefesto_launch_wrapper import _socket_path
from tests.unit.apoio_hefesto_launch_wrapper import _write_env_file
from tests.unit.test_proton_e_video import PIN_NAME
from tests.unit.test_proton_e_video import _config_vdf_p14 as _config_vdf
from hefesto_dualsense4unix.integrations import ponte_escada as pe
from hefesto_dualsense4unix.profiles.schema import PonteConfirmada
from hefesto_dualsense4unix.integrations import leitor_do_estado as leitor
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.utils import xdg_paths
from tests.unit import test_entrada_do_controle as laco
from tests.unit import apoio_o_jogo_so_nasce_com_o_ambiente_do_proprio_arme as arme
from tests.unit.apoio_o_jogo_seguinte_veste_a_propria_roupa import JOGO_A
from tests.unit import apoio_o_jogo_seguinte_veste_a_propria_roupa as _apoio_o_jogo_seguinte_veste_a_propria_roupa
from tests.unit.apoio_o_jogo_seguinte_veste_a_propria_roupa import _Mesa as _MesaDoDaemon


EMU = "emu"


JANELA_DO_EMULADOR = "emu-qt"


LEITOR = """\
import os, pathlib
print((pathlib.Path(os.environ["HOME"]) / "jogos.json").read_text())
"""


JOGOS = [
    {"chave": "SLUS-20946", "nome": "Okami", "titulo_do_jogo": "Okami"},
    {"chave": "SLUS-21050", "nome": "Shadow of the Colossus",
     "titulo_do_jogo": "Shadow of the Colossus"},
]


OKAMI = f"jogo:{EMU}:SLUS-20946"


@pytest.fixture
def casa(curto: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    lar = curto / "casa"
    lar.mkdir()
    for nome, valor in (("HOME", lar), ("XDG_CONFIG_HOME", lar / ".config"),
                        ("XDG_DATA_HOME", lar / ".local/share"),
                        ("XDG_STATE_HOME", lar / ".local/state"),
                        ("XDG_CACHE_HOME", lar / ".cache"), ("XDG_RUNTIME_DIR", curto / "run")):
        monkeypatch.setenv(nome, str(valor))
    (curto / "run").mkdir(mode=0o700)
    (lar / ".local/share/applications").mkdir(parents=True)
    bin_ = curto / "bin"
    bin_.mkdir()
    comando = bin_ / EMU
    comando.write_text("#!/bin/sh\nexit 0\n")
    comando.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    real = censo.ler_por_processo
    monkeypatch.setattr(censo, "ler_por_processo",
                        lambda leitor, **k: real(leitor, **{**k, "bwrap": False}))
    (lar / "jogos.json").write_text(json.dumps(JOGOS), encoding="utf-8")
    fonte = curto / "fonte-emu"
    fonte.mkdir()
    (fonte / "leitor.py").write_text(LEITOR, encoding="utf-8")
    (fonte / "hefesto-mod.json").write_text(json.dumps({
        "id": EMU, "nome": "Emu", "versao": "0.1.0", "api": ">=1,<3",  # (noqa-acento)
        "licenca": "MIT", "tipos": ["lancador"], "permissoes": ["lancador"],  # (noqa-acento)
        "lancador": {"rotulo": "Emu", "atalhos": [EMU], "comandos": [EMU],
                     "janelas": [JANELA_DO_EMULADOR],
                     "leitor": {"executar": ["python3", "leitor.py"]}}}), encoding="utf-8")
    instalar(str(fonte), lugares=None)
    lg = Lugares.do_xdg()
    instalador.ligar(EMU, permissoes_vistas=pedidos_do_sim(ler_manifesto(lg.codigo / EMU)),
                     lugares=lg)
    caderno = jogos_locais.jogos_com_janela()
    monkeypatch.setattr(jogos_locais, "jogos_de_janela_prontos", lambda: caderno)
    return lar


def _o_perfil_de(nome: str) -> str:
    jogo = next(j for j in jogos_locais.jogos_de_janela_prontos() if j.nome == nome)
    regra = regra_do_jogo(jogo)
    assert regra is not None, "premissa: o jogo do emulador com título tem regra própria"
    save_profile(Profile(name=nome, match=regra, priority=80))
    return nome


def _ultimo(fila: Any) -> dict[str, Any]:
    vistos = []
    while not fila.empty():
        vistos.append(fila.get_nowait())
    assert vistos, "o anunciador não disse nada"
    return dict(vistos[-1])


def test_a_chave_tem_as_duas_formas_e_um_dono_so() -> None:
    assert CHAVE_DE_JOGO.match("steam_app_9900010")
    assert chave_do_jogo(EMU, "SLUS-20946") == OKAMI and CHAVE_DE_JOGO.match(OKAMI)
    assert chave_do_jogo(EMU, "lutris:12") == "", "a forma é a do hefesto-launch"
    assert launch_env.e_jogo_de_fora(OKAMI) and not launch_env.e_jogo_de_fora("steam_app_9")
    assert (loja_da_chave("steam_app_9900010"), loja_da_chave(OKAMI)) == ("steam", EMU)
    for torta in ("../x", "jogo:Emu:x", "jogo:emu:", "jogo:emu: x", "jogo:emu:x\n", "steam_app_"):
        assert not CHAVE_DE_JOGO.match(torta), torta
        assert loja_da_chave(torta) is None, torta
    assert chave_do_jogo("Emu Grande", "x") == ""


@pytest.mark.parametrize("mesa", sorted(MESAS))
def test_o_perfil_trocou_traz_a_chave_do_jogo_do_emulador_nos_quatro(
        casa: Path, mesa: str) -> None:
    nome = _o_perfil_de("Okami")
    d = _servico(MESAS[mesa], "game", None)
    bus = EventBus()
    fila = bus.subscribe(EventTopic.PERFIL_TROCOU)
    AnunciadorDoJogo(bus, SimpleNamespace(active_profile=nome), d).ver()
    dito = _ultimo(fila)
    assert dito["jogo"] == OKAMI
    assert [c["jogo"] for c in dito["controles"]] == [OKAMI] * 4

    sem_jogo: dict[str, int] = {}
    bus2 = EventBus()
    fila2 = bus2.subscribe(EventTopic.PERFIL_TROCOU)
    AnunciadorDoJogo(bus2, SimpleNamespace(active_profile=nome), d, sem_jogo.get).ver()
    assert [c["jogo"] for c in _ultimo(fila2)["controles"]] == [OKAMI] * 4


def test_o_jogo_identidade_traz_a_chave_e_a_loja_da_extensao(
        casa: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    nome = _o_perfil_de("Shadow of the Colossus")
    d = _servico(MESAS["2 e 2"], "game", None)
    d.store.set_active_profile(nome)
    voltas = iter([False, True])
    d._is_stopping = lambda: next(voltas)  # type: ignore[method-assign]
    bus = EventBus()
    fila = bus.subscribe(EventTopic.JOGO_IDENTIDADE)
    d.bus = bus
    monkeypatch.setattr(ij, "INTERVALO_S", 0.0)
    asyncio.run(ij.identidade_do_jogo_loop(d))  # type: ignore[arg-type]
    carga = _ultimo(fila)
    assert carga["chave"] == f"jogo:{EMU}:SLUS-21050"
    assert carga["loja"] == EMU and carga["buildid"] is None


def test_a_identidade_da_chave_da_extensao_com_o_executavel_da_janela() -> None:
    carga = ij.identidade(None, jogo=OKAMI, executavel="/opt/pcsx2/pcsx2-qt")
    assert carga == {"chave": OKAMI, "executavel": "pcsx2-qt", "buildid": None, "loja": EMU,
                     "emulador": "pcsx2"}
    assert ij.identidade(None, jogo="../x")["chave"] is None


def _manifesto_com_forca() -> Manifesto:
    return Manifesto.model_validate({
        "id": "forca-mod", "nome": "Força", "api": ">=2,<3", "licenca": "MIT",
        "versao": "1.0.0", "tipos": ["processo"],  # (noqa-acento)
        "processo": {"executar": ["python3", "x.py"]},
        "opcoes": [{"id": "forca", "rotulo": "Força", "tipo": "deslizante",  # (noqa-acento)
                    "minimo": 0, "maximo": 100, "passo": 1, "padrao": 33},  # (noqa-acento)
                   {"id": "jogos", "rotulo": "Jogos", "tipo": "jogos",  # (noqa-acento)
                    "padrao": [OKAMI]}]})  # (noqa-acento)


def test_o_valor_por_jogo_do_emulador_chega_a_copia_das_opcoes(tmp_path: pathlib.Path) -> None:
    lugares = Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",  # (noqa-acento)
                      registro=tmp_path / "config" / "mods.json",
                      estado=tmp_path / "run" / "mods-estado.json")
    m = _manifesto_com_forca()
    opcoes.guardar(m, "forca", 50, lugares)
    opcoes.guardar(m, "forca", 80, lugares, jogo=OKAMI)
    opcoes.guardar(m, "jogos", [OKAMI, "steam_app_9900010"], lugares)
    opcoes.deixar_o_em_cena("forca-mod", lugares, OKAMI, m)
    copia = json.loads(opcoes.copia_da_extensao("forca-mod", lugares).read_text())
    assert copia["forca"] == 80
    assert copia["jogos"] == [OKAMI, "steam_app_9900010"]
    assert opcoes.em_cena("forca-mod", lugares) == OKAMI


@pytest.mark.parametrize("mesa", sorted(MESAS))
def test_o_jogo_da_steam_segue_como_hoje(mesa: str, tmp_path: pathlib.Path) -> None:
    d = _servico(MESAS[mesa], "game", 9900010)
    bus = EventBus()
    fila = bus.subscribe(EventTopic.PERFIL_TROCOU)
    AnunciadorDoJogo(bus, SimpleNamespace(active_profile=None), d).ver()
    dito = _ultimo(fila)
    assert dito["jogo"] == "steam_app_9900010"
    assert [c["jogo"] for c in dito["controles"]] == ["steam_app_9900010"] * 4
    carga = ij.identidade(9900010, raiz_proc=tmp_path, pastas=[])
    assert (carga["chave"], carga["loja"]) == ("steam_app_9900010", "steam")


def test_a_janela_da_extensao_fria_lista_o_jogo_do_emulador_com_perfil(
        casa: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07

    nome = _o_perfil_de("Okami")
    monkeypatch.setattr(jogos_locais, "_NOMES_DAS_JANELAS", None)
    assert (OKAMI, nome) in a07._jogos_com_perfil()


HOOKSHOT = "jogo:hookshot:hookshot-ocarina-of-time"


def _janela_em_foco(d: Any, classe: str) -> None:
    d.store.record_window_detect_read("x11", classe)
    assert d.store.window_detect_current_class == classe


def _dito_com(d: Any, perfil: str, jogo_de: Any = None) -> dict[str, Any]:
    bus = EventBus()
    fila = bus.subscribe(EventTopic.PERFIL_TROCOU)
    AnunciadorDoJogo(bus, SimpleNamespace(active_profile=perfil), d, jogo_de).ver()
    return _ultimo(fila)


@pytest.mark.parametrize("mesa", sorted(MESAS))
def test_o_jogo_sem_appid_se_nomeia_pela_janela_que_a_extensao_declarou(
        casa: Path, monkeypatch: pytest.MonkeyPatch, mesa: str) -> None:
    caderno = [*jogos_locais.jogos_de_janela_prontos(), jogos_locais.JogoLocal(
        appid="", nome="Zelda", fonte="hookshot", lancador="Hookshot", chave="hookshot",
        jogo=HOOKSHOT)]
    monkeypatch.setattr(jogos_locais, "jogos_de_janela_prontos", lambda: caderno)
    d = _servico(MESAS[mesa], "game", None)
    _janela_em_foco(d, "Hookshot")
    dito = _dito_com(d, "Meu Zelda renomeado")
    assert dito["jogo"] == HOOKSHOT and dito["em_cena"] is True
    assert [c["jogo"] for c in dito["controles"]] == [HOOKSHOT] * 4
    sem_jogo: dict[str, int] = {}
    assert [c["jogo"] for c in _dito_com(d, "Meu Zelda renomeado", sem_jogo.get)[
        "controles"]] == [HOOKSHOT] * 4

    _janela_em_foco(d, "outro-programa")
    assert _dito_com(d, "Meu Zelda renomeado")["jogo"] is None
    _janela_em_foco(d, "hookshot")
    d._game_signal = SimpleNamespace(authority="daemon")
    fora = _dito_com(d, "Meu Zelda renomeado")
    assert fora["jogo"] is None and fora["em_cena"] is False


def _porta_com(jogos: dict[str, list[dict[str, Any]]], vivas: tuple[str, ...]) -> Any:
    from hefesto_dualsense4unix.mods.porta import Porta

    porta = object.__new__(Porta)
    porta._jogos_dos_lancadores = jogos
    porta._conexoes = [SimpleNamespace(sessao=SimpleNamespace(mod_id=m)) for m in vivas]
    return porta


def test_o_jogo_que_a_extensao_entregou_pelo_lancador_jogos_se_nomeia_pela_janela(
        casa: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    jogos = {"hookshot": [{"chave": "hookshot-ocarina-of-time", "nome": "Zelda",
                           "abrir": ["hefesto-hookshot"], "janela": "hookshot"}]}
    assert _porta_com(jogos, ("hookshot",)).jogo_da_janela("HookShot") == HOOKSHOT
    assert _porta_com(jogos, ()).jogo_da_janela("hookshot") is None
    assert _porta_com(jogos, ("hookshot",)).jogo_da_janela("") is None
    torto = {"hookshot": [{**jogos["hookshot"][0], "chave": "a b"}]}
    assert _porta_com(torto, ("hookshot",)).jogo_da_janela("hookshot") is None

    monkeypatch.setattr(jogos_locais, "jogos_de_janela_prontos", lambda: [])
    for mesa in sorted(MESAS):
        d = _servico(MESAS[mesa], "game", None)
        d._mods_supervisor = SimpleNamespace(porta=_porta_com(jogos, ("hookshot",)))
        _janela_em_foco(d, "hookshot")
        dito = _dito_com(d, "Qualquer")
        assert dito["jogo"] == HOOKSHOT
        assert [c["jogo"] for c in dito["controles"]] == [HOOKSHOT] * 4


def _identidade_de(d: Any, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    voltas = iter([False, True])
    d._is_stopping = lambda: next(voltas)
    d.bus = EventBus()
    fila = d.bus.subscribe(EventTopic.JOGO_IDENTIDADE)
    monkeypatch.setattr(ij, "INTERVALO_S", 0.0)
    asyncio.run(ij.identidade_do_jogo_loop(d))
    return _ultimo(fila)


@pytest.mark.parametrize("fonte", ["caderno", "porta"])
def test_o_perfil_trocou_e_o_jogo_identidade_dizem_o_mesmo_jogo_da_janela(
        casa: Path, monkeypatch: pytest.MonkeyPatch, fonte: str) -> None:
    caderno = [jogos_locais.JogoLocal(appid="", nome="Zelda", fonte="hookshot",
                                      lancador="Hookshot", chave="hookshot", jogo=HOOKSHOT)]
    jogos = {"hookshot": [{"chave": "hookshot-ocarina-of-time", "nome": "Zelda",
                           "janela": "hookshot"}]}
    monkeypatch.setattr(jogos_locais, "jogos_de_janela_prontos",
                        lambda: caderno if fonte == "caderno" else [])
    d = _servico(MESAS["2 e 2"], "game", None)
    d._mods_supervisor = SimpleNamespace(porta=_porta_com(jogos, ("hookshot",)))
    d.store.set_active_profile("Meu Zelda renomeado")
    _janela_em_foco(d, "Hookshot")
    assert _dito_com(d, "Meu Zelda renomeado")["jogo"] == HOOKSHOT
    carga = _identidade_de(d, monkeypatch)
    assert (carga["chave"], carga["loja"]) == (HOOKSHOT, "hookshot")

    _janela_em_foco(d, "outro-programa")
    assert _dito_com(d, "Meu Zelda renomeado")["jogo"] is None
    assert _identidade_de(d, monkeypatch)["chave"] is None


@pytest.mark.parametrize("mesa", sorted(MESAS))
def test_a_janela_do_jogo_que_so_a_extensao_declara_entra_em_cena(
        monkeypatch: pytest.MonkeyPatch, mesa: str) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import tato_vivo

    monkeypatch.setattr(jogos_locais, "jogos_de_janela_prontos", lambda: [])
    jogos = {"qualquer-lancador": [{"chave": "um-jogo", "nome": "Um jogo",
                                    "janela": "Janela-Do-Jogo"}]}
    d = _servico(MESAS[mesa], "daemon", None)
    _janela_em_foco(d, "janela-do-jogo")
    d._mods_supervisor = SimpleNamespace(porta=_porta_com(jogos, ("qualquer-lancador",)))
    assert d._janela_de_jogo_em_foco() is True
    assert tato_vivo.ha_jogo(d) is True
    assert tato_vivo.jogo_do_ouvido(d) == "janela:janela-do-jogo"

    d._mods_supervisor = SimpleNamespace(porta=_porta_com(jogos, ()))
    assert d._janela_de_jogo_em_foco() is False
    assert tato_vivo.ha_jogo(d) is False and tato_vivo.jogo_do_ouvido(d) == ""
    d._mods_supervisor = None
    assert d._janela_de_jogo_em_foco() is False


@pytest.fixture
def _as_extensoes_de_caixa_ligadas(monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.as_caixas_das_extensoes import ligar

    ligar(monkeypatch)


RAIZ = Path(__file__).resolve().parents[2]




_GOG_APPID = "1999999997"


_UMU = "umu-9970400"


_JANELA = "steam_app_9970400"


_LUTRIS = "net.lutris.Lutris"


_NAO_VEIO_DO_LEITOR = {
    "SDL_GAMECONTROLLER_IGNORE_DEVICES": "",
    "SDL_JOYSTICK_HIDAPI": "",
    "SDL_GAMECONTROLLER_USE_BUTTON_LABELS": "",
    "SDL_ACCELEROMETER_AS_JOYSTICK": "",
    "PROTON_DISABLE_HIDRAW": "",
    "PROTON_KEEP_SONY_AUDIO_ENDPOINT_VISIBLE": "",
    "PROTON_ENABLE_MHWILDS_USB_AUDIO": "",
}


_SEM_MEDIDA = {"__GL_SHADER_DISK_CACHE", "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP"}


@pytest.fixture
def _lar(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    lar = tmp_path / "lar"
    lar.mkdir()
    monkeypatch.setenv("HOME", str(lar))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(lar / ".config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(lar / ".local" / "state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(lar / ".local" / "share"))
    from hefesto_dualsense4unix.utils.xdg_paths import launch_env_dir

    amb = launch_env_dir(ensure=True)
    (amb / "default.env").write_text("".join(f"{k}={v}\n" for k, v in _PONTE.items()))
    return lar


def _md5(caminho: Path) -> str:
    return hashlib.md5(caminho.read_bytes()).hexdigest()


def _flatpak(lar: Path, app_id: str) -> None:
    meta = lar / ".local/share/flatpak/app" / app_id / "current" / "active"
    meta.mkdir(parents=True, exist_ok=True)
    (meta / "metadata").write_text(f"[Application]\nname={app_id}\n")


_ESQUEMA = (
    "CREATE TABLE games (id INTEGER PRIMARY KEY, name TEXT, sortname TEXT, slug TEXT, "
    "installer_slug TEXT, parent_slug TEXT, platform TEXT, runner TEXT, executable TEXT, "
    "directory TEXT, updated DATETIME, lastplayed INTEGER, installed INTEGER, "
    "installed_at INTEGER, year INTEGER, configpath TEXT, has_custom_banner INTEGER, "
    "has_custom_icon INTEGER, has_custom_coverart_big INTEGER, playtime REAL, "
    "service TEXT, service_id TEXT, discord_id TEXT)"
)


_YML_DO_JOGO = (
    "game:\n"
    "  exe: /casa/Games/recettear/drive_c/GOG Games/Recettear/recettear.exe\n"
    "  prefix: /casa/Games/recettear\n"
    "system:\n"
    "  env:\n"
    "    MANGOHUD: '1'\n"
    "wine:\n"
    "  version: ge-proton\n"
)


def _lutris(casa_config: Path, casa_dados: Path, *, yml: str = _YML_DO_JOGO) -> Path:
    casa_dados.mkdir(parents=True, exist_ok=True)
    if casa_config != casa_dados:
        casa_config.parent.mkdir(parents=True, exist_ok=True)
        casa_config.symlink_to(casa_dados)
    (casa_dados / "games").mkdir(exist_ok=True)
    umu = casa_dados / "runtime/umu-games/umu-games.json"
    umu.parent.mkdir(parents=True, exist_ok=True)
    umu.write_text(json.dumps([
        {"name": "Outro", "store": "egs", "appid": "x1", "notes": None, "umu_id": "umu-1"},
        {"name": "Recettear", "store": "gog", "appid": _GOG_APPID, "notes": None,
         "umu_id": _UMU}]))
    con = sqlite3.connect(casa_dados / "pga.db")
    with con:
        con.execute(_ESQUEMA)
        con.execute(
            "INSERT INTO games (name, slug, runner, executable, directory, installed, "
            "configpath, service, service_id) VALUES (?,?,?,?,?,?,?,?,?)",
            ("Recettear", "recettear", "wine", "recettear.exe", "/casa/Games/recettear",
             1, "recettear-1759370000", "gog", _GOG_APPID))
    con.close()
    alvo = casa_dados / "games" / "recettear-1759370000.yml"
    alvo.write_text(yml)
    return alvo


def _lutris_flatpak(lar: Path, **k: str) -> Path:
    _flatpak(lar, _LUTRIS)
    raiz = lar / ".var/app" / _LUTRIS
    return _lutris(raiz / "config/lutris", raiz / "data/lutris", **k)


def _lutris_nativo(lar: Path) -> Path:
    alvo = _lutris(lar / ".local/share/lutris", lar / ".local/share/lutris")
    (lar / ".config").mkdir(exist_ok=True)
    (lar / ".config/lutris").symlink_to(lar / ".local/share/lutris")
    return alvo


def _caixa(lar: Path) -> Path:
    return lar / ".local/share/flatpak/overrides" / _LUTRIS


def _carona(lar: Path) -> tuple[str, ...]:
    return cpe.curar_todas_as_estradas(lar=lar, raiz_sistema=lar.parent / "sistema")


def _env_do_yml(alvo: Path) -> dict[str, object]:
    dado = yaml.safe_load(alvo.read_text())
    env = (dado.get("system") or {}).get("env") or {}
    assert isinstance(env, dict), dado
    return env


def _nossas_na_caixa(lar: Path) -> dict[str, str]:
    linhas = _caixa(lar).read_text().splitlines()
    return {k: v for k, _, v in (x.partition("=") for x in linhas) if k in _PONTE}


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_o_jogo_do_lutris_sai_pela_camada_dele(_lar: Path) -> None:
    yml = _lutris_flatpak(_lar)
    assert "lutris" in _carona(_lar)
    assert len(_nossas_na_caixa(_lar)) == 9
    assert antiga.adicionar(_JANELA, lancador="lutris", nome="Recettear", lar=_lar) == "adicionado"
    env = _env_do_yml(yml)
    for chave in ("SDL_GAMECONTROLLER_IGNORE_DEVICES", "PROTON_DISABLE_HIDRAW"):
        assert chave in env, (
            f"Recettear (Lutris Flatpak, excluído) herda da caixa {chave}="
            f"{_PONTE[chave]}: o `.yml` dele não cobre a caixa ({env})")
    assert len(_nossas_na_caixa(_lar)) == 9, "a caixa é de todos os jogos, e foi tocada"
    assert env.get("MANGOHUD") == "1", "o que é de quem usa no `.yml` ficou"


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_a_carona_mantem_o_yml_do_excluido(_lar: Path) -> None:
    yml = _lutris_flatpak(_lar)
    antes = yml.read_text()
    assert antiga.adicionar(_JANELA, lancador="lutris", nome="Recettear", lar=_lar) == "adicionado"
    assert yml.read_text() == antes, "sem o nosso na caixa, não há o que cobrir"
    _carona(_lar)
    assert "SDL_GAMECONTROLLER_IGNORE_DEVICES" in _env_do_yml(yml)
    assert lx.tirar(_JANELA, lar=_lar) == "removido"
    assert yml.read_text() == antes, "a volta exata, com o registro que a carona anotou"


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_o_valor_de_cada_chave_e_o_nao_veio_do_leitor(_lar: Path) -> None:
    yml = _lutris_flatpak(_lar)
    _carona(_lar)
    antiga.adicionar(_JANELA, lancador="lutris", nome="Recettear", lar=_lar)
    env = _env_do_yml(yml)
    nossas = {k: v for k, v in env.items() if k in _PONTE}
    assert set(nossas) == set(_NAO_VEIO_DO_LEITOR), (
        f"o `.yml` cobre {sorted(nossas)}; o leitor de cada uma da caixa "
        f"pede {sorted(_NAO_VEIO_DO_LEITOR)}")
    for chave, valor in nossas.items():
        assert valor is not None, f"{chave}: valor nulo — o Lutris pula a chave e vale a caixa"
        assert valor == _NAO_VEIO_DO_LEITOR[chave], (chave, valor)
    assert not _SEM_MEDIDA & set(env), f"o par da NVIDIA entrou sem medida: {env}"


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_com_um_antes_do_usuario_na_caixa_o_yml_leva_o_do_usuario(_lar: Path) -> None:
    yml = _lutris_flatpak(_lar)
    caixa = _caixa(_lar)
    caixa.parent.mkdir(parents=True, exist_ok=True)
    caixa.write_text("[Environment]\n__GL_SHADER_DISK_CACHE=0\n")
    _carona(_lar)
    assert _nossas_na_caixa(_lar)["__GL_SHADER_DISK_CACHE"] == "1"
    antiga.adicionar(_JANELA, lancador="lutris", nome="Recettear", lar=_lar)
    env = _env_do_yml(yml)
    assert env.get("__GL_SHADER_DISK_CACHE") == "0", env
    assert "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP" not in env, env


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_tirar_devolve_o_yml_byte_a_byte(_lar: Path) -> None:
    yml = _lutris_flatpak(_lar)
    _carona(_lar)
    md5 = _md5(yml)
    antiga.adicionar(_JANELA, lancador="lutris", nome="Recettear", lar=_lar)
    assert _md5(yml) != md5
    assert lx.tirar(_JANELA, lar=_lar) == "removido"
    assert _md5(yml) == md5, yml.read_text()


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_com_uma_linha_do_usuario_no_meio_so_os_nossos_saem(_lar: Path) -> None:
    yml = _lutris_flatpak(_lar)
    _carona(_lar)
    antiga.adicionar(_JANELA, lancador="lutris", nome="Recettear", lar=_lar)
    dado = yaml.safe_load(yml.read_text())
    dado["system"]["env"]["DXVK_HUD"] = "fps"
    dado["game"]["args"] = "-windowed"
    yml.write_text(yaml.safe_dump(dado, default_flow_style=False))
    assert lx.tirar(_JANELA, lar=_lar) == "removido"
    depois = yaml.safe_load(yml.read_text())
    assert depois["system"]["env"] == {"MANGOHUD": "1", "DXVK_HUD": "fps"}, depois
    assert depois["game"]["args"] == "-windowed"


def _heroic(lar: Path, jogos: dict[str, dict[str, object]], *, rel: str =
            ".var/app/com.heroicgameslauncher.hgl/config/heroic",
            moradores: dict[Path, list[str]] | None = None, base: int = 100) -> Path:
    casa = lar / rel
    (casa / "store_cache").mkdir(parents=True)
    (casa / "GamesConfig").mkdir()
    (casa / "config.json").write_text(json.dumps({"defaultSettings": {
        "enviromentOptions": [{"key": "MANGOHUD", "value": "1"}]}}))
    (casa / "store_cache" / "umu.json").write_text(json.dumps(
        {f"legendary_{app}": f"umu-{base + i}" for i, app in enumerate(jogos)}))
    (casa / "store_cache" / "legendary_library.json").write_text(json.dumps({"library": [
        {"app_name": app, "title": app, "is_installed": True} for app in jogos]}))
    plantar_o_registro(casa, list(jogos))
    for app, copia in jogos.items():
        if copia:
            (casa / "GamesConfig" / f"{app}.json").write_text(json.dumps({app: copia}))
    for prefixo, apps in (moradores or {}).items():
        (prefixo / "installed_games").write_text(json.dumps(apps))
    return casa


def _prefixo(caminho: Path, texto: str = "WINE REGISTRY Version 2\n\n") -> Path:
    (caminho / "pfx").mkdir(parents=True)
    (caminho / "pfx" / "system.reg").write_text(texto)
    return caminho


def _janela(i: int) -> str:
    return f"steam_app_{100 + i}"


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
@pytest.mark.parametrize("como", ["pela-copia", "pelo-installed-games"])
def test_o_prefixo_dividido_fica_com_o_device_ks(
        _lar: Path, monkeypatch: pytest.MonkeyPatch, como: str) -> None:
    from hefesto_dualsense4unix.daemon import launch_env

    dividido = _prefixo(_lar / "Games/Heroic/Prefixes/Dividido")
    a: dict[str, object] = {"winePrefix": str(dividido)}
    b: dict[str, object] = {"winePrefix": str(dividido)} if como == "pela-copia" else {}
    _heroic(_lar, {"A": a, "B": b},
            moradores={dividido: ["A", "B"]} if como != "pela-copia" else None)
    monkeypatch.setattr(ks, "controles_do_registro",
                        lambda *x, **k: [ks.Controle(pid=0x0CE6, bus=1, dev=7, usec=42)])
    assert antiga.adicionar(_janela(0), lancador="heroic", nome="A", lar=_lar) == "adicionado"
    assert lx.prefixos_excluidos() == frozenset(), (
        "A e B moram no mesmo prefixo e só A foi excluído: B perderia a háptica")
    assert launch_env._device_ks_nos_lancadores()["prefixos"] == 1
    assert "HEFESTOKS" in (dividido / "pfx" / "system.reg").read_text(), (
        "a carona do KS pulou o prefixo de B, que não foi excluído")
    assert antiga.adicionar(_janela(1), lancador="heroic", nome="B", lar=_lar) == "adicionado"
    assert lx.prefixos_excluidos() == frozenset({dividido.resolve()}), (
        "com A e B excluídos, o prefixo sai")
    assert launch_env._device_ks_nos_lancadores()["prefixos"] == 0


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_o_prefixo_de_um_jogo_so_continua_saindo(_lar: Path) -> None:
    so_dele = _prefixo(_lar / "Games/Heroic/Prefixes/A")
    _heroic(_lar, {"A": {"winePrefix": str(so_dele)}}, moradores={so_dele: ["A"]})
    antiga.adicionar(_janela(0), lancador="heroic", nome="A", lar=_lar)
    assert lx.prefixos_excluidos() == frozenset({so_dele.resolve()})


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_o_prefixo_global_tem_por_morador_quem_nao_tem_o_seu(_lar: Path) -> None:
    global_ = _prefixo(_lar / "Games/Heroic/Prefixes/default")
    casa = _heroic(_lar, {"A": {"winePrefix": str(global_)}, "C": {}})
    dado = json.loads((casa / "config.json").read_text())
    dado["defaultSettings"]["winePrefix"] = str(global_)
    (casa / "config.json").write_text(json.dumps(dado))
    antiga.adicionar(_janela(0), lancador="heroic", nome="A", lar=_lar)
    assert lx.prefixos_excluidos() == frozenset(), "C mora no prefixo global e não foi excluído"


def _dividido_com_b_fora_do_disco(lar: Path, *, extra: tuple[str, ...] = ()) -> tuple[Path, Path]:
    dividido = _prefixo(lar / "Games/Heroic/Prefixes/Dividido")
    casa = _heroic(lar, {"A": {"winePrefix": str(dividido)},
                         "B": {"winePrefix": str(dividido)}},
                   moradores={dividido: ["A", "B", *extra]})
    biblioteca = casa / "store_cache" / "legendary_library.json"
    dado = json.loads(biblioteca.read_text())
    for jogo in dado["library"]:
        jogo["is_installed"] = jogo["app_name"] == "A"
    biblioteca.write_text(json.dumps(dado))
    registro = casa / "legendaryConfig/legendary/installed.json"
    instalados = json.loads(registro.read_text())
    del instalados["B"]
    registro.write_text(json.dumps(instalados))
    return dividido, casa


def _o_ks_no(prefixo: Path, monkeypatch: pytest.MonkeyPatch) -> bool:
    from hefesto_dualsense4unix.daemon import launch_env

    monkeypatch.setattr(ks, "controles_do_registro",
                        lambda *x, **k: [ks.Controle(pid=0x0CE6, bus=1, dev=7, usec=42)])
    launch_env._device_ks_nos_lancadores()
    return bool("HEFESTOKS" in (prefixo / "pfx" / "system.reg").read_text())


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_o_morador_que_saiu_do_disco_nao_divide_o_prefixo(
        _lar: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dividido, _ = _dividido_com_b_fora_do_disco(_lar)
    assert antiga.adicionar(_janela(0), lancador="heroic", nome="A", lar=_lar) == "adicionado"
    assert lx.prefixos_excluidos() == frozenset({dividido.resolve()}), (
        "B saiu do disco e o prefixo seguiu dividido: A, excluído, fica com o KS")
    assert not _o_ks_no(dividido, monkeypatch), "a carona do KS escreveu no prefixo de A"


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_o_desinstalado_que_volta_divide_de_novo(
        _lar: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dividido, casa = _dividido_com_b_fora_do_disco(_lar)
    antiga.adicionar(_janela(0), lancador="heroic", nome="A", lar=_lar)
    assert lx.prefixos_excluidos() == frozenset({dividido.resolve()})
    plantar_o_registro(casa, ["B"])
    assert lx.prefixos_excluidos() == frozenset(), "B voltou ao disco e o prefixo seguiu fora"
    assert _o_ks_no(dividido, monkeypatch), "B voltou ao disco sem o device KS"


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_quem_o_censo_nao_conhece_continua_morando(_lar: Path) -> None:
    dividido, _ = _dividido_com_b_fora_do_disco(_lar, extra=("sideload-a-mao",))
    antiga.adicionar(_janela(0), lancador="heroic", nome="A", lar=_lar)
    assert lx.prefixos_excluidos() == frozenset(), (
        "o jogo que o censo não conhece deixou de morar no prefixo")
    assert lx._moradores(dividido.resolve(), _lar / ".var/app/com.heroicgameslauncher.hgl"
                         "/config/heroic") == {"A", "sideload-a-mao"}


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_sem_o_censo_nada_sai_e_o_diario_diz(_lar: Path) -> None:
    _, casa = _dividido_com_b_fora_do_disco(_lar)
    (casa / "store_cache" / "gog_library.json").write_text(json.dumps({"games": "torto"}))
    lx._DIVIDIDOS_DITOS.clear()
    antiga.adicionar(_janela(0), lancador="heroic", nome="A", lar=_lar)
    with structlog.testing.capture_logs() as diario:
        assert lx.prefixos_excluidos() == frozenset()
    linhas = [x for x in diario if x.get("event") == "exclusao_prefixo_dividido"]
    assert linhas and linhas[0].get("sem_censo") == 1, diario


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_a_loja_sem_conta_nao_desliga_o_censo(
        _lar: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dividido, casa = _dividido_com_b_fora_do_disco(_lar)
    (casa / "store_cache" / "nile_library.json").write_text("{}")
    assert censo._heroic(casa).erros == [], "a loja sem conta virou erro do censo"
    assert antiga.adicionar(_janela(0), lancador="heroic", nome="A", lar=_lar) == "adicionado"
    assert lx.prefixos_excluidos() == frozenset({dividido.resolve()}), (
        "com a Amazon sem conta, B (fora do disco) seguiu morando no prefixo de A")
    assert not _o_ks_no(dividido, monkeypatch), "a carona do KS escreveu no prefixo de A"


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_com_o_censo_torto_o_prefixo_global_segue_somando_quem_esta_instalado(
        _lar: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    global_ = _prefixo(_lar / "Games/Heroic/Prefixes/default")
    casa = _heroic(_lar, {"A": {"winePrefix": str(global_)}, "C": {}})
    dado = json.loads((casa / "config.json").read_text())
    dado["defaultSettings"]["winePrefix"] = str(global_)
    (casa / "config.json").write_text(json.dumps(dado))
    (casa / "store_cache" / "gog_library.json").write_text(json.dumps({"games": "torto"}))
    assert censo._heroic(casa).erros, "a régua precisa do censo com erro"
    assert antiga.adicionar(_janela(0), lancador="heroic", nome="A", lar=_lar) == "adicionado"
    assert lx.prefixos_excluidos() == frozenset(), (
        "C, instalado e sem cópia, deixou de morar no prefixo global")
    assert _o_ks_no(global_, monkeypatch), "C, que não foi excluído, perdeu o device KS"


def _epic_ligada(raiz: Path) -> bool:
    camadas = cv.ler_camadas(raiz / "pfx" / "system.reg", prefixo=raiz)
    return next(c for c in camadas if c.caminho_windows == EPIC).ligada


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_a_cura_dos_prefixos_compara_o_prefixo_pelo_caminho(
        _lar: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _flatpak(_lar, "com.heroicgameslauncher.hgl")
    comandos = tmp_path / "bin"
    comandos.mkdir()
    (comandos / "heroic").write_text("#!/bin/sh\n")
    (comandos / "heroic").chmod(0o755)
    monkeypatch.setenv("PATH", f"{comandos}{os.pathsep}{os.environ.get('PATH', '')}")
    reg = _registro_com_camadas((EPIC, "00000000"))
    um = _prefixo(_lar / "Games/Heroic/Prefixes/Dividido", reg)
    outro = _prefixo(_lar / "Outra/Prefixes/Dividido", reg)
    _heroic(_lar, {"A": {"winePrefix": str(um)}}, moradores={um: ["A"]})
    _heroic(_lar, {"C": {"winePrefix": str(outro)}}, rel=".config/heroic",
            moradores={outro: ["C"]}, base=200)
    antiga.adicionar(_janela(0), lancador="heroic", nome="A", lar=_lar)
    assert _epic_ligada(um) and _epic_ligada(outro)
    cv.curar_todos(_lar, excluir=sorted(str(p) for p in lx.prefixos_excluidos()))
    assert _epic_ligada(um), "a cura desligou a camada do jogo excluído"
    assert not _epic_ligada(outro), (
        "a cura pulou o prefixo de C, de outra casa, só porque a pasta tem o mesmo nome")


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_o_lutris_nativo_fica_como_esta(_lar: Path) -> None:
    _flatpak(_lar, _LUTRIS)
    _carona(_lar)
    assert len(_nossas_na_caixa(_lar)) == 9
    yml = _lutris_nativo(_lar)
    md5 = _md5(yml)
    assert antiga.adicionar(_JANELA, lancador="lutris", nome="Recettear", lar=_lar) == "adicionado"
    assert _md5(yml) == md5, yml.read_text()


def _lutris_com_a_configuracao_a_parte(casa_config: Path, casa_dados: Path) -> Path:
    alvo = _lutris(casa_dados, casa_dados)
    (casa_config / "games").mkdir(parents=True)
    (casa_config / "runners").mkdir()
    (casa_config / "runners" / "wine.yml").write_text("wine:\n  version: ge-proton\n")
    movido = casa_config / "games" / alvo.name
    alvo.rename(movido)
    return movido


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_com_a_configuracao_a_parte_a_exclusao_acha_o_yml_pelo_banco_dos_dados(
        _lar: Path) -> None:
    _flatpak(_lar, _LUTRIS)
    raiz = _lar / ".var/app" / _LUTRIS
    yml = _lutris_com_a_configuracao_a_parte(raiz / "config/lutris", raiz / "data/lutris")
    _carona(_lar)
    assert antiga.adicionar(_JANELA, lancador="lutris", nome="Recettear", lar=_lar) == "adicionado"
    assert _env_do_yml(yml).get("SDL_GAMECONTROLLER_IGNORE_DEVICES") == "", (
        f"o jogo excluído herda da caixa o IGNORE: {yml.read_text()}")


_XALIA = "PROTON_USE_XALIA"


_SO_SUPORTADAS = "XALIA_SUPPORTED_ONLY"


_RECORTE_DO_PROTON = RAIZ / "tests/fixtures/proton/GE-Proton11-7-o-padrao-do-xalia.txt"


_YML_PELO_WINE = _YML_DO_JOGO.replace("version: ge-proton", "version: wine-ge-8-26-x86_64")


def _lutris_flatpak_pelo_wine(lar: Path) -> Path:
    yml = _lutris_flatpak(lar, yml=_YML_PELO_WINE)
    con = sqlite3.connect(lar / ".var/app" / _LUTRIS / "data/lutris/pga.db")
    with con:
        con.execute("UPDATE games SET service = 'steam', service_id = '9970400'")
    con.close()
    return yml


def _padrao_do_script(compat_config: frozenset[str] = frozenset()) -> dict[str, str]:
    class _Script:
        def __init__(self) -> None:
            self.env: dict[str, str] = {}
            self.compat_config = set(compat_config)

    script = _Script()
    exec(compile(_RECORTE_DO_PROTON.read_text(encoding="utf-8"),
                 str(_RECORTE_DO_PROTON), "exec"), {"self": script})
    return script.env


def _o_xalia_do(yml: Path) -> dict[str, object]:
    env = _env_do_yml(yml)
    return {k: env[k] for k in (_XALIA, _SO_SUPORTADAS) if k in env}


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_o_jogo_pelo_proton_ganha_o_par(_lar: Path) -> None:
    yml = _lutris_flatpak(_lar)
    _carona(_lar)
    with structlog.testing.capture_logs() as diario:
        assert antiga.adicionar(_JANELA, lancador="lutris", nome="Recettear",
                                lar=_lar) == "adicionado"
    assert _o_xalia_do(yml) == {_XALIA: "1", _SO_SUPORTADAS: "1"}, yml.read_text()
    linhas = [x for x in diario if x.get("event") == "camada_do_lutris_xalia"]
    assert linhas and linhas[0]["par"] == 1 and linhas[0]["jogo"] == yml.stem, diario


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_o_par_e_o_padrao_do_script_do_proton(_lar: Path) -> None:
    padrao = _padrao_do_script()
    assert padrao == {_XALIA: "1", _SO_SUPORTADAS: "1"}, padrao
    assert _padrao_do_script(frozenset({"noxalia"})) == {_XALIA: "0"}
    yml = _lutris_flatpak(_lar)
    _carona(_lar)
    antiga.adicionar(_JANELA, lancador="lutris", nome="Recettear", lar=_lar)
    assert _o_xalia_do(yml) == padrao


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_o_jogo_pelo_wine_fica_com_o_da_caixa(_lar: Path) -> None:
    yml = _lutris_flatpak_pelo_wine(_lar)
    assert not cpe._pelo_proton_do_yml(yml, _lar)
    _carona(_lar)
    antiga.adicionar(_JANELA, lancador="lutris", nome="Recettear", lar=_lar)
    env = _env_do_yml(yml)
    assert "SDL_GAMECONTROLLER_IGNORE_DEVICES" in env, "a exclusão não cobriu a caixa"
    assert _o_xalia_do(yml) == {}, yml.read_text()


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_o_par_segue_o_wine_do_jogo(_lar: Path) -> None:
    yml = _lutris_flatpak(_lar)
    _carona(_lar)
    antiga.adicionar(_JANELA, lancador="lutris", nome="Recettear", lar=_lar)
    assert _o_xalia_do(yml) == {_XALIA: "1", _SO_SUPORTADAS: "1"}

    def trocar(versao: str) -> None:
        dado = yaml.safe_load(yml.read_text())
        dado["wine"]["version"] = versao
        yml.write_text(yaml.safe_dump(dado, default_flow_style=False))

    trocar("wine-ge-8-26-x86_64")
    _carona(_lar)
    assert _o_xalia_do(yml) == {}, f"o par ficou no jogo pelo Wine:\n{yml.read_text()}"
    assert "SDL_GAMECONTROLLER_IGNORE_DEVICES" in _env_do_yml(yml)
    trocar("ge-proton")
    _carona(_lar)
    assert _o_xalia_do(yml) == {_XALIA: "1", _SO_SUPORTADAS: "1"}
    assert lx.tirar(_JANELA, lar=_lar) == "removido"
    assert _o_xalia_do(yml) == {}


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
def test_tirar_da_lista_tira_as_duas(_lar: Path) -> None:
    yml = _lutris_flatpak(_lar)
    _carona(_lar)
    antiga.adicionar(_JANELA, lancador="lutris", nome="Recettear", lar=_lar)
    dado = yaml.safe_load(yml.read_text())
    dado["system"]["env"]["DXVK_HUD"] = "fps"
    yml.write_text(yaml.safe_dump(dado, default_flow_style=False))
    assert lx.tirar(_JANELA, lar=_lar) == "removido"
    assert _env_do_yml(yml) == {"MANGOHUD": "1", "DXVK_HUD": "fps"}, yml.read_text()


@pytest.mark.usefixtures("_as_extensoes_de_caixa_ligadas")
@pytest.mark.usefixtures("_lar")
@pytest.mark.parametrize("onde", ["no-yml", "na-caixa"])
def test_o_xalia_que_o_usuario_pos_manda(_lar: Path, onde: str) -> None:
    if onde == "no-yml":
        yml = _lutris_flatpak(_lar, yml=_YML_DO_JOGO.replace(
            "    MANGOHUD: '1'\n", "    MANGOHUD: '1'\n    PROTON_USE_XALIA: '1'\n"))
    else:
        yml = _lutris_flatpak(_lar)
        _caixa(_lar).parent.mkdir(parents=True, exist_ok=True)
        _caixa(_lar).write_text(f"[Environment]\n{_XALIA}=1\n")
    _carona(_lar)
    antiga.adicionar(_JANELA, lancador="lutris", nome="Recettear", lar=_lar)
    _carona(_lar)
    esperado = {_XALIA: "1"} if onde == "no-yml" else {}
    assert _o_xalia_do(yml) == esperado, yml.read_text()
    if onde == "na-caixa":
        assert _nossas_na_caixa(_lar) and f"{_XALIA}=1" in _caixa(_lar).read_text()


@pytest.fixture
def _lar_l3(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    lar = tmp_path / "lar"
    lar.mkdir()
    monkeypatch.setenv("HOME", str(lar))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(lar / ".config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(lar / ".local" / "state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(lar / ".local" / "share"))
    from hefesto_dualsense4unix.utils.xdg_paths import launch_env_dir

    amb = launch_env_dir(ensure=True)
    (amb / "default.env").write_text("".join(f"{k}={v}\n" for k, v in _PONTE.items()))
    heroic = lar / ".config" / "heroic"
    heroic.mkdir(parents=True)
    (heroic / "config.json").write_text('{"defaultSettings": {}}')
    a09._ARMADO.clear()
    a09._PAINEL[0] = None
    a07._ESCOLHA.limpar()
    yield lar
    a09._ARMADO.clear()
    a09._PAINEL[0] = None
    a07._ESCOLHA.limpar()


_SEGURA_POR_UM_TEMPO = """
import fcntl, os, sys, time
from pathlib import Path
trava, pronto, segundos = Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3])
trava.parent.mkdir(parents=True, exist_ok=True)
fd = os.open(trava, os.O_RDWR | os.O_CREAT, 0o600)
fcntl.flock(fd, fcntl.LOCK_EX)
pronto.touch()
time.sleep(segundos)
"""


def _prender(tmp_path: Path, lar: Path, *, segundos: float) -> subprocess.Popen[str]:
    pronto = tmp_path / f"pronto-{time.monotonic_ns()}"
    outro = subprocess.Popen(
        [sys.executable, "-c", _SEGURA_POR_UM_TEMPO,
         str(lx.caminho().parent / cpe.NOME_DA_TRAVA), str(pronto), str(segundos)],
        env=_ambiente(lar), text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    _esperar_o_arquivo(pronto, outro)
    return outro


@pytest.fixture
def _trava_presa(tmp_path: Path, _lar_l3: Path) -> Iterator[subprocess.Popen[str]]:
    pronto, fim = tmp_path / "pronto", tmp_path / "fim"
    outro = subprocess.Popen(
        [sys.executable, "-c", _SEGURA_A_TRAVA,
         str(lx.caminho().parent / cpe.NOME_DA_TRAVA), str(pronto), str(fim)],
        env=_ambiente(_lar_l3), text=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        _esperar_o_arquivo(pronto, outro)
        yield outro
    finally:
        fim.touch()
        outro.communicate(timeout=30)


def _so_as_estradas(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations import camadas_vulkan as cv

    monkeypatch.setattr(a09._daemon, "medir_jogos_com_steam_input", lambda: [])
    monkeypatch.setattr(a09, "_rodar_os_consertos", lambda jogos: {
        "ran": 0, "missing": 0, "steam_input": None, "steam_input_jogos": jogos})
    monkeypatch.setattr(a09._daemon, "format_fix_safe_result", lambda _r: "")
    monkeypatch.setattr(cv, "gravar_camadas_da_steam_fora", lambda _ligar: None)
    monkeypatch.setattr(cv, "frase_do_ato", lambda _ligar: "")
    monkeypatch.setattr(a09, "_o_pino", lambda: (None, lambda **_k: {"status": "noop"}))
    monkeypatch.setattr(a09, "_porque_o_proton_nao_trava", lambda *_a: None)
    monkeypatch.setattr(a09, "proton_fixado", lambda: True)
    monkeypatch.setattr(a09, "_versoes_que_sobram", lambda: [])


def _o_duplo_clique() -> None:
    a09._relatar_o_recibo(a09.CAMPO_DAS_CORRECOES, a09._reaplicar_as_correcoes())


@pytest.mark.usefixtures("_lar_l3")
def test_o_duplo_clique_espera_a_trava_e_diz_heroic(
        tmp_path: Path, _lar_l3: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(cpe, "ESPERA_DO_SERVICO_S", 0.3)
    _so_as_estradas(monkeypatch)
    outro = _prender(tmp_path, _lar_l3, segundos=1.5)
    try:
        antes = time.monotonic()
        _o_duplo_clique()
        gasto = time.monotonic() - antes
    finally:
        outro.communicate(timeout=30)
    recibo = capsys.readouterr().err
    assert "O ambiente do Hefesto está em: Heroic." in recibo, (
        f"a janela desistiu no prazo do serviço (esperou {gasto:.1f} s):\n{recibo}")
    assert gasto > 1.0, f"a janela não esperou a trava ({gasto:.2f} s)"
    assert "Nenhum outro lançador recebeu" not in recibo


@pytest.mark.usefixtures("_lar_l3")
def test_o_duplo_clique_com_a_trava_presa_alem_do_prazo_nao_diz_que_nao_havia_lancador(
        _lar_l3: Path, _trava_presa: subprocess.Popen[str], monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setattr(cpe, "ESPERA_DA_JANELA_S", 0.4)
    _so_as_estradas(monkeypatch)
    with structlog.testing.capture_logs() as diario:
        _o_duplo_clique()
    recibo = capsys.readouterr().err
    assert cpe.FRASE_DA_TRAVA_QUE_NAO_VEIO in recibo, recibo
    assert "Nenhum outro lançador recebeu" not in recibo, recibo
    assert "Heroic" not in recibo
    assert "{\"defaultSettings\": {}}" in (_lar_l3 / ".config/heroic/config.json").read_text(), (
        "a carona escreveu sem a trava")
    esperou = [x for x in diario if x.get("event") == "carona_esperou_a_janela"]
    assert [x.get("quem") for x in esperou] == [cpe.QUEM_JANELA], esperou


@pytest.mark.usefixtures("_lar_l3")
def test_a_carona_sem_a_trava_diz_que_o_usuario_nao_veio(
        _lar_l3: Path, _trava_presa: subprocess.Popen[str]) -> None:
    escritos = cpe.curar_todas_as_estradas(espera=0.4)
    assert escritos == ()
    assert escritos.sem_a_trava is True
    frase = cpe.frase_das_estradas(escritos)
    assert frase == cpe.FRASE_DA_TRAVA_QUE_NAO_VEIO
    assert "Nenhum outro lançador" not in frase


@pytest.mark.usefixtures("_lar_l3")
def test_a_carona_sem_lancador_nao_diz_que_a_trava_nao_veio(_lar_l3: Path) -> None:
    shutil.rmtree(_lar_l3 / ".config/heroic")
    escritos = cpe.curar_todas_as_estradas()
    assert escritos == ()
    assert escritos.sem_a_trava is False
    assert cpe.frase_das_estradas(escritos).startswith("Nenhum outro lançador recebeu")


@pytest.mark.usefixtures("_lar_l3")
def test_a_carona_com_a_trava_escreve_e_diz_onde(_lar_l3: Path) -> None:
    escritos = cpe.curar_todas_as_estradas()
    assert list(escritos) == ["heroic"]
    assert escritos.sem_a_trava is False
    assert cpe.frase_das_estradas(escritos) == "O ambiente do Hefesto está em: Heroic."


@pytest.mark.usefixtures("_lar_l3")
def test_o_servico_le_a_carona_como_sequencia(
        _lar_l3: Path, _trava_presa: subprocess.Popen[str]) -> None:
    assert isinstance(cpe.curar_todas_as_estradas(espera=0.2), tuple)
    assert list(cpe.curar_todas_as_estradas()) == []


@pytest.mark.usefixtures("_lar_l3")
def test_o_servico_com_a_trava_livre_devolve_a_lista_de_antes(
        _lar_l3: Path) -> None:
    assert list(cpe.curar_todas_as_estradas()) == ["heroic"]


@pytest.mark.usefixtures("_lar_l3")
def test_o_servico_segue_com_o_prazo_dele_e_o_diario_diz_quem(
        _lar_l3: Path, _trava_presa: subprocess.Popen[str]) -> None:
    antes = time.monotonic()
    with structlog.testing.capture_logs() as diario:
        cpe.curar_todas_as_estradas()
    assert time.monotonic() - antes < cpe.ESPERA_DO_SERVICO_S + 1.0
    esperou = [x for x in diario if x.get("event") == "carona_esperou_a_janela"]
    assert [(x.get("quem"), x.get("espera_s")) for x in esperou] == [
        (cpe.QUEM_SERVICO, cpe.ESPERA_DO_SERVICO_S)], esperou


@pytest.mark.usefixtures("_lar_l3")
def test_o_anotar_sem_a_trava_diz_ocupada(
        tmp_path: Path, _lar_l3: Path, _trava_presa: subprocess.Popen[str],
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cpe, "ESPERA_DA_JANELA_S", 0.3)
    yml = cpe.YmlDoJogo(str(tmp_path / "g.yml"), "x", "0")
    assert lx.anotar_os_ymls([yml]) == "ocupada"


@pytest.mark.usefixtures("_lar_l3")
def test_as_frases_da_tela_passam_pela_lingua_da_casa() -> None:
    frase = cpe.FRASE_DA_TRAVA_QUE_NAO_VEIO
    assert frase[0].isupper() and frase.endswith("."), frase
    assert "mesa" not in frase.casefold()


_PASTA_DO_PERFIL = "Jogo_Data/il2cpp_data/Metadata"


_METADATA = f"{_PASTA_DO_PERFIL}/global-metadata.dat"


_PERFIL_DO_EDGE = b"PlayStation5EdgeUSBWindowsNativeProfile"


_PASSADO_NS = 1_600_000_000 * 1_000_000_000


@pytest.fixture
def _cache_limpo() -> Any:
    rj._CACHE.clear()
    yield
    rj._CACHE.clear()


def _jogo_sem_declaracao(raiz: Path) -> Path:
    pasta = raiz / _PASTA_DO_PERFIL
    pasta.mkdir(parents=True)
    (raiz / "Jogo.exe").write_bytes(b"MZ")
    for p in (pasta, pasta.parent, pasta.parent.parent):
        os.utime(p, ns=(_PASSADO_NS, _PASSADO_NS))
    return raiz


@pytest.mark.usefixtures("_cache_limpo")
def test_o_arquivo_novo_na_subpasta_muda_a_roupa_sem_limpar_o_cache(tmp_path: Path) -> None:
    raiz = _jogo_sem_declaracao(tmp_path / "Jogo")

    antes, _fonte = rj.roupa_do_jogo(raiz)
    assert antes == "0ce6"
    assert str(raiz) in rj._CACHE, "a primeira pergunta guardou a leitura"

    (raiz / _METADATA).write_bytes(b"\0" + _PERFIL_DO_EDGE + b"\0")

    depois, fonte = rj.roupa_do_jogo(raiz)
    assert depois == "0df2", fonte
    assert fonte == f"{_METADATA} conhece só o DualSense Edge"


@pytest.mark.usefixtures("_cache_limpo")
def test_a_chave_guarda_as_subpastas_que_a_varredura_visitou(tmp_path: Path) -> None:
    raiz = _jogo_sem_declaracao(tmp_path / "Jogo")

    rj.roupa_do_jogo(raiz)

    chave, _declarado = rj._CACHE[str(raiz)]
    caminhos = [c for c, _t, _m in chave]
    assert caminhos[0] == str(raiz)
    assert caminhos.count(str(raiz)) == 1
    for pasta in (
        raiz / "Jogo_Data",
        raiz / "Jogo_Data" / "il2cpp_data",
        raiz / _PASTA_DO_PERFIL,
    ):
        assert str(pasta) in caminhos, pasta
    assert str(raiz / "Jogo.exe") in caminhos


@pytest.mark.usefixtures("_cache_limpo")
def test_o_arquivo_que_some_da_subpasta_tambem_invalida(tmp_path: Path) -> None:
    raiz = _jogo_sem_declaracao(tmp_path / "Jogo")
    (raiz / _METADATA).write_bytes(b"\0" + _PERFIL_DO_EDGE + b"\0")
    assert rj.roupa_do_jogo(raiz)[0] == "0df2"

    (raiz / _METADATA).unlink()

    assert rj.roupa_do_jogo(raiz)[0] == "0ce6"


@pytest.mark.usefixtures("_cache_limpo")
def test_o_aquecimento_segue_quando_uma_raiz_levanta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    raizes = [tmp_path / n for n in ("a", "b", "c")]
    pedidas: list[Path] = []

    def _roupa(raiz: Path, **_kw: Any) -> tuple[str, str]:
        pedidas.append(raiz)
        if raiz.name == "b":
            raise RuntimeError("jogo com disco ruim")
        return "0ce6", "x"

    avisos: list[int] = []
    monkeypatch.setattr(rj, "roupa_do_jogo", _roupa)
    rj._AQUECENDO.set()

    rj._aquecer(raizes, lambda: avisos.append(1))

    assert pedidas == raizes
    assert avisos == [1]
    assert not rj._AQUECENDO.is_set()


@pytest.mark.usefixtures("_cache_limpo")
def test_a_raiz_que_levanta_e_registrada_com_o_caminho(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ruim, boa = tmp_path / "ruim", tmp_path / "boa"

    def _roupa(raiz: Path, **_kw: Any) -> tuple[str, str]:
        if raiz == ruim:
            raise RuntimeError("disco")
        return "0ce6", "x"

    monkeypatch.setattr(rj, "roupa_do_jogo", _roupa)
    captura = structlog.testing.LogCapture()
    monkeypatch.setattr(rj, "logger", structlog.wrap_logger(
        structlog.ReturnLogger(), processors=[captura],
        wrapper_class=structlog.make_filtering_bound_logger(logging.DEBUG)))
    rj._aquecer([ruim, boa], None)

    registros = [e for e in captura.entries if e["event"] == "a_roupa_nao_aqueceu"]
    assert [e["raiz"] for e in registros] == [str(ruim)]


NOVO = "2222222"


VELHO = "1111111"


CONTA = "1234"


STEAMID64 = str(76561197960265728 + int(CONTA))


OPCOES = "DXVK_ASYNC=1 %command%"


def _vdf(com_blocos: tuple[str, ...] = (VELHO,)) -> str:
    blocos = "".join(
        f'\t\t\t\t\t"{a}"\n\t\t\t\t\t{{\n\t\t\t\t\t\t"LaunchOptions"\t\t"{slo._vdf_escape(slo.WRAPPER_LAUNCH)}"\n'
        "\t\t\t\t\t}\n"
        for a in com_blocos
    )
    return (
        '"UserLocalConfigStore"\n{\n\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n'
        f"\t\t\t{{\n\t\t\t\t\"apps\"\n\t\t\t\t{{\n{blocos}\t\t\t\t}}\n\t\t\t}}\n\t\t}}\n\t}}\n"
        '\t"apps"\n\t{\n\t\t"' + VELHO + '"\n\t\t{\n\t\t\t"UseSteamControllerConfig"\t\t"2"\n'
        "\t\t}\n\t}\n}\n"
    )


def _manifesto(pasta: Path, appid: str, nome: str) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / f"appmanifest_{appid}.acf").write_text(
        f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"{nome}"\n'
        f'\t"installdir"\t\t"{nome}"\n}}\n',
        encoding="utf-8",
    )


class _Casa:
    def __init__(self, raiz: Path) -> None:
        self.home = raiz / "casa"
        self.config = self.home / ".config"
        self.steam = self.home / ".steam" / "steam"
        self.biblioteca = raiz / "biblioteca2"
        self.vdf = self.steam / "userdata" / CONTA / "config" / "localconfig.vdf"
        self.vdf.parent.mkdir(parents=True)
        self.vdf.write_text(_vdf(), encoding="utf-8")
        (self.steam / "config").mkdir()
        (self.steam / "config" / "loginusers.vdf").write_text(
            f'"users"\n{{\n\t"{STEAMID64}"\n\t{{\n\t\t"MostRecent"\t\t"1"\n\t}}\n}}\n',
            encoding="utf-8",
        )
        (self.steam / "steamapps").mkdir()
        (self.biblioteca / "steamapps").mkdir(parents=True)
        (self.steam / "steamapps" / "libraryfolders.vdf").write_text(
            f'"libraryfolders"\n{{\n\t"1"\n\t{{\n\t\t"path"\t\t"{self.biblioteca}"\n\t}}\n}}\n',
            encoding="utf-8",
        )
        _manifesto(self.steam / "steamapps", VELHO, "Jogo Velho")
        self.unidades = self.home / ".config" / "systemd" / "user"
        self.unidades.mkdir(parents=True)
        (self.unidades / "hefesto-steam-input-guard.path").write_text("[Path]\n", encoding="utf-8")

    def instala_o_jogo_novo(self) -> None:
        _manifesto(self.biblioteca / "steamapps", NOVO, "Jogo Novo")

    def desliga(self) -> None:
        (self.config / "hefesto-dualsense4unix").mkdir(parents=True, exist_ok=True)
        vigia.caminho_do_interruptor(self.config).write_text("não\n", encoding="utf-8")

    def dropin(self) -> str:
        return (self.unidades / "hefesto-steam-input-guard.path.d" / "caminhos.conf").read_text(
            encoding="utf-8"
        )

    def texto(self) -> str:
        return self.vdf.read_text(encoding="utf-8")


@pytest.fixture
def casa_l5(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Casa:
    c = _Casa(tmp_path)
    monkeypatch.setenv("HOME", str(c.home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(c.config))
    for modulo in (opj, sdw, ponte, slo):
        monkeypatch.setattr(modulo, "steam_running", lambda: False)
        monkeypatch.setattr(modulo, "steam_game_running", lambda: False)
    monkeypatch.setattr(opj, "ler_jogos_sem_wrapper", lambda *_a, **_k: [])
    monkeypatch.setattr(sdw, "ler_jogos_sem_wrapper", lambda *_a, **_k: [])
    monkeypatch.setattr(vigia, "_recarregar_o_systemd", lambda: True)
    return c


def test_o_dropin_vigia_o_arquivo_da_conta_e_nunca_o_steamapps(casa_l5: _Casa) -> None:
    chamadas: list[int] = []
    assert vigia.garantir(casa_l5.home, config_home=casa_l5.config,
                          recarregar=lambda: chamadas.append(1) or True) == vigia.ESCRITO
    linhas = casa_l5.dropin().splitlines()
    vigiados = [x.removeprefix("PathChanged=") for x in linhas if x.startswith("PathChanged=")]
    assert vigiados == [f"%h/.steam/steam/userdata/{CONTA}/config/localconfig.vdf"]
    assert "steamapps" not in casa_l5.dropin()
    assert not any(c.is_dir() for c in vigia.caminhos_a_vigiar(casa_l5.home))
    assert chamadas == [1]
    ritmo = (casa_l5.unidades / "hefesto-steam-input-guard.service.d" / "ritmo.conf").read_text()
    assert "StartLimitBurst" in ritmo


def test_o_dropin_so_se_reescreve_quando_muda_e_so_entao_recarrega(casa_l5: _Casa) -> None:
    chamadas: list[int] = []

    def recarrega() -> bool:
        chamadas.append(1)
        return True

    assert vigia.garantir(casa_l5.home, config_home=casa_l5.config, recarregar=recarrega) == vigia.ESCRITO
    assert vigia.garantir(casa_l5.home, config_home=casa_l5.config, recarregar=recarrega) == vigia.EM_DIA
    assert chamadas == [1]
    outra = casa_l5.steam / "userdata" / "999" / "config"
    outra.mkdir(parents=True)
    assert vigia.garantir(casa_l5.home, config_home=casa_l5.config, recarregar=recarrega) == vigia.ESCRITO
    assert "userdata/999/config/localconfig.vdf" in casa_l5.dropin()
    assert chamadas == [1, 1]


def test_sem_o_guarda_instalado_o_vigia_nao_escreve_nada(casa_l5: _Casa) -> None:
    (casa_l5.unidades / "hefesto-steam-input-guard.path").unlink()
    assert vigia.garantir(casa_l5.home, config_home=casa_l5.config) == vigia.SEM_UNIDADE
    assert not (casa_l5.unidades / "hefesto-steam-input-guard.path.d").exists()


def test_o_interruptor_e_ligado_por_padrao_e_uma_palavra_de_recusa_o_desliga(casa_l5: _Casa) -> None:
    assert vigia.interruptor_ligado(casa_l5.config)
    arquivo = vigia.caminho_do_interruptor(casa_l5.config)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    for palavra in ("nao", "não", "0", "off", "desligado"):
        arquivo.write_text(f"# comentário\n{palavra}\n", encoding="utf-8")
        assert not vigia.interruptor_ligado(casa_l5.config), palavra
    for palavra in ("sim", "1", "ligado", ""):
        arquivo.write_text(f"{palavra}\n", encoding="utf-8")
        assert vigia.interruptor_ligado(casa_l5.config), palavra


def test_desligado_o_vigia_nao_escreve_nada_e_nenhum_jogo_novo_e_anunciado(casa_l5: _Casa) -> None:
    casa_l5.instala_o_jogo_novo()
    casa_l5.desliga()
    assert vigia.garantir(casa_l5.home, config_home=casa_l5.config) == vigia.DESLIGADO
    assert not (casa_l5.unidades / "hefesto-steam-input-guard.path.d").exists()
    assert vigia.jogos_novos_a_receber(casa_l5.home, config_home=casa_l5.config) == []


def test_desligar_depois_de_ligado_tira_os_dois_dropins_e_recarrega(casa_l5: _Casa) -> None:
    chamadas: list[int] = []

    def recarrega() -> bool:
        chamadas.append(1)
        return True

    def garante() -> str:
        return vigia.garantir(casa_l5.home, config_home=casa_l5.config, recarregar=recarrega)

    assert garante() == vigia.ESCRITO
    casa_l5.desliga()
    assert garante() == vigia.DESLIGADO
    assert not (casa_l5.unidades / "hefesto-steam-input-guard.path.d" / "caminhos.conf").exists()
    assert not (casa_l5.unidades / "hefesto-steam-input-guard.service.d" / "ritmo.conf").exists()
    assert chamadas == [1, 1]
    assert garante() == vigia.DESLIGADO
    assert chamadas == [1, 1]


def test_o_appid_do_jogo_novo_vem_do_appmanifest_e_a_ferramenta_da_steam_fica_de_fora(
    casa_l5: _Casa,
) -> None:
    casa_l5.instala_o_jogo_novo()
    _manifesto(casa_l5.steam / "steamapps", "3333333", "Proton 9.0")
    assert sorted(vigia.jogos_novos_a_receber(casa_l5.home, config_home=casa_l5.config)) == [VELHO, NOVO]


def test_o_jogo_instalado_sem_bloco_ganha_o_bloco_na_arvore_canonica_e_so_no_usuario() -> None:
    novo, criados = slo.garantir_blocos_no_texto(_vdf(), [NOVO, VELHO, "abc"])
    assert criados == [NOVO]
    assert set(slo.read_apps_by_appid(novo)) == {VELHO, NOVO}
    assert slo.read_apps_by_appid(novo)[NOVO] is None
    assert novo.count(f'"{NOVO}"') == 1
    assert slo.garantir_blocos_no_texto(novo, [NOVO]) == (novo, [])


def test_arvore_canonica_ausente_ou_duplicada_nao_cria_bloco() -> None:
    assert slo.garantir_blocos_no_texto('"x"\n{\n}\n', [NOVO])[1] == []
    duas = _vdf() + _vdf()
    assert slo.garantir_blocos_no_texto(duas, [NOVO]) == (duas, [])


def test_o_wrapper_chega_ao_jogo_novo_so_com_o_appmanifest() -> None:
    sem, aplicados, _ = slo.apply_wrapper_vdf_text(_vdf())
    assert NOVO not in aplicados and NOVO not in slo.read_apps_by_appid(sem)
    novo, aplicados, _ = slo.apply_wrapper_vdf_text(_vdf(), instalados=[NOVO])
    assert NOVO in aplicados
    assert slo.WRAPPER_PREFIX in (slo.read_apps_by_appid(novo)[NOVO] or "")
    sem_bloco, aplicados, _ = slo.apply_wrapper_vdf_text(
        _vdf(), instalados=[NOVO], excluir=[NOVO])
    assert NOVO not in slo.read_apps_by_appid(sem_bloco) and NOVO not in aplicados


def test_a_ponte_liga_o_steam_input_do_jogo_novo_e_antes_recusava_como_desconhecido() -> None:
    _, ligados, pulados = ponte.ligar_no_texto(_vdf(), [NOVO])
    assert ligados == [] and pulados == [(NOVO, ponte.JOGO_DESCONHECIDO)]
    novo, ligados, pulados = ponte.ligar_no_texto(_vdf(), [NOVO], [NOVO])
    assert ligados == [NOVO] and pulados == []
    assert ponte.conferir_escrita(_vdf(), novo, ligados) is None


def test_a_tabela_chega_ao_jogo_novo_com_a_steam_fechada_e_a_releitura_confere(
    casa_l5: _Casa,
) -> None:
    casa_l5.instala_o_jogo_novo()
    opj.gravar({NOVO: OPCOES}, config_home=casa_l5.config)
    relato = opj.aplicar(casa_l5.home, config_home=casa_l5.config, estado_home=casa_l5.home / "estado")
    assert relato["status"] == opj.APLICADO, relato
    linha = slo.read_launch_options_by_appid(casa_l5.texto())[NOVO]
    assert slo.WRAPPER_PREFIX in linha and "DXVK_ASYNC=1" in linha
    assert opj.conferir(
        casa_l5.home, config_home=casa_l5.config, estado_home=casa_l5.home / "estado")["defeitos"] == []


def test_desligado_a_tabela_nao_cria_bloco_e_o_arquivo_fica_byte_a_byte(casa_l5: _Casa) -> None:
    casa_l5.instala_o_jogo_novo()
    casa_l5.desliga()
    opj.gravar({NOVO: OPCOES}, config_home=casa_l5.config)
    antes = casa_l5.texto()
    relato = opj.aplicar(casa_l5.home, config_home=casa_l5.config, estado_home=casa_l5.home / "estado")
    assert casa_l5.texto() == antes
    assert any(p["reason"] == "jogo_nao_esta_neste_vdf" for p in relato["pulados"])


def test_o_reparo_poe_o_wrapper_no_jogo_novo(casa_l5: _Casa) -> None:
    casa_l5.instala_o_jogo_novo()
    status, _, resultado = sdw.reparar_ou_adiar(casa_l5.home, registro=casa_l5.home / "visto.json")
    assert status == sdw.REPARO_FEITO and resultado is not None
    assert [a["appid"] for a in resultado["applied"]] == [NOVO]
    assert slo.WRAPPER_PREFIX in (slo.read_apps_by_appid(casa_l5.texto())[NOVO] or "")


def test_desligado_o_reparo_nao_toca_o_arquivo(casa_l5: _Casa) -> None:
    casa_l5.instala_o_jogo_novo()
    casa_l5.desliga()
    antes = casa_l5.texto()
    status, _, _ = sdw.reparar_ou_adiar(casa_l5.home, registro=casa_l5.home / "visto.json")
    assert status == sdw.REPARO_NADA and casa_l5.texto() == antes


def test_a_ponte_de_ponta_a_ponta_liga_o_jogo_da_lista_que_a_steam_nao_abriu(casa_l5: _Casa) -> None:
    casa_l5.instala_o_jogo_novo()
    status, _, detalhe = ponte.garantir_ponte(
        casa_l5.home, allowlist=[NOVO], config_home=casa_l5.config)
    assert status == ponte.PONTE_LIGADA, detalhe
    arvores = ponte.ler_arvores(casa_l5.texto())
    viva = ponte.arvore_viva(arvores)
    assert viva is not None and viva.chaves[NOVO][0].strip() == ponte.LIGADO


def test_o_guarda_acorda_o_vigia_primeiro_em_toda_passada_do_reparo(
    casa_l5: _Casa, capsys: pytest.CaptureFixture[str]
) -> None:
    assert sdw.main(["--reparar"]) == 0
    assert "vigia do jogo novo: escrito" in capsys.readouterr().out
    assert f"userdata/{CONTA}/config/localconfig.vdf" in casa_l5.dropin()


_APP = "63a665088eb1480298f1e57943b225d8"


_CHAVE = "steam_app_9921777"


_IGNORE = ("SDL_GAMECONTROLLER_IGNORE_DEVICES", "0x054c/0x0ce6")


_HIDRAW = ("PROTON_DISABLE_HIDRAW", "0x054c/0x0ce6")


_MHWILDS = ("PROTON_ENABLE_MHWILDS_USB_AUDIO", "1")


_SONY = ("PROTON_KEEP_SONY_AUDIO_ENDPOINT_VISIBLE", "1")


_ACELEROMETRO = ("SDL_ACCELEROMETER_AS_JOYSTICK", "0")


_CACHE = ("__GL_SHADER_DISK_CACHE", "1")


_PONTE_L6 = (_HIDRAW, _IGNORE, _MHWILDS, _SONY, _ACELEROMETRO, _CACHE)


_COPIA_VELHA = (_HIDRAW, _IGNORE, ("__GL_SHADER_DISK_CACHE", "0"), ("MANGOHUD", "1"))


@pytest.fixture
def _lar_l6(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    lar = tmp_path / "lar"
    lar.mkdir()
    monkeypatch.setenv("HOME", str(lar))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(lar / ".config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(lar / ".local" / "state"))
    return lar


def _lista(pares: tuple[tuple[str, str], ...]) -> list[dict[str, str]]:
    return [{"key": k, "value": v} for k, v in pares]


def _ponte(tmp_path: Path, pares: tuple[tuple[str, str], ...] = _PONTE_L6) -> Path:
    amb = tmp_path / "launch_env"
    amb.mkdir(exist_ok=True)
    (amb / "default.env").write_text("".join(f"{k}={v}\n" for k, v in pares))
    return amb


def _heroic_l6(*, copia: tuple[tuple[str, str], ...] | None = _COPIA_VELHA) -> Path:
    casa = Path.home() / ".var/app/com.heroicgameslauncher.hgl/config/heroic"
    (casa / "store_cache").mkdir(parents=True)
    (casa / "config.json").write_text(json.dumps(
        {"defaultSettings": {"enviromentOptions": _lista(_COPIA_VELHA)}}))
    (casa / "store_cache" / "umu.json").write_text(json.dumps({f"legendary_{_APP}": "umu-9921777"}))
    (casa / "store_cache" / "legendary_library.json").write_text(json.dumps(
        {"library": [{"app_name": _APP, "title": "Guardiões", "is_installed": True,
                      "install": {"executable": "retail/gotg.exe"}}]}))
    plantar_o_registro(casa, [_APP])
    arquivo = casa / "GamesConfig" / f"{_APP}.json"
    if copia is not None:
        arquivo.parent.mkdir(parents=True)
        arquivo.write_text(json.dumps(
            {_APP: {"enviromentOptions": _lista(copia), "winePrefix": "/x"},
             "version": "v0", "explicit": True}, indent=2))
    return arquivo


def _pares(arquivo: Path) -> dict[str, str]:
    jogo = json.loads(arquivo.read_text())[_APP]
    return {e["key"]: e["value"] for e in jogo["enviromentOptions"]}


def _carona_l6(tmp_path: Path, amb: Path) -> tuple[str, ...]:
    return cpe.curar_todas_as_estradas(lar=Path.home(), pasta_do_ambiente=amb,
                                       raiz_sistema=tmp_path / "sistema")


@pytest.mark.usefixtures("_lar_l6")
def test_a_carona_leva_o_ambiente_a_copia_do_jogo(tmp_path: Path) -> None:
    copia = _heroic_l6()
    _carona_l6(tmp_path, _ponte(tmp_path))
    pares = _pares(copia)
    for chave, valor in (_MHWILDS, _SONY, _ACELEROMETRO, _IGNORE, _HIDRAW):
        assert pares.get(chave) == valor, (chave, pares)
    assert pares["__GL_SHADER_DISK_CACHE"] == "0", (
        "o cache de shader é escolha do usuário PARA AQUELE JOGO, e a carona o trocou")
    assert pares["MANGOHUD"] == "1"


@pytest.mark.usefixtures("_lar_l6")
def test_no_modo_nativo_o_ignore_sai_da_copia(tmp_path: Path) -> None:
    copia = _heroic_l6()
    _carona_l6(tmp_path, _ponte(tmp_path))
    assert _IGNORE[0] in _pares(copia)
    _carona_l6(tmp_path, _ponte(tmp_path, tuple(p for p in _PONTE_L6 if p != _IGNORE)))
    assert _IGNORE[0] not in _pares(copia)


@pytest.mark.usefixtures("_lar_l6")
def test_o_jogo_sem_lista_propria_segue_a_global(tmp_path: Path) -> None:
    copia = _heroic_l6(copia=None)
    copia.parent.mkdir(parents=True)
    copia.write_text(json.dumps({_APP: {}, "version": "v0", "explicit": True}))
    _carona_l6(tmp_path, _ponte(tmp_path))
    assert json.loads(copia.read_text())[_APP] == {}


@pytest.mark.usefixtures("_lar_l6")
def test_o_uninstall_tira_da_copia_o_que_a_carona_pos(tmp_path: Path) -> None:
    copia = _heroic_l6()
    amb = _ponte(tmp_path)
    _carona_l6(tmp_path, amb)
    cpe.desfazer_as_estradas([amb], Path.home())
    pares = _pares(copia)
    assert not {_MHWILDS[0], _SONY[0], _ACELEROMETRO[0], _IGNORE[0]} & set(pares), pares
    assert pares.get("MANGOHUD") == "1"


@pytest.mark.usefixtures("_lar_l6")
def test_a_copia_do_excluido_nem_e_reescrita(tmp_path: Path) -> None:
    copia = _heroic_l6()
    amb = _ponte(tmp_path)
    assert antiga.adicionar(_CHAVE, lancador="heroic", nome="Guardiões") == "adicionado"
    antes = copia.stat().st_mtime_ns
    texto = copia.read_text()
    os.utime(copia, ns=(antes - 10**9, antes - 10**9))
    marcado = copia.stat().st_mtime_ns
    _carona_l6(tmp_path, amb)
    assert copia.read_text() == texto
    assert copia.stat().st_mtime_ns == marcado, "a cópia do jogo excluído foi regravada"


@pytest.mark.usefixtures("_lar_l6")
def test_onde_falta_mede_a_copia_e_nao_so_a_global(tmp_path: Path) -> None:
    _heroic_l6()
    amb = _ponte(tmp_path)
    (Path.home() / ".var/app/com.heroicgameslauncher.hgl/config/heroic/config.json").write_text(
        json.dumps({"defaultSettings": {"enviromentOptions": _lista(_PONTE_L6)}}))
    falta = cpe.onde_falta_o_ambiente("heroic", ("com.heroicgameslauncher.hgl",),
                                      pasta_do_ambiente=amb,
                                      raiz_sistema=tmp_path / "sistema")
    assert falta == ("Guardiões",)
    _carona_l6(tmp_path, amb)
    assert cpe.onde_falta_o_ambiente("heroic", ("com.heroicgameslauncher.hgl",),
                                     pasta_do_ambiente=amb,
                                     raiz_sistema=tmp_path / "sistema") == ()


@pytest.mark.usefixtures("_lar_l6")
def test_o_excluido_nao_conta_como_falta(tmp_path: Path) -> None:
    _heroic_l6()
    amb = _ponte(tmp_path)
    _carona_l6(tmp_path, amb)
    antiga.adicionar(_CHAVE, lancador="heroic", nome="Guardiões")
    assert cpe.onde_falta_o_ambiente("heroic", ("com.heroicgameslauncher.hgl",),
                                     pasta_do_ambiente=amb,
                                     raiz_sistema=tmp_path / "sistema") == ()


@pytest.mark.usefixtures("_lar_l6")
def test_onde_falta_mede_a_caixa_do_emulador(tmp_path: Path,
                                            monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.as_caixas_das_extensoes import ligar

    ligar(monkeypatch)
    ativo = Path.home() / ".local/share/flatpak/app/org.libretro.RetroArch/current/active"
    ativo.mkdir(parents=True)
    (ativo / "metadata").write_text("[Application]\nname=org.libretro.RetroArch\n")
    override = Path.home() / ".local/share/flatpak/overrides/org.libretro.RetroArch"
    override.parent.mkdir(parents=True)
    override.write_text("[Environment]\nSDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6\n")
    amb = _ponte(tmp_path, (_IGNORE, _ACELEROMETRO))
    caixa = ("org.libretro.RetroArch",)

    def falta() -> tuple[str, ...]:
        return cpe.onde_falta_o_ambiente("retroarch", caixa, pasta_do_ambiente=amb,
                                         raiz_sistema=tmp_path / "sistema")

    assert falta() == caixa
    _carona_l6(tmp_path, amb)
    assert falta() == ()
    override.write_text("[Environment]\n")
    antiga.adicionar("emulador:retroarch", lancador="retroarch", nome="RetroArch — todos os jogos",
                     janelas=("org.libretro.RetroArch", "retroarch", "com.libretro.RetroArch"))
    assert falta() == (), "a caixa excluída contou como falta"


@pytest.mark.usefixtures("_lar_l6")
def test_sem_a_ponte_nao_ha_o_que_cobrar(tmp_path: Path) -> None:
    copia = _heroic_l6(copia=None)
    copia.parent.parent.joinpath("config.json").write_text("{ torto")
    assert cpe.onde_falta_o_ambiente("heroic", ("com.heroicgameslauncher.hgl",),
                                     pasta_do_ambiente=tmp_path / "vazia",
                                     raiz_sistema=tmp_path / "sistema") == ()


@pytest.mark.usefixtures("_lar_l6")
def test_o_cartao_diz_onde_o_ambiente_falta() -> None:
    from hefesto_dualsense4unix.interface import desenho_dos_lancadores as desenho

    heroic = next(x for x in desenho.SEM_FONTE if x.chave == "heroic")
    retroarch = desenho.SemCenso("retroarch", "RetroArch", ("org.libretro.RetroArch",),
                                 modificacao="retroarch")
    disco = desenho.DoDisco(sem_ambiente=(("heroic", ("Guardiões",)),
                                          ("retroarch", ("org.libretro.RetroArch",))))
    cartao = desenho.cartao_sem_censo(heroic, "/opt/heroic", disco)
    assert cartao.selo == "warn"
    assert "1 jogo sem o ambiente do Hefesto" in cartao.diz
    assert cartao.diz.startswith(desenho.contador_html(0))
    caixa = desenho.cartao_sem_censo(retroarch, "/opt/retroarch", disco)
    assert caixa.selo == "warn" and "Sem o ambiente do Hefesto" in caixa.diz
    no_lugar = desenho.cartao_sem_censo(heroic, "/opt/heroic", desenho.SEM_DISCO)
    assert no_lugar.selo == "localizado"
    assert "ambiente" not in no_lugar.diz


@pytest.mark.usefixtures("_lar_l6")
def test_a_vigia_pergunta_ao_dono_da_estrada(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.pacotes`, que carrega o GTK")
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07

    perguntas: list[str] = []

    def _dono(chave: str, atalhos: tuple[str, ...], **_k: object) -> tuple[str, ...]:
        perguntas.append(chave)
        return ("Guardiões",) if chave == "heroic" else ()

    monkeypatch.setattr(cpe, "onde_falta_o_ambiente", _dono)
    fora = a07._onde_falta_o_ambiente((("heroic", "/opt/heroic"), ("lutris", "")), ())
    assert fora == (("heroic", ("Guardiões",)),)
    assert perguntas == ["heroic"], "um cartão NÃO ACHADO foi medido"
    fonte = Path(a07.__file__).read_text(encoding="utf-8")
    corpo = fonte[fonte.index("def _ler_do_disco("):]
    assert "_onde_falta_o_ambiente(onde_estao, declarados)" in corpo


_ROOT = Path(__file__).resolve().parents[2]


_WRAPPER = _ROOT / "assets" / "hefesto-launch.sh"


_VELHA = "dinput8=n"


_NOVA = "xgameruntime=b"


@pytest.fixture
def sem_escrevente(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(le, "_ESCREVENTE", None)
    yield
    escrevente = le._ESCREVENTE
    if escrevente is not None:
        le.desarmar_o_escrevente(escrevente)


@pytest.fixture
def runtime() -> Iterator[Path]:
    base = _runtime()
    yield base
    shutil.rmtree(base, ignore_errors=True)


def _o_pad_fica_no_padrao(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    pedidas: list[int] = []
    monkeypatch.setattr(gamepad, "vestir_a_roupa", lambda _d, roupa: pedidas.append(roupa) or [])
    monkeypatch.setattr(gamepad, "a_roupa_que_o_pad_veste", lambda _d: le.ROUPA_FORA_DO_JOGO)
    return pedidas


def _do_ambiente(texto: str) -> list[str]:
    return [
        linha for linha in texto.splitlines()
        if linha and not linha.startswith("#") and linha.split("=", 1)[0] in le.ENV_ALLOWLIST
    ]


def _da_receita(texto: str) -> list[str]:
    return [linha for linha in texto.splitlines() if linha.startswith("WINEDLL")]


def test_o_jogo_sem_perfil_com_a_roupa_comum_responde_o_comum_com_o_pad_ainda_no_padrao(
    sem_escrevente: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _a_mesa_do_lancamento(tmp_path, monkeypatch, None, em_disco=[], lenta_s=0.0)  # type: ignore[arg-type]
    monkeypatch.setattr(le, "_steam_profiles", lambda _daemon: [])
    monkeypatch.setattr(le, "_jogos_do_comum", lambda _foto: {str(APPID): "sdl"})
    pedidas = _o_pad_fica_no_padrao(monkeypatch)
    do_jogo = tmp_path / f"steam_app_{APPID}.env"
    do_jogo.write_text("# roupa: 0ce6 (sdl)\n", encoding="utf-8")
    antes = time.time() - 60
    os.utime(do_jogo, (antes, antes))
    _marker(tmp_path)
    daemon: Any = _Mesa(flavor="dualsense")
    bloco = le.o_ambiente_no_status(daemon, {"appid": APPID})
    assert pedidas == [le.ROUPA_COMUM], f"o arme não pediu a roupa comum: {pedidas}"
    linhas = bloco["ambiente"]["linhas"]
    le.materialize_launch_env(daemon)
    padrao = _do_ambiente((tmp_path / "default.env").read_text(encoding="utf-8"))
    assert linhas != padrao, "a roupa comum não muda o ambiente: a régua não distingue"
    assert linhas == _do_ambiente(do_jogo.read_text(encoding="utf-8")), (
        f"a resposta não é o arquivo do jogo:\n{linhas}\n{do_jogo.read_text(encoding='utf-8')}")


def test_o_jogo_sem_perfil_depois_de_um_jogo_em_xbox_nao_traz_o_hidapi_desligado(
    sem_escrevente: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _a_mesa_do_lancamento(
        tmp_path, monkeypatch,
        _perfil(APPID, ProfileModeConfig(kind="gamepad", gamepad_flavor="xbox")),
        em_disco=[], lenta_s=0.0)
    daemon: Any = _Mesa(flavor="dualsense")
    _marker(tmp_path)
    le.o_ambiente_no_status(daemon, {"appid": APPID})
    daemon.o_fio_entrega()
    assert daemon._gamepad_device.flavor == "xbox", "premissa: o jogo anterior vestiu o Xbox"
    outro = APPID + 1
    (tmp_path / "last_run").write_text(
        f"appid={outro}\nepoch={int(time.time()) + 1}\npid=1\n", encoding="utf-8")
    linhas = le.o_ambiente_no_status(daemon, {"appid": outro})["ambiente"]["linhas"]
    assert linhas, "o jogo sem perfil ficou sem ambiente"
    assert "SDL_JOYSTICK_HIDAPI=0" not in linhas, f"o jogo sem perfil herdou o Xbox: {linhas}"


def _a_peca(lar: Path) -> None:
    pasta = lar / ".local" / "share" / "hefesto-dualsense4unix" / "wine" / "x86_64-windows"
    pasta.mkdir(parents=True)
    (pasta / "xgameruntime.dll").write_bytes(b"MZ a peca de mentira do teste")


def _o_wrapper(runtime: Path, state_home: Path) -> tuple[subprocess.CompletedProcess[str], float]:
    mudos = runtime / "game-mode-mudo"
    mudos.mkdir(exist_ok=True)
    lar = runtime / "lar"
    _a_peca(lar)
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
        "SteamAppId": str(APPID),
        "HEFESTO_PLACA_ACORDADA": str(runtime / "sem-placa"),
        "HEFESTO_SYSFS": str(runtime / "sys-vazio"),
    }
    t0 = time.monotonic()
    feito = subprocess.run(
        ["sh", str(_WRAPPER), "sh", "-c",
         'printf "%s|%s" "${WINEDLLOVERRIDES-ausente}" "${WINEDLLPATH-ausente}"'],
        env=env, capture_output=True, text=True, timeout=30, check=False)
    return feito, time.monotonic() - t0


def test_a_receita_nova_chega_ao_jogo_pela_resposta_com_o_arquivo_velho_em_disco(
    sem_escrevente: None, runtime: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
    from hefesto_dualsense4unix.daemon.state_store import StateStore
    from hefesto_dualsense4unix.profiles.manager import ProfileManager
    from hefesto_dualsense4unix.testing import FakeController

    state_home = tmp_path / "state"
    env_dir = _env_dir(state_home)
    _a_mesa_do_lancamento(env_dir, monkeypatch, None, lenta_s=LENTA_S)  # type: ignore[arg-type]
    monkeypatch.setattr(le, "_steam_profiles", lambda _daemon: [])
    monkeypatch.setattr(
        le, "_receitas_dos_jogos",
        lambda: {str(APPID): {"WINEDLLOVERRIDES": _NOVA, "WINEDLLPATH": "@hefesto-wine"}})
    (env_dir / f"steam_app_{APPID}.env").write_text(
        f"WINEDLLOVERRIDES={_VELHA}\n", encoding="utf-8")
    fc = FakeController(transport="usb")
    fc.connect()
    store = StateStore()
    server = IpcServer(
        controller=fc, store=store, profile_manager=ProfileManager(controller=fc, store=store),
        socket_path=_sock(runtime), daemon=_Mesa(store))
    no_ar = _ServidorNoFio(server)
    try:
        feito, gasto = _o_wrapper(runtime, state_home)
    finally:
        no_ar.parar()
    assert feito.returncode == 0, feito.stderr
    dll, _, pasta = feito.stdout.partition("|")
    assert dll == _NOVA, f"o jogo recebeu a receita do arquivo velho: {feito.stdout}"
    assert pasta.endswith("/hefesto-dualsense4unix/wine"), feito.stdout
    assert gasto < TETO_S, f"o lançamento esperou {gasto:.2f} s"


_OS_JOGOS = {
    9931101: ProfileModeConfig(kind="gamepad", gamepad_flavor="dualsense"),
    9931102: ProfileModeConfig(kind="gamepad", gamepad_flavor="xbox"),
    9931103: None,
}


_DO_COMUM = {"9931101": "sdl", "9931104": "sdl"}


_RECEITAS = {
    "9931102": {"WINEDLLOVERRIDES": _NOVA, "WINEDLLPATH": "@hefesto-wine"},
    "9931105": {"WINEDLLOVERRIDES": _VELHA},
}


def _perfil(appid: int, mode: ProfileModeConfig | None) -> Profile:
    return Profile(
        name=f"Jogo {appid}", match=MatchCriteria(window_class=[f"steam_app_{appid}"]),
        priority=90, mode=mode)


@pytest.mark.parametrize("flavor", ["dualsense", "xbox"])
def test_para_todo_appid_o_arquivo_e_a_resposta_dizem_as_mesmas_linhas(
    flavor: str, sem_escrevente: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _a_mesa_do_lancamento(tmp_path, monkeypatch, None, em_disco=[], lenta_s=0.0)  # type: ignore[arg-type]
    perfis = [(appid, _perfil(appid, modo)) for appid, modo in _OS_JOGOS.items()]
    monkeypatch.setattr(le, "_steam_profiles", lambda _daemon: perfis)
    monkeypatch.setattr(le, "_jogos_do_comum", lambda _foto: dict(_DO_COMUM))
    monkeypatch.setattr(
        le, "_receitas_dos_jogos", lambda: {k: dict(v) for k, v in _RECEITAS.items()})
    daemon: Any = _Mesa(flavor=flavor)
    le.materialize_launch_env(daemon)
    todos = sorted({*_OS_JOGOS, *map(int, _DO_COMUM), *map(int, _RECEITAS), 9931106})
    escritos = 0
    for appid in todos:
        arquivo = tmp_path / f"steam_app_{appid}.env"
        if not arquivo.exists():
            arquivo = tmp_path / "default.env"
        else:
            escritos += 1
        texto = arquivo.read_text(encoding="utf-8")
        resposta = le.ambiente_do_lancamento(daemon, appid)
        assert resposta["linhas"] == _do_ambiente(texto), (appid, resposta, texto)
        assert resposta["receita"] == _da_receita(texto), (appid, resposta, texto)
    minimo = {"dualsense": 4, "xbox": 3}[flavor]
    assert escritos >= minimo, f"só {escritos} arquivos de jogo: a régua não cobre os ramos"


def test_as_copias_da_lista_de_variaveis_seguem_a_fonte():
    from hefesto_dualsense4unix.integrations import cura_por_estrada, envs_do_lancamento
    from hefesto_dualsense4unix.utils import memoria_dos_controles

    fonte = set(envs_do_lancamento.ENV_ALLOWLIST)
    da_carona = {chave for chave, _valor in cura_por_estrada.CORRECOES_DA_CARONA}
    do_usuario = cura_por_estrada.PODEM_SER_DO_USUARIO

    assert len(fonte) == len(envs_do_lancamento.ENV_ALLOWLIST)
    assert le.ENV_ALLOWLIST is envs_do_lancamento.ENV_ALLOWLIST
    assert do_usuario <= fonte
    assert fonte - do_usuario == cura_por_estrada._DO_PRODUTO_SEM_REGISTRO
    assert set(memoria_dos_controles.VARIAVEIS_DO_PRODUTO) == fonte | da_carona
    assert len(memoria_dos_controles.VARIAVEIS_DO_PRODUTO) == len(fonte | da_carona)
    assert do_usuario | da_carona == memoria_dos_controles._VARIAVEIS_QUE_PODEM_SER_DO_USUARIO

    lancador = (Path(__file__).resolve().parents[2] / "assets" / "hefesto-launch.sh").read_text(encoding="utf-8")
    do_lancador = re.findall(r"""^\s+([A-Za-z_]+)=\*\)\s+printf '%s\\n' "\$line" ;;$""", lancador, re.M)
    assert do_lancador and set(do_lancador) == fonte
    assert len(do_lancador) == len(fonte)


APPID_L8 = 9924420


MAX_FISICOS = 4


class _Espiao:
    def __init__(self) -> None:
        self.eventos: list[tuple[str, dict[str, Any]]] = []

    def _r(self, evento: str, **kw: Any) -> None:
        self.eventos.append((evento, kw))

    info = warning = debug = _r

    def nomes(self) -> list[str]:
        return [evento for evento, _ in self.eventos]

    def campos(self, evento: str) -> dict[str, Any]:
        return next(kw for nome, kw in self.eventos if nome == evento)


def _daemon(
    *, vpads: int, fisicos: int, flavor: str = "dualsense", coop: bool = True,
    transportes: tuple[str, ...] = ("usb", "bt", "usb", "bt"),
) -> Any:
    players = {
        f"mac{i}": SimpleNamespace(vpad=SimpleNamespace(backend="uhid"))
        for i in range(2, vpads + 1)
    }
    return SimpleNamespace(
        is_native_mode=lambda: False,
        config=SimpleNamespace(
            gamepad_emulation_enabled=True, gamepad_flavor=flavor, coop_enabled=coop
        ),
        _gamepad_device=SimpleNamespace(backend="uhid") if vpads >= 1 else None,
        _coop_manager=SimpleNamespace(_players=players),
        controller=SimpleNamespace(
            describe_controllers=lambda: [
                {"connected": True, "transport": transportes[i % len(transportes)]}
                for i in range(fisicos)
            ]
        ),
    )


def _mesa_de(daemon: Any, *, vpads: int, fisicos: int) -> None:
    daemon._coop_manager.players = None
    daemon._coop_manager._players = {
        f"mac{i}": SimpleNamespace(vpad=SimpleNamespace(backend="uhid"))
        for i in range(2, vpads + 1)
    }
    daemon._gamepad_device = SimpleNamespace(backend="uhid") if vpads >= 1 else None
    daemon.controller.describe_controllers = lambda: [{"connected": True}] * fisicos


@pytest.fixture
def lar_l8(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(le, "launch_env_dir", lambda ensure=False: tmp_path)
    monkeypatch.setattr(le, "_load_profiles", lambda daemon: [])
    monkeypatch.setattr(le, "_permite_uhid", lambda daemon: True)
    return tmp_path


@pytest.fixture
def espiao(monkeypatch: pytest.MonkeyPatch) -> _Espiao:
    espiao = _Espiao()
    monkeypatch.setattr(le, "logger", espiao)
    return espiao


def _jogo_aberto(lar_l8: Path, *, epoch: int | None = None, fonte: str | None = "daemon") -> int:
    quando = epoch if epoch is not None else int(time.time())
    (lar_l8 / "last_run").write_text(
        f"appid={APPID_L8}\nepoch={quando}\npid={os.getpid()}\n", encoding="utf-8"
    )
    if fonte is None:
        (lar_l8 / "fonte_do_ambiente").unlink(missing_ok=True)
    else:
        (lar_l8 / "fonte_do_ambiente").write_text(
            f"appid={APPID_L8}\nfonte={fonte}\narquivo=\nepoch={quando}\n", encoding="utf-8"
        )
    return quando


def _sossegar(daemon: Any) -> None:
    le.armar_rematerializacao(daemon, motivo="teste", agora=0.0)
    le.rematerializar_se_sossegou(daemon, agora=le.JANELA_DE_SOSSEGO_SEC)


def _avisos(espiao: _Espiao) -> list[dict[str, Any]]:
    return [kw for nome, kw in espiao.eventos if nome == "launch_env_mudou_depois_do_exec"]


def test_as_17h33_o_servico_reiniciado_nao_acusa_o_que_o_jogo_nao_recebeu(
    lar_l8: Path, espiao: _Espiao
) -> None:
    _jogo_aberto(lar_l8)
    antigo = _daemon(vpads=1, fisicos=3)
    le.materialize_launch_env(antigo)
    le.ambiente_do_lancamento(antigo, APPID_L8)
    assert "launch_ambiente_entregue_sem_cobertura" in espiao.nomes()
    campos = espiao.campos("launch_ambiente_entregue_sem_cobertura")
    assert (campos["appid"], campos["vpads"], campos["fisicos"]) == (APPID_L8, 1, 3)

    novo = _daemon(vpads=1, fisicos=0)
    le.materialize_launch_env(novo)
    _mesa_de(novo, vpads=1, fisicos=2)
    _sossegar(novo)

    assert _avisos(espiao) == [], "o aviso saiu sobre um recibo de antes de os controles voltarem"


def test_as_17h29_a_entrega_sem_cobertura_nao_passa_calada_pela_materializacao_do_meio(
    lar_l8: Path, espiao: _Espiao
) -> None:
    _jogo_aberto(lar_l8)
    mesa = _daemon(vpads=1, fisicos=3)
    le.materialize_launch_env(mesa)
    le.ambiente_do_lancamento(mesa, APPID_L8)
    _mesa_de(mesa, vpads=3, fisicos=3)
    le.materialize_launch_env(mesa)

    _sossegar(mesa)

    avisos = _avisos(espiao)
    assert len(avisos) == 1 and avisos[0]["appid"] == APPID_L8
    assert avisos[0]["cobertura_entregue"] is False
    assert avisos[0]["cobertura_agora"] is True


@pytest.mark.parametrize(
    "fonte_velha", [None, "arquivo"], ids=["sem fonte", "fonte do jogo de antes"]
)
def test_as_17h29_com_a_fonte_chegando_depois_do_sossego_o_aviso_ainda_sai(
    lar_l8: Path, espiao: _Espiao, fonte_velha: str | None
) -> None:
    epoch = _jogo_aberto(lar_l8, fonte=None)
    if fonte_velha is not None:
        (lar_l8 / "fonte_do_ambiente").write_text(
            f"appid={APPID_L8}\nfonte={fonte_velha}\narquivo=\nepoch={epoch - 600}\n",
            encoding="utf-8",
        )
    mesa = _daemon(vpads=1, fisicos=3)
    le.materialize_launch_env(mesa)
    le.ambiente_do_lancamento(mesa, APPID_L8)
    _mesa_de(mesa, vpads=3, fisicos=3)
    le.materialize_launch_env(mesa)

    _sossegar(mesa)
    assert _avisos(espiao) == []
    prazo = mesa._launch_env_sossego_em
    assert prazo is not None, "o sossego desistiu antes de o wrapper dizer de onde veio a env"

    _jogo_aberto(lar_l8, epoch=epoch)
    le.rematerializar_se_sossegou(mesa, agora=prazo)

    avisos = _avisos(espiao)
    assert len(avisos) == 1
    assert (avisos[0]["cobertura_entregue"], avisos[0]["cobertura_agora"]) == (False, True)


def test_sem_fonte_no_prazo_o_sossego_para_de_perguntar(lar_l8: Path, espiao: _Espiao) -> None:
    _jogo_aberto(lar_l8, fonte=None)
    mesa = _daemon(vpads=1, fisicos=3)
    le.ambiente_do_lancamento(mesa, APPID_L8)
    _mesa_de(mesa, vpads=3, fisicos=3)

    _sossegar(mesa)
    assert mesa._launch_env_sossego_em is not None
    depois = le.JANELA_DE_SOSSEGO_SEC + le.PRAZO_DA_FONTE_DO_AMBIENTE_SEC + 1.0
    le.rematerializar_se_sossegou(mesa, agora=depois)

    assert mesa._launch_env_sossego_em is None
    assert _avisos(espiao) == []


@pytest.mark.parametrize("reiniciado", [False, True], ids=["mesmo processo", "serviço reiniciado"])
def test_a_entrega_coberta_que_perde_a_cobertura_com_o_jogo_vivo_avisa(
    lar_l8: Path, espiao: _Espiao, reiniciado: bool
) -> None:
    _jogo_aberto(lar_l8)
    mesa = _daemon(vpads=3, fisicos=3)
    le.materialize_launch_env(mesa)
    le.ambiente_do_lancamento(mesa, APPID_L8)
    assert "launch_ambiente_entregue_sem_cobertura" not in espiao.nomes()
    if reiniciado:
        mesa = _daemon(vpads=3, fisicos=3)
        le.materialize_launch_env(mesa)
    mesa.controller.describe_controllers = lambda: [{"connected": True}] * 4

    _sossegar(mesa)

    avisos = _avisos(espiao)
    assert len(avisos) == 1
    assert avisos[0]["cobertura_entregue"] is True
    assert avisos[0]["cobertura_agora"] is False
    assert avisos[0]["fisicos"] == 4


def test_o_aviso_sai_uma_vez_por_mudanca_e_a_volta_ao_acordo_rearma(
    lar_l8: Path, espiao: _Espiao
) -> None:
    _jogo_aberto(lar_l8)
    mesa = _daemon(vpads=3, fisicos=3)
    le.materialize_launch_env(mesa)
    le.ambiente_do_lancamento(mesa, APPID_L8)
    mesa.controller.describe_controllers = lambda: [{"connected": True}] * 4

    _sossegar(mesa)
    _sossegar(mesa)
    assert len(_avisos(espiao)) == 1

    mesa.controller.describe_controllers = lambda: [{"connected": True}] * 3
    _sossegar(mesa)
    mesa.controller.describe_controllers = lambda: [{"connected": True}] * 4
    _sossegar(mesa)
    assert len(_avisos(espiao)) == 2


@pytest.mark.parametrize(
    "caso", ["sem_registro", "epoch_de_outro_lancamento", "fonte_arquivo", "fonte_nenhuma",
             "sem_fonte"],
)
def test_sem_registro_da_sessao_nao_ha_aviso(lar_l8: Path, espiao: _Espiao, caso: str) -> None:
    epoch = _jogo_aberto(lar_l8)
    mesa = _daemon(vpads=3, fisicos=3)
    le.materialize_launch_env(mesa)
    le.ambiente_do_lancamento(mesa, APPID_L8)
    if caso == "sem_registro":
        (lar_l8 / "entregue").unlink()
        mesa._launch_env_entregue = None
    elif caso == "epoch_de_outro_lancamento":
        _jogo_aberto(lar_l8, epoch=epoch + 5)
    elif caso == "fonte_arquivo":
        _jogo_aberto(lar_l8, epoch=epoch, fonte="arquivo")
    elif caso == "fonte_nenhuma":
        _jogo_aberto(lar_l8, epoch=epoch, fonte="nenhuma")
    else:
        _jogo_aberto(lar_l8, epoch=epoch, fonte=None)
    mesa.controller.describe_controllers = lambda: [{"connected": True}] * 4

    _sossegar(mesa)

    assert _avisos(espiao) == []


@pytest.mark.parametrize("lado", ["entrega", "mesa"])
def test_fisicos_zero_em_um_dos_lados_e_nao_sei(lar_l8: Path, espiao: _Espiao, lado: str) -> None:
    _jogo_aberto(lar_l8)
    if lado == "entrega":
        mesa = _daemon(vpads=1, fisicos=0)
        le.ambiente_do_lancamento(mesa, APPID_L8)
        _mesa_de(mesa, vpads=1, fisicos=3)
    else:
        mesa = _daemon(vpads=1, fisicos=3)
        le.ambiente_do_lancamento(mesa, APPID_L8)
        _mesa_de(mesa, vpads=1, fisicos=0)

    _sossegar(mesa)

    assert _avisos(espiao) == []


def test_co_op_desligado_com_dois_fisicos_e_um_vpad_nao_avisa_nada(
    lar_l8: Path, espiao: _Espiao
) -> None:
    _jogo_aberto(lar_l8)
    mesa = _daemon(vpads=1, fisicos=2, coop=False)
    le.materialize_launch_env(mesa)

    le.ambiente_do_lancamento(mesa, APPID_L8)
    _sossegar(mesa)

    assert "launch_ambiente_entregue_sem_cobertura" not in espiao.nomes()
    assert _avisos(espiao) == []


@pytest.mark.parametrize("flavor", ["dualsense", "xbox", "nintendo"])
@pytest.mark.parametrize("fisicos", [2, 3, MAX_FISICOS])
def test_vale_para_toda_mascara_e_para_dois_tres_e_quatro_controles_no_cabo_e_no_radio(
    lar_l8: Path, espiao: _Espiao, flavor: str, fisicos: int
) -> None:
    _jogo_aberto(lar_l8)
    mesa = _daemon(vpads=1, fisicos=fisicos, flavor=flavor)
    le.materialize_launch_env(mesa)
    le.ambiente_do_lancamento(mesa, APPID_L8)
    assert espiao.campos("launch_ambiente_entregue_sem_cobertura")["fisicos"] == fisicos
    _mesa_de(mesa, vpads=fisicos, fisicos=fisicos)
    le.materialize_launch_env(mesa)

    _sossegar(mesa)

    avisos = _avisos(espiao)
    assert len(avisos) == 1
    assert (avisos[0]["cobertura_entregue"], avisos[0]["cobertura_agora"]) == (False, True)


def test_a_entrega_vai_ao_arquivo_e_volta_igual(lar_l8: Path, espiao: _Espiao) -> None:
    epoch = _jogo_aberto(lar_l8)
    mesa = _daemon(vpads=2, fisicos=3)

    le.ambiente_do_lancamento(mesa, APPID_L8)

    assert le.read_a_entrega(lar_l8) == le.EntregaDoAmbiente(APPID_L8, epoch, False, 2, 3)
    assert le.read_a_fonte(lar_l8) == (APPID_L8, "daemon", epoch)


def test_a_entrega_de_outro_jogo_nao_vira_registro(lar_l8: Path, espiao: _Espiao) -> None:
    _jogo_aberto(lar_l8)
    mesa = _daemon(vpads=1, fisicos=3)

    le.ambiente_do_lancamento(mesa, APPID_L8 + 1)

    assert not (lar_l8 / "entregue").exists()
    assert "launch_ambiente_entregue_sem_cobertura" not in espiao.nomes()


_RAIZ = Path(__file__).resolve().parents[2]


_WRAPPER_L9 = _RAIZ / "assets" / "hefesto-launch.sh"


_SONDA = 'printf "IGNORE=%s|HIDAPI=%s|JOGO=%s\\n" ' \
         '"$SDL_GAMECONTROLLER_IGNORE_DEVICES" "$SDL_JOYSTICK_HIDAPI" "${HEFESTO_JOGO:-}"'


JOGO = "jogo:azahar:zelda-oot.3ds"


class _Servico:

    def __init__(self, caminho: Path) -> None:
        self.pedidos: list[dict[str, Any]] = []
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(str(caminho))
        self._sock.listen(4)
        self._parar = threading.Event()
        self._fio = threading.Thread(target=self._servir, daemon=True)
        self._fio.start()

    def _servir(self) -> None:
        while not self._parar.is_set():
            try:
                self._sock.settimeout(0.2)
                con, _ = self._sock.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            with con:
                try:
                    con.settimeout(1.0)
                    pedido = json.loads(con.recv(65536).decode("utf-8"))
                    self.pedidos.append(pedido.get("params", {}))
                    resposta = {"jsonrpc": "2.0", "id": pedido.get("id"),
                                "result": {"connected": True}}
                    con.sendall(json.dumps(resposta).encode("utf-8") + b"\n")
                except (OSError, ValueError):
                    pass

    def parar(self) -> None:
        self._parar.set()
        self._sock.close()
        self._fio.join(timeout=2)


@pytest.fixture
def casa_l9(tmp_path: Path) -> Iterator[SimpleNamespace]:
    runtime = tmp_path / "rt"
    (runtime / "hefesto-dualsense4unix").mkdir(parents=True)
    mudos = runtime / "mudos"
    mudos.mkdir()
    for nome in ("system76-power", "busctl", "dbus-send"):
        (mudos / nome).write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        (mudos / nome).chmod(0o755)
    estado = tmp_path / "estado"
    pasta = estado / "hefesto-dualsense4unix" / "launch_env"
    pasta.mkdir(parents=True)
    (pasta / "default.env").write_text(
        "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6\n", encoding="utf-8")
    servico = _Servico(runtime / "hefesto-dualsense4unix" / "hefesto-dualsense4unix.sock")
    env = {"PATH": f"{mudos}:{os.environ.get('PATH', '/usr/bin:/bin')}",
           "HOME": str(tmp_path / "casa"), "XDG_RUNTIME_DIR": str(runtime),
           "XDG_STATE_HOME": str(estado), "XDG_CONFIG_HOME": str(tmp_path / "config")}
    try:
        yield SimpleNamespace(servico=servico, env=env, pasta=pasta, tmp=tmp_path)
    finally:
        servico.parar()


def _lancar(casa_l9: SimpleNamespace, extra: dict[str, str]) -> str:
    feito = subprocess.run(
        ["sh", str(_WRAPPER_L9), "sh", "-c", _SONDA], env={**casa_l9.env, **extra},
        capture_output=True, text=True, timeout=15, check=False)
    assert feito.returncode == 0, feito.stderr
    return feito.stdout.strip()


def test_a_identidade_tem_uma_forma_so() -> None:
    assert le.jogo_de_fora("azahar", "zelda-oot.3ds") == JOGO
    for mod_id, chave in (("Azahar", "x"), ("azahar", "a/b"), ("azahar", "../x"),
                          ("azahar", "a:b"), ("azahar", ".oculto"), ("azahar", "a\nb"),
                          ("azahar", "x" * 121), ("a" * 33, "x"), ("azahar", "")):
        assert le.jogo_de_fora(mod_id, chave) is None, (mod_id, chave)


def test_o_jogo_da_extensao_pede_o_ambiente_da_chave_e_nasce_com_o_do_modo(
        casa_l9: SimpleNamespace) -> None:
    saida = _lancar(casa_l9, {"HEFESTO_JOGO": JOGO})
    assert casa_l9.servico.pedidos[0] == {"jogo": JOGO}
    assert saida == "IGNORE=0x054c/0x0ce6|HIDAPI=|JOGO=", "a identidade passou adiante, ao jogo"


def test_o_arquivo_da_chave_vence_o_padrao(casa_l9: SimpleNamespace) -> None:
    (casa_l9.pasta / f"{JOGO}.env").write_text("SDL_JOYSTICK_HIDAPI=0\n", encoding="utf-8")
    assert _lancar(casa_l9, {"HEFESTO_JOGO": JOGO}) == "IGNORE=|HIDAPI=0|JOGO="


def test_sem_nenhuma_das_duas_sai_como_hoje(casa_l9: SimpleNamespace) -> None:
    assert _lancar(casa_l9, {}) == "IGNORE=|HIDAPI=|JOGO="
    assert casa_l9.servico.pedidos == []


@pytest.mark.parametrize("torta", [
    "jogo:Azahar:x", "jogo:azahar:a/b", "jogo:azahar:../x", "jogo:azahar:a:b",
    "jogo:azahar:.oculto", "jogo:azahar:", "jogo::x", "steam_app_1", "jogo:azahar:a b",
    "jogo:" + "a" * 33 + ":x", "jogo:azahar:" + "x" * 121,
])
def test_a_identidade_torta_nao_pede_nada(casa_l9: SimpleNamespace, torta: str) -> None:
    assert _lancar(casa_l9, {"HEFESTO_JOGO": torta}).startswith("IGNORE=|HIDAPI=|")
    assert casa_l9.servico.pedidos == []


def test_a_steam_vence_a_identidade_da_extensao(casa_l9: SimpleNamespace) -> None:
    _lancar(casa_l9, {"SteamAppId": "42", "HEFESTO_JOGO": JOGO})
    assert casa_l9.servico.pedidos[0] == {"appid": 42}


def test_a_lista_de_exclusao_e_a_memoria_leem_a_mesma_chave(casa_l9: SimpleNamespace) -> None:
    config = Path(casa_l9.env["XDG_CONFIG_HOME"]) / "hefesto-dualsense4unix"
    config.mkdir(parents=True)
    (config / "lista_de_exclusao.json").write_text(
        json.dumps({"jogos": [{"chave": JOGO}]}, indent=1), encoding="utf-8")
    assert _lancar(casa_l9, {"HEFESTO_JOGO": JOGO}) == "IGNORE=|HIDAPI=|JOGO="
    assert casa_l9.servico.pedidos == []


def test_o_lancador_abrir_entrega_a_chave_ao_hefesto_launch(
        casa_l9: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    casa_de_mentira = Path(casa_l9.env["HOME"])
    wrapper = casa_de_mentira / WRAPPER_HOME_RELPATH
    wrapper.parent.mkdir(parents=True)
    wrapper.write_bytes(_WRAPPER_L9.read_bytes())
    wrapper.chmod(0o755)
    for nome, valor in casa_l9.env.items():
        monkeypatch.setenv(nome, valor)
    monkeypatch.delenv("SteamAppId", raising=False)
    monkeypatch.setenv("HEFESTO_JOGO", "jogo:outra:velho")
    monkeypatch.setattr(fora_do_servico, "_a_suite_esta_rodando", lambda: False)
    saidas: list[str] = []

    def abrir(linha: Sequence[str], *, env: dict[str, str], **_kw: Any) -> Any:
        assert list(linha) == [str(wrapper), "true"]
        feito = subprocess.run([linha[0], "sh", "-c", _SONDA], env=env, capture_output=True,
                               text=True, timeout=15, check=False)
        saidas.append(feito.stdout.strip())
        return SimpleNamespace(caminho="direto")

    monkeypatch.setattr(fora_do_servico, "abrir", abrir)
    assert porta_mod.abrir_pelo_lancador("azahar", ["true"], "zelda-oot.3ds") == "direto"
    assert casa_l9.servico.pedidos == [{"jogo": JOGO}]
    assert saidas == ["IGNORE=0x054c/0x0ce6|HIDAPI=|JOGO="]
    casa_l9.servico.pedidos.clear()
    porta_mod.abrir_pelo_lancador("azahar", ["true"], "a/b")
    assert casa_l9.servico.pedidos == [], "a chave torta abriu com a identidade velha do serviço"


def test_a_porta_entrega_a_chave_do_jogo_ao_abridor(lancador: str) -> None:
    pedidos: list[tuple[str, list[str], str]] = []

    def abridor(mod_id: str, argv: Sequence[str], chave: str = "") -> str:
        pedidos.append((mod_id, list(argv), chave))
        return "unidade"

    async def corrida() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="pj") as pasta:
            caminho = Path(pasta) / "m.sock"
            porta = await _porta(caminho, abridor)  # type: ignore[arg-type]
            com = await _entrar(porta, caminho, "f-c", "hook",
                                ["lancador", "pedir:lancador.abrir"])
            try:
                await asyncio.to_thread(com.pedir, "lancador.jogos", {"jogos": [JOGO_DO_HOOKSHOT]})
                resposta: dict[str, Any] = await asyncio.to_thread(
                    com.pedir, "lancador.abrir", {"chave": "zelda"})
                return resposta
            finally:
                com.fechar()
                await porta.parar()

    assert asyncio.run(corrida())["result"] == {"aberto": True, "chave": "zelda"}
    assert pedidos == [("hook", [lancador], "zelda")]


_DUALSENSE, _XBOX, _TRADUCAO, _SO_SUPORTE, _SEM_NADA = "1001", "1002", "1003", "1004", "1005"


def _kv(mapa: dict[str, object], chave: object) -> bytes:
    saida = b""
    for nome, valor in mapa.items():
        if isinstance(valor, dict):
            saida += b"\x00" + chave(nome) + _kv(valor, chave)  # type: ignore[operator]
        elif isinstance(valor, int):
            saida += b"\x02" + chave(nome) + struct.pack("<i", valor)  # type: ignore[operator]
        else:
            saida += b"\x01" + chave(nome) + str(valor).encode() + b"\0"  # type: ignore[operator]
    return saida + b"\x08"


def _cache(apps: dict[str, dict[str, object]]) -> bytes:
    tabela: list[str] = []

    def chave(nome: str) -> bytes:
        if nome not in tabela:
            tabela.append(nome)
        return struct.pack("<I", tabela.index(nome))

    corpo = b""
    for appid, conteudo in apps.items():
        vdf = _kv({"appinfo": conteudo}, chave)
        cabecalho = struct.pack("<IIQ", 2, 0, 0) + b"\0" * 20 + struct.pack("<I", 1) + b"\0" * 20
        entrada = cabecalho + vdf
        corpo += struct.pack("<II", int(appid), len(entrada)) + entrada
    corpo += struct.pack("<I", 0)
    strings = struct.pack("<I", len(tabela)) + b"".join(s.encode() + b"\0" for s in tabela)
    return struct.pack("<IIq", 0x07564429, 1, 16 + len(corpo)) + corpo + strings


def _declaracoes() -> dict[str, dict[str, object]]:
    return {
        _DUALSENSE: {
            "common": {
                "controller_support": "full",
                "controllertagwizard": 1,
                "category": {"category_28": 1, "category_57": 1, "category_58": 1},
            }
        },
        _XBOX: {
            "common": {
                "controller_support": "full",
                "controllertagwizard": 1,
                "category": {"category_28": 1},
            }
        },
        _TRADUCAO: {
            "common": {"category": {"category_28": 1, "category_59": 1}},
            "config": {
                "steamcontrollerconfigdetails": {
                    "111": {"controller_type": "controller_ps5"},
                    "222": {"controller_type": "controller_neptune"},
                }
            },
        },
        _SO_SUPORTE: {"common": {"controller_support": "partial"}},
        _SEM_NADA: {"common": {"name": "Sem declaração"}},
    }


def _steam_de_mentira(home: Path, jogos: dict[str, dict[str, bytes]]) -> Path:
    raiz = home / ".steam/steam"
    (raiz / "config").mkdir(parents=True)
    (raiz / "appcache").mkdir()
    (raiz / "steam.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    (raiz / "appcache" / "appinfo.vdf").write_bytes(_cache(_declaracoes()))
    for appid, arquivos in jogos.items():
        pasta = raiz / "steamapps" / "common" / f"jogo{appid}"
        pasta.mkdir(parents=True)
        for nome, conteudo in arquivos.items():
            (pasta / nome).write_bytes(conteudo)
        (raiz / "steamapps" / f"appmanifest_{appid}.acf").write_text(
            f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"Jogo {appid}"\n'
            f'\t"installdir"\t\t"jogo{appid}"\n}}\n',
            encoding="utf-8",
        )
    return raiz


_VID = b"\x4c\x05"


_PID_0CE6 = b"\xe6\x0c"


_PID_0DF2 = b"\xf2\x0d"


class TestAsCategoriasDizemOVeredito:
    def test_os_tres_vereditos_saem_certos_com_a_fonte(self, tmp_path: Path) -> None:
        raiz = _steam_de_mentira(tmp_path, {})
        achadas = fd.declaracoes_do_cache(
            raiz / "appcache" / "appinfo.vdf",
            [_DUALSENSE, _XBOX, _TRADUCAO, _SO_SUPORTE, _SEM_NADA],
        )
        assert achadas is not None
        fichas = {a: fd.montar_ficha(a, d) for a, d in achadas.items()}

        assert fichas[_DUALSENSE].veredito == fd.ENTENDE_DUALSENSE
        assert "57" in fichas[_DUALSENSE].fontes[0]
        assert fichas[_XBOX].veredito == fd.SO_XBOX_DECLARADO
        assert "28" in fichas[_XBOX].fontes[0]
        assert fichas[_TRADUCAO].veredito == fd.PREVE_TRADUCAO
        assert any("59" in f for f in fichas[_TRADUCAO].fontes)
        assert any("controller_ps5" in f for f in fichas[_TRADUCAO].fontes)
        assert fichas[_SO_SUPORTE].veredito == fd.SO_XBOX_DECLARADO
        assert "controller_support" in fichas[_SO_SUPORTE].fontes[0]
        assert fichas[_SEM_NADA].veredito == fd.NAO_SEI
        assert fichas[_SEM_NADA].fontes == ()

    def test_o_layout_do_dualsense_sozinho_ja_preve_a_traducao(self, tmp_path: Path) -> None:
        decl = fd.DeclaracaoDaSteam(layouts=("controller_ps5",))
        assert fd.montar_ficha("1", decl).veredito == fd.PREVE_TRADUCAO
        outro = fd.DeclaracaoDaSteam(layouts=("controller_neptune", "controller_ps4"))
        assert fd.montar_ficha("1", outro).veredito == fd.NAO_SEI

    def test_a_declaracao_le_o_que_o_desenvolvedor_registrou(self, tmp_path: Path) -> None:
        raiz = _steam_de_mentira(tmp_path, {})
        achadas = fd.declaracoes_do_cache(
            raiz / "appcache" / "appinfo.vdf", [_TRADUCAO, _DUALSENSE]
        )
        assert achadas is not None
        assert achadas[_DUALSENSE].categorias == frozenset({28, 57, 58})
        assert achadas[_DUALSENSE].questionario_respondido
        assert achadas[_TRADUCAO].layouts == ("controller_neptune", "controller_ps5")
        assert not achadas[_TRADUCAO].questionario_respondido

    def test_cache_ilegivel_nao_inventa_declaracao(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        quebrado = tmp_path / "appinfo"
        quebrado.write_bytes(b"\x00" * 40)
        assert fd.declaracoes_do_cache(quebrado, ["1"]) is None
        cortado = tmp_path / "cortado"
        cortado.write_bytes(_cache(_declaracoes())[:12])
        captura = structlog.testing.LogCapture()
        monkeypatch.setattr(fd, "logger", structlog.wrap_logger(
            structlog.ReturnLogger(), processors=[captura],
            wrapper_class=structlog.make_filtering_bound_logger(logging.DEBUG)))
        assert fd.declaracoes_do_cache(cortado, ["1"]) is None
        assert [e["event"] for e in captura.entries] == ["ficha_cache_da_steam_nao_se_leu"]
        assert fd.declaracoes_do_cache(tmp_path / "nao-existe", ["1"]) is None


class TestOBinarioDiz:
    def test_a_biblioteca_sony_no_executavel_basta_sem_a_steam(self, tmp_path: Path) -> None:
        pasta = tmp_path / "jogo"
        pasta.mkdir()
        (pasta / "Jogo.exe").write_bytes(b"MZ" + b"\0" * 64 + b"WinDualShock" + b"\0" * 64)
        sinais = fd.examinar_o_binario(pasta)
        assert sinais.sony == ("WinDualShock",)
        ficha = fd.montar_ficha("1", None, sinais)
        assert ficha.veredito == fd.ENTENDE_DUALSENSE
        assert "WinDualShock" in ficha.fontes[0]

    def test_a_grafia_em_utf16_tambem_conta(self, tmp_path: Path) -> None:
        pasta = tmp_path / "jogo"
        pasta.mkdir()
        (pasta / "Jogo.exe").write_bytes(b"MZ" + "libscepad.dll".encode("utf-16-le") + b"\0" * 8)
        assert fd.examinar_o_binario(pasta).sony == ("libScePad",)

    def test_a_dll_da_sony_ao_lado_do_executavel_conta(self, tmp_path: Path) -> None:
        pasta = tmp_path / "jogo"
        (pasta / "retail").mkdir(parents=True)
        (pasta / "Jogo.exe").write_bytes(b"MZ" + b"\0" * 64)
        (pasta / "retail" / "libScePad.dll").write_bytes(b"MZ" + b"\0" * 64)
        sinais = fd.examinar_o_binario(pasta)
        assert "libScePad" in sinais.sony
        assert fd.montar_ficha("1", None, sinais).veredito == fd.ENTENDE_DUALSENSE

    def test_o_xinput_sozinho_nao_entende_nada(self, tmp_path: Path) -> None:
        pasta = tmp_path / "jogo"
        pasta.mkdir()
        (pasta / "Jogo.exe").write_bytes(b"MZ" + b"XINPUT1_4.dll" + b"\0" * 64)
        sinais = fd.examinar_o_binario(pasta)
        assert sinais.sony == ()
        assert fd.montar_ficha("1", None, sinais).veredito == fd.NAO_SEI

    def test_nenhum_par_de_modelos_gera_aviso(self, tmp_path: Path) -> None:
        so_ce6 = tmp_path / "a"
        so_ce6.mkdir()
        (so_ce6 / "A.exe").write_bytes(b"MZ" + b"\0" * 9 + _VID + _PID_0CE6 + b"\0" * 20)
        ambos = tmp_path / "b"
        ambos.mkdir()
        (ambos / "B.exe").write_bytes(
            b"MZ" + _VID + _PID_0CE6 + b"\0" * 40 + _VID + _PID_0DF2 + b"\0" * 8
        )
        so_df2 = tmp_path / "c"
        so_df2.mkdir()
        (so_df2 / "C.exe").write_bytes(b"MZ" + b"\0" * 9 + _VID + _PID_0DF2 + b"\0" * 20)

        a = fd.montar_ficha("1", None, fd.examinar_o_binario(so_ce6))
        b = fd.montar_ficha("2", None, fd.examinar_o_binario(ambos))
        c = fd.montar_ficha("3", None, fd.examinar_o_binario(so_df2))
        assert a.binario.pids == ("0ce6",) and a.avisos == ()
        assert b.binario.pids == ("0ce6", "0df2") and b.avisos == ()
        assert c.binario.pids == ("0df2",) and c.avisos == ()

    def test_o_vid_longe_do_pid_nao_conta(self, tmp_path: Path) -> None:
        pasta = tmp_path / "jogo"
        pasta.mkdir()
        (pasta / "Jogo.exe").write_bytes(b"MZ" + _VID + b"\0" * 64 + _PID_0CE6)
        assert fd.examinar_o_binario(pasta).pids == ()

    def test_o_manifesto_gdk_entra_na_ficha(self, tmp_path: Path) -> None:
        pasta = tmp_path / "jogo"
        pasta.mkdir()
        (pasta / "Jogo.exe").write_bytes(b"MZ")
        (pasta / "MicrosoftGame.config").write_text("<Game/>", encoding="utf-8")
        assert fd.examinar_o_binario(pasta).gdk


class TestOProntuarioMostraAFicha:
    def _censo(self, tmp_path: Path):  # type: ignore[no-untyped-def]
        casa = tmp_path / "casa"
        casa.mkdir()
        _steam_de_mentira(
            casa,
            {
                _DUALSENSE: {"Jogo.exe": b"MZ"},
                _XBOX: {"Jogo.exe": b"MZ"},
                _TRADUCAO: {"Jogo.exe": b"MZ"},
                _SO_SUPORTE: {
                    "Jogo.exe": b"MZ" + b"WinDualShock" + _VID + _PID_0CE6 + b"\0" * 8
                },
            },
        )
        return levantar_censo(casa, allowlist=[], pontes={})

    def test_cada_jogo_ganha_a_ficha_com_a_fonte(self, tmp_path: Path) -> None:
        por_appid = {j.appid: j for j in self._censo(tmp_path).jogos}
        vereditos = {a: j.declarado.veredito for a, j in por_appid.items() if j.declarado}
        assert vereditos == {
            _DUALSENSE: fd.ENTENDE_DUALSENSE,
            _XBOX: fd.SO_XBOX_DECLARADO,
            _TRADUCAO: fd.PREVE_TRADUCAO,
            _SO_SUPORTE: fd.ENTENDE_DUALSENSE,
        }
        saida = por_appid[_SO_SUPORTE].como_dicionario()
        assert saida["declarado"]["veredito"] == fd.ENTENDE_DUALSENSE
        assert saida["declarado"]["pids"] == ["0CE6"]

    def test_a_ficha_nao_mexe_no_veredito_de_impedimento(self, tmp_path: Path) -> None:
        for jogo in self._censo(tmp_path).jogos:
            sem_ficha = type(jogo)(**{**jogo.__dict__, "declarado": None})
            assert jogo.veredito == sem_ficha.veredito
            assert [e.chave for e in jogo.estorvos] == [e.chave for e in sem_ficha.estorvos]

    def test_a_varredura_rapida_le_a_steam_e_nao_o_binario(self, tmp_path: Path) -> None:
        casa = tmp_path / "casa"
        casa.mkdir()
        _steam_de_mentira(casa, {_SO_SUPORTE: {"Jogo.exe": b"MZ" + b"WinDualShock"}})
        (jogo,) = levantar_censo(casa, allowlist=[], pontes={}, examinar=False).jogos
        assert jogo.declarado is not None
        assert not jogo.declarado.binario.examinado
        assert jogo.declarado.veredito == fd.SO_XBOX_DECLARADO

    def test_a_tabela_mostra_a_ficha_sem_aviso_de_modelo(self, tmp_path: Path) -> None:
        texto = _tabela(self._censo(tmp_path))
        assert "declara" in texto.splitlines()[0]
        assert "O que cada jogo declara sobre controle:" in texto
        assert "categoria 57" in texto
        assert "aviso:" not in texto


class TestACapaDaSteam:
    def _ficha(self, **campos: object) -> fd.FichaDeclarada:
        return fd.montar_ficha("1", fd.DeclaracaoDaSteam(**campos))  # type: ignore[arg-type]

    def test_sem_dualsense_declarado_e_com_o_steam_input_desligado_a_capa_se_explica(
        self,
    ) -> None:
        ficha = self._ficha(
            categorias=frozenset({18}), controller_support="partial", questionario_respondido=True
        )
        texto = fd.explicar_a_capa(ficha, steam_input_ligado=False, ps_support_global="0")
        assert texto is not None
        assert "Device Not Supported" in texto
        assert "não declarou DualSense" in texto
        assert "desligado pelo Hefesto" in texto

    def test_o_binario_sony_entra_na_explicacao(self) -> None:
        ficha = fd.montar_ficha(
            "1",
            fd.DeclaracaoDaSteam(
                categorias=frozenset({18}), controller_support="partial",
                questionario_respondido=True,
            ),
            fd.SinaisDoBinario(examinado=True, sony=("WinDualShock",)),
        )
        texto = fd.explicar_a_capa(ficha, steam_input_ligado=False, ps_support_global="0")
        assert texto is not None and "biblioteca Sony" in texto

    def test_jogo_que_declara_o_dualsense_nao_tem_o_que_explicar(self) -> None:
        ficha = self._ficha(
            categorias=frozenset({28, 57}), controller_support="full", questionario_respondido=True
        )
        assert fd.explicar_a_capa(ficha, steam_input_ligado=False, ps_support_global="0") is None

    def test_steam_input_ligado_tambem_nao(self) -> None:
        ficha = self._ficha(
            categorias=frozenset({28}), controller_support="full", questionario_respondido=True
        )
        assert fd.explicar_a_capa(ficha, steam_input_ligado=True, ps_support_global="0") is None

    def test_sem_questionario_a_capa_diz_desconhecido(self) -> None:
        ficha = self._ficha(categorias=frozenset({28}), controller_support="full")
        texto = fd.explicar_a_capa(ficha, steam_input_ligado=False, ps_support_global="0")
        assert texto is not None and "Unknown Controller Support" in texto

    def test_o_desligado_so_e_do_hefesto_quando_o_global_e_zero(self) -> None:
        ficha = self._ficha(
            categorias=frozenset({28}), controller_support="full", questionario_respondido=True
        )
        texto = fd.explicar_a_capa(ficha, steam_input_ligado=False, ps_support_global=None)
        assert texto is not None and "pelo Hefesto" not in texto


class TestAFichaNuncaTrocaAMascara:
    def test_a_mascara_efetiva_nao_importa_a_ficha(self) -> None:
        raiz = Path(_pacote.__file__).resolve().parents[1]
        codigo = (
            "import sys\n"
            "import hefesto_dualsense4unix.daemon.subsystems.external_mask\n"
            "nomes = ('ficha_declarada', 'prontuario_dos_jogos')\n"
            "mods = [m for m in sys.modules if m.endswith(nomes)]\n"
            "print(mods)\n"
            "sys.exit(1 if mods else 0)\n"
        )
        rodou = subprocess.run(
            [sys.executable, "-c", codigo],
            env={"PYTHONPATH": str(raiz), "PATH": "/usr/bin:/bin"},
            capture_output=True,
            text=True,
            check=False,
        )
        assert rodou.returncode == 0, rodou.stdout + rodou.stderr
        fonte = (raiz / "hefesto_dualsense4unix/daemon/subsystems/external_mask.py").read_text(
            encoding="utf-8"
        )
        assert "ficha_declarada" not in fonte


_LEITOR_BOM = (
    "import json\n"
    "print(json.dumps([\n"
    "  {'chave': 'PPSA21567', 'nome': 'Astro Bot', 'caminho': '/jogos/PPSA21567',\n"
    "   'titulo_do_jogo': 'PPSA21567'},\n"
    "  {'chave': 'PPSA01325', 'nome': 'Demon Souls', 'caminho': '/jogos/PPSA01325',\n"
    "   'titulo_do_jogo': 'PPSA01325'},\n"
    "]))\n"
)


@pytest.fixture(scope="module")
def a07_l11() -> ModuleType:
    return importlib.import_module("hefesto_dualsense4unix.interface.pacotes.a07_lancadores")


@pytest.fixture
def _a_vigia_so_le_quando_a_regua_pede(a07_l11: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(a07_l11.VIGIA, "_disparar", lambda: None)


def _bloco(**extra: object) -> dict[str, object]:
    bloco: dict[str, object] = {
        "rotulo": "KytyPS5",
        "comandos": ["kyty_emulator"],
        "janelas": ["kyty_emulator"],
        "titulo_do_jogo": r"\bPPSA\d{5}\b",
        "leitor": {"executar": ["python3", "ler.py"], "prazo_s": 5},
    }
    bloco.update(extra)
    return bloco


def _plantar(tmp_path: Path, *, mod_id: str = "kytyps5", ligada: bool = True,
             aceitas: tuple[str, ...] = ("lancador",), bloco: object = None,
             leitor: str = _LEITOR_BOM) -> Lugares:
    lg = Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",
                 registro=tmp_path / "config" / "mods.json",
                 estado=tmp_path / "run" / "mods-estado.json")
    pasta = lg.codigo / mod_id
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "ler.py").write_text(leitor, encoding="utf-8")
    manifesto = {
        "id": mod_id, "nome": "KytyPS5", "versao": "0.1", "api": ">=1,<3",
        "licenca": "GPL-2.0-only", "tipos": ["lancador"],
        "permissoes": ["lancador"],
        "lancador": _bloco() if bloco is None else bloco,
    }
    (pasta / "hefesto-mod.json").write_text(json.dumps(manifesto), encoding="utf-8")
    instalador.gravar_registro(lg.registro, {mod_id: instalador.Entrada(
        id=mod_id, nome="KytyPS5", versao="0.1", origem="local", endereco=str(pasta),
        permissoes_aceitas=list(aceitas), ligada=ligada)})
    return lg


def _emulador_no_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    from hefesto_dualsense4unix.integrations import jogos_locais as jl

    binarios = tmp_path / "bin"
    binarios.mkdir(exist_ok=True)
    emulador = binarios / "kyty_emulator"
    emulador.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    emulador.chmod(0o755)
    monkeypatch.setenv("PATH", f"{binarios}:/usr/bin:/bin")
    monkeypatch.setattr(jl, "pastas_de_atalhos", lambda: [])
    return emulador


def _no_xdg(monkeypatch: pytest.MonkeyPatch, lg: Lugares) -> None:
    monkeypatch.setattr(Lugares, "do_xdg", classmethod(lambda cls: lg))


def _so_as_modificacoes(a07_l11: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.utils import maquina

    monkeypatch.setattr(maquina, "carregar_maquina", lambda: maquina.MaquinaConfig())
    monkeypatch.setattr(a07_l11, "_achados_por_conteudo", lambda: ())


@pytest.mark.usefixtures("_a_vigia_so_le_quando_a_regua_pede")
def test_a_modificacao_ligada_vira_cartao_pelo_mesmo_procurador(
    a07_l11: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    exigir_caixa_do_bwrap()
    lg = _plantar(tmp_path)
    _no_xdg(monkeypatch, lg)
    _so_as_modificacoes(a07_l11, monkeypatch)
    emulador = _emulador_no_path(monkeypatch, tmp_path)

    declarados = a07_l11._declarados()
    assert [x.chave for x in declarados] == ["kytyps5"], (
        f"a modificação ligada não chegou ao procurador: {declarados}")
    onde = dict(a07_l11._onde_estao_os_lancadores(declarados))
    assert onde["kytyps5"] == str(emulador), onde

    do_disco = desenho.medir_no_disco(tuple(onde.items()), declarados)
    lida = desenho.Leitura(declarados=declarados, onde_estao=tuple(onde.items()),
                           do_disco=do_disco)
    cartoes = {c.chave: c for c in desenho.cartoes(lida)}
    kyty = cartoes["kytyps5"]
    assert kyty.nome == "KytyPS5" and kyty.presente and kyty.selo == "localizado"
    assert kyty.jogos == "2 jogos na biblioteca · 2 instalados", kyty.jogos
    html = desenho.acoes_html(kyty)
    assert desenho.REMOVER_ROTULO not in html, (
        "o cartão da modificação ganhou o «Tirar daqui»: sair é desligá-la")
    assert "odifica" not in kyty.nome + kyty.diz, (
        "o cartão leva marca de modificação, e a escolha de 09/10 diz que não")


@pytest.mark.usefixtures("_a_vigia_so_le_quando_a_regua_pede")
def test_desligada_ou_sem_a_permissao_o_cartao_some(
    a07_l11: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    _so_as_modificacoes(a07_l11, monkeypatch)
    for caso, kwargs in (("desligada", {"ligada": False}),
                         ("sem a permissão aceita", {"aceitas": ()})):
        lg = _plantar(tmp_path / caso.replace(" ", "-"), **kwargs)
        _no_xdg(monkeypatch, lg)
        assert a07_l11._declarados() == (), f"{caso}: o cartão continuou"
        assert "kytyps5" not in [x.chave for x in desenho.procurados(a07_l11._declarados())]


@pytest.mark.usefixtures("_a_vigia_so_le_quando_a_regua_pede")
def test_bloco_torto_deixa_so_aquela_de_fora(
    a07_l11: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    _so_as_modificacoes(a07_l11, monkeypatch)
    for bloco in (_bloco(cor="azul"), _bloco(comandos=[], atalhos=[]),
                  _bloco(titulo_do_jogo="(PPSA"),
                  _bloco(leitor={"executar": ["/usr/bin/python3"]}),
                  _bloco(leitor={"executar": ["ler.py"], "prazo_s": 60})):
        lg = _plantar(tmp_path / str(abs(hash(json.dumps(bloco)))), bloco=bloco)
        _no_xdg(monkeypatch, lg)
        assert a07_l11._declarados() == (), f"o bloco torto virou cartão: {bloco}"
    assert [x.chave for x in desenho.procurados(())] == [
        x.chave for x in desenho.EMBUTIDOS], "sem modificação, a lista mudou"


@pytest.mark.usefixtures("_a_vigia_so_le_quando_a_regua_pede")
def test_a_modificacao_com_a_chave_de_fabrica_ensina_sem_dar_o_tirar() -> None:
    leitor = censo.LeitorPorProcesso("heroic", "Heroic", ("ler.py",), Path("/x"))
    ensino = desenho.SemCenso("heroic", "Outro nome", ("meu-heroic",), (),
                              janelas=("outra.janela",), leitor=leitor,
                              modificacao="heroic")
    lista = desenho.procurados((ensino,))
    assert [x.chave for x in lista].count("heroic") == 1
    he = next(x for x in lista if x.chave == "heroic")
    assert he.nome == "Heroic (Epic · GOG)" and not he.declarado
    assert "meu-heroic" in he.atalhos and "com.heroicgameslauncher.hgl" in he.atalhos
    assert he.janelas == ("outra.janela",)


@pytest.mark.usefixtures("_a_vigia_so_le_quando_a_regua_pede")
def test_as_janelas_medidas_sao_a_fabrica_mais_as_da_modificacao(
    a07_l11: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    lg = _plantar(tmp_path, leitor="print('[]')\n")
    _no_xdg(monkeypatch, lg)
    _so_as_modificacoes(a07_l11, monkeypatch)
    a07_l11._ESCOLHA.limpar()
    a07_l11._ESCOLHA.modo = desenho.CRIAR_PERFIL
    jogos, janelas, emulador = a07_l11._jogos_para_escolher("kytyps5", "KytyPS5", None)
    assert emulador and jogos[0].chave == "emulador:kytyps5", (
        "sem jogo com o ID no título, o KytyPS5 fica na linha «todos os jogos», "
        "que casa por janela")
    assert "kyty_emulator" in janelas["emulador:kytyps5"]
    assert not hasattr(a07_l11, "_JANELAS_MEDIDAS"), "o dicionário cravado voltou"


def _leitor(
    tmp_path: Path, corpo: str, prazo: float = 5.0, molde: str = "",
) -> censo.LeitorPorProcesso:
    pasta = tmp_path / "leitor"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "ler.py").write_text(corpo, encoding="utf-8")
    return censo.LeitorPorProcesso("kytyps5", "KytyPS5", (sys.executable, "ler.py"),
                                   pasta, prazo, molde)


@pytest.mark.usefixtures("_a_vigia_so_le_quando_a_regua_pede")
@pytest.mark.parametrize(("corpo", "motivo"), [
    ("import time\ntime.sleep(30)\n", "passou de"),
    ("print('{nada')\n", "JSON"),
    ("print('{}')\n", "lista"),
    ("import sys\nsys.exit(3)\n", "código 3"),
    ("import sys\nsys.stdout.write('[' + ' ' * (2 << 20) + ']')\n", "cabe"),
])
def test_o_leitor_torto_nao_derruba_o_censo(tmp_path: Path, corpo: str, motivo: str) -> None:
    leitor = _leitor(tmp_path, corpo, prazo=0.8)
    antes = time.monotonic()
    biblioteca = censo.ler_por_processo(leitor, bwrap=False)
    assert time.monotonic() - antes < 4.0, "o prazo não segurou o leitor"
    assert biblioteca.estado == censo.ILEGIVEL, biblioteca
    assert motivo in biblioteca.erros[0], biblioteca.erros
    assert biblioteca.resumo.startswith("A biblioteca está aqui e não pôde ser lida")


@pytest.mark.usefixtures("_a_vigia_so_le_quando_a_regua_pede")
def test_o_leitor_que_passa_do_prazo_nao_derruba_o_cartao(
    a07_l11: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    exigir_caixa_do_bwrap()
    lg = _plantar(tmp_path, bloco=_bloco(leitor={"executar": ["python3", "ler.py"],
                                                  "prazo_s": 0.5}),
                  leitor="import time\ntime.sleep(30)\n")
    _no_xdg(monkeypatch, lg)
    _so_as_modificacoes(a07_l11, monkeypatch)
    _emulador_no_path(monkeypatch, tmp_path)
    declarados = a07_l11._declarados()
    onde = a07_l11._onde_estao_os_lancadores(declarados)
    do_disco = desenho.medir_no_disco(onde, declarados)
    assert "passou de 0.5 s" in do_disco.resumo("kytyps5"), do_disco.resumos


@pytest.mark.usefixtures("_a_vigia_so_le_quando_a_regua_pede")
def test_a_linha_torta_sai_sozinha_e_o_titulo_fora_da_forma_tambem(tmp_path: Path) -> None:
    corpo = (
        "import json\nprint(json.dumps([\n"
        " {'chave': 'PPSA21567', 'nome': 'Astro Bot', 'titulo_do_jogo': 'PPSA21567'},\n"
        " {'chave': '../fora', 'nome': 'X'},\n"
        " {'chave': 'CUSA00001', 'nome': 'Fora da forma', 'titulo_do_jogo': 'CUSA00001'},\n"
        " 'texto solto',\n"
        "]))\n")
    biblioteca = censo.ler_por_processo(
        _leitor(tmp_path, corpo, molde=r"\bPPSA\d{5}\b"), bwrap=False)
    assert biblioteca.estado == censo.LIDO
    assert [(j.chave, j.titulo_do_jogo) for j in biblioteca.jogos] == [
        ("PPSA21567", "PPSA21567"), ("CUSA00001", "")]


@pytest.mark.usefixtures("_a_vigia_so_le_quando_a_regua_pede")
def test_na_caixa_o_leitor_le_a_casa_e_nao_escreve_nem_ve_a_sessao(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    exigir_caixa_do_bwrap()
    bwrap = shutil.which("bwrap")
    assert bwrap is not None
    try:
        casa = Path(tempfile.mkdtemp(prefix="hef-caixa-", dir="/var/tmp"))
    except OSError:
        pytest.skip("sem /var/tmp gravável: a casa fora do /tmp não nasce")
    try:
        (casa / "Kyty.ini").write_text("[Kyty]\ngame_dirs=/jogos\n", encoding="utf-8")
        sessao = casa / "run"
        sessao.mkdir()
        (sessao / "bus").write_text("", encoding="utf-8")
        monkeypatch.setenv("XDG_RUNTIME_DIR", str(sessao))
        corpo = (
            "import json, os, socket\n"
            f"casa = {str(casa)!r}\n"
            "leu = 'sim' if 'game_dirs' in open(os.path.join(casa, 'Kyty.ini')).read() else 'não'\n"
            "try:\n"
            "    open(os.path.join(casa, 'escrito'), 'w').close(); escreveu = 'sim'\n"
            "except OSError:\n"
            "    escreveu = 'não'\n"
            "ve = 'sim' if os.listdir(os.path.join(casa, 'run')) else 'não'\n"
            "rede = 'só-lo' if [n for _i, n in socket.if_nameindex()] == ['lo'] else 'com-rede'\n"
            "print(json.dumps([{'chave': 'A', 'nome': 'leu-' + leu},\n"
            "                  {'chave': 'B', 'nome': 'escreveu-' + escreveu},\n"
            "                  {'chave': 'C', 'nome': 've-a-sessao-' + ve},\n"
            "                  {'chave': 'D', 'nome': 'rede-' + rede}]))\n")
        leitor = _leitor(tmp_path, corpo)
        biblioteca = censo.ler_por_processo(leitor, bwrap=bwrap)
        assert biblioteca.estado == censo.LIDO, biblioteca.erros
        assert {j.chave: j.nome for j in biblioteca.jogos} == {
            "A": "leu-sim", "B": "escreveu-não", "C": "ve-a-sessao-não", "D": "rede-só-lo"}
        assert not (casa / "escrito").exists()
    finally:
        shutil.rmtree(casa, ignore_errors=True)


@pytest.mark.usefixtures("_a_vigia_so_le_quando_a_regua_pede")
def test_o_perfil_do_jogo_casa_pelo_id_no_titulo(
    a07_l11: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:

    exigir_caixa_do_bwrap()

    lg = _plantar(tmp_path)
    _no_xdg(monkeypatch, lg)
    _so_as_modificacoes(a07_l11, monkeypatch)
    a10 = importlib.import_module(f"{a07_l11.__package__}.a10_perfis")
    nascidos: list[tuple[MatchCriteria, str]] = []

    def _nascer(ctx: object, p: object, regra: MatchCriteria, base: str) -> str:
        nascidos.append((regra, base))
        return "ok"

    monkeypatch.setattr(a10, "_nascer", _nascer)
    monkeypatch.setattr(a07_l11, "_perfis_que_casam", lambda: (set(), set()))
    monkeypatch.setattr(a10, "criar_para_o_jogo",
                        lambda *a, **k: pytest.fail("o jogo do KytyPS5 nasceu por classe"))

    a07_l11._abrir_a_escolha(desenho.CRIAR_PERFIL, "kytyps5", None)
    assert [j.chave for j in a07_l11._ESCOLHA.jogos] == [
        "emulador:kytyps5", "PPSA21567", "PPSA01325"], "os jogos e, junto, o «todos os jogos»"

    class _Ctx:
        state: dict[str, object] | None = None

    a07_l11.criar_perfil_do_jogo(_Ctx(), {"v": "PPSA21567"}, None)
    [(regra, base)] = nascidos
    assert base == "Astro Bot"
    assert "kyty_emulator" in regra.window_class and regra.process_name == [], (
        "UM-PERFIL-POR-JOGO-TAMBEM-NO-EMULADOR-01: a classe vai junto do título")
    assert not regra.matches({"wm_class": "firefox", "wm_name": "PPSA21567 - busca"})
    for titulo in ("KytyPS5 | PPSA21567 | Astro Bot | 58 fps",
                   "PPSA21567 - 61 fps"):
        assert regra.matches({"wm_class": "kyty_emulator", "wm_name": titulo}), titulo
    for titulo in ("KytyPS5 | PPSA215670 | 60 fps", "KytyPS5 | PPSA01325 | 60 fps"):
        assert not regra.matches({"wm_class": "kyty_emulator", "wm_name": titulo}), titulo
    assert re.search(regra.window_title_regex or "", "xPPSA21567") is None


BLOCO = {"rotulo": "Lançador de mentira", "comandos": ["lancador-de-mentira"],
         "janelas_do_programa": ["org.mentira.Lancador"], "processos": ["emu-de-mentira"],
         "assinatura": "MENTIRA_GAME_ID"}


def _plantar_l12(tmp_path: Path, bloco: dict[str, Any], *, ligada: bool = True) -> Lugares:
    lg = Lugares(codigo=tmp_path / "codigo", dados=tmp_path / "dados",  # (noqa-acento)
                 registro=tmp_path / "config" / "mods.json",
                 estado=tmp_path / "run" / "mods-estado.json")
    pasta = lg.codigo / "mentira"
    pasta.mkdir(parents=True)
    (pasta / "hefesto-mod.json").write_text(json.dumps({
        "id": "mentira", "nome": "Mentira", "versao": "0.1", "api": ">=1,<3",  # (noqa-acento)
        "licenca": "MIT", "tipos": ["lancador"], "permissoes": ["lancador"],  # (noqa-acento)
        "lancador": bloco}), encoding="utf-8")
    instalador.gravar_registro(lg.registro, {"mentira": instalador.Entrada(
        id="mentira", nome="Mentira", versao="0.1", origem="local", endereco=str(pasta),
        permissoes_aceitas=["lancador"], ligada=ligada)})
    return lg


@pytest.fixture
def ligada(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Lugares:
    lg = _plantar_l12(tmp_path, BLOCO)
    monkeypatch.setattr(Lugares, "do_xdg", classmethod(lambda cls: lg))
    return lg


def test_a_janela_do_programa_da_extensao_nunca_ativa_perfil(ligada: Lugares) -> None:
    assert e_janela_de_lancador("org.mentira.Lancador")
    assert e_janela_de_lancador("ORG.MENTIRA.LANCADOR")
    assert not e_janela_de_lancador("emu-de-mentira")


def test_o_processo_da_extensao_vira_emulador_no_jogo_identidade(ligada: Lugares) -> None:
    assert ij.emulador_de(["/opt/mentira/emu-de-mentira"]) == "mentira"
    carga = ij.identidade(None, jogo="jogo:mentira:rom-1", executavel="/opt/emu-de-mentira")
    assert (carga["emulador"], carga["loja"]) == ("mentira", "mentira")


def test_a_assinatura_da_extensao_marca_o_jogo(ligada: Lugares, tmp_path: Path) -> None:
    proc = tmp_path / "proc"
    (proc / "77").mkdir(parents=True)
    (proc / "77" / "environ").write_bytes(b"HOME=/x\0MENTIRA_GAME_ID=9\0")
    assert quem_o_jogo_le._assinatura_de_jogo(str(proc), 77) == "MENTIRA_GAME_ID"


def test_a_extensao_desligada_nao_ensina_nada(tmp_path: Path,
                                             monkeypatch: pytest.MonkeyPatch) -> None:
    lg = _plantar_l12(tmp_path, BLOCO, ligada=False)
    monkeypatch.setattr(Lugares, "do_xdg", classmethod(lambda cls: lg))
    assert not e_janela_de_lancador("org.mentira.Lancador")
    assert ij.emulador_de(["emu-de-mentira"]) is None


@pytest.mark.parametrize(("campo", "valor"), [
    ("janelas_do_programa", "steam"), ("processos", [1]), ("assinatura", "A=B"),
    ("assinatura", ["X"]), ("processos", [f"p{i}" for i in range(17)])])
def test_o_campo_torto_recusa_o_bloco(tmp_path: Path, campo: str, valor: Any) -> None:
    with pytest.raises(ValueError, match=campo):
        censo.lancador_da_modificacao("mentira", {**BLOCO, campo: valor}, tmp_path)


def test_os_de_fabrica_declaram_a_janela_do_programa() -> None:
    declarado = censo.o_que_os_lancadores_declaram(Lugares(
        codigo=Path("/nao/existe"), dados=Path("/nao/existe"),  # (noqa-acento)
        registro=Path("/nao/existe/mods.json"), estado=Path("/nao/existe/e.json")))
    assert {"steam", "steamwebhelper", "com.valvesoftware.steam", "heroic",
            "com.heroicgameslauncher.hgl", "bottles", "com.usebottles.bottles",
            } <= declarado.janelas_do_programa


def test_o_lancador_sem_cartao_mora_so_na_pasta_de_fabrica() -> None:
    pacote = RAIZ / "src" / "hefesto_dualsense4unix"
    nomes = {f.bloco.chave for f in censo.SEM_CARTAO}
    assert "bottles" in nomes
    achados = [f"{arquivo.relative_to(pacote)}: {nome}" for arquivo in sorted(pacote.rglob("*.py"))
               if not arquivo.is_relative_to(censo.PASTA_DE_FABRICA)
               for nome in nomes if nome in arquivo.read_text(encoding="utf-8").casefold()]
    assert not achados, "o nome do lançador voltou ao núcleo"


@pytest.mark.parametrize(("argv", "funcao"), [
    (["/usr/bin/bottles"], "lançador"), (["python3", "/app/bin/bottles"], "lançador"),
    (["/usr/bin/bottles-cli", "run"], "lançador"), (["/opt/jogo/frasco"], None)])
def test_o_programa_do_lancador_de_fabrica_nao_conta_como_jogo(
        argv: list[str], funcao: str | None) -> None:
    from hefesto_dualsense4unix.integrations import jogos_locais

    assert quem_o_jogo_le._funcao(Path(argv[0]).name, " ".join(argv)) == funcao
    assert jogos_locais._e_atalho_para_outro_programa(" ".join(argv)) is (funcao is not None)


def test_sem_a_pasta_de_fabrica_o_censo_segue_importavel(tmp_path: Path) -> None:
    import os
    import subprocess
    import sys

    ambiente = {**os.environ, "HOME": str(tmp_path), "PYTHONPATH": str(RAIZ / "src"),
                "HEFESTO_LANCADORES_DE_FABRICA": str(tmp_path / "nao-existe")}
    feito = subprocess.run(
        [sys.executable, "-c", "from hefesto_dualsense4unix.integrations import "
         "censo_dos_lancadores as c; print(sorted(c._DO_PACOTE.janelas_do_programa))"],
        env=ambiente, capture_output=True, text=True, timeout=60, check=False)
    assert (feito.returncode, feito.stdout.strip()) == (0, "[]"), feito.stderr[-2000:]


def test_a_lista_fixa_nao_repete_a_janela_que_o_de_fabrica_declara() -> None:
    from hefesto_dualsense4unix.profiles import steam_app

    declarado = censo._o_que_o_pacote_declara().janelas_do_programa
    assert {"steam", "heroic"} <= declarado
    assert not declarado & steam_app.JANELAS_DAS_EXTENSOES_SEM_O_CAMPO


def test_o_programa_do_lancador_da_extensao_ligada_nao_conta_como_jogo(ligada: Lugares) -> None:
    assert quem_o_jogo_le._funcao(
        "org.mentira.Lancador", "/usr/bin/org.mentira.Lancador") == "lançador"
    assert quem_o_jogo_le._funcao("python3", "python3 /opt/ORG.MENTIRA.LANCADOR") == "lançador"
    assert quem_o_jogo_le._funcao("jogo-de-mentira", "/opt/jogo-de-mentira") is None


def test_o_programa_da_extensao_desligada_segue_sem_funcao(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lg = _plantar_l12(tmp_path, BLOCO, ligada=False)
    monkeypatch.setattr(Lugares, "do_xdg", classmethod(lambda cls: lg))
    assert quem_o_jogo_le._funcao(
        "org.mentira.Lancador", "/usr/bin/org.mentira.Lancador") is None


def test_o_modulo_solto_segue_decidindo_sem_o_pacote(tmp_path: Path) -> None:
    import subprocess
    import sys

    arquivo = RAIZ / "src" / "hefesto_dualsense4unix" / "integrations" / "quem_o_jogo_le.py"
    roteiro = (
        "import importlib.util, sys; "
        "e = importlib.util.spec_from_file_location('q', sys.argv[1]); "
        "m = importlib.util.module_from_spec(e); sys.modules['q'] = m; "
        "e.loader.exec_module(m); "
        "print(m._funcao('heroic', '/usr/bin/heroic'), m._funcao('x', '/opt/x'))")
    feito = subprocess.run([sys.executable, "-I", "-c", roteiro, str(arquivo)],
                           capture_output=True, text=True, timeout=60, check=False, cwd=tmp_path)
    assert (feito.returncode, feito.stdout.strip()) == (0, "lançador None"), feito.stderr[-2000:]


_FONTE_C = _RAIZ / "assets" / "gdk-runtime" / "xgameruntime.c"


_DLL = "xgameruntime.dll"


_PECA_DE_MENTIRA = b"MZ a peca de mentira do teste"


def _jogo_l13(biblioteca: Path, appid: str, *, sinal: str | None = "MicrosoftGame.config") -> Path:
    apps = biblioteca / "steamapps"
    raiz = apps / "common" / f"Jogo{appid}"
    exe_dir = raiz / "Binaries" / "Win64"
    exe_dir.mkdir(parents=True)
    (exe_dir / "Jogo-Win64-Shipping.exe").write_bytes(b"MZ" + b"\0" * 64)
    (apps / f"appmanifest_{appid}.acf").write_text(
        f'"AppState"\n{{\n\t"appid"\t\t"{appid}"\n\t"name"\t\t"Jogo {appid}"\n'
        f'\t"installdir"\t\t"Jogo{appid}"\n}}\n',
        encoding="utf-8",
    )
    if sinal:
        (raiz / sinal).write_text("<Game/>", encoding="utf-8")
    return raiz


@pytest.fixture
def casa_l13(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    lar = tmp_path / "casa"
    (lar / ".local" / "share" / "Steam" / "steamapps").mkdir(parents=True)
    assert not str(lar).startswith("/home/"), "o lar de mentira caiu numa casa de verdade"
    monkeypatch.setenv("HOME", str(lar))
    monkeypatch.delenv("WINE_HOST_HOME", raising=False)
    pino = tmp_path / "pino.txt"
    pino.write_text(f"sha256={hashlib.sha256(_PECA_DE_MENTIRA).hexdigest()}\n", encoding="utf-8")
    monkeypatch.setattr(rda, "PINO_DA_PECA", pino)
    dll = rda.pasta_da_peca(lar) / "x86_64-windows" / _DLL
    dll.parent.mkdir(parents=True)
    dll.write_bytes(_PECA_DE_MENTIRA)
    return lar


def _biblioteca(casa_l13: Path) -> Path:
    return casa_l13 / ".local" / "share" / "Steam"


def _ficha(appid: str, *, examinar: bool = True) -> pdj.Prontuario:
    censo = pdj.levantar_censo(allowlist=[], pontes={}, examinar=examinar)
    (ficha,) = [j for j in censo.jogos if j.appid == appid]
    return ficha


def _chaves(ficha: pdj.Prontuario) -> list[str]:
    return [e.chave for e in ficha.estorvos]


def _com_o_wrapper(ficha: pdj.Prontuario) -> pdj.Prontuario:
    return dataclasses.replace(ficha, linha=f"{pdj.WRAPPER_PREFIX} %command%")


def _por_o_ajudante(casa_l13: Path) -> Path:
    alvo = rda.caminho_do_ajudante_de_login(casa_l13)
    alvo.parent.mkdir(parents=True)
    alvo.write_text("# o ajudante de login da origem\n", encoding="utf-8")
    return alvo


def test_o_jogo_gdk_com_a_peca_e_sem_o_ajudante_ganha_o_estorvo_sem_conta(casa_l13: Path) -> None:
    _jogo_l13(_biblioteca(casa_l13), "800001")
    ficha = _ficha("800001")
    assert pdj.SEM_CONTA in _chaves(ficha)
    estorvo = next(e for e in ficha.estorvos if e.chave == pdj.SEM_CONTA)
    assert ficha.sem_conta is True
    assert not estorvo.automatica
    assert pdj.FALTA_A_PECA not in _chaves(ficha), "a peça está no lugar: nada falta"


def test_o_texto_diz_o_que_acontece_e_a_saida_com_o_caminho_do_codigo(casa_l13: Path) -> None:
    _jogo_l13(_biblioteca(casa_l13), "800002")
    estorvo = next(e for e in _ficha("800002").estorvos if e.chave == pdj.SEM_CONTA)
    onde = "/".join((*rda.PASTA_DO_AJUDANTE, rda.NOME_DO_AJUDANTE))
    for pedaco in ("sem conta", "amigos", "online", "só neste computador", "tokens.txt"):
        assert pedaco in estorvo.o_que, pedaco
    assert onde in estorvo.o_que, "o texto cita o caminho que a peça procura"
    assert "ajudante de login" in estorvo.a_cura and "não instala" in estorvo.a_cura
    assert "jogar local não precisa" in estorvo.a_cura


def test_com_o_ajudante_no_lugar_o_estorvo_some(casa_l13: Path) -> None:
    _jogo_l13(_biblioteca(casa_l13), "800003")
    assert pdj.SEM_CONTA in _chaves(_ficha("800003"))
    _por_o_ajudante(casa_l13)
    ficha = _ficha("800003")
    assert pdj.SEM_CONTA not in _chaves(ficha) and ficha.sem_conta is False


def test_jogo_que_nao_e_gdk_nunca_ganha_o_estorvo(casa_l13: Path) -> None:
    _jogo_l13(_biblioteca(casa_l13), "800004", sinal=None)
    assert pdj.SEM_CONTA not in _chaves(_ficha("800004"))


def test_a_peca_faltando_diz_so_a_peca_e_nao_diz_sem_conta(casa_l13: Path) -> None:
    (rda.pasta_da_peca(casa_l13) / "x86_64-windows" / _DLL).unlink()
    _jogo_l13(_biblioteca(casa_l13), "800005")
    chaves = _chaves(_ficha("800005"))
    assert pdj.FALTA_A_PECA in chaves and pdj.SEM_CONTA not in chaves


def test_a_peca_fora_do_pino_tambem_nao_conta(casa_l13: Path) -> None:
    (rda.pasta_da_peca(casa_l13) / "x86_64-windows" / _DLL).write_bytes(b"MZ outra DLL")
    _jogo_l13(_biblioteca(casa_l13), "800006")
    assert pdj.SEM_CONTA not in _chaves(_ficha("800006"))


def test_o_kit_do_pareado_nao_recebe_a_peca_e_nao_ganha_o_estorvo(casa_l13: Path) -> None:
    raiz = _jogo_l13(_biblioteca(casa_l13), "800007", sinal=None)
    dll = raiz / "Jogo_Data" / "Plugins" / "x86_64" / "ExemploBleDll.dll"
    dll.parent.mkdir(parents=True)
    dll.write_bytes(b"MZ")
    assert pdj.SEM_CONTA not in _chaves(_ficha("800007"))


def test_a_varredura_rapida_nao_examina_e_nao_diz(casa_l13: Path) -> None:
    _jogo_l13(_biblioteca(casa_l13), "800008")
    assert pdj.SEM_CONTA not in _chaves(_ficha("800008", examinar=False))


def test_sem_conta_e_aviso_e_o_jogo_que_abre_nao_e_impedido(casa_l13: Path) -> None:
    _jogo_l13(_biblioteca(casa_l13), "800009")
    ficha = _com_o_wrapper(_ficha("800009"))
    assert _chaves(ficha) == [pdj.SEM_CONTA]
    assert ficha.impedimentos == [] and [e.chave for e in ficha.avisos] == [pdj.SEM_CONTA]
    assert not ficha.estorvos[0].impede
    assert ficha.veredito == pdj.SEM_IMPEDIMENTO, "o jogo abre e joga: sem conta não o impede"
    assert pdj.Censo(jogos=[ficha]).impedidos == []


def test_o_aviso_vai_no_json_com_a_natureza_e_sem_mudar_o_veredito(casa_l13: Path) -> None:
    _jogo_l13(_biblioteca(casa_l13), "9916000")
    dado = _com_o_wrapper(_ficha("9916000")).como_dicionario()
    assert dado["sem_conta"] is True
    assert dado["veredito"] == pdj.SEM_IMPEDIMENTO
    (estorvo,) = dado["estorvos"]  # type: ignore[misc]
    assert estorvo["chave"] == pdj.SEM_CONTA and estorvo["impede"] is False  # type: ignore[index]


def test_o_aviso_aparece_na_tabela_ao_lado_do_jogo_que_nao_e_impedido(casa_l13: Path) -> None:
    _jogo_l13(_biblioteca(casa_l13), "800011")
    ficha = _com_o_wrapper(_ficha("800011"))
    tabela = pdj._tabela(pdj.Censo(jogos=[ficha]))
    assert "aviso, não impede o jogo:" in tabela and "sem conta" in tabela, tabela
    assert pdj.IMPEDIDO not in tabela


def test_o_que_impede_continua_impedindo_e_o_aviso_vai_junto(casa_l13: Path) -> None:
    _jogo_l13(_biblioteca(casa_l13), "800012")
    ficha = _ficha("800012")
    assert ficha.veredito == pdj.IMPEDIDO
    assert [e.chave for e in ficha.impedimentos] == [pdj.SEM_WRAPPER]
    assert [e.chave for e in ficha.avisos] == [pdj.SEM_CONTA]
    assert pdj.Censo(jogos=[ficha]).curaveis_sozinho == [ficha]


def test_a_peca_faltando_continua_impedindo(casa_l13: Path) -> None:
    (rda.pasta_da_peca(casa_l13) / "x86_64-windows" / _DLL).unlink()
    _jogo_l13(_biblioteca(casa_l13), "800013")
    ficha = _com_o_wrapper(_ficha("800013"))
    assert [e.chave for e in ficha.impedimentos] == [pdj.FALTA_A_PECA]
    assert ficha.veredito == pdj.IMPEDIDO


def test_a_cura_nao_conta_o_aviso_como_reparo_manual(
    casa_l13: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _jogo_l13(_biblioteca(casa_l13), "800014")
    ficha = _ficha("800014")
    monkeypatch.setitem(pdj._CURAS, pdj.SEM_WRAPPER, lambda _home, *, dry_run: ("ok", ["800014"]))
    cura = pdj.curar_o_que_e_automatico(censo=pdj.Censo(jogos=[ficha]), dry_run=True)
    assert cura.manuais == [], "o aviso sem conta virou «só reparo manual»"
    assert cura.status == pdj.CURA_FEITA


def test_todo_estorvo_tem_a_natureza_e_so_o_sem_conta_nao_impede() -> None:
    assert all(len(v) == 4 for v in pdj._ESTORVOS.values())
    avisos = [chave for chave in pdj._ESTORVOS if not pdj.Estorvo(chave).impede]
    assert avisos == [pdj.SEM_CONTA]


def _formatos_do_c() -> dict[str, str]:
    c = _FONTE_C.read_text(encoding="utf-8")
    inicio = c.index("static void compat_paths(void)")
    corpo = c[inicio : c.index("\n}\n", inicio)]
    pasta = re.search(r'snprintf\(g_compat_unix, sizeof g_compat_unix, "([^"]+)", home\)', corpo)
    ajudante = re.search(
        r'snprintf\(g_xauth_unix, sizeof g_xauth_unix, "([^"]+)", g_compat_unix\)', corpo
    )
    sem_home = re.search(r'snprintf\(homebuf, sizeof homebuf, "([^"]+)", user\)', corpo)
    ultimo = re.findall(r'user = "([^"]+)";', corpo)
    assert pasta and ajudante and sem_home and ultimo, "o fonte C mudou: releia compat_paths"
    return {
        "pasta": pasta.group(1),
        "ajudante": ajudante.group(1),
        "sem_home": sem_home.group(1),
        "ultimo_usuario": ultimo[-1],
        "ambiente": ",".join(re.findall(r'getenv\("(\w+)"\)', corpo)),
    }


def test_o_caminho_do_python_e_o_que_o_fonte_c_monta() -> None:
    c = _formatos_do_c()
    casa_l13 = "/casa/de/mentira"
    no_c = c["ajudante"] % (c["pasta"] % casa_l13)
    assert str(rda.caminho_do_ajudante_de_login(Path(casa_l13))) == no_c


def test_a_escada_da_casa_e_a_do_fonte_c(monkeypatch: pytest.MonkeyPatch) -> None:
    c = _formatos_do_c()
    assert c["ambiente"] == "HOME,WINE_HOST_HOME,USER,LOGNAME", "a escada do C mudou"
    sem_home = c["sem_home"]
    for nome in ("HOME", "WINE_HOST_HOME", "USER", "LOGNAME"):
        monkeypatch.delenv(nome, raising=False)

    def onde(casa_l13: str) -> str:
        return c["ajudante"] % (c["pasta"] % casa_l13)

    monkeypatch.setenv("HOME", "/h/a")
    monkeypatch.setenv("WINE_HOST_HOME", "/h/b")
    assert str(rda.caminho_do_ajudante_de_login()) == onde("/h/a")
    monkeypatch.setenv("HOME", "relativa")
    assert str(rda.caminho_do_ajudante_de_login()) == onde("/h/b")
    monkeypatch.delenv("WINE_HOST_HOME")
    monkeypatch.setenv("USER", "fulana")
    assert str(rda.caminho_do_ajudante_de_login()) == onde(sem_home % "fulana")
    monkeypatch.delenv("USER")
    monkeypatch.setenv("LOGNAME", "sicrana")
    assert str(rda.caminho_do_ajudante_de_login()) == onde(sem_home % "sicrana")
    monkeypatch.delenv("LOGNAME")
    assert str(rda.caminho_do_ajudante_de_login()) == onde(sem_home % c["ultimo_usuario"])


LANCADOR = RAIZ / "assets" / "hefesto-launch.sh"


FONTE_DO_CURADOR = RAIZ / "src" / "hefesto_dualsense4unix" / "integrations" / "camadas_vulkan.py"


EPIC_L14 = r"C:\Program Files (x86)\Epic Games\EOSOverlayVkLayer-Win64.json"


DRIVER = '"C:\\\\windows\\\\system32\\\\winevulkan.json"=dword:00000000'


def _registro(valor: str = "00000000") -> str:
    return "\n".join([
        "WINE REGISTRY Version 2",
        ";; All keys relative to REGISTRY\\\\Machine",
        "",
        "[Software\\\\Khronos\\\\Vulkan\\\\Drivers] 1774238072",
        DRIVER,
        "",
        "[Software\\\\Khronos\\\\Vulkan\\\\ImplicitLayers] 1783894861",
        f'"{cv._escapar(EPIC_L14)}"=dword:{valor}',
        "",
    ])


@pytest.fixture
def lar_l14(tmp_path: Path) -> Path:
    casa = tmp_path / "casa"
    (casa / ".config").mkdir(parents=True)
    mudos = tmp_path / "mudos"
    mudos.mkdir()
    for nome in ("system76-power", "busctl", "dbus-send"):
        falso = mudos / nome
        falso.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        falso.chmod(0o755)
    assert not str(casa).startswith("/home/"), "o lar de mentira caiu numa casa de verdade"
    return tmp_path


def _config(lar_l14: Path) -> Path:
    return lar_l14 / "casa" / ".config"


def _instalar_o_curador(lar_l14: Path) -> None:
    alvo = lar_l14 / "casa" / ".local" / "share" / "hefesto-dualsense4unix" / "bin" / "hefesto-camadas"
    alvo.parent.mkdir(parents=True)
    alvo.write_bytes(FONTE_DO_CURADOR.read_bytes())
    alvo.chmod(0o755)
    (alvo.parent / "arquivo_de_terceiro.py").write_bytes(
        (RAIZ / "src" / "hefesto_dualsense4unix" / "utils" / "arquivo_de_terceiro.py").read_bytes()
    )


def _lancar_l14(lar_l14: Path, **extra: str) -> dict[str, str]:
    ambiente = {
        "HOME": str(lar_l14 / "casa"),
        "XDG_CONFIG_HOME": str(_config(lar_l14)),
        "XDG_STATE_HOME": str(lar_l14 / "estado"),
        "XDG_RUNTIME_DIR": str(lar_l14 / "runtime"),
        "PATH": f"{lar_l14 / 'mudos'}:/usr/bin:/bin",
        "ENABLE_VK_LAYER_VALVE_steam_overlay_1": "1",
        "ENABLE_VK_LAYER_VALVE_steam_fossilize_1": "1",
        **extra,
    }
    saida = subprocess.run(
        ["sh", str(LANCADOR), "/usr/bin/env"],
        env=ambiente, capture_output=True, text=True, timeout=60, check=False,
    )
    assert saida.returncode == 0, saida.stderr
    visto: dict[str, str] = {}
    for linha in saida.stdout.splitlines():
        chave, _, valor = linha.partition("=")
        visto[chave] = valor
    return visto


def _as_da_steam(visto: dict[str, str]) -> set[str]:
    return {f"{k}={v}" for k, v in visto.items() if k.startswith("DISABLE_VK_LAYER_VALVE_")}


def test_com_o_botao_ligado_o_jogo_recebe_so_a_sobreposicao(lar_l14: Path) -> None:
    cv.gravar_camadas_da_steam_fora(True, config_home=_config(lar_l14))
    visto = _lancar_l14(lar_l14, SteamAppId="9931993")
    assert _as_da_steam(visto) == set(cv.AMBIENTE_SEM_AS_CAMADAS_DA_STEAM), (
        "o botão está ligado e o jogo não recebeu a linha do dono: "
        f"{sorted(_as_da_steam(visto))}")


def test_com_o_botao_desligado_a_steam_decide(lar_l14: Path) -> None:
    cv.gravar_camadas_da_steam_fora(False, config_home=_config(lar_l14))
    visto = _lancar_l14(lar_l14, SteamAppId="9931993")
    assert _as_da_steam(visto) == set()
    assert visto.get("ENABLE_VK_LAYER_VALVE_steam_overlay_1") == "1"


def test_o_arquivo_adulterado_nao_exporta_outra_coisa(lar_l14: Path) -> None:
    arquivo = cv.caminho_da_escolha(_config(lar_l14))
    arquivo.parent.mkdir(parents=True)
    arquivo.write_text(
        "LD_PRELOAD=/tmp/nao-existe.so\n"
        "DISABLE_VK_LAYER_VALVE_steam_overlay_1=0\n", encoding="utf-8")
    visto = _lancar_l14(lar_l14, SteamAppId="9931993")
    assert "LD_PRELOAD" not in visto
    assert _as_da_steam(visto) == set(), (
        "um arquivo adulterado entregou ao jogo o que a pílula não diz")
    assert cv.camadas_da_steam_fora(_config(lar_l14)) is False


(_SOBREPOSICAO,) = cv.AMBIENTE_SEM_AS_CAMADAS_DA_STEAM


_GRAVADOR_DO_ARQUIVO_ANTIGO = "DISABLE_VK_LAYER_VALVE_steam_fossilize_1=1"


@pytest.mark.parametrize("escrito", [
    f"{_SOBREPOSICAO}\n{_GRAVADOR_DO_ARQUIVO_ANTIGO}\n",
    f"# comentário\n{_GRAVADOR_DO_ARQUIVO_ANTIGO}\n{_SOBREPOSICAO}",
    f"{_SOBREPOSICAO} \n{_GRAVADOR_DO_ARQUIVO_ANTIGO}\n",
    f" {_SOBREPOSICAO}\n{_GRAVADOR_DO_ARQUIVO_ANTIGO}\n",
    f"{_SOBREPOSICAO}\r\n{_GRAVADOR_DO_ARQUIVO_ANTIGO}\r\n",
    f"{_SOBREPOSICAO}\n{_GRAVADOR_DO_ARQUIVO_ANTIGO}\n".encode() + b"\xff\xfe\n",
    f"{_SOBREPOSICAO}\n",
    f"{_GRAVADOR_DO_ARQUIVO_ANTIGO}\n",
], ids=["exato", "sem-quebra-no-fim", "espaco-no-fim", "espaco-no-comeco", "crlf",
        "byte-torto", "so-a-sobreposicao", "so-o-gravador"])
def test_a_pilula_e_o_lancador_leem_o_mesmo_arquivo_do_mesmo_jeito(
        lar_l14: Path, escrito: str | bytes) -> None:
    arquivo = cv.caminho_da_escolha(_config(lar_l14))
    arquivo.parent.mkdir(parents=True)
    if isinstance(escrito, bytes):
        arquivo.write_bytes(escrito)
    else:
        arquivo.write_bytes(escrito.encode("utf-8"))
    o_jogo_recebeu = _as_da_steam(_lancar_l14(lar_l14, SteamAppId="9931993")) == set(
        cv.AMBIENTE_SEM_AS_CAMADAS_DA_STEAM)
    assert cv.camadas_da_steam_fora(_config(lar_l14)) is o_jogo_recebeu, (
        f"a pílula diz {'acesa' if not o_jogo_recebeu else 'apagada'} e o jogo "
        f"{'recebeu' if o_jogo_recebeu else 'não recebeu'} a sobreposição: {escrito!r}")


def test_o_jogo_da_lista_de_exclusao_abre_sem_nada(
        lar_l14: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(_config(lar_l14)))
    cv.gravar_camadas_da_steam_fora(True, config_home=_config(lar_l14))
    assert antiga.adicionar("steam_app_9931993", lancador="steam", nome="Wo Long") == "adicionado"
    assert _as_da_steam(_lancar_l14(lar_l14, SteamAppId="9931993")) == set()
    assert _as_da_steam(_lancar_l14(lar_l14, SteamAppId="9939437")) == set(
        cv.AMBIENTE_SEM_AS_CAMADAS_DA_STEAM)


def _prefixo_e_jogo(lar_l14: Path, *, com_carregador: bool) -> tuple[Path, Path, str]:
    prefixo = lar_l14 / "biblioteca" / "compatdata" / "9931993"
    (prefixo / "pfx").mkdir(parents=True)
    texto = _registro()
    (prefixo / "pfx" / "system.reg").write_text(texto, encoding="utf-8")
    jogo = lar_l14 / "biblioteca" / "common" / "Jogo"
    (jogo / "Binaries" / "Win64").mkdir(parents=True)
    (jogo / "Binaries" / "Win64" / "Jogo.exe").write_bytes(b"MZ")
    if com_carregador:
        (jogo / "Binaries" / "Win64" / "VULKAN-1.DLL").write_bytes(b"MZ")
    return prefixo, jogo, texto


def test_o_registro_nao_se_mexe_sem_o_carregador_da_khronos(lar_l14: Path) -> None:
    _instalar_o_curador(lar_l14)
    cv.gravar_camadas_da_steam_fora(True, config_home=_config(lar_l14))
    prefixo, jogo, antes = _prefixo_e_jogo(lar_l14, com_carregador=False)
    _lancar_l14(lar_l14, SteamAppId="9931993", STEAM_COMPAT_DATA_PATH=str(prefixo),
            STEAM_COMPAT_INSTALL_PATH=str(jogo))
    registro = prefixo / "pfx" / "system.reg"
    assert registro.read_text(encoding="utf-8") == antes
    assert not list(registro.parent.glob("system.reg.bak.hefesto-camadas-*"))


def test_o_registro_se_mexe_no_jogo_que_traz_o_carregador(lar_l14: Path) -> None:
    _instalar_o_curador(lar_l14)
    cv.gravar_camadas_da_steam_fora(True, config_home=_config(lar_l14))
    prefixo, jogo, _ = _prefixo_e_jogo(lar_l14, com_carregador=True)
    _lancar_l14(lar_l14, SteamAppId="9931993", STEAM_COMPAT_DATA_PATH=str(prefixo),
            STEAM_COMPAT_INSTALL_PATH=str(jogo))
    texto = (prefixo / "pfx" / "system.reg").read_text(encoding="utf-8")
    assert 'EOSOverlayVkLayer-Win64.json"=dword:00000001' in texto
    assert DRIVER in texto, "o driver do Wine não pode sair da posição de ligado"


def test_religado_depois_de_devolver_o_gancho_volta_a_tirar(lar_l14: Path) -> None:
    _instalar_o_curador(lar_l14)
    prefixo, jogo, _ = _prefixo_e_jogo(lar_l14, com_carregador=True)
    marca = cv.chave_de_estado(r"Software\Khronos\Vulkan\ImplicitLayers", EPIC_L14)
    estado = lar_l14 / "estado" / "hefesto-dualsense4unix" / cv.ESTADO_BASENAME
    estado.parent.mkdir(parents=True)
    estado.write_text(json.dumps({"prefixos": {"9931993": {
        marca: {"feito": "religada", "escolha": "manter", "quando": "2026-09-28T01:00:00"},
    }}}), encoding="utf-8")
    cv.gravar_camadas_da_steam_fora(True, config_home=_config(lar_l14))
    _lancar_l14(lar_l14, SteamAppId="9931993", STEAM_COMPAT_DATA_PATH=str(prefixo),
            STEAM_COMPAT_INSTALL_PATH=str(jogo))
    texto = (prefixo / "pfx" / "system.reg").read_text(encoding="utf-8")
    assert 'EOSOverlayVkLayer-Win64.json"=dword:00000001' in texto, (
        "a pílula está acesa e o `manter` de antes segurou a camada no jogo "
        "que a lê")


def test_com_o_botao_desligado_o_registro_nao_se_mexe(lar_l14: Path) -> None:
    _instalar_o_curador(lar_l14)
    prefixo, jogo, antes = _prefixo_e_jogo(lar_l14, com_carregador=True)
    _lancar_l14(lar_l14, SteamAppId="9931993", STEAM_COMPAT_DATA_PATH=str(prefixo),
            STEAM_COMPAT_INSTALL_PATH=str(jogo))
    assert (prefixo / "pfx" / "system.reg").read_text(encoding="utf-8") == antes


def test_ligar_e_desligar_pelo_dono(tmp_path: Path) -> None:
    config = tmp_path / "config"
    assert cv.camadas_da_steam_fora(config) is False
    cv.gravar_camadas_da_steam_fora(True, config_home=config)
    assert cv.camadas_da_steam_fora(config) is True
    cv.gravar_camadas_da_steam_fora(False, config_home=config)
    assert cv.camadas_da_steam_fora(config) is False
    assert not cv.caminho_da_escolha(config).exists()
    cv.gravar_camadas_da_steam_fora(False, config_home=config)


def test_a_busca_do_carregador(tmp_path: Path) -> None:
    jogo = tmp_path / "jogo"
    fundo = jogo / "a" / "b" / "c"
    fundo.mkdir(parents=True)
    assert cv.traz_o_carregador_da_khronos(jogo) is False
    (fundo / "Vulkan-1.dll").write_bytes(b"MZ")
    assert cv.traz_o_carregador_da_khronos(jogo) is True
    longe = tmp_path / "longe" / "a" / "b" / "c" / "d"
    longe.mkdir(parents=True)
    (longe / "vulkan-1.dll").write_bytes(b"MZ")
    assert cv.traz_o_carregador_da_khronos(tmp_path / "longe") is False
    laco = tmp_path / "laco"
    laco.mkdir()
    os.symlink(tmp_path, laco / "volta")
    assert cv.traz_o_carregador_da_khronos(laco) is False
    assert cv.traz_o_carregador_da_khronos(tmp_path / "nao-existe") is False


def test_o_prefixo_sem_a_pasta_do_jogo_nao_mexe(tmp_path: Path) -> None:
    prefixo = tmp_path / "compatdata" / "222"
    (prefixo / "pfx").mkdir(parents=True)
    antes = _registro()
    (prefixo / "pfx" / "system.reg").write_text(antes, encoding="utf-8")
    assert cv.main(["--prefixo", str(prefixo)]) == 0
    assert (prefixo / "pfx" / "system.reg").read_text(encoding="utf-8") == antes


def test_o_gravador_de_shaders_da_steam_nunca_e_desligado():
    from pathlib import Path

    from hefesto_dualsense4unix.integrations import camadas_vulkan as cv

    raiz = Path(__file__).resolve().parents[2]
    lancador = (raiz / "assets/hefesto-launch.sh").read_text(encoding="utf-8")
    assert not any("fossilize" in linha for linha in cv.AMBIENTE_SEM_AS_CAMADAS_DA_STEAM)
    assert "DISABLE_VK_LAYER_VALVE_steam_fossilize_1" not in lancador
    assert "DISABLE_VK_LAYER_VALVE_steam_overlay_1=1" in cv.AMBIENTE_SEM_AS_CAMADAS_DA_STEAM


JOGO_ABERTO_DE_VERDADE = rl.jogo_aberto


class _Saida:
    def __init__(self, texto: str = "", rc: int = 0) -> None:
        self.stdout = texto
        self.returncode = rc


@pytest.fixture
def _sem_jogo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rl, "jogo_aberto", lambda: False)


@pytest.mark.usefixtures("_sem_jogo")
def test_ninguem_pergunta_por_pgrep_dash_f(monkeypatch: pytest.MonkeyPatch) -> None:
    vistos: list[list[str]] = []

    def _espiao(args: list[str], **_k: Any) -> _Saida:
        vistos.append(args)
        return _Saida(rc=1)

    monkeypatch.setattr(rl, "_rodar", _espiao)
    monkeypatch.setattr(rl.shutil, "which", lambda _n: "/usr/bin/flatpak")

    for um in rl.LANCADORES:
        rl.pids_de(um)

    for args in vistos:
        assert not (args[:1] == ["pgrep"] and "-f" in args), (
            f"{args!r} pergunta por LINHA DE COMANDO — a pergunta casa quem pergunta")


@pytest.mark.usefixtures("_sem_jogo")
def test_o_flatpak_e_lido_por_instancia_e_nao_por_texto(
        monkeypatch: pytest.MonkeyPatch) -> None:
    saida = ("com.heroicgameslauncher.hgl\t4242\n"
             "net.lutris.Lutris\t99\n"
             "io.github.outro.Coisa\t7\n")
    monkeypatch.setattr(rl, "_rodar", lambda *_a, **_k: _Saida(saida))
    monkeypatch.setattr(rl.shutil, "which", lambda _n: "/usr/bin/flatpak")

    assert rl._pids_de_flatpak("com.heroicgameslauncher.hgl") == [4242]
    assert rl._pids_de_flatpak("net.lutris.Lutris") == [99]
    assert rl._pids_de_flatpak("com.heroicgameslauncher") == []


@pytest.mark.usefixtures("_sem_jogo")
def test_o_proprio_processo_nunca_entra_na_lista(
        monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    monkeypatch.setattr(rl, "_rodar", lambda *_a, **_k: _Saida(f"{os.getpid()}\n"))
    monkeypatch.setattr(rl.shutil, "which", lambda _n: None)

    assert rl.pids_de(rl.LANCADORES[0]) == []


@pytest.mark.usefixtures("_sem_jogo")
def test_a_leitura_prende_o_idioma(monkeypatch: pytest.MonkeyPatch) -> None:
    ambientes: list[dict[str, str]] = []

    def _espiao(*_a: Any, **kwargs: Any) -> _Saida:
        ambientes.append(kwargs.get("env") or {})
        return _Saida(rc=1)

    monkeypatch.setattr(subprocess, "run", _espiao)
    rl._rodar(["pgrep", "-x", "lutris"])

    assert ambientes and ambientes[0].get("LC_ALL") == "C"


@pytest.mark.usefixtures("_sem_jogo")
def test_com_jogo_aberto_nada_e_fechado(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rl, "jogo_aberto", lambda: True)
    monkeypatch.setattr(rl, "abertos", lambda: list(rl.LANCADORES))
    monkeypatch.setattr(rl, "fechar", lambda _x: pytest.fail(
        "fechou o lançador com jogo aberto — o jogo morreria junto"))

    recibo = rl.repor()

    assert recibo.barrado_por_jogo is True
    assert recibo.repostos == ()


@pytest.mark.usefixtures("_sem_jogo")
def test_a_pergunta_do_jogo_invalida_a_foto_antes(
        monkeypatch: pytest.MonkeyPatch, request: Any) -> None:
    request.getfixturevalue("monkeypatch").undo()
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    passos: list[str] = []
    monkeypatch.setattr(slo, "invalidar_varredura_de_proc",
                        lambda: passos.append("invalidou"))
    monkeypatch.setattr(slo, "steam_game_running",
                        lambda: passos.append("perguntou") or False)

    rl.jogo_aberto()

    assert passos == ["invalidou", "perguntou"]


@pytest.mark.usefixtures("_sem_jogo")
def test_fecha_todos_antes_de_reabrir_qualquer_um(
        monkeypatch: pytest.MonkeyPatch) -> None:
    ordem: list[str] = []
    dois = [rl.LANCADORES[0], rl.LANCADORES[1]]
    monkeypatch.setattr(rl, "abertos", lambda: dois)
    monkeypatch.setattr(rl, "fechar",
                        lambda x: ordem.append(f"fechou:{x.chave}") or True)
    monkeypatch.setattr(rl, "abrir",
                        lambda x: ordem.append(f"abriu:{x.chave}") or True)

    rl.repor()

    assert ordem == ["fechou:steam", "fechou:heroic",
                     "abriu:steam", "abriu:heroic"]


@pytest.mark.usefixtures("_sem_jogo")
def test_quem_nao_fecha_nao_e_reaberto(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rl, "abertos", lambda: list(rl.LANCADORES))
    monkeypatch.setattr(rl, "fechar", lambda x: x.chave != "heroic")
    abertos_de_novo: list[str] = []
    monkeypatch.setattr(rl, "abrir",
                        lambda x: abertos_de_novo.append(x.chave) or True)

    recibo = rl.repor()

    assert "heroic" not in abertos_de_novo
    assert recibo.nao_fecharam == ("Heroic",)


@pytest.mark.usefixtures("_sem_jogo")
def test_sem_lancador_aberto_nao_se_faz_nada(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rl, "abertos", list)
    monkeypatch.setattr(rl, "fechar", lambda _x: pytest.fail("não havia o que fechar"))

    recibo = rl.repor()

    assert recibo == rl.Recibo()
    assert "Nenhum lançador estava aberto" in rl.frase_do_recibo(recibo)


@pytest.mark.usefixtures("_sem_jogo")
def test_a_steam_fecha_pelo_dono_do_usuario(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    chamou: list[str] = []
    monkeypatch.setattr(slo, "stop_steam", lambda: chamou.append("stop") or True)
    monkeypatch.setattr(rl.os, "kill", lambda *_a: pytest.fail(
        "mandou sinal na Steam em vez de chamar o dono"))

    assert rl.fechar(rl.LANCADORES[0]) is True
    assert chamou == ["stop"]


@pytest.mark.usefixtures("_sem_jogo")
def test_a_steam_abre_pelo_dono_do_usuario(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations import steam_launcher

    chamou: list[str] = []
    monkeypatch.setattr(steam_launcher, "open_or_focus_steam",
                        lambda *_a, **_k: chamou.append("abriu") or True)

    assert rl.abrir(rl.LANCADORES[0]) is True
    assert chamou == ["abriu"]


@pytest.mark.usefixtures("_sem_jogo")
def test_o_lancador_abre_com_ambiente_limpo(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations.ambiente_do_jogo import (
        VARIAVEIS_DO_INTERPRETADOR,
    )

    for nome in VARIAVEIS_DO_INTERPRETADOR:
        monkeypatch.setenv(nome, "/uma/coisa")
    vistos: list[dict[str, str]] = []

    class _Popen:
        def __init__(self, _cmd: list[str], **kwargs: Any) -> None:
            vistos.append(kwargs.get("env") or {})

    monkeypatch.setattr(rl.subprocess, "Popen", _Popen)
    monkeypatch.setattr(rl.shutil, "which", lambda _n: "/usr/bin/flatpak")

    assert rl.abrir(rl.LANCADORES[1]) is True
    assert vistos, "o lançador não foi aberto"
    for nome in VARIAVEIS_DO_INTERPRETADOR:
        assert nome not in vistos[0], (
            f"{nome} atravessou para o lançador — e daí para todo jogo dele")


@pytest.mark.usefixtures("_sem_jogo")
def test_o_reiniciar_da_aba_repoe_depois_do_restart(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.interface.pacotes import a09_sistema

    passos: list[str] = []
    monkeypatch.setattr(a09_sistema, "_trava", lambda *_a: "")
    monkeypatch.setattr(a09_sistema, "_systemctl",
                        lambda v, *_m: passos.append(f"systemctl:{v}"))
    monkeypatch.setattr(rl, "repor", lambda: passos.append("repôs") or rl.Recibo())

    a09_sistema.reiniciar(None, {}, None)

    assert passos == ["systemctl:restart", "repôs"]


@pytest.mark.usefixtures("_sem_jogo")
def test_a_reposicao_que_falha_nao_derruba_o_reiniciar(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.interface.pacotes import a09_sistema

    monkeypatch.setattr(a09_sistema, "_trava", lambda *_a: "")
    monkeypatch.setattr(a09_sistema, "_systemctl", lambda _v, *_m: None)

    def _explode() -> rl.Recibo:
        raise RuntimeError("o flatpak sumiu")

    monkeypatch.setattr(rl, "repor", _explode)

    a09_sistema.reiniciar(None, {}, None)


@pytest.mark.usefixtures("_sem_jogo")
def test_a_trava_continua_vindo_antes_de_tudo(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.interface.pacotes import a09_sistema

    monkeypatch.setattr(a09_sistema, "_trava",
                        lambda *_a: "O serviço está desligado.")
    monkeypatch.setattr(a09_sistema, "_systemctl",
                        lambda _v, *_m: pytest.fail("reiniciou com a trava de pé"))
    monkeypatch.setattr(rl, "repor",
                        lambda: pytest.fail("repôs com a trava de pé"))

    with pytest.raises(RuntimeError):
        a09_sistema.reiniciar(None, {}, None)


@pytest.mark.usefixtures("_sem_jogo")
def test_o_reiniciar_do_tray_repoe_tambem(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.cli import cmd_tray

    class _Janela:
        def _invoke_systemctl(self, *_a: Any, **_k: Any) -> Any:
            return _Saida(rc=0)

    import hefesto_dualsense4unix.app.actions.daemon_actions as da

    monkeypatch.setattr(da, "invoke_systemctl", _Janela()._invoke_systemctl)
    repos: list[str] = []
    monkeypatch.setattr(rl, "repor", lambda: repos.append("repôs") or rl.Recibo())

    assert cmd_tray._servico("restart") is True
    assert repos == ["repôs"]


@pytest.mark.usefixtures("_sem_jogo")
def test_parar_o_servico_nao_mexe_no_lancador(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.cli import cmd_tray

    class _Janela:
        def _invoke_systemctl(self, *_a: Any, **_k: Any) -> Any:
            return _Saida(rc=0)

    import hefesto_dualsense4unix.app.actions.daemon_actions as da

    monkeypatch.setattr(da, "invoke_systemctl", _Janela()._invoke_systemctl)
    monkeypatch.setattr(rl, "repor", lambda: pytest.fail(
        "o «Parar o serviço» mexeu no lançador"))

    assert cmd_tray._servico("stop") is True


@pytest.mark.usefixtures("_sem_jogo")
def test_a_frase_diz_o_que_aconteceu() -> None:
    frase = rl.frase_do_recibo(rl.Recibo(
        estavam_abertos=("Steam", "Heroic"),
        repostos=("Steam",),
        nao_fecharam=("Heroic",)))
    assert "Steam" in frase
    assert "Heroic" in frase
    assert "Não consegui fechar" in frase


def _arvore_do_heroic(raiz: Any, filhos: list[tuple[str, str, str]]) -> None:
    for pid, pai, comm, cmdline, ambiente in [
        (100, 1, "bwrap", "bwrap --args 40 heroic", ""),
        (101, 100, "heroic", "/app/heroic/heroic", ""),
        *((102 + n, 101, c, linha, amb) for n, (c, linha, amb) in enumerate(filhos)),
    ]:
        pasta = raiz / str(pid)
        pasta.mkdir(parents=True)
        (pasta / "comm").write_text(comm + "\n")
        (pasta / "cmdline").write_bytes(cmdline.replace(" ", "\0").encode() + b"\0")
        (pasta / "stat").write_text(f"{pid} ({comm}) S {pai} {pid}\n")
        (pasta / "environ").write_bytes(ambiente.encode() + b"\0")


_AJUDANTES = [
    ("heroic", "/app/heroic/heroic --type=renderer", ""),
    ("chrome_crashpad", "/app/heroic/chrome_crashpad_handler --monitor-self", ""),
    ("zypak-sandbox", "/app/bin/zypak-sandbox", ""),
]


@pytest.mark.usefixtures("_sem_jogo")
@pytest.mark.parametrize("jogo", [True, False])
def test_o_heroic_com_jogo_debaixo_nao_e_fechado(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any, jogo: bool
) -> None:
    filhos = [*_AJUDANTES, *([("Jogo.x86_64", "/jogos/Jogo.x86_64", "")] if jogo else [])]
    _arvore_do_heroic(tmp_path / "proc", filhos)
    monkeypatch.setattr(rl, "RAIZ_PROC", str(tmp_path / "proc"))
    from hefesto_dualsense4unix.integrations import quem_o_jogo_le as qjl

    monkeypatch.setattr(qjl, "RAIZ_RUNTIME", str(tmp_path))
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    heroic = next(x for x in rl.LANCADORES if x.chave == "heroic")
    monkeypatch.setattr(rl, "jogo_aberto", lambda: False)
    monkeypatch.setattr(rl, "abertos", lambda: [heroic])
    monkeypatch.setattr(rl, "pids_de", lambda x: [100] if x is heroic else [])
    fechados: list[str] = []
    monkeypatch.setattr(rl, "fechar", lambda x: fechados.append(x.chave) or True)
    monkeypatch.setattr(rl, "abrir", lambda _x: True)

    recibo = rl.repor()

    assert recibo.barrado_por_jogo is jogo
    assert fechados == ([] if jogo else ["heroic"])


@pytest.mark.usefixtures("_sem_jogo")
def test_o_jogo_do_heroic_sem_a_steam_e_jogo_aberto(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    from hefesto_dualsense4unix.integrations import quem_o_jogo_le as qjl
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    _arvore_do_heroic(tmp_path / "proc", [("Jogo.exe", "/jogos/Jogo.exe", "UMU_ID=umu-0")])
    monkeypatch.setattr(qjl, "RAIZ_PROC", str(tmp_path / "proc"))
    monkeypatch.setattr(qjl, "RAIZ_SYS", str(tmp_path / "sys"))
    monkeypatch.setattr(slo, "steam_game_running", lambda: False)

    assert JOGO_ABERTO_DE_VERDADE() is True


APPID_L16 = "990000021"


OPCOES_L16 = "VKD3D_CONFIG=no_upload_hvv %command%"


def _vdf_texto(appid: str = APPID_L16) -> str:
    return (
        '"UserLocalConfigStore"\n{\n'
        '\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n'
        '\t\t\t\t"apps"\n\t\t\t\t{\n'
        f'\t\t\t\t\t"{appid}"\n\t\t\t\t\t{{\n'
        '\t\t\t\t\t\t"LaunchOptions"\t\t"%command%"\n'
        '\t\t\t\t\t}\n'
        '\t\t\t\t\t"990000022"\n\t\t\t\t\t{\n'
        '\t\t\t\t\t\t"Playtime"\t\t"12"\n'
        '\t\t\t\t\t}\n'
        '\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n'
        '\t"apps"\n\t{\n'
        f'\t\t"{appid}"\n\t\t{{\n'
        '\t\t\t"UseSteamControllerConfig"\t\t"2"\n'
        '\t\t}\n\t}\n}\n'
    )


@pytest.fixture
def _a_steam_esta_fechada(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(opj, "steam_running", lambda: False)
    monkeypatch.setattr(opj, "steam_game_running", lambda: False)
    monkeypatch.setattr(opj, "ler_jogos_sem_wrapper", list)


def _tabela_l16(tmp_path: Path, **jogos: str) -> Path:
    opj.gravar(dict(jogos), config_home=tmp_path)
    return opj.tabela_path(tmp_path)


def _vdf_de_mentira(tmp_path: Path) -> Path:
    alvo = tmp_path / "userdata" / "1" / "config" / "localconfig.vdf"
    alvo.parent.mkdir(parents=True, exist_ok=True)
    alvo.write_text(_vdf_texto(), encoding="utf-8")
    return alvo


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_a_tabela_vai_e_volta_do_disco(tmp_path: Path) -> None:
    caminho = _tabela_l16(tmp_path, **{APPID_L16: OPCOES_L16})
    assert caminho.name == "opcoes_por_jogo.txt"
    assert opj.ler(tmp_path) == {APPID_L16: OPCOES_L16}
    assert "Formato:" in caminho.read_text(encoding="utf-8")


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_a_linha_torta_nao_derruba_as_outras() -> None:
    texto = (
        "# comentário\n"
        "\n"
        "sem-appid\tX=1 %command%\n"
        "12ab\tX=1 %command%\n"
        f"{APPID_L16}\t{OPCOES_L16}\n"
        "990000022\t\n"
        "990000023 MANGOHUD=1 %command%\n"
    )
    assert opj.parse(texto) == {APPID_L16: OPCOES_L16, "990000023": "MANGOHUD=1 %command%"}


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_definir_e_tirar_mexem_num_jogo_so(tmp_path: Path) -> None:
    opj.definir(APPID_L16, OPCOES_L16, config_home=tmp_path)
    opj.definir("990000023", "MANGOHUD=1 %command%", config_home=tmp_path)
    assert opj.tirar(APPID_L16, config_home=tmp_path) is True
    assert opj.ler(tmp_path) == {"990000023": "MANGOHUD=1 %command%"}
    assert opj.tirar(APPID_L16, config_home=tmp_path) is False
    with pytest.raises(ValueError):
        opj.definir("não-é-appid", OPCOES_L16, config_home=tmp_path)


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_a_linha_final_e_o_atalho_na_frente() -> None:
    linha = opj.linha_desejada(OPCOES_L16, com_atalho=True)
    assert linha.startswith(slo.WRAPPER_PREFIX)
    assert linha.endswith(OPCOES_L16)
    assert opj.linha_desejada(OPCOES_L16, com_atalho=False) == OPCOES_L16


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_o_jogo_que_o_usuario_tirou_do_atalho_nao_o_recebe_de_volta(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(opj, "ler_jogos_sem_wrapper", lambda: [APPID_L16])
    vdf = _vdf_de_mentira(tmp_path)
    _tabela_l16(tmp_path, **{APPID_L16: OPCOES_L16})
    opj.aplicar(vdfs=[vdf], config_home=tmp_path)
    lido = slo.read_launch_options_by_appid(vdf.read_text(encoding="utf-8"))
    assert lido[APPID_L16] == OPCOES_L16, lido


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_a_linha_entra_na_arvore_canonica_e_so_no_usuario(tmp_path: Path) -> None:
    vdf = _vdf_de_mentira(tmp_path)
    _tabela_l16(tmp_path, **{APPID_L16: OPCOES_L16})
    relato = opj.aplicar(vdfs=[vdf], config_home=tmp_path)
    texto = vdf.read_text(encoding="utf-8")

    assert relato["status"] == opj.APLICADO
    assert texto.count('"LaunchOptions"') == 1
    assert (slo.read_launch_options_by_appid(texto)[APPID_L16]
            == opj.linha_desejada(OPCOES_L16, com_atalho=True))
    assert '"UseSteamControllerConfig"\t\t"2"' in texto, "o bloco da Steam mudou"
    assert list(vdf.parent.glob("*.bak.hefesto-opcoes-*")), "escreveu sem backup"


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_o_jogo_sem_a_linha_ganha_a_linha(tmp_path: Path) -> None:
    vdf = _vdf_de_mentira(tmp_path)
    _tabela_l16(tmp_path, **{"990000022": "MANGOHUD=1 %command%"})
    opj.aplicar(vdfs=[vdf], config_home=tmp_path)
    texto = vdf.read_text(encoding="utf-8")
    assert texto.count('"LaunchOptions"') == 2
    assert "MANGOHUD=1" in texto


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_aplicar_de_novo_nao_escreve_nada(tmp_path: Path) -> None:
    vdf = _vdf_de_mentira(tmp_path)
    _tabela_l16(tmp_path, **{APPID_L16: OPCOES_L16})
    opj.aplicar(vdfs=[vdf], config_home=tmp_path)
    antes = vdf.read_text(encoding="utf-8")
    quantos = len(list(vdf.parent.glob("*.bak.hefesto-opcoes-*")))

    relato = opj.aplicar(vdfs=[vdf], config_home=tmp_path)
    assert relato["status"] == opj.NADA
    assert vdf.read_text(encoding="utf-8") == antes
    assert len(list(vdf.parent.glob("*.bak.hefesto-opcoes-*"))) == quantos


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_a_tabela_vazia_nao_toca_no_vdf(tmp_path: Path) -> None:
    vdf = _vdf_de_mentira(tmp_path)
    antes = vdf.read_text(encoding="utf-8")
    assert opj.aplicar(vdfs=[vdf], config_home=tmp_path)["status"] == opj.NADA
    assert vdf.read_text(encoding="utf-8") == antes


@pytest.mark.usefixtures("_a_steam_esta_fechada")
@pytest.mark.parametrize(
    ("qual", "dublê", "status"),
    [
        ("jogo aberto", "steam_game_running", opj.ADIADO_JOGO),
        ("Steam aberta", "steam_running", opj.ADIADO_STEAM),
    ],
)
def test_com_a_steam_viva_ele_adia_sem_escrever(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, qual: str,
        dublê: str, status: str) -> None:
    monkeypatch.setattr(opj, dublê, lambda: True)
    vdf = _vdf_de_mentira(tmp_path)
    antes = vdf.read_text(encoding="utf-8")
    _tabela_l16(tmp_path, **{APPID_L16: OPCOES_L16})

    relato = opj.aplicar(vdfs=[vdf], config_home=tmp_path)
    assert relato["status"] == status, qual
    assert vdf.read_text(encoding="utf-8") == antes
    assert not list(vdf.parent.glob("*.bak.hefesto-opcoes-*"))


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_o_dry_run_diz_o_que_faria_e_nao_faz(tmp_path: Path) -> None:
    vdf = _vdf_de_mentira(tmp_path)
    antes = vdf.read_text(encoding="utf-8")
    _tabela_l16(tmp_path, **{APPID_L16: OPCOES_L16})
    relato = opj.aplicar(vdfs=[vdf], config_home=tmp_path, dry_run=True)
    assert relato["status"] == opj.APLICADO
    assert vdf.read_text(encoding="utf-8") == antes


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_o_cli_lista_define_e_tira(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                   capsys: pytest.CaptureFixture[str]) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert opj.main(["--definir", APPID_L16, OPCOES_L16]) == 0
    assert opj.main(["--listar"]) == 0
    saida = capsys.readouterr().out
    assert APPID_L16 in saida and OPCOES_L16 in saida
    assert opj.main(["--tirar", APPID_L16]) == 0
    assert opj.ler(tmp_path) == {}


BASE_DO_STEAMID64 = 76561197960265728


def _vdf_com_bloco_filho(appid: str = APPID_L16) -> str:
    return (
        '"UserLocalConfigStore"\n{\n'
        '\t"Software"\n\t{\n\t\t"Valve"\n\t\t{\n\t\t\t"Steam"\n\t\t\t{\n'
        '\t\t\t\t"apps"\n\t\t\t\t{\n'
        f'\t\t\t\t\t"{appid}"\n\t\t\t\t\t{{\n'
        '\t\t\t\t\t\t"LastPlayed"\t\t"1791398598"\n'
        '\t\t\t\t\t\t"cloud"\n\t\t\t\t\t\t{\n'
        '\t\t\t\t\t\t\t"last_sync_state"\t\t"synchronized"\n'
        '\t\t\t\t\t\t}\n'
        '\t\t\t\t\t\t"LaunchOptions"\t\t"%command%"\n'
        '\t\t\t\t\t}\n'
        '\t\t\t\t\t"990000022"\n\t\t\t\t\t{\n'
        '\t\t\t\t\t\t"autocloud"\n\t\t\t\t\t\t{\n'
        '\t\t\t\t\t\t\t"lastexit"\t\t"1"\n'
        '\t\t\t\t\t\t}\n'
        '\t\t\t\t\t}\n'
        '\t\t\t\t}\n\t\t\t}\n\t\t}\n\t}\n}\n'
    )


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_a_opcao_entra_na_linha_do_jogo_e_nao_no_bloco_filho(tmp_path: Path) -> None:
    vdf = tmp_path / "userdata" / "1" / "config" / "localconfig.vdf"
    vdf.parent.mkdir(parents=True)
    vdf.write_text(_vdf_com_bloco_filho(), encoding="utf-8")
    _tabela_l16(tmp_path, **{APPID_L16: OPCOES_L16, "990000022": "MANGOHUD=1 %command%"})

    relato = opj.aplicar(vdfs=[vdf], config_home=tmp_path)
    texto = vdf.read_text(encoding="utf-8")
    lido = slo.read_launch_options_by_appid(texto)

    assert relato["status"] == opj.APLICADO, relato
    assert lido[APPID_L16] == opj.linha_desejada(OPCOES_L16, com_atalho=True), lido
    assert lido["990000022"] == opj.linha_desejada("MANGOHUD=1 %command%", com_atalho=True)
    assert opj.opcoes_lidas_do_jogo(texto, APPID_L16) == [_valor_escapado(OPCOES_L16)]
    assert opj.opcoes_lidas_do_jogo(texto, "990000022") == [
        _valor_escapado("MANGOHUD=1 %command%")]
    assert texto.count('"LaunchOptions"') == 2, texto


def _valor_escapado(opcoes: str) -> str:
    return opj._valor_do_vdf(opj.linha_desejada(opcoes, com_atalho=True))


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_a_linha_perdida_no_bloco_filho_pela_versao_velha_e_alinhada(
        tmp_path: Path) -> None:
    sujo = _vdf_com_bloco_filho().replace(
        '\t\t\t\t\t\t\t"last_sync_state"\t\t"synchronized"\n',
        '\t\t\t\t\t\t\t"last_sync_state"\t\t"synchronized"\n'
        '\t\t\t\t\t\t\t"LaunchOptions"\t\t"MANGOHUD=1 %command%"\n',
    )
    vdf = tmp_path / "userdata" / "1" / "config" / "localconfig.vdf"
    vdf.parent.mkdir(parents=True)
    vdf.write_text(sujo, encoding="utf-8")
    _tabela_l16(tmp_path, **{APPID_L16: OPCOES_L16})

    relato = opj.aplicar(vdfs=[vdf], config_home=tmp_path)

    assert relato["status"] == opj.APLICADO, relato
    todas = opj.opcoes_lidas_do_jogo(vdf.read_text(encoding="utf-8"), APPID_L16)
    assert todas == [_valor_escapado(OPCOES_L16)] * 2, todas


def _duas_contas(home: Path, com_marca: bool) -> tuple[Path, Path]:
    raiz = home / ".steam" / "steam"
    pastas = []
    for conta in ("111", "222"):
        vdf = raiz / "userdata" / conta / "config" / "localconfig.vdf"
        vdf.parent.mkdir(parents=True)
        vdf.write_text(_vdf_texto(), encoding="utf-8")
        pastas.append(vdf)
    marca = '\t\t"MostRecent"\t\t"1"\n' if com_marca else ""
    quando = "1600000000" if com_marca else "1790000000"
    (raiz / "config").mkdir()
    (raiz / "config" / "loginusers.vdf").write_text(
        '"users"\n{\n'
        f'\t"{BASE_DO_STEAMID64 + 111}"\n\t{{\n\t\t"AccountName"\t\t"velha"\n'
        '\t\t"Timestamp"\t\t"1700000000"\n\t}\n'
        f'\t"{BASE_DO_STEAMID64 + 222}"\n\t{{\n\t\t"AccountName"\t\t"nova"\n'
        f'{marca}\t\t"Timestamp"\t\t"{quando}"\n\t}}\n}}\n',
        encoding="utf-8",
    )
    return pastas[0], pastas[1]


@pytest.mark.usefixtures("_a_steam_esta_fechada")
@pytest.mark.parametrize("com_marca", [True, False], ids=["MostRecent", "Timestamp"])
def test_so_a_conta_logada_recebe_a_linha(tmp_path: Path, com_marca: bool) -> None:
    velha, logada = _duas_contas(tmp_path, com_marca)
    antes_da_velha = velha.read_text(encoding="utf-8")
    _tabela_l16(tmp_path, **{APPID_L16: OPCOES_L16})

    relato = opj.aplicar(home=tmp_path, config_home=tmp_path)

    assert relato["status"] == opj.APLICADO, relato
    assert opj.linha_desejada(OPCOES_L16, com_atalho=True) in slo.read_launch_options_by_appid(
        logada.read_text(encoding="utf-8"))[APPID_L16]
    assert velha.read_text(encoding="utf-8") == antes_da_velha
    assert not list(velha.parent.glob("*.bak.hefesto-opcoes-*"))
    assert [p["reason"] for p in relato["pulados"] if p["vdf"] == str(velha.resolve())] == [
        "conta_nao_logada"]


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_sem_resposta_do_loginusers_duas_contas_nao_se_adivinha(tmp_path: Path) -> None:
    velha, logada = _duas_contas(tmp_path, com_marca=False)
    (tmp_path / ".steam" / "steam" / "config" / "loginusers.vdf").unlink()
    antes = [velha.read_text(encoding="utf-8"), logada.read_text(encoding="utf-8")]
    _tabela_l16(tmp_path, **{APPID_L16: OPCOES_L16})

    relato = opj.aplicar(home=tmp_path, config_home=tmp_path)

    assert [velha.read_text(encoding="utf-8"), logada.read_text(encoding="utf-8")] == antes
    assert relato["status"] == opj.ERRO, relato
    assert sorted(e["reason"].split(":")[0] for e in relato["erros"]) == [
        "conta_logada_desconhecida"] * 2
    assert opj._imprimir(relato) == 1


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_vdf_que_a_steam_regravou_depois_da_escrita_nao_e_aplicado(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    vdf = _vdf_de_mentira(tmp_path)
    antes = vdf.read_text(encoding="utf-8")
    _tabela_l16(tmp_path, **{APPID_L16: OPCOES_L16})
    troca = Path.replace

    def steam_regrava(self: Path, alvo: str | Path) -> Path:
        feito = troca(self, alvo)
        if self.name.endswith(".hefesto-tmp") and Path(alvo).name == "localconfig.vdf":
            Path(alvo).write_text(antes, encoding="utf-8")
        return feito

    monkeypatch.setattr(Path, "replace", steam_regrava)
    relato = opj.aplicar(vdfs=[vdf], config_home=tmp_path)
    monkeypatch.undo()

    assert relato["status"] == opj.DESFEITO == "desfeito_pela_steam", relato
    assert relato["aplicados"] == []
    assert [d["appid"] for d in relato["desfeitos"]] == [APPID_L16]
    assert "LaunchOptions" in relato["desfeitos"][0]["reason"]
    assert opj._imprimir(relato) == 1
    saida = capsys.readouterr()
    assert "aplicado" not in saida.out.replace("desfeito", "")
    assert "desfeito_pela_steam" in saida.err


@pytest.mark.usefixtures("_a_steam_esta_fechada")
@pytest.mark.parametrize("sobra", [{}, {"990000022": "MANGOHUD=1 %command%"}], ids=["sozinho", "com_outro"])
@pytest.mark.parametrize("sem_atalho", [False, True], ids=["com_atalho", "sem_atalho"])
def test_o_jogo_tirado_da_tabela_volta_a_linha_de_antes(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sobra: dict[str, str],
        sem_atalho: bool) -> None:
    if sem_atalho:
        monkeypatch.setattr(opj, "ler_jogos_sem_wrapper", lambda: [APPID_L16])
    estado = tmp_path / "estado"
    vdf = _vdf_de_mentira(tmp_path)
    _tabela_l16(tmp_path, **{APPID_L16: "X_DO_HEFESTO=1 Y=\"a;b\" %command%"}, **sobra)
    assert opj.aplicar(vdfs=[vdf], config_home=tmp_path, estado_home=estado)["status"] == opj.APLICADO
    assert "X_DO_HEFESTO=1" in slo.read_launch_options_by_appid(vdf.read_text(encoding="utf-8"))[APPID_L16]

    assert opj.tirar(APPID_L16, config_home=tmp_path, estado_home=estado) is True
    relato = opj.aplicar(vdfs=[vdf], config_home=tmp_path, estado_home=estado)

    lido = slo.read_launch_options_by_appid(vdf.read_text(encoding="utf-8"))[APPID_L16]
    assert relato["status"] == opj.APLICADO, relato
    assert lido == opj.linha_desejada("%command%", com_atalho=not sem_atalho), lido
    assert APPID_L16 not in opj.ler_registro(estado)
    antes = vdf.read_text(encoding="utf-8")
    assert opj.aplicar(vdfs=[vdf], config_home=tmp_path, estado_home=estado)["status"] == opj.NADA
    assert vdf.read_text(encoding="utf-8") == antes


PASSOS: list[str] = []


TABELA = f"# meu comentário\n\n{APPID_L16}\t{OPCOES_L16}\n990000023\tMANGOHUD=1 %command%\n# o último\n"


def _copias(arquivo: Path, familia: str) -> list[Path]:
    achadas = arquivo.parent.glob(f"{arquivo.name}.bak.{familia}-*")
    return sorted(c for c in achadas if c.name.rsplit("-", 1)[1].isdigit()
                  and c.name == f"{arquivo.name}.bak.{familia}-{c.name.rsplit('-', 1)[1]}")


def _planta(arquivo: Path, familia: str, n: int) -> None:
    arquivo.with_name(f"{arquivo.name}.bak.{familia}-{n}").write_text("a\n", encoding="utf-8")


def _restos(pasta: Path) -> list[str]:
    return sorted(p.name for p in pasta.iterdir() if p.name.endswith("tmp"))


def _sobras(*_a: object, **_k: object) -> tuple[list[object], dict[str, str]]:
    PASSOS.append("sobras")
    return [], {}


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_a_escrita_que_levanta_no_meio_deixa_o_vdf_inteiro(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    vdf = _vdf_de_mentira(tmp_path)
    _tabela_l16(tmp_path, **{APPID_L16: OPCOES_L16})
    antes = vdf.read_bytes()
    troca = Path.replace

    def _cai_na_troca(self: Path, alvo: str | Path) -> Path:
        if self.name.endswith(".hefesto-tmp"):
            self.write_bytes(self.read_bytes()[:40])
            raise OSError(28, "No space left on device")
        return troca(self, alvo)

    monkeypatch.setattr(Path, "replace", _cai_na_troca)
    relato = opj.aplicar(vdfs=[vdf], config_home=tmp_path)

    assert relato["status"] == opj.ERRO, relato
    assert vdf.read_bytes() == antes
    assert _restos(vdf.parent) == []
    assert _copias(vdf, "hefesto-opcoes") == []


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_a_tabela_com_byte_invalido_recusa_o_definir_e_fica_igual(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str]) -> None:
    tabela = opj.tabela_path(tmp_path)
    tabela.parent.mkdir(parents=True)
    torta = f"{APPID_L16}\t{OPCOES_L16}\n".encode() + b"990000023\tX=\xff %command%\n"
    tabela.write_bytes(torta)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))

    with pytest.raises(opj.TabelaIlegivelError, match="UTF-8"):
        opj.definir("990000024", "A=1 %command%", config_home=tmp_path)
    with pytest.raises(opj.TabelaIlegivelError):
        opj.tirar(APPID_L16, config_home=tmp_path)
    assert opj.main(["--definir", "990000024", "A=1 %command%"]) == 2
    assert opj.main(["--tirar", APPID_L16]) == 2

    assert "UTF-8" in capsys.readouterr().err
    assert tabela.read_bytes() == torta
    assert _copias(tabela, "hefesto-tabela") == []


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_o_definir_e_o_tirar_guardam_os_comentarios_e_as_outras_linhas(tmp_path: Path) -> None:
    tabela = opj.tabela_path(tmp_path)
    tabela.parent.mkdir(parents=True)
    tabela.write_text(TABELA, encoding="utf-8")

    opj.definir("990000024", "A=1 %command%", config_home=tmp_path)
    opj.definir(APPID_L16, "B=2 %command%", config_home=tmp_path)
    assert opj.tirar("990000023", config_home=tmp_path) is True

    assert tabela.read_text(encoding="utf-8") == (
        f"# meu comentário\n\n{APPID_L16}\tB=2 %command%\n# o último\n990000024\tA=1 %command%\n")
    assert len(_copias(tabela, "hefesto-tabela")) == 3


def _vdf_ilegivel(raiz: Path) -> tuple[Path, Path, bytes]:
    config = raiz / "config" / "config.vdf"
    torto = b"\xff" + config.read_bytes()
    config.write_bytes(torto)
    estado = raiz.parent / "estado.json"
    estado.write_text(
        '{"tool_name": "GE-Proton9-20", "changes": {"123": {"action": "added"}}}',
        encoding="utf-8")
    return config, estado, torto


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_o_config_vdf_ilegivel_da_motivo_no_unlock_e_no_gesto_de_um_jogo(
        lar_p8: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config, estado, torto = _vdf_ilegivel(_steam_de_verdade(lar_p8))

    todos = pp.unlock_games_from_pinned_proton(config_vdf=config, state_path=estado)
    um = pp.destravar_um_jogo("123", config_vdf=config, state_path=estado)
    de_fora = pp.destravar_os_de_fora(config_vdf=config, state_path=estado, fora=["123"])

    for resultado in (todos, um):
        assert resultado["status"] == "erro"
        assert "UTF-8" in str(resultado["reason"]), resultado
    assert de_fora == []
    assert config.read_bytes() == torto
    assert pp.main(["--unlock", "--config-vdf", str(config), "--state", str(estado)]) == 1
    assert pp.main(["--report", "--config-vdf", str(config)]) == 0


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_o_manter_com_o_config_vdf_ilegivel_diz_o_motivo_e_segue_para_as_sobras(
        lar_p8: Path, conf: dict[str, str], tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    raiz = _steam_de_verdade(lar_p8)
    _pino_na(raiz)
    _jogo(raiz, "123")
    config, estado, torto = _vdf_ilegivel(raiz)
    arquivo_conf = tmp_path / "proton-pin.conf"
    arquivo_conf.write_text("".join(f"{k}={v}\n" for k, v in conf.items()), encoding="utf-8")
    PASSOS.clear()
    monkeypatch.setattr(pp, "apagar_as_sobras", _sobras)
    monkeypatch.setattr(pp, "_manter_os_lancadores", lambda *_a, **_k: PASSOS.append("lancadores"))

    rc = pp.main(["--manter", "--conf", str(arquivo_conf), "--state", str(estado)])

    assert rc == 0
    assert PASSOS == ["lancadores", "sobras"]
    assert "UTF-8" in capsys.readouterr().out
    assert config.read_bytes() == torto


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_vinte_escritas_deixam_a_primeira_e_as_cinco_mais_novas(tmp_path: Path) -> None:
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text("v 0\n", encoding="utf-8")
    for n in range(1, 21):
        dono.escrever(vdf, f"v {n}\n", familia="hefesto-launch")

    copias = _copias(vdf, "hefesto-launch")
    lidas = [c.read_text(encoding="utf-8") for c in copias]
    assert lidas == ["v 0\n", *(f"v {n}\n" for n in range(15, 20))]
    assert vdf.read_text(encoding="utf-8") == "v 20\n"
    assert _restos(tmp_path) == []


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_a_poda_conta_por_familia_exata_e_nao_por_prefixo(tmp_path: Path) -> None:
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text("v\n", encoding="utf-8")
    for n in range(1, 9):
        _planta(vdf, "steam-input-ponte", n)
        _planta(vdf, "steam-input-fora-da-lista", n)
    for n in range(1, 9):
        dono.escrever(vdf, f"v{n}\n", familia="steam-input")

    assert len(_copias(vdf, "steam-input")) == 6
    assert len(_copias(vdf, "steam-input-ponte")) == 8
    assert len(_copias(vdf, "steam-input-fora-da-lista")) == 8
    assert dono.podar(vdf) == 4
    assert len(_copias(vdf, "steam-input-ponte")) == 6
    assert len(_copias(vdf, "steam-input-fora-da-lista")) == 6


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_o_install_poda_o_acumulado_numa_passada(lar_p8: Path) -> None:
    raiz = _steam_de_verdade(lar_p8)
    local = raiz / "userdata" / "1" / "config" / "localconfig.vdf"
    local.parent.mkdir(parents=True)
    local.write_text("v\n", encoding="utf-8")
    config = raiz / "config" / "config.vdf"
    for n in range(1, 31):
        _planta(local, "hefesto-launch", n)
        _planta(config, "hefesto-proton", n)
    _planta(local, "antes-de-eu-mexer", 1)

    assert pp.main(["--podar-as-copias"]) == 0

    assert len(_copias(local, "hefesto-launch")) == 6
    assert len(_copias(config, "hefesto-proton")) == 6
    assert (local.parent / "localconfig.vdf.bak.hefesto-launch-1").exists()
    assert (local.parent / "localconfig.vdf.bak.antes-de-eu-mexer-1").exists()


@pytest.mark.usefixtures("_a_steam_esta_fechada")
def test_a_troca_guarda_o_modo_e_a_leitura_diz_ausente_ou_motivo(tmp_path: Path) -> None:
    alvo = tmp_path / "config.vdf"
    alvo.write_text("a\r\nb\n", encoding="utf-8")
    alvo.chmod(0o640)

    dono.escrever(alvo, "c\r\nd\n", familia="hefesto-proton")

    assert stat.S_IMODE(alvo.stat().st_mode) == 0o640
    assert dono.ler(alvo).texto == "c\r\nd\n"
    assert dono.ler(tmp_path / "nao-ha").ausente
    assert not dono.ler(tmp_path / "nao-ha").ilegivel
    alvo.write_bytes(b"ok\xffok")
    torto = dono.ler(alvo)
    assert torto.texto is None and torto.ilegivel and "posição 2" in torto.motivo
    assert dono.ler(alvo, errors="replace").texto == "ok�ok"
    assert dono.ler(tmp_path).ilegivel


_APPID = "9921777"


@pytest.fixture
def _config_de_mentira(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path / "lar"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "lar" / ".local" / "state"))
    return tmp_path


def _nas_listas(appid: str) -> dict[str, bool]:
    def tem(caminho: Path) -> bool:
        try:
            texto = caminho.read_text(encoding="utf-8")
        except FileNotFoundError:
            return False
        return appid in slo.parse_steam_input_allowlist(texto)

    return {
        "entrada": tem(slo.steam_input_allowlist_path()),
        "pino": tem(proton_pin.fora_do_pino_path()),
        "atalho": tem(slo.sem_wrapper_path()),
    }


@pytest.mark.usefixtures("_config_de_mentira")
def test_a_regua_nao_escreve_na_config_do_usuario(_config_de_mentira: Path) -> None:
    for caminho in (slo.steam_input_allowlist_path(), proton_pin.fora_do_pino_path(),
                    slo.sem_wrapper_path(), lx.caminho(), Path.home()):
        assert _config_de_mentira in caminho.parents, caminho


@pytest.mark.usefixtures("_config_de_mentira")
def test_a_exclusao_nunca_toca_na_lista_do_steam_input() -> None:
    slo.add_appid_to_steam_input_allowlist("9967153", nota="manual")
    assert not hasattr(lx, "migrar_a_lista_velha"), (
        "a migração da lista do Steam Input voltou — a migração desligaria a vibração "
        "do FICTICIO03")
    antiga.adicionar("steam_app_9967153", lancador="steam", nome="FICTICIO03")
    assert _nas_listas("9967153")["entrada"] is True
    lx.tirar("steam_app_9967153")
    assert _nas_listas("9967153")["entrada"] is True, (
        "tirar da exclusão apagou a marca que QUEM USA pôs no Steam Input")
    antiga.adicionar(_CHAVE, lancador="steam", nome="Guardiões")
    assert _nas_listas(_APPID)["entrada"] is False


@pytest.mark.usefixtures("_config_de_mentira")
def test_tirar_sai_das_duas() -> None:
    antiga.adicionar(_CHAVE, lancador="steam", nome="Guardiões")
    assert lx.tirar(_CHAVE) == "removido"
    assert _nas_listas(_APPID) == {"entrada": False, "pino": False, "atalho": False}
    assert not lx.contem(_CHAVE)


@pytest.mark.usefixtures("_config_de_mentira")
def test_tirar_nao_apaga_a_escolha_anterior_do_usuario() -> None:
    assert slo.marcar_jogo_sem_wrapper(_APPID, nota="manual") == "adicionado"
    antiga.adicionar(_CHAVE, lancador="steam", nome="Guardiões")
    (entrada,) = lx.ler()
    assert "atalho" not in entrada.escritas
    lx.tirar(_CHAVE)
    assert _nas_listas(_APPID)["atalho"] is True, (
        "o «Tirar» apagou uma escolha que quem usa tinha feito antes da exclusão")
    assert _nas_listas(_APPID)["pino"] is False


@pytest.fixture
def _steam_fechada(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(proton_pin, "steam_running", lambda: False)
    monkeypatch.setattr(proton_pin, "steam_game_running", lambda: False)


def _pinar(tmp_path: Path, jogos: list[str]) -> tuple[Path, Path]:
    vdf = tmp_path / "config.vdf"
    vdf.write_text(_config_vdf({"9924912": "proton_11"}), encoding="utf-8")
    estado = tmp_path / "estado" / "proton-pin-lock.json"
    r = proton_pin.lock_games_to_pinned_proton(
        tool_name=PIN_NAME, appids=jogos, config_vdf=vdf, state_path=estado)
    assert r["status"] == "locked", r
    return vdf, estado


@pytest.mark.usefixtures("_config_de_mentira")
def test_destravar_um_jogo_devolve_so_ele(tmp_path: Path, _steam_fechada: None) -> None:
    vdf, estado = _pinar(tmp_path, ["9931993", "9939437"])
    r = proton_pin.destravar_um_jogo("9931993", config_vdf=vdf, state_path=estado)
    assert r["status"] == "destravado" and r["reverted"] == 1, r
    mapa = proton_pin.extract_compat_tool_mapping(vdf.read_text(encoding="utf-8"))
    assert "9931993" not in mapa, "o jogo excluído continua pinado"
    assert mapa.get("9939437") == PIN_NAME, "o OUTRO jogo perdeu o pino"
    registro = json.loads(estado.read_text(encoding="utf-8"))
    assert "9931993" not in registro["changes"]
    assert "9939437" in registro["changes"], "o registro do outro jogo sumiu"


@pytest.mark.usefixtures("_config_de_mentira")
def test_destravar_nao_desfaz_o_proton_que_o_usuario_trocou(
        tmp_path: Path, _steam_fechada: None) -> None:
    vdf, estado = _pinar(tmp_path, ["9931993"])
    texto = vdf.read_text(encoding="utf-8")
    vdf.write_text(texto.replace(f'"{PIN_NAME}"', '"proton_9"', 2), encoding="utf-8")
    trocado = proton_pin.extract_compat_tool_mapping(vdf.read_text(encoding="utf-8"))
    assert trocado.get("9931993") == "proton_9"
    r = proton_pin.destravar_um_jogo("9931993", config_vdf=vdf, state_path=estado)
    assert r["status"] == "destravado" and r["reverted"] == 0, r
    assert proton_pin.extract_compat_tool_mapping(
        vdf.read_text(encoding="utf-8")).get("9931993") == "proton_9"
    assert "9931993" not in json.loads(estado.read_text(encoding="utf-8"))["changes"]


@pytest.mark.usefixtures("_config_de_mentira")
def test_destravar_com_a_steam_aberta_nao_toca_em_nada(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch, _steam_fechada: None) -> None:
    vdf, estado = _pinar(tmp_path, ["9931993"])
    antes = vdf.read_text(encoding="utf-8"), estado.read_text(encoding="utf-8")
    monkeypatch.setattr(proton_pin, "steam_running", lambda: True)
    r = proton_pin.destravar_um_jogo("9931993", config_vdf=vdf, state_path=estado)
    assert r["status"] == "recusado", r
    assert (vdf.read_text(encoding="utf-8"), estado.read_text(encoding="utf-8")) == antes


@pytest.mark.usefixtures("_config_de_mentira")
def test_destravar_o_que_nao_e_nosso_e_noop(tmp_path: Path, _steam_fechada: None) -> None:
    vdf, estado = _pinar(tmp_path, ["9931993"])
    antes = vdf.read_text(encoding="utf-8")
    r = proton_pin.destravar_um_jogo("424242", config_vdf=vdf, state_path=estado)
    assert (r["status"], r["reason"]) == ("noop", "nao_era_nosso")
    assert vdf.read_text(encoding="utf-8") == antes


_DO_USUARIO = "VKD3D_CONFIG=no_upload_hvv %command%"


@pytest.fixture
def _steam_fechada_no_atalho(monkeypatch: pytest.MonkeyPatch) -> None:
    for modulo in (slo, sw):
        monkeypatch.setattr(modulo, "steam_running", lambda: False)
        monkeypatch.setattr(modulo, "steam_game_running", lambda: False)


def _biblioteca_l18(tmp_path: Path) -> Path:
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text(_vdf_l20({
        "9931993": slo.migrate_value(_DO_USUARIO),
        "9939437": slo.WRAPPER_LAUNCH,
    }), encoding="utf-8")
    return vdf


@pytest.mark.usefixtures("_config_de_mentira")
def test_tirar_o_atalho_tira_so_o_jogo_pedido(
        tmp_path: Path, _steam_fechada_no_atalho: None) -> None:
    vdf = _biblioteca_l18(tmp_path)
    r = slo.tirar_o_atalho_dos_jogos(["9931993"], vdfs=[vdf])
    apps = slo.read_apps_by_appid(vdf.read_text(encoding="utf-8"))
    assert [i["appid"] for i in r["removed"]] == ["9931993"], r
    assert apps["9931993"] == _DO_USUARIO, "a linha do usuário não sobreviveu"
    assert slo.WRAPPER_PREFIX in (apps["9939437"] or ""), "o OUTRO jogo perdeu o atalho"


@pytest.mark.usefixtures("_config_de_mentira")
def test_tirar_o_atalho_com_a_steam_aberta_nao_toca(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        _steam_fechada_no_atalho: None) -> None:
    vdf = _biblioteca_l18(tmp_path)
    antes = vdf.read_text(encoding="utf-8")
    monkeypatch.setattr(slo, "steam_running", lambda: True)
    r = slo.tirar_o_atalho_dos_jogos(["9931993"], vdfs=[vdf])
    assert [e["reason"] for e in r["errors"]] == ["steam_aberta"], r
    assert vdf.read_text(encoding="utf-8") == antes


@pytest.mark.usefixtures("_config_de_mentira")
def test_o_vigia_tira_o_atalho_de_quem_esta_na_lista(
        tmp_path: Path, _steam_fechada_no_atalho: None) -> None:
    vdf = _biblioteca_l18(tmp_path)
    assert slo.marcar_jogo_sem_wrapper("9931993") == "adicionado"
    status, censo, resultado = sw.reparar_ou_adiar(
        vdfs=[vdf], registro=tmp_path / "visto.json")
    assert status == sw.REPARO_FEITO, (status, censo)
    assert resultado is not None
    assert [i["appid"] for i in resultado["removed"]] == ["9931993"]
    apps = slo.read_apps_by_appid(vdf.read_text(encoding="utf-8"))
    assert apps["9931993"] == _DO_USUARIO
    assert slo.WRAPPER_PREFIX in (apps["9939437"] or "")


@pytest.mark.usefixtures("_config_de_mentira")
def test_o_vigia_nao_repoe_o_atalho_de_quem_esta_na_lista(
        tmp_path: Path, _steam_fechada_no_atalho: None) -> None:
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text(_vdf_l20({"9931993": _DO_USUARIO}), encoding="utf-8")
    slo.marcar_jogo_sem_wrapper("9931993")
    status, _, _ = sw.reparar_ou_adiar(vdfs=[vdf], registro=tmp_path / "visto.json")
    assert status == sw.REPARO_NADA
    assert slo.read_apps_by_appid(vdf.read_text(encoding="utf-8"))["9931993"] == _DO_USUARIO


@pytest.fixture
def _steam_do_teste(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        _steam_fechada: None, _steam_fechada_no_atalho: None) -> tuple[Path, Path, Path]:
    config_vdf, estado = _pinar(tmp_path, ["9931993", "9939437"])
    biblioteca = _biblioteca_l18(tmp_path)
    monkeypatch.setattr(proton_pin, "default_config_vdf", lambda home=None: config_vdf)
    monkeypatch.setattr(proton_pin, "default_lock_state_path", lambda home=None: estado)
    monkeypatch.setattr(slo, "discover_vdfs", lambda home=None: [biblioteca])
    return config_vdf, estado, biblioteca


_O_WRAPPER = Path(__file__).resolve().parents[2] / "assets" / "hefesto-launch.sh"


@pytest.fixture
def _runtime_com_daemon(tmp_path: Path) -> Iterator[Path]:
    base = tmp_path / "rt"
    (base / "hefesto-dualsense4unix").mkdir(parents=True)
    daemon = _FakeDaemon(_socket_path(base))
    try:
        yield base
    finally:
        daemon.stop()


def _lancar_l18(runtime: Path, casa: Path, appid: str, *, com_config: bool = True
            ) -> tuple[subprocess.CompletedProcess[str], Path]:
    estado = casa / "estado"
    _write_env_file(estado, "default.env", ["SDL_JOYSTICK_HIDAPI=0"])
    env = {
        "PATH": _path_sem_game_mode(runtime),
        "XDG_RUNTIME_DIR": str(runtime),
        "XDG_STATE_HOME": str(estado),
        "SteamAppId": appid,
    }
    if com_config:
        env["HOME"] = str(casa / "casa-vazia")
        env["XDG_CONFIG_HOME"] = str(casa)
    r = subprocess.run(["sh", str(_O_WRAPPER), "sh", "-c", _PROBE], env=env,
                       capture_output=True, text=True, timeout=15, check=False)
    return r, estado / "hefesto-dualsense4unix" / "launch_env" / "last_run"


@pytest.mark.usefixtures("_config_de_mentira")
def test_o_jogo_excluido_abre_sem_nada_do_hefesto(
        tmp_path: Path, _runtime_com_daemon: Path) -> None:
    assert antiga.adicionar("steam_app_9931993", lancador="steam", nome="Wo Long") == "adicionado"
    fora, marca_fora = _lancar_l18(_runtime_com_daemon, tmp_path, "9931993")
    assert fora.returncode == 0, fora.stderr
    assert "HIDAPI=|" in fora.stdout, fora.stdout
    assert not marca_fora.exists(), "o marcador de lançamento do Hefesto foi gravado"

    dentro, marca_dentro = _lancar_l18(_runtime_com_daemon, tmp_path, "9939437")
    assert "HIDAPI=0|" in dentro.stdout, "o controle: sem a lista, as envs chegam"
    assert marca_dentro.exists()


@pytest.mark.usefixtures("_config_de_mentira")
def test_steam_app_1_nao_casa_steam_app_15(
        tmp_path: Path, _runtime_com_daemon: Path) -> None:
    antiga.adicionar("steam_app_9931993", lancador="steam", nome="Wo Long")
    r, _ = _lancar_l18(_runtime_com_daemon, tmp_path, "993199")
    assert "HIDAPI=0|" in r.stdout, r.stdout


@pytest.mark.usefixtures("_config_de_mentira")
def test_sem_home_o_jogo_abre_do_mesmo_jeito(
        tmp_path: Path, _runtime_com_daemon: Path) -> None:
    r, _ = _lancar_l18(_runtime_com_daemon, tmp_path, "9931993", com_config=False)
    assert r.returncode == 0, r.stderr
    assert "IGNORE=" in r.stdout, r.stdout


@pytest.fixture
def _prefixo_curado(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
        _steam_do_teste: tuple[Path, Path, Path]) -> Path:
    compatdata = tmp_path / "steamapps" / "compatdata"
    raiz = compatdata / "9931993"
    (raiz / "pfx").mkdir(parents=True)
    texto = ks.texto_novo(_registro_com_camadas((EPIC, "00000000")),
                          [ks.Controle(pid=0x0CE6, bus=3, dev=28, usec=None)], 1)
    (raiz / "pfx" / "system.reg").write_text(texto, encoding="utf-8")
    monkeypatch.setattr(cv, "pastas_compatdata", lambda home=None: [compatdata])
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "estado-das-camadas"))
    assert cv.curar_um_prefixo(raiz, appid="9931993").desligadas
    assert _nossos_blocos_ks(raiz)
    return raiz


def _nossos_blocos_ks(raiz: Path) -> list[str]:
    texto = (raiz / "pfx" / "system.reg").read_text(encoding="utf-8")
    return [b for b in ks._blocos(texto) if ks.e_bloco_nosso(b)]


@pytest.mark.usefixtures("_config_de_mentira")
def test_o_botao_vulkan_pula_o_jogo_excluido(_prefixo_curado: Path) -> None:
    cv.aplicar_no_prefixo(cv.prefixo_de_jogo(_prefixo_curado, appid="9931993"), religar=True,
                          pela_exclusao=True)
    cv.curar_todos(excluir=["9931993"])
    assert _epic_ligada(_prefixo_curado)
    cv.curar_todos()
    assert not _epic_ligada(_prefixo_curado), "o controle: sem o excluir, o botão cura"


@pytest.mark.usefixtures("_config_de_mentira")
def test_os_appids_da_lista_sao_so_os_de_steam() -> None:
    antiga.adicionar("steam_app_9931993", lancador="steam", nome="Wo Long")
    antiga.adicionar("retroarch", lancador="emulador", nome="RetroArch")
    assert lx.appids() == ["9931993"]


_JANELA_L18 = "steam_app_9931993"


class _NativoCapturado:
    def __init__(self, daemon: Daemon, monkeypatch: pytest.MonkeyPatch) -> None:
        self.chamadas: list[tuple[bool, str]] = []

        def _nativo(enabled: bool, *, reapply: bool = True,
                    restore_stash: bool = False, origin: str = "manual") -> bool:
            self.chamadas.append((enabled, origin))
            daemon._native_mode = enabled
            return enabled

        monkeypatch.setattr(daemon, "set_native_mode", _nativo)


@pytest.fixture
def _daemon_l18(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Daemon:
    casa = tmp_path / "config-do-daemon"
    monkeypatch.setattr(session, "config_dir", lambda ensure=False: casa.mkdir(
        parents=True, exist_ok=True) or casa)
    return Daemon(controller=FakeController(), config=DaemonConfig())


@pytest.mark.usefixtures("_config_de_mentira")
def test_a_janela_excluida_liga_o_modo_nativo(
        _daemon_l18: Daemon, monkeypatch: pytest.MonkeyPatch) -> None:
    nativo = _NativoCapturado(_daemon_l18, monkeypatch)
    _daemon_l18.aplicar_a_exclusao(chave=_JANELA_L18)
    _daemon_l18.aplicar_a_exclusao(chave=_JANELA_L18)
    assert nativo.chamadas == [(True, ORIGEM_EXCLUSAO)], "um pedido por episódio"
    _daemon_l18.reverter_a_exclusao()
    assert nativo.chamadas[-1] == (False, ORIGEM_EXCLUSAO)
    assert _daemon_l18._exclusao_viva is None


@pytest.mark.usefixtures("_config_de_mentira")
def test_o_modo_nativo_do_usuario_nao_e_desligado_pela_exclusao(
        _daemon_l18: Daemon, monkeypatch: pytest.MonkeyPatch) -> None:
    nativo = _NativoCapturado(_daemon_l18, monkeypatch)
    _daemon_l18._native_mode = True
    _daemon_l18.aplicar_a_exclusao(chave=_JANELA_L18)
    _daemon_l18.reverter_a_exclusao()
    assert nativo.chamadas == []
    assert _daemon_l18._native_mode is True


@pytest.mark.usefixtures("_config_de_mentira")
def test_a_posse_da_exclusao_atravessa_o_reinicio(
        _daemon_l18: Daemon, monkeypatch: pytest.MonkeyPatch) -> None:
    _NativoCapturado(_daemon_l18, monkeypatch)
    _daemon_l18.aplicar_a_exclusao(chave=_JANELA_L18)

    renascido = Daemon(controller=FakeController(), config=DaemonConfig())
    nativo = _NativoCapturado(renascido, monkeypatch)
    renascido._carregar_o_modo_nativo()
    assert renascido._native_mode is True
    assert renascido._exclusao_viva is not None
    assert renascido._exclusao_viva.chave == _JANELA_L18
    renascido.reverter_a_exclusao()
    assert nativo.chamadas == [(False, ORIGEM_EXCLUSAO)]


class _EspiaoDaExclusao:
    def __init__(self) -> None:
        self.aplicadas: list[str] = []
        self.revertidas = 0
        self.modo_padrao: list[str] = []

    def aplicar(self, *, chave: str) -> str:
        self.aplicadas.append(chave)
        return "aplicado"

    def reverter(self) -> str:
        self.revertidas += 1
        return "aplicado"

    def modo_jogo_padrao(self, *, wm_class: str = "") -> str:
        self.modo_padrao.append(wm_class)
        return "aplicado"


def _o_autoswitch(espiao: _EspiaoDaExclusao) -> AutoSwitcher:
    controle = FakeController()
    controle.connect()
    store = StateStore()
    return AutoSwitcher(
        manager=ProfileManager(controller=controle, store=store),
        window_reader=lambda: {},
        store=store,
        modo_jogo_padrao_applier=espiao.modo_jogo_padrao,
        modo_jogo_padrao_reverter=lambda **_: "aplicado",
        exclusao_applier=espiao.aplicar,
        exclusao_reverter=espiao.reverter,
        exclusao_reader=lx.contem,
    )


@pytest.mark.usefixtures("_config_de_mentira")
def test_a_janela_excluida_nao_pede_perfil_nem_modo_jogo(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loader_module, "profiles_dir", lambda ensure=False: tmp_path)
    antiga.adicionar(_JANELA_L18, lancador="steam", nome="Wo Long")
    espiao = _EspiaoDaExclusao()
    sw = _o_autoswitch(espiao)
    for t in (0.0, 0.6, 60.0):
        sw._tick({"wm_class": _JANELA_L18, "wm_name": "Wo Long"}, t)
    assert espiao.aplicadas == [_JANELA_L18] * 3
    assert espiao.modo_padrao == []
    assert sw._current_profile is None

    sw._tick({"wm_class": "firefox", "wm_name": "Mozilla"}, 61.0)
    assert espiao.revertidas == 1


@pytest.mark.usefixtures("_config_de_mentira")
def test_fora_da_lista_nada_muda(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loader_module, "profiles_dir", lambda ensure=False: tmp_path)
    espiao = _EspiaoDaExclusao()
    sw = _o_autoswitch(espiao)
    sw._tick({"wm_class": _JANELA_L18, "wm_name": "Wo Long"}, 0.0)
    sw._tick({"wm_class": "firefox"}, 1.0)
    assert espiao.aplicadas == [] and espiao.revertidas == 0


@pytest.mark.usefixtures("_config_de_mentira")
def test_a_subida_liga_os_tres_fios(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import autoswitch as sub
    from hefesto_dualsense4unix.profiles import autoswitch as perfis
    from hefesto_dualsense4unix.profiles import manager as gerente

    capturado: dict[str, object] = {}

    class _Captura:
        def __init__(self, **kwargs: object) -> None:
            capturado.update(kwargs)

        def disabled(self) -> bool:
            return True

    monkeypatch.setattr(sub, "_ensure_display_env", lambda: None)
    monkeypatch.setattr(sub, "_build_diag_window_reader", lambda store: lambda: {})
    monkeypatch.setattr(perfis, "AutoSwitcher", _Captura)
    monkeypatch.setattr(gerente, "gerente_do_daemon", lambda *a, **k: object())
    daemon = SimpleNamespace(
        store=StateStore(),
        aplicar_a_exclusao=lambda **_: "aplicado",
        reverter_a_exclusao=lambda: "aplicado",
    )
    asyncio.run(sub.start_autoswitch(daemon))  # type: ignore[arg-type]
    assert capturado["exclusao_applier"] is daemon.aplicar_a_exclusao
    assert capturado["exclusao_reverter"] is daemon.reverter_a_exclusao
    assert capturado["exclusao_reader"] is lx.contem


@pytest.fixture()
def _aba07(monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple]:
    from hefesto_dualsense4unix.interface import desenho_dos_lancadores as desenho
    from hefesto_dualsense4unix.interface.pacotes import a07_lancadores as a07

    monkeypatch.setattr(a07.VIGIA, "agora", lambda: None)
    monkeypatch.setattr(a07.VIGIA, "ler", lambda: None)
    monkeypatch.setattr(a07.VIGIA, "esquecer", lambda: None)
    a07._ESCOLHA.limpar()
    yield desenho, a07
    a07._ESCOLHA.limpar()


def _o_dia_bom(desenho) -> object:
    achados = tuple((item.chave, f"/opt/{item.chave}") for item in desenho.EMBUTIDOS
                    if item.chave != desenho.STEAM)
    return desenho.Leitura(com_wrapper=("9900620", "9900440"), instalados=2,
                           onde_estao=achados)


def _o_dia_do_reparo(desenho) -> object:
    achados = tuple((item.chave, f"/opt/{item.chave}") for item in desenho.EMBUTIDOS
                    if item.chave != desenho.STEAM)
    return desenho.Leitura(com_wrapper=("9900620",), instalados=2,
                           reparaveis=(("9900440", "Um jogo", "nunca recebeu o atalho"),),
                           onde_estao=achados)


@pytest.mark.usefixtures("_config_de_mentira")
@pytest.mark.parametrize("dia", ["bom", "reparo"])
def test_os_cartoes_localizados_tem_a_mesma_fileira(_aba07, dia: str) -> None:
    desenho, _a07 = _aba07
    lida = _o_dia_bom(desenho) if dia == "bom" else _o_dia_do_reparo(desenho)
    cartoes = desenho.cartoes(lida)
    assert len(cartoes) >= 3, [c.chave for c in cartoes]
    for lanc in cartoes:
        esperado = [a.rotulo for a in desenho.fileira_comum(lanc.chave)]
        rotulos = [a.rotulo for a in lanc.acoes]
        assert rotulos[:len(esperado)] == esperado, (lanc.chave, rotulos)


@pytest.mark.usefixtures("_config_de_mentira")
def test_nenhum_botao_do_cartao_nasce_sem_gesto(_aba07) -> None:
    desenho, _a07 = _aba07
    for lanc in desenho.cartoes(_o_dia_bom(desenho)):
        mortos = [a.rotulo for a in lanc.acoes if not a.gesto]
        assert not mortos, (lanc.chave, mortos)


def _retroarch_da_extensao(monkeypatch: pytest.MonkeyPatch, a07) -> None:
    item = a07.desenho.SemCenso("retroarch", "RetroArch", ("org.libretro.RetroArch",),
                                ("retroarch",), janelas=("com.libretro.RetroArch",),
                                modificacao="retroarch")
    monkeypatch.setattr(a07, "_declarados", lambda: (item,))


@pytest.mark.usefixtures("_config_de_mentira")
def test_o_emulador_nao_promete_exclusao_por_rom(_aba07, monkeypatch) -> None:
    _desenho, a07 = _aba07
    _retroarch_da_extensao(monkeypatch, a07)
    jogos, janelas, emulador = a07._jogos_para_escolher("retroarch", "RetroArch", None)
    assert emulador and len(jogos) == 1
    assert jogos[0].chave == "emulador:retroarch"
    assert "com.libretro.RetroArch" in janelas[jogos[0].chave]


@pytest.mark.usefixtures("_config_de_mentira")
def test_a_exclusao_do_emulador_casa_pela_janela_medida(_aba07, monkeypatch) -> None:
    _desenho, a07 = _aba07
    _retroarch_da_extensao(monkeypatch, a07)
    jogos, janelas, _ = a07._jogos_para_escolher("retroarch", "RetroArch", None)
    antiga.adicionar(jogos[0].chave, lancador="retroarch", nome=jogos[0].nome,
                     janelas=janelas[jogos[0].chave])
    assert lx.contem("com.libretro.RetroArch")
    assert lx.contem("COM.LIBRETRO.RETROARCH")
    assert not lx.contem("steam_app_9931993")


class _Ctx:
    state: dict | None = None


def _escolher(monkeypatch: pytest.MonkeyPatch, a07, modo: str) -> None:
    monkeypatch.setattr(
        a07, "_jogos_para_escolher",
        lambda lancador, nome, state: (
            [a07.desenho.JogoParaEscolher(chave=_JANELA_L18, nome="Wo Long")], {}, False))
    a07._abrir_a_escolha(modo, a07.desenho.STEAM, None)


@pytest.mark.usefixtures("_config_de_mentira")
def test_criar_perfil_passa_pelo_gravador_da_aba_perfis(
        _aba07, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.interface.pacotes import a10_perfis

    desenho, a07 = _aba07
    pedidos: list[tuple] = []
    monkeypatch.setattr(a10_perfis, "criar_para_o_jogo",
                        lambda ctx, p, *, classes, nome_do_jogo:
                        pedidos.append((classes, nome_do_jogo)) or "ok")
    monkeypatch.setattr(a07, "_perfis_que_casam", lambda: (set(), set()))
    _escolher(monkeypatch, a07, desenho.CRIAR_PERFIL)
    a07.criar_perfil_do_jogo(_Ctx(), {"v": _JANELA_L18}, None)
    assert pedidos == [((_JANELA_L18,), "Wo Long")]


_APP_DO_HEROIC = "63a665088eb1480298f1e57943b225d8"


_NOSSOS_NO_HEROIC = (("PROTON_DISABLE_HIDRAW", "0x054c/0x0ce6"),
           ("SDL_GAMECONTROLLER_IGNORE_DEVICES", "0x054c/0x0ce6"))


_DO_USUARIO_NO_HEROIC = (("MANGOHUD", "1"),)


def _chaves_do_jogo(arquivo: Path) -> list[str]:
    jogo = json.loads(arquivo.read_text(encoding="utf-8"))[_APP_DO_HEROIC]
    return [e["key"] for e in jogo["enviromentOptions"]]


def _heroic_de_mentira(*, com_copia: bool) -> tuple[Path, Path]:
    casa = Path.home() / ".var/app/com.heroicgameslauncher.hgl/config/heroic"
    (casa / "store_cache").mkdir(parents=True)
    globais = _lista(_NOSSOS_NO_HEROIC + _DO_USUARIO_NO_HEROIC)
    (casa / "config.json").write_text(json.dumps(
        {"defaultSettings": {"enviromentOptions": globais}}), encoding="utf-8")
    (casa / "store_cache" / "umu.json").write_text(
        json.dumps({f"legendary_{_APP_DO_HEROIC}": "umu-9921777"}), encoding="utf-8")
    (casa / "store_cache" / "legendary_library.json").write_text(json.dumps(
        {"library": [{"app_name": _APP_DO_HEROIC, "title": "Guardiões", "is_installed": True,
                      "install": {"executable": "retail/gotg.exe"}}]}), encoding="utf-8")
    plantar_o_registro(casa, [_APP_DO_HEROIC])
    prefixo = Path.home() / "Games/Heroic/Prefixes/Guardioes"
    copia = casa / "GamesConfig" / f"{_APP_DO_HEROIC}.json"
    if com_copia:
        copia.parent.mkdir(parents=True)
        copia.write_text(json.dumps(
            {_APP_DO_HEROIC: {"enviromentOptions": _lista(
                _NOSSOS_NO_HEROIC + _DO_USUARIO_NO_HEROIC),
                              "winePrefix": str(prefixo)},
             "version": "v0", "explicit": True}, indent=2), encoding="utf-8")
    return casa, copia


@pytest.mark.usefixtures("_config_de_mentira")
def test_o_jogo_sem_copia_ganha_a_lista_propria_e_a_volta_a_apaga() -> None:
    _casa, copia = _heroic_de_mentira(com_copia=False)
    assert antiga.adicionar(_CHAVE, lancador="heroic", nome="Guardiões") == "adicionado"
    assert _chaves_do_jogo(copia) == ["MANGOHUD"]
    assert lx.tirar(_CHAVE) == "removido"
    assert not copia.exists(), "a cópia que nasceu da exclusão ficou depois do «Tirar»"


@pytest.mark.usefixtures("_config_de_mentira")
def test_tirar_devolve_a_copia_byte_a_byte() -> None:
    _casa, copia = _heroic_de_mentira(com_copia=True)
    antes = json.loads(copia.read_text(encoding="utf-8"))
    antiga.adicionar(_CHAVE, lancador="heroic", nome="Guardiões")
    assert lx.tirar(_CHAVE) == "removido"
    assert json.loads(copia.read_text(encoding="utf-8")) == antes


@pytest.mark.usefixtures("_config_de_mentira")
def test_a_volta_nao_passa_por_cima_do_que_o_usuario_mudou() -> None:
    _casa, copia = _heroic_de_mentira(com_copia=True)
    antiga.adicionar(_CHAVE, lancador="heroic", nome="Guardiões")
    raiz = json.loads(copia.read_text(encoding="utf-8"))
    raiz[_APP_DO_HEROIC]["enviromentOptions"] = _lista((("MANGOHUD", "0"),))
    copia.write_text(json.dumps(raiz), encoding="utf-8")
    lx.tirar(_CHAVE)
    pares = {(e["key"], e["value"]) for e in
             json.loads(copia.read_text(encoding="utf-8"))[_APP_DO_HEROIC]["enviromentOptions"]}
    assert pares == {("MANGOHUD", "0"), *_NOSSOS_NO_HEROIC}


@pytest.mark.usefixtures("_config_de_mentira")
def test_a_carona_mantem_a_copia_do_excluido_limpa(tmp_path: Path) -> None:
    casa, copia = _heroic_de_mentira(com_copia=True)
    antiga.adicionar(_CHAVE, lancador="heroic", nome="Guardiões")
    raiz = json.loads(copia.read_text(encoding="utf-8"))
    raiz[_APP_DO_HEROIC]["enviromentOptions"] = _lista(_NOSSOS_NO_HEROIC + _DO_USUARIO_NO_HEROIC)
    copia.write_text(json.dumps(raiz), encoding="utf-8")
    amb = tmp_path / "launch_env"
    amb.mkdir()
    (amb / "default.env").write_text("SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6\n")
    cpe.curar_todas_as_estradas(lar=Path.home(), pasta_do_ambiente=amb,
                                raiz_sistema=tmp_path / "sistema")
    assert _chaves_do_jogo(copia) == ["MANGOHUD"]
    globais = [e["key"] for e in json.loads((casa / "config.json").read_text(
        encoding="utf-8"))["defaultSettings"]["enviromentOptions"]]
    assert "SDL_GAMECONTROLLER_IGNORE_DEVICES" in globais, (
        "o controle: a lista global dos outros jogos continua com o Hefesto")


def _caixa_do_retroarch(tmp_path: Path) -> Path:
    ativo = Path.home() / ".local/share/flatpak/app/org.libretro.RetroArch/current/active"
    ativo.mkdir(parents=True)
    (ativo / "metadata").write_text("[Application]\nname=org.libretro.RetroArch\n")
    override = Path.home() / ".local/share/flatpak/overrides/org.libretro.RetroArch"
    override.parent.mkdir(parents=True)
    override.write_text("[Environment]\nSDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6\n")
    amb = Path.home() / ".local/state/hefesto-dualsense4unix/launch_env"
    amb.mkdir(parents=True)
    (amb / "default.env").write_text("SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6\n")
    return override


_JANELAS_DO_RETROARCH = ("org.libretro.RetroArch", "retroarch", "com.libretro.RetroArch")


@pytest.mark.usefixtures("_config_de_mentira")
def test_a_carona_nao_repoe_o_ambiente_na_caixa_excluida(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from tests.unit.as_caixas_das_extensoes import ligar

    ligar(monkeypatch)
    override = _caixa_do_retroarch(tmp_path)
    antiga.adicionar("emulador:retroarch", lancador="retroarch",
                     nome="RetroArch — todos os jogos", janelas=_JANELAS_DO_RETROARCH)
    escritos = cpe.curar_todas_as_estradas(lar=Path.home(), raiz_sistema=tmp_path / "sistema")
    assert "retroarch" not in escritos
    assert "IGNORE" not in (override.read_text() if override.exists() else "")
    assert lx.tirar("emulador:retroarch") == "removido"
    assert "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6" in override.read_text(), (
        "fora da lista, a caixa não recebeu o ambiente de volta")


@pytest.mark.usefixtures("_config_de_mentira")
def test_o_device_ks_nao_volta_ao_prefixo_do_jogo_excluido(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.daemon import launch_env

    _heroic_de_mentira(com_copia=True)
    prefixo = Path.home() / "Games/Heroic/Prefixes/Guardioes"
    (prefixo / "pfx").mkdir(parents=True)
    (prefixo / "pfx" / "system.reg").write_text("WINE REGISTRY Version 2\n\n", encoding="utf-8")
    monkeypatch.setattr(cv, "prefixos_dos_lancadores", lambda *a, **k: [prefixo])
    monkeypatch.setattr(ks, "controles_do_registro",
                        lambda *a, **k: [ks.Controle(pid=0x0CE6, bus=1, dev=7, usec=42)])
    antiga.adicionar(_CHAVE, lancador="heroic", nome="Guardiões")
    assert launch_env._device_ks_nos_lancadores()["prefixos"] == 0
    assert "HEFESTOKS" not in (prefixo / "pfx" / "system.reg").read_text(encoding="utf-8")
    lx.tirar(_CHAVE)
    assert launch_env._device_ks_nos_lancadores()["escritos"] == 1, (
        "o controle: fora da lista, o prefixo volta a receber o device")


APPID_L19 = 9931993


def _marker_l19(tmp_path: Path, *, appid: int = APPID_L19, epoch: int = 1000) -> Path:
    (tmp_path / "last_run").write_text(
        f"appid={appid}\nepoch={epoch}\npid=1\n", encoding="utf-8"
    )
    return tmp_path


def _perfil_l19(
    mode: ProfileModeConfig | None, *, ponte: PonteConfirmada | None = None
) -> Profile:
    return Profile(
        name="ficticio07",
        match=MatchCriteria(window_class=[f"steam_app_{APPID_L19}"]),
        priority=80,
        mode=mode,
        ponte=ponte,
    )


class _DaemonFalso:
    def __init__(self, flavor: str = "dualsense") -> None:
        self.aplicados: list[tuple[Any, Any, str]] = []
        self.config = SimpleNamespace(
            gamepad_emulation_enabled=True, gamepad_flavor=flavor
        )
        self._gamepad_device = SimpleNamespace(backend="uhid")
        self._coop_manager = None
        self.controller = SimpleNamespace()

    def is_native_mode(self) -> bool:
        return False

    def apply_profile_mode(
        self, mode: Any, *, profile: Any = None, origin: str = "autoswitch"
    ) -> str:
        self.aplicados.append((mode, profile, origin))
        if getattr(mode, "kind", None) == "gamepad":
            self.config.gamepad_flavor = mode.gamepad_flavor
        return "aplicado"


@pytest.fixture
def env_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(le, "launch_env_dir", lambda ensure=False: tmp_path)
    monkeypatch.setattr(le, "materialize_launch_env", lambda daemon: None)
    monkeypatch.setattr(le, "steam_input_appids", lambda path=None: set())
    return tmp_path


class TestOCarimboPreencheOSilencioDoPerfil:
    def test_perfil_sem_modo_arma_a_ponte_carimbada(
        self, env_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _marker_l19(env_dir)
        perfil = _perfil_l19(
            None, ponte=PonteConfirmada(kind="gamepad", gamepad_flavor="xbox")
        )
        monkeypatch.setattr(le, "_steam_profiles", lambda d: [(APPID_L19, perfil)])
        daemon = _DaemonFalso()

        resultado = le.arm_launch_profile(daemon, base_dir=env_dir, now=1001.0)

        assert resultado is not None
        assert resultado["armado"] is True
        assert resultado["ponte_do_carimbo"] is True
        assert resultado["ponte"] == "gamepad/xbox"
        assert len(daemon.aplicados) == 1
        mode, _perfil_arg, origem = daemon.aplicados[0]
        assert mode.kind == "gamepad" and mode.gamepad_flavor == "xbox"
        assert origem == "launch", "o arming do carimbo não fura o lock (R-03)"

    def test_ponte_nativa_carimbada_arma_o_modo_nativo(
        self, env_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _marker_l19(env_dir)
        perfil = _perfil_l19(None, ponte=PonteConfirmada(kind="native"))
        monkeypatch.setattr(le, "_steam_profiles", lambda d: [(APPID_L19, perfil)])
        daemon = _DaemonFalso()

        le.arm_launch_profile(daemon, base_dir=env_dir, now=1001.0)

        assert daemon.aplicados[0][0].kind == "native"

    def test_sem_carimbo_e_sem_modo_a_escada_arma_o_primeiro_degrau(
        self, env_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _marker_l19(env_dir)
        monkeypatch.setattr(le, "_steam_profiles", lambda d: [(APPID_L19, _perfil_l19(None))])
        daemon = _DaemonFalso(flavor="xbox")

        resultado = le.arm_launch_profile(daemon, base_dir=env_dir, now=1001.0)

        assert resultado is not None
        assert resultado["armado"] is True
        assert resultado["ponte_da_escada"] is True
        assert resultado["ponte"] == "gamepad/dualsense", "o primeiro degrau"
        assert resultado["ponte_confirmada"] is None, "o lançamento não carimba"
        mode, _perfil_arg, origem = daemon.aplicados[0]
        assert mode.kind == "gamepad" and mode.gamepad_flavor == "dualsense"
        assert origem == "launch", "a escada não fura o lock manual (R-03)"


class TestOPerfilManda:
    def test_carimbo_discordando_nao_troca_a_mascara_do_usuario(
        self, env_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _marker_l19(env_dir)
        perfil = _perfil_l19(
            ProfileModeConfig(kind="gamepad", gamepad_flavor="dualsense"),
            ponte=PonteConfirmada(kind="gamepad", gamepad_flavor="xbox"),
        )
        monkeypatch.setattr(le, "_steam_profiles", lambda d: [(APPID_L19, perfil)])
        daemon = _DaemonFalso(flavor="xbox")

        resultado = le.arm_launch_profile(daemon, base_dir=env_dir, now=1001.0)

        assert resultado is not None
        assert resultado["ponte_do_carimbo"] is False
        assert daemon.aplicados[0][0].gamepad_flavor == "dualsense"
        assert resultado["ponte"] == "gamepad/dualsense"
        assert resultado["ponte_confirmada"] == "gamepad/xbox"


class TestRelatarNaoEConfirmar:
    def test_o_lancamento_relata_a_ponte_entregue_sem_carimbar(
        self, env_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _marker_l19(env_dir)
        perfil = _perfil_l19(ProfileModeConfig(kind="gamepad", gamepad_flavor="dualsense"))
        monkeypatch.setattr(le, "_steam_profiles", lambda d: [(APPID_L19, perfil)])

        resultado = le.arm_launch_profile(
            _DaemonFalso(), base_dir=env_dir, now=1001.0
        )

        assert resultado is not None
        assert resultado["ponte"] == "gamepad/dualsense"
        assert resultado["ponte_confirmada"] is None, (
            "gravar 'funciona' sobre algo que ninguém confirmou é a mentira "
            "que o balde `sem_impedimento_conhecido` existe para não contar"
        )
        assert perfil.ponte is None, "o arming NÃO carimba: quem carimba é o gesto"
        assert (
            pe.proximo_degrau(ponte_atual=pe.ESCADA[0].ponte) is pe.ESCADA[1]
        )

    def test_mascara_recusada_pelo_gate_nao_vira_ponte_entregue(
        self, env_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _marker_l19(env_dir)
        perfil = _perfil_l19(ProfileModeConfig(kind="gamepad", gamepad_flavor="dualsense"))
        monkeypatch.setattr(le, "_steam_profiles", lambda d: [(APPID_L19, perfil)])

        class _DaemonQueRecusa(_DaemonFalso):
            def apply_profile_mode(
                self, mode: Any, *, profile: Any = None, origin: str = "autoswitch"
            ) -> str:
                self.aplicados.append((mode, profile, origin))
                return "bloqueado_por_jogo"

        resultado = le.arm_launch_profile(
            _DaemonQueRecusa(flavor="xbox"), base_dir=env_dir, now=1001.0
        )

        assert resultado is not None and resultado["convergiu"] is False
        assert resultado["ponte"] is None

    def test_o_appid_da_allowlist_nao_relata_ponte_pela_mascara(
        self, env_dir: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _marker_l19(env_dir)
        monkeypatch.setattr(le, "steam_input_appids", lambda path=None: {APPID_L19})
        perfil = _perfil_l19(ProfileModeConfig(kind="gamepad", gamepad_flavor="dualsense"))
        monkeypatch.setattr(le, "_steam_profiles", lambda d: [(APPID_L19, perfil)])

        resultado = le.arm_launch_profile(_DaemonFalso(), base_dir=env_dir, now=1001.0)

        assert resultado is not None
        assert resultado["motivo"] == "allowlist_steam_input"
        assert "ponte" not in resultado


_TAB = "\t"


FICTICIO03 = "9967153"


LINHA_FICTICIO03 = "VKD3D_CONFIG=no_upload_hvv %command%"


LINHA_ESTENDIDA = (
    "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6,0x057e/0x2009 %command%"
)


LINHA_FORA_DO_ALCANCE = (
    'SDL_GAMECONTROLLER_IGNORE_DEVICES="0x054c/0x0ce6,0x057e/0x2009" %command%'
)


def _vdf_l20(apps: dict[str, str | None]) -> str:
    blocos = []
    for appid, valor in apps.items():
        linha = (
            f'{_TAB * 6}"LaunchOptions"{_TAB * 2}"{slo._vdf_escape(valor)}"\n'
            if valor is not None
            else ""
        )
        blocos.append(
            f'{_TAB * 5}"{appid}"\n{_TAB * 5}{{\n'
            f"{linha}"
            f'{_TAB * 6}"playtime"{_TAB * 2}"42"\n'
            f"{_TAB * 5}}}\n"
        )
    return (
        '"UserLocalConfigStore"\n{\n'
        f'{_TAB}"Software"\n{_TAB}{{\n'
        f'{_TAB * 2}"Valve"\n{_TAB * 2}{{\n'
        f'{_TAB * 3}"Steam"\n{_TAB * 3}{{\n'
        f'{_TAB * 4}"apps"\n{_TAB * 4}{{\n'
        f"{''.join(blocos)}"
        f"{_TAB * 4}}}\n{_TAB * 3}}}\n{_TAB * 2}}}\n{_TAB}}}\n}}\n"
    )


def _escrever(tmp_path: Path, apps: dict[str, str | None]) -> Path:
    alvo = tmp_path / "localconfig.vdf"
    alvo.write_text(_vdf_l20(apps), encoding="utf-8")
    return alvo


def _registro_l20(tmp_path: Path, appids: list[str]) -> Path:
    alvo = tmp_path / "wrapper-visto.json"
    alvo.write_text(
        json.dumps({"schema": 1, "appids": {a: "1786000000" for a in appids}}),
        encoding="utf-8",
    )
    return alvo


@pytest.fixture
def steam_fechada(monkeypatch):
    for mod in (sw, slo):
        monkeypatch.setattr(mod, "steam_running", lambda: False)
        monkeypatch.setattr(mod, "steam_game_running", lambda: False)


@pytest.fixture
def optout_isolado(monkeypatch, tmp_path):
    alvo = tmp_path / "jogos_sem_wrapper.txt"
    monkeypatch.setattr(slo, "sem_wrapper_path", lambda *a, **k: alvo)


@pytest.fixture
def sem_nome_de_jogo(monkeypatch):
    monkeypatch.setattr(sw, "rotulo_do_jogo", lambda a, home=None: f"appid {a}")


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_censo_separa_o_que_perdeu_do_que_nunca_teve(tmp_path: Path, steam_fechada):
    vdf = _escrever(
        tmp_path,
        {
            "111": slo.WRAPPER_LAUNCH,
            "222": f"{slo.WRAPPER_PREFIX} MANGOHUD=1 %command%",
            FICTICIO03: LINHA_FICTICIO03,
            "444": None,
        },
    )
    censo = sw.censo_do_wrapper(
        vdfs=[vdf], registro=_registro_l20(tmp_path, ["111", "222", FICTICIO03])
    )

    assert sorted(censo.com_wrapper) == ["111", "222"]
    assert [j.appid for j in censo.regressoes] == [FICTICIO03]
    assert [j.appid for j in censo.novos] == ["444"]
    assert censo.regressoes[0].opcoes == LINHA_FICTICIO03


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_censo_nao_escreve_no_vdf_nem_com_a_steam_aberta(tmp_path: Path, monkeypatch):
    for mod in (sw, slo):
        monkeypatch.setattr(mod, "steam_running", lambda: True)
        monkeypatch.setattr(mod, "steam_game_running", lambda: True)
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    antes = vdf.read_bytes()

    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=_registro_l20(tmp_path, [FICTICIO03]))

    assert vdf.read_bytes() == antes
    assert censo.steam_aberta is True
    assert censo.jogo_aberto is True
    assert [j.appid for j in censo.faltantes] == [FICTICIO03]


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_vdf_pego_no_meio_da_regravacao_nao_vira_alarme(tmp_path: Path, steam_fechada):
    vdf = tmp_path / "localconfig.vdf"
    vdf.write_text('"UserLocalConfigStore"\n{\n}\n', encoding="utf-8")

    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=_registro_l20(tmp_path, ["111"]))

    assert censo.faltantes == []
    assert len(censo.erros) == 1
    assert "regravação" in censo.erros[0]


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_a_lista_estendida_a_mao_entra_no_reparo(tmp_path: Path, steam_fechada):
    vdf = _escrever(tmp_path, {"999": LINHA_ESTENDIDA})

    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=_registro_l20(tmp_path, []))

    assert censo.intocaveis == []
    assert [j.appid for j in censo.reparaveis] == ["999"]
    frase = sw.frase_do_aviso(censo)
    assert "não vou tocar" not in frase
    assert "nunca recebeu" in frase


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_o_que_a_subtracao_nao_alcanca_continua_intocavel(
    tmp_path: Path, steam_fechada
):
    vdf = _escrever(tmp_path, {"999": LINHA_FORA_DO_ALCANCE})

    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=_registro_l20(tmp_path, []))

    assert [j.appid for j in censo.intocaveis] == ["999"]
    assert censo.reparaveis == []
    assert "não vou tocar" in sw.frase_do_aviso(censo)


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_o_reparo_da_lista_estendida_preserva_o_device_do_usuario(
    tmp_path: Path, steam_fechada
):
    vdf = _escrever(tmp_path, {"999": LINHA_ESTENDIDA})

    status, _censo, _res = sw.reparar_ou_adiar(vdfs=[vdf],
                                               registro=_registro_l20(tmp_path, []))

    assert status == sw.REPARO_FEITO, status
    depois = slo.read_launch_options_by_appid(vdf.read_text(encoding="utf-8"))["999"]
    assert depois.startswith(slo.WRAPPER_PREFIX + " ")
    assert "0x057e/0x2009" in depois, "o device que O USUÁRIO escondeu foi jogado fora"
    assert "0x054c/0x0ce6" not in depois


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_o_aviso_nomeia_o_jogo_e_o_sintoma(tmp_path: Path, steam_fechada):
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=_registro_l20(tmp_path, [FICTICIO03]))

    frase = sw.frase_do_aviso(censo)

    assert FICTICIO03 in frase
    assert "perdeu" in frase
    assert "Bluetooth" in frase
    assert "perfil aplicado" in frase


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_com_a_steam_aberta_o_aviso_pede_para_fechar_e_explica(
    tmp_path: Path, monkeypatch
):
    monkeypatch.setattr(sw, "steam_running", lambda: True)
    monkeypatch.setattr(sw, "steam_game_running", lambda: False)
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=_registro_l20(tmp_path, [FICTICIO03]))

    frase = sw.frase_do_aviso(censo)

    assert "Steam FECHADA" in frase
    assert "regrava o arquivo" in frase


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_sem_faltante_nao_ha_frase(tmp_path: Path, steam_fechada):
    vdf = _escrever(tmp_path, {"111": slo.WRAPPER_LAUNCH})

    assert sw.frase_do_aviso(sw.censo_do_wrapper(vdfs=[vdf], registro=tmp_path / "r.json")) == ""


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_o_reparo_repoe_o_wrapper_preservando_o_vkd3d(tmp_path: Path, steam_fechada):
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03, "111": slo.WRAPPER_LAUNCH})
    registro = _registro_l20(tmp_path, [FICTICIO03, "111"])

    status, _, _ = sw.reparar_ou_adiar(vdfs=[vdf], registro=registro)

    assert status == sw.REPARO_FEITO
    nova = slo.read_launch_options_by_appid(vdf.read_text(encoding="utf-8"))[FICTICIO03]
    assert slo.WRAPPER_PREFIX in nova
    assert "VKD3D_CONFIG=no_upload_hvv" in nova
    assert nova.endswith("%command%")
    assert (
        slo.read_launch_options_by_appid(vdf.read_text(encoding="utf-8"))["111"]
        == slo.WRAPPER_LAUNCH
    )


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_o_reparo_e_idempotente(tmp_path: Path, steam_fechada):
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    registro = _registro_l20(tmp_path, [FICTICIO03])

    sw.reparar_ou_adiar(vdfs=[vdf], registro=registro)
    depois_de_um = vdf.read_text(encoding="utf-8")
    status, _, _ = sw.reparar_ou_adiar(vdfs=[vdf], registro=registro)

    assert status == sw.REPARO_NADA
    assert vdf.read_text(encoding="utf-8") == depois_de_um
    assert depois_de_um.count("hefesto-launch") == 2
    assert depois_de_um.count("VKD3D_CONFIG") == 1


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_ha_backup_antes_de_escrever(tmp_path: Path, steam_fechada):
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    antes = vdf.read_text(encoding="utf-8")

    sw.reparar_ou_adiar(vdfs=[vdf], registro=_registro_l20(tmp_path, [FICTICIO03]))

    backups = list(tmp_path.glob("localconfig.vdf.bak.hefesto-launch-*"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == antes


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_com_jogo_aberto_adia_antes_de_olhar_a_steam(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sw, "steam_running", lambda: True)
    monkeypatch.setattr(sw, "steam_game_running", lambda: True)
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    antes = vdf.read_bytes()

    status, censo, resultado = sw.reparar_ou_adiar(
        vdfs=[vdf], registro=_registro_l20(tmp_path, [FICTICIO03])
    )

    assert status == sw.REPARO_ADIADO_JOGO
    assert resultado is None
    assert vdf.read_bytes() == antes
    assert "mata o jogo" in sw.frase_do_aviso(censo)


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_com_a_steam_aberta_adia_sem_tocar_no_vdf(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sw, "steam_running", lambda: True)
    monkeypatch.setattr(sw, "steam_game_running", lambda: False)
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    antes = vdf.read_bytes()

    status, _, resultado = sw.reparar_ou_adiar(
        vdfs=[vdf], registro=_registro_l20(tmp_path, [FICTICIO03])
    )

    assert status == sw.REPARO_ADIADO_STEAM
    assert resultado is None
    assert vdf.read_bytes() == antes


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_adiado_hoje_reparado_quando_o_usuario_fechar(tmp_path: Path, monkeypatch):
    aberta = {"steam": True}
    for mod in (sw, slo):
        monkeypatch.setattr(mod, "steam_running", lambda: aberta["steam"])
        monkeypatch.setattr(mod, "steam_game_running", lambda: False)
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    registro = _registro_l20(tmp_path, [FICTICIO03])

    assert sw.reparar_ou_adiar(vdfs=[vdf], registro=registro)[0] == sw.REPARO_ADIADO_STEAM
    aberta["steam"] = False
    assert sw.reparar_ou_adiar(vdfs=[vdf], registro=registro)[0] == sw.REPARO_FEITO
    assert "VKD3D_CONFIG=no_upload_hvv" in vdf.read_text(encoding="utf-8")


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_jogo_recusado_pelo_usuario_nao_avisa_nem_repara(tmp_path: Path, steam_fechada):
    lista = tmp_path / "jogos_sem_wrapper.txt"
    assert slo.marcar_jogo_sem_wrapper(FICTICIO03, path=lista) == "adicionado"
    assert slo.ler_jogos_sem_wrapper(lista) == [FICTICIO03]
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})
    antes = vdf.read_bytes()

    censo = sw.censo_do_wrapper(
        vdfs=[vdf],
        registro=_registro_l20(tmp_path, [FICTICIO03]),
        recusados=slo.ler_jogos_sem_wrapper(lista),
    )
    status, _, _ = sw.reparar_ou_adiar(vdfs=[vdf], registro=tmp_path / "r2.json")

    assert censo.faltantes == []
    assert censo.recusados == [FICTICIO03]
    assert sw.frase_do_aviso(censo) == ""
    assert status in (sw.REPARO_NADA, sw.REPARO_FEITO)
    assert vdf.read_bytes() == antes
    assert slo.desmarcar_jogo_sem_wrapper(FICTICIO03, path=lista) == "removido"
    assert slo.ler_jogos_sem_wrapper(lista) == []


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_a_recusa_do_usuario_sobrevive_ao_install(tmp_path: Path, steam_fechada, capsys):
    lista = tmp_path / "jogos_sem_wrapper.txt"
    slo.marcar_jogo_sem_wrapper(FICTICIO03, path=lista)
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03, "111": None})

    rc = slo.main(["--apply", "--vdf", str(vdf)])

    assert rc == 0
    opcoes = slo.read_apps_by_appid(vdf.read_text(encoding="utf-8"))
    assert opcoes[FICTICIO03] == LINHA_FICTICIO03
    assert slo.WRAPPER_PREFIX in (opcoes["111"] or "")
    assert "fora do wrapper por escolha" in capsys.readouterr().out


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_o_censo_anota_quem_tem_o_wrapper_hoje(tmp_path: Path, steam_fechada):
    registro = tmp_path / "wrapper-visto.json"
    vdf = _escrever(tmp_path, {"111": slo.WRAPPER_LAUNCH})

    sw.censo_do_wrapper(vdfs=[vdf], registro=registro)

    assert "111" in sw.ler_registro(registro)
    _escrever(tmp_path, {"111": "VKD3D_CONFIG=no_upload_hvv %command%"})
    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=registro)
    assert [j.motivo for j in censo.faltantes] == [sw.MOTIVO_REGRESSAO]


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_registro_corrompido_nao_inventa_regressao(tmp_path: Path, steam_fechada):
    registro = tmp_path / "wrapper-visto.json"
    registro.write_text("{ não é json", encoding="utf-8")
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03})

    censo = sw.censo_do_wrapper(vdfs=[vdf], registro=registro)

    assert [j.motivo for j in censo.faltantes] == [sw.MOTIVO_NOVO]


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_roda_avulso_com_o_python3_do_sistema(tmp_path: Path):
    import subprocess
    import sys

    modulo = (
        Path(sw.__file__).resolve().parent / "sentinela_do_wrapper.py"
    )
    vdf = _escrever(tmp_path, {FICTICIO03: LINHA_FICTICIO03, "111": slo.WRAPPER_LAUNCH})
    ambiente = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(tmp_path),
        "XDG_STATE_HOME": str(tmp_path / "state"),
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
    }

    proc = subprocess.run(
        [sys.executable, "-S", "-E", str(modulo), "--relatorio", "--vdf", str(vdf)],
        capture_output=True,
        text=True,
        env=ambiente,
        cwd=str(tmp_path),
        timeout=60,
    )

    assert proc.returncode == 0, proc.stderr
    assert "ModuleNotFoundError" not in proc.stderr
    assert FICTICIO03 in proc.stdout


_RAIZ_L20 = Path(sw.__file__).resolve().parents[3]


def _avulsos_do_instalador() -> list[str]:
    import re

    achados: set[str] = set()
    for nome in ("install.sh", "uninstall.sh"):
        texto = (_RAIZ_L20 / nome).read_text(encoding="utf-8")
        achados.update(re.findall(r"\$\{ROOT_DIR\}/(src/[\w/]+\.py)", texto))
    return sorted(achados)


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_o_instalador_ainda_roda_os_avulsos_da_regua() -> None:
    avulsos = _avulsos_do_instalador()
    assert {
        "src/hefesto_dualsense4unix/integrations/proton_pin.py",
        "src/hefesto_dualsense4unix/integrations/sentinela_do_wrapper.py",
        "src/hefesto_dualsense4unix/integrations/camadas_vulkan.py",
    } <= set(avulsos), avulsos


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
@pytest.mark.parametrize("avulso", _avulsos_do_instalador())
def test_todo_avulso_do_instalador_carrega_so_com_a_biblioteca_padrao(
    avulso: str, tmp_path: Path
) -> None:
    import subprocess
    import sys

    ambiente = {
        "PATH": "/usr/bin:/bin",
        "HOME": str(tmp_path),
        "XDG_STATE_HOME": str(tmp_path / "state"),
        "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "XDG_RUNTIME_DIR": str(tmp_path / "run"),
    }
    proc = subprocess.run(
        [sys.executable, "-S", "-E", str(_RAIZ_L20 / avulso), "--help"],
        capture_output=True,
        text=True,
        env=ambiente,
        cwd=str(tmp_path),
        timeout=60,
    )

    assert "Traceback" not in proc.stderr, proc.stderr
    assert proc.returncode in (0, 2), proc.stderr


@pytest.mark.usefixtures("optout_isolado")
@pytest.mark.usefixtures("sem_nome_de_jogo")
def test_read_apps_enxerga_o_app_sem_a_linha(tmp_path: Path):
    texto = _vdf_l20({"111": slo.WRAPPER_LAUNCH, "222": None})

    assert slo.read_apps_by_appid(texto) == {"111": slo.WRAPPER_LAUNCH, "222": None}
    assert slo.read_launch_options_by_appid(texto) == {"111": slo.WRAPPER_LAUNCH}


_hermetico = pytest.fixture(name="_hermetico")(_apoio_o_jogo_seguinte_veste_a_propria_roupa._hermetico.__wrapped__)


_WRAPPER_L21 = _RAIZ / "assets" / "hefesto-launch.sh"


_LEITOR = _RAIZ / "src" / "hefesto_dualsense4unix" / "integrations" / "leitor_do_estado.py"


JOGO_L21 = "jogo:heroic:jogo-a"


_SONDA_L21 = (
    'printf "IGNORE=%s|HIDAPI=%s|JOGO=%s\\n" '
    '"$SDL_GAMECONTROLLER_IGNORE_DEVICES" "$SDL_JOYSTICK_HIDAPI" "${HEFESTO_JOGO:-}"'
)


_UM_DAEMON: Any = object()


_TORTAS = ("jogo:Heroic:x", "jogo:heroic:a/b", "jogo:heroic:", "steam_app_1", "jogo:heroic:a b",
           "", 7, ["jogo:heroic:jogo-a"], True)


@pytest.fixture
def runtime_l21() -> Iterator[Path]:
    base = arme._runtime()
    yield base
    shutil.rmtree(base, ignore_errors=True)


def _do_ambiente_l21(texto: str) -> list[str]:
    return [linha for linha in texto.splitlines()
            if linha and not linha.startswith("#") and linha.split("=", 1)[0] in le.ENV_ALLOWLIST]


@pytest.mark.usefixtures("_hermetico")
@pytest.mark.parametrize("modo", ["dualsense", "xbox"])
def test_o_status_com_a_chave_responde_o_padrao_da_foto_sem_armar(
    sem_escrevente: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, modo: str,
) -> None:
    arme._a_mesa_do_lancamento(tmp_path, monkeypatch, arme._perfil(None), em_disco=[], lenta_s=0.0)
    arme._marker(tmp_path)
    daemon: Any = arme._Mesa(flavor=modo)
    bloco = le.o_ambiente_no_status(daemon, {"jogo": JOGO_L21})
    assert bloco, "o status com a chave não respondeu o ambiente"
    ambiente = bloco["ambiente"]
    assert ambiente["jogo"] == JOGO_L21 and ambiente["receita"] == []
    laco._MATERIALIZAR(daemon)
    padrao = _do_ambiente_l21((tmp_path / "default.env").read_text(encoding="utf-8"))
    assert padrao, "premissa: o padrão tem linhas"
    assert ambiente["linhas"] == padrao, f"{ambiente['linhas']} != {padrao}"
    assert daemon.aplicados == [], "o status da chave armou o jogo da Steam do marcador"
    assert getattr(daemon, "_launch_env_entregue", None) is None, "registrou a entrega da Steam"


@pytest.mark.usefixtures("_hermetico")
def test_a_steam_vence_a_chave_no_status(
    sem_escrevente: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    arme._a_mesa_do_lancamento(tmp_path, monkeypatch, arme._perfil(None), em_disco=[], lenta_s=0.0)
    daemon: Any = arme._Mesa(flavor="dualsense")
    bloco = le.o_ambiente_no_status(daemon, {"appid": arme.APPID, "jogo": "torta"})
    assert bloco["ambiente"]["appid"] == arme.APPID


@pytest.mark.usefixtures("_hermetico")
@pytest.mark.parametrize("torta", _TORTAS, ids=repr)
def test_a_chave_fora_da_forma_e_o_erro_do_appid_invalido(torta: Any) -> None:
    with pytest.raises(ValueError, match="appid"):
        le.o_ambiente_no_status(_UM_DAEMON, {"appid": 0})
    with pytest.raises(ValueError, match="jogo"):
        le.o_ambiente_no_status(_UM_DAEMON, {"jogo": torta})


@pytest.mark.usefixtures("_hermetico")
def test_sem_pedido_ou_sem_daemon_o_status_segue_sem_o_bloco() -> None:
    assert le.o_ambiente_no_status(_UM_DAEMON, {}) == {}
    assert le.o_ambiente_no_status(None, {"jogo": JOGO_L21}) == {}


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


@pytest.mark.usefixtures("_hermetico")
@pytest.mark.parametrize("pedido", [{"jogo": JOGO_L21}, {"appid": JOGO_A}], ids=["jogo", "appid"])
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
    runtime_l21: Path, state_home: Path, comando: list[str], extra: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    mudos = runtime_l21 / "game-mode-mudo"
    mudos.mkdir(exist_ok=True)
    lar = runtime_l21 / "lar"
    lar.mkdir(exist_ok=True)
    for nome in ("system76-power", "busctl", "dbus-send", "systemd-run"):
        falso = mudos / nome
        falso.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        falso.chmod(0o755)
    env = {
        "PATH": f"{mudos}:{os.environ.get('PATH', '/usr/bin:/bin')}",
        "HOME": str(lar),
        "XDG_CONFIG_HOME": str(lar / ".config"),
        "XDG_RUNTIME_DIR": str(runtime_l21),
        "XDG_STATE_HOME": str(state_home),
        "HEFESTO_JOGO": JOGO_L21,
        "HEFESTO_PLACA_ACORDADA": str(runtime_l21 / "sem-placa"),
        "HEFESTO_SYSFS": str(runtime_l21 / "sys-vazio"),
        **(extra or {}),
    }
    return subprocess.run(["sh", str(_WRAPPER_L21), *comando], env=env, capture_output=True,
                          text=True, timeout=30, check=False)


@pytest.mark.usefixtures("_hermetico")
def test_o_hefesto_launch_da_chave_nasce_com_o_ambiente_do_servico(
    sem_escrevente: None, runtime_l21: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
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
        socket_path=arme._sock(runtime_l21), daemon=daemon)
    no_ar = arme._ServidorNoFio(server)
    try:
        feito = _o_wrapper_da_chave(runtime_l21, state_home, ["sh", "-c", _SONDA_L21])
    finally:
        no_ar.parar()
    assert feito.returncode == 0, feito.stderr
    assert arme._fonte(state_home)["fonte"] == "daemon", arme._fonte(state_home)
    assert feito.stdout.strip() == "IGNORE=0x054c/0x0ce6,0x28de/0x11ff|HIDAPI=|JOGO=", feito.stdout


@pytest.fixture
def servico(runtime_l21: Path) -> Iterator[_Servico]:
    servico = _Servico(arme._sock(runtime_l21))
    yield servico
    servico.parar()


@pytest.mark.usefixtures("_hermetico")
def test_o_servico_sem_ambiente_volta_a_fonte_ao_arquivo(
    servico: _Servico, runtime_l21: Path, tmp_path: Path) -> None:
    state_home = tmp_path / "state"
    (arme._env_dir(state_home) / "default.env").write_text("SDL_JOYSTICK_HIDAPI=0\n",
                                                           encoding="utf-8")
    feito = _o_wrapper_da_chave(runtime_l21, state_home, ["sh", "-c", _SONDA_L21])
    assert servico.pedidos == [{"jogo": JOGO_L21}]
    assert arme._fonte(state_home)["fonte"] == "arquivo"
    assert feito.stdout.strip() == "IGNORE=|HIDAPI=0|JOGO="


@pytest.mark.usefixtures("_hermetico")
def test_a_chave_nao_chega_ao_comando_nem_ao_hefesto_launch_seguinte(
    servico: _Servico, runtime_l21: Path, tmp_path: Path) -> None:
    segundo = f'sh {_WRAPPER_L21} sh -c \'printf "SEGUNDO=%s\\n" "${{HEFESTO_JOGO:-}}"\''
    comando = ["sh", "-c", f'printf "PRIMEIRO=%s\\n" "${{HEFESTO_JOGO:-}}"; {segundo}']
    feito = _o_wrapper_da_chave(runtime_l21, tmp_path / "state", comando)
    assert feito.returncode == 0, feito.stderr
    assert feito.stdout.split() == ["PRIMEIRO=", "SEGUNDO="], feito.stdout
    assert servico.pedidos == [{"jogo": JOGO_L21}], (
        f"o hefesto-launch de dentro pediu com a chave herdada: {servico.pedidos}")


@pytest.mark.usefixtures("_hermetico")
def test_so_o_leitor_do_estado_recebe_a_chave_e_sem_a_pasta_abre_direto(
    servico: _Servico, runtime_l21: Path, tmp_path: Path) -> None:
    lar = runtime_l21 / "lar"
    bin_ = lar / ".local" / "share" / "hefesto-dualsense4unix" / "bin"
    bin_.mkdir(parents=True)
    shutil.copyfile(_LEITOR, bin_ / "hefesto-leitor-do-estado")
    config = lar / ".config" / "hefesto-dualsense4unix"
    config.mkdir(parents=True)
    (config / leitor.ARQUIVO_DAS_CHAVES).write_text(
        json.dumps({JOGO_L21: {"ligada": True, "anticheat": ""}}), encoding="utf-8")
    feito = _o_wrapper_da_chave(runtime_l21, tmp_path / "state", ["sh", "-c", _SONDA_L21])
    assert feito.returncode == 0, feito.stderr
    assert f"leitor_sem_pasta_do_jogo: {JOGO_L21}" in feito.stderr, (
        f"o leitor não recebeu a chave: {feito.stderr!r}")
    assert feito.stdout.strip().endswith("|JOGO="), feito.stdout


@pytest.mark.usefixtures("_hermetico")
def test_o_leitor_conhece_a_chave_e_a_steam_vence() -> None:
    assert leitor.jogo_do_ambiente({"HEFESTO_JOGO": JOGO_L21}) == JOGO_L21
    assert leitor.jogo_do_ambiente({"HEFESTO_JOGO": JOGO_L21, "SteamAppId": "42"}) == "steam_app_42"
    assert leitor.jogo_do_ambiente({"HEFESTO_JOGO": JOGO_L21, "SteamAppId": "0"}) == JOGO_L21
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


@pytest.mark.usefixtures("_hermetico")
def test_a_chave_ligada_sem_a_pasta_abre_direto_e_diz_por_que(
    pai: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    pai.ligar(JOGO_L21)
    monkeypatch.setenv("HEFESTO_JOGO", JOGO_L21)
    with caplog.at_level(logging.WARNING, logger=leitor.logger.name), pytest.raises(_ExecError):
        leitor._ser_pai(["jogo"])
    assert "leitor_sem_pasta_do_jogo" in caplog.text
    assert "HEFESTO_JOGO" not in pai.vistos[-1], "a variável chegou ao jogo"


@pytest.mark.usefixtures("_hermetico")
@pytest.mark.parametrize("existe", [True, False], ids=["pasta-que-existe", "pasta-que-nao-existe"])
def test_a_pasta_da_steam_nao_e_a_do_jogo_de_fora(
    pai: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture, existe: bool,
) -> None:
    pasta = tmp_path / "jogo"
    if existe:
        pasta.mkdir()
    pai.ligar(JOGO_L21)
    monkeypatch.setenv("HEFESTO_JOGO", JOGO_L21)
    monkeypatch.setenv("STEAM_COMPAT_INSTALL_PATH", str(pasta))
    with caplog.at_level(logging.WARNING, logger=leitor.logger.name), pytest.raises(_ExecError):
        leitor._ser_pai(["jogo"])
    assert "leitor_sem_pasta_do_jogo" in caplog.text
    assert "HEFESTO_JOGO" not in pai.vistos[-1]


@pytest.mark.usefixtures("_hermetico")
def test_a_steam_com_a_pasta_segue_de_pai_sem_a_variavel(
    pai: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    pasta = tmp_path / "jogo"
    pasta.mkdir()
    pai.ligar("steam_app_42")
    monkeypatch.setenv("SteamAppId", "42")
    monkeypatch.setenv("HEFESTO_JOGO", JOGO_L21)
    monkeypatch.setenv("STEAM_COMPAT_INSTALL_PATH", str(pasta))
    with pytest.raises(_ForkError):
        leitor._ser_pai(["jogo"])
    assert "HEFESTO_JOGO" not in pai.vistos[-1]


@pytest.mark.usefixtures("_hermetico")
def test_o_jogo_da_steam_tambem_nasce_sem_a_variavel(
    pai: SimpleNamespace, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SteamAppId", "42")
    monkeypatch.setenv("HEFESTO_JOGO", JOGO_L21)
    with pytest.raises(_ExecError):
        leitor._ser_pai(["jogo"])
    assert "HEFESTO_JOGO" not in pai.vistos[-1]


from hefesto_dualsense4unix.daemon.subsystems import gatilho_do_jogo as gdj
from hefesto_dualsense4unix.integrations import escada_de_rotas as edr
from hefesto_dualsense4unix.integrations.envs_do_lancamento import VARIAVEIS_DA_ROTA

APPID_DA_ESCADA = 9912345
SOBE_SOZINHA = "D-2012-A-ROTA-DO-PROTON-SOBE-SOZINHA"
NAO_TROCA_O_MODO = "D-2012-A-ESCADA-DE-ROTAS-NAO-TROCA-O-MODO"
MESA_MISTA = "D-2012-A-MESA-MISTA-TEM-ROTA-PROPRIA"
PELA_RECEITA = "D-2012-AS-VARIAVEIS-DA-ROTA-VAO-PELA-RECEITA"
SO_SOBE_ONDE_VE = "D-2012-A-ESCADA-SO-SOBE-ONDE-O-HEFESTO-VE-O-JOGO"
_LANCADOR_DA_ESCADA = Path(__file__).resolve().parents[2] / "assets" / "hefesto-launch.sh"
_CABO_DUALSENSE = edr.Mesa(edr.CABO, frozenset({edr.MODO_DUALSENSE}))


class _Relogio:
    def __init__(self, escada: edr.EscadaDeRotas, mesa: edr.Mesa,
                 appid: int = APPID_DA_ESCADA) -> None:
        self.escada, self.mesa, self.appid = escada, mesa, appid
        self.agora, self.apertos, self.vibracoes = 1000.0, 0, 0

    def tique(self, **extra: Any) -> str | None:
        return self.escada.tique(edr.Leitura(
            appid=self.appid, mesa=self.mesa, agora=self.agora,
            apertos=self.apertos, vibracoes=self.vibracoes, **extra))

    def jogar(self, segundos: float, *, aperta: bool = True, vibra: bool = True) -> list[str]:
        mudancas: list[str] = []
        fim = self.agora + segundos
        while self.agora < fim:
            self.agora += 30.0
            self.apertos += int(aperta)
            self.vibracoes += int(vibra)
            mudou = self.tique()
            if mudou is not None:
                mudancas.append(mudou)
        return mudancas


def _abrir_o_jogo(caminho: Path, mesa: edr.Mesa = _CABO_DUALSENSE,
                  chegou: bool = True) -> _Relogio:
    relogio = _Relogio(edr.EscadaDeRotas(caminho, lambda _a, _r: chegou), mesa)
    assert relogio.tique() is None
    return relogio


def _degrau(caminho: Path, transporte: str = edr.CABO) -> edr.Degrau:
    return edr.degrau_de(edr.ler_a_escada(caminho), APPID_DA_ESCADA, transporte)


def test_dez_minutos_de_vibracao_sem_gatilho_sobem_um_degrau_por_abertura(tmp_path: Path) -> None:
    caminho = tmp_path / "escada.json"
    jogo = _abrir_o_jogo(caminho)
    assert jogo.jogar(edr.USO_PARA_SUBIR_S - 60) == []
    assert jogo.jogar(120) == [edr.SUBINDO], SOBE_SOZINHA
    assert _degrau(caminho).rota.nome == "R1"
    assert jogo.jogar(edr.USO_PARA_SUBIR_S * 2) == [], f"uma abertura sobe um degrau só ({SOBE_SOZINHA})"
    assert edr.ambiente_da_rota(APPID_DA_ESCADA, _CABO_DUALSENSE, edr.ler_a_escada(caminho)) == {
        "PROTON_SONY_WINDOWS_DEVICE_NAMES": "1"}
    assert edr.desfazer(APPID_DA_ESCADA, caminho=caminho), SOBE_SOZINHA
    assert _degrau(caminho).rota.nome == "R0"


def test_sem_aperto_ou_sem_vibracao_a_escada_nao_sobe(tmp_path: Path) -> None:
    caminho = tmp_path / "escada.json"
    assert _abrir_o_jogo(caminho).jogar(edr.USO_PARA_SUBIR_S * 2, aperta=False) == []
    assert _abrir_o_jogo(caminho).jogar(edr.USO_PARA_SUBIR_S * 2, vibra=False) == []
    assert not caminho.exists()


def test_o_gatilho_do_jogo_para_a_escada_e_grava_o_degrau(tmp_path: Path) -> None:
    caminho = tmp_path / "escada.json"
    edr.gravar_a_escada({str(APPID_DA_ESCADA): {edr.CABO: edr.Degrau(1)}}, caminho)
    jogo = _abrir_o_jogo(caminho)
    jogo.agora += 30.0
    assert jogo.tique(gatilho_aceso=True) == edr.CONFIRMADA
    degrau = _degrau(caminho)
    assert (degrau.rota.nome, degrau.estado, degrau.prova) == ("R1", edr.CONFIRMADA, edr.PROVA_GATILHO)
    assert _abrir_o_jogo(caminho).jogar(edr.USO_PARA_SUBIR_S * 2) == []
    assert _degrau(caminho).rota.nome == "R1"
    assert edr.campos_da_identidade(APPID_DA_ESCADA, edr.ler_a_escada(caminho))[
        "dualsense_nativo"] == edr.NATIVO_CONFIRMADO


def test_a_haptica_do_jogo_tambem_confirma_a_rota(tmp_path: Path) -> None:
    caminho = tmp_path / "escada.json"
    jogo = _abrir_o_jogo(caminho)
    jogo.agora += 30.0
    assert jogo.tique(haptica_viva=True) == edr.CONFIRMADA
    assert _degrau(caminho).prova == edr.PROVA_HAPTICA


def test_cabo_radio_e_mesa_mista_tem_degraus_separados(tmp_path: Path) -> None:
    caminho = tmp_path / "escada.json"
    assert _abrir_o_jogo(caminho).jogar(edr.USO_PARA_SUBIR_S + 60) == [edr.SUBINDO]
    radio = edr.Mesa(edr.RADIO, frozenset({edr.MODO_DUALSENSE}))
    escada = edr.ler_a_escada(caminho)
    assert edr.ambiente_da_rota(APPID_DA_ESCADA, radio, escada) == {}, MESA_MISTA
    assert _degrau(caminho, edr.RADIO).rota.nome == "R0"
    assert edr.chave_do_transporte(["usb", "bt"]) == edr.MISTO
    assert edr.chave_do_transporte(["bt", "bt"]) == edr.RADIO
    assert edr.chave_do_transporte([]) is None
    misto = edr.Mesa(edr.MISTO, frozenset({edr.MODO_DUALSENSE}))
    assert _abrir_o_jogo(caminho, misto).jogar(edr.USO_PARA_SUBIR_S + 60) == [edr.SUBINDO]
    assert _degrau(caminho, edr.MISTO).rota.nome == "R1", MESA_MISTA
    assert _degrau(caminho, edr.CABO).rota.nome == "R1"
    assert _degrau(caminho, edr.RADIO).rota.nome == "R0"


def test_a_escada_gasta_volta_ao_r0_com_sem_rota(tmp_path: Path) -> None:
    caminho = tmp_path / "escada.json"
    mesa = _CABO_DUALSENSE
    vistos = []
    for _ in range(3):
        assert len(_abrir_o_jogo(caminho, mesa).jogar(edr.USO_PARA_SUBIR_S + 60)) == 1
        vistos.append(_degrau(caminho).rota.nome)
    assert vistos == ["R1", "R4", "R0"]
    assert _degrau(caminho).estado == edr.SEM_ROTA
    assert edr.ambiente_da_rota(APPID_DA_ESCADA, mesa, edr.ler_a_escada(caminho)) == {}
    assert edr.campos_da_identidade(APPID_DA_ESCADA, edr.ler_a_escada(caminho))[
        "dualsense_nativo"] == edr.SEM_ROTA
    assert _abrir_o_jogo(caminho, mesa).jogar(edr.USO_PARA_SUBIR_S * 2) == []


def test_a_escada_nao_troca_o_modo_e_no_xbox_fica_parada(tmp_path: Path) -> None:
    caminho = tmp_path / "escada.json"
    xbox = edr.Mesa(edr.CABO, frozenset({"xbox"}))
    assert _abrir_o_jogo(caminho, xbox).jogar(edr.USO_PARA_SUBIR_S * 2) == []
    assert not caminho.exists()
    edr.gravar_a_escada({str(APPID_DA_ESCADA): {edr.CABO: edr.Degrau(2)}}, caminho)
    escada = edr.ler_a_escada(caminho)
    assert edr.ambiente_da_rota(APPID_DA_ESCADA, _CABO_DUALSENSE, escada) == {}, NAO_TROCA_O_MODO
    assert edr.ambiente_da_rota(APPID_DA_ESCADA, xbox, escada) == {}, NAO_TROCA_O_MODO
    nativo = edr.Mesa(edr.CABO, frozenset({edr.MODO_NATIVO}))
    assert edr.ambiente_da_rota(APPID_DA_ESCADA, nativo, escada) == {
        "PROTON_SONY_WINDOWS_DEVICE_NAMES": "1"}


@pytest.mark.parametrize("modo", [edr.MODO_NATIVO, edr.MODO_STEAM_INPUT])
def test_no_nativo_e_no_steam_input_a_escada_nao_sobe_e_a_haptica_ainda_confirma(
        tmp_path: Path, modo: str) -> None:
    caminho = tmp_path / "escada.json"
    mesa = edr.Mesa(edr.CABO, frozenset({modo}))
    assert _abrir_o_jogo(caminho, mesa).jogar(edr.USO_PARA_SUBIR_S * 3) == [], SO_SOBE_ONDE_VE
    assert not caminho.exists(), SO_SOBE_ONDE_VE
    jogo = _abrir_o_jogo(caminho, mesa)
    jogo.agora += 30.0
    assert jogo.tique(haptica_viva=True) == edr.CONFIRMADA
    assert (_degrau(caminho).rota.nome, _degrau(caminho).prova) == ("R0", edr.PROVA_HAPTICA)


def test_a_rota_que_nao_chegou_ao_jogo_nao_sobe_nem_se_confirma(tmp_path: Path) -> None:
    caminho = tmp_path / "escada.json"
    edr.gravar_a_escada({str(APPID_DA_ESCADA): {edr.CABO: edr.Degrau(1)}}, caminho)
    assert _abrir_o_jogo(caminho, chegou=False).jogar(edr.USO_PARA_SUBIR_S * 2) == []
    assert _degrau(caminho).rota.nome == "R1"
    jogo = _abrir_o_jogo(caminho, chegou=False)
    jogo.agora += 30.0
    assert jogo.tique(gatilho_aceso=True) == edr.CONFIRMADA
    assert _degrau(caminho).rota.nome == "R0", "o gatilho veio sem a rota: vale o R0"


def test_a_rota_chegou_le_o_ambiente_do_processo_do_jogo(tmp_path: Path) -> None:
    rota = edr.ROTAS[1]
    (tmp_path / "77").mkdir()
    (tmp_path / "77" / "environ").write_bytes(
        f"SteamAppId={APPID_DA_ESCADA}\0PROTON_SONY_WINDOWS_DEVICE_NAMES=1\0".encode())
    (tmp_path / "78").mkdir()
    (tmp_path / "78" / "environ").write_bytes(b"SteamAppId=9912346\0")
    assert ij.rota_chegou(APPID_DA_ESCADA, rota, tmp_path)
    assert not ij.rota_chegou(9912346, rota, tmp_path)
    assert not ij.rota_chegou(APPID_DA_ESCADA, edr.ROTAS[4], tmp_path)


def test_a_leitura_da_mesa_conta_os_apertos_e_ve_o_gatilho_aceso(
        monkeypatch: pytest.MonkeyPatch) -> None:
    bus = EventBus()
    controle = SimpleNamespace(uniq="02:fe:00:00:00:01", modo=edr.MODO_DUALSENSE)
    falante = SimpleNamespace(o_jogo_manda_a_haptica=lambda _uniq: False)
    daemon = SimpleNamespace(bus=bus, _alto_falante_subsystem=falante)
    monkeypatch.setattr(ij, "_controles", lambda _d: [controle])
    monkeypatch.setattr(ij, "_transportes", lambda _d: ["usb", "bt"])
    bus.publish(EventTopic.BUTTON_DOWN, {"button": "cross", "pressed": True})
    bus.publish(EventTopic.JOGO_VIBRACAO, {})
    leitura = ij.leitura_da_mesa(daemon, APPID_DA_ESCADA, agora=5.0)
    assert (leitura.apertos, leitura.vibracoes, leitura.gatilho_aceso) == (1, 1, False)
    assert leitura.mesa == edr.Mesa(edr.MISTO, frozenset({edr.MODO_DUALSENSE}))
    vista = gdj._vista_do(daemon, criar=True)
    assert vista is not None
    vista.linhas[(controle.uniq, "r2")] = gdj._Linha(b"\x01", True, enviado_em=0.0, pendente=None)
    assert ij.leitura_da_mesa(daemon, APPID_DA_ESCADA).gatilho_aceso
    falante.o_jogo_manda_a_haptica = lambda _uniq: True
    assert ij.leitura_da_mesa(daemon, APPID_DA_ESCADA).haptica_viva


def test_o_ambiente_dos_jogos_leva_a_rota_do_degrau(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    edr.gravar_a_escada({str(APPID_DA_ESCADA): {edr.CABO: edr.Degrau(4)}})
    monkeypatch.setattr(edr, "_MESA", [_CABO_DUALSENSE])
    monkeypatch.setattr(pdj, "jogos_instalados", lambda _home=None: [
        (str(APPID_DA_ESCADA), "Jogo da escada", tmp_path), ("9912346", "Outro", tmp_path)])
    monkeypatch.setattr(rda, "tabela_inteira", lambda: ())
    ambientes = rda.ambientes_dos_jogos(tmp_path)
    assert ambientes == {str(APPID_DA_ESCADA): {"PROTON_SONY_DUALSENSE_AS_DUALSHOCK4": "1"}}, PELA_RECEITA
    monkeypatch.setattr(edr, "_MESA", [edr.Mesa()])
    assert rda.ambientes_dos_jogos(tmp_path) == {}


def test_a_receita_so_aceita_0_ou_1_nas_variaveis_da_rota() -> None:
    for nome in VARIAVEIS_DA_ROTA:
        assert rda.valor_valido(nome, "1") and rda.valor_valido(nome, "0")
        for torto in ("2", "", "1;x", "sim", "1 "):
            assert not rda.valor_valido(nome, torto), (nome, torto)
    assert not rda.valor_valido("PROTON_STEAMINPUT_XINPUT_FALLBACK", "1")
    assert set(VARIAVEIS_DA_ROTA) <= rda.VARIAVEIS_DO_WRAPPER
    assert not set(VARIAVEIS_DA_ROTA) & set(le.ENV_ALLOWLIST), PELA_RECEITA


def test_duas_receitas_da_mesma_rota_nao_se_somam_como_as_dlls(tmp_path: Path) -> None:
    (tmp_path / "sinal.txt").write_text("x")
    tabela = (
        rda.Receita("rota-a", ("sinal.txt",), "PROTON_SONY_WINDOWS_DEVICE_NAMES", "1", rda.PECA_E_O_SINAL),
        rda.Receita("rota-b", ("sinal.txt",), "PROTON_SONY_WINDOWS_DEVICE_NAMES", "0", rda.PECA_E_O_SINAL),
        rda.Receita("dll-a", ("sinal.txt",), "WINEDLLOVERRIDES", "a=n", rda.PECA_E_O_SINAL),
        rda.Receita("dll-b", ("sinal.txt",), "WINEDLLOVERRIDES", "b=n", rda.PECA_E_O_SINAL),
    )
    env = rda.ambiente_do_jogo(tmp_path, tabela, tmp_path)
    assert env == {"PROTON_SONY_WINDOWS_DEVICE_NAMES": "1", "WINEDLLOVERRIDES": "a=n;b=n"}, PELA_RECEITA


def _funcoes_da_rota() -> str:
    texto = _LANCADOR_DA_ESCADA.read_text(encoding="utf-8")
    pedacos = [re.search(rf"^{nome}\(\) {{\n.*?^}}\n", texto, re.M | re.S)
               for nome in ("receita_descartada", "rota_ja_vem_de_fora", "rota_do_jogo")]
    assert all(pedacos)
    return "".join(p.group(0) for p in pedacos if p)


def test_o_lancador_passa_so_0_ou_1_e_o_que_vem_de_fora_manda(tmp_path: Path) -> None:
    mudos = tmp_path / "mudos"
    mudos.mkdir()
    (mudos / "logger").write_text(f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> {tmp_path}/log\n")
    (mudos / "logger").chmod(0o755)
    entrada = ("SDL_JOYSTICK_HIDAPI=0\nPROTON_SONY_WINDOWS_DEVICE_NAMES=1\n"
               "PROTON_SONY_DUALSENSE_AS_DUALSHOCK4=2\nPROTON_SONY_HIDRAW_XINPUT=0\n"
               "PROTON_STEAMINPUT_XINPUT_FALLBACK=1\nWINEDLLOVERRIDES=x=n\n")
    script = _funcoes_da_rota() + 'printf "%s" "$1" | rota_do_jogo\n'
    env = {"PATH": f"{mudos}:/usr/bin:/bin", "PROTON_SONY_HIDRAW_XINPUT": "1"}
    feito = subprocess.run(["sh", "-c", script, "sh", entrada], env=env,
                           capture_output=True, text=True, timeout=15, check=True)
    assert feito.stdout.splitlines() == ["PROTON_SONY_WINDOWS_DEVICE_NAMES=1"]
    log = (tmp_path / "log").read_text(encoding="utf-8")
    assert "PROTON_SONY_DUALSENSE_AS_DUALSHOCK4 fora de 0 ou 1" in log
    assert "PROTON_SONY_HIDRAW_XINPUT já vem de quem lançou" in log


def test_a_lista_da_rota_no_lancador_segue_a_fonte() -> None:
    texto = _funcoes_da_rota()
    do_jogo = re.findall(r"^\s+([A-Z0-9_]+)=\*\) ;;$", texto, re.M)
    de_fora = re.findall(r"^\s+([A-Z0-9_]+)\) \[ -n \"\$\{(\1)\+x\}\" \] ;;$", texto, re.M)
    assert tuple(do_jogo) == VARIAVEIS_DA_ROTA
    assert tuple(n for n, _ in de_fora) == VARIAVEIS_DA_ROTA
    assert {v for r in edr.ROTAS for v, _ in r.variaveis} <= set(VARIAVEIS_DA_ROTA)


def test_a_identidade_do_jogo_diz_o_dualsense_nativo_so_quando_a_escada_sabe(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert "dualsense_nativo" not in ij.identidade(APPID_DA_ESCADA, raiz_proc=tmp_path, pastas=[])
    edr.gravar_a_escada({str(APPID_DA_ESCADA): {
        edr.CABO: edr.Degrau(1), edr.RADIO: edr.Degrau(0, edr.SEM_ROTA)}})
    carga = ij.identidade(APPID_DA_ESCADA, raiz_proc=tmp_path, pastas=[])
    assert carga["dualsense_nativo"] == edr.NATIVO_PROCURANDO
    assert carga["rota_do_proton"] == [
        {"transporte": edr.RADIO, "degrau": "R0", "estado": edr.SEM_ROTA},
        {"transporte": edr.CABO, "degrau": "R1", "estado": edr.SUBINDO}]
    monkeypatch.setattr(pdj, "jogos_instalados", lambda _home=None: [
        (str(APPID_DA_ESCADA), "Jogo da escada", None), ("9912346", "Outro", None)])
    fichas = {j.appid: j for j in levantar_censo(home=tmp_path, examinar=False, pontes={}).jogos}
    assert fichas[str(APPID_DA_ESCADA)].como_dicionario()["dualsense_nativo"] == edr.NATIVO_PROCURANDO
    assert fichas["9912346"].como_dicionario()["rota_do_proton"] == []
    assert "Jogo da escada: procurando; bt R0 (sem_rota), usb R1 (subindo)" in _tabela(
        levantar_censo(home=tmp_path, examinar=False, pontes={}))
    assert pdj.main(["--desfazer-rota", str(APPID_DA_ESCADA)]) == 0
    assert "dualsense_nativo" not in ij.identidade(APPID_DA_ESCADA, raiz_proc=tmp_path, pastas=[])


def _servir_o_ambiente(caminho: Path, receita: list[str], parar: threading.Event) -> None:
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.bind(str(caminho))
    sock.listen(4)
    sock.settimeout(0.2)
    while not parar.is_set():
        try:
            con, _ = sock.accept()
        except TimeoutError:
            continue
        with con:
            pedido = json.loads(con.recv(65536).decode("utf-8"))
            resultado = {"connected": True,
                         "ambiente": {"linhas": [], "receita": receita, "estado": "vivo"}}
            con.sendall(json.dumps({"jsonrpc": "2.0", "id": pedido.get("id"),
                                    "result": resultado}).encode("utf-8") + b"\n")
    sock.close()


def test_o_jogo_nasce_com_a_rota_que_o_servico_manda(tmp_path: Path) -> None:
    runtime = tmp_path / "rt"
    (runtime / "hefesto-dualsense4unix").mkdir(parents=True)
    mudos = tmp_path / "mudos"
    mudos.mkdir()
    for nome in ("system76-power", "busctl", "dbus-send", "systemd-run"):
        (mudos / nome).write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        (mudos / nome).chmod(0o755)
    parar = threading.Event()
    fio = threading.Thread(target=_servir_o_ambiente, daemon=True, args=(
        runtime / "hefesto-dualsense4unix" / "hefesto-dualsense4unix.sock",
        ["PROTON_SONY_DUALSENSE_AS_DUALSHOCK4=1", "PROTON_SONY_HIDRAW_XINPUT=7"], parar))
    fio.start()
    while not (runtime / "hefesto-dualsense4unix" / "hefesto-dualsense4unix.sock").exists():
        time.sleep(0.01)
    env = {"PATH": f"{mudos}:{os.environ.get('PATH', '/usr/bin:/bin')}",
           "HOME": str(tmp_path / "lar"), "XDG_CONFIG_HOME": str(tmp_path / "lar" / ".config"),
           "XDG_RUNTIME_DIR": str(runtime), "XDG_STATE_HOME": str(tmp_path / "estado"),
           "SteamAppId": str(APPID_DA_ESCADA), "HEFESTO_PLACA_ACORDADA": str(tmp_path / "x"),
           "HEFESTO_SYSFS": str(tmp_path / "sys")}
    try:
        feito = subprocess.run(
            ["sh", str(_LANCADOR_DA_ESCADA), "sh", "-c",
             'printf "%s|%s" "${PROTON_SONY_DUALSENSE_AS_DUALSHOCK4-ausente}" '
             '"${PROTON_SONY_HIDRAW_XINPUT-ausente}"'],
            env=env, capture_output=True, text=True, timeout=30, check=False)
    finally:
        parar.set()
        fio.join(timeout=2)
    assert feito.returncode == 0, feito.stderr
    assert feito.stdout == "1|ausente"


def test_a_volta_da_identidade_confirma_a_rota_e_publica_de_novo(
        monkeypatch: pytest.MonkeyPatch) -> None:
    bus = EventBus()
    fila = bus.subscribe(EventTopic.JOGO_IDENTIDADE)
    controle = SimpleNamespace(uniq="02:fe:00:00:00:01", modo=edr.MODO_DUALSENSE)
    voltas = iter([False, False, True])
    daemon = SimpleNamespace(bus=bus, appid_em_cena=APPID_DA_ESCADA, store=None,
                             _is_stopping=lambda: next(voltas))
    monkeypatch.setattr(ij, "INTERVALO_S", 0.0)
    monkeypatch.setattr(ij, "_controles", lambda _d: [controle])
    monkeypatch.setattr(ij, "_transportes", lambda _d: ["usb"])
    monkeypatch.setattr(ij, "_gatilho_aceso", lambda _d: next(acesos))
    monkeypatch.setattr(ij, "identidade", lambda appid, **_kw: {
        "executavel": "Jogo.exe", **edr.campos_da_identidade(appid)})
    acesos = iter([False, True])
    asyncio.run(ij.identidade_do_jogo_loop(daemon))  # type: ignore[arg-type]
    cargas = []
    while not fila.empty():
        cargas.append(fila.get_nowait())
    assert [c.get("dualsense_nativo") for c in cargas] == [None, edr.NATIVO_CONFIRMADO]
    assert edr.degrau_de(edr.ler_a_escada(), APPID_DA_ESCADA, edr.CABO).prova == edr.PROVA_GATILHO


CHAVE_POR_JOGO = "D-2012-A-CHAVE-DA-TRILHA-A-VALE-PARA-O-JOGO-INTEIRO"
SO_TIRA_A_AJUDA = "D-2012-DESLIGAR-A-TRILHA-A-SO-TIRA-A-AJUDA"


def test_a_chave_desligada_tira_a_rota_do_lancamento_em_todo_transporte(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    appid = str(APPID_DA_ESCADA)
    edr.gravar_a_escada({appid: {t: edr.Degrau(1) for t in (edr.CABO, edr.RADIO, edr.MISTO)}})
    monkeypatch.setattr(edr, "_MESA", [_CABO_DUALSENSE])
    with pytest.raises(ValueError):
        edr.gravar_a_chave("jogo:egs:abc", False)
    assert edr.gravar_a_chave(APPID_DA_ESCADA, False)
    assert not edr.gravar_a_chave(APPID_DA_ESCADA, False)
    assert edr.caminho_das_chaves().parent == edr.caminho_da_escada().parent, CHAVE_POR_JOGO
    assert not edr.trilha_ligada(APPID_DA_ESCADA) and edr.trilha_ligada(9912346)
    for transporte in (edr.CABO, edr.RADIO, edr.MISTO):
        mesa = edr.Mesa(transporte, frozenset({edr.MODO_DUALSENSE}))
        assert edr.ambiente_da_rota(APPID_DA_ESCADA, mesa) == {}, CHAVE_POR_JOGO
        assert edr.ambientes_das_rotas([appid, "9912346"], mesa) == {}, CHAVE_POR_JOGO
    (tmp_path / "sinal.txt").write_text("x")
    receitas = (
        rda.Receita("rota", ("sinal.txt",), "PROTON_SONY_WINDOWS_DEVICE_NAMES", "1", rda.PECA_E_O_SINAL),
        rda.Receita("dll", ("sinal.txt",), "WINEDLLOVERRIDES", "a=n", rda.PECA_E_O_SINAL),
    )
    monkeypatch.setattr(pdj, "jogos_instalados", lambda _home=None: [
        (appid, "Jogo da escada", tmp_path), ("9912346", "Outro", tmp_path)])
    monkeypatch.setattr(rda, "tabela_inteira", lambda: receitas)
    com_a_rota = {"PROTON_SONY_WINDOWS_DEVICE_NAMES": "1", "WINEDLLOVERRIDES": "a=n"}
    assert rda.ambientes_dos_jogos(tmp_path) == {
        appid: {"WINEDLLOVERRIDES": "a=n"}, "9912346": com_a_rota}, PELA_RECEITA
    assert edr.gravar_a_chave(APPID_DA_ESCADA, True)
    assert edr.ambiente_da_rota(APPID_DA_ESCADA, _CABO_DUALSENSE) == {
        "PROTON_SONY_WINDOWS_DEVICE_NAMES": "1"}, SO_TIRA_A_AJUDA
    assert rda.ambientes_dos_jogos(tmp_path)[appid] == com_a_rota


def test_a_chave_desligada_para_a_escada_e_religada_volta_ao_degrau(tmp_path: Path) -> None:
    caminho = tmp_path / "escada.json"
    edr.gravar_a_escada({str(APPID_DA_ESCADA): {edr.CABO: edr.Degrau(1)}}, caminho)
    edr.gravar_a_chave(APPID_DA_ESCADA, False, caminho)
    for transporte in (edr.RADIO, edr.MISTO):
        mesa = edr.Mesa(transporte, frozenset({edr.MODO_DUALSENSE}))
        assert _abrir_o_jogo(caminho, mesa).jogar(edr.USO_PARA_SUBIR_S * 2) == [], CHAVE_POR_JOGO
    assert edr.ler_a_escada(caminho) == {str(APPID_DA_ESCADA): {edr.CABO: edr.Degrau(1)}}
    jogo = _abrir_o_jogo(caminho)
    assert jogo.escada.abertura is None, CHAVE_POR_JOGO
    assert jogo.jogar(edr.USO_PARA_SUBIR_S * 2) == [], CHAVE_POR_JOGO
    jogo.agora += 30.0
    assert jogo.tique(gatilho_aceso=True) is None, SO_TIRA_A_AJUDA
    assert _degrau(caminho) == edr.Degrau(1)
    assert edr.gravar_a_chave(APPID_DA_ESCADA, True, caminho)
    assert jogo.tique() == edr.CHAVE_TROCADA
    assert jogo.tique() is None
    abertura = jogo.escada.abertura
    assert abertura is not None and abertura.degrau.rota.nome == "R1", SO_TIRA_A_AJUDA
    assert jogo.jogar(edr.USO_PARA_SUBIR_S - 60) == []
    edr.gravar_a_chave(APPID_DA_ESCADA, False, caminho)
    assert jogo.jogar(120) == [edr.CHAVE_TROCADA], "a chave desligada no meio larga a abertura"
    assert jogo.escada.abertura is None
    assert jogo.jogar(edr.USO_PARA_SUBIR_S * 2) == []
    assert _degrau(caminho) == edr.Degrau(1)


def test_a_identidade_diz_desligado_com_e_sem_degrau(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    edr.gravar_a_chave(APPID_DA_ESCADA, False)
    carga = ij.identidade(APPID_DA_ESCADA, raiz_proc=tmp_path, pastas=[])
    assert (carga["dualsense_nativo"], carga["rota_do_proton"]) == (edr.NATIVO_DESLIGADO, [])
    edr.gravar_a_escada({str(APPID_DA_ESCADA): {
        edr.CABO: edr.Degrau(1, edr.CONFIRMADA, edr.PROVA_GATILHO)}})
    carga = ij.identidade(APPID_DA_ESCADA, raiz_proc=tmp_path, pastas=[])
    assert carga["dualsense_nativo"] == edr.NATIVO_DESLIGADO, CHAVE_POR_JOGO
    assert carga["rota_do_proton"] == [
        {"transporte": edr.CABO, "degrau": "R1", "estado": edr.CONFIRMADA}]
    monkeypatch.setattr(pdj, "jogos_instalados", lambda _home=None: [
        (str(APPID_DA_ESCADA), "Jogo da escada", None)])
    fichas = levantar_censo(home=tmp_path, examinar=False, pontes={}).jogos
    assert [f.como_dicionario()["dualsense_nativo"] for f in fichas] == [edr.NATIVO_DESLIGADO]
    edr.gravar_a_chave(APPID_DA_ESCADA, True)
    assert ij.identidade(APPID_DA_ESCADA, raiz_proc=tmp_path, pastas=[])[
        "dualsense_nativo"] == edr.NATIVO_CONFIRMADO, SO_TIRA_A_AJUDA


def test_trocar_a_chave_do_jogo_em_cena_publica_a_identidade_de_novo(
        monkeypatch: pytest.MonkeyPatch) -> None:
    bus = EventBus()
    fila = bus.subscribe(EventTopic.JOGO_IDENTIDADE)
    controle = SimpleNamespace(uniq="02:fe:00:00:00:01", modo=edr.MODO_DUALSENSE)
    voltas = iter([False, False, True])
    daemon = SimpleNamespace(bus=bus, appid_em_cena=APPID_DA_ESCADA, store=None,
                             _is_stopping=lambda: next(voltas))
    gestos = iter([lambda: False, lambda: edr.gravar_a_chave(APPID_DA_ESCADA, False) and False])
    monkeypatch.setattr(ij, "INTERVALO_S", 0.0)
    monkeypatch.setattr(ij, "_controles", lambda _d: [controle])
    monkeypatch.setattr(ij, "_transportes", lambda _d: ["usb"])
    monkeypatch.setattr(ij, "_gatilho_aceso", lambda _d: next(gestos)())
    monkeypatch.setattr(ij, "identidade", lambda appid, **_kw: {
        "executavel": "Jogo.exe", **edr.campos_da_identidade(appid)})
    asyncio.run(ij.identidade_do_jogo_loop(daemon))  # type: ignore[arg-type]
    cargas = []
    while not fila.empty():
        cargas.append(fila.get_nowait())
    assert [c.get("dualsense_nativo") for c in cargas] == [None, edr.NATIVO_DESLIGADO], CHAVE_POR_JOGO
