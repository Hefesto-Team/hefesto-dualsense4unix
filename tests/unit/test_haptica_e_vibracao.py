from __future__ import annotations

import json
import pytest
import asyncio
import errno
import fcntl
import math
import time
import importlib.util
import fnmatch
import itertools
import os
import queue
import re
import structlog
import threading
import pathlib
import sys
import array as array_h5
import struct
import hashlib
import numpy as np
import structlog.testing
import socket
import tempfile
from pathlib import Path
from types import SimpleNamespace, ModuleType, MappingProxyType
from unittest.mock import MagicMock
from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.evdev_reader import EvdevReader
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.lifecycle import APLICADO, Daemon, DaemonConfig
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems.rumble import (
    escrever_rumble_no_dono, reassert_rumble, silenciar_dono_abandonado, pares_fixados,
    RUMBLE_APLICADO, RUMBLE_PARADO, RUMBLE_RECUSADO_MODO_NATIVO, RUMBLE_SOLTO_NO_MODO_NATIVO,
    RUMBLE_POLICY_MULT,
)
from hefesto_dualsense4unix.profiles.manager import (
    ProfileManager, _controllers_na_economia, _controllers_to_rumble_scales,
)
from collections.abc import Callable, Iterator, MutableMapping, Sequence
from itertools import pairwise
from typing import Any, ClassVar
from hefesto_dualsense4unix.core.events import EventBus, TOPICOS_RESERVADOS, EventTopic
from hefesto_dualsense4unix.daemon import connection as conn, ganho_da_haptica, state_store
from hefesto_dualsense4unix.daemon.subsystems import (
    chegada as ch, alto_falante as af_h3, diario_do_corpo as dc, padroes_de_vibracao as pv,
    tato_vivo as tv, alto_falante as mod, gamepad as gp, alto_falante as af_h14,
    alto_falante as af_h15, gatilho_do_jogo as gj, telemetria_do_jogo as tj_h19,
    alto_falante as af_sub, tato_vivo, luz_animada as luz,
)
from hefesto_dualsense4unix.integrations.cor_do_plastico import cor_do_nome
from hefesto_dualsense4unix.profiles import (
    estilos_de_jogo as ej, formas_de_haptica as fh, schema, formas_de_haptica as formas,
    loader as loader_module, o_padrao_do_computador as opc, formas_de_haptica,
    efeitos_de_imersao as ei, efeitos_de_luz as el,
)
from hefesto_dualsense4unix.core.formas_do_endereco import formas_do_endereco
from hefesto_dualsense4unix.integrations import (
    alto_falante_bt as af, endpoint_de_haptica as eh, transiente_do_jogo as tj,
    alto_falante_bt as afb, haptica_bt, haptica_do_cabo as hc, envelope_da_haptica as eh_h17,
    alto_falante_bt, classe_do_rumble as classes, quem_o_jogo_le as qjl,
)
from tests.unit import (
    porta_de_mentira as porta, pactl_json_de_mentira as pj,
    apoio_a_aba_vibracao_tem_o_sensor_haptico_e_dois_testes as _apoio_a_aba_vibracao_tem_o_sensor_haptico_e_dois_testes,
)
from tests.unit.apoio_a_haptica_chega_a_quem_entra_depois import (
    _P1, _P2, _P3, _P4, _chave, _Controle, _instancias, _Mesa, _no_cabo, mesa,  # noqa: F401
)
from array import array
from tests.unit.apoio_no_modo_xbox_a_haptica_fina import (
    _MARCA, _QUATRO, _Mundo, _no_cabo_os_quatro, _no_radio_os_quatro, _tocador as _tocador_h5, _Tocador, mesa as mesa_h5,  # noqa: F401
    mundo, _APARELHOS, _Backend, _no_cabo as _no_cabo_h12, _P1 as _P1_H22, _P2 as _P2_H22,  # noqa: F401
    mesa as mesa_h22,  # noqa: F401
)
from hefesto_dualsense4unix.interface import regua_do_mockup as _regua
from hefesto_dualsense4unix.integrations.haptica_bt import ConversorDeHaptica
from dataclasses import dataclass, field
from hefesto_dualsense4unix.testing import FakeController
from tests.unit.apoio_a_haptica_por_audio_e_o_alto_falante_chegam_ao_radio import (
    FORJA, MESA, MOTOR, VOZ, Mesa, no_do,
)
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager
from hefesto_dualsense4unix.integrations.uhid_gamepad import UhidDualSense
from hefesto_dualsense4unix.integrations.uinput_gamepad import UinputGamepad
from hefesto_dualsense4unix.profiles.schema import (
    LedsConfig, MatchAny, Profile, RumbleConfig, HAPTICA_PCT_PADRAO, MOTOR_PCT_PADRAO,
    ControllerOverrides, ControllerRumbleOverride, HAPTICA_FATOR_MAX, HAPTICA_PCT_MAX,
    fator_da_haptica, EfeitoDaLuz,
)
from hefesto_dualsense4unix.profiles.loader import save_profile
from hefesto_dualsense4unix.profiles.o_padrao_do_computador import o_que_vale
from hefesto_dualsense4unix.utils import xdg_paths, logging_config as lc
from tests.unit.apoio_cada_motor_tem_o_seu_multiplicador import BRANCO, _Handlers
from hefesto_dualsense4unix.cli import cmd_doctor, ipc_client
from hefesto_dualsense4unix.integrations.haptica_do_cabo import (
    HapticaDoCabo, RotaDoCabo, chave_do_aparelho,
)
from hefesto_dualsense4unix.daemon.ganho_da_haptica import GanhoDaHaptica
from hefesto_dualsense4unix.integrations.audio_ks_dualsense import MARCA_DO_LACO_DO_CABO
from hefesto_dualsense4unix.profiles.estilos_de_jogo import POR_CHAVE, ESTILOS
from hefesto_dualsense4unix.mods.manifesto import TOPICOS_DE_LEITURA, permissao_valida
from hefesto_dualsense4unix.mods.porta import CODE_SEM_PERMISSAO, Porta
from tests.unit.apelidos_de_mentira import ApelidosQueLembram, de_volta
from tests.unit.apoio_a_forca_da_vibracao_de_cada_controle_sai_de_um_funil_so import (
    UNIQS, _Mesa as _MesaH17,
)
from tests.unit.apoio_haptica_por_radio_01_a_ponte_troca_de_modo import (
    _Controle as _ControleH17, _EndpointDeMentira, _PonteDeMentira,
)
from structlog.testing import capture_logs
from tests.unit.apoio_o_gatilho_toca_o_tipo_no_lado_dele import (
    CABO, NATIVO, OITO_BITDO, P, PRO, RADIO_COM_PONTE, RADIO_SEM_PONTE, SONY, XBOX,
    _Mesa as _MesaH23, _pad,
)
from tests.unit.apoio_a_aba_vibracao_tem_o_sensor_haptico_e_dois_testes import com_toque  # noqa: F401
from hefesto_dualsense4unix.integrations.quem_o_jogo_le import ENV_DO_JOGO, pids_de_jogo
from hefesto_dualsense4unix.core.rumble import _effective_mult
from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.daemon.subsystems import alto_falante as sub_af
from hefesto_dualsense4unix.daemon.subsystems import gamepad
from hefesto_dualsense4unix.daemon.subsystems import luz_animada as la
from hefesto_dualsense4unix.integrations import canal_do_microfone as canal
from hefesto_dualsense4unix.integrations import dualsense_bt_audio as dba
from hefesto_dualsense4unix.integrations import endpoint_de_haptica as ep
from hefesto_dualsense4unix.integrations import hidraw_broker_client as broker
from hefesto_dualsense4unix.integrations import laco_de_audio
from hefesto_dualsense4unix.integrations import pad_usb
from hefesto_dualsense4unix.integrations import porta_do_som
from hefesto_dualsense4unix.integrations import uinput_gamepad
from hefesto_dualsense4unix.integrations import uinput_mouse
from hefesto_dualsense4unix.integrations import usb_pai
from hefesto_dualsense4unix.profiles import loader
import shutil


FIXTURE = (Path(__file__).resolve().parents[1] / "fixtures" / "state_full_quatro_controles.json")


def _uniqs_da_mesa_cheia() -> list[str]:
    dados = json.loads(FIXTURE.read_text(encoding="utf-8"))
    uniqs = [c["uniq"] for c in dados["controllers"]]
    assert len(uniqs) == 4
    return uniqs


def _key_de(uniq: str) -> str:
    return ":".join(uniq[i : i + 2] for i in range(0, 12, 2)).upper()


class _FakeHandle:
    def __init__(self) -> None:
        self.connected = True
        self.conType = type("CT", (), {"name": "USB"})()
        self.motors: list[tuple[str, int]] = []

    def setLeftMotor(self, intensity: int) -> None:  # noqa: N802
        self.motors.append(("left", intensity))

    def setRightMotor(self, intensity: int) -> None:  # noqa: N802
        self.motors.append(("right", intensity))


def _null_evdev() -> EvdevReader:
    reader = EvdevReader(device_path=None)
    reader._device_path = None
    return reader


class _MesaH9:
    def __init__(self, tmp_path: Path) -> None:
        self.uniqs = _uniqs_da_mesa_cheia()
        self.backend = PyDualSenseController(evdev_reader=_null_evdev())
        self.handles = {u: _FakeHandle() for u in self.uniqs}
        self.backend._handles = {_key_de(u): h for u, h in self.handles.items()}  # type: ignore[assignment]
        self.backend._primary_key = _key_de(self.uniqs[0])

        self.store = StateStore()
        self.store.update_controller_state(
            ControllerState(battery_pct=100, l2_raw=0, r2_raw=0, connected=True, transport="usb"))
        self.config = DaemonConfig()
        self.config.rumble_policy = "balanceado"

        self.daemon = MagicMock()
        self.daemon.config = self.config
        self.daemon.store = self.store
        self.daemon.controller = self.backend
        self.daemon._rumble_engine = None
        self.daemon._last_auto_mult = 1.0
        self.daemon._last_auto_change_at = 0.0

        self.server = IpcServer(
            controller=self.backend,
            store=self.store,
            profile_manager=ProfileManager(controller=self.backend, store=self.store),
            socket_path=tmp_path / "mesa_cheia_05.sock",
            daemon=self.daemon,
        )

    def indice_de(self, uniq: str) -> int:
        return self.uniqs.index(uniq)

    async def alvo(self, uniq: str) -> None:
        await self.server._handle_controller_target_set({"index": self.indice_de(uniq)})

    def motores_de(self, uniq: str) -> list[tuple[str, int]]:
        return self.handles[uniq].motors

    def limpar_motores(self) -> None:
        for handle in self.handles.values():
            handle.motors.clear()

    def ticks(self, quantos: int = 3) -> None:
        for i in range(quantos):
            reassert_rumble(self.daemon, float(i))

    def daemon_de_verdade(self) -> Daemon:
        return Daemon(controller=self.backend, store=self.store, config=self.config)


@pytest.fixture
def mesa_h9(tmp_path: Path) -> _MesaH9:
    return _MesaH9(tmp_path)


class TestOParFixadoNaoMigra:
    @pytest.mark.asyncio
    async def test_trocar_o_seletor_nao_leva_o_valor_do_dois_para_o_tres(
        self, mesa_h9: _MesaH9
    ) -> None:
        dois, tres = mesa_h9.uniqs[1], mesa_h9.uniqs[2]

        await mesa_h9.alvo(dois)
        await mesa_h9.server._handle_rumble_set({"weak": 160, "strong": 220})
        assert mesa_h9.motores_de(dois)

        await mesa_h9.alvo(tres)
        mesa_h9.limpar_motores()
        mesa_h9.ticks()

        assert mesa_h9.motores_de(tres) == []
        assert mesa_h9.motores_de(dois) == [("left", 220), ("right", 160)] * 3

    @pytest.mark.asyncio
    async def test_o_dono_fica_gravado_no_gesto(self, mesa_h9: _MesaH9) -> None:
        dois = mesa_h9.uniqs[1]
        await mesa_h9.alvo(dois)
        await mesa_h9.server._handle_rumble_set({"weak": 160, "strong": 220})
        assert mesa_h9.config.rumble_active == (160, 220)
        assert mesa_h9.config.rumble_active_uniq == dois

    @pytest.mark.asyncio
    async def test_o_silencio_deliberado_tambem_tem_dono(self, mesa_h9: _MesaH9) -> None:
        dois, tres = mesa_h9.uniqs[1], mesa_h9.uniqs[2]
        await mesa_h9.alvo(dois)
        await mesa_h9.server._handle_rumble_stop({})
        assert mesa_h9.config.rumble_active == (0, 0)
        assert mesa_h9.config.rumble_active_uniq == dois

        await mesa_h9.alvo(tres)
        mesa_h9.limpar_motores()
        mesa_h9.ticks()
        assert mesa_h9.motores_de(tres) == []


class TestOsCasosQueNaoMudam:
    @pytest.mark.asyncio
    async def test_com_o_alvo_em_todos_o_reassert_continua_broadcast(
        self, mesa_h9: _MesaH9
    ) -> None:
        await mesa_h9.server._handle_controller_target_set({"index": None})
        await mesa_h9.server._handle_rumble_set({"weak": 100, "strong": 200})
        assert mesa_h9.config.rumble_active_uniq is None
        mesa_h9.limpar_motores()
        mesa_h9.ticks(1)
        for uniq in mesa_h9.uniqs:
            assert mesa_h9.motores_de(uniq) == [("left", 200), ("right", 100)]

    @pytest.mark.asyncio
    async def test_devolver_ao_jogo_esquece_o_dono(self, mesa_h9: _MesaH9) -> None:
        dois = mesa_h9.uniqs[1]
        await mesa_h9.alvo(dois)
        await mesa_h9.server._handle_rumble_set({"weak": 160, "strong": 220})
        await mesa_h9.server._handle_rumble_passthrough({"enabled": True})
        assert mesa_h9.config.rumble_active is None
        assert mesa_h9.config.rumble_active_uniq is None
        mesa_h9.limpar_motores()
        mesa_h9.ticks()
        for uniq in mesa_h9.uniqs:
            assert mesa_h9.motores_de(uniq) == []


class TestODonoQueSaiDaMesa:
    @pytest.mark.asyncio
    async def test_dono_desconectado_nao_vira_broadcast(self, mesa_h9: _MesaH9) -> None:
        dois = mesa_h9.uniqs[1]
        await mesa_h9.alvo(dois)
        await mesa_h9.server._handle_rumble_set({"weak": 160, "strong": 220})

        del mesa_h9.backend._handles[_key_de(dois)]
        mesa_h9.limpar_motores()
        mesa_h9.ticks()
        for uniq in mesa_h9.uniqs:
            if uniq == dois:
                continue
            assert mesa_h9.motores_de(uniq) == []

    @pytest.mark.asyncio
    async def test_quando_o_dono_volta_o_proximo_tick_o_reencontra(
        self, mesa_h9: _MesaH9
    ) -> None:
        dois = mesa_h9.uniqs[1]
        await mesa_h9.alvo(dois)
        await mesa_h9.server._handle_rumble_set({"weak": 160, "strong": 220})

        handle = mesa_h9.backend._handles.pop(_key_de(dois))
        mesa_h9.ticks(1)
        mesa_h9.backend._handles[_key_de(dois)] = handle
        mesa_h9.limpar_motores()
        mesa_h9.ticks(1)
        assert mesa_h9.motores_de(dois) == [("left", 220), ("right", 160)]


class TestEscreverRumbleNoDono:
    def test_sem_dono_cai_no_set_rumble(self) -> None:
        chamadas: list[tuple[int, int]] = []
        controller = SimpleNamespace(
            set_rumble=lambda weak, strong: chamadas.append((weak, strong)),
            set_rumble_for=lambda uniq, weak, strong: pytest.fail(
                "sem dono não se mira ninguém"
            ),
        )
        escrever_rumble_no_dono(controller, None, 10, 20)
        assert chamadas == [(10, 20)]

    def test_backend_sem_a_rota_por_mac_cai_no_historico(self) -> None:
        chamadas: list[tuple[int, int]] = []
        controller = SimpleNamespace(
            set_rumble=lambda weak, strong: chamadas.append((weak, strong))
        )
        escrever_rumble_no_dono(controller, "aabbcc000003", 10, 20)
        assert chamadas == [(10, 20)]

    def test_com_dono_nao_chama_o_broadcast_nem_quando_o_mac_falha(self) -> None:
        controller = SimpleNamespace(
            set_rumble=lambda weak, strong: pytest.fail(
                "MAC que não casa não vira broadcast — é no-op"
            ),
            set_rumble_for=lambda uniq, weak, strong: False,
        )
        escrever_rumble_no_dono(controller, "aabbcc0000ff", 10, 20)


class TestATrocaDePoliticaNaoTrocaDeControle:
    @pytest.mark.asyncio
    async def test_trocar_para_max_reescala_no_dono_e_nao_no_seletor(
        self, mesa_h9: _MesaH9
    ) -> None:
        dois, tres = mesa_h9.uniqs[1], mesa_h9.uniqs[2]
        await mesa_h9.alvo(dois)
        await mesa_h9.server._handle_rumble_set({"weak": 160, "strong": 220})
        await mesa_h9.alvo(tres)

        daemon = mesa_h9.daemon_de_verdade()
        mesa_h9.limpar_motores()
        assert daemon.apply_profile_rumble_policy("max") == APLICADO

        assert mesa_h9.motores_de(tres) == []
        assert mesa_h9.motores_de(dois) == [("left", 255), ("right", 240)]


class TestSoltarOParEsqueceODono:
    @pytest.mark.asyncio
    async def test_o_release_do_modo_nativo_esquece_o_dono(
        self, mesa_h9: _MesaH9
    ) -> None:
        dois = mesa_h9.uniqs[1]
        await mesa_h9.alvo(dois)
        await mesa_h9.server._handle_rumble_set({"weak": 160, "strong": 220})
        assert mesa_h9.config.rumble_active_uniq == dois

        mesa_h9.daemon_de_verdade()._release_controller_to_game()
        assert mesa_h9.config.rumble_active is None
        assert mesa_h9.config.rumble_active_uniq is None

    @pytest.mark.asyncio
    async def test_o_passthrough_do_perfil_esquece_o_dono(
        self, mesa_h9: _MesaH9
    ) -> None:
        dois = mesa_h9.uniqs[1]
        await mesa_h9.alvo(dois)
        await mesa_h9.server._handle_rumble_set({"weak": 160, "strong": 220})

        mesa_h9.daemon_de_verdade().apply_profile_rumble_passthrough(True)
        assert mesa_h9.config.rumble_active is None
        assert mesa_h9.config.rumble_active_uniq is None

    @pytest.mark.asyncio
    async def test_o_silencio_deliberado_conserva_par_e_dono(
        self, mesa_h9: _MesaH9
    ) -> None:
        dois = mesa_h9.uniqs[1]
        await mesa_h9.alvo(dois)
        await mesa_h9.server._handle_rumble_stop({})

        mesa_h9.daemon_de_verdade().apply_profile_rumble_passthrough(True)
        assert mesa_h9.config.rumble_active == (0, 0)
        assert mesa_h9.config.rumble_active_uniq == dois


class TestOAbandonadoTemRotaDeVolta:
    @pytest.mark.asyncio
    async def test_o_parar_mirado_no_tres_cala_o_dois_que_estava_vibrando(
        self, mesa_h9: _MesaH9
    ) -> None:
        dois, tres = mesa_h9.uniqs[1], mesa_h9.uniqs[2]

        await mesa_h9.alvo(dois)
        await mesa_h9.server._handle_rumble_set({"weak": 160, "strong": 220})
        mesa_h9.ticks(2)
        await mesa_h9.alvo(tres)

        mesa_h9.limpar_motores()
        await mesa_h9.server._handle_rumble_stop({})
        assert mesa_h9.motores_de(dois) == [("left", 0), ("right", 0)]
        assert mesa_h9.motores_de(tres) == [("left", 0), ("right", 0)]

        mesa_h9.limpar_motores()
        await mesa_h9.alvo(dois)
        mesa_h9.ticks(3)
        assert mesa_h9.motores_de(dois) == []

    @pytest.mark.asyncio
    async def test_o_set_mirado_no_tres_cala_o_dois_pelo_poll_loop(
        self, mesa_h9: _MesaH9
    ) -> None:
        dois, tres = mesa_h9.uniqs[1], mesa_h9.uniqs[2]

        await mesa_h9.alvo(dois)
        await mesa_h9.server._handle_rumble_set({"weak": 160, "strong": 220})
        mesa_h9.ticks(2)
        await mesa_h9.alvo(tres)

        mesa_h9.limpar_motores()
        await mesa_h9.server._handle_rumble_set({"weak": 40, "strong": 90})
        mesa_h9.ticks(3)
        assert mesa_h9.motores_de(dois) == [("left", 0), ("right", 0)]
        assert mesa_h9.motores_de(tres) == [("left", 90), ("right", 40)] * 4


class TestOResgateNaoPiscaQuemNaoFoiAbandonado:
    @pytest.mark.asyncio
    async def test_o_dono_que_nao_muda_nunca_recebe_um_zero(
        self, mesa_h9: _MesaH9
    ) -> None:
        dois = mesa_h9.uniqs[1]
        await mesa_h9.alvo(dois)
        await mesa_h9.server._handle_rumble_set({"weak": 160, "strong": 220})
        mesa_h9.limpar_motores()
        mesa_h9.ticks(5)
        assert mesa_h9.motores_de(dois) == [("left", 220), ("right", 160)] * 5

    @pytest.mark.asyncio
    async def test_trocar_para_todos_nao_zera_ninguem_antes_do_broadcast(
        self, mesa_h9: _MesaH9
    ) -> None:
        dois = mesa_h9.uniqs[1]
        await mesa_h9.alvo(dois)
        await mesa_h9.server._handle_rumble_set({"weak": 160, "strong": 220})
        mesa_h9.ticks(2)

        await mesa_h9.server._handle_controller_target_set({"index": None})
        mesa_h9.limpar_motores()
        await mesa_h9.server._handle_rumble_set({"weak": 10, "strong": 20})
        mesa_h9.ticks(2)
        for uniq in mesa_h9.uniqs:
            assert mesa_h9.motores_de(uniq) == [("left", 20), ("right", 10)] * 3


class TestSilenciarDonoAbandonado:
    def test_sem_abandonado_nao_escreve(self) -> None:
        controller = SimpleNamespace(
            set_rumble=lambda weak, strong: pytest.fail("não há a quem voltar"),
            set_rumble_for=lambda uniq, weak, strong: pytest.fail(
                "não há a quem voltar"
            ),
        )
        assert silenciar_dono_abandonado(controller, None, "aabbcc000003") is False

    def test_o_mesmo_dono_nao_leva_zero(self) -> None:
        controller = SimpleNamespace(
            set_rumble=lambda weak, strong: pytest.fail("o par já reescreve nele"),
            set_rumble_for=lambda uniq, weak, strong: pytest.fail(
                "o par já reescreve nele"
            ),
        )
        assert (silenciar_dono_abandonado(controller, "aabbcc000003", "aabbcc000003") is False)

    def test_abandonado_de_verdade_leva_os_zeros_por_mac(self) -> None:
        miradas: list[tuple[str, int, int]] = []
        controller = SimpleNamespace(
            set_rumble=lambda weak, strong: pytest.fail("com dono não há broadcast"),
            set_rumble_for=lambda uniq, weak, strong: (
                miradas.append((uniq, weak, strong)) or True
            ),
        )
        assert (silenciar_dono_abandonado(controller, "aabbcc000003", "aabbcc0000f0") is True)
        assert miradas == [("aabbcc000003", 0, 0)]


AZUL, BRANCO_H1, VERMELHO, ROXO = (f"aa:bb:cc:00:00:{n:02x}" for n in (0x11, 0x12, 0x13, 0x14))


COR_DE = {AZUL: "Starlight Blue", BRANCO_H1: "White", VERMELHO: "Cosmic Red", ROXO: "Galactic Purple"}


NOTA_DE = {AZUL: 150, BRANCO_H1: 165, VERMELHO: 180, ROXO: 195}


LUZ_DE = {AZUL: (40, 80, 255), BRANCO_H1: (240, 240, 240), VERMELHO: (255, 30, 30),
          ROXO: (170, 60, 255)}


class _MesaH1:
    def __init__(self, na_mesa: tuple[str, ...] = (AZUL, BRANCO_H1, VERMELHO, ROXO)) -> None:
        self.na_mesa = frozenset(na_mesa)
        self.vale = True
        self.do_jogo: set[tuple[str, str]] = set()
        self.registro: list[tuple[str, str, Any]] = []
        self.dormiu: list[float] = []
        self.daemon = SimpleNamespace(identity_registry=SimpleNamespace(
            identidade_de_fabrica=lambda uniq: SimpleNamespace(cor=cor_do_nome(COR_DE[uniq]))))

    def pontas(self) -> ch.PontasDaChegada:
        def anotar(canal: str) -> Any:
            def _f(uniq: str, *resto: Any) -> bool:
                self.registro.append((canal, uniq, resto))
                return True
            return _f

        return ch.PontasDaChegada(
            pode=lambda: self.vale,
            conectados=lambda: self.na_mesa,
            jogo_escreve=lambda uniq, canal: (uniq, canal) in self.do_jogo,
            nota=lambda uniq: ch.nota_da_unidade(self.daemon, uniq),
            cor=lambda uniq: LUZ_DE[uniq],
            pintar=anotar("luz"),
            devolver_a_luz=lambda: self.registro.append(("luz-devolvida", "", ())),
            tocar=anotar("toque"),
            clicar=anotar("gatilho"),
            soltar_o_clique=anotar("gatilho-solto"),
            dormir=self.dormiu.append,
        )

    def canais(self, uniq: str) -> set[str]:
        return {c for c, u, _ in self.registro if u == uniq and c in ("luz", "toque", "gatilho")}


def _daemon(mesa: _MesaH1) -> Any:
    return SimpleNamespace(
        _chegada=ch.Chegada(mesa.pontas()), _registro_de_gatilhos=None,
        identity_registry=mesa.daemon.identity_registry)


def _chegar(daemon: Any, *uniqs: str) -> int:
    agora = {f"k{n}": u for n, u in enumerate(uniqs)}
    return int(conn.anunciar_a_chegada(daemon, {}, agora))


def _devidos(daemon: Any, depois_s: float) -> list[str]:
    registro = conn.registro_de_gatilhos_de(daemon)
    return [g.nome for g, _ in registro.devidos(time.monotonic() + depois_s)]


def _disparar(daemon: Any) -> None:
    for gatilho, _ in conn.registro_de_gatilhos_de(daemon).devidos(time.monotonic() + 3600):
        gatilho.tarefa()


def test_uma_chegada_por_conexao_e_reconectar_toca_de_novo() -> None:
    mesa = _MesaH1()
    daemon = _daemon(mesa)
    assert _chegar(daemon, AZUL, BRANCO_H1, VERMELHO, ROXO) == 4
    _disparar(daemon)
    for uniq in (AZUL, BRANCO_H1, VERMELHO, ROXO):
        assert mesa.canais(uniq) == {"luz", "toque", "gatilho"}
    assert sum(1 for c, *_ in mesa.registro if c == "toque") == 4
    mesa.registro.clear()
    _disparar(daemon)
    assert mesa.registro == []
    assert _chegar(daemon, VERMELHO) == 1
    _disparar(daemon)
    assert mesa.canais(VERMELHO) == {"luz", "toque", "gatilho"}
    assert mesa.canais(AZUL) == set()


@pytest.mark.parametrize("estilo", [e.chave for e in ej.ESTILOS])
def test_a_chegada_vale_em_todo_estilo_menos_o_personalizado(estilo: str) -> None:
    assert ch.a_chegada_vale(estilo, False) is (estilo != "personalizado")
    assert ch.a_chegada_vale(estilo, True) is False


def test_sem_estilo_a_chegada_nao_toca() -> None:
    assert ch.a_chegada_vale(None, False) is False
    mesa = _MesaH1()
    mesa.vale = False
    daemon = _daemon(mesa)
    _chegar(daemon, AZUL)
    _disparar(daemon)
    assert mesa.registro == []


def test_o_controle_que_saiu_antes_da_hora_nao_ganha_chegada() -> None:
    mesa = _MesaH1(na_mesa=(AZUL,))
    daemon = _daemon(mesa)
    _chegar(daemon, AZUL, ROXO)
    _disparar(daemon)
    assert mesa.canais(AZUL) and not mesa.canais(ROXO)


def test_a_chegada_espera_a_rajada_da_steam_e_depois_toca_os_tres_canais() -> None:
    mesa = _MesaH1(na_mesa=(AZUL,))
    daemon = _daemon(mesa)
    _chegar(daemon, AZUL)
    assert ch.ESPERA_S >= 3.9
    assert _devidos(daemon, ch.ESPERA_S - 0.5) == []
    assert mesa.registro == []
    registro = conn.registro_de_gatilhos_de(daemon)
    for gatilho, _ in registro.devidos(time.monotonic() + ch.ESPERA_S + 0.5):
        assert gatilho.nome == ch.NOME_DO_GATILHO
        gatilho.tarefa()
    assert mesa.canais(AZUL) == {"luz", "toque", "gatilho"}


def test_um_controle_novo_re_adia_a_chegada_dos_que_ja_esperavam() -> None:
    mesa = _MesaH1()
    daemon = _daemon(mesa)
    _chegar(daemon, AZUL)
    gatilho = conn.registro_de_gatilhos_de(daemon).obter(ch.NOME_DO_GATILHO)
    assert gatilho is not None
    primeiro = gatilho.falta_para_disparar(time.monotonic())
    _chegar(daemon, BRANCO_H1)
    assert gatilho.eventos_armados == 2
    assert gatilho.falta_para_disparar(time.monotonic()) is not None
    assert primeiro is not None and primeiro <= ch.ESPERA_S


def test_a_luz_sobe_em_degraus_e_nunca_pisca() -> None:
    mesa = _MesaH1(na_mesa=(AZUL,))
    daemon = _daemon(mesa)
    _chegar(daemon, AZUL)
    _disparar(daemon)
    quadros = [r[2][0] for r in mesa.registro if r[0] == "luz"]
    assert len(quadros) == len(ch.BRILHOS_DA_SUBIDA)
    assert quadros[-1] == LUZ_DE[AZUL]
    assert all(a[0] <= b[0] and a[1] <= b[1] and a[2] <= b[2] for a, b in pairwise(quadros))
    assert mesa.registro[-1][0] in ("luz-devolvida", "gatilho-solto")
    assert any(c == "luz-devolvida" for c, *_ in mesa.registro)
    assert sum(mesa.dormiu) <= 1.0


def _potencia(onda: Any, hz: int) -> float:
    re = sum(x * math.cos(2 * math.pi * hz * i / fh.TAXA) for i, x in enumerate(onda))
    im = sum(x * math.sin(2 * math.pi * hz * i / fh.TAXA) for i, x in enumerate(onda))
    return float(re * re + im * im)


def test_a_nota_e_da_cor_do_plastico_e_as_quatro_sao_distintas() -> None:
    mesa = _MesaH1()
    notas = {u: ch.nota_da_unidade(mesa.daemon, u) for u in (AZUL, BRANCO_H1, VERMELHO, ROXO)}
    assert notas == NOTA_DE
    assert len(set(notas.values())) == 4
    for hz in NOTA_DE.values():
        onda = fh.amostras(fh.forma_da_nota(hz), 1.0, ch.DURACAO_DO_TOQUE_MS)
        outras = [h for h in fh.NOTAS_DA_ASSINATURA if h != hz]
        assert all(_potencia(onda, hz) > 3 * _potencia(onda, o) for o in outras)


@pytest.mark.parametrize("ordem", [(AZUL, BRANCO_H1, VERMELHO, ROXO), (ROXO, VERMELHO, BRANCO_H1, AZUL)])
def test_trocar_o_jogador_de_lugar_nao_muda_a_nota(ordem: tuple[str, ...]) -> None:
    mesa = _MesaH1()
    daemon = _daemon(mesa)
    _chegar(daemon, *ordem)
    _disparar(daemon)
    formas = {u: resto[-1] for c, u, resto in mesa.registro if c == "toque"}
    assert formas == {u: fh.forma_da_nota(NOTA_DE[u]) for u in ordem}


def test_cor_sem_nota_toca_o_toque_de_sempre() -> None:
    daemon = SimpleNamespace(identity_registry=SimpleNamespace(
        identidade_de_fabrica=lambda uniq: SimpleNamespace(cor=cor_do_nome("Midnight Black"))))
    assert ch.nota_da_unidade(daemon, AZUL) is None
    assert fh.forma_da_nota(None) == fh.TOQUE
    sem_fabrica = SimpleNamespace(identity_registry=SimpleNamespace(
        identidade_de_fabrica=lambda uniq: None))
    assert ch.nota_da_unidade(sem_fabrica, AZUL) is None


def test_a_assinatura_nao_vira_escolha_da_tela() -> None:
    assert not set(fh.ASSINATURAS) & set(fh.ESCOLHAS)
    assert not set(fh.ASSINATURAS) & set(fh.FORMAS)


def test_com_o_gatilho_escrito_pelo_jogo_a_chegada_nao_escreve_o_gatilho() -> None:
    mesa = _MesaH1(na_mesa=(AZUL, BRANCO_H1))
    mesa.do_jogo = {(AZUL, "gatilho")}
    daemon = _daemon(mesa)
    _chegar(daemon, AZUL, BRANCO_H1)
    _disparar(daemon)
    assert mesa.canais(AZUL) == {"luz", "toque"}
    assert mesa.canais(BRANCO_H1) == {"luz", "toque", "gatilho"}
    assert not any(c.startswith("gatilho") and u == AZUL for c, u, _ in mesa.registro)


def test_com_a_luz_escrita_pelo_jogo_a_chegada_nao_pinta() -> None:
    mesa = _MesaH1(na_mesa=(AZUL,))
    mesa.do_jogo = {(AZUL, "luz")}
    daemon = _daemon(mesa)
    _chegar(daemon, AZUL)
    _disparar(daemon)
    assert mesa.canais(AZUL) == {"toque", "gatilho"}
    assert not any(c.startswith("luz") for c, *_ in mesa.registro)


def test_o_clique_do_gatilho_e_o_clique_mouse_e_sai_na_hora() -> None:

    bloco = tv.bloco_do_clique()
    assert len(bloco) == 11 and any(bloco[1:])
    mesa = _MesaH1(na_mesa=(AZUL,))
    daemon = _daemon(mesa)
    _chegar(daemon, AZUL)
    _disparar(daemon)
    ordem = [c for c, u, _ in mesa.registro if c.startswith("gatilho")]
    assert ordem == ["gatilho", "gatilho-solto"]


class _Controlador:
    def __init__(self) -> None:
        self.online = False
        self.alvos: dict[str, str | None] = {}

    def connect(self) -> None:
        pass

    def is_connected(self) -> bool:
        return self.online

    def get_transport(self) -> str:
        return "bt"

    def alvos_conectados(self) -> dict[str, str | None]:
        return dict(self.alvos)


class _Vigia:
    def __init__(self) -> None:
        self._mudou = False

    def acordar(self) -> None:
        self._mudou = True

    def poll(self) -> bool:
        mudou, self._mudou = self._mudou, False
        return mudou


class _DaemonDoLaco:
    def __init__(self, mesa: _MesaH1, controle: _Controlador) -> None:
        self.controller = controle
        self.bus = EventBus()
        self.config = SimpleNamespace()
        self._stop_event = asyncio.Event()
        self._registro_de_gatilhos: Any = None
        self._chegada = ch.Chegada(mesa.pontas())
        self.identity_registry = mesa.daemon.identity_registry

    def _is_stopping(self) -> bool:
        return self._stop_event.is_set()

    async def _run_blocking(self, fn: Callable[..., Any], *args: Any) -> Any:
        return fn(*args)

    def _arm_input_grace(self) -> None:
        pass


async def _ate(cond: Callable[[], bool], prazo: float = 3.0) -> None:
    fim = asyncio.get_running_loop().time() + prazo
    while not cond():
        assert asyncio.get_running_loop().time() < fim
        await asyncio.sleep(0.005)


@pytest.mark.asyncio
async def test_o_laco_anuncia_o_primeiro_controle_e_os_que_chegam_depois(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(conn, "RECONNECT_PROBE_INTERVAL_SEC", 0.01)
    monkeypatch.setattr(conn, "RECONNECT_HOTPLUG_POLL_INTERVAL_SEC", 0.01)
    monkeypatch.setattr(conn, "RECONNECT_ONLINE_CHECK_INTERVAL_SEC", 30.0)
    monkeypatch.setattr(conn, "PASSO_ENQUANTO_O_GATILHO_ESTA_ARMADO_SEC", 0.01)
    monkeypatch.setattr(ch, "ESPERA_S", 0.05)
    mesa = _MesaH1(na_mesa=(AZUL, BRANCO_H1))
    controle = _Controlador()
    daemon: Any = _DaemonDoLaco(mesa, controle)
    vigia = _Vigia()
    laco = asyncio.create_task(conn.reconnect_loop(daemon, input_watch=vigia))
    try:
        registro = conn.registro_de_gatilhos_de(daemon)
        await _ate(lambda: registro.obter(ch.NOME_DO_GATILHO) is not None)
        gatilho = registro.obter(ch.NOME_DO_GATILHO)
        assert gatilho is not None and gatilho.atraso_s == ch.ESPERA_S
        controle.online, controle.alvos = True, {"k1": AZUL}
        vigia.acordar()
        await _ate(lambda: mesa.canais(AZUL) == {"luz", "toque", "gatilho"})
        controle.alvos = {"k1": AZUL, "k2": BRANCO_H1}
        vigia.acordar()
        await _ate(lambda: mesa.canais(BRANCO_H1) == {"luz", "toque", "gatilho"})
        assert sum(1 for c, u, _ in mesa.registro if c == "toque" and u == AZUL) == 1
    finally:
        daemon._stop_event.set()
        await laco


@pytest.mark.asyncio
async def test_a_subida_do_daemon_toca_todos_que_ja_estavam(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(conn, "RECONNECT_PROBE_INTERVAL_SEC", 0.01)
    monkeypatch.setattr(conn, "RECONNECT_HOTPLUG_POLL_INTERVAL_SEC", 0.01)
    monkeypatch.setattr(conn, "RECONNECT_ONLINE_CHECK_INTERVAL_SEC", 30.0)
    monkeypatch.setattr(conn, "PASSO_ENQUANTO_O_GATILHO_ESTA_ARMADO_SEC", 0.01)
    monkeypatch.setattr(ch, "ESPERA_S", 0.05)
    quatro = (AZUL, BRANCO_H1, VERMELHO, ROXO)
    mesa = _MesaH1(na_mesa=quatro)
    controle = _Controlador()
    controle.online, controle.alvos = True, {f"k{n}": u for n, u in enumerate(quatro)}
    daemon: Any = _DaemonDoLaco(mesa, controle)
    vigia = _Vigia()
    laco = asyncio.create_task(conn.reconnect_loop(daemon, input_watch=vigia))
    try:
        registro = conn.registro_de_gatilhos_de(daemon)
        await _ate(lambda: registro.obter(ch.NOME_DO_GATILHO) is not None)
        gatilho = registro.obter(ch.NOME_DO_GATILHO)
        assert gatilho is not None and gatilho.atraso_s == ch.ESPERA_S
        await _ate(lambda: all(mesa.canais(u) == {"luz", "toque", "gatilho"} for u in quatro))
        assert sorted(u for c, u, _ in mesa.registro if c == "toque") == sorted(quatro)
        mesa.registro.clear()
        controle.alvos = {**{f"k{n}": u for n, u in enumerate(quatro) if u != AZUL}, "k9": AZUL}
        vigia.acordar()
        await asyncio.sleep(0.3)
        assert [u for c, u, _ in mesa.registro if c == "toque"] == []
    finally:
        daemon._stop_event.set()
        await laco


def test_durante_a_subida_o_laco_da_luz_animada_nao_pinta_a_barra() -> None:

    mesa = _MesaH1(na_mesa=(AZUL,))
    daemon = _daemon(mesa)
    do_laco: list[tuple[str, Any]] = []
    animada = la.LuzAnimada(lambda u, c: do_laco.append((u, c)), lambda _u: None)
    passo = la.Passo(daemon, animada)
    plano = {AZUL: la.PlanoDoControle(EfeitoDaLuz("respirar", (LUZ_DE[AZUL],), 5), 1.0)}
    relogio = [0.0]
    segurados: list[frozenset[str]] = []

    def um_quadro_do_laco(_s: float) -> None:
        relogio[0] += 0.12
        segurados.append(ch.segurando_a_luz(daemon))
        animada.tique(relogio[0], plano, frozenset(), passo._quem_tem_outro_dono())

    daemon._chegada._pontas.dormir = um_quadro_do_laco
    assert animada.tique(0.0, plano) == 1
    do_laco.clear()
    _chegar(daemon, AZUL)
    _disparar(daemon)
    assert len(segurados) == len(ch.BRILHOS_DA_SUBIDA)
    assert all(s == frozenset({AZUL}) for s in segurados)
    assert do_laco == []
    assert ch.segurando_a_luz(daemon) == frozenset()
    assert animada.tique(relogio[0] + 0.2, plano) == 1


def test_a_subida_que_falha_no_meio_devolve_a_barra_ao_laco() -> None:
    mesa = _MesaH1(na_mesa=(AZUL,))
    daemon = _daemon(mesa)

    def cai(_s: float) -> None:
        raise RuntimeError("o rádio caiu")

    daemon._chegada._pontas.dormir = cai
    _chegar(daemon, AZUL)
    with pytest.raises(RuntimeError):
        _disparar(daemon)
    assert ch.segurando_a_luz(daemon) == frozenset()


def test_sem_chegada_montada_ninguem_segura_a_luz() -> None:
    assert ch.segurando_a_luz(SimpleNamespace()) == frozenset()


def _toque_do_tiro(estilo: str | None, escolha: str | None = fh.DO_ESTILO,
                   uniqs: tuple[str, ...] = (AZUL, BRANCO_H1, VERMELHO, ROXO)) -> dict[str, str]:

    mesa = _MesaH1()
    feitos: list[tuple[Any, ...]] = []
    atuador = tv.AtuadorDaHaptica(
        lambda *a: feitos.append(a) or True, None, lambda _u: escolha, lambda: estilo, None,
        lambda uniq: ch.nota_da_unidade(mesa.daemon, uniq))
    receita = tv.Receita(vibracao_por_tiro=True)
    for uniq in uniqs:
        atuador.escrever(tv.Evento(0.0, uniq, tv.TIPO_RUMBLE, tv.LADO_ESQUERDO, 1.0), receita, 0.0)
    return {a[0]: (a[4] if len(a) > 4 else fh.TOQUE) for a in feitos}


def test_o_toque_do_tiro_toca_na_nota_de_cada_controle() -> None:
    formas = _toque_do_tiro("fps")
    assert formas == {u: fh.forma_da_nota(NOTA_DE[u]) for u in (AZUL, BRANCO_H1, VERMELHO, ROXO)}
    assert len(set(formas.values())) == 4


@pytest.mark.parametrize("estilo", ["personalizado", None])
def test_no_personalizado_e_sem_estilo_o_toque_e_o_de_sempre(estilo: str | None) -> None:
    assert set(_toque_do_tiro(estilo).values()) == {fh.TOQUE}


def test_a_forma_que_nao_e_o_toque_nao_ganha_nota() -> None:
    assert set(_toque_do_tiro("fps", fh.IMPACTO).values()) == {fh.IMPACTO}
    assert set(_toque_do_tiro("luta").values()) == {fh.IMPACTO}


def test_a_producao_liga_a_nota_da_unidade_ao_toque_do_tiro(
        monkeypatch: pytest.MonkeyPatch) -> None:

    mesa = _MesaH1()
    tocados: list[tuple[Any, ...]] = []
    alto = SimpleNamespace(tocar_o_toque=lambda *a: tocados.append(a) or True)
    daemon = SimpleNamespace(
        _alto_falante_subsystem=alto, identity_registry=mesa.daemon.identity_registry,
        controller=None)
    monkeypatch.setattr(tv, "estilo_ativo", lambda _d: "fps")
    monkeypatch.setattr(tv, "_controle_na_economia", lambda _u: False)
    motor = tv.TatoVivo([])
    motor.escolhas = {ROXO.replace(":", "").lower(): fh.DO_ESTILO}
    monkeypatch.setattr(tv, "motor_do", lambda _d: motor)
    atuador = next(a for a in tv.atuadores_de_producao(daemon)
                   if isinstance(a, tv.AtuadorDaHaptica))
    atuador.escrever(tv.Evento(0.0, ROXO, tv.TIPO_RUMBLE, tv.LADO_ESQUERDO, 1.0),
                     tv.Receita(vibracao_por_tiro=True), 0.0)
    assert [(a[0], a[4]) for a in tocados] == [(ROXO, "toque-195")]


class _BackendH1:
    def __init__(self) -> None:
        self.feito: list[tuple[str, tuple[Any, ...]]] = []
        self._game_output_by_uniq: dict[str, Any] = {}
        self._game_triggers_by_uniq: dict[str, Any] = {}

    def alvos_conectados(self) -> dict[str, str | None]:
        return {"k1": AZUL, "k2": None}

    def resolved_led_for(self, uniq: str) -> tuple[int, int, int] | None:
        return LUZ_DE.get(uniq)

    def pintar_a_barra_sem_lembrar(self, uniq: str, rgb: tuple[int, int, int]) -> bool:
        self.feito.append(("pintar", (uniq, rgb)))
        return True

    def reassert_resolved_outputs(self, *, verify: bool = False) -> None:
        self.feito.append(("devolver", ()))

    def set_game_trigger_for(self, uniq: str, side: str, block: bytes) -> bool:
        self.feito.append(("clicar", (uniq, side, block)))
        return True

    def soltar_o_gatilho_do_jogo_for(self, uniq: str, side: str, bloco: bytes) -> bool:
        self.feito.append(("soltar", (uniq, side, bloco)))
        return True


def test_as_pontas_de_producao_chegam_ao_backend_e_ao_tocador(
        monkeypatch: pytest.MonkeyPatch) -> None:

    backend = _BackendH1()
    tocados: list[tuple[Any, ...]] = []
    mesa = _MesaH1()
    daemon = SimpleNamespace(
        controller=backend, identity_registry=mesa.daemon.identity_registry,
        _alto_falante_subsystem=SimpleNamespace(tocar_o_toque=lambda *a: tocados.append(a) or True),
        is_native_mode=lambda: False)
    monkeypatch.setattr(tv, "estilo_ativo", lambda _d: "fps")
    chegada = ch.Chegada(ch.pontas_de_producao(daemon))
    chegada._pontas.dormir = lambda _s: None
    chegada.chegou(AZUL)
    feito = chegada.tocar()
    assert feito == {AZUL: {"luz": True, "toque": True, "gatilho": True}}
    assert tocados == [(AZUL, ch.ENERGIA_DO_TOQUE, "centro", ch.DURACAO_DO_TOQUE_MS, "toque-150")]
    nomes = [n for n, _ in backend.feito]
    assert nomes == ["clicar", *["pintar"] * len(ch.BRILHOS_DA_SUBIDA), "devolver", "soltar"]
    bloco = tv.bloco_do_clique()
    assert backend.feito[0][1] == (AZUL, "right", bloco)
    assert backend.feito[-1][1] == (AZUL, "right", bloco)
    assert backend.feito[-3][1] == (AZUL, LUZ_DE[AZUL])


def test_as_pontas_de_producao_cedem_ao_que_o_jogo_escreveu(
        monkeypatch: pytest.MonkeyPatch) -> None:

    backend = _BackendH1()
    chave = AZUL.replace(":", "")
    backend._game_output_by_uniq[chave] = SimpleNamespace(
        led=(1, 2, 3), trigger_left=None, trigger_right=None)
    backend._game_triggers_by_uniq[chave] = {"right": b"\x21"}
    mesa = _MesaH1()
    daemon = SimpleNamespace(
        controller=backend, identity_registry=mesa.daemon.identity_registry,
        _alto_falante_subsystem=SimpleNamespace(tocar_o_toque=lambda *a: True),
        is_native_mode=lambda: False)
    monkeypatch.setattr(tv, "estilo_ativo", lambda _d: "fps")
    chegada = ch.Chegada(ch.pontas_de_producao(daemon))
    chegada._pontas.dormir = lambda _s: None
    chegada.chegou(AZUL)
    assert chegada.tocar() == {AZUL: {"luz": False, "toque": True, "gatilho": False}}
    assert backend.feito == []


def test_as_pontas_de_producao_nao_tocam_no_modo_nativo(monkeypatch: pytest.MonkeyPatch) -> None:

    backend = _BackendH1()
    daemon = SimpleNamespace(
        controller=backend, identity_registry=_MesaH1().daemon.identity_registry,
        _alto_falante_subsystem=None, is_native_mode=lambda: True)
    monkeypatch.setattr(tv, "estilo_ativo", lambda _d: "fps")
    chegada = ch.Chegada(ch.pontas_de_producao(daemon))
    chegada.chegou(AZUL)
    assert chegada.tocar() == {}
    assert backend.feito == []


def _rabo_hex(uniq: str) -> str:
    digitos = "".join(ch for ch in uniq.lower() if ch in "0123456789abcdef")
    return digitos[-6:]


RAIZ = Path(__file__).resolve().parents[2]


def _o_no(m: _Mesa, uniq: str) -> dict[str, Any]:
    (no,) = m.servidor.do_nome(eh.nome_do_endpoint(uniq))
    return no


def _identidade(m: _Mesa, uniq: str) -> tuple[str, str, str]:
    no = _o_no(m, uniq)
    return (str(no["nome"]), str(no["mid"]), str(no["props"]["sysfs.path"]))


def test_renumerar_a_mesa_nao_troca_o_endpoint_a_ponte_nem_o_laco(
    mesa: _Mesa,
) -> None:
    p1 = _no_cabo(mesa, _P1, 1, "3-8", 28)
    p2, p3 = _Controle(_P2, "bt", "/dev/hidraw2"), _Controle(_P3, "bt", "/dev/hidraw3")
    mesa.assentos.update({_P2: 2, _P3: 3})
    mesa.servidor.jogo_em.update(eh.nome_do_endpoint(u) for u in (_P1, _P2, _P3))
    mesa.volta(p1, p2, p3)
    antes = _identidade(mesa, _P3)
    ponte_do_p3 = mesa.sub._pontes[_P3]
    assert mesa.sub._endpoint_da_ponte[_P3] == eh.nome_do_endpoint(_P3)
    ligacoes = list(mesa.lacos.ligacoes)
    mesa.assentos[_P3] = 2
    mesa.volta(p1, p3)
    mesa.volta(p1, p3)
    assert _identidade(mesa, _P3) == antes
    assert mesa.sub._pontes[_P3] is ponte_do_p3 and not ponte_do_p3.desceu
    assert mesa.sub._endpoint_da_ponte[_P3] == eh.nome_do_endpoint(_P3)
    assert mesa.lacos.ligacoes == ligacoes
    assert mesa.servidor.quedas == []
    assert eh.nome_do_endpoint(_P2) in mesa.servidor.nossos()


def test_o_aparelho_que_passa_do_cabo_ao_radio_fica_com_o_endpoint(
    mesa: _Mesa,
) -> None:
    mesa.servidor.jogo_em.add(eh.nome_do_endpoint(_P1))
    mesa.volta(_no_cabo(mesa, _P1, 1, "3-8", 28))
    antes = _identidade(mesa, _P1)
    assert _chave(_P1) in mesa.lacos.vivos
    mesa.volta(_Controle(_P1, "bt", "/dev/hidraw7"))
    assert _identidade(mesa, _P1) == antes
    assert _chave(_P1) not in mesa.lacos.vivos
    assert (eh.nome_do_endpoint(_P1), "haptica") in mesa.lidos
    assert mesa.servidor.quedas == []


_COM_FORMA = ("aa:bb:cc:12:34:56", "aa:bb:cc:ab:cd:ef", "02:fe:00:5e:a3:c9")


def _o_portao_das_formas() -> ModuleType:
    caminho = RAIZ / "scripts" / "check_endereco_de_radio.py"
    spec = importlib.util.spec_from_file_location("check_endereco_de_radio", caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.mark.parametrize("uniq", _COM_FORMA)
def test_o_nome_do_endpoint_nao_carrega_pedaco_do_endereco(uniq: str) -> None:
    portao = _o_portao_das_formas()
    nome = eh.nome_do_endpoint(uniq)
    assert nome and all(agulha in nome for agulha in eh.AGULHAS)
    baixo = nome.lower()
    pedacos = formas_do_endereco(uniq)
    assert pedacos
    assert not [p for p in pedacos if p.lower() in baixo]
    assert _rabo_hex(uniq) not in baixo
    assert portao.acusa_no(nome) == []
    assert portao.acusa_serial(nome) == [] and portao.acusa_mac(nome) == []
    assert eh.nome_do_endpoint(uniq.upper().replace(":", "")) == nome


def test_quatro_aparelhos_quatro_nomes() -> None:
    nomes = {eh.nome_do_endpoint(u) for u in (_P1, _P2, _P3, _P4, *_COM_FORMA)}
    assert len(nomes) == 7 and "" not in nomes


class ServidorQueGuarda:
    def __init__(self) -> None:
        self.nos: dict[str, dict[str, str]] = {}
        self._id = 500

    def __call__(self, argv: list[str]) -> str | None:
        from tests.unit.apoio_a_haptica_chega_a_quem_entra_depois import _props_do_argumento

        a = list(argv)
        if a[:2] != ["pactl", "load-module"]:
            return ""
        nome = next(
            (x.split("=", 1)[1] for x in a if x.startswith(("sink_name=", "source_name="))), ""
        )
        self.nos[nome] = next(
            (
                _props_do_argumento(x)
                for x in a
                if x.startswith(("sink_properties=", "source_properties="))
            ),
            {},
        )
        self._id += 1
        return f"{self._id}\n"

    def lancar(self, argv: list[str]) -> object:
        from tests.unit.pactl_json_de_mentira import FilhoDeMentira, fonte_do_conf

        nome, _fifo, props = fonte_do_conf(argv[2])
        self.nos[nome] = props
        return FilhoDeMentira(argv)


_MESA = tuple(f"aa:bb:cc:00:00:2{i}" for i in range(1, 5))


_ASSENTOS = dict(zip(_MESA, (3, 1, 4, 2), strict=True))


@pytest.mark.parametrize("uniq", _MESA)
def test_os_tres_nos_do_controle_dizem_o_aparelho(
    uniq: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:

    servidor = ServidorQueGuarda()
    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", _ASSENTOS.get)
    monkeypatch.setattr(dba, "_rodar", servidor)
    monkeypatch.setattr(dba, "_lancar_o_filho", servidor.lancar)
    monkeypatch.setattr(dba, "_ESPERA_PELA_FIFO_S", 0.0)
    monkeypatch.setattr(af, "_o_servidor_atende", lambda *_a, **_k: True)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(canal, "_DE_PE", {})

    assert af.SinkVirtualPipeWire(uniq=uniq, runner=servidor).iniciar()
    canal.abrir(uniq, dba.descricao_do_microfone(uniq))
    ancora = eh.ancora_da_interface(porta.dar_porta(uniq, 1))
    assert ancora is not None
    endpoint = eh.EndpointDeHaptica(uniq=uniq, ancora=ancora, runner=servidor)
    assert endpoint.iniciar()

    marca = eh.marca_do_aparelho(uniq)
    nos = {
        "alto-falante": af.nome_do_sink(uniq),
        "microfone": canal.nome_do_canal(uniq),
        "háptica": eh.nome_do_endpoint(uniq),
    }
    for nome in nos.values():
        assert nome in servidor.nos
        props = servidor.nos[nome]
        assert props.get("hefesto.controle") == marca
        assert "hefesto.lugar" not in props
        assert f" {_ASSENTOS[uniq]}" in props["device.description"]
    assert servidor.nos[nos["alto-falante"]]["device.description"] == (
        af.descricao_do_alto_falante(uniq)
    )


def test_o_microfone_do_radio_pelo_caminho_de_volta_tambem_diz_o_aparelho(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from hefesto_dualsense4unix.integrations import canal_do_microfone as canal

    servidor = ServidorQueGuarda()
    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", _ASSENTOS.get)
    monkeypatch.setattr(dba, "_rodar", servidor)
    monkeypatch.setattr(dba, "_lancar_o_filho", servidor.lancar)
    monkeypatch.setattr(dba, "_ESPERA_PELA_FIFO_S", 0.0)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(canal, "abrir", lambda *_a, **_k: None)

    class _SourceQuePublicaEPara(dba.SourceVirtualPipeWire):
        def iniciar(self) -> bool:
            super().iniciar()
            return False

    monkeypatch.setattr(dba, "SourceVirtualPipeWire", _SourceQuePublicaEPara)
    leitura, escrita = os.pipe()
    os.close(escrita)
    uniq = _MESA[2]
    no = dba.NoDualSenseBT(caminho="/dev/hidraw9", uniq=uniq, produto=0x0CE6)
    ponte = dba.PonteMicBluetooth(no, opener=lambda _c: leitura, decodificador=object())
    assert ponte.iniciar() is False
    nome = ponte._nome_source
    assert nome in servidor.nos
    assert servidor.nos[nome].get("hefesto.controle") == eh.marca_do_aparelho(uniq)


def test_tres_na_mesa_tres_blocos_no_registro(mesa: _Mesa) -> None:
    mesa.volta(
        _no_cabo(mesa, _P1, 1, "3-8", 28),
        _Controle(_P3, "bt", "/dev/hidraw3"),
        _Controle(_P4, "bt", "/dev/hidraw4"),
    )
    assert mesa.servidor.nossos() == sorted(eh.nome_do_endpoint(u) for u in (_P1, _P3, _P4))
    instancias = _instancias(mesa.registro())
    assert len(instancias) == 3
    ancoras = {_o_no(mesa, u)["props"]["sysfs.path"].split("/")[-2] for u in (_P1, _P3, _P4)}
    devnums = {
        int((mesa.sysfs / "bus" / "usb" / "devices" / a / "devnum").read_text()) for a in ancoras
    }
    assert instancias == {f"HEFESTOKS&003&{d:03d}&0" for d in devnums}


def _sem_registro(registros: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in registros if r["event"] == "haptica_aparelho_sem_registro_no_jogo"]


def test_quem_chega_com_o_jogo_aberto_e_dito_uma_vez(mesa: _Mesa) -> None:
    dois = [_Controle(_P1, "bt", "/dev/hidraw1"), _Controle(_P2, "bt", "/dev/hidraw2")]
    with structlog.testing.capture_logs() as antes_do_jogo:
        mesa.volta(*dois)
    assert _sem_registro(antes_do_jogo) == []
    mesa.servidor.jogo_em.update(eh.nome_do_endpoint(u) for u in (_P1, _P2))
    mesa.sub._donos_da_volta = frozenset({"42"})
    quatro = _Controle(_P4, "bt", "/dev/hidraw4")
    with structlog.testing.capture_logs() as registros:
        mesa.volta(*dois, quatro)
        mesa.volta(*dois, quatro)
    linhas = _sem_registro(registros)
    assert len(linhas) == 1
    assert linhas[0]["controle"] == eh.marca_do_aparelho(_P4)
    assert eh.nome_do_endpoint(_P4) in mesa.servidor.nossos()
    mesa.sub._donos_da_volta = frozenset()
    mesa.volta(*dois)
    mesa.servidor.jogo_em.clear()
    mesa.volta(*dois)
    mesa.sub._donos_da_volta = frozenset({"43"})
    with structlog.testing.capture_logs() as de_novo:
        mesa.volta(*dois, quatro)
    assert len(_sem_registro(de_novo)) == 1


def test_na_partida_a_haptica_espera_o_gadget_antes_do_no_sem_porta(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:

    def _endpoint(uniq: str) -> Any:
        return mesa.sub._endpoints.get(eh.marca_do_aparelho(uniq))

    monkeypatch.setattr(pad_usb, "_INTERFACE_DO_APARELHO", {})
    relogio = [100.0]
    mesa.sub._relogio = lambda: relogio[0]
    mesa.sub._partida = relogio[0]
    mesa.assentos.update({_P2: 2, _P3: 3})
    p2, p3 = _Controle(_P2, "bt", "/dev/hidraw2"), _Controle(_P3, "usb", "/dev/hidraw3")

    relogio[0] = 100.2
    pad_usb.a_mesa_saiu()
    mesa.volta(p2, p3)
    for uniq in (_P2, _P3):
        assert _endpoint(uniq) is None

    relogio[0] = 102.0
    interface = porta.dar_porta(_P2, 2)
    with structlog.testing.capture_logs() as registros:
        mesa.volta(p2, p3)
    assert _endpoint(_P2) is not None and not eh.e_sem_porta(_endpoint(_P2).ancora)
    assert _endpoint(_P3) is None
    assert not [r for r in registros if r.get("event") == "haptica_endpoint_reancorado"]

    relogio[0] = 100.0 + pad_usb.ESPERA_DA_PARTIDA_S + 0.1
    mesa.volta(p2, p3)
    assert _endpoint(_P3) is not None and eh.e_sem_porta(_endpoint(_P3).ancora)
    assert _endpoint(_P2).ancora.declarado == interface


class _ORelogioDoLaco:
    def __init__(self, sub: Any, ate: float) -> None:
        self.agora, self.ate, self.sub = 100.0, ate, sub
        self.agenda: list[tuple[float, Callable[[], None]]] = []
        self.aceso = False

    def monotonic(self) -> float:
        return self.agora

    def set(self) -> None:
        self.aceso = True

    def clear(self) -> None:
        self.aceso = False

    def wait(self, falta: float) -> bool:
        alvo = self.agora + falta
        while not self.aceso and self.agenda and self.agenda[0][0] <= alvo:
            self.agora, chega = self.agenda.pop(0)
            chega()
        if not self.aceso:
            self.agora = alvo
        if self.agora >= self.ate:
            self.sub._parar.set()
        return self.aceso


@dataclass
class _OLaco:
    mesa: _Mesa
    relogio: _ORelogioDoLaco
    controles: list[_Controle]
    demora: float = 0.0
    voltas: list[float] = field(default_factory=list)
    puladas: int = 0
    nasceu: dict[str, tuple[float, str]] = field(default_factory=dict)
    nos: dict[str, Any] = field(default_factory=dict)

    def reconciliar(self, _alvos: Any) -> None:
        self.relogio.agora += self.demora
        self.demora = 0.0

    def dormir(self, _segundos: float) -> bool:
        return False

    def bump(self, contador: str) -> None:
        if contador == "som.volta.puladas":
            self.puladas += 1
        if contador != "som.volta.voltas":
            return
        self.voltas.append(self.relogio.agora)
        assert len(self.voltas) < 20, f"a volta não descansa: {self.voltas}"
        for controle in self.controles:
            endpoint = self.mesa.sub._endpoints.get(eh.marca_do_aparelho(controle.uniq))
            if endpoint is not None:
                self.nasceu.setdefault(
                    controle.uniq, (self.relogio.agora, endpoint.ancora.declarado))

    def roda(self) -> None:
        sub = self.mesa.sub
        sub._store, sub._gerenciador = self, self
        sub._fonte = lambda: list(self.controles)
        sub._loop()


def _o_laco_de_verdade(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch, ordem: Sequence[str], ate: float = 230.0
) -> _OLaco:
    sub = mesa.sub
    relogio = _ORelogioDoLaco(sub, ate)
    for modulo in (mod, pad_usb):
        monkeypatch.setattr(modulo, "time", relogio)
    monkeypatch.setattr(pad_usb, "_INTERFACE_DO_APARELHO", {})
    monkeypatch.setattr(pad_usb, "_A_CAMINHO", {})
    monkeypatch.setattr(pad_usb, "_A_MESA_VIU", None)
    monkeypatch.setattr(pad_usb, "_PRIMEIRA_PERGUNTA", {})
    monkeypatch.setattr(sub, "_assinatura_da_volta", lambda _g: ("a mesa parada",))
    monkeypatch.setattr(sub, "_a_mesa_do_som_mudou", lambda: False)
    monkeypatch.setattr(sub, "_as_placas_mudaram", lambda: False)
    sub._relogio, sub._acordar = relogio.monotonic, relogio
    todos = {
        _P1: _no_cabo(mesa, _P1, 1, "3-8", 28),
        _P2: _Controle(_P2, "bt", "/dev/hidraw2"),
        _P3: _no_cabo(mesa, _P3, 3, "3-7", 29),
        _P4: _Controle(_P4, "bt", "/dev/hidraw4"),
    }
    mesa.assentos.update({_P2: 2, _P4: 4})
    return _OLaco(mesa, relogio, [todos[u] for u in ordem])


def _espera_a_partida(laco: _OLaco) -> float:
    laco.mesa.sub._partida = 100.0
    return 100.0 + pad_usb.ESPERA_DA_PARTIDA_S


def _espera_o_pad_a_caminho(laco: _OLaco) -> float:
    for controle in laco.controles:
        pad_usb.anotar_pad_a_caminho(controle.uniq, 12.0)
    return 112.0


def _espera_o_gadget_sem_dono(_laco: _OLaco) -> float:
    pad_usb.anotar_gadget_a_caminho("hefesto-pad-01", "", 9.0)
    return 109.0


def _espera_a_mesa_decidir(laco: _OLaco) -> float:
    pad_usb.a_mesa_viu([], 5.0)
    laco.relogio.agenda += [
        (instante, lambda: pad_usb.a_mesa_viu([], 5.0)) for instante in (102.0, 104.0, 106.0)]
    return 105.0


def _espera_a_mesa_que_calou(_laco: _OLaco) -> float:
    pad_usb.a_mesa_viu([], 3.0)
    return 103.0


def _espera_o_gadget_mais_longo_que_a_rede(laco: _OLaco) -> float:
    for controle in laco.controles:
        pad_usb.anotar_pad_a_caminho(controle.uniq, mod.RECONCILIA_S + 5.0)
    return 105.0 + mod.RECONCILIA_S


_AS_ESPERAS = (
    _espera_a_partida, _espera_o_pad_a_caminho, _espera_o_gadget_sem_dono,
    _espera_a_mesa_decidir, _espera_a_mesa_que_calou, _espera_o_gadget_mais_longo_que_a_rede,
)


@pytest.mark.parametrize("ordem", [(_P1, _P2, _P3, _P4), (_P4, _P3, _P2, _P1)])
@pytest.mark.parametrize("espera", _AS_ESPERAS)
def test_a_espera_que_vence_acorda_a_volta_e_o_no_da_haptica_nasce(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch, espera: Any, ordem: tuple[str, ...]
) -> None:
    laco = _o_laco_de_verdade(mesa, monkeypatch, ordem)
    vence = espera(laco)
    laco.roda()
    assert laco.nasceu == {
        _P1: (vence, _O_CABO_DE[_P1]), _P2: (vence, ""),
        _P3: (vence, _O_CABO_DE[_P3]), _P4: (vence, ""),
    }
    assert laco.voltas == [100.0, vence]
    assert laco.puladas >= 1


def test_a_espera_que_vence_dentro_da_volta_longa_nao_se_perde(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    laco = _o_laco_de_verdade(mesa, monkeypatch, (_P1, _P2))
    laco.demora = pad_usb.ESPERA_DA_PARTIDA_S + 1.0
    _espera_a_partida(laco)
    laco.roda()
    assert {u: quando for u, (quando, _onde) in laco.nasceu.items()} == {_P1: 106.0, _P2: 106.0}
    assert laco.voltas == [106.0, 106.0]


def test_a_volta_que_quebra_na_hora_do_prazo_nao_gira_sem_descanso(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    laco = _o_laco_de_verdade(mesa, monkeypatch, (_P1, _P2))
    vence, inteira = _espera_a_partida(laco), mesa.sub._reconciliar

    def _quebra(gerenciador: Any) -> None:
        if laco.relogio.agora >= vence:
            raise RuntimeError("o servidor de som caiu")
        inteira(gerenciador)

    monkeypatch.setattr(mesa.sub, "_reconciliar", _quebra)
    laco.roda()
    assert laco.voltas == [100.0, vence]


@pytest.mark.parametrize("avisa", [True, False])
@pytest.mark.parametrize("uniq", [_P1, _P2])
def test_o_gadget_que_chega_antes_do_prazo_nasce_ancorado_sem_no_sem_porta_no_meio(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch, uniq: str, avisa: bool
) -> None:
    laco = _o_laco_de_verdade(mesa, monkeypatch, (uniq,))
    prazo = _espera_a_partida(laco)

    def _chega() -> None:
        porta.dar_porta(uniq, 2)
        if avisa:
            mesa.sub._acordar_a_volta("mesa")

    laco.relogio.agenda.append((102.0, _chega))
    nasce = 102.0 if avisa else prazo
    laco.roda()
    assert laco.nasceu == {uniq: (nasce, porta.interface_da_porta(2))}
    assert mesa.servidor.cargas.count(eh.nome_do_endpoint(uniq)) == 1
    assert laco.voltas == [100.0, nasce]


def _parte_ate_ouvir_as_portas(sub: Any) -> None:
    class _BastaError(Exception):
        pass

    def _para_aqui() -> None:
        raise _BastaError

    sub._thread, sub.governador = None, object()
    sub._instalar_o_numerador = lambda: None
    sub._ouvir_os_assinantes_da_haptica = _para_aqui
    with pytest.raises(_BastaError):
        asyncio.run(sub.start(object()))


@pytest.mark.parametrize("uniq", [_P1, _P2])
def test_o_pad_que_nasce_depois_do_no_acorda_a_volta_e_o_no_ganha_a_porta(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch, uniq: str
) -> None:
    laco = _o_laco_de_verdade(mesa, monkeypatch, (uniq,), ate=155.0)
    monkeypatch.setattr(pad_usb, "_OUVEM_A_PORTA", [])
    _parte_ate_ouvir_as_portas(mesa.sub)
    _parte_ate_ouvir_as_portas(mesa.sub)
    laco.relogio.agenda += [(quando, lambda: porta.dar_porta(uniq, 2)) for quando in (110.0, 130.0)]
    laco.roda()
    assert laco.voltas == [100.0, 105.0, 110.0]
    endpoint = mesa.sub._endpoints[eh.marca_do_aparelho(uniq)]
    assert endpoint.ancora.declarado == porta.interface_da_porta(2)
    assert len(pad_usb._OUVEM_A_PORTA) == 1
    asyncio.run(mesa.sub.stop())
    assert not pad_usb._OUVEM_A_PORTA


@pytest.mark.parametrize("uniq", [_P1, _P2])
def test_o_gadget_que_nao_volta_solta_o_no_quando_a_espera_vence(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch, uniq: str
) -> None:
    laco = _o_laco_de_verdade(mesa, monkeypatch, (uniq,))
    interface = porta.dar_porta(uniq, 2)

    def _cai() -> None:
        pad_usb.esquecer_gadget(uniq)
        pad_usb.anotar_pad_a_caminho(uniq, 12.0)
        mesa.sub._acordar_a_volta("mesa")

    laco.relogio.agenda.append((110.0, _cai))
    laco.roda()
    assert laco.nasceu == {uniq: (100.0, interface)}
    assert laco.voltas == [100.0, 110.0, 122.0]
    endpoint = mesa.sub._endpoints[eh.marca_do_aparelho(uniq)]
    assert endpoint.ancora.declarado == _O_CABO_DE.get(uniq, "")


def _o_pad_sem_porta_se_decide(monkeypatch: pytest.MonkeyPatch, uniq: str) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import gamepad

    if uniq != _P1:
        pad_usb.pad_decidido(uniq)
        return
    monkeypatch.setattr(gamepad, "_materialize_launch_env", lambda _d: None)
    gamepad._instalar_o_p1(SimpleNamespace(), None, gamepad.OP1QueNasce(
        key="xbox", flavor="xbox", identity=uniq, mascara_do_p1="xbox", caminho=None,
        caminho_pedido=None, caminho_e_escolha=False, origin="manual", carta=1), None)


def _onde_ancora(mesa: _Mesa, uniq: str) -> str:
    return str(mesa.sub._endpoints[eh.marca_do_aparelho(uniq)].ancora.declarado)


def _o_laco_que_ouve_a_porta(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch, uniq: str
) -> _OLaco:
    laco = _o_laco_de_verdade(mesa, monkeypatch, (uniq,), ate=155.0)
    monkeypatch.setattr(pad_usb, "_OUVEM_A_PORTA", [])
    porta.dar_porta(uniq, 2)
    _parte_ate_ouvir_as_portas(mesa.sub)
    return laco


@pytest.mark.parametrize("decide", [True, False])
@pytest.mark.parametrize("uniq", [_P1, _P2])
def test_a_porta_que_sai_sem_pad_a_caminho_troca_o_no_sem_esperar_a_rede(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch, uniq: str, decide: bool
) -> None:
    laco = _o_laco_que_ouve_a_porta(mesa, monkeypatch, uniq)
    laco.relogio.agenda.append((110.0, lambda: pad_usb.esquecer_gadget(uniq)))
    if decide:
        pad_usb.anotar_gadget_a_caminho("hefesto-pad-01", "", 10.1)
        laco.relogio.agenda.append(
            (110.3, lambda: _o_pad_sem_porta_se_decide(monkeypatch, uniq)))
    laco.roda()
    assert laco.voltas == [100.0, 110.0, 110.3 if decide else 110.0 + pad_usb.PORTA_QUE_SAIU_S]
    assert _onde_ancora(mesa, uniq) == _O_CABO_DE.get(uniq, "")


def test_a_volta_que_falha_com_o_motor_na_passagem_descansa(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    laco = _o_laco_de_verdade(mesa, monkeypatch, (_P1,))
    monkeypatch.setattr(mod, "PASSAGEM_DOS_BYTES_PARA_O_SOM_S", 0.3)
    monkeypatch.setattr(mesa.sub, "_casar_as_pontes", lambda _c: 1 / 0)
    mesa.sub._na_passagem = {_P1: 100.0}
    laco.roda()
    assert laco.voltas == [100.0, pytest.approx(100.3)]


@pytest.mark.parametrize("n", [2, 4])
@pytest.mark.parametrize("uniq", [_P1, _P2])
def test_o_pad_refeito_nao_derruba_o_no_e_a_porta_nova_troca_uma_vez_so(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch, uniq: str, n: int
) -> None:
    laco = _o_laco_que_ouve_a_porta(mesa, monkeypatch, uniq)

    def _volta() -> None:
        porta.dar_porta(uniq, n)
        pad_usb.pad_decidido(uniq)

    laco.relogio.agenda += [
        (110.0, lambda: pad_usb.esquecer_gadget(uniq)), (114.0, _volta)]
    laco.roda()
    assert laco.voltas == [100.0, 110.0, 114.0]
    assert mesa.servidor.cargas.count(eh.nome_do_endpoint(uniq)) == (1 if n == 2 else 2)
    assert _onde_ancora(mesa, uniq) == porta.interface_da_porta(n)


def test_a_ponte_calada_solta_o_no_da_porta_que_saiu_e_a_que_toca_fica(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    trocas: list[tuple[str, str]] = []

    class _PonteQueFica(_PonteDeMentira):
        def levou_algo(self) -> bool:
            return True

        def trocar_a_haptica(self, *, fonte: Any, gravador: Any, no: str) -> bool:
            trocas.append((self.uniq, no))
            return True

    monkeypatch.setattr(af, "PonteDeSomPorRadio", _PonteQueFica)
    controles = _a_mesa_que_o_jogo_le(mesa, monkeypatch, [False])
    presentes = [_P2, _P4]
    portas = porta.dar_portas(presentes)
    for uniq in presentes:
        mesa.servidor.placa(af.nome_do_sink(uniq), "")
    tocam = {no(u) for u in presentes for no in (eh.nome_do_endpoint, af.nome_do_sink)}
    mesa.servidor.jogo_em.update(tocam)
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    assert set(mesa.sub._pontes) == set(presentes)
    mesa.servidor.jogo_em.difference_update({eh.nome_do_endpoint(_P2), af.nome_do_sink(_P2)})
    for uniq in presentes:
        pad_usb.esquecer_gadget(uniq)
        pad_usb.pad_decidido(uniq)
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    assert (_onde_ancora(mesa, _P2), _onde_ancora(mesa, _P4)) == ("", portas[_P4])
    assert trocas == [(_P2, "")]

    sem_porta = mesa.sub._endpoints[eh.marca_do_aparelho(_P2)].nome
    mesa.servidor.jogo_em.add(sem_porta)
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    mesa.servidor.jogo_em.discard(sem_porta)
    nova = porta.dar_porta(_P2, 4)
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    assert _onde_ancora(mesa, _P2) == nova
    assert trocas == [(_P2, ""), (_P2, sem_porta), (_P2, "")]
    assert not any(ponte.desceu for ponte in mesa.sub._pontes.values())


@pytest.mark.asyncio
async def test_a_partida_do_servico_marca_a_hora_da_espera(mesa: _Mesa) -> None:
    class _BastaError(Exception):
        pass

    def _para_aqui() -> None:
        raise _BastaError

    mesa.sub._relogio = lambda: 321.0
    mesa.sub._partida = None
    mesa.sub._thread = None
    mesa.sub._instalar_o_numerador = _para_aqui
    with pytest.raises(_BastaError):
        await mesa.sub.start(object())
    assert mesa.sub._partida == 321.0


_A_REGRA_DO_WIREPLUMBER = (
    Path(__file__).resolve().parents[2]
    / "assets" / "wireplumber" / "54-hefesto-dualsense-alto-falante-nunca-dorme.conf"
)


def _o_wireplumber_veste_a_placa(nome: str, props: dict[str, str]) -> dict[str, str]:
    texto = _A_REGRA_DO_WIREPLUMBER.read_text(encoding="utf-8")
    vestida = dict(props)
    for casa, poe in re.findall(
        r"matches\s*=\s*\[(.*?)\]\s*actions\s*=\s*\{\s*update-props\s*=\s*\{(.*?)\}",
        texto,
        re.S,
    ):
        padroes = re.findall(r'node\.name\s*=\s*"~([^"]+)"', casa)
        if any(re.search(padrao, nome) for padrao in padroes):
            for chave, valor in re.findall(r'^\s*([\w.-]+)\s*=\s*"?([^"\s]+)"?\s*$', poe, re.M):
                vestida[chave] = valor
    return vestida


def _a_placa_real_nasce(mesa: _Mesa, uniq: str, cartao: str) -> None:
    nome = mesa.placas[uniq]
    velho = mesa.servidor.sinks.pop(mesa.servidor.indice(nome))
    props = {**velho["props"], "alsa.card": cartao, "api.alsa.card": cartao}
    mesa.servidor.sinks[mesa.servidor._proximo()] = {
        **velho, "props": _o_wireplumber_veste_a_placa(nome, props),
    }


def _so_o_radio_tem_porta(monkeypatch: pytest.MonkeyPatch, *no_radio: str) -> None:

    monkeypatch.setattr(pad_usb, "_INTERFACE_DO_APARELHO", {})
    for uniq in no_radio:
        porta.dar_porta(uniq, int(uniq[-1]))


def _a_mesa_de_quatro(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch, cartoes: tuple[str, str] = ("0", "1")
) -> dict[str, _Controle]:

    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", mesa.assentos.get)
    _so_o_radio_tem_porta(monkeypatch, _P2, _P4)
    controles = {
        _P1: _no_cabo(mesa, _P1, 1, "3-8", 28),
        _P2: _Controle(_P2, "bt", "/dev/hidraw2"),
        _P3: _no_cabo(mesa, _P3, 3, "3-7", 29),
        _P4: _Controle(_P4, "bt", "/dev/hidraw4"),
    }
    for uniq, cartao in zip((_P1, _P3), cartoes, strict=True):
        _a_placa_real_nasce(mesa, uniq, cartao)
    mesa.assentos.update({_P2: 2, _P4: 4})
    return controles


def _o_que_caiu_e_nasceu(
    mesa: _Mesa, controles: dict[str, _Controle], presentes: list[str]
) -> tuple[set[str], set[str]]:
    mesa.servidor.cargas.clear()
    with structlog.testing.capture_logs() as registros:
        mesa.volta(*(controles[u] for u in presentes))
        mesa.volta(*(controles[u] for u in presentes))
    caidos = {str(r["controle"]) for r in registros if r["event"] == "haptica_endpoint_derrubado"}
    nomes = {eh.nome_do_endpoint(u): eh.marca_do_aparelho(u) for u in controles}
    return caidos, {nomes[n] for n in mesa.servidor.cargas if n in nomes}


_PIDS_DA_SONY = {0x05C4, 0x09CC, 0x0CE6, 0x0DF2}


def _hexa(valor: object) -> int:
    try:
        return int(str(valor or "0"), 16)
    except ValueError:
        return 0


def _o_que_o_ge_ve(mesa: _Mesa) -> dict[str, str]:

    vistos: list[dict[str, Any]] = []
    for _indice, no in sorted(mesa.servidor.sinks.items()):
        props, nome = no["props"], str(no["nome"])
        produto = _hexa(props.get("device.product.id"))
        if not (
            "Speaker__sink" in nome
            and props.get("device.bus") == "usb"
            and _hexa(props.get("device.vendor.id")) == 0x054C
            and produto in _PIDS_DA_SONY
        ):
            continue
        base = "edge" if produto == 0x0DF2 or "DualSense_Edge_Wireless" in nome else "dualsense"
        cartao = props.get("alsa.card", props.get("api.alsa.card"))
        este = {
            "nome": nome,
            "base": base,
            "caixa": pad_usb.usb_device_do_caminho(str(props.get("sysfs.path", ""))),
            "cartao": -1 if cartao is None else int(cartao),
        }

        def _o_mesmo(a: dict[str, Any], b: dict[str, Any]) -> bool:
            if a["caixa"] and b["caixa"]:
                return bool(a["caixa"] == b["caixa"])
            return bool(a["nome"] == b["nome"])

        irmaos = [o for o in vistos if o["base"] == base]
        mesmo = next((o for o in irmaos if _o_mesmo(este, o)), None)
        canonico = next((o for o in irmaos if o["id"] == base and not _o_mesmo(este, o)), None)
        if mesmo is not None:
            este["id"] = mesmo["id"]
        elif canonico is not None and este["cartao"] >= 0 and (
            canonico["cartao"] < 0 or este["cartao"] < canonico["cartao"]
        ):
            canonico["id"] = f"{base}#{canonico['caixa'] or canonico['nome']}"
            este["id"] = base
        elif irmaos:
            este["id"] = f"{base}#{este['caixa'] or este['nome']}"
        else:
            este["id"] = base
        vistos.append(este)
    return {o["nome"]: o["id"] for o in vistos}


def _o_primeiro_dualsense_do_ge(mesa: _Mesa, base: str = "dualsense") -> list[str]:
    return sorted(nome for nome, ident in _o_que_o_ge_ve(mesa).items() if ident == base)


def _o_primeiro_e_o_menor_assento(mesa: _Mesa, presentes: list[str]) -> None:
    menor = min(presentes, key=lambda u: mesa.assentos[u])
    assert _o_primeiro_dualsense_do_ge(mesa) == [eh.nome_do_endpoint(menor)]


@pytest.mark.parametrize("cartoes", [("0", "1"), ("1", "0")])
@pytest.mark.parametrize("ordem", list(itertools.permutations((_P1, _P2, _P3, _P4))))
def test_quem_fica_no_lugar_nao_perde_o_no_e_o_jogo_ve_os_assentos_em_ordem(
    mesa: _Mesa, ordem: tuple[str, ...], cartoes: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch, cartoes)
    presentes: list[str] = []
    for uniq in ordem:
        ficam = {eh.marca_do_aparelho(u) for u in presentes}
        presentes.append(uniq)
        caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)
        assert not caidos & ficam
        assert nasceram == {eh.marca_do_aparelho(uniq)}
        _o_primeiro_e_o_menor_assento(mesa, presentes)
    for uniq in ordem:
        ficam = {eh.marca_do_aparelho(u) for u in ordem if u != uniq}
        sem_ele = [u for u in ordem if u != uniq]
        caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, sem_ele)
        assert caidos == {eh.marca_do_aparelho(uniq)} and not nasceram
        _o_primeiro_e_o_menor_assento(mesa, sem_ele)
        caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, list(ordem))
        assert not caidos & ficam
        assert nasceram == {eh.marca_do_aparelho(uniq)}
        _o_primeiro_e_o_menor_assento(mesa, list(ordem))
    assert mesa.servidor.nossos() == sorted(eh.nome_do_endpoint(u) for u in ordem)


def _o_relogio_da_mesa(mesa: _Mesa) -> list[float]:
    agora = [time.monotonic()]
    mesa.sub._relogio = lambda: agora[0]
    return agora


def test_quem_troca_de_lugar_de_verdade_renasce_sozinho_com_a_vez_nova(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch)
    agora = _o_relogio_da_mesa(mesa)
    presentes = [_P1, _P2, _P3, _P4]
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    mesa.assentos.update({_P1: 2, _P2: 1})
    caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)
    assert not caidos and not nasceram
    agora[0] += mod.ASSENTO_ASSENTA_S
    caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)
    assert not caidos
    assert nasceram == {eh.marca_do_aparelho(u) for u in (_P1, _P2)}
    _o_primeiro_e_o_menor_assento(mesa, presentes)


@pytest.mark.parametrize("cartoes", [("0", "1"), ("1", "0"), ("1", "3")])
def test_a_placa_real_do_cabo_nunca_vence_nem_empata_com_o_assento(
    mesa: _Mesa, cartoes: tuple[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch, cartoes)
    sem_o_p1 = [_P2, _P3, _P4]
    _o_que_caiu_e_nasceu(mesa, controles, sem_o_p1)
    _o_primeiro_e_o_menor_assento(mesa, sem_o_p1)
    for uniq, cartao in zip((_P1, _P3), cartoes, strict=True):
        _a_placa_real_nasce(mesa, uniq, cartao)
    _o_primeiro_e_o_menor_assento(mesa, sem_o_p1)
    _o_que_caiu_e_nasceu(mesa, controles, [*sem_o_p1, _P1])
    _o_primeiro_e_o_menor_assento(mesa, [_P1, *sem_o_p1])
    for uniq, cartao in zip((_P1, _P3), cartoes, strict=True):
        _a_placa_real_nasce(mesa, uniq, cartao)
    _o_primeiro_e_o_menor_assento(mesa, [_P1, *sem_o_p1])


def test_o_assento_que_muda_espera_o_alto_falante_do_mesmo_aparelho_calar(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch)
    agora = _o_relogio_da_mesa(mesa)
    presentes = [_P1, _P2, _P3, _P4]
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    mesa.servidor.placa(af.nome_do_sink(_P1), "")
    mesa.servidor.jogo_em.add(af.nome_do_sink(_P1))
    mesa.assentos.update({_P1: 2, _P2: 1})
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    agora[0] += mod.ASSENTO_ASSENTA_S
    caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)
    assert not caidos
    assert nasceram == {eh.marca_do_aparelho(_P2)}
    mesa.servidor.jogo_em.discard(af.nome_do_sink(_P1))
    _caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)
    assert nasceram == {eh.marca_do_aparelho(_P1)}


def test_o_alto_falante_pergunta_a_vibracao_do_mesmo_aparelho(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch)
    mesa.volta(controles[_P1], controles[_P2])
    em_uso = mesa.sub._gerenciador_de_nos()._em_uso_por_controle
    assert em_uso is not None
    assert not em_uso(_P1)
    mesa.servidor.jogo_em.add(eh.nome_do_endpoint(_P1))
    assert em_uso(_P1)
    assert not em_uso(_P2)


def test_o_wireplumber_0_4_veste_a_placa_real_com_a_mesma_vez() -> None:
    placa = "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Edge_Wireless_Controller-00.HiFi__Speaker__sink"
    vez = _o_wireplumber_veste_a_placa(placa, {"alsa.card": "0"})["alsa.card"]
    lua = _A_REGRA_DO_WIREPLUMBER.with_suffix(".lua").read_text(encoding="utf-8")
    bloco = re.search(
        r'"node\.name", "matches", "([^"]+)" \} \},\s*\},\s*apply_properties = \{\s*\["alsa\.card"\] = (\d+)',
        lua,
    )
    assert bloco is not None
    assert vez == bloco.group(2)
    marca = _o_wireplumber_veste_a_placa(placa, {})["device.vendor.id"]
    assert _hexa(marca) != 0x054C
    assert f'["device.vendor.id"] = "{marca}"' in lua
    assert fnmatch.fnmatchcase(placa, bloco.group(1))
    assert not fnmatch.fnmatchcase(eh.nome_do_endpoint(_P1).replace("alsa_output", "bluez_output"), bloco.group(1))


@pytest.mark.parametrize("cartao", ["0", "3"])
@pytest.mark.parametrize("primeiro_a_ligar", [_P1, _P2, _P4])
def test_o_cabo_sem_porta_e_o_primeiro_dualsense_que_o_jogo_ve(
    mesa: _Mesa, cartao: str, primeiro_a_ligar: str, monkeypatch: pytest.MonkeyPatch
) -> None:

    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", mesa.assentos.get)
    _so_o_radio_tem_porta(monkeypatch, _P2, _P3, _P4)
    controles = {_P1: _no_cabo(mesa, _P1, 1, "3-8", 28)}
    controles.update({u: _Controle(u, "bt", f"/dev/hidraw{u[-1]}") for u in (_P2, _P3, _P4)})
    mesa.assentos.update({_P2: 2, _P3: 3, _P4: 4})
    ordem = [primeiro_a_ligar, *[u for u in controles if u != primeiro_a_ligar]]
    for n in range(1, 5):
        _o_que_caiu_e_nasceu(mesa, controles, ordem[:n])
    _a_placa_real_nasce(mesa, _P1, cartao)
    assert _o_primeiro_dualsense_do_ge(mesa) == [eh.nome_do_endpoint(_P1)]
    no = _o_no(mesa, _P1)["props"]
    assert no["sysfs.path"] == "/devices/pci0000:00/usb3/3-8/3-8:1.3"
    assert no.get("device.vendor.id") == eh.VID_SONY and no.get("api.alsa.card") == "0"
    assert mesa.placas[_P1] not in _o_que_o_ge_ve(mesa)
    assert mesa.lacos.vivos[_chave(_P1)]["destino"]


def test_o_edge_no_cabo_e_o_edge_que_o_jogo_ve_e_o_dualsense_segue_o_assento(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.apoio_a_haptica_chega_a_quem_entra_depois import (
        _aparelho,
        _caminho_da_placa,
        _hidraw_do_cabo,
    )

    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", mesa.assentos.get)
    _so_o_radio_tem_porta(monkeypatch, _P2, _P3)
    _aparelho(mesa.sysfs, "3-8", vid="054c", pid="0df2", devnum=28, placa=True)
    _hidraw_do_cabo(mesa.sysfs, _P1, "3-8", pid="0df2")
    placa = (
        "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Edge_Wireless_Controller"
        "-00.HiFi__Speaker__sink"
    )
    mesa.servidor.placa(placa, _caminho_da_placa("3-8"))
    mesa.placas[_P1] = placa
    mesa.assentos.update({_P1: 1, _P2: 2, _P3: 3})
    controles = {
        _P1: _Controle(_P1, "usb"),
        _P2: _Controle(_P2, "bt", "/dev/hidraw2"),
        _P3: _Controle(_P3, "bt", "/dev/hidraw3"),
    }
    _o_que_caiu_e_nasceu(mesa, controles, [_P3, _P1, _P2])
    _a_placa_real_nasce(mesa, _P1, "0")
    assert _o_no(mesa, _P1)["props"].get("device.product.id") == "0df2"
    assert _o_primeiro_dualsense_do_ge(mesa, "edge") == [eh.nome_do_endpoint(_P1)]
    assert _o_primeiro_dualsense_do_ge(mesa) == [eh.nome_do_endpoint(_P2)]


@pytest.mark.parametrize("cabo_com_pad", [True, False])
def test_o_registro_do_wine_guarda_o_cabo_com_o_no_que_o_serve(
    mesa: _Mesa, cabo_com_pad: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    if not cabo_com_pad:
        _so_o_radio_tem_porta(monkeypatch, _P3)
    mesa.volta(_no_cabo(mesa, _P1, 1, "3-8", 28), _Controle(_P3, "bt", "/dev/hidraw3"))
    assert _chave(_P1) in mesa.lacos.vivos
    instancias = _instancias(mesa.registro())
    caixa = _o_no(mesa, _P1)["props"]["sysfs.path"].split("/")[-2]
    devnum = int((mesa.sysfs / "bus" / "usb" / "devices" / caixa / "devnum").read_text())
    assert f"HEFESTOKS&003&{devnum:03d}&0" in instancias
    assert ("HEFESTOKS&003&028&0" in instancias) is not cabo_com_pad
    assert len(instancias) == 2


def test_a_placa_do_controle_no_cabo_nunca_e_o_no_de_vibracao(
    monkeypatch: pytest.MonkeyPatch,
) -> None:

    nosso = eh.nome_do_endpoint(_P1)
    real = "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller-00.2.HiFi__Speaker__sink"
    caixa = "/sys/devices/pci0000:00/usb3/3-8"
    no_ar = {nosso: "/devices/pci0000:00/usb3/3-8/3-8:1.3"}

    def _pactl(argv: list[str]) -> str:
        return "".join(f"{i}\t{n}\tPipeWire\tfloat32le 4ch 48000Hz\tIDLE\n" for i, n in enumerate(no_ar))

    monkeypatch.setattr(porta_do_som, "sysfs_por_no", lambda _t, _l: dict(no_ar))
    monkeypatch.setattr(usb_pai, "usb_pai_por_uniq", lambda us: {u: caixa for u in us})
    monkeypatch.setattr(usb_pai, "usb_pai_por_no", lambda m: {n: caixa for n in m})
    assert af.sink_do_controle(_P1, [_P1, _P2], runner=_pactl) == ""
    no_ar[real] = "/devices/pci0000:00/usb3/3-8/3-8:1.0/sound/card3"
    assert af.sink_do_controle(_P1, [_P1, _P2], runner=_pactl) == real


def test_a_ancora_do_cabo_e_o_hid_usb_do_proprio_aparelho_e_nunca_o_do_radio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.integrations import usb_pai
    from tests.unit.apoio_a_haptica_chega_a_quem_entra_depois import (_aparelho, _hidraw_do_cabo)

    sysfs = tmp_path / "sys"
    classe = sysfs / "class" / "hidraw"
    classe.mkdir(parents=True)
    monkeypatch.setattr(usb_pai, "RAIZ_HIDRAW", str(classe))
    dongle = _aparelho(sysfs, "1-4", vid="8087", pid="0033", devnum=3)
    hid_bt = dongle / "1-4:1.0" / "bluetooth" / "hci0" / "hci0:256" / "0005:054C:0CE6.0009"
    hid_bt.mkdir(parents=True)
    (hid_bt / "uevent").write_text(f"HID_ID=0005:0000054C:00000CE6\nHID_UNIQ={_P1}\n")
    (classe / "hidraw3").mkdir()
    (classe / "hidraw3" / "device").symlink_to(hid_bt)
    assert eh.ancora_do_cabo(_P1) is None
    _aparelho(sysfs, "3-8", vid="054c", pid="0ce6", devnum=28, placa=True)
    _hidraw_do_cabo(sysfs, _P1, "3-8")
    ancora = eh.ancora_do_cabo(_P1)
    assert ancora is not None
    assert ancora.declarado == "/devices/pci0000:00/usb3/3-8/3-8:1.3"
    assert ancora.produto == "0ce6"


@pytest.mark.parametrize("ordem", list(itertools.permutations(range(4)))[::5])
def test_dois_cabos_e_dois_radios_cada_cabo_no_seu_no_e_o_p1_e_o_primeiro(
    mesa: _Mesa, ordem: tuple[int, ...], monkeypatch: pytest.MonkeyPatch
) -> None:

    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", mesa.assentos.get)
    _so_o_radio_tem_porta(monkeypatch, _P3, _P4)
    controles = {
        _P1: _no_cabo(mesa, _P1, 1, "3-8", 28),
        _P2: _no_cabo(mesa, _P2, 2, "3-7", 27),
        _P3: _Controle(_P3, "bt", "/dev/hidraw3"),
        _P4: _Controle(_P4, "bt", "/dev/hidraw4"),
    }
    mesa.assentos.update({_P3: 3, _P4: 4})
    uniqs = [list(controles)[i] for i in ordem]
    for n in range(1, 5):
        _o_que_caiu_e_nasceu(mesa, controles, uniqs[:n])
    _a_placa_real_nasce(mesa, _P1, "3")
    _a_placa_real_nasce(mesa, _P2, "1")
    vistos = _o_que_o_ge_ve(mesa)
    assert _o_primeiro_dualsense_do_ge(mesa) == [eh.nome_do_endpoint(_P1)]
    assert mesa.placas[_P1] not in vistos and mesa.placas[_P2] not in vistos
    assert _o_no(mesa, _P1)["props"]["sysfs.path"] == "/devices/pci0000:00/usb3/3-8/3-8:1.3"
    assert _o_no(mesa, _P2)["props"]["sysfs.path"] == "/devices/pci0000:00/usb3/3-7/3-7:1.3"
    destinos = {u: mesa.lacos.vivos[_chave(u)]["destino"] for u in (_P1, _P2)}
    assert destinos[_P1] and destinos[_P2] and destinos[_P1] != destinos[_P2]


def test_o_cabo_que_sai_e_volta_nao_derruba_quem_ficou_e_volta_a_ser_o_primeiro(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:

    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", mesa.assentos.get)
    _so_o_radio_tem_porta(monkeypatch, _P2, _P3)
    controles = {
        _P1: _no_cabo(mesa, _P1, 1, "3-8", 28),
        _P2: _Controle(_P2, "bt", "/dev/hidraw2"),
        _P3: _Controle(_P3, "bt", "/dev/hidraw3"),
    }
    mesa.assentos.update({_P2: 2, _P3: 3})
    _o_que_caiu_e_nasceu(mesa, controles, [_P1, _P2, _P3])
    caidos, nascidos = _o_que_caiu_e_nasceu(mesa, controles, [_P2, _P3])
    assert caidos <= {eh.marca_do_aparelho(_P1)} and not nascidos
    caidos, nascidos = _o_que_caiu_e_nasceu(mesa, controles, [_P1, _P2, _P3])
    assert not caidos and nascidos <= {eh.marca_do_aparelho(_P1)}
    _a_placa_real_nasce(mesa, _P1, "0")
    assert _o_primeiro_dualsense_do_ge(mesa) == [eh.nome_do_endpoint(_P1)]


def test_o_cabo_que_troca_de_porta_com_o_mesmo_hidraw_ancora_na_porta_nova(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:

    from tests.unit.apoio_a_haptica_chega_a_quem_entra_depois import _aparelho

    _so_o_radio_tem_porta(monkeypatch)
    p1 = _no_cabo(mesa, _P1, 1, "3-8", 28)
    mesa.volta(p1)
    assert _o_no(mesa, _P1)["props"]["sysfs.path"] == "/devices/pci0000:00/usb3/3-8/3-8:1.3"
    (no,) = list((mesa.sysfs / "class" / "hidraw").iterdir())
    (no / "device").unlink()
    shutil.rmtree(mesa.sysfs / "devices" / "pci0000:00" / "usb3" / "3-8")
    (mesa.sysfs / "bus" / "usb" / "devices" / "3-8").unlink()
    hid = _aparelho(mesa.sysfs, "3-5", vid="054c", pid="0ce6", devnum=31, placa=True)
    hid = hid / "3-5:1.3" / "0003:054C:0CE6.0099"
    hid.mkdir(parents=True)
    (hid / "uevent").write_text(
        f"HID_ID=0003:0000054C:00000CE6\nHID_UNIQ={_P1}\nHID_PHYS=usb-0000:00:14.0-3-5/input3\n",
        encoding="utf-8",
    )
    (no / "device").symlink_to(hid)
    ancora = eh.ancora_do_cabo(_P1)
    assert ancora is not None and ancora.declarado == "/devices/pci0000:00/usb3/3-5/3-5:1.3"


def _o_que_o_servidor_ouviu(mesa: _Mesa, monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    ouvidos: list[list[str]] = []
    original = type(mesa.servidor).__call__

    def _ouvir(servidor: Any, argv: list[str]) -> str | None:
        ouvidos.append(list(argv))
        return original(servidor, argv)

    monkeypatch.setattr(type(mesa.servidor), "__call__", _ouvir)
    return ouvidos


def _quando(ouvidos: list[list[str]], *prefixo: str) -> list[int]:
    return [i for i, a in enumerate(ouvidos) if tuple(a[: len(prefixo)]) == prefixo]


def test_a_troca_na_tela_com_jogo_aberto_renasce_so_os_trocados_e_o_jogo_segue_o_numero(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch)
    presentes = [_P1, _P2, _P3, _P4]
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    no_do_p1, no_do_p2 = eh.nome_do_endpoint(_P1), eh.nome_do_endpoint(_P2)
    mesa.servidor.jogo_em.update({no_do_p1, eh.nome_do_endpoint(_P3)})
    fluxo_do_jogo = f"9{mesa.servidor.indice(no_do_p1)}"
    modulo_do_p1 = mesa.sub._endpoints[eh.marca_do_aparelho(_P1)].module_id
    ouvidos = _o_que_o_servidor_ouviu(mesa, monkeypatch)

    mesa.assentos.update({_P1: 2, _P2: 1})
    mesa.sub.a_tela_trocou([_P1, _P2])
    caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)

    assert not caidos
    assert nasceram == {eh.marca_do_aparelho(_P1), eh.marca_do_aparelho(_P2)}
    calou = _quando(ouvidos, "pactl", "set-sink-volume", no_do_p1, "0%")
    mudo = _quando(ouvidos, "pactl", "set-sink-input-mute", fluxo_do_jogo, "1")
    caiu = _quando(ouvidos, "pactl", "unload-module", str(modulo_do_p1))
    foi = _quando(ouvidos, "pactl", "move-sink-input", fluxo_do_jogo, no_do_p2)
    voltou_o_som = _quando(ouvidos, "pactl", "set-sink-input-mute", fluxo_do_jogo, "0")
    assert calou and mudo and caiu
    assert max(calou) < min(caiu) and max(mudo) < min(caiu)
    assert foi and voltou_o_som and min(foi) < min(voltou_o_som)
    tocados = {a[2] for a in ouvidos if a[:2] == ["pactl", "set-sink-volume"]}
    assert tocados <= {no_do_p1, no_do_p2}


def test_sem_o_gesto_da_tela_o_jogo_aberto_segura_o_no_de_todos(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch)
    presentes = [_P1, _P2, _P3, _P4]
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    mesa.servidor.jogo_em.update(eh.nome_do_endpoint(u) for u in presentes)
    ouvidos = _o_que_o_servidor_ouviu(mesa, monkeypatch)

    mesa.assentos.update({_P1: 2, _P2: 1})
    caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)

    assert not caidos and not nasceram
    assert not _quando(ouvidos, "pactl", "move-sink-input")
    assert not _quando(ouvidos, "pactl", "set-sink-input-mute")


def test_a_troca_vencida_nao_renasce_com_o_jogo_aberto(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:

    controles = _a_mesa_de_quatro(mesa, monkeypatch)
    presentes = [_P1, _P2, _P3, _P4]
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    mesa.servidor.jogo_em.update(eh.nome_do_endpoint(u) for u in presentes)
    agora = [1000.0]
    mesa.sub._relogio = lambda: agora[0]
    mesa.sub.a_tela_trocou([_P1, _P2])
    agora[0] += sub_af.PRAZO_DA_TROCA_PELA_TELA_S + 1

    mesa.assentos.update({_P1: 2, _P2: 1})
    caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)

    assert not caidos and not nasceram


def test_a_troca_na_tela_nao_leva_junto_quem_mudou_de_numero_sem_o_gesto(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch)
    presentes = [_P1, _P2, _P3, _P4]
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    mesa.servidor.jogo_em.update(eh.nome_do_endpoint(u) for u in presentes)

    mesa.assentos.update({_P1: 2, _P2: 1, _P3: 4, _P4: 3})
    mesa.sub.a_tela_trocou([_P1, _P2])
    caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)

    assert not caidos
    assert nasceram == {eh.marca_do_aparelho(_P1), eh.marca_do_aparelho(_P2)}


A_TROCA_DE_NUMERO_ESPERA_O_ASSENTO = "D-2012-A-TROCA-DE-NUMERO-ESPERA-O-ASSENTO-ASSENTAR"

NENHUM_NO_QUE_TOCA_SALTA = "D-2012-NENHUM-NO-QUE-TOCA-SALTA-DE-VOLUME"

_GARANTIR_DE_VERDADE = af.garantir_a_placa_cheia


class _OServidorLembraOVolume:
    def __init__(self, servidor: Any) -> None:
        self.servidor = servidor
        self.volumes: dict[int, list[int]] = {}
        self.lembrado: dict[str, list[int]] = {}
        self.a_devolver: dict[int, list[int]] = {}
        self.mudos: set[int] = set()
        self.saltos: list[tuple[str, list[int], list[int], bool]] = []
        self.quedas: list[tuple[str, bool]] = []
        self.lembrado_ao_cair: dict[str, list[int]] = {}
        self.nao_calam: set[int] = set()

    def _indice(self, nome: str) -> int | None:
        return next((i for i, s in self.servidor.sinks.items() if s["nome"] == nome), None)

    def fluxos_em(self, indice: int) -> list[int]:
        nome = self.servidor.sinks[indice]["nome"]
        do_jogo = [int(f"9{indice}")] if nome in self.servidor.jogo_em else []
        dos_lacos = [i for i, f in self.servidor.fluxos.items() if f["sink"] == indice]
        return [f for f in do_jogo + dos_lacos if f not in self.mudos]

    def __call__(self, argv: list[str]) -> str | None:
        a = list(argv)
        if a[:2] == ["pactl", "set-sink-volume"]:
            indice = self._indice(a[2])
            if indice is None:
                return None
            canais = int(self.servidor.sinks[indice]["canais"])
            pedidos = [int(v.rstrip("%")) for v in a[3:]]
            novos = pedidos * canais if len(pedidos) == 1 else pedidos
            eram = self.volumes.get(indice, [100] * canais)
            if any(e < 50 <= 100 <= n for e, n in zip(eram, novos, strict=False)):
                self.saltos.append((a[2], eram, novos, bool(self.fluxos_em(indice))))
            self.volumes[indice] = novos
            self.lembrado[a[2]] = list(novos)
            if indice in self.a_devolver:
                self.volumes[indice] = self.a_devolver.pop(indice)
                self.lembrado[a[2]] = list(self.volumes[indice])
            return ""
        if a[:2] == ["pactl", "set-sink-input-mute"]:
            if int(a[2]) in self.nao_calam:
                return None
            (self.mudos.add if a[3] == "1" else self.mudos.discard)(int(a[2]))
            return ""
        if a[:2] == ["pactl", "unload-module"]:
            for indice, s in list(self.servidor.sinks.items()):
                if s["mid"] == a[2]:
                    self.quedas.append((s["nome"], bool(self.fluxos_em(indice))))
                    self.lembrado_ao_cair[s["nome"]] = list(self.lembrado.get(s["nome"], [100]))
        antes = set(self.servidor.sinks)
        resposta = self.servidor(a)
        for indice in set(self.servidor.sinks) - antes:
            no = self.servidor.sinks[indice]
            self.volumes[indice] = [100] * int(no["canais"])
            if no["nome"] in self.lembrado:
                self.a_devolver[indice] = list(self.lembrado[no["nome"]])
        if resposta and pj.e_lista_json(a, "sinks"):
            nos = json.loads(resposta)
            for no in nos:
                no["volume"] = pj.volume(self.volumes.get(int(no["index"]), [100] * 4))
            return pj.texto(*nos)
        if resposta and pj.e_lista_json(a, "sink-inputs"):
            fluxos = json.loads(resposta)
            for fluxo in fluxos:
                fluxo["mute"] = int(fluxo["index"]) in self.mudos
            return pj.texto(*fluxos)
        return resposta


def _o_servidor_que_lembra(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> tuple[_OServidorLembraOVolume, list[float]]:
    servidor = _OServidorLembraOVolume(mesa.servidor)
    monkeypatch.setattr(af, "_rodar", servidor)
    monkeypatch.setattr(af, "garantir_a_placa_cheia", _GARANTIR_DE_VERDADE)
    monkeypatch.setattr(af, "_PLACAS_COMO_ESTAVAM", {})
    monkeypatch.setattr(af, "PASSO_DA_SUBIDA_S", 0.0, raising=False)
    monkeypatch.setattr(eh, "PASSO_DO_SILENCIO_S", 0.0)
    agora = [time.monotonic()]
    mesa.sub._relogio = lambda: agora[0]
    return servidor, agora


def _quedas_de(servidor: _OServidorLembraOVolume, uniq: str) -> list[bool]:
    return [com_fluxo for nome, com_fluxo in servidor.quedas if nome == eh.nome_do_endpoint(uniq)]


@pytest.mark.parametrize("tocando", ["nada", "haptica", "alto-falante"])
@pytest.mark.parametrize("volta_na_mesma_porta", [True, False])
@pytest.mark.parametrize(("estava", "chega"), [("usb", "bt"), ("bt", "usb"), ("usb", "usb"), ("bt", "bt")])
def test_a_chegada_que_troca_o_numero_renasce_o_no_de_quem_ficou_uma_vez_so_e_sem_salto(
    mesa: _Mesa,
    monkeypatch: pytest.MonkeyPatch,
    estava: str,
    chega: str,
    volta_na_mesma_porta: bool,
    tocando: str,
) -> None:

    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", mesa.assentos.get)
    monkeypatch.setattr(pad_usb, "_INTERFACE_DO_APARELHO", {})
    monkeypatch.setattr(pad_usb, "_A_CAMINHO", {})
    servidor, agora = _o_servidor_que_lembra(mesa, monkeypatch)

    def _ligar(uniq: str, transporte: str, lugar: int, aparelho: str, devnum: int) -> _Controle:
        if transporte == "usb":
            return _no_cabo(mesa, uniq, lugar, aparelho, devnum)
        mesa.assentos[uniq] = lugar
        return _Controle(uniq, "bt", f"/dev/hidraw{uniq[-1]}")

    controles = {_P1: _ligar(_P1, estava, 1, "3-8", 28)}
    porta.dar_porta(_P1, 1)
    _o_que_caiu_e_nasceu(mesa, controles, [_P1])
    assert _quedas_de(servidor, _P1) == [] and "Controle 1" in _o_no(mesa, _P1)["props"][
        "device.description"]
    tocam = {
        "nada": set(),
        "haptica": {eh.nome_do_endpoint(_P1)},
        "alto-falante": {af.nome_do_sink(_P1)},
    }[tocando]
    if tocando == "alto-falante":
        mesa.servidor.placa(af.nome_do_sink(_P1), "")
    mesa.servidor.jogo_em.update(tocam)

    controles[_P2] = _ligar(_P2, chega, 2, "3-7", 27)
    mesa.assentos.update({_P2: 1, _P1: 2})
    porta.dar_porta(_P2, 2)
    _o_que_caiu_e_nasceu(mesa, controles, [_P1, _P2])
    agora[0] += 0.5
    pad_usb.esquecer_gadget(_P1)
    pad_usb.anotar_pad_a_caminho(_P1, 30.0)
    _o_que_caiu_e_nasceu(mesa, controles, [_P1, _P2])
    assert eh.nome_do_endpoint(_P1) in mesa.servidor.nossos()
    agora[0] += 0.5
    final = porta.dar_porta(_P1, 1 if volta_na_mesma_porta else 3)
    pad_usb.pad_decidido(_P1)
    _o_que_caiu_e_nasceu(mesa, controles, [_P1, _P2])
    if tocam:
        assert _quedas_de(servidor, _P1) == []
    mesa.servidor.jogo_em.difference_update(tocam)
    agora[0] += 10.0
    _o_que_caiu_e_nasceu(mesa, controles, [_P1, _P2])

    assert not [c for c in servidor.quedas if c[1]]
    assert len(_quedas_de(servidor, _P1)) <= 1
    assert not [s for s in servidor.saltos if s[3]]
    no = _o_no(mesa, _P1)["props"]
    assert "Controle 2" in no["device.description"]
    assert no["sysfs.path"] == final


def test_a_troca_pela_tela_com_jogo_aberto_devolve_o_som_sem_salto(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_de_quatro(mesa, monkeypatch)
    servidor, _agora = _o_servidor_que_lembra(mesa, monkeypatch)
    presentes = [_P1, _P2, _P3, _P4]
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    mesa.servidor.jogo_em.update({eh.nome_do_endpoint(_P1), eh.nome_do_endpoint(_P3)})

    mesa.assentos.update({_P1: 2, _P2: 1})
    mesa.sub.a_tela_trocou([_P1, _P2])
    _caidos, nasceram = _o_que_caiu_e_nasceu(mesa, controles, presentes)
    _o_que_caiu_e_nasceu(mesa, controles, presentes)

    assert nasceram == {eh.marca_do_aparelho(_P1), eh.marca_do_aparelho(_P2)}
    assert not [s for s in servidor.saltos if s[3]]
    for uniq in (_P1, _P2):
        nome = eh.nome_do_endpoint(uniq)
        assert servidor.lembrado_ao_cair.get(nome, [100])[:4] == [100] * 4


@pytest.mark.parametrize("com_fluxo", [True, False, None])
def test_a_placa_cheia_sobe_em_rampa_quando_ha_som_e_de_uma_vez_quando_calada(
    com_fluxo: bool | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.apoio_a_haptica_chega_a_quem_entra_depois import _Servidor as _ServidorDaMesa

    monkeypatch.setattr(af, "_PLACAS_COMO_ESTAVAM", {})
    monkeypatch.setattr(af, "PASSO_DA_SUBIDA_S", 0.0, raising=False)
    base = _ServidorDaMesa()
    servidor = _OServidorLembraOVolume(base)
    placa = "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller-00.HiFi__Speaker__sink"
    indice = base.placa(placa, "/devices/pci0000:00/usb3/3-8/3-8:1.0/sound/card3")
    servidor.volumes[indice] = [30, 30, 0, 0]
    if com_fluxo:
        base.jogo_em.add(placa)

    def _sem_resposta_dos_fluxos(argv: list[str]) -> str | None:
        return None if "sink-inputs" in argv else servidor(argv)

    correr = servidor if com_fluxo is not None else _sem_resposta_dos_fluxos
    assert _GARANTIR_DE_VERDADE(placa, correr) is True
    assert servidor.volumes[indice] == [100] * 4
    assert len(servidor.saltos) == (1 if com_fluxo is False else 0)


def test_o_no_que_segue_tocando_nao_se_enche_ao_calar_e_os_motores_sobem_em_rampa(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:

    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", mesa.assentos.get)
    monkeypatch.setattr(pad_usb, "_INTERFACE_DO_APARELHO", {})
    monkeypatch.setattr(pad_usb, "_A_CAMINHO", {})
    servidor, _agora = _o_servidor_que_lembra(mesa, monkeypatch)
    controles = {_P1: _no_cabo(mesa, _P1, 1, "3-8", 28)}
    porta.dar_porta(_P1, 1)
    _o_que_caiu_e_nasceu(mesa, controles, [_P1])
    nome = eh.nome_do_endpoint(_P1)
    endpoint = mesa.sub._endpoints[eh.marca_do_aparelho(_P1)]
    indice = servidor._indice(nome)
    assert indice is not None
    mesa.servidor.jogo_em.add(nome)
    servidor.nao_calam.update(servidor.fluxos_em(indice))
    assert servidor.fluxos_em(indice)
    servidor.saltos.clear()

    endpoint._calar()
    assert not [s for s in servidor.saltos if s[3]]
    endpoint._ligar_os_motores()
    assert not [s for s in servidor.saltos if s[3]]
    assert servidor.volumes[indice][:4] == [100] * 4


def test_o_rotulo_velho_conta_o_assento_desde_que_envelheceu_e_a_volta_acorda_quando_assenta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alto = _alto(CABO_H3, {}, monkeypatch)
    monkeypatch.setattr(alto, "_a_haptica_esta_em_uso", lambda _e: False)
    agora = [10.0]
    alto._relogio = lambda: agora[0]
    velho = [True]
    renovados: list[float] = []
    endpoint = SimpleNamespace(
        marca="m01", module_id=1, rotulo_envelheceu=lambda: velho[0],
        renovar_o_rotulo=lambda: renovados.append(agora[0]))

    alto._renovar_o_rotulo_da_haptica(endpoint)
    alto._fim_da_volta = agora[0]
    assert alto._proximo_prazo(None) == pytest.approx(agora[0] + mod.ASSENTO_ASSENTA_S)
    agora[0] += 1.0
    velho[0] = False
    alto._renovar_o_rotulo_da_haptica(endpoint)
    agora[0] += 2.5
    velho[0] = True
    alto._renovar_o_rotulo_da_haptica(endpoint)
    assert renovados == []
    agora[0] += mod.ASSENTO_ASSENTA_S
    alto._renovar_o_rotulo_da_haptica(endpoint)
    assert renovados == [agora[0]]


def _a_mesa_que_o_jogo_le(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch, nativo: list[bool]
) -> dict[str, _Controle]:

    monkeypatch.setattr(dba, "_NUMERADOR_DE_ASSENTO", mesa.assentos.get)
    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_o_jogo_manda_nos_motores", lambda _s: nativo[0])
    monkeypatch.setattr(pad_usb, "_INTERFACE_DO_APARELHO", {})
    controles = {
        _P1: _no_cabo(mesa, _P1, 1, "3-8", 28),
        _P2: _Controle(_P2, "bt", "/dev/hidraw2"),
        _P3: _no_cabo(mesa, _P3, 3, "3-7", 29),
        _P4: _Controle(_P4, "bt", "/dev/hidraw4"),
    }
    mesa.assentos.update({_P2: 2, _P4: 4})
    return controles


_O_CABO_DE = {_P1: "/devices/pci0000:00/usb3/3-8/3-8:1.3", _P3: "/devices/pci0000:00/usb3/3-7/3-7:1.3"}


@pytest.mark.parametrize("ordem", list(itertools.permutations((_P1, _P2, _P3, _P4)))[::3])
def test_o_no_de_vibracao_declara_o_usb_do_pad_que_o_jogo_le_no_cabo_e_no_radio(
    mesa: _Mesa, ordem: tuple[str, ...], monkeypatch: pytest.MonkeyPatch
) -> None:
    nativo = [False]
    controles = _a_mesa_que_o_jogo_le(mesa, monkeypatch, nativo)
    portas: dict[str, str] = {}
    for n, uniq in enumerate(ordem, start=1):
        portas[uniq] = porta.dar_porta(uniq, n)
        _o_que_caiu_e_nasceu(mesa, controles, list(ordem[:n]))
    for uniq in ordem:
        assert _o_no(mesa, uniq)["props"]["sysfs.path"] == portas[uniq]
    caidos, nascidos = _o_que_caiu_e_nasceu(mesa, controles, list(ordem))
    assert not caidos and not nascidos

    nativo[0] = True
    _o_que_caiu_e_nasceu(mesa, controles, list(ordem))
    for uniq in ordem:
        esperado = _O_CABO_DE.get(uniq, portas[uniq])
        assert _o_no(mesa, uniq)["props"]["sysfs.path"] == esperado
    nativo[0] = False
    caidos, nascidos = _o_que_caiu_e_nasceu(mesa, controles, list(ordem))
    assert nascidos == {eh.marca_do_aparelho(u) for u in _O_CABO_DE}
    assert all(_o_no(mesa, u)["props"]["sysfs.path"] == portas[u] for u in ordem)


def test_o_no_do_cabo_acompanha_o_pad_que_cai_volta_e_troca_de_porta(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:

    controles = _a_mesa_que_o_jogo_le(mesa, monkeypatch, [False])
    porta.dar_porta(_P2, 2)
    primeira = porta.dar_porta(_P1, 1)
    presentes = [_P1, _P2]
    _o_que_caiu_e_nasceu(mesa, controles, presentes)
    assert _o_no(mesa, _P1)["props"]["sysfs.path"] == primeira

    pad_usb.esquecer_gadget(_P1, primeira)
    assert _o_que_caiu_e_nasceu(mesa, controles, presentes) == (set(), set())
    pad_usb.pad_decidido(_P1)
    caidos, _ = _o_que_caiu_e_nasceu(mesa, controles, presentes)
    assert _o_no(mesa, _P1)["props"]["sysfs.path"] == _O_CABO_DE[_P1]
    assert eh.marca_do_aparelho(_P2) not in caidos

    nova = porta.dar_porta(_P1, 4)
    caidos, nascidos = _o_que_caiu_e_nasceu(mesa, controles, presentes)
    assert _o_no(mesa, _P1)["props"]["sysfs.path"] == nova
    assert caidos <= {eh.marca_do_aparelho(_P1)} and nascidos == {eh.marca_do_aparelho(_P1)}
    assert _o_no(mesa, _P2)["props"]["sysfs.path"] == porta.interface_da_porta(2)


def test_o_modo_nativo_de_uma_volta_nao_fica_preso_na_ancora_de_quem_pergunta_depois(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _a_mesa_que_o_jogo_le(mesa, monkeypatch, [True])
    do_pad = porta.dar_porta(_P1, 1)
    _o_que_caiu_e_nasceu(mesa, controles, [_P1])
    assert _o_no(mesa, _P1)["props"]["sysfs.path"] == _O_CABO_DE[_P1]
    propria = eh.ancora_propria(_P1)
    assert propria is not None and propria.declarado == do_pad
    no_cabo = eh.ancora_propria(_P1, nativo=True)
    assert no_cabo is not None and no_cabo.declarado == _O_CABO_DE[_P1]
    assert eh.a_porta_e_dele(_P1, propria) and eh.a_porta_e_dele(_P1, no_cabo)
    assert not eh.a_porta_e_dele(_P3, no_cabo)


P_H3 = tuple(f"aa:bb:cc:00:00:{i:02x}" for i in range(1, 5))


CABO_H3, RADIO = "cabo", "radio"


class _Relogio:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t


class _Cano:
    def __init__(self) -> None:
        self._trava = threading.Lock()
        self.leitura, self.escrita = os.pipe()

    def fileno(self) -> int:
        return self.escrita

    def fechar_a_leitura(self) -> None:
        with self._trava:
            fd, self.leitura = self.leitura, -1
        if fd >= 0:
            os.close(fd)

    def close(self) -> None:
        self.fechar_a_leitura()
        with self._trava:
            fd, self.escrita = self.escrita, -1
        if fd >= 0:
            os.close(fd)


class _Processo:
    def __init__(self, *, morto: bool) -> None:
        self.stdin = _Cano()
        self.codigo: int | None = 1 if morto else None

    def poll(self) -> int | None:
        return self.codigo

    def kill(self) -> None:
        self.codigo = -9

    def wait(self, timeout: float | None = None) -> int | None:
        return self.codigo


class _Lancador:
    def __init__(self, *, morto: bool) -> None:
        self.morto = morto
        self.lancados: list[_Processo] = []

    def __call__(self, _argv: Any, **_kw: Any) -> _Processo:
        proc = _Processo(morto=self.morto)
        self.lancados.append(proc)
        return proc


@pytest.fixture
def relogio() -> _Relogio:
    return _Relogio()


def _sem_conferir(_rotulo: str) -> str | None:
    return None


def _sem_pw_cat(relogio: _Relogio) -> eh.TocadorDoRumble:
    return eh.TocadorDoRumble("m01", argv_de=lambda *_a: [], relogio=relogio)


def _esperar(condicao: Any, prazo_s: float = 3.0) -> bool:
    limite = time.monotonic() + prazo_s
    while time.monotonic() < limite:
        if condicao():
            return True
        time.sleep(0.005)
    return False


class _TocadorQueToca:
    recusado = False

    def __init__(self) -> None:
        self.corpos = 0
        self.lados: list[tuple[int, int]] = []

    def levar_o_corpo(self, *_a: Any, **_k: Any) -> None:
        self.corpos += 1

    def levar_os_lados(self, esquerdo: int, direito: int, **_k: Any) -> None:
        self.lados.append((esquerdo, direito))


class _Cabo:
    def __init__(self, donos: dict[str, str]) -> None:
        self.donos = donos

    def aparelhos(self) -> dict[str, Any]:
        return {m: SimpleNamespace(dono=d) for m, d in self.donos.items()}

    def leva_os_motores(self, _marca: str) -> bool:
        return True


def _alto(via: str, tocadores: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(ganho_da_haptica.GANHO, "pct", lambda _u: 80)
    alto = af_h3.AltoFalanteSubsystem()
    aparelhos = {u: f"m{u[-2:]}" for u in P_H3}
    for uniq, marca in aparelhos.items():
        nome = f"hefesto_haptica_{marca}"
        alto._endpoints[marca] = SimpleNamespace(module_id=1, nome=nome, marca=marca)
        if via == RADIO:
            alto._pontes[uniq] = SimpleNamespace(esta_de_pe=lambda: True)
            alto._leva_da_ponte = MappingProxyType({**alto._leva_da_ponte, uniq: True})
            alto._endpoint_da_ponte = MappingProxyType({**alto._endpoint_da_ponte, uniq: nome})
    alto._aparelho_de = MappingProxyType(aparelhos)
    alto._tocadores = MappingProxyType({aparelhos[u]: t for u, t in tocadores.items()})
    alto._cabo = _Cabo({aparelhos[u]: u for u in P_H3} if via == CABO_H3 else {})
    return alto


@pytest.fixture
def recusado(relogio: _Relogio) -> Iterator[eh.TocadorDoRumble]:
    tocador = _sem_pw_cat(relogio)
    tocador.levar_os_lados(200, 0, sink="hefesto_haptica_m01", dono=P_H3[0])
    assert _esperar(lambda: tocador.recusado)
    try:
        yield tocador
    finally:
        tocador.parar()


def test_sem_tocador_instalado_recusa_o_teto_e_diz_o_motivo(
    recusado: eh.TocadorDoRumble, relogio: _Relogio
) -> None:
    assert recusado.motivo_da_recusa == "sem_tocador"
    relogio.t += eh.RECUSA_DO_TOCADOR_S - 0.1
    assert recusado.recusado
    relogio.t += 0.2
    assert not recusado.recusado and recusado.motivo_da_recusa == ""


@pytest.mark.parametrize("via", [CABO_H3, RADIO])
@pytest.mark.parametrize("qual", range(4))
def test_com_o_tocador_recusado_o_corpo_os_lados_e_o_padrao_vao_ao_motor(
    via: str, qual: int, relogio: _Relogio, monkeypatch: pytest.MonkeyPatch
) -> None:
    tocador = _sem_pw_cat(relogio)
    tocador.levar_os_lados(200, 0, sink="s", dono=P_H3[qual])
    try:
        assert _esperar(lambda: tocador.recusado)
        outros = {u: _TocadorQueToca() for u in P_H3 if u != P_H3[qual]}
        alto = _alto(via, {P_H3[qual]: tocador, **outros}, monkeypatch)
        desfecho = alto.tocar_o_corpo(P_H3[qual], array("f", [0.5] * 64))
        assert not desfecho and desfecho.motivo == dc.RECUSA_SEM_TOCADOR
        assert alto.o_que_recusa_o_corpo(P_H3[qual]).motivo == dc.RECUSA_SEM_TOCADOR
        assert alto.levar_os_lados(P_H3[qual], 200, 0) is False
        assert alto.rota_do_padrao(P_H3[qual]) == pv.ROTA_MOTOR
        assert not tocador.tocando_o_corpo
        for uniq, outro in outros.items():
            assert alto.tocar_o_corpo(uniq, array("f", [0.5] * 64))
            assert alto.levar_os_lados(uniq, 200, 0) is True
            assert alto.rota_do_padrao(uniq) == pv.ROTA_AUDIO
            assert outro.corpos == 1 and outro.lados
        relogio.t += eh.RECUSA_DO_TOCADOR_S + 1
        assert alto.rota_do_padrao(P_H3[qual]) == pv.ROTA_AUDIO
    finally:
        tocador.parar()


def test_a_recusa_do_tocador_chama_a_queda_pelo_motor() -> None:
    ouvidos: list[str] = []
    passo = SimpleNamespace(
        queda_do_corpo=SimpleNamespace(ouvir=lambda uniq, *_a: ouvidos.append(uniq)),
        _agora_da_continua=0.0,
    )
    assert dc.RECUSA_SEM_TOCADOR not in tv.RECUSAS_SEM_QUEDA
    tv.Passo._cair_pelo_motor(  # type: ignore[arg-type]
        passo, P_H3[2], array("f", [0.4]), dc.DesfechoDoCorpo(dc.RECUSA_SEM_TOCADOR), True)
    assert ouvidos == [P_H3[2]]


def test_o_processo_que_morre_recua_um_dois_quatro_ate_o_teto(relogio: _Relogio) -> None:
    lancar = _Lancador(morto=True)
    tocador = eh.TocadorDoRumble(
        "m01", argv_de=lambda *_a: ["pw-cat"], lancar=lancar, conferir=_sem_conferir,
        relogio=relogio)
    tocador._nivel, tocador._sink = (200, 200), "s"
    esperas: list[float] = []
    for _ in range(8):
        assert not tocador.recusado
        tocador._tocar("s")
        assert tocador.recusado and tocador.motivo_da_recusa == "morreu"
        esperas.append(round(tocador._recuo.ate - relogio.t, 3))
        relogio.t = tocador._recuo.ate
    assert esperas == [1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 60.0, 60.0]
    assert len(lancar.lancados) == 8


@pytest.mark.parametrize("qual", range(4))
def test_a_recusa_solta_o_corpo_que_esperava_na_fila(qual: int, relogio: _Relogio) -> None:
    lancar = _Lancador(morto=True)
    tocador = eh.TocadorDoRumble(
        f"m0{qual + 1}", argv_de=lambda *_a: ["pw-cat"], lancar=lancar, conferir=_sem_conferir,
        relogio=relogio)
    try:
        tocador.levar_o_corpo(
            array("f", [0.5] * 480), "centro", sink="s", dono=P_H3[qual], fonte="som")
        assert _esperar(lambda: tocador.recusado)
        assert tocador.motivo_da_recusa == "morreu"
        assert not tocador.tocando_o_corpo
    finally:
        tocador.parar()


def test_o_processo_que_morre_uma_vez_volta_em_ate_dois_segundos(relogio: _Relogio) -> None:
    lancar = _Lancador(morto=True)
    tocador = eh.TocadorDoRumble(
        "m01", argv_de=lambda *_a: ["pw-cat"], lancar=lancar, conferir=_sem_conferir,
        relogio=relogio)
    tocador._nivel, tocador._sink = (200, 200), "s"
    tocador._tocar("s")
    relogio.t += 2.0
    assert not tocador.recusado


def test_quem_tocou_o_bastante_volta_ao_primeiro_degrau(relogio: _Relogio) -> None:
    recuo = eh.RecuoDoTocador(relogio)
    for _ in range(4):
        recuo.recusar("morreu")
        relogio.t = recuo.ate
    relogio.t += eh.VIVO_QUE_ZERA_O_RECUO_S
    assert eh.motivo_da_saida(
        "morreu", parado=False, renovado=False, vivo_s=eh.VIVO_QUE_ZERA_O_RECUO_S, recuo=recuo
    ) == "morreu"
    assert recuo.recusar("morreu") == eh.RECUO_INICIAL_DO_TOCADOR_S


def _tocador_no_cano_cheio(relogio: _Relogio) -> tuple[eh.TocadorDoRumble, threading.Thread]:
    lancar = _Lancador(morto=False)
    tocador = eh.TocadorDoRumble(
        "m01", argv_de=lambda *_a: ["pw-cat"], lancar=lancar, conferir=_sem_conferir,
        relogio=relogio)
    tocador._nivel = (255, 255)
    tocador._sink = "s"
    fio = threading.Thread(target=tocador._tocar, args=("s",), daemon=True)
    fio.start()
    assert _esperar(lambda: lancar.lancados)
    cano = lancar.lancados[-1].stdin

    def ler_ate_o_primeiro_bloco() -> None:
        os.set_blocking(cano.leitura, False)
        while not tocador._vivo and cano.leitura >= 0:
            try:
                os.read(cano.leitura, 65536)
            except (BlockingIOError, OSError):
                time.sleep(0.001)

    leitor = threading.Thread(target=ler_ate_o_primeiro_bloco, daemon=True)
    leitor.start()
    assert _esperar(lambda: tocador._vivo)
    leitor.join(2.0)
    time.sleep(0.2)
    return tocador, fio


def test_parar_no_meio_da_escrita_sai_parado_sem_recusa(relogio: _Relogio) -> None:
    with structlog.testing.capture_logs() as linhas:
        tocador, fio = _tocador_no_cano_cheio(relogio)
        tocador.parar()
        fio.join(3.0)
    assert not fio.is_alive()
    saidas = [x["motivo"] for x in linhas if x["event"] == "haptica_fina_saiu"]
    assert saidas == ["parado"]
    assert not [x for x in linhas if x["event"] == "haptica_fina_recusada"]
    assert not tocador.recusado


class _KernelDosCanos:
    F_GETPIPE_SZ, F_SETPIPE_SZ = fcntl.F_GETPIPE_SZ, fcntl.F_SETPIPE_SZ

    def __init__(self, teto: int) -> None:
        self.teto, self.tamanho, self.recusas = teto, eh.CANO_DO_TOCADOR, 0
        self.pedidos: list[int] = []

    def fcntl(self, _fd: int, pedido: int, tamanho: int = 0) -> int:
        if pedido == self.F_SETPIPE_SZ:
            self.pedidos.append(tamanho)
            if tamanho > max(self.teto, self.tamanho):
                self.recusas += 1
                raise PermissionError(errno.EPERM, "a cota de canos do usuário acabou")
            self.tamanho = tamanho
        return self.tamanho


@pytest.mark.parametrize(("ciclo", "teto", "cabe"), [
    (256, 1 << 20, 4096), (1024, 1 << 20, 16384), (2048, 1 << 20, 32768),
    (2048, 0, 4096), (2048, 8192, 8192)])
def test_o_cano_so_cresce_com_ciclo_perdido_e_ate_caber_o_ciclo(
    ciclo: int, teto: int, cabe: int, monkeypatch: pytest.MonkeyPatch) -> None:
    agora, dura = [10.0], ciclo / eh.TAXA_DO_ENDPOINT
    kernel = _KernelDosCanos(teto)
    monkeypatch.setattr(eh, "fcntl", kernel)
    monkeypatch.setattr(
        eh, "escrever_o_bloco", lambda *_a, **_k: agora.__setitem__(0, agora[0] + dura) or "")
    tocador = eh.TocadorDoRumble("a", argv_de=lambda *_a: [], relogio=lambda: agora[0])
    tocador._caminho.abrir(9)
    for perdido, tamanho in ((0.0, 4096), *[(dura, cabe)] * 2):
        for _ in range(4):
            agora[0] += perdido
            for _ in range(8):
                assert tocador._escrever(9, bytes(7680)) == ""
        assert kernel.tamanho == tocador._caminho.cano == tamanho
        assert (tocador.o_som_falhou_em > 0) is (tamanho > 4096)
    presa = []

    def prende(*_a: Any, **_k: Any) -> str:
        for espera in (dura, dura):
            agora[0] += espera
            presa.append(tocador.o_som_falhou_em == agora[0])
        return ""

    monkeypatch.setattr(eh, "escrever_o_bloco", prende)
    agora[0] += 9
    tocador._escrever(9, bytes(7680))
    assert presa == [False, True] and tocador.o_som_falhou_em < agora[0] + 9
    assert bool(kernel.recusas) is (teto < 32768)


def test_o_toque_seguinte_nasce_no_cano_aprendido_enquanto_a_saida_e_o_ciclo_sao_os_mesmos(
    monkeypatch: pytest.MonkeyPatch) -> None:
    agora, ciclo, vez = [10.0], [1024], itertools.count(1)
    kernel = _KernelDosCanos(1 << 20)

    def escrever(*_a: Any, **_k: Any) -> str:
        agora[0] += ciclo[0] / eh.TAXA_DO_ENDPOINT * (1 if next(vez) % 7 else 2)
        return ""

    monkeypatch.setattr(eh, "fcntl", kernel)
    monkeypatch.setattr(eh, "escrever_o_bloco", escrever)
    tocador = eh.TocadorDoRumble(
        "a", argv_de=lambda *_a: ["pw-cat"], lancar=_Lancador(morto=False),
        conferir=_sem_conferir, relogio=lambda: agora[0])

    def um_toque(saida: str) -> list[int]:
        kernel.pedidos = []
        tocador._sink = saida
        tocador._tocar(saida)
        return kernel.pedidos

    assert um_toque("a") == [4096, 8192, 16384]
    assert [um_toque("a") for _ in range(20)] == [[16384]] * 20
    assert um_toque("b") == [4096, 8192, 16384]
    ciclo[0] = 256
    assert [um_toque("b") for _ in range(2)] == [[16384], [4096]]


def test_o_cano_parado_com_o_fim_armado_diz_parado_e_sem_ele_parou_de_ler() -> None:
    leitura, escrita = os.pipe()
    os.set_blocking(escrita, False)
    try:
        while True:
            os.write(escrita, b"\0" * 65536)
    except BlockingIOError:
        pass
    try:
        fim = threading.Event()
        threading.Timer(0.1, fim.set).start()
        assert eh.escrever_o_bloco(
            escrita, b"\0" * 4096, fim, time.monotonic, continuar_no_cheio=True) == "parado"
        os.close(leitura)
        assert eh.escrever_o_bloco(
            escrita, b"\0" * 4096, threading.Event(), time.monotonic,
            continuar_no_cheio=True) == "parou_de_ler"
    finally:
        os.close(escrita)


ESPERA_DO_FIO_S = 30


def test_a_renovacao_do_rotulo_com_o_tocador_de_pe_nao_recusa(
    relogio: _Relogio, monkeypatch: pytest.MonkeyPatch
) -> None:
    tocador, fio = _tocador_no_cano_cheio(relogio)
    try:
        alto = _alto(CABO_H3, {P_H3[0]: tocador}, monkeypatch)
        monkeypatch.setattr(alto, "_a_haptica_esta_em_uso", lambda _e: False)
        processo = tocador._proc

        def renovar() -> None:
            processo.codigo = 0
            processo.stdin.fechar_a_leitura()

        endpoint = SimpleNamespace(
            marca="m01", module_id=1, rotulo_envelheceu=lambda: True, renovar_o_rotulo=renovar)
        alto._rotulo_velho_desde["m01"] = alto._relogio() - mod.ASSENTO_ASSENTA_S
        with structlog.testing.capture_logs() as linhas:
            alto._renovar_o_rotulo_da_haptica(endpoint)
            fio.join(ESPERA_DO_FIO_S)
        assert not fio.is_alive()
        assert [x["motivo"] for x in linhas if x["event"] == "haptica_fina_saiu"] == ["no_renovado"]
        assert not tocador.recusado
    finally:
        tocador.parar()


def test_o_estalo_sem_tocador_recusa_e_o_alto_falante_diz_que_nao_tocou(
    relogio: _Relogio, monkeypatch: pytest.MonkeyPatch
) -> None:
    estalo = tj.TocadorDoEstalo("hefesto_som_m01", argv_de=lambda *_a: [], relogio=relogio)
    try:
        estalo.tocar(SimpleNamespace())
        assert _esperar(lambda: estalo.recusado)
        assert estalo.motivo_da_recusa == "sem_tocador"
        alto = _alto(CABO_H3, {}, monkeypatch)
        monkeypatch.setattr(alto, "uniqs_com_no", lambda: [P_H3[0]])
        monkeypatch.setattr(alto, "_tocador_do_estalo", lambda _s: estalo)
        monkeypatch.setattr(
            "hefesto_dualsense4unix.integrations.alto_falante_bt.nome_do_sink",
            lambda _u: "hefesto_som_m01")
        assert alto.tocar_o_estalo(P_H3[0], SimpleNamespace()) is False
    finally:
        estalo.parar()


class _ProcessoQueFechaAoMorrer(_Processo):
    def kill(self) -> None:
        super().kill()
        self.stdin.fechar_a_leitura()


def _tocar_ate_sair(alvo: Any, tocador: Any, lancados: list[_Processo]) -> None:
    fio = threading.Thread(target=alvo, daemon=True)
    fio.start()
    assert _esperar(lambda: lancados)
    cano = lancados[0].stdin
    os.set_blocking(cano.leitura, False)
    while not tocador._vivo and fio.is_alive() and cano.leitura >= 0:
        try:
            os.read(cano.leitura, 65536)
        except (BlockingIOError, OSError):
            time.sleep(0.001)
    fio.join(5.0)
    assert not fio.is_alive()


@pytest.mark.parametrize("qual", ["rumble", "estalo"])
def test_o_no_errado_segura_o_teto_mesmo_com_a_morte_que_vem_depois(
    qual: str, relogio: _Relogio
) -> None:
    lancados: list[_Processo] = []

    def lancar(_argv: Any, **_kw: Any) -> _Processo:
        proc = _ProcessoQueFechaAoMorrer(morto=False)
        lancados.append(proc)
        return proc

    tocador: Any
    if qual == "rumble":
        tocador = eh.TocadorDoRumble(
            "m01", argv_de=lambda *_a: ["pw-cat"], lancar=lancar,
            conferir=lambda _r: "a_caixa_da_sala", relogio=relogio)
        tocador._nivel, tocador._sink = (200, 200), "s"
        _tocar_ate_sair(lambda: tocador._tocar("s"), tocador, lancados)
    else:
        tocador = tj.TocadorDoEstalo(
            "hefesto_som_m01", argv_de=lambda *_a: ["pw-cat"], lancar=lancar,
            conferir=lambda _r: "a_caixa_da_sala", folga_s=60.0, relogio=relogio)
        _tocar_ate_sair(tocador._tocar, tocador, lancados)
    try:
        assert len(lancados) == 1
        relogio.t += 2 * eh.RECUO_INICIAL_DO_TOCADOR_S + 1
        assert tocador.recusado
        assert tocador.motivo_da_recusa in ("ligada_a_outro_no", "ligado_a_outro_no")
        relogio.t += eh.RECUSA_DO_TOCADOR_S
        assert not tocador.recusado
    finally:
        tocador.parar()
        for proc in lancados:
            proc.stdin.close()


def test_o_estalo_que_morre_recua_como_o_tocador(relogio: _Relogio) -> None:
    lancar = _Lancador(morto=True)
    estalo = tj.TocadorDoEstalo(
        "hefesto_som_m01", argv_de=lambda *_a: ["pw-cat"], lancar=lancar,
        conferir=_sem_conferir, relogio=relogio)
    estalo._tocar()
    assert estalo.recusado and estalo.motivo_da_recusa == "morreu"
    relogio.t += eh.RECUO_INICIAL_DO_TOCADOR_S
    assert not estalo.recusado


RAIZ_H4 = pathlib.Path(__file__).resolve().parents[2]


sys.path.insert(0, str(RAIZ_H4 / "src"))


sys.path.insert(0, str(RAIZ_H4 / "src/hefesto_dualsense4unix/interface"))


@pytest.fixture
def mesa_h4(tmp_path: Any) -> _MesaH9:
    return _MesaH9(tmp_path)


async def _testar(mesa_h4: _MesaH9, uniq: str, weak: int, strong: int) -> dict[str, Any]:
    return await mesa_h4.server._handle_rumble_set({"weak": weak, "strong": strong, "uniq": uniq})


@pytest.mark.asyncio
async def test_os_dois_pares_ficam_no_servico(mesa_h4: _MesaH9) -> None:
    p1, p2 = mesa_h4.uniqs[0], mesa_h4.uniqs[1]
    assert (await _testar(mesa_h4, p1, 160, 220))["status"] == "ok"
    assert (await _testar(mesa_h4, p2, 100, 50))["status"] == "ok"

    fixados = pares_fixados(mesa_h4.config)
    assert ({u: (w, s) for u, (w, s, _em) in fixados.items()} == {p1: (160, 220), p2: (100, 50)})
    assert mesa_h4.backend.get_output_target_uniq() is None


@pytest.mark.asyncio
async def test_o_parar_de_um_deixa_o_outro_tremendo(mesa_h4: _MesaH9) -> None:
    p1, p2 = mesa_h4.uniqs[0], mesa_h4.uniqs[1]
    await _testar(mesa_h4, p1, 160, 220)
    await _testar(mesa_h4, p2, 100, 50)

    resposta = await mesa_h4.server._handle_rumble_stop({"uniq": p1})
    assert resposta["status"] == "ok"
    mesa_h4.limpar_motores()
    mesa_h4.ticks(4)

    assert not any(v for _lado, v in mesa_h4.motores_de(p1))
    assert mesa_h4.motores_de(p2) == [("left", 50), ("right", 100)] * 4


@pytest.mark.asyncio
async def test_devolver_um_ao_jogo_nao_solta_o_outro(mesa_h4: _MesaH9) -> None:
    p1, p2 = mesa_h4.uniqs[0], mesa_h4.uniqs[1]
    await _testar(mesa_h4, p1, 160, 220)
    await _testar(mesa_h4, p2, 100, 50)
    await mesa_h4.server._handle_rumble_stop({"uniq": p1})
    await mesa_h4.server._handle_rumble_passthrough({"enabled": True, "uniq": p1})

    assert set(pares_fixados(mesa_h4.config)) == {p2}
    assert mesa_h4.config.rumble_active == (100, 50)
    await mesa_h4.server._handle_rumble_passthrough({"enabled": True, "uniq": p2})
    assert pares_fixados(mesa_h4.config) == {}
    assert mesa_h4.config.rumble_active is None


@pytest.mark.asyncio
async def test_a_ociosidade_solta_so_o_controle_que_ninguem_rebate(mesa_h4: _MesaH9) -> None:
    p1, p2 = mesa_h4.uniqs[0], mesa_h4.uniqs[1]
    await _testar(mesa_h4, p1, 160, 220)
    await _testar(mesa_h4, p2, 100, 50)
    fixados = pares_fixados(mesa_h4.config)
    w, s, _em = fixados[p1]
    fixados[p1] = (w, s, 0.0)
    w, s, _em = fixados[p2]
    fixados[p2] = (w, s, 1000.0)
    reassert_rumble(mesa_h4.daemon, 1001.0)
    assert set(pares_fixados(mesa_h4.config)) == {p2}


@pytest.mark.asyncio
async def test_controle_fora_da_mesa_recusa_e_nao_arma_nada(mesa_h4: _MesaH9) -> None:
    resposta = await _testar(mesa_h4, "aa:bb:cc:00:00:99", 160, 220)
    assert resposta["status"] == "recusado"
    assert pares_fixados(mesa_h4.config) == {}
    assert mesa_h4.config.rumble_active is None


@pytest.mark.asyncio
async def test_o_gesto_sem_controle_continua_sendo_o_par_da_mesa(mesa_h4: _MesaH9) -> None:
    p1, p2 = mesa_h4.uniqs[0], mesa_h4.uniqs[1]
    await _testar(mesa_h4, p1, 160, 220)
    await mesa_h4.server._handle_controller_target_set({"index": mesa_h4.indice_de(p2)})
    await mesa_h4.server._handle_rumble_set({"weak": 30, "strong": 40})
    assert set(pares_fixados(mesa_h4.config)) == {p2}
    mesa_h4.limpar_motores()
    mesa_h4.ticks(2)
    assert not any(v for _lado, v in mesa_h4.motores_de(p1))


@pytest.mark.asyncio
async def test_o_teste_de_um_nao_cala_o_jogo_no_outro(mesa_h4: _MesaH9) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import apply_game_rumble

    p1, p2 = mesa_h4.uniqs[0], mesa_h4.uniqs[1]
    daemon = mesa_h4.daemon_de_verdade()
    await _testar(mesa_h4, p2, 100, 50)
    mesa_h4.limpar_motores()

    assert apply_game_rumble(daemon, 80, 120, target_uniq=p1) is not None
    assert any(v for _lado, v in mesa_h4.motores_de(p1))
    assert apply_game_rumble(daemon, 80, 120, target_uniq=p2) is None
    assert not any(v for _lado, v in mesa_h4.motores_de(p2))


@pytest.mark.asyncio
async def test_o_par_da_mesa_inteira_cala_o_jogo_em_todos(mesa_h4: _MesaH9) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import apply_game_rumble

    daemon = mesa_h4.daemon_de_verdade()
    await mesa_h4.server._handle_rumble_set({"weak": 30, "strong": 40})
    assert mesa_h4.config.rumble_active_uniq is None
    for uniq in mesa_h4.uniqs:
        assert apply_game_rumble(daemon, 80, 120, target_uniq=uniq) is None


P1 = "aa:bb:cc:00:00:01"


P2 = "aa:bb:cc:00:00:02"


class _Ponte:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []

    def chamar(self, metodo: str, **k: Any) -> bool:
        self.chamadas.append(("chamar", (metodo,), k))
        return True

    def __getattr__(self, nome: str) -> Any:
        def registrar(*a: Any, **k: Any) -> Any:
            self.chamadas.append((nome, a, k))
            if nome == "haptica_testar":
                return True, {"status": "ok"}
            return (True, None) if nome.endswith("_checked") else True

        return registrar


@pytest.fixture
def aba() -> Any:
    import pacotes
    from pacotes import a05_vibracao

    a05_vibracao.parar_o_teste()
    a05_vibracao.parar_o_teste_da_haptica()
    yield pacotes, a05_vibracao
    a05_vibracao.parar_o_teste()
    a05_vibracao.parar_o_teste_da_haptica()


def _ctx(pacotes: Any) -> Any:
    return pacotes.Contexto(
        state={"active_profile": "Ensaio", "rumble_policy": "balanceado",
               "rumble_ff": {}},
        mesa=[{"pref": "p1", "jogador": 1, "uniq": P1, "nome": "P1", "via": "USB",
               "cor": "starlight-blue"},
              {"pref": "p2", "jogador": 2, "uniq": P2, "nome": "P2", "via": "BT",
               "cor": "midnight-black"}],
        conectados=[{"uniq": P1, "connected": True, "transport": "usb", "index": 0,
                     "player": 1},
                    {"uniq": P2, "connected": True, "transport": "bt", "index": 1,
                     "player": 2}],
        estados={})


def _clicar(aba: Any, gesto: str, uniq: str, ponte: _Ponte) -> None:
    pacotes, _a05 = aba
    pacotes.gesto_da_pagina("05-vibracao.html", gesto)(
        _ctx(pacotes), {"uniq": uniq, "controle": "p1"}, ponte)


def test_na_aba_os_dois_testes_ficam_ligados(aba: Any) -> None:
    _pacotes, a05 = aba
    ponte = _Ponte()
    _clicar(aba, "testar", P1, ponte)
    _clicar(aba, "testar", P2, ponte)
    assert a05.em_teste() == {P1, P2}
    enderecos = [k.get("uniq") for n, _a, k in ponte.chamadas if n == "rumble_set_checked"]
    assert enderecos == [P1, P2]


def test_a_aba_nao_mira_o_seletor_global(aba: Any) -> None:
    ponte = _Ponte()
    _clicar(aba, "testar", P1, ponte)
    _clicar(aba, "parar", P1, ponte)
    assert not any(n == "chamar" for n, _a, _k in ponte.chamadas)


def test_o_parar_da_aba_leva_o_controle(aba: Any) -> None:
    _pacotes, a05 = aba
    ponte = _Ponte()
    _clicar(aba, "testar", P1, ponte)
    _clicar(aba, "testar", P2, ponte)
    ponte.chamadas.clear()
    _clicar(aba, "parar", P1, ponte)
    pedidos = {n: k.get("uniq") for n, _a, k in ponte.chamadas}
    assert pedidos == {"rumble_stop_checked": P1, "rumble_passthrough": P1}
    assert a05.em_teste() == {P2}


def test_o_coracao_rebate_cada_teste_com_o_endereco_dele(aba: Any) -> None:
    pacotes, a05 = aba
    ponte = _Ponte()
    _clicar(aba, "testar", P1, ponte)
    _clicar(aba, "testar", P2, ponte)
    ponte.chamadas.clear()
    for batida in a05._bater_o_coracao_do_teste(_ctx(pacotes), ponte).values():
        batida()
    enderecos = sorted(k.get("uniq") for n, _a, k in ponte.chamadas if n == "rumble_set_checked")
    assert enderecos == [P1, P2]


def test_a_haptica_dos_dois_controles_fica_ligada(aba: Any) -> None:
    _pacotes, a05 = aba
    ponte = _Ponte()
    _clicar(aba, "testar-haptica", P1, ponte)
    _clicar(aba, "testar-haptica", P2, ponte)
    assert a05.em_teste_da_haptica() == {P1, P2}
    assert (not any(n == "haptica_testar" and a[1] is False and a[0] == P1
                   for n, a, _k in ponte.chamadas))
    ponte.chamadas.clear()
    _clicar(aba, "parar", P1, ponte)
    assert a05.em_teste_da_haptica() == {P2}


@pytest.mark.asyncio
async def test_o_resumo_solto_de_fora_nao_ressuscita_o_par_velho(mesa_h4: _MesaH9) -> None:
    p1, p2 = mesa_h4.uniqs[0], mesa_h4.uniqs[1]
    await _testar(mesa_h4, p1, 160, 220)
    await _testar(mesa_h4, p2, 100, 50)
    mesa_h4.config.rumble_active = None
    mesa_h4.config.rumble_active_uniq = None
    await _testar(mesa_h4, p1, 30, 40)

    assert set(pares_fixados(mesa_h4.config)) == {p1}
    mesa_h4.limpar_motores()
    mesa_h4.ticks(2)
    assert not any(v for _lado, v in mesa_h4.motores_de(p2))


P1_H5 = "aa:bb:cc:00:00:11"


P2_H5 = "aa:bb:cc:00:00:12"


_VIBRA = tv.Receita(vibracao_por_tiro=True)


def _do_estilo(_uniq: str) -> str:
    return "do_estilo"


def _bordas(sequencia: list[tuple[float, int, int]], uniq: str = P1_H5) -> list[tv.Evento]:
    borda = tv.BordaDoRumble()
    eventos: list[tv.Evento] = []
    for instante, fraco, forte in sequencia:
        eventos += borda.ver(uniq, fraco, forte, instante)
    return eventos


def test_a_subida_de_0_a_200_em_8_ms_gera_um_toque() -> None:
    eventos = _bordas([(0.000, 0, 0), (0.004, 0, 100), (0.008, 0, 200)])
    assert len(eventos) == 1
    assert eventos[0].tipo == tv.TIPO_RUMBLE and eventos[0].lado == tv.LADO_ESQUERDO


def test_o_nivel_sustentado_de_200_nao_gera_dois() -> None:
    sequencia = [(0.0, 0, 0)] + [(0.01 + i * 0.05, 200, 200) for i in range(40)]
    assert len(_bordas(sequencia)) == 1


def test_o_pedido_do_cosmic_osk_gera_zero() -> None:
    sequencia = [(i * 0.05, 0, 0) for i in range(200)]
    assert _bordas(sequencia) == []


def test_o_mesmo_pedido_repetido_nao_e_borda() -> None:
    sequencia = [(i * 0.05, 160, 160) for i in range(100)]
    assert len(_bordas(sequencia)) <= 1


def test_a_rajada_que_solta_entre_tiros_da_um_toque_por_tiro() -> None:
    sequencia = []
    for i in range(10):
        sequencia += [(i * 0.1, 0, 220), (i * 0.1 + 0.04, 0, 0)]
    assert len(_bordas(sequencia)) == 10


def test_o_tiro_por_cima_do_motor_ligado_tambem_e_borda() -> None:
    sequencia = [(0.0, 0, 120), (0.2, 0, 220), (0.25, 0, 120), (0.4, 0, 220)]
    assert len(_bordas(sequencia)) == 3


class Toques:
    def __init__(self) -> None:
        self.feitos: list[tuple[str, float, str, int]] = []

    def __call__(self, uniq: str, energia: float, lado: str, duracao_ms: int) -> bool:
        self.feitos.append((uniq, energia, lado, duracao_ms))
        return True


def _xbox(_uniq: str) -> tv.EstadoDoCanal:
    return tv.EstadoDoCanal(modo=tv.MODO_XBOX, ha_jogo=True)


def test_um_tiro_no_xbox_e_um_toque_no_controle_dele() -> None:
    toques = Toques()
    motor = tv.TatoVivo([tv.AtuadorDaHaptica(toques, escolha_de=_do_estilo)])
    for evento in _bordas([(0.0, 0, 0), (0.008, 0, 200)], P2_H5):
        motor.anotar(evento)
    motor.tique(0.01, _xbox, _VIBRA)
    assert [(u, d) for u, _e, _l, d in toques.feitos] == [(P2_H5, 40)]


def test_o_jogo_com_audio_nos_canais_3_e_4_gera_zero() -> None:
    toques = Toques()
    motor = tv.TatoVivo([tv.AtuadorDaHaptica(toques, escolha_de=_do_estilo)])
    estado = tv.EstadoDoCanal(
        modo=tv.MODO_DUALSENSE, visto_ha_s={"audio_do_jogo": 0.2},
        sessao_aberta=True, ha_jogo=True,
    )
    for evento in _bordas([(0.0, 0, 0), (0.008, 0, 200)]):
        motor.anotar(evento)
    motor.tique(0.01, lambda _u: estado, _VIBRA)
    assert toques.feitos == []


def test_a_rajada_de_tiros_para_no_teto_de_12_por_segundo() -> None:
    toques = Toques()
    motor = tv.TatoVivo([tv.AtuadorDaHaptica(toques, escolha_de=_do_estilo)])
    for i in range(25):
        agora = i * 0.04
        for evento in _bordas([(agora, 0, 0), (agora + 0.001, 0, 230)]):
            motor.anotar(evento)
        motor.tique(agora + 0.002, _xbox, _VIBRA)
    assert len(toques.feitos) == tv.TETO_POR_CONTROLE


def test_sem_a_vibracao_por_tiro_na_receita_nao_ha_toque() -> None:
    toques = Toques()
    motor = tv.TatoVivo([tv.AtuadorDaHaptica(toques, escolha_de=_do_estilo)])
    for evento in _bordas([(0.0, 0, 0), (0.008, 0, 200)]):
        motor.anotar(evento)
    motor.tique(0.01, _xbox, tv.Receita(reacao_ao_tiro="pulsa"))
    assert toques.feitos == []


def test_o_motor_desligado_nao_anota_o_rumble() -> None:
    motor = tv.TatoVivo([])
    daemon = SimpleNamespace(_tato_vivo=motor)
    tv.anotar_o_rumble(daemon, P1_H5, 0, 200, 0.0)
    assert motor.contadores["eventos"] == 0
    motor.ligado = True
    tv.anotar_o_rumble(daemon, P1_H5, 0, 0, 0.1)
    tv.anotar_o_rumble(daemon, P1_H5, 0, 200, 0.2)
    assert motor.contadores["eventos"] == 1


def _rms(amostras: Any) -> float:
    return math.sqrt(sum(x * x for x in amostras) / max(1, len(amostras)))


def test_a_forma_do_toque_ataca_rapido_cai_e_acaba_em_silencio() -> None:
    toque = eh.forma_do_toque(0.8, 40)
    assert len(toque) == 48 * 40
    assert toque[0] == 0.0
    um_ciclo = 48000 // eh.FREQUENCIA_DO_TOQUE_HZ
    assert max(abs(x) for x in toque[: um_ciclo]) >= 0.4
    assert max(abs(x) for x in toque) <= 0.8 + 1e-6
    assert _rms(toque[-48 * 5:]) < 0.05 * _rms(toque[: 48 * 10])
    assert abs(toque[-1]) < 1e-3


@pytest.mark.parametrize("duracao", [10, 25, 60, 200])
def test_a_duracao_do_toque_vem_da_receita_e_fica_entre_25_e_60(duracao: int) -> None:
    receita = tv.Receita.de({"vibracao_por_tiro": True, "duracao_do_toque_ms": duracao})
    assert 25 <= receita.duracao_do_toque_ms <= 60


def _canais(bloco: bytes) -> list[array_h5.array[float]]:
    quadros = array_h5.array("f")
    quadros.frombytes(bloco)
    return [quadros[c::4] for c in range(4)]


def test_o_tocador_soma_o_toque_ao_bloco_e_volta_ao_silencio() -> None:
    tocador = eh.TocadorDoRumble(
        "x", argv_de=lambda _s, _r: [], conferir=lambda _r: None, folga_s=0.05
    )
    try:
        tocador.tocar_o_toque(1.0, tv.LADO_ESQUERDO, 40, sink="", dono=P1_H5)
        blocos = [tocador.proximo_bloco((0, 0), (0, 0), 0) for _ in range(5)]
    finally:
        tocador.parar()
    com_toque_h5 = blocos[:4]
    assert all(max(abs(x) for x in _canais(b)[2]) > 0.0 for b in com_toque_h5[:2])
    assert all(max(abs(x) for x in _canais(b)[3]) == 0.0 for b in com_toque_h5)
    assert all(max(abs(x) for x in _canais(b)[0] + _canais(b)[1]) == 0.0 for b in blocos)
    assert blocos[4] == bytes(len(blocos[4]))
    assert not tocador.tocando_o_toque


def test_o_toque_por_cima_do_seno_nao_passa_de_um() -> None:
    tocador = eh.TocadorDoRumble(
        "APARELHOTESTEX", argv_de=lambda *_a: [], ganho_da_via=lambda _dono: 1.0
    )
    try:
        tocador.tocar_o_toque(1.0, "centro", 40, sink="", dono="d")
        misturado = tocador.proximo_bloco((255, 255), (255, 255), 0)
    finally:
        tocador.parar()
    assert max(abs(x) for c in _canais(misturado) for x in c) <= 1.0


@pytest.fixture
def com_toque_h5(mundo: _Mundo, monkeypatch: pytest.MonkeyPatch) -> _Mundo:
    def tocar_o_toque(self: Any, energia: float, lado: str, duracao_ms: int, *,
                      sink: str, dono: str) -> None:
        self.__dict__.setdefault("toques", []).append((dono, sink, lado, duracao_ms))

    monkeypatch.setattr(_Tocador, "tocar_o_toque", tocar_o_toque, raising=False)
    motor = tv.TatoVivo(tv.atuadores_de_producao(mundo.daemon))
    motor.ligado = True
    motor.escolhas = {u.replace(":", "").lower(): "do_estilo" for u in _QUATRO}
    mundo.daemon._tato_vivo = motor
    return mundo


def _toques(m: _Mundo, uniq: str) -> list[Any]:
    tocador = _Tocador.criados.get(_MARCA[uniq])
    return list(getattr(tocador, "toques", []))


@pytest.mark.parametrize("transporte", ["cabo", "radio"])
@pytest.mark.parametrize("lugar", [1, 2, 3, 4])
def test_cada_controle_toca_o_seu_no_cabo_e_no_radio(
    com_toque_h5: _Mundo, transporte: str, lugar: int
) -> None:
    m = com_toque_h5
    controles = (_no_cabo_os_quatro(m) if transporte == "cabo" else _no_radio_os_quatro(m))
    m.mesa.volta(*controles)
    uniq = _QUATRO[lugar - 1]
    m.rumble(uniq, 0, 0)
    m.rumble(uniq, 0, 220)
    m.mesa.volta(*controles)
    motor = m.daemon._tato_vivo
    motor.tique(1.0, _xbox, _VIBRA)
    assert [t[0] for t in _toques(m, uniq)] == [uniq], "vibracao.haptics_vcm"
    for outro in _QUATRO:
        if outro != uniq:
            assert _toques(m, outro) == []


def test_o_pad_uhid_nao_leva_a_borda_ao_motor(com_toque_h5: _Mundo) -> None:

    m = com_toque_h5
    m.mesa.volta(*_no_cabo_os_quatro(m))
    pad = UhidDualSense(player=1)
    m.rumble(_QUATRO[0], 0, 220, vpad=pad)
    assert m.daemon._tato_vivo.contadores["eventos"] == 0


@pytest.mark.parametrize(
    ("mults", "par", "lado", "energia"),
    [
        ((1.0, 0.5), (0, 150), tv.LADO_ESQUERDO, 75),
        ((0.0, 1.0), (200, 200), tv.LADO_CENTRO, 200),
    ],
)
@pytest.mark.parametrize("transporte", ["cabo", "radio"])
@pytest.mark.parametrize("lugar", [1, 2, 3, 4])
def test_a_borda_e_o_lado_vem_do_pedido_cru_e_a_energia_da_barra(
    com_toque_h5: _Mundo,
    monkeypatch: pytest.MonkeyPatch,
    transporte: str,
    lugar: int,
    mults: tuple[float, float],
    par: tuple[int, int],
    lado: str,
    energia: int,
) -> None:

    m = com_toque_h5
    monkeypatch.setattr(gp, "_mults_por_motor", lambda *_a: mults)
    controles = (_no_cabo_os_quatro(m) if transporte == "cabo" else _no_radio_os_quatro(m))
    m.mesa.volta(*controles)
    uniq = _QUATRO[lugar - 1]
    m.rumble(uniq, 0, 0)
    m.rumble(uniq, *par)
    eventos = list(m.daemon._tato_vivo._fila)
    assert [(e.uniq, e.tipo, e.lado) for e in eventos] == [(uniq, tv.TIPO_RUMBLE, lado)]
    assert eventos[0].energia == pytest.approx(energia / 255.0)


RAIZ_H6 = pathlib.Path(__file__).resolve().parents[2]


sys.path.insert(0, str(RAIZ_H6 / "src"))


sys.path.insert(0, str(RAIZ_H6 / "src/hefesto_dualsense4unix/interface"))


PAGINA = "05-vibracao.html"


ENDERECOS_QUE_SO_PINTAM = ("desenho", "identidade")


@pytest.fixture(scope="module")
def ensaio() -> str:
    import onde

    arq = onde.pagina(PAGINA)
    assert arq.exists()
    return arq.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def gerador(tmp_path_factory: pytest.TempPathFactory):
    import importlib
    import os

    destino = tmp_path_factory.mktemp("ensaio-da-regua")
    antes = os.environ.get("HEFESTO_ENSAIO")
    os.environ["HEFESTO_ENSAIO"] = str(destino)
    try:
        mod = importlib.import_module("aba05")
        yield mod
    finally:
        if antes is None:
            os.environ.pop("HEFESTO_ENSAIO", None)
        else:
            os.environ["HEFESTO_ENSAIO"] = antes


def _gestos_registrados() -> set[str]:
    import pacotes

    return {nome for pagina, nome in pacotes.GESTOS if pagina in (PAGINA, "*")}


def test_nenhum_papel_desta_aba_fica_sem_gesto(ensaio: str) -> None:
    papeis = {g.nome for g in _regua._papeis_cravados(ensaio)}
    assert papeis
    orfaos = papeis - _gestos_registrados()
    assert not orfaos


def test_o_gerador_reprova_um_papel_orfao(gerador, ensaio: str) -> None:
    envenenado = ensaio.replace('data-hef="identidade"', 'data-papel="identidade"', 1)
    assert envenenado != ensaio
    with pytest.raises(SystemExit):
        gerador._conferir(envenenado)
    gerador._conferir(ensaio)


def test_os_quatro_enderecos_continuam_existindo(ensaio: str) -> None:
    sombreados = {"desenho"}
    campos = {c.chave for c in _regua._campos_cravados(ensaio)}
    assert "plastico" in campos
    for nome in ENDERECOS_QUE_SO_PINTAM:
        if nome in sombreados:
            continue
        assert nome in campos


def test_o_atributo_que_sobrou_e_o_que_nao_dispara_clique(ensaio: str) -> None:
    for nome in ENDERECOS_QUE_SO_PINTAM:
        assert f'data-hef="{nome}"' in ensaio
        assert f'data-papel="{nome}"' not in ensaio


def test_os_dois_botoes_de_verdade_continuam_clicaveis(ensaio: str) -> None:
    import onde

    publicado = onde.pagina(PAGINA, publicado=True).read_text(encoding="utf-8")
    assert 'data-papel="forca"' not in publicado
    assert 'data-papel="forca"' not in ensaio
    for nome in ("testar", "parar"):
        assert f'data-papel="{nome}"' in ensaio
        assert nome in _gestos_registrados()


_CABECA_MEDIDA = bytes.fromhex("32 10 91 07 fe 00 00 00 00 ff 01 92 40".replace(" ", ""))


def _pcm(quadros: int, *, canal: int, amplitude: int = 20000) -> bytes:
    dados = bytearray()
    for n in range(quadros):
        for c in range(4):
            v = amplitude if (c == canal and (n // 240) % 2 == 0) else 0
            dados += struct.pack("<h", v)
    return bytes(dados)


def _fonte_de(dados: bytes):
    estado = {"i": 0}

    def ler(quantos: int) -> bytes:
        i = estado["i"]
        pedaco = dados[i : i + quantos]
        estado["i"] = i + len(pedaco)
        return pedaco

    return ler


def _escritor_para(escritas: list[bytes]):
    def escrever(report: bytes) -> int:
        escritas.append(report)
        return len(report)

    return escrever


def _bomba(dados: bytes, *, fonte_do_som: bytes | None = None, **kw):
    escritas: list[bytes] = []
    bomba = af.BombaDeSomPeloRadio(
        fonte=bytes if fonte_do_som is None else _fonte_de(fonte_do_som),
        fonte_haptica=_fonte_de(dados),
        escritor=_escritor_para(escritas),
        seco=False,
        **kw,
    )
    return bomba, escritas


def _so_a_haptica(bloco: bytes, *, contador: int = 1, seq: int = 1) -> bytes:
    return af.montar_relatorio_combinado(
        seq=seq,
        controle=af.controle_de_audio_035(contador_de_quadros=contador),
        common=bytes(af.COMMON_LEN),
        haptico=bloco,
    )


def test_o_report_da_haptica_leva_os_blocos_que_vibraram_na_mao() -> None:
    report = _so_a_haptica(bytes(range(64)))
    assert len(report) == af.TAMANHO_DO_DEGRAU[0x33]
    assert report[:2] == bytes((0x33, 0x10))
    assert report[2:11] == _CABECA_MEDIDA[2:11]
    assert report[11:13] == bytes((0x90, 63))
    assert report[76:78] == bytes((0x92, 0x40))
    assert report[78:142] == bytes(range(64)), "vibracao.haptics_vcm"
    assert report[142:-4] == bytes(len(report) - 142 - 4)


def test_o_crc_e_o_do_produto_e_fecha() -> None:
    report = _so_a_haptica(bytes(64), contador=9, seq=3)
    esperado = af.bt_crc32(report[:-4], seed=af.BT_CRC_SEED)
    assert report[-4:] == esperado.to_bytes(4, "little")


def test_sem_o_0x10_a_bomba_nao_monta() -> None:
    bomba, _ = _bomba(_pcm(512, canal=2))
    report = bomba.um_report() or b""
    assert report[11] == 0x90
    assert report[76] == 0x92


def test_um_report_por_bloco_e_a_fonte_e_o_relogio() -> None:
    bomba, _ = _bomba(_pcm(512 * 3, canal=2))
    for _ in range(3):
        assert bomba.um_report() is not None
    assert bomba.um_report() is None
    assert bomba.contagem.blocos_hapticos == 3


def test_o_pico_e_os_mudos_separam_o_jogo_quieto_da_ponte_morta() -> None:
    bomba, _ = _bomba(_pcm(512 * 2, canal=2) + bytes(512 * 2 * 8))
    while bomba.um_report() is not None:
        pass
    assert bomba.contagem.blocos_hapticos == 4
    assert bomba.contagem.hapticos_mudos == 2
    assert bomba.contagem.pico_haptico > 60


def test_a_voz_do_jogo_nao_vai_para_os_motores() -> None:
    bomba, _ = _bomba(_pcm(512 * 2, canal=0) + _pcm(512 * 2, canal=1))
    while bomba.um_report() is not None:
        pass
    assert bomba.contagem.blocos_hapticos == 4
    assert bomba.contagem.hapticos_mudos == 4


def test_a_sequencia_anda_e_o_contador_de_quadros_tambem() -> None:
    bomba, escritas = _bomba(_pcm(512 * 3, canal=3))
    while True:
        r = bomba.um_report()
        if r is None:
            break
        bomba.escrever(r)
    assert [e[1] >> 4 for e in escritas] == [0, 1, 2]
    assert [e[10] for e in escritas] == [0, 1, 2]


def test_o_microfone_e_perguntado_a_cada_report() -> None:
    respostas = iter([True, False, True])
    bomba, escritas = _bomba(_pcm(512 * 3, canal=2), com_microfone=lambda: next(respostas))
    while True:
        r = bomba.um_report()
        if r is None:
            break
        bomba.escrever(r)
    assert [e[4] for e in escritas] == [af.ENABLES_COM_MIC, af.ENABLES_SEM_MIC, af.ENABLES_COM_MIC]


def test_seca_a_bomba_nao_escreve_um_byte() -> None:
    escritas: list[bytes] = []
    bomba = af.BombaDeSomPeloRadio(
        fonte=bytes,
        fonte_haptica=_fonte_de(_pcm(512, canal=2)),
        escritor=_escritor_para(escritas),
        seco=True,
    )
    assert bomba.escrever(bomba.um_report() or b"") is True
    assert escritas == []
    assert bomba.contagem.escritas_aceitas_pelo_kernel == 0


def test_sem_fonte_de_haptica_a_bomba_de_som_segue_como_antes() -> None:
    bomba = af.BombaDeSomPeloRadio(fonte=lambda _n: b"")
    assert bomba.fonte_haptica is None
    assert bomba.um_report() is None
    assert bomba.bytes_de_pcm_por_report == af.BYTES_DE_PCM_POR_QUADRO


def test_o_intervalo_e_o_medido_do_radio() -> None:
    bomba, _ = _bomba(b"")
    assert bomba.intervalo_de_envio_s == pytest.approx(512 / 48000)
    assert af.QUADROS_POR_BLOCO_HAPTICO * 2 * af.CANAIS_DA_HAPTICA == 4096


def test_o_conversor_e_preguicoso() -> None:
    bomba, _ = _bomba(_pcm(512, canal=2))
    assert bomba._conversor is None
    bomba.um_report()
    assert isinstance(bomba._conversor, ConversorDeHaptica)


def _com_os_dois(som: bytes, haptica: int) -> list[bytes]:
    bomba, _ = _bomba(_pcm(len(som) // 4, canal=2, amplitude=haptica), fonte_do_som=som,
                      so_com_sinal=True)
    saidas: list[bytes] = []
    while (report := bomba.um_report()) is not None:
        if report:
            saidas.append(report)
    return saidas


def _som(quadros: int, valor: int) -> bytes:
    return valor.to_bytes(2, "little", signed=True) * (2 * quadros)


def test_o_som_que_ninguem_ouve_nao_ocupa_o_radio_e_a_vibracao_segue() -> None:
    saidas = _com_os_dois(_som(512 * 20, af.PICO_INAUDIVEL - 1), 9000)
    assert len(saidas) >= 15
    assert {(r[0], len(r)) for r in saidas} == {(0x33, 206)}


def test_o_som_audivel_vai_com_a_vibracao_no_relatorio_inteiro() -> None:
    saidas = _com_os_dois(_som(512 * 20, -af.PICO_INAUDIVEL), 9000)
    assert len(saidas) >= 15
    assert {(r[0], len(r)) for r in saidas} == {(0x36, 398)}, "audio.saida_dedicada audio.alto_falante"


def test_o_quadro_de_som_vai_inteiro_no_seu_bloco_do_degrau() -> None:
    quadro = bytes((i * 7 + 1) & 0xFF for i in range(af.BYTES_POR_QUADRO_OPUS))
    report = af.montar_relatorio_combinado(
        seq=2, controle=af.controle_de_audio_035(contador_de_quadros=5),
        common=bytes(af.COMMON_LEN), haptico=bytes(range(64)), quadro_de_som=quadro)
    assert (report[0], len(report)) == (0x36, af.TAMANHO_DO_DEGRAU[0x36]), "audio.saida_dedicada.payload_do_degrau"
    assert [(report[p], report[p + 1]) for p in (2, 11, 76, 142)] == [(0x91, 7), (0x90, 63), (0x92, 64), (0x93, 200)]
    assert report[144:344] == quadro
    assert report[344:-4] == bytes(len(report) - 344 - 4)
    assert report[-4:] == af.bt_crc32(report[:-4], seed=af.BT_CRC_SEED).to_bytes(4, "little")


def test_o_fim_do_som_toca_inteiro_antes_de_o_radio_calar() -> None:
    cauda = af.QUADROS_DA_CAUDA_DO_SOM
    saidas = _com_os_dois(_som(480 * 2, 4000) + _som(480 * (cauda + 20), 1), 0)
    com_som = [r for r in saidas if r[0] >= 0x35]
    assert cauda <= len(com_som) <= cauda + 4


class _CodificadorQueMarca:
    def codificar(self, pcm: bytes) -> bytes:
        return bytes((1 if any(pcm) else 0,)) * af.BYTES_POR_QUADRO_OPUS


_SOM_MARCADO = bytes((1,)) * af.BYTES_POR_QUADRO_OPUS


def _volta_do_som(
    calados: int, *, antes: int = 2, haptica: int | None = None,
    folga: int = af.QUADROS_GUARDADOS_PELO_CONTROLE, passo_na_pausa: float = 1.0,
):
    agora = [-folga * af.INTERVALO_DE_ENVIO_035]
    quadros = antes + af.QUADROS_DA_CAUDA_DO_SOM + calados + 2
    som = (
        _som(480 * antes, 4000)
        + _som(480 * (af.QUADROS_DA_CAUDA_DO_SOM + calados), 0)
        + _som(480 * 2, 4000)
    )
    escritas: list[bytes] = []
    bomba = af.BombaDeSomPeloRadio(
        fonte=_fonte_de(som),
        fonte_haptica=(
            None if haptica is None
            else _fonte_de(_pcm(512 * quadros, canal=2, amplitude=haptica))
        ),
        escritor=_escritor_para(escritas),
        seco=False,
        so_com_sinal=True,
        codificador=_CodificadorQueMarca(),
        relogio=lambda: agora[0],
    )
    while (report := bomba.um_report()) is not None:
        if report:
            bomba.escrever(report)
        agora[0] += af.INTERVALO_DE_ENVIO_035 * (1.0 if report else passo_na_pausa)
    return escritas, bomba.contagem


@pytest.mark.parametrize(
    ("calados", "repostos"),
    [
        (1, 1),
        (5, 5),
        (af.QUADROS_GUARDADOS_PELO_CONTROLE, af.QUADROS_GUARDADOS_PELO_CONTROLE),
        (af.QUADROS_GUARDADOS_PELO_CONTROLE + 1, 0),
        (200, 0),
    ],
)
def test_a_pausa_curta_volta_com_o_silencio_que_o_radio_calou(
    calados: int, repostos: int
) -> None:
    escritas, contagem = _volta_do_som(calados)
    cauda = af.QUADROS_DA_CAUDA_DO_SOM
    assert ([_SOM_MARCADO in r for r in escritas] == (
        [True] * 2 + [False] * (cauda + repostos) + [True] * 2
    ))
    assert contagem.quadros_repostos == repostos
    assert contagem.reports_calados == calados
    assert [r[1] >> 4 for r in escritas] == [n & 0x0F for n in range(len(escritas))]


def test_a_pausa_que_o_relogio_nao_viu_esvaziar_o_controle_nao_repoe_nada() -> None:
    escritas, contagem = _volta_do_som(5, folga=0)
    cauda = af.QUADROS_DA_CAUDA_DO_SOM
    assert [_SOM_MARCADO in r for r in escritas] == [True] * 2 + [False] * cauda + [True] * 2
    assert contagem.quadros_repostos == 0


def test_a_pausa_lida_mais_depressa_que_o_relogio_repoe_so_o_que_ele_viu_passar() -> None:
    escritas, contagem = _volta_do_som(10, passo_na_pausa=0.5)
    cauda = af.QUADROS_DA_CAUDA_DO_SOM
    assert [_SOM_MARCADO in r for r in escritas] == [True] * 2 + [False] * (cauda + 5) + [True] * 2
    assert contagem.quadros_repostos == 5


def test_o_som_que_ainda_nao_tocou_nao_repoe_silencio() -> None:
    escritas, contagem = _volta_do_som(5, antes=0)
    assert [_SOM_MARCADO in r for r in escritas] == [True] * 2
    assert contagem.quadros_repostos == 0


def test_a_pausa_curta_com_a_vibracao_no_ar_repoe_so_o_som() -> None:
    escritas, contagem = _volta_do_som(5, haptica=9000)
    cauda = af.QUADROS_DA_CAUDA_DO_SOM
    assert ([r[0] for r in escritas] == (
        [0x36] * (2 + cauda) + [0x33] * 5 + [af.MENOR_DEGRAU_DO_SOM] * 5 + [0x36] * 2
    ))
    assert contagem.quadros_repostos == 5


def test_a_vibracao_que_ninguem_sente_nao_ocupa_o_radio() -> None:
    um_passo = 32768 // 127
    assert _com_os_dois(_som(512 * 20, 0), um_passo) == []
    assert len(_com_os_dois(_som(512 * 20, 0), um_passo * 3)) >= 15


_A = "aa:bb:cc:00:00:01"


_B = "aa:bb:cc:00:00:02"


_C = "aa:bb:cc:00:00:03"


_D = "aa:bb:cc:00:00:04"


_MENOR, _MAIOR = sorted((_A, _B), key=eh.marca_do_aparelho)


def _ancora(i: int) -> eh.Ancora:
    ancora = eh.ancora_da_interface(porta.interface_da_porta(i + 1))
    assert ancora is not None
    return ancora


_QUATRO_H8 = [_ancora(i) for i in range(4)]


_A_QUINTA = _ancora(4)


class _Servidor:
    def __init__(self) -> None:
        self.modulos: dict[str, tuple[str, str]] = {}
        self.cargas: list[str] = []
        self.quedas: list[str] = []
        self.jogo_em: set[str] = set()
        self.som_de: set[str] = set()
        self.som_toca = True
        self.de_antes: set[str] = set()
        self._proximo = 500

    def por(self, uniq: str, ancora: eh.Ancora) -> str:
        self._proximo += 1
        self.modulos[str(self._proximo)] = (eh.nome_do_endpoint(uniq), ancora.declarado)
        return str(self._proximo)

    def caminho_de(self, uniq: str) -> list[str]:
        nome = eh.nome_do_endpoint(uniq)
        return [c for n, c in self.modulos.values() if n == nome]

    def __call__(self, argv: list[str]) -> str | None:
        if argv[:4] == ["pactl", "list", "short", "modules"]:
            return "\n".join(
                f"{mid}\tmodule-null-sink\tsink_name={nome} format=float32le "
                f'sink_properties="device.bus=usb sysfs.path={caminho} '
                f'priority.session=0 priority.driver={eh.PRIORIDADE_DO_RELOGIO}'
                f'{"" if nome in self.de_antes else " " + " ".join(eh.campos_do_destino(nome))}"\t'
                for mid, (nome, caminho) in self.modulos.items()
            )
        if argv[:2] == ["pactl", "load-module"]:
            nome = next(a.split("=", 1)[1] for a in argv if a.startswith("sink_name="))
            props = next(a for a in argv if a.startswith("sink_properties="))
            caminho = next(p.split("=", 1)[1] for p in props.split() if p.startswith("sysfs.path="))
            self._proximo += 1
            self.modulos[str(self._proximo)] = (nome, caminho)
            self.cargas.append(nome)
            return f"{self._proximo}\n"
        if argv[:2] == ["pactl", "unload-module"]:
            self.modulos.pop(argv[2], None)
            self.quedas.append(argv[2])
            return ""
        if argv[:4] == ["pactl", "list", "short", "sinks"]:
            linhas = [
                f"{mid}\t{nome}\tPipeWire\tfloat32le 4ch 48000Hz\tRUNNING"
                for mid, (nome, _c) in self.modulos.items()
            ]
            linhas += [
                f"8{i}\t{nome}\tPipeWire\tfloat32le 2ch 48000Hz\tRUNNING"
                for i, nome in enumerate(sorted(self.som_de))
            ]
            return "\n".join(linhas)
        if argv[:4] == ["pactl", "list", "short", "sink-inputs"]:
            linhas = [
                f"9{mid}\t{mid}\t12\tprotocol-native.c\tfloat32le 4ch 48000Hz"
                for mid, (nome, _c) in self.modulos.items()
                if nome in self.jogo_em
            ]
            linhas += [
                f"98{i}\t8{i}\t12\tprotocol-native.c\tfloat32le 2ch 48000Hz"
                for i, nome in enumerate(sorted(self.som_de))
                if self.som_toca
            ]
            return "\n".join(linhas)
        return None


class _PonteDeMentiraH8:
    criadas: ClassVar[list[Any]] = []

    def __init__(self, **kw: Any) -> None:
        self.uniq = kw["uniq"]
        self.kw = kw
        self.desceu = False
        self.motivo = ""
        _PonteDeMentiraH8.criadas.append(self)

    def subir(self) -> bool:
        return True

    def descer(self, **_: Any) -> bool:
        self.desceu = True
        return True

    def esta_de_pe(self) -> bool:
        return not self.desceu

    @property
    def leva(self) -> bool:
        leva = self.kw.get("leva_a_haptica", False)
        return bool(leva() if callable(leva) else leva)


@dataclass
class _ControleH8:
    uniq: str
    caminho: str = "/dev/hidraw9"
    transporte: str = "bluetooth"


@dataclass
class _MesaH8:
    sub: Any
    servidor: _Servidor

    def a_porta_muda(self, uniq: str) -> None:
        porta.dar_porta(uniq, 5)

    def casar(self, *uniqs: str) -> None:
        for u in uniqs:
            nome = af.nome_do_sink(u)
            if nome:
                self.servidor.som_de.add(nome)
        self.sub._casar_as_pontes([_ControleH8(u) for u in uniqs])


@pytest.fixture
def mesa_h8(monkeypatch: pytest.MonkeyPatch) -> _MesaH8:

    _PonteDeMentiraH8.criadas = []
    servidor = _Servidor()
    porta.dar_portas((_A, _B, _C, _D))
    monkeypatch.setattr(eh, "rodar_pactl", servidor)
    monkeypatch.setattr(af, "rodar_pactl", servidor)
    monkeypatch.setattr(
        af, "fonte_do_monitor_do_no", lambda no, **kw: ((lambda _n: b""), f"gravador:{no}", "")
    )
    monkeypatch.setattr(af, "PonteDeSomPorRadio", _PonteDeMentiraH8)
    monkeypatch.setattr(broker, "abrir_hidraw", lambda no, **_: type("N", (), {"fd": 7})())
    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_donos_dos_fluxos", lambda self: frozenset())
    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_ha_jogo_aberto", lambda self: False)

    class _Ger:
        def reconciliar(self, *_a: Any, **_k: Any) -> None:
            return None

        def dormir(self, _s: float) -> bool:
            return False

        def parar(self) -> None:
            return None

    sub = mod.AltoFalanteSubsystem(gerenciador=_Ger(), fonte_de_controles=list)
    return _MesaH8(sub=sub, servidor=servidor)


def test_quem_chega_depois_nao_herda_a_ancora_de_quem_estava(mesa_h8: _MesaH8) -> None:
    mesa_h8.casar(_MAIOR)
    antes = mesa_h8.servidor.caminho_de(_MAIOR)
    mesa_h8.casar(_MENOR, _MAIOR)
    assert len(mesa_h8.servidor.modulos) == 2
    caminhos = [c for _n, c in mesa_h8.servidor.modulos.values()]
    assert len(set(caminhos)) == 2
    assert mesa_h8.servidor.caminho_de(_MAIOR) == antes
    assert mesa_h8.servidor.quedas == []


def test_a_queda_e_a_volta_em_outra_ordem_nao_repete(mesa_h8: _MesaH8) -> None:
    mesa_h8.casar(_A, _B)
    mesa_h8.casar()
    assert mesa_h8.servidor.modulos == {}
    mesa_h8.casar(_MAIOR)
    antes = mesa_h8.servidor.caminho_de(_MAIOR)
    quedas = len(mesa_h8.servidor.quedas)
    mesa_h8.casar(_MENOR, _MAIOR)
    caminhos = [c for _n, c in mesa_h8.servidor.modulos.values()]
    assert len(caminhos) == 2
    assert len(set(caminhos)) == 2
    assert mesa_h8.servidor.caminho_de(_MAIOR) == antes
    assert len(mesa_h8.servidor.quedas) == quedas


def test_o_restart_com_os_nos_de_pe_nao_recarrega_nada(mesa_h8: _MesaH8) -> None:
    mesa_h8.servidor.por(_A, _QUATRO_H8[0])
    mesa_h8.servidor.por(_B, _QUATRO_H8[1])
    mesa_h8.casar(_A, _B)
    assert mesa_h8.servidor.cargas == []
    assert mesa_h8.servidor.quedas == []
    assert mesa_h8.servidor.caminho_de(_A) == [_QUATRO_H8[0].declarado]
    assert mesa_h8.servidor.caminho_de(_B) == [_QUATRO_H8[1].declarado]


def test_a_saida_diz_ao_proton_que_o_destino_da_haptica_e_ela_mesma() -> None:
    nome = eh.nome_do_endpoint(_A)
    campos = eh.propriedades_do_endpoint(_A, _QUATRO_H8[0]).split('"')[1].split()
    assert f"api.alsa.split.name={nome}" in campos
    assert f"api.alsa.path=pipewire:NODE={nome}" in campos
    sem_porta = eh.propriedades_do_endpoint(_A, eh.Ancora(syspath="", declarado=""))
    assert "api.alsa." not in sem_porta


@pytest.mark.parametrize("fluxos", ["nenhum", "do jogo", "o servidor não disse"])
def test_a_saida_sem_o_destino_renasce_so_sem_fluxo_de_jogo(
    mesa_h8: _MesaH8, monkeypatch: pytest.MonkeyPatch, fluxos: str
) -> None:
    servidor, nome = mesa_h8.servidor, eh.nome_do_endpoint(_A)
    modulo = servidor.por(_A, _QUATRO_H8[0])
    servidor.de_antes.add(nome)
    do_jogo = [{"index": 91, "sink": int(modulo), "mute": False, "properties": {}}]
    lista = {"nenhum": "[]", "do jogo": json.dumps(do_jogo)}.get(fluxos)
    monkeypatch.setattr(
        eh, "rodar_pactl",
        lambda argv: lista if "sink-inputs" in argv and "short" not in argv else servidor(argv))
    mesa_h8.casar(_A)
    assert servidor.cargas == ([nome] if fluxos == "nenhum" else [])
    assert len(servidor.caminho_de(_A)) == 1


def test_o_fluxo_do_proton_volta_com_a_saida_e_se_encerra_com_ela(
    mesa_h8: _MesaH8, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(eh, "PASSOS_ATE_O_FLUXO_FIRMAR", 0)
    servidor, nome = mesa_h8.servidor, eh.nome_do_endpoint(_A)
    feitos: list[list[str]] = []
    do_jogo = {"target.object": nome}
    lista = json.dumps([
        {"index": 91, "sink": 7, "mute": False, "properties": do_jogo},
        {"index": 92, "sink": 7, "mute": False, "properties": {**do_jogo, "node.dont-reconnect": "true"}},
        {"index": 93, "sink": 7, "mute": False, "properties": {"target.object": "caixa"}}])

    def rodar(argv: list[str]) -> str | None:
        if "sink-inputs" in argv and "short" not in argv:
            return lista
        if argv[1] in ("move-sink-input", "kill-sink-input", "unload-module"):
            feitos.append(argv[1:])
        return servidor(argv)

    saida = eh.EndpointDeHaptica(uniq=_A, ancora=_QUATRO_H8[0], runner=rodar)
    assert saida.iniciar()
    assert feitos == [["move-sink-input", "91", nome]]
    feitos.clear()
    modulo = str(saida.module_id)
    saida.parar()
    assert feitos == [["kill-sink-input", "91"], ["unload-module", modulo]]


@pytest.mark.parametrize("pela", ["volta", "troca de nome"])
def test_o_fluxo_do_jogo_que_nao_pegou_na_saida_que_renasceu_e_trazido_de_novo(
    mesa_h8: _MesaH8, monkeypatch: pytest.MonkeyPatch, pela: str
) -> None:
    servidor, nome = mesa_h8.servidor, eh.nome_do_endpoint(_A)
    pedidos: list[str] = []
    leituras_ate_cair = [True] * 5
    fluxo = {"index": 91, "sink": 999, "mute": False, "properties": {"target.object": nome}}

    def rodar(argv: list[str]) -> str | None:
        if "sink-inputs" in argv and "short" not in argv:
            if len(pedidos) == 2 and not (leituras_ate_cair and leituras_ate_cair.pop()):
                fluxo["sink"] = 999
            return json.dumps([fluxo])
        if argv[1] == "move-sink-input":
            pedidos.append(argv[2])
            fluxo["sink"] = int(str(saida.module_id)) if len(pedidos) > 1 else 999
            return ""
        return servidor(argv)

    monkeypatch.setattr(eh, "PASSO_DO_FLUXO_S", 0.001)
    saida = eh.EndpointDeHaptica(uniq=_A, ancora=_QUATRO_H8[0], runner=rodar)
    if pela == "volta":
        assert saida.iniciar()
    else:
        assert saida._carregar(saida.rotulo_de_agora())
        saida.receber_os_fluxos({91: False})
    for fio in [f for f in threading.enumerate() if f.name == "hefesto-ondas-da-haptica"]:
        fio.join(5)
    assert saida._fluxos_do_no() == {91: False}
    assert pedidos == ["91"] * 3
    fluxo["sink"] = 999
    saida._segurar_os_fluxos("a saída de antes", frozenset({91}))
    assert pedidos == ["91"] * 3


def test_os_nos_que_o_defeito_deixou_repetidos_se_separam(mesa_h8: _MesaH8) -> None:
    mesa_h8.servidor.por(_A, _QUATRO_H8[0])
    mesa_h8.servidor.por(_B, _QUATRO_H8[0])
    mesa_h8.casar(_A, _B)
    assert mesa_h8.servidor.caminho_de(_A) == [_QUATRO_H8[0].declarado]
    assert mesa_h8.servidor.caminho_de(_B) == [_QUATRO_H8[1].declarado]


def test_a_ancora_cujo_aparelho_saiu_e_trocada_fora_do_jogo_e_com_o_alto_falante_calado(
    mesa_h8: _MesaH8,
) -> None:
    mesa_h8.casar(_A)
    antes = mesa_h8.servidor.caminho_de(_A)
    mesa_h8.a_porta_muda(_A)
    mesa_h8.casar(_A)
    assert mesa_h8.servidor.caminho_de(_A) == antes
    mesa_h8.servidor.som_toca = False
    mesa_h8.casar(_A)
    depois = mesa_h8.servidor.caminho_de(_A)
    assert depois == [_A_QUINTA.declarado] != antes


def test_com_o_jogo_tocando_a_ancora_nao_troca(mesa_h8: _MesaH8) -> None:
    mesa_h8.casar(_A)
    antes = mesa_h8.servidor.caminho_de(_A)
    mesa_h8.servidor.jogo_em.add(eh.nome_do_endpoint(_A))
    mesa_h8.casar(_A)
    mesa_h8.a_porta_muda(_A)
    mesa_h8.casar(_A)
    assert mesa_h8.servidor.caminho_de(_A) == antes


def test_o_servidor_mudo_numa_volta_nao_reancora_quem_ja_estava(
    mesa_h8: _MesaH8, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa_h8.casar(_MAIOR)
    antes = mesa_h8.servidor.caminho_de(_MAIOR)
    servidor = mesa_h8.servidor
    monkeypatch.setattr(
        eh,
        "rodar_pactl",
        lambda argv: None if argv[:4] == ["pactl", "list", "short", "modules"] else servidor(argv),
    )
    mesa_h8.casar(_MENOR, _MAIOR)
    assert mesa_h8.servidor.caminho_de(_MAIOR) == antes
    assert mesa_h8.servidor.quedas == []
    caminhos = [c for _n, c in mesa_h8.servidor.modulos.values()]
    assert len(set(caminhos)) == 2


def test_o_endpoint_tirado_por_fora_sobe_de_novo_na_volta_seguinte(mesa_h8: _MesaH8) -> None:
    mesa_h8.casar(_MENOR, _MAIOR)
    nome = eh.nome_do_endpoint(_MAIOR)
    (antigo,) = [m for m, (n, _c) in mesa_h8.servidor.modulos.items() if n == nome]
    del mesa_h8.servidor.modulos[antigo]
    mesa_h8.casar(_MENOR, _MAIOR)
    depois = mesa_h8.servidor.caminho_de(_MAIOR)
    assert len(depois) == 1
    assert len(mesa_h8.servidor.caminho_de(_MENOR)) == 1


def _o_aparelho_da_ancora_sai(mesa_h8: _MesaH8, antes: list[str]) -> None:
    assert antes != [_A_QUINTA.declarado]
    mesa_h8.a_porta_muda(_A)


def test_o_jogo_que_abre_na_mesma_volta_segura_o_no(mesa_h8: _MesaH8) -> None:
    mesa_h8.casar(_A)
    antes = mesa_h8.servidor.caminho_de(_A)
    mesa_h8.servidor.jogo_em.add(eh.nome_do_endpoint(_A))
    _o_aparelho_da_ancora_sai(mesa_h8, antes)
    mesa_h8.casar(_A)
    assert mesa_h8.servidor.caminho_de(_A) == antes
    assert mesa_h8.servidor.quedas == []


def test_a_fonte_da_haptica_que_nao_sobe_nao_derruba_o_no(
    mesa_h8: _MesaH8, monkeypatch: pytest.MonkeyPatch
) -> None:

    def _fonte(no: str, **kw: Any) -> tuple[Any, Any, str]:
        if kw.get("canais") == af.CANAIS_DA_HAPTICA:
            return None, None, "sem_monitor"
        return (lambda _n: b""), f"gravador:{no}", ""

    monkeypatch.setattr(af, "fonte_do_monitor_do_no", _fonte)
    mesa_h8.casar(_A)
    antes = mesa_h8.servidor.caminho_de(_A)
    mesa_h8.servidor.jogo_em.add(eh.nome_do_endpoint(_A))
    mesa_h8.casar(_A)
    assert _PonteDeMentiraH8.criadas[-1].kw.get("fonte_de_haptica") is None
    _o_aparelho_da_ancora_sai(mesa_h8, antes)
    mesa_h8.casar(_A)
    assert mesa_h8.servidor.caminho_de(_A) == antes
    assert mesa_h8.servidor.quedas == []


def test_o_controle_sem_ponte_nao_perde_o_no_com_o_jogo_aberto(mesa_h8: _MesaH8) -> None:
    sem_ponte = [_ControleH8(_A, caminho="")]
    mesa_h8.sub._casar_as_pontes(sem_ponte)
    assert _PonteDeMentiraH8.criadas == []
    antes = mesa_h8.servidor.caminho_de(_A)
    assert len(antes) == 1
    mesa_h8.servidor.jogo_em.add(eh.nome_do_endpoint(_A))
    _o_aparelho_da_ancora_sai(mesa_h8, antes)
    mesa_h8.sub._casar_as_pontes(sem_ponte)
    assert mesa_h8.servidor.caminho_de(_A) == antes
    assert mesa_h8.servidor.quedas == []


def test_o_servidor_mudo_nao_e_ninguem_tocando(
    mesa_h8: _MesaH8, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa_h8.casar(_A)
    antes = mesa_h8.servidor.caminho_de(_A)
    mesa_h8.servidor.jogo_em.add(eh.nome_do_endpoint(_A))
    _o_aparelho_da_ancora_sai(mesa_h8, antes)
    with monkeypatch.context() as mudo:
        mudo.setattr(eh, "rodar_pactl", lambda _argv: None)
        mudo.setattr(af, "rodar_pactl", lambda _argv: None)
        mesa_h8.casar(_A)
    assert mesa_h8.servidor.caminho_de(_A) == antes
    assert mesa_h8.servidor.quedas == []
    mesa_h8.casar(_A)
    assert mesa_h8.servidor.caminho_de(_A) == antes
    mesa_h8.servidor.jogo_em.clear()
    mesa_h8.servidor.som_toca = False
    mesa_h8.casar(_A)
    mesa_h8.casar(_A)
    assert mesa_h8.servidor.caminho_de(_A) == [_A_QUINTA.declarado] != antes


def test_na_duvida_e_resposta_so_do_servidor_mudo() -> None:
    servidor = _Servidor()
    servidor.por(_A, _QUATRO_H8[0])
    nome = eh.nome_do_endpoint(_A)
    assert af.sink_esta_tocando(nome, lambda _argv: None) is False
    assert af.sink_esta_tocando(nome, lambda _argv: None, na_duvida=True) is True
    assert af.sink_esta_tocando(nome, servidor, na_duvida=True) is False
    assert af.sink_esta_tocando(nome, lambda _argv: "", na_duvida=True) is False

    def _sem_resposta_das_entradas(argv: list[str]) -> str | None:
        return None if argv[:4] == ["pactl", "list", "short", "sink-inputs"] else servidor(argv)

    assert af.sink_esta_tocando(nome, _sem_resposta_das_entradas, na_duvida=True) is True


def test_o_leitor_do_monitor_nao_conta_como_jogo() -> None:
    servidor = _Servidor()
    servidor.por(_A, _QUATRO_H8[0])
    assert af.sink_esta_tocando(eh.nome_do_endpoint(_A), servidor) is False
    servidor.jogo_em.add(eh.nome_do_endpoint(_A))
    assert af.sink_esta_tocando(eh.nome_do_endpoint(_A), servidor) is True


def test_o_stream_de_outro_sink_nao_e_deste() -> None:
    servidor = _Servidor()
    servidor.por(_A, _QUATRO_H8[0])
    servidor.por(_B, _QUATRO_H8[1])
    servidor.jogo_em.add(eh.nome_do_endpoint(_B))
    assert af.sink_esta_tocando(eh.nome_do_endpoint(_A), servidor) is False


def test_o_jogo_que_fecha_tira_a_haptica_do_fio_e_o_som_segue(mesa_h8: _MesaH8) -> None:
    mesa_h8.casar(_A)
    assert _PonteDeMentiraH8.criadas[-1].leva is False
    mesa_h8.servidor.jogo_em.add(eh.nome_do_endpoint(_A))
    mesa_h8.casar(_A)
    assert _PonteDeMentiraH8.criadas[-1].leva is True
    mesa_h8.servidor.jogo_em.clear()
    mesa_h8.casar(_A)
    assert _PonteDeMentiraH8.criadas[-1].leva is False
    assert _PonteDeMentiraH8.criadas[-1].kw.get("fonte_de_haptica") is None
    assert _PonteDeMentiraH8.criadas[-1].desceu is False
    assert len(_PonteDeMentiraH8.criadas) == 3


@pytest.fixture
async def servidor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fc = FakeController(transport="usb")
    fc.connect()
    store = StateStore()
    store.update_controller_state(
        ControllerState(
            battery_pct=90, l2_raw=0, r2_raw=0, connected=True, transport="usb"
        )
    )
    cfg = DaemonConfig(poll_hz=60, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False)
    daemon = Daemon(controller=fc, store=store, config=cfg)
    monkeypatch.setattr(daemon, "_reapply_last_profile", lambda: None)
    manager = ProfileManager(controller=fc, store=store)
    server = IpcServer(
        controller=fc,
        store=store,
        profile_manager=manager,
        socket_path=tmp_path / "hefesto_test.sock",
        daemon=daemon,
    )
    await server.start()
    try:
        yield server, daemon, fc
    finally:
        await server.stop()


def _rumbles(fc: FakeController) -> list[tuple[int, int]]:
    return [c.payload for c in fc.commands if c.kind == "set_rumble"]


@pytest.mark.asyncio
async def test_rumble_set_no_modo_nativo_e_recusado_com_motivo(
    servidor: Any,
) -> None:
    server, daemon, fc = servidor
    daemon.set_native_mode(True, origin="manual")
    fc.commands.clear()

    r = await server._handle_rumble_set({"weak": 160, "strong": 220})

    assert r["status"] == "recusado"
    assert r["desfecho"] == RUMBLE_RECUSADO_MODO_NATIVO
    assert "Modo Nativo" in r["motivo"]
    assert (r["weak"], r["strong"]) == (0, 0)
    assert r["passthrough"] is True
    assert daemon.config.rumble_active is None
    assert _rumbles(fc) == []


@pytest.mark.asyncio
async def test_no_modo_nativo_o_rumble_da_extensao_vale_onde_a_vibracao_e_dela(
    servidor: Any, monkeypatch: pytest.MonkeyPatch,
) -> None:

    server, daemon, fc = servidor
    daemon.set_native_mode(True, origin="manual")
    escritos: list[tuple[str, int, int]] = []
    fc.set_rumble_for = lambda u, w, s: escritos.append((u, w, s)) is None
    p1, p2 = "aa:bb:cc:00:00:31", "aa:bb:cc:00:00:32"
    dona = tv.PREFIXO_DA_EXTENSAO + "imersao"
    monkeypatch.setattr(tv, "a_secao_e_da_extensao", lambda origem, canal, uniq, *, daemon: (
        canal == "vibracao" and uniq == p1 and origem == dona))
    ext = {"extensao": dona}
    outra = {"extensao": tv.PREFIXO_DA_EXTENSAO + "outra"}
    respostas = [await server._handle_rumble_set(pedido) for pedido in (
        {"weak": 160, "strong": 220, "uniq": p1, **ext},
        {"weak": 160, "strong": 220, "uniq": p2, **ext},
        {"weak": 160, "strong": 220, "uniq": p1},
        {"weak": 0, "strong": 0, "uniq": p2, **ext},
        {"weak": 0, "strong": 0, "uniq": p1, **outra},
        {"weak": 0, "strong": 0, "uniq": p1, **ext},
        {"weak": 0, "strong": 0, "uniq": p1, **ext})]
    assert ([r["desfecho"] for r in respostas] == [
        RUMBLE_APLICADO, RUMBLE_RECUSADO_MODO_NATIVO, RUMBLE_RECUSADO_MODO_NATIVO,
        RUMBLE_RECUSADO_MODO_NATIVO, RUMBLE_RECUSADO_MODO_NATIVO, RUMBLE_APLICADO,
        RUMBLE_RECUSADO_MODO_NATIVO])
    assert escritos == [(p1, 160, 220), (p1, 0, 0)]


@pytest.mark.asyncio
async def test_a_recusa_e_distinguivel_do_aplicado(servidor: Any) -> None:
    server, daemon, _fc = servidor

    fora = await server._handle_rumble_set({"weak": 160, "strong": 220})
    daemon.set_native_mode(True, origin="manual")
    dentro = await server._handle_rumble_set({"weak": 160, "strong": 220})

    assert fora["desfecho"] == RUMBLE_APLICADO
    assert dentro["desfecho"] == RUMBLE_RECUSADO_MODO_NATIVO
    assert fora["desfecho"] != dentro["desfecho"]


@pytest.mark.asyncio
async def test_fora_do_modo_nativo_o_rumble_set_continua_fixando(
    servidor: Any,
) -> None:
    server, daemon, _fc = servidor

    r = await server._handle_rumble_set({"weak": 50, "strong": 100})

    assert r["status"] == "ok"
    assert (r["weak"], r["strong"]) == (50, 100)
    assert daemon.config.rumble_active == (50, 100)


@pytest.mark.asyncio
async def test_a_recusa_mantem_a_harm_16_armada_para_a_saida(
    servidor: Any,
) -> None:
    server, daemon, fc = servidor
    daemon.set_native_mode(True, origin="manual")
    await server._handle_rumble_set({"weak": 160, "strong": 220})
    fc.commands.clear()

    daemon.set_native_mode(False, origin="manual")

    assert (0, 0) in _rumbles(fc)


@pytest.mark.asyncio
async def test_parar_no_modo_nativo_solta_o_par_em_vez_de_fixar_zero(
    servidor: Any,
) -> None:
    server, daemon, _fc = servidor
    daemon.set_native_mode(True, origin="manual")
    daemon.config.rumble_active = (120, 200)

    r = await server._handle_rumble_stop({})

    assert r["status"] == "ok"
    assert r["desfecho"] == RUMBLE_SOLTO_NO_MODO_NATIVO
    assert "Modo Nativo" in r["motivo"]
    assert r["passthrough"] is True
    assert daemon.config.rumble_active is None


@pytest.mark.asyncio
async def test_parar_no_modo_nativo_deixa_a_saida_zerar_o_hardware(
    servidor: Any,
) -> None:
    server, daemon, fc = servidor
    daemon.set_native_mode(True, origin="manual")
    daemon.config.rumble_active = (120, 200)
    await server._handle_rumble_stop({})
    fc.commands.clear()

    daemon.set_native_mode(False, origin="manual")

    assert (0, 0) in _rumbles(fc)


@pytest.mark.asyncio
async def test_fora_do_modo_nativo_o_parar_continua_fixando_o_silencio(
    servidor: Any,
) -> None:
    server, daemon, _fc = servidor
    await server._handle_rumble_set({"weak": 120, "strong": 200})

    r = await server._handle_rumble_stop({})

    assert r["desfecho"] == RUMBLE_PARADO
    assert daemon.config.rumble_active == (0, 0)


def _daemon_h11(*, nativo: bool) -> Any:

    daemon = Daemon(controller=FakeController(), config=DaemonConfig())
    daemon._native_mode = nativo
    assert daemon.is_native_mode() is nativo
    return daemon


@pytest.fixture
def sala(monkeypatch: pytest.MonkeyPatch) -> Any:
    m = Mesa(monkeypatch)
    yield m
    m.fechar()


def _o_jogo_toca_nos_motores(sala: Mesa, quem: tuple[str, ...]) -> None:
    for uniq in quem:
        sala.fonte(no_do(uniq)).quadro = MOTOR
        sala.servidor.tocar(no_do(uniq), FORJA)


@pytest.mark.parametrize("n", [2, 3, 4], ids=["dois", "três", "quatro"])
def test_no_nativo_a_ponte_de_todo_controle_no_radio_vai_a_haptica(sala: Mesa, n: int) -> None:
    quem = MESA[:n]
    sala.sub._daemon = _daemon_h11(nativo=True)
    _o_jogo_toca_nos_motores(sala, quem)
    sala.volta()
    for uniq in quem:
        assert sala.leva(uniq) is True
    for uniq in quem:
        sala.esperar(no_do(uniq), True)
    sala.volta()
    for uniq in quem:
        assert sala.leva(uniq) is True


@pytest.mark.parametrize("nativo", [False, True], ids=["xbox", "nativo"])
def test_em_todo_modo_a_ponte_de_todo_controle_no_radio_vai_a_haptica(
    sala: Mesa, nativo: bool
) -> None:
    sala.sub._daemon = _daemon_h11(nativo=nativo)
    _o_jogo_toca_nos_motores(sala, MESA[:2])
    sala.volta()
    for uniq in MESA[:2]:
        assert sala.leva(uniq) is True


class _Gravador:
    def __init__(self) -> None:
        self.colhido = False
        self.returncode: int | None = None

    def terminate(self) -> None:
        self.colhido = True
        self.returncode = 0

    def wait(self, timeout: float | None = None) -> int:
        return 0


def _com_gravadores(sala: Mesa, monkeypatch: pytest.MonkeyPatch) -> dict[str, list[_Gravador]]:
    abertos: dict[str, list[_Gravador]] = {}

    def _fonte(id_do_no: str, **_: Any) -> tuple[Any, Any, str]:
        fonte = sala.fonte(id_do_no)
        fonte.fechada = False
        gravador = _Gravador()
        abertos.setdefault(id_do_no, []).append(gravador)
        return fonte, gravador, ""

    monkeypatch.setattr(af, "fonte_do_monitor_do_no", _fonte)
    return abertos


def _o_som_toca_e_a_ponte_sobe(sala: Mesa, uniq: str) -> Any:
    caixa = af.nome_do_sink(uniq)
    sala.fonte(caixa).quadro = VOZ
    sala.servidor.tocar(caixa, FORJA)
    sala.volta()
    if uniq not in sala.sub._pontes:
        sala.esperar(caixa, True)
        sala.volta()
    return sala.ponte(uniq)


@pytest.mark.parametrize("nativo", [False, True], ids=["xbox", "nativo"])
@pytest.mark.parametrize("uniq", MESA, ids=["p1", "p2", "p3", "p4"])
def test_a_ponte_troca_a_haptica_sem_calar_o_som(
    sala: Mesa, monkeypatch: pytest.MonkeyPatch, nativo: bool, uniq: str
) -> None:
    gravadores = _com_gravadores(sala, monkeypatch)
    sala.sub._daemon = _daemon_h11(nativo=nativo)
    ponte = _o_som_toca_e_a_ponte_sobe(sala, uniq)
    bomba = ponte._bomba
    assert ponte.le_a_haptica is False
    sala.esperar_o_fio(uniq, som=True, haptica=False)

    _o_jogo_toca_nos_motores(sala, (uniq,))
    sala.volta()
    assert sala.ponte(uniq) is ponte and ponte.esta_de_pe() and ponte._bomba is bomba
    assert ponte.le_a_haptica is True
    sala.esperar_o_fio(uniq, som=True, haptica=True)
    do_endpoint = ponte._gravador_da_haptica
    assert do_endpoint is gravadores[no_do(uniq)][-1] and do_endpoint.colhido is False

    sala.servidor.fluxos = [(s, c) for s, c in sala.servidor.fluxos if s != no_do(uniq)]
    sala.volta()
    assert sala.ponte(uniq) is ponte and ponte.esta_de_pe() and ponte._bomba is bomba
    assert ponte.le_a_haptica is False
    assert do_endpoint.colhido is True
    sala.esperar_o_fio(uniq, som=True, haptica=False)
    assert ponte._gravador_da_haptica is None
    assert ponte._gravador.colhido is False


def test_a_troca_que_a_bomba_nao_aplica_sai_da_fila_e_nada_muda(
    sala: Mesa, monkeypatch: pytest.MonkeyPatch
) -> None:
    uniq = MESA[0]
    sala.sub._daemon = _daemon_h11(nativo=False)
    ponte = _o_som_toca_e_a_ponte_sobe(sala, uniq)
    bomba = ponte._bomba
    monkeypatch.setattr(bomba, "_aplicar_as_trocas_da_haptica", lambda: None)
    novo = _Gravador()
    feito = ponte.trocar_a_haptica(
        fonte=sala.fonte(no_do(uniq)), gravador=novo, no=no_do(uniq), esperar_s=0.05
    )
    assert feito is False
    assert not bomba._trocas_da_haptica
    assert ponte.le_a_haptica is False and bomba.fonte_haptica is None
    assert novo.colhido is False
    sala.esperar_o_fio(uniq, som=True, haptica=False)


_QUATRO_H12 = (_P1, _P2, _P3, _P4)


_PEDIDO = (200, 200)


_METADE = 100


class _BackendComEscala(_Backend):

    def __init__(self, uniqs: tuple[str, ...]) -> None:
        super().__init__(uniqs)
        self.escalas: dict[str, float] = {}

    def escala_de(self, uniq: str) -> float | None:
        return self.escalas.get(norm_mac(uniq) or uniq)


@pytest.fixture
def _ganho_limpo() -> Iterator[None]:
    ganho_da_haptica.GANHO.__init__()  # type: ignore[misc]
    yield
    schema.registrar_declaracao_da_mesa(None)
    ganho_da_haptica.GANHO.__init__()  # type: ignore[misc]


def _perfil() -> Profile:
    return Profile(
        name="economia", match=MatchAny(),
        leds=LedsConfig(lightbar=(0, 0, 255), lightbar_brightness=1.0),
        rumble=RumbleConfig(policy="balanceado"),
    )


def _montar(m: _Mundo, *, xbox: bool = True) -> None:
    backend = _BackendComEscala(_QUATRO_H12)
    m.daemon.controller = backend
    m.backend = backend
    m.sub._daemon = m.daemon

    def _pad() -> Any:
        return UinputGamepad.for_flavor("xbox") if xbox else UhidDualSense(player=1)

    m.daemon._gamepad_device = _pad()
    coop = CoopManager(m.daemon)
    for uniq in _QUATRO_H12[1:]:
        coop._players[uniq] = SimpleNamespace(
            vpad=_pad(), cedido_ao_primario=False, externo=False, no_p1=False
        )
    m.daemon._coop_manager = coop


def _economia_da_mesa(m: _Mundo) -> None:
    m.daemon.config.orcamento_da_mesa = lambda: "economia"


def _economia_do_cartao(m: _Mundo, uniq: str) -> None:
    chave = norm_mac(uniq)
    declaracao = SimpleNamespace(
        orcamento=SimpleNamespace(teto=None),
        controles={chave: SimpleNamespace(economia=True)},
    )
    schema.registrar_declaracao_da_mesa(lambda: declaracao)
    perfil = _perfil()
    vista = _controllers_na_economia(None, perfil, mesa=False, em_economia=frozenset({chave}))
    m.backend.escalas = dict(_controllers_to_rumble_scales(vista, perfil.rumble))


def _sem_economia_do_cartao(m: _Mundo) -> None:
    schema.registrar_declaracao_da_mesa(None)
    m.backend.escalas = {}


def _controles(m: _Mundo, no_radio: tuple[str, ...]) -> list[_Controle]:
    controles = []
    for lugar, uniq in enumerate(_QUATRO_H12, 1):
        if uniq in no_radio:
            m.mesa.assentos[uniq] = lugar
            controles.append(_Controle(uniq, "bt", f"/dev/hidraw{lugar}"))
        else:
            controles.append(_no_cabo_h12(m.mesa, uniq, lugar, *_APARELHOS[lugar - 1]))
    return controles


def _ganho_da_via(m: _Mundo, uniq: str, transporte: str) -> float:
    if transporte == "cabo":
        volumes = m.mesa.servidor.volumes[m.mesa.servidor.fluxo_do_laco(uniq)]
        return float(volumes[2])
    ponte = m.sub._pontes.get(uniq)
    if ponte is None:
        return float(ganho_da_haptica.GANHO.fator(uniq))
    return float(ponte.kw["ganho_da_haptica"]())


def _ao_dedo(m: _Mundo, uniq: str, transporte: str, *, haptica: bool) -> tuple[float, float]:
    pad = m.daemon._gamepad_device if uniq == _P1 else m.daemon._coop_manager._players[uniq].vpad
    if not haptica:
        efetivo = gp.apply_game_rumble(m.daemon, *_PEDIDO, target_uniq=uniq, vpad=pad)
        assert efetivo is not None and m.backend.do(uniq)[-1] == efetivo
        return float(efetivo[0]), float(efetivo[1])
    controles = _controles(m, (uniq,) if transporte == "radio" else ())
    m.mesa.volta(*controles)
    gp.apply_game_rumble(m.daemon, *_PEDIDO, target_uniq=uniq, vpad=pad)
    m.mesa.volta(*controles)
    gp.apply_game_rumble(m.daemon, *_PEDIDO, target_uniq=uniq, vpad=pad)
    assert m.backend.do(uniq)[-1] == (0, 0)
    ganho = _ganho_da_via(m, uniq, transporte)
    fraco, forte = m.tocador(uniq).nivel
    return fraco * ganho, forte * ganho


@pytest.mark.usefixtures("_ganho_limpo")
@pytest.mark.parametrize("haptica", [True, False], ids=["haptica", "motores"])
@pytest.mark.parametrize("transporte", ["cabo", "radio"])
@pytest.mark.parametrize("economia", ["mesa", "cartao"])
@pytest.mark.parametrize("uniq", _QUATRO_H12, ids=["P1", "P2", "P3", "P4"])
def test_no_xbox_a_economia_deixa_ao_menos_metade_do_pedido(
    mundo: _Mundo, uniq: str, economia: str, transporte: str, haptica: bool
) -> None:
    _montar(mundo)
    if economia == "mesa":
        _economia_da_mesa(mundo)
    else:
        _economia_do_cartao(mundo, uniq)
    fraco, forte = _ao_dedo(mundo, uniq, transporte, haptica=haptica)
    assert fraco >= _METADE - 0.5 and forte >= _METADE - 0.5
    assert fraco < _PEDIDO[0] and forte < _PEDIDO[1]


@pytest.mark.usefixtures("_ganho_limpo")
def test_na_mesa_mista_a_economia_do_cartao_nao_alcanca_o_vizinho(
    mundo: _Mundo,
) -> None:
    _montar(mundo)
    _economia_do_cartao(mundo, _P1)
    controles = _controles(mundo, (_P2,))
    mundo.mesa.volta(*controles)
    for uniq in (_P1, _P2):
        pad = mundo.daemon._gamepad_device if uniq == _P1 else (
            mundo.daemon._coop_manager._players[uniq].vpad)
        gp.apply_game_rumble(mundo.daemon, *_PEDIDO, target_uniq=uniq, vpad=pad)
    mundo.mesa.volta(*controles)
    for uniq in (_P1, _P2):
        pad = mundo.daemon._gamepad_device if uniq == _P1 else (
            mundo.daemon._coop_manager._players[uniq].vpad)
        gp.apply_game_rumble(mundo.daemon, *_PEDIDO, target_uniq=uniq, vpad=pad)
    assert mundo.tocador(_P2).nivel == _PEDIDO
    assert _ganho_da_via(mundo, _P2, "radio") == pytest.approx(1.5)
    p1 = [n * _ganho_da_via(mundo, _P1, "cabo") for n in mundo.tocador(_P1).nivel]
    assert min(p1) >= _METADE - 0.5 and max(p1) < _PEDIDO[0]


@pytest.mark.usefixtures("_ganho_limpo")
def test_o_controle_que_sai_e_volta_pelo_outro_transporte_segue_com_o_piso(
    mundo: _Mundo,
) -> None:
    _montar(mundo)
    _economia_do_cartao(mundo, _P1)
    antes = _ao_dedo(mundo, _P1, "cabo", haptica=True)
    mundo.mesa.volta()
    depois = _ao_dedo(mundo, _P1, "radio", haptica=True)
    for fraco, forte in (antes, depois):
        assert fraco >= _METADE - 0.5 and forte >= _METADE - 0.5


def _sem_o_piso(m: _Mundo, xbox: bool, economia: bool) -> tuple[Any, ...]:
    _montar(m, xbox=xbox)
    if economia:
        _economia_da_mesa(m)
    controles = _controles(m, (_P2,))
    m.mesa.volta(*controles)
    saida: list[Any] = []
    for uniq in (_P1, _P2):
        pad = m.daemon._gamepad_device if uniq == _P1 else (
            m.daemon._coop_manager._players[uniq].vpad)
        saida.append(gp.apply_game_rumble(m.daemon, *_PEDIDO, target_uniq=uniq, vpad=pad))
    m.mesa.volta(*controles)
    saida.append(_ganho_da_via(m, _P1, "cabo"))
    saida.append(_ganho_da_via(m, _P2, "radio"))
    saida.append(tuple(m.backend.escritas))
    return tuple(saida)


@pytest.mark.usefixtures("_ganho_limpo")
@pytest.mark.parametrize(
    ("xbox", "economia", "esperado"),
    [
        (True, False, ((200, 200), (200, 200), 1.5, 1.5)),
        (False, True, ((60, 60), (60, 60), 0.3, 0.3)),
        (False, False, ((200, 200), (200, 200), 1.5, 1.5)),
    ],
    ids=["xbox-sem-economia", "dualsense-na-economia", "dualsense-sem-economia"],
)
def test_sem_economia_e_no_modo_dualsense_nada_muda(
    mundo: _Mundo, xbox: bool, economia: bool, esperado: tuple[Any, ...]
) -> None:
    saida = _sem_o_piso(mundo, xbox, economia)
    assert saida[:4] == esperado


def _bloco_do_toque(ganho_da_via: float, ganho_nosso: float) -> bytes:
    tocador = eh.TocadorDoRumble(
        "APARELHOTESTEX", argv_de=lambda *_a: [],
        ganho_da_via=lambda _d: ganho_da_via, ganho_nosso=lambda _d: ganho_nosso,
    )
    tocador.tocar_o_toque(0.5, "centro", 40, sink="", dono=_P1)
    return tocador.proximo_bloco((0, 0), (0, 0), 0)


@pytest.mark.usefixtures("_ganho_limpo")
def test_o_nosso_no_mesmo_endpoint_segue_sob_o_teto_de_sempre() -> None:
    hoje = np.frombuffer(_bloco_do_toque(0.3, 0.3), dtype="<f4")
    no_xbox = np.frombuffer(_bloco_do_toque(1.0, 0.3), dtype="<f4")
    assert np.allclose(no_xbox * 1.0, hoje * 0.3, atol=1e-6)
    sem_o_nosso = eh.TocadorDoRumble(
        "APARELHOTESTEX", argv_de=lambda *_a: [], ganho_da_via=lambda _d: 1.5)
    sem_o_nosso.tocar_o_toque(0.5, "centro", 40, sink="", dono=_P1)
    de_sempre = sem_o_nosso.proximo_bloco((0, 0), (0, 0), 0)
    assert hashlib.md5(_bloco_do_toque(1.5, 1.5)).digest() == hashlib.md5(de_sempre).digest()


def _tocador_do_nosso(via: float, nosso: float, quem: str, nivel: tuple[int, int]) -> bytes:

    tocador = eh.TocadorDoRumble(
        "APARELHOTESTEX", argv_de=lambda *_a: [],
        ganho_da_via=lambda _d: via, ganho_nosso=lambda _d: nosso,
    )
    tocador._dono = _P1
    if quem == "rumble":
        return tocador.proximo_bloco(nivel, nivel, 0)
    if quem == "corpo":
        tocador._corpos[("fonte", "esquerdo")] = array("f", [0.4] * 4096)
        return tocador.proximo_bloco(nivel, nivel, 0)
    if quem == "lados":
        tocador._lados, tocador._lados_valem_ate = (120, 80), float("inf")
        return tocador.proximo_bloco(nivel, nivel, 0)
    return tocador.bloco_da_reposicao(nivel, (120, 80), nivel, (120, 80), 0)


@pytest.mark.usefixtures("_ganho_limpo")
@pytest.mark.parametrize("quem", ["corpo", "lados", "lados-da-reposicao"])
def test_o_corpo_e_os_lados_descontam_a_via_neutra_e_o_rumble_nao(quem: str) -> None:
    hoje = np.frombuffer(_tocador_do_nosso(0.3, 0.3, quem, (0, 0)), dtype="<f4")
    no_xbox = np.frombuffer(_tocador_do_nosso(1.0, 0.3, quem, (0, 0)), dtype="<f4")
    assert np.abs(hoje).max() > 0.05
    assert np.allclose(no_xbox, hoje * 0.3, atol=1e-6)
    rumble = np.frombuffer(_tocador_do_nosso(1.0, 1.0, "rumble", (90, 90)), dtype="<f4")
    rumble_so = rumble - np.frombuffer(_tocador_do_nosso(1.0, 1.0, "rumble", (0, 0)), dtype="<f4")
    junto = np.frombuffer(_tocador_do_nosso(1.0, 0.3, quem, (90, 90)), dtype="<f4")
    assert np.allclose(junto, rumble_so + no_xbox, atol=1e-5)


def _peca_suave(m: _Mundo, monkeypatch: pytest.MonkeyPatch, mult: float) -> Profile:

    chave = norm_mac(_P1)
    peca = ControllerOverrides(rumble=ControllerRumbleOverride(policy="custom", custom_mult=mult))
    perfil = _perfil().model_copy(update={"controllers": {chave: peca}})
    monkeypatch.setattr(loader, "load_profile", lambda _nome: perfil)
    m.daemon.store.active_profile = "economia"
    declaracao = SimpleNamespace(
        orcamento=SimpleNamespace(teto=None), controles={chave: SimpleNamespace(economia=True)})
    schema.registrar_declaracao_da_mesa(lambda: declaracao)
    vista = _controllers_na_economia(perfil.controllers, perfil, mesa=False,
                                     em_economia=frozenset({chave}))
    m.backend.escalas = dict(_controllers_to_rumble_scales(vista, perfil.rumble))
    return perfil


@pytest.mark.usefixtures("_ganho_limpo")
@pytest.mark.parametrize("haptica", [True, False], ids=["haptica", "motores"])
def test_a_peca_abaixo_da_economia_nao_vibra_mais_com_a_economia_ligada(
    mundo: _Mundo, monkeypatch: pytest.MonkeyPatch, haptica: bool
) -> None:
    _montar(mundo)
    perfil = _peca_suave(mundo, monkeypatch, 0.2)
    com = _ao_dedo(mundo, _P1, "cabo", haptica=haptica)
    schema.registrar_declaracao_da_mesa(None)
    mundo.backend.escalas = dict(_controllers_to_rumble_scales(perfil.controllers, perfil.rumble))
    sem = _ao_dedo(mundo, _P1, "cabo", haptica=haptica)
    assert max(sem) == pytest.approx(200 * 0.2 * (1.5 if haptica else 1.0), abs=1)
    assert max(com) <= max(sem) + 0.5


class _Fio:
    def __init__(self) -> None:
        self.escrito: list[bytes] = []

    def write(self, dados: bytes) -> int:
        self.escrito.append(bytes(dados))
        return len(dados)


def _handle(*, radio: bool = False, vib: float = 1.0, gat: float = 1.0):
    from pydualsense.enums import ConnectionType
    from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger


    h = bp._PinnedPyDualSense.__new__(bp._PinnedPyDualSense)
    h.leftMotor = 0
    h.rightMotor = 0
    h.light = DSLight()
    h.audio = DSAudio()
    h.triggerL = DSTrigger()
    h.triggerR = DSTrigger()
    h.conType = ConnectionType.BT if radio else ConnectionType.USB
    h._suppress_leds = False
    h._rumble_active = False
    h._rumble_stop_pending = False
    h._bt_seq = 0
    h.device = _Fio()
    h._escala_da_vibracao = vib
    h._escala_do_gatilho = gat
    return h


def _common(report: list[int]) -> list[int]:

    inicio = 3 if report[0] == rep.BT_REPORT_ID else 1
    return report[inicio : inicio + rep.COMMON_LEN]


@pytest.mark.usefixtures("_ganho_limpo")
@pytest.mark.parametrize("pedido", [200, 255])
@pytest.mark.parametrize("economia", ["mesa", "cartao"])
def test_no_report_de_verdade_o_firmware_nao_tira_o_piso_dos_motores(
    mundo: _Mundo, economia: str, pedido: int
) -> None:
    from hefesto_dualsense4unix.core import ds_output_report as rep
    from hefesto_dualsense4unix.profiles.manager import _base_da_vibracao

    _montar(mundo)
    if economia == "mesa":
        _economia_da_mesa(mundo)
    else:
        _economia_do_cartao(mundo, _P1)
    efetivo = gp.apply_game_rumble(
        mundo.daemon, pedido, pedido, target_uniq=_P1, vpad=mundo.daemon._gamepad_device)
    assert efetivo is not None
    base = _base_da_vibracao(_perfil().rumble) or 1.0
    escala = mundo.backend.escalas.get(norm_mac(_P1), 1.0) * base
    h = _handle(vib=escala)
    h.setLeftMotor(efetivo[1])
    h.setRightMotor(efetivo[0])
    c = _common(h.prepareReport())
    fracao = rep.fracao_do_firmware(c[rep.COMMON_REDUCE_MOTOR_POWER] & rep.REDUCAO_DA_VIBRACAO_MASK)
    ao_motor = (c[2] * fracao, c[3] * fracao)
    assert min(ao_motor) >= pedido / 2 - 1


@pytest.mark.usefixtures("_ganho_limpo")
@pytest.mark.parametrize("economia", ["mesa", "cartao"])
def test_a_tela_diz_o_mesmo_ganho_no_xbox_e_no_dualsense_na_economia(
    mundo: _Mundo, economia: str
) -> None:
    numeros: list[tuple[float, int]] = []
    for xbox in (True, False):
        ganho_da_haptica.GANHO.__init__()  # type: ignore[misc]
        _montar(mundo, xbox=xbox)
        if economia == "mesa":
            _economia_da_mesa(mundo)
        else:
            _economia_do_cartao(mundo, _P1)
        ganho_da_haptica.GANHO.ler_o_teto(mundo.daemon)
        numeros.append((
            ganho_da_haptica.GANHO.fator(_P1), ganho_da_haptica.GANHO.pct_que_vale(_P1)))
    (via_xbox, pct_xbox), (via_ds, pct_ds) = numeros
    assert via_xbox > via_ds
    assert pct_xbox == pct_ds


QUATRO = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")


TAXA = formas.TAXA


PEDACO = round(0.04 * TAXA)


EXPLOSAO_S = 2.1


GOLPES_S = (0.6, 1.3, 3.0)


DURACAO_S = 4.0


def _envelope(t: np.ndarray, inicio: float, tau: float) -> np.ndarray:
    d = t - inicio
    return np.where(d >= 0, np.exp(-np.clip(d, 0, None) / tau), 0.0)


def _musica(t: np.ndarray) -> np.ndarray:
    acorde = sum(0.06 * np.sin(2 * np.pi * f * t) for f in (220.0, 277.2, 329.6, 440.0))
    return acorde + 0.12 * np.sin(2 * np.pi * (55.0 + 27.5 * (np.floor(t) % 2)) * t)


def _efeitos(t: np.ndarray) -> np.ndarray:
    ruido = np.random.default_rng(11)
    sinal = np.zeros_like(t)
    for inicio in GOLPES_S:
        sinal += 0.5 * _envelope(t, inicio, 0.04) * ruido.standard_normal(len(t))
        sinal += 0.4 * _envelope(t, inicio, 0.08) * np.sin(2 * np.pi * 70.0 * (t - inicio))
    return sinal + _envelope(t, EXPLOSAO_S, 0.6) * (
        0.5 * np.sin(2 * np.pi * 45.0 * (t - EXPLOSAO_S)) + 0.2 * ruido.standard_normal(len(t)))


def _pcm_h13(sinal: np.ndarray) -> bytes:
    quadros = np.stack([sinal, sinal], axis=1)
    return np.clip(np.rint(quadros * 32767), -32768, 32767).astype("<i2").tobytes()


def _cena(nome: str) -> bytes:
    t = np.arange(int(TAXA * DURACAO_S)) / TAXA
    return _pcm_h13({"musica": _musica, "efeitos": _efeitos}[nome](t))


class _AltoFalante:
    def __init__(self) -> None:
        self.recebido: dict[str, array[float]] = {}

    def o_jogo_manda_a_haptica(self, _uniq: str) -> bool:
        return False

    def tocar_o_corpo(
        self, uniq: str, amostras: Any, lado: str = "centro", *, fonte: str = ""
    ) -> bool:
        self.recebido.setdefault(uniq, array("f")).extend(amostras)
        return True


class _Pad:
    backend = "uinput"
    game_open = True
    ff_last_sent = (0, 0)
    ff_nao_nulo_count = 0

    def __init__(self) -> None:
        self.visto_ha_s: dict[str, float] = {}


def _mesa(
    monkeypatch: pytest.MonkeyPatch, vibra_com: dict[str, str],
    donos: tuple[str, ...] = QUATRO, pedidos: tuple[str, ...] = (),
) -> Any:
    receita = tv.Receita(som_no_corpo_escolhido=True)
    monkeypatch.setattr(tv, "receita_ativa", lambda _d: receita)
    monkeypatch.setattr(tv, "estilo_ativo", lambda _d: None)
    monkeypatch.setattr(tv, "_controle_na_economia", lambda _u: False)
    monkeypatch.setattr(tv, "escolhas_ativas", lambda _d: {
        u.replace(":", ""): formas.SOM_NO_CORPO for u in donos})
    monkeypatch.setattr(tv, "vibra_com_ativa", lambda _d: {
        u.replace(":", ""): v for u, v in vibra_com.items()})
    pads = {u: _Pad() for u in QUATRO}
    leitor = SimpleNamespace(snapshot=lambda: SimpleNamespace(
        l2_raw=0, r2_raw=0, buttons_pressed=frozenset(), lx=128, ly=128, rx=128, ry=128))
    alto_falante = _AltoFalante()
    daemon = SimpleNamespace(
        controller=SimpleNamespace(primary_uniq=QUATRO[0]),
        _last_state=SimpleNamespace(l2_raw=0, r2_raw=0, buttons_pressed=frozenset(),
                                    raw_lx=128, raw_ly=128, raw_rx=128, raw_ry=128),
        _gamepad_device=pads[QUATRO[0]],
        _coop_manager=SimpleNamespace(_players={
            u: SimpleNamespace(vpad=pads[u], reader=leitor) for u in QUATRO[1:]}),
        _alto_falante_subsystem=alto_falante,
        display_authority="game",
    )
    motor = tv.TatoVivo(tv.atuadores_de_producao(daemon))
    motor.haptica_do_jogo = tv.haptica_do_jogo_do(daemon)
    daemon._tato_vivo = motor
    motor.ouvido = SimpleNamespace(comecar=lambda: None, tirar=lambda: [], ouvindo=True)
    for uniq in pedidos:
        motor.de_fora.corpo.pedir("imersao", uniq, tv.PedidoDoCorpo(som_no_corpo=0.6), 10_000)
    passo = tv.Passo(daemon, motor)
    passo(0.0)
    return SimpleNamespace(passo=passo, alto_falante=alto_falante)


def _tocar(mesa: Any, pcm: bytes) -> dict[str, np.ndarray]:
    agora = 0.0
    for de in range(0, len(pcm), PEDACO * 4):
        mesa.passo.alimentar_o_corpo(pcm[de:de + PEDACO * 4])
        agora += tv.INTERVALO_S
        mesa.passo(agora)
    return {u: np.asarray(a, dtype=float) for u, a in mesa.alto_falante.recebido.items()}


def _o_caminho_de_antes(pcm: bytes) -> bytes:
    filtro, teto = formas.FiltroDoCorpo(), formas.TetoDoCorpo()
    saida = array("f")
    for de in range(0, len(pcm), PEDACO * 4):
        saida.extend(teto.passar(filtro.processar(pcm[de:de + PEDACO * 4])))
    return saida.tobytes()


def _rms_h13(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x)))) if len(x) else 0.0


def _db(janelas: tuple[tuple[float, float], ...], a: np.ndarray, b: np.ndarray) -> float:
    def energia(x: np.ndarray) -> float:
        return math.sqrt(sum(_rms_h13(x[int(i * TAXA):int(f * TAXA)]) ** 2 for i, f in janelas))
    return 20 * math.log10(energia(a) / energia(b))


@pytest.mark.parametrize("vibra_com", [{}, {u: formas.VIBRA_COM_TUDO for u in QUATRO}])
def test_no_padrao_os_quatro_recebem_o_corpo_byte_a_byte_igual_ao_de_antes(
    monkeypatch: pytest.MonkeyPatch, vibra_com: dict[str, str],
) -> None:
    pcm = _cena("musica")[: int(TAXA * 1.0) * 4] + _cena("efeitos")[: int(TAXA * 1.0) * 4]
    recebido = _tocar(_mesa(monkeypatch, vibra_com), pcm)
    esperado = hashlib.md5(_o_caminho_de_antes(pcm)).hexdigest()
    assert sorted(recebido) == sorted(QUATRO)
    for uniq in QUATRO:
        assert hashlib.md5(recebido[uniq].astype(np.float32).tobytes()).hexdigest() == esperado


def test_so_efeitos_tira_a_musica_so_de_quem_escolheu_e_a_explosao_segue_inteira(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    escolha = {QUATRO[0]: formas.VIBRA_COM_SO_EFEITOS, QUATRO[2]: formas.VIBRA_COM_SO_EFEITOS,
               QUATRO[3]: formas.VIBRA_COM_TUDO}
    musica = _tocar(_mesa(monkeypatch, escolha), _cena("musica"))
    for so in (QUATRO[0], QUATRO[2]):
        for tudo in (QUATRO[1], QUATRO[3]):
            assert _rms_h13(musica[so]) < 0.1 * _rms_h13(musica[tudo])
    efeitos = _tocar(_mesa(monkeypatch, escolha), _cena("efeitos"))
    explosao = ((EXPLOSAO_S, EXPLOSAO_S + 0.7),)
    golpes = tuple((g, g + 0.25) for g in GOLPES_S)
    for so in (QUATRO[0], QUATRO[2]):
        assert _db(explosao, efeitos[so], efeitos[QUATRO[1]]) > -1.0
        assert _db(golpes, efeitos[so], efeitos[QUATRO[1]]) > -1.0


def test_o_corpo_pedido_pela_extensao_segue_a_escolha_de_cada_controle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    escolha = {QUATRO[3]: formas.VIBRA_COM_SO_EFEITOS}
    musica = _tocar(_mesa(monkeypatch, escolha, donos=QUATRO[:2], pedidos=QUATRO[2:]),
                    _cena("musica"))
    assert sorted(musica) == sorted(QUATRO)
    assert _rms_h13(musica[QUATRO[3]]) < 0.1 * _rms_h13(musica[QUATRO[2]])
    assert _rms_h13(musica[QUATRO[2]]) == pytest.approx(0.6 * _rms_h13(musica[QUATRO[1]]), rel=1e-3)


def test_no_nativo_o_corpo_da_extensao_toca_so_onde_a_pilula_da_vibracao_e_dela(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tv, "modo_do_controle", lambda *_a, **_k: tv.MODO_NATIVO)
    mesa = _mesa(monkeypatch, {}, donos=(), pedidos=QUATRO[:2])
    de_fora = mesa.passo.motor.de_fora
    de_fora.modo_de = lambda _u: tv.MODO_NATIVO
    de_fora.secao_e_dela = lambda _o, canal, u: canal == "haptica" and u == QUATRO[0]
    recebido = _tocar(mesa, _cena("musica")[: int(TAXA * 0.5) * 4])
    assert sorted(recebido) == [QUATRO[0]]
    assert _rms_h13(recebido[QUATRO[0]]) > 0


def _motores_da_extensao_no_modo(
    monkeypatch: pytest.MonkeyPatch, modo: str, p1: str, p2: str, p3: str,
) -> list[tuple[float, str, int, int]]:
    escritos: list[tuple[float, str, int, int]] = []
    agora = [0.0]

    class _Saida:
        def __call__(self, uniq: str, fraco: int, forte: int) -> bool:
            escritos.append((round(agora[0], 3), uniq, fraco, forte))
            return True

        def largar(self, _uniq: str) -> None:
            return None

    monkeypatch.setattr(tv, "saida_dos_padroes", lambda _d: _Saida())
    monkeypatch.setattr(tv, "estilo_ativo", lambda _d: None)
    monkeypatch.setattr(tv, "_controle_na_economia", lambda _u: False)
    casa = tv.TatoVivo([])
    monkeypatch.setattr(tv, "motor_do", lambda _d: casa)
    motor = tv.TatoVivo([a for a in tv.atuadores_de_producao(SimpleNamespace(
        controller=None, _alto_falante_subsystem=None)) if isinstance(a, tv.AtuadorDosMotores)])
    casa.de_fora.modo_de = lambda _u: modo
    casa.de_fora.secao_e_dela = lambda _o, canal, u: canal == "vibracao" and u == p1
    casa.escolhas_de_imersao = {p1.replace(":", ""): "onda", p3.replace(":", ""): "onda"}
    for uniq in (p1, p2):
        casa.de_fora.corpo.pedir(tv.PREFIXO_DA_EXTENSAO + "imersao", uniq, tv.PedidoDoCorpo(
            tipo="tranco", forca_dos_motores=0.5), 10_000)
    estado = tv.EstadoDoCanal(modo=modo, ha_jogo=True)
    for uniq in (p1, p2, p3):
        motor.anotar(tv.Evento(0.0, uniq, tv.TIPO_DEDO, tv.LADO_DIREITO, 1.0))
    while agora[0] <= 1.5:
        motor.tique(agora[0], lambda _u: estado, tv.Receita(), uniqs=(p1, p2, p3))
        agora[0] += tv.INTERVALO_S
    return escritos


def test_no_nativo_o_padrao_dos_motores_da_extensao_toca_so_onde_a_vibracao_e_dela(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    p1, p2, p3 = "aa:bb:cc:00:00:41", "aa:bb:cc:00:00:42", "aa:bb:cc:00:00:43"
    fora = _motores_da_extensao_no_modo(monkeypatch, "xbox", p1, p2, p3)
    nativo = _motores_da_extensao_no_modo(monkeypatch, tv.MODO_NATIVO, p1, p2, p3)
    assert sorted({u for _t, u, fraco, forte in fora if fraco or forte}) == [p1, p2, p3]
    so_a_extensao = [(t, p1, fraco, forte) for t, u, fraco, forte in fora if u == p2]
    assert len(so_a_extensao) > 2 and so_a_extensao[-1][2:] == (0, 0)
    assert nativo == so_a_extensao


def test_a_escolha_de_quem_nao_toca_nao_liga_o_separador(monkeypatch: pytest.MonkeyPatch) -> None:
    fora = "aa:bb:cc:00:00:09"
    pcm = _cena("musica")[: int(TAXA * 1.0) * 4]
    mesa = _mesa(monkeypatch, {fora: formas.VIBRA_COM_SO_EFEITOS})
    recebido = _tocar(mesa, pcm)
    esperado = hashlib.md5(_o_caminho_de_antes(pcm)).hexdigest()
    assert mesa.passo._filtro_so_dos_efeitos is None
    for uniq in QUATRO:
        assert hashlib.md5(recebido[uniq].astype(np.float32).tobytes()).hexdigest() == esperado


def test_o_perfil_guarda_a_escolha_por_controle() -> None:
    perfil = Profile(name="Ensaio", match=MatchAny(), controllers={
        QUATRO[0]: ControllerOverrides(rumble=ControllerRumbleOverride(
            vibra_com=formas.VIBRA_COM_SO_EFEITOS)),
        QUATRO[1]: ControllerOverrides(rumble=ControllerRumbleOverride(vibra_com="musica")),
    })
    assert tv.vibra_com_do_perfil(perfil) == {
        QUATRO[0].replace(":", ""): formas.VIBRA_COM_SO_EFEITOS}
    assert "vibra_com" not in ControllerRumbleOverride(vibra_com="musica").model_dump()
    assert ControllerRumbleOverride(vibra_com=formas.VIBRA_COM_SO_EFEITOS).model_dump()[
        "vibra_com"] == formas.VIBRA_COM_SO_EFEITOS


@pytest.fixture
def perfis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    alvo = tmp_path / "profiles"
    alvo.mkdir()

    def _dir(ensure: bool = False) -> Path:
        return alvo

    monkeypatch.setattr(loader_module, "profiles_dir", _dir)
    monkeypatch.setattr(xdg_paths, "profiles_dir", _dir)
    return alvo


def _o_que_vale_para_o_branco() -> ControllerOverrides | None:
    vale = o_que_vale(loader_module.load_profile("Ensaio"))
    return (vale.controllers or {}).get(opc.chave_no_perfil(vale, BRANCO))


def _rumble_do_disco() -> ControllerRumbleOverride | None:
    dele = _o_que_vale_para_o_branco()
    return dele.rumble if dele is not None else None


def test_o_servico_grava_a_escolha_e_o_padrao_apaga_a_chave(perfis: Path) -> None:
    save_profile(Profile(name="Ensaio", match=MatchAny()))
    h = _Handlers(ativo="Ensaio", primario=BRANCO)
    resposta = asyncio.run(h._handle_rumble_motores_set(
        {"uniq": BRANCO, "vibra_com": formas.VIBRA_COM_SO_EFEITOS}))
    assert resposta["vibra_com"] == formas.VIBRA_COM_SO_EFEITOS
    rumble = _rumble_do_disco()
    assert rumble is not None and rumble.vibra_com == formas.VIBRA_COM_SO_EFEITOS
    resposta = asyncio.run(h._handle_rumble_motores_set(
        {"uniq": BRANCO, "vibra_com": formas.VIBRA_COM_TUDO}))
    assert resposta["vibra_com"] == formas.VIBRA_COM_TUDO
    rumble = _rumble_do_disco()
    assert rumble is None or rumble.vibra_com is None
    with pytest.raises(ValueError, match="vibra_com"):
        asyncio.run(h._handle_rumble_motores_set({"uniq": BRANCO, "vibra_com": "musica"}))


def test_o_gesto_no_jogo_vence_o_computador_ate_com_o_valor_de_fabrica(perfis: Path) -> None:
    save_profile(Profile(name="Ensaio", match=MatchAny()))
    opc.gravar("vibracao", {"rumble": {
        "haptica": 100, "motor_forte_pct": 60, "vibra_com": formas.VIBRA_COM_SO_EFEITOS}},
        uniq=BRANCO)
    opc.gravar("sensores", {"sensores": {"giroscopio": False}}, uniq=BRANCO)
    herdado = _o_que_vale_para_o_branco()
    assert herdado is not None and herdado.rumble is not None and herdado.sensores is not None
    assert (herdado.rumble.haptica, herdado.rumble.motor_forte_pct) == (100, 60)
    assert herdado.sensores.giroscopio is False

    h = _Handlers(ativo="Ensaio", primario=BRANCO)
    resposta = asyncio.run(h._handle_rumble_motores_set({
        "uniq": BRANCO, "haptica_pct": HAPTICA_PCT_PADRAO, "forte_pct": MOTOR_PCT_PADRAO,
        "vibra_com": formas.VIBRA_COM_TUDO}))
    assert resposta["gravado"] is True
    assert (resposta["haptica_pct"], resposta["vibra_com"]) == (
        HAPTICA_PCT_PADRAO, formas.VIBRA_COM_TUDO)
    vale = _rumble_do_disco()
    assert vale is not None
    assert (vale.haptica, vale.motor_forte_pct, vale.vibra_com) == (
        HAPTICA_PCT_PADRAO, MOTOR_PCT_PADRAO, formas.VIBRA_COM_TUDO)

    asyncio.run(h._handle_sensor_set({"uniq": BRANCO, "giroscopio": True}))
    dele = _o_que_vale_para_o_branco()
    assert dele is not None and dele.sensores is not None
    assert dele.sensores.giroscopio is True

    do_computador = opc.o_computador().controles[opc.chave(BRANCO) or ""]
    assert do_computador.rumble is not None and do_computador.rumble.haptica == 100
    assert do_computador.sensores is not None and do_computador.sensores.giroscopio is False


P_H14 = tuple(f"aa:bb:cc:00:00:{i:02x}" for i in range(1, 5))


COR = dict(zip(P_H14, ("Cosmic Red", "Starlight Blue", "White", "Galactic Purple"), strict=True))


_XBOX = tv.EstadoDoCanal(modo=tv.MODO_XBOX, ha_jogo=True)


_NATIVO = tv.EstadoDoCanal(modo=tv.MODO_NATIVO, ha_jogo=True)


_JOGO_NO_ENDPOINT = tv.EstadoDoCanal(
    modo=tv.MODO_DUALSENSE, visto_ha_s={"audio_do_jogo": 0.2}, sessao_aberta=True, ha_jogo=True)


def _pcm_h14(quadros: int, nivel: int = 12000) -> bytes:
    fase = []
    for i in range(quadros):
        v = nivel if (i // 240) % 2 == 0 else -nivel
        fase += [v, v]
    return array("h", fase).tobytes()


class _Alto:
    def __init__(self, recusas: dict[str, str] | None = None) -> None:
        self.recusas = recusas or {}
        self.tocados: list[str] = []

    def tocar_o_corpo(
        self, uniq: str, _amostras: Any, _lado: str = "centro", *, fonte: str = ""
    ) -> dc.DesfechoDoCorpo:
        self.tocados.append(uniq)
        return dc.DesfechoDoCorpo(self.recusas.get(uniq))


def _passo(alto: Any, *, cores: dict[str, str] | None = None) -> tv.Passo:
    motor = tv.TatoVivo([])
    motor.escolhas = {norm_mac(u): fh.SOM_NO_CORPO for u in P_H14}
    tabela = COR if cores is None else cores
    registro = SimpleNamespace(
        identidade_de_fabrica=lambda u: SimpleNamespace(cor=SimpleNamespace(nome=tabela.get(u))))
    daemon = SimpleNamespace(
        _alto_falante_subsystem=alto, identity_registry=registro,
        store=state_store.StateStore())
    passo = tv.Passo(daemon, motor)
    passo.receita_vigente = tv.Receita(som_no_corpo_escolhido=True)
    return passo


def _levar(passo: tv.Passo, uniqs: tuple[str, ...], estado_de: Any = lambda _u: _XBOX) -> None:
    passo.alimentar_o_corpo(_pcm_h14(960))
    passo._levar_o_corpo(passo.receita_vigente, uniqs, estado_de)


def _fechar(passo: tv.Passo, *, jogo: bool = True) -> list[dict[str, Any]]:
    passo.jogo = jogo
    with structlog.testing.capture_logs() as linhas:
        passo.andar_o_diario(0.0)
        passo.andar_o_diario(dc.JANELA_DO_MINUTO_S)
    return [x for x in linhas if x["event"] == "tato_corpo_minuto"]


def test_a_recusa_sobe_o_contador_certo_e_a_linha_traz_o_numero() -> None:
    passo = _passo(_Alto({P_H14[0]: dc.RECUSA_RADIO_CEDE}))
    for _ in range(3):
        _levar(passo, (P_H14[0],))
    [linha] = _fechar(passo)
    assert linha["controles"] == {"Cosmic Red": {"blocos": 0, "recusas": {"radio_cede": 3}}}
    assert linha["pcm_lido"] == 3 * 960 * 4
    assert passo.daemon.store.counter("corpo.controle.Cosmic Red.recusa.radio_cede") == 3


def test_o_que_tocou_conta_e_sobe_ao_store_so_no_minuto() -> None:
    passo = _passo(_Alto())
    _levar(passo, (P_H14[0], P_H14[1]))
    store = passo.daemon.store
    assert store.counter("corpo.controle.Cosmic Red.blocos") == 0
    [linha] = _fechar(passo)
    assert linha["controles"]["Cosmic Red"]["blocos"] == 1
    assert linha["controles"]["Starlight Blue"]["blocos"] == 1
    assert store.counter("corpo.controle.Cosmic Red.blocos") == 1
    assert store.counter(dc.CHAVE_DO_PCM) == 960 * 4


def test_bloco_sem_sinal_nao_conta_como_tocado() -> None:
    alto = _Alto()
    passo = _passo(alto)
    passo.alimentar_o_corpo(bytes(3840))
    passo._levar_o_corpo(passo.receita_vigente, (P_H14[0],), lambda _u: _XBOX)
    assert alto.tocados == [P_H14[0]]
    [linha] = _fechar(passo)
    assert linha["controles"] == {}


def test_passo_do_diario_que_falha_nao_derruba_a_tarefa(monkeypatch: pytest.MonkeyPatch) -> None:
    passo = _passo(_Alto())

    def quebra() -> None:
        raise OSError("lista ilegível")

    monkeypatch.setattr(passo, "_ler_a_lista_do_steam_input", quebra)
    passo.andar_o_diario(0.0)


def test_minuto_sem_jogo_nao_tem_linha() -> None:
    passo = _passo(_Alto())
    _levar(passo, (P_H14[0],))
    assert _fechar(passo, jogo=False) == []


def test_minuto_com_jogo_sem_ninguem_pedir_o_som_nao_tem_linha() -> None:
    passo = _passo(_Alto())
    passo.receita_vigente = tv.DESLIGADA
    assert _fechar(passo) == []


def test_a_linha_sai_uma_vez_por_minuto() -> None:
    passo = _passo(_Alto())
    passo.jogo = passo.motor.ligado = True
    with structlog.testing.capture_logs() as linhas:
        for t in range(0, 300, 5):
            passo.andar_o_diario(float(t))
    assert len([x for x in linhas if x["event"] == "tato_corpo_minuto"]) == 4


def test_no_nativo_nada_toca_e_nada_e_recusa() -> None:
    alto = _Alto()
    passo = _passo(alto)
    _levar(passo, (P_H14[0],), lambda _u: _NATIVO)
    assert alto.tocados == []
    [linha] = _fechar(passo)
    assert linha["controles"] == {}


def test_jogo_no_endpoint_e_recusa_com_nome_proprio() -> None:
    passo = _passo(_Alto())
    _levar(passo, (P_H14[0],), lambda _u: _JOGO_NO_ENDPOINT)
    [linha] = _fechar(passo)
    assert linha["controles"]["Cosmic Red"]["recusas"] == {dc.RECUSA_JOGO_NO_ENDPOINT: 1}


def test_a_economia_diz_que_calou(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tv, "_controle_na_economia", lambda _u: True)
    passo = _passo(_Alto())
    _levar(passo, (P_H14[0],))
    [linha] = _fechar(passo)
    assert linha["controles"]["Cosmic Red"]["recusas"] == {dc.RECUSA_ECONOMIA: 1}


def test_pro_e_8bitdo_nao_geram_recusa_falsa() -> None:
    passo = _passo(_Alto({P_H14[0]: dc.RECUSA_SEM_APARELHO}))
    passo._externos = frozenset({P_H14[0]})
    _levar(passo, (P_H14[0],))
    [linha] = _fechar(passo)
    assert linha["controles"] == {}


def test_o_controle_externo_vem_marcado_do_coop() -> None:
    pad = SimpleNamespace(externo=True, reader=None, vpad=None)
    daemon = SimpleNamespace(_coop_manager=SimpleNamespace(_players={P_H14[0]: pad}))
    assert [c.externo for c in tv.controles_do_daemon(daemon)] == [True]


def test_a_continua_tambem_conta_a_recusa() -> None:
    passo = _passo(_Alto({P_H14[0]: dc.RECUSA_FORCA_ZERO}))
    passo._levar_a_continua(P_H14[0], array("f", [0.5]), fh.GRAO)
    [linha] = _fechar(passo)
    assert linha["controles"]["Cosmic Red"]["recusas"] == {dc.RECUSA_FORCA_ZERO: 1}


@pytest.mark.parametrize(
    "mesa",
    [(P_H14[0], P_H14[1], P_H14[2], P_H14[3]), (P_H14[2],), (P_H14[0], P_H14[2]), (P_H14[3], P_H14[0], P_H14[1])],
    ids=["os-quatro", "so-o-p3", "buraco-no-meio", "ordem-trocada"],
)
def test_a_linha_separa_cada_controle_com_o_proprio_motivo(mesa: tuple[str, ...]) -> None:
    motivos = dict(zip(P_H14, (dc.RECUSA_RADIO_CEDE, None, dc.RECUSA_SEM_ENDPOINT,
                           dc.RECUSA_FORCA_ZERO), strict=True))
    passo = _passo(_Alto({u: m for u, m in motivos.items() if m is not None}))
    _levar(passo, mesa)
    [linha] = _fechar(passo)
    for uniq in mesa:
        conta = linha["controles"][COR[uniq]]
        motivo = motivos[uniq]
        assert conta == (
            {"blocos": 0, "recusas": {motivo: 1}} if motivo else {"blocos": 1, "recusas": {}})
    assert len(linha["controles"]) == len(mesa)


def test_dois_da_mesma_cor_nao_se_misturam() -> None:
    passo = _passo(_Alto({P_H14[1]: dc.RECUSA_RADIO_CEDE}), cores={P_H14[0]: "White", P_H14[1]: "White"})
    _levar(passo, (P_H14[0], P_H14[1]))
    [linha] = _fechar(passo)
    assert linha["controles"] == {
        "White": {"blocos": 1, "recusas": {}},
        "White #2": {"blocos": 0, "recusas": {"radio_cede": 1}},
    }


def test_sem_cor_lida_o_rotulo_nao_vira_endereco() -> None:
    passo = _passo(_Alto(), cores={})
    _levar(passo, (P_H14[0], P_H14[1]))
    passo.jogo = True
    [linha] = _fechar(passo)
    assert sorted(linha["controles"]) == [dc.SEM_COR, f"{dc.SEM_COR} #2"]
    assert not [c for c in passo.daemon.store.snapshot().counters if ":" in c or "aabbcc" in c]


def test_a_cor_lida_depois_troca_o_rotulo_provisorio() -> None:
    cores: dict[str, str] = {}
    passo = _passo(_Alto(), cores=cores)
    assert passo.diario_do_corpo.rotulo(P_H14[0]) == dc.SEM_COR
    assert passo.diario_do_corpo.rotulo(P_H14[1]) == f"{dc.SEM_COR} #2"
    cores[P_H14[0]] = "White"
    assert passo.diario_do_corpo.rotulo(P_H14[0]) == "White"
    assert passo.diario_do_corpo.rotulo(P_H14[2]) == dc.SEM_COR
    assert passo.diario_do_corpo.rotulo(P_H14[1]) == f"{dc.SEM_COR} #2"
    cores[P_H14[0]] = "Cosmic Red"
    assert passo.diario_do_corpo.rotulo(P_H14[0]) == "White"


def test_o_pcm_lido_so_para_a_porta_tambem_se_conta() -> None:
    passo = _passo(_Alto())
    passo.receita_vigente = tv.DESLIGADA
    passo.som_assinado = lambda: True  # type: ignore[method-assign]
    passo.alimentar_o_corpo(_pcm_h14(960))
    [linha] = _fechar(passo)
    assert linha["pcm_lido"] == 960 * 4


class _Ouvido:
    def __init__(self, surdo: float = 0.0) -> None:
        self.surdo = surdo

    def surdo_ha_s(self) -> float:
        return self.surdo

    def por_que_surdo(self) -> tuple[str, int]:
        return ("sem_fluxo", 0)

    def comecar(self) -> None:
        return None

    def tirar(self) -> list[Any]:
        return []


def test_ouvido_surdo_e_um_warning_na_borda_sem_repetir() -> None:
    passo = _passo(_Alto())
    passo.jogo = True
    ouvido = passo.motor.ouvido = _Ouvido(dc.PRAZO_DO_SURDO_S - 1)
    passo.motor.ligado = True
    with structlog.testing.capture_logs() as linhas:
        passo.andar_o_diario(0.0)
        assert not [x for x in linhas if x["event"] == "tato_ouvido_surdo"]
        ouvido.surdo = dc.PRAZO_DO_SURDO_S
        for t in range(1, 20):
            passo.andar_o_diario(t * 5.0)
            ouvido.surdo += 5.0
        ouvido.surdo = 0.0
        passo.andar_o_diario(200.0)
    surdos = [x for x in linhas if x["event"] == "tato_ouvido_surdo"]
    assert len(surdos) == 1 and surdos[0]["log_level"] == "warning"
    assert surdos[0]["ha_s"] == dc.PRAZO_DO_SURDO_S
    assert [x for x in linhas if x["event"] == "tato_ouvido_voltou_a_ouvir"]
    assert passo.daemon.store.counter(dc.CHAVE_DO_SURDO) == 1


def test_o_jogo_que_fecha_surdo_nao_diz_que_voltou_a_ouvir() -> None:
    passo = _passo(_Alto())
    passo.jogo = True
    passo.motor.ouvido = _Ouvido(dc.PRAZO_DO_SURDO_S)
    passo.motor.ligado = True
    with structlog.testing.capture_logs() as linhas:
        passo.andar_o_diario(0.0)
        passo.jogo = False
        passo.andar_o_diario(5.0)
        passo.jogo = True
        passo.andar_o_diario(10.0)
    assert not [x for x in linhas if x["event"] == "tato_ouvido_voltou_a_ouvir"]
    assert len([x for x in linhas if x["event"] == "tato_ouvido_surdo"]) == 2


def test_sem_jogo_ou_sem_pedido_nao_ha_surdo() -> None:
    passo = _passo(_Alto())
    passo.motor.ouvido = _Ouvido(9999.0)
    passo.motor.ligado = True
    passo.jogo = False
    with structlog.testing.capture_logs() as linhas:
        passo.andar_o_diario(0.0)
    assert not [x for x in linhas if x["event"] == "tato_ouvido_surdo"]


class _RelogioH14:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


def test_o_ouvido_conta_o_surdo_e_a_pausa_nao_e_surdez() -> None:
    relogio = _RelogioH14()
    fluxo = tj.FluxoDoJogo(1, 2, "jogo", 3, pausado=True)
    gravador = SimpleNamespace(stdout=SimpleNamespace(read=lambda _n: b""), poll=lambda: None)
    ouvido = tj.OuvidoDoJogo(
        lambda: True, achar_o_fluxo=lambda: fluxo, montar_argv=lambda _f: ["x"],
        abrir=lambda _a: gravador, derrubar=lambda _p, **_k: None,
        conferir_o_alvo=lambda _r: "jogo", relogio=relogio)
    assert ouvido.surdo_ha_s() == 0.0
    ouvido.uma_volta()
    relogio.agora += tj.PRAZO_DO_SILENCIO_S
    assert ouvido.surdo_ha_s() == tj.PRAZO_DO_SILENCIO_S
    ouvido.uma_volta()
    assert ouvido.pausado and ouvido.surdo_ha_s() == 0.0


def test_o_ouvido_sem_fluxo_com_jogo_aberto_tambem_esta_surdo() -> None:
    relogio = _RelogioH14()
    ouvido = tj.OuvidoDoJogo(lambda: True, achar_o_fluxo=lambda: None, relogio=relogio)
    ouvido.uma_volta()
    relogio.agora += 40.0
    assert ouvido.surdo_ha_s() == 40.0


def test_o_diario_escreve_fora_do_tique() -> None:
    passo = _passo(_Alto())
    passo.jogo = True
    with structlog.testing.capture_logs() as linhas:
        for t in range(0, 300):
            passo.tique_do_laco(float(t))
    assert not [x for x in linhas if x["event"] == "tato_corpo_minuto"]


def _subsistema(monkeypatch: pytest.MonkeyPatch, *, ganho: int = 100) -> af_h14.AltoFalanteSubsystem:

    monkeypatch.setattr(ganho_da_haptica.GANHO, "pct", lambda _c: ganho)
    return af_h14.AltoFalanteSubsystem()


def _endpoint() -> SimpleNamespace:
    return SimpleNamespace(module_id=7, nome="hefesto_haptica_x")


@pytest.mark.parametrize("assento", range(4))
def test_a_haptica_do_jogo_se_le_sem_tocador_por_assento_e_sai_quando_o_fluxo_some(
    monkeypatch: pytest.MonkeyPatch, assento: int,
) -> None:

    sub = _subsistema(monkeypatch)
    sub._aparelho_de = {u: f"m{i}" for i, u in enumerate(P_H14)}
    sub._endpoints = {f"m{i}": SimpleNamespace(module_id=i, nome=f"hefesto_haptica_{i}")
                      for i in range(4)}
    alvo = f"hefesto_haptica_{assento}"
    lido = (frozenset(), frozenset({alvo}), frozenset({alvo}))
    monkeypatch.setattr(eh, "fluxos_nos_endpoints", lambda _n, _r=None, **_k: lido)
    sub._ver_quem_toca_nos_endpoints()
    assert [sub.o_jogo_manda_a_haptica(u) for u in P_H14] == [i == assento for i in range(4)]
    lido = (frozenset(), frozenset({alvo}), frozenset())
    sub._ver_quem_toca_nos_endpoints()
    assert not any(sub.o_jogo_manda_a_haptica(u) for u in P_H14)


class _GravadorDoFluxo:
    def __init__(self) -> None:
        self.blocos: queue.Queue[bytes] = queue.Queue()
        self.stdout = SimpleNamespace(read=lambda _n: self.blocos.get(timeout=5))


def _mesa_com_o_jogo_aberto(
    monkeypatch: pytest.MonkeyPatch, tem_gravador: bool = True,
) -> tuple[Any, dict[int, Any], dict[str, int]]:
    sub = _subsistema(monkeypatch)
    sub._aparelho_de = {u: f"m{i}" for i, u in enumerate(P_H14)}
    sub._endpoints = {f"m{i}": SimpleNamespace(module_id=i, nome=f"hefesto_haptica_{i}")
                      for i in range(4)}
    gravadores: dict[int, _GravadorDoFluxo] = {}
    abertos = {f"hefesto_haptica_{i}": 100 + i for i in range(4)}

    def ler(_nomes: Any, _runner: Any = None, ao_achar: Any = None) -> Any:
        for nome, indice in abertos.items():
            ao_achar(nome, indice)
        return frozenset(), frozenset(abertos), frozenset(abertos)

    def abrir(argv: list[str]) -> _GravadorDoFluxo:
        return gravadores.setdefault(int(argv[0]), _GravadorDoFluxo())

    monkeypatch.setattr(eh, "fluxos_nos_endpoints", ler)
    sub._escuta_dos_motores = eh.EscutaDosMotores(
        lambda indice: [str(indice)] if tem_gravador else [], abrir,
        lambda _proc, **_k: None)
    sub._ver_quem_toca_nos_endpoints()
    return sub, gravadores, abertos


def _bloco(frente: int = 0, motores: int = 0) -> bytes:
    return struct.pack("<4h", frente, frente, motores, motores) * 160


def _esperar_que(condicao: Any) -> bool:
    fim = time.monotonic() + 3.0
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.005)
    return bool(condicao())


@pytest.mark.parametrize("assento", range(4))
def test_o_jogo_so_manda_a_haptica_depois_de_tocar_nos_motores_e_segura_ate_fechar(
    monkeypatch: pytest.MonkeyPatch, assento: int,
) -> None:
    sub, gravadores, abertos = _mesa_com_o_jogo_aberto(monkeypatch)
    for gravador in gravadores.values():
        gravador.blocos.put(_bloco())
        gravador.blocos.put(_bloco(frente=9000, motores=127))
    assert _esperar_que(lambda: all(g.blocos.empty() for g in gravadores.values()))
    time.sleep(0.05)
    assert not any(sub.o_jogo_manda_a_haptica(u) for u in P_H14)
    assert all(sub._quer_a_haptica_fina(u) for u in P_H14)
    gravadores[100 + assento].blocos.put(_bloco(motores=-9000))
    assert _esperar_que(lambda: sub.o_jogo_manda_a_haptica(P_H14[assento]))
    sub._ver_quem_toca_nos_endpoints()
    assert [sub.o_jogo_manda_a_haptica(u) for u in P_H14] == [i == assento for i in range(4)]
    assert [sub._quer_a_haptica_fina(u) for u in P_H14] == [i != assento for i in range(4)]
    alvo = f"hefesto_haptica_{assento}"
    abertos[alvo] = 200
    monkeypatch.setattr(sub, "_a_mesa_do_som_mudou", lambda: False)
    monkeypatch.setattr(sub, "_as_placas_mudaram", lambda: False)
    sub._acordar = SimpleNamespace(wait=lambda _s: True, clear=lambda: None, set=lambda: None)
    voltas = iter([False, True])
    assert sub._esperar_a_mesa_do_som(SimpleNamespace(dormir=lambda _s: next(voltas)))
    assert not any(sub.o_jogo_manda_a_haptica(u) for u in P_H14)
    for gravador in gravadores.values():
        gravador.blocos.put(b"")


def test_a_escuta_dos_motores_le_os_canais_pela_ordem_e_nao_pelo_nome() -> None:
    argv = eh.argv_da_escuta(77, achar=lambda nome: nome)
    assert argv[0] == "parec" and "--monitor-stream=77" in argv
    assert "--channel-map=aux0,aux1,aux2,aux3" in argv
    assert eh.argv_da_escuta(77, achar=lambda _nome: None) == []


def test_sem_quem_escute_o_fluxo_aberto_do_jogo_manda_como_antes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sub, _gravadores, _abertos = _mesa_com_o_jogo_aberto(monkeypatch, tem_gravador=False)
    assert all(sub.o_jogo_manda_a_haptica(u) for u in P_H14)


@pytest.mark.parametrize("motivo", [
    dc.RECUSA_SEM_APARELHO, dc.RECUSA_SEM_ENDPOINT, dc.RECUSA_JOGO_NO_ENDPOINT,
    dc.RECUSA_RADIO_CEDE, dc.RECUSA_FORCA_ZERO,
])
def test_o_tocar_o_corpo_diz_o_motivo(motivo: str, monkeypatch: pytest.MonkeyPatch) -> None:
    sub = _subsistema(monkeypatch, ganho=0 if motivo == dc.RECUSA_FORCA_ZERO else 100)
    if motivo != dc.RECUSA_SEM_APARELHO:
        sub._aparelho_de = {P_H14[0]: "m"}
    if motivo not in (dc.RECUSA_SEM_APARELHO, dc.RECUSA_SEM_ENDPOINT):
        sub._endpoints = {"m": _endpoint()}
    if motivo == dc.RECUSA_JOGO_NO_ENDPOINT:
        sub._aparelhos_com_jogo = frozenset({"m"})
    if motivo == dc.RECUSA_RADIO_CEDE:
        sub._esperando_vaga = frozenset({(P_H14[0], "som")})
    desfecho = sub.tocar_o_corpo(P_H14[0], array("f", [0.1]))
    assert not desfecho
    assert desfecho.motivo == motivo


def test_o_tocar_o_corpo_que_toca_e_verdadeiro(monkeypatch: pytest.MonkeyPatch) -> None:
    sub = _subsistema(monkeypatch)
    sub._aparelho_de = {P_H14[0]: "m"}
    sub._endpoints = {"m": _endpoint()}
    levados: list[Any] = []
    tocador = SimpleNamespace(levar_o_corpo=lambda *a, **_k: levados.append(a))
    sub._tocadores = MappingProxyType({"m": tocador})
    assert sub.tocar_o_corpo(P_H14[0], array("f", [0.1]))
    assert levados


def _cabo() -> tuple[HapticaDoCabo, dict[str, Any]]:
    lacos = SimpleNamespace(
        esta_ligado=lambda _c: estado["ligado"], desligar=lambda _c: None,
        ligar=lambda *_a, **_k: estado.__setitem__("ligado", True) or True)
    estado: dict[str, Any] = {"ligado": False}
    fluxo = SimpleNamespace(indice="9", motores=None)
    cabo = HapticaDoCabo(
        lacos=lacos, pactl=lambda _a: "", ler_o_fluxo=lambda _n: fluxo,
        conferir=lambda _n: None)
    return cabo, estado


def test_o_ganho_do_cabo_confirmado_sai_uma_vez_por_laco_refeito() -> None:
    assert "haptica_do_cabo_portao" not in lc.EVENTOS_DE_ESTADO_NORMAL
    cabo, estado = _cabo()
    rota = RotaDoCabo(captura="a", destino="b", origem="", dono=P_H14[0])
    with structlog.testing.capture_logs() as linhas:
        cabo.casar({"m": rota}, {"m": 1.0})
        cabo.casar({"m": rota}, {"m": 1.0})
        cabo.casar({"m": rota}, {"m": 0.5})
        cabo.casar({}, {})
        estado["ligado"] = False
        cabo.casar({"m": rota}, {"m": 0.5})
    ditos = [x["log_level"] for x in linhas if x["event"] == "haptica_do_cabo_portao"]
    assert ditos.count("info") == 2


def test_o_doctor_diz_o_numero_de_cada_controle() -> None:
    counters = {
        "corpo.controle.Cosmic Red.blocos": 1200,
        "corpo.controle.Cosmic Red.recusa.radio_cede": 3,
        "corpo.controle.White.blocos": 0,
        "corpo.controle.White.recusa.sem_endpoint": 40,
        "corpo.ouvido_surdo": 2,
        "poll.tique.medidos": 9,
    }
    linhas = cmd_doctor._linhas_do_corpo(counters)
    assert linhas == [
        ("[ OK ]", "Som no corpo, Cosmic Red: 1200 blocos com sinal; recusas: o rádio sem fatia 3"),
        ("[WARN]", "Som no corpo, White: 0 blocos com sinal; recusas: sem endpoint 40"),
        ("[WARN]", "ouvido do jogo ficou surdo 2 vez(es) com jogo aberto"),
    ]


def test_o_doctor_le_do_daemon_o_que_o_minuto_subiu(monkeypatch: pytest.MonkeyPatch) -> None:
    passo = _passo(_Alto({P_H14[1]: dc.RECUSA_SEM_ENDPOINT}))
    _levar(passo, (P_H14[0], P_H14[1]))
    _fechar(passo)
    contadores = passo.daemon.store.snapshot().counters

    class _Cliente:
        async def __aenter__(self) -> _Cliente:
            return self

        async def __aexit__(self, *_a: Any) -> None:
            return None

        async def call(self, metodo: str, *_a: Any, **_k: Any) -> dict[str, Any]:
            if metodo == "daemon.state_full":
                return {"counters": contadores}
            return {"profiles": []} if metodo == "profile.list" else {"paused": False}

    monkeypatch.setattr(ipc_client.IpcClient, "connect", lambda *_a, **_k: _Cliente())
    linhas = asyncio.run(cmd_doctor._daemon_checks())
    assert ("[ OK ]", "Som no corpo, Cosmic Red: 1 blocos com sinal; recusas: nenhuma") in linhas
    assert ("[WARN]", "Som no corpo, Starlight Blue: 0 blocos com sinal; recusas: sem endpoint 1"
            ) in linhas


def test_o_doctor_sem_contas_nao_inventa_linha() -> None:
    assert cmd_doctor._linhas_do_corpo({}) == []
    assert cmd_doctor._linhas_do_corpo(None) == []


@pytest.mark.asyncio
async def test_o_laco_do_tato_anda_o_diario_fora_do_fio_dele(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fios: list[threading.Thread] = []
    monkeypatch.setattr(tv, "PASSO_DO_DIARIO_S", 0.001)
    monkeypatch.setattr(
        tv.Passo, "andar_o_diario", lambda _p, _a: fios.append(threading.current_thread()))
    monkeypatch.setattr(tv.Passo, "tique_do_laco", lambda _p, _a: 0)
    parar = asyncio.Event()
    daemon = SimpleNamespace(_is_stopping=parar.is_set, bus=None)
    motor = tv.TatoVivo([])
    motor.ouvido = SimpleNamespace(parar=lambda: None)
    laco = asyncio.create_task(tv.tato_vivo_loop(daemon, motor))
    for _ in range(2000):
        if fios:
            break
        await asyncio.sleep(0.001)
    assert fios
    monkeypatch.setattr(tv, "PASSO_DO_DIARIO_S", 3600.0)
    await asyncio.sleep(0.02)
    parar.set()
    motor.de_fora.acordar()
    await asyncio.wait_for(laco, 2.0)
    assert threading.main_thread() not in fios
    assert not [t for t in asyncio.all_tasks() if t.get_name() == "tato_diario_do_corpo"]


_DONO = "aa:bb:cc:00:00:0b"


_MARCA_H15 = "APARELHOBRANCO"


_ROTA = RotaDoCabo(captura="61157", destino="60332", dono=_DONO)


_NORMA = 65536


_CANAIS = ("front-left", "front-right", "rear-left", "rear-right")


def _bruto(fator: float) -> int:
    return 0 if fator <= 0 else round(fator ** (1 / 3) * _NORMA)


def _nome_da_midia() -> str:
    return f"{MARCA_DO_LACO_DO_CABO}{chave_do_aparelho(_MARCA_H15)} output"


class _ServidorH15:
    def __init__(self, *, aplica: bool = True) -> None:
        self.fluxos: dict[int, dict[str, Any]] = {}
        self.guardado: dict[str, list[int]] = {}
        self.escritas: list[list[str]] = []
        self.aplica = aplica
        self._proximo = 300

    def nasce(self, nome: str) -> int:
        self._proximo += 1
        volume = list(self.guardado.get(nome, [_NORMA] * 4))
        self.fluxos[self._proximo] = {"nome": nome, "volume": volume}
        return self._proximo

    def restaura(self, indice: int, volume: Sequence[int]) -> None:
        self.fluxos[indice]["volume"] = list(volume)

    def motores(self, indice: int) -> list[int]:
        return list(self.fluxos[indice]["volume"][2:])

    def __call__(self, argv: list[str]) -> str | None:
        if pj.e_lista_json(argv, "sink-inputs"):
            return pj.texto(*(
                {**pj.fluxo(i, 60332, props={
                    "media.name": f["nome"],
                    "node.name": "output." + f["nome"].removesuffix(" output"),
                }), "channel_map": ",".join(_CANAIS), "volume": {
                    canal: {"value": v, "value_percent": f"{round(v * 100 / _NORMA)}%",
                            "db": "0.00 dB"}
                    for canal, v in zip(_CANAIS, f["volume"], strict=True)}}
                for i, f in self.fluxos.items()))
        if argv[:2] == ["pactl", "set-sink-input-volume"]:
            self.escritas.append(list(argv))
            indice = int(argv[2])
            if indice not in self.fluxos or not pj.o_pactl_aceita_os_volumes(argv[3:]):
                return None
            if self.aplica:
                volume = [_bruto(float(v)) for v in argv[3:]]
                self.fluxos[indice]["volume"] = volume
                self.guardado[self.fluxos[indice]["nome"]] = volume
            return ""
        return ""


class _Lacos:
    def __init__(self) -> None:
        self.ligados: set[str] = set()

    def esta_ligado(self, chave: str) -> bool:
        return chave in self.ligados

    def ligar(self, chave: str, **_kw: object) -> bool:
        self.ligados.add(chave)
        return True

    def desligar(self, chave: str) -> None:
        self.ligados.discard(chave)


@pytest.fixture
def servidor_h15(monkeypatch: pytest.MonkeyPatch) -> _ServidorH15:
    s = _ServidorH15()
    monkeypatch.setattr(afb, "_rodar", s)
    return s


def _linhas(
    diario: list[MutableMapping[str, Any]], evento: str
) -> list[MutableMapping[str, Any]]:
    return [r for r in diario if r["event"] == evento and r["log_level"] == "info"]


def test_os_126_por_cento_sao_o_fator_dois() -> None:
    assert _bruto(2.0) == 82570
    assert round(_bruto(2.0) * 100 / _NORMA) == 126


def test_o_laco_que_nasce_depois_recebe_o_ganho_na_passada_seguinte(servidor_h15: _ServidorH15) -> None:
    servidor_h15.guardado[_nome_da_midia()] = [_NORMA, _NORMA, 0, 0]
    cabo = HapticaDoCabo(_Lacos())
    with structlog.testing.capture_logs() as diario:
        cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 2.0})
        assert not cabo.leva_os_motores(_MARCA_H15)
        indice = servidor_h15.nasce(_nome_da_midia())
        assert servidor_h15.motores(indice) == [0, 0]
        for _ in range(3):
            cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 2.0})
    assert servidor_h15.motores(indice) == [82570, 82570]
    assert cabo.leva_os_motores(_MARCA_H15)
    assert len(servidor_h15.escritas) == 1
    assert len(_linhas(diario, "haptica_do_cabo_portao")) == 1
    assert _linhas(diario, "haptica_do_cabo_portao_falhou") == []


def test_o_stream_restore_que_chega_depois_nao_decide_o_ganho(servidor_h15: _ServidorH15) -> None:
    indice = servidor_h15.nasce(_nome_da_midia())
    cabo = HapticaDoCabo(_Lacos())
    cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 2.0})
    cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 2.0})
    assert servidor_h15.motores(indice) == [82570, 82570]
    servidor_h15.restaura(indice, [_NORMA, _NORMA, 0, 0])
    cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 2.0})
    assert servidor_h15.motores(indice) == [82570, 82570]


def test_o_pactl_que_responde_sem_aplicar_nao_confirma(servidor_h15: _ServidorH15) -> None:
    servidor_h15.aplica = False
    indice = servidor_h15.nasce(_nome_da_midia())
    cabo = HapticaDoCabo(_Lacos())
    with structlog.testing.capture_logs() as diario:
        for _ in range(3):
            cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 0.5})
    assert servidor_h15.motores(indice) == [_NORMA, _NORMA]
    assert not cabo.leva_os_motores(_MARCA_H15)
    assert len(servidor_h15.escritas) == 3
    falhas = _linhas(diario, "haptica_do_cabo_portao_falhou")
    assert [(r["motivo"], r["uniq"]) for r in falhas] == [("fluxo_nao_confirmou", _DONO)]
    assert _linhas(diario, "haptica_do_cabo_portao") == []


def test_o_fluxo_que_ja_nasce_no_ganho_nao_se_reescreve(servidor_h15: _ServidorH15) -> None:
    servidor_h15.guardado[_nome_da_midia()] = [_NORMA, _NORMA, _bruto(2.0), _bruto(2.0)]
    servidor_h15.nasce(_nome_da_midia())
    cabo = HapticaDoCabo(_Lacos())
    with structlog.testing.capture_logs() as diario:
        cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 2.0})
        cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 2.0})
    assert servidor_h15.escritas == []
    assert cabo.leva_os_motores(_MARCA_H15)
    assert len(_linhas(diario, "haptica_do_cabo_portao")) == 1


def test_o_ganho_novo_chega_ao_fluxo_e_ao_proximo_laco(servidor_h15: _ServidorH15) -> None:
    lacos = _Lacos()
    indice = servidor_h15.nasce(_nome_da_midia())
    cabo = HapticaDoCabo(lacos)
    cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 2.0})
    cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 2.0})
    cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 0.5})
    assert servidor_h15.motores(indice) == [_bruto(0.5)] * 2
    cabo.soltar(_MARCA_H15)
    del servidor_h15.fluxos[indice]
    novo = servidor_h15.nasce(_nome_da_midia())
    assert servidor_h15.motores(novo) == [_bruto(0.5)] * 2


def test_o_laco_que_nao_nasce_diz_a_falha_uma_vez(servidor_h15: _ServidorH15) -> None:
    cabo = HapticaDoCabo(_Lacos())
    with structlog.testing.capture_logs() as diario:
        for _ in range(4):
            cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 1.0})
    falhas = _linhas(diario, "haptica_do_cabo_portao_falhou")
    assert [r["motivo"] for r in falhas] == ["sem_fluxo_do_laco"]


def test_quatro_no_cabo_cada_um_no_seu_ganho(servidor_h15: _ServidorH15) -> None:
    ganhos = {"APARELHOGHJKMN": 2.0, "APARELHOPQRSTU": 1.0, "APARELHOVWXYZG": 0.5,
              "APARELHOHJKMNP": 0.0}
    rotas = {marca: RotaDoCabo(captura=f"{611 + n}", destino=f"{603 + n}",
                               dono=f"aa:bb:cc:00:00:0{n + 1}")
             for n, marca in enumerate(ganhos)}
    nome = {m: f"{MARCA_DO_LACO_DO_CABO}{chave_do_aparelho(m)} output" for m in ganhos}
    servidor_h15.guardado[nome["APARELHOGHJKMN"]] = [_NORMA, _NORMA, 0, 0]
    servidor_h15.guardado[nome["APARELHOVWXYZG"]] = [_NORMA, _NORMA, _bruto(2.0), _bruto(2.0)]
    cabo = HapticaDoCabo(_Lacos())
    cabo.casar(rotas, ganhos)
    indice = {marca: servidor_h15.nasce(nome[marca]) for marca in ganhos}
    cabo.casar(rotas, ganhos)
    cabo.casar(rotas, ganhos)
    for marca, ganho in ganhos.items():
        assert servidor_h15.motores(indice[marca]) == [_bruto(ganho)] * 2
        assert cabo.leva_os_motores(marca) is (ganho > 0)
    escritas = len(servidor_h15.escritas)
    servidor_h15.restaura(indice["APARELHOVWXYZG"], [_NORMA, _NORMA, 0, 0])
    cabo.casar(rotas, ganhos)
    assert servidor_h15.motores(indice["APARELHOVWXYZG"]) == [_bruto(0.5)] * 2
    assert [e[2] for e in servidor_h15.escritas[escritas:]] == [str(indice["APARELHOVWXYZG"])]


class _LacoDeVerdade:
    def __init__(self, argv: list[str]) -> None:
        self.argv = argv
        self.vivo = True

    def poll(self) -> int | None:
        return None if self.vivo else 0

    def kill(self) -> None:
        self.vivo = False

    def wait(self, timeout: float | None = None) -> int:
        return 0


def test_a_haptica_do_cabo_volta_com_o_controle_no_serial_novo_e_o_laco_velho_cai(
    servidor_h15: _ServidorH15, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:

    nascidos: list[_LacoDeVerdade] = []

    class _Lancador:
        def lancar(self, argv: list[str]) -> _LacoDeVerdade:
            nascidos.append(_LacoDeVerdade(list(argv)))
            return nascidos[-1]

    monkeypatch.setattr(laco_de_audio, "_LANCADOR", _Lancador())
    monkeypatch.setattr(laco_de_audio.shutil, "which", lambda _n: "/usr/bin/pw-loopback")
    monkeypatch.setattr(laco_de_audio, "_FAMILIAS", [*laco_de_audio._FAMILIAS])
    (tmp_path / "proc").mkdir()
    lacos = laco_de_audio.Lacos("haptica-de-ensaio", raiz=tmp_path / "proc")
    marcas = ("APARELHOGHJKMN", "APARELHOPQRSTU", "APARELHOVWXYZG", "APARELHOHJKMNP")
    rotas = {m: RotaDoCabo(captura=f"{611 + n}", destino=f"{603 + n}",
                           dono=f"aa:bb:cc:00:00:0{n + 1}") for n, m in enumerate(marcas)}
    cabo = HapticaDoCabo(lacos)

    def captura_de(marca: str) -> list[str]:
        chave = f"hefesto-haptica-de-ensaio-{chave_do_aparelho(marca)}"
        return [p.argv[p.argv.index("--capture") + 1]
                for p in nascidos if p.vivo and chave in p.argv]

    cabo.casar(rotas)
    assert [captura_de(m) for m in marcas] == [["611"], ["612"], ["613"], ["614"]]
    primeiros = list(nascidos)

    sem_p2 = {m: r for m, r in rotas.items() if m != marcas[1]}
    cabo.casar(sem_p2)
    assert captura_de(marcas[1]) == []

    volta = {**sem_p2, marcas[1]: RotaDoCabo(captura="911", destino="603", dono=rotas[marcas[1]].dono),
             marcas[2]: RotaDoCabo(captura="913", destino="605", dono=rotas[marcas[2]].dono)}
    cabo.casar(volta)

    assert captura_de(marcas[1]) == ["911"]
    assert captura_de(marcas[2]) == ["913"]
    assert [captura_de(m) for m in (marcas[0], marcas[3])] == [["611"], ["614"]]
    assert [p.vivo for p in primeiros] == [True, False, False, True]
    assert all("node.dont-fallback = true node.linger = true" in p.argv[p.argv.index("--capture-props") + 1]
               for p in nascidos)
    cabo.parar()
    assert not any(p.vivo for p in nascidos)


_PCTS = (25, 50, 75, HAPTICA_PCT_MAX)


_AMOSTRA = 12000


def _via_do_cabo(fator: float) -> float:
    return float((hc.bruto_do_fator(float(hc.volume_dos_motores(fator))) / hc.VOLUME_NORMAL) ** 3)


def _via_do_radio(fator: float) -> float:
    saiu = haptica_bt.ConversorDeHaptica(ganho=fator)._para_int8(_AMOSTRA)
    saiu = saiu - 256 if saiu > haptica_bt._PICO_INT8 else saiu
    return (saiu / haptica_bt._PICO_INT8) / (_AMOSTRA / haptica_bt._PICO_INT16)


def _teto_dos_atuadores(fator: float) -> float:
    tocador = eh.TocadorDoRumble("prova", argv_de=lambda *_a: [], ganho_da_via=lambda _dono: fator)
    return float(tocador.tetos_da_mistura()[2])


@pytest.mark.parametrize("pct", _PCTS)
def test_a_via_aplica_o_mesmo_ganho_no_cabo_e_no_radio(pct: int) -> None:
    fator = fator_da_haptica(pct)
    assert _via_do_cabo(fator) == pytest.approx(fator, rel=0.01)
    assert _via_do_radio(fator) == pytest.approx(_via_do_cabo(fator), rel=0.03)


@pytest.mark.parametrize("pct", _PCTS)
def test_a_mistura_chega_ao_mesmo_nivel_nos_dois_e_nao_passa_do_fundo_de_escala(pct: int) -> None:
    fator = fator_da_haptica(pct)
    teto = _teto_dos_atuadores(fator)
    no_cabo, no_radio = teto * _via_do_cabo(fator), teto * _via_do_radio(fator)
    assert no_cabo == pytest.approx(no_radio, rel=0.03)
    assert no_cabo == pytest.approx(eh.TETO_DA_MISTURA * min(fator, 1.0), rel=0.01)


A_FORCA_POR_FREQUENCIA_ESPERA_O_MESMO_CONTROLE = "D-1912-A-FORCA-POR-FREQUENCIA-ESPERA-O-MESMO-CONTROLE"

_HZ_ONDE_O_AR_DIFERE = (135, 160, 210, 240)


def _o_radio_com_o_seno(fator: float, hz: int, amplitude: float) -> tuple[float, float]:
    taxa = haptica_bt.TAXA_DE_ENTRADA
    onda = np.round(amplitude * np.sin(2 * np.pi * hz * np.arange(taxa // 4) / taxa)).astype("<i2")
    quadros = np.zeros((onda.size, haptica_bt.CANAIS_DE_ENTRADA), dtype="<i2")
    quadros[:, list(haptica_bt.CANAIS_DOS_MOTORES)] = onda[:, None]
    blocos = haptica_bt.ConversorDeHaptica(ganho=fator).alimentar(quadros.tobytes())
    saiu = np.frombuffer(b"".join(blocos), dtype=np.int8).astype(float) / haptica_bt._PICO_INT8
    return float(np.sqrt(np.mean(saiu**2))), float(np.abs(saiu).max())


def test_cada_jogador_sai_no_mesmo_nivel_no_cabo_e_no_radio_em_toda_frequencia() -> None:
    for pct in _PCTS:
        fator = fator_da_haptica(pct)
        amplitude = _teto_dos_atuadores(fator) * (haptica_bt._PICO_INT16 - 1)
        pico_no_cabo = amplitude * _via_do_cabo(fator) / haptica_bt._PICO_INT16
        assert pico_no_cabo <= eh.TETO_DA_MISTURA + 0.01
        for hz in _HZ_ONDE_O_AR_DIFERE:
            eficaz, pico = _o_radio_com_o_seno(fator, hz, amplitude)
            db = 20 * math.log10(eficaz / (pico_no_cabo / math.sqrt(2)))
            assert abs(db) <= 3.0
            assert pico <= eh.TETO_DA_MISTURA + 1 / haptica_bt._PICO_INT8


A_TEXTURA_FRACA_DOBRA_SEM_CORTAR = "D-2710-A-HAPTICA-VAI-DE-0-A-100-COM-O-MESMO-FATOR"

_O_QUE_O_JOGO_ESCREVE_ATRAS = (0.67, 0.8, 0.9)


def _o_seno_do_jogo_nos_canais_de_tras(amplitude: float) -> bytes:
    taxa = haptica_bt.TAXA_DE_ENTRADA
    seno = np.sin(2 * np.pi * 160 * np.arange(taxa) / taxa)
    quadros = np.zeros((taxa, haptica_bt.CANAIS_DE_ENTRADA), dtype="<i2")
    quadros[:, list(haptica_bt.CANAIS_DOS_MOTORES)] = np.round(amplitude * 32767 * seno)[:, None]
    return quadros.tobytes()


def _maior_corrida_de_iguais(motor: np.ndarray) -> int:
    maior = corrida = 1
    for antes, agora in pairwise(motor.tolist()):
        corrida = corrida + 1 if antes == agora != 0 else 1
        maior = max(maior, corrida)
    return maior


@pytest.mark.parametrize("pct", _PCTS)
@pytest.mark.parametrize("amplitude", _O_QUE_O_JOGO_ESCREVE_ATRAS)
def test_o_que_o_jogo_escreve_atras_dobra_no_teto_e_nao_corta_pelo_radio(
    pct: int, amplitude: float
) -> None:
    pcm = _o_seno_do_jogo_nos_canais_de_tras(amplitude)
    jogadores = [haptica_bt.ConversorDeHaptica(ganho=fator_da_haptica(pct)) for _ in range(4)]
    saidas: list[list[bytes]] = [[] for _ in jogadores]
    pedaco = 1000 * haptica_bt.CANAIS_DE_ENTRADA * 2
    for inicio in range(0, len(pcm), pedaco):
        for conversor, saida in zip(jogadores, saidas, strict=True):
            saida.extend(conversor.alimentar(pcm[inicio:inicio + pedaco]))
    for saida in saidas:
        amostras = np.frombuffer(b"".join(saida), dtype=np.int8).astype(int)
        assert amostras.size == 5952
        no_teto = int(np.sum(np.abs(amostras) >= haptica_bt._PICO_INT8))
        assert no_teto == 0
        for motor in (amostras[0::2], amostras[1::2]):
            assert _maior_corrida_de_iguais(motor) <= 3
    assert len({b"".join(s) for s in saidas}) == 1


_PARA_INT8_DE_HOJE = {
    (12000, 1.0): 47, (12000, 1.5): 70, (12000, 2.0): 93, (24000, 1.0): 93,
    (-12000, 1.0): 209, (-12000, 1.5): 186, (-12000, 2.0): 163, (-24000, 1.0): 163,
}

_PARA_INT8_DOBRADO = {(24000, 1.5): 119, (24000, 2.0): 121, (-24000, 1.5): 137, (-24000, 2.0): 135}

O_GANHO_ATE_1_E_O_JOGO_COMO_MANDOU = "D-2112-A-VIBRACAO-DO-RADIO-DOBRA-SO-O-QUE-O-GANHO-PASSOU-DO-TETO"


def test_abaixo_do_teto_da_mistura_a_vibracao_do_radio_sai_igual_bit_a_bit() -> None:
    for (valor, fator), esperado in {**_PARA_INT8_DE_HOJE, **_PARA_INT8_DOBRADO}.items():
        assert haptica_bt.ConversorDeHaptica(ganho=fator)._para_int8(valor) == esperado
    joelho = eh.TETO_DA_MISTURA * 32767
    for fator in (0.5, 1.0, 1.5, 2.0):
        conversor = haptica_bt.ConversorDeHaptica(ganho=fator)
        for valor in range(-32768, 32768, 7):
            if fator <= 1 or abs(valor * fator) <= joelho - 1:
                assert conversor._para_int8(valor) == round(valor * fator * 127 / 32768) & 0xFF
    for fator in (1.5, 2.0):
        acima = [haptica_bt.ConversorDeHaptica(ganho=fator)._para_int8(v) for v in (15000, 20000, 24000, 32767)]
        assert acima == sorted(acima) and len(set(acima)) == 4 and max(acima) <= haptica_bt._PICO_INT8
        assert acima[-1] == haptica_bt._PICO_INT8


def _tocador_do_cabo(
    cabo: HapticaDoCabo, pedido: list[float], relogio: list[float]
) -> eh.TocadorDoRumble:
    return eh.TocadorDoRumble(
        "prova",
        argv_de=lambda *_a: [],
        relogio=lambda: relogio[0],
        ganho_da_via=lambda _dono: pedido[0],
        ganho_no_fluxo=lambda: cabo.ganho_no_fluxo(_MARCA_H15, HAPTICA_FATOR_MAX),
        versao=lambda: 0,
    )


def _nos_atuadores(tocador: eh.TocadorDoRumble, servidor_h15: _ServidorH15, indice: int) -> float:
    no_fluxo = float((servidor_h15.motores(indice)[0] / _NORMA) ** 3)
    return float(tocador.tetos_da_mistura()[2]) * no_fluxo


def test_ao_baixar_a_forca_o_teto_espera_o_laco_do_cabo(servidor_h15: _ServidorH15) -> None:
    indice = servidor_h15.nasce(_nome_da_midia())
    cabo = HapticaDoCabo(_Lacos())
    cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 2.0})
    pedido, relogio = [2.0], [10.0]
    tocador = _tocador_do_cabo(cabo, pedido, relogio)
    assert _nos_atuadores(tocador, servidor_h15, indice) == pytest.approx(eh.TETO_DA_MISTURA, rel=0.01)
    pedido[0] = 0.5
    relogio[0] += 2 * eh.LEITURA_DO_GANHO_S
    assert _nos_atuadores(tocador, servidor_h15, indice) <= eh.TETO_DA_MISTURA * 1.01
    cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 0.5})
    assert servidor_h15.motores(indice) == [_bruto(0.5)] * 2
    assert float(tocador.tetos_da_mistura()[2]) == pytest.approx(eh.TETO_DA_MISTURA)


def test_o_laco_sem_volume_confirmado_conta_como_o_maior_ganho(servidor_h15: _ServidorH15) -> None:
    cabo = HapticaDoCabo(_Lacos())
    assert cabo.ganho_no_fluxo(_MARCA_H15, HAPTICA_FATOR_MAX) is None
    cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 0.5})
    assert cabo.ganho_no_fluxo(_MARCA_H15, HAPTICA_FATOR_MAX) == HAPTICA_FATOR_MAX
    tocador = _tocador_do_cabo(cabo, [0.5], [10.0])
    assert float(tocador.tetos_da_mistura()[2]) == pytest.approx(
        eh.TETO_DA_MISTURA / HAPTICA_FATOR_MAX
    )
    servidor_h15.nasce(_nome_da_midia())
    cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 0.5})
    assert cabo.ganho_no_fluxo(_MARCA_H15, HAPTICA_FATOR_MAX) == 0.5
    assert float(tocador.tetos_da_mistura()[2]) == pytest.approx(eh.TETO_DA_MISTURA)
    cabo.soltar(_MARCA_H15)
    assert cabo.ganho_no_fluxo(_MARCA_H15, HAPTICA_FATOR_MAX) is None


class _VibraNoCabo:
    def __init__(self, mesa: _CabosDeMentira, marca: str, pedido: float, leitura: int) -> None:
        self.mesa, self.marca, self.pedido, self.leitura = mesa, marca, pedido, leitura
        self.agora, self.pico, self.fase = 10.0, 0.0, 0
        self.antes = (0, 0)
        self.no_caminho: list[np.ndarray] = []
        self.indice = mesa.servidor.nasce(f"{MARCA_DO_LACO_DO_CABO}{chave_do_aparelho(marca)} output")
        self.cano = os.pipe()
        mesa.canos.extend(self.cano)
        fcntl.fcntl(self.cano[1], fcntl.F_SETPIPE_SZ, eh.CANO_DO_TOCADOR)
        self.tocador = eh.TocadorDoRumble(
            marca, argv_de=lambda *_a: [], relogio=lambda: self.agora,
            ganho_da_via=lambda _dono: self.pedido, versao=lambda: 0, ao_mudar=mesa.volta,
            ganho_no_fluxo=lambda: mesa.cabo.ganho_no_fluxo(marca, HAPTICA_FATOR_MAX),
        )
        self.tocador._caminho.abrir(self.cano[1])

    @property
    def aplicado(self) -> float:
        return round(float((self.mesa.servidor.motores(self.indice)[0] / _NORMA) ** 3), 2)

    def recebe(self, dados: bytes) -> str:
        quadros = np.frombuffer(dados, dtype="<f4").reshape(-1, 4)[:, 2]
        self.no_caminho.append(quadros)
        cabem = eh.CANO_DO_TOCADOR // 16 + 4 * self.leitura
        while sum(map(len, self.no_caminho)) > cabem:
            self.agora += self.leitura / eh.TAXA_DO_ENDPOINT
            tudo = np.concatenate(self.no_caminho)
            self.no_caminho = [tudo[self.leitura:]]
            self.pico = max(self.pico, float(np.abs(tudo[:self.leitura]).max()) * self.aplicado)
        return ""

    def pede(self, pedido: float) -> None:
        self.pedido = pedido
        self.agora += eh.LEITURA_DO_GANHO_S
        self.mesa.volta()

    def vibra(self, blocos: int) -> None:
        for _ in range(blocos):
            bloco = self.tocador.proximo_bloco((255, 255), self.antes, self.fase)
            assert self.tocador._escrever(self.cano[1], bloco) == ""
            self.antes = (255, 255)
            self.fase = (self.fase + eh.QUADROS_POR_BLOCO) % eh.QUADROS_DO_CICLO


class _CabosDeMentira:
    def __init__(self, servidor: _ServidorH15, monkeypatch: pytest.MonkeyPatch) -> None:
        self.servidor, self.cabo = servidor, HapticaDoCabo(_Lacos())
        self.sub = af_h15.AltoFalanteSubsystem()
        self.controles: dict[str, _VibraNoCabo] = {}
        self.voltas = 0
        self.canos: list[int] = []
        monkeypatch.setattr(self.sub, "_cabo", self.cabo)
        monkeypatch.setattr(
            self.sub, "_ganhos_das_rotas", lambda rotas: {m: self.controles[m].pedido for m in rotas})
        monkeypatch.setattr(eh, "escrever_o_bloco", lambda fd, dados, *_a, **_k: next(
            c for c in self.controles.values() if c.cano[1] == fd).recebe(dados))

    def entra(self, marca: str, pedido: float, leitura: int = 1024) -> _VibraNoCabo:
        controle = self.controles[marca] = _VibraNoCabo(self, marca, pedido, leitura)
        self.sub._tocadores = MappingProxyType({m: c.tocador for m, c in self.controles.items()})
        self.volta()
        controle.vibra(40)
        return controle

    def sai(self, marca: str) -> None:
        del self.servidor.fluxos[self.controles.pop(marca).indice]
        self.sub._tocadores = MappingProxyType({m: c.tocador for m, c in self.controles.items()})
        self.volta()

    def volta(self) -> None:
        self.voltas += 1
        self.sub._casar_as_rotas({
            m: RotaDoCabo(captura=f"c{m}", destino=f"d{m}", dono=m) for m in self.controles})


@pytest.fixture
def cabos(
    servidor_h15: _ServidorH15, monkeypatch: pytest.MonkeyPatch
) -> Iterator[_CabosDeMentira]:
    mesa = _CabosDeMentira(servidor_h15, monkeypatch)
    yield mesa
    for fd in mesa.canos:
        os.close(fd)


@pytest.mark.parametrize("leitura", [256, 1024, 2048])
@pytest.mark.parametrize("pedidos", [
    [(2.0, 40)], [(1.26, 40), (2.0, 40)], [(1.26, 1), (2.0, 1), (0.5, 40)], [(2.0, 3), (0.5, 40)],
    [(2.0, 40), (0.5, 1), (2.0, 40)],
])
def test_ao_subir_a_forca_a_via_espera_sair_o_que_estava_no_caminho(
    pedidos: list[tuple[float, int]], leitura: int, cabos: _CabosDeMentira
) -> None:
    controle = cabos.entra(_MARCA_H15, 0.5, leitura)
    assert controle.aplicado == 0.5
    for pedido, blocos in pedidos:
        controle.pede(pedido)
        controle.vibra(blocos)
    assert controle.aplicado == pedidos[-1][0]
    assert controle.pico <= eh.TETO_DA_MISTURA * 1.01
    voltas = cabos.voltas
    controle.vibra(40)
    assert cabos.voltas == voltas


def test_cada_controle_no_cabo_sobe_na_sua_ordem(cabos: _CabosDeMentira) -> None:
    quatro = [cabos.entra(m, 0.5) for m in ("APARELHOGHJKMN", "APARELHOPQRSTU", "APARELHOVWXYZG",
                                            "APARELHOHJKMNP")]
    for controle in quatro:
        controle.pede(2.0)
    quatro[1].vibra(40)
    assert [c.aplicado for c in quatro] == [1.0, 2.0, 1.0, 1.0]
    for controle in quatro:
        controle.vibra(40)
    assert [c.aplicado for c in quatro] == [2.0] * 4
    assert max(c.pico for c in quatro) <= eh.TETO_DA_MISTURA * 1.01


def test_o_controle_que_sai_no_meio_da_espera_nao_deixa_volume_preso(cabos: _CabosDeMentira) -> None:
    cabos.entra(_MARCA_H15, 0.5).pede(2.0)
    cabos.sai(_MARCA_H15)
    assert cabos.cabo.ganho_no_fluxo(_MARCA_H15, HAPTICA_FATOR_MAX) is None
    volta = cabos.entra(_MARCA_H15, 0.5)
    assert volta.aplicado == 0.5
    assert float(volta.tocador.tetos_da_mistura()[2]) == pytest.approx(eh.TETO_DA_MISTURA)
    volta.pede(2.0)
    volta.tocador._caminho.fechar()
    volta.tocador._dizer_que_a_via_sobe()
    assert volta.aplicado == 2.0


def test_o_tocador_que_cai_no_meio_da_espera_solta_a_via() -> None:
    caiu = threading.Event()
    tocador = _tocador_h5(ao_mudar=lambda: None if tocador.vivo else caiu.set())
    try:
        tocador.levar(200, 200, sink="s", dono=_P1)
        prazo = time.monotonic() + 5.0
        while not tocador.vivo and time.monotonic() < prazo:
            time.sleep(0.005)
        assert tocador.ate_onde_a_via_sobe(2.0) == 1.0
        tocador.calar()
        assert caiu.wait(5.0)
        assert tocador.ate_onde_a_via_sobe(2.0) >= 2.0
    finally:
        tocador.parar()


def _forca(pct: int) -> dict[str, ControllerOverrides]:
    return {_DONO: ControllerOverrides(rumble=ControllerRumbleOverride(haptica=pct))}


def test_a_forca_nova_chega_na_hora_ao_tocador_e_acorda_a_volta() -> None:
    dono = GanhoDaHaptica()
    acordadas: list[int] = []
    desfazer = dono.avisar(lambda: acordadas.append(dono.versao))
    dono.ler_do_perfil(_forca(25))
    dono.ler_do_perfil(_forca(25))
    assert acordadas == [1]
    tocador = eh.TocadorDoRumble(
        "prova",
        argv_de=lambda *_a: [],
        relogio=lambda: 10.0,
        ganho_da_via=lambda _dono: dono.fator(_DONO),
        versao=lambda: dono.versao,
    )
    assert float(tocador.tetos_da_mistura()[2]) == pytest.approx(eh.TETO_DA_MISTURA)
    dono.ler_do_perfil(_forca(HAPTICA_PCT_MAX))
    assert acordadas == [1, 2]
    assert (float(tocador.tetos_da_mistura()[2]) == pytest.approx(
        eh.TETO_DA_MISTURA / HAPTICA_FATOR_MAX
    ))
    desfazer()
    dono.ler_do_perfil(_forca(75))
    assert acordadas == [1, 2]


def test_o_ganho_da_vibracao_do_jogo_nunca_passa_do_teto_do_aparelho() -> None:
    from hefesto_dualsense4unix.daemon import ganho_da_haptica as gh

    agora = [100.0]
    dono = GanhoDaHaptica()
    dono._relogio = lambda: agora[0]
    dono.ler_do_perfil(_forca(HAPTICA_PCT_MAX))
    acordadas: list[int] = []
    dono.avisar(lambda: acordadas.append(dono.versao))
    gravador = _GravadorDoFluxo()
    escuta = eh.EscutaDosMotores(
        lambda indice: [str(indice)], lambda _argv: gravador, lambda _proc, **_k: None,
        ao_pico=lambda _marca, pico: dono.ver_o_pico(_DONO, pico),
    )
    escuta.casar({"m": frozenset({7})})
    gravador.blocos.put(_bloco(motores=3000))
    gravador.blocos.put(_bloco(motores=3000))
    assert _esperar_que(lambda: escuta.tocou("m") and gravador.blocos.empty())
    assert dono.fator(_DONO) == pytest.approx(HAPTICA_FATOR_MAX) and not acordadas
    for motores in (20000, 32000):
        gravador.blocos.put(_bloco(motores=motores))
        pico = motores / 32768
        assert _esperar_que(lambda p=pico: p * dono.fator(_DONO) <= gh.TETO_DO_APARELHO or
                            dono.fator(_DONO) == 1.0)
    assert dono.fator(_DONO) == 1.0 and len(acordadas) == 2
    gravador.blocos.put(_bloco(motores=3000))
    assert _esperar_que(gravador.blocos.empty) and dono.fator(_DONO) == 1.0
    agora[0] += gh.SEGURA_O_PICO_S + 1
    assert dono.fator(_DONO) == pytest.approx(HAPTICA_FATOR_MAX)
    gravador.blocos.put(b"")
    escuta.parar()


def test_no_produto_o_tocador_conta_com_o_laco_e_a_forca_nova_acorda_a_volta(
    servidor_h15: _ServidorH15, monkeypatch: pytest.MonkeyPatch
) -> None:
    dono = GanhoDaHaptica()
    monkeypatch.setattr(af_h15, "GANHO", dono)
    sub = af_h15.AltoFalanteSubsystem()
    sub._cabo = HapticaDoCabo(_Lacos())
    sub._cabo.casar({_MARCA_H15: _ROTA}, {_MARCA_H15: 0.5})
    tocador = sub._tocador_do_aparelho(_MARCA_H15)
    try:
        assert (float(tocador.tetos_da_mistura()[2]) == pytest.approx(
            eh.TETO_DA_MISTURA / HAPTICA_FATOR_MAX
        ))
    finally:
        sub._parar_o_tocador(_MARCA_H15)
    sub._ouvir_o_ganho()
    sub._ouvir_o_ganho()
    sub._volta_pedida = False
    sub._acordar.clear()
    dono.ler_do_perfil(_forca(25))
    assert sub._volta_pedida and sub._acordar.is_set()
    assert len(dono._avisados) == 1


@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_o_motor_so_sai_dos_bytes_quando_o_som_da_vibracao_ja_teve_tempo_de_chegar(
    monkeypatch: pytest.MonkeyPatch, transporte: str
) -> None:
    agora = [100.0]
    ditos: list[tuple[str, bool]] = []
    reaplicados: list[tuple[bool, bool]] = []
    tocam = {"no"}
    sub = af_h15.AltoFalanteSubsystem()
    monkeypatch.setattr(af_h15.time, "monotonic", lambda: agora[0])
    monkeypatch.setattr(afb, "sinks_que_tocam", lambda nomes: set(nomes) & tocam)
    monkeypatch.setattr(ganho_da_haptica.GANHO, "pct", lambda _u: 80)
    sub._backend = SimpleNamespace(set_haptica_de_audio_for=lambda u, sim: ditos.append((u, sim)))
    if transporte == "cabo":
        sub._cabo = SimpleNamespace(
            aparelhos=lambda: {_MARCA_H15: _ROTA}, leva_os_motores=lambda _m: True)
    else:
        sub._pontes[_DONO] = SimpleNamespace(esta_de_pe=lambda: True, a_haptica_saiu=lambda: True)
        sub._leva_da_ponte = MappingProxyType({_DONO: True})
        sub._endpoint_da_ponte = MappingProxyType({_DONO: "no"})
    sub._aparelho_de = MappingProxyType({_DONO: _MARCA_H15})
    sub._endpoints[_MARCA_H15] = SimpleNamespace(module_id=1, nome="no", marca=_MARCA_H15)
    tocador = SimpleNamespace(vivo=True, dono=_DONO, nivel=(9, 9), o_som_falhou_em=50.0)
    sub._tocadores = MappingProxyType({_MARCA_H15: tocador})

    def reaplicar() -> None:
        reaplicados.append((sub.a_vibracao_vai_pelo_audio_em(_DONO), sub._a_haptica_leva(_DONO)))
        sub._anotar_o_rumble_vivo(_DONO, reaplicar, vivo=True)

    def passada() -> None:
        sub._dizer_a_haptica_aos_controles([SimpleNamespace(uniq=_DONO)])
        sub._conferir_o_rumble()
        sub._fim_da_volta = agora[0]

    passada()
    assert ditos == [(_DONO, True)] and not sub._na_passagem
    tocam.clear()
    passada()
    assert ditos[1:] == [(_DONO, False)]
    sub._anotar_o_rumble_vivo(_DONO, reaplicar, vivo=True)
    tocam.add("no")
    passada()
    assert len(ditos) == 2 and all(r == (True, False) for r in reaplicados)
    assert transporte == "radio" or reaplicados
    chega = agora[0] + af_h15.PASSAGEM_DOS_BYTES_PARA_O_SOM_S
    assert sub._proximo_prazo(None) == pytest.approx(chega)
    agora[0] = tocador.o_som_falhou_em = chega - 0.05
    passada()
    assert len(ditos) == 2
    agora[0] = chega
    passada()
    assert len(ditos) == 2
    agora[0] += af_h15.PASSAGEM_DOS_BYTES_PARA_O_SOM_S - 0.05
    passada()
    assert ditos[2:] == [(_DONO, True)] and reaplicados[-1] == (True, True)
    passada()
    assert not sub._na_passagem and len(ditos) == 3
    monkeypatch.setattr(afb, "sinks_que_tocam", lambda _nomes: None)
    sub._na_passagem = MappingProxyType({_DONO: agora[0]})
    passada()
    assert not sub._na_passagem


def test_fora_da_faixa_o_no_do_cabo_fica_calado() -> None:
    assert hc.volume_dos_motores(-3) == "0.0000"
    assert hc.bruto_do_fator(0) == 0


QUATRO_H16 = ("aa:bb:cc:00:00:41", "aa:bb:cc:00:00:42", "02:fe:00:00:00:43", "02:fe:00:00:00:44")


_QUADROS = 40


_APERTO = range(8, 28)


class Gravador:
    def __init__(self, primary_uniq: str | None = None) -> None:
        self.primary_uniq = primary_uniq
        self.escritas: list[tuple[str, str]] = []

    def __getattr__(self, nome: str) -> Any:
        if nome.startswith("_"):
            raise AttributeError(nome)

        def escrever(uniq: str, *_a: Any, **_k: Any) -> bool:
            self.escritas.append((nome, uniq))
            return True

        return escrever


class MesaH16:
    def __init__(self, backend: str, jogo: bool) -> None:
        self.controller = Gravador(QUATRO_H16[0])
        self.alto_falante = Gravador()
        self.alto_falante.rota_do_padrao = lambda _uniq: "motor"
        self.gatilhos = {u: SimpleNamespace(l2_raw=0, r2_raw=0) for u in QUATRO_H16}
        pads = {u: SimpleNamespace(backend=backend, game_open=False, visto_ha_s={})
                for u in QUATRO_H16}
        jogadores = {
            u: SimpleNamespace(
                reader=SimpleNamespace(snapshot=lambda u=u: self.gatilhos[u]),
                vpad=pads[u], motion_reader=None)
            for u in QUATRO_H16[1:]
        }
        self.daemon = SimpleNamespace(
            controller=self.controller,
            _last_state=self.gatilhos[QUATRO_H16[0]],
            _gamepad_device=pads[QUATRO_H16[0]],
            _motion_reader=None,
            _coop_manager=SimpleNamespace(_players=jogadores),
            store=SimpleNamespace(active_profile="Souls"),
            display_authority="game" if jogo else "unknown",
            _alto_falante_subsystem=self.alto_falante,
        )
        self.motor = tv.TatoVivo(tv.atuadores_de_producao(self.daemon))
        self.daemon._tato_vivo = self.motor
        self.passo = tv.Passo(self.daemon, self.motor)
        self.agora = 0.0

    def apertar_o_r2(self, *quem: str) -> set[str]:
        for quadro in range(_QUADROS):
            for uniq in quem:
                self.gatilhos[uniq].r2_raw = 255 if quadro in _APERTO else 0
            self.passo(self.agora)
            self.agora += tv.INTERVALO_S
        return {uniq for canal, uniq in self.controller.escritas + self.alto_falante.escritas
                if not canal.startswith("resolved_")}

    def com_motor(self) -> set[str]:
        return {uniq for canal, uniq in self.controller.escritas if canal == "set_rumble_for"}


@pytest.fixture
def _perfil_souls(monkeypatch: pytest.MonkeyPatch) -> None:
    receita = tv.receita_do_estilo(POR_CHAVE["souls"])
    macs = [norm_mac(u) or u for u in QUATRO_H16]
    monkeypatch.setattr(tv, "receita_ativa", lambda _d: receita)
    monkeypatch.setattr(tv, "estilo_ativo", lambda _d: "souls")
    monkeypatch.setattr(tv, "escolhas_ativas",
                        lambda _d: dict.fromkeys(macs, formas_de_haptica.ECO))
    monkeypatch.setattr(tv, "escolhas_de_imersao_ativas", lambda _d: dict.fromkeys(macs, "ressoar"))


_MODOS = pytest.mark.parametrize("backend", ["uinput", "uhid"], ids=["xbox", "dualsense"])


_QUEM = pytest.mark.parametrize("quem", range(4), ids=["p1", "p2", "p3", "p4"])


@pytest.mark.usefixtures("_perfil_souls")
@_MODOS
@_QUEM
def test_com_jogo_o_r2_de_um_vibra_so_ele(backend: str, quem: int) -> None:
    mesa = MesaH16(backend, jogo=True)
    escritos = mesa.apertar_o_r2(QUATRO_H16[quem])
    assert mesa.com_motor() == {QUATRO_H16[quem]}
    assert escritos == {QUATRO_H16[quem]}


@pytest.mark.usefixtures("_perfil_souls")
@_MODOS
@_QUEM
def test_sem_jogo_o_r2_de_um_nao_toca_os_outros(backend: str, quem: int) -> None:
    mesa = MesaH16(backend, jogo=False)
    assert mesa.apertar_o_r2(QUATRO_H16[quem]) <= {QUATRO_H16[quem]}


@pytest.mark.usefixtures("_perfil_souls")
@_MODOS
def test_dois_apertos_ao_mesmo_tempo_vibram_so_os_dois(backend: str) -> None:
    mesa = MesaH16(backend, jogo=True)
    apertados = {QUATRO_H16[1], QUATRO_H16[3]}
    assert mesa.apertar_o_r2(*apertados) == apertados
    assert mesa.com_motor() == apertados


@pytest.mark.usefixtures("_perfil_souls")
def test_o_gatilho_de_cada_controle_se_le_do_leitor_dele() -> None:
    mesa = MesaH16("uinput", jogo=True)
    mesa.gatilhos[QUATRO_H16[2]].r2_raw = 200
    lidos = {c.uniq: c.r2 for c in tv.controles_do_daemon(mesa.daemon)}
    assert lidos == {QUATRO_H16[0]: 0, QUATRO_H16[1]: 0, QUATRO_H16[2]: 200, QUATRO_H16[3]: 0}


class _MesaDoModo(MesaH16):
    def __init__(self, monkeypatch: pytest.MonkeyPatch, backend: str = "uinput",
                 rota: str = "motor", quantos: int = 4) -> None:
        super().__init__(backend, jogo=True)
        self.quem = QUATRO_H16[:quantos]
        self.alto_falante.rota_do_padrao = lambda _uniq: rota
        for uniq in QUATRO_H16[quantos:]:
            del self.daemon._coop_manager._players[uniq]
        monkeypatch.setattr(tv, "_VISTA_LIDA", None)
        monkeypatch.setattr(tv, "_TOCA_SOZINHO_DITO", {})
        monkeypatch.setattr(tv, "receita_ativa", lambda _d: tv.receita_do_perfil(tv._VISTA_LIDA[1]))
        self.mp = monkeypatch

    def no_modo(self, modo: str | None, estilo: str | None = None, **escolha: str) -> set[str]:
        self.mp.setattr(tv, "_VISTA_LIDA", ("Souls", {
            "estilo": estilo, "rumble": {"modo": modo},
            "controllers": {u: {"rumble": escolha} for u in self.quem}}))
        self.passo.reler_no_proximo_tique()
        self.controller.escritas.clear()
        self.alto_falante.escritas.clear()
        return self.apertar_o_r2(*self.quem)


@_MODOS
@pytest.mark.parametrize("rota", ["motor", "audio"])
@pytest.mark.parametrize("quantos", [1, 4])
@pytest.mark.parametrize("escolha", [{"efeito_imersao": "tranco"}, {"efeito_haptico": "grao"}])
def test_no_automatico_a_escolha_gravada_nao_toca_e_no_personalizado_volta(
    monkeypatch: pytest.MonkeyPatch, backend: str, rota: str, quantos: int, escolha: dict[str, str],
) -> None:
    mesa = _MesaDoModo(monkeypatch, backend, rota, quantos)
    for modo, toca in (("personalizado", True), ("automatico", False), (None, True)):
        assert mesa.no_modo(modo, **escolha) == (set(mesa.quem) if toca else set()), modo
        assert bool(mesa.motor.escolhas) is (toca and "efeito_haptico" in escolha)


def test_no_automatico_com_estilo_vale_o_do_estilo_e_nao_a_escolha_gravada(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def toca(modo: str, **escolha: str) -> list[tuple[str, str]]:
        mesa = _MesaDoModo(monkeypatch)
        mesa.no_modo(modo, "souls", **escolha)
        return mesa.controller.escritas + mesa.alto_falante.escritas

    gravada = {"efeito_imersao": "tranco", "efeito_haptico": "sem_efeito"}
    assert toca("automatico", **gravada) == toca("automatico") != toca("personalizado", **gravada)


def test_o_motor_de_epoca_so_inventa_vibracao_fora_do_automatico() -> None:
    vista: Any = {"controllers": {QUATRO_H16[3]: {"rumble": {"efeito_haptico": "motor_de_epoca"}}}}
    for modo, vale in (("automatico", False), ("personalizado", True), ("extensao:x", True)):
        vista["rumble"] = {"modo": modo}
        assert tv.receita_do_perfil(vista).motor_de_epoca_escolhido is vale
        assert bool(tv.escolhas_do_perfil(vista)) is vale
    assert tv.escolhas_do_perfil(vista, frozenset({"x"})) == {}


@_MODOS
@pytest.mark.parametrize("rota", ["motor", "audio"])
@pytest.mark.parametrize("quantos", [1, 4])
@pytest.mark.parametrize("efeito", [{"efeito_imersao": "tranco"}, {"efeito_haptico": "grao"}])
def test_o_efeito_guardado_no_computador_so_toca_no_jogo_em_que_foi_escolhido(
    monkeypatch: pytest.MonkeyPatch, backend: str, rota: str, quantos: int, efeito: dict[str, str],
) -> None:
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import perfil_que_vale
    from hefesto_dualsense4unix.utils.maquina import ComputadorDeclarado

    mesa = _MesaDoModo(monkeypatch, backend, rota, quantos)
    guardado = {u.replace(":", ""): {"rumble": efeito} for u in mesa.quem}
    computador = ComputadorDeclarado.model_validate({"controles": guardado})
    for modo in (None, "personalizado"):
        for no_jogo in (False, True):
            jogo = Profile.model_validate({
                "name": "Souls", "match": {"type": "manual"},
                "rumble": {"modo": modo} if modo else {},
                "controllers": guardado if no_jogo else None})
            monkeypatch.setattr(tv, "_VISTA_LIDA", ("Souls", perfil_que_vale(jogo, computador)))
            mesa.passo.reler_no_proximo_tique()
            mesa.controller.escritas.clear()
            mesa.alto_falante.escritas.clear()
            tocou = mesa.apertar_o_r2(*mesa.quem)
            assert tocou == (set(mesa.quem) if no_jogo else set()), (modo, no_jogo)


def test_o_diario_diz_uma_vez_por_mudanca_o_que_toca_sozinho_e_por_que(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _MesaDoModo(monkeypatch, quantos=1)
    with capture_logs() as linhas:
        for modo in ("automatico", "personalizado", "personalizado", "automatico"):
            mesa.no_modo(modo, efeito_imersao="tranco")
    assert [(d["motores"], d["porque"]) for d in linhas
            if d["event"] == "tato_vivo_toca_sozinho"] == [("tranco", "escolha"), (None, "nada")]


NUMERO_DO_JOGADOR = {u: i + 1 for i, u in enumerate(UNIQS)}


TAXA_H17 = 48_000


JANELA = 960


MEIA = 11585


class _RelogioH17:
    def __init__(self) -> None:
        self.agora = 1000.0

    def monotonic(self) -> float:
        return self.agora

    def avancar(self, segundos: float) -> None:
        self.agora += segundos

    def __call__(self) -> float:
        return self.agora


class _Escuta:
    def __init__(self, bus: EventBus, topico: str) -> None:
        self.fila = bus.subscribe(topico)

    def tudo(self) -> list[Any]:
        saida: list[Any] = []
        while not self.fila.empty():
            saida.append(self.fila.get_nowait())
        return saida


@pytest.fixture
def relogio_h17(monkeypatch: pytest.MonkeyPatch) -> _RelogioH17:
    r = _RelogioH17()
    monkeypatch.setattr(gj, "time", SimpleNamespace(monotonic=r.monotonic))
    monkeypatch.setattr(eh_h17, "time", SimpleNamespace(monotonic=r.monotonic))
    return r


@pytest.fixture
def mesa_h17(tmp_path: Path, relogio_h17: _RelogioH17) -> _MesaH17:
    m = _MesaH17(tmp_path)
    m.daemon.bus = EventBus()
    m.daemon.appid_em_cena = None
    m.daemon.identity_registry = SimpleNamespace(
        numero_da_lampada=lambda uniq, assign=True: NUMERO_DO_JOGADOR.get(uniq)
    )
    return m


def _mascara(*zonas: int) -> bytes:
    m = sum(1 << z for z in zonas)
    return bytes([m & 0xFF, m >> 8])


def _resistencia(zona: int, forca: int) -> bytes:
    empacotado = (forca - 1) << (3 * zona)
    return bytes([0x21]) + _mascara(zona) + empacotado.to_bytes(4, "little") + bytes(4)


def _arma(inicio: int, fim: int, forca: int) -> bytes:
    return bytes([0x25]) + _mascara(inicio, fim) + bytes([forca - 1]) + bytes(7)


def _arco(zona: int, forca: int, encaixe: int) -> bytes:
    return bytes([0x22]) + _mascara(zona) + bytes([(forca - 1) | ((encaixe - 1) << 3)]) + bytes(7)


def _galope(zona: int, pes: int, frequencia: int) -> bytes:
    return bytes([0x23]) + _mascara(zona) + bytes([pes, frequencia]) + bytes(6)


def _vibracao(zona: int, amplitude: int, frequencia: int) -> bytes:
    empacotado = (amplitude - 1) << (3 * zona)
    return (
        bytes([0x26]) + _mascara(zona) + empacotado.to_bytes(4, "little") + bytes(2)
        + bytes([frequencia, 0])
    )


def _metralhadora(zona: int, amp_a: int, amp_b: int) -> bytes:
    return bytes([0x27]) + _mascara(zona) + bytes([amp_a | (amp_b << 3)]) + bytes(7)


DESLIGADO = bytes(11)


assert all(len(b) == 11 for b in (
    _resistencia(3, 6), _arma(2, 5, 4), _arco(1, 4, 2), _galope(4, 3, 5),
    _vibracao(1, 8, 20), _metralhadora(2, 2, 5),
))


def _eventos(mesa_h17: _MesaH17) -> _Escuta:
    return _Escuta(mesa_h17.daemon.bus, EventTopic.JOGO_GATILHO)


@pytest.mark.parametrize(
    ("bloco", "esperado"),
    [
        (_resistencia(3, 6), ("resistencia", 0.75, 0.3333)),
        (_arma(2, 5, 4), ("arma", 0.5, 0.2222)),
        (_arco(1, 4, 2), ("arco", 0.5, 0.1111)),
        (_galope(4, 3, 5), ("galope", 1.0, 0.4444)),
        (_vibracao(1, 8, 20), ("vibracao", 1.0, 0.1111)),
        (_metralhadora(2, 2, 5), ("metralhadora", 0.75, 0.2222)),
        (DESLIGADO, ("desligado", 0.0, 0.0)),
        (bytes([0x05]) + bytes(10), ("desligado", 0.0, 0.0)),
        (bytes([0x21]) + bytes(10), ("desligado", 0.0, 0.0)),
        (bytes([0x01, 0, 0, 40]) + bytes(7), ("outro", 1.0, 0.0)),
        (b"\x21\x01", ("desligado", 0.0, 0.0)),
    ],
    ids=[
        "resistencia",
        "arma", "arco", "galope", "vibracao", "metralhadora",
        "off-0", "off-5", "mascara-vazia", "legado", "curto",
    ],
)
def test_o_bloco_vira_modo_forca_e_posicao(
    bloco: bytes, esperado: tuple[str, float, float]
) -> None:
    assert gj.decodificar_o_bloco(bloco) == esperado


def test_cada_jogador_publica_o_gatilho_dele(mesa_h17: _MesaH17) -> None:
    escuta = _eventos(mesa_h17)

    for i, uniq in enumerate(UNIQS):
        gp.apply_game_trigger(
            mesa_h17.daemon, "left" if i % 2 == 0 else "right", _resistencia(i + 1, 5),
            target_uniq=uniq,
        )

    eventos = escuta.tudo()
    assert [e["uniq"] for e in eventos] == list(UNIQS)
    assert [e["jogador"] for e in eventos] == [1, 2, 3, 4]
    assert [e["lado"] for e in eventos] == ["esquerdo", "direito", "esquerdo", "direito"]
    assert {e["modo"] for e in eventos} == {"resistencia"}
    assert [e["forca"] for e in eventos] == [0.625] * 4
    assert [e["posicao"] for e in eventos] == [round((i + 1) / 9, 4) for i in range(4)]
    assert all(isinstance(e["t"], float) for e in eventos)


def test_o_gatilho_do_jogo_sai_mesmo_quando_a_replica_ao_fisico_e_descartada(
    mesa_h17: _MesaH17,
) -> None:
    mesa_h17.daemon.controller = SimpleNamespace()
    escuta = _eventos(mesa_h17)

    gp.apply_game_trigger(mesa_h17.daemon, "left", _arma(2, 5, 4), target_uniq=UNIQS[2])

    eventos = escuta.tudo()
    assert len(eventos) == 1 and eventos[0]["modo"] == "arma" and eventos[0]["jogador"] == 3


def test_o_mesmo_bloco_reescrito_nao_vira_evento_novo(mesa_h17: _MesaH17, relogio_h17: _RelogioH17) -> None:
    escuta = _eventos(mesa_h17)
    bloco = _resistencia(3, 6)

    for _ in range(5):
        gp.apply_game_trigger(mesa_h17.daemon, "left", bloco, target_uniq=UNIQS[0])
        relogio_h17.avancar(0.05)
    gp.apply_game_trigger(mesa_h17.daemon, "left", _resistencia(3, 7), target_uniq=UNIQS[0])
    gp.apply_game_trigger(mesa_h17.daemon, "right", bloco, target_uniq=UNIQS[0])

    eventos = escuta.tudo()
    assert [(e["lado"], e["forca"]) for e in eventos] == [
        ("esquerdo", 0.75), ("esquerdo", 0.875), ("direito", 0.75),
    ]


def test_o_gatilho_que_nunca_ligou_nao_diz_desligado(mesa_h17: _MesaH17) -> None:
    escuta = _eventos(mesa_h17)

    gp.apply_game_trigger(mesa_h17.daemon, "left", DESLIGADO, target_uniq=UNIQS[0])

    assert escuta.tudo() == []


def test_o_teto_do_gatilho_segura_a_rajada(mesa_h17: _MesaH17, relogio_h17: _RelogioH17) -> None:
    escuta = _eventos(mesa_h17)

    for forca in range(1, 9):
        gp.apply_game_trigger(mesa_h17.daemon, "left", _resistencia(3, forca), target_uniq=UNIQS[0])
        relogio_h17.avancar(0.001)
    assert len(escuta.tudo()) == 1

    relogio_h17.avancar(0.02)
    gj.bater_o_gatilho(mesa_h17.daemon)
    depois = escuta.tudo()
    assert [e["forca"] for e in depois] == [1.0]


def test_o_fim_da_sessao_desliga_so_o_controle_dele(mesa_h17: _MesaH17) -> None:
    for uniq in UNIQS[:2]:
        gp.apply_game_trigger(mesa_h17.daemon, "left", _arma(2, 5, 4), target_uniq=uniq)
        gp.apply_game_trigger(mesa_h17.daemon, "right", _arma(2, 5, 4), target_uniq=uniq)
    escuta = _eventos(mesa_h17)

    gp.end_game_output_session(mesa_h17.daemon, target_uniq=UNIQS[1])

    eventos = escuta.tudo()
    assert sorted((e["uniq"], e["lado"], e["modo"]) for e in eventos) == [
        (UNIQS[1], "direito", "desligado"), (UNIQS[1], "esquerdo", "desligado"),
    ]
    gp.end_game_output_session(mesa_h17.daemon, target_uniq=UNIQS[1])
    assert escuta.tudo() == []


def test_o_zero_que_o_teto_atrasou_chega_no_fim_da_sessao(
    mesa_h17: _MesaH17, relogio_h17: _RelogioH17
) -> None:
    gp.apply_game_trigger(mesa_h17.daemon, "left", _arma(2, 5, 4), target_uniq=UNIQS[0])
    gp.apply_game_trigger(mesa_h17.daemon, "left", DESLIGADO, target_uniq=UNIQS[0])
    escuta = _eventos(mesa_h17)

    gp.end_game_output_session(mesa_h17.daemon, target_uniq=UNIQS[0])

    assert [e["modo"] for e in escuta.tudo()] == ["desligado"]


def _tique(daemon: Any) -> None:
    gp._bater_os_eventos_do_jogo(daemon)


def _pcm_de(canais_ligados: tuple[int, ...], nivel: int, quadros: int, lado: int = 0) -> bytes:
    quadro = [nivel if c in canais_ligados else 0 for c in range(4)]
    return struct.pack("<4h", *quadro) * quadros


def test_o_jogo_que_fecha_zera_o_gatilho_e_o_envelope(mesa_h17: _MesaH17, relogio_h17: _RelogioH17) -> None:
    mesa_h17.daemon.appid_em_cena = 9900570
    _tique(mesa_h17.daemon)
    gp.apply_game_trigger(mesa_h17.daemon, "left", _arma(2, 5, 4), target_uniq=UNIQS[0])
    fonte = eh_h17.espiar_a_haptica(
        mesa_h17.daemon, UNIQS[1], lambda _n: _pcm_de((2, 3), MEIA, JANELA), taxa=TAXA_H17
    )
    fonte(0)
    gatilhos, hapticas = _eventos(mesa_h17), _Escuta(mesa_h17.daemon.bus, EventTopic.JOGO_HAPTICA)
    relogio_h17.avancar(0.1)

    mesa_h17.daemon.appid_em_cena = None
    _tique(mesa_h17.daemon)

    assert [(e["uniq"], e["modo"]) for e in gatilhos.tudo()] == [(UNIQS[0], "desligado")]
    assert [(e["uniq"], e["intensidade"]) for e in hapticas.tudo()] == [(UNIQS[1], [0.0, 0.0])]
    _tique(mesa_h17.daemon)
    assert gatilhos.tudo() == [] and hapticas.tudo() == []


def _envelope_h17(relogio_h17: _RelogioH17) -> tuple[eh_h17.EnvelopeDaHaptica, list[tuple[eh_h17.Nivel, float]]]:
    saiu: list[tuple[eh_h17.Nivel, float]] = []
    return (
        eh_h17.EnvelopeDaHaptica(lambda n, t: saiu.append((n, t)), taxa=TAXA_H17, relogio=relogio_h17),
        saiu,
    )


def test_o_envelope_le_os_canais_3_e_4_e_nao_os_1_e_2(relogio_h17: _RelogioH17) -> None:
    env, saiu = _envelope_h17(relogio_h17)

    env.alimentar(_pcm_de((0, 1), 30000, JANELA * 3))
    assert saiu == []

    env.alimentar(_pcm_de((2, 3), MEIA, JANELA * 3))
    assert saiu and saiu[0][0] == (0.5, 0.5)


def test_o_envelope_de_um_motor_so_acende_o_lado_dele(relogio_h17: _RelogioH17) -> None:
    env, saiu = _envelope_h17(relogio_h17)

    env.alimentar(_pcm_de((2,), MEIA, JANELA))
    relogio_h17.avancar(0.1)
    env.alimentar(_pcm_de((3,), MEIA, JANELA))

    assert [n for n, _ in saiu] == [(0.5, 0.0), (0.0, 0.5)]


def test_o_envelope_vai_de_zero_a_um(relogio_h17: _RelogioH17) -> None:
    env, saiu = _envelope_h17(relogio_h17)

    env.alimentar(_pcm_de((2, 3), 32767, JANELA))

    assert saiu[0][0] == (1.0, 1.0)


def test_o_ruido_abaixo_do_passo_nao_vira_evento(relogio_h17: _RelogioH17) -> None:
    env, saiu = _envelope_h17(relogio_h17)

    for ruido in (MEIA, MEIA + 40, MEIA - 40, MEIA + 20):
        env.alimentar(_pcm_de((2, 3), ruido, JANELA))
        relogio_h17.avancar(0.02)

    assert len(saiu) == 1


def test_o_teto_do_envelope_segura_a_rajada(relogio_h17: _RelogioH17) -> None:
    env, saiu = _envelope_h17(relogio_h17)

    for i in range(100):
        env.alimentar(_pcm_de((2, 3), MEIA if i % 2 == 0 else 3000, JANELA))
        relogio_h17.avancar(0.005)

    assert len(saiu) <= 26
    relogio_h17.avancar(0.05)
    env.bater()
    ultimo = round(3000 * 2 ** 0.5 / 32768 / 0.02) * 0.02
    assert saiu[-1][0][0] == pytest.approx(ultimo, abs=1e-3)


def test_a_batida_repete_a_cada_250_ms_enquanto_nao_e_zero(relogio_h17: _RelogioH17) -> None:
    env, saiu = _envelope_h17(relogio_h17)

    for _ in range(100):
        env.alimentar(_pcm_de((2, 3), MEIA, JANELA))
        relogio_h17.avancar(0.01)
        env.alimentar(_pcm_de((2, 3), MEIA, JANELA))
        relogio_h17.avancar(0.01)
        env.bater()

    assert 4 <= len(saiu) <= 9
    assert {n for n, _ in saiu} == {(0.5, 0.5)}


def test_a_fonte_que_seca_manda_o_zero(relogio_h17: _RelogioH17) -> None:
    env, saiu = _envelope_h17(relogio_h17)
    env.alimentar(_pcm_de((2, 3), MEIA, JANELA))
    assert saiu[-1][0] == (0.5, 0.5)

    relogio_h17.avancar(0.3)
    env.bater()
    assert saiu[-1][0] == (0.5, 0.5)

    relogio_h17.avancar(0.4)
    env.bater()
    assert saiu[-1][0] == (0.0, 0.0)
    total = len(saiu)
    relogio_h17.avancar(1.0)
    env.bater()
    assert len(saiu) == total


def test_o_silencio_do_jogo_manda_o_zero_na_hora(relogio_h17: _RelogioH17) -> None:
    env, saiu = _envelope_h17(relogio_h17)
    env.alimentar(_pcm_de((2, 3), MEIA, JANELA))
    relogio_h17.avancar(0.05)

    env.alimentar(_pcm_de((2, 3), 0, JANELA))

    assert [n for n, _ in saiu] == [(0.5, 0.5), (0.0, 0.0)]


def test_o_pcm_quebrado_no_meio_do_quadro_nao_perde_o_alinhamento(relogio_h17: _RelogioH17) -> None:
    env, saiu = _envelope_h17(relogio_h17)
    pcm = _pcm_de((2, 3), MEIA, JANELA)

    env.alimentar(pcm[:7])
    env.alimentar(pcm[7:])

    assert [n for n, _ in saiu] == [(0.5, 0.5)]


def test_um_envelope_por_controle_com_o_jogador_dele(mesa_h17: _MesaH17, relogio_h17: _RelogioH17) -> None:
    escuta = _Escuta(mesa_h17.daemon.bus, EventTopic.JOGO_HAPTICA)
    def _fonte_de(nivel: int) -> Any:
        return lambda _n: _pcm_de((2, 3), nivel, JANELA)

    fontes = {
        uniq: eh_h17.espiar_a_haptica(mesa_h17.daemon, uniq, _fonte_de(nivel), taxa=TAXA_H17)
        for uniq, nivel in zip(UNIQS, (MEIA, MEIA // 2, MEIA // 4, 0), strict=True)
    }

    for fonte in fontes.values():
        assert fonte(0)

    eventos = escuta.tudo()
    esperados = [(u, i + 1) for i, u in enumerate(UNIQS[:3])]
    assert [(e["uniq"], e["jogador"]) for e in eventos] == esperados
    assert [e["intensidade"][0] for e in eventos] == [0.5, 0.24, 0.12]
    assert all(isinstance(e["t"], float) for e in eventos)


def test_o_fim_da_sessao_zera_o_envelope_dele(mesa_h17: _MesaH17, relogio_h17: _RelogioH17) -> None:
    fonte = eh_h17.espiar_a_haptica(
        mesa_h17.daemon, UNIQS[0], lambda _n: _pcm_de((2, 3), MEIA, JANELA), taxa=TAXA_H17
    )
    fonte(0)
    escuta = _Escuta(mesa_h17.daemon.bus, EventTopic.JOGO_HAPTICA)

    gp.end_game_output_session(mesa_h17.daemon, target_uniq=UNIQS[0])

    assert [e["intensidade"] for e in escuta.tudo()] == [[0.0, 0.0]]


@pytest.fixture
def ensaio_h17(monkeypatch: pytest.MonkeyPatch, mesa_h17: _MesaH17) -> Any:
    from hefesto_dualsense4unix.integrations import hidraw_broker_client as broker
    from tests.unit.porta_de_mentira import todo_pad_tem_porta

    _PonteDeMentira.criadas = []
    _EndpointDeMentira.criados = []
    _EndpointDeMentira.quedas = []
    pedidos: list[dict[str, Any]] = []
    pcm = _pcm_de((2, 3), MEIA, JANELA)

    def _fonte(id_do_no: str, **kw: Any) -> tuple[Any, Any, str]:
        pedidos.append({"no": id_do_no, **kw})
        entregues = iter([pcm, pcm])
        return (lambda _n: next(entregues, b"")), f"gravador:{id_do_no}", ""

    monkeypatch.setattr(afb, "fonte_do_monitor_do_no", _fonte)
    monkeypatch.setattr(afb, "PonteDeSomPorRadio", _PonteDeMentira)
    monkeypatch.setattr(ep, "EndpointDeHaptica", _EndpointDeMentira)
    todo_pad_tem_porta(monkeypatch)
    monkeypatch.setattr(broker, "abrir_hidraw", lambda no, **_: type("N", (), {"fd": 7})())
    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_donos_dos_fluxos", lambda self: frozenset())
    monkeypatch.setattr(mod.AltoFalanteSubsystem, "_ha_jogo_aberto", lambda self: False)

    class _Ger:
        def reconciliar(self, *_a: Any, **_k: Any) -> None:
            return None

        def dormir(self, _s: float) -> bool:
            return False

        def parar(self) -> None:
            return None

    controles = [_ControleH17(UNIQS[0], "/dev/hidraw1", "bluetooth")]
    sub = mod.AltoFalanteSubsystem(
        daemon=mesa_h17.daemon, gerenciador=_Ger(), fonte_de_controles=lambda: list(controles)
    )
    tocando = _tocando(monkeypatch)
    return SimpleNamespace(sub=sub, controles=controles, pedidos=pedidos, tocando=tocando)


def _tocando(monkeypatch: pytest.MonkeyPatch) -> dict[str, bool]:
    tocando: dict[str, bool] = {}
    monkeypatch.setattr(afb, "sink_esta_tocando", lambda nome, *a, **k: tocando.get(nome, False))
    return tocando


def test_a_ponte_do_radio_diz_o_envelope_da_fonte_que_o_usuario_le(
    ensaio_h17: Any, mesa_h17: _MesaH17, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.daemon.ganho_da_haptica import GANHO

    monkeypatch.setattr(GANHO, "fator", lambda uniq: 0.6 if uniq == UNIQS[0] else 1.0)
    escuta = _Escuta(mesa_h17.daemon.bus, EventTopic.JOGO_HAPTICA)
    ensaio_h17.tocando[f"endpoint::{UNIQS[0]}"] = True

    ensaio_h17.sub._casar_as_pontes(ensaio_h17.controles)
    ponte = _PonteDeMentira.criadas[-1]
    assert ponte.fonte_de_haptica is not None
    assert escuta.tudo() == []

    assert ponte.fonte_de_haptica(1024)

    eventos = escuta.tudo()
    assert [(e["uniq"], e["jogador"], e["intensidade"]) for e in eventos] == [
        (UNIQS[0], 1, [0.3, 0.3])
    ]
    monitores = [p for p in ensaio_h17.pedidos if p.get("canais") == 4]
    assert len(monitores) == 1


def test_o_ouvido_do_cabo_diz_o_envelope_sem_segundo_gravador(
    ensaio_h17: Any, mesa_h17: _MesaH17
) -> None:
    escuta = _Escuta(mesa_h17.daemon.bus, EventTopic.JOGO_HAPTICA)

    ensaio_h17.sub._casar_os_ouvidos_das_placas({UNIQS[0]: "alsa_output.placa-de-mentira"})
    ouvido = ensaio_h17.sub._ouvidos_das_placas[UNIQS[0]]
    ouvido._fio.join(timeout=3)

    assert isinstance(ouvido, afb.OuvidoDaPlaca)
    assert [e["intensidade"] for e in escuta.tudo()] == [[0.5, 0.5], [0.0, 0.0]]
    assert len(ensaio_h17.pedidos) == 1
    assert ensaio_h17.pedidos[0]["no"] == "alsa_output.placa-de-mentira"
    ouvido.descer()


def test_com_assinante_a_volta_do_cabo_publica_o_jogo_haptica(
    ensaio_h17: Any, mesa_h17: _MesaH17, monkeypatch: pytest.MonkeyPatch
) -> None:
    placa = "alsa_output.placa-de-mentira"
    monkeypatch.setattr(afb, "sink_do_controle", lambda *_a, **_k: placa)
    escuta = _Escuta(mesa_h17.daemon.bus, EventTopic.JOGO_HAPTICA)

    ensaio_h17.sub._casar_o_cabo([_ControleH17(UNIQS[0], "/dev/hidraw1", "usb")], [placa])
    ouvido = ensaio_h17.sub._ouvidos_das_placas[UNIQS[0]]
    ouvido._fio.join(timeout=3)

    assert [e["intensidade"] for e in escuta.tudo()] == [[0.5, 0.5], [0.0, 0.0]]
    ouvido.descer()


def test_o_ouvido_dublado_entra_como_veio() -> None:
    class _Dubla:
        def __init__(self, *, placa: str, uniq: str) -> None:
            self.placa, self.uniq = placa, uniq

    ouvido = eh_h17.ouvido_da_placa(_Dubla, "placa", "u", SimpleNamespace())

    assert type(ouvido) is _Dubla


def test_as_permissoes_novas_existem_e_cada_uma_entrega_o_seu() -> None:
    assert permissao_valida("ler:jogo.gatilho") and permissao_valida("ler:jogo.haptica")
    assert TOPICOS_DE_LEITURA["jogo.gatilho"] == (EventTopic.JOGO_GATILHO,)
    assert TOPICOS_DE_LEITURA["jogo.haptica"] == (EventTopic.JOGO_HAPTICA,)


def test_os_tres_nomes_sem_fonte_ficam_reservados_e_sem_permissao() -> None:
    esperados = frozenset({"jogo.momento", "sistema.app_abriu", "sistema.hora"})
    assert esperados == TOPICOS_RESERVADOS
    dos_eventos = {v for v in vars(EventTopic).values() if isinstance(v, str)}
    for nome in TOPICOS_RESERVADOS:
        assert nome not in TOPICOS_DE_LEITURA
        assert not permissao_valida(f"ler:{nome}")
        assert nome not in dos_eventos


class _Cliente:
    def __init__(self, caminho: Path) -> None:
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.connect(str(caminho))
        self.arquivo = self.sock.makefile("rb")
        self.proximo = 0

    def pedir(self, metodo: str, params: dict[str, Any]) -> dict[str, Any]:
        self.proximo += 1
        linha = {"jsonrpc": "2.0", "id": self.proximo, "method": metodo, "params": params}
        self.sock.sendall(json.dumps(linha).encode() + b"\n")
        while True:
            resposta: dict[str, Any] = json.loads(self.arquivo.readline())
            if resposta.get("id") == self.proximo:
                return resposta

    def evento(self) -> dict[str, Any]:
        recebido: dict[str, Any] = json.loads(self.arquivo.readline())
        return recebido

    def fechar(self) -> None:
        self.arquivo.close()
        self.sock.close()


def test_a_modificacao_so_recebe_o_que_a_permissao_do_usuario_deixa() -> None:
    async def corrida() -> None:
        with tempfile.TemporaryDirectory(prefix="gh") as pasta:
            curto = Path(pasta)
            bus = EventBus()

            async def escritor(_m: str, _p: dict[str, Any]) -> Any:
                return {"status": "ok"}

            porta = Porta(
                curto / "mods.sock", bus, escritor=escritor,
                o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: UNIQS[0],
                apelidos=ApelidosQueLembram(),
            )
            await porta.iniciar()
            porta.registrar("so-gatilho", "ficha", os.getpid(), ["ler:jogo.gatilho"])
            porta.registrar("so-haptica", "ficha", os.getpid(), ["ler:jogo.haptica"])
            sem = _Cliente(curto / "mods.sock")
            com = _Cliente(curto / "mods.sock")
            try:
                await asyncio.to_thread(sem.pedir, "mod.ola", {"ficha": "so-gatilho"})
                await asyncio.to_thread(com.pedir, "mod.ola", {"ficha": "so-haptica"})
                recusa = await asyncio.to_thread(
                    sem.pedir, "eventos.assinar", {"topicos": ["jogo.haptica"]})
                assert recusa["error"]["code"] == CODE_SEM_PERMISSAO
                assert recusa["error"]["message"] == "falta a permissão ler:jogo.haptica"
                reservado = await asyncio.to_thread(
                    sem.pedir, "eventos.assinar", {"topicos": ["jogo.momento"]})
                assert "error" in reservado
                ok = await asyncio.to_thread(
                    sem.pedir, "eventos.assinar", {"topicos": ["jogo.gatilho"]})
                assert ok["result"] == {"assinados": ["jogo.gatilho"]}
                ok2 = await asyncio.to_thread(
                    com.pedir, "eventos.assinar", {"topicos": ["jogo.haptica"]})
                assert ok2["result"] == {"assinados": ["jogo.haptica"]}

                bus.publish(EventTopic.JOGO_HAPTICA, {
                    "uniq": UNIQS[2], "jogador": 3, "intensidade": [0.5, 0.25], "t": 1.0})
                bus.publish(EventTopic.JOGO_GATILHO, {
                    "uniq": UNIQS[1], "jogador": 2, "lado": "direito", "modo": "arma",
                    "forca": 0.5, "posicao": 0.2, "t": 2.0})
                haptica = de_volta(await asyncio.wait_for(asyncio.to_thread(com.evento), 3))
                gatilho = de_volta(await asyncio.wait_for(asyncio.to_thread(sem.evento), 3))
            finally:
                sem.fechar()
                com.fechar()
                await porta.parar()
            assert haptica["params"]["nome"] == EventTopic.JOGO_HAPTICA
            assert haptica["params"]["dados"]["intensidade"] == [0.5, 0.25]
            assert haptica["params"]["uniq"] == UNIQS[2]
            assert gatilho["params"]["nome"] == EventTopic.JOGO_GATILHO
            assert gatilho["params"]["dados"]["modo"] == "arma"
            assert gatilho["params"]["uniq"] == UNIQS[1]

    asyncio.run(corrida())


def test_a_tabela_do_gatilho_nasce_uma_so_com_dois_controles_juntos(mesa_h17: _MesaH17) -> None:
    barreira = threading.Barrier(2)

    def _um(uniq: str) -> None:
        barreira.wait()
        gp.apply_game_trigger(mesa_h17.daemon, "left", _arma(2, 5, 4), target_uniq=uniq)

    fios = [threading.Thread(target=_um, args=(u,)) for u in UNIQS[:2]]
    escuta = _eventos(mesa_h17)
    for f in fios:
        f.start()
    for f in fios:
        f.join()

    assert sorted(e["uniq"] for e in escuta.tudo()) == sorted(UNIQS[:2])


def test_no_radio_o_envelope_leva_o_ganho_e_o_portao_que_o_controle_leva(
    mesa_h17: _MesaH17, relogio_h17: _RelogioH17
) -> None:
    escuta = _Escuta(mesa_h17.daemon.bus, EventTopic.JOGO_HAPTICA)
    estado = {"ganho": 0.6, "vai": True}
    fonte = eh_h17.espiar_a_haptica(
        mesa_h17.daemon, UNIQS[0], lambda _n: _pcm_de((2, 3), MEIA, JANELA), taxa=TAXA_H17,
        ganho=lambda: estado["ganho"], vai=lambda: estado["vai"],
    )

    fonte(0)
    assert [e["intensidade"] for e in escuta.tudo()] == [[0.3, 0.3]]

    estado["vai"] = False
    relogio_h17.avancar(0.05)
    fonte(0)
    assert [e["intensidade"] for e in escuta.tudo()] == [[0.0, 0.0]]


def test_a_ponte_do_radio_passa_o_ganho_e_o_portao_do_usuario_a_espia(
    ensaio_h17: Any, mesa_h17: _MesaH17, monkeypatch: pytest.MonkeyPatch
) -> None:
    escuta = _Escuta(mesa_h17.daemon.bus, EventTopic.JOGO_HAPTICA)
    ensaio_h17.tocando[f"endpoint::{UNIQS[0]}"] = True
    ensaio_h17.sub._casar_as_pontes(ensaio_h17.controles)
    ponte = _PonteDeMentira.criadas[-1]
    monkeypatch.setattr(
        ensaio_h17.sub, "_leva_da_ponte", {**dict(ensaio_h17.sub._leva_da_ponte), UNIQS[0]: False}
    )

    ponte.fonte_de_haptica(1024)

    assert [e["intensidade"] for e in escuta.tudo()] == []


def test_a_fonte_que_seca_zera_sem_esperar_o_tique(mesa_h17: _MesaH17, relogio_h17: _RelogioH17) -> None:
    escuta = _Escuta(mesa_h17.daemon.bus, EventTopic.JOGO_HAPTICA)
    entregues = iter([_pcm_de((2, 3), MEIA, JANELA)])
    fonte = eh_h17.espiar_a_haptica(mesa_h17.daemon, UNIQS[2], lambda _n: next(entregues, b""), taxa=TAXA_H17)

    assert fonte(0)
    relogio_h17.avancar(0.001)
    assert fonte(0) == b""

    assert [e["intensidade"] for e in escuta.tudo()] == [[0.5, 0.5], [0.0, 0.0]]


def test_o_gatilho_que_volta_ao_dito_descarta_o_atrasado(
    mesa_h17: _MesaH17, relogio_h17: _RelogioH17
) -> None:
    escuta = _eventos(mesa_h17)
    a, b = _resistencia(3, 6), _resistencia(3, 2)

    gp.apply_game_trigger(mesa_h17.daemon, "left", a, target_uniq=UNIQS[3])
    relogio_h17.avancar(0.005)
    gp.apply_game_trigger(mesa_h17.daemon, "left", b, target_uniq=UNIQS[3])
    relogio_h17.avancar(0.005)
    gp.apply_game_trigger(mesa_h17.daemon, "left", a, target_uniq=UNIQS[3])
    relogio_h17.avancar(0.05)
    gj.bater_o_gatilho(mesa_h17.daemon)

    assert [e["forca"] for e in escuta.tudo()] == [0.75]


QUATRO_H18 = (P1, "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")


_ACAO = "acao"


class _OuvidoH18:
    def __init__(self) -> None:
        self.estalos: list[tj.Transiente] = []
        self.ouvindo = True

    def comecar(self) -> None:
        return None

    def tirar(self) -> list[tj.Transiente]:
        estalos, self.estalos = self.estalos, []
        return estalos


class _PadXbox:
    def __init__(self) -> None:
        self.backend = "uinput"
        self.visto_ha_s: dict[str, float] = {}
        self.game_open = True
        self.ff_last_sent = (0, 0)
        self.ff_nao_nulo_count = 0


class _Leitor:
    def __init__(self) -> None:
        self.foto = SimpleNamespace(l2_raw=0, r2_raw=0, buttons_pressed=frozenset(),
                                    lx=128, ly=128, rx=128, ry=128)

    def snapshot(self) -> Any:
        return self.foto


class _AltoFalanteH18:
    def __init__(self) -> None:
        self.toques: list[tuple[str, str, str]] = []
        self.corpos: list[tuple[str, float]] = []
        self.haptica_do_jogo: set[str] = set()

    def o_jogo_manda_a_haptica(self, uniq: str) -> bool:
        return uniq in self.haptica_do_jogo

    def tocar_o_toque(
        self, uniq: str, energia: float, lado: str, duracao_ms: int,
        forma: str = formas.TOQUE,
    ) -> bool:
        self.toques.append((uniq, lado, forma))
        return True

    def tocar_o_corpo(
        self, uniq: str, amostras: Any, lado: str = "centro", *, fonte: str = ""
    ) -> bool:
        self.corpos.append((uniq, max((abs(x) for x in amostras), default=0.0)))
        return True


class _MesaH18:
    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, estilo: str, jogadores: tuple[str, ...] = (P1,),
    ) -> None:
        receita = tv.receita_do_estilo(POR_CHAVE[estilo])
        monkeypatch.setattr(tv, "receita_ativa", lambda _d: receita)
        monkeypatch.setattr(tv, "estilo_ativo", lambda _d: estilo)
        monkeypatch.setattr(tv, "_controle_na_economia", lambda _u: False)
        monkeypatch.setattr(
            tv, "escolhas_ativas",
            lambda _d: {u.replace(":", ""): "do_estilo" for u in jogadores})
        self.pads = {uniq: _PadXbox() for uniq in jogadores}
        self.leitores = {uniq: _Leitor() for uniq in jogadores[1:]}
        self.alto_falante = _AltoFalanteH18()
        self.primeiro = SimpleNamespace(l2_raw=0, r2_raw=0, buttons_pressed=frozenset(),
                                        raw_lx=128, raw_ly=128, raw_rx=128, raw_ry=128)
        self.daemon = SimpleNamespace(
            controller=SimpleNamespace(primary_uniq=jogadores[0]),
            _last_state=self.primeiro,
            _gamepad_device=self.pads[jogadores[0]],
            _coop_manager=SimpleNamespace(_players={
                uniq: SimpleNamespace(vpad=self.pads[uniq], reader=leitor)
                for uniq, leitor in self.leitores.items()}),
            _alto_falante_subsystem=self.alto_falante,
            display_authority="game",
        )
        self.motor = tv.TatoVivo(tv.atuadores_de_producao(self.daemon))
        self.motor.haptica_do_jogo = tv.haptica_do_jogo_do(self.daemon)
        self.daemon._tato_vivo = self.motor
        self.ouvido = _OuvidoH18()
        self.motor.ouvido = self.ouvido
        self.passo = tv.Passo(self.daemon, self.motor)
        self.agora = 0.0
        self._lado = 1
        self.passo(self.agora)

    def mexer(self) -> None:
        self._lado = -self._lado
        x = 128 + 60 * self._lado
        self.primeiro.raw_lx = x
        for leitor in self.leitores.values():
            leitor.foto.lx = x

    def gatilho(self, uniq: str, valor: int) -> None:
        if uniq == self.daemon.controller.primary_uniq:
            self.primeiro.r2_raw = valor
        else:
            self.leitores[uniq].foto.r2_raw = valor

    def tique(self, segundos: float = tv.INTERVALO_S) -> None:
        self.agora += segundos
        self.passo(self.agora)

    def jogar(self, segundos: float, mao: bool = True) -> None:
        for _ in range(int(segundos)):
            if mao:
                self.mexer()
            self.tique(1.0)

    def estalo(self, lado: str = "direito") -> None:
        self.ouvido.estalos.append(tj.Transiente(self.agora, lado, 0.8))

    def grave(self) -> None:
        n = round(0.04 * formas.TAXA)
        quadros = b"".join(
            struct.pack("<hh", v, v) for v in (
                round(20000 * math.sin(2 * math.pi * 60 * i / formas.TAXA)) for i in range(n)))
        self.passo.alimentar_o_corpo(quadros)


def test_vinte_segundos_sem_rumble_e_a_mao_viva_o_estalo_vira_toque_na_forma_do_estilo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _MesaH18(monkeypatch, _ACAO)
    mesa.jogar(5)
    mesa.estalo()
    mesa.tique()
    assert mesa.alto_falante.toques == []
    mesa.jogar(16)
    mesa.estalo("esquerdo")
    mesa.tique()
    assert mesa.alto_falante.toques == [(P1, "esquerdo", formas.IMPACTO)]
    assert P1 in mesa.motor.acordados_pelo_som


def test_com_a_mao_parada_o_estalo_nao_toca(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _MesaH18(monkeypatch, _ACAO)
    mesa.jogar(25, mao=False)
    mesa.estalo()
    mesa.tique()
    assert mesa.alto_falante.toques == []


def test_um_rumble_no_meio_cala_a_fonte_no_mesmo_tique_e_o_toque_e_o_do_rumble(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _MesaH18(monkeypatch, _ACAO)
    mesa.jogar(21)
    mesa.grave()
    mesa.tique()
    assert mesa.alto_falante.corpos
    corpos = len(mesa.alto_falante.corpos)
    tv.anotar_o_rumble(mesa.daemon, P1, 0, 200, mesa.agora)
    mesa.estalo("direito")
    mesa.grave()
    mesa.tique()
    assert mesa.alto_falante.toques == [(P1, "esquerdo", formas.IMPACTO)]
    assert len(mesa.alto_falante.corpos) == corpos
    assert P1 not in mesa.motor.acordados_pelo_som


def test_o_rumble_que_o_pad_conta_entre_dois_tiques_tambem_a_faz_ceder(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _MesaH18(monkeypatch, _ACAO)
    mesa.jogar(21)
    mesa.pads[P1].ff_nao_nulo_count += 1
    mesa.estalo()
    mesa.tique()
    assert mesa.alto_falante.toques == []
    mesa.jogar(19)
    mesa.estalo()
    mesa.tique()
    assert mesa.alto_falante.toques == []
    mesa.jogar(2)
    mesa.estalo()
    mesa.tique()
    assert mesa.alto_falante.toques == [(P1, "direito", formas.IMPACTO)]


def test_nos_quatro_controles_o_rumble_de_um_so_cala_a_fonte_dele(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _MesaH18(monkeypatch, _ACAO, QUATRO_H18)
    mesa.jogar(21)
    assert mesa.motor.acordados_pelo_som == frozenset(QUATRO_H18)
    tv.anotar_o_rumble(mesa.daemon, QUATRO_H18[1], 0, 180, mesa.agora)
    for uniq in QUATRO_H18[:2]:
        mesa.gatilho(uniq, 255)
    mesa.tique()
    mesa.estalo()
    mesa.tique()
    tocados = [t for t in mesa.alto_falante.toques if t[1] == "direito"]
    assert tocados == [(QUATRO_H18[0], "direito", formas.IMPACTO)]
    assert mesa.motor.acordados_pelo_som == frozenset(QUATRO_H18) - {QUATRO_H18[1]}


def test_no_retro_o_mesmo_estalo_nao_toca_nada(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _MesaH18(monkeypatch, "retro")
    mesa.jogar(21)
    mesa.grave()
    mesa.estalo()
    mesa.tique()
    assert mesa.alto_falante.toques == []
    assert mesa.alto_falante.corpos == []
    assert mesa.motor.acordados_pelo_som == frozenset()


@pytest.mark.parametrize("estilo", ["retro", "point_and_click", "visual_novel", "maratona",
                                    "corrida", "simulacao"])
def test_a_receita_do_estilo_diz_quem_liga_a_fonte(estilo: str) -> None:
    assert not tv.receita_do_estilo(POR_CHAVE[estilo]).som_quando_o_jogo_cala
    acao = tv.receita_do_estilo(POR_CHAVE[_ACAO])
    assert acao.som_quando_o_jogo_cala and tv.pede_o_ouvido(acao)
    assert tv.Receita(som_quando_o_jogo_cala=True).ligada
    assert tv.Receita.de({"som_quando_o_jogo_cala": True}).som_quando_o_jogo_cala


@pytest.mark.parametrize(("estilo", "veste"), [
    ("terror", True), (_ACAO, True), ("souls", True), ("aventura", True),
    ("luta", False), ("esportes", False), ("fps", False), ("plataforma", False),
])
def test_o_grave_vira_corpo_discreto_so_nos_estilos_de_golpe_que_vestem_o_corpo(
    monkeypatch: pytest.MonkeyPatch, estilo: str, veste: bool,
) -> None:
    mesa = _MesaH18(monkeypatch, estilo)
    mesa.jogar(21)
    mesa.grave()
    mesa.tique()
    assert bool(mesa.alto_falante.corpos) is veste


def test_o_corpo_discreto_e_a_metade_do_som_no_corpo(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _MesaH18(monkeypatch, "terror")
    mesa.jogar(21)
    mesa.grave()
    mesa.tique()
    inteiro = _MesaH18(monkeypatch, "corrida")
    inteiro.grave()
    inteiro.tique()
    (_, discreto), = mesa.alto_falante.corpos
    (_, cheio), = inteiro.alto_falante.corpos
    assert cheio > 0.05
    assert discreto == pytest.approx(cheio * tv.FORCA_DO_CORPO_DISCRETO, rel=1e-3)


def _pcm_h18(segundos: float, nivel_de: Any) -> bytes:
    n = round(segundos * tj.TAXA)
    amostras = array("h")
    for i in range(n):
        v = round(32767 * nivel_de(i / tj.TAXA) * math.sin(2 * math.pi * 220 * i / tj.TAXA))
        amostras.extend((v, v))
    return amostras.tobytes()


def _estalos_do_pcm(pcm: bytes, inicio: float) -> list[tj.Transiente]:
    detector = tj.DetectorDeTransiente()
    achados: list[tj.Transiente] = []
    passo = tj.BYTES_POR_JANELA * 4
    for k in range(0, len(pcm), passo):
        achados.extend(detector.ouvir(pcm[k:k + passo], inicio + (k + passo) / (tj.TAXA * 4)))
    return achados


def test_a_musica_de_energia_constante_nao_vira_toque() -> None:
    assert _estalos_do_pcm(_pcm_h18(3.0, lambda t: 0.5), 0.0) == []


def test_a_batida_rapida_da_musica_o_fundo_aprende_e_o_teto_segura(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    batida = _estalos_do_pcm(_pcm_h18(2.0, lambda t: 0.6 if (t % 0.05) < 0.008 else 0.01), 0.0)
    assert 0 < len(batida) <= 6
    assert max(e.instante for e in batida) < 0.5
    mesa = _MesaH18(monkeypatch, _ACAO)
    mesa.jogar(21)
    inicio = mesa.agora
    for k in range(40):
        mesa.ouvido.estalos.append(tj.Transiente(inicio + k * 0.05, "centro", 0.8))
    for _ in range(int(2.0 / tv.INTERVALO_S)):
        mesa.tique()
    assert 0 < len(mesa.alto_falante.toques) <= 2 * tv.TETO_POR_CONTROLE


@pytest.mark.parametrize("estilo", ["terror", _ACAO, "souls", "aventura"])
def test_o_controle_no_traco_nao_acorda_pelo_som_nem_no_corpo_discreto(
    monkeypatch: pytest.MonkeyPatch, estilo: str,
) -> None:
    mesa = _MesaH18(monkeypatch, estilo)
    monkeypatch.setattr(tv, "escolhas_ativas", lambda _d: {P1.replace(":", ""): formas.SEM_EFEITO})
    mesa.jogar(21)
    mesa.estalo()
    mesa.grave()
    mesa.tique()
    assert P1 not in mesa.motor.acordados_pelo_som
    assert mesa.alto_falante.toques == []
    assert mesa.alto_falante.corpos == []


@pytest.mark.parametrize("backend", ["uinput", "uhid"])
def test_o_jogo_com_haptica_propria_fica_com_a_dele_e_ela_volta_quando_o_fluxo_some(
    monkeypatch: pytest.MonkeyPatch, backend: str,
) -> None:
    mesa = _MesaH18(monkeypatch, _ACAO)
    mesa.pads[P1].backend = backend
    mesa.jogar(21)
    mesa.alto_falante.haptica_do_jogo.add(P1)
    mesa.jogar(1)
    mesa.estalo()
    mesa.grave()
    mesa.tique()
    assert P1 not in mesa.motor.acordados_pelo_som
    assert mesa.alto_falante.toques == []
    assert mesa.alto_falante.corpos == []
    mesa.alto_falante.haptica_do_jogo.clear()
    mesa.jogar(21)
    mesa.estalo()
    mesa.grave()
    mesa.tique()
    assert P1 in mesa.motor.acordados_pelo_som
    assert mesa.alto_falante.toques == [(P1, "direito", formas.IMPACTO)]
    assert mesa.alto_falante.corpos


def test_o_som_no_corpo_escolhido_cede_a_haptica_do_jogo_e_volta_no_mesmo_tique(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _MesaH18(monkeypatch, "corrida")
    mesa.alto_falante.haptica_do_jogo.add(P1)
    mesa.grave()
    mesa.tique()
    assert mesa.alto_falante.corpos == []
    mesa.alto_falante.haptica_do_jogo.clear()
    mesa.grave()
    mesa.tique()
    assert mesa.alto_falante.corpos


def test_nos_quatro_controles_a_haptica_do_jogo_de_um_so_cala_o_som_dele(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mesa = _MesaH18(monkeypatch, _ACAO, QUATRO_H18)
    mesa.jogar(21)
    mesa.alto_falante.haptica_do_jogo.add(QUATRO_H18[2])
    for uniq in QUATRO_H18:
        mesa.gatilho(uniq, 255)
    mesa.tique()
    assert mesa.motor.acordados_pelo_som == frozenset(QUATRO_H18) - {QUATRO_H18[2]}
    mesa.estalo()
    mesa.tique()
    tocados = {t[0] for t in mesa.alto_falante.toques if t[1] == "direito"}
    assert tocados == set(QUATRO_H18) - {QUATRO_H18[2]}


class _NoMotor:
    canal = tv.CANAL_MOTORES

    def __init__(self) -> None:
        self.escritos: list[str] = []

    def responde_a(self, evento: tv.Evento, receita: tv.Receita) -> bool:
        return True

    def escrever(self, evento: tv.Evento, receita: tv.Receita, agora: float) -> None:
        self.escritos.append(evento.tipo)


def test_o_estalo_do_som_nao_chega_aos_motores_do_controle_cuja_haptica_e_do_jogo() -> None:
    no_motor = _NoMotor()
    motor = tv.TatoVivo([no_motor])
    motor.haptica_do_jogo = lambda uniq: uniq == P1
    livre = tv.EstadoDoCanal(tv.MODO_XBOX, ha_jogo=True)
    for uniq in QUATRO_H18[:2]:
        motor.anotar(tv.Evento(1.0, uniq, tv.TIPO_SOM))
    motor.anotar(tv.Evento(1.0, P1, tv.TIPO_RUMBLE))
    motor.tique(1.0, lambda _u: livre, tv.Receita(lado_do_som=True))
    assert sorted(no_motor.escritos) == sorted([tv.TIPO_SOM, tv.TIPO_RUMBLE])
    assert motor.contadores["recusas_da_haptica_do_jogo"] == 1


class _RelogioH19:
    def __init__(self) -> None:
        self.agora = 1000.0

    def __call__(self) -> float:
        return self.agora


def _avisos(diario: list[dict[str, Any]], evento: str) -> list[dict[str, Any]]:
    return [e for e in diario if e["event"] == evento and e["log_level"] == "warning"]


def test_o_aviso_diz_uma_linha_por_minuto_e_conta_as_repeticoes() -> None:
    relogio = _RelogioH19()
    aviso = tv.AvisoPorMinuto(relogio)
    with capture_logs() as diario:
        for _ in range(120):
            relogio.agora += 1.0
            try:
                raise ValueError("falha")
            except ValueError as falha:
                aviso.dizer("tato_x_falhou", falha)
        try:
            raise KeyError("outra")
        except KeyError as falha:
            aviso.dizer("tato_x_falhou", falha)
    linhas = _avisos(diario, "tato_x_falhou")
    assert len(linhas) == 3
    assert [linha["repetidas"] for linha in linhas] == [0, 59, 0]


async def _laco_com(
    monkeypatch: pytest.MonkeyPatch, motor: tv.TatoVivo, voltas: int,
) -> tuple[list[float], asyncio.Task[None], asyncio.Event]:
    tiques: list[float] = []
    monkeypatch.setattr(tv.Passo, "ocioso", lambda _p: False)
    monkeypatch.setattr(tv.Passo, "__call__", lambda _p, agora: tiques.append(agora) or 0)
    parar = asyncio.Event()
    daemon = SimpleNamespace(_is_stopping=parar.is_set, bus=None)
    motor.ouvido = SimpleNamespace(parar=lambda: None)
    tarefa = asyncio.create_task(tv.tato_vivo_loop(daemon, motor))
    for _ in range(2000):
        if len(tiques) >= voltas:
            break
        await asyncio.sleep(0.005)
    return tiques, tarefa, parar


def test_a_fonte_de_fora_que_levanta_uma_vez_nao_derruba_o_laco(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def corrida() -> tuple[int, bool]:
        motor = tv.TatoVivo([])
        chamadas = {"n": 0}
        original = motor.de_fora.andar

        def andar(agora: float) -> int:
            chamadas["n"] += 1
            if chamadas["n"] == 2:
                raise RuntimeError("falha de uma extensão")
            return original(agora)

        monkeypatch.setattr(motor.de_fora, "andar", andar)
        tiques, tarefa, parar = await _laco_com(monkeypatch, motor, 40)
        vivo = not tarefa.done()
        antes = len(tiques)
        await asyncio.sleep(0.2)
        parar.set()
        await asyncio.wait_for(tarefa, 3.0)
        return len(tiques) - antes, vivo

    with capture_logs() as diario:
        depois, vivo = asyncio.run(corrida())
    assert vivo
    assert depois >= 3
    linhas = _avisos(diario, "tato_vivo_laco_de_fora_falhou")
    assert len(linhas) == 1 and linhas[0]["exc_info"]


def test_o_tique_que_levanta_sempre_diz_uma_linha_por_minuto_e_o_laco_segue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    relogio = _RelogioH19()
    motor = tv.TatoVivo([])
    passo = tv.Passo(SimpleNamespace(bus=None), motor)
    passo.aviso = tv.AvisoPorMinuto(relogio)

    def quebrar(_agora: float) -> int:
        raise RuntimeError("o tique quebra sempre")

    monkeypatch.setattr(tv.Passo, "__call__", lambda _p, agora: quebrar(agora))
    with capture_logs() as diario:
        for _ in range(120):
            relogio.agora += 1.0
            assert passo.tique_do_laco(relogio.agora) == 0
    linhas = _avisos(diario, "tato_vivo_tique_falhou")
    assert len(linhas) == 2
    assert linhas[0]["exc_info"]


def test_o_laco_real_com_o_tique_que_levanta_sempre_segue_de_pe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def corrida() -> tuple[int, bool]:
        motor = tv.TatoVivo([])
        chamadas = {"n": 0}

        def quebrar(_p: Any, _agora: float) -> int:
            chamadas["n"] += 1
            raise RuntimeError("o tique quebra sempre")

        monkeypatch.setattr(tv.Passo, "__call__", quebrar)
        monkeypatch.setattr(tv.Passo, "ocioso", lambda _p: False)
        parar = asyncio.Event()
        motor.ouvido = SimpleNamespace(parar=lambda: None)
        tarefa = asyncio.create_task(
            tv.tato_vivo_loop(SimpleNamespace(_is_stopping=parar.is_set, bus=None), motor))
        await asyncio.sleep(0.5)
        vivo = not tarefa.done()
        parar.set()
        await asyncio.wait_for(tarefa, 3.0)
        return chamadas["n"], vivo

    with capture_logs() as diario:
        chamadas, vivo = asyncio.run(corrida())
    assert vivo and chamadas >= 10
    linhas = _avisos(diario, "tato_vivo_tique_falhou")
    assert len(linhas) == 1


@pytest.fixture
def porta_ocupada() -> Any:
    ocupante = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    ocupante.bind((tj_h19.ENDERECO, 0))
    try:
        yield ocupante.getsockname()[1]
    finally:
        ocupante.close()


def test_a_porta_ocupada_tenta_de_5_em_5_s_diz_a_borda_uma_vez_e_a_solta_abre(
    porta_ocupada: int, monkeypatch: pytest.MonkeyPatch,
) -> None:
    tel = tj_h19.TelemetriaDoJogo(porta=porta_ocupada)
    tentativas: list[int] = []
    criar = socket.socket

    def contar(*args: Any, **kwargs: Any) -> socket.socket:
        tentativas.append(1)
        return criar(*args, **kwargs)

    monkeypatch.setattr(tj_h19.socket, "socket", contar)
    with capture_logs() as diario:
        for volta in range(120):
            assert tel.andar(float(volta) / 60.0 * 1.0, "corrida") == 0
    assert len(tentativas) == 1
    assert len(_avisos(diario, "telemetria_porta_ocupada")) == 1
    assert tel.estado()["motivo"] == "OSError"
    assert not tel.aberta
    for agora in (3.0, 7.0, 10.0, 13.0, 19.0):
        tel.andar(agora, "corrida")
    assert len(tentativas) == 4
    assert len(_avisos(diario, "telemetria_porta_ocupada")) == 1
    monkeypatch.undo()
    tel.porta = 0
    assert tel.andar(30.0, "corrida") == 0
    assert tel.aberta and tel.estado()["motivo"] is None
    tel.fechar()


def test_o_socket_que_nao_se_cria_nao_escapa_da_abertura(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def sem_socket(*_a: Any, **_k: Any) -> socket.socket:
        raise OSError(24, "sem descritores")

    monkeypatch.setattr(tj_h19.socket, "socket", sem_socket)
    tel = tj_h19.TelemetriaDoJogo()
    assert tel.abrir(1.0) is False
    assert tel.estado()["motivo"] == "OSError"


def test_a_volta_da_telemetria_que_levanta_nao_termina_a_tarefa(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def corrida() -> tuple[int, bool]:
        tel = tj_h19.TelemetriaDoJogo()
        chamadas = {"n": 0}

        def andar(_agora: float, _estilo: Any) -> int:
            chamadas["n"] += 1
            raise RuntimeError("a volta quebra sempre")

        monkeypatch.setattr(tel, "andar", andar)
        monkeypatch.setattr(tj_h19._tv, "estilo_ativo", lambda _d: "corrida")
        monkeypatch.setattr(tj_h19, "RECUO_DA_FALHA_S", 0.02)
        parar = asyncio.Event()
        tarefa = asyncio.create_task(
            tj_h19.telemetria_loop(SimpleNamespace(_is_stopping=parar.is_set), tel))
        await asyncio.sleep(0.3)
        vivo = not tarefa.done()
        parar.set()
        await asyncio.wait_for(tarefa, 3.0)
        return chamadas["n"], vivo

    with capture_logs() as diario:
        chamadas, vivo = asyncio.run(corrida())
    assert vivo
    assert chamadas >= 5
    assert len(_avisos(diario, "telemetria_laco_falhou")) == 1


def _a_mesa(m: _Mundo, transporte: str) -> None:
    montar = _no_cabo_os_quatro if transporte == "cabo" else _no_radio_os_quatro
    m.mesa.volta(*montar(m))


@pytest.mark.parametrize("transporte", ["cabo", "radio"])
@pytest.mark.parametrize("uniq", _QUATRO)
def test_o_parar_sem_tocador_esquece_o_pedido_do_jogo(
    mundo: _Mundo, uniq: str, transporte: str
) -> None:
    _a_mesa(mundo, transporte)
    pad = UhidDualSense(player=_QUATRO.index(uniq) + 1)
    assert mundo.rumble(uniq, 60, 0, vpad=pad) == (60, 0)
    assert _Tocador.criados == {}
    assert uniq in mundo.sub._rumble_vivo

    mundo.rumble(uniq, 0, 0, vpad=pad)

    assert uniq not in mundo.sub._rumble_vivo


@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_o_caminho_que_sobe_depois_do_parar_nao_reaplica_o_rumble_velho(
    mundo: _Mundo, monkeypatch: pytest.MonkeyPatch, transporte: str
) -> None:
    uniq = _QUATRO[0]
    _a_mesa(mundo, transporte)
    pad = UhidDualSense(player=1)
    mundo.rumble(uniq, 60, 0, vpad=pad)
    mundo.rumble(uniq, 0, 0, vpad=pad)
    escritas = len(mundo.backend.do(uniq))

    monkeypatch.setattr(
        type(mundo.sub), "_retrato_do_rumble", lambda _self, _chave: ("subiu", True, True, True)
    )
    mundo.sub._conferir_o_rumble()

    assert mundo.backend.do(uniq)[escritas:] == []
    assert all(not any(t.nivel) for t in _Tocador.criados.values())


PARTIDA_S = 0.08


PASSO_S = 0.06


BLOCO_S = eh.QUADROS_POR_BLOCO / eh.TAXA_DO_ENDPOINT


CANAIS = alto_falante_bt.CANAIS_DA_HAPTICA


class Cano:
    def __init__(self) -> None:
        self.leitura, self.escrita = os.pipe()
        self.lido = bytearray()
        self.fim = threading.Event()
        self.fio = threading.Thread(target=self._ler, daemon=True)
        self.fio.start()

    def fileno(self) -> int:
        return self.escrita

    def close(self) -> None:
        self.fim.set()
        fd, self.escrita = self.escrita, -1
        if fd >= 0:
            os.close(fd)

    def _ler(self) -> None:
        while not self.fim.is_set():
            try:
                dados = os.read(self.leitura, 4096)
            except OSError:
                return
            if not dados:
                return
            self.lido.extend(dados)
            time.sleep(0.01 * len(dados) / (eh.QUADROS_POR_BLOCO * CANAIS * 4))


class Processo:
    def __init__(self) -> None:
        self.stdin = Cano()

    def poll(self) -> int | None:
        return None

    def kill(self) -> None:
        self.stdin.fim.set()

    def wait(self, timeout: float | None = None) -> int:
        return 0


class Ensaio:
    def __init__(self, marca: str, partida_s: float = PARTIDA_S) -> None:
        self.processos: list[Processo] = []

        def lancar(*_a: Any, **_k: Any) -> Processo:
            time.sleep(partida_s)
            processo = Processo()
            self.processos.append(processo)
            return processo

        self.tocador = eh.TocadorDoRumble(
            marca,
            argv_de=lambda *_a: ["pw-cat"],
            lancar=lancar,
            conferir=lambda _r: None,
            ganho_da_via=lambda _d: 1.0,
        )

    def tocado(self, esperar_s: float) -> np.ndarray:
        time.sleep(esperar_s)
        self.tocador.parar()
        if not self.processos:
            return np.zeros((0, CANAIS))
        dados = bytes(self.processos[0].stdin.lido)
        dados = dados[: len(dados) - len(dados) % (CANAIS * 4)]
        return np.frombuffer(dados, "<f4").reshape(-1, CANAIS)


def _ms_nao_mudos(quadros: np.ndarray, canais: tuple[int, ...]) -> float:
    ativo = (np.abs(quadros[:, list(canais)]) > 1e-4).any(axis=1)
    return float(ativo.sum()) * 1000.0 / eh.TAXA_DO_ENDPOINT


@pytest.fixture
def ensaio_h21() -> Iterator[Callable[[str, float], Ensaio]]:
    abertas: list[Ensaio] = []

    def nova(marca: str, partida_s: float = PARTIDA_S) -> Ensaio:
        b = Ensaio(marca, partida_s)
        abertas.append(b)
        return b

    yield nova
    for b in abertas:
        b.tocador.parar()


def _passo_dos_lados(b: Ensaio, par: tuple[int, int]) -> None:
    b.tocador.levar_os_lados(*par, sink="s", dono="d")
    time.sleep(PASSO_S)
    b.tocador.levar_os_lados(0, 0, sink="s", dono="d")


def test_o_passo_de_60_ms_pedido_na_partida_toca_inteiro(ensaio_h21: Any) -> None:
    b = ensaio_h21("APARELHOAAAAAA")
    _passo_dos_lados(b, (200, 0))

    quadros = b.tocado(0.5)

    assert _ms_nao_mudos(quadros, (2, 3)) >= 0.7 * PASSO_S * 1000
    assert _ms_nao_mudos(quadros, (0, 1)) == 0.0


def test_o_nivel_do_rumble_de_60_ms_pedido_na_partida_toca_inteiro(ensaio_h21: Any) -> None:
    b = ensaio_h21("APARELHOBBBBBB")
    b.tocador.levar(255, 255, sink="s", dono="d")
    time.sleep(PASSO_S)
    b.tocador.calar()

    quadros = b.tocado(0.5)

    assert _ms_nao_mudos(quadros, (2, 3)) >= 0.7 * PASSO_S * 1000


def test_a_medida_sem_o_carimbo_o_passo_sai_em_branco(
    ensaio_h21: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(eh.TocadorDoRumble, "_carimbar_o_pedido", lambda self: None)
    b = ensaio_h21("APARELHOCCCCCC")
    _passo_dos_lados(b, (200, 0))

    quadros = b.tocado(0.5)

    assert _ms_nao_mudos(quadros, (2, 3)) == 0.0


def test_a_duracao_do_passo_se_conserva(ensaio_h21: Any) -> None:
    b = ensaio_h21("APARELHODDDDDD")
    _passo_dos_lados(b, (255, 0))

    quadros = b.tocado(0.5)

    ms = _ms_nao_mudos(quadros, (2, 3))
    assert PASSO_S * 1000 * 0.7 <= ms <= PASSO_S * 1000 + 3 * BLOCO_S * 1000


def test_o_passo_velho_demais_nao_toca_depois(ensaio_h21: Any) -> None:
    b = ensaio_h21("APARELHOEEEEEE", partida_s=eh.REPOSICAO_MAXIMA_S + 0.3)
    _passo_dos_lados(b, (200, 0))

    quadros = b.tocado(eh.REPOSICAO_MAXIMA_S + 0.3 + 0.3)

    assert len(quadros) > 0
    assert _ms_nao_mudos(quadros, (2, 3)) == 0.0


def test_com_o_tocador_de_pe_o_nivel_segue_por_instante(ensaio_h21: Any) -> None:
    b = ensaio_h21("APARELHOFFFFFF")
    b.tocador.levar(100, 100, sink="s", dono="d")
    time.sleep(PARTIDA_S + 0.2)
    assert b.tocador.vivo
    b.tocador.levar_os_lados(200, 0, sink="s", dono="d")
    b.tocador.levar_os_lados(0, 0, sink="s", dono="d")

    assert b.tocador._pedidos == []
    b.tocador.parar()


@pytest.mark.parametrize("lado", [(200, 0), (0, 200)])
def test_cada_motor_toca_no_canal_dele(ensaio_h21: Any, lado: tuple[int, int]) -> None:
    b = ensaio_h21("APARELHOGGGGGG")
    _passo_dos_lados(b, lado)

    quadros = b.tocado(0.5)

    canais_ativos = [c for c in (2, 3) if _ms_nao_mudos(quadros, (c,)) > 0]
    assert len(canais_ativos) == 1


def test_os_quatro_controles_repoem_cada_um_o_seu_passo(ensaio_h21: Any) -> None:
    quatro = [ensaio_h21(f"APARELHO{n}{n}{n}{n}{n}{n}") for n in "1234"]
    for b in quatro:
        threading.Thread(target=_passo_dos_lados, args=(b, (200, 200)), daemon=True).start()

    saidas = [b.tocado(0.6) for b in quatro]

    for quadros in saidas:
        assert _ms_nao_mudos(quadros, (2, 3)) >= 0.7 * PASSO_S * 1000


def test_o_toque_de_60_ms_ja_saia_inteiro_com_o_tocador_frio(ensaio_h21: Any) -> None:
    b = ensaio_h21("APARELHOHHHHHH")
    b.tocador.tocar_o_toque(1.0, "centro", 60, sink="s", dono="d")

    quadros = b.tocado(0.5)

    esperado = len(eh.forma_do_toque(1.0, 60))
    ativos = int((np.abs(quadros[:, 2]) > 1e-4).sum())
    assert ativos >= 0.6 * esperado


def test_o_estalo_ja_saia_inteiro_com_o_tocador_frio() -> None:
    pcm = (np.full(2 * 4800, 8000, dtype="<i2")).tobytes()
    recorte = tj.Recorte(0.0)
    recorte.pcm = pcm
    recorte._pronto.set()
    processos: list[Processo] = []

    def lancar(*_a: Any, **_k: Any) -> Processo:
        time.sleep(PARTIDA_S)
        processos.append(Processo())
        return processos[-1]

    tocador = tj.TocadorDoEstalo(
        "sink_de_teste",
        o_jogo_toca=lambda *_a: False,
        argv_de=lambda *_a: ["pw-cat"],
        lancar=lancar,
        conferir=lambda _r: None,
    )
    tocador.tocar(recorte)
    time.sleep(0.6)
    tocador.parar()

    lido = np.frombuffer(bytes(processos[0].stdin.lido), "<i2")
    assert int((lido == 8000).sum()) >= 0.9 * len(np.frombuffer(pcm, "<i2"))


def _rajada(b: Ensaio, duracao_s: float, intervalo_s: float, nivel: Callable[[int], int]) -> None:
    fim = time.monotonic() + duracao_s
    n = 0
    while time.monotonic() < fim:
        b.tocador.levar_os_lados(nivel(n), 0, sink="s", dono="d")
        n += 1
        time.sleep(intervalo_s)


def test_a_rajada_de_pedidos_na_partida_toca_pelo_tempo_que_durou(ensaio_h21: Any) -> None:
    b = ensaio_h21("APARELHOIIIIII", partida_s=0.15)
    inicio = time.monotonic()
    _rajada(b, 0.1, 0.004, lambda n: 200 - 10 * (n % 2))
    durou_ms = (time.monotonic() - inicio) * 1000
    b.tocador.levar_os_lados(0, 0, sink="s", dono="d")

    quadros = b.tocado(0.8)

    ms = _ms_nao_mudos(quadros, (2, 3))
    assert 0.7 * durou_ms <= ms <= durou_ms + 3 * BLOCO_S * 1000


def test_o_mesmo_pedido_repetido_na_partida_nao_atrasa_o_tocador(ensaio_h21: Any) -> None:
    b = ensaio_h21("APARELHOJJJJJJ", partida_s=0.15)
    _rajada(b, 0.15 + 0.25, 0.016, lambda _n: 120)

    assert b.tocador.vivo
    b.tocador.parar()


def test_o_pedido_que_muda_a_cada_quadro_desde_a_partida_tem_fim(ensaio_h21: Any) -> None:
    b = ensaio_h21("APARELHOKKKKKK", partida_s=0.15)
    _rajada(b, 0.15 + eh.REPOSICAO_MAXIMA_S + 0.4, 0.016, lambda n: 100 + 20 * (n % 2))

    assert b.tocador.vivo
    b.tocador.parar()


_QUATRO_H22 = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")


class _RelogioH22:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


def _tocador(marca: str = "prova", relogio: _RelogioH22 | None = None) -> eh.TocadorDoRumble:
    def _nao_lanca(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("o teste não sobe processo de som")

    return eh.TocadorDoRumble(
        marca, argv_de=lambda _s, _r: [], lancar=_nao_lanca, relogio=relogio or _RelogioH22(),
        ganho_da_via=lambda _dono: 1.0,
    )


def _canais_h22(bloco: bytes) -> tuple[list[float], list[float]]:
    quadros = array("f")
    quadros.frombytes(bloco)
    return list(quadros[2::4]), list(quadros[3::4])


def _rms_h22(valores: list[float]) -> float:
    return math.sqrt(sum(v * v for v in valores) / len(valores))


def test_pulsos_curtos_saem_golpe_e_um_segundo_de_forte_sai_continuo_grave() -> None:
    linha = classes.LinhaDoTempo()
    t = 0.0
    for _ in range(5):
        linha.anotar(t, 120, 200)
        linha.anotar(t + 0.040, 0, 0)
        t += 0.100
    assert linha.contagem[classes.GOLPE] == 5
    linha.anotar(t, 40, 220)
    assert linha.classe(t + 0.05, 40, 220) == classes.GOLPE
    assert linha.classe(t + 0.30, 40, 220) == classes.MEDIO
    assert linha.classe(t + 0.60, 40, 220) == classes.CONTINUO_GRAVE
    assert linha.anotar(t + 1.0, 0, 0) == classes.CONTINUO_GRAVE
    linha.anotar(t + 2.0, 230, 30)
    assert linha.anotar(t + 3.0, 0, 0) == classes.CONTINUO_FINO
    assert [x[0] for x in linha.ultimos][-2:] == [classes.CONTINUO_GRAVE, classes.CONTINUO_FINO]


class _Periodico:
    def __init__(self, ident: int, onda: int, magnitude: int, duracao_ms: int = 1000) -> None:
        from evdev import ecodes

        envelope = SimpleNamespace(
            attack_length=20, attack_level=0x7FFF, fade_length=100, fade_level=0
        )
        self.id = ident
        self.type = ecodes.FF_PERIODIC
        self.ff_replay = SimpleNamespace(length=duracao_ms, delay=0)
        self.u = SimpleNamespace(
            ff_periodic_effect=SimpleNamespace(
                waveform=onda, period=25, magnitude=magnitude, envelope=envelope
            )
        )


@pytest.fixture
def vpad_xbox() -> UinputGamepad:
    from evdev import ecodes

    pad = UinputGamepad.for_flavor("xbox")
    relogio = _RelogioH22()
    pad.rumble_sink = lambda _w, _s: None
    pad.time_fn = relogio
    pad._ff_supported = True
    pad._ecodes = ecodes
    pad.relogio = relogio  # type: ignore[attr-defined]
    return pad


def test_o_ff_periodic_quadrado_chega_ao_tocador_como_quadrado(vpad_xbox: UinputGamepad) -> None:
    from evdev import ecodes


    efeito = vpad_xbox._parse_ff_effect(_Periodico(3, ecodes.FF_SQUARE, 0x6000))
    vpad_xbox._ff_effects[3] = efeito
    vpad_xbox._start_ff_effect(3, repeats=1)
    vpad_xbox._refresh_ff()
    assert vpad_xbox.onda_do_periodico == classes.QUADRADA
    pedidos: list[dict[str, Any]] = []

    def _levar(uniq: str, fraco: int, forte: int, **kw: Any) -> bool:
        pedidos.append({"uniq": uniq, "par": (fraco, forte), **kw})
        return True

    daemon = SimpleNamespace(_alto_falante_subsystem=SimpleNamespace(levar_o_rumble=_levar))
    par = vpad_xbox.ff_last_sent
    gamepad._levar_a_haptica_fina(daemon, vpad_xbox, _QUATRO_H22[0], *par)
    assert pedidos and pedidos[-1].get("onda") == classes.QUADRADA
    relogio = _RelogioH22()
    tocador = _tocador(relogio=relogio)
    tocador.levar(*par, sink="", dono=_QUATRO_H22[0], estilo=_ACAO, forma=formas.IMPACTO,
                  onda=pedidos[-1]["onda"])
    assert tocador.timbre_de_agora() == "periodico:quadrada"
    forte, fraco = _canais_h22(tocador.proximo_bloco(tocador.nivel, tocador.nivel, 0))
    for onda, nivel in ((forte, par[1]), (fraco, par[0])):
        amplitude = nivel / 255.0
        assert all(abs(abs(v) - amplitude) < 1e-4 for v in onda if v)
    tocador.parar()


def test_o_pad_conta_as_classes_e_guarda_a_forma_no_upload(vpad_xbox: UinputGamepad) -> None:
    from evdev import ecodes

    upload = SimpleNamespace(effect=_Periodico(5, ecodes.FF_TRIANGLE, 0x4000), retval=None)
    vpad_xbox._device = SimpleNamespace(begin_upload=lambda _v: upload, end_upload=lambda _u: None)
    vpad_xbox._handle_ff_event(
        SimpleNamespace(type=ecodes.EV_UINPUT, code=ecodes.UI_FF_UPLOAD, value=1)
    )
    forma = vpad_xbox.ff_forma_do_periodico
    assert forma is not None and forma["onda"] == classes.TRIANGULO and forma["periodo_ms"] == 25
    vpad_xbox._start_ff_effect(5, repeats=1)
    vpad_xbox._refresh_ff()
    vpad_xbox.relogio.agora += 2.0  # type: ignore[attr-defined]
    vpad_xbox._refresh_ff()
    assert vpad_xbox.ff_por_classe[classes.PERIODICO] == 1
    assert vpad_xbox.ff_ultimos_trechos[-1][0] == classes.PERIODICO
    vpad_xbox._device = None


def _timbres_possiveis() -> set[str]:
    chaves: set[str] = set()
    for estilo in [e.chave for e in ESTILOS]:
        for escolha in formas.ESCOLHAS:
            forma = formas.forma_que_vale(escolha, estilo)
            for classe in classes.CLASSES:
                for onda in (None, *classes.ONDAS):
                    chave = formas.timbre_do_rumble(estilo, forma, classe, onda)
                    if chave is not None:
                        chaves.add(chave)
    return chaves


def test_para_cada_timbre_e_cada_par_a_energia_nao_cai_abaixo_do_seno() -> None:
    timbres = _timbres_possiveis()
    assert {"corpo", "grao", "golpe:impacto", "golpe:eco", "periodico:quadrada"} <= timbres
    abaixo: list[tuple[str, tuple[int, int], int]] = []
    for timbre in sorted(timbres):
        for nivel in range(1, 256):
            for par in ((nivel, nivel), (nivel, 0), (0, nivel)):
                fases = (0, 480, 960, 1440, 1920) if nivel % 32 == 1 else (0,)
                for fase in fases:
                    hoje = _canais_h22(eh.bloco_da_haptica(*par, fase=fase))
                    novo = _canais_h22(eh.bloco_com_timbre(*par, timbre, fase=fase))
                    for h, n in zip(hoje, novo, strict=True):
                        if _rms_h22(n) + 1e-6 < _rms_h22(h):
                            abaixo.append((timbre, par, fase))
    assert not abaixo


def test_par_zero_da_o_bloco_mudo_e_a_rampa_tambem_nao_perde() -> None:
    for timbre in _timbres_possiveis():
        assert eh.bloco_com_timbre(0, 0, timbre) == eh.bloco_da_haptica(0, 0)
        hoje = _canais_h22(eh.bloco_da_haptica(200, 30, antes=(0, 0)))
        novo = _canais_h22(eh.bloco_com_timbre(200, 30, timbre, antes=(0, 0)))
        assert all(_rms_h22(n) + 1e-6 >= _rms_h22(h) for h, n in zip(hoje, novo, strict=True))


@pytest.mark.parametrize("estilo", [None, "personalizado", "retro"])
def test_sem_estilo_personalizado_e_retro_o_bloco_e_o_de_hoje(estilo: str | None) -> None:
    relogio = _RelogioH22()
    tocador = _tocador(relogio=relogio)
    forma = formas.forma_que_vale(None, estilo)
    for classe in classes.CLASSES:
        assert formas.timbre_do_rumble(estilo, forma, classe, classes.QUADRADA) is None
    tocador.levar(90, 180, sink="", dono="prova", estilo=estilo, forma=forma)
    for passo in (0.0, 0.2, 0.6):
        relogio.agora = 100.0 + passo
        for fase in (0, 480, 960):
            assert tocador.proximo_bloco((90, 180), (90, 180), fase) == eh.bloco_da_haptica(
                90, 180, fase=fase
            )
    tocador.parar()


def test_cada_classe_toca_o_timbre_do_estilo() -> None:
    relogio = _RelogioH22()
    tocador = _tocador(relogio=relogio)
    tocador.levar(40, 220, sink="", dono="prova", estilo=_ACAO, forma=formas.IMPACTO)
    assert tocador.timbre_de_agora() == "golpe:impacto"
    relogio.agora += 0.6
    assert tocador.timbre_de_agora() == "corpo"
    tocador.levar(0, 0, sink="", dono="prova", estilo=_ACAO, forma=formas.IMPACTO)
    tocador.levar(230, 20, sink="", dono="prova", estilo=_ACAO, forma=formas.IMPACTO)
    relogio.agora += 0.6
    assert tocador.timbre_de_agora() == "grao"
    tocador.parar()
    assert formas.timbre_do_rumble("souls", formas.ECO, classes.GOLPE) == "golpe:eco"
    assert formas.timbre_do_rumble("luta", formas.IMPACTO, classes.CONTINUO_GRAVE) is None


def test_o_grao_do_timbre_nao_muda_o_grao_da_simulacao() -> None:
    formas._graos_prontos.cache_clear()
    try:
        assert {len(g) for g in formas._graos_prontos(formas.TAXA)} == {formas.TAXA * 6 // 1000}
    finally:
        formas._graos_prontos.cache_clear()


def test_quatro_controles_recebem_timbres_diferentes_no_mesmo_tique(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems.alto_falante import AltoFalanteSubsystem

    escolhas = dict(zip(
        (norm_mac(u) for u in _QUATRO_H22),
        (formas.TOQUE, formas.IMPACTO, formas.ESTALO, formas.ECO),
        strict=True,
    ))
    monkeypatch.setattr(tato_vivo, "escolhas_ativas", lambda _d: escolhas)
    monkeypatch.setattr(tato_vivo, "estilo_ativo", lambda _d: _ACAO)
    sub = object.__new__(AltoFalanteSubsystem)
    sub._daemon = None
    relogio = _RelogioH22()
    blocos: list[bytes] = []
    timbres: list[str | None] = []
    for i, uniq in enumerate(_QUATRO_H22):
        estilo, forma = sub._o_vestido_do_rumble(uniq)
        tocador = _tocador(f"marca-{i}", relogio)
        tocador.levar(150, 150, sink="", dono=uniq, estilo=estilo, forma=forma)
        timbres.append(tocador.timbre_de_agora())
        blocos.append(tocador.proximo_bloco((150, 150), (150, 150), 0))
        tocador.parar()
    assert timbres == ["golpe:toque", "golpe:impacto", "golpe:estalo", "golpe:eco"]
    assert len(set(blocos)) == 4


def test_a_rota_diz_leva_no_rumble_vivo_e_sem_rumble_no_ocioso(
    mundo: _Mundo,
) -> None:
    controles = _no_cabo_os_quatro(mundo)
    mundo.mesa.volta(*controles)
    mundo.rumble(_P1_H22, 100, 200)
    mundo.mesa.volta(*controles)
    assert mundo.sub.por_onde_vai_o_rumble(_P1_H22) == {
        "rota": "haptica_fina", "porque": "leva", "timbre": None}
    assert mundo.sub.por_onde_vai_o_rumble(_P2_H22)["porque"] == "sem_rumble_agora"
    mundo.tocador(_P1_H22).sair()
    assert mundo.sub.por_onde_vai_o_rumble(_P1_H22)["porque"] == "caminho_caido"
    mundo.rumble(_P1_H22, 0, 0)
    assert mundo.sub.por_onde_vai_o_rumble(_P1_H22)["porque"] == "sem_rumble_agora"


def test_a_rota_com_o_jogo_tocando_no_aparelho_segue_a_haptica_fina(mundo: _Mundo) -> None:
    controles = _no_cabo_os_quatro(mundo)
    mundo.mesa.servidor.jogo_em.add(eh.nome_do_endpoint(_P1_H22))
    mundo.mesa.volta(*controles)
    mundo.rumble(_P1_H22, 100, 200)
    mundo.mesa.volta(*controles)
    assert mundo.sub.por_onde_vai_o_rumble(_P1_H22) == {
        "rota": "haptica_fina", "porque": "leva", "timbre": None}


@pytest.mark.parametrize("backend", ["uhid", None])
def test_o_estado_so_da_a_rota_ao_pad_xbox(backend: str | None) -> None:
    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin

    sub = SimpleNamespace(por_onde_vai_o_rumble=lambda _u: {"rota": "haptica_fina"})
    eu: Any = SimpleNamespace(daemon=SimpleNamespace(_alto_falante_subsystem=sub))
    rota = IpcHandlersMixin._rota_do_rumble
    assert rota(eu, _QUATRO_H22[0], backend) is None
    assert rota(eu, _QUATRO_H22[0], "uinput") == {"rota": "haptica_fina"}


MESAS = {
    "1 cabo": ({P[0]: CABO}, {}),
    "1 rádio": ({P[0]: RADIO_SEM_PONTE}, {}),
    "4 cabos": (dict.fromkeys(P, CABO), {}),
    "3 cabos e 1 rádio": ({P[0]: CABO, P[1]: CABO, P[2]: CABO, P[3]: RADIO_SEM_PONTE}, {}),
    "2 e 2, rádio na frente": (
        {P[0]: RADIO_SEM_PONTE, P[1]: CABO, P[2]: RADIO_COM_PONTE, P[3]: CABO}, {}),
    "1 cabo e 3 rádios": (
        {P[0]: RADIO_COM_PONTE, P[1]: RADIO_SEM_PONTE, P[2]: CABO, P[3]: RADIO_SEM_PONTE}, {}),
    "4 rádios": (dict.fromkeys(P, RADIO_SEM_PONTE), {}),
    "Pro e 8BitDo no meio": (
        {P[0]: CABO, P[1]: RADIO_SEM_PONTE, P[2]: RADIO_SEM_PONTE, P[3]: CABO},
        {P[1]: PRO, P[3]: OITO_BITDO}),
}


def _ultimas(mesa: _MesaH23, uniq: str) -> list[tuple[int, int]]:
    tocador = mesa.tocadores.get(uniq)
    saidas = [
        list(tocador.lados) if tocador is not None else [],
        [(forte, fraco) for u, fraco, forte in mesa.backend.rumble if u == uniq],
        [(forte, fraco) for u, fraco, forte in mesa.no if u == uniq],
    ]
    return [saida[-1] for saida in saidas if saida]


def _o_soltar(mesa: _MesaH23, como: str) -> None:
    if como == NATIVO:
        mesa.daemon.is_native_mode = lambda: True
    else:
        mesa.jogo_aberto = False


@pytest.mark.parametrize("chip", [SONY, XBOX])
@pytest.mark.parametrize("como", [NATIVO, "jogo_fechou"])
@pytest.mark.parametrize("nome", list(MESAS))
def test_o_soltar_no_meio_do_padrao_zera_todo_motor_da_mesa(
    nome: str, como: str, chip: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    conexoes, familias = MESAS[nome]
    mesa = _MesaH23(monkeypatch, chip=chip, conexoes=dict(conexoes), familias=dict(familias),
                 primario=next(iter(conexoes)))
    for uniq in conexoes:
        if uniq in familias:
            mesa.pads[uniq] = mesa.daemon._coop_manager._players[uniq].vpad = _pad(chip)
        mesa.tipos[uniq] = "tranco"
        mesa.evento(uniq, tv.LADO_ESQUERDO)
    mesa.correr(0.05)
    for uniq in conexoes:
        assert any(e or d for e, d in _ultimas(mesa, uniq))
    _o_soltar(mesa, como)
    mesa.correr(0.2, desde=0.06)
    for uniq in conexoes:
        assert (_ultimas(mesa, uniq) and all(par == (0, 0) for par in _ultimas(mesa, uniq)))
    assert not mesa.motor.pendentes


_sem_teste_ligado = pytest.fixture(name="_sem_teste_ligado")(_apoio_a_aba_vibracao_tem_o_sensor_haptico_e_dois_testes._sem_teste_ligado.__wrapped__)


def _escolher(monkeypatch: pytest.MonkeyPatch, por_controle: dict[str, str]) -> None:
    vista = {"controllers": {u: {"rumble": {"efeito_haptico": e}} for u, e in por_controle.items()}}
    monkeypatch.setattr(tato_vivo, "_VISTA_LIDA", ("prova", vista))


def _toques_h24(m: _Mundo, uniq: str) -> list[str]:
    return [t[0] for t in m.tocador(uniq).toques]  # type: ignore[attr-defined]


@pytest.mark.usefixtures("_sem_teste_ligado")
@pytest.mark.parametrize("escolha", formas.ESCOLHAS)
def test_o_haptica_toca_a_forma_escolhida_e_so_a_daquele_controle(
    com_toque: _Mundo, monkeypatch: pytest.MonkeyPatch, escolha: str
) -> None:
    controles = _no_cabo_os_quatro(com_toque)
    com_toque.mesa.volta(*controles)
    outras = {u: formas.ESTALO for u in _QUATRO[1:]}
    _escolher(monkeypatch, {_QUATRO[0]: escolha, **outras})
    resposta = com_toque.sub.testar_a_haptica(_QUATRO[0], True)
    if escolha == formas.SEM_EFEITO:
        assert resposta["status"] == "sem_efeito" and resposta["motivo"]
        assert _Tocador.criados.get(eh.marca_do_aparelho(_QUATRO[0])) is None
        assert dict(com_toque.sub._teste_da_haptica) == {}
        return
    tocador = com_toque.tocador(_QUATRO[0])
    if escolha == formas.SOM_NO_CORPO:
        assert resposta["status"] == "ok" and resposta["forma"] == escolha
        assert tocador.toques == [] and tocador.nivel == (0, 0)  # type: ignore[attr-defined]
        (trecho,) = tocador.corpos  # type: ignore[attr-defined]
        assert len(trecho) > 1000 and 0 < max(trecho) <= formas.TETO_DO_CORPO
    else:
        esperada = formas.TOQUE if escolha == formas.DO_ESTILO else escolha
        assert resposta["status"] == "ok" and resposta["forma"] == esperada
        assert "par" not in resposta
        assert _toques_h24(com_toque, _QUATRO[0]) == [esperada]
        assert tocador.nivel == (0, 0)  # type: ignore[attr-defined]
    for outro in _QUATRO[1:]:
        dele = _Tocador.criados.get(eh.marca_do_aparelho(outro))
        assert dele is None or (dele.toques == [] and dele.nivel == (0, 0))  # type: ignore[attr-defined]


@pytest.mark.usefixtures("_sem_teste_ligado")
def test_cada_controle_toca_a_sua_forma_em_laco_ate_o_parar(
    com_toque: _Mundo, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _no_cabo_os_quatro(com_toque)
    com_toque.mesa.volta(*controles)
    quatro = (formas.IMPACTO, formas.ESTALO, formas.GUARDA, formas.APARO)
    sua = dict(zip(_QUATRO, quatro, strict=True))
    _escolher(monkeypatch, sua)
    for uniq in _QUATRO:
        com_toque.sub.testar_a_haptica(uniq, True)
        com_toque.sub.testar_a_haptica(uniq, True)
    for uniq, forma in sua.items():
        assert _toques_h24(com_toque, uniq) == [forma]
        assert com_toque.tocador(uniq).tocando_em_laco  # type: ignore[attr-defined]
        assert com_toque.tocador(uniq).dono == uniq  # type: ignore[attr-defined]
    com_toque.sub.testar_a_haptica(_QUATRO[0], False)
    assert not com_toque.tocador(_QUATRO[0]).tocando_em_laco  # type: ignore[attr-defined]
    assert com_toque.tocador(_QUATRO[1]).tocando_em_laco  # type: ignore[attr-defined]
    assert _QUATRO[0] not in dict(com_toque.sub._teste_da_haptica)
    _escolher(monkeypatch, {**sua, _QUATRO[1]: formas.TOQUE})
    com_toque.sub.testar_a_haptica(_QUATRO[1], True)
    assert _toques_h24(com_toque, _QUATRO[1]) == [formas.ESTALO, formas.TOQUE]


@pytest.mark.usefixtures("_sem_teste_ligado")
def test_a_volta_do_laco_emenda_no_tocador_de_verdade() -> None:
    tocador = eh.TocadorDoRumble("prova")
    volta = af_sub._amostras_do_teste(formas.ESTALO)
    tocador.tocar_em_laco(volta, "centro", sink="", dono="prova", forma=formas.ESTALO)
    quadros = 0
    while quadros < 3 * len(volta):
        tocador.proximo_bloco((0, 0), (0, 0), 0)
        quadros += eh.QUADROS_POR_BLOCO
    assert tocador.tocando_o_toque and tocador.tocando_em_laco
    tocador.tocar_o_toque(1.0, "centro", 40, sink="", dono="tiro")
    assert tocador.tocando_em_laco
    tocador.soltar_o_laco()
    assert not tocador.tocando_o_toque
    tocador.parar()


@pytest.mark.usefixtures("_sem_teste_ligado")
def test_do_estilo_toca_o_toque_do_que_o_jogo_faria_e_sem_escolha_nao_toca(
    com_toque: _Mundo, monkeypatch: pytest.MonkeyPatch
) -> None:
    com_toque.mesa.volta(*_no_cabo_os_quatro(com_toque))
    _escolher(monkeypatch, {_QUATRO[0]: formas.DO_ESTILO})
    assert com_toque.sub.testar_a_haptica(_QUATRO[0], True)["forma"] == formas.TOQUE
    assert _toques_h24(com_toque, _QUATRO[0]) == [formas.TOQUE]
    sem = com_toque.sub.testar_a_haptica(_QUATRO[1], True)
    assert sem["status"] == "sem_efeito" and "forma" not in sem


@pytest.mark.usefixtures("_sem_teste_ligado")
def test_do_estilo_toca_a_forma_que_o_estilo_do_perfil_pede_como_o_tiro(
    com_toque: _Mundo, monkeypatch: pytest.MonkeyPatch
) -> None:
    com_toque.mesa.volta(*_no_cabo_os_quatro(com_toque))
    monkeypatch.setattr(formas, "POR_ESTILO", {"estilo-de-prova": formas.IMPACTO})
    escolha = {"rumble": {"efeito_haptico": formas.DO_ESTILO}}
    vista = {"estilo": "estilo-de-prova", "controllers": {_QUATRO[1]: escolha}}
    monkeypatch.setattr(tato_vivo, "_VISTA_LIDA", ("prova", vista))
    assert com_toque.sub.testar_a_haptica(_QUATRO[1], True)["forma"] == formas.IMPACTO
    assert _toques_h24(com_toque, _QUATRO[1]) == [formas.IMPACTO]


@pytest.mark.usefixtures("_sem_teste_ligado")
def test_o_teste_le_a_escolha_do_perfil_que_esta_ativo_agora(
    com_toque: _Mundo, monkeypatch: pytest.MonkeyPatch
) -> None:
    com_toque.mesa.volta(*_no_cabo_os_quatro(com_toque))
    vista = {"controllers": {_QUATRO[0]: {"rumble": {"efeito_haptico": formas.IMPACTO}}}}
    monkeypatch.setattr(tato_vivo, "_VISTA_LIDA", ("outro-perfil", vista))
    resposta = com_toque.sub.testar_a_haptica(_QUATRO[0], True)
    assert resposta["status"] == "sem_efeito" and "forma" not in resposta


@pytest.mark.usefixtures("_sem_teste_ligado")
def test_o_clique_em_outra_grafia_do_endereco_acha_a_escolha_dele(
    com_toque: _Mundo, monkeypatch: pytest.MonkeyPatch
) -> None:
    com_toque.mesa.volta(*_no_radio_os_quatro(com_toque))
    _escolher(monkeypatch, {_QUATRO[3]: formas.APARO})
    resposta = com_toque.sub.testar_a_haptica(_QUATRO[3].upper(), True)
    assert resposta["forma"] == formas.APARO and resposta["uniq"] == _QUATRO[3]
    assert _toques_h24(com_toque, _QUATRO[3]) == [formas.APARO]


@pytest.mark.usefixtures("_sem_teste_ligado")
def test_no_radio_a_forma_toca_pelo_tocador_do_controle_do_usuario(
    com_toque: _Mundo, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _no_radio_os_quatro(com_toque)
    com_toque.mesa.volta(*controles)
    _escolher(monkeypatch, {_QUATRO[2]: formas.GUARDA})
    resposta = com_toque.sub.testar_a_haptica(_QUATRO[2], True)
    assert resposta["forma"] == formas.GUARDA and "par" not in resposta
    assert _toques_h24(com_toque, _QUATRO[2]) == [formas.GUARDA]


@pytest.mark.usefixtures("_sem_teste_ligado")
def test_no_radio_sem_fatia_a_forma_longa_cede_dizendo_e_volta_quando_ha(
    com_toque: _Mundo, monkeypatch: pytest.MonkeyPatch
) -> None:
    controles = _no_radio_os_quatro(com_toque)
    com_toque.mesa.volta(*controles)
    uniq = _QUATRO[2]
    _escolher(monkeypatch, {uniq: formas.GUARDA})
    com_toque.sub._esperando_vaga = [(uniq, "haptica")]
    resposta = com_toque.sub.testar_a_haptica(uniq, True)
    tocador = com_toque.tocador(uniq)
    assert resposta["par"] == list(af_sub.PAR_DO_TESTE_DA_HAPTICA)
    assert resposta["motivo_da_forma"] and tocador.toques == []  # type: ignore[attr-defined]
    assert tocador.nivel == af_sub.PAR_DO_TESTE_DA_HAPTICA
    com_toque.sub._esperando_vaga = []
    resposta = com_toque.sub.testar_a_haptica(uniq, True)
    assert "par" not in resposta and _toques_h24(com_toque, uniq) == [formas.GUARDA]
    assert tocador.nivel == (0, 0)
    com_toque.sub.testar_a_haptica(uniq, False)
    assert com_toque.sub._teste_no_par == frozenset()


@pytest.mark.asyncio
async def test_o_teste_de_vibracao_da_tela_vibra_pelo_som_quando_o_som_do_jogo_ocupa_os_motores(
    com_toque: _Mundo, mesa_h9: _MesaH9
) -> None:
    com_toque.mesa.volta(*_no_cabo_os_quatro(com_toque))
    sub, uniq = com_toque.sub, _QUATRO[1]
    assert sub.levar_o_pedido_da_tela(uniq, 90, 120) is False
    sub._com_haptica_de_audio = frozenset({uniq})
    sub.levar_o_pedido_da_tela(uniq, 90, 120)
    tocador = com_toque.tocador(uniq)
    assert tocador.nivel == (90, 120)
    sub.levar_o_pedido_da_tela(uniq, 0, 0)
    assert tocador.nivel == (0, 0)
    sub.levar_o_rumble(uniq, 70, 70, vivo=True)
    assert sub.levar_o_pedido_da_tela(uniq, 0, 0) is False and tocador.nivel == (70, 70)

    levados: list[tuple[Any, ...]] = []
    mesa_h9.daemon._alto_falante_subsystem = SimpleNamespace(
        levar_o_pedido_da_tela=lambda *a: levados.append(a) or True
    )
    p1 = mesa_h9.uniqs[0]
    await mesa_h9.server._handle_rumble_set({"weak": 160, "strong": 220, "uniq": p1})
    assert [p[0] for p in levados] == [p1] and all(levados[0][1:])
    await mesa_h9.server._handle_rumble_stop({"uniq": p1})
    assert levados[-1] == (p1, 0, 0)
    levados.clear()
    await mesa_h9.alvo(p1)
    await mesa_h9.server._handle_rumble_set({"weak": 160, "strong": 220})
    assert p1 in [p[0] for p in levados] and all(any(p[1:]) for p in levados)
    await mesa_h9.server._handle_rumble_stop({})
    assert levados[-1] == (p1, 0, 0)


@pytest.mark.usefixtures("_sem_teste_ligado")
def test_a_forma_curta_toca_no_radio_mesmo_sem_fatia(
    com_toque: _Mundo, monkeypatch: pytest.MonkeyPatch
) -> None:
    com_toque.mesa.volta(*_no_radio_os_quatro(com_toque))
    uniq = _QUATRO[0]
    _escolher(monkeypatch, {uniq: formas.ESTALO})
    com_toque.sub._esperando_vaga = [(uniq, "haptica")]
    assert com_toque.sub.testar_a_haptica(uniq, True)["forma"] == formas.ESTALO
    assert _toques_h24(com_toque, uniq) == [formas.ESTALO]


AZUL, BRANCO_H25, VERMELHO, ROXO = (f"aa:bb:cc:00:00:{n:02x}" for n in (0x11, 0x12, 0x13, 0x14))


QUATRO_H25 = (AZUL, BRANCO_H25, VERMELHO, ROXO)


COR_DE_H25 = {AZUL: (40, 80, 255), BRANCO_H25: (240, 240, 240), VERMELHO: (255, 30, 30),
          ROXO: (170, 60, 255)}


JOGO_LIVRE = tv.EstadoDoCanal(modo=tv.MODO_XBOX, ha_jogo=True)


def _numeros(chave: str, modo: str = "Weapon") -> dict[str, int]:
    imersao = next(i for i in ei.IMERSOES if i.chave == chave)
    achados = ei.ajustes_da_imersao(imersao, modo)
    assert achados is not None
    return dict(achados)


def test_o_clique_do_mouse_nao_e_o_golpe_fraco_e_comeca_antes() -> None:
    clique, golpe = _numeros("clique-mouse"), _numeros("golpe-leve")
    assert clique != golpe
    assert clique["start"] < golpe["start"]
    assert clique["end"] - clique["start"] < golpe["end"] - golpe["start"]
    assert clique["force"] > golpe["force"]
    pc = ej.POR_CHAVE["point_and_click"]
    assert (pc.r2.imersao, pc.l2.imersao) == ("clique-mouse", "clique-mouse")
    achada = ei.imersao_dos_numeros("Weapon", [clique[k] for k in ("start", "end", "force")])
    assert achada is not None and achada[0].chave == "clique-mouse"


class _AltoFalanteH25:
    def __init__(self) -> None:
        self.corpo: list[tuple[str, Any]] = []

    def tocar_o_corpo(self, uniq: str, amostras: Any, *, fonte: str = "") -> bool:
        self.corpo.append((uniq, amostras))
        return True


def _passo_h25(monkeypatch: pytest.MonkeyPatch, estilo: str) -> tuple[tv.Passo, _AltoFalanteH25]:
    alto = _AltoFalanteH25()
    monkeypatch.setattr(tv, "estilo_ativo", lambda _d: estilo)
    passo = tv.Passo(SimpleNamespace(_alto_falante_subsystem=alto), tv.TatoVivo([]))
    passo.motor.escolhas = {u.replace(":", ""): fh.DO_ESTILO for u in QUATRO_H25}
    return passo, alto


def _vpad(fraco: int, forte: int) -> Any:
    return SimpleNamespace(ff_last_sent=(fraco, forte))


def _rodar_o_motor_de_epoca(
    passo: tv.Passo, nivel: tuple[int, int], segundos: float, desde: float = 0.0,
    quais: tuple[str, ...] = QUATRO_H25,
) -> float:
    receita = tv.Receita(motor_de_epoca_escolhido=True)
    t = desde
    while t < desde + segundos:
        passo._agora_da_continua = t
        passo._levar_o_motor_de_epoca(receita, quais, lambda _u: JOGO_LIVRE,
                                      lambda _u: _vpad(*nivel))
        t += tv.INTERVALO_S
    return t


def test_o_motor_de_epoca_e_mudo_sem_rumble_e_toca_com_rumble_nos_quatro(
        monkeypatch: pytest.MonkeyPatch) -> None:
    passo, alto = _passo_h25(monkeypatch, "retro")
    _rodar_o_motor_de_epoca(passo, (0, 0), 1.0)
    assert alto.corpo == []

    t = _rodar_o_motor_de_epoca(passo, (0, 200), 1.0)
    assert {uniq for uniq, _ in alto.corpo} == set(QUATRO_H25)
    assert max(abs(x) for _, a in alto.corpo for x in a) > 0.02
    assert max(abs(x) for _, a in alto.corpo for x in a) <= fh.TETO_DO_CORPO + 1e-9

    t = _rodar_o_motor_de_epoca(passo, (0, 0), 2.0, desde=t)
    assert not passo._motores_de_epoca
    antes = len(alto.corpo)
    _rodar_o_motor_de_epoca(passo, (0, 0), 0.5, desde=t)
    assert len(alto.corpo) == antes


def test_o_motor_de_epoca_so_toca_no_estilo_que_o_pede(monkeypatch: pytest.MonkeyPatch) -> None:
    passo, alto = _passo_h25(monkeypatch, "acao")
    _rodar_o_motor_de_epoca(passo, (0, 255), 0.5)
    assert alto.corpo == []


def test_o_grao_toca_sem_aperto_e_sem_parar_nos_quatro(monkeypatch: pytest.MonkeyPatch) -> None:
    passo, alto = _passo_h25(monkeypatch, "simulacao")
    receita = tv.Receita(grao_escolhido=True)
    t = 0.0
    while t < 1.0:
        passo._agora_da_continua = t
        passo._levar_o_grao(receita, QUATRO_H25, lambda _u: JOGO_LIVRE)
        t += tv.INTERVALO_S
    assert {uniq for uniq, _ in alto.corpo} == set(QUATRO_H25)
    amostras = [x for uniq, a in alto.corpo if uniq == AZUL for x in a]
    assert len(amostras) >= fh.TAXA * 0.9
    pico = max(abs(x) for x in amostras)
    assert 0.05 < pico <= fh.TETO_DO_CORPO
    assert sum(1 for x in amostras if abs(x) < 1e-6) > len(amostras) * 0.2


def test_o_grao_cala_na_bateria_longa(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tv, "_controle_na_economia", lambda _u: True)
    passo, alto = _passo_h25(monkeypatch, "simulacao")
    passo._agora_da_continua = 0.0
    passo._levar_o_grao(tv.Receita(grao_escolhido=True), QUATRO_H25, lambda _u: JOGO_LIVRE)
    assert alto.corpo == []


class _Toques:
    def __init__(self) -> None:
        self.feitos: list[tuple[Any, ...]] = []

    def __call__(self, *args: Any) -> bool:
        self.feitos.append(args)
        return True


def _golpe(estilo: str, energia: float, uniq: str = AZUL) -> _Toques:
    toques = _Toques()
    motor = tv.TatoVivo([tv.AtuadorDaHaptica(
        toques, None, lambda _u: fh.DO_ESTILO, lambda: estilo, lambda _u: False)])
    motor.anotar(tv.Evento(0.0, uniq, tv.TIPO_RUMBLE, tv.LADO_ESQUERDO, energia))
    motor.tique(1.0, lambda _u: JOGO_LIVRE, tv.Receita(vibracao_por_tiro=True))
    return toques


@pytest.mark.parametrize("uniq", QUATRO_H25)
def test_o_eco_toca_so_no_golpe_forte(uniq: str) -> None:
    assert _golpe("souls", 1.0, uniq).feitos[0][4] == fh.ECO
    assert _golpe("souls", tv.ECO_A_PARTIR_DE, uniq).feitos[0][4] == fh.ECO
    assert _golpe("souls", 0.3, uniq).feitos[0][4] == fh.IMPACTO


def test_o_eco_tem_a_cauda_grave_e_o_impacto_nao() -> None:
    eco = fh.amostras(fh.ECO, 1.0, 40)
    impacto = fh.amostras(fh.IMPACTO, 1.0, 40)
    assert len(eco) - len(impacto) >= fh.TAXA * 0.25
    assert eco[-1] == 0.0


def _onda_do_furtivo(eventos: list[tv.Evento]) -> list[tuple[float, str, bytes]]:
    escritas: list[tuple[float, str, bytes]] = []
    relogio = [0.0]

    def escrever(_u: str, disco: str, bloco: bytes) -> bool:
        escritas.append((relogio[0], disco, bloco))
        return True

    def devolver(_u: str) -> bool:
        escritas.append((relogio[0], "volta", b""))
        return True

    atuador = tv.AtuadorDoPadraoNoGatilho(
        escrever,
        devolver,
        lambda _u: pv.padrao_no_gatilho(pv.DO_ESTILO, "furtivo"),
        lambda _u: 1.0,
        lambda: "furtivo",
    )
    motor = tv.TatoVivo([atuador])
    quais = tuple({e.uniq for e in eventos}) or (AZUL,)
    pendentes = sorted(eventos, key=lambda e: e.instante)
    t = 0.0
    while t <= 6.0:
        relogio[0] = t
        while pendentes and pendentes[0].instante <= t:
            motor.anotar(pendentes.pop(0))
        motor.tique(t, lambda _u: JOGO_LIVRE, tv.Receita(padroes_escolhidos=True), uniqs=quais)
        t += tv.INTERVALO_S
    return escritas


@pytest.mark.parametrize("uniq", QUATRO_H25)
def test_a_onda_do_furtivo_toca_ao_soltar_o_l2_segurado_e_nao_ao_apertar(uniq: str) -> None:
    apertou = tv.Evento(0.5, uniq, tv.TIPO_DEDO, tv.LADO_ESQUERDO, 1.0)
    assert pv.padrao_no_gatilho(pv.DO_ESTILO, "furtivo") == "onda"
    assert pv.padrao_que_vale(pv.DO_ESTILO, "furtivo") is None
    assert _onda_do_furtivo([apertou]) == []

    solta_cedo = tv.Evento(1.0, uniq, tv.TIPO_SOLTA, tv.LADO_ESQUERDO, 1.0, None, 1.9)
    assert _onda_do_furtivo([apertou, solta_cedo]) == []

    solta_no_r2 = tv.Evento(3.0, uniq, tv.TIPO_SOLTA, tv.LADO_DIREITO, 1.0, None, 2.5)
    assert _onda_do_furtivo([solta_no_r2]) == []

    solta = tv.Evento(2.6, uniq, tv.TIPO_SOLTA, tv.LADO_ESQUERDO, 1.0, None, 2.1)
    escritas = _onda_do_furtivo([apertou, solta])
    assert escritas
    assert min(t for t, _d, _b in escritas) >= 2.6 - 1e-9
    assert {d for _t, d, _b in escritas[:-1]} == {"left"}
    assert escritas[-1][1] == "volta"


def test_a_regra_da_soltura_e_so_do_furtivo_e_so_da_onda() -> None:
    assert pv.na_soltura_do_estilo("onda", "furtivo") == pv.NaSoltura(2.0, "esquerdo")
    assert pv.na_soltura_do_estilo("onda", "aventura") is None
    assert pv.na_soltura_do_estilo("batida", "furtivo") is None
    assert pv.na_soltura_do_estilo("onda", None) is None


def _perfil_h25() -> Profile:
    return Profile(name="regua", match=MatchAny(), leds=LedsConfig())


class _Barra:
    def __init__(self) -> None:
        self.escritos: list[tuple[float, str, tuple[int, int, int]]] = []
        self.soltos: list[str] = []
        self.relogio = 0.0

    def laco(self) -> luz.LuzAnimada:
        return luz.LuzAnimada(
            lambda u, c: self.escritos.append((self.relogio, u, c)), self.soltos.append)

    def de(self, uniq: str) -> list[tuple[float, tuple[int, int, int]]]:
        return [(t, c) for t, u, c in self.escritos if u == uniq]


class _MesaH25:
    def __init__(self) -> None:
        self.l2 = dict.fromkeys(QUATRO_H25, 0)
        self.r2 = dict.fromkeys(QUATRO_H25, 0)
        self.carga: dict[str, tuple[int | None, str | None]] = dict.fromkeys(
            QUATRO_H25, (80, "descarregando"))

    def daemon(self) -> Any:
        pad = SimpleNamespace(backend="uhid", visto_ha_s={}, game_open=False)

        def descrever() -> list[dict[str, Any]]:
            return [{"uniq": u, "battery_pct": p, "battery_state": s}
                    for u, (p, s) in self.carga.items()]

        controller = SimpleNamespace(
            primary_uniq=AZUL, repinturas_da_luz=0, describe_controllers=descrever,
            resolved_led_for=lambda uniq: COR_DE_H25[uniq])
        jogadores = {
            u: SimpleNamespace(
                reader=SimpleNamespace(snapshot=lambda u=u: SimpleNamespace(
                    l2_raw=self.l2[u], r2_raw=self.r2[u])),
                vpad=pad, motion_reader=None)
            for u in QUATRO_H25[1:]
        }
        daemon = SimpleNamespace(
            controller=controller, _gamepad_device=pad, display_authority="unknown",
            _coop_manager=SimpleNamespace(_players=jogadores),
            store=SimpleNamespace(active_profile="regua"))
        daemon._last_state = None
        return daemon


def _passo_da_luz(
    monkeypatch: pytest.MonkeyPatch, mesa: _MesaH25, estilo: str,
) -> tuple[luz.Passo, _Barra, Any]:
    barra = _Barra()
    daemon = mesa.daemon()
    monkeypatch.setattr(luz, "perfil_ativo", lambda _d: _perfil_h25())
    monkeypatch.setattr(luz, "estilo_ativo", lambda _d: estilo)
    passo = luz.Passo(daemon, barra.laco())
    return passo, barra, daemon


def _girar(passo: luz.Passo, barra: _Barra, mesa: _MesaH25, daemon: Any, desde: float,
           segundos: float, passo_s: float = 0.05) -> float:
    t = desde
    while t < desde + segundos - 1e-9:
        barra.relogio = t
        daemon._last_state = SimpleNamespace(l2_raw=mesa.l2[AZUL], r2_raw=mesa.r2[AZUL])
        passo(t)
        t += passo_s
    return t


def _brilho_do_quadro(quadro: tuple[int, int, int], cor: tuple[int, int, int]) -> float:
    canal = max(range(3), key=lambda i: cor[i])
    return quadro[canal] / cor[canal]


def _quadro(cor: tuple[int, int, int], brilho: float) -> tuple[int, int, int]:
    r, g, b = luz.cor_com_o_brilho(cor, brilho)
    return (r, g, b)


def test_o_acende_segue_o_curso_do_gatilho_na_cor_de_cada_um_dos_quatro(
        monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _MesaH25()
    passo, barra, daemon = _passo_da_luz(monkeypatch, mesa, "corrida")
    t = _girar(passo, barra, mesa, daemon, 0.0, 0.5)
    for u in QUATRO_H25:
        assert barra.de(u)[-1][1] == _quadro(COR_DE_H25[u], el.PISO_DO_ACENDE)
    for apertado in QUATRO_H25:
        mesa.r2[apertado] = 255
        mesa.l2[apertado] = 0
        t = _girar(passo, barra, mesa, daemon, t, 1.0)
        for u in QUATRO_H25:
            quadro = barra.de(u)[-1][1]
            esperado = 1.0 if u == apertado else el.PISO_DO_ACENDE
            assert quadro == _quadro(COR_DE_H25[u], esperado)
            assert max(range(3), key=lambda i: quadro[i]) == max(
                range(3), key=lambda i: COR_DE_H25[u][i])
        mesa.r2[apertado] = 0
        t = _girar(passo, barra, mesa, daemon, t, 1.0)


def _vaivens(brilhos: list[float]) -> int:
    picos, subindo = 0, False
    for antes, depois in pairwise(brilhos):
        if depois > antes + 1e-9:
            subindo = True
        elif depois < antes - 1e-9 and subindo:
            picos += 1
            subindo = False
    return picos


def test_o_acende_nunca_passa_de_tres_vaivens_por_segundo_por_mais_que_o_dedo_bata() -> None:
    passo_s = 1.0 / 60.0
    for fase in (0, 1):
        acende, brilhos = el.BrilhoDoAcende(float(fase)), []
        for tique in range(600):
            curso = 1.0 if (tique + fase) % 2 == 0 else 0.0
            brilhos.append(acende.andar(curso, tique * passo_s))
        assert _vaivens(brilhos) <= 3 * 10 + 1
        assert min(brilhos) >= el.PISO_DO_ACENDE - 1e-9 and max(brilhos) <= 1.0 + 1e-9
    assert pytest.approx(2 * (1 - el.PISO_DO_ACENDE) * 3) == el.TETO_DO_ACENDE_POR_S


def test_o_acende_segue_o_dedo_que_nao_bate_sem_atraso_de_virada() -> None:
    acende, t, brilhos = el.BrilhoDoAcende(0.0), 0.0, []
    for curso in (0.0, 1.0, 1.0, 0.0):
        for _ in range(30):
            brilhos.append(acende.andar(curso, t))
            t += 1.0 / 60.0
    assert max(brilhos) == pytest.approx(1.0)
    assert brilhos[-1] == pytest.approx(el.PISO_DO_ACENDE)
    assert _vaivens(brilhos) == 1


def test_o_acende_calado_na_economia_e_com_o_brilho_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _MesaH25()
    passo, barra, daemon = _passo_da_luz(monkeypatch, mesa, "corrida")
    monkeypatch.setattr(luz, "economia_da_mesa", lambda: True)
    _girar(passo, barra, mesa, daemon, 0.0, 1.0)
    assert barra.escritos == []


def _lampejos_por_segundo(brilhos: list[float], duracao_s: float) -> float:
    meio = (max(brilhos) + min(brilhos)) / 2
    return sum(1 for a, b in pairwise(brilhos) if a < meio <= b) / duracao_s


def test_a_bateria_so_respira_com_a_carga_baixa_e_fora_do_cabo(
        monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _MesaH25()
    passo, barra, daemon = _passo_da_luz(monkeypatch, mesa, "maratona")
    t = _girar(passo, barra, mesa, daemon, 0.0, 6.0, passo_s=0.1)
    assert barra.escritos == []

    mesa.carga[VERMELHO] = (20, "descarregando")
    mesa.carga[ROXO] = (20, "carregando")
    mesa.carga[BRANCO_H25] = (100, "cheio")
    t0 = t
    t = _girar(passo, barra, mesa, daemon, t, 12.0, passo_s=0.1)
    assert barra.de(AZUL) == [] and barra.de(BRANCO_H25) == []
    assert barra.de(ROXO) == []
    quadros = barra.de(VERMELHO)
    assert len(quadros) > 10
    assert all(max(range(3), key=lambda i: c[i]) == 0 for _t, c in quadros)
    brilhos = [_brilho_do_quadro(c, COR_DE_H25[VERMELHO]) for _t, c in quadros]
    assert max(brilhos) - min(brilhos) > 0.3
    assert _lampejos_por_segundo(brilhos, t - t0) <= el.TETO_DO_PISCAR_HZ
    assert _lampejos_por_segundo(brilhos, t - t0) < 1.0
    inicio = quadros[0][0]
    respirar = EfeitoDaLuz("respirar", (COR_DE_H25[VERMELHO],), el.RITMO_DA_BATERIA)
    assert (all(c == _quadro(el.cor_no_instante(respirar, t_ - inicio), 1.0) for t_, c in quadros))

    mesa.carga[VERMELHO] = (20, "carregando")
    _girar(passo, barra, mesa, daemon, t, 6.0, passo_s=0.1)
    assert barra.soltos[-1:] == [VERMELHO]


def test_nenhuma_luz_nova_passa_do_teto_de_lampejos() -> None:
    assert el.TETO_DO_PISCAR_HZ == 3.0
    receita_acende = ej.POR_CHAVE["corrida"].receita_invisivel
    receita_bateria = ej.POR_CHAVE["maratona"].receita_invisivel
    assert receita_acende is not None and receita_bateria is not None
    assert receita_acende.luz_por_segundo <= ej.TETO_DO_PISCAR
    assert receita_bateria.luz_por_segundo <= ej.TETO_DO_PISCAR
    assert el.RITMO_DA_BATERIA <= 2


def test_o_perfil_que_pede_luz_vence_a_do_estilo(monkeypatch: pytest.MonkeyPatch) -> None:
    mesa = _MesaH25()
    passo, barra, daemon = _passo_da_luz(monkeypatch, mesa, "corrida")
    com_efeito = Profile(name="regua", match=MatchAny(), leds=LedsConfig(efeito="piscar;FF0000;2"))
    monkeypatch.setattr(luz, "perfil_ativo", lambda _d: com_efeito)
    mesa.r2[AZUL] = 255
    _girar(passo, barra, mesa, daemon, 0.0, 2.0)
    assert barra.escritos
    assert all(c in ((255, 0, 0), (0, 0, 0)) or c[0] >= 0 for _t, _u, c in barra.escritos)
    assert all(c[1] == 0 and c[2] == 0 for _t, _u, c in barra.escritos)


FRENTE_NOVA = {"golpe-falha": {"luta"}, "golpe-aparo": {"souls"}, "travar-esgotado": {"souls"}}


@pytest.mark.parametrize(("chave", "estilos"), sorted(FRENTE_NOVA.items()))
def test_as_tres_imersoes_novas_estao_na_frente_do_estilo_que_a_pagina_pede(
        chave: str, estilos: set[str]) -> None:
    imersao = next((i for i in ei.IMERSOES if i.chave == chave), None)
    assert imersao is not None
    assert " · " in imersao.rotulo
    assert set(imersao.na_frente) == estilos


def test_cada_estilo_segue_com_um_a_cinco_na_frente() -> None:
    for e in ej.DE_FABRICA:
        da_frente = [i.chave for i in ei.IMERSOES if e.chave in i.na_frente]
        assert 1 <= len(da_frente) <= 5


def test_o_golpe_falha_e_so_um_momento_que_o_jogo_apaga() -> None:
    falha = next(i for i in ei.IMERSOES if i.chave == "golpe-falha")
    assert falha.momentos and falha.momentos[0].modo == "Off"
    assert falha.momentos[0].quando == "ao_apertar"
    assert ei.ajustes_da_imersao(falha, "Weapon") is not None


def test_as_tres_formas_novas_entram_na_lista_da_tela_no_bloco_b() -> None:
    assert {fh.ECO, fh.GRAO, fh.MOTOR_DE_EPOCA} <= set(fh.ESCOLHAS)
    assert set(fh.CONTINUAS) == {fh.SOM_NO_CORPO, fh.GRAO, fh.MOTOR_DE_EPOCA}


def _proc_de_mentira(raiz: pathlib.Path, processos: dict[int, bool]) -> pathlib.Path:
    base = raiz / "proc"
    for pid, e_jogo in processos.items():
        d = base / str(pid)
        d.mkdir(parents=True, exist_ok=True)
        env = f"{ENV_DO_JOGO}=/algum/prefixo\0HOME=/x\0" if e_jogo else "HOME=/x\0"
        (d / "environ").write_bytes(env.encode("utf-8"))
    return base


class TestOSinalDosPids:
    def test_so_e_jogo_quem_tem_a_env_do_proton(self, tmp_path):
        base = _proc_de_mentira(tmp_path, {11: True, 22: False})
        assert pids_de_jogo(base) == {11}

    def test_proc_ilegivel_nao_vira_jogo(self, tmp_path):
        assert pids_de_jogo(tmp_path / "nao-existe") == set()


class TestONaoHaPortaoDeQuemMexe:
    def _corpo(self) -> str:
        fonte = pathlib.Path(
            "src/hefesto_dualsense4unix/daemon/subsystems/alto_falante.py"
        ).read_text(encoding="utf-8")
        corpo = fonte[fonte.index("def _casar_as_pontes") :]
        return corpo[: corpo.index("\n    def ", 1)]

    def test_a_volta_nao_consulta_quem_joga(self) -> None:
        corpo = self._corpo()
        assert "este_joga" not in corpo
        assert "_quem_mexeu_na_partida" not in corpo
        assert "self._quem_o_jogo_le(controles)" not in corpo

    def test_a_haptica_no_fio_exige_so_o_canal_aberto_e_o_ganho(self) -> None:
        corpo = self._corpo()
        i = corpo.index("leva = bool(")
        condicao = corpo[i : corpo.index("\n", i)]
        assert "endpoint_aberto" in condicao
        assert "este_joga" not in condicao
        assert "som_toca" not in condicao


SERVICO = "0::/user.slice/user-1000.slice/user@1000.service/session.slice/{}.service\n"


APP = "0::/user.slice/user-1000.slice/user@1000.service/app.slice/app-{}-1.scope\n"


class _Maquina:
    def __init__(self, raiz: pathlib.Path) -> None:
        self.raiz = raiz
        self.proc, self.sys, self.dev = raiz / "proc", raiz / "sys", raiz / "dev"
        self.proc.mkdir(parents=True)
        self.proximo = 500
        self.pad = self._hidraw("hidraw7", "HID_PHYS=hefesto-vpad-1\nHID_UNIQ=02:fe:00:00:00:01\n")
        self.fisico = self._hidraw("hidraw2", "HID_PHYS=usb-0000:00:14.0-1/input3\n"
                                   "HID_UNIQ=aa:bb:cc:00:00:01\n")

    def _hidraw(self, no: str, uevent: str) -> pathlib.Path:
        (self.sys / "class/hidraw" / no / "device").mkdir(parents=True)
        (self.sys / "class/hidraw" / no / "device/uevent").write_text(uevent)
        self.dev.mkdir(exist_ok=True)
        (self.dev / no).write_bytes(b"")
        return self.dev / no

    def processo(
        self, comm: str, cmdline: str, *nos: pathlib.Path, cgroup: str = "", pid: int = 0
    ) -> int:
        pid = pid or self.proximo
        self.proximo += 1
        pasta = self.proc / str(pid)
        (pasta / "fd").mkdir(parents=True)
        (pasta / "comm").write_text(comm + "\n")
        (pasta / "cmdline").write_bytes(cmdline.replace(" ", "\0").encode() + b"\0")
        (pasta / "environ").write_bytes(b"HOME=/x\0")
        (pasta / "cgroup").write_text(cgroup)
        (pasta / "stat").write_text(f"{pid} ({comm}) S 1 {pid}\n")
        for n, no in enumerate(nos, start=3):
            (pasta / "fd" / str(n)).symlink_to(no)
        return pid

    def ha_jogo(self) -> bool:
        return qjl.ha_jogo_aberto(str(self.proc), str(self.sys), str(self.dev), meu_pid=1)


@pytest.fixture
def maquina(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> _Maquina:
    (tmp_path / "run").mkdir()
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setattr(qjl, "RAIZ_RUNTIME", str(tmp_path / "run"))
    return _Maquina(tmp_path)


class TestOJogoAbertoEmQualquerLancador:
    def test_o_emulador_sem_a_variavel_que_segura_o_pad_e_jogo(self, maquina: _Maquina) -> None:
        assert maquina.ha_jogo() is False
        maquina.processo("retroarch", "/usr/bin/retroarch -L snes9x", maquina.pad,
                         cgroup=APP.format("retroarch"))
        assert maquina.ha_jogo() is True

    def test_o_compositor_o_lancador_e_o_fundo_no_pad_nao_sao_jogo(
        self, maquina: _Maquina
    ) -> None:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as compositor:
            compositor.bind(str(maquina.raiz / "run" / "wayland-0"))
            compositor.listen()
            maquina.processo("kwin_wayland", "/usr/bin/kwin_wayland", maquina.pad, pid=os.getpid())
            maquina.processo("heroic", "/opt/Heroic/heroic", maquina.pad)
            maquina.processo("input-remapper-", "/usr/bin/python3 /usr/bin/input-remapper-gtk",
                             maquina.pad, cgroup=SERVICO.format("input-remapper"))
            assert maquina.ha_jogo() is False

    def test_o_jogo_no_controle_fisico_nao_e_o_pad_do_hefesto(self, maquina: _Maquina) -> None:
        maquina.processo("retroarch", "/usr/bin/retroarch", maquina.fisico)
        assert maquina.ha_jogo() is False

    def test_o_mouse_e_o_teclado_do_hefesto_nao_sao_pad(self, maquina: _Maquina) -> None:

        def evento(no: str, nome: str) -> pathlib.Path:
            (maquina.sys / "class/input" / no / "device").mkdir(parents=True)
            (maquina.sys / "class/input" / no / "device/name").write_text(nome + "\n")
            (maquina.dev / "input").mkdir(exist_ok=True)
            (maquina.dev / "input" / no).write_bytes(b"")
            return maquina.dev / "input" / no

        teclas = [evento(f"event{n}", nome) for n, nome in enumerate(
            (uinput_mouse.DEVICE_NAME, uinput_mouse.NOME_DO_CURSOR_DO_TOQUE), start=20)]
        pads = [evento(f"event{n}", nome) for n, nome in enumerate(
            (uinput_gamepad.XBOX360_NAME, uinput_gamepad.NINTENDO_PROCON_NAME), start=30)]
        maquina.processo("libinput", "libinput debug-events", *teclas)
        assert maquina.ha_jogo() is False
        achados = qjl.nos_dos_pads_virtuais(str(maquina.sys), str(maquina.dev)).values()
        assert sorted(achados) == sorted(map(str, [maquina.pad, *pads]))


_effective_mult_inline = _effective_mult


def _cfg(policy: str, custom_mult: float = 0.7) -> MagicMock:
    cfg = MagicMock()
    cfg.rumble_policy = policy
    cfg.rumble_policy_custom_mult = custom_mult
    return cfg


class TestEffectiveMultInline:
    def test_economia(self) -> None:
        mult, _, _ = _effective_mult_inline(_cfg("economia"), 80, 1.0, 0.7, 0.0)
        assert mult == pytest.approx(0.3)

    def test_balanceado(self) -> None:
        mult, _, _ = _effective_mult_inline(_cfg("balanceado"), 80, 1.0, 0.7, 0.0)
        assert mult == pytest.approx(RUMBLE_POLICY_MULT["balanceado"])

    def test_max(self) -> None:
        mult, _, _ = _effective_mult_inline(_cfg("max"), 80, 1.0, 0.7, 0.0)
        assert mult == pytest.approx(RUMBLE_POLICY_MULT["max"])

    def test_custom(self) -> None:
        mult, _, _ = _effective_mult_inline(_cfg("custom", 0.5), 80, 1.0, 0.7, 0.0)
        assert mult == pytest.approx(0.5)

    def test_auto_bateria_alta(self) -> None:
        mult, _, _ = _effective_mult_inline(_cfg("auto"), 80, 1.0, 0.7, 0.0)
        assert mult == pytest.approx(1.0)

    def test_auto_bateria_baixa(self) -> None:
        mult, _, _ = _effective_mult_inline(_cfg("auto"), 10, 1.0, 0.7, 0.0)
        assert mult == pytest.approx(0.3)

    def test_fallback_desconhecido(self) -> None:
        mult, _, _ = _effective_mult_inline(_cfg("desconhecido"), 50, 1.0, 0.7, 0.0)
        assert mult == pytest.approx(RUMBLE_POLICY_MULT["balanceado"])


class TestReassertRumble:
    def _make_daemon(
        self,
        rumble_active: tuple[int, int] | None,
        policy: str = "max",
    ) -> MagicMock:
        daemon = MagicMock()
        daemon.config = MagicMock()
        daemon.config.rumble_active = rumble_active
        daemon.config.rumble_policy = policy
        daemon.config.rumble_policy_custom_mult = 0.7
        daemon._last_auto_mult = 0.7
        daemon._last_auto_change_at = 0.0

        snap = MagicMock()
        snap.controller = MagicMock()
        snap.controller.battery_pct = 80
        daemon.store.snapshot.return_value = snap
        return daemon

    def test_noop_se_rumble_active_none(self) -> None:
        daemon = self._make_daemon(rumble_active=None)
        reassert_rumble(daemon, 1.0)
        daemon.controller.set_rumble.assert_not_called()

    def test_chama_set_rumble_com_valores_escalados(self) -> None:
        daemon = self._make_daemon(rumble_active=(100, 200), policy="max")
        reassert_rumble(daemon, 1.0)
        mult = RUMBLE_POLICY_MULT["max"]
        daemon.controller.set_rumble.assert_called_once_with(
            weak=min(255, round(100 * mult)), strong=min(255, round(200 * mult))
        )

    def test_aplica_politica_economia(self) -> None:
        daemon = self._make_daemon(rumble_active=(100, 200), policy="economia")
        reassert_rumble(daemon, 1.0)
        daemon.controller.set_rumble.assert_called_once_with(weak=30, strong=60)

    def test_clamp_resultado(self) -> None:
        daemon = self._make_daemon(rumble_active=(255, 255), policy="max")
        reassert_rumble(daemon, 1.0)
        daemon.controller.set_rumble.assert_called_once_with(weak=255, strong=255)

    def test_excecao_nao_lanca(self) -> None:
        daemon = self._make_daemon(rumble_active=(100, 200), policy="max")
        daemon.controller.set_rumble.side_effect = RuntimeError("falha HID")
        reassert_rumble(daemon, 1.0)


class _BackendDasDuasVias:
    def __init__(self) -> None:
        self.pelo_som: dict[str, bool] = {}

    def set_haptica_de_audio_for(self, uniq: str, ligada: bool) -> None:
        self.pelo_som[uniq] = ligada


def _o_motor_passa(sala: Mesa, uniq: str, *, pelo_som: bool, prazo_s: float = 5.0) -> None:
    portas = sala.sub._backend.pelo_som
    fim = time.monotonic() + prazo_s
    while portas.get(uniq) is not pelo_som and time.monotonic() < fim:
        if sala.sub._volta_pedida:
            sala.sub._volta_pedida = False
            sala.volta()
        time.sleep(0.005)
    assert portas == {uniq: pelo_som}


@pytest.mark.parametrize("nativo", [False, True], ids=["xbox", "nativo"])
def test_o_motor_so_sai_dos_bytes_enquanto_o_som_dele_sai_pela_ponte(
    sala: Mesa, nativo: bool
) -> None:
    uniq, vizinho = MESA[1], MESA[2]
    sala.sub._daemon = _daemon_h11(nativo=nativo)
    sala.sub._backend = backend = _BackendDasDuasVias()
    _o_som_toca_e_a_ponte_sobe(sala, vizinho)
    ponte = _o_som_toca_e_a_ponte_sobe(sala, uniq)
    sala.servidor.tocar(no_do(uniq), FORJA)
    sala.volta()
    sala.volta()
    assert ponte.le_a_haptica and sala.leva(uniq)
    assert backend.pelo_som == {}

    sala.sub._volta_pedida = False
    sala.fonte(no_do(uniq)).quadro = MOTOR
    _o_motor_passa(sala, uniq, pelo_som=True)

    vaga = SimpleNamespace(derrubar=False, cedendo=True, contar_escrita=lambda: None)
    ponte._bomba.vaga = vaga
    _o_motor_passa(sala, uniq, pelo_som=False)
    vaga.cedendo = False
    _o_motor_passa(sala, uniq, pelo_som=True)

    sala.servidor.fluxos = [(s, c) for s, c in sala.servidor.fluxos if s != no_do(uniq)]
    sala.fonte(no_do(uniq)).quadro = None
    sala.volta()
    assert backend.pelo_som == {uniq: False} and ponte.a_haptica_saiu() is False


@pytest.mark.parametrize("pede", [True, False], ids=["pedindo", "parado"])
def test_o_soluco_do_no_nao_cala_o_motor_enquanto_o_jogo_pede_vibracao(pede: bool) -> None:
    cheio, vazio = struct.pack("<4h", 0, 0, 20000, -20000), bytes(8)
    quadros = [cheio] * 2 + [vazio] * 12 + [cheio]
    fila = iter([q * af.QUADROS_POR_BLOCO_HAPTICO * 16 for q in quadros])
    bomba = af.BombaDeSomPeloRadio(
        fonte=lambda n: bytes(n), fonte_haptica=lambda _n: next(fila, b""),
        leva_a_haptica=True, so_com_sinal=True, pede_vibracao=lambda: pede,
    )
    bomba.a_haptica_saiu = True
    picos = []
    while (report := bomba.um_report()) is not None:
        if report:
            picos.append(bomba._com_vibracao is not None)
    assert picos and all(picos) is pede


def test_a_ponte_cobre_a_falha_curta_do_no_e_devolve_a_longa_aos_bytes() -> None:
    cheio, vazio = struct.pack("<4h", 0, 0, 20000, -20000), bytes(8)
    agora, pede, quadro, avisos = [100.0], [True], [cheio], []

    def haptica(_n: int) -> bytes:
        agora[0] += 0.02
        return quadro[0] * af.QUADROS_POR_BLOCO_HAPTICO

    bomba = af.BombaDeSomPeloRadio(
        fonte=lambda n: bytes(n), fonte_haptica=haptica, relogio=lambda: agora[0],
        leva_a_haptica=True, so_com_sinal=True, pede_vibracao=lambda: pede[0],
        ao_sair_a_haptica=lambda: avisos.append(agora[0]),
    )

    def vibra() -> bool:
        return bool(bomba.um_report())

    bomba.a_haptica_saiu = True
    assert vibra()
    quadro[0] = vazio
    comeco = agora[0]
    while vibra():
        assert agora[0] - comeco < 1
        assert (bomba._com_vibracao is None) is bool(avisos)
        assert (bomba._o_estado_do_quadro(b"x") is None) is bool(avisos)
    assert agora[0] - comeco == pytest.approx(0.32, abs=0.03)
    assert avisos == [pytest.approx(comeco + 0.18, abs=0.03)] and not bomba.a_haptica_saiu
    assert not vibra() and not vibra()

    bomba.a_haptica_saiu, pede[0] = True, False
    vibra()
    assert not vibra()
    pede[0], agora[0] = True, agora[0] + 5
    for _ in range(5):
        assert not vibra()
    assert bomba.a_haptica_saiu and len(avisos) == 1
    quadro[0] = cheio
    assert vibra()
    quadro[0], pede[0] = vazio, False
    vibra()
    for _ in range(af.BLOCOS_DA_CAUDA_DA_HAPTICA):
        assert not vibra()


def test_a_ponte_cobre_a_leitura_atrasada_sem_acumular_no_controle() -> None:
    cheio, agora, pede, escritos = struct.pack("<4h", 0, 0, 20000, -20000), [100.0], [True], []
    bomba = af.BombaDeSomPeloRadio(
        fonte=lambda n: bytes(n), fonte_haptica=lambda _n: cheio * af.QUADROS_POR_BLOCO_HAPTICO,
        relogio=lambda: agora[0], leva_a_haptica=True, so_com_sinal=True, seco=False,
        escritor=lambda r: escritos.append(r) or len(r), pede_vibracao=lambda: pede[0],
    )

    def toca(quantos: int) -> int:
        antes = len(escritos)
        for _ in range(quantos):
            if report := bomba.um_report():
                assert bomba.escrever(report)
        return len(escritos) - antes

    assert bomba.cobrir_o_atraso() is None and not escritos
    bomba.a_haptica_saiu = True
    assert toca(1) == 1 and bomba.cobrir_o_atraso() > 0 and len(escritos) == 1
    for _ in range(10):
        agora[0] += 2.1 * af.INTERVALO_DE_ENVIO_035 if len(escritos) == 1 else af.INTERVALO_DE_ENVIO_035
        assert bomba.cobrir_o_atraso() == af.INTERVALO_DE_ENVIO_035
    assert len(escritos) == 11
    assert toca(12) <= 6
    toca(20)
    assert bomba.cobrir_o_atraso() < 0.06
    pede[0] = False
    assert bomba.cobrir_o_atraso() is None


def test_o_laco_da_ponte_cobre_enquanto_espera_o_gravador() -> None:
    cheio, escritos, avisos = struct.pack("<4h", 0, 0, 20000, -20000), [], []
    leitura, escrita = os.pipe()
    fonte = af.fonte_sem_represa(leitura, teto=8000, alinhamento=8)
    ponte = af.PonteDeSomPorRadio(uniq=MESA[1], abrir_hidraw=lambda: None, fonte_de_pcm=bytes)
    ponte._bomba = bomba = af.BombaDeSomPeloRadio(
        fonte=bytes, fonte_haptica=fonte, leva_a_haptica=True, so_com_sinal=True, seco=False,
        escritor=lambda r: escritos.append(r) or len(r), pede_vibracao=lambda: True,
        ao_sair_a_haptica=lambda: avisos.append(len(escritos)),
    )
    bomba.a_haptica_saiu = True
    os.write(escrita, cheio * af.QUADROS_POR_BLOCO_HAPTICO)
    laco = threading.Thread(target=ponte._laco, args=(os.dup(leitura), threading.Event()), daemon=True)
    laco.start()
    try:
        fim = time.monotonic() + 5.0
        while not avisos and time.monotonic() < fim:
            time.sleep(0.01)
        assert avisos and avisos[0] > 1 and not bomba.a_haptica_saiu
    finally:
        os.close(escrita)
        laco.join(timeout=5.0)
        os.close(leitura)
    assert not laco.is_alive()


def test_no_radio_a_vibracao_so_vai_pela_ponte_depois_de_firme() -> None:
    cheio, vazio = struct.pack("<4h", 0, 0, 20000, -20000), bytes(8)
    agora, pede, quadro = [100.0], [True], [cheio]

    def haptica(_n: int) -> bytes:
        agora[0] += 0.02
        return quadro[0] * af.QUADROS_POR_BLOCO_HAPTICO * 16

    def nova() -> Any:
        return af.BombaDeSomPeloRadio(
            fonte=lambda n: bytes(n), fonte_haptica=haptica, relogio=lambda: agora[0],
            leva_a_haptica=True, so_com_sinal=True, pede_vibracao=lambda: pede[0],
        )

    bomba = nova()

    def ate_vibrar() -> float:
        comeco = agora[0]
        while not bomba.um_report() and agora[0] - comeco < 2:
            pass
        return agora[0] - comeco

    for falha in (0.0, 0.1):
        for _ in range(10):
            assert bomba.um_report() == b""
        agora[0] += falha
        quadro[0] = vazio if not falha else cheio
        assert bomba.um_report() == b""
        quadro[0] = cheio
        agora[0] += falha
    assert ate_vibrar() == pytest.approx(0.32, abs=0.03)
    bomba.a_haptica_saiu = True
    agora[0] += 5
    assert ate_vibrar() < 0.05
    pede[0], bomba = False, nova()
    assert ate_vibrar() < 0.05


def test_a_parada_do_motor_que_ja_vibra_pelo_som_nao_volta_aos_bytes() -> None:
    handle = _handle_com_as_duas_vias()
    marca = rep.VALID_FLAG0_COMPATIBLE_VIBRATION | rep.VALID_FLAG0_HAPTICS_SELECT
    assert handle._build_common(rumble_asserted=True)[0] & marca
    handle._haptica_de_audio = True
    for nivel in (200, 0):
        handle.leftMotor = handle.rightMotor = nivel
        comum = handle._build_common(rumble_asserted=True)
        assert not comum[0] & marca
        assert not comum[rep.COMMON_VALID_FLAG2] & rep.VALID_FLAG2_COMPATIBLE_VIBRATION2


def _handle_com_as_duas_vias() -> Any:
    from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger

    handle = bp._PinnedPyDualSense.__new__(bp._PinnedPyDualSense)
    handle.audio, handle.light = DSAudio(), DSLight()
    handle.triggerL, handle.triggerR = DSTrigger(), DSTrigger()
    handle.leftMotor = handle.rightMotor = 0
    handle._raw_trigger_left = handle._raw_trigger_right = None
    return handle


def test_o_motor_volta_aos_bytes_com_o_nivel_ja_reposto(mundo: _Mundo) -> None:
    uniq, eventos = _QUATRO[1], []
    backend = mundo.sub._backend = mundo.backend
    escrever = backend.set_rumble_for
    backend.set_rumble_for = lambda u, w, s: eventos.append((u, w, s)) or escrever(u, w, s)
    backend.set_haptica_de_audio_for = lambda u, ligada: eventos.append((u, ligada))
    controles = _no_radio_os_quatro(mundo)
    mundo.mesa.volta(*controles)
    mundo.rumble(uniq, 200, 200)
    mundo.mesa.volta(*controles)
    assert eventos[-2:] == [(uniq, True), (uniq, 0, 0)]
    eventos.clear()
    mundo.tocador(uniq).sair()
    mundo.mesa.volta(*controles)
    assert len(eventos) == 2 and eventos[1] == (uniq, False)
    assert eventos[0][0] == uniq and all(eventos[0][1:])
