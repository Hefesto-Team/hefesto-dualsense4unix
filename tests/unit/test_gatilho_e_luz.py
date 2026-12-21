from __future__ import annotations

import os
from pathlib import Path
import pytest
from hefesto_dualsense4unix.core import sysfs_leds
import json
import pathlib
import sys
from collections.abc import Callable
from itertools import pairwise
from hefesto_dualsense4unix.daemon.subsystems import luz_animada as luz
from hefesto_dualsense4unix.profiles import efeitos_de_luz as fx
from hefesto_dualsense4unix.profiles import estilos_de_jogo
from hefesto_dualsense4unix.profiles.schema import BASES_DA_LUZ
from hefesto_dualsense4unix.profiles.schema import ControllerOverrides
from hefesto_dualsense4unix.profiles.schema import EfeitoDaLuz
from hefesto_dualsense4unix.profiles.schema import LedsConfig
from hefesto_dualsense4unix.profiles.schema import MatchAny
from hefesto_dualsense4unix.profiles.schema import Profile
from hefesto_dualsense4unix.profiles.schema import ler_o_efeito_da_luz
import array
import asyncio
import math
import subprocess
import time
from types import SimpleNamespace
from typing import Any
from typing import cast
from hefesto_dualsense4unix.integrations import energia_do_som as som
from hefesto_dualsense4unix.profiles.schema import BASES_DO_SOM_DA_LUZ
from hefesto_dualsense4unix.profiles.schema import TODAS_AS_BASES_DA_LUZ
from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core.lightbar_gatilho import COMMON_LIGHTBAR_B
from hefesto_dualsense4unix.core.lightbar_gatilho import COMMON_LIGHTBAR_R
from hefesto_dualsense4unix.core.lightbar_gatilho import COMMON_PLAYER_LEDS
from hefesto_dualsense4unix.integrations import temperatura_da_maquina as calor
from hefesto_dualsense4unix.profiles.schema import BASES_DE_AMBIENTE_DA_LUZ
from hefesto_dualsense4unix.profiles.schema import BASES_SEM_COR_DA_LUZ
from dataclasses import dataclass
from dataclasses import replace
from hefesto_dualsense4unix.core import led_control as lc
from hefesto_dualsense4unix.core.controller import OutputSpec
from hefesto_dualsense4unix.core.led_control import DA_PALETA
from hefesto_dualsense4unix.core.led_control import DO_GLOBAL
from hefesto_dualsense4unix.core.led_control import LEGADO
from hefesto_dualsense4unix.core.led_control import PecaDaMesa
from hefesto_dualsense4unix.core.led_control import cores_sem_colisao
from hefesto_dualsense4unix.core.led_control import player_slot_color
import select
import struct
from pydualsense.pydualsense import DSAudio
from pydualsense.pydualsense import DSLight
from pydualsense.pydualsense import DSTrigger
from hefesto_dualsense4unix.core import evdev_reader
from hefesto_dualsense4unix.core import external_leds
from hefesto_dualsense4unix.core.led_control import player_led_pattern
from hefesto_dualsense4unix.daemon.subsystems import gamepad
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager
from hefesto_dualsense4unix.daemon.subsystems.coop import _SecondaryPlayer
from hefesto_dualsense4unix.integrations import uhid_gamepad
from hefesto_dualsense4unix.integrations.uhid_gamepad import _GAME_REPLICA_GRACE_S
from hefesto_dualsense4unix.integrations.uhid_gamepad import HID_MAX_DESCRIPTOR_SIZE
from hefesto_dualsense4unix.integrations.uhid_gamepad import UHID_CLOSE
from hefesto_dualsense4unix.integrations.uhid_gamepad import UHID_OPEN
from hefesto_dualsense4unix.integrations.uhid_gamepad import UHID_OUTPUT
from hefesto_dualsense4unix.integrations.uhid_gamepad import UHID_START
from hefesto_dualsense4unix.integrations.uhid_gamepad import UhidDualSense
from hefesto_dualsense4unix.integrations.uhid_gamepad import _GadgetDoPad
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from tests.unit.apoio_steam_no_fisico_01_o_jogo_ve_p1_a_p4 import P1 as M1
from tests.unit.apoio_steam_no_fisico_01_o_jogo_ve_p1_a_p4 import P2 as M2
from tests.unit.apoio_steam_no_fisico_01_o_jogo_ve_p1_a_p4 import P3 as M3
from tests.unit.apoio_steam_no_fisico_01_o_jogo_ve_p1_a_p4 import P4 as M4
from tests.unit.apoio_steam_no_fisico_01_o_jogo_ve_p1_a_p4 import nascimentos  # noqa: F401
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
import hashlib
import re
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.core.nomes_dos_botoes import DO_EIXO
from hefesto_dualsense4unix.core.nomes_dos_botoes import PECA_DO_BOTAO
from hefesto_dualsense4unix.integrations import cor_do_plastico as cp
from hefesto_dualsense4unix.mods.manifesto import NOME_DA_LUZ
from hefesto_dualsense4unix.mods.manifesto import permissao_valida
from hefesto_dualsense4unix.mods.porta import LUZ_POR_SEGUNDO
from hefesto_dualsense4unix.mods.porta import MODELO_DO_CONTROLE
from hefesto_dualsense4unix.mods.porta import Porta
from hefesto_dualsense4unix.mods.porta import topicos_de_todo_controle_no_servico
from tests.unit.apelidos_de_mentira import ApelidosQueLembram
from tests.unit.apoio_a_coluna_agora_e_o_parar_tudo_vem_do_servico import curto  # noqa: F401
from tests.unit.apoio_a_marca_da_cor_nao_some import _handle_falso
from tests.unit.apoio_a_porta_entrega_as_entradas_de_cada_controle import _Extensao
from tests.unit.apoio_a_porta_entrega_as_entradas_de_cada_controle import _Relogio
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.daemon.subsystems import padroes_de_vibracao as pv
from tests.unit.apoio_o_do_estilo_dos_motores_vai_ao_gatilho import CABO
from tests.unit.apoio_o_do_estilo_dos_motores_vai_ao_gatilho import MODOS
from tests.unit.apoio_o_do_estilo_dos_motores_vai_ao_gatilho import P
from tests.unit.apoio_o_do_estilo_dos_motores_vai_ao_gatilho import RADIO
from tests.unit.apoio_o_do_estilo_dos_motores_vai_ao_gatilho import _estilo
from tests.unit.apoio_o_do_estilo_dos_motores_vai_ao_gatilho import _Mesa
from tests.unit.apoio_o_do_estilo_dos_motores_vai_ao_gatilho import _vibrou
import socket
from dataclasses import field
from hefesto_dualsense4unix.core.trigger_effects import vibration
from hefesto_dualsense4unix.daemon.subsystems import telemetria_do_jogo as tj
from hefesto_dualsense4unix.integrations import telemetria_de_corrida as tc
from hefesto_dualsense4unix.profiles import formas_de_haptica as formas
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles import o_padrao_do_computador as computador
from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
from hefesto_dualsense4unix.core.ds_output_report import BT_REPORT_ID
from hefesto_dualsense4unix.core.ds_output_report import VALID_FLAG1_PLAYER_INDICATOR_CONTROL_ENABLE
from hefesto_dualsense4unix.core.led_control import player_bitmask
from hefesto_dualsense4unix.core.lightbar_gatilho import ATRASO_APOS_A_ULTIMA_CONEXAO_S
from hefesto_dualsense4unix.daemon import connection as conn
from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod
from hefesto_dualsense4unix.daemon.subsystems.identity import ControllerIdentityRegistry
from hefesto_dualsense4unix.daemon.subsystems.identity import make_auto_output_provider
from hefesto_dualsense4unix.utils import xdg_paths
from tests.unit.apoio_backend_multi_controller import _FakeHandle
from tests.unit.apoio_backend_multi_controller import _null_evdev
from collections.abc import Iterable
from collections.abc import Mapping
from unittest import mock
import hefesto_dualsense4unix.core.escritor_cru as _escritor_cru
import hefesto_dualsense4unix.daemon.connection as conn_mod
from hefesto_dualsense4unix.interface.cartao_do_controle import ROTULO_LIGHTBAR_SEGURADA
from hefesto_dualsense4unix.interface.cartao_do_controle import rotulo_lightbar
from hefesto_dualsense4unix.core.escritor_cru import SentinelaDeEscritorCru
from hefesto_dualsense4unix.core.escritor_cru import Veredito
from hefesto_dualsense4unix.core.sysfs_leds import SysfsLedNode
from hefesto_dualsense4unix.daemon.connection import reconnect_loop
from hefesto_dualsense4unix.daemon.connection import registro_de_gatilhos_de
from hefesto_dualsense4unix.daemon.connection import sentinela_de_escritor_cru_de
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.core import evdev_reader as er_mod
from hefesto_dualsense4unix.core import external_leds as leds_mod
from hefesto_dualsense4unix.daemon.subsystems import external_identity as ei_mod
from hefesto_dualsense4unix.daemon.subsystems.external_identity import ExternalIdentityRegistry
from hefesto_dualsense4unix.daemon.subsystems.external_identity import ExternalLedSync
from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.core.backend_pydualsense import _PinnedPyDualSense
from collections import defaultdict
from collections.abc import Iterator
from hefesto_dualsense4unix.app.actions.trigger_specs import get_spec
from hefesto_dualsense4unix.app.actions.trigger_specs import preset_to_positional_params
from hefesto_dualsense4unix.core.trigger_effects import bloco_do_efeito
from hefesto_dualsense4unix.core.trigger_effects import build_from_name
from hefesto_dualsense4unix.core.trigger_effects import off
from hefesto_dualsense4unix.interface.monta import MODO_AUTOMATICO
from hefesto_dualsense4unix.profiles import efeitos_de_imersao as imersoes
from hefesto_dualsense4unix.profiles import efeitos_de_luz as luz_g17
import threading
from hefesto_dualsense4unix.core import physical_report_reader as prr
from hefesto_dualsense4unix.core.ds_output_report import BT_INPUT_CRC_SEED
from hefesto_dualsense4unix.core.ds_output_report import bt_crc32
from hefesto_dualsense4unix.core.physical_report_reader import INPUT_REPORT_BT_SIZE
from hefesto_dualsense4unix.core.physical_report_reader import TRIGGER_ESTADO_DISPAROU
from hefesto_dualsense4unix.core.physical_report_reader import PhysicalReportReader
from hefesto_dualsense4unix.core.physical_report_reader import extract_estado_do_gatilho
from collections.abc import MutableMapping
import structlog
from hefesto_dualsense4unix.core.trigger_effects import TriggerMode
from hefesto_dualsense4unix.profiles.estilos_de_jogo import ESTILOS as ESTILOS_G20
from hefesto_dualsense4unix.profiles.estilos_de_jogo import POR_CHAVE
from hefesto_dualsense4unix.profiles.schema import BASES_DOS_PERIFERICOS_DA_LUZ
from hefesto_dualsense4unix.profiles import efeitos_de_imersao as ei
from unittest.mock import patch
from hefesto_dualsense4unix.core.backend_pydualsense import _DesiredOutput
from hefesto_dualsense4unix.integrations.cor_do_plastico import TABELA
from hefesto_dualsense4unix.integrations.cor_do_plastico import tom_da_luz
from hefesto_dualsense4unix.integrations.cor_do_plastico import tom_da_luz_do_nome
from pydantic import ValidationError
from hefesto_dualsense4unix.core.trigger_effects import FREQUENCIA_PADRAO_DA_VIBRACAO_POR_POSICAO
from hefesto_dualsense4unix.core.trigger_effects import _flatten_multi_position
from hefesto_dualsense4unix.profiles.schema import TriggerConfig
from hefesto_dualsense4unix.app.actions.trigger_specs import PRESETS
from hefesto_dualsense4unix.app.actions.trigger_specs import PRESETS_ANTIGOS
from hefesto_dualsense4unix.app.ipc_bridge import ATENDEU
from hefesto_dualsense4unix.app.ipc_bridge import PARADO
from hefesto_dualsense4unix.app.ipc_bridge import Desfecho
from hefesto_dualsense4unix.core.trigger_effects import MODOS_DE_DEPURACAO
from hefesto_dualsense4unix.core.trigger_effects import PRESET_FACTORIES
from hefesto_dualsense4unix.core.trigger_effects import custom
from hefesto_dualsense4unix.app.actions.trigger_specs import TriggerPresetSpec
from hefesto_dualsense4unix.app.draft_config import DraftConfig
from hefesto_dualsense4unix.profiles.schema import MatchCriteria
from hefesto_dualsense4unix.profiles.schema import TriggersConfig


def _build_fake_leds(root: Path, *, mac: str, prefix: str = "input88", players: int = 5) -> Path:
    dev = root / "devices" / "hid0"
    leds_real = dev / "leds"
    (dev).mkdir(parents=True)
    (dev / "uevent").write_text(
        f"HID_ID=0005:0000054C:00000CE6\nHID_NAME=DualSense Wireless Controller\nHID_UNIQ={mac}\n"
    )
    leds_class = root / "class" / "leds"
    leds_class.mkdir(parents=True)

    def _mk_led(name: str, attrs: dict[str, str]) -> None:
        d = leds_real / name
        d.mkdir(parents=True)
        for attr, val in attrs.items():
            (d / attr).write_text(val)
        (leds_class / name).symlink_to(d)

    _mk_led(f"{prefix}:rgb:indicator", {"multi_intensity": "0 0 255", "brightness": "255"})
    for i in range(1, players + 1):
        _mk_led(f"{prefix}:white:player-{i}", {"brightness": "0"})
    return leds_class


@pytest.fixture
def fake_leds(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    leds_class = _build_fake_leds(tmp_path, mac="AA:BB:CC:00:00:01")
    monkeypatch.setattr(sysfs_leds, "LEDS_ROOT", str(leds_class))
    return leds_class


def test_norm_mac_strips_colons_and_lowercases() -> None:
    assert sysfs_leds.norm_mac("AA:BB:CC:00:00:01") == "aabbcc000001"
    assert sysfs_leds.norm_mac("aabbcc000001") == "aabbcc000001"
    assert sysfs_leds.norm_mac(None) is None
    assert sysfs_leds.norm_mac("") is None
    assert sysfs_leds.norm_mac("ghijkl") is None
    assert sysfs_leds.norm_mac("/dev/hidraw5") == "deda5"


def test_discover_keys_by_normalized_mac(fake_leds: Path) -> None:
    found = sysfs_leds.discover()
    assert set(found) == {"aabbcc000001"}
    node = found["aabbcc000001"]
    assert node.indicator_dir.endswith("input88:rgb:indicator")
    assert len(node.player_dirs) == 5


def test_discover_falls_back_to_uniq_when_no_hid_uniq(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dev = tmp_path / "devices" / "hid0"
    (dev / "input" / "input88").mkdir(parents=True)
    (dev / "uevent").write_text("HID_NAME=DualSense Wireless Controller\n")
    (dev / "input" / "input88" / "uniq").write_text("aa:bb:cc:00:00:01\n")
    leds_real = dev / "leds" / "input88:rgb:indicator"
    leds_real.mkdir(parents=True)
    (leds_real / "multi_intensity").write_text("0 0 0")
    (leds_real / "brightness").write_text("0")
    leds_class = tmp_path / "class" / "leds"
    leds_class.mkdir(parents=True)
    (leds_class / "input88:rgb:indicator").symlink_to(leds_real)
    monkeypatch.setattr(sysfs_leds, "LEDS_ROOT", str(leds_class))

    found = sysfs_leds.discover()
    assert set(found) == {"aabbcc000001"}


def test_set_rgb_writes_intensity_and_full_brightness(fake_leds: Path) -> None:
    node = sysfs_leds.discover()["aabbcc000001"]
    assert node.set_rgb(255, 90, 0) is True
    assert Path(node._multi_intensity).read_text() == "255 90 0"
    assert Path(node._indicator_brightness).read_text() == "255"


def test_set_rgb_clamps_out_of_range(fake_leds: Path) -> None:
    node = sysfs_leds.discover()["aabbcc000001"]
    assert node.set_rgb(999, -5, 256) is True
    assert Path(node._multi_intensity).read_text() == "255 0 255"


def test_set_players_maps_bits_to_brightness(fake_leds: Path) -> None:
    node = sysfs_leds.discover()["aabbcc000001"]
    assert node.set_players((True, False, True, False, True)) is True
    vals = [Path(d, "brightness").read_text() for d in node.player_dirs]
    assert vals == ["1", "0", "1", "0", "1"]


def test_writable_reflects_permission(fake_leds: Path) -> None:
    node = sysfs_leds.discover()["aabbcc000001"]
    assert node.writable() is True
    os.chmod(node._multi_intensity, 0o444)
    assert node.writable() is False


def test_discover_empty_when_no_nodes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    empty = tmp_path / "class" / "leds"
    empty.mkdir(parents=True)
    monkeypatch.setattr(sysfs_leds, "LEDS_ROOT", str(empty))
    assert sysfs_leds.discover() == {}


def _conta_writes(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    calls = {"n": 0}
    original = sysfs_leds.SysfsLedNode._write

    def _contando(path: str, data: str) -> bool:
        calls["n"] += 1
        return original(path, data)

    monkeypatch.setattr(sysfs_leds.SysfsLedNode, "_write", staticmethod(_contando))
    return calls


def test_set_rgb_igual_pula_o_filesystem(
    fake_leds: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    node = sysfs_leds.discover()["aabbcc000001"]
    calls = _conta_writes(monkeypatch)

    assert node.set_rgb(0, 0, 153) is True
    assert calls["n"] == 1
    assert node.set_rgb(0, 0, 153) is True
    assert calls["n"] == 1
    assert node.set_rgb(153, 0, 0) is True
    assert calls["n"] == 2


def test_brightness_divergente_volta_a_ser_escrito(
    fake_leds: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    node = sysfs_leds.discover()["aabbcc000001"]
    Path(node._indicator_brightness).write_text("0")
    calls = _conta_writes(monkeypatch)
    assert node.set_rgb(0, 0, 153) is True
    assert calls["n"] == 2
    assert Path(node._indicator_brightness).read_text().strip() == "255"


def test_invalidate_cache_forca_a_proxima_escrita(
    fake_leds: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    node = sysfs_leds.discover()["aabbcc000001"]
    calls = _conta_writes(monkeypatch)
    node.set_rgb(0, 0, 153)
    node.invalidate_cache()
    node.set_rgb(0, 0, 153)
    assert calls["n"] == 2


def test_o_no_diz_a_ultima_cor_que_escreveu_e_o_estado_a_le(fake_leds: Path) -> None:
    from hefesto_dualsense4unix.daemon.ipc_handlers import _a_escrita_do_no

    node = sysfs_leds.discover()["aabbcc000001"]
    assert _a_escrita_do_no(node) is None
    node.set_rgb(10, 20, 30)
    assert _a_escrita_do_no(node) == (10, 20, 30)
    node.set_rgb(0, 0, 153)
    assert _a_escrita_do_no(node) == (0, 0, 153)
    node.invalidate_cache()
    assert _a_escrita_do_no(node) is None


def test_set_rgb_falho_nao_cacheia_e_retenta(
    fake_leds: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    node = sysfs_leds.discover()["aabbcc000001"]
    os.chmod(node._multi_intensity, 0o444)
    assert node.set_rgb(10, 20, 30) is False
    os.chmod(node._multi_intensity, 0o644)
    calls = _conta_writes(monkeypatch)
    assert node.set_rgb(10, 20, 30) is True
    assert calls["n"] == 1
    assert Path(node._multi_intensity).read_text() == "10 20 30"


def test_no_recriado_escreve_naturalmente(fake_leds: Path) -> None:
    node1 = sysfs_leds.discover()["aabbcc000001"]
    assert node1.set_rgb(0, 0, 153) is True
    node2 = sysfs_leds.discover()["aabbcc000001"]
    assert node2._last_write is None
    assert node2.set_rgb(0, 0, 153) is True
    assert Path(node2._multi_intensity).read_text() == "0 0 153"


RAIZ = pathlib.Path(__file__).resolve().parents[2]


for _p in (str(RAIZ / "src"), str(RAIZ / "src" / "hefesto_dualsense4unix" / "interface")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


UNIQ = "aa:bb:cc:00:00:01"


CHAVE = "aabbcc000001"


MESA = [{"pref": "p1", "uniq": UNIQ, "jogador": 1, "cor": "white",
         "nome": "White", "via": "USB", "transporte": "usb"}]


ACESO = {"uniq": UNIQ, "index": 0, "transport": "usb", "connected": True,
         "player": 1, "player_slot": 1, "is_primary": True,
         "lightbar_rgb": [0, 0, 255], "lightbar_on": True,
         "lightbar_source": "sysfs"}


FORA_DA_GUIA = (40, 80, 180)


@pytest.fixture
def a04():
    from pacotes import a04_iluminacao

    return a04_iluminacao


@pytest.fixture
def pac():
    import pacotes

    return pacotes


def _ctx(pac, *, perfil="regua", aceso=None):
    corpo = dict(ACESO)
    if aceso is not None:
        corpo.update(aceso)
    return pac.Contexto(state={"active_profile": perfil},
                        mesa=list(MESA), conectados=[corpo], estados={})


class PonteDeMentira:
    def __init__(self) -> None:
        self.corpo = {"aplicado_em": [UNIQ], "guardado_em": []}
        self.chamadas: list[tuple[str, tuple, dict]] = []

    def __getattr__(self, nome: str):
        def registrar(*args, **kwargs):
            self.chamadas.append((nome, args, kwargs))
            return True if nome == "chamar" else self.corpo

        return registrar


def _semear(nome: str, *, campos: dict | None = None, brilho_global: float = 1.0):
    from hefesto_dualsense4unix.profiles.loader import save_profile
    from hefesto_dualsense4unix.profiles.schema import (
        ControllerOverrides,
        LedsConfig,
        MatchAny,
        Profile,
    )

    prof = Profile(
        name=nome,
        match=MatchAny(),
        leds=LedsConfig(lightbar=FORA_DA_GUIA, lightbar_brightness=brilho_global),
        controllers={CHAVE: ControllerOverrides(leds=LedsConfig(**(campos or {})))},
    )
    return save_profile(prof, origem="regua")


def _do_disco(caminho) -> dict:
    return json.loads(pathlib.Path(caminho).read_text(encoding="utf-8"))


def _cor_no_disco(caminho) -> list | None:
    dado = _do_disco(caminho)
    return ((dado.get("controllers") or {}).get(CHAVE, {}).get("leds") or {}).get("lightbar")


def test_clicar_num_tom_grava_a_cor_no_override_do_usuario(pac, a04):
    caminho = _semear("regua", campos={"lightbar_brightness": 0.49})
    assert _cor_no_disco(caminho) is None, "o semeado tem de nascer SEM cor"

    a04.cor(_ctx(pac), {"uniq": UNIQ, "hex": "FF8000",
                        "tipo": "button", "evento": "click"}, PonteDeMentira())

    assert _cor_no_disco(caminho) == [255, 128, 0]


def test_a_cor_gravada_leva_a_procedencia_do_numero_de_hoje(pac, a04):
    caminho = _semear("regua")
    a04.cor(_ctx(pac), {"uniq": UNIQ, "hex": "FF8000",
                        "tipo": "button", "evento": "click"}, PonteDeMentira())

    leds = _do_disco(caminho)["controllers"][CHAVE]["leds"]
    assert leds["lightbar_para_o_numero"] == 1


def test_gravar_a_cor_preserva_o_brilho_que_ja_estava(pac, a04):
    caminho = _semear("regua", campos={"lightbar_brightness": 0.49})
    a04.cor(_ctx(pac), {"uniq": UNIQ, "hex": "FF8000",
                        "tipo": "button", "evento": "click"}, PonteDeMentira())

    leds = _do_disco(caminho)["controllers"][CHAVE]["leds"]
    assert leds["lightbar_brightness"] == pytest.approx(0.49)
    assert leds["lightbar"] == [255, 128, 0]


def test_apagar_a_barra_pelo_trilho_tambem_grava(pac, a04):
    caminho = _semear("regua", campos={"lightbar": [255, 128, 0]})
    a04.brilho(_ctx(pac), {"uniq": UNIQ, "valor": "0",
                           "tipo": "input", "evento": "change"}, PonteDeMentira())

    leds = _do_disco(caminho)["controllers"][CHAVE]["leds"]
    assert leds["lightbar_brightness"] == 0.0
    assert _cor_no_disco(caminho) == [255, 128, 0]


def test_o_trilho_de_brilho_nao_grava_cor(pac, a04):
    caminho = _semear("regua", campos={"lightbar_brightness": 0.5})
    a04.brilho(_ctx(pac), {"uniq": UNIQ, "valor": "70",
                           "tipo": "input", "evento": "change"}, PonteDeMentira())

    assert _cor_no_disco(caminho) is None


def _rgb_que_saiu(ponte: PonteDeMentira) -> tuple:
    nome, args, _kwargs = ponte.chamadas[-1]
    assert nome == "led_set_detalhado", ponte.chamadas
    return tuple(args[0])


def test_o_trilho_manda_a_cor_do_disco_e_nao_a_luz_acesa(pac, a04):
    _semear("regua", campos={"lightbar": list(FORA_DA_GUIA),
                             "lightbar_brightness": 0.5})
    ponte = PonteDeMentira()
    a04.brilho(_ctx(pac, aceso={"lightbar_rgb": [20, 40, 90]}),
               {"uniq": UNIQ, "valor": "70", "tipo": "input", "evento": "change"},
               ponte)

    assert _rgb_que_saiu(ponte) == FORA_DA_GUIA
    assert ponte.chamadas[-1][2]["brightness"] == pytest.approx(0.70)


def test_arrastar_dez_vezes_nao_escurece_a_cor(pac, a04):
    _semear("regua", campos={"lightbar": list(FORA_DA_GUIA),
                             "lightbar_brightness": 0.5})
    aceso = [20, 40, 90]
    for _ in range(10):
        ponte = PonteDeMentira()
        a04.brilho(_ctx(pac, aceso={"lightbar_rgb": list(aceso)}),
                   {"uniq": UNIQ, "valor": "50", "tipo": "input",
                    "evento": "change"}, ponte)
        saiu = _rgb_que_saiu(ponte)
        aceso = [max(0, min(255, int(c * 0.5))) for c in saiu]

    assert saiu == FORA_DA_GUIA
    assert aceso == [20, 40, 90], "a barra escureceu de volta em volta"


def test_a_cor_guardada_le_o_cru_e_devolve_none_quando_nao_ha(a04):
    assert a04._a_cor_guardada({}, UNIQ) is None
    assert a04._a_cor_guardada({"controllers": {CHAVE: {"leds": {}}}}, UNIQ) is None
    assert a04._a_cor_guardada(
        {"controllers": {CHAVE: {"leds": {"lightbar_brightness": 0.5}}}}, UNIQ) is None
    assert a04._a_cor_guardada(
        {"controllers": {CHAVE: {"leds": {"lightbar": [1, 2, 3]}}}}, UNIQ) == (1, 2, 3)


def test_perfil_ativo_sem_arquivo_no_disco_nao_derruba_o_gesto(pac, a04):
    ponte = PonteDeMentira()
    a04.cor(_ctx(pac, perfil="perfil-que-nao-existe"),
            {"uniq": UNIQ, "hex": "FF8000", "tipo": "button", "evento": "click"},
            ponte)

    assert _rgb_que_saiu(ponte) == (255, 128, 0)


RGB = tuple[int, int, int]


VERMELHO: RGB = (255, 0, 0)


JOGADORES = [f"aa:bb:cc:00:00:0{n}" for n in range(1, 5)]


RITMOS = range(1, 11)


PISO = {
    "respirar": fx.PISO_DO_RESPIRAR,
    "piscar": fx.PISO_DO_PISCAR,
    "batimento": fx.PISO_DA_BATIDA,
    "chama": fx.PISO_DA_CHAMA,
}


PASSO_S = 0.005


def _efeito(base: str, ritmo: int = 4, cor: RGB = VERMELHO) -> EfeitoDaLuz:
    cores: tuple[RGB, ...] = () if base == "arco-iris" else (cor,)
    return EfeitoDaLuz(base, cores, ritmo)


def _brilho(cor: RGB) -> float:
    return max(cor) / 255


def _subidas(tempos: list[float]) -> int:
    mais = 0
    for i, inicio in enumerate(tempos):
        dentro = sum(1 for t in tempos[i:] if t - inicio < 1.0 - 1e-6)
        mais = max(mais, dentro)
    return mais


def _quando_sobe(brilhos: list[float], piso: float) -> list[float]:
    meio = (piso + 1.0) / 2
    folga = 0.1 * (1.0 - piso)
    embaixo, fora = False, []
    for i, b in enumerate(brilhos):
        if b <= meio - folga:
            embaixo = True
        elif embaixo and b >= meio + folga:
            embaixo = False
            fora.append(i * PASSO_S)
    return fora


def _curva(base: str, ritmo: int, semente: int = 0, segundos: float = 24.0):
    efeito = _efeito(base, ritmo)
    n = int(segundos / PASSO_S)
    return [
        _brilho(fx.cor_no_instante(efeito, i * PASSO_S, 0, semente))
        for i in range(n)
    ]


def test_a_lista_tem_as_tres_novas_e_o_motor_sabe_desenhar_cada_uma() -> None:
    assert set(BASES_DA_LUZ) == {"respirar", "piscar", "arco-iris", "batimento", "chama", "mare",
                                 "onda", "relampago"}
    for base in BASES_DA_LUZ:
        texto = f"{base};FF0000;4" if base != "arco-iris" else f"{base};;4"
        efeito = ler_o_efeito_da_luz(texto)
        assert efeito is not None, f"{base}: o perfil tem de aceitar a base"
        cor = fx.cor_no_instante(efeito, 1.234)
        assert len(cor) == 3 and all(0 <= c <= 255 for c in cor)


@pytest.mark.parametrize("base", sorted(PISO))
@pytest.mark.parametrize("ritmo", RITMOS)
def test_nenhum_efeito_passa_de_tres_subidas_por_segundo(base: str, ritmo: int) -> None:
    subidas = _subidas(_quando_sobe(_curva(base, ritmo), PISO[base]))
    assert subidas <= 3, f"{base} no ritmo {ritmo}: {subidas} subidas em 1 s"


@pytest.mark.parametrize("base", sorted(PISO))
def test_todo_efeito_tem_piso_e_nunca_apaga_a_barra(base: str) -> None:
    for ritmo in RITMOS:
        curva = _curva(base, ritmo, segundos=12.0)
        piso = PISO[base]
        assert min(curva) >= piso - 0.01, f"{base} no ritmo {ritmo}: {min(curva)}"
        assert max(curva) > 0.95 or base == "chama"


def test_o_piscar_no_ritmo_mais_alto_chega_aos_tres_por_segundo_e_nao_passa() -> None:
    subidas = _subidas(_quando_sobe(_curva("piscar", 10), fx.PISO_DO_PISCAR))
    assert subidas == 3


def test_a_batida_do_coracao_tem_duas_subidas_por_segundo() -> None:
    normal = _subidas(_quando_sobe(_curva("batimento", 10), fx.PISO_DA_BATIDA))
    assert normal == 2
    assert fx.periodo_da_batida_s(10) == pytest.approx(1.0)


def test_o_piscar_tem_borda_suave_de_150_ms() -> None:
    for ritmo in RITMOS:
        curva = _curva("piscar", ritmo, segundos=6.0)
        piso, topo = min(curva), max(curva)
        dez, noventa = piso + 0.05 * (topo - piso), piso + 0.95 * (topo - piso)
        subindo: float | None = None
        durou: list[float] = []
        for i in range(1, len(curva)):
            if curva[i - 1] < dez <= curva[i]:
                subindo = i * PASSO_S
            if subindo is not None and curva[i - 1] < noventa <= curva[i]:
                durou.append(i * PASSO_S - subindo)
                subindo = None
        assert durou and min(durou) >= 0.10, f"ritmo {ritmo}: a subida levou {min(durou or [0])}"


@pytest.mark.parametrize("ritmo", RITMOS)
def test_o_piscar_vermelho_nunca_chega_ao_preto(ritmo: int) -> None:
    efeito = _efeito("piscar", ritmo)
    cores = [fx.cor_no_instante(efeito, i * PASSO_S) for i in range(int(8 / PASSO_S))]
    assert (0, 0, 0) not in cores
    assert min(c[0] for c in cores) >= round(fx.PISO_DO_PISCAR * 255)


def test_o_piscar_troca_de_cor_so_com_a_luz_no_piso() -> None:
    efeito = EfeitoDaLuz("piscar", (VERMELHO, (0, 0, 255)), 5)
    vistas = [fx.cor_no_instante(efeito, i * PASSO_S) for i in range(int(6 / PASSO_S))]
    for antes, depois in pairwise(vistas):
        if (antes[0] > 0) != (depois[0] > 0) and max(antes + depois) > 0.16 * 255:
            pytest.fail(f"a cor trocou no alto: {antes} -> {depois}")
    assert {c[0] > 0 for c in vistas} == {True, False}, "as duas cores aparecem"


@pytest.mark.parametrize("ritmo", RITMOS)
def test_as_quatro_cores_do_arco_iris_no_mesmo_instante_ficam_a_mais_de_90(ritmo: int) -> None:
    efeito = _efeito("arco-iris", ritmo)
    for i in range(0, 400):
        t = i * 0.1
        quatro = [fx.cor_no_instante(efeito, t, posicao) for posicao in range(4)]
        pior = min(
            estilos_de_jogo._distancia(a, b) for k, a in enumerate(quatro) for b in quatro[k + 1:]
        )
        assert pior >= estilos_de_jogo.DISTANCIA_MINIMA, f"t={t}: {quatro}"


def test_a_volta_do_arco_iris_dura_ao_menos_8_s_em_todo_ritmo() -> None:
    assert all(fx.periodo_do_arco_iris_s(r) >= 8.0 for r in RITMOS)
    assert fx.periodo_do_arco_iris_s(10) < fx.periodo_do_arco_iris_s(1)


def test_o_arco_iris_defasa_um_quarto_de_volta_por_controle() -> None:
    efeito = _efeito("arco-iris", 5)
    volta = fx.periodo_do_arco_iris_s(5)
    for posicao in range(1, 4):
        a = fx.cor_no_instante(efeito, 0.0, posicao)
        b = fx.cor_no_instante(efeito, posicao * volta / 4, 0)
        assert all(abs(x - y) <= 1 for x, y in zip(a, b, strict=True)), (posicao, a, b)


def test_a_chama_com_a_mesma_semente_da_a_mesma_curva() -> None:
    a = _curva("chama", 6, semente=1234, segundos=12.0)
    b = _curva("chama", 6, semente=1234, segundos=12.0)
    c = _curva("chama", 6, semente=999, segundos=12.0)
    assert a == b
    assert a != c, "outra semente passeia por outro caminho"


def test_a_chama_fica_entre_06_e_10_e_muda_no_maximo_uma_vez_por_segundo() -> None:
    for ritmo in RITMOS:
        curva = _curva("chama", ritmo, semente=77, segundos=20.0)
        assert min(curva) >= fx.PISO_DA_CHAMA - 0.01 and max(curva) <= 1.0
    assert fx.troca_da_chama_s(10) == 1.0


def test_a_mare_anda_ate_30_graus_e_volta_ao_fim_do_periodo() -> None:
    assert fx.deslocamento_da_mare(0.0, 8.0) == pytest.approx(0.0)
    assert fx.deslocamento_da_mare(4.0, 8.0) == pytest.approx(30 / 360)
    assert fx.deslocamento_da_mare(8.0, 8.0) == pytest.approx(0.0, abs=1e-12)
    assert fx.periodo_da_mare_s(10) == 8.0


@pytest.mark.parametrize("chave", sorted(set(estilos_de_jogo.POR_CHAVE) - estilos_de_jogo.SEM_COR))
def test_a_mare_nao_aproxima_dois_controles_alem_da_distancia_minima(chave: str) -> None:
    base = estilos_de_jogo.as_quatro(chave)
    piso = min(
        estilos_de_jogo._distancia(a, b) for i, a in enumerate(base) for b in base[i + 1:]
    )
    chao = min(estilos_de_jogo.DISTANCIA_MINIMA, piso)
    amplitude = fx.amplitude_da_mare(base)
    for i in range(0, 161):
        t = i * 0.1
        agora = [
            fx.cor_no_instante(_efeito("mare", 10, cor), t, amplitude=amplitude) for cor in base
        ]
        pior = min(
            estilos_de_jogo._distancia(a, b) for k, a in enumerate(agora) for b in agora[k + 1:]
        )
        assert pior >= chao - 3, f"{chave} t={t}: {pior} < {chao}"


def test_a_mare_inteira_aproximaria_os_controles_de_algum_estilo() -> None:
    quedas = 0
    for chave in set(estilos_de_jogo.POR_CHAVE) - estilos_de_jogo.SEM_COR:
        base = estilos_de_jogo.as_quatro(chave)
        chao = min(
            estilos_de_jogo.DISTANCIA_MINIMA,
            min(estilos_de_jogo._distancia(a, b) for i, a in enumerate(base) for b in base[i + 1:]),
        )
        agora = [fx.cor_no_instante(_efeito("mare", 10, cor), 4.0) for cor in base]
        pior = min(
            estilos_de_jogo._distancia(a, b) for k, a in enumerate(agora) for b in agora[k + 1:]
        )
        quedas += pior < chao - 3
    assert quedas >= 1


def test_um_controle_so_em_mare_anda_os_30_graus_inteiros() -> None:
    assert fx.amplitude_da_mare([VERMELHO]) == 1.0
    assert fx.amplitude_da_mare([]) == 1.0


def _perfil(efeitos: dict[str, str] | str | None) -> Profile:
    if isinstance(efeitos, dict):
        por_controle = {
            u.replace(":", ""): ControllerOverrides(leds=LedsConfig(efeito=e))
            for u, e in efeitos.items()
        }
        return Profile(name="regua", match=MatchAny(), controllers=por_controle)
    return Profile(name="regua", match=MatchAny(), leds=LedsConfig(efeito=efeitos))


def test_o_plano_da_o_lugar_e_uma_semente_estavel_a_cada_controle() -> None:
    plano = luz.plano_do_perfil(
        _perfil("chama;FF8800;5"), JOGADORES, mesa_em_economia=False, em_economia=frozenset()
    )
    assert [plano[u].posicao for u in JOGADORES] == [0, 1, 2, 3]
    assert len({plano[u].semente for u in JOGADORES}) == 4
    de_novo = luz.plano_do_perfil(
        _perfil("chama;FF8800;5"), JOGADORES, mesa_em_economia=False, em_economia=frozenset()
    )
    assert {u: p.semente for u, p in plano.items()} == {u: p.semente for u, p in de_novo.items()}


def test_o_plano_encurta_a_mare_de_quem_se_aproximaria_dos_outros() -> None:
    base = estilos_de_jogo.as_quatro("point_and_click")
    efeitos = {
        u: "mare;{:02X}{:02X}{:02X};10".format(*cor) for u, cor in zip(JOGADORES, base, strict=True)
    }
    plano = luz.plano_do_perfil(
        _perfil(efeitos), JOGADORES, mesa_em_economia=False, em_economia=frozenset()
    )
    assert len(plano) == 4
    assert all(p.amplitude < 1.0 for p in plano.values())
    assert len({p.amplitude for p in plano.values()}) == 1, "os quatro andam o mesmo ângulo"


def _tocar(
    efeito: str, segundos: float, mexe: Callable[[float], None] | None = None
) -> list[tuple[float, RGB]]:
    escritos: list[tuple[float, RGB]] = []
    relogio = {"t": 0.0}
    motor = luz.LuzAnimada(lambda _u, cor: escritos.append((relogio["t"], cor)), lambda _u: None)
    plano = luz.plano_do_perfil(
        _perfil(efeito), JOGADORES[:1], mesa_em_economia=False, em_economia=frozenset()
    )
    for i in range(int(segundos * 30)):
        relogio["t"] = 1000.0 + i / 30
        if mexe is not None:
            mexe(i / 30)
        motor.tique(relogio["t"], plano)
    return escritos


def _saltos_e_subidas(escritos: list[tuple[float, RGB]]) -> tuple[float, int]:
    brilhos = [_brilho(c) for _t, c in escritos]
    saltos = max(abs(b - a) for a, b in pairwise(brilhos))
    tempos = _quando_sobe_em_quadros(escritos)
    return saltos, _subidas(tempos)


def _quando_sobe_em_quadros(escritos: list[tuple[float, RGB]]) -> list[float]:
    brilhos = [_brilho(c) for _t, c in escritos]
    meio, folga = (fx.PISO_DO_PISCAR + 1.0) / 2, 0.1 * (1.0 - fx.PISO_DO_PISCAR)
    embaixo, tempos = False, []
    for (t, _c), b in zip(escritos, brilhos, strict=True):
        if b <= meio - folga:
            embaixo = True
        elif embaixo and b >= meio + folga:
            embaixo = False
            tempos.append(t)
    return tempos


def test_o_motor_anima_o_piscar_do_ritmo_10_com_tres_subidas_por_segundo() -> None:
    _saltos, subidas = _saltos_e_subidas(_tocar("piscar;FF0000;10", 6.0))
    assert subidas == 3, "o piscar do ritmo 10 sobe 3 vezes por segundo, o teto WCAG"


def test_o_arco_iris_do_motor_mostra_uma_cor_por_controle() -> None:
    plano = luz.plano_do_perfil(
        _perfil("arco-iris;;5"), JOGADORES, mesa_em_economia=False, em_economia=frozenset()
    )
    quadros: dict[str, RGB] = {}
    motor = luz.LuzAnimada(lambda u, cor: quadros.__setitem__(u, cor), lambda _u: None)
    motor.tique(50.0, plano)
    assert len(quadros) == 4 and len(set(quadros.values())) == 4


@pytest.mark.parametrize("base", sorted(fx.BASES_DO_RELOGIO_COMUM))
@pytest.mark.parametrize("atraso", [0.5, 2.0, 3.7])
def test_quem_entra_depois_segue_o_relogio_da_mesa(base: str, atraso: float) -> None:
    texto = "arco-iris;;10" if base == "arco-iris" else "mare;FF0000,0000FF;10"
    plano = luz.plano_do_perfil(
        _perfil(texto), JOGADORES[:2], mesa_em_economia=False, em_economia=frozenset()
    )
    quadros: dict[str, RGB] = {}
    motor = luz.LuzAnimada(lambda u, cor: quadros.__setitem__(u, cor), lambda _u: None)
    primeiro, segundo = JOGADORES[:2]
    motor.tique(100.0, {primeiro: plano[primeiro]})
    agora = 100.0 + atraso
    motor.tique(agora, plano)
    efeito = plano[primeiro].efeito
    for uniq in (primeiro, segundo):
        dele = plano[uniq]
        esperado = luz.cor_com_o_brilho(
            fx.cor_no_instante(efeito, atraso, dele.posicao, dele.semente, dele.amplitude),
            dele.brilho,
        )
        assert quadros[uniq] == esperado, (uniq, quadros[uniq], esperado)


sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))


LARANJA: RGB = (255, 128, 0)


PASSO_S_G4 = 1 / 60


MICROFONE = "alsa_input.usb-forjado-00.mono-fallback"


def _subidas_g4(brilhos: list[float], piso: float = 0.25) -> list[float]:
    meio = (piso + 1.0) / 2
    folga = 0.1 * (1.0 - piso)
    embaixo, fora = False, []
    for i, b in enumerate(brilhos):
        if b <= meio - folga:
            embaixo = True
        elif embaixo and b >= meio + folga:
            embaixo = False
            fora.append(i * PASSO_S_G4)
    return fora


def _mais_em_um_segundo(tempos: list[float]) -> int:
    mais = 0
    for i, inicio in enumerate(tempos):
        mais = max(mais, sum(1 for t in tempos[i:] if t - inicio < 1.0 - 1e-6))
    return mais


def _tocar_g4(estado: fx.AoSom, nivel_por_passo: list[float], agudos: float = 0.0) -> list[RGB]:
    return [estado.andar(fx.Entrada(som=(n, agudos)), i * PASSO_S_G4)
            for i, n in enumerate(nivel_por_passo)]


def test_ao_som_esta_fora_das_oito_que_se_criam_e_o_perfil_a_le() -> None:
    assert BASES_DO_SOM_DA_LUZ == ("ao-som",)
    assert "ao-som" in TODAS_AS_BASES_DA_LUZ
    assert ler_o_efeito_da_luz("ao-som;FF8000;5") == EfeitoDaLuz("ao-som", ((255, 128, 0),), 5)
    assert ler_o_efeito_da_luz("ao-som;;5") is None, "os graves levam a cor escolhida"
    assert fx.cor_no_instante(EfeitoDaLuz("ao-som", (LARANJA,), 5), 3.0) == LARANJA


def test_um_som_em_pulsos_da_brilho_que_sobe_e_desce_e_nunca_preto() -> None:
    estado = fx.AoSom(LARANJA, 5)
    pulsos = ([1.0] * 30 + [0.0] * 60) * 3
    quadros = _tocar_g4(estado, pulsos)
    brilho = [max(q) / 255 for q in quadros]
    assert max(brilho) > 0.95, "o pulso leva a barra à cor cheia"
    assert min(brilho) < 0.4, "e entre pulsos a barra volta para perto do piso"
    assert min(brilho) >= fx.PISO_DO_ACENDE - 0.01, "mas nunca preta"
    assert all(q != (0, 0, 0) for q in quadros)
    assert len(_subidas_g4(brilho)) == 3, "uma subida por pulso"


def test_o_brilho_sobe_depressa_e_desce_devagar() -> None:
    estado = fx.AoSom(LARANJA, 3)
    subindo = [max(q) / 255 for q in _tocar_g4(estado, [1.0] * 40)]
    sobe = next(i for i, b in enumerate(subindo) if b >= 0.9) * PASSO_S_G4
    descendo = [max(q) / 255 for q in [estado.andar(fx.Entrada(som=(0.0, 0.0)), (40 + i) * PASSO_S_G4)
                                       for i in range(120)]]
    desce = next(i for i, b in enumerate(descendo) if b <= 0.4) * PASSO_S_G4
    assert sobe < 0.3, sobe
    assert desce > 2 * sobe, (sobe, desce)


def test_a_cauda_encurta_com_o_ritmo() -> None:
    assert fx.descida_do_som_s(1) > fx.descida_do_som_s(5) > fx.descida_do_som_s(10)


def test_os_graves_deixam_a_cor_escolhida_e_os_agudos_a_puxam_para_o_branco() -> None:
    graves = fx.AoSom(LARANJA, 5)
    agudos = fx.AoSom(LARANJA, 5)
    cheio = [1.0] * 180
    cor_g = _tocar_g4(graves, cheio, agudos=0.0)[-1]
    cor_a = _tocar_g4(agudos, cheio, agudos=1.0)[-1]
    assert cor_g == LARANJA
    assert cor_a[2] > 120 and cor_a[1] > cor_g[1], "os agudos esbranquiçam"
    assert cor_a != (255, 255, 255), "mas a barra não vira só branca"


def test_a_cor_dos_agudos_nao_pisca_a_cada_pancada() -> None:
    estado = fx.AoSom(LARANJA, 5)
    entradas = [(1.0, 1.0 if (i // 7) % 2 else 0.0) for i in range(240)]
    quadros = [estado.andar(fx.Entrada(som=e), i * PASSO_S_G4) for i, e in enumerate(entradas)]
    saltos = [abs(a[2] - b[2]) for a, b in pairwise(quadros)]
    assert max(saltos) < 25, max(saltos)


@pytest.mark.parametrize(("ligados", "desligados"), [(3, 9), (2, 4), (4, 4)])
def test_batida_rapida_nao_passa_de_tres_subidas_por_segundo(ligados: int, desligados: int) -> None:
    estado = fx.AoSom(LARANJA, 10)
    batida = ([1.0] * ligados + [0.0] * desligados) * 40
    brilho = [max(q) / 255 for q in _tocar_g4(estado, batida)]
    sobe = _subidas_g4(brilho)
    assert sobe, "ainda acompanha a batida (não congela)"
    assert _mais_em_um_segundo(sobe) <= 3, sobe


def test_o_teto_de_tres_subidas_vale_mesmo_se_a_suavizacao_do_nivel_ficar_instantanea(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fx, "SUBIDA_DO_SOM_S", 0.001)
    monkeypatch.setattr(fx, "descida_do_som_s", lambda _ritmo: 0.001)
    batida = ([1.0] * 4 + [0.0] * 4) * 40
    com_teto = fx.AoSom(LARANJA, 10)
    brilho = [max(q) / 255 for q in _tocar_g4(com_teto, batida)]
    assert _mais_em_um_segundo(_subidas_g4(brilho)) <= 3
    assert max(brilho) - min(brilho) > 0.1, "e ainda acompanha"
    solto = fx.AoSom(LARANJA, 10)
    monkeypatch.setattr(solto, "_brilho", SimpleNamespace(
        andar=lambda curso, _agora: fx.brilho_do_acende(curso)))
    sem_teto = [max(q) / 255 for q in _tocar_g4(solto, batida)]
    assert _mais_em_um_segundo(_subidas_g4(sem_teto)) > 3, "a régua enxerga a batida sem o teto"


def test_sem_leitura_a_luz_desce_ao_piso_e_nao_apaga() -> None:
    estado = fx.AoSom(LARANJA, 5)
    _tocar_g4(estado, [1.0] * 30)
    sem = [estado.andar(fx.Entrada(), (30 + i) * PASSO_S_G4) for i in range(240)]
    assert max(sem[-1]) / 255 == pytest.approx(fx.PISO_DO_ACENDE, abs=0.02)
    assert all(q != (0, 0, 0) for q in sem)


def test_cada_controle_tem_o_estado_dele() -> None:
    a, b = fx.AoSom(LARANJA, 5), fx.AoSom((0, 128, 255), 5)
    _tocar_g4(a, [1.0] * 40)
    quieto = _tocar_g4(b, [0.0] * 40)[-1]
    assert max(quieto) / 255 < 0.3, "o som que fez o A subir não acende o B parado"


def _pcm(frequencia: float, amplitude: float, segundos: float, fase: float = 0.0) -> bytes:
    n = int(som.TAXA_HZ * segundos)
    return array.array("f", (
        amplitude * math.sin(2 * math.pi * frequencia * (i / som.TAXA_HZ) + fase)
        for i in range(n))).tobytes()


def test_silencio_da_nivel_zero() -> None:
    analise = som.Medidor()
    assert analise.alimentar(bytes(4 * som.TAXA_HZ // 5)) == (0.0, 0.0)


def test_um_grave_e_um_agudo_se_separam_pelos_agudos() -> None:
    grave = som.Medidor().alimentar(_pcm(120.0, 0.5, 0.5))
    agudo = som.Medidor().alimentar(_pcm(3500.0, 0.5, 0.5))
    medio = som.Medidor().alimentar(_pcm(700.0, 0.5, 0.5))
    assert grave is not None and agudo is not None and medio is not None
    assert grave[1] < 0.1, grave
    assert agudo[1] > 0.5, agudo
    assert medio[1] < agudo[1]


def test_o_volume_da_maquina_nao_muda_o_nivel() -> None:
    alto, baixo = som.Medidor(), som.Medidor()
    n_alto = alto.alimentar(_pcm(300.0, 0.8, 1.0))
    n_baixo = baixo.alimentar(_pcm(300.0, 0.08, 1.0))
    assert n_alto is not None and n_baixo is not None
    assert n_alto[0] == pytest.approx(n_baixo[0], abs=0.1), (n_alto, n_baixo)
    assert n_baixo[0] > 0.8


def test_um_pulso_forte_depois_de_um_fraco_sobe_o_nivel() -> None:
    analise = som.Medidor()
    analise.alimentar(_pcm(300.0, 0.6, 1.0))
    fraco = analise.alimentar(_pcm(300.0, 0.1, 0.2))
    forte = analise.alimentar(_pcm(300.0, 0.6, 0.2))
    assert fraco is not None and forte is not None
    assert forte[0] > fraco[0] + 0.5, (fraco, forte)


def test_bytes_em_pedacos_dao_a_mesma_medida_do_bloco_inteiro() -> None:
    dados = _pcm(300.0, 0.5, 0.4)
    inteiro = som.Medidor().alimentar(dados)
    picado = som.Medidor()
    ultimo = None
    for i in range(0, len(dados), 77):
        ultimo = picado.alimentar(dados[i:i + 77]) or ultimo
    assert inteiro is not None and ultimo is not None
    assert ultimo[0] == pytest.approx(inteiro[0], abs=1e-6)


def test_o_argv_le_o_monitor_da_saida_padrao() -> None:
    argv = som.argv_da_energia()
    assert argv[0] == "parec"
    assert f"--device={som.FONTE_DO_MONITOR}" in argv
    assert som.FONTE_DO_MONITOR == "@DEFAULT_MONITOR@"
    assert not any("DEFAULT_SOURCE" in a or MICROFONE in a for a in argv)


@pytest.mark.parametrize("fonte", [MICROFONE, "@DEFAULT_SOURCE@", "bluez_input.AA_BB_CC_00_00_01",
                                   "", "alsa_output.pci-0000.analog-stereo"])
def test_uma_fonte_que_nao_e_monitor_e_recusada(
        fonte: str, monkeypatch: pytest.MonkeyPatch) -> None:
    assert not som.e_o_monitor(fonte)
    with pytest.raises(ValueError, match="monitor"):
        som.argv_da_energia(fonte)

    def _nao_abre(*_a: Any, **_k: Any) -> None:
        raise AssertionError("abriu um processo para uma fonte que não é monitor")

    monkeypatch.setattr(subprocess, "Popen", _nao_abre)
    assert som.abrir_fluxo(fonte) is None


def test_o_monitor_de_uma_saida_nomeada_vale() -> None:
    assert som.e_o_monitor("alsa_output.pci-0000.analog-stereo.monitor")
    assert som.e_o_monitor("@DEFAULT_MONITOR@")


class _FluxoDeMentira:
    def __init__(self, blocos: list[bytes]) -> None:
        import threading

        self.blocos = list(blocos)
        self.parou = threading.Event()
        self.entregue = threading.Event()

    def ler(self, _n: int) -> bytes:
        if self.blocos:
            return self.blocos.pop(0)
        self.entregue.set()
        self.parou.wait(5.0)
        return b""

    def parar(self) -> None:
        self.parou.set()


def _esperar(condicao: Any, segundos: float = 3.0) -> bool:
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.005)
    return False


def test_a_leitura_abre_so_o_monitor_entrega_a_medida_e_fecha_o_fluxo() -> None:
    abertas: list[str] = []
    fluxo = _FluxoDeMentira([_pcm(300.0, 0.5, 0.5)])

    def abrir(fonte: str) -> _FluxoDeMentira:
        abertas.append(fonte)
        return fluxo

    leitura = som.EnergiaDoSom(abrir=abrir)
    assert leitura.nivel() is None and not leitura.aberto
    leitura.abrir()
    leitura.abrir()
    assert _esperar(lambda: leitura.nivel() is not None)
    assert abertas == [som.FONTE_DO_MONITOR], "uma abertura, só do monitor"
    medida = leitura.nivel()
    assert medida is not None and medida[0] > 0.5
    leitura.fechar()
    leitura.fechar()
    assert fluxo.parou.is_set(), "fechar termina o parec"
    assert leitura.nivel() is None and not leitura.aberto


def test_mudo_ha_mais_de_um_segundo_e_nao_sei_nunca_silencio() -> None:
    relogio = [100.0]
    fluxo = _FluxoDeMentira([_pcm(300.0, 0.5, 0.5)])
    leitura = som.EnergiaDoSom(abrir=lambda _f: fluxo, agora=lambda: relogio[0])
    leitura.abrir()
    assert _esperar(lambda: leitura.nivel() is not None)
    relogio[0] += som.MUDEZ_S + 0.1
    assert leitura.nivel() is None
    leitura.fechar()


def test_sem_o_servidor_de_som_tenta_de_novo_sem_levantar() -> None:
    tentativas: list[str] = []

    def abrir(fonte: str) -> None:
        tentativas.append(fonte)

    leitura = som.EnergiaDoSom(abrir=abrir, espera_apos_falha_s=0.01)
    leitura.abrir()
    assert _esperar(lambda: len(tentativas) >= 3)
    leitura.fechar()
    assert set(tentativas) == {som.FONTE_DO_MONITOR}
    assert leitura.nivel() is None


class _SomDeMentira:
    def __init__(self) -> None:
        self.abriu = 0
        self.fechou = 0
        self.valor: tuple[float, float] | None = (1.0, 0.0)

    def abrir(self) -> None:
        self.abriu += 1

    def fechar(self) -> None:
        self.fechou += 1

    def nivel(self) -> tuple[float, float] | None:
        return self.valor


def _plano(texto: str, uniqs: list[str] | None = None) -> dict[str, luz.PlanoDoControle]:
    efeito = ler_o_efeito_da_luz(texto)
    assert efeito is not None
    return {u: luz.PlanoDoControle(efeito, 1.0, i, i) for i, u in enumerate(uniqs or JOGADORES[:1])}


def _laco(fonte: _SomDeMentira) -> tuple[luz.LuzAnimada, dict[str, list[RGB]]]:
    saiu: dict[str, list[RGB]] = {}
    laco = luz.LuzAnimada(lambda u, c: saiu.setdefault(u, []).append(c), lambda u: None,
                          som=fonte)
    return laco, saiu


def test_o_laco_abre_o_som_quando_um_controle_entra_e_fecha_quando_o_ultimo_sai() -> None:
    fonte = _SomDeMentira()
    laco, _ = _laco(fonte)
    laco.tique(100.0, _plano("respirar;FF8000;5"))
    assert (fonte.abriu, fonte.fechou) == (0, 0), "outro efeito não abre o som"
    for i in range(5):
        laco.tique(101.0 + i / 30, _plano("ao-som;FF8000;5", JOGADORES[:2]))
    assert (fonte.abriu, fonte.fechou) == (1, 0), "dois controles no efeito, uma abertura"
    laco.tique(102.0, _plano("ao-som;FF8000;5", JOGADORES[1:2]))
    assert (fonte.abriu, fonte.fechou) == (1, 0), "enquanto um ainda toca, segue aberto"
    laco.tique(103.0, _plano("respirar;FF8000;5"))
    assert (fonte.abriu, fonte.fechou) == (1, 1), "o último saiu: fecha"
    laco.tique(104.0, _plano("respirar;FF8000;5"))
    assert (fonte.abriu, fonte.fechou) == (1, 1)


def test_parar_tudo_e_controle_calado_fecham_o_som() -> None:
    fonte = _SomDeMentira()
    laco, _ = _laco(fonte)
    laco.tique(100.0, _plano("ao-som;FF8000;5"), calados=frozenset(JOGADORES[:1]))
    assert fonte.abriu == 0, "quem está calado não toca, então o som não abre"
    laco.tique(101.0, _plano("ao-som;FF8000;5"))
    assert fonte.abriu == 1
    laco.parar_tudo()
    assert fonte.fechou == 1


def test_o_laco_pinta_pelo_som_e_a_falha_do_som_nao_derruba() -> None:
    fonte = _SomDeMentira()
    laco, saiu = _laco(fonte)
    plano = _plano("ao-som;FF8000;5")
    for i in range(30):
        laco.tique(100.0 + i / 30, plano)
    alto = max(saiu[JOGADORES[0]][-1]) / 255
    fonte.valor = None
    for i in range(30, 150):
        laco.tique(100.0 + i / 30, plano)
    baixo = max(saiu[JOGADORES[0]][-1]) / 255
    assert alto > 0.9 and baixo < 0.35

    class _Quebrada(_SomDeMentira):
        def abrir(self) -> None:
            raise RuntimeError("sem servidor de som")

    quebrado, _ = _laco(_Quebrada())
    assert quebrado.tique(100.0, plano) == 1, "a luz sai mesmo sem som"


def test_dois_controles_pintam_cada_um_na_sua_cor_com_o_mesmo_som() -> None:
    fonte = _SomDeMentira()
    laco, saiu = _laco(fonte)
    efeitos = {JOGADORES[0]: luz.PlanoDoControle(EfeitoDaLuz("ao-som", (LARANJA,), 5), 1.0),
               JOGADORES[1]: luz.PlanoDoControle(EfeitoDaLuz("ao-som", ((0, 128, 255),), 5), 1.0)}
    for i in range(30):
        laco.tique(100.0 + i / 30, efeitos)
    assert saiu[JOGADORES[0]][-1] == LARANJA and saiu[JOGADORES[1]][-1] == (0, 128, 255)


def test_o_daemon_sobe_o_laco_com_a_leitura_de_producao() -> None:
    async def subir() -> Any:
        daemon = SimpleNamespace(_tasks=[], _is_stopping=lambda: True, controller=None)
        luz.start_luz_animada(daemon)
        await asyncio.gather(*daemon._tasks, return_exceptions=True)
        return daemon._luz_animada

    laco = asyncio.run(subir())
    assert isinstance(laco._som, som.EnergiaDoSom)
    assert not laco._som.aberto, "sem controle no efeito, o som nem abre"


def _ctx_g4(n: int = 1) -> Any:
    import pacotes
    from hefesto_dualsense4unix.core.led_control import player_slot_color

    uniq = JOGADORES[n - 1]
    return pacotes.Contexto(
        state={"active_profile": ""},
        mesa=[{"pref": f"p{n}", "jogador": n, "uniq": uniq, "nome": "Régua", "via": "USB",
               "cor": "starlight-blue"}],
        conectados=[{"uniq": uniq, "connected": True, "transport": "usb", "index": n - 1,
                     "player": n, "lightbar_rgb": list(player_slot_color(n))}],
        estados={})


def _gesto(nome: str) -> Any:
    import pacotes

    gesto = pacotes.gesto_da_pagina("04-iluminacao.html", nome)
    assert gesto is not None, nome
    return gesto


@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_escolher_ao_som_grava_o_texto_com_a_cor_do_controle_e_a_lista_o_reconhece(n: int) -> None:
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_computador
    from pacotes import a04_iluminacao as a04

    uniq = JOGADORES[n - 1]
    cor = a04.pacote(_ctx_g4(n))["colunas"][uniq]["hex"].lstrip("#").upper()
    _gesto("efeito-da-luz")(_ctx_g4(n), {"uniq": uniq, "valor": "base:ao-som"}, None)
    guardado = o_computador().controles[uniq.replace(":", "")].leds.efeito
    assert guardado == f"ao-som;{cor};5", guardado
    coluna = a04.pacote(_ctx_g4(n))["colunas"][uniq]
    assert coluna[a04.CAMPO_DO_EFEITO] == "base:ao-som"
    assert coluna[a04.CAMPO_DA_DICA_DO_EFEITO] == a04.DICA_DA_BASE["ao-som"]
    assert a04.ROTULO_DA_BASE["ao-som"] == "Ao som"


def test_trocar_a_cor_leva_o_ao_som_junto() -> None:
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_computador
    from pacotes import a04_iluminacao as a04

    class _Ponte:
        def led_set_detalhado(self, *_a: Any, **_k: Any) -> dict[str, Any]:
            return {"aplicado_em": [JOGADORES[0]], "guardado_em": []}

    _gesto("efeito-da-luz")(_ctx_g4(), {"uniq": JOGADORES[0], "valor": "base:ao-som"}, None)
    a04.cor(_ctx_g4(), {"uniq": JOGADORES[0], "hex": "FF8000"}, _Ponte())
    assert o_computador().controles["aabbcc000001"].leds.efeito == "ao-som;FF8000;5"


sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))


PASSO_S_G5 = 1 / 30


def test_as_quatro_bases_de_ambiente_estao_no_perfil_e_as_de_dado_puro_nao_levam_cor() -> None:
    assert BASES_DE_AMBIENTE_DA_LUZ == (
        "aurora", "estrelas", "cor-da-bateria", "cor-da-temperatura")
    for base in BASES_DE_AMBIENTE_DA_LUZ:
        assert base in TODAS_AS_BASES_DA_LUZ
    assert ler_o_efeito_da_luz("aurora;FF8000;5") == EfeitoDaLuz("aurora", (LARANJA,), 5)
    assert ler_o_efeito_da_luz("estrelas;FF8000;5") == EfeitoDaLuz("estrelas", (LARANJA,), 5)
    assert ler_o_efeito_da_luz("cor-da-bateria;;5") == EfeitoDaLuz("cor-da-bateria", (), 5)
    assert ler_o_efeito_da_luz("cor-da-temperatura;;5") == EfeitoDaLuz("cor-da-temperatura", (), 5)
    assert {"cor-da-bateria", "cor-da-temperatura"} <= set(BASES_SEM_COR_DA_LUZ)
    assert not {"aurora", "estrelas"} & set(BASES_SEM_COR_DA_LUZ), "essas duas levam a cor"
    assert ler_o_efeito_da_luz("aurora;;5") is None, "sem cor a Aurora não tem de onde partir"


def test_sem_o_dado_vivo_cada_base_cai_numa_cor_que_nao_e_preta() -> None:
    for texto in ("aurora;FF8000;5", "estrelas;FF8000;5", "cor-da-bateria;;5",
                  "cor-da-temperatura;;5"):
        efeito = ler_o_efeito_da_luz(texto)
        assert efeito is not None
        assert max(fx.cor_no_instante(efeito, 3.0)) > 0, texto


def test_a_aurora_com_uma_cor_vai_aos_vizinhos_do_usuario_e_volta() -> None:
    efeito = EfeitoDaLuz("aurora", (LARANJA,), 5)
    assert fx.cores_da_aurora(efeito.cores)[0] == LARANJA
    assert len(set(fx.cores_da_aurora(efeito.cores))) == 3, "a cor e os dois vizinhos"
    periodo = fx.periodo_da_aurora_s(5)
    cores = {fx.cor_da_aurora(efeito, periodo * i / 24) for i in range(24)}
    assert len(cores) > 12, "passa por muitas cores intermediárias"
    assert fx.cor_da_aurora(efeito, 0.0) == fx.cor_da_aurora(efeito, periodo), "fecha o ciclo"


def test_a_aurora_passa_pelas_cores_escolhidas_ate_tres_em_ordem() -> None:
    vermelho, verde, azul, branco = (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)
    efeito = EfeitoDaLuz("aurora", (vermelho, verde, azul, branco), 5)
    assert fx.cores_da_aurora(efeito.cores) == (vermelho, verde, azul), "a quarta não entra"
    periodo = fx.periodo_da_aurora_s(5)
    assert fx.cor_da_aurora(efeito, 0.0) == vermelho
    assert fx.cor_da_aurora(efeito, periodo / 3) == verde
    assert fx.cor_da_aurora(efeito, 2 * periodo / 3) == azul


def test_o_ciclo_da_aurora_vai_de_sessenta_a_vinte_segundos() -> None:
    assert fx.periodo_da_aurora_s(1) == pytest.approx(60.0)
    assert fx.periodo_da_aurora_s(10) == pytest.approx(20.0)
    assert fx.periodo_da_aurora_s(1) > fx.periodo_da_aurora_s(5) > fx.periodo_da_aurora_s(10)


@pytest.mark.parametrize("ritmo", [1, 5, 10])
def test_a_aurora_nunca_e_preta_e_nunca_pisca(ritmo: int) -> None:
    efeito = EfeitoDaLuz("aurora", ((255, 0, 0), (0, 0, 255)), ritmo)
    periodo = fx.periodo_da_aurora_s(ritmo)
    quadros = [fx.cor_da_aurora(efeito, i * PASSO_S_G5) for i in range(int(2 * periodo / PASSO_S_G5))]
    assert all(max(q) > 0 for q in quadros)
    saltos = [max(abs(a[k] - b[k]) for k in range(3)) for a, b in pairwise(quadros)]
    assert max(saltos) <= 12, "a cor anda em linha reta, sem salto"


def test_a_aurora_nunca_e_preta_nem_com_a_cor_escolhida_preta() -> None:
    efeito = EfeitoDaLuz("aurora", ((0, 0, 0), (0, 0, 0)), 5)
    assert all(max(fx.cor_da_aurora(efeito, t)) > 0 for t in range(0, 40, 3))


def test_cada_controle_anda_um_oitavo_de_ciclo_atras_do_anterior() -> None:
    efeito = EfeitoDaLuz("aurora", ((255, 0, 0), (0, 0, 255)), 5)
    quatro = [fx.cor_no_instante(efeito, 10.0, posicao=p) for p in range(4)]
    assert len(set(quatro)) == 4, quatro
    assert "aurora" in fx.BASES_DO_RELOGIO_COMUM, "a mesa conta pelo mesmo relógio"


def test_a_escala_da_bateria_e_verde_cheia_amarela_na_metade_e_vermelha_no_fim() -> None:
    assert fx.cor_da_carga(100) == (0, 255, 0)
    assert fx.cor_da_carga(50) == (255, 255, 0)
    assert fx.cor_da_carga(10) == (255, 0, 0)
    assert fx.cor_da_carga(3) == (255, 0, 0)
    matizes = [fx.matiz_da_carga(p) for p in range(0, 101, 5)]
    assert matizes == sorted(matizes), "mais carga nunca é mais vermelho"
    meio = fx.cor_da_carga(30)
    assert 0 < meio[1] < 255 and meio[0] == 255, "entre o vermelho e o amarelo anda em linha reta"


def test_a_cor_da_bateria_segue_a_carga_do_proprio_controle() -> None:
    cheio, quase_no_fim = fx.CorDaBateria(), fx.CorDaBateria()
    assert cheio.andar(fx.Entrada(carga=(100, "descarregando")), 1.0) == (0, 255, 0)
    assert quase_no_fim.andar(fx.Entrada(carga=(8, "descarregando")), 1.0) == (255, 0, 0)
    assert cheio.andar(fx.Entrada(carga=(100, "descarregando")), 2.0) == (0, 255, 0), \
        "a carga do outro não mexe nesta"


def test_sem_carga_lida_fica_no_neutro_e_uma_leitura_que_falha_segura_a_ultima() -> None:
    estado = fx.CorDaBateria()
    assert estado.sem_leitura
    assert estado.andar(fx.Entrada(), 0.0) == fx.COR_SEM_LEITURA
    assert max(fx.COR_SEM_LEITURA) > 0, "o neutro não é preto"
    estado.andar(fx.Entrada(carga=(60, "descarregando")), 1.0)
    antes = estado.andar(fx.Entrada(), 2.0)
    assert antes == estado.andar(fx.Entrada(carga=(None, None)), 3.0), "segura a última"
    assert not estado.sem_leitura and antes != fx.COR_SEM_LEITURA


def test_carregando_a_bateria_respira_devagar_sem_apagar_e_sem_passar_de_tres_por_segundo() -> None:
    estado = fx.CorDaBateria()
    quadros = [estado.andar(fx.Entrada(carga=(70, "carregando")), i * PASSO_S_G5) for i in range(900)]
    brilho = [max(q) / 255 for q in quadros]
    assert min(brilho) >= fx.PISO_DO_ACENDE - 0.01, "nunca preta"
    assert max(brilho) - min(brilho) > 0.5, "e a respiração se vê"
    subidas = sum(1 for a, b in pairwise(brilho) if a < 0.6 <= b)
    assert subidas / 30 <= 3, "no máximo três por segundo"
    parada = fx.CorDaBateria()
    fixas = {parada.andar(fx.Entrada(carga=(70, "descarregando")), i * PASSO_S_G5)
             for i in range(60)}
    assert len(fixas) == 1, "descarregando a cor fica parada"


def test_a_escala_do_calor_vai_do_azul_ao_vermelho() -> None:
    assert fx.cor_do_calor(0.0) == (0, 0, 255)
    assert fx.cor_do_calor(1.0) == (255, 0, 0)
    assert fx.cor_do_calor(-3.0) == (0, 0, 255) and fx.cor_do_calor(9.0) == (255, 0, 0)
    vermelho = [fx.cor_do_calor(c / 10)[0] for c in range(11)]
    assert vermelho == sorted(vermelho), "mais calor nunca é mais azul"


def test_o_calor_chega_alisado_e_a_cor_nunca_salta() -> None:
    estado = fx.CorDaTemperatura()
    estado.andar(fx.Entrada(calor=0.0), 0.0)
    quadros = [estado.andar(fx.Entrada(calor=1.0), (i + 1) * PASSO_S_G5) for i in range(150)]
    saltos = [max(abs(a[k] - b[k]) for k in range(3)) for a, b in pairwise(quadros)]
    assert max(saltos) < 40, max(saltos)
    assert quadros[0] != (255, 0, 0) and quadros[-1][0] > 200, "anda para o calor novo"
    assert all(max(q) > 0 for q in quadros)


def test_sem_sensor_a_temperatura_nao_inventa_um_numero() -> None:
    estado = fx.CorDaTemperatura()
    assert estado.sem_leitura
    assert estado.andar(fx.Entrada(), 0.0) == fx.COR_SEM_LEITURA
    estado.andar(fx.Entrada(calor=0.5), 1.0)
    assert not estado.sem_leitura
    assert estado.andar(fx.Entrada(), 2.0) != fx.COR_SEM_LEITURA, "a que falha segura a última"


def _hwmon(raiz: pathlib.Path, pasta: str, chip: str, **temps: dict[str, int]) -> None:
    d = raiz / pasta
    d.mkdir(parents=True)
    (d / "name").write_text(chip + "\n")
    for nome, campos in temps.items():
        for sufixo, valor in campos.items():
            (d / f"{nome}_{sufixo}").write_text(f"{valor}\n")


def test_descobre_o_processador_e_a_placa_de_video_pelo_nome_do_chip(
        tmp_path: pathlib.Path) -> None:
    _hwmon(tmp_path, "hwmon0", "k10temp", temp1={"input": 60000, "crit": 95000})
    _hwmon(tmp_path, "hwmon1", "amdgpu", temp1={"input": 50000, "crit": 110000})
    _hwmon(tmp_path, "hwmon2", "nvme", temp1={"input": 80000, "crit": 84000})
    _hwmon(tmp_path, "hwmon3", "acpitz", temp1={"input": 80000, "crit": 99000})
    achados = calor.descobrir(tmp_path)
    assert {s.chip for s in achados} == {"k10temp", "amdgpu"}, "disco e ACPI não entram"


def test_o_limite_vem_do_proprio_sensor_e_muda_de_maquina_para_maquina(
        tmp_path: pathlib.Path) -> None:
    uma, outra = tmp_path / "uma", tmp_path / "outra"
    _hwmon(uma, "hwmon0", "k10temp", temp1={"input": 70000, "crit": 90000})
    _hwmon(outra, "hwmon0", "k10temp", temp1={"input": 70000, "crit": 110000})
    c_uma, c_outra = calor.calor_da_maquina(uma), calor.calor_da_maquina(outra)
    assert c_uma == pytest.approx((70 - calor.FRIO_C) / (90 - calor.FRIO_C))
    assert c_outra == pytest.approx((70 - calor.FRIO_C) / (110 - calor.FRIO_C))
    assert c_uma is not None and c_outra is not None and c_uma > c_outra
    assert calor.descobrir(uma)[0].limite_c == pytest.approx(90.0)


def test_sem_crit_vale_o_max_e_sem_nenhum_dos_dois_o_sensor_e_ignorado(
        tmp_path: pathlib.Path) -> None:
    _hwmon(tmp_path, "hwmon0", "coretemp", temp1={"input": 60000, "max": 100000},
           temp2={"input": 60000})
    achados = calor.descobrir(tmp_path)
    assert [s.limite_c for s in achados] == [100.0], "o sensor sem limite não adivinha um"
    assert calor.calor_da_maquina(tmp_path / "nao-existe") is None


def test_o_ryzen_que_nao_declara_limite_usa_o_tctl_maximo_documentado_do_chip(
        tmp_path: pathlib.Path) -> None:
    _hwmon(tmp_path, "hwmon2", "k10temp", temp1={"input": 73625, "label": "Tctl"},
           temp3={"input": 64500, "label": "Tccd1"})
    achados = calor.descobrir(tmp_path)
    assert [s.limite_c for s in achados] == [95.0, 95.0]
    assert calor.calor_da_maquina(tmp_path) == pytest.approx(
        (73.625 - calor.FRIO_C) / (95.0 - calor.FRIO_C))
    _hwmon(tmp_path, "hwmon3", "zenpower", temp1={"input": 60000, "crit": 85000})
    assert {s.limite_c for s in calor.descobrir(tmp_path) if s.chip == "zenpower"} == {85.0}, (
        "o limite declarado vence o documentado")


def test_o_leitor_do_calor_redescobre_quando_o_sensor_some(tmp_path: pathlib.Path) -> None:
    _hwmon(tmp_path, "hwmon0", "amdgpu", temp1={"input": 50000, "crit": 100000})
    relogio = [100.0]
    leitor = calor.LeitorDoCalor(tmp_path, agora=lambda: relogio[0])
    assert leitor.calor() is not None
    (tmp_path / "hwmon0").rename(tmp_path / "hwmon7")
    relogio[0] += calor.VALIDADE_S
    assert leitor.calor() is None
    relogio[0] += calor.REDESCOBRIR_A_CADA_S
    assert leitor.calor() == pytest.approx((50 - calor.FRIO_C) / (100 - calor.FRIO_C))


def test_vale_o_sensor_mais_perto_do_limite_e_o_ilegivel_nao_derruba(
        tmp_path: pathlib.Path) -> None:
    _hwmon(tmp_path, "hwmon0", "k10temp", temp1={"input": 40000, "crit": 100000})
    _hwmon(tmp_path, "hwmon1", "amdgpu", temp1={"input": 90000, "crit": 100000},
           temp2={"input": 50000, "crit": 100000})
    (tmp_path / "hwmon1" / "temp2_input").write_text("lixo\n")
    esperado = (90 - calor.FRIO_C) / (100 - calor.FRIO_C)
    assert calor.calor_da_maquina(tmp_path) == pytest.approx(esperado)
    (tmp_path / "hwmon1" / "temp1_input").write_text("5000\n")
    assert calor.calor_da_maquina(tmp_path) == pytest.approx((40 - calor.FRIO_C) / 70)


def test_o_leitor_do_calor_guarda_a_leitura_por_dois_segundos(tmp_path: pathlib.Path) -> None:
    _hwmon(tmp_path, "hwmon0", "k10temp", temp1={"input": 50000, "crit": 100000})
    relogio = [100.0]
    leitor = calor.LeitorDoCalor(tmp_path, agora=lambda: relogio[0])
    primeiro = leitor.calor()
    (tmp_path / "hwmon0" / "temp1_input").write_text("90000\n")
    relogio[0] += 1.0
    assert leitor.calor() == primeiro, "ainda vale a leitura guardada"
    relogio[0] += calor.VALIDADE_S
    assert leitor.calor() != primeiro and leitor.calor() is not None


def _estrelas(ritmo: int, semente: int = 0, segundos: int = 40) -> list[fx.Quadro]:
    estado = fx.Estrelas(LARANJA, ritmo, semente)
    return [estado.quadro(fx.Entrada(), i * PASSO_S_G5) for i in range(int(segundos / PASSO_S_G5))]


@pytest.mark.parametrize("ritmo", [1, 5, 10])
def test_nenhuma_luzinha_acende_mais_de_tres_vezes_por_segundo(ritmo: int) -> None:
    quadros = _estrelas(ritmo)
    for lampada in range(5):
        acesa = [bool(q.luzinhas and q.luzinhas[lampada]) for q in quadros]
        subidas = [i * PASSO_S_G5 for i, (a, b) in enumerate(pairwise(acesa)) if b and not a]
        assert subidas, f"a luzinha {lampada} cintila"
        for i, inicio in enumerate(subidas):
            assert sum(1 for t in subidas[i:] if t - inicio < 1.0 - 1e-6) <= 3


def test_uma_cintilada_acende_de_uma_a_tres_luzinhas_e_o_numero_volta_entre_o_usuario() -> None:
    quadros = _estrelas(5)
    cintiladas = [q.luzinhas for q in quadros if q.luzinhas is not None]
    assert cintiladas and all(1 <= sum(c) <= 3 for c in cintiladas)
    assert any(q.luzinhas is None for q in quadros), "entre uma e outra volta o número do jogador"
    fases = [q.luzinhas is None for q in quadros]
    assert any(a != b for a, b in pairwise(fases))


def test_cada_controle_cintila_diferente_e_a_mesma_semente_repete() -> None:
    assert _estrelas(5, semente=1) == _estrelas(5, semente=1)
    um, dois = _estrelas(5, semente=1), _estrelas(5, semente=2)
    assert [q.luzinhas for q in um] != [q.luzinhas for q in dois]


def test_a_barra_das_estrelas_fica_baixa_nunca_preta_e_anda_sem_salto() -> None:
    quadros = _estrelas(5)
    barra = [q.cor for q in quadros]
    assert all(max(c) > 0 for c in barra)
    assert max(max(c) for c in barra) < 200, "a barra acompanha baixinho, a estrela é a luzinha"
    saltos = [max(abs(a[k] - b[k]) for k in range(3)) for a, b in pairwise(barra)]
    assert max(saltos) <= 20, max(saltos)


def test_o_ritmo_das_estrelas_estica_os_tempos() -> None:
    assert fx.esticar_das_estrelas(1) > fx.esticar_das_estrelas(10) == pytest.approx(1.0)
    def trocas(ritmo: int) -> int:
        fases = [q.luzinhas is None for q in _estrelas(ritmo, segundos=60)]
        return sum(1 for a, b in pairwise(fases) if a != b)
    assert trocas(1) < trocas(10)


class _Mao:
    def __init__(self) -> None:
        self.cargas: dict[str, tuple[int | None, str | None]] = {}
        self.calor: float | None = None
        self.pediu: list[tuple[str, str]] = []

    def __call__(self, uniq: str, base: str) -> fx.Entrada:
        self.pediu.append((uniq, base))
        return fx.Entrada(carga=self.cargas.get(uniq), calor=self.calor)


def _laco_g5(mao: _Mao | None = None) -> tuple[luz.LuzAnimada, list[tuple[str, RGB]],
                                          list[tuple[str, RGB, Any]]]:
    barra: list[tuple[str, RGB]] = []
    quadros: list[tuple[str, RGB, Any]] = []
    laco = luz.LuzAnimada(lambda u, c: barra.append((u, c)), lambda u: None, mao=mao,
                          quadro=lambda u, c, lz: quadros.append((u, c, lz)))
    return laco, barra, quadros


def test_a_bateria_de_cada_controle_pinta_a_cor_da_carga_dele() -> None:
    mao = _Mao()
    mao.cargas = {JOGADORES[0]: (100, "descarregando"), JOGADORES[1]: (8, "descarregando"),
                  JOGADORES[2]: (50, "descarregando"), JOGADORES[3]: (None, None)}
    laco, barra, _ = _laco_g5(mao)
    laco.tique(100.0, _plano("cor-da-bateria;;5", JOGADORES))
    cores = dict(barra)
    assert cores[JOGADORES[0]] == (0, 255, 0)
    assert cores[JOGADORES[1]] == (255, 0, 0)
    assert cores[JOGADORES[2]] == (255, 255, 0)
    assert cores[JOGADORES[3]] == fx.COR_SEM_LEITURA
    assert {(u, b) for u, b in mao.pediu} == {(u, "cor-da-bateria") for u in JOGADORES}


def test_a_temperatura_pinta_o_calor_da_maquina_nos_quatro() -> None:
    mao = _Mao()
    mao.calor = 1.0
    laco, barra, _ = _laco_g5(mao)
    laco.tique(100.0, _plano("cor-da-temperatura;;5", JOGADORES))
    assert [c for _, c in barra] == [(255, 0, 0)] * 4


def test_as_estrelas_saem_num_quadro_so_com_a_barra_e_as_luzinhas() -> None:
    laco, barra, quadros = _laco_g5(_Mao())
    plano = _plano("estrelas;FF8000;5", JOGADORES[:2])
    for i in range(300):
        laco.tique(100.0 + i * PASSO_S_G5, plano)
    assert quadros and not barra, "o quadro único leva tudo; a barra avulsa não é chamada"
    assert {u for u, _, _ in quadros} == set(JOGADORES[:2])
    assert any(lz is not None for _, _, lz in quadros)
    assert any(lz is None for _, _, lz in quadros)
    assert all(max(c) > 0 for _, c, _ in quadros)


def test_o_quadro_das_estrelas_so_sai_quando_muda() -> None:
    laco, _, quadros = _laco_g5(_Mao())
    plano = _plano("estrelas;FF8000;1")
    laco.tique(100.0, plano)
    laco.tique(100.0 + PASSO_S_G5, plano)
    assert len(quadros) == 1, "dois tiques iguais, um quadro"


def test_sair_das_estrelas_no_meio_da_cintilada_devolve_o_numero_do_jogador() -> None:
    laco, barra, quadros = _laco_g5(_Mao())
    estrelas = _plano("estrelas;FF8000;5")
    agora = 100.0
    while not (quadros and quadros[-1][2] is not None):
        agora += PASSO_S_G5
        laco.tique(agora, estrelas)
        assert agora < 130.0, "as Estrelas nunca cintilaram"
    quadros.clear()
    aurora = _plano("aurora;FF8000;5")
    for i in range(1, 4):
        laco.tique(agora + i * 2.0, aurora)
    assert [lz for _, _, lz in quadros] == [None], "o número volta uma vez, junto com a barra"
    assert barra, "depois do número, a Aurora segue pela barra"


def test_a_aurora_pinta_so_a_barra_pelo_escritor_de_sempre() -> None:
    laco, barra, quadros = _laco_g5(_Mao())
    for i in range(5):
        laco.tique(100.0 + i * 2.0, _plano("aurora;FF8000;5", JOGADORES[:2]))
    assert barra and not quadros


def test_sem_escritor_de_quadro_as_estrelas_pintam_a_barra_e_nao_quebram() -> None:
    barra: list[tuple[str, RGB]] = []
    laco = luz.LuzAnimada(lambda u, c: barra.append((u, c)), lambda u: None, mao=_Mao())
    assert laco.tique(100.0, _plano("estrelas;FF8000;5")) == 1
    assert barra


def test_o_daemon_sobe_o_laco_com_o_escritor_do_quadro() -> None:
    async def subir() -> Any:
        daemon = SimpleNamespace(_tasks=[], _is_stopping=lambda: True, controller=None)
        luz.start_luz_animada(daemon)
        await asyncio.gather(*daemon._tasks, return_exceptions=True)
        return daemon._luz_animada

    laco = asyncio.run(subir())
    assert laco._escrever_quadro is not None


def _daemon(controles: list[dict[str, Any]]) -> Any:
    return SimpleNamespace(controller=SimpleNamespace(describe_controllers=lambda: controles))


def test_o_leitor_de_producao_le_a_carga_de_cada_controle_pelo_endereco_dele() -> None:
    leitor = luz.leitor_da_mao(_daemon([
        {"uniq": "AA:BB:CC:00:00:01", "battery_pct": 90, "battery_state": "descarregando"},
        {"uniq": "AA:BB:CC:00:00:02", "battery_pct": 7, "battery_state": "carregando"},
    ]))
    assert leitor(JOGADORES[0], "cor-da-bateria").carga == (90, "descarregando")
    assert leitor(JOGADORES[1], "cor-da-bateria").carga == (7, "carregando")
    assert leitor(JOGADORES[2], "cor-da-bateria").carga is None, "controle que não veio: sem carga"


def test_o_leitor_de_producao_le_o_calor_do_hwmon(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Quente:
        def calor(self) -> float:
            return 0.8

    monkeypatch.setattr(calor, "LeitorDoCalor", _Quente)
    assert luz.leitor_da_mao(_daemon([]))(JOGADORES[0], "cor-da-temperatura").calor == 0.8


def test_o_leitor_de_producao_nao_pede_nada_ao_aparelho_para_as_estrelas() -> None:
    assert luz.leitor_da_mao(_daemon([]))(JOGADORES[0], "estrelas") == fx.Entrada()


class _NoDeLed:
    def __init__(self) -> None:
        self.cores: list[RGB] = []
        self.numeros: list[tuple[bool, ...]] = []
        self.indicator_dir = "/sys/class/leds/x"

    def writable(self) -> bool:
        return True

    def set_rgb(self, r: int, g: int, b: int, *, verify: bool = False) -> bool:
        self.cores.append((r, g, b))
        return True

    def set_players(self, bits: tuple[bool, ...]) -> bool:
        self.numeros.append(tuple(bits))
        return True

    def set_players_verified(self, bits: tuple[bool, ...]) -> bool:
        return self.set_players(bits)

    def invalidate_cache(self) -> None:
        return None

    def get_rgb(self) -> RGB | None:
        return self.cores[-1] if self.cores else None


def _handle(transporte: str) -> Any:
    from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger

    escritos: list[list[int]] = []
    handle = SimpleNamespace(
        conType=SimpleNamespace(name="BT_31" if transporte == "bt" else "USB_01"),
        triggerL=DSTrigger(), triggerR=DSTrigger(), light=DSLight(), audio=DSAudio(),
        _raw_trigger_left=None, _raw_trigger_right=None, _output_muted=False, escritos=escritos)

    def _escreve(report: Any) -> int:
        escritos.append(list(report))
        return len(report)

    handle.writeReport = _escreve
    return handle


def _mesa() -> tuple[Any, list[Any], dict[str, _NoDeLed]]:
    ctl = bp.PyDualSenseController()
    handles = [_handle(t) for t in ("usb", "usb", "bt", "bt")]
    macs = [m.upper() for m in JOGADORES]
    ctl._handles = dict(zip(macs, handles, strict=True))
    nos = {m: _NoDeLed() for m in macs}
    ctl._sysfs = dict(nos)
    return ctl, handles, nos


NUMERO_DO_PERFIL = (False, False, True, False, False)


def _com_o_numero_do_perfil(ctl: Any) -> None:
    ctl._merged_desired_for_key = lambda *_a, **_k: bp._DesiredOutput(
        player_leds=NUMERO_DO_PERFIL, player_led_brightness=2)


def _no_0x31(report: list[int]) -> tuple[RGB, int]:
    common = report[3:50]
    cor = (common[COMMON_LIGHTBAR_R], common[COMMON_LIGHTBAR_R + 1], common[COMMON_LIGHTBAR_B])
    return cor, common[COMMON_PLAYER_LEDS]


@pytest.mark.parametrize("indice", [0, 1, 2, 3])
def test_o_quadro_das_estrelas_leva_barra_e_luzinhas_juntas_no_cabo_e_no_radio(indice: int) -> None:
    ctl, handles, nos = _mesa()
    _com_o_numero_do_perfil(ctl)
    mac = JOGADORES[indice]
    luzes = (True, False, True, False, False)
    assert ctl.pintar_o_quadro_da_luz_sem_lembrar(mac, (10, 20, 30), luzes) is True
    assert nos[mac.upper()].cores[-1] == (10, 20, 30)
    assert nos[mac.upper()].numeros[-1] == luzes
    if indice >= 2:
        quadros = [r for r in handles[indice].escritos if r[0] == 0x31]
        assert len(quadros) == 1, "dois reports custariam quatro fatias de rádio"
        cor, bits = _no_0x31(quadros[0])
        assert cor == (10, 20, 30) and bits & 0b00101 == 0b00101 and bits & 0b11010 == 0


def test_com_luzinhas_none_o_numero_do_jogador_e_o_resolvido_do_controle() -> None:
    ctl, _handles, nos = _mesa()
    _com_o_numero_do_perfil(ctl)
    assert ctl.pintar_o_quadro_da_luz_sem_lembrar(JOGADORES[0], (10, 20, 30), None) is True
    assert nos[JOGADORES[0].upper()].numeros[-1] == NUMERO_DO_PERFIL


def test_o_quadro_das_estrelas_nao_entra_no_estado_desejado() -> None:
    ctl, _handles, _nos = _mesa()
    _com_o_numero_do_perfil(ctl)
    ctl.pintar_o_quadro_da_luz_sem_lembrar(JOGADORES[2], (10, 20, 30), (True,) * 4 + (False,))
    assert not ctl._desired_by_uniq


def test_controle_que_nao_esta_ligado_nao_escreve_nada() -> None:
    ctl, handles, _nos = _mesa()
    assert ctl.pintar_o_quadro_da_luz_sem_lembrar("aa:bb:cc:00:00:09", (1, 2, 3), None) is False
    assert not any(h.escritos for h in handles)


def test_o_escritor_de_producao_chama_o_quadro_do_backend() -> None:
    chamadas: list[tuple[str, RGB, Any]] = []

    def pintar(uniq: str, cor: RGB, luzinhas: Any) -> bool:
        chamadas.append((uniq, cor, luzinhas))
        return True

    controller = SimpleNamespace(pintar_o_quadro_da_luz_sem_lembrar=pintar)
    escrever = luz.escritor_do_quadro(SimpleNamespace(controller=controller))
    assert escrever(JOGADORES[0], (1, 2, 3), (True,) * 5) is True
    assert chamadas == [(JOGADORES[0], (1, 2, 3), (True,) * 5)]
    sem_backend = luz.escritor_do_quadro(SimpleNamespace(controller=None))
    assert sem_backend(JOGADORES[0], (1, 2, 3), None) is False


def _ctx_g5(n: int = 1) -> Any:
    import pacotes
    from hefesto_dualsense4unix.core.led_control import player_slot_color

    uniq = JOGADORES[n - 1]
    return pacotes.Contexto(
        state={"active_profile": ""},
        mesa=[{"pref": f"p{n}", "jogador": n, "uniq": uniq, "nome": "Régua", "via": "USB",
               "cor": "starlight-blue"}],
        conectados=[{"uniq": uniq, "connected": True, "transport": "usb", "index": n - 1,
                     "player": n, "lightbar_rgb": list(player_slot_color(n))}],
        estados={})


@pytest.mark.parametrize("base", ["aurora", "estrelas", "cor-da-bateria", "cor-da-temperatura"])
@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_escolher_o_efeito_grava_o_texto_e_a_lista_o_reconhece(n: int, base: str) -> None:
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_computador
    from pacotes import a04_iluminacao as a04

    uniq = JOGADORES[n - 1]
    cor = a04.pacote(_ctx_g5(n))["colunas"][uniq]["hex"].lstrip("#").upper()
    _gesto("efeito-da-luz")(_ctx_g5(n), {"uniq": uniq, "valor": f"base:{base}"}, None)
    guardado = o_computador().controles[uniq.replace(":", "")].leds.efeito
    assert guardado == (f"{base};;5" if base in BASES_SEM_COR_DA_LUZ else f"{base};{cor};5")
    coluna = a04.pacote(_ctx_g5(n))["colunas"][uniq]
    assert coluna[a04.CAMPO_DO_EFEITO] == f"base:{base}"
    assert coluna[a04.CAMPO_DA_DICA_DO_EFEITO] == a04.DICA_DA_BASE[base]


def test_trocar_a_cor_leva_a_aurora_e_as_estrelas_junto_mas_nao_a_bateria() -> None:
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_computador
    from pacotes import a04_iluminacao as a04

    class _Ponte:
        def led_set_detalhado(self, *_a: Any, **_k: Any) -> dict[str, Any]:
            return {"aplicado_em": [JOGADORES[0]], "guardado_em": []}

    for base, esperado in (("aurora", "aurora;FF8000;5"), ("estrelas", "estrelas;FF8000;5"),
                           ("cor-da-bateria", "cor-da-bateria;;5")):
        _gesto("efeito-da-luz")(_ctx_g5(), {"uniq": JOGADORES[0], "valor": f"base:{base}"}, None)
        a04.cor(_ctx_g5(), {"uniq": JOGADORES[0], "hex": "FF8000"}, _Ponte())
        assert o_computador().controles["aabbcc000001"].leds.efeito == esperado, base


INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"


UNIQS = [f"aabbcc00000{n}" for n in (1, 2, 3, 4)]


MACS = [f"AA:BB:CC:00:00:0{n}" for n in (1, 2, 3, 4)]


BRILHOS = (0.01, 0.08, 0.5, 0.99, 1.0)


@dataclass(frozen=True)
class Escolha:
    uniq: str
    numero: int
    cor: RGB | None
    procedencia: object
    brilho: float


AMARELO: RGB = (255, 255, 0)


VERDE_AGUA: RGB = (0, 255, 128)


ROSA: RGB = (255, 0, 128)


BRANCO: RGB = (255, 255, 255)


AZUL: RGB = (0, 0, 255)


VERDE: RGB = (0, 255, 0)


MESA_DAS_0230 = (
    Escolha(UNIQS[0], 1, VERMELHO, LEGADO, 1.0),
    Escolha(UNIQS[1], 2, AMARELO, 1, 0.08),
    Escolha(UNIQS[2], 3, LARANJA, 3, 1.0),
    Escolha(UNIQS[3], 4, VERDE_AGUA, 4, 0.99),
)


MESA_DAS_0124 = (
    Escolha(UNIQS[0], 1, VERMELHO, LEGADO, 1.0),
    Escolha(UNIQS[1], 2, AMARELO, 1, 0.08),
    Escolha(UNIQS[2], 3, ROSA, LEGADO, 1.0),
    Escolha(UNIQS[3], 4, BRANCO, 4, 0.99),
)


MESA_SEM_PALETA = (
    Escolha(UNIQS[0], 1, AZUL, 1, 1.0),
    Escolha(UNIQS[1], 2, AZUL, 2, 0.5),
    Escolha(UNIQS[2], 3, None, DO_GLOBAL, 0.5),
    Escolha(UNIQS[3], 4, VERDE, 4, 1.0),
)


GLOBAL_AZUL: RGB = AZUL


MESA_DO_LEGADO_ESCURO = (
    Escolha(UNIQS[0], 1, None, DA_PALETA, 1.0),
    Escolha(UNIQS[1], 2, (0, 0, 209), LEGADO, 1.0),
    Escolha(UNIQS[2], 3, None, DA_PALETA, 0.5),
    Escolha(UNIQS[3], 4, LARANJA, 4, 1.0),
)


MESAS = {
    "0230": (MESA_DAS_0230, True),
    "0124": (MESA_DAS_0124, True),
    "sem-paleta": (MESA_SEM_PALETA, False),
    "legado-escuro": (MESA_DO_LEGADO_ESCURO, True),
}


def _na_escala(cor: RGB, brilho: float) -> RGB:
    return lc.LedSettings(lightbar=cor).apply_brightness(brilho).lightbar


def _pecas(escolhas: tuple[Escolha, ...], paleta: bool) -> list[PecaDaMesa]:
    pecas = []
    for e in escolhas:
        do_numero = _na_escala(player_slot_color(e.numero), e.brilho) if paleta else None
        if e.cor is not None:
            pedida, procedencia = _na_escala(e.cor, e.brilho), e.procedencia
        elif paleta:
            pedida, procedencia = do_numero, DA_PALETA
        else:
            pedida, procedencia = _na_escala(GLOBAL_AZUL, e.brilho), DO_GLOBAL
        pecas.append(PecaDaMesa(uniq=e.uniq, pedida=pedida, do_numero=do_numero,
                                procedencia=procedencia, numero=e.numero,
                                brilho=e.brilho))
    return pecas


def _variacoes(escolhas: tuple[Escolha, ...]):
    for i, outra in enumerate(escolhas):
        for brilho in BRILHOS:
            if brilho == outra.brilho:
                continue
            nova = list(escolhas)
            nova[i] = replace(outra, brilho=brilho)
            yield i, brilho, tuple(nova)


@pytest.mark.parametrize("nome", sorted(MESAS))
def test_o_tom_de_uma_peca_nao_depende_do_brilho_de_outra(nome: str) -> None:
    escolhas, paleta = MESAS[nome]
    base = cores_sem_colisao(_pecas(escolhas, paleta))
    trocas = []
    for i, brilho, variada in _variacoes(escolhas):
        saida = cores_sem_colisao(_pecas(variada, paleta))
        for j, peca in enumerate(escolhas):
            if j != i and saida.get(peca.uniq) != base.get(peca.uniq):
                trocas.append(
                    f"P{escolhas[i].numero} a {brilho:.0%} trocou a luz do "
                    f"P{peca.numero}: {base.get(peca.uniq)} -> {saida.get(peca.uniq)}")
    assert trocas == []


def test_a_repetida_e_o_global_cedem_pelo_tom() -> None:
    saida = cores_sem_colisao(_pecas(MESA_SEM_PALETA, False))
    for uniq in (UNIQS[1], UNIQS[2]):
        assert not lc._mesmo_tom(saida[uniq], saida[UNIQS[0]]), saida


def _provider(ranks: dict[str, int]) -> Any:
    def provider(uniq: str) -> Any:
        slot = ranks.get(uniq)
        if slot is None:
            return None
        return bp._DesiredOutput(led=player_slot_color(slot))

    provider.numero_do_slot = ranks.get  # type: ignore[attr-defined]
    provider.uniqs_da_mesa = lambda: list(ranks)  # type: ignore[attr-defined]
    return provider


def _fosseis_do_daemon(escolhas: tuple[Escolha, ...]) -> frozenset[str]:
    ctl = bp.PyDualSenseController()
    ctl._handles = dict.fromkeys(MACS)
    ctl.set_auto_output_provider(_provider({e.uniq: e.numero for e in escolhas}))
    ctl.set_game_authority_provider(lambda: "daemon")
    ctl.set_led_scales({e.uniq: e.brilho for e in escolhas},
                       brilho_do_perfil=1.0, cor_do_perfil=None)
    ctl.reset_profile_overrides(
        {e.uniq: OutputSpec(led=_na_escala(e.cor, e.brilho))
         for e in escolhas if e.cor is not None},
        procedencias={e.uniq: e.procedencia for e in escolhas
                      if isinstance(e.procedencia, int)},
    )
    with ctl._io_lock:
        return lc.fosseis(ctl._mesa_de_cores_locked(incluir_coop=True))


def _fosseis_da_tela(escolhas: tuple[Escolha, ...]) -> frozenset[str]:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.pacotes`, que carrega o GTK")
    for caminho in (str(RAIZ / "src"), str(INTERFACE)):
        if caminho not in sys.path:
            sys.path.insert(0, caminho)
    from pacotes import Contexto
    from pacotes import a04_iluminacao as a04

    conectados = [{"uniq": e.uniq, "player_slot": e.numero, "connected": True}
                  for e in escolhas]
    controllers: dict[str, Any] = {}
    for e in escolhas:
        if e.cor is None:
            continue
        leds: dict[str, Any] = {"lightbar": list(e.cor),
                                "lightbar_brightness": e.brilho}
        if isinstance(e.procedencia, int):
            leds["lightbar_para_o_numero"] = e.procedencia
        controllers[a04.chave_do_override(e.uniq)] = {"leds": leds}
    cru = {"leds": {"auto_player_colors": True, "lightbar_brightness": 1.0},
           "controllers": controllers}
    ctx = Contexto(state={}, mesa=[], conectados=conectados, estados={})
    return frozenset(
        c["uniq"] for c in conectados
        if any(e.uniq == c["uniq"] and e.cor is not None for e in escolhas)
        and a04._a_cor_guardada_que_vale(ctx, cru, c) is None
    )


@pytest.mark.parametrize("nome", ["0230", "0124", "legado-escuro"])
def test_a_tela_e_o_daemon_dizem_o_mesmo_fossil(nome: str) -> None:
    escolhas, _paleta = MESAS[nome]
    divergencias = []
    for _i, brilho, variada in [(None, None, escolhas), *_variacoes(escolhas)]:
        tela, daemon = _fosseis_da_tela(variada), _fosseis_do_daemon(variada)
        if tela != daemon:
            divergencias.append(f"{brilho}: tela={sorted(tela)} daemon={sorted(daemon)}")
    assert divergencias == []


def test_o_legado_da_cor_de_outro_numero_e_fossil_em_todo_brilho() -> None:
    for brilho in (0.99, 1.0):
        variada = tuple(replace(e, brilho=brilho) if e.numero == 4 else e
                        for e in MESA_DAS_0124)
        assert UNIQS[2] in _fosseis_do_daemon(variada)


BRANCO_ID = "aabbcc0000b1"


BRANCO_ID_2 = "aabbcc0000b2"


SEM_PLASTICO = "aabbcc0000c1"


@pytest.fixture
def registro(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod
    from hefesto_dualsense4unix.integrations import cor_do_plastico as cp
    from hefesto_dualsense4unix.utils import xdg_paths

    def config_de_mentira(ensure: bool = False) -> pathlib.Path:
        if ensure:
            tmp_path.mkdir(parents=True, exist_ok=True)
        return tmp_path

    monkeypatch.setattr(xdg_paths, "config_dir", config_de_mentira)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: "boot-da-luz")
    perguntas: list[str] = []

    def leitor(uniq: str) -> Any:
        perguntas.append(uniq)
        if uniq in (BRANCO_ID, BRANCO_ID_2):
            return cp.IdentidadeDeFabrica(serial="DUBLE00##########",
                                          cor=cp.cor_do_nome("White"))
        return cp.IdentidadeDeFabrica(serial="DUBLE01##########", cor=None)

    monkeypatch.setattr(cp, "ler_identidade_pelo_cabo", leitor)
    reg = id_mod.ControllerIdentityRegistry()
    reg.perguntas = perguntas  # type: ignore[attr-defined]
    return reg


def _esperar_o_plastico(reg: Any, *uniqs: str) -> None:
    import time

    fim = time.monotonic() + 5.0
    while time.monotonic() < fim:
        if all(reg.identidade_de_fabrica(u) is not None for u in uniqs):
            return
        time.sleep(0.01)
    raise AssertionError(f"o plástico de {uniqs} não chegou ao registro")


def _mesa_do_registro(reg: Any, uniqs: list[str]) -> Any:
    from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod

    provider = id_mod.make_auto_output_provider(reg)
    reg.sync_connected(uniqs)
    reg.liberar_as_lampadas()
    return provider


def test_o_white_lido_acende_branco_e_sem_plastico_acende_o_numero(registro: Any) -> None:
    provider = _mesa_do_registro(registro, [BRANCO_ID, SEM_PLASTICO])
    _esperar_o_plastico(registro, BRANCO_ID, SEM_PLASTICO)
    assert provider(BRANCO_ID).led == BRANCO
    numero = provider.numero_do_slot(SEM_PLASTICO)
    assert provider(SEM_PLASTICO).led == player_slot_color(numero)


def test_dois_white_o_segundo_cai_no_numero(registro: Any) -> None:
    provider = _mesa_do_registro(registro, [BRANCO_ID, BRANCO_ID_2])
    _esperar_o_plastico(registro, BRANCO_ID, BRANCO_ID_2)
    ctl = bp.PyDualSenseController()
    ctl._handles = {"AA:BB:CC:00:00:B1": None, "AA:BB:CC:00:00:B2": None}
    ctl.set_auto_output_provider(provider)
    ctl.set_game_authority_provider(lambda: "daemon")
    with ctl._io_lock:
        saida = cores_sem_colisao(ctl._mesa_de_cores_locked(incluir_coop=True))
    primeiro, segundo = sorted((BRANCO_ID, BRANCO_ID_2), key=provider.numero_do_slot)
    assert saida[primeiro] == BRANCO
    assert saida[segundo] == player_slot_color(provider.numero_do_slot(segundo))


def test_o_degrau_4_da_tela_diz_o_mesmo_que_o_provider(registro: Any) -> None:
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.pacotes`, que carrega o GTK")
    for caminho in (str(RAIZ / "src"), str(INTERFACE)):
        if caminho not in sys.path:
            sys.path.insert(0, caminho)
    from pacotes import Contexto
    from pacotes import a04_iluminacao as a04

    provider = _mesa_do_registro(registro, [BRANCO_ID, SEM_PLASTICO])
    _esperar_o_plastico(registro, BRANCO_ID, SEM_PLASTICO)
    conectados = []
    for uniq in (BRANCO_ID, SEM_PLASTICO):
        achado = registro.identidade_de_fabrica(uniq)
        conectados.append({
            "uniq": uniq, "player_slot": provider.numero_do_slot(uniq),
            "connected": True,
            "modelo": None if achado.cor is None else achado.cor.nome,
        })
    ctx = Contexto(state={}, mesa=[], conectados=conectados, estados={})
    for c in conectados:
        assert a04._a_cor_de_agora(ctx, None, c) == provider(c["uniq"]).led, c


def _tom(nome: str) -> RGB:
    from hefesto_dualsense4unix.integrations.cor_do_plastico import tom_da_luz_do_nome

    tom = tom_da_luz_do_nome(nome)
    assert tom is not None, nome
    return tom


ROXO_DA_PALETA: RGB = player_slot_color(8)


def _automatica(uniq: str, numero: int, plastico: str | None,
                brilho: float = 1.0) -> PecaDaMesa:
    do_numero = _na_escala(player_slot_color(numero), brilho)
    do_plastico = None if plastico is None else _na_escala(_tom(plastico), brilho)
    pedida = do_plastico if do_plastico is not None else do_numero
    return PecaDaMesa(uniq=uniq, pedida=pedida, do_numero=do_numero,
                      procedencia=DA_PALETA, numero=numero, brilho=brilho,
                      do_plastico=do_plastico)


def _escolhida(uniq: str, numero: int, cor: RGB, plastico: str | None,
               brilho: float = 1.0) -> PecaDaMesa:
    base = _automatica(uniq, numero, plastico, brilho)
    return replace(base, pedida=_na_escala(cor, brilho), procedencia=numero)


@pytest.mark.parametrize("via", ["usb", "bt"])
@pytest.mark.parametrize("k", [1, 2, 3, 4], ids=["P1", "P2", "P3", "P4"])
@pytest.mark.parametrize(("plastico", "escolha"), [
    ("Galactic Purple", ROXO_DA_PALETA),
    ("Cosmic Red", ROSA),
    ("White", (252, 252, 252)),
], ids=["roxo-ao-lado-do-galactic", "rosa-ao-lado-do-cosmic", "branco-ao-lado-do-white"])
def test_a_escolha_ao_lado_de_um_plastico_vizinho_fica(plastico: str, escolha: RGB,
                                                        k: int, via: str) -> None:
    del via
    numeros = [1, 2, 3, 4]
    quem_escolhe = numeros[(k % 4)]
    mesa = []
    for n in numeros:
        uniq = UNIQS[n - 1]
        if n == k:
            mesa.append(_automatica(uniq, n, plastico))
        elif n == quem_escolhe:
            mesa.append(_escolhida(uniq, n, escolha, "Starlight Blue"))
        else:
            mesa.append(_automatica(uniq, n, None))
    saida = cores_sem_colisao(mesa)
    assert saida[UNIQS[quem_escolhe - 1]] == escolha, saida
    assert not lc._mesmo_tom(saida[UNIQS[k - 1]], escolha), saida
    luzes = list(saida.values())
    for i, a in enumerate(luzes):
        for b in luzes[i + 1:]:
            assert not lc._mesmo_tom(a, b), saida


def test_na_mesa_das_0230_cada_plastico_acende_a_luz_da_prova() -> None:
    mesa = [
        replace(_automatica(UNIQS[0], 1, "Cosmic Red"), pedida=VERMELHO,
                procedencia=LEGADO),
        replace(_automatica(UNIQS[1], 2, "White", 0.08),
                pedida=_na_escala(AMARELO, 0.08), procedencia=1),
        _escolhida(UNIQS[2], 3, LARANJA, "Starlight Blue"),
        _escolhida(UNIQS[3], 4, VERDE_AGUA, "Galactic Purple", 0.99),
    ]
    saida = cores_sem_colisao(mesa)
    assert saida == {
        UNIQS[0]: VERMELHO,
        UNIQS[1]: _na_escala(AMARELO, 0.08),
        UNIQS[2]: LARANJA,
        UNIQS[3]: _na_escala(VERDE_AGUA, 0.99),
    }, saida


def test_o_tique_de_presenca_pergunta_o_plastico_sem_state_full(registro: Any) -> None:
    provider = _mesa_do_registro(registro, [BRANCO_ID])
    _esperar_o_plastico(registro, BRANCO_ID)
    assert registro.perguntas == [BRANCO_ID]
    assert provider.tom_do_plastico(BRANCO_ID) == BRANCO
    registro.sync_connected([BRANCO_ID])
    assert registro.perguntas == [BRANCO_ID]


@pytest.mark.parametrize(("uniq", "reafirma"), [(BRANCO_ID, True), (SEM_PLASTICO, False)],
                         ids=["plastico-com-tom", "sem-plastico"])
def test_a_luz_converge_quando_o_plastico_chega(registro: Any, uniq: str,
                                               reafirma: bool) -> None:
    import threading

    chegou = threading.Event()
    ctl = bp.PyDualSenseController()
    ctl.reassert_resolved_outputs = lambda **_k: chegou.set()  # type: ignore[method-assign]
    provider = _mesa_do_registro(registro, [])
    ctl.set_auto_output_provider(provider)
    registro.sync_connected([uniq])
    _esperar_o_plastico(registro, uniq)
    assert chegou.wait(2.0 if reafirma else 0.3) is reafirma


def test_sem_a_fiacao_do_daemon_nenhuma_pergunta_sai(registro: Any) -> None:
    registro.sync_connected([BRANCO_ID])
    assert registro.perguntas == []
    assert registro.identidade_de_fabrica(BRANCO_ID) is None


LIDA_COMO_PRETO = 20


BRILHO_DAS_0230 = 0.08


def _tons_da_regua() -> list[RGB]:
    from hefesto_dualsense4unix.integrations import cor_do_plastico as cp

    tons = [player_slot_color(n) for n in range(1, 9)]
    for cor in cp.TABELA.values():
        tom = cp.tom_da_luz(cor)
        if tom is not None and tom not in tons:
            tons.append(tom)
    return tons


def _piso_do_dono() -> int:
    return int(255 * lc.PISO_DO_BRILHO)


@pytest.mark.parametrize("tom", _tons_da_regua(), ids=lambda t: "#{:02X}{:02X}{:02X}".format(*t))
def test_todo_passo_do_trilho_acende_uma_cor_que_se_ve(tom: RGB) -> None:
    anterior: RGB | None = None
    for pct in range(1, 101):
        luz = _na_escala(tom, pct / 100)
        assert max(luz) >= _piso_do_dono(), (pct, luz)
        if anterior is not None:
            assert all(a <= b for a, b in zip(anterior, luz, strict=True)), (pct, anterior, luz)
            assert luz != anterior, f"o passo de {pct - 1}% a {pct}% não muda a luz {luz}"
        anterior = luz
    assert _na_escala(tom, 0.0) == (0, 0, 0), "o 0% (o «Desligar») apaga"


@pytest.mark.parametrize("tom", _tons_da_regua(), ids=lambda t: "#{:02X}{:02X}{:02X}".format(*t))
def test_a_oito_por_cento_a_luz_nao_e_mais_a_que_o_usuario_leu_como_preto(tom: RGB) -> None:
    assert max(_na_escala(tom, BRILHO_DAS_0230)) > LIDA_COMO_PRETO


def test_o_provider_acende_no_piso(registro: Any) -> None:
    registro.configure(brightness=BRILHO_DAS_0230)
    provider = _mesa_do_registro(registro, [SEM_PLASTICO])
    _esperar_o_plastico(registro, SEM_PLASTICO)
    assert max(provider(SEM_PLASTICO).led) > LIDA_COMO_PRETO


@pytest.mark.parametrize("brilho_do_perfil", [1.0, None], ids=["com-o-perfil", "fator-sem-base"])
def test_o_trilho_por_controle_acende_no_piso(brilho_do_perfil: float | None) -> None:
    escolhas = MESA_DO_LEGADO_ESCURO
    ctl = bp.PyDualSenseController()
    ctl._handles = dict.fromkeys(MACS)
    ctl.set_auto_output_provider(_provider({e.uniq: e.numero for e in escolhas}))
    ctl.set_game_authority_provider(lambda: "daemon")
    ctl.set_led_scales({UNIQS[0]: BRILHO_DAS_0230}, brilho_do_perfil=brilho_do_perfil,
                       cor_do_perfil=None)
    with ctl._io_lock:
        luz = ctl._merged_desired_for_key(MACS[0]).led
    assert luz == _na_escala(player_slot_color(1), BRILHO_DAS_0230)
    assert max(luz) > LIDA_COMO_PRETO


def test_o_perfil_aplicado_acende_no_piso(tmp_path: pathlib.Path,
                                          monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.profiles.manager import ProfileManager
    from hefesto_dualsense4unix.profiles.schema import LedsConfig, MatchCriteria, Profile
    from hefesto_dualsense4unix.testing import FakeController

    perfil = Profile(name="piso", match=MatchCriteria(window_class=["piso_class"]),
                     priority=10,
                     leds=LedsConfig(lightbar=AMARELO, lightbar_brightness=BRILHO_DAS_0230))
    fc = FakeController()
    fc.connect()
    ProfileManager(controller=fc).apply(perfil)
    assert fc.last_led is not None
    assert tuple(fc.last_led.color) == _na_escala(AMARELO, BRILHO_DAS_0230)
    assert max(fc.last_led.color) > LIDA_COMO_PRETO


@pytest.mark.asyncio
async def test_o_led_set_da_aba_acende_no_piso(tmp_path: pathlib.Path) -> None:
    from tests.unit.apoio_fecha_iluminacao_01_duas_pecas_nunca_tem_a_mesma_cor import (
        MACS as MACS_DA_MESA,
    )
    from tests.unit.apoio_fecha_iluminacao_01_duas_pecas_nunca_tem_a_mesma_cor import (
        _mesa_de_quatro,
    )

    server, _ctl, nos = _mesa_de_quatro(tmp_path, overrides={})
    await server._handle_led_set({"rgb": list(AMARELO), "brightness": BRILHO_DAS_0230,
                                  "uniq": MACS_DA_MESA[1]})
    assert nos[MACS_DA_MESA[1]].rgb[-1] == _na_escala(AMARELO, BRILHO_DAS_0230)
    assert max(nos[MACS_DA_MESA[1]].rgb[-1]) > LIDA_COMO_PRETO


JOGADORES_G7 = (1, 2, 3, 4)


MACS_G7 = {n: f"AA:BB:CC:00:00:0{n}" for n in JOGADORES_G7}


UNIQS_G7 = {n: f"aabbcc00000{n}" for n in JOGADORES_G7}


CORES = {1: (255, 255, 255), 2: (255, 0, 0), 3: (128, 0, 255), 4: (255, 128, 0)}


NENHUMA = (False, False, False, False, False)


PRODUTO = {"dualsense": 0x0CE6, "edge": 0x0DF2}


VIA_DA_MESA_MISTURADA = {1: "cabo", 2: "radio", 3: "cabo", 4: "radio"}


EXTENSAO = "extensao:imersao"


class _No:
    def __init__(self) -> None:
        self.cores: list[tuple[int, int, int]] = []
        self.numeros: list[tuple[bool, ...]] = []

    def set_rgb(self, r: int, g: int, b: int, verify: bool = False) -> bool:
        self.cores.append((r, g, b))
        return True

    def set_players(self, bits: tuple[bool, ...]) -> bool:
        self.numeros.append(tuple(bits))
        return True

    def invalidate_cache(self) -> None:
        return None


def _handle_g7(via: str, produto: int = PRODUTO["dualsense"]) -> SimpleNamespace:
    handle = SimpleNamespace(
        triggerL=DSTrigger(), triggerR=DSTrigger(), light=DSLight(), audio=DSAudio(),
        _raw_trigger_left=None, _raw_trigger_right=None,
        is_edge=produto == PRODUTO["edge"], connected=True, escritos=[],
    )
    if via == "radio":
        handle.conType = SimpleNamespace(name="BT")
        handle.writeReport = handle.escritos.append
    return handle


@pytest.fixture
def _sem_os_nos_de_entrada_da_maquina(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(evdev_reader, "find_dualsense_evdev", lambda: None)


@pytest.fixture
def registro_g7(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod
    from hefesto_dualsense4unix.integrations import cor_do_plastico as cp
    from hefesto_dualsense4unix.utils import xdg_paths

    def config_de_mentira(ensure: bool = False) -> pathlib.Path:
        tmp_path.mkdir(parents=True, exist_ok=True)
        return tmp_path

    monkeypatch.setattr(xdg_paths, "config_dir", config_de_mentira)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: "boot-da-luz")
    monkeypatch.setattr(
        cp, "ler_identidade_pelo_cabo",
        lambda uniq: cp.IdentidadeDeFabrica(serial="DUBLE01##########", cor=None))
    return id_mod.ControllerIdentityRegistry()


def _perfil_do_diario(jogadores: tuple[int, ...] = (1,), *, modo_da_luz: str | None = "personalizado"
                      ) -> Profile:
    return Profile.model_validate({
        "name": "Jogo do diário",
        "match": {"type": "criteria", "window_class": ["steam_app_1"]},
        "priority": 80,
        "triggers": {"left": {"mode": "Rigid", "params": [5, 200]},
                     "right": {"mode": "Rigid", "params": [5, 200]},
                     "modo": EXTENSAO},
        "leds": {"lightbar": [0, 0, 0], "player_leds": [False] * 5,
                 "lightbar_brightness": 1.0, "auto_player_colors": True,
                 "player_led_brightness": "fraco", "modo": modo_da_luz},
        "controllers": {
            UNIQS_G7[n]: {"leds": {"lightbar": list(CORES[n]), "lightbar_para_o_numero": n,
                                "player_led_brightness": "forte"}}
            for n in jogadores
        },
        "controles_modo": "personalizado",
    })


class _MesaG7:
    def __init__(self, registro_g7: Any, jogadores: tuple[int, ...] = (1,),
                 vias: dict[int, str] | None = None, produto: int = PRODUTO["dualsense"]) -> None:
        from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod

        self.sinal = SimpleNamespace(valor="daemon")
        self.ctl = bp.PyDualSenseController()
        self.nos = {n: _No() for n in jogadores}
        vias = vias or {}
        self.handles = {n: _handle_g7(vias.get(n, "cabo"), produto) for n in jogadores}
        self.ctl._handles = {MACS_G7[n]: self.handles[n] for n in jogadores}
        self.ctl._sysfs = {MACS_G7[n]: self.nos[n] for n in jogadores}
        self.ctl._primary_key = MACS_G7[jogadores[0]]
        self.ctl.set_game_authority_provider(lambda: self.sinal.valor)
        self.provider: Any = id_mod.make_auto_output_provider(registro_g7)
        registro_g7.sync_connected([UNIQS_G7[n] for n in jogadores])
        registro_g7.liberar_as_lampadas()
        self.ctl.set_auto_output_provider(self.provider)
        self.daemon = SimpleNamespace(
            controller=self.ctl, identity_registry=registro_g7, display_authority="daemon",
            sinal=self.sinal)

    def autoridade(self, para: str) -> None:
        self.sinal.valor = para
        self.daemon.display_authority = para

    def lancar(self, perfil: Profile) -> None:
        ProfileManager(controller=self.ctl).apply(perfil, origin="launch")

    def o_jogo_acende(self, bits: tuple[bool, ...], n: int = 1) -> None:
        gamepad.apply_game_player_leds(self.daemon, bits, target_uniq=MACS_G7[n])  # type: ignore[arg-type]

    def resolvido(self, n: int = 1) -> bp._DesiredOutput:
        with self.ctl._io_lock:
            return self.ctl._merged_desired_for_key(MACS_G7[n])

    def numero(self, n: int = 1) -> tuple[bool, ...]:
        return player_led_pattern(int(self.provider.numero_do_slot(UNIQS_G7[n])))


def _o_que_o_controle_mostra(mesa: _MesaG7, n: int = 1) -> tuple[Any, Any]:
    r = mesa.resolvido(n)
    return r.led, r.player_leds


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
def test_a_sequencia_do_diario_deixa_a_cor_e_o_numero_do_controle(registro_g7: Any) -> None:
    mesa = _MesaG7(registro_g7)
    mesa.lancar(_perfil_do_diario())
    assert _o_que_o_controle_mostra(mesa) == (CORES[1], player_led_pattern(1))

    mesa.autoridade("game")
    marca = len(mesa.nos[1].numeros)
    mesa.o_jogo_acende(NENHUMA)
    assert _o_que_o_controle_mostra(mesa) == (CORES[1], player_led_pattern(1))
    mesa.autoridade("daemon")
    mesa.ctl.reassert_resolved_outputs()
    mesa.autoridade("game")
    mesa.ctl.reassert_resolved_outputs()
    assert NENHUMA not in mesa.nos[1].numeros[marca:]
    mesa.lancar(_perfil_do_diario())

    assert _o_que_o_controle_mostra(mesa) == (CORES[1], player_led_pattern(1))
    assert mesa.nos[1].numeros[-1] == player_led_pattern(1)
    assert mesa.nos[1].cores[-1] == CORES[1]
    assert UNIQS_G7[1] not in mesa.ctl._game_output_by_uniq


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
def test_o_zero_com_o_hefesto_na_autoridade_nao_fica_retido(registro_g7: Any) -> None:
    mesa = _MesaG7(registro_g7)
    mesa.lancar(_perfil_do_diario())

    mesa.o_jogo_acende(NENHUMA)

    assert UNIQS_G7[1] not in mesa.ctl._retained_game_outputs
    mesa.autoridade("game")
    mesa.ctl.replay_retained_game_outputs()
    assert _o_que_o_controle_mostra(mesa) == (CORES[1], player_led_pattern(1))


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
def test_o_numero_que_o_jogo_escreve_nao_vence_o_da_tela_e_o_zero_depois_nao_o_apaga(
    registro_g7: Any,
) -> None:
    mesa = _MesaG7(registro_g7)
    mesa.lancar(_perfil_do_diario())
    mesa.autoridade("game")
    marca = len(mesa.nos[1].numeros)

    mesa.o_jogo_acende(player_led_pattern(2))
    assert mesa.resolvido().player_leds == player_led_pattern(1), "o jogo venceu o número da tela"
    mesa.o_jogo_acende(NENHUMA)
    mesa.ctl.reassert_resolved_outputs()

    assert mesa.resolvido().player_leds == player_led_pattern(1)
    assert mesa.nos[1].numeros[-1] == player_led_pattern(1)
    assert NENHUMA not in mesa.nos[1].numeros[marca:]


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
def test_o_modo_da_extensao_sem_a_extensao_acende_a_luz_do_controle(
    registro_g7: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.mods import porta

    monkeypatch.setattr(porta, "extensoes_vivas", lambda: frozenset())
    mesa = _MesaG7(registro_g7)
    mesa.autoridade("game")
    mesa.lancar(_perfil_do_diario(modo_da_luz=EXTENSAO))

    assert _o_que_o_controle_mostra(mesa) == (CORES[1], player_led_pattern(1))


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
def test_a_extensao_viva_e_dona_da_luz_pinta_a_barra_e_nunca_o_escuro(
    registro_g7: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.mods import porta

    monkeypatch.setattr(porta, "extensoes_vivas", lambda: frozenset({"imersao"}))
    mesa = _MesaG7(registro_g7)
    mesa.autoridade("game")
    mesa.lancar(_perfil_do_diario(modo_da_luz=EXTENSAO))

    led, numero = _o_que_o_controle_mostra(mesa)
    assert led not in (None, (0, 0, 0))
    assert numero == player_led_pattern(1)
    mesa.ctl.apply_extension_output_for(MACS_G7[1], OutputSpec(led=(0, 200, 0)))
    assert _o_que_o_controle_mostra(mesa) == ((0, 200, 0), player_led_pattern(1))


def _report_do_jogo(bits: tuple[bool, ...], cor: tuple[int, int, int]) -> bytes:
    corpo = bytearray(47)
    corpo[1] = uhid_gamepad._PLAYER_INDICATOR_CONTROL_ENABLE | uhid_gamepad._LIGHTBAR_CONTROL_ENABLE
    corpo[43] = sum(1 << i for i, b in enumerate(bits) if b)
    corpo[44:47] = bytes(cor)
    return bytes([0x02]) + bytes(corpo)


class _RelogioG7:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def _pad_em_sessao(mesa: _MesaG7, player: int, modo: str, caminho: str) -> UhidDualSense:
    relogio = _RelogioG7()
    ralos = (gamepad.make_primary_replica_sinks(mesa.daemon)
             if player == 1 else CoopManager(mesa.daemon)._make_player_replica_sinks(MACS_G7[player]))
    pad = UhidDualSense(player=player, identity=MACS_G7[player], product=PRODUTO[modo],
                        time_fn=relogio, sleep_fn=lambda _s: None, **ralos)
    if caminho == "gadget":
        pad._gadget = _GadgetDoPad(cliente=None, fd=-1, gadget="g", serial=f"hefesto-pad-{player}")
    pad._handle_event(struct.pack("<I", UHID_START))
    pad._handle_event(struct.pack("<I", UHID_OPEN))
    relogio.t = _GAME_REPLICA_GRACE_S + 0.5
    return pad


def _o_jogo_escreve(pad: UhidDualSense, caminho: str, report: bytes) -> None:
    if caminho == "uhid":
        pad._handle_event(
            struct.pack("<I", UHID_OUTPUT)
            + report.ljust(HID_MAX_DESCRIPTOR_SIZE, b"\0")[:HID_MAX_DESCRIPTOR_SIZE]
            + struct.pack("<HB", len(report), 1))
        return
    leitura, escrita = os.pipe()
    try:
        os.set_blocking(leitura, False)
        os.write(escrita, report)
        uhid_gamepad._drenar_o_gadget(pad, leitura, select.POLLIN)
    finally:
        os.close(leitura)
        os.close(escrita)


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
@pytest.mark.parametrize("caminho", ["uhid", "gadget"])
@pytest.mark.parametrize("modo", ["dualsense", "edge"])
@pytest.mark.parametrize("aparelho", ["dualsense", "edge"])
def test_quatro_controles_no_cabo_e_no_radio_seguem_cada_um_com_o_seu(
    registro_g7: Any, aparelho: str, modo: str, caminho: str
) -> None:
    mesa = _MesaG7(registro_g7, JOGADORES_G7, VIA_DA_MESA_MISTURADA, PRODUTO[aparelho])
    mesa.lancar(_perfil_do_diario(JOGADORES_G7))
    mesa.autoridade("game")
    pads = {n: _pad_em_sessao(mesa, n, modo, caminho) for n in JOGADORES_G7}
    marcas = {n: len(mesa.nos[n].numeros) for n in JOGADORES_G7}

    for pad in pads.values():
        _o_jogo_escreve(pad, caminho, _report_do_jogo(NENHUMA, (0, 0, 0)))
    mesa.ctl.reassert_resolved_outputs()

    for n in JOGADORES_G7:
        assert _o_que_o_controle_mostra(mesa, n) == (CORES[n], mesa.numero(n)), n
        assert NENHUMA not in mesa.nos[n].numeros[marcas[n]:], n
        if VIA_DA_MESA_MISTURADA[n] == "radio":
            assert mesa.handles[n]._quadro_da_luz[1] == mesa.numero(n), n
    assert len({mesa.numero(n) for n in JOGADORES_G7}) == 4
    for pad in pads.values():
        pad._handle_event(struct.pack("<I", UHID_CLOSE))
    for n in JOGADORES_G7:
        assert _o_que_o_controle_mostra(mesa, n) == (CORES[n], mesa.numero(n)), n


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
def test_o_controle_sai_e_volta_com_o_jogo_aberto_e_o_jogo_reabre(registro_g7: Any) -> None:
    mesa = _MesaG7(registro_g7, (1, 2), {1: "cabo", 2: "radio"})
    mesa.lancar(_perfil_do_diario((1, 2)))
    mesa.autoridade("game")
    marcas = {n: len(mesa.nos[n].numeros) for n in (1, 2)}

    handle, no = mesa.ctl._handles.pop(MACS_G7[2]), mesa.ctl._sysfs.pop(MACS_G7[2])
    mesa.o_jogo_acende(NENHUMA, 2)
    mesa.ctl._handles[MACS_G7[2]], mesa.ctl._sysfs[MACS_G7[2]] = handle, no
    mesa.ctl.reassert_resolved_outputs()
    assert _o_que_o_controle_mostra(mesa, 2) == (CORES[2], mesa.numero(2))

    for _vez in range(2):
        pad = _pad_em_sessao(mesa, 1, "dualsense", "uhid")
        _o_jogo_escreve(pad, "uhid", _report_do_jogo(NENHUMA, (0, 0, 0)))
        assert _o_que_o_controle_mostra(mesa, 1) == (CORES[1], mesa.numero(1))
        pad._handle_event(struct.pack("<I", UHID_CLOSE))
        assert _o_que_o_controle_mostra(mesa, 1) == (CORES[1], mesa.numero(1))
    assert NENHUMA not in mesa.nos[1].numeros[marcas[1]:]
    assert NENHUMA not in mesa.nos[2].numeros[marcas[2]:]


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
def test_o_controle_de_fora_nao_recebe_o_numero_do_jogo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    escritos: list[Any] = []
    monkeypatch.setattr(external_leds, "hidraw_do_uniq", lambda _u: "/dev/hidraw99", raising=False)
    monkeypatch.setattr(external_leds, "luzes_do_externo", lambda *_a: ["luz"], raising=False)
    monkeypatch.setattr(external_leds, "retrato_das_luzes", lambda _c: {}, raising=False)
    monkeypatch.setattr(external_leds, "resolve_external_leds", lambda *_a: ("nintendo", "x"))
    monkeypatch.setattr(external_leds, "apply_player_number", lambda *a, **_k: escritos.append(a))
    monkeypatch.setattr(external_leds, "_set_brightness", lambda *a, **_k: escritos.append(a))
    daemon = SimpleNamespace(controller=SimpleNamespace(), display_authority="game")

    gamepad.apply_game_player_leds(daemon, player_led_pattern(2), target_uniq=MACS_G7[2])
    gamepad.apply_game_player_leds(daemon, NENHUMA, target_uniq=MACS_G7[2])

    assert escritos == [], "luz.replica_output_jogo: o número do jogo acendeu o controle de fora"


def _a_autoridade_cruza_a_borda(mesa: _MesaG7, para: str) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.game_signal import GameSignal

    anterior = mesa.sinal.valor
    mesa.autoridade(para)
    GameSignal().na_borda(mesa.daemon, anterior, para)


AUTOMATICO = "automatico"


COR_DO_JOGO = (0, 200, 0)


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
@pytest.mark.parametrize("vias", [(("cabo", "radio")), (("radio", "cabo"))])
def test_a_barra_preta_do_jogo_que_saiu_nao_vence_no_jogo_seguinte(
    registro_g7: Any, vias: tuple[str, str]
) -> None:
    mesa = _MesaG7(registro_g7, (1, 2), {1: vias[0], 2: vias[1]})
    mesa.lancar(_perfil_do_diario((1, 2), modo_da_luz=AUTOMATICO))
    _a_autoridade_cruza_a_borda(mesa, "game")
    da_tela = {n: mesa.resolvido(n).led for n in (1, 2)}
    for n in (1, 2):
        mesa.ctl.set_game_output_for(MACS_G7[n], led=COR_DO_JOGO)
        mesa.ctl.set_game_output_for(MACS_G7[n], led=(0, 0, 0))
        mesa.o_jogo_acende(NENHUMA, n)
        assert mesa.resolvido(n).led == (0, 0, 0), n

    _a_autoridade_cruza_a_borda(mesa, "daemon")
    _a_autoridade_cruza_a_borda(mesa, "game")
    mesa.lancar(_perfil_do_diario((1, 2), modo_da_luz=AUTOMATICO))

    for n in (1, 2):
        assert _o_que_o_controle_mostra(mesa, n) == (da_tela[n], mesa.numero(n)), n
        assert mesa.nos[n].cores[-1] == da_tela[n], n
        assert UNIQS_G7[n] not in mesa.ctl._game_output_by_uniq, n
        assert UNIQS_G7[n] not in mesa.ctl._jogo_provou_a_luz, n
    mesa.ctl.set_game_output_for(MACS_G7[1], led=(0, 0, 0))
    assert mesa.resolvido(1).led == da_tela[1]


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
def test_o_jogo_aberto_segue_mandando_na_barra_que_pintou(registro_g7: Any) -> None:
    mesa = _MesaG7(registro_g7)
    mesa.lancar(_perfil_do_diario(modo_da_luz=AUTOMATICO))
    _a_autoridade_cruza_a_borda(mesa, "game")
    mesa.ctl.set_game_output_for(MACS_G7[1], led=COR_DO_JOGO)
    mesa.lancar(_perfil_do_diario(modo_da_luz=AUTOMATICO))

    assert mesa.resolvido().led == COR_DO_JOGO
    assert UNIQS_G7[1] in mesa.ctl._jogo_provou_a_luz


PALETA_DO_SDL = ((0, 0, 64), (64, 0, 0), (0, 64, 0), (32, 0, 32))


def _o_jogo_pinta(pad: UhidDualSense, caminho: str, cor: tuple[int, int, int]) -> None:
    pad.time_fn.t += 1.0  # type: ignore[attr-defined]
    _o_jogo_escreve(pad, caminho, _report_do_jogo(NENHUMA, cor))
    pad._flush_replicas()


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
@pytest.mark.parametrize("modo_da_luz", [AUTOMATICO, "personalizado"])
@pytest.mark.parametrize("caminho", ["uhid", "gadget"])
def test_a_cor_automatica_do_sdl_e_o_preto_depois_nao_apagam_a_barra(
    registro_g7: Any, caminho: str, modo_da_luz: str
) -> None:
    mesa = _MesaG7(registro_g7, JOGADORES_G7, VIA_DA_MESA_MISTURADA)
    mesa.lancar(_perfil_do_diario(JOGADORES_G7, modo_da_luz=modo_da_luz))
    mesa.autoridade("game")
    da_tela = {n: mesa.resolvido(n).led for n in JOGADORES_G7}
    pads = {n: _pad_em_sessao(mesa, n, "dualsense", caminho) for n in JOGADORES_G7}

    import structlog

    with structlog.testing.capture_logs() as linhas:
        for n, pad in pads.items():
            _o_jogo_pinta(pad, caminho, PALETA_DO_SDL[n - 1])
            _o_jogo_pinta(pad, caminho, (0, 0, 0))
    mesa.ctl.reassert_resolved_outputs()

    esperado = "cor_automatica_do_sdl" if modo_da_luz == AUTOMATICO else "a_tela_manda_na_luz"
    chegou = {(x["uniq"], x["cor"]): x["veredito"] for x in linhas if x["event"] == "luz_de_fora"}
    for n in JOGADORES_G7:
        assert chegou[(UNIQS_G7[n], PALETA_DO_SDL[n - 1])] == esperado, n
        assert (UNIQS_G7[n], (0, 0, 0)) in chegou, n
    for n in JOGADORES_G7:
        assert da_tela[n] not in (None, (0, 0, 0)), n
        assert mesa.resolvido(n).led == da_tela[n], n
        assert mesa.nos[n].cores[-1] == da_tela[n], n
        assert UNIQS_G7[n] not in mesa.ctl._jogo_provou_a_luz, n


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
@pytest.mark.parametrize("vias", [(("cabo", "radio")), (("radio", "cabo"))])
def test_so_o_modo_automatico_deixa_o_jogo_mudar_a_barra(
    registro_g7: Any, vias: tuple[str, str]
) -> None:
    mesa = _MesaG7(registro_g7, (1, 2), {1: vias[0], 2: vias[1]})
    mesa.lancar(_perfil_do_diario((1, 2)))
    mesa.autoridade("game")
    pad = _pad_em_sessao(mesa, 2, "dualsense", "uhid")

    mesa.ctl.set_game_output_for(MACS_G7[1], led=COR_DO_JOGO)
    _o_jogo_pinta(pad, "uhid", COR_DO_JOGO)
    for n in (1, 2):
        assert mesa.resolvido(n).led == CORES[n], n
        assert mesa.nos[n].cores[-1] == CORES[n], n

    mesa.lancar(_perfil_do_diario((1, 2), modo_da_luz=AUTOMATICO))
    outra = (0, 0, 200)
    mesa.ctl.set_game_output_for(MACS_G7[1], led=outra)
    _o_jogo_pinta(pad, "uhid", outra)
    for n in (1, 2):
        assert mesa.resolvido(n).led == outra, n
    _o_jogo_pinta(pad, "uhid", (0, 0, 0))
    assert mesa.resolvido(2).led == (0, 0, 0)

    mesa.lancar(_perfil_do_diario((1, 2)))
    for n in (1, 2):
        assert mesa.resolvido(n).led == CORES[n], n
        assert mesa.nos[n].cores[-1] == CORES[n], n


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
def test_a_extensao_ligada_na_tela_pinta_e_o_jogo_nao_cobre(
    registro_g7: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.mods import porta

    monkeypatch.setattr(porta, "extensoes_vivas", lambda: frozenset({"imersao"}))
    mesa = _MesaG7(registro_g7)
    mesa.autoridade("game")
    mesa.lancar(_perfil_do_diario(modo_da_luz=EXTENSAO))

    for cor in (PALETA_DO_SDL[0], COR_DO_JOGO, (0, 0, 0)):
        mesa.ctl.set_game_output_for(MACS_G7[1], led=cor)
    assert getattr(mesa.ctl._game_output_by_uniq.get(UNIQS_G7[1]), "led", None) is None
    mesa.ctl.apply_extension_output_for(MACS_G7[1], OutputSpec(led=(10, 20, 30)))
    mesa.ctl.set_game_output_for(MACS_G7[1], led=COR_DO_JOGO)
    assert _o_que_o_controle_mostra(mesa) == ((10, 20, 30), player_led_pattern(1))


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
def test_a_luz_do_proprio_hefesto_pinta_em_todo_modo_e_nao_prova_o_jogo(
    registro_g7: Any,
) -> None:
    mesa = _MesaG7(registro_g7)
    mesa.lancar(_perfil_do_diario())
    mesa.autoridade("game")

    mesa.ctl.set_game_output_for(MACS_G7[1], led=(250, 250, 250), de_fora=False)

    assert mesa.resolvido().led == (250, 250, 250)
    assert UNIQS_G7[1] not in mesa.ctl._jogo_provou_a_luz


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
def test_toda_luz_de_fora_vai_ao_diario_com_teto(registro_g7: Any) -> None:
    import structlog

    mesa = _MesaG7(registro_g7, (1, 2))
    mesa.lancar(_perfil_do_diario((1, 2), modo_da_luz=AUTOMATICO))
    mesa.autoridade("game")
    with structlog.testing.capture_logs() as linhas:
        mesa.ctl.set_game_output_for(MACS_G7[1], led=PALETA_DO_SDL[0])
        mesa.ctl.set_game_output_for(MACS_G7[1], led=PALETA_DO_SDL[0])
        mesa.ctl.set_game_output_for(MACS_G7[2], led=COR_DO_JOGO)
        mesa.ctl.set_game_output_for(MACS_G7[2], led=(0, 0, 0))
        for vez in range(20):
            mesa.ctl.set_game_output_for(MACS_G7[2], led=(vez, 100, 100))
    luz = [(x["uniq"], x["cor"], x["veredito"]) for x in linhas if x["event"] == "luz_de_fora"]

    assert luz[:2] == [(UNIQS_G7[1], PALETA_DO_SDL[0], "cor_automatica_do_sdl"),
                       (UNIQS_G7[2], COR_DO_JOGO, "aceita")]
    assert len([u for u, _c, _v in luz if u == UNIQS_G7[2]]) == bp.TETO_DO_DIARIO_DA_LUZ


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
def test_o_rgb_do_udp_so_vale_no_modo_automatico(registro_g7: Any) -> None:
    mesa = _MesaG7(registro_g7, (1, 2))
    mesa.lancar(_perfil_do_diario((1, 2)))
    assert mesa.ctl.a_luz_de_fora_vale(MACS_G7[1], COR_DO_JOGO) is False
    assert mesa.ctl.a_luz_de_fora_vale(None, COR_DO_JOGO) is False
    mesa.lancar(_perfil_do_diario((1, 2), modo_da_luz=AUTOMATICO))
    assert mesa.ctl.a_luz_de_fora_vale(MACS_G7[2], COR_DO_JOGO) is True


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
def test_sem_modo_escrito_a_cor_de_um_controle_e_o_personalizado_que_a_tela_mostra(
    registro_g7: Any,
) -> None:
    from hefesto_dualsense4unix.interface.pacotes.a04_iluminacao import modo_da_luz_do_perfil

    com_cor = _perfil_do_diario((1, 2), modo_da_luz=None)
    sem_cor = _perfil_do_diario((), modo_da_luz=None)
    assert modo_da_luz_do_perfil(com_cor.model_dump(mode="json")) == "personalizado"
    assert modo_da_luz_do_perfil(sem_cor.model_dump(mode="json")) == AUTOMATICO

    mesa = _MesaG7(registro_g7, (1, 2))
    mesa.lancar(com_cor)
    mesa.autoridade("game")
    for n in (1, 2):
        mesa.ctl.set_game_output_for(MACS_G7[n], led=COR_DO_JOGO)
        assert mesa.resolvido(n).led == CORES[n], n

    mesa.lancar(sem_cor)
    for n in (1, 2):
        mesa.ctl.set_game_output_for(MACS_G7[n], led=COR_DO_JOGO)
        assert mesa.resolvido(n).led == COR_DO_JOGO, n


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
def test_com_a_autoridade_desconhecida_nada_de_fora_pinta_e_o_jogo_que_abre_reaplica(
    registro_g7: Any,
) -> None:
    import threading

    cor_de_fora = (0, 120, 200)
    for reinicio in range(3):
        mesa = _MesaG7(registro_g7, JOGADORES_G7, VIA_DA_MESA_MISTURADA)
        mesa.lancar(_perfil_do_diario(JOGADORES_G7, modo_da_luz=AUTOMATICO))
        mesa.autoridade("unknown")
        da_tela = {n: mesa.resolvido(n).led for n in JOGADORES_G7}
        mesa.ctl._quem_segura_o_pad = lambda: {}
        mesa.ctl._fio_dos_autores = threading.Thread()
        for n in JOGADORES_G7:
            mesa.ctl.set_game_output_for(MACS_G7[n], led=cor_de_fora)
        mesa.ctl.reassert_resolved_outputs()
        for n in JOGADORES_G7:
            assert da_tela[n] not in (None, cor_de_fora), (reinicio, n)
            assert mesa.resolvido(n).led == da_tela[n], (reinicio, n)
            assert mesa.nos[n].cores[-1] == da_tela[n], (reinicio, n)
            assert UNIQS_G7[n] not in mesa.ctl._jogo_provou_a_luz, (reinicio, n)

    mesa.ctl._jogo_por_alvo = {UNIQS_G7[n]: (500, "Jogo.exe") for n in JOGADORES_G7}
    _a_autoridade_cruza_a_borda(mesa, "game")
    for n in JOGADORES_G7:
        assert mesa.resolvido(n).led == cor_de_fora, n


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
@pytest.mark.parametrize("autoridade", ["game", "automatico", "daemon"])
@pytest.mark.parametrize("escrito", [{M2: 1}, {M2: 3}, {M1: 2, M2: 1}, {M3: 4, M4: 3}])
def test_o_numero_que_o_jogo_escreve_so_vai_ao_diario(
    nascimentos: list[str], monkeypatch: pytest.MonkeyPatch,
    autoridade: str, escrito: dict[str, int],
) -> None:
    import structlog

    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
    from tests.unit.apoio_o_numero_do_jogo_vira_o_do_hefesto import (
        _daemon as _daemon_do_coop,
    )
    from tests.unit.apoio_o_numero_do_jogo_vira_o_do_hefesto import (
        _Registro as _RegistroDoCoop,
    )

    trocas: list[tuple[Any, ...]] = []

    def _anotar(*args: Any, **_kw: Any) -> dict[str, int]:
        trocas.append(args)
        return {}

    monkeypatch.setattr(IpcHandlersMixin, "_set_number_locked", staticmethod(_anotar))
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.connection.armar_gatilho_da_cor_por_evento",
        lambda _d, _e: None,
    )
    reg = _RegistroDoCoop()
    daemon = _daemon_do_coop(reg)
    gerente = CoopManager(daemon)
    daemon._coop_manager = gerente
    gerente.sync()
    daemon.display_authority = autoridade
    antes = dict(reg.numeros)

    with structlog.testing.capture_logs() as registros:
        for _ in range(3):
            for mac, numero in escrito.items():
                gamepad.apply_game_player_leds(daemon, player_led_pattern(numero), target_uniq=mac)
            gerente.sync(force=True)

    assert trocas == [], f"o número do jogo trocou o da tela: {trocas}"
    assert reg.numeros == antes
    eventos = [r["event"] for r in registros]
    assert "o_numero_que_o_jogo_escreveu" in eventos
    assert "o_numero_do_jogo_adotado" not in eventos


@pytest.mark.usefixtures("_sem_os_nos_de_entrada_da_maquina")
def test_so_o_pedido_da_tela_troca_o_numero_no_servico() -> None:
    servico = pathlib.Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix" / "daemon"
    quem_troca = sorted(
        str(f.relative_to(servico)) for f in servico.rglob("*.py")
        if "_set_number_locked" in f.read_text(encoding="utf-8")
    )
    assert quem_troca == ["ipc_handlers.py"], quem_troca


P1 = "aa:bb:cc:00:00:31"


P2 = "aa:bb:cc:00:00:32"


P3 = "aa:bb:cc:00:00:33"


P4 = "aa:bb:cc:00:00:34"


QUATRO = (P1, P2, P3, P4)


CORES_G8 = {
    P1: (0, 0, 160),
    P2: (160, 0, 0),
    P3: (0, 160, 0),
    P4: (160, 0, 160),
}


_PULSA = tv.Receita(reacao_ao_tiro="pulsa")


_EVENTO = tv.Receita(reacao_ao_tiro="evento", cor_do_evento=(255, 140, 0))


class Backend:
    def __init__(self, cores: dict[str, tuple[int, int, int]] | None = None) -> None:
        self.cores = dict(cores or CORES_G8)
        self.pintadas: list[tuple[float, str, tuple[int, int, int]]] = []
        self.sessoes: list[str] = []
        self.agora = 0.0

    def pintar(self, uniq: str, cor: tuple[int, int, int]) -> bool:
        self.pintadas.append((self.agora, uniq, cor))
        return True

    def cor_de(self, uniq: str) -> tuple[int, int, int] | None:
        return self.cores.get(uniq)

    def devolver(self, uniq: str) -> bool:
        self.sessoes.append(uniq)
        return True


def _xbox(_uniq: str) -> tv.EstadoDoCanal:
    return tv.EstadoDoCanal(modo=tv.MODO_XBOX, ha_jogo=True)


def _motor(backend: Backend) -> tv.TatoVivo:
    return tv.TatoVivo([tv.AtuadorDaLuz(backend.pintar, backend.cor_de, backend.devolver)])


def _tiros(
    motor: tv.TatoVivo,
    backend: Backend,
    instantes: list[float],
    *,
    uniq: str = P1,
    receita: tv.Receita = _PULSA,
    estado_de: Any = _xbox,
    fim: float | None = None,
) -> None:
    fila = sorted(instantes)
    t = 0.0
    ultimo = fim if fim is not None else (fila[-1] + 1.0 if fila else 1.0)
    while t <= ultimo:
        while fila and fila[0] <= t:
            motor.anotar(tv.Evento(fila.pop(0), uniq, tv.TIPO_DEDO, tv.LADO_DIREITO))
        backend.agora = t
        motor.tique(t, estado_de, receita)
        t = round(t + tv.INTERVALO_S, 6)


def _subidas_g8(backend: Backend, uniq: str = P1) -> list[float]:
    base = CORES_G8[uniq]
    return [t for t, u, cor in backend.pintadas if u == uniq and cor != base]


def _no_maximo_tres_por_segundo(instantes: list[float]) -> bool:
    return all(
        sum(1 for outro in instantes if t <= outro < t + 1.0) <= tv.TETO_DA_LUZ_POR_S
        for t in instantes
    )


def test_o_pico_e_a_cor_do_perfil_no_brilho_maximo() -> None:
    assert tv.pico_do_pulso((0, 0, 160)) == (0, 0, 255)
    assert tv.pico_do_pulso((100, 40, 0)) == (255, 102, 0)


def test_a_cor_que_ja_esta_no_maximo_mergulha_em_vez_de_subir() -> None:
    assert tv.pico_do_pulso((0, 0, 255)) == (0, 0, 89)


def test_a_barra_apagada_nao_respira() -> None:
    assert tv.pico_do_pulso((0, 0, 0)) is None
    backend = Backend({P1: (0, 0, 0)})
    _tiros(_motor(backend), backend, [0.1])
    assert backend.pintadas == []


def test_um_tiro_da_um_pulso_e_a_cor_volta() -> None:
    backend = Backend()
    _tiros(_motor(backend), backend, [0.1], fim=0.6)
    assert [cor for _t, _u, cor in backend.pintadas] == [(0, 0, 255)]
    assert backend.sessoes == [P1]


def test_a_volta_vem_em_tempo_limitado_depois_do_ultimo_tiro() -> None:
    backend = Backend()
    voltas: list[float] = []
    devolver = backend.devolver

    def anotando(uniq: str) -> bool:
        voltas.append(backend.agora)
        return devolver(uniq)

    motor = tv.TatoVivo([tv.AtuadorDaLuz(backend.pintar, backend.cor_de, anotando)])
    _tiros(motor, backend, [0.1, 0.15, 0.2], fim=1.0)
    assert len(voltas) == 1
    assert voltas[0] - 0.2 <= tv.SEGURA_DA_LUZ_S + 2 * tv.INTERVALO_S


def test_a_opcao_evento_troca_a_cor_pela_do_evento() -> None:
    backend = Backend()
    _tiros(_motor(backend), backend, [0.1], receita=_EVENTO, fim=0.6)
    assert [cor for _t, _u, cor in backend.pintadas] == [(255, 140, 0)]
    assert backend.sessoes == [P1]


def test_a_opcao_parada_nunca_escreve() -> None:
    backend = Backend()
    _tiros(_motor(backend), backend, [0.1, 0.5, 0.9], receita=tv.Receita(vibracao_por_tiro=True))
    assert backend.pintadas == []
    assert backend.sessoes == []


def test_a_rajada_de_20_por_segundo_funde_num_brilho_continuo() -> None:
    backend = Backend()
    tiros = [round(0.1 + i * 0.05, 3) for i in range(40)]
    _tiros(_motor(backend), backend, tiros, fim=3.0)
    subidas = _subidas_g8(backend)
    assert len(subidas) == 1, subidas
    assert backend.sessoes == [P1]


def test_tiros_espacados_nao_passam_de_3_subidas_por_segundo() -> None:
    backend = Backend()
    tiros = [round(0.1 + i * 0.3, 3) for i in range(10)]
    _tiros(_motor(backend), backend, tiros, fim=4.0)
    subidas = _subidas_g8(backend)
    assert _no_maximo_tres_por_segundo(subidas), subidas
    assert len(subidas) >= 6, "o teto engoliu mais do que três por segundo"


def test_o_jogo_que_manda_a_barra_gera_zero_escrita() -> None:
    backend = Backend()

    def pintando(_uniq: str) -> tv.EstadoDoCanal:
        return tv.EstadoDoCanal(
            modo=tv.MODO_DUALSENSE, visto_ha_s={"lightbar": 0.3},
            sessao_aberta=True, ha_jogo=True,
        )

    _tiros(_motor(backend), backend, [0.1, 0.5, 0.9], estado_de=pintando)
    assert backend.pintadas == []


def test_o_jogo_que_escreveu_o_gatilho_segura_a_barra_pela_sessao() -> None:
    backend = Backend()

    def gatilho(_uniq: str) -> tv.EstadoDoCanal:
        return tv.EstadoDoCanal(
            modo=tv.MODO_DUALSENSE, visto_ha_s={"trigger": 12.0},
            sessao_aberta=True, ha_jogo=True,
        )

    _tiros(_motor(backend), backend, [0.1, 0.5, 0.9], estado_de=gatilho)
    assert backend.pintadas == []


def test_a_cor_trocada_enquanto_o_jogo_segurava_a_barra_e_a_que_pulsa() -> None:
    backend = Backend()
    luz = tv.AtuadorDaLuz(backend.pintar, backend.cor_de, backend.devolver)

    def pintando(_uniq: str) -> tv.EstadoDoCanal:
        return tv.EstadoDoCanal(
            modo=tv.MODO_DUALSENSE, visto_ha_s={"lightbar": 0.3},
            sessao_aberta=True, ha_jogo=True,
        )

    _tiros(tv.TatoVivo([luz]), backend, [0.1], estado_de=pintando)
    assert backend.pintadas == []
    backend.cores[P1] = (160, 0, 0)
    _tiros(tv.TatoVivo([luz]), backend, [0.1], fim=0.6)
    assert [cor for _t, _u, cor in backend.pintadas] == [(255, 0, 0)]


def test_no_modo_nativo_a_barra_e_do_aparelho() -> None:
    backend = Backend()

    def nativo(_uniq: str) -> tv.EstadoDoCanal:
        return tv.EstadoDoCanal(modo=tv.MODO_NATIVO, ha_jogo=True)

    _tiros(_motor(backend), backend, [0.1, 0.5], estado_de=nativo)
    assert backend.pintadas == []


def test_o_jogo_que_toma_a_barra_no_meio_do_pulso_fica_com_o_usuario() -> None:
    backend = Backend()
    motor = _motor(backend)
    motor.anotar(tv.Evento(0.0, P1, tv.TIPO_DEDO, tv.LADO_DIREITO))
    motor.tique(0.0, _xbox, _PULSA)

    def tomou(_uniq: str) -> tv.EstadoDoCanal:
        return tv.EstadoDoCanal(
            modo=tv.MODO_DUALSENSE, visto_ha_s={"lightbar": 0.01},
            sessao_aberta=True, ha_jogo=True,
        )

    motor.tique(0.5, tomou, _PULSA)
    assert backend.sessoes == [], "a volta apagou a cor que o jogo acabou de pintar"
    assert len(backend.pintadas) == 1


def test_a_sessao_so_volta_quando_o_motor_solta_o_ultimo_canal() -> None:
    encerradas: list[str] = []
    sessao = tv.SessaoDoMotor(encerradas.append)
    sessao.tomar(P1, tv.CANAL_GATILHO)
    sessao.tomar(P1, tv.CANAL_LUZ)
    assert sessao.soltar(P1, tv.CANAL_LUZ) is False
    assert encerradas == []
    assert sessao.soltar(P1, tv.CANAL_GATILHO) is True
    assert encerradas == [P1]
    sessao.tomar(P2, tv.CANAL_LUZ)
    sessao.largar(P2, tv.CANAL_LUZ)
    assert encerradas == [P1], "o canal que o jogo tomou não encerra a sessão dele"


def test_a_luz_que_volta_com_o_gatilho_ainda_seguro_repinta_a_cor_do_perfil() -> None:
    backend = Backend()
    encerradas: list[str] = []
    sessao = tv.SessaoDoMotor(encerradas.append)
    sessao.tomar(P1, tv.CANAL_GATILHO)

    def pintar(uniq: str, cor: tuple[int, int, int]) -> bool:
        sessao.tomar(uniq, tv.CANAL_LUZ)
        return backend.pintar(uniq, cor)

    luz = tv.AtuadorDaLuz(
        pintar,
        backend.cor_de,
        lambda u: sessao.soltar(u, tv.CANAL_LUZ),
        lambda u: sessao.largar(u, tv.CANAL_LUZ),
    )
    _tiros(tv.TatoVivo([luz]), backend, [0.1], fim=0.6)
    assert [cor for _t, _u, cor in backend.pintadas] == [(0, 0, 255), (0, 0, 160)]
    assert encerradas == []
    assert sessao.segura(P1) == frozenset({tv.CANAL_GATILHO}), "a luz repintada prendeu a sessão"
    assert sessao.soltar(P1, tv.CANAL_GATILHO) is True
    assert encerradas == [P1]


class _Pad:
    def __init__(self) -> None:
        self.backend = "uhid"
        self.visto_ha_s: dict[str, float] = {}
        self.game_open = True


class _Leitor:
    def __init__(self) -> None:
        self.l2_raw = 0
        self.r2_raw = 0

    def snapshot(self) -> Any:
        return SimpleNamespace(l2_raw=self.l2_raw, r2_raw=self.r2_raw)


class _Controller:
    def __init__(self) -> None:
        self.primary_uniq = P1
        self.leds: list[tuple[str, tuple[int, int, int]]] = []
        self.de_fora: list[bool] = []
        self.sessoes: list[str] = []
        self.gatilhos: list[tuple[str, str, bytes]] = []

    def resolved_led_for(self, uniq: str) -> tuple[int, int, int] | None:
        return CORES_G8.get(uniq)

    def set_game_output_for(
        self, uniq: str, *, led: Any = None, player_leds: Any = None, de_fora: bool = True
    ) -> bool:
        self.leds.append((uniq, led))
        self.de_fora.append(de_fora)
        return True

    def set_game_trigger_for(self, uniq: str, side: str, block: bytes) -> bool:
        self.gatilhos.append((uniq, side, bytes(block)))
        return True

    def end_game_session_for(self, uniq: str) -> bool:
        self.sessoes.append(uniq)
        return True


def test_cada_controle_pulsa_a_sua_cor(monkeypatch: pytest.MonkeyPatch) -> None:
    receita = tv.Receita(reacao_ao_tiro="pulsa", gatilho_no_ritmo=True)
    monkeypatch.setattr(tv, "receita_ativa", lambda _d: receita)
    monkeypatch.setattr(
        tv, "armas_do_gatilho_ativas",
        lambda _d: tv.armas_do_gatilho_do_perfil(
            {"estilo": "fps", "triggers": {"modo": "automatico"}}))
    controller = _Controller()
    leitores = {uniq: _Leitor() for uniq in QUATRO[1:]}
    daemon = SimpleNamespace(
        controller=controller,
        _last_state=SimpleNamespace(l2_raw=0, r2_raw=0),
        _gamepad_device=_Pad(),
        _coop_manager=SimpleNamespace(
            _players={
                uniq: SimpleNamespace(vpad=_Pad(), reader=leitor)
                for uniq, leitor in leitores.items()
            }
        ),
        display_authority="game",
    )
    motor = tv.TatoVivo(tv.atuadores_de_producao(daemon))
    daemon._tato_vivo = motor
    passo = tv.Passo(daemon, motor)

    def gatilhos(valor: int) -> None:
        daemon._last_state = SimpleNamespace(l2_raw=0, r2_raw=valor)
        for leitor in leitores.values():
            leitor.r2_raw = valor

    passo(0.0)
    gatilhos(255)
    passo(0.02)
    assert dict(controller.leds) == {uniq: tv.pico_do_pulso(CORES_G8[uniq]) for uniq in QUATRO}
    gatilhos(0)
    t = 0.02
    while t < 2.0:
        t += tv.INTERVALO_S
        passo(t)
    for uniq in QUATRO:
        assert [cor for u, cor in controller.leds if u == uniq] == [
            tv.pico_do_pulso(CORES_G8[uniq]), CORES_G8[uniq]
        ]
    assert controller.de_fora == [False] * len(controller.leds)
    assert sorted(controller.sessoes) == sorted(QUATRO)


SVG_DO_MAPA = RAIZ / "src" / "hefesto_dualsense4unix" / "interface" / "ds_limpo.svg"


P1_G9, P2_G9, P3_G9 = "aabbcc000001", "aabbcc000002", "aabbcc000003"


MESA_G9 = [{"uniq": P1_G9, "jogador": 1, "cor": "Cosmic Red", "transporte": "usb"},
        {"uniq": P2_G9, "jogador": 2, "cor": "white", "transporte": "bt"},
        {"uniq": P3_G9, "jogador": 3, "cor": "Plástico que ninguém fez", "transporte": "bt"}]


async def _porta(pasta: pathlib.Path, permissoes: list[str], relogio: _Relogio) -> Porta:
    async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
        return {"status": "ok"}

    porta = Porta(pasta / "mods.sock", EventBus(), escritor=escritor,
                  o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: P1_G9,
                  controles=lambda: [dict(c) for c in MESA_G9], relogio=relogio,
                  apelidos=ApelidosQueLembram())
    await porta.iniciar()
    porta.registrar("ficha", "exemplo", os.getpid(), permissoes)
    return porta


def _pedir(pasta: pathlib.Path, permissoes: list[str], metodo: str,
           params: dict[str, Any]) -> dict[str, Any]:
    async def corrida() -> dict[str, Any]:
        porta = await _porta(pasta, permissoes, _Relogio())
        ext = _Extensao(pasta / "mods.sock")
        try:
            await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": "ficha"})
            return await asyncio.to_thread(ext.pedir, metodo, params)
        finally:
            ext.fechar()
            await porta.parar()

    return asyncio.run(corrida())


def _da_tabela(nome: str) -> dict[str, Any]:
    cor = cp.cor_do_nome(nome) or cp.cor_do_codigo_por_id(nome)
    assert cor is not None and cor.tom, nome
    return {"luz": list(cp.tom_da_luz(cor) or ()), "tom": cp.tom_para_a_borda(cor.tom)}


def test_a_lista_traz_a_luz_e_o_tom_do_plastico_de_cada_controle(curto) -> None:
    lista = _pedir(curto, ["ler:conexao"], "controles.lista", {})
    controles = lista["result"]["controles"]
    por_jogador = {c["jogador"]: c for c in controles}
    for jogador, nome in ((1, "Cosmic Red"), (2, "white")):
        esperado = _da_tabela(nome)
        assert {k: por_jogador[jogador].get(k) for k in esperado} == esperado, jogador
    assert por_jogador[1]["transporte"] == "usb" and por_jogador[2]["transporte"] == "bt"
    assert "luz" not in por_jogador[3] and "tom" not in por_jogador[3], "plástico desconhecido"
    assert {c["modelo"] for c in controles} == {MODELO_DO_CONTROLE}


def test_a_arte_e_o_desenho_do_mapa_com_o_grupo_de_cada_botao(curto) -> None:
    arte = _pedir(curto, ["ler:conexao"], "arte.controle", {})["result"]
    svg = arte["svg"]
    assert hashlib.md5(svg.encode()).digest() == hashlib.md5(SVG_DO_MAPA.read_bytes()).digest()
    ids = set(re.findall(r'id="([^"]+)"', svg))
    botoes = {b for b in PECA_DO_BOTAO if b not in DO_EIXO}
    assert set(arte["pecas"]) == botoes
    assert {b: g for b, g in arte["pecas"].items() if g not in ids} == {}
    assert arte["barra"] in ids and arte["modelo"] == MODELO_DO_CONTROLE


def test_a_arte_pede_a_conexao_e_recusa_o_modelo_que_nao_conhece(curto) -> None:
    assert _pedir(curto, ["ler:bateria"], "arte.controle", {})["error"]["code"] == -32010
    recusa = _pedir(curto, ["ler:conexao"], "arte.controle", {"modelo": "outro"})
    assert recusa["error"]["code"] == -32003 and "modelo" in recusa["error"]["message"]


def test_o_topico_luz_sai_quando_a_cor_muda_e_quem_assina_recebe_a_de_agora(curto) -> None:
    assert permissao_valida("ler:luz")
    relogio = _Relogio()
    vermelho, azul, verde = (255, 0, 0), (0, 0, 255), (0, 255, 0)

    async def corrida() -> tuple[list[Any], Any, list[Any], Any]:
        porta = await _porta(curto, ["ler:luz"], relogio)
        primeira, segunda = _Extensao(curto / "mods.sock"), _Extensao(curto / "mods.sock")
        try:
            for ext in (primeira, segunda):
                await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": "ficha"})
            await asyncio.to_thread(primeira.pedir, "eventos.assinar", {"topicos": ["luz"]})
            porta.luz_do_tique({P1_G9: (1, vermelho), P2_G9: (2, azul), P3_G9: (3, None)})
            relogio.t += 1.0
            porta.luz_do_tique({P1_G9: (1, vermelho), P2_G9: (2, verde), P3_G9: (3, None)})
            relogio.t += 0.5 / LUZ_POR_SEGUNDO
            porta.luz_do_tique({P1_G9: (1, vermelho), P2_G9: (2, azul)})
            ditos = [await asyncio.to_thread(primeira.esperar_evento, 2.0) for _ in range(3)]
            segurado = await asyncio.to_thread(primeira.esperar_evento, 0.2)
            await asyncio.to_thread(segunda.pedir, "eventos.assinar", {"topicos": ["luz"]})
            de_agora = [await asyncio.to_thread(segunda.esperar_evento, 2.0) for _ in range(2)]
            relogio.t += 1.0 / LUZ_POR_SEGUNDO
            porta.luz_do_tique({P1_G9: (1, vermelho), P2_G9: (2, azul)})
            depois = await asyncio.to_thread(primeira.esperar_evento, 2.0)
            return ditos, segurado, de_agora, depois
        finally:
            primeira.fechar()
            segunda.fechar()
            await porta.parar()

    def par(evento: Any) -> tuple[Any, ...]:
        dados = evento["params"]["dados"]
        return evento["params"]["nome"], dados["jogador"], dados["rgb"]

    ditos, segurado, de_agora, depois = asyncio.run(corrida())
    assert [par(d) for d in ditos] == [
        (NOME_DA_LUZ, 1, list(vermelho)), (NOME_DA_LUZ, 2, list(azul)),
        (NOME_DA_LUZ, 2, list(verde))], "a cor que não muda não sai, e a desconhecida não sai"
    assert segurado is None, "o teto de 30 por segundo segura a troca até a leitura seguinte"
    assert sorted(par(d) for d in de_agora) == [
        (NOME_DA_LUZ, 1, list(vermelho)), (NOME_DA_LUZ, 2, list(azul))], "a de agora na assinatura"
    assert par(depois) == (NOME_DA_LUZ, 2, list(azul)), "o que o teto segurou sai depois"


class _PortaQueAnota(Porta):
    def __init__(self) -> None:
        super().__init__(pathlib.Path("/nao-abre.sock"), EventBus(), escritor=None,  # type: ignore[arg-type]
                         o_jogo_escreve=lambda u, c: False, uniq_do_posto=lambda: P1_G9)
        self.lidas: list[dict[str, Any]] = []

    def hora_de_ler_a_luz(self) -> bool:
        return True

    def luz_do_tique(self, leituras: dict[str, Any]) -> None:
        self.lidas.append(dict(leituras))


def test_o_tique_le_a_luz_de_cada_controle_pela_fonte_do_estado_completo(tmp_path) -> None:
    from hefesto_dualsense4unix.core import backend_pydualsense as bp
    from hefesto_dualsense4unix.core.evdev_reader import EvdevReader
    from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
    from hefesto_dualsense4unix.daemon.state_store import StateStore

    leitor = EvdevReader(device_path=tmp_path / "sem-evdev")
    leitor._device_path = None
    controle = bp.PyDualSenseController(evdev_reader=leitor)
    usb, bt = _handle_falso(), _handle_falso()
    bt.conType = SimpleNamespace(name="BT")
    controle._handles = {"AA:BB:CC:00:00:01": usb, "AA:BB:CC:00:00:02": bt}
    controle._sysfs = {}
    servidor = IpcServer(controller=controle, store=StateStore(), profile_manager=None,
                         socket_path=tmp_path / "nao-abre.sock")
    porta = _PortaQueAnota()
    daemon = SimpleNamespace(controller=controle, _ipc_server=servidor,
                             _mods_supervisor=SimpleNamespace(porta=porta),
                             identity_registry=SimpleNamespace(
                                 numero_da_lampada=lambda u, assign=False: {P1_G9: 1, P2_G9: 2}.get(u)))
    loop = asyncio.new_event_loop()
    try:
        for uniq, rgb in ((P1_G9, [255, 0, 0]), (P2_G9, [0, 0, 255])):
            loop.run_until_complete(servidor._handle_led_set({"uniq": uniq, "rgb": rgb}))
        topicos_de_todo_controle_no_servico(daemon, None, frozenset(), frozenset())
    finally:
        loop.close()
    assert porta.lidas, "o tique não leu a luz"
    lida = porta.lidas[-1]
    publicado: list[dict[str, Any]] = [{"uniq": P1_G9}, {"uniq": P2_G9}]
    servidor._enrich_controllers_per_controller(publicado, None)
    assert {u: list(rgb) for u, (_j, rgb) in lida.items()} == {
        e["uniq"]: e["lightbar_rgb"] for e in publicado}
    assert lida[P1_G9][0] == 1 and lida[P2_G9][0] == 2
    assert list(lida[P1_G9][1]) != list(lida[P2_G9][1]), "cada controle com a cor dele"


class _MesaDaPrevia(_Mesa):
    def __init__(self, monkeypatch: pytest.MonkeyPatch, estilo: str, conexoes: dict[str, str],
                 modo: str = tv.MODO_DUALSENSE, externos: tuple[str, ...] = ()) -> None:
        super().__init__(monkeypatch, estilo, conexoes, modo, pv.DO_ESTILO)
        controles = [tv.Controle(mac, None, externo=mac in externos)
                     for mac in (*conexoes, *externos)]
        escolhas = {norm_mac(mac) or mac: pv.DO_ESTILO for mac in (*conexoes, *externos)}
        armas = self.motor.armas_do_gatilho
        monkeypatch.setattr(tv, "controles_do_daemon", lambda _d: controles)
        monkeypatch.setattr(tv, "_ler_a_receita", lambda _nome: self.receita)
        monkeypatch.setattr(tv, "escolhas_de_imersao_ativas", lambda _d: escolhas)
        monkeypatch.setattr(tv, "armas_do_gatilho_ativas", lambda _d: armas)
        self.estilo = estilo

    def provar(self, mac: str, t: float = 0.0) -> dict[str, object]:
        return tv.provar_o_padrao(self.daemon, mac, agora=t)


def _passos(estilo: str) -> list[bytes]:
    padrao = pv.padrao_no_gatilho(pv.DO_ESTILO, estilo)
    assert padrao is not None
    forca = tv.FORCA_DO_DEGRAU[_estilo(estilo).vibracao]
    passos = [tv.bloco_do_passo_no_gatilho(max(e, d), forca) for _ms, e, d in pv.PADROES[padrao]]
    return [b for i, b in enumerate(passos) if i == 0 or b != passos[i - 1]]


def _sem_repetir(blocos: list[bytes]) -> list[bytes]:
    return [b for i, b in enumerate(blocos) if i == 0 or b != blocos[i - 1]]


ESTILOS = sorted(pv.POR_ESTILO)


@pytest.mark.parametrize("estilo", ESTILOS)
@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("transporte", [CABO, RADIO])
def test_a_previa_toca_o_padrao_do_estilo_no_gatilho_e_volta_ao_perfil(
    transporte: str, modo: str, estilo: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    mac = P[0]
    mesa = _MesaDaPrevia(monkeypatch, estilo, {mac: transporte}, modo)
    resposta = mesa.provar(mac)
    assert resposta["status"] == "ok", resposta
    ritmo = [lado for lado in (tv.LADO_ESQUERDO, tv.LADO_DIREITO) if mesa.ritmo_no_lado(mac, lado)]
    padrao = resposta["padrao"]
    lados = pv.lados_do_padrao(padrao, estilo, ritmo)  # type: ignore[arg-type]
    assert list(lados) == resposta["lados"]
    assert lados, "a prévia não tem onde tocar"
    mesa.correr(0.0, 3.0)
    assert all(visto[0] == (0, 0) for visto in mesa.vistos[mac]), "o corpo vibrou"
    assert not mesa.rumble, "a prévia foi aos motores"
    for lado in (tv.LADO_ESQUERDO, tv.LADO_DIREITO):
        indice = 1 if lado == tv.LADO_ESQUERDO else 2
        perfil = mesa.perfil[mac][indice]
        vistos = mesa.lado_no_fio(mac, lado)
        if lado in lados:
            assert _sem_repetir(vistos) == [*_passos(estilo), perfil], lado
        else:
            assert not _vibrou(vistos), f"a prévia tocou no {lado}, fora do estilo"
    assert not mesa.motor.pendentes
    assert not mesa.motor.prova_no_ar(10.0)


@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("transportes", [(CABO, RADIO, CABO, RADIO), (RADIO, RADIO, RADIO, RADIO)],
                         ids=["misturada", "radios"])
@pytest.mark.parametrize("quem", [0, 1, 2, 3], ids=["p1", "p2", "p3", "p4"])
def test_a_previa_de_um_controle_so_toca_nele(
    modo: str, transportes: tuple[str, ...], quem: int, monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _MesaDaPrevia(monkeypatch, "esportes", dict(zip(P, transportes, strict=True)), modo)
    assert mesa.provar(P[quem])["status"] == "ok"
    mesa.correr(0.0, 2.0)
    for n, mac in enumerate(P):
        if n == quem:
            assert _vibrou(mesa.lado_no_fio(mac, tv.LADO_ESQUERDO)), mac
        else:
            assert set(mesa.vistos[mac]) == {mesa.perfil[mac]}, mac
    assert not mesa.rumble


def test_a_previa_cede_ao_jogo_ao_nativo_e_ao_radio_sem_cota(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for como in ("jogo", "nativo", "radio"):
        mac = P[0]
        modo = tv.MODO_NATIVO if como == "nativo" else tv.MODO_DUALSENSE
        mesa = _MesaDaPrevia(monkeypatch, "souls", {mac: RADIO}, modo)
        if como == "jogo":
            mesa.estado[mac] = tv.EstadoDoCanal(
                tv.MODO_DUALSENSE, ha_jogo=True, visto_ha_s={"trigger": 0.1})
        if como == "radio":
            mesa.motor.radio_cede = lambda _u: True
        mesa.provar(mac)
        mesa.correr(0.0, 2.0)
        assert set(mesa.vistos[mac]) == {mesa.perfil[mac]}, como


def test_o_controle_sem_gatilho_e_o_estilo_sem_padrao_nao_tocam(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _MesaDaPrevia(monkeypatch, "souls", {P[0]: CABO}, externos=(P[1],))
    assert mesa.provar(P[1])["status"] == "sem_gatilho"
    assert mesa.provar("AA:BB:CC:00:00:09")["status"] == "sem_controle"
    sem = _MesaDaPrevia(monkeypatch, "corrida", {P[0]: CABO})
    assert sem.provar(P[0])["status"] == "sem_padrao"
    sem.correr(0.0, 1.0)
    assert set(sem.vistos[P[0]]) == {sem.perfil[P[0]]}


def test_a_previa_liga_o_motor_so_enquanto_toca() -> None:
    passo = object.__new__(tv.Passo)
    passo.motor = tv.TatoVivo()
    assert not passo._com_os_pedidos(tv.DESLIGADA, 0.0).ligada
    passo.motor.provas["aa:bb:cc:00:00:01"] = 1.0
    assert passo._com_os_pedidos(tv.DESLIGADA, 0.5).ligada
    assert not passo._com_os_pedidos(tv.DESLIGADA, 1.5).ligada


P1_G11 = "aa:bb:cc:00:00:41"


QUATRO_G11 = (P1_G11, "aa:bb:cc:00:00:42", "aa:bb:cc:00:00:43", "aa:bb:cc:00:00:44")


TIQUE = 1.0 / 60.0


AUTOMATICO_G11 = {"modo": "automatico"}


_TAMANHO = {"sled": 232, "dash": 311, "horizon": 324, "motorsport_2023": 331}


_INICIO_DO_DASH = {"dash": 232, "horizon": 244, "motorsport_2023": 232}


def _pacote(
    formato: str = "dash", *, corrida: bool = True, rpm: float = 4000.0,
    rpm_maximo: float = 8000.0, rpm_ocioso: float = 800.0, aceleracao: float = 0.0,
    vel_z: float = 0.0, razao: float = 0.0, giro: float = 0.0, zebra: bool = False,
    combinada: float = 0.0, velocidade: float = 0.0, acelerador: int = 0, freio: int = 0,
    marcha: int = 2,
) -> bytes:
    dados = bytearray(_TAMANHO[formato])
    struct.pack_into("<i", dados, 0, 1 if corrida else 0)
    struct.pack_into("<fff", dados, 8, rpm_maximo, rpm_ocioso, rpm)
    struct.pack_into("<f", dados, 28, aceleracao)
    struct.pack_into("<f", dados, 40, vel_z)
    struct.pack_into("<ffff", dados, 84, *(razao,) * 4)
    struct.pack_into("<ffff", dados, 100, *(giro,) * 4)
    struct.pack_into("<i", dados, 120, 1 if zebra else 0)
    struct.pack_into("<f", dados, 188, combinada)
    if formato != "sled":
        b = _INICIO_DO_DASH[formato]
        struct.pack_into("<f", dados, b + 12, velocidade)
        struct.pack_into("<BB", dados, b + 71, acelerador, freio)
        struct.pack_into("<B", dados, b + 75, marcha)
    return bytes(dados)


def _ler(dados: bytes) -> tc.EstadoDaCorrida:
    estado = tc.ler_o_pacote(dados)
    assert estado is not None, len(dados)
    return estado


def _travando(**mais: Any) -> bytes:
    return _pacote(**{"velocidade": 20.0, "freio": 230, "razao": -1.4, "giro": 0.0, **mais})


@pytest.mark.parametrize("formato", ["dash", "horizon", "motorsport_2023"])
def test_os_tres_formatos_longos_dao_os_pedais_a_marcha_e_a_rotacao(formato: str) -> None:
    estado = tc.ler_o_pacote(_pacote(
        formato, rpm=7000.0, velocidade=33.0, acelerador=255, freio=51, marcha=4, zebra=True,
        combinada=1.75, giro=12.0))
    assert estado is not None and estado.formato == formato
    assert (estado.rpm, estado.rpm_maximo, estado.rpm_ocioso) == (7000.0, 8000.0, 800.0)
    assert estado.velocidade == pytest.approx(33.0)
    assert estado.acelerador == 1.0 and estado.marcha == 4
    assert estado.freio == pytest.approx(0.2)
    assert estado.na_zebra == (False, True, False, False)
    assert estado.patinacao_combinada[2] == pytest.approx(1.75)
    assert estado.giro_das_rodas == (12.0, 12.0, 12.0, 12.0)


def test_o_formato_curto_nao_tem_pedais_e_o_tamanho_estranho_nao_vira_estado() -> None:
    curto = tc.ler_o_pacote(_pacote("sled", vel_z=9.0))
    assert curto is not None and curto.formato == "sled"
    assert curto.acelerador is None and curto.marcha is None and not curto.tem_pedais
    assert curto.velocidade_do_carro == pytest.approx(9.0), "no curto, o módulo do vetor"
    assert tc.ler_o_pacote(bytes(300)) is None
    assert tc.ler_o_pacote(b"") is None
    assert tj.pedido_da_corrida(_ler(_pacote("sled", vel_z=20.0, razao=-1.4))
                                ) == tj.SEM_PEDIDO


def test_o_montador_do_ensaio_bate_com_o_documento() -> None:
    for formato in _TAMANHO:
        montado = tc.montar_o_pacote(formato, rpm=5000.0, velocidade=10.0, acelerador=128,
                                     freio=0, marcha=3)
        assert len(montado) == _TAMANHO[formato]
        estado = tc.ler_o_pacote(montado)
        assert estado is not None and estado.rpm == 5000.0


def test_a_roda_travada_sob_freio_da_o_pulso_do_abs_no_l2() -> None:
    pedido = tj.pedido_da_corrida(_ler(_travando()))
    assert pedido.l2 == (tj.EFEITO_ABS, tj.AMPLITUDE_DO_ABS)
    assert pedido.r2 is None
    assert tj.bloco_do_pedido(*pedido.l2) == tv._bloco_do_efeito(
        vibration(0, tj.AMPLITUDE_DO_ABS, tj.FREQUENCIA_DO_ABS_HZ))
    assert tj.pedido_da_corrida(_ler(_travando(razao=-0.8))).l2 is None


def test_o_mesmo_pacote_com_o_carro_parado_nao_da_nada() -> None:
    parado = _ler(_travando(velocidade=0.0, giro=0.0))
    assert not tj.em_movimento(parado)
    assert tj.pedido_da_corrida(parado) == tj.SEM_PEDIDO
    saindo = _ler(_pacote(velocidade=0.0, giro=40.0, acelerador=255, combinada=2.0))
    assert tj.pedido_da_corrida(saindo).r2 is not None


def test_a_patinacao_sob_acelerador_vibra_o_r2_mais_forte_quanto_mais_patina() -> None:
    def r2(combinada: float, acelerador: int = 255) -> tuple[str, int] | None:
        return tj.pedido_da_corrida(_ler(_pacote(
            velocidade=15.0, giro=60.0, acelerador=acelerador, combinada=combinada))).r2

    assert r2(0.9) is None, "com aderência, nada"
    leve, forte = r2(1.2), r2(2.5)
    assert leve is not None and forte is not None
    assert leve[0] == forte[0] == tj.EFEITO_PATINACAO
    assert leve[1] < forte[1] <= 8
    assert r2(2.5, acelerador=20) is None, "sem acelerador não é patinação"


def test_a_zebra_toca_de_leve_e_a_patinacao_vence_a_zebra() -> None:
    zebra = tj.pedido_da_corrida(_ler(_pacote(velocidade=15.0, zebra=True)))
    assert zebra.r2 == (tj.EFEITO_ZEBRA, tj.AMPLITUDE_DA_ZEBRA)
    as_duas = tj.pedido_da_corrida(_ler(_pacote(
        velocidade=15.0, zebra=True, acelerador=255, combinada=2.0)))
    assert as_duas.r2 is not None and as_duas.r2[0] == tj.EFEITO_PATINACAO
    assert tj.PRIORIDADE.index(tj.EFEITO_PATINACAO) < tj.PRIORIDADE.index("superficie")


def test_a_troca_de_marcha_da_um_toque_e_a_batida_um_impacto_que_vence_a_marcha() -> None:
    leitor = tj.LeitorDosToques()
    assert leitor.ver(_ler(_pacote(velocidade=20.0, marcha=2)), 0.0) is None
    marcha = leitor.ver(_ler(_pacote(velocidade=20.0, marcha=3)), 0.1)
    assert marcha is not None and marcha.forma == formas.TOQUE
    batida = leitor.ver(_ler(_pacote(velocidade=20.0, marcha=4, aceleracao=-45.0)), 0.2)
    assert batida is not None and batida.forma == formas.IMPACTO
    assert batida.energia == pytest.approx(45.0 / tj.BATIDA_CHEIA_M_S2)
    assert leitor.ver(_ler(_pacote(velocidade=20.0, marcha=4, aceleracao=-45.0)),
                      0.3) is None
    assert leitor.ver(_ler(_pacote(velocidade=0.0, marcha=1)), 1.0) is None


def test_a_porta_so_abre_no_localhost_e_so_com_a_corrida_ou_a_simulacao() -> None:
    tel = tj.TelemetriaDoJogo(porta=0)
    try:
        assert tel.andar(0.0, "fps") == 0 and not tel.aberta
        assert tel.andar(0.0, None) == 0 and not tel.aberta
        tel.andar(0.0, "corrida")
        assert tel.aberta
        endereco = tel.endereco_escutado
        assert endereco is not None and endereco[0] == "127.0.0.1"
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as jogo:
            jogo.sendto(_travando(), endereco)
            jogo.sendto(bytes(17), endereco)
        lidos = 0
        for _ in range(50):
            lidos += tel.andar(0.01, "simulacao")
            if lidos >= 2:
                break
        assert lidos == 2
        assert tel.contadores["pacotes"] == 1 and tel.contadores["ignorados"] == 1
        assert tel.pedido(0.02).l2 is not None
        tel.andar(0.03, "acao")
        assert not tel.aberta and tel.ultimo is None, "o estilo saiu: a porta fecha"
    finally:
        tel.fechar()


def test_sem_pacote_ha_meio_segundo_a_corrida_cala() -> None:
    tel = tj.TelemetriaDoJogo(porta=0)
    tel.alimentar(_travando(), 1.0)
    assert tel.pedido(1.4).l2 is not None
    assert tel.pedido(1.6) == tj.SEM_PEDIDO
    tel.alimentar(_travando(corrida=False), 2.0)
    assert tel.pedido(2.0) == tj.SEM_PEDIDO, "no menu (IsRaceOn 0), nada"


def _subidas_g11(cores: list[tuple[int, int, int]]) -> list[int]:
    degraus = [tj.CORES_DA_ROTACAO.index(c) for c in cores]
    return [i for i in range(1, len(degraus)) if degraus[i] > degraus[i - 1]]


def test_a_luz_nao_passa_de_tres_subidas_por_segundo_com_a_rotacao_no_corte() -> None:
    tel = tj.TelemetriaDoJogo(porta=0)
    cores: list[tuple[int, int, int]] = []
    instantes: list[float] = []
    for n in range(int(3.0 * 30)):
        agora = n / 30.0
        rpm = 7928.0 if int(agora * 20) % 2 == 0 else 6560.0
        tel.alimentar(_pacote(rpm=rpm, velocidade=40.0), agora)
        cor = tel.cor_da_rotacao(agora)
        assert cor is not None
        cores.append(cor)
        instantes.append(agora)
    subidas = [instantes[i] for i in _subidas_g11(cores)]
    for inicio in subidas:
        assert sum(1 for t in subidas if inicio <= t < inicio + 1.0) <= tv.TETO_DA_LUZ_POR_S
    assert tj.CORES_DA_ROTACAO[-1] in cores, "no corte, a cor do corte aparece"


def test_a_arrancada_ate_o_corte_sobe_tres_degraus_no_primeiro_segundo() -> None:
    tel = tj.TelemetriaDoJogo(porta=0)
    cores: list[tuple[int, int, int]] = []
    for n in range(int(2.0 * 60)):
        agora = n / 60.0
        rpm = 800.0 + min(1.0, agora / 0.2) * 7200.0
        tel.alimentar(_pacote(rpm=rpm, velocidade=10.0), agora)
        cor = tel.cor_da_rotacao(agora)
        assert cor is not None
        cores.append(cor)
    no_primeiro = [i for i in _subidas_g11(cores) if i < 60]
    assert len(no_primeiro) == tv.TETO_DA_LUZ_POR_S, "quatro degraus, só três subidas no segundo"
    assert cores[-1] == tj.CORES_DA_ROTACAO[-1], "no segundo seguinte, a cor do corte chega"


def test_a_luz_da_rotacao_vai_do_verde_ao_vermelho_e_some_sem_corrida() -> None:
    tel = tj.TelemetriaDoJogo(porta=0)
    tel.alimentar(_pacote(rpm=900.0), 0.0)
    assert tel.cor_da_rotacao(0.0) == tj.CORES_DA_ROTACAO[0]
    tel.alimentar(_pacote(rpm=8000.0), 1.0)
    assert tel.cor_da_rotacao(1.0) == tj.CORES_DA_ROTACAO[-1]
    assert tel.cor_da_rotacao(2.0) is None, "sem pacote há meio segundo, a barra volta"


def test_a_barra_de_cada_controle_ganha_a_cor_da_rotacao_no_brilho_do_perfil(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(luz, "economia_da_mesa", lambda: False)
    monkeypatch.setattr(luz, "controles_em_economia", lambda: frozenset())
    tel = tj.TelemetriaDoJogo(porta=0)
    tel.alimentar(_pacote(rpm=8000.0), 0.0)
    daemon = SimpleNamespace(_telemetria_do_jogo=tel)
    passo = luz.Passo(daemon, SimpleNamespace())  # type: ignore[arg-type]
    passo._perfil = Profile(name="Corrida", match=MatchAny(), estilo="corrida")
    controles = [SimpleNamespace(uniq=u) for u in QUATRO_G11]
    planos = passo._planos_da_corrida(controles, 0.0)
    assert set(planos) == set(QUATRO_G11)
    for plano in planos.values():
        assert plano.efeito.cores == (tj.CORES_DA_ROTACAO[-1],)
    assert passo._planos_da_corrida(controles, 5.0) == {}


class _Backend:
    def __init__(self) -> None:
        self.blocos: list[tuple[str, str, bytes]] = []
        self.sessoes: list[str] = []
        self.soltos: list[tuple[str, str]] = []
        self.no_aparelho: dict[tuple[str, str], bytes] = {}

    def set_game_trigger_for(self, uniq: str, side: str, block: bytes) -> bool:
        self.blocos.append((uniq, side, bytes(block)))
        self.no_aparelho[(uniq, side)] = bytes(block)
        return True

    def end_game_session_for(self, uniq: str) -> bool:
        self.sessoes.append(uniq)
        for chave in [c for c in self.no_aparelho if c[0] == uniq]:
            del self.no_aparelho[chave]
        return True

    def soltar_o_gatilho_do_jogo_for(self, uniq: str, side: str, block: bytes) -> bool:
        if self.no_aparelho.get((uniq, side)) != bytes(block):
            return False
        del self.no_aparelho[(uniq, side)]
        self.soltos.append((uniq, side))
        return True

    def de(self, uniq: str, lado: str) -> list[bytes]:
        return [b for u, s, b in self.blocos if u == uniq and s == lado]


class _AltoFalante:
    def __init__(self) -> None:
        self.toques: list[tuple[str, float, str]] = []

    def tocar_o_toque(self, uniq: str, energia: float, lado: str, duracao_ms: int,
                      forma: str = formas.TOQUE) -> bool:
        self.toques.append((uniq, energia, forma))
        return True

    def tocar_o_corpo(
        self, uniq: str, amostras: Any, lado: str = "centro", *, fonte: str = ""
    ) -> bool:
        return True


class _PadG11:
    def __init__(self, backend: str = "uinput") -> None:
        self.backend = backend
        self.visto_ha_s: dict[str, float] = {}
        self.game_open = False


class _LeitorG11:
    l2_raw = 0
    r2_raw = 0

    def snapshot(self) -> Any:
        return SimpleNamespace(l2_raw=self.l2_raw, r2_raw=self.r2_raw)


@dataclass
class _MesaG11:
    daemon: Any
    backend: _Backend
    alto_falante: _AltoFalante
    tel: tj.TelemetriaDoJogo
    passo: tv.Passo
    pads: dict[str, _PadG11]
    t: float = 0.0
    leitores: dict[str, _LeitorG11] = field(default_factory=dict)

    def rodar(self, segundos: float, pacote: bytes | None = None) -> None:
        fim = self.t + segundos
        while self.t < fim - 1e-9:
            if pacote is not None:
                self.tel.alimentar(pacote, self.t)
            self.passo(self.t)
            self.t += TIQUE

    def frear(self, valor: int = 255) -> None:
        self.daemon._last_state = SimpleNamespace(l2_raw=valor, r2_raw=0)


def _mesa_g11(monkeypatch: pytest.MonkeyPatch, *, estilo: str = "corrida", backend: str = "uinput",
          economia: set[str] | None = None) -> _MesaG11:
    na_economia = set() if economia is None else economia
    perfil = Profile.model_validate(
        {"name": "Corrida", "match": {"type": "any"}, "estilo": estilo, "triggers": AUTOMATICO_G11})
    monkeypatch.setattr(loader, "perfil_em_disco", lambda _nome: perfil)
    monkeypatch.setattr(computador, "o_que_vale", lambda p: p)
    monkeypatch.setattr(tv, "_PELO_CARREGADOR", None)
    monkeypatch.setattr(tv, "_VISTA_LIDA", None)
    monkeypatch.setattr(tv, "_controle_na_economia", lambda u: u in na_economia)
    escritor, alto_falante = _Backend(), _AltoFalante()
    pads = {uniq: _PadG11(backend) for uniq in QUATRO_G11}
    leitores = {uniq: _LeitorG11() for uniq in QUATRO_G11[1:]}
    tel = tj.TelemetriaDoJogo(porta=0)
    daemon = SimpleNamespace(
        controller=SimpleNamespace(
            primary_uniq=P1_G11,
            set_game_trigger_for=escritor.set_game_trigger_for,
            end_game_session_for=escritor.end_game_session_for,
            soltar_o_gatilho_do_jogo_for=escritor.soltar_o_gatilho_do_jogo_for),
        _last_state=SimpleNamespace(l2_raw=0, r2_raw=0),
        _gamepad_device=pads[P1_G11],
        _coop_manager=SimpleNamespace(_players={
            uniq: SimpleNamespace(vpad=pads[uniq], reader=leitores[uniq]) for uniq in QUATRO_G11[1:]}),
        _alto_falante_subsystem=alto_falante,
        _telemetria_do_jogo=tel,
        display_authority="game",
        store=SimpleNamespace(active_profile="Corrida"),
    )
    motor = tv.TatoVivo(tv.atuadores_de_producao(daemon))
    daemon._tato_vivo = motor
    mesa = _MesaG11(daemon, escritor, alto_falante, tel, tv.Passo(daemon, motor), pads,
                 leitores=leitores)
    mesa.rodar(0.1)
    return mesa


_ABS = tj.bloco_do_pedido(tj.EFEITO_ABS, tj.AMPLITUDE_DO_ABS)


@pytest.mark.parametrize("modo", ["uinput", "uhid"])
def test_os_quatro_controles_sentem_o_abs_e_a_volta_devolve_o_perfil(
    monkeypatch: pytest.MonkeyPatch, modo: str,
) -> None:
    mesa = _mesa_g11(monkeypatch, backend=modo)
    mesa.rodar(1.0, _travando())
    for uniq in QUATRO_G11:
        assert mesa.backend.de(uniq, "left") == [_ABS], uniq
        assert mesa.backend.de(uniq, "right") == [], "o R2 fica no perfil"
    mesa.rodar(0.2, _travando(razao=-0.5))
    assert sorted(mesa.backend.sessoes) == sorted(QUATRO_G11)


def test_o_jogo_que_escreve_o_gatilho_decide_naquele_controle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _mesa_g11(monkeypatch)
    mesa.pads[QUATRO_G11[1]].visto_ha_s["trigger"] = 0.1
    mesa.rodar(0.5, _travando())
    assert mesa.backend.de(QUATRO_G11[1], "left") == []
    assert mesa.backend.de(P1_G11, "left") == [_ABS]


def test_a_marcha_toca_nos_quatro_e_o_jogo_que_fala_na_haptica_cala_a_dele(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _mesa_g11(monkeypatch)
    mesa.pads[QUATRO_G11[2]].visto_ha_s["audio_do_jogo"] = 0.1
    mesa.rodar(0.2, _pacote(velocidade=20.0, marcha=2))
    mesa.rodar(0.1, _pacote(velocidade=20.0, marcha=3))
    tocados = [(u, f) for u, _e, f in mesa.alto_falante.toques if f == formas.TOQUE]
    assert sorted(u for u, _f in tocados) == sorted(set(QUATRO_G11) - {QUATRO_G11[2]})


def test_parado_nada_chega_ao_controle(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _mesa_g11(monkeypatch)
    mesa.rodar(1.0, _travando(velocidade=0.0, giro=0.0))
    assert not mesa.backend.blocos and not mesa.alto_falante.toques


def test_o_abs_do_jogo_vence_o_momento_do_freio_e_o_momento_volta_depois(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _mesa_g11(monkeypatch)
    mesa.frear()
    mesa.rodar(1.0, _pacote(velocidade=20.0, freio=255))
    momento = tv._bloco_do_efeito(vibration(2, 3, 15))
    assert mesa.backend.de(P1_G11, "left") == [momento]
    mesa.rodar(0.5, _travando())
    assert mesa.backend.de(P1_G11, "left") == [momento, _ABS], "o ABS do jogo vence o do estilo"
    mesa.rodar(0.5, _pacote(velocidade=20.0, freio=255))
    assert mesa.backend.de(P1_G11, "left")[-1] == momento, "a roda agarrou: o momento volta"
    assert P1_G11 not in mesa.backend.sessoes
    assert sorted(mesa.backend.sessoes) == sorted(QUATRO_G11[1:])


def test_fora_da_corrida_e_da_simulacao_o_atuador_nao_escreve(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _mesa_g11(monkeypatch, estilo="fps")
    mesa.tel.andar(mesa.t, tv.estilo_ativo(mesa.daemon))
    assert not mesa.tel.aberta
    assert math.isinf(mesa.tel.recebido_em)


def test_o_toque_que_o_motor_nao_levou_a_tempo_caduca_e_nao_sai_em_rajada() -> None:
    tel = tj.TelemetriaDoJogo(porta=0)
    tel.alimentar(_pacote(velocidade=20.0, marcha=2), 0.0)
    tel.alimentar(_pacote(velocidade=20.0, marcha=3), 0.02)
    agora = 0.02
    while agora < 2.0:
        agora += TIQUE
        tel.alimentar(_pacote(velocidade=20.0, marcha=3), agora)
    assert tel.tirar_os_toques(agora) == [], "a troca de marcha de dois segundos atrás não toca"
    tel.alimentar(_pacote(velocidade=20.0, marcha=4), agora)
    assert [t.tipo for t in tel.tirar_os_toques(agora)] == ["marcha"]


def test_na_bateria_longa_o_momento_nao_cede_o_lado_a_corrida_que_nao_escreve(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    economia: set[str] = set()
    mesa = _mesa_g11(monkeypatch, economia=economia)
    mesa.frear()
    mesa.rodar(1.0, _pacote(velocidade=20.0, freio=255))
    momento = tv._bloco_do_efeito(vibration(2, 3, 15))
    assert mesa.backend.de(P1_G11, "left") == [momento]
    economia.add(P1_G11)
    mesa.rodar(0.5, _travando())
    assert _ABS not in mesa.backend.de(P1_G11, "left"), "na Bateria longa a corrida não escreve"
    assert P1_G11 in mesa.backend.sessoes, "o momento devolve o lado, não o larga vibrando"


CHAVES = tuple(f"AA:BB:CC:00:00:0{n}" for n in range(1, 5))


TRANSPORTE_DOS_OUTROS = ("USB", "BT", "USB", "BT")


TIQUE_DA_IDENTIDADE_S = 2.0


ESPERA_MAIS_LONGA_S = (
    TIQUE_DA_IDENTIDADE_S
    + conn.RECONNECT_HOTPLUG_POLL_INTERVAL_SEC
    + ATRASO_APOS_A_ULTIMA_CONEXAO_S
    + conn.PASSO_ENQUANTO_O_GATILHO_ESTA_ARMADO_SEC
)


PRAZO_S = 0.0


FASES = ((0.05, 0.05), (0.05, 1.95), (1.95, 0.05), (1.95, 1.95))


class _RelogioG12:
    def __init__(self) -> None:
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora


class _Handle(_FakeHandle):
    def __init__(self, transporte: str) -> None:
        super().__init__(transport_name=transporte)
        self.radio = transporte == "BT"
        self.reports: list[bytes] = []

    def writeReport(self, report: list[int]) -> int:  # noqa: N802
        self.reports.append(bytes(report))
        return len(report)

    def numero_mostrado(self) -> int | None:
        if not self.radio:
            numero = self.light.playerNumber
            return None if numero is None else int(numero)  # type: ignore[call-overload]
        for report in reversed(self.reports):
            if (
                report[0] == BT_REPORT_ID
                and report[3 + 1] & VALID_FLAG1_PLAYER_INDICATOR_CONTROL_ENABLE
            ):
                return report[3 + COMMON_PLAYER_LEDS] & 0x1F
        return None


class _MesaG12:
    def __init__(self, relogio: _RelogioG12) -> None:
        self.relogio = relogio
        self.fios: dict[str, tuple[bytes, str]] = {}
        self.registro = ControllerIdentityRegistry(clock=relogio)
        self.controle = PyDualSenseController(evdev_reader=_null_evdev())
        self.controle.set_auto_output_provider(make_auto_output_provider(self.registro))
        self.controle._enumerate_device_keys = lambda: [  # type: ignore[method-assign]
            (k, p, False) for k, (p, _t) in self.fios.items()
        ]
        self.controle._open_one = self._abrir  # type: ignore[method-assign]

        async def _rodar(f: Any, *a: Any) -> Any:
            return f(*a)

        self.daemon = SimpleNamespace(
            controller=self.controle,
            identity_registry=self.registro,
            _coop_manager=None,
            _run_blocking=_rodar,
            is_native_mode=lambda: False,
        )
        conn.registrar_gatilho_da_lightbar(self.daemon)

    def _abrir(self, path: bytes, *, is_edge: bool) -> _Handle:
        return _Handle(next(t for p, t in self.fios.values() if p == path))

    def tique_da_identidade(self) -> None:
        self.registro.sync_connected(
            [
                str(i["uniq"])
                for i in self.controle.describe_controllers()
                if i.get("connected") and isinstance(i.get("uniq"), str)
            ]
        )

    def volta_do_laco(self) -> None:
        self.controle.connect()
        conn.armar_gatilho_da_cor(self.daemon)
        conn.armar_gatilho_da_cor_por_numeracao(self.daemon)

    def fatia_da_espera(self) -> None:
        asyncio.run(conn.disparar_gatilhos_devidos(self.daemon))
        conn.armar_gatilho_da_cor_por_numeracao(self.daemon)

    def esperar(self, segundos: float) -> None:
        fim = self.relogio.agora + segundos
        while self.relogio.agora < fim:
            self.fatia_da_espera()
            self.relogio.agora += conn.PASSO_ENQUANTO_O_GATILHO_ESTA_ARMADO_SEC


@pytest.fixture
def relogio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _RelogioG12:
    relogio = _RelogioG12()
    monkeypatch.setattr(xdg_paths, "config_dir", lambda ensure=False: tmp_path)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: "boot-de-ensaio")
    monkeypatch.setattr(sysfs_leds, "discover", lambda: {})
    monkeypatch.setattr(
        conn, "time", SimpleNamespace(monotonic=relogio, time=time.time, sleep=time.sleep)
    )
    return relogio


def _repetidos(mesa: _MesaG12) -> list[int]:
    numeros = [
        h.numero_mostrado()
        for h in mesa.controle._handles.values()
        if getattr(h, "connected", False)
    ]
    acesos = [n for n in numeros if n]
    return sorted({n for n in acesos if acesos.count(n) > 1})


def _quanto_a_volta_leva(
    relogio: _RelogioG12,
    quem: int,
    saida: str,
    volta: str,
    fase_do_tique: float,
    fase_da_fatia: float,
    ausencia_s: float = 10.0,
) -> float | None:
    relogio.agora = 1000.0
    mesa = _MesaG12(relogio)
    for i, chave in enumerate(CHAVES):
        mesa.fios[chave] = (
            f"/ensaio/hidraw{i}".encode(),
            saida if i == quem else TRANSPORTE_DOS_OUTROS[i],
        )
        mesa.volta_do_laco()
        mesa.tique_da_identidade()
        mesa.esperar(10.0)
    chave = CHAVES[quem]
    certo = player_bitmask(player_led_pattern(quem + 1))
    assert mesa.registro.numeros_da_mesa()[chave.replace(":", "").lower()] == quem + 1

    del mesa.fios[chave]
    mesa.volta_do_laco()
    mesa.tique_da_identidade()
    mesa.esperar(ausencia_s)

    mesa.fios[chave] = (b"/ensaio/hidraw9", volta)
    t0 = relogio.agora
    mesa.volta_do_laco()
    proximo_tique, proxima_fatia = t0 + fase_do_tique, t0 + fase_da_fatia
    while relogio.agora < t0 + 2 * ESPERA_MAIS_LONGA_S:
        assert not _repetidos(mesa), (
            f"P{quem + 1} voltou e um número aparece em duas lâmpadas: {_repetidos(mesa)}"
        )
        handle = mesa.controle._handles[chave]
        if handle.numero_mostrado() == certo:
            return relogio.agora - t0
        relogio.agora = min(proximo_tique, proxima_fatia)
        if relogio.agora >= proximo_tique:
            mesa.tique_da_identidade()
            proximo_tique += TIQUE_DA_IDENTIDADE_S
        if relogio.agora >= proxima_fatia:
            mesa.fatia_da_espera()
            armado = conn.registro_de_gatilhos_de(mesa.daemon).algum_armado()
            proxima_fatia += (
                conn.PASSO_ENQUANTO_O_GATILHO_ESTA_ARMADO_SEC
                if armado
                else conn.RECONNECT_HOTPLUG_POLL_INTERVAL_SEC
            )
    return None


@pytest.mark.parametrize("quem", [0, 1, 3], ids=["P1", "P2", "P4"])
@pytest.mark.parametrize(
    ("saida", "volta"),
    [("USB", "USB"), ("BT", "BT"), ("BT", "USB"), ("USB", "BT")],
    ids=["cabo", "radio", "radio-para-cabo", "cabo-para-radio"],
)
def test_a_volta_mostra_o_numero_no_mesmo_prazo_em_todo_transporte(
    relogio: _RelogioG12, quem: int, saida: str, volta: str
) -> None:
    prazos = [
        _quanto_a_volta_leva(relogio, quem, saida, volta, tique, fatia) for tique, fatia in FASES
    ]
    assert None not in prazos, (
        f"P{quem + 1} voltou por {volta} e nunca mostrou o próprio número: {prazos}"
    )
    assert max(p for p in prazos if p is not None) <= PRAZO_S, (
        f"P{quem + 1} voltou por {volta} e o número passou do prazo de {PRAZO_S} s: {prazos}"
    )


@pytest.mark.parametrize("volta", ["USB", "BT"], ids=["cabo", "radio"])
def test_a_volta_depois_do_prazo_nunca_repete_o_numero_de_quem_esta_sentado(
    relogio: _RelogioG12, volta: str
) -> None:
    for quem in range(4):
        _quanto_a_volta_leva(
            relogio, quem, volta, volta, 0.05, 0.05,
            ausencia_s=id_mod.prazo_do_lugar_guardado() + 10.0,
        )


@pytest.mark.parametrize("volta", ["USB", "BT"], ids=["cabo", "radio"])
def test_quem_volta_na_abertura_nao_solta_o_lugar_guardado_de_outro(
    relogio: _RelogioG12, volta: str
) -> None:
    mesa = _MesaG12(relogio)
    for i, chave in enumerate(CHAVES):
        mesa.fios[chave] = (f"/ensaio/hidraw{i}".encode(), TRANSPORTE_DOS_OUTROS[i])
        mesa.volta_do_laco()
        mesa.tique_da_identidade()
        mesa.esperar(10.0)
    for chave in (CHAVES[1], CHAVES[2]):
        del mesa.fios[chave]
    mesa.volta_do_laco()
    mesa.tique_da_identidade()
    mesa.esperar(10.0)

    mesa.fios[CHAVES[2]] = (b"/ensaio/hidraw9", volta)
    mesa.volta_do_laco()
    mesa.tique_da_identidade()

    guardados = mesa.registro.guardados()
    assert CHAVES[1].replace(":", "").lower() in guardados, (
        f"a volta do P3 pela abertura soltou o lugar guardado do P2: {guardados}"
    )


UNIQ_A = "aabbcc000001"


UNIQ_B = "aabbcc000002"


NO_A = "/dev/hidraw90"


NO_B = "/dev/hidraw91"


ATRASO_CURTO = 0.05


def test_a_classe_led_nao_ve_o_escritor_cru(tmp_path: Path) -> None:
    indicador = tmp_path / "input9:rgb:indicator"
    indicador.mkdir()
    (indicador / "multi_intensity").write_text("0 0 0")
    (indicador / "brightness").write_text("0")
    node = SysfsLedNode(str(indicador), [])

    assert node.set_rgb(0, 255, 0) is True
    assert (indicador / "multi_intensity").read_text().strip() == "0 255 0"

    assert node.set_rgb(0, 255, 0, verify=True) is True
    assert node.get_rgb() == (0, 255, 0), "a classe LED segue com a nossa cor"


def _sonda(mapa: Mapping[str, list[int]]) -> Callable[..., dict[str, list[int]]]:
    def sonda(nos: Iterable[str] | None = None) -> dict[str, list[int]]:
        sonda.chamadas += 1  # type: ignore[attr-defined]
        alvos = set(nos or ())
        return {n: list(p) for n, p in mapa.items() if not alvos or n in alvos}

    sonda.chamadas = 0  # type: ignore[attr-defined]
    return sonda


def test_o_sentinela_ve_o_escritor_que_a_classe_nao_ve() -> None:
    sentinela = SentinelaDeEscritorCru(sonda=_sonda({NO_A: [4242]}))

    veredito, novos = sentinela.sondar([NO_A, NO_B], 100.0)
    assert veredito.sondado is True
    assert veredito.segurado(NO_A) is True
    assert veredito.pids(NO_A) == (4242,)
    assert veredito.segurado(NO_B) is False
    assert novos == ()


def test_veredito_novo_nasce_sem_sonda_e_isso_nao_e_limpo() -> None:
    vazio = Veredito()
    assert vazio.sondado is False
    assert vazio.algum is False
    assert vazio.segurado(NO_A) is False


def test_a_steam_aberta_o_dia_inteiro_e_borda_uma_vez_so() -> None:
    sonda = _sonda({})
    sentinela = SentinelaDeEscritorCru(sonda=sonda, validade_s=0.0)

    sentinela.sondar([NO_A], 100.0)

    sentinela._sonda = _sonda({NO_A: [4242]})  # type: ignore[assignment]
    _veredito, novos = sentinela.sondar([NO_A], 101.0)
    assert novos == (NO_A,)

    for t in (102.0, 103.0, 104.0):
        _v, novos = sentinela.sondar([NO_A], t)
        assert novos == (), "Steam aberta em regime não pode armar de novo"


def test_a_validade_evita_a_rajada_de_pgrep() -> None:
    sonda = _sonda({NO_A: [4242]})
    sentinela = SentinelaDeEscritorCru(sonda=sonda, validade_s=5.0)

    sentinela.sondar([NO_A], 100.0)
    for t in (100.1, 100.5, 101.0, 104.9):
        sentinela.sondar([NO_A], t)
    assert sonda.chamadas == 1, "sondou dentro da validade"  # type: ignore[attr-defined]

    sentinela.sondar([NO_A], 105.1)
    assert sonda.chamadas == 2  # type: ignore[attr-defined]

    sentinela.sondar([NO_A], 105.2, forcar=True)
    assert sonda.chamadas == 3  # type: ignore[attr-defined]


def test_a_sonda_que_falha_preserva_a_foto() -> None:
    def explode(nos: Iterable[str] | None = None) -> dict[str, list[int]]:
        raise OSError("sem /proc")

    sentinela = SentinelaDeEscritorCru(sonda=_sonda({NO_A: [7]}), validade_s=0.0)
    sentinela.sondar([NO_A], 100.0)
    sentinela._sonda = explode  # type: ignore[assignment]

    veredito, novos = sentinela.sondar([NO_A], 101.0)
    assert veredito.segurado(NO_A) is True, "apagou a foto por causa da falha"
    assert novos == ()


def test_o_sentinela_do_daemon_e_um_so() -> None:
    daemon = SimpleNamespace(_sentinela_de_escritor_cru=None)
    primeiro = sentinela_de_escritor_cru_de(daemon)  # type: ignore[arg-type]
    assert isinstance(primeiro, SentinelaDeEscritorCru)
    assert sentinela_de_escritor_cru_de(daemon) is primeiro  # type: ignore[arg-type]


class _ControllerG13:
    def __init__(self, *, nos: dict[str, str] | None = None) -> None:
        self.connect_calls = 0
        self.pinturas = 0
        self.repinturas = 0
        self.nos = nos if nos is not None else {UNIQ_A: NO_A}

    def connect(self) -> None:
        self.connect_calls += 1

    def is_connected(self) -> bool:
        return True

    def get_transport(self) -> str:
        return "bt"

    def pintou(self, quantas: int = 1) -> None:
        self.pinturas += quantas

    def consumir_pinturas_de_lightbar(self) -> int:
        n = self.pinturas
        self.pinturas = 0
        return n

    def consumir_conexoes_bt_novas(self) -> int:
        return 0

    def nos_hidraw_por_uniq(self) -> dict[str, str]:
        return dict(self.nos)

    def reescrever_lightbar_por_hidraw(self) -> dict[str, bool]:
        self.repinturas += 1
        return {UNIQ_A: True}


class _FakeWatch:
    def __init__(self) -> None:
        self._changed = False

    def trip(self) -> None:
        self._changed = True

    def poll(self) -> bool:
        mudou = self._changed
        self._changed = False
        return mudou


class _StubDaemon:
    def __init__(self, controller: _ControllerG13, *, nativo: bool = False) -> None:
        self.controller = controller
        self.bus = EventBus()
        self.config = SimpleNamespace()
        self._stop_event = asyncio.Event()
        self._registro_de_gatilhos: Any = None
        self._sentinela_de_escritor_cru: Any = None
        self._nativo = nativo

    def is_native_mode(self) -> bool:
        return self._nativo

    def _is_stopping(self) -> bool:
        return self._stop_event.is_set()

    async def _run_blocking(self, fn: Callable[..., Any], *args: Any) -> Any:
        return fn(*args)

    def _arm_input_grace(self) -> None:
        pass

    def stop(self) -> None:
        self._stop_event.set()


async def _until(cond: Callable[[], bool], timeout: float = 3.0) -> None:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while not cond():
        if loop.time() > deadline:
            raise AssertionError("condição não alcançada dentro do prazo")
        await asyncio.sleep(0.005)


def _fatias_curtas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(conn_mod, "RECONNECT_HOTPLUG_POLL_INTERVAL_SEC", 0.01)
    monkeypatch.setattr(conn_mod, "RECONNECT_ONLINE_CHECK_INTERVAL_SEC", 30.0)
    monkeypatch.setattr(conn_mod, "PASSO_ENQUANTO_O_GATILHO_ESTA_ARMADO_SEC", 0.01)


async def _laco_g13(
    daemon: _StubDaemon, watch: _FakeWatch, sentinela: SentinelaDeEscritorCru
) -> asyncio.Task[None]:
    daemon._sentinela_de_escritor_cru = sentinela
    task = asyncio.create_task(
        reconnect_loop(daemon, input_watch=watch)  # type: ignore[arg-type]
    )
    await _until(lambda: daemon.controller.connect_calls >= 1)
    gatilho = registro_de_gatilhos_de(daemon).obter("lightbar")  # type: ignore[arg-type]
    assert gatilho is not None, "o laço não registrou o gatilho da lightbar"
    gatilho._atraso_s = ATRASO_CURTO
    return task


@pytest.mark.asyncio
async def test_a_mordida_comando_nosso_com_a_steam_segurando_repinta_no_silencio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fatias_curtas(monkeypatch)
    ctrl = _ControllerG13()
    daemon = _StubDaemon(ctrl)
    watch = _FakeWatch()
    sentinela = SentinelaDeEscritorCru(sonda=_sonda({NO_A: [4242]}), validade_s=0.0)
    task = await _laco_g13(daemon, watch, sentinela)
    try:
        for _ in range(3):
            ctrl.pintou()
            await asyncio.sleep(ATRASO_CURTO / 3)
        await _until(lambda: ctrl.repinturas >= 1)
        await asyncio.sleep(ATRASO_CURTO * 4)
        assert ctrl.repinturas == 1, "repintou mais de uma vez pela mesma rajada"
    finally:
        daemon.stop()
        await task


@pytest.mark.asyncio
async def test_sem_escritor_cru_o_comando_nosso_nao_repinta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fatias_curtas(monkeypatch)
    ctrl = _ControllerG13()
    daemon = _StubDaemon(ctrl)
    watch = _FakeWatch()
    sentinela = SentinelaDeEscritorCru(sonda=_sonda({}), validade_s=0.0)
    task = await _laco_g13(daemon, watch, sentinela)
    try:
        ctrl.pintou()
        await asyncio.sleep(ATRASO_CURTO * 6)
        assert ctrl.repinturas == 0
    finally:
        daemon.stop()
        await task


@pytest.mark.asyncio
async def test_em_modo_nativo_nao_sonda_nem_repinta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fatias_curtas(monkeypatch)
    ctrl = _ControllerG13()
    daemon = _StubDaemon(ctrl, nativo=True)
    watch = _FakeWatch()
    sonda = _sonda({NO_A: [4242]})
    sentinela = SentinelaDeEscritorCru(sonda=sonda, validade_s=0.0)
    task = await _laco_g13(daemon, watch, sentinela)
    try:
        ctrl.pintou()
        await asyncio.sleep(ATRASO_CURTO * 6)
        assert ctrl.repinturas == 0
        assert sonda.chamadas == 0, "sondou /proc em Modo Nativo"  # type: ignore[attr-defined]
    finally:
        daemon.stop()
        await task


@pytest.mark.asyncio
async def test_a_steam_subindo_repinta_sem_ninguem_mexer_em_nada(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _fatias_curtas(monkeypatch)
    ctrl = _ControllerG13()
    daemon = _StubDaemon(ctrl)
    watch = _FakeWatch()
    sentinela = SentinelaDeEscritorCru(sonda=_sonda({}), validade_s=0.0)
    task = await _laco_g13(daemon, watch, sentinela)
    try:
        await asyncio.sleep(ATRASO_CURTO * 4)
        assert ctrl.repinturas == 0, "repintou com a mesa limpa"
        sentinela._sonda = _sonda({NO_A: [4242]})  # type: ignore[assignment]
        watch.trip()
        await _until(lambda: ctrl.repinturas >= 1)
        await asyncio.sleep(ATRASO_CURTO * 4)
        assert ctrl.repinturas == 1, "a Steam aberta em regime virou martelo"
    finally:
        daemon.stop()
        await task


def test_a_aba_status_conta_que_a_barra_esta_disputada() -> None:
    entry = {
        "lightbar_rgb": [0, 255, 0],
        "lightbar_on": True,
        "lightbar_source": "sysfs",
        "lightbar_disputada": True,
    }
    rotulo, base = rotulo_lightbar(entry, {})
    assert rotulo == ROTULO_LIGHTBAR_SEGURADA
    assert "escreve" not in rotulo
    assert base == (0, 255, 0)

    entry["lightbar_disputada"] = False
    assert rotulo_lightbar(entry, {}) == (None, (0, 255, 0))


class _Handler(IpcHandlersMixin):
    def __init__(self, daemon: Any) -> None:
        self.daemon = daemon  # type: ignore[assignment]


def test_o_campo_da_disputa_sai_da_foto_e_nunca_de_um_dible() -> None:
    from unittest.mock import MagicMock

    nos = {UNIQ_A: NO_A, UNIQ_B: NO_B}

    assert _Handler(MagicMock())._lightbar_disputada(UNIQ_A, nos) is False
    assert _Handler(None)._lightbar_disputada(UNIQ_A, nos) is False

    daemon = SimpleNamespace(_sentinela_de_escritor_cru=SentinelaDeEscritorCru())
    handler = _Handler(daemon)
    assert handler._lightbar_disputada(UNIQ_A, nos) is False

    daemon._sentinela_de_escritor_cru._veredito = Veredito(
        sondado_em=1.0, por_no={NO_A: (os.getpid(),)}
    )
    assert handler._lightbar_disputada(UNIQ_A, nos) is True
    assert handler._lightbar_disputada(UNIQ_B, nos) is False, "respingou no vizinho"
    assert handler._lightbar_disputada(None, nos) is False

    daemon._sentinela_de_escritor_cru._veredito = Veredito(
        sondado_em=1.0, por_no={NO_A: (4242,)}
    )
    with mock.patch.object(_escritor_cru, "processo_vivo", lambda _p: False):
        assert handler._lightbar_disputada(UNIQ_A, nos) is False


def test_no_modo_nativo_o_aviso_da_disputa_continua_valendo() -> None:
    entry = {
        "lightbar_rgb": [0, 255, 0],
        "lightbar_on": True,
        "lightbar_source": "sysfs",
        "lightbar_disputada": True,
    }
    rotulo, _base = rotulo_lightbar(entry, {"native_mode": True})
    assert rotulo == ROTULO_LIGHTBAR_SEGURADA


def _mk_player_nodes(root: Path, inst: str, *, blue5: bool = True) -> None:
    for i in range(1, 5):
        node = root / f"{inst}:green:player-{i}"
        node.mkdir(parents=True)
        (node / "brightness").write_text("0", encoding="ascii")
    if blue5:
        node = root / f"{inst}:blue:player-5"
        node.mkdir(parents=True)
        (node / "brightness").write_text("1", encoding="ascii")


def _read(root: Path, inst: str, cor: str, i: int) -> str:
    return (root / f"{inst}:{cor}:player-{i}" / "brightness").read_text().strip()


_INST = "0003:057E:2009.000E"


class TestWritePlayerNumber:
    def test_acende_n_a_esquerda_apaga_o_resto(self, tmp_path: Path) -> None:
        _mk_player_nodes(tmp_path, _INST)
        assert external_leds.write_player_number(_INST, 3, leds_root=str(tmp_path)) is True
        assert [_read(tmp_path, _INST, "green", i) for i in range(1, 5)] == [
            "1",
            "1",
            "1",
            "0",
        ]

    def test_player_1(self, tmp_path: Path) -> None:
        _mk_player_nodes(tmp_path, _INST)
        external_leds.write_player_number(_INST, 1, leds_root=str(tmp_path))
        assert [_read(tmp_path, _INST, "green", i) for i in range(1, 5)] == [
            "1",
            "0",
            "0",
            "0",
        ]

    def test_player_4_todos_acesos(self, tmp_path: Path) -> None:
        _mk_player_nodes(tmp_path, _INST)
        external_leds.write_player_number(_INST, 4, leds_root=str(tmp_path))
        assert [_read(tmp_path, _INST, "green", i) for i in range(1, 5)] == [
            "1",
            "1",
            "1",
            "1",
        ]

    def test_slot_5_acende_so_o_azul(self, tmp_path: Path) -> None:
        _mk_player_nodes(tmp_path, _INST)
        external_leds.write_player_number(_INST, 5, leds_root=str(tmp_path))
        assert [_read(tmp_path, _INST, "green", i) for i in range(1, 5)] == [
            "0",
            "0",
            "0",
            "0",
        ]
        assert _read(tmp_path, _INST, "blue", 5) == "1"

    def test_slot_7_nao_pode_ser_igual_ao_4(self, tmp_path: Path) -> None:
        _mk_player_nodes(tmp_path, _INST)
        external_leds.write_player_number(_INST, 7, leds_root=str(tmp_path))
        sete = [_read(tmp_path, _INST, "green", i) for i in range(1, 5)] + [
            _read(tmp_path, _INST, "blue", 5)
        ]
        assert sete == ["1", "1", "0", "0", "1"]

        external_leds.write_player_number(_INST, 4, leds_root=str(tmp_path))
        quatro = [_read(tmp_path, _INST, "green", i) for i in range(1, 5)] + [
            _read(tmp_path, _INST, "blue", 5)
        ]
        assert quatro != sete

    def test_padroes_de_1_a_9_sao_todos_distintos(self, tmp_path: Path) -> None:
        _mk_player_nodes(tmp_path, _INST)
        vistos: list[tuple[str, ...]] = []
        for slot in range(1, 10):
            external_leds.write_player_number(_INST, slot, leds_root=str(tmp_path))
            vistos.append(
                tuple(
                    [_read(tmp_path, _INST, "green", i) for i in range(1, 5)]
                    + [_read(tmp_path, _INST, "blue", 5)]
                )
            )
        assert len(set(vistos)) == 9

    def test_sem_o_azul_capa_em_4_por_limite_fisico(self, tmp_path: Path) -> None:
        _mk_player_nodes(tmp_path, _INST, blue5=False)
        external_leds.write_player_number(_INST, 7, leds_root=str(tmp_path))
        assert [_read(tmp_path, _INST, "green", i) for i in range(1, 5)] == [
            "1",
            "1",
            "1",
            "1",
        ]

    def test_capa_abaixo_de_1(self, tmp_path: Path) -> None:
        _mk_player_nodes(tmp_path, _INST)
        external_leds.write_player_number(_INST, 0, leds_root=str(tmp_path))
        assert [_read(tmp_path, _INST, "green", i) for i in range(1, 5)] == [
            "1",
            "0",
            "0",
            "0",
        ]

    def test_slot_ate_4_apaga_o_5_azul(self, tmp_path: Path) -> None:
        _mk_player_nodes(tmp_path, _INST, blue5=True)
        external_leds.write_player_number(_INST, 2, leds_root=str(tmp_path))
        assert _read(tmp_path, _INST, "blue", 5) == "0"

    def test_sem_nos_e_best_effort(self, tmp_path: Path) -> None:
        assert (
            external_leds.write_player_number(_INST, 2, leds_root=str(tmp_path)) is False
        )

    def test_sem_o_5_azul_ainda_escreve_os_verdes(self, tmp_path: Path) -> None:
        _mk_player_nodes(tmp_path, _INST, blue5=False)
        assert (
            external_leds.write_player_number(_INST, 2, leds_root=str(tmp_path)) is True
        )
        assert [_read(tmp_path, _INST, "green", i) for i in range(1, 5)] == [
            "1",
            "1",
            "0",
            "0",
        ]


class TestReadPlayerPattern:
    def _escreve(self, tmp: Path, slot: int) -> None:
        external_leds.write_player_number(_INST, slot, leds_root=str(tmp))

    def test_ida_e_volta_de_1_a_9(self, tmp_path: Path) -> None:
        _mk_player_nodes(tmp_path, _INST)
        for slot in range(1, 10):
            self._escreve(tmp_path, slot)
            assert (
                external_leds.read_player_pattern(_INST, leds_root=str(tmp_path))
                == slot
            ), f"slot {slot} não sobreviveu ao round-trip"

    def test_tudo_apagado_e_zero(self, tmp_path: Path) -> None:
        _mk_player_nodes(tmp_path, _INST)
        (tmp_path / f"{_INST}:blue:player-5" / "brightness").write_text(
            "0", encoding="ascii"
        )
        assert external_leds.read_player_pattern(_INST, leds_root=str(tmp_path)) == 0

    def test_buraco_nos_verdes_e_estrangeiro(self, tmp_path: Path) -> None:
        _mk_player_nodes(tmp_path, _INST)
        for i, aceso in enumerate(["1", "0", "1", "0"], start=1):
            (tmp_path / f"{_INST}:green:player-{i}" / "brightness").write_text(
                aceso, encoding="ascii"
            )
        assert external_leds.read_player_pattern(_INST, leds_root=str(tmp_path)) == -1

    def test_sem_o_azul_le_como_sem_mais_5(self, tmp_path: Path) -> None:
        _mk_player_nodes(tmp_path, _INST, blue5=False)
        self._escreve(tmp_path, 3)
        assert external_leds.read_player_pattern(_INST, leds_root=str(tmp_path)) == 3

    def test_verde_ausente_e_none(self, tmp_path: Path) -> None:
        assert external_leds.read_player_pattern(_INST, leds_root=str(tmp_path)) is None


class TestHidInstanceForHidraw:
    def test_resolve_via_sysfs(self, tmp_path: Path, monkeypatch) -> None:
        dev_dir = tmp_path / "sys" / "bus" / "hid" / "devices" / _INST
        dev_dir.mkdir(parents=True)
        link_dir = tmp_path / "sys" / "class" / "hidraw" / "hidraw2"
        link_dir.mkdir(parents=True)
        os.symlink(dev_dir, link_dir / "device")

        real = os.path.realpath

        def fake_realpath(p: str) -> str:
            if p == "/sys/class/hidraw/hidraw2/device":
                return str(dev_dir)
            return real(p)

        monkeypatch.setattr(os.path, "realpath", fake_realpath)
        assert external_leds.hid_instance_for_hidraw("/dev/hidraw2") == _INST

    def test_none_para_vazio(self) -> None:
        assert external_leds.hid_instance_for_hidraw(None) is None
        assert external_leds.hid_instance_for_hidraw("") is None

    def test_none_para_nao_hidraw(self) -> None:
        assert external_leds.hid_instance_for_hidraw("/dev/input/event8") is None


def _mk_lightbar_nodes(root: Path, prefix: str) -> None:
    for ch in ("red", "green", "blue", "global"):
        node = root / f"{prefix}:{ch}"
        node.mkdir(parents=True)
        (node / "brightness").write_text("0", encoding="ascii")


def _read_lb(root: Path, prefix: str, ch: str) -> str:
    return (root / f"{prefix}:{ch}" / "brightness").read_text().strip()


class TestWriteLightbarSlot:
    def test_slot_3_pinta_verde(self, tmp_path: Path) -> None:
        _mk_lightbar_nodes(tmp_path, "input111")
        assert (
            external_leds.write_lightbar_slot("input111", 3, leds_root=str(tmp_path))
            is True
        )
        assert _read_lb(tmp_path, "input111", "red") == "0"
        assert _read_lb(tmp_path, "input111", "green") == "255"
        assert _read_lb(tmp_path, "input111", "blue") == "0"
        assert _read_lb(tmp_path, "input111", "global") == "1"

    def test_slot_1_pinta_azul(self, tmp_path: Path) -> None:
        _mk_lightbar_nodes(tmp_path, "input111")
        external_leds.write_lightbar_slot("input111", 1, leds_root=str(tmp_path))
        assert _read_lb(tmp_path, "input111", "blue") == "255"
        assert _read_lb(tmp_path, "input111", "red") == "0"
        assert _read_lb(tmp_path, "input111", "green") == "0"

    def test_sem_nos_best_effort(self, tmp_path: Path) -> None:
        assert (
            external_leds.write_lightbar_slot("input111", 3, leds_root=str(tmp_path))
            is False
        )


class TestResolveExternalLeds:
    def test_nintendo_quando_ha_green_player(
        self, tmp_path: Path, monkeypatch
    ) -> None:
        _mk_player_nodes(tmp_path, _INST)
        monkeypatch.setattr(external_leds, "hid_instance_for_hidraw", lambda h: _INST)
        assert external_leds.resolve_external_leds(
            "/dev/hidraw2", leds_root=str(tmp_path)
        ) == ("nintendo", _INST)

    def test_ds4_lightbar_via_realpath(self, tmp_path: Path, monkeypatch) -> None:
        hid_dir = tmp_path / "hiddev"
        real_red = hid_dir / "leds" / "input111:red"
        real_red.mkdir(parents=True)
        (real_red / "brightness").write_text("0", encoding="ascii")
        leds = tmp_path / "leds"
        leds.mkdir()
        os.symlink(real_red, leds / "input111:red")
        monkeypatch.setattr(external_leds, "_hid_device_dir", lambda h: str(hid_dir))
        monkeypatch.setattr(
            external_leds, "hid_instance_for_hidraw", lambda h: "0005:054C:05C4.0016"
        )
        assert external_leds.resolve_external_leds(
            "/dev/hidraw7", leds_root=str(leds)
        ) == ("ds4", "input111")

    def test_nenhum_modo(self, tmp_path: Path, monkeypatch) -> None:
        monkeypatch.setattr(external_leds, "hid_instance_for_hidraw", lambda h: None)
        monkeypatch.setattr(external_leds, "_hid_device_dir", lambda h: None)
        assert external_leds.resolve_external_leds(
            "/dev/hidraw9", leds_root=str(tmp_path)
        ) == (None, None)


class TestApplyPlayerNumber:
    def test_despacha_nintendo(self, tmp_path: Path, monkeypatch) -> None:
        _mk_player_nodes(tmp_path, _INST)
        monkeypatch.setattr(
            external_leds, "resolve_external_leds", lambda h, r=None: ("nintendo", _INST)
        )
        assert (
            external_leds.apply_player_number(
                "/dev/hidraw2", 3, leds_root=str(tmp_path)
            )
            is True
        )
        assert [_read(tmp_path, _INST, "green", i) for i in range(1, 5)] == [
            "1",
            "1",
            "1",
            "0",
        ]

    def test_despacha_ds4_lightbar(self, tmp_path: Path, monkeypatch) -> None:
        _mk_lightbar_nodes(tmp_path, "input111")
        monkeypatch.setattr(
            external_leds, "resolve_external_leds", lambda h, r=None: ("ds4", "input111")
        )
        assert (
            external_leds.apply_player_number(
                "/dev/hidraw7", 3, leds_root=str(tmp_path)
            )
            is True
        )
        assert _read_lb(tmp_path, "input111", "green") == "255"

    def test_sem_modo_e_noop(self, monkeypatch) -> None:
        monkeypatch.setattr(
            external_leds, "resolve_external_leds", lambda h, r=None: (None, None)
        )
        assert external_leds.apply_player_number("/dev/hidraw9", 3) is False


class TestBuildEnableImuPacket:
    def test_pacote_padrao_packet_num_zero(self) -> None:
        pacote = external_leds.build_enable_imu_packet()
        assert pacote == bytes(
            (
                0x01,
                0x00,
                0x00, 0x01, 0x40, 0x40,
                0x00, 0x01, 0x40, 0x40,
                0x40,
                0x01,
            )
        )
        assert len(pacote) == 12

    def test_packet_num_capado_em_4_bits(self) -> None:
        pacote = external_leds.build_enable_imu_packet(packet_num=0x1F)
        assert pacote[1] == 0x0F

    def test_e_funcao_pura_sem_hidraw_nenhum(self) -> None:
        a = external_leds.build_enable_imu_packet(packet_num=3)
        b = external_leds.build_enable_imu_packet(packet_num=3)
        assert a == b


class TestEnableImu:
    def test_escreve_o_pacote_exato_no_device(self, tmp_path: Path) -> None:
        no = tmp_path / "hidraw7"
        no.write_bytes(b"")
        assert external_leds.enable_imu(str(no)) is True
        assert no.read_bytes() == external_leds.build_enable_imu_packet()

    def test_sem_device_e_false_sem_levantar(self, tmp_path: Path) -> None:
        assert external_leds.enable_imu(str(tmp_path / "nao-existe")) is False

    def test_hidraw_none_e_false(self) -> None:
        assert external_leds.enable_imu(None) is False

    def test_sem_permissao_e_false_sem_levantar(self, tmp_path: Path) -> None:
        no = tmp_path / "hidraw8"
        no.write_bytes(b"")
        os.chmod(no, 0o000)
        try:
            assert external_leds.enable_imu(str(no)) is False
        finally:
            os.chmod(no, 0o600)


MAC_PRO = "aa:bb:cc:00:be:01"


MAC_8BITDO = "aa:bb:cc:00:be:02"


INST_PRO = "0003:AABB:CC01.0001"


BOOT = "boot-e0-calar-a-luz"


@pytest.fixture
def _hermetico(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.utils import xdg_paths

    alvo = tmp_path / "config"

    def fake_config_dir(ensure: bool = False) -> Path:
        if ensure:
            alvo.mkdir(parents=True, exist_ok=True)
        return alvo

    monkeypatch.setattr(xdg_paths, "config_dir", fake_config_dir)
    monkeypatch.setattr(ei_mod, "_read_boot_id", lambda: BOOT)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: BOOT)


def _entry(uniq: str, hidraw: str, path: str) -> dict[str, Any]:
    return {
        "name": "Pro Controller",
        "vid": "057e",
        "pid": "2009",
        "bus": "bluetooth",
        "uniq": uniq,
        "driver": "nintendo",
        "evdev_path": path,
        "hidraw": hidraw,
    }


def _mesa_g15() -> list[dict[str, Any]]:
    return [
        _entry(MAC_PRO, "/dev/hidraw7", "/dev/input/event261"),
        _entry(MAC_8BITDO, "/dev/hidraw2", "/dev/input/event262"),
    ]


def _sync(
    monkeypatch: pytest.MonkeyPatch,
    inventario: list[dict[str, Any]],
    *,
    ds_slots: dict[str, int] | None = None,
) -> ExternalLedSync:
    monkeypatch.setattr(
        er_mod, "discover_external_gamepads", lambda: [dict(e) for e in inventario]
    )
    daemon = SimpleNamespace(
        identity_registry=SimpleNamespace(snapshot=lambda: dict(ds_slots or {}))
    )
    return ExternalLedSync(daemon, ExternalIdentityRegistry())


def _barra_nintendo(raiz: Path, inst: str, acesos: tuple[int, ...]) -> None:
    for i in range(1, 5):
        no = raiz / f"{inst}:green:player-{i}" / "brightness"
        no.parent.mkdir(parents=True, exist_ok=True)
        no.write_text("1" if i in acesos else "0", encoding="ascii")
    azul = raiz / f"{inst}:blue:player-5" / "brightness"
    azul.parent.mkdir(parents=True, exist_ok=True)
    azul.write_text("0", encoding="ascii")


def _retrato(raiz: Path) -> dict[str, str]:
    return {
        str(p.relative_to(raiz)): p.read_text(encoding="ascii")
        for p in sorted(raiz.rglob("brightness"))
    }


@pytest.fixture()
def sysfs_de_led(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    raiz = tmp_path / "leds"
    raiz.mkdir()
    _barra_nintendo(raiz, INST_PRO, acesos=(1, 2))
    monkeypatch.setattr(leds_mod, "LEDS_ROOT", str(raiz))
    monkeypatch.setattr(
        leds_mod,
        "hid_instance_for_hidraw",
        lambda dev: INST_PRO if dev == "/dev/hidraw7" else None,
    )
    monkeypatch.setattr(leds_mod, "_hid_device_dir", lambda _dev: None)
    return raiz


@pytest.fixture()
def escritas_de_led(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, int]]:
    escritas: list[tuple[str, int]] = []
    monkeypatch.setattr(
        leds_mod,
        "apply_player_number",
        lambda hidraw, slot, *a, **k: (escritas.append((hidraw, slot)), True)[1],
    )
    return escritas


class _LoggerEspiao:
    def __init__(self) -> None:
        self.eventos: list[tuple[str, dict[str, Any]]] = []

    def info(self, evento: str, **kw: Any) -> None:
        self.eventos.append((evento, kw))

    def debug(self, *_a: Any, **_kw: Any) -> None: ...

    def warning(self, *_a: Any, **_kw: Any) -> None: ...

    def error(self, *_a: Any, **_kw: Any) -> None: ...


@pytest.mark.usefixtures("_hermetico")
class TestCalarALuzAteAEntregaExistir:
    def test_o_interruptor_e_entregue_desligado(self) -> None:
        assert ei_mod.EXTERNAL_PLAYER_LED_ENABLED is False

    def test_tick_nao_acende_numero_em_externo_nenhum(
        self, monkeypatch: pytest.MonkeyPatch, escritas_de_led: list[tuple[str, int]]
    ) -> None:
        espiao = _LoggerEspiao()
        monkeypatch.setattr(ei_mod, "logger", espiao)
        sync = _sync(monkeypatch, _mesa_g15(), ds_slots={"ds1": 1})

        for i in range(10):
            sync.tick(now=float(i * 10))

        assert escritas_de_led == []
        assert [ev for ev, _ in espiao.eventos if ev == "external_led_written"] == []

    def test_calar_e_nao_escrever_e_nao_apagar(
        self, monkeypatch: pytest.MonkeyPatch, sysfs_de_led: Path
    ) -> None:
        antes = _retrato(sysfs_de_led)
        assert antes[f"{INST_PRO}:green:player-2/brightness"] == "1", (
            "a montagem do sysfs falso tem de começar com a barra ACESA, "
            "senão o teste não distingue 'não escrever' de 'apagar'"
        )

        sync = _sync(monkeypatch, _mesa_g15())
        for i in range(3):
            sync.tick(now=float(i * 10))

        assert _retrato(sysfs_de_led) == antes

    def test_a_atribuicao_de_slot_continua_rodando(
        self, monkeypatch: pytest.MonkeyPatch, escritas_de_led: list[tuple[str, int]]
    ) -> None:
        sync = _sync(monkeypatch, _mesa_g15())
        sync.tick(now=0.0)

        assert escritas_de_led == []
        fila = sync._registry.snapshot()
        assert fila.get(MAC_PRO.replace(":", "")) == 1
        assert fila.get(MAC_8BITDO.replace(":", "")) == 2

    def test_o_enable_imu_nao_foi_calado_junto(
        self, monkeypatch: pytest.MonkeyPatch, escritas_de_led: list[tuple[str, int]]
    ) -> None:
        imu: list[str] = []
        monkeypatch.setattr(
            leds_mod, "enable_imu", lambda dev, **kw: (imu.append(dev), True)[1]
        )
        monkeypatch.setattr(ei_mod, "NINTENDO_REAL_OUI", "aabbcc")
        sync = _sync(
            monkeypatch,
            [dict(_entry(MAC_PRO, "/dev/hidraw7", "/dev/input/event261"), bus="usb")],
        )

        sync.tick(now=0.0)

        assert escritas_de_led == []
        assert imu == ["/dev/hidraw7"], "calar a luz não pode calar a IMU"


@pytest.mark.usefixtures("_hermetico")
class TestACapacidadeNaoFoiEnterrada:
    def test_as_funcoes_que_acendem_continuam_exportadas(self) -> None:
        for nome in ("write_player_number", "write_lightbar_slot", "apply_player_number"):
            assert callable(getattr(leds_mod, nome, None)), f"{nome} sumiu do módulo"
            assert nome in leds_mod.__all__, f"{nome} saiu do __all__"

    def test_write_player_number_continua_acendendo_o_padrao_do_r25(
        self, tmp_path: Path
    ) -> None:
        raiz = tmp_path / "leds"
        raiz.mkdir()
        _barra_nintendo(raiz, INST_PRO, acesos=())

        assert leds_mod.write_player_number(INST_PRO, 7, str(raiz)) is True

        assert _retrato(raiz) == {
            f"{INST_PRO}:green:player-1/brightness": "1",
            f"{INST_PRO}:green:player-2/brightness": "1",
            f"{INST_PRO}:green:player-3/brightness": "0",
            f"{INST_PRO}:green:player-4/brightness": "0",
            f"{INST_PRO}:blue:player-5/brightness": "1",
        }

    def test_write_lightbar_slot_continua_pintando_a_cor_do_slot(
        self, tmp_path: Path
    ) -> None:
        from hefesto_dualsense4unix.core.led_control import player_slot_color

        raiz = tmp_path / "leds"
        for canal in ("red", "green", "blue", "global"):
            no = raiz / f"input99:{canal}" / "brightness"
            no.parent.mkdir(parents=True, exist_ok=True)
            no.write_text("0", encoding="ascii")

        assert leds_mod.write_lightbar_slot("input99", 2, str(raiz)) is True

        r, g, b = player_slot_color(2)
        lido = _retrato(raiz)
        assert (
            lido["input99:red/brightness"],
            lido["input99:green/brightness"],
            lido["input99:blue/brightness"],
        ) == (str(r), str(g), str(b))
        assert lido["input99:global/brightness"] == "1"

    def test_uma_linha_devolve_a_luz_no_mesmo_tick(
        self, monkeypatch: pytest.MonkeyPatch, sysfs_de_led: Path
    ) -> None:
        monkeypatch.setattr(ei_mod, "EXTERNAL_PLAYER_LED_ENABLED", True)
        sync = _sync(monkeypatch, _mesa_g15())

        sync.tick(now=0.0)

        assert _retrato(sysfs_de_led) == {
            f"{INST_PRO}:green:player-1/brightness": "1",
            f"{INST_PRO}:green:player-2/brightness": "0",
            f"{INST_PRO}:green:player-3/brightness": "0",
            f"{INST_PRO}:green:player-4/brightness": "0",
            f"{INST_PRO}:blue:player-5/brightness": "0",
        }


A_LUZ_DO_SENTADO_SEGUE_O_NUMERO = "D-2112-A-LUZ-DO-CONTROLE-DE-FORA-SENTADO-SEGUE-O-NUMERO"


DS_DA_LUZ = "aa:bb:cc:00:00:31"


DS_QUE_CHEGA = "aa:bb:cc:00:00:32"


AUTORIDADES = ["daemon", "unknown", "game"]


BARRAMENTOS = ["usb", "bluetooth"]


def _mesa_da_luz(
    monkeypatch: pytest.MonkeyPatch, autoridade: str, barramento: str, *, sentados: bool = True
) -> tuple[ExternalLedSync, ControllerIdentityRegistry, list[dict[str, Any]]]:
    ds = ControllerIdentityRegistry()
    ext = ExternalIdentityRegistry()
    ds.set_external_reserve_provider(lambda: set(ext.snapshot().values()))
    na_mesa = [
        {**_entry(MAC_8BITDO, "/dev/hidraw2", "/dev/input/event262"), "bus": barramento},
        {**_entry(MAC_PRO, "/dev/hidraw7", "/dev/input/event261"), "bus": barramento},
    ]
    monkeypatch.setattr(er_mod, "discover_external_gamepads", lambda: [dict(e) for e in na_mesa])
    daemon = SimpleNamespace(identity_registry=ds, display_authority=autoridade)
    gerente = CoopManager(daemon)  # type: ignore[arg-type]
    daemon._coop_manager = gerente
    if sentados:
        for indice, entrada in enumerate(na_mesa, start=2):
            chave = norm_mac(entrada["uniq"]) or ""
            gerente._players[chave] = _SecondaryPlayer(
                identity=chave, evdev_path=entrada["evdev_path"], reader=cast(Any, None),
                player_index=indice, vpad=cast(Any, object()), externo=True)
    sync = ExternalLedSync(daemon, ext)
    ds.sync_connected([DS_DA_LUZ])
    ds.slot_for(DS_DA_LUZ)
    return sync, ds, na_mesa


def _o_pro_vai_ao_2(sync: ExternalLedSync, ds: ControllerIdentityRegistry, autoridade: str) -> None:
    if autoridade == "game":
        sync._registry.compact({norm_mac(MAC_PRO) or "": 2, norm_mac(MAC_8BITDO) or "": 3})
        return
    ds.sync_connected([DS_DA_LUZ, DS_QUE_CHEGA])
    ds.slot_for(DS_QUE_CHEGA)


def _o_pro_no_3_com_o_vizinho_fora(
    monkeypatch: pytest.MonkeyPatch, autoridade: str, barramento: str, *, sentados: bool = True
) -> tuple[ExternalLedSync, ControllerIdentityRegistry]:
    sync, ds, na_mesa = _mesa_da_luz(monkeypatch, autoridade, barramento, sentados=sentados)
    sync.tick(now=0.0)
    na_mesa.pop(0)
    sync.tick(now=10.0)
    assert sync._registry.peek(MAC_PRO) == 3, "combinacao.slot_jogador.estabilidade"
    return sync, ds


@pytest.mark.usefixtures("_hermetico")
class TestALuzDoControleDeForaSegueONumero:
    @pytest.mark.parametrize("barramento", BARRAMENTOS)
    @pytest.mark.parametrize("autoridade", AUTORIDADES)
    def test_a_luz_do_pro_sentado_vai_ao_numero_novo(
        self, monkeypatch: pytest.MonkeyPatch, sysfs_de_led: Path, autoridade: str, barramento: str
    ) -> None:
        sync, ds = _o_pro_no_3_com_o_vizinho_fora(monkeypatch, autoridade, barramento)
        assert leds_mod.read_player_pattern(INST_PRO) == 3, "luz.led_jogador.escrita_hefesto"

        _o_pro_vai_ao_2(sync, ds, autoridade)
        sync.tick(now=10.0 + ei_mod.LED_MIN_INTERVAL_SEC)

        assert sync._registry.peek(MAC_PRO) == 2, "combinacao.slot_jogador.estabilidade"
        assert leds_mod.read_player_pattern(INST_PRO) == 2, (
            f"luz.led_jogador.escrita_hefesto: com autoridade {autoridade} no {barramento} a luz ficou "
            f"no número velho ({A_LUZ_DO_SENTADO_SEGUE_O_NUMERO})")

    @pytest.mark.parametrize("barramento", BARRAMENTOS)
    @pytest.mark.parametrize("autoridade", AUTORIDADES)
    def test_o_padrao_de_fora_so_e_repintado_com_o_daemon_na_tela(
        self, monkeypatch: pytest.MonkeyPatch, sysfs_de_led: Path, autoridade: str, barramento: str
    ) -> None:
        sync, _ = _o_pro_no_3_com_o_vizinho_fora(monkeypatch, autoridade, barramento)
        _barra_nintendo(sysfs_de_led, INST_PRO, acesos=(1,))

        sync.tick(now=10.0 + ei_mod.LED_MIN_INTERVAL_SEC)

        esperado = 3 if autoridade == "daemon" else 1
        assert leds_mod.read_player_pattern(INST_PRO) == esperado, (
            f"luz.led_jogador.escrita_hefesto: com {autoridade} o padrão de fora devia dar {esperado}")

    @pytest.mark.parametrize("autoridade", AUTORIDADES)
    def test_o_pro_nativo_segue_calado_quando_o_numero_muda(
        self, monkeypatch: pytest.MonkeyPatch, sysfs_de_led: Path, autoridade: str
    ) -> None:
        espiao = _LoggerEspiao()
        monkeypatch.setattr(ei_mod, "logger", espiao)
        antes = _retrato(sysfs_de_led)
        sync, ds = _o_pro_no_3_com_o_vizinho_fora(monkeypatch, autoridade, "bluetooth", sentados=False)

        _o_pro_vai_ao_2(sync, ds, autoridade)
        sync.tick(now=10.0 + ei_mod.LED_MIN_INTERVAL_SEC)

        assert sync._registry.peek(MAC_PRO) == 2
        assert _retrato(sysfs_de_led) == antes, "luz.led_jogador.escrita_hefesto: o nativo foi escrito"
        assert [ev for ev, _ in espiao.eventos if ev == "external_led_written"] == []


_A = "aabbcc000001"


_B = "aabbcc000002"


_C = "aabbcc000003"


_D = "aabbcc000004"


class _LockFalso:
    def __enter__(self) -> None:
        return None

    def __exit__(self, *_: Any) -> None:
        return None


def _handle_g16() -> Any:
    from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger

    h = _PinnedPyDualSense.__new__(_PinnedPyDualSense)
    h.audio = DSAudio()
    h.light = DSLight()
    h.triggerL = DSTrigger()
    h.triggerR = DSTrigger()
    h.leftMotor = 0
    h.rightMotor = 0
    h._suppress_leds = False
    h._volumes_audio = [None, None, None, None]
    h._preamp_audio = None
    h._mic_mute_desejado = None
    h._mic_led_desejado = None
    h._raw_trigger_left = None
    h._raw_trigger_right = None
    return h


@pytest.fixture()
def mesa_de_quatro() -> Any:
    from hefesto_dualsense4unix.core.backend_pydualsense import _DesiredOutput

    ctrl = PyDualSenseController.__new__(PyDualSenseController)
    ctrl._handles = {mac: _handle_g16() for mac in (_A, _B, _C, _D)}
    ctrl._io_lock = _LockFalso()
    ctrl._primary_key = _A
    ctrl._output_target_key = None
    ctrl._desired_default = _DesiredOutput()
    ctrl._desired_by_uniq = {mac: _DesiredOutput(mic_led=False) for mac in (_A, _B, _C, _D)}
    ctrl._desired_owner_by_uniq = {}
    ctrl._game_output_by_uniq = {}
    return ctrl


def test_o_led_com_uniq_escreve_so_no_handle_daquele_controle(mesa_de_quatro: Any) -> None:
    mesa_de_quatro.set_mic_led(True, uniq=_B)

    for mac, handle in mesa_de_quatro._handles.items():
        comum = handle._build_common(rumble_asserted=False)
        se_esperava = mac == _B
        assert bool(
            comum[1] & rep.VALID_FLAG1_MIC_MUTE_LED_CONTROL_ENABLE
        ) is se_esperava, f"o controle {mac} não devia ter mudado"
        assert comum[8] == (1 if se_esperava else 0)


def test_o_led_com_uniq_nao_apaga_o_estado_dos_outros_tres(mesa_de_quatro: Any) -> None:
    mesa_de_quatro.set_mic_led(True, uniq=_B)

    assert mesa_de_quatro._desired_by_uniq[_B].mic_led is True
    for mac in (_A, _C, _D):
        override = mesa_de_quatro._desired_by_uniq.get(mac)
        assert override is not None, f"o override de {mac} sumiu inteiro"
        assert (
            override.mic_led is False
        ), f"o override de {mac} foi zerado por uma escrita que não era dele"


def test_o_led_sem_uniq_continua_valendo_para_o_alvo(mesa_de_quatro: Any) -> None:
    mesa_de_quatro.set_mic_led(True)
    for handle in mesa_de_quatro._handles.values():
        comum = handle._build_common(rumble_asserted=False)
        assert comum[1] & rep.VALID_FLAG1_MIC_MUTE_LED_CONTROL_ENABLE
        assert comum[8] == 1


def test_apply_output_defaults_com_mic_led_acende_o_byte(mesa_de_quatro: Any) -> None:
    from hefesto_dualsense4unix.core.controller import OutputSpec

    mesa_de_quatro._reassert_task = None
    mesa_de_quatro.apply_output_defaults(OutputSpec(mic_led=True))

    for handle in mesa_de_quatro._handles.values():
        comum = handle._build_common(rumble_asserted=False)
        assert comum[1] & rep.VALID_FLAG1_MIC_MUTE_LED_CONTROL_ENABLE, (
            "o bit de autorização tem de sair LIGADO"
        )
        assert comum[8] == 1, "e o byte tem de sair com o valor"


def test_devolver_a_posse_limpa_o_bit_e_o_byte(mesa_de_quatro: Any) -> None:
    mesa_de_quatro.set_microphone_led(True, uniq=_A)
    comum = mesa_de_quatro._handles[_A]._build_common(rumble_asserted=False)
    assert comum[1] & rep.VALID_FLAG1_MIC_MUTE_LED_CONTROL_ENABLE

    mesa_de_quatro.set_microphone_led(None, uniq=_A)
    comum = mesa_de_quatro._handles[_A]._build_common(rumble_asserted=False)
    assert comum[1] & rep.VALID_FLAG1_MIC_MUTE_LED_CONTROL_ENABLE == 0
    assert comum[8] == 0

    outras = mesa_de_quatro._handles[_A]._build_common(rumble_asserted=False)
    assert outras[1] & rep.VALID_FLAG1_LIGHTBAR_CONTROL_ENABLE, (
        "a lightbar continua nossa — a devolução é do byte do LED do mic, só"
    )


def test_a_borda_muda_o_report_montado(mesa_de_quatro: Any) -> None:
    handle = mesa_de_quatro._handles[_A]

    mesa_de_quatro.set_mic_led(True, uniq=_A)
    primeiro = bytes(handle._build_common(rumble_asserted=False))

    mesa_de_quatro.set_mic_led(False, uniq=_A)
    segundo = bytes(handle._build_common(rumble_asserted=False))

    assert segundo != primeiro, (
        "report idêntico não é escrito — o LED ficaria com o que o kernel pôs"
    )
    assert primeiro[8] == 1
    assert segundo[8] == 0


sys.path.insert(0, str(RAIZ / "src"))


sys.path.insert(0, str(RAIZ / "src" / "hefesto_dualsense4unix" / "interface"))


PERFIL = "Régua do estilo"


DO_USUARIO = {"mode": "Rigid", "params": [2, 200]}


def _blocos(ajustes: Any) -> dict[bytes, set[str]]:
    por_bloco: dict[bytes, set[str]] = defaultdict(set)
    for imersao, modo, _o_estilo, aj in ajustes:
        spec = get_spec(modo)
        assert spec is not None, modo
        pos = preset_to_positional_params(spec, aj)
        por_bloco[bloco_do_efeito(build_from_name(modo, list(pos)))].add(imersao.chave)
    return por_bloco


def _repetidas(ajustes: Any) -> list[str]:
    vazio = bloco_do_efeito(off())
    fora = []
    for bloco, chaves in _blocos(ajustes).items():
        if bloco == vazio:
            fora.append(f"{sorted(chaves)} manda o Off ({bloco.hex()})")
        elif len(chaves) > 1:
            fora.append(f"{sorted(chaves)} mandam o mesmo bloco ({bloco.hex()})")
    return sorted(fora)


def test_nenhuma_imersao_repete_a_outra_nem_e_o_off() -> None:
    repetidas = _repetidas(imersoes.todos_os_ajustes())
    assert not repetidas, (
        "efeito que não é diferente sai da lista: ponha a chave dele no IGUAL_A, apontando para o "
        "mais próximo\n  " + "\n  ".join(repetidas))


def test_a_regua_aponta_o_par_quando_duas_imersoes_tem_os_mesmos_ajustes() -> None:
    itens = list(imersoes.todos_os_ajustes())
    primeiro, outro = itens[0], next(i for i in itens if i[0].chave != itens[0][0].chave)
    copia = (outro[0], primeiro[1], primeiro[2], primeiro[3])
    repetidas = _repetidas([*itens, copia])
    assert any(primeiro[0].chave in r and outro[0].chave in r for r in repetidas), repetidas


def test_o_que_saiu_da_lista_aponta_para_quem_ficou() -> None:
    for saiu, ficou in imersoes.IGUAL_A.items():
        assert saiu in imersoes.POR_CHAVE and ficou in imersoes.POR_CHAVE, (saiu, ficou)
        assert ficou not in imersoes.IGUAL_A, f"{ficou!r} também saiu da lista"


CORES_G17 = ((255, 0, 0), (0, 0, 255))


O_DADO_E_A_SEMENTE = frozenset({"estrelas"})


def _com_o_dado(k: int) -> Any:
    t = k / 30
    return luz_g17.Entrada(
        apertos={"cross": k // 20, "dpad_up": k // 33},
        gravidade=(math.sin(t), 0.2, math.cos(t)),
        dedo=((k % 50) / 50, (k % 37) / 37) if k % 60 < 45 else None,
        som=(abs(math.sin(t * 3)), (k % 40) / 40),
        carga=(100 - k // 3, "descarregando" if k < 100 else "carregando"),
        calor=(k % 200) / 200)


def _sequencia(base: str, entrada: Any, semente: int = 7) -> tuple[Any, ...]:
    from hefesto_dualsense4unix.profiles.schema import EfeitoDaLuz

    estado = luz_g17.estado_da_mao(EfeitoDaLuz(base, CORES_G17, 5), semente=semente)
    assert estado is not None, f"a base {base!r} de dado vivo não tem estado"
    quadros = []
    for k in range(200):
        agora = k / 30
        q = (estado.quadro(entrada(k), agora) if hasattr(estado, "quadro")
             else estado.andar(entrada(k), agora))
        quadros.append((q.cor, q.luzinhas) if isinstance(q, luz_g17.Quadro) else (q, None))
    return tuple(quadros)


@pytest.fixture(scope="module")
def sequencias() -> dict[str, tuple[Any, ...]]:
    return {b: _sequencia(b, _com_o_dado) for b in sorted(luz_g17.BASES_DE_DADO_VIVO)}


def test_cada_luz_de_dado_vivo_muda_com_o_dado_e_nao_e_a_parada(
        sequencias: dict[str, tuple[Any, ...]]) -> None:
    for base, seq in sequencias.items():
        assert len(set(seq)) > 1, f"a luz {base!r} fica num quadro só com o dado mudando"
        sem_o_dado = (_sequencia(base, _com_o_dado, semente=8) if base in O_DADO_E_A_SEMENTE
                      else _sequencia(base, lambda _k: luz_g17.Entrada()))
        assert seq != sem_o_dado, f"a luz {base!r} não muda com o dado"


def test_nenhuma_luz_de_dado_vivo_repete_a_outra(sequencias: dict[str, tuple[Any, ...]]) -> None:
    bases = list(sequencias)
    iguais = [(a, b) for i, a in enumerate(bases) for b in bases[i + 1:]
              if sequencias[a] == sequencias[b]]
    assert not iguais, f"bases de luz que dão a mesma sequência: {iguais}"


def _grupos(lista: str) -> dict[str, set[str]]:
    from pacotes.a03_gatilhos import SEUS_EFEITOS

    return {g: set(re.findall(r'<option value="([^"]+)"', dentro))
            for g, dentro in re.findall(r'<optgroup label="([^"]+)">(.*?)</optgroup>', lista, re.S)
            if g != SEUS_EFEITOS}


def test_todo_efeito_da_lista_esta_no_grupo_do_rotulo_dele() -> None:
    from pacotes.a03_gatilhos import html_das_opcoes_de_imersao

    for grupo, chaves in _grupos(html_das_opcoes_de_imersao()).items():
        for chave in chaves:
            assert imersoes.familia_da_pagina(imersoes.POR_CHAVE[chave]) == grupo, (chave, grupo)


class _Ponte:
    def __init__(self) -> None:
        self.enviados: list[tuple[str, str, list[int]]] = []
        self.chamadas: list[str] = []

    def _ok(self) -> tuple[bool, str, dict[str, Any]]:
        return True, "", {"status": "ok", "aplicado_em": [UNIQ], "guardado_em": []}

    def trigger_set_detalhado(self, lado: str, modo: str, params: list[int],
                              uniq: str = "") -> Any:
        self.enviados.append((lado, modo, list(params)))
        return self._ok()

    def trigger_reset_detalhado(self, lado: str, uniq: str = "") -> Any:
        self.enviados.append((lado, "Off", []))
        return self._ok()

    def chamar(self, metodo: str, **_: Any) -> bool:
        self.chamadas.append(metodo)
        return True


@pytest.fixture
def a03() -> Iterator[Any]:
    import pacotes  # noqa: F401
    from pacotes import a03_gatilhos

    a03_gatilhos.esquecer_o_rascunho()
    yield a03_gatilhos
    a03_gatilhos.esquecer_o_rascunho()


@pytest.fixture
def disco(monkeypatch: pytest.MonkeyPatch, a03: Any) -> tuple[dict[str, Any], list[Any]]:
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.profiles.schema import Profile

    prof = Profile.model_validate({
        "name": PERFIL, "match": {"type": "any"}, "estilo": "fps",
        "triggers": {d: a03._receita_do_lado("fps", d) for d in ("left", "right")},
        "controllers": {CHAVE: {"triggers": {"left": DO_USUARIO, "right": DO_USUARIO}}},
    })
    estado = {PERFIL: prof}
    gravados: list[Any] = []

    def _grava(novo: Any, **_: Any) -> None:
        gravados.append(novo)
        estado[novo.name] = novo

    monkeypatch.setattr(loader, "load_profile", lambda n: estado[n], raising=False)
    monkeypatch.setattr(loader, "save_profile", _grava, raising=False)
    monkeypatch.setattr(a03.perfil, "ativo",
                        lambda *_a, **_k: loader._payload_do_perfil(estado[PERFIL]))
    monkeypatch.setattr(a03.perfil, "ativo_que_vale",
                        lambda *_a, **_k: loader._payload_do_perfil(estado[PERFIL]))
    return estado, gravados


def _ctx_g17() -> Any:
    from pacotes import Contexto

    dele = {"uniq": UNIQ, "player": 1, "transport": "usb", "is_primary": True}
    mesa = [{"pref": "p1", "jogador": 1, "uniq": UNIQ, "nome": "Régua", "via": "USB",
             "cor": "starlight-blue", "mascara": "DualSense"}]
    return Contexto(state={"active_profile": PERFIL}, mesa=mesa, conectados=[dele], estados={})


def _clicar(valor: str, lado: str, ponte: _Ponte) -> Any:
    from pacotes import gesto_da_pagina

    gesto = gesto_da_pagina("03-gatilhos.html", "imersao")
    assert gesto is not None
    return gesto(_ctx_g17(), {"uniq": UNIQ, "lado": lado, "valor": valor}, ponte)


def _pintado(a03: Any, sig: str) -> str:
    return str(a03.pacote(_ctx_g17())["colunas"][UNIQ][f"{a03.CAMPO_DA_IMERSAO}-{sig}"])


def test_do_estilo_manda_a_receita_e_apaga_a_escolha_daquele_lado(a03: Any, disco: Any) -> None:
    estado, gravados = disco
    ponte = _Ponte()
    _clicar(a03.DO_ESTILO, "e", ponte)

    receita = a03._receita_do_lado("fps", "left")
    assert ponte.enviados == [("left", receita["mode"], receita["params"])], (
        f"o gatilho não recebeu a receita do estilo: {ponte.enviados}")
    assert len(gravados) == 1, "a escolha do controle não saiu do perfil"
    seus = estado[PERFIL].controllers[CHAVE].triggers
    assert "left" not in seus.model_fields_set, "o L2 daquele controle continua escolhido"
    assert seus.right.mode == DO_USUARIO["mode"], "o «Do estilo» do L2 apagou o R2"
    assert a03._do_rascunho(UNIQ, "left") is None, "a sessão segura o efeito de antes"


def test_os_dois_lados_no_estilo_tiram_o_gatilho_do_controle(a03: Any, disco: Any) -> None:
    estado, _ = disco
    _clicar(a03.DO_ESTILO, "e", _Ponte())
    _clicar(a03.DO_ESTILO, "d", _Ponte())
    assert CHAVE not in (estado[PERFIL].controllers or {}), (
        "o controle sem nada escrito continua no perfil")


def test_o_pacote_pinta_do_estilo_so_no_lado_sem_escolha(a03: Any, disco: Any) -> None:
    assert _pintado(a03, "e") != a03.DO_ESTILO, "o L2 escolhido pintou «Do estilo»"
    _clicar(a03.DO_ESTILO, "e", _Ponte())
    assert _pintado(a03, "e") == a03.DO_ESTILO
    assert _pintado(a03, "d") != a03.DO_ESTILO
    _clicar(imersoes.IMERSOES[0].chave, "e", _Ponte())
    assert _pintado(a03, "e") == imersoes.IMERSOES[0].chave


def test_sem_estilo_e_no_automatico_o_lado_nao_pinta_do_estilo(a03: Any) -> None:
    assert not a03._a_escolha_e_do_estilo({"triggers": {}}, UNIQ, "left")
    assert not a03._a_escolha_e_do_estilo(
        {"estilo": "fps", "triggers": {"modo": MODO_AUTOMATICO}}, UNIQ, "left")
    assert a03._a_escolha_e_do_estilo({"estilo": "fps", "triggers": {}}, UNIQ, "left")


def test_do_estilo_respeita_o_modo_automatico(a03: Any, disco: Any) -> None:
    estado, gravados = disco
    estado[PERFIL] = estado[PERFIL].model_copy(update={
        "triggers": estado[PERFIL].triggers.model_copy(update={"modo": MODO_AUTOMATICO})})
    ponte = _Ponte()
    with pytest.raises(RuntimeError):
        _clicar(a03.DO_ESTILO, "e", ponte)
    assert ponte.enviados == [] and gravados == []


_USB_L2, _USB_R2 = 43, 42


_BT_L2, _BT_R2 = 44, 43


def _usb(l2: int = 0, r2: int = 0, *, baixo_l2: int = 0, baixo_r2: int = 0) -> bytes:
    raw = bytearray(64)
    raw[0] = 0x01
    raw[_USB_L2] = (l2 << 4) | baixo_l2
    raw[_USB_R2] = (r2 << 4) | baixo_r2
    return bytes(raw)


def _bt(
    l2: int = 0,
    r2: int = 0,
    *,
    baixo_l2: int = 0,
    baixo_r2: int = 0,
    corrompido: bool = False,
    audio: bool = False,
) -> bytes:
    raw = bytearray(INPUT_REPORT_BT_SIZE)
    raw[0] = 0x31
    raw[1] = 0x02 if audio else 0x01
    raw[_BT_L2] = (l2 << 4) | baixo_l2
    raw[_BT_R2] = (r2 << 4) | baixo_r2
    raw[-4:] = bt_crc32(raw[:-4], seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    if corrompido:
        raw[_BT_R2] ^= 0xF0
    return bytes(raw)


class _RelogioG18:
    def __init__(self) -> None:
        self.t = 100.0

    def __call__(self) -> float:
        return self.t


class _Vpad:
    def set_motion_streaming(self, _ligado: bool) -> None:
        return None

    def forward_motion(self, _janela: bytes) -> None:
        return None


def _leitor() -> tuple[PhysicalReportReader, _RelogioG18, list[tuple[str, int, int, float]]]:
    relogio = _RelogioG18()
    leitor = PhysicalReportReader(
        path_provider=lambda: None, vpad=_Vpad(), time_fn=relogio, jogo_aberto=lambda: True
    )
    eventos: list[tuple[str, int, int, float]] = []
    leitor.ouvir_gatilho(lambda *a: eventos.append(a))
    return leitor, relogio, eventos


def _como_o_laco(leitor: PhysicalReportReader, report: bytes) -> None:
    base = prr._struct_base(report)
    if base is not None:
        leitor._observe_gatilho(report, base)


@pytest.mark.parametrize("monta", [_usb, _bt], ids=["cabo", "radio"])
def test_o_extrator_le_o_nibble_alto_de_cada_lado(
    monta: Callable[..., bytes],
) -> None:
    assert extract_estado_do_gatilho(monta(l2=1, r2=2)) == (1, 2)
    assert extract_estado_do_gatilho(monta(l2=2, r2=0)) == (2, 0)
    assert extract_estado_do_gatilho(monta()) == (0, 0)


@pytest.mark.parametrize("monta", [_usb, _bt], ids=["cabo", "radio"])
def test_o_nibble_baixo_nao_entra_na_conta(monta: Callable[..., bytes]) -> None:
    assert extract_estado_do_gatilho(monta(l2=0, r2=1, baixo_l2=0xF, baixo_r2=0x7)) == (
        0,
        1,
    )


def test_o_lado_esquerdo_e_o_direito_nao_se_trocam() -> None:
    assert extract_estado_do_gatilho(_usb(l2=2, r2=0)) == (2, 0)
    assert extract_estado_do_gatilho(_bt(l2=0, r2=2)) == (0, 2)
    assert prr.TRIGGER_R2_STATUS_OFFSET + 1 == prr.TRIGGER_L2_STATUS_OFFSET


def test_cabo_e_radio_apontam_para_o_mesmo_campo_do_struct() -> None:
    assert _USB_R2 == 1 + prr.TRIGGER_R2_STATUS_OFFSET
    assert _BT_R2 == 2 + prr.TRIGGER_R2_STATUS_OFFSET
    assert _USB_L2 == 1 + prr.TRIGGER_L2_STATUS_OFFSET
    assert _BT_L2 == 2 + prr.TRIGGER_L2_STATUS_OFFSET


def test_radio_com_crc_corrompido_nao_vira_estado() -> None:
    assert extract_estado_do_gatilho(_bt(r2=2, corrompido=True)) is None


def test_radio_com_audio_nao_vira_estado() -> None:
    assert extract_estado_do_gatilho(_bt(r2=2, audio=True)) is None


def test_report_curto_ou_de_outro_id_da_none() -> None:
    assert extract_estado_do_gatilho(b"") is None
    assert extract_estado_do_gatilho(_usb()[:40]) is None
    assert extract_estado_do_gatilho(bytes([0x05]) + bytes(63)) is None


@pytest.mark.parametrize("monta", [_usb, _bt], ids=["cabo", "radio"])
def test_a_arma_que_dispara_conta_uma_vez_e_diz_quando(
    monta: Callable[..., bytes],
) -> None:
    leitor, relogio, eventos = _leitor()
    _como_o_laco(leitor, monta(r2=0))
    assert leitor.estado_do_gatilho == (0, 0)
    assert leitor.disparos_do_gatilho == {"L2": 0, "R2": 0}

    relogio.t = 101.0
    _como_o_laco(leitor, monta(r2=1))
    relogio.t = 101.5
    for _ in range(5):
        _como_o_laco(leitor, monta(r2=2))

    assert leitor.estado_do_gatilho == (0, 2)
    assert leitor.disparos_do_gatilho == {"L2": 0, "R2": 1}
    assert leitor.disparou_em == {"R2": 101.5}
    assert leitor.gatilho_desde == 101.5
    assert eventos == [("R2", 0, 1, 101.0), ("R2", 1, 2, 101.5)]


def test_o_dedo_volta_e_a_arma_dispara_de_novo() -> None:
    leitor, relogio, _eventos = _leitor()
    for t, r2 in ((1.0, 0), (2.0, 1), (3.0, 2), (4.0, 0), (5.0, 1), (6.0, 2)):
        relogio.t = t
        _como_o_laco(leitor, _usb(r2=r2))
    assert leitor.disparos_do_gatilho["R2"] == 2
    assert leitor.disparou_em["R2"] == 6.0


def test_cada_gatilho_conta_o_seu() -> None:
    leitor, relogio, _eventos = _leitor()
    _como_o_laco(leitor, _usb(l2=0, r2=0))
    relogio.t = 101.0
    _como_o_laco(leitor, _usb(l2=2, r2=0))
    relogio.t = 102.0
    _como_o_laco(leitor, _usb(l2=2, r2=2))
    assert leitor.disparos_do_gatilho == {"L2": 1, "R2": 1}
    assert leitor.disparou_em == {"L2": 101.0, "R2": 102.0}


def test_o_primeiro_relatorio_nao_e_um_disparo() -> None:
    leitor, _relogio, eventos = _leitor()
    _como_o_laco(leitor, _usb(r2=TRIGGER_ESTADO_DISPAROU))
    assert leitor.disparos_do_gatilho == {"L2": 0, "R2": 0}
    assert eventos == []
    assert leitor.estado_do_gatilho == (0, 2)


def test_relatorio_corrompido_nao_move_o_estado() -> None:
    leitor, _relogio, _eventos = _leitor()
    _como_o_laco(leitor, _bt(r2=1))
    _como_o_laco(leitor, _bt(r2=2, corrompido=True))
    assert leitor.estado_do_gatilho == (0, 1)
    assert leitor.disparos_do_gatilho["R2"] == 0


def test_perder_o_controle_esquece_o_estado_e_guarda_a_conta() -> None:
    leitor, relogio, _eventos = _leitor()
    _como_o_laco(leitor, _usb(r2=1))
    relogio.t = 101.0
    _como_o_laco(leitor, _usb(r2=2))
    leitor._reset_gatilho()
    assert leitor.estado_do_gatilho is None
    assert leitor.disparos_do_gatilho["R2"] == 1
    _como_o_laco(leitor, _usb(r2=2))
    assert leitor.disparos_do_gatilho["R2"] == 1


def test_ouvinte_que_quebra_nao_derruba_o_leitor() -> None:
    leitor, _relogio, _eventos = _leitor()

    def _quebra(*_a: object) -> None:
        raise RuntimeError("ouvinte ruim")

    leitor.ouvir_gatilho(_quebra)
    _como_o_laco(leitor, _usb(r2=0))
    _como_o_laco(leitor, _usb(r2=2))
    assert leitor.disparos_do_gatilho["R2"] == 1


def test_o_dado_e_so_de_leitura() -> None:
    tocados: list[str] = []

    class _VpadQueDenuncia:
        def __getattr__(self, nome: str) -> object:
            tocados.append(nome)
            return lambda *_a, **_k: None

    leitor = PhysicalReportReader(
        path_provider=lambda: None,
        vpad=_VpadQueDenuncia(),
        time_fn=_RelogioG18(),
        jogo_aberto=lambda: True,
    )
    for r2 in (0, 1, 2, 0):
        _como_o_laco(leitor, _usb(r2=r2))
    assert tocados == []


def _esperar_g18(cond: Callable[[], bool], limite_s: float = 3.0) -> bool:
    fim = time.monotonic() + limite_s
    while time.monotonic() < fim:
        if cond():
            return True
        time.sleep(0.01)
    return cond()


def _esperar_o_estado(leitor: PhysicalReportReader, esperado: tuple[int, int]) -> bool:
    return _esperar_g18(lambda: leitor.estado_do_gatilho == esperado)


@pytest.mark.parametrize("monta", [_usb, _bt], ids=["cabo", "radio"])
def test_pelo_laco_da_thread_o_disparo_chega_ao_ouvinte(
    monkeypatch: pytest.MonkeyPatch, monta: Callable[..., bytes]
) -> None:
    lido, escrita = os.pipe()
    monkeypatch.setattr(prr.os, "open", lambda *_a: os.dup(lido))
    leitor = PhysicalReportReader(
        path_provider=lambda: "/dev/hidraw-fake", vpad=_Vpad(), jogo_aberto=lambda: True
    )
    eventos: list[tuple[str, int, int, float]] = []
    trava = threading.Lock()

    def _ouve(*a: object) -> None:
        with trava:
            eventos.append(a)  # type: ignore[arg-type]

    leitor.ouvir_gatilho(_ouve)
    try:
        assert leitor.start() is True
        for r2 in (0, 1, 2):
            os.write(escrita, monta(r2=r2))
            assert _esperar_o_estado(leitor, (0, r2))
        assert leitor.disparos_do_gatilho["R2"] == 1
        assert [(e[0], e[1], e[2]) for e in eventos] == [("R2", 0, 1), ("R2", 1, 2)]
    finally:
        leitor.stop()
        os.close(escrita)
        os.close(lido)


P1_G19 = "aabbcc000011"


P2_G19 = "aabbcc000022"


P3_G19 = "aabbcc000033"


P4_G19 = "aabbcc000044"


PRAZO_S_G19 = 30.0


TIQUES = 30


AVISO = "coop_player_led_indisponivel"


class _LeitorG19:
    def __init__(self, device_path: Any = None, target_uniq: str | None = None) -> None:
        self.device_path = device_path
        self.grab_state = "off"
        self.snap = SimpleNamespace(
            lx=128, ly=128, rx=128, ry=128, l2_raw=0, r2_raw=0,
            buttons_pressed=frozenset(), apertos={},
        )

    def start(self) -> bool:
        return True

    def set_grab(self, grab: bool) -> bool:
        self.grab_state = "held" if grab else "off"
        return True

    def stop(self) -> None:
        pass

    def request_reopen(self, reason: str = "") -> None:
        pass

    def snapshot(self) -> Any:
        return self.snap


class _VpadG19:
    def __init__(self) -> None:
        self.flavor = ""

    @classmethod
    def for_flavor(cls, flavor: str, *, rumble_sink: Any = None) -> _VpadG19:
        inst = cls()
        inst.flavor = flavor
        return inst

    def start(self) -> bool:
        return True

    def stop(self) -> None:
        pass

    def forward_analog(self, **kw: int) -> None:
        pass

    def forward_buttons(self, pressed: frozenset[str]) -> None:
        pass


class _NoG19:
    def __init__(self, escritas: list[tuple[str, tuple[bool, ...]]], mac: str) -> None:
        self.escritas = escritas
        self.mac = mac

    def set_players(self, bits: tuple[bool, bool, bool, bool, bool]) -> bool:
        self.escritas.append((self.mac, tuple(bits)))
        return True


class _Registro:
    def __init__(self, relogio: list[float], macs: list[str]) -> None:
        self.relogio = relogio
        self.slots = {mac: i + 1 for i, mac in enumerate(macs)}
        self.ligados: set[str] = set(self.slots)
        self.saiu_em: dict[str, float] = {}

    def slot_for(self, uniq: str, assign: bool = True) -> int | None:
        return self.slots.get(uniq)

    def o_lugar_espera(self, uniq: str | None) -> bool:
        if uniq in self.ligados:
            return True
        saiu = self.saiu_em.get(uniq or "")
        return saiu is not None and self.relogio[0] - saiu < PRAZO_S_G19


class _MesaG19:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, nos: dict[str, str]) -> None:
        self.nos = dict(nos)
        self.leds = set(nos)
        self.escritas: list[tuple[str, tuple[bool, ...]]] = []
        self.mudou = [True]
        self.relogio = [0.0]
        self.registro = _Registro(self.relogio, list(nos))
        self.em_troca: set[str] = set()
        controller = SimpleNamespace(
            _evdev=SimpleNamespace(_device_path=Path(nos[P1_G19])),
            primary_uniq=P1_G19,
            _desired=SimpleNamespace(player_leds=None),
            set_player_leds=lambda bits: None,
            force_rumble_stop=lambda uniq: None,
            em_troca_de_transporte=lambda uniq: uniq in self.em_troca,
        )
        self.daemon = SimpleNamespace(
            config=SimpleNamespace(coop_enabled=True, gamepad_flavor="dualsense"),
            _gamepad_device=object(),
            controller=controller,
            _coop_manager=None,
            identity_registry=self.registro,
            display_authority="game",
        )

        def poll(_self: Any) -> bool:
            mudou, self.mudou[0] = self.mudou[0], False
            return mudou

        monkeypatch.setattr("hefesto_dualsense4unix.core.evdev_reader.InputDirWatch.poll", poll)
        monkeypatch.setattr("hefesto_dualsense4unix.core.evdev_reader.EvdevReader", _LeitorG19)
        monkeypatch.setattr(
            "hefesto_dualsense4unix.integrations.uinput_gamepad.UinputGamepad", _VpadG19
        )
        monkeypatch.setattr(
            "hefesto_dualsense4unix.core.evdev_reader.discover_dualsense_evdevs",
            lambda: {mac: Path(p) for mac, p in self.nos.items()},
        )
        monkeypatch.setattr(
            "hefesto_dualsense4unix.core.sysfs_leds.discover",
            lambda: {mac: _NoG19(self.escritas, mac) for mac in self.leds},
        )
        self.mgr = CoopManager(self.daemon)
        self.mgr.sync()

    def sai(self, *macs: str) -> None:
        for mac in macs:
            self.nos.pop(mac)
            self.leds.discard(mac)
            self.registro.ligados.discard(mac)
            self.registro.saiu_em[mac] = self.relogio[0]
        self.mudou[0] = True
        self.mgr.sync()

    def volta(self, mac: str, no: str) -> None:
        self.nos[mac] = no
        self.leds.add(mac)
        self.registro.ligados.add(mac)
        self.registro.saiu_em.pop(mac, None)
        self.mudou[0] = True
        self.mgr.sync()

    def tiques(self, n: int) -> None:
        for _ in range(n):
            self.relogio[0] += 0.5
            self.mgr.sync()


def _avisos(registros: list[MutableMapping[str, Any]]) -> list[str]:
    return [str(r.get("identity")) for r in registros if r.get("event") == AVISO]


QUATRO_G19 = {P1_G19: "/dev/input/event5", P2_G19: "/dev/input/event7",
          P3_G19: "/dev/input/event9", P4_G19: "/dev/input/event11"}


MATRIZ = [
    ("p1-usb,p2-bt,p3-usb,p4-bt", QUATRO_G19, (P2_G19,)),
    ("tres-adaptadores-e-um-no-cabo", QUATRO_G19, (P4_G19,)),
    ("todos-no-cabo", QUATRO_G19, (P3_G19,)),
    ("todos-no-bt", QUATRO_G19, (P2_G19, P3_G19)),
    ("dois-na-mesa", {P1_G19: QUATRO_G19[P1_G19], P2_G19: QUATRO_G19[P2_G19]}, (P2_G19,)),
]


@pytest.mark.parametrize(("mesa", "nos", "esperam"), MATRIZ, ids=[m[0] for m in MATRIZ])
def test_quem_espera_trinta_tiques_nao_repete_o_aviso_do_led(
    monkeypatch: pytest.MonkeyPatch, mesa: str, nos: dict[str, str], esperam: tuple[str, ...]
) -> None:
    m = _MesaG19(monkeypatch, nos)
    assert all(m.mgr._players[mac].vpad is not None for mac in esperam), mesa
    assert {mac for mac, _ in m.escritas} >= set(esperam), "a mesa nasceu sem LED"
    m.escritas.clear()
    with structlog.testing.capture_logs() as registros:
        m.sai(*esperam)
        m.tiques(TIQUES)
    assert all(m.mgr._players[mac].a_espera for mac in esperam), mesa
    avisos = _avisos(registros)
    for mac in esperam:
        assert avisos.count(mac) == 0, (
            f"{mesa}: {avisos.count(mac)} avisos de LED de {mac} em {TIQUES} tiques de espera; "
            f"o lugar que espera não tem lâmpada a acender, e a espera já se diz no diário"
        )
    assert not [mac for mac, _ in m.escritas if mac in esperam], (
        f"{mesa}: o lugar que espera recebeu escrita de LED sem ter lâmpada")


def test_quem_volta_ao_lugar_acende_o_numero_dele(monkeypatch: pytest.MonkeyPatch) -> None:
    m = _MesaG19(monkeypatch, QUATRO_G19)
    m.sai(P2_G19)
    m.tiques(10)
    m.escritas.clear()
    with structlog.testing.capture_logs() as registros:
        m.volta(P2_G19, "/dev/input/event40")
    assert not m.mgr._players[P2_G19].a_espera
    numero = m.mgr.numeros_de_jogador()[P2_G19]
    assert (P2_G19, tuple(player_led_pattern(numero))) in m.escritas, m.escritas
    assert not _avisos(registros)


def test_na_troca_de_transporte_o_aviso_sai_uma_vez(monkeypatch: pytest.MonkeyPatch) -> None:
    m = _MesaG19(monkeypatch, QUATRO_G19)
    m.em_troca.add(P2_G19)
    with structlog.testing.capture_logs() as registros:
        m.nos.pop(P2_G19)
        m.leds.discard(P2_G19)
        m.mudou[0] = True
        m.mgr.sync()
        m.tiques(TIQUES)
    assert _avisos(registros).count(P2_G19) == 1, _avisos(registros)
    with structlog.testing.capture_logs() as registros:
        m.nos[P2_G19] = "/dev/input/event50"
        m.leds.add(P2_G19)
        m.mudou[0] = True
        m.mgr.sync()
        m.em_troca.discard(P2_G19)
        m.leds.discard(P2_G19)
        m.mudou[0] = True
        m.mgr.sync()
    assert _avisos(registros).count(P2_G19) == 1, (
        "o nó que voltou e sumiu de novo é outra borda, e o aviso tem de sair outra vez")


def _a_lampada_do_registro(m: _MesaG19) -> None:
    m.registro.numero_da_lampada = (  # type: ignore[attr-defined]
        lambda uniq, assign=True: m.registro.slots.get(uniq)
        if uniq in m.registro.ligados else None
    )


def _planos(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    from hefesto_dualsense4unix.daemon.subsystems import coop

    feitos: list[list[str]] = []
    original = coop.planejar_a_ordem

    def planejar(*args: Any, **kwargs: Any) -> tuple[list[str], bool]:
        recriar, inteira = original(*args, **kwargs)
        feitos.append(list(recriar))
        return recriar, inteira

    monkeypatch.setattr(coop, "planejar_a_ordem", planejar)
    return feitos


@pytest.mark.parametrize(("mesa", "nos", "esperam"), MATRIZ, ids=[m[0] for m in MATRIZ])
def test_a_ordem_segue_enquanto_alguem_espera_no_lugar(
    monkeypatch: pytest.MonkeyPatch, mesa: str, nos: dict[str, str], esperam: tuple[str, ...]
) -> None:
    m = _MesaG19(monkeypatch, nos)
    _a_lampada_do_registro(m)
    m.sai(*esperam)
    feitos = _planos(monkeypatch)
    m.mgr._ordenar(None)
    assert feitos == [[]], f"{mesa}: a ordem não foi planejada com quem espera ({feitos})"


def test_o_vpad_de_quem_espera_nunca_e_recriado_pela_ordem(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    m = _MesaG19(monkeypatch, QUATRO_G19)
    _a_lampada_do_registro(m)
    m.sai(P2_G19)
    vpad = m.mgr._players[P2_G19].vpad
    m.registro.slots[P4_G19] = 1
    feitos = _planos(monkeypatch)
    m.mgr._ordenar(None)
    assert feitos and all(P2_G19 not in recriar for recriar in feitos), feitos
    assert m.mgr._players[P2_G19].vpad is vpad and m.mgr._players[P2_G19].a_espera


@pytest.mark.parametrize("p3_slot", [1, 3, 4])
def test_sem_o_jogo_na_autoridade_a_ordem_nao_recria_quem_espera(
    monkeypatch: pytest.MonkeyPatch, p3_slot: int
) -> None:
    m = _MesaG19(monkeypatch, QUATRO_G19)
    _a_lampada_do_registro(m)
    m.sai(P2_G19)
    vpad = m.mgr._players[P2_G19].vpad
    m.registro.slots[P4_G19] = 1
    m.registro.slots[P3_G19] = p3_slot
    m.daemon.display_authority = "unknown"
    feitos = _planos(monkeypatch)
    m.mgr._ordenar(None)
    assert all(P2_G19 not in recriar for recriar in feitos), feitos
    assert m.mgr._players[P2_G19].vpad is vpad and m.mgr._players[P2_G19].a_espera


P1_G20 = "aa:bb:cc:00:00:01"


QUATRO_G20 = (P1_G20, "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")


_ACAO = "acao"


_GOLPE = {_ACAO, "luta", "souls", "terror", "aventura", "esportes"}


DIREITO, ESQUERDO = tv.LADO_DIREITO, tv.LADO_ESQUERDO


TIQUE_S = 1.0 / 60.0


class _MesaG20:
    def __init__(
        self,
        uniqs: tuple[str, ...] = (P1_G20,),
        *,
        estilo: str = "luta",
        cede: Callable[[str, str], bool] | None = None,
        radio_cede: Callable[[str], bool] | None = None,
    ) -> None:
        self.uniqs = uniqs
        self.escritas: list[tuple[str, str, bytes]] = []
        self.devolvidos: list[str] = []
        self.soltos_por_lado: list[tuple[str, str, bytes]] = []
        self.largados: list[str] = []
        self.dedo: dict[tuple[str, str], bool] = {}
        self.atuador = tv.AtuadorDoDedo(
            lambda u, disco, bloco: self.escritas.append((u, disco, bloco)),
            self._devolver,
            lambda u, lado: self.dedo.get((u, lado), False),
            self.largados.append,
            cede,
            lambda u, disco, bloco: self.soltos_por_lado.append((u, disco, bloco)),
            radio_cede,
            tv.armas_do_gatilho_do_perfil(
                {"estilo": estilo, "triggers": {"modo": "automatico"}}).de,
        )
        self.motor = tv.TatoVivo([self.atuador])
        self.motor.ligado = True
        self.daemon = SimpleNamespace(_tato_vivo=self.motor)
        self.estado = {u: tv.EstadoDoCanal(tv.MODO_XBOX, ha_jogo=True) for u in uniqs}
        self.receita = tv.receita_do_estilo(POR_CHAVE[estilo])
        self.t = 100.0

    def _devolver(self, uniq: str) -> bool:
        self.devolvidos.append(uniq)
        return True

    def rumble(self, fraco: int, forte: int, uniq: str = P1_G20, em: float | None = None) -> None:
        tv.anotar_o_rumble(self.daemon, uniq, fraco, forte, self.t if em is None else em)

    def tique(self, passo: float = TIQUE_S) -> int:
        self.t += passo
        return int(self.motor.tique(self.t, self.estado.get, self.receita, self.uniqs))


def test_o_degrau_e_o_par_cru_em_oito_degraus() -> None:
    assert tv.degrau_do_rumble(0, 0) == 0
    assert tv.degrau_do_rumble(7, 7) == 0
    assert tv.degrau_do_rumble(0, 200) == 7
    assert tv.degrau_do_rumble(200, 0) == 7
    assert tv.degrau_do_rumble(8, 0) == 1
    assert tv.degrau_do_rumble(255, 255) == 8


def test_rumble_200_com_o_r2_em_220_da_o_bloco_0x26_no_r2_com_o_degrau_certo() -> None:
    mesa = _MesaG20()
    mesa.motor.borda_do_dedo.ver(P1_G20, 0, 220, mesa.t)
    mesa.dedo[(P1_G20, DIREITO)] = mesa.motor.borda_do_dedo.apertado(P1_G20, DIREITO)
    mesa.rumble(0, 200)
    assert mesa.tique() == 1
    assert mesa.escritas == [(P1_G20, "right", tv.bloco_do_dedo(7))]
    bloco = mesa.escritas[0][2]
    assert bloco[0] == TriggerMode.VIBRATION == 0x26
    esperado = vibration(0, 7, tv.FREQUENCIA_DO_DEDO_HZ)
    assert bloco == bytes([esperado.mode, *esperado.forces[:6], 0, 0, esperado.forces[6], 0])


def test_o_mesmo_rumble_com_o_r2_solto_nao_escreve_nada() -> None:
    mesa = _MesaG20()
    mesa.motor.borda_do_dedo.ver(P1_G20, 0, 150, mesa.t)
    mesa.dedo[(P1_G20, DIREITO)] = mesa.motor.borda_do_dedo.apertado(P1_G20, DIREITO)
    mesa.rumble(0, 200)
    for _ in range(30):
        mesa.tique()
    assert mesa.escritas == []
    assert mesa.devolvidos == [] and mesa.soltos_por_lado == []


def test_a_rajada_de_vinte_pulsos_com_o_nivel_num_degrau_da_uma_escrita_so() -> None:
    mesa = _MesaG20()
    mesa.dedo[(P1_G20, DIREITO)] = True
    inicio = mesa.t
    pulsos = [inicio + 0.05 * i for i in range(20)]
    acontecimentos = sorted(
        [(p, 150 if i % 2 else 170) for i, p in enumerate(pulsos)]
        + [(p + 0.010, 0) for p in pulsos])
    for _ in range(60):
        proximo = mesa.t + TIQUE_S
        while acontecimentos and acontecimentos[0][0] <= proximo:
            instante, nivel = acontecimentos.pop(0)
            mesa.rumble(0, nivel, em=instante)
        mesa.tique()
    assert not acontecimentos
    assert len(mesa.escritas) == 1
    assert mesa.escritas[0][2] in (tv.bloco_do_dedo(5), tv.bloco_do_dedo(6))
    assert mesa.devolvidos == []


@pytest.mark.parametrize(("antes", "depois", "degraus"), [
    (255, 200, (8, 7)),
    (200, 250, (7, 8)),
    (40, 90, (2, 3)),
])
def test_o_nivel_que_muda_um_degrau_e_fica_chega_ao_dedo(
    antes: int, depois: int, degraus: tuple[int, int],
) -> None:
    mesa = _MesaG20()
    mesa.dedo[(P1_G20, DIREITO)] = True
    mesa.rumble(0, antes)
    mesa.tique()
    for _ in range(12):
        mesa.rumble(0, depois)
        mesa.tique()
    assert [b for _u, _d, b in mesa.escritas] == [tv.bloco_do_dedo(d) for d in degraus]


def test_a_histerese_e_meio_degrau_em_volta_do_escrito() -> None:
    assert tv.fica_no_degrau(150, 6) and tv.fica_no_degrau(170, 5)
    assert not tv.fica_no_degrau(200, 8) and not tv.fica_no_degrau(250, 7)
    assert not tv.fica_no_degrau(120, 6) and not tv.fica_no_degrau(200, 5)


def test_o_degrau_que_sobe_espera_o_ciclo_do_gatilho() -> None:
    mesa = _MesaG20()
    mesa.dedo[(P1_G20, DIREITO)] = True
    mesa.rumble(0, 40)
    mesa.tique()
    mesa.rumble(0, 255)
    mesa.tique(0.010)
    assert len(mesa.escritas) == 1
    mesa.tique(tv.CICLO_DO_GATILHO_S)
    assert [b for _u, _d, b in mesa.escritas] == [tv.bloco_do_dedo(2), tv.bloco_do_dedo(8)]


def test_soltar_o_gatilho_devolve_o_efeito_do_estilo_no_tique_seguinte() -> None:
    mesa = _MesaG20()
    mesa.dedo[(P1_G20, DIREITO)] = True
    mesa.rumble(0, 200)
    mesa.tique()
    mesa.dedo[(P1_G20, DIREITO)] = False
    mesa.tique()
    assert mesa.devolvidos == [P1_G20]
    assert mesa.atuador.segura(P1_G20) == []


def test_150_ms_sem_rumble_devolvem_o_lado_mesmo_com_o_dedo_no_fundo() -> None:
    mesa = _MesaG20()
    mesa.dedo[(P1_G20, DIREITO)] = True
    mesa.rumble(0, 200)
    mesa.tique()
    mesa.rumble(0, 0)
    mesa.tique(0.100)
    assert mesa.devolvidos == []
    mesa.tique(0.060)
    assert mesa.devolvidos == [P1_G20]


def test_um_lado_volta_sozinho_enquanto_o_outro_segue_no_dedo() -> None:
    mesa = _MesaG20()
    mesa.dedo[(P1_G20, DIREITO)] = mesa.dedo[(P1_G20, ESQUERDO)] = True
    mesa.rumble(200, 200)
    mesa.tique()
    assert sorted(d for _u, d, _b in mesa.escritas) == ["left", "right"]
    mesa.dedo[(P1_G20, ESQUERDO)] = False
    mesa.tique()
    assert mesa.devolvidos == []
    assert mesa.soltos_por_lado == [(P1_G20, "left", tv.bloco_do_dedo(7))]
    assert mesa.atuador.segura(P1_G20) == [DIREITO]


def test_o_lado_com_momento_da_imersao_nao_recebe_nada() -> None:
    mesa = _MesaG20(cede=lambda u, lado: lado == DIREITO)
    mesa.dedo[(P1_G20, DIREITO)] = mesa.dedo[(P1_G20, ESQUERDO)] = True
    mesa.rumble(0, 200)
    mesa.tique()
    assert [d for _u, d, _b in mesa.escritas] == ["left"]


def test_o_fps_nao_recebe_nada_o_ritmo_do_tiro_e_o_dono() -> None:
    mesa = _MesaG20(estilo="fps")
    assert mesa.receita.gatilho_no_ritmo
    mesa.receita = replace(mesa.receita, rumble_no_dedo=True)
    mesa.dedo[(P1_G20, DIREITO)] = True
    mesa.rumble(0, 200)
    for _ in range(10):
        mesa.tique()
    assert mesa.escritas == []


def test_o_jogo_que_escreveu_o_gatilho_ha_menos_de_3_s_nao_recebe_nada() -> None:
    mesa = _MesaG20()
    mesa.estado[P1_G20] = tv.EstadoDoCanal(tv.MODO_DUALSENSE, {"trigger": 1.0}, ha_jogo=True)
    mesa.dedo[(P1_G20, DIREITO)] = True
    mesa.rumble(0, 200)
    mesa.tique()
    assert mesa.escritas == []


def test_o_jogo_que_toma_o_gatilho_no_meio_fica_com_ele() -> None:
    mesa = _MesaG20()
    mesa.dedo[(P1_G20, DIREITO)] = True
    mesa.rumble(0, 200)
    mesa.tique()
    mesa.estado[P1_G20] = tv.EstadoDoCanal(tv.MODO_DUALSENSE, {"trigger": 0.2}, ha_jogo=True)
    mesa.tique()
    assert mesa.largados == [P1_G20]
    assert mesa.devolvidos == []
    assert mesa.motor.contadores["soltos_ao_jogo"] == 1


def test_sem_jogo_na_frente_o_lado_volta_ao_estilo() -> None:
    mesa = _MesaG20()
    mesa.dedo[(P1_G20, DIREITO)] = True
    mesa.rumble(0, 200)
    mesa.tique()
    mesa.estado[P1_G20] = tv.EstadoDoCanal(tv.MODO_XBOX, ha_jogo=False)
    mesa.tique()
    assert mesa.devolvidos == [P1_G20]


def test_nos_quatro_controles_cada_um_tem_o_dedo_e_o_rumble_dele() -> None:
    mesa = _MesaG20(QUATRO_G20)
    for uniq in QUATRO_G20:
        mesa.dedo[(uniq, DIREITO)] = True
    mesa.rumble(0, 255, QUATRO_G20[1])
    mesa.rumble(0, 40, QUATRO_G20[3])
    mesa.tique()
    assert sorted((u, b) for u, _d, b in mesa.escritas) == sorted([
        (QUATRO_G20[1], tv.bloco_do_dedo(8)), (QUATRO_G20[3], tv.bloco_do_dedo(2))])


def test_no_radio_sem_fatia_livre_o_degrau_espera() -> None:
    cheio = {"agora": True}
    mesa = _MesaG20(radio_cede=lambda _u: cheio["agora"])
    mesa.dedo[(P1_G20, DIREITO)] = True
    mesa.rumble(0, 200)
    mesa.tique()
    assert mesa.escritas == []
    assert mesa.motor.contadores["recusas_do_radio"] == 1
    cheio["agora"] = False
    mesa.tique()
    assert len(mesa.escritas) == 1


def test_a_rajada_longa_fica_no_teto_do_tato() -> None:
    mesa = _MesaG20()
    mesa.dedo[(P1_G20, DIREITO)] = True
    for i in range(120):
        mesa.rumble(0, 255 if i % 2 else 8)
        mesa.tique()
    por_segundo = len(mesa.escritas) / 2.0
    assert por_segundo <= tv.TETO_POR_CONTROLE


def test_os_estilos_de_golpe_nascem_com_o_rumble_no_dedo() -> None:
    ligados = {e.chave for e in ESTILOS_G20
               if e.receita_invisivel is not None and e.receita_invisivel.rumble_no_dedo}
    assert ligados == _GOLPE
    for estilo in ESTILOS_G20:
        receita = tv.receita_do_estilo(estilo)
        assert receita.rumble_no_dedo == (estilo.chave in _GOLPE)
    assert tv.Receita.de({"rumble_no_dedo": True}).rumble_no_dedo
    assert tv.Receita(rumble_no_dedo=True).ligada
    assert not tv.Receita.de({}).rumble_no_dedo


class _Controle:
    def __init__(self) -> None:
        self.gatilhos: list[tuple[str, str, bytes]] = []
        self.encerrados: list[str] = []
        self.soltos: list[tuple[str, str, bytes]] = []

    def set_game_trigger_for(self, uniq: str, lado: str, bloco: bytes) -> bool:
        self.gatilhos.append((uniq, lado, bloco))
        return True

    def end_game_session_for(self, uniq: str) -> bool:
        self.encerrados.append(uniq)
        return True

    def soltar_o_gatilho_do_jogo_for(self, uniq: str, lado: str, bloco: bytes) -> bool:
        self.soltos.append((uniq, lado, bloco))
        return True


def _producao(
    monkeypatch: pytest.MonkeyPatch, falante: Any = None
) -> tuple[Any, tv.TatoVivo]:
    monkeypatch.setattr(tv, "_controle_na_economia", lambda _u: False)
    alvo = SimpleNamespace(controller=_Controle(), _alto_falante_subsystem=falante)
    motor = tv.TatoVivo(tv.atuadores_de_producao(alvo))
    motor.ligado = True
    alvo._tato_vivo = motor
    return alvo, motor


def test_a_producao_leva_o_dedo_ao_controle_e_a_soltura_encerra_a_sessao(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alvo, motor = _producao(monkeypatch)
    assert any(isinstance(a, tv.AtuadorDoDedo) for a in motor.atuadores)
    receita = tv.receita_do_estilo(POR_CHAVE["souls"])
    estado = {P1_G20: tv.EstadoDoCanal(tv.MODO_XBOX, ha_jogo=True)}
    t = 50.0
    motor.borda_do_dedo.ver(P1_G20, 0, 230, t)
    tv.anotar_o_rumble(alvo, P1_G20, 90, 30, t)
    motor.tique(t + TIQUE_S, estado.get, receita, (P1_G20,))
    assert alvo.controller.gatilhos == [(P1_G20, "right", tv.bloco_do_dedo(3))]
    motor.borda_do_dedo.ver(P1_G20, 0, 40, t + 0.1)
    motor.tique(t + 0.1, estado.get, receita, (P1_G20,))
    assert alvo.controller.encerrados == [P1_G20]


def test_a_producao_cede_ao_gatilho_do_perfil_que_ja_vibra(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alvo, motor = _producao(monkeypatch)
    motor.vibra_o_gatilho = tv.VibracaoDoGatilho(geral=True)
    receita = tv.receita_do_estilo(POR_CHAVE["luta"])
    estado = {P1_G20: tv.EstadoDoCanal(tv.MODO_XBOX, ha_jogo=True)}
    motor.borda_do_dedo.ver(P1_G20, 0, 230, 50.0)
    tv.anotar_o_rumble(alvo, P1_G20, 0, 200, 50.0)
    motor.tique(50.0 + TIQUE_S, estado.get, receita, (P1_G20,))
    assert alvo.controller.gatilhos == []


def test_a_producao_no_radio_sem_fatia_espera(monkeypatch: pytest.MonkeyPatch) -> None:
    falante = SimpleNamespace(_chave_do_rumble=lambda u: u, _o_radio_cede=lambda _u: True)
    alvo, motor = _producao(monkeypatch, falante)
    estado = {P1_G20: tv.EstadoDoCanal(tv.MODO_XBOX, ha_jogo=True)}
    motor.borda_do_dedo.ver(P1_G20, 0, 230, 50.0)
    tv.anotar_o_rumble(alvo, P1_G20, 0, 200, 50.0)
    motor.tique(50.0 + TIQUE_S, estado.get, tv.receita_do_estilo(POR_CHAVE["terror"]), (P1_G20,))
    assert alvo.controller.gatilhos == []


sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))


Luzinhas = tuple[bool, bool, bool, bool, bool]


NUMEROS: list[Luzinhas] = [
    (False, False, True, False, False),
    (False, True, False, True, False),
    (True, False, True, False, True),
    (True, True, False, True, True),
]


PASSO_S_G21 = 1 / 60


SEGUNDOS = 10.0


POSICOES = range(4)


def _efeito_g21(texto: str) -> EfeitoDaLuz:
    efeito = ler_o_efeito_da_luz(texto)
    assert efeito is not None, texto
    return efeito


def _subidas_num_segundo(tempos: list[float]) -> int:
    mais = 0
    for i, inicio in enumerate(tempos):
        mais = max(mais, sum(1 for t in tempos[i:] if t - inicio < 1.0 - 1e-6))
    return mais


def _quando_a_barra_sobe(brilhos: list[float], piso: float) -> list[float]:
    meio = (piso + 1.0) / 2
    folga = 0.1 * (1.0 - piso)
    embaixo, fora = False, []
    for i, b in enumerate(brilhos):
        if b <= meio - folga:
            embaixo = True
        elif embaixo and b >= meio + folga:
            embaixo = False
            fora.append(i * PASSO_S_G21)
    return fora


def _quando_a_luzinha_sobe(vistos: list[Luzinhas], led: int) -> list[float]:
    return [i * PASSO_S_G21 for i in range(1, len(vistos)) if vistos[i][led] and not vistos[i - 1][led]]


def test_as_quatro_bases_novas_entram_so_na_lista() -> None:
    assert BASES_DOS_PERIFERICOS_DA_LUZ == ("ondulacao", "vaivem", "enche", "respira-em-cores")
    assert set(BASES_DOS_PERIFERICOS_DA_LUZ) <= set(TODAS_AS_BASES_DA_LUZ)
    assert not set(BASES_DOS_PERIFERICOS_DA_LUZ) & set(BASES_DA_LUZ), "«Criar efeitos» não muda"
    assert len(set(TODAS_AS_BASES_DA_LUZ)) == len(TODAS_AS_BASES_DA_LUZ)
    assert {"ondulacao", "vaivem", "enche"} <= fx.BASES_COM_LUZINHAS
    assert "respira-em-cores" not in fx.BASES_COM_LUZINHAS
    assert "ondulacao" in fx.BASES_DE_DADO_VIVO
    assert not {"vaivem", "enche", "respira-em-cores"} & fx.BASES_DE_DADO_VIVO, "função do tempo"
    assert "respira-em-cores" in fx.BASES_DO_RELOGIO_COMUM
    assert "respira-em-cores" in BASES_SEM_COR_DA_LUZ


@pytest.mark.parametrize("texto", [
    "ondulacao;FF0000;5", "vaivem;FF0000;5", "enche;00FF00,0000FF;5", "respira-em-cores;;2"])
def test_o_texto_de_cada_uma_passa_na_leitura_do_perfil(texto: str) -> None:
    assert _efeito_g21(texto).base == texto.split(";")[0]


def test_a_que_nao_tem_cor_exige_cor_e_a_sem_cor_nasce_sem() -> None:
    assert ler_o_efeito_da_luz("vaivem;;5") is None, "o Vaivém tem a cor do controle"
    assert ler_o_efeito_da_luz("respira-em-cores;;2") is not None


def _o_que_as_luzinhas_mostram(efeito: EfeitoDaLuz, numero: Luzinhas) -> list[Luzinhas]:
    vistos = []
    for i in range(int(SEGUNDOS / PASSO_S_G21)):
        acesas = fx.luzinhas_no_instante(efeito, i * PASSO_S_G21)
        vistos.append(numero if acesas is None else acesas)
    return vistos


@pytest.mark.parametrize("base", ["vaivem", "enche"])
@pytest.mark.parametrize("ritmo", RITMOS)
@pytest.mark.parametrize("jogador", range(4))
def test_nenhuma_luzinha_sobe_mais_de_tres_vezes_por_segundo_contando_o_numero(
    base: str, ritmo: int, jogador: int
) -> None:
    vistos = _o_que_as_luzinhas_mostram(_efeito_g21(f"{base};FF0000;{ritmo}"), NUMEROS[jogador])
    for led in range(5):
        subidas = _quando_a_luzinha_sobe(vistos, led)
        assert _subidas_num_segundo(subidas) <= 3, f"P{jogador + 1}, ritmo {ritmo}, luzinha {led}"


@pytest.mark.parametrize(("base", "piso"), [
    ("vaivem", fx.PISO_DA_ONDA), ("enche", fx.PISO_DA_ONDA),
    ("respira-em-cores", fx.PISO_DO_RESPIRAR)])
@pytest.mark.parametrize("ritmo", RITMOS)
@pytest.mark.parametrize("posicao", POSICOES)
def test_nenhuma_barra_sobe_mais_de_tres_vezes_por_segundo(
    base: str, piso: float, ritmo: int, posicao: int
) -> None:
    cor = "" if base == "respira-em-cores" else "FF0000"
    efeito = _efeito_g21(f"{base};{cor};{ritmo}")
    brilhos = [_brilho(fx.cor_no_instante(efeito, i * PASSO_S_G21, posicao))
               for i in range(int(SEGUNDOS / PASSO_S_G21))]
    subidas = _quando_a_barra_sobe(brilhos, piso)
    assert subidas, f"{base}, ritmo {ritmo}: a barra nunca subiu em 10 s"
    assert _subidas_num_segundo(subidas) <= 3, f"{base}, ritmo {ritmo}, lugar {posicao}"


@pytest.mark.parametrize(("base", "piso"), [
    ("vaivem", fx.PISO_DA_ONDA), ("enche", fx.PISO_DA_ONDA),
    ("respira-em-cores", fx.PISO_DO_RESPIRAR)])
@pytest.mark.parametrize("ritmo", RITMOS)
def test_a_barra_nunca_fica_abaixo_do_piso(base: str, piso: float, ritmo: int) -> None:
    cor = "" if base == "respira-em-cores" else "FF0000"
    efeito = _efeito_g21(f"{base};{cor};{ritmo}")
    for posicao in POSICOES:
        for i in range(int(SEGUNDOS / PASSO_S_G21)):
            brilho = _brilho(fx.cor_no_instante(efeito, i * PASSO_S_G21, posicao))
            assert brilho >= piso - 1 / 255, f"{base}, ritmo {ritmo}, t={i * PASSO_S_G21:.2f}: {brilho}"


@pytest.mark.parametrize("ritmo", RITMOS)
def test_o_vaivem_vai_da_luzinha_0_a_4_e_volta_e_o_numero_volta_entre_as_idas(ritmo: int) -> None:
    periodo = fx.periodo_do_vaivem_s(ritmo)
    assert 2.0 - 1e-9 <= periodo <= 8.0 + 1e-9
    assert fx.periodo_do_vaivem_s(1) == pytest.approx(8.0)
    assert fx.periodo_do_vaivem_s(10) == pytest.approx(2.0)
    primeira: list[float | None] = [None] * 5
    ultima: list[float | None] = [None] * 5
    no_numero = 0
    for i in range(int(periodo / PASSO_S_G21)):
        t = i * PASSO_S_G21
        acesas = fx.luzinhas_no_instante(_efeito_g21(f"vaivem;FF0000;{ritmo}"), t)
        if acesas is None:
            no_numero += 1
            assert fx.brilho_do_vaivem(t, periodo) == pytest.approx(fx.PISO_DA_ONDA)
            continue
        for led, acesa in enumerate(acesas):
            if acesa:
                primeira[led] = t if primeira[led] is None else primeira[led]
                ultima[led] = t
    assert no_numero > 0, "o número volta entre uma ida e volta e a seguinte"
    idas = [t for t in primeira if t is not None]
    voltas = [t for t in ultima if t is not None]
    assert len(idas) == 5 and idas == sorted(idas), f"a ida acende da 0 à 4: {idas}"
    assert voltas == sorted(voltas, reverse=True), f"a volta apaga da 4 à 0: {voltas}"


@pytest.mark.parametrize("ritmo", RITMOS)
def test_o_enche_acende_uma_por_passo_fica_cheio_e_devolve_o_numero(ritmo: int) -> None:
    passo = fx.passo_do_enche_s(ritmo)
    efeito = _efeito_g21(f"enche;FF0000;{ritmo}")
    vistos = [fx.luzinhas_no_instante(efeito, (k + 0.5) * passo) for k in range(fx.PASSOS_DO_ENCHE)]
    assert vistos == [
        (True, False, False, False, False), (True, True, False, False, False),
        (True, True, True, False, False), (True, True, True, True, False),
        (True, True, True, True, True), (True, True, True, True, True), None]
    assert fx.PASSOS_DO_ENCHE * passo >= 2.8 - 1e-9, "o ciclo mais curto é de 2,8 s"
    meio_do_cheio = fx.brilho_do_enche(5.5 * passo, passo)
    assert meio_do_cheio == pytest.approx(1.0), "as cinco acesas: a barra cheia"
    assert fx.brilho_do_enche(6.99 * passo, passo) == pytest.approx(fx.PISO_DA_ONDA, abs=0.02)
    degraus = {round(fx.brilho_do_enche(i * passo / 50, passo) * 16, 9) for i in range(350)}
    assert all(d == int(d) or d == pytest.approx(fx.PISO_DA_ONDA * 16) for d in degraus), degraus


def test_o_anel_parte_do_lado_do_botao_e_o_quarto_aperto_nao_ondula() -> None:
    anel = fx.Ondulacao(VERMELHO, 5)
    contagem: dict[str, int] = {}
    assert anel.quadro(fx.Entrada(apertos={}), 0.0).luzinhas is None, "o primeiro tique só aprende"

    def apertar(nome: str, agora: float) -> Luzinhas | None:
        contagem[nome] = contagem.get(nome, 0) + 1
        return anel.quadro(fx.Entrada(apertos=dict(contagem)), agora).luzinhas

    assert fx.passo_da_ondulacao_s(5) == pytest.approx(0.11)
    assert apertar("cross", 1.0) == (False, False, False, False, True), "o ✕ parte da 4"
    assert apertar("dpad_left", 1.15) == (True, False, False, False, False), "a seta parte da 0"
    assert apertar("ps", 1.30) == (False, False, True, False, False), "o PS parte do meio"
    assert apertar("cross", 1.45) == (False, True, True, True, False), "o quarto não ondula"
    assert apertar("cross", 1.60) == (True, True, True, True, True), "nem o quinto"
    assert apertar("square", 1.75) is None, "nem o sexto: o anel do PS fechou e o número voltou"
    assert apertar("cross", 2.05) == (False, False, False, False, True), "passou 1 s: ondula"


@pytest.mark.parametrize(("nome", "origem"), [
    ("cross", 4), ("r2_btn", 4), ("options", 4), ("dpad_left", 0), ("l1", 0), ("create", 0),
    ("ps", 2)])
@pytest.mark.parametrize("ritmo", [1, 5, 10])
def test_as_acesas_ficam_ate_as_cinco_e_entao_volta_o_numero(
    nome: str, origem: int, ritmo: int
) -> None:
    anel = fx.Ondulacao(VERMELHO, ritmo)
    anel.quadro(fx.Entrada(apertos={}), 0.0)
    vistos = [anel.quadro(fx.Entrada(apertos={nome: 1}), 1.0 + i * PASSO_S_G21).luzinhas
              for i in range(60)]
    primeiro = vistos[0]
    assert primeiro is not None and [led for led in range(5) if primeiro[led]] == [origem]
    ate_o_numero = vistos[:vistos.index(None)]
    for antes, depois in pairwise(ate_o_numero):
        assert antes is not None and depois is not None
        assert all(d or not a for a, d in zip(antes, depois, strict=True)), "a acesa fica"
    assert ate_o_numero[-1] == (True, True, True, True, True), "as cinco antes do número"
    assert all(v is None for v in vistos[vistos.index(None):]), "o número fica"


def _ondulacao_com_apertos(ritmo: int, nome: str, numero: Luzinhas
                           ) -> tuple[list[Luzinhas], list[float]]:
    anel = fx.Ondulacao(VERMELHO, ritmo)
    anel.quadro(fx.Entrada(apertos={}), 0.0)
    vistos, brilhos, apertos = [], [], 0
    for i in range(int(SEGUNDOS / PASSO_S_G21)):
        if i % 10 == 0:
            apertos += 1
        quadro = anel.quadro(fx.Entrada(apertos={nome: apertos}), i * PASSO_S_G21)
        vistos.append(numero if quadro.luzinhas is None else quadro.luzinhas)
        brilhos.append(_brilho(quadro.cor))
    return vistos, brilhos


@pytest.mark.parametrize("ritmo", RITMOS)
@pytest.mark.parametrize("jogador", range(4))
@pytest.mark.parametrize("nome", ["cross", "dpad_left", "ps"])
def test_a_ondulacao_nunca_sobe_uma_luzinha_mais_de_tres_vezes_por_segundo(
    ritmo: int, jogador: int, nome: str
) -> None:
    vistos, brilhos = _ondulacao_com_apertos(ritmo, nome, NUMEROS[jogador])
    for led in range(5):
        subidas = _quando_a_luzinha_sobe(vistos, led)
        assert _subidas_num_segundo(subidas) <= 3, f"P{jogador + 1}, ritmo {ritmo}, luzinha {led}"
    if nome == "dpad_left":
        assert _subidas_num_segundo(_quando_a_barra_sobe(brilhos, fx.PISO_DO_REAGE)) <= 3
        assert min(brilhos) >= fx.PISO_DO_REAGE - 1 / 255


def _daemon_com_apertos() -> Any:
    leitor = SimpleNamespace(snapshot=lambda: SimpleNamespace(apertos={"cross": 4}))
    return SimpleNamespace(controller=SimpleNamespace(primary_uniq=JOGADORES[0], _evdev=leitor))


def test_o_leitor_da_mao_entrega_os_apertos_a_ondulacao() -> None:
    ler = luz.leitor_da_mao(_daemon_com_apertos())
    assert ler(JOGADORES[0], "reage-ao-botao").apertos == {"cross": 4}
    assert ler(JOGADORES[0], "ondulacao").apertos == {"cross": 4}


@pytest.mark.parametrize("ritmo", RITMOS)
@pytest.mark.parametrize("posicao", POSICOES)
def test_a_cor_do_respira_em_cores_so_troca_no_piso(ritmo: int, posicao: int) -> None:
    efeito = _efeito_g21(f"respira-em-cores;;{ritmo}")
    antes = fx.matiz_do_respira_em_cores(0.0, ritmo, posicao)
    trocas = 0
    duracao = max(SEGUNDOS, 2.5 * fx.periodo_do_respirar_s(ritmo))
    for i in range(1, int(duracao / PASSO_S_G21)):
        t = i * PASSO_S_G21
        matiz = fx.matiz_do_respira_em_cores(t, ritmo, posicao)
        if matiz != antes:
            trocas += 1
            for quando in (t - PASSO_S_G21, t):
                brilho = _brilho(fx.cor_no_instante(efeito, quando, posicao))
                assert brilho <= fx.PISO_DO_RESPIRAR + 0.05, f"a cor trocou no alto: {brilho}"
            distancia = abs((matiz - antes + 0.5) % 1.0 - 0.5)
            assert distancia >= 0.35, "a cor seguinte fica longe da anterior"
        antes = matiz
    assert trocas >= 1


@pytest.mark.parametrize("ritmo", RITMOS)
def test_os_quatro_lugares_nunca_respiram_na_mesma_cor(ritmo: int) -> None:
    for i in range(int(SEGUNDOS / PASSO_S_G21)):
        matizes = [fx.matiz_do_respira_em_cores(i * PASSO_S_G21, ritmo, p) for p in POSICOES]
        for a in range(4):
            for b in range(a + 1, 4):
                distancia = abs((matizes[a] - matizes[b] + 0.5) % 1.0 - 0.5)
                assert distancia >= 0.2, f"ritmo {ritmo}: lugares {a} e {b} na mesma cor"


def test_o_respira_em_cores_pinta_o_matiz_que_diz() -> None:
    import colorsys

    efeito = _efeito_g21("respira-em-cores;;2")
    periodo = fx.periodo_do_respirar_s(2)
    for k in range(4):
        topo = (k + 0.5) * periodo
        r, g, b = fx.cor_no_instante(efeito, topo, 1)
        matiz = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)[0]
        assert abs((matiz - fx.matiz_do_respira_em_cores(topo, 2, 1) + 0.5) % 1.0 - 0.5) < 0.01


def _laco_g21(
    mao: Any = None,
) -> tuple[luz.LuzAnimada, list[tuple[str, RGB]], list[tuple[str, RGB, Any]]]:
    barra: list[tuple[str, RGB]] = []
    quadros: list[tuple[str, RGB, Any]] = []
    laco = luz.LuzAnimada(
        lambda u, c: barra.append((u, c)), lambda u: None, mao=mao,
        quadro=lambda u, c, lz: quadros.append((u, c, lz)))
    return laco, barra, quadros


@pytest.mark.parametrize("base", ["vaivem", "enche", "ondulacao"])
def test_o_laco_leva_as_tres_pelo_quadro_unico_sem_repetir_e_no_teto(base: str) -> None:
    contagem = {"cross": 0}

    def mao(uniq: str, nome_da_base: str) -> fx.Entrada:
        return fx.Entrada(apertos=dict(contagem))

    laco, barra, quadros = _laco_g21(mao)
    plano = {u: luz.PlanoDoControle(_efeito_g21(f"{base};FF0000;10"), 1.0, i, i + 1)
             for i, u in enumerate(JOGADORES)}
    segundos = 6.0
    for i in range(int(segundos * 120)):
        if i % 40 == 1:
            contagem["cross"] += 1
        laco.tique(100.0 + i / 120, plano)
    assert quadros and not barra, "o quadro único leva barra e luzinhas; a barra avulsa não sai"
    for uniq in JOGADORES:
        dele = [(c, lz) for u, c, lz in quadros if u == uniq]
        assert len(dele) <= luz.QUADROS_POR_SEGUNDO_MAXIMO * segundos + 1, uniq
        assert all(a != b for a, b in pairwise(dele)), "quadro igual não sai"
        assert any(lz is None for _, lz in dele), f"{uniq}: o número nunca voltou"
        assert any(lz is not None for _, lz in dele), f"{uniq}: as luzinhas nunca andaram"


def test_o_respira_em_cores_conta_no_relogio_comum_e_nao_toca_as_luzinhas() -> None:
    import colorsys

    efeito = _efeito_g21("respira-em-cores;;10")
    agora = [100.0]
    ultimas: dict[str, tuple[RGB, float]] = {}
    quadros: list[object] = []
    laco = luz.LuzAnimada(
        lambda u, c: ultimas.__setitem__(u, (c, agora[0])), lambda u: None,
        quadro=lambda u, c, lz: quadros.append((u, c, lz)))
    for i in range(572):
        agora[0] = 100.0 + i / 60
        entraram = JOGADORES[: 1 + min(3, i // 37)]
        plano = {u: luz.PlanoDoControle(efeito, 1.0, JOGADORES.index(u), 1) for u in entraram}
        laco.tique(agora[0], plano)
    assert not quadros, "o Respira em cores é só a barra"
    assert set(ultimas) == set(JOGADORES)
    for posicao, uniq in enumerate(JOGADORES):
        (r, g, b), quando = ultimas[uniq]
        matiz = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)[0]
        esperado = fx.matiz_do_respira_em_cores(quando - 100.0, 10, posicao)
        assert abs((matiz - esperado + 0.5) % 1.0 - 0.5) < 0.01, f"{uniq} saiu do relógio comum"


GRUPO_DE = {"ondulacao": "Que reage", "vaivem": "Que se move", "enche": "Que se move",
            "respira-em-cores": "Que respira"}


ROTULO_DE = {"ondulacao": "Ondulação", "vaivem": "Vaivém", "enche": "Enche",
             "respira-em-cores": "Respira em cores"}


DICA_DE = {"ondulacao": "O aperto corre pelas luzinhas.",
           "vaivem": "Uma luz vai e volta nas luzinhas.",
           "enche": "As luzinhas acendem uma a uma.",
           "respira-em-cores": "Cada respiração numa cor."}


def test_a_aba_tem_rotulo_ritmo_dica_e_grupo_de_cada_uma() -> None:
    from hefesto_dualsense4unix.interface.pacotes import a04_iluminacao as a04

    grupos = dict(a04.GRUPOS_DA_LISTA)
    for base in BASES_DOS_PERIFERICOS_DA_LUZ:
        token = a04.token_da_base(base)
        assert a04.rotulo_da_opcao(token) == ROTULO_DE[base]
        assert a04.dica_do_efeito(token) == DICA_DE[base]
        assert base in grupos[GRUPO_DE[base]], base
        assert sum(base in nomes for nomes in grupos.values()) == 1, base
    assert a04.RITMO_DA_BASE["respira-em-cores"] == a04.RITMO_DA_BASE["respirar"] == 2
    assert {a04.RITMO_DA_BASE[b] for b in ("ondulacao", "vaivem", "enche")} == {5}


def _grupos_de_cada_lista(html: str) -> list[dict[str, list[str]]]:
    listas = re.findall(r'<select class="g4-efeito".*?</select>', html, flags=re.S)
    return [{rotulo: re.findall(r'<option value="base:([^"]+)">', miolo)
             for rotulo, miolo in re.findall(r'<optgroup label="([^"]+)">(.*?)</optgroup>', lista,
                                             flags=re.S)} for lista in listas]


def test_o_gerador_da_aba_monta_e_confere_sem_exigir_vermelho(tmp_path: pathlib.Path) -> None:
    anterior = os.environ.get("HEFESTO_ENSAIO")
    os.environ["HEFESTO_ENSAIO"] = str(tmp_path)
    try:
        import aba04
        import onde
        from monta import monta

        monta("04-iluminacao", "Iluminação", aba04.MIOLO,
              aba04.CSS + aba04.CSS_DAS_MEDIDAS)
        doc = onde.pagina("04-iluminacao.html").read_text()
        aba04._conferir(doc)
    finally:
        if anterior is None:
            os.environ.pop("HEFESTO_ENSAIO", None)
        else:
            os.environ["HEFESTO_ENSAIO"] = anterior
    for lista in _grupos_de_cada_lista(doc):
        for base, grupo in GRUPO_DE.items():
            assert base in lista[grupo]


def _ctx_g21(n: int) -> Any:
    import pacotes
    from hefesto_dualsense4unix.core.led_control import player_slot_color

    uniq = JOGADORES[n - 1]
    return pacotes.Contexto(
        state={"active_profile": ""},
        mesa=[{"pref": f"p{n}", "jogador": n, "uniq": uniq, "nome": "Régua", "via": "USB",
               "cor": "starlight-blue"}],
        conectados=[{"uniq": uniq, "connected": True, "transport": "usb", "index": n - 1,
                     "player": n, "lightbar_rgb": list(player_slot_color(n))}],
        estados={})


@pytest.mark.parametrize("base", BASES_DOS_PERIFERICOS_DA_LUZ)
@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_escolher_cada_uma_na_lista_grava_o_texto_que_o_perfil_le(n: int, base: str) -> None:
    import pacotes
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_computador
    from pacotes import a04_iluminacao as a04

    uniq = JOGADORES[n - 1]
    cor = a04.pacote(_ctx_g21(n))["colunas"][uniq]["hex"].lstrip("#").upper()
    gesto = pacotes.gesto_da_pagina("04-iluminacao.html", "efeito-da-luz")
    assert gesto is not None
    gesto(_ctx_g21(n), {"uniq": uniq, "valor": f"base:{base}"}, None)
    guardado = o_computador().controles[uniq.replace(":", "")].leds.efeito
    ritmo = a04.RITMO_DA_BASE[base]
    sem_cor = base == "respira-em-cores"
    assert guardado == (f"{base};;{ritmo}" if sem_cor else f"{base};{cor};{ritmo}")
    assert _efeito_g21(guardado).base == base
    coluna = a04.pacote(_ctx_g21(n))["colunas"][uniq]
    assert coluna[a04.CAMPO_DO_EFEITO] == f"base:{base}"
    assert coluna[a04.CAMPO_DA_DICA_DO_EFEITO] == DICA_DE[base]


FOLGA = TIQUE + 1e-6


PINO = {"mode": "Weapon", "params": [3, 7, 230]}


RAJADA_MACHINE = {"mode": "Machine", "params": [0, 9, 4, 40]}


RAJADA_VIBRATION = {"mode": "Vibration", "params": [0, 5, 8]}


FREIO_DA_CORRIDA = {"mode": "Resistance", "params": [2, 7]}


CANO_MACHINE = {"mode": "Machine", "params": [0, 9, 6, 20]}


AUTOMATICO_G22 = {"modo": "automatico"}


def _bloco(modo: str, **valores: int) -> bytes:
    spec = get_spec(modo)
    padroes = {p.name: p.default for p in spec.params} if spec is not None else {}
    efeito = build_from_name(modo, {**padroes, **valores})
    f = efeito.forces
    return bytes([efeito.mode, f[0], f[1], f[2], f[3], f[4], f[5], 0, 0, f[6], 0])


class BackendG22:
    def __init__(self) -> None:
        self.agora = 0.0
        self.blocos: list[tuple[float, str, str, bytes]] = []
        self.sessoes: list[tuple[float, str]] = []

    def set_game_trigger_for(self, uniq: str, side: str, block: bytes) -> bool:
        self.blocos.append((self.agora, uniq, side, bytes(block)))
        return True

    def end_game_session_for(self, uniq: str) -> bool:
        self.sessoes.append((self.agora, uniq))
        return True

    def de(self, uniq: str, lado: str | None = None) -> list[tuple[float, bytes]]:
        return [(t, b) for t, u, s, b in self.blocos if u == uniq and lado in (None, s)]


class _PadG22:
    def __init__(self) -> None:
        self.backend = "uinput"
        self.visto_ha_s: dict[str, float] = {}
        self.game_open = False


@dataclass
class Mesa:
    daemon: Any
    backend: BackendG22
    motor: tv.TatoVivo
    passo: tv.Passo
    leitores: dict[str, _Leitor]
    t: float = 0.0
    gatilhos: dict[str, dict[str, int]] = field(default_factory=dict)

    def apertar(self, uniq: str, lado: str = "direito", valor: int = 255) -> None:
        dele = self.gatilhos.setdefault(uniq, {"esquerdo": 0, "direito": 0})
        dele[lado] = valor
        if uniq == P1:
            self.daemon._last_state = SimpleNamespace(
                l2_raw=dele["esquerdo"], r2_raw=dele["direito"])
        else:
            self.leitores[uniq].l2_raw = dele["esquerdo"]
            self.leitores[uniq].r2_raw = dele["direito"]

    def soltar(self, uniq: str, lado: str = "direito") -> None:
        self.apertar(uniq, lado, 0)

    def rodar(self, segundos: float) -> None:
        fim = self.t + segundos
        while self.t < fim - 1e-9:
            self.backend.agora = self.t
            self.passo(self.t)
            self.t += TIQUE


def _perfil_g22(**campos: Any) -> Profile:
    return Profile(name="Momentos", match=MatchAny(), **campos)


def _mesa_g22(
    monkeypatch: pytest.MonkeyPatch, perfil: Profile, *, nativo: bool = False
) -> Mesa:
    monkeypatch.setattr(loader, "perfil_em_disco", lambda _nome: perfil)
    monkeypatch.setattr(computador, "o_que_vale", lambda p: p)
    monkeypatch.setattr(tv, "_PELO_CARREGADOR", None)
    monkeypatch.setattr(tv, "_VISTA_LIDA", None)
    backend = BackendG22()
    leitores = {P2: _Leitor()}
    controller = SimpleNamespace(
        primary_uniq=P1,
        set_game_trigger_for=backend.set_game_trigger_for,
        end_game_session_for=backend.end_game_session_for,
    )
    daemon = SimpleNamespace(
        controller=controller,
        _last_state=SimpleNamespace(l2_raw=0, r2_raw=0),
        _gamepad_device=None if nativo else _PadG22(),
        _coop_manager=SimpleNamespace(
            _players={P2: SimpleNamespace(vpad=_PadG22(), reader=leitores[P2])}),
        display_authority="game",
        store=SimpleNamespace(active_profile="Momentos"),
    )
    motor = tv.TatoVivo(tv.atuadores_de_producao(daemon))
    daemon._tato_vivo = motor
    mesa = Mesa(daemon, backend, motor, tv.Passo(daemon, motor), leitores)
    mesa.rodar(0.1)
    return mesa


def test_a_imersao_com_momentos_liga_o_motor_e_o_perfil_sem_o_usuario_nao() -> None:
    com = tv.receita_do_perfil(_perfil_g22(triggers={"right": PINO}))
    assert com.momentos_da_imersao and com.ligada
    sem = tv.receita_do_perfil(_perfil_g22())
    assert sem == tv.DESLIGADA and not sem.ligada
    trava = tv.receita_do_perfil(_perfil_g22(triggers={"right": {
        "mode": "Weapon", "params": [2, 3, 255]}}))
    assert trava == tv.DESLIGADA
    desviada = tv.receita_do_perfil(_perfil_g22(
        triggers={"right": PINO}, receita_do_tato={"momentos_da_imersao": False}))
    assert desviada == tv.DESLIGADA


def test_a_tela_e_o_motor_reconhecem_a_imersao_pela_mesma_regra() -> None:
    for imersao, modo, estilo, ajustes in ei.todos_os_ajustes():
        spec = get_spec(modo)
        assert spec is not None
        params = [ajustes.get(p.name, p.default) for p in spec.params]
        assert ei.imersao_dos_numeros(modo, params) == (imersao, estilo), (imersao.chave, modo)
    assert ei.imersao_dos_numeros("Machine", [2, 9, 4, 40]) is None, "o padrão não é imersão"
    assert ei.imersao_dos_numeros("Machine", [0, 9, 4, 40])[0].chave == "rajada-que-sobe-sozinha"
    assert ei.imersao_dos_numeros("Nenhum", [1]) is None


def test_o_pino_escreve_o_feedback_ao_apertar_e_volta_em_500_ms(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _mesa_g22(monkeypatch, _perfil_g22(triggers={"right": PINO}))
    apertou = mesa.t
    mesa.apertar(P1)
    mesa.rodar(1.0)
    assert [b for _t, b in mesa.backend.de(P1)] == [_bloco("Resistance", start=5, force=8)]
    assert mesa.backend.de(P1)[0][0] == pytest.approx(apertou)
    assert mesa.backend.de(P1, "left") == [], "o lado esquerdo não tem imersão"
    [(voltou, quem)] = mesa.backend.sessoes
    assert quem == P1
    assert 0.5 <= voltou - apertou <= 0.5 + FOLGA, "a volta ao estático é aos 500 ms"


def test_a_rajada_sobe_um_degrau_por_escrita_e_so_no_modo_que_tem_o_momento(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _mesa_g22(monkeypatch, _perfil_g22(triggers={"right": RAJADA_MACHINE}))
    apertou = mesa.t
    mesa.apertar(P1)
    mesa.rodar(1.99)
    escritas = mesa.backend.de(P1, "right")
    assert [b for _t, b in escritas] == [
        _bloco("Machine", start=0, end=9, strength=f, frequency=40) for f in (5, 6, 7)]
    for i, (t, _b) in enumerate(escritas):
        assert 0.5 * (i + 1) <= t - apertou <= 0.5 * (i + 1) + FOLGA, (i, t - apertou)
    mesa.soltar(P1)
    mesa.rodar(0.1)
    assert [u for _t, u in mesa.backend.sessoes] == [P1], "soltar devolve o estático"

    outra = _mesa_g22(monkeypatch, _perfil_g22(triggers={"right": RAJADA_VIBRATION}))
    outra.apertar(P1)
    outra.rodar(1.99)
    assert [b for _t, b in outra.backend.de(P1, "right")] == [
        _bloco("Vibration", position=0, amplitude=a, frequency=8) for a in (6, 7, 8)]


def test_o_cano_baixa_a_frequencia_aos_3_s(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _mesa_g22(monkeypatch, _perfil_g22(triggers={"right": CANO_MACHINE}))
    apertou = mesa.t
    mesa.apertar(P1)
    mesa.rodar(2.95)
    assert mesa.backend.blocos == [], "antes dos 3 s o cano não muda"
    mesa.rodar(0.5)
    [(t, bloco)] = mesa.backend.de(P1)
    assert bloco == _bloco("Machine", start=0, end=9, strength=6, frequency=8)
    assert 3.0 <= t - apertou <= 3.0 + FOLGA
    mesa.soltar(P1)
    mesa.rodar(0.1)
    assert [u for _t, u in mesa.backend.sessoes] == [P1]


def test_soltar_devolve_o_estatico_e_o_lado_que_volta_sozinho_volta_a_mao(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _mesa_g22(monkeypatch, _perfil_g22(triggers={"right": PINO}))
    mesa.apertar(P1)
    mesa.rodar(0.2)
    soltou = mesa.t
    mesa.soltar(P1)
    mesa.rodar(0.5)
    [(voltou, _u)] = mesa.backend.sessoes
    assert soltou <= voltou <= soltou + FOLGA, "soltar antes do prazo devolve na hora"

    dois = _mesa_g22(monkeypatch, _perfil_g22(triggers={"left": PINO, "right": PINO}))
    dois.apertar(P1, "direito")
    dois.rodar(0.3)
    dois.apertar(P1, "esquerdo")
    dois.rodar(1.0)
    estatico = _bloco("Weapon", start=3, end=7, force=230)
    feedback = _bloco("Resistance", start=5, force=8)
    assert [b for _t, b in dois.backend.de(P1, "right")] == [feedback, estatico]
    assert [b for _t, b in dois.backend.de(P1, "left")] == [feedback]
    [(fim, _u)] = dois.backend.sessoes
    assert fim >= dois.backend.de(P1, "left")[0][0] + 0.5


def test_o_jogo_que_escreve_o_gatilho_cala_o_momento(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _mesa_g22(monkeypatch, _perfil_g22(triggers={"right": RAJADA_MACHINE}))
    pad = mesa.daemon._gamepad_device
    pad.visto_ha_s = {"trigger": 0.0}
    mesa.apertar(P1)
    mesa.rodar(1.0)
    assert mesa.backend.blocos == [], "o jogo escreve o gatilho: o momento se cala"

    meio = _mesa_g22(monkeypatch, _perfil_g22(triggers={"right": RAJADA_MACHINE}))
    meio.apertar(P1)
    meio.rodar(0.6)
    antes = len(meio.backend.blocos)
    assert antes == 1
    meio.daemon._gamepad_device.visto_ha_s = {"trigger": 0.0}
    meio.rodar(1.0)
    assert len(meio.backend.blocos) == antes
    assert meio.backend.sessoes == [], "o motor não devolve o que agora é do jogo"
    assert meio.motor.contadores["soltos_ao_jogo"] == 1


def test_o_modo_nativo_cala_o_momento(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _mesa_g22(monkeypatch, _perfil_g22(triggers={"right": PINO}), nativo=True)
    mesa.apertar(P1)
    mesa.rodar(1.0)
    assert mesa.backend.de(P1) == [] and mesa.backend.sessoes == []


def test_p2_apertando_nao_escreve_em_p1(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _mesa_g22(monkeypatch, _perfil_g22(triggers={"right": PINO}))
    mesa.apertar(P2)
    mesa.rodar(1.0)
    assert {u for _t, u, _s, _b in mesa.backend.blocos} == {P2}
    assert [u for _t, u in mesa.backend.sessoes] == [P2]


def test_a_imersao_de_um_controle_so_toca_nele(monkeypatch: pytest.MonkeyPatch) -> None:
    perfil = _perfil_g22(controllers={norm_mac(P2): {"triggers": {"right": PINO}}})
    mesa = _mesa_g22(monkeypatch, perfil)
    mesa.apertar(P1)
    mesa.apertar(P2)
    mesa.rodar(1.0)
    assert mesa.backend.de(P1) == []
    assert [b for _t, b in mesa.backend.de(P2)] == [_bloco("Resistance", start=5, force=8)]


def _batida() -> tv.MapaDosMomentos:
    batida = tv.PlanoDoGatilho(
        ei.POR_CHAVE["batida-do-coracao"], "Weapon", "", {}, (
            ei.Momento("sempre", 0, "Weapon", {"start": 2, "end": 6, "force": 255},
                       dura_ms=120, a_cada_ms=830),), automatico=True)
    return tv.MapaDosMomentos({"esquerdo": batida, "direito": batida})


def test_a_batida_que_sai_entre_duas_batidas_devolve_a_sessao(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _mesa_g22(monkeypatch, _perfil_g22(triggers={"right": PINO}))
    monkeypatch.setattr(tv, "momentos_ativos", lambda _d: _batida())
    mesa.rodar(1.5)
    assert mesa.backend.blocos and mesa.backend.sessoes == []
    monkeypatch.setattr(tv, "momentos_ativos", lambda _d: tv.SEM_MOMENTOS)
    mesa.rodar(1.5)
    assert sorted(u for _t, u in mesa.backend.sessoes) == [P1, P2]
    escritos = len(mesa.backend.blocos)
    mesa.rodar(2.0)
    assert len(mesa.backend.blocos) == escritos, "sem a imersão, nenhuma batida mais"


def test_o_jogo_que_toma_o_gatilho_entre_duas_batidas_fica_com_a_sessao(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _mesa_g22(monkeypatch, _perfil_g22(triggers={"right": PINO}))
    monkeypatch.setattr(tv, "momentos_ativos", lambda _d: _batida())
    mesa.rodar(1.0)
    mesa.daemon._gamepad_device.visto_ha_s = {"trigger": 0.0}
    mesa.rodar(0.1)
    assert mesa.motor.contadores["soltos_ao_jogo"] == 1, "o momento larga a sessão ao jogo"
    mesa.motor.parar(mesa.t)
    assert P1 not in [u for _t, u in mesa.backend.sessoes], "o motor não devolve o que é do jogo"


def test_a_corda_comeca_leve_no_aperto_e_pesa_a_cada_meio_segundo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    corda = {"mode": "Bow", "params": [0, 8, 7, 6]}
    mesa = _mesa_g22(monkeypatch, _perfil_g22(triggers={"right": corda}))
    apertou = mesa.t
    mesa.apertar(P1)
    mesa.rodar(3.5)
    escritas = mesa.backend.de(P1, "right")
    forcas = list(range(1, 8))
    assert [b for _t, b in escritas] == [
        _bloco("Bow", start=0, end=8, force=f, snap=6) for f in forcas]
    for i, (t, _b) in enumerate(escritas):
        assert 0.5 * i <= t - apertou <= 0.5 * i + FOLGA, (i, t - apertou)


def test_o_teto_segura_uma_rampa_rapida(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _mesa_g22(monkeypatch, _perfil_g22(triggers={"right": PINO}))
    corda = next(i for i in ei.IMERSOES if i.familia == "arco")
    degraus = tuple(
        ei.Momento("segurando", k * 20, "Bow", {"force": 1 + k % 8, "snap": k // 8})
        for k in range(1, 31))
    rapida = tv.PlanoDoGatilho(
        corda, "Bow", "", ei.ajustes_da_imersao(corda, "Bow") or {}, degraus)
    monkeypatch.setattr(tv, "momentos_ativos", lambda _d: tv.MapaDosMomentos({"direito": rapida}))
    mesa.rodar(1.0)
    mesa.apertar(P1)
    inicio = mesa.t
    mesa.rodar(1.0)
    na_janela = [t for t, _b in mesa.backend.de(P1) if inicio <= t < inicio + 1.0]
    assert 0 < len(na_janela) <= tv.TETO_POR_CONTROLE
    assert mesa.motor.contadores["recusas_do_teto"] > 0


def test_o_automatico_toca_a_batida_entre_duas_sessoes(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _mesa_g22(monkeypatch, _perfil_g22(triggers={"right": PINO}))
    monkeypatch.setattr(tv, "momentos_ativos", lambda _d: _batida())
    mesa.rodar(2.0)
    batida = _bloco("Weapon", start=2, end=6, force=255)
    off = _bloco("Off")
    for disco in ("left", "right"):
        assert [b for _t, b in mesa.backend.de(P1, disco)][:4] == [batida, off] * 2, disco
    assert mesa.backend.sessoes == [], "a sessão fica entre as batidas"
    mesa.motor.parar(mesa.t)
    assert sorted(u for _t, u in mesa.backend.sessoes) == [P1, P2], "parado, devolve as duas"


def test_o_automatico_da_corrida_vibra_o_freio_depois_de_800_ms(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    corrida = _mesa_g22(monkeypatch, _perfil_g22(estilo="corrida", triggers=AUTOMATICO_G22))
    apertou = corrida.t
    corrida.apertar(P1, "esquerdo")
    corrida.rodar(1.0)
    [(t, bloco)] = corrida.backend.de(P1, "left")
    assert bloco == _bloco("Vibration", position=2, amplitude=3, frequency=15)
    assert 0.8 <= t - apertou <= 0.8 + FOLGA

    assert not tv.receita_do_perfil(
        _perfil_g22(estilo="fps", triggers=AUTOMATICO_G22)).momentos_da_imersao


def test_a_variante_da_corrida_vale_no_momento(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _mesa_g22(monkeypatch, _perfil_g22(triggers={"right": FREIO_DA_CORRIDA}))
    apertou = mesa.t
    mesa.apertar(P1)
    mesa.rodar(1.0)
    [(t, bloco)] = mesa.backend.de(P1)
    assert bloco == _bloco("Vibration", position=2, amplitude=3, frequency=15)
    assert 0.8 <= t - apertou <= 0.8 + FOLGA


def test_o_ritmo_do_tiro_cede_o_lado_que_tem_momento(monkeypatch: pytest.MonkeyPatch) -> None:
    perfil = _perfil_g22(estilo="fps", triggers={"right": RAJADA_MACHINE})
    mesa = _mesa_g22(monkeypatch, perfil)
    receita = mesa.passo.receita_vigente
    assert receita.gatilho_no_ritmo and receita.momentos_da_imersao
    for _ in range(2):
        mesa.apertar(P1)
        mesa.rodar(0.6)
        mesa.soltar(P1)
        mesa.rodar(0.1)
    arma = tv.bloco_do_gatilho(tv.GATILHO_ARMA, receita)
    rajada = tv.bloco_do_gatilho(tv.GATILHO_RAJADA, receita)
    escritos = {b for _t, b in mesa.backend.de(P1, "right")}
    assert escritos == {_bloco("Machine", start=0, end=9, strength=5, frequency=40)}
    assert arma not in escritos and rajada not in escritos


def test_o_motor_parado_devolve_o_que_o_momento_segura(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _mesa_g22(monkeypatch, _perfil_g22(triggers={"right": RAJADA_MACHINE}))
    mesa.apertar(P1)
    mesa.rodar(0.6)
    assert mesa.backend.blocos and not mesa.backend.sessoes
    mesa.motor.parar(mesa.t)
    assert [u for _t, u in mesa.backend.sessoes] == [P1]


STARLIGHT = "AA:BB:CC:00:00:01"


WHITE = "AA:BB:CC:00:00:02"


COSMIC = "AA:BB:CC:00:00:03"


GALACTIC = "AA:BB:CC:00:00:04"


DO_CABO = (STARLIGHT, WHITE)


DO_RADIO = (COSMIC, GALACTIC)


TODOS = (*DO_CABO, *DO_RADIO)


PREFIXO = {STARLIGHT: "input801", WHITE: "input802", COSMIC: "input803", GALACTIC: "input804"}


COR = {
    STARLIGHT: (0, 64, 255),
    WHITE: (255, 255, 255),
    COSMIC: (255, 0, 0),
    GALACTIC: (128, 0, 255),
}


NUMERO = {
    STARLIGHT: (False, False, True, False, False),
    WHITE: (False, True, False, True, False),
    COSMIC: (True, False, True, False, True),
    GALACTIC: (True, True, False, True, True),
}


AZUL_DO_KERNEL = "0 0 128"


class _HandleG23(_FakeHandle):
    def __init__(self, transporte: str) -> None:
        super().__init__(transport_name=transporte)
        self.reports: list[bytes] = []

    def writeReport(self, report: list[int]) -> int:  # noqa: N802
        self.reports.append(bytes(report))
        return len(report)

    def de(self, report_id: int) -> list[bytes]:
        return [r for r in self.reports if r and r[0] == report_id]


def _monta_no(raiz: Path, key: str) -> None:
    prefixo = PREFIXO[key]
    dev = raiz / "devices" / prefixo
    dev.mkdir(parents=True)
    (dev / "uevent").write_text(f"HID_UNIQ={key}\n")
    classe = raiz / "class" / "leds"
    classe.mkdir(parents=True, exist_ok=True)
    indicador = dev / "leds" / f"{prefixo}:rgb:indicator"
    indicador.mkdir(parents=True)
    (indicador / "multi_intensity").write_text(AZUL_DO_KERNEL)
    (indicador / "brightness").write_text("255")
    (classe / indicador.name).symlink_to(indicador)
    for i in range(1, 6):
        luz = dev / "leds" / f"{prefixo}:white:player-{i}"
        luz.mkdir(parents=True)
        (luz / "brightness").write_text("0")
        (classe / luz.name).symlink_to(luz)


class _Espiao:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.escritas: list[tuple[str, str, str]] = []
        original = sysfs_leds.SysfsLedNode._write

        def espiar(path: str, data: str) -> bool:
            ok = original(path, data)
            pasta = Path(path).parent.name
            self.escritas.append((pasta.split(":", 1)[0], Path(path).name, data))
            return ok

        monkeypatch.setattr(sysfs_leds.SysfsLedNode, "_write", staticmethod(espiar))

    def da_barra(self, key: str) -> list[str]:
        return [
            d for p, arq, d in self.escritas
            if p == PREFIXO[key] and arq == "multi_intensity"
        ]

    def do_numero(self, key: str) -> list[str]:
        return [
            d for p, arq, d in self.escritas
            if p == PREFIXO[key] and arq == "brightness"
        ]


@pytest.fixture
def mesa(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[PyDualSenseController, dict[str, _HandleG23], _Espiao, Path]:
    raiz = tmp_path / "sys"
    for key in TODOS:
        _monta_no(raiz, key)
    monkeypatch.setattr(sysfs_leds, "LEDS_ROOT", str(raiz / "class" / "leds"))
    inst = PyDualSenseController(evdev_reader=_null_evdev())
    handles = {key: _HandleG23("USB" if key in DO_CABO else "BT") for key in TODOS}
    inst._handles = dict(handles)  # type: ignore[arg-type]
    inst._primary_key = STARLIGHT
    inst._desired_default = _DesiredOutput(player_led_brightness=1)
    for key in TODOS:
        uniq = inst._key_to_uniq(key)
        assert uniq is not None
        inst._desired_by_uniq[uniq] = _DesiredOutput(led=COR[key], player_leds=NUMERO[key])
    espiao = _Espiao(monkeypatch)
    return inst, handles, espiao, raiz


def _connect(inst: PyDualSenseController) -> None:
    want = [(key, f"/dev/hidraw{i}".encode(), False) for i, key in enumerate(TODOS)]
    with patch.object(
        PyDualSenseController, "_enumerate_device_keys", return_value=want
    ), patch(
        "hefesto_dualsense4unix.integrations.radio_da_mesa.adaptador_por_uniq",
        return_value={},
    ):
        inst.connect()


def _limpar(handles: dict[str, _HandleG23], espiao: _Espiao) -> None:
    espiao.escritas.clear()
    for handle in handles.values():
        handle.reports.clear()


def _no_do(raiz: Path, key: str) -> Path:
    prefixo = PREFIXO[key]
    return raiz / "devices" / prefixo / "leds" / f"{prefixo}:rgb:indicator" / "multi_intensity"


def _texto(rgb: tuple[int, int, int]) -> str:
    return " ".join(str(c) for c in rgb)


def test_o_primeiro_tique_pinta_os_quatro(mesa: Any) -> None:
    inst, handles, _espiao, raiz = mesa
    _connect(inst)
    for key in TODOS:
        assert _no_do(raiz, key).read_text() == _texto(COR[key]), key
    for key in DO_RADIO:
        assert handles[key].de(0x31), f"o rádio de {key} não recebeu o 0x31"


def test_o_segundo_tique_sem_mudanca_nao_escreve_nada(mesa: Any) -> None:
    inst, handles, espiao, _raiz = mesa
    _connect(inst)
    _limpar(handles, espiao)
    _connect(inst)
    assert espiao.escritas == [], (
        "o tique de 30 s reescreveu a classe LED sem a cor ter mudado: cada escrita é um "
        f"output report do kernel (escritas: {espiao.escritas})"
    )
    for key in DO_CABO:
        assert handles[key].de(0x02) == [], f"o brilho do cabo saiu de novo em {key}"
    for key in DO_RADIO:
        assert handles[key].de(0x31) == [], f"o 0x31 saiu de novo em {key}"


def test_o_no_segue_o_mesmo_objeto_entre_os_tiques(mesa: Any) -> None:
    inst, _handles, _espiao, _raiz = mesa
    _connect(inst)
    antes = dict(inst._sysfs)
    _connect(inst)
    for key in TODOS:
        assert inst._sysfs[key] is antes[key], f"o nó de {key} nasceu de novo no tique"


def test_o_kernel_que_perdeu_a_cor_do_radio_ganha_a_cor_de_volta(mesa: Any) -> None:
    inst, handles, espiao, raiz = mesa
    _connect(inst)
    _connect(inst)
    _limpar(handles, espiao)
    _no_do(raiz, COSMIC).write_text(AZUL_DO_KERNEL)
    _connect(inst)
    assert espiao.da_barra(COSMIC) == [_texto(COR[COSMIC])], (
        "a barra ficou no azul do kernel: a divergência lida não fez o nó esquecer "
        f"(escritas: {espiao.escritas})"
    )
    assert len(handles[COSMIC].de(0x31)) == 1, "o rádio não repintou pelo 0x31"
    for key in TODOS:
        if key == COSMIC:
            continue
        assert espiao.da_barra(key) == [], f"{key} foi repintado sem ter perdido nada"
        assert handles[key].reports == [], f"{key} recebeu report sem ter perdido nada"


def test_o_kernel_que_perdeu_a_cor_do_cabo_ganha_a_cor_de_volta(mesa: Any) -> None:
    inst, handles, espiao, raiz = mesa
    _connect(inst)
    _limpar(handles, espiao)
    _no_do(raiz, WHITE).write_text("0 255 0")
    _connect(inst)
    assert espiao.da_barra(WHITE) == [_texto(COR[WHITE])]
    assert espiao.da_barra(STARLIGHT) == []


def test_no_modo_nativo_a_divergencia_repinta_pelo_no_sem_report_cru(mesa: Any) -> None:
    inst, handles, espiao, raiz = mesa
    _connect(inst)
    inst.set_output_mute(True)
    _limpar(handles, espiao)
    _no_do(raiz, GALACTIC).write_text(AZUL_DO_KERNEL)
    _connect(inst)
    assert espiao.da_barra(GALACTIC) == [_texto(COR[GALACTIC])]
    for key in TODOS:
        assert handles[key].reports == [], f"report cru saiu sob o mudo em {key}"


def test_com_o_cache_quente_o_vigia_escreve_barra_e_numero_nos_quatro(mesa: Any) -> None:
    inst, handles, espiao, _raiz = mesa
    _connect(inst)
    _connect(inst)
    _limpar(handles, espiao)
    uniqs = [inst._key_to_uniq(key) for key in TODOS]
    resultado = inst.reafirmar_barra_e_numero([u for u in uniqs if u])
    assert set(resultado) == set(TODOS)
    for key in DO_CABO:
        assert espiao.da_barra(key) == [_texto(COR[key])], key
        assert len(espiao.do_numero(key)) >= 5, f"o número de {key} não foi reescrito"
        assert len(handles[key].de(0x02)) == 1, f"o brilho do cabo não saiu em {key}"
    for key in DO_RADIO:
        assert len(handles[key].de(0x31)) == 1, key


def test_o_brilho_do_cabo_sai_quando_o_degrau_muda(mesa: Any) -> None:
    inst, handles, espiao, _raiz = mesa
    _connect(inst)
    _limpar(handles, espiao)
    inst._desired_default = _DesiredOutput(player_led_brightness=2)
    _connect(inst)
    for key in DO_CABO:
        assert len(handles[key].de(0x02)) == 1, f"o degrau novo não chegou a {key}"


def test_o_handle_novo_ganha_no_novo_e_repinta(mesa: Any) -> None:
    inst, handles, espiao, _raiz = mesa
    _connect(inst)
    antes = dict(inst._sysfs)
    _limpar(handles, espiao)
    novo = _HandleG23("USB")
    inst._handles[WHITE] = novo  # type: ignore[assignment]
    _connect(inst)
    assert inst._sysfs[WHITE] is not antes[WHITE]
    assert espiao.da_barra(WHITE) == [_texto(COR[WHITE])]
    assert inst._sysfs[STARLIGHT] is antes[STARLIGHT]
    assert espiao.da_barra(STARLIGHT) == []


def test_o_numero_tem_memoria_e_o_invalidate_esquece(tmp_path: Path) -> None:
    luzes = []
    for i in range(1, 6):
        d = tmp_path / f"p:white:player-{i}"
        d.mkdir()
        (d / "brightness").write_text("0")
        luzes.append(str(d))
    (tmp_path / "ind").mkdir()
    no = sysfs_leds.SysfsLedNode(str(tmp_path / "ind"), luzes)
    escritas: list[str] = []
    original = no._write

    def contar(path: str, data: str) -> bool:
        escritas.append(path)
        return original(path, data)

    no._write = contar  # type: ignore[method-assign]
    bits = (True, False, True, False, True)
    assert no.set_players(bits)
    assert len(escritas) == 5
    assert no.set_players(bits)
    assert len(escritas) == 5, "o número igual ao último foi reescrito"
    assert no.set_players((False,) * 5)
    assert len(escritas) == 10
    no.invalidate_cache()
    assert no.set_players((False,) * 5)
    assert len(escritas) == 15, "o invalidate_cache não fez o número escrever de novo"


@pytest.mark.parametrize("key", [WHITE, COSMIC])
def test_o_quadro_do_efeito_que_nos_pintamos_nao_conta_como_luz_perdida(
    mesa: Any, key: str
) -> None:
    inst, handles, espiao, raiz = mesa
    _connect(inst)
    _connect(inst)
    uniq = inst._key_to_uniq(key)
    assert uniq is not None
    quadro = (10, 20, 30)
    assert inst.pintar_a_barra_sem_lembrar(uniq, quadro)
    assert _no_do(raiz, key).read_text() == _texto(quadro)
    esqueceu: list[tuple[str, bool]] = []
    original = inst._esquecer_a_luz_que_o_kernel_perdeu

    def contar(k: str, *args: Any) -> bool:
        resultado = original(k, *args)
        esqueceu.append((k, resultado))
        return resultado

    inst._esquecer_a_luz_que_o_kernel_perdeu = contar  # type: ignore[method-assign]
    _limpar(handles, espiao)
    _connect(inst)
    assert (key, True) not in esqueceu, (
        "o quadro do efeito, escrito por nós, virou «lightbar_perdida_repintada» no tique"
    )
    assert espiao.do_numero(key) == [], f"o número de {key} saiu de novo sem ter sido perdido"
    if key in DO_CABO:
        assert handles[key].de(0x02) == [], f"o brilho do cabo saiu de novo em {key}"
    assert espiao.da_barra(key) == [_texto(COR[key])], "a barra não voltou à cor resolvida"


@pytest.mark.parametrize("key", [WHITE, COSMIC], ids=["cabo", "rádio"])
def test_o_efeito_e_o_aviso_de_modo_chegam_a_barra_nos_dois_transportes(
    mesa: Any, key: str
) -> None:
    inst, handles, espiao, _raiz = mesa
    _connect(inst)
    uniq = inst._key_to_uniq(key)
    assert uniq is not None
    _limpar(handles, espiao)

    assert inst.pintar_a_barra_sem_lembrar(uniq, (10, 20, 30))
    assert espiao.da_barra(key) == ["10 20 30"], "luz.lightbar.efeito"
    no_radio = [tuple(r[47:50]) for r in handles[key].de(0x31)]
    assert no_radio == ([(10, 20, 30)] if key in DO_RADIO else []), "luz.lightbar.efeito"

    _limpar(handles, espiao)
    assert inst.piscar_aviso_de_modo((0, 255, 0), aceso_s=0, apagado_s=0) == len(TODOS)
    piscadas = ["0 255 0", "0 0 0"] * bp.AVISO_PISCADAS
    assert espiao.da_barra(key) == [*piscadas, _texto(COR[key])], "luz.lightbar.aviso_de_modo"
    if key in DO_RADIO:
        no_radio = [_texto((r[47], r[48], r[49])) for r in handles[key].de(0x31)]
        assert no_radio == [*piscadas, _texto(COR[key])], "luz.lightbar.aviso_de_modo"


@pytest.mark.parametrize("barramento", ["0003", "0005"], ids=["cabo", "rádio"])
def test_as_luzinhas_do_pro_ficam_graváveis_pela_regra_nos_dois_transportes(
    barramento: str,
) -> None:
    import fnmatch

    regras = (RAIZ / "assets" / "79-external-controller-leds.rules").read_text(encoding="utf-8")
    instancia = f"{barramento}:057E:2009.0007"
    lampadas = [f"{instancia}:green:player-{n}" for n in range(1, 5)] + [f"{instancia}:blue:player-5"]
    do_pro = [
        (padrao, linha) for linha in regras.splitlines() if "DRIVERS==" not in linha
        for padrao in re.findall(r'KERNEL=="([^"]+)"', linha)
    ]
    for lampada in lampadas:
        casam = [linha for padrao, linha in do_pro if fnmatch.fnmatchcase(lampada, padrao)]
        assert len(casam) == 1, f"luz.led_jogador.udev: {lampada} sem regra"
        assert 'RUN+="/bin/chmod 0666 /sys/class/leds/%k/brightness"' in casam[0], (
            "luz.led_jogador.udev"
        )
    assert "uaccess" not in regras, "luz.led_jogador.udev: a escrita não depende da sessão"


PAGINA = "04-iluminacao.html"


UNIQS_G24 = tuple(f"aa:bb:cc:00:00:0{n}" for n in (1, 2, 3, 4))


def _hexa(rgb: Any) -> str:
    return "#{:02X}{:02X}{:02X}".format(*tuple(rgb)[:3])


def _a04() -> Any:
    from hefesto_dualsense4unix.interface.pacotes import a04_iluminacao

    return a04_iluminacao


def _os_plasticos_com_luz() -> list[tuple[str, tuple[int, int, int]]]:
    achados = []
    for cor in TABELA.values():
        luz = tom_da_luz(cor)
        if luz is not None:
            achados.append((cor.nome, luz))
    return achados


def _o_mais_perto_pelo_oraculo(luz: tuple[int, int, int]) -> str:
    melhor, menor = "", 10**9
    for tom in _a04().tons_da_guia():
        d = sum((a - b) ** 2 for a, b in zip(tom, luz, strict=True))
        if d < menor:
            melhor, menor = _hexa(tom), d
    return melhor


def test_a_tabela_tem_plastico_fora_da_guia() -> None:
    guia = set(_a04().tons_da_guia())
    fora = [n for n, luz in _os_plasticos_com_luz() if luz not in guia]
    assert len(fora) >= 5, fora


def test_toda_luz_de_plastico_tem_casa_na_guia() -> None:
    sem_casa = [(n, luz) for n, luz in _os_plasticos_com_luz()
                if _a04().a_casa_da_cor(luz) is None]
    assert not sem_casa, f"plásticos sem casa: {sem_casa}"


def test_a_casa_e_o_tom_mais_perto() -> None:
    erradas = []
    for nome, a_luz in _os_plasticos_com_luz():
        achada = _a04().a_casa_da_cor(a_luz)
        if achada != _o_mais_perto_pelo_oraculo(a_luz):
            erradas.append((nome, a_luz, achada))
    assert not erradas, erradas


@pytest.mark.parametrize(("plastico", "casa"), [
    ("Cosmic Red", "#FF0080"),
    ("Starlight Blue", "#0000FF"),
    ("Galactic Purple", "#8000FF"),
])
def test_a_tabela_do_pedido(plastico: str, casa: str) -> None:
    luz = tom_da_luz_do_nome(plastico)
    assert luz is not None
    assert _a04().a_casa_da_cor(luz) == casa


def test_o_preto_continua_sem_casa() -> None:
    assert _a04().a_casa_da_cor((0, 0, 0)) is None
    assert tom_da_luz_do_nome("Midnight Black") is None


def test_a_cor_que_nao_e_plastico_nem_tom_continua_sem_casa() -> None:
    assert _a04().a_casa_da_cor((0x28, 0x50, 0xB4)) is None


def _contexto(modelos: tuple[str, ...]) -> Any:
    from hefesto_dualsense4unix.interface import pacotes

    conectados, mesa = [], []
    for n, modelo in enumerate(modelos, start=1):
        luz = tom_da_luz_do_nome(modelo) or (255, 255, 255)
        uniq = UNIQS_G24[n - 1]
        conectados.append({
            "uniq": uniq, "player": n, "player_slot": n, "connected": True,
            "transport": "bt", "battery_pct": 90, "is_primary": n == 1,
            "inputs": {}, "lightbar_rgb": list(luz), "lightbar_on": True,
            "brilho_da_barra": 1.0, "modelo": modelo})
        mesa.append({"pref": f"p{n}", "jogador": n, "uniq": uniq, "nome": f"P{n}",
                     "via": "BT", "transporte": "bt", "cor": modelo,
                     "conectado": True})
    return pacotes.Contexto(state={"active_profile": "regua"}, mesa=mesa,
                            conectados=conectados, estados={})


def _marcas(monkeypatch: pytest.MonkeyPatch, modelos: tuple[str, ...]
            ) -> dict[int, dict[str, set[str]]]:
    from hefesto_dualsense4unix.interface import pacotes

    a04 = _a04()
    perfil = {"leds": {"auto_player_colors": True, "lightbar_brightness": 1.0}}
    monkeypatch.setattr(a04.perfil, "ativo", lambda _nome: perfil)
    pacote = pacotes.pacote_da_pagina(PAGINA, _contexto(modelos)) or {}
    colunas = pacote["colunas"]
    tons = [_hexa(t) for t in a04.tons_da_guia()]
    saida: dict[int, dict[str, set[str]]] = {}
    for n in range(1, len(modelos) + 1):
        botoes = [b for b in colunas[UNIQS_G24[n - 1]]["tons"].splitlines() if "<button" in b]
        assert len(botoes) == len(tons)
        on, x = set(), set()
        for tom, botao in zip(tons, botoes, strict=True):
            classes = set(re.search(r'class="([^"]*)"', botao).group(1).split())  # type: ignore[union-attr]
            if "on" in classes:
                on.add(tom)
            if "tomado" in classes:
                x.add(tom)
        saida[n] = {"on": on, "x": x}
    return saida


def test_p1_cosmic_red_e_p2_starlight_blue_tem_um_x_em_cada_fileira(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    m = _marcas(monkeypatch, ("Cosmic Red", "Starlight Blue"))
    assert m[1]["on"] == {"#FF0080"} and m[1]["x"] == {"#0000FF"}
    assert m[2]["on"] == {"#0000FF"} and m[2]["x"] == {"#FF0080"}


def test_dois_plasticos_no_mesmo_tom_dividem_a_casa_sem_x(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert tom_da_luz_do_nome("Cosmic Red") != tom_da_luz_do_nome("Nova Pink")
    m = _marcas(monkeypatch, ("Cosmic Red", "Nova Pink"))
    assert m[1]["on"] == m[2]["on"] == {"#FF0080"}
    assert m[1]["x"] == m[2]["x"] == set()


def test_o_lugar_vazio_nao_marca_nada(monkeypatch: pytest.MonkeyPatch) -> None:
    m = _marcas(monkeypatch, ("Cosmic Red", "Starlight Blue"))
    assert set(m) == {1, 2}


CURVA_MACHINE_GUN_SALVA = [0, 8, 0, 8, 0, 8, 0, 8, 0, 8]


class TestValidatorParams:
    def test_aceita_simples(self) -> None:
        tc = TriggerConfig(mode="Rigid", params=[5, 200])
        assert tc.params == [5, 200]
        assert tc.is_nested is False

    def test_aceita_aninhado_10(self) -> None:
        nested = [[0], [1], [2], [3], [4], [5], [6], [7], [8], [8]]
        tc = TriggerConfig(mode="MultiPositionFeedback", params=nested)
        assert tc.params == nested
        assert tc.is_nested is True

    def test_aceita_aninhado_5(self) -> None:
        nested = [[0, 1], [2, 3], [4, 5], [6, 7], [8, 8]]
        tc = TriggerConfig(mode="MultiPositionFeedback", params=nested)
        assert tc.is_nested is True

    def test_aceita_aninhado_2(self) -> None:
        nested = [[0, 1, 2, 3, 4], [5, 6, 7, 8, 8]]
        tc = TriggerConfig(mode="MultiPositionFeedback", params=nested)
        assert tc.is_nested is True

    def test_aceita_vazio(self) -> None:
        tc = TriggerConfig(mode="Off", params=[])
        assert tc.params == []
        assert tc.is_nested is False

    def test_rejeita_misto_simples_com_lista(self) -> None:
        with pytest.raises(ValidationError) as exc:
            TriggerConfig(mode="MultiPositionFeedback", params=[[1, 2], 3])
        msg = str(exc.value)
        assert "aninhado" in msg or "list[int]" in msg

    def test_rejeita_misto_lista_com_simples(self) -> None:
        with pytest.raises(ValidationError):
            TriggerConfig(mode="Rigid", params=[5, [1, 2]])

    def test_is_nested_false_para_simples(self) -> None:
        tc = TriggerConfig(mode="Rigid", params=[5, 200])
        assert tc.is_nested is False


class TestRoundtripJSON:
    def test_simples_roundtrip(self) -> None:
        tc = TriggerConfig(mode="Galloping", params=[0, 9, 7, 7, 10])
        raw = json.dumps(tc.model_dump())
        restored = TriggerConfig.model_validate(json.loads(raw))
        assert restored.params == tc.params
        assert restored.is_nested is False

    def test_aninhado_roundtrip_10(self) -> None:
        nested = [[0], [1], [2], [3], [4], [5], [6], [7], [8], [8]]
        tc = TriggerConfig(mode="MultiPositionFeedback", params=nested)
        raw = json.dumps(tc.model_dump())
        restored = TriggerConfig.model_validate(json.loads(raw))
        assert restored.params == nested
        assert restored.is_nested is True


class TestFlattenMultiPosition:
    def test_flatten_10_sublistas(self) -> None:
        nested = [[0], [1], [2], [3], [4], [5], [6], [7], [8], [8]]
        flat = _flatten_multi_position(nested)
        assert flat == [0, 1, 2, 3, 4, 5, 6, 7, 8, 8]

    def test_flatten_5_sublistas_pares(self) -> None:
        nested = [[0, 1], [2, 3], [4, 5], [6, 7], [8, 8]]
        flat = _flatten_multi_position(nested)
        assert flat == [0, 1, 2, 3, 4, 5, 6, 7, 8, 8]

    def test_flatten_2_sublistas_quintas(self) -> None:
        nested = [[0, 1, 2, 3, 4], [5, 6, 7, 8, 8]]
        flat = _flatten_multi_position(nested)
        assert flat == [0, 1, 2, 3, 4, 5, 6, 7, 8, 8]

    def test_flatten_rejeita_3_sublistas(self) -> None:
        with pytest.raises(ValueError, match="dimensão 3"):
            _flatten_multi_position([[0], [1], [2]])

    def test_flatten_rejeita_7_sublistas(self) -> None:
        with pytest.raises(ValueError, match="dimensão 7"):
            _flatten_multi_position([[0]] * 7)

    def test_flatten_rejeita_11_sublistas(self) -> None:
        with pytest.raises(ValueError, match="dimensão 11"):
            _flatten_multi_position([[0]] * 11)

    def test_flatten_5_valida_tamanho_sublista(self) -> None:
        with pytest.raises(ValueError, match="precisa exatamente 2"):
            _flatten_multi_position([[0], [1, 2], [3, 4], [5, 6], [7, 8]])

    def test_flatten_2_valida_tamanho_sublista(self) -> None:
        with pytest.raises(ValueError, match="precisa exatamente 5"):
            _flatten_multi_position([[0, 1, 2], [3, 4, 5, 6, 7]])

    def test_flatten_10_rejeita_sublista_vazia(self) -> None:
        with pytest.raises(ValueError, match="vazia"):
            _flatten_multi_position([[0], [], [2], [3], [4], [5], [6], [7], [8], [8]])


class TestBuildFromNameAninhado:
    def test_multi_position_feedback_10(self) -> None:
        nested = [[0], [1], [2], [3], [4], [5], [6], [7], [8], [8]]
        effect = build_from_name("MultiPositionFeedback", nested)
        assert effect.mode == TriggerMode.FEEDBACK
        assert len(effect.forces) == 7

    def test_multi_position_feedback_5(self) -> None:
        nested = [[0, 1], [2, 3], [4, 5], [6, 7], [8, 8]]
        effect = build_from_name("MultiPositionFeedback", nested)
        assert effect.mode == TriggerMode.FEEDBACK

    def test_multi_position_vibration_10(self) -> None:
        nested = [[0], [0], [5], [5], [5], [8], [8], [8], [8], [8]]
        effect = build_from_name("MultiPositionVibration", nested)
        assert effect.mode == TriggerMode.VIBRATION
        assert effect.forces[6] == 40, "o aninhado não guarda frequência: sai o padrão da tela"

    def test_o_padrao_do_aninhado_e_o_da_tela(self) -> None:
        spec = get_spec("MultiPositionVibration")
        assert spec is not None
        tela = next(p for p in spec.params if p.name == "frequency").default
        assert tela == FREQUENCIA_PADRAO_DA_VIBRACAO_POR_POSICAO

    def test_a_tela_nao_oferece_a_frequencia_que_o_efeito_recusa(self) -> None:
        spec = get_spec("MultiPositionVibration")
        assert spec is not None
        barra = next(p for p in spec.params if p.name == "frequency")
        amplitudes = [p.default for p in spec.params if p.name.startswith("pos_")]
        assert any(amplitudes)
        for valor in range(barra.min_value, barra.max_value + 1):
            efeito = build_from_name("MultiPositionVibration", [valor, *amplitudes])
            assert efeito.forces[6] == valor

    def test_efeito_pronto_machine_gun_salvo_aninhado_vibra_a_40(self) -> None:
        nested = [[v] for v in CURVA_MACHINE_GUN_SALVA]
        effect = build_from_name("MultiPositionVibration", nested)
        assert effect.forces[6] == 40

    @pytest.mark.parametrize("cinco", [True, False])
    def test_aninhado_em_cinco_e_em_duas_sublistas_tambem_vibra_a_40(
        self, cinco: bool
    ) -> None:
        nested = (
            [[0, 8], [0, 8], [0, 8], [0, 8], [0, 8]]
            if cinco
            else [[0, 8, 0, 8, 0], [8, 0, 8, 0, 8]]
        )
        assert build_from_name("MultiPositionVibration", nested).forces[6] == 40

    def test_frequencia_explicita_posicional_e_mantida(self) -> None:
        effect = build_from_name("MultiPositionVibration", [25, 0, 8, 0, 8, 0, 8, 0, 8, 0, 8])
        assert effect.forces[6] == 25

    def test_frequencia_explicita_nomeada_e_mantida(self) -> None:
        params = {"frequency": 25, **{f"pos_{i}": 8 for i in range(10)}}
        assert build_from_name("MultiPositionVibration", params).forces[6] == 25

    def test_nomeado_sem_frequencia_recebe_o_padrao_da_tela(self) -> None:
        params = {f"pos_{i}": 8 for i in range(10)}
        assert build_from_name("MultiPositionVibration", params).forces[6] == 40

    def test_amplitude_com_frequencia_zero_explicita_levanta(self) -> None:
        with pytest.raises(ValueError, match="frequency 0"):
            build_from_name("MultiPositionVibration", [0, 0, 8, 0, 8, 0, 8, 0, 8, 0, 8])

    def test_simples_ainda_funciona(self) -> None:
        effect = build_from_name("Galloping", [0, 9, 7, 7, 10])
        assert effect.forces == (0, 9, 7, 7, 10, 0, 0)

    def test_aninhado_rejeita_em_modo_nao_multi(self) -> None:
        with pytest.raises(ValueError, match="aninhado só é aceito"):
            build_from_name("Rigid", [[5], [200]])

    def test_dict_ainda_funciona(self) -> None:
        from hefesto_dualsense4unix.core.trigger_effects import rigid

        effect = build_from_name("Rigid", {"position": 5, "force": 200})
        assert effect.forces == rigid(5, 200).forces
        assert effect.mode == TriggerMode.FEEDBACK


_SPEC_POR_NOME = {p.name: p for p in (*PRESETS, *PRESETS_ANTIGOS)}


FABRICAS_DE_01_08 = frozenset({"SemiAutoGun", "AutoGun", "Pulse"})


def _efeito_com_os_padroes(nome: str, *, pela_fabrica: bool = False):
    spec = _SPEC_POR_NOME[nome]
    padroes = [p.default for p in spec.params]
    if pela_fabrica:
        return PRESET_FACTORIES[nome](*padroes)
    return build_from_name(nome, padroes)


SENSACAO_APROVADA: dict[str, tuple[int, tuple[int, ...]]] = {
    "Bow": (0x26, (1, 7, 192, 224, 0, 0, 0)),
    "Galloping": (0x26, (0, 9, 7, 7, 10, 0, 0)),
    "Machine": (0x26, (0xFC, 0x03, 0xC0, 0xB6, 0x6D, 0x1B, 40)),
    "SemiAutoGun": (0x26, (3, 6, 160, 0, 0, 0, 0)),
    "AutoGun": (0x26, (2, 192, 60, 0, 0, 0, 0)),
    "Pulse": (0x02, (0, 0, 0, 0, 0, 0, 0)),
}


@pytest.mark.parametrize("nome", sorted(SENSACAO_APROVADA))
def test_a_sensacao_que_o_usuario_aprovou_nao_muda_um_byte(nome: str) -> None:
    esperado_modo, esperado_forces = SENSACAO_APROVADA[nome]
    efeito = _efeito_com_os_padroes(nome, pela_fabrica=nome in FABRICAS_DE_01_08)

    assert int(efeito.mode) == esperado_modo, (
        f"{nome}: o modo mudou de 0x{esperado_modo:02X} para "
        f"0x{int(efeito.mode):02X} — a sensação aprovada mudou junto"
    )
    assert tuple(int(f) for f in efeito.forces) == esperado_forces, (
        f"{nome}: os parâmetros mudaram. Estes bytes são o que a mão "
        "aprovou em 01/08 — se a refatoração precisa mudá-los, é a "
        "refatoração que está errada"
    )


BLOCOS_DE_08_10: dict[str, tuple[int, tuple[int, ...]]] = {
    "Weapon": (0x25, (0x24, 0x00, 0x05, 0, 0, 0, 0)),
    "PulseB": (0x25, (0x84, 0x00, 0x05, 0, 0, 0, 0)),
    "PulseA": (0x22, (0x84, 0x00, 0x2D, 0, 0, 0, 0)),
}


@pytest.mark.parametrize("nome", sorted(BLOCOS_DE_08_10))
def test_o_disparo_e_os_pulsos_mandam_o_modo_que_o_controle_le(nome: str) -> None:
    esperado_modo, esperado_forces = BLOCOS_DE_08_10[nome]
    efeito = _efeito_com_os_padroes(nome)
    assert int(efeito.mode) == esperado_modo, nome
    assert tuple(int(f) for f in efeito.forces) == esperado_forces, nome


def test_a_enum_carrega_os_nomes_da_sony_sobre_os_mesmos_valores() -> None:
    assert TriggerMode.RIGID_B == 0x05
    assert TriggerMode.DESLIGADO_OFICIAL == 0x05
    assert TriggerMode.RIGID_B is TriggerMode.DESLIGADO_OFICIAL

    assert TriggerMode.FEEDBACK == 0x21
    assert TriggerMode.WEAPON == 0x25
    assert TriggerMode.VIBRATION == 0x26
    assert TriggerMode.BOW == 0x22
    assert TriggerMode.GALLOPING == 0x23
    assert TriggerMode.MACHINE == 0x27

    assert TriggerMode.RIGID_A is TriggerMode.FEEDBACK
    assert TriggerMode.RIGID_AB is TriggerMode.WEAPON
    assert TriggerMode.PULSE_AB is TriggerMode.VIBRATION
    assert TriggerMode.PULSE_A is TriggerMode.BOW


def test_os_modos_de_depuracao_sao_recusados() -> None:
    assert frozenset({0xFC, 0xFD, 0xFE}) == MODOS_DE_DEPURACAO
    assert not hasattr(TriggerMode, "CALIBRATION")

    for modo in sorted(MODOS_DE_DEPURACAO):
        with pytest.raises(ValueError, match="depuração"):
            custom(modo, (0, 0, 0, 0, 0, 0, 0))

    assert int(custom(0x26, (1, 2, 3, 4, 5, 6, 7)).mode) == 0x26


MODO_ESPERADO_DOS_MORTOS: dict[str, int] = {
    "Rigid": 0x21,
    "SimpleRigid": 0x21,
    "Feedback": 0x21,
    "Resistance": 0x21,
    "SlopeFeedback": 0x21,
    "MultiPositionFeedback": 0x21,
    "MultiPositionVibration": 0x26,
}


@pytest.mark.parametrize("nome", sorted(MODO_ESPERADO_DOS_MORTOS))
def test_os_sete_mortos_deixam_de_mandar_off_ou_lixo(nome: str) -> None:
    efeito = _efeito_com_os_padroes(nome)
    modo = int(efeito.mode)

    assert modo != 0x05, f"{nome} continua mandando OFF"
    assert modo == MODO_ESPERADO_DOS_MORTOS[nome], (
        f"{nome} manda 0x{modo:02X}, esperado "
        f"0x{MODO_ESPERADO_DOS_MORTOS[nome]:02X}"
    )


@pytest.mark.parametrize("nome", sorted(MODO_ESPERADO_DOS_MORTOS))
def test_os_modos_oficiais_recebem_bitmask_de_zonas_nao_vazio(nome: str) -> None:
    efeito = _efeito_com_os_padroes(nome)
    zonas = int(efeito.forces[0]) | (int(efeito.forces[1]) << 8)

    assert zonas != 0, (
        f"{nome}: o bitmask de zonas ativas saiu ZERADO. Com o modo oficial e "
        "nenhuma zona ativa, o firmware não faz nada — que é exatamente o que "
        "se sentiu"
    )


def test_a_forca_e_codificada_como_forca_menos_um_em_tres_bits() -> None:
    from hefesto_dualsense4unix.core.trigger_effects import multi_position_feedback

    efeito = multi_position_feedback([8] + [0] * 9)
    zonas = int(efeito.forces[0]) | (int(efeito.forces[1]) << 8)
    forcas = (
        int(efeito.forces[2])
        | (int(efeito.forces[3]) << 8)
        | (int(efeito.forces[4]) << 16)
        | (int(efeito.forces[5]) << 24)
    )

    assert zonas == 0b1, "só a posição 0 está ativa"
    assert forcas & 0x07 == 7, "força 8 vira 7 nos três bits (8 - 1)"

    efeito_min = multi_position_feedback([1] + [0] * 9)
    zonas_min = int(efeito_min.forces[0]) | (int(efeito_min.forces[1]) << 8)
    forcas_min = int(efeito_min.forces[2])

    assert zonas_min == 0b1, "a zona continua ATIVA com força 1"
    assert forcas_min & 0x07 == 0, "força 1 vira 0 (1 - 1)"


def test_a_frequencia_da_vibracao_vai_para_o_byte_9() -> None:
    from hefesto_dualsense4unix.core.trigger_effects import multi_position_vibration

    efeito = multi_position_vibration(97, [4] + [0] * 9)

    assert int(efeito.mode) == 0x26
    assert int(efeito.forces[6]) == 97, (
        "a frequência do Vibration oficial mora no byte 9 do bloco, que é "
        "`forces[6]` — e é o único slot que chega lá"
    )


@pytest.mark.parametrize("nome", sorted(_SPEC_POR_NOME))
def test_todo_preset_aceita_os_proprios_parametros_pelo_nome(nome: str) -> None:
    spec = _SPEC_POR_NOME[nome]
    if not spec.params:
        return
    params = {p.name: p.default for p in spec.params}
    build_from_name(nome, params)


def test_o_raw_recusa_quando_o_daemon_esta_vivo(monkeypatch, capsys) -> None:
    import typer

    from hefesto_dualsense4unix.cli import cmd_test

    monkeypatch.setattr(
        "hefesto_dualsense4unix.app.ipc_bridge.pedir_ao_servico",
        lambda *_a, **_k: Desfecho(ATENDEU, {"connected": True}),
    )
    tocou_o_hardware: list[object] = []
    monkeypatch.setattr(
        cmd_test, "_apply_on_hardware", lambda acao: tocou_o_hardware.append(acao)
    )

    with pytest.raises(typer.Exit) as saida:
        cmd_test.cmd_trigger(
            side="right", mode="38", params="1,2,3,4,5,6,7", raw=True
        )

    assert saida.value.exit_code == 1
    assert tocou_o_hardware == [], (
        "o --raw NÃO pode chegar ao hardware com o daemon vivo — é a disputa "
        "pelo hidraw que invalida toda medição feita assim"
    )
    impresso = capsys.readouterr().out
    assert "recusado" in impresso
    assert "hidraw" in impresso, "a recusa tem de dizer POR QUÊ"


def test_o_raw_funciona_com_o_daemon_parado(monkeypatch) -> None:
    from hefesto_dualsense4unix.cli import cmd_test

    monkeypatch.setattr(
        "hefesto_dualsense4unix.app.ipc_bridge.pedir_ao_servico",
        lambda *_a, **_k: Desfecho(PARADO),
    )
    aplicados: list[object] = []
    monkeypatch.setattr(
        cmd_test, "_apply_on_hardware", lambda acao: aplicados.append(acao)
    )

    cmd_test.cmd_trigger(side="right", mode="38", params="1,2,3,4,5,6,7", raw=True)

    assert len(aplicados) == 1, "com o daemon parado o --raw chega ao hardware"


def test_a_metralhadora_antiga_de_seis_valores_continua_abrindo() -> None:
    esperado = build_from_name("Machine", [0, 9, 3, 50])
    assert build_from_name("Machine", [0, 9, 3, 3, 50, 8]) == esperado
    nomeado = {"start": 0, "end": 9, "amp_a": 3, "amp_b": 3, "frequency": 50, "period": 8}
    assert build_from_name("Machine", nomeado) == esperado
    assert build_from_name("Machine", [1, 8, 200, 150, 20, 10]) == build_from_name(
        "Machine", [1, 8, 8, 20]
    )


def test_a_metralhadora_da_tela_nao_tem_mais_o_que_o_efeito_nao_le() -> None:
    spec = _SPEC_POR_NOME["Machine"]
    assert [(p.name, p.min_value, p.max_value) for p in spec.params] == [
        ("start", 0, 8), ("end", 1, 9), ("strength", 1, 8), ("frequency", 1, 255),
    ]


def _perfil_com_trigger(left: TriggerConfig) -> Profile:
    return Profile(
        name="teste-z4-conversor",
        match=MatchCriteria(window_class=["steam_app_0"]),
        priority=1,
        triggers=TriggersConfig(left=left, right=TriggerConfig(mode="Off", params=[])),
    )


def _params_para_disco(nome_preset: str, flat: list[int]) -> list[int] | list[list[int]]:
    if nome_preset == "MultiPositionFeedback":
        return [[v] for v in flat]
    if nome_preset == "MultiPositionVibration":
        return [[v] for v in flat[1:]]
    return flat


class TestOsDezenoveModosEntramEVoltam:
    @pytest.mark.parametrize(
        "spec", (*PRESETS, *PRESETS_ANTIGOS),
        ids=[s.name for s in (*PRESETS, *PRESETS_ANTIGOS)],
    )
    def test_o_modo_sobrevive_ao_ciclo_do_conversor(self, spec: TriggerPresetSpec) -> None:
        valores = {p.name: p.default for p in spec.params}
        flat = preset_to_positional_params(spec, valores)
        params_disco = _params_para_disco(spec.name, flat)

        perfil = _perfil_com_trigger(TriggerConfig(mode=spec.name, params=params_disco))
        draft = DraftConfig.from_profile(perfil)
        relido = draft.to_profile(perfil.name, priority=perfil.priority)

        antes = build_from_name(spec.name, params_disco)
        depois = build_from_name(relido.triggers.left.mode, relido.triggers.left.params)
        assert antes == depois, (
            f"{spec.name}: o efeito do gatilho mudou no ciclo — "
            f"antes={antes!r} depois={depois!r}"
        )

    def test_a_lista_tem_dezenove_hoje(self) -> None:
        assert (len(PRESETS), len(PRESETS_ANTIGOS)) == (11, 8), (
            f"trigger_specs tem {len(PRESETS)} modos na tela e {len(PRESETS_ANTIGOS)} chaves "
            "antigas — a sprint dos acionamentos fixou 11 e 8"
        )
