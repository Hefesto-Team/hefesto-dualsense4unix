from __future__ import annotations

import asyncio
import sys
import types
from collections.abc import Callable, Iterable, Iterator, Mapping
from pathlib import Path
from types import MethodType, SimpleNamespace
from typing import Any, ClassVar, NamedTuple, cast
import pytest
from evdev import ecodes, ecodes as _ecodes_de_verdade
from pydantic import ValidationError
from hefesto_dualsense4unix.core import (
    backend_pydualsense as bp, escritor_cru as ec, evdev_reader, evdev_reader as er,
    evdev_reader as er_mod, o_dono_do_evento, o_modo_no_ar as modo, roteador_de_movimento as rot,
)
from hefesto_dualsense4unix.core.controller import ControllerState, TriggerEffect
from hefesto_dualsense4unix.core.evdev_reader import (
    BOTOES_DO_EDGE, BOTOES_DO_LEITOR, ESPECIE_EXTERNAL, EvdevReader, EvdevSnapshot,
    GamepadDescoberto, MotionSensorReader, PontoDeToque, TouchState,
)
from hefesto_dualsense4unix.core.virtual_motion import (
    CONTATOS_DO_TOQUE, REGISTRO, TAMANHO_DA_JANELA, TOQUE_INATIVO,
)
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig, _os_pads_por_alvo
from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub
from hefesto_dualsense4unix.daemon.subsystems import (
    coop as co, coop as coop_mod, external_identity as ei_mod, external_mask as em, gamepad as
    gamepad_mod, gamepad as gp, gamepad as gp_mod, hotkey, identity as id_mod,
)
from hefesto_dualsense4unix.integrations import (
    a_acl_do_login, cura_por_estrada, hidraw_broker_client as hbc, o_cabo_em_espera, pad_usb,
    ponte_tentativa, sinal_da_barra as sdb, uhid_gamepad, uhid_gamepad as uhid, virtual_pad,
    virtual_pad as vp,
)
from hefesto_dualsense4unix.integrations.uinput_gamepad import (
    BOTOES_POR_FLAVOR, BUTTON_TO_UINPUT, NINTENDO_VENDOR, UinputGamepad, XBOX360_NAME,
    XBOX360_PRODUCT, XBOX360_VENDOR,
)
from hefesto_dualsense4unix.integrations.virtual_pad import (
    CAMINHO_DUALSENSE, CAMINHO_XBOX, make_virtual_pad, mascara_no_jogo, motivo_da_degradacao,
)
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.profiles.schema import (
    ControllerOverrides, MatchAny, MatchCriteria, NASCIMENTO_DOS_CAMPOS, Profile,
    ProfileModeConfig, ProfileMovimentoConfig,
)
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.core.motor_do_no import MotorDoNo
from hefesto_dualsense4unix.daemon.subsystems import external_mask  # noqa: F401
from hefesto_dualsense4unix.daemon.subsystems.coop import (
    CoopManager, PEDIDO_DE_RECONECTAR, _CHAVE_DO_P1, _SecondaryPlayer, get_coop_manager,
    planejar_a_ordem, player_led_pattern as player_led_pattern_v39,
)
from hefesto_dualsense4unix.daemon.subsystems.identity import (
    CONTROLLERS_SCHEMA_VERSION, ControllerIdentityRegistry, SUFIXO_DO_ILEGIVEL,
    make_auto_output_provider, prazo_do_lugar_guardado,
)
from tests.unit.apoio_o_jogo_espera_a_carta_do_lugar_guardado import config_isolado  # noqa: F401
import errno
import itertools
import os
import time
from hefesto_dualsense4unix.broker import hidraw_broker as broker, hidraw_broker as hb
from tests.unit import (
    apoio_a_mesa_do_jogo_seguinte as _seguinte, apoio_o_ensaio_do_gadget as recusado,
    pactl_json_de_mentira as pj,
)
from tests.unit.apoio_o_ensaio_do_gadget import vudc_que_responde
from tests.unit.udev_de_mentira import usec_pela_pasta
from tests.unit.sysfs_de_entrada_de_mentira import publicar_no
import contextlib
import json
import re
from pydualsense.enums import ConnectionType, TriggerModes
from pydualsense.pydualsense import DSAudio, DSBattery, DSLight, DSState, DSTrigger, pydualsense
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.utils.maquina import (
    FRASE_SEM_PERMISSAO_DE_LER, MaquinaConfig, chave_do_acionador, fundir_declaracao,
)
from collections import deque
from hefesto_dualsense4unix.daemon.subsystems.gamepad import (
    EMU_APLICADO, EMU_BLOQUEADO_POR_JOGO, EMU_DESLIGADO, OP1QueNasce, controller_allows_uhid,
    o_pad_da_peca_muda_repousa, start_gamepad_emulation, stop_gamepad_emulation,
)
from hefesto_dualsense4unix.testing.fake_controller import (
    FakeController as FakeControllerV13, FakeController as FakeControllerV6,
)
from hefesto_dualsense4unix.utils import (
    escrita_inteira, memoria_dos_controles as m, sd_notify, session, session as session_mod,
    xdg_paths,
)
from hefesto_dualsense4unix.utils.session import (
    _GAMEPAD_DISABLED_FLAG_FILE, _GAMEPAD_EMULATION_FLAG_FILE, load_gamepad_emulation,
    save_gamepad_emulation,
)
import threading
from hefesto_dualsense4unix.daemon import (
    connection as conn, launch_env as le, lifecycle, protocolo_do_ipc,
)
from tests.unit.test_laco_do_servico import _Mesa, _PASSOS, _PRAZO_S, _SEM_ACL, _ate, _soltar
from hefesto_dualsense4unix.daemon.ipc_handlers import (
    COOP_SEMPRE_LIGADO_MOTIVO, IpcHandlersMixin, _NumeroAlvoAusenteError,
    _NumeroForaDaMesaError,
)
import dataclasses
import fnmatch
import subprocess
from hefesto_dualsense4unix.daemon.subsystems.external_identity import (
    ExternalIdentityRegistry, ExternalImuEnabler, ExternalLedSync, LED_MIN_INTERVAL_SEC,
)
from hefesto_dualsense4unix.daemon.subsystems.external_mask import vpad_ficou_para_tras
import inspect
from hefesto_dualsense4unix.core.backend_pydualsense import (
    PRIMARIO_RESERVA_SEC, PyDualSenseController,
)
from hefesto_dualsense4unix.core.led_control import player_led_pattern, player_slot_color
from tests.unit.apoio_backend_multi_controller import _FakeHandle, _null_evdev
from tests.unit.apoio_a_primeira_pintura_do_jogo_chega_ao_controle import (
    MACS, PID_DO_JOGO, _Proc, _abre_o_portao, _escreve, _espera_os_autores, _mesa, _numero,
    _o_que_vale, _pad,
)
import pathlib
import datetime as dt
import hashlib
import struct
from hefesto_dualsense4unix.core.numeros_da_sony import VENDOR_SONY
from hefesto_dualsense4unix.integrations.uhid_blueprint import canonical_blueprint
from tests.unit.apoio_o_broker_veste_o_pid_que_o_pad_pede import gravador  # noqa: F401
from tests.unit.apoio_uhid_replica import (
    _BLOCO_L, _BLOCO_R, _Sinks, _edge_report, _output_event, _pad_em_sessao,
)
from tests.unit.apoio_uhid_replica import fake_uhid  # noqa: F401
from tests.unit.apoio_coop_ensaio_de_queda_do_primario import (
    _LeitorDeSecundario as _LeitorDeSecundarioDoEnsaio,
)
from tests.unit.apoio_o_jogo_espera_a_carta_do_lugar_guardado import (
    MATRIZ, MesaDoJogo, Relogio, TRANSPORTES as VIAS_DO_JOGO, UNIQS, montar as montar_o_jogo,
)
import structlog
import shutil
import socket
from dataclasses import dataclass
from hefesto_dualsense4unix.core.o_modo_no_ar import AVISO, FALHA, OK, hora_do_pad, modo_contra_o_ar
from hefesto_dualsense4unix.integrations.uhid_gamepad import (
    DUALSENSE_VENDOR, HID_MAX_DESCRIPTOR_SIZE, UHID_GET_REPORT, UHID_GET_REPORT_REPLY,
    UHID_OUTPUT, UHID_SET_REPORT, UHID_SET_REPORT_REPLY, UHID_START, UhidDualSense,
    VPAD_PRODUCT, esperar_as_descidas, parar_fora_do_tique, player_mac, vpad_mac,
    vpad_macs_do_aparelho,
)
from hefesto_dualsense4unix.integrations.sinal_da_barra import (
    CONFIANCA_LIMPA, CONFIANCA_SUSPEITA, CartorioDoNascimento, Instancia, Leitura,
)
from tests.unit.apoio_o_p1_que_nasce_fora_do_tique_nasce_no_fio_de_nascimento import (
    _GUARDA_S, _Ipc, _PEDIDO, _Pad, _TIQUE_S, _ate as _ate_v26, _ninguem_esperou_o_p1, _no_laco,
    _respondeu_depois_do_pad, _soltar as _soltar_v25, _tique,
)
from tests.unit.apoio_o_p1_que_nasce_fora_do_tique_nasce_no_fio_de_nascimento import mesa  # noqa: F401
from hefesto_dualsense4unix.app import ipc_bridge
import functools
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.profiles import loader
from tests.unit.apoio_o_ensaio_do_gadget import (
    EnsaioDoGadget, IDENTIDADE, INTERFACE_DO_GADGET, Mesa, _EspiaoDoDiario,
)
from tests.unit.apoio_o_gadget_que_desce_no_tique_fala_com_o_broker_fora_dele import (
    ClienteLento, PRESO_S, _a_descida, _ate_a_queda, _fechar, _mesa as _mesa_v28,
)
from tests.unit.apoio_o_jogador_que_sai_nao_prende_o_tique_no_broker import _a_mesa_de_pe
from tests.unit.apoio_o_pad_que_nasce_pede_o_gadget_fora_do_tique import (
    TETO_DO_TIQUE_S, _guardar_o_lado_do_jogo, _tique as _tique_v28,
)
from tests.unit.apoio_dois_vpads_nunca_tem_o_mesmo_mac import (
    KernelDoHidPlaystation, kernel_de_mentira, mac_no_report,
)
from hefesto_dualsense4unix.core.physical_report_reader import REPOUSO_DO_MUDO_S
from tests.unit.apoio_o_reinicio_com_o_jogo_aberto_nasce_no_modo_do_jogo import (
    APPID, DO_USUARIO, FREESTYLE, JOGO, _config,
)
from tests.unit.apoio_o_reinicio_com_o_jogo_aberto_nasce_no_modo_do_jogo import _lar  # noqa: F401
import ast
from hefesto_dualsense4unix.integrations.a_acl_do_login import (
    esperar_a_acl_do_login, olhar_a_frente,
)
from tests.unit.apoio_o_buraco_de_quem_saiu_se_fecha_no_jogo import (
    MesaHonesta, _o_prazo_passa_e_o_usuario_renumera, montar_honesto,
)
import array
import fcntl
import stat
from tests.unit.uhid_de_mentira import trocar_o_os_do_uhid


_P1, _P2, _P3, _P4 = (
    "aa:bb:cc:00:00:01",
    "aa:bb:cc:00:00:02",
    "aa:bb:cc:00:00:03",
    "aa:bb:cc:00:00:04",
)


_LARGURA, _ALTURA = 1920, 1080


_DEDO_NO_CIMA = (640, 60)


_DEDO_NO_L1 = (1700, 200)


_DEDO_NO_L2 = (1700, 900)


_DEITADO = (0.0, 1.0, 0.0)


@pytest.fixture
def _registro_limpo() -> Iterator[None]:
    REGISTRO.limpar()
    yield
    REGISTRO.limpar()


def _inclinado(graus_para_a_frente = 0.0, graus_para_a_direita = 0.0) -> tuple[
    float, float, float
]:
    import math

    frente = math.radians(graus_para_a_frente)
    direita = math.radians(graus_para_a_direita)
    return (
        -math.sin(direita),
        math.cos(frente) * math.cos(direita),
        math.sin(frente) * math.cos(direita),
    )


def _toque(*dedos: tuple[int, int]) -> TouchState:
    pontos = tuple(
        PontoDeToque(slot=i, x=x, y=y, identidade=10 + i) for i, (x, y) in enumerate(dedos)
    )
    x, y = dedos[0] if dedos else (0, 0)
    return TouchState(
        touching=bool(dedos), x=x, y=y, largura=_LARGURA, altura=_ALTURA, pontos=pontos
    )


@pytest.mark.usefixtures("_registro_limpo")
class TestOPerfil:
    def test_nascem_sem_opiniao(self):
        secao = ProfileMovimentoConfig()
        assert secao.toque == "nenhum"
        assert "ProfileMovimentoConfig.toque" in NASCIMENTO_DOS_CAMPOS

    def test_o_perfil_de_ontem_sai_igual(self):
        mira = ProfileMovimentoConfig(destino="analogico_direito", sensibilidade=9)
        dump = mira.model_dump()
        assert "toque" not in dump
        volta = ProfileMovimentoConfig.model_validate(dump)
        assert volta == mira

    def test_quem_escreveu_leva_a_chave_inclusive_o_nenhum(self):
        assert ProfileMovimentoConfig(toque="nenhum").model_dump()["toque"] == "nenhum"

    def test_valor_desconhecido_e_recusado(self):
        with pytest.raises(ValidationError):
            ProfileMovimentoConfig(toque="gestos")

    def test_a_peca_sobrepoe_so_o_que_escreveu(self):
        mesa = ProfileMovimentoConfig(destino="analogico_direito", sensibilidade=8)
        peca = ProfileMovimentoConfig(toque="zonas")
        arranjo = rot.arranjo_da_peca(mesa, peca)
        assert arranjo.toque == "zonas"
        assert arranjo.destino == "analogico_direito" and arranjo.sensibilidade_h == 7


@pytest.mark.usefixtures("_registro_limpo")
class TestAsZonas:
    def _z(self, *dedos: tuple[int, int]) -> frozenset[str]:
        return rot.botoes_das_zonas(dedos, _LARGURA, _ALTURA)

    def test_cada_zona_aperta_o_seu_botao(self):
        assert self._z(_DEDO_NO_CIMA) == {"dpad_up"}
        assert self._z((640, 1020)) == {"dpad_down"}
        assert self._z((60, 540)) == {"dpad_left"}
        assert self._z((1220, 540)) == {"dpad_right"}
        assert self._z(_DEDO_NO_L1) == {"l1"}
        assert self._z(_DEDO_NO_L2) == {"l2_btn"}

    def test_o_miolo_do_direcional_nao_aperta_nada(self):
        assert self._z((640, 540)) == frozenset()
        assert self._z() == frozenset()

    def test_o_canto_e_diagonal(self):
        assert self._z((60, 60)) == {"dpad_up", "dpad_left"}

    def test_dois_dedos_duas_zonas(self):
        assert self._z(_DEDO_NO_CIMA, _DEDO_NO_L2) == {"dpad_up", "l2_btn"}

    def test_o_l2_fala_a_lingua_do_leitor(self):
        from hefesto_dualsense4unix.core.remapeamento_de_botao import GATILHOS

        assert GATILHOS["l2"] == rot.BOTAO_DA_ZONA_DE_BAIXO


@pytest.mark.usefixtures("_registro_limpo")
class TestODedo:
    def test_o_dedo_so_ancora_na_chegada(self):
        store = SimpleNamespace()
        assert rot.delta_do_toque(store, _P2, [(5, 100, 100)], 1.0) == (0, 0)
        assert rot.delta_do_toque(store, _P2, [(5, 130, 90)], 1.01) == (30, -10)

    def test_o_dedo_que_troca_nao_salta(self):
        store = SimpleNamespace()
        rot.delta_do_toque(store, _P2, [(5, 100, 100)], 1.0)
        assert rot.delta_do_toque(store, _P2, [(6, 1800, 900)], 1.01) == (0, 0)

    def test_o_segundo_dedo_nao_rouba_o_cursor(self):
        store = SimpleNamespace()
        rot.delta_do_toque(store, _P2, [(5, 100, 100)], 1.0)
        assert rot.delta_do_toque(store, _P2, [(9, 1800, 900), (5, 110, 100)], 1.01) == (10, 0)

    def test_levantar_zera(self):
        store = SimpleNamespace()
        rot.delta_do_toque(store, _P2, [(5, 100, 100)], 1.0)
        assert rot.delta_do_toque(store, _P2, [], 1.01) == (0, 0)
        assert rot.delta_do_toque(store, _P2, [(5, 900, 900)], 1.02) == (0, 0)

    def test_o_pixel_do_toque_e_o_da_navegacao(self):
        from hefesto_dualsense4unix.integrations.uinput_mouse import TOUCHPAD_SENSITIVITY

        assert rot.PIXELS_POR_UNIDADE_DO_TOQUE == TOUCHPAD_SENSITIVITY
        arranjo = rot.ArranjoDeMovimento(
            toque=rot.TOQUE_CURSOR, sensibilidade_h=8, sensibilidade_v=8)
        assert rot.pixels_do_toque(100, 0, arranjo) == (100 * TOUCHPAD_SENSITIVITY * 2, 0.0)


@pytest.mark.usefixtures("_registro_limpo")
class TestORoteador:
    def test_so_o_toque_entra_no_tique(self):
        store = SimpleNamespace()
        so_toque = rot.montar(ProfileMovimentoConfig(toque="zonas"))
        rot.definir_ativo(store, so_toque)
        assert rot.ativo(store) is so_toque
        assert not so_toque.ligado

    def test_a_peca_que_so_toca_entra_pela_peca(self):
        store = SimpleNamespace()
        rot.definir_ativo(store, None)
        rot.definir_por_peca(store, {_P3: rot.montar(ProfileMovimentoConfig(toque="zonas"))})
        mesa = rot.ativo(store)
        assert mesa is rot.SO_NAS_PECAS
        assert rot.da_peca(store, _P3, mesa) is not None
        assert rot.da_peca(store, _P2, mesa) is None

    def test_o_montar_recusa_o_que_nao_sabe(self):
        with pytest.raises(rot.ArranjoRecusadoError):
            rot.montar(SimpleNamespace(toque="gestos"))


@pytest.mark.usefixtures("_registro_limpo")
class TestOReportDoUhid:
    def _janela(self):
        janela = bytearray(range(1, TAMANHO_DA_JANELA + 1))
        for contato in CONTATOS_DO_TOQUE:
            janela[contato] = 0x05
        return bytes(janela)

    def test_o_dedo_roteado_sai(self):
        store = SimpleNamespace()
        rot.definir_ativo(store, rot.montar(ProfileMovimentoConfig(toque="zonas")))
        rot.definir_por_peca(store, {})
        rot.sincronizar_o_filtro(store)
        janela = self._janela()
        fora = REGISTRO.filtrar(_P2, janela)
        for contato in CONTATOS_DO_TOQUE:
            assert fora[contato] & TOQUE_INATIVO
            assert fora[contato] & 0x7F == 0x05
        assert fora[:12] == janela[:12]

    def test_sem_rota_a_janela_e_a_mesma(self):
        store = SimpleNamespace()
        rot.definir_ativo(store, rot.montar(ProfileMovimentoConfig()))
        rot.definir_por_peca(store, {})
        rot.sincronizar_o_filtro(store)
        janela = self._janela()
        assert REGISTRO.filtrar(_P2, janela) is janela


class _Relogio:
    def __init__(self):
        self.agora = 100.0

    def __call__(self):
        return self.agora


class _LeitorDeMovimento:
    def __init__(self, acel: tuple[float, float, float] = _DEITADO):
        self.acel = acel
        self.giro = (0.0, 0.0, 0.0)

    def start(self):
        return True

    def stop(self):
        pass

    def snapshot(self):
        return SimpleNamespace(x=self.giro[0], y=self.giro[1], z=self.giro[2])

    def consume_angulo(self) -> tuple[tuple[float, float, float], float]:
        x, y, z = self.giro
        return (x * 0.01, y * 0.01, z * 0.01), 0.01

    def accel_snapshot(self):
        return SimpleNamespace(x=self.acel[0], y=self.acel[1], z=self.acel[2])


class _LeitorDoToque:
    def __init__(self):
        self.estado = _toque()
        self.clique = False
        self.grab_state = "off"
        self.grabs: list[bool] = []

    def start(self):
        return True

    def stop(self):
        pass

    def touch_state(self) -> TouchState:
        return self.estado

    def regions_pressed(self) -> frozenset[str]:
        return frozenset({"touchpad_middle_press"}) if self.clique else frozenset()

    def set_grab(self, querido):
        self.grabs.append(querido)
        self.grab_state = "held" if querido else "off"
        return True


def _hub(
    movimento: dict[str, _LeitorDeMovimento],
    toques: dict[str, _LeitorDoToque],
    relogio: _Relogio | None = None,
) -> SensorHub:
    hub = SensorHub(
        motion_factory=lambda uniq, node: movimento[uniq],
        touch_factory=lambda uniq, node: toques[uniq],
        gamepad_factory=lambda uniq, node: _LeitorDeMovimento(),
        descobrir_motion=lambda: {u: Path(f"/dev/input/event-m-{u}") for u in movimento},
        descobrir_touch=lambda: {u: Path(f"/dev/input/event-t-{u}") for u in toques},
        descobrir_gamepad=dict,
        relogio=relogio,
        auto_manutencao=False,
    )
    hub._watch = SimpleNamespace(poll=lambda: False)
    return hub


@pytest.mark.usefixtures("_registro_limpo")
class TestOHub:
    def test_o_no_do_toque_fica_com_o_hefesto_enquanto_a_rota_anda(self):
        relogio = _Relogio()
        leitor = _LeitorDoToque()
        hub = _hub({}, {_P2: leitor}, relogio)
        assert hub.toque_da_peca(_P2) is None
        hub.reconciliar()
        leitor.estado = _toque(_DEDO_NO_CIMA)
        leitor.clique = True
        estado, clicado = hub.toque_da_peca(_P2)  # type: ignore[misc]
        assert estado.touching and clicado
        hub.reconciliar()
        assert leitor.grab_state == "held"
        relogio.agora += 3.0
        hub.reconciliar()
        assert leitor.grab_state == "off"

    def test_o_painel_que_so_olha_nao_graba(self):
        leitor = _LeitorDoToque()
        hub = _hub({}, {_P2: leitor})
        hub.leitura(_P2)
        hub.reconciliar()
        hub.leitura(_P2)
        hub.reconciliar()
        assert leitor.grabs == []

    def test_o_acelerometro_da_peca(self):
        hub = _hub({_P3: _LeitorDeMovimento(_inclinado(20.0))}, {})
        assert hub.aceleracao_do_movimento(_P3) is None
        hub.reconciliar()
        acel = hub.aceleracao_do_movimento(_P3)
        assert acel is not None and acel[2] > 0.3


class _AbsInfo(NamedTuple):
    value: int
    min: int
    max: int
    fuzz: int
    flat: int
    resolution: int


class _EC:
    EV_SYN, EV_KEY, EV_ABS, EV_FF, EV_UINPUT = 0x00, 0x01, 0x03, 0x15, 0x0101
    UI_FF_UPLOAD, UI_FF_ERASE = 1, 2
    ABS_X, ABS_Y, ABS_Z, ABS_RX, ABS_RY, ABS_RZ = 0x00, 0x01, 0x02, 0x03, 0x04, 0x05
    ABS_HAT0X, ABS_HAT0Y = 0x10, 0x11
    BTN_A = BTN_SOUTH = 0x130
    BTN_B = BTN_EAST = 0x131
    BTN_X = BTN_NORTH = 0x133
    BTN_Y = BTN_WEST = 0x134
    BTN_Z = 0x135
    BTN_TL, BTN_TR, BTN_TL2, BTN_TR2 = 0x136, 0x137, 0x138, 0x139
    BTN_SELECT, BTN_START, BTN_MODE = 0x13A, 0x13B, 0x13C
    BTN_THUMBL, BTN_THUMBR = 0x13D, 0x13E
    FF_RUMBLE, FF_PERIODIC, FF_SQUARE, FF_TRIANGLE, FF_SINE, FF_GAIN = (
        0x50, 0x51, 0x58, 0x59, 0x5A, 0x60)
    ecodes: ClassVar[dict[str, int]] = dict(_ecodes_de_verdade.ecodes)


class _NoGravado:
    criados: ClassVar[list[_NoGravado]] = []

    def __init__(self, events: dict[int, list[Any]], **kwargs):
        self.events = events
        self.kwargs = kwargs
        self.fd = -1
        self.escritas: list[tuple[int, int, int]] = []
        type(self).criados.append(self)

    def write(self, etype, code, value):
        self.escritas.append((etype, code, value))

    def syn(self):
        return

    def close(self):
        return

    def read_one(self):
        return None

    def ultimo(self, etype, code) -> int | None:
        valores = [v for t, c, v in self.escritas if t == etype and c == code]
        return valores[-1] if valores else None


@pytest.fixture
def _evdev_que_grava(monkeypatch: pytest.MonkeyPatch):
    _NoGravado.criados = []
    mod = types.ModuleType("evdev")
    mod.UInput = _NoGravado  # type: ignore[attr-defined]
    mod.AbsInfo = _AbsInfo  # type: ignore[attr-defined]
    mod.ecodes = _EC  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "evdev", mod)
    monkeypatch.setattr(uhid_gamepad, "uhid_available", lambda: False)


def _mesa_de_verdade(tmp_path: Path, hub: SensorHub, perfil: Profile) -> tuple[Daemon, IpcServer]:
    controle = FakeController(transport="bt")
    controle.primary_uniq = _P1  # type: ignore[attr-defined]
    daemon = Daemon(controller=controle)
    gerente = ProfileManager(controller=controle, store=daemon.store)
    servidor = IpcServer(
        controller=controle,
        store=daemon.store,
        profile_manager=gerente,
        socket_path=tmp_path / "toque.sock",
        daemon=daemon,
    )
    servidor._sensor_hub = hub
    daemon._ipc_server = servidor
    gerente.apply_movimento(perfil)
    return daemon, servidor


def _estado() -> ControllerState:
    return ControllerState(
        battery_pct=100, l2_raw=0, r2_raw=0, connected=True, transport="bt"  # type: ignore[arg-type]
    )


class _CursorDeMentira:
    def __init__(self):
        self.movimentos: list[tuple[float, float]] = []
        self.cliques: list[tuple[str, bool]] = []
        self.parado = False

    def definir_ajuste(self, ajuste, epoca = 0):
        pass

    def ajudar(self, peca, botoes, l2, r2, da_abertura = ()):
        pass

    def mover(self, px, py, peca: str | None = None):
        self.movimentos.append((px, py))

    def clicar(self, peca, apertado):
        self.cliques.append((peca, apertado))

    def stop(self):
        self.parado = True


@pytest.mark.usefixtures("_registro_limpo")
class TestOP1NoModoXbox:
    def _tiques(
        self, monkeypatch: pytest.MonkeyPatch, daemon: Daemon, hub: SensorHub
    ) -> _NoGravado:
        monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
        monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
        pad = make_virtual_pad("dualsense", identity=_P1, caminho=CAMINHO_XBOX)
        assert pad is not None
        no = pad._device  # type: ignore[attr-defined]
        assert isinstance(no, _NoGravado)
        assert (int(no.kwargs["vendor"]), int(no.kwargs["product"])) == (
            XBOX360_VENDOR, XBOX360_PRODUCT)
        daemon._gamepad_device = pad
        gp.dispatch_gamepad(daemon, _estado(), frozenset())
        hub.reconciliar()
        gp.dispatch_gamepad(daemon, _estado(), frozenset())
        return no

    def test_a_zona_chega_ao_xbox_360(self, monkeypatch, tmp_path, _evdev_que_grava):
        toque = _LeitorDoToque()
        toque.estado = _toque(_DEDO_NO_CIMA, _DEDO_NO_L2)
        hub = _hub({}, {_P1: toque})
        perfil = Profile(
            name="Zonas", match=MatchAny(type="any"),
            movimento=ProfileMovimentoConfig(toque="zonas"),
        )
        daemon, _ = _mesa_de_verdade(tmp_path, hub, perfil)
        no = self._tiques(monkeypatch, daemon, hub)
        try:
            assert no.ultimo(_EC.EV_ABS, _EC.ABS_HAT0Y) == -1
            assert no.ultimo(_EC.EV_ABS, _EC.ABS_Z) == 255
        finally:
            daemon._gamepad_device.stop()

    @pytest.mark.parametrize(("destino", "anda", "parado"), [
        ("analogico_esquerdo", _EC.ABS_X, _EC.ABS_RX),
        ("analogico_direito", _EC.ABS_RX, _EC.ABS_X),
    ])
    def test_o_giro_chega_ao_xbox_360(
        self, monkeypatch, tmp_path, _evdev_que_grava, destino, anda, parado
    ):
        movimento = _LeitorDeMovimento(_DEITADO)
        hub = _hub({_P1: movimento}, {})
        perfil = Profile(
            name="Girar", match=MatchAny(type="any"),
            movimento=ProfileMovimentoConfig(destino=destino),
        )
        daemon, _ = _mesa_de_verdade(tmp_path, hub, perfil)
        no = self._tiques(monkeypatch, daemon, hub)
        try:
            assert no.ultimo(_EC.EV_ABS, anda) in (None, 128)
            movimento.giro = (0.0, -180.0, 0.0)
            gp.dispatch_gamepad(daemon, _estado(), frozenset())
            assert (no.ultimo(_EC.EV_ABS, anda) or 128) > 128
            assert no.ultimo(_EC.EV_ABS, parado) in (None, 128)
        finally:
            daemon._gamepad_device.stop()

    def test_o_cursor_do_toque_nasce_e_sai_com_o_controle_virtual(
        self, monkeypatch, tmp_path, _evdev_que_grava
    ):
        criados: list[_CursorDeMentira] = []

        def _fabrica() -> _CursorDeMentira:
            cursor = _CursorDeMentira()
            cursor.start = lambda: True  # type: ignore[attr-defined]
            criados.append(cursor)
            return cursor

        from hefesto_dualsense4unix.integrations import uinput_mouse

        monkeypatch.setattr(uinput_mouse, "CursorDoToque", _fabrica)
        toque = _LeitorDoToque()
        hub = _hub({}, {_P1: toque})
        perfil = Profile(
            name="Cursor", match=MatchAny(type="any"),
            movimento=ProfileMovimentoConfig(toque="cursor", sensibilidade=6),
        )
        daemon, _ = _mesa_de_verdade(tmp_path, hub, perfil)
        self._tiques(monkeypatch, daemon, hub)
        toque.estado = _toque((500, 500))
        gp.dispatch_gamepad(daemon, _estado(), frozenset())
        toque.estado = _toque((600, 500))
        toque.clique = True
        gp.dispatch_gamepad(daemon, _estado(), frozenset())
        assert len(criados) == 1
        cursor = criados[0]
        assert cursor.movimentos and cursor.movimentos[-1][0] == pytest.approx(
            100 * rot.PIXELS_POR_UNIDADE_DO_TOQUE)
        assert (_P1, True) in cursor.cliques
        gp.stop_gamepad_emulation(daemon, persist=False)
        assert cursor.parado
        assert getattr(daemon, "_cursor_do_toque", None) is None


class _VpadDoJogador:
    def __init__(self):
        self.analog: list[dict[str, int]] = []
        self.buttons: list[frozenset[str]] = []

    def forward_analog(self, **kw):
        self.analog.append(kw)

    def forward_buttons(self, pressed: frozenset[str]):
        self.buttons.append(pressed)


class _LeitorDoJogador:
    def __init__(self):
        self.grab_state = "held"

    def snapshot(self):
        return SimpleNamespace(
            buttons_pressed=frozenset(), l2_raw=0, r2_raw=0, lx=128, ly=128, rx=128, ry=128
        )


def _mesa_dos_secundarios(
    monkeypatch: pytest.MonkeyPatch,
    arranjo: rot.ArranjoDeMovimento,
    hub,
) -> dict[str, _VpadDoJogador]:
    from hefesto_dualsense4unix.daemon.subsystems import coop as co
    from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager, _SecondaryPlayer

    store = SimpleNamespace(udp_trigger_thresholds=(0, 0))
    rot.definir_ativo(store, arranjo)
    daemon = SimpleNamespace(
        _ipc_server=SimpleNamespace(_garantir_sensor_hub=lambda: hub), store=store,
        _mouse_device=None,
    )
    daemon._garantir_sensor_hub = MethodType(Daemon._garantir_sensor_hub, daemon)
    gerente = CoopManager.__new__(CoopManager)
    gerente._daemon = daemon  # type: ignore[attr-defined]
    gerente._players = {}  # type: ignore[attr-defined]
    monkeypatch.setattr(co.CoopManager, "_recolher_os_cedidos", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_promote_pending", lambda self: None)
    vpads: dict[str, _VpadDoJogador] = {}
    for n, uniq in enumerate((_P2, _P3, _P4), start=2):
        vpad = _VpadDoJogador()
        vpads[uniq] = vpad
        gerente._players[uniq] = _SecondaryPlayer(  # type: ignore[attr-defined]
            identity=uniq, evdev_path=f"/dev/input/event{n}", reader=_LeitorDoJogador(),
            player_index=n, vpad=vpad,
        )
    gerente.forward_all()
    return vpads


@pytest.mark.usefixtures("_registro_limpo")
class TestOsJogadores2a4:
    def test_cada_jogador_aperta_a_propria_zona(self, monkeypatch):
        dedos = {_P2: _toque(_DEDO_NO_CIMA), _P3: _toque(), _P4: _toque(_DEDO_NO_L1)}

        class _HubDosToques:
            def toque_da_peca(self, uniq):
                return dedos[uniq], False

        vpads = _mesa_dos_secundarios(
            monkeypatch, rot.montar(ProfileMovimentoConfig(toque="zonas")), _HubDosToques()
        )
        assert "dpad_up" in vpads[_P2].buttons[0]
        assert vpads[_P3].buttons[0] == frozenset()
        assert "l1" in vpads[_P4].buttons[0]


@pytest.mark.usefixtures("_registro_limpo")
def test_o_l2_da_zona_liga_a_mira_de_quem_nao_alcanca_o_l2(monkeypatch):

    class _Hub:
        def velocidade_do_movimento(self, uniq):
            return (0.0, 150.0, 0.0)

        def aceleracao_do_movimento(self, uniq):
            return (0.0, 1.0, 0.0)

        def angulo_do_movimento(self, uniq):
            return ((0.0, 1.5, 0.0), 0.01)

        def toque_da_peca(self, uniq):
            return _toque(_DEDO_NO_L2), False

    monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    monkeypatch.setattr(gp, "primary_identity", lambda d: _P1)
    store = SimpleNamespace(udp_trigger_thresholds=(0, 0))
    rot.definir_ativo(
        store,
        rot.montar(ProfileMovimentoConfig(
            destino="analogico_direito", gatilho="l2", toque="zonas", sensibilidade_h=10)),
    )
    vpad = _VpadDoJogador()
    hub = _Hub()
    daemon = SimpleNamespace(
        _ipc_server=SimpleNamespace(_garantir_sensor_hub=lambda: hub), store=store,
        _gamepad_device=vpad, _mouse_device=None,
    )
    daemon._garantir_sensor_hub = MethodType(Daemon._garantir_sensor_hub, daemon)
    gp.dispatch_gamepad(daemon, SimpleNamespace(
        raw_lx=128, raw_ly=128, raw_rx=128, raw_ry=128, l2_raw=0, r2_raw=0), frozenset())
    assert vpad.analog[0]["l2"] == 255
    assert vpad.analog[0]["rx"] != 128


@pytest.mark.usefixtures("_registro_limpo")
def test_na_navegacao_o_toque_e_o_do_computador(monkeypatch):
    from hefesto_dualsense4unix.daemon.subsystems import mouse as mo

    perguntas: list[str] = []

    class _Hub:
        def velocidade_do_movimento(self, uniq):
            return (0.0, 0.0, 0.0)

        def angulo_do_movimento(self, uniq):
            return ((0.0, 0.0, 0.0), 0.01)

        def aceleracao_do_movimento(self, uniq):
            perguntas.append("aceleracao")
            return _inclinado(0.0, 40.0)

        def toque_da_peca(self, uniq):
            perguntas.append("toque")
            return _toque(_DEDO_NO_CIMA), False

    monkeypatch.setattr(gp, "primary_identity", lambda d: _P1)
    store = SimpleNamespace()
    rot.definir_ativo(store, rot.montar(ProfileMovimentoConfig(toque="zonas")))
    hub = _Hub()
    daemon = SimpleNamespace(
        _ipc_server=SimpleNamespace(_garantir_sensor_hub=lambda: hub), store=store,
        _mouse_device=SimpleNamespace(emit_gyro_move=lambda *a: None),
        identity_registry=None,
    )
    daemon._garantir_sensor_hub = MethodType(Daemon._garantir_sensor_hub, daemon)
    mo.mover_o_cursor_pelo_giro(daemon, frozenset())
    assert perguntas == []


@pytest.fixture
def perfis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from hefesto_dualsense4unix.profiles import loader as loader_module

    alvo = tmp_path / "profiles"
    alvo.mkdir()

    def _dir(ensure = False) -> Path:
        if ensure:
            alvo.mkdir(parents=True, exist_ok=True)
        return alvo

    monkeypatch.setattr(loader_module, "profiles_dir", _dir)
    return alvo


def _servidor(tmp_path: Path) -> IpcServer:
    from hefesto_dualsense4unix.profiles.loader import save_profile

    perfil = Profile(name="Ensaio", match=MatchAny(type="any"))
    save_profile(perfil)
    _daemon, servidor = _mesa_de_verdade(tmp_path, _hub({}, {}), perfil)
    servidor.store.set_active_profile(perfil.name)
    return servidor


def _mira_set(servidor: IpcServer, **params) -> dict[str, Any]:
    return asyncio.run(servidor._handlers["mira.set"](params))


@pytest.mark.usefixtures("_registro_limpo")
class TestOIpc:
    def test_o_chip_do_toque_grava_na_peca(self, perfis, tmp_path):
        from hefesto_dualsense4unix.profiles.loader import load_profile

        servidor = _servidor(tmp_path)
        corpo = _mira_set(servidor, uniq=_P3, toque="zonas")
        assert corpo["status"] == "ok" and corpo["toque"] == "zonas"
        assert corpo["ligada"] is False
        dele = load_profile("Ensaio").controllers["aabbcc000003"].movimento
        assert dele is not None
        assert dele.model_fields_set == {"toque"}
        assert dele.toque == "zonas"
        entradas: list[dict[str, Any]] = [{"uniq": _P2}, {"uniq": _P3}]
        servidor._merge_mira(entradas)
        assert entradas[1]["mira"]["toque"] == "zonas"
        assert entradas[1]["mira"]["ligada"] is False
        assert entradas[0]["mira"]["toque"] == "nenhum"
        assert REGISTRO.toque_roteado(_P3) and not REGISTRO.toque_roteado(_P2)

    def test_o_toque_desconhecido_e_recusado(self, perfis, tmp_path):
        servidor = _servidor(tmp_path)
        with pytest.raises(ValueError, match="toque"):
            _mira_set(servidor, uniq=_P3, toque="gestos")

    def test_no_nativo_os_chips_nao_gravam(self, perfis, tmp_path, monkeypatch):
        from hefesto_dualsense4unix.profiles.loader import load_profile

        servidor = _servidor(tmp_path)
        monkeypatch.setattr(servidor.daemon, "is_native_mode", lambda: True)
        for pedido in ({"toque": "cursor"}, {"lado": "analogico_direito"}):
            corpo = _mira_set(servidor, uniq=_P3, **pedido)
            assert corpo["status"] == "nativo"
        assert not (load_profile("Ensaio").controllers or {})


@pytest.mark.usefixtures("_registro_limpo")
def test_um_perfil_com_o_toque_por_peca_chega_ao_tique():
    store = SimpleNamespace()
    gerente = ProfileManager.__new__(ProfileManager)
    gerente.store = store  # type: ignore[attr-defined]
    gerente.apply_movimento(Profile(
        name="Future Knight", match=MatchAny(type="any"),
        controllers={
            "aabbcc000002": ControllerOverrides(
                movimento=ProfileMovimentoConfig(toque="zonas")),
        },
    ))
    mesa = rot.ativo(store)
    assert mesa is rot.SO_NAS_PECAS
    assert rot.da_peca(store, _P2, mesa).toque == "zonas"  # type: ignore[union-attr]
    assert rot.da_peca(store, _P3, mesa) is None
    assert REGISTRO.toque_roteado(_P2) and not REGISTRO.toque_roteado(_P3)


class _DispositivoDeMentira:
    def __init__(self, eventos: list[Any], name = ""):
        self.eventos_declarados = eventos
        self.name = name
        self.emitidos: list[tuple[Any, int]] = []
        self.destruido = False

    def emit(self, evento, valor, syn = True):
        self.emitidos.append((evento, valor))

    def syn(self):
        return

    def destroy(self):
        self.destruido = True


@pytest.fixture
def _uinput_que_grava(monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    mod = types.ModuleType("uinput")
    mod.REL_X, mod.REL_Y, mod.BTN_LEFT = "REL_X", "REL_Y", "BTN_LEFT"  # type: ignore[attr-defined]
    mod.Device = _DispositivoDeMentira  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "uinput", mod)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.uinput_keyboard.fake_mode_enabled", lambda: False)
    return mod


@pytest.mark.usefixtures("_registro_limpo")
class TestOCursorDoToque:
    def test_o_dedo_devagar_ainda_anda(self, _uinput_que_grava):
        from hefesto_dualsense4unix.integrations.uinput_mouse import CursorDoToque

        cursor = CursorDoToque()
        assert cursor.start()
        for _ in range(5):
            cursor.mover(0.4, 0.0)
        assert [v for e, v in cursor._device.emitidos if e == "REL_X"] == [1, 1]

    def test_o_clique_e_da_mesa(self, _uinput_que_grava):
        from hefesto_dualsense4unix.integrations.uinput_mouse import CursorDoToque

        cursor = CursorDoToque()
        cursor.start()
        cursor.clicar(_P2, True)
        cursor.clicar(_P3, True)
        cursor.clicar(_P2, False)
        cliques = [v for e, v in cursor._device.emitidos if e == "BTN_LEFT"]
        assert cliques == [1]
        no = cursor._device
        cursor.stop()
        assert [v for e, v in no.emitidos if e == "BTN_LEFT"] == [1, 0]
        assert no.destruido


def _daemon_do_cursor(
    store, hub, cursor, gamepad_device = None
) -> SimpleNamespace:
    daemon = SimpleNamespace(
        _ipc_server=SimpleNamespace(_garantir_sensor_hub=lambda: hub), store=store,
        _gamepad_device=gamepad_device, _mouse_device=None, _cursor_do_toque=cursor,
    )
    daemon._garantir_sensor_hub = MethodType(Daemon._garantir_sensor_hub, daemon)
    daemon._garantir_cursor_do_toque = MethodType(Daemon._garantir_cursor_do_toque, daemon)
    return daemon


@pytest.mark.usefixtures("_registro_limpo")
class TestOCliqueNaoPrende:
    def _cursor(self):
        from hefesto_dualsense4unix.integrations.uinput_mouse import CursorDoToque

        cursor = CursorDoToque()
        assert cursor.start()
        return cursor

    def _botao(self, cursor) -> list[int]:
        return [v for e, v in cursor._device.emitidos if e == "BTN_LEFT"]

    def test_o_leitor_que_some_solta_o_clique(self, _uinput_que_grava):
        leituras: list[Any] = [(_toque((500, 500)), True), None]

        class _Hub:
            def toque_da_peca(self, uniq):
                return leituras.pop(0)

        store = SimpleNamespace()
        rot.definir_ativo(store, rot.montar(ProfileMovimentoConfig(toque="cursor")))
        cursor = self._cursor()
        daemon = _daemon_do_cursor(store, _Hub(), cursor)
        arranjo = rot.ativo(store)
        gp.aplicar_o_toque(daemon, arranjo, uniq=_P2, botoes=frozenset(), l2=0)
        gp.aplicar_o_toque(daemon, arranjo, uniq=_P2, botoes=frozenset(), l2=0)
        assert self._botao(cursor) == [1, 0]

    def test_a_peca_que_sai_do_cursor_solta_o_clique(self, _uinput_que_grava):
        class _Hub:
            def toque_da_peca(self, uniq):
                return _toque((500, 500)), True

        store = SimpleNamespace()
        rot.definir_ativo(store, rot.montar(ProfileMovimentoConfig(toque="cursor")))
        cursor = self._cursor()
        daemon = _daemon_do_cursor(store, _Hub(), cursor)
        gp.aplicar_o_toque(daemon, rot.ativo(store), uniq=_P2, botoes=frozenset(), l2=0)
        rot.definir_ativo(store, rot.montar(ProfileMovimentoConfig(toque="zonas")))
        gp.aplicar_o_toque(daemon, rot.ativo(store), uniq=_P2, botoes=frozenset(), l2=0)
        assert self._botao(cursor) == [1, 0]

    def test_o_jogador_que_sumiu_do_laco_solta_o_clique(self, _uinput_que_grava):
        from hefesto_dualsense4unix.integrations import uinput_mouse

        cursor = self._cursor()
        cursor.clicar(_P2, True, 10.0)
        cursor.clicar(_P3, True, 10.0)
        cursor.clicar(_P3, True, 10.0 + uinput_mouse.CLIQUE_SEM_NOTICIA_S)
        cursor.conferir(10.0 + uinput_mouse.CLIQUE_SEM_NOTICIA_S + 0.1)
        assert self._botao(cursor) == [1]
        cursor.conferir(10.0 + 2 * uinput_mouse.CLIQUE_SEM_NOTICIA_S + 0.2)
        assert self._botao(cursor) == [1, 0]

    def test_o_no_sem_dono_sai_e_o_que_tem_dono_confere(self, monkeypatch):
        monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
        monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
        monkeypatch.setattr(gp, "primary_identity", lambda d: _P1)

        class _Hub:
            def toque_da_peca(self, uniq):
                return _toque(), False

        conferidos: list[str] = []
        cursor = _CursorDeMentira()
        cursor.conferir = lambda: conferidos.append("sim")  # type: ignore[attr-defined]
        store = SimpleNamespace(udp_trigger_thresholds=(0, 0))
        rot.definir_ativo(store, rot.montar(ProfileMovimentoConfig(toque="cursor")))
        daemon = _daemon_do_cursor(store, _Hub(), cursor, _VpadDoJogador())
        estado = SimpleNamespace(
            raw_lx=128, raw_ly=128, raw_rx=128, raw_ry=128, l2_raw=0, r2_raw=0)
        gp.dispatch_gamepad(daemon, estado, frozenset())
        assert conferidos and not cursor.parado
        rot.definir_ativo(store, rot.montar(ProfileMovimentoConfig(toque="zonas")))
        gp.dispatch_gamepad(daemon, estado, frozenset())
        assert cursor.parado
        assert daemon._cursor_do_toque is None


DECISAO = "D-3010-OS-EXTERNOS-GANHAM-CONTROLE-VIRTUAL"


P1 = "aabbcc000001"


P2 = "aabbcc000002"


PRO = "aabbcc000003"


OITO = "aabbcc000004"


NO_DO_PRO = "/dev/input/event31"


HIDRAW_DO_PRO = "/dev/hidraw9"


PAR_DO_PRO = (0x057E, 0x2009)


class _DevComFF:
    def __init__(self):
        self.enviados: list[Any] = []
        self.escritos: list[tuple[int, int, int]] = []

    def upload_effect(self, efeito):
        self.enviados.append(efeito)
        return 7

    def write(self, tipo, codigo, valor):
        self.escritos.append((tipo, codigo, valor))


class _Leitor:
    def __init__(self, device_path = None, target_uniq: str | None = None):
        self.device_path = device_path
        self.target_uniq = target_uniq
        self.grab_state = "off"
        self._active_dev = _DevComFF()
        self.snap = SimpleNamespace(
            lx=128, ly=128, rx=128, ry=128, l2_raw=0, r2_raw=0, buttons_pressed=frozenset()
        )

    def start(self):
        return True

    def set_grab(self, grab):
        self.grab_state = "held" if grab else "off"
        return True

    def stop(self):
        return None

    def snapshot(self):
        return self.snap


class _Vpad:
    def __init__(self, identidade, rumble_sink = None):
        self.identidade = identidade
        self.flavor = "dualsense"
        self.rumble_sink = rumble_sink
        self.botoes: list[frozenset[str]] = []

    def stop(self):
        return None

    def forward_analog(self, **_kw):
        return None

    def forward_buttons(self, pressed: frozenset[str]):
        self.botoes.append(frozenset(pressed))

    def pump_ff(self):
        return None


class _Broker:
    def __init__(self, aceita = True):
        self.aceita = aceita
        self.escondidos = []
        self.devolvidos: list[str] = []

    def hide(self, node):
        self.escondidos.append(node)
        return self.aceita

    def restore(self, node):
        self.devolvidos.append(node)
        return True


class _Ponte(gamepad_mod.PonteDosAcionadores):

    def __init__(self, por_controle: dict[str, frozenset[str]]):
        super().__init__(abrir=lambda _evento: None)
        self.por_controle = por_controle

    def andar(self, *_a):
        return None

    def retrato(self, controle, papel, pad = None,
                pronto_em = None) -> tuple[frozenset[str], bool]:
        botoes = self.por_controle.get(str(controle), frozenset())
        self._retratos[(gamepad_mod._chave_do(controle), papel)] = botoes
        return botoes, False


def _descoberto(identidade, vid, pid, nome, no, hidraw: str | None):
    return GamepadDescoberto(
        especie=ESPECIE_EXTERNAL,
        identidade=identidade,
        evdev_path=no,
        name=nome,
        vid=vid,
        pid=pid,
        bus="usb",
        uniq=":".join(identidade[i : i + 2] for i in range(0, 12, 2)),
        driver="nintendo",
        hidraw=hidraw,
    )


@pytest.fixture
def mesa_v2(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    nascimentos: list[str] = []
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.InputDirWatch.poll", lambda self: True
    )
    monkeypatch.setattr("hefesto_dualsense4unix.core.evdev_reader.EvdevReader", _Leitor)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.discover_dualsense_evdevs",
        lambda: {P1: "/dev/input/event20", P2: "/dev/input/event22"},
    )
    monkeypatch.setattr(
        coop_mod,
        "externos_que_ganham_virtual",
        lambda _fechados: {PRO: (NO_DO_PRO, HIDRAW_DO_PRO, PAR_DO_PRO)},
    )

    def _nasce(_flavor, *, identity: str | None = None, **kw) -> _Vpad:
        nascimentos.append(str(identity))
        return _Vpad(str(identity), kw.get("rumble_sink"))

    monkeypatch.setattr("hefesto_dualsense4unix.integrations.virtual_pad.make_virtual_pad", _nasce)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.launch_env.materialize_launch_env", lambda daemon: None
    )
    monkeypatch.setattr("hefesto_dualsense4unix.core.sysfs_leds.discover", lambda: {})
    return nascimentos


def _daemon(broker: _Broker):
    return SimpleNamespace(
        config=SimpleNamespace(coop_enabled=True, gamepad_flavor="dualsense"),
        _gamepad_device=object(),
        controller=SimpleNamespace(
            primary_uniq=P1, _evdev=SimpleNamespace(_device_path="/dev/input/event20")
        ),
        identity_registry=None,
        _coop_manager=None,
        _hidraw_broker_client=broker,
    )


def _mesa_de_pe(broker: _Broker) -> CoopManager:
    mgr = CoopManager(_daemon(broker))
    mgr.sync()
    mgr.sync(force=True)
    return mgr


def test_o_pro_ganha_pad_virtual_depois_do_esconderijo(mesa_v2):
    broker = _Broker()
    mgr = _mesa_de_pe(broker)

    assert HIDRAW_DO_PRO in broker.escondidos
    assert PRO in mesa_v2, f"{DECISAO}: o Pro escondido ganha o pad virtual"
    pro = mgr._players[PRO]
    assert pro.externo and pro.evdev_path == NO_DO_PRO
    assert pro.reader.grab_state == "held"
    assert P2 in mesa_v2 and not mgr._players[P2].externo


_EXTERNOS_DE_VERDADE = coop_mod.externos_que_ganham_virtual


_POLL_DE_VERDADE = er.InputDirWatch.poll


class _DeForaPorAbrir:
    def __init__(self, raiz: Path, monkeypatch: pytest.MonkeyPatch, bus: int) -> None:
        self.agora, self.leituras, self.voltas, self.falha_ao_abrir = 1000.0, 0, 0, False
        self.dev, self.sys, self.bus = raiz / "input", raiz / "sys", bus
        self.dev.mkdir()
        self.no = self.dev / "event9931"
        self.mgr = CoopManager(_daemon(_Broker()))
        self.mgr._watch = er.InputDirWatch(str(self.dev))
        monkeypatch.setattr(er, "SYS_CLASS_INPUT", str(self.sys))
        monkeypatch.setattr(er, "DEV_INPUT_DIR", str(self.dev))
        monkeypatch.setattr(er, "abrir_input_device", self.abrir)
        monkeypatch.setattr("evdev.list_devices", self.listar)
        monkeypatch.setattr(coop_mod, "externos_que_ganham_virtual", _EXTERNOS_DE_VERDADE)
        monkeypatch.setattr(coop_mod.time, "monotonic", lambda: self.agora)
        er._esquecer_o_inventario()

    def listar(self, *_a: Any) -> list[str]:
        self.leituras += 1
        return [str(n) for n in self.dev.glob("event*") if os.access(n, os.R_OK | os.W_OK)]

    def chega(self, modo: int) -> None:
        publicar_no(self.sys, str(self.no), nome="Pro Controller", uniq=PRO, bus=self.bus,
                    vendor=PAR_DO_PRO[0], product=PAR_DO_PRO[1], teclas="7fdb000000000000 0 0 0 0")
        self.no.write_text("")
        self.no.chmod(modo)

    def abrir(self, caminho: Any, **_kw: Any) -> Any:
        if self.falha_ao_abrir:
            raise OSError(5, "Input/output error", str(caminho))
        caps = {ecodes.EV_KEY: [ecodes.BTN_SOUTH, ecodes.BTN_EAST], ecodes.EV_ABS: []}
        return SimpleNamespace(
            info=SimpleNamespace(vendor=PAR_DO_PRO[0], product=PAR_DO_PRO[1], bustype=self.bus),
            name="Pro Controller", uniq=PRO, path=str(caminho),
            capabilities=lambda **_kw: caps, close=lambda: None,
        )

    def passam(self, segundos: float) -> None:
        for _ in range(int(segundos * 10)):
            self.agora += 0.1
            self.mgr.sync()


@pytest.fixture
def de_fora_por_abrir(
    mesa_v2, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> _DeForaPorAbrir:
    monkeypatch.setattr(er.InputDirWatch, "poll", _POLL_DE_VERDADE)
    bus, vigia = getattr(request, "param", (0x03, False))
    mesa = _DeForaPorAbrir(tmp_path, monkeypatch, bus)
    if vigia:
        dono = o_dono_do_evento.DonoDoEvento(entradas=str(mesa.dev), nos=str(tmp_path))
        assert dono.armar()
        request.addfinalizer(dono.desarmar)
        monkeypatch.setattr(o_dono_do_evento, "_DONO", dono)
    mesa.passam(1)
    return mesa


@pytest.mark.parametrize("de_fora_por_abrir", [(0x03, False), (0x05, True)], indirect=True,
                         ids=["cabo", "radio-com-vigia"])
@pytest.mark.parametrize("como", ["permissao", "abertura"])
def test_o_de_fora_que_abre_depois_de_chegar_vira_jogador(mesa_v2, de_fora_por_abrir, como):
    mesa = de_fora_por_abrir
    mesa.falha_ao_abrir = como == "abertura"
    mesa.chega(0o000 if como == "permissao" else 0o644)
    mesa.passam(1)
    assert PRO not in mesa.mgr._esconderijo

    mesa.falha_ao_abrir = False
    mesa.no.chmod(0o644)
    mesa.passam(3)

    assert PRO in mesa.mgr._esconderijo
    assert mesa.mgr._reler_em is None


def test_o_de_fora_que_nunca_abre_tem_teto_de_releituras(mesa_v2, de_fora_por_abrir):
    mesa = de_fora_por_abrir
    mesa.passam(5)
    parado = mesa.leituras
    mesa.falha_ao_abrir = True
    mesa.chega(0o644)
    mesa.passam(60)
    com_teto = mesa.leituras
    mesa.passam(60)

    assert com_teto - parado == 1 + len(coop_mod.O_NO_FECHADO_SE_RELE_S)
    assert mesa.leituras == com_teto and mesa.mgr._reler_em is None

    mesa.falha_ao_abrir = False
    (mesa.dev / "event40").write_text("")
    mesa.passam(1)
    assert PRO in mesa.mgr._esconderijo


@pytest.mark.parametrize("quem_ve", ["o_tique", "a_entrega"])
def test_o_de_fora_que_chega_com_o_laco_parado_vira_jogador(
    mesa_v2, de_fora_por_abrir, monkeypatch, quem_ve
):
    mesa, entregues, contas = de_fora_por_abrir, [], []
    chegaram = mesa.mgr._os_nos_chegaram
    monkeypatch.setattr(
        mesa.mgr, "_os_nos_chegaram", lambda nos: (chegaram(nos), entregues.append(nos))
    )

    def tique() -> None:
        mesa.agora += 0.1
        mesa.mgr.sync()

    def a_leitura_acaba() -> None:
        for fio in threading.enumerate():
            if fio.name == "hefesto-nos-do-coop":
                fio.join(5.0)

    async def o_laco_para_na_leitura() -> None:
        (mesa.dev / "event40").touch(0o000)
        tique()
        a_leitura_acaba()
        mesa.chega(0o644)
        if quem_ve == "o_tique":
            tique()
        for _ in range(18):
            await asyncio.sleep(0)
            tique()
            a_leitura_acaba()
            contas.append(len(entregues))

    asyncio.run(o_laco_para_na_leitura())

    assert PRO not in entregues[0].de_fora
    assert PRO in mesa.mgr._esconderijo and contas[8] == contas[-1]


@pytest.mark.parametrize("em_fio", [False, True], ids=["na_hora", "em_fio"])
@pytest.mark.parametrize("volta", [True, False], ids=["o_broker_volta", "nunca_aceita"])
def test_o_de_fora_com_o_broker_fora_do_ar_pede_de_novo_com_teto(
    mesa_v2, de_fora_por_abrir, monkeypatch, volta, em_fio
):
    mesa, fila = de_fora_por_abrir, []
    broker = mesa.mgr._daemon._hidraw_broker_client
    broker.aceita = False
    monkeypatch.setattr(er, "_external_device_sysfs", lambda _no: ("nintendo", HIDRAW_DO_PRO))
    if em_fio:
        monkeypatch.setattr(hbc, "broker_call_nonblocking",
                            lambda _daemon, pedido: fila.append(pedido))

    def passam(segundos: int) -> int:
        for _ in range(segundos * 10):
            mesa.passam(0.1)
            while fila:
                fila.pop(0)()
        return broker.escondidos.count(HIDRAW_DO_PRO)

    mesa.chega(0o644)
    assert passam(1) > 1 and PRO not in mesa.mgr._players
    broker.aceita = volta
    com_teto = passam(60)

    assert passam(60) == com_teto <= 1 + len(coop_mod.O_NO_FECHADO_SE_RELE_S)
    assert (PRO in mesa.mgr._players) is volta


@pytest.mark.parametrize("fim", ["o_controle_sai", "o_coop_desliga", "a_frente_sai"])
def test_o_de_fora_que_sai_no_meio_das_releituras_nao_deixa_nada(
    mesa_v2, de_fora_por_abrir, fim
):
    mesa = de_fora_por_abrir
    mesa.chega(0o000)
    mesa.passam(1)
    assert mesa.mgr._reler_em is not None

    if fim == "o_controle_sai":
        mesa.no.unlink()
        mesa.passam(1)
    elif fim == "o_coop_desliga":
        mesa.mgr._daemon.config.coop_enabled = False
        mesa.mgr.should_be_active = lambda: False
        mesa.passam(1)
    else:
        mesa.mgr.desmontar_na_saida_da_frente()

    assert mesa.mgr._reler_em is None
    assert PRO not in mesa.mgr._players and PRO not in mesa.mgr._esconderijo


def test_com_o_esconderijo_recusado_o_pro_segue_nativo(mesa_v2):
    broker = _Broker(aceita=False)
    mgr = _mesa_de_pe(broker)

    assert HIDRAW_DO_PRO in broker.escondidos
    assert PRO not in mesa_v2
    assert PRO not in mgr._players
    assert P2 in mesa_v2


def test_o_pro_que_sai_devolve_o_hidraw(mesa_v2, monkeypatch):
    broker = _Broker()
    mgr = _mesa_de_pe(broker)
    assert PRO in mgr._players

    monkeypatch.setattr(coop_mod, "externos_que_ganham_virtual", dict)
    mgr.sync(force=True)

    assert PRO not in mgr._players
    assert HIDRAW_DO_PRO in broker.devolvidos
    assert mgr._esconderijo == {}


def test_a_tecla_do_acionador_chega_ao_pad_do_pro_e_so_a_ele(mesa_v2):
    broker = _Broker()
    mgr = _mesa_de_pe(broker)
    setattr(mgr._daemon, gamepad_mod._ATRIBUTO_DA_PONTE, _Ponte({PRO: frozenset({"circle"})}))
    mgr._players[PRO].reader.snap.buttons_pressed = frozenset({"cross"})

    mgr.forward_all()

    assert mgr._players[PRO].vpad.botoes[-1] >= {"circle", "cross"}
    assert "circle" not in mgr._players[P2].vpad.botoes[-1]


def test_o_a_da_nintendo_e_o_circulo():
    assert BOTOES_DO_LEITOR["BTN_EAST"] == "circle"
    assert BOTOES_DO_LEITOR["BTN_SOUTH"] == "cross"


def test_o_rumble_do_jogo_vai_ao_no_do_pro(mesa_v2, monkeypatch):
    broker = _Broker()
    mgr = _mesa_de_pe(broker)
    monkeypatch.setattr(gamepad_mod, "_mults_por_motor", lambda *_a: (1.0, 0.5))
    ao_backend: list[Any] = []
    monkeypatch.setattr(
        gamepad_mod, "apply_game_rumble", lambda *a, **kw: ao_backend.append((a, kw))
    )

    mgr._players[PRO].vpad.rumble_sink(100, 200)

    rumble = mgr._players[PRO].reader._active_dev.enviados[-1].u.ff_rumble_effect
    assert (rumble.weak_magnitude, rumble.strong_magnitude) == (100 * 257, 100 * 257)
    assert ao_backend == []


def test_so_o_pro_e_o_8bitdo_ganham_virtual():
    vistos = [
        _descoberto(PRO, "057e", "2009", "Pro Controller", NO_DO_PRO, HIDRAW_DO_PRO),
        _descoberto(OITO, "2dc8", "6001", "8BitDo SN30 Pro", "/dev/input/event32", "/dev/hidraw10"),
        _descoberto("aabbcc000005", "045e", "02ea", "Xbox", "/dev/input/event33", None),
        _descoberto("aabbcc000006", "057e", "2006", "Joy-Con (L)", "/dev/input/event34", None),
        _descoberto("dev:0005:057E:2009.0001", "057e", "2009", "Pro", "/dev/input/event35", None),
    ]

    assert coop_mod.os_que_ganham_virtual(vistos) == {
        PRO: (NO_DO_PRO, HIDRAW_DO_PRO, None),
        OITO: ("/dev/input/event32", "/dev/hidraw10", (0x2DC8, 0x6001)),
    }


def test_o_par_que_um_nativo_divide_nao_se_esconde():
    sozinho = [_descoberto(PRO, "057e", "2009", "Pro Controller", NO_DO_PRO, HIDRAW_DO_PRO)]
    assert coop_mod.os_que_ganham_virtual(sozinho)[PRO][2] == PAR_DO_PRO

    com_o_clone = [
        *sozinho,
        _descoberto("dev:0005:057E:2009.0001", "057e", "2009", "Pro", "/dev/input/event35", None),
    ]
    assert coop_mod.os_que_ganham_virtual(com_o_clone)[PRO][2] is None


def test_o_motor_vibra_o_no_que_o_leitor_tem_aberto():
    from evdev import ecodes

    leitor = SimpleNamespace(_active_dev=_DevComFF())
    motor = MotorDoNo(leitor)

    assert motor.vibrar(255, 128)
    rumble = leitor._active_dev.enviados[0].u.ff_rumble_effect
    assert (rumble.strong_magnitude, rumble.weak_magnitude) == (128 * 257, 255 * 257)
    assert leitor._active_dev.escritos == [(ecodes.EV_FF, 7, 1)]

    assert motor.vibrar(0, 0)
    assert leitor._active_dev.escritos[-1] == (ecodes.EV_FF, 7, 0)

    leitor._active_dev = None
    assert not motor.vibrar(10, 10)


def _ignore(env: dict[str, str]) -> set[str]:
    return set(filter(None, env.get("SDL_GAMECONTROLLER_IGNORE_DEVICES", "").split(",")))


def _env(mascara, externos, *, native = False, fisicos = 2) -> dict[str, str]:
    from hefesto_dualsense4unix.daemon import launch_env as le

    modo = le.ModoAntecipado(
        native=native, emulacao=True, mascara=mascara,
        backends=("uhid",) * fisicos, motivo="teste", fisicos=fisicos,
    )
    return le.env_do_modo(modo, externos=externos)


def test_o_pro_sentado_sai_da_vista_do_jogo_pelo_ignore(mesa_v2):
    mgr = _mesa_de_pe(_Broker())
    assert mgr.pares_de_fora_escondidos() == (PAR_DO_PRO,)

    env = _env("dualsense", mgr.pares_de_fora_escondidos(), fisicos=3)
    assert "0x057e/0x2009" in _ignore(env)
    assert "0x054c/0x0ce6" not in _ignore(env)
    assert "0x057E" not in env.get("PROTON_DISABLE_HIDRAW", "")


def test_o_par_que_a_mascara_veste_fica_de_fora_do_ignore():
    oito = (0x2DC8, 0x6001)
    nintendo = _env("nintendo", (PAR_DO_PRO, oito))
    assert "0x057e/0x2009" not in _ignore(nintendo)
    assert "0x2dc8/0x6001" in _ignore(nintendo)

    xbox = _env("xbox", (PAR_DO_PRO, (0x045E, 0x028E)))
    assert "0x057e/0x2009" in _ignore(xbox)
    assert "0x045e/0x028e" not in _ignore(xbox)

    assert "SDL_GAMECONTROLLER_IGNORE_DEVICES" not in _env(
        "dualsense", (PAR_DO_PRO,), native=True, fisicos=1
    )
    assert _env("dualsense", ()) == _env("dualsense", ())


def test_o_par_da_mascara_e_o_que_o_pad_veste():
    from hefesto_dualsense4unix.daemon.launch_env import PAR_DA_MASCARA
    from hefesto_dualsense4unix.integrations import uinput_gamepad as ug

    assert PAR_DA_MASCARA == {
        "xbox": (ug.XBOX360_VENDOR, ug.XBOX360_PRODUCT),
        "nintendo": (ug.NINTENDO_VENDOR, ug.NINTENDO_PROCON_PRODUCT),
    }


def test_o_pro_sem_pad_ou_com_pad_que_veste_o_par_nao_se_esconde(mesa_v2):
    mgr = _mesa_de_pe(_Broker())
    vpad = mgr._players[PRO].vpad

    mgr._players[PRO].vpad = None
    assert mgr.pares_de_fora_escondidos() == ()

    mgr._players[PRO].vpad = vpad
    vpad.flavor = "nintendo"
    assert mgr.pares_de_fora_escondidos() == ()

    vpad.flavor = "dualsense"
    assert mgr.pares_de_fora_escondidos() == (PAR_DO_PRO,)


def test_o_pro_conta_como_fisico_e_o_par_vai_na_assinatura(mesa_v2):
    from hefesto_dualsense4unix.daemon import launch_env as le

    mgr = _mesa_de_pe(_Broker())
    daemon = mgr._daemon
    daemon._coop_manager = mgr
    daemon.controller.describe_controllers = lambda: [
        {"connected": True}, {"connected": True}
    ]

    assert le._snapshot(daemon)[4] == 3
    assert le._pares_de_fora(daemon) == (PAR_DO_PRO,)
    assert le._assinatura_da_mesa(daemon)[7] == (PAR_DO_PRO,)

    daemon.controller.describe_controllers = lambda: []
    assert le._snapshot(daemon)[4] == 0


class _PadDoP1(_Vpad):
    def __init__(self):
        super().__init__("p1")
        self.paradas = 0
        self.analogicos: list[dict[str, int]] = []

    def stop(self):
        self.paradas += 1

    def forward_analog(self, **kw):
        self.analogicos.append(kw)


def _mesa_so_de_fora(
    monkeypatch: pytest.MonkeyPatch, broker: _Broker
) -> tuple[CoopManager, _PadDoP1, dict[str, str]]:
    dualsenses: dict[str, str] = {}
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.discover_dualsense_evdevs",
        lambda: dict(dualsenses),
    )
    pad = _PadDoP1()
    daemon = _daemon(broker)
    daemon._gamepad_device = pad
    daemon.controller.primary_uniq = None
    daemon.controller.is_connected = lambda: bool(dualsenses)
    mgr = CoopManager(daemon)
    daemon._coop_manager = mgr
    mgr.sync()
    mgr.sync(force=True)
    return mgr, pad, dualsenses


def test_sozinho_o_pro_dirige_o_pad_do_p1(mesa_v2, monkeypatch):
    mgr, pad, _ = _mesa_so_de_fora(monkeypatch, _Broker())

    pro = mgr._players[PRO]
    assert pro.no_p1 and pro.vpad is pad
    assert PRO not in mesa_v2
    assert mgr.numeros_de_jogador()[PRO] == 1
    from hefesto_dualsense4unix.daemon import launch_env as le

    assert len(le._snapshot(mgr._daemon)[3]) == 1

    pro.reader.snap.buttons_pressed = frozenset({"circle"})
    mgr.forward_all()
    assert "circle" in pad.botoes[-1]


def test_o_rumble_do_p1_vai_ao_pro_que_o_dirige(mesa_v2, monkeypatch):
    mgr, _pad, _ = _mesa_so_de_fora(monkeypatch, _Broker())
    monkeypatch.setattr(gamepad_mod, "_mults_por_motor", lambda *_a: (1.0, 1.0))
    ao_backend: list[Any] = []
    monkeypatch.setattr(
        gamepad_mod, "apply_game_rumble", lambda *a, **kw: ao_backend.append((a, kw))
    )

    gamepad_mod.make_primary_rumble_sink(mgr._daemon)(100, 200)

    enviados = mgr._players[PRO].reader._active_dev.enviados
    assert enviados
    assert ao_backend == []


def test_o_dualsense_que_chega_toma_o_p1_e_o_pro_ganha_o_proprio_pad(mesa_v2, monkeypatch):
    mgr, pad, dualsenses = _mesa_so_de_fora(monkeypatch, _Broker())
    pad.botoes.append(frozenset({"circle"}))

    dualsenses[P1] = "/dev/input/event20"
    mgr._daemon.controller.primary_uniq = P1
    mgr.sync(force=True)
    mgr.forward_all()

    pro = mgr._players[PRO]
    assert not pro.no_p1
    assert pro.vpad is not pad and PRO in mesa_v2
    assert pro.player_index >= 2
    assert pad.botoes[-1] == frozenset() and pad.paradas == 0
    assert HIDRAW_DO_PRO not in mgr._daemon._hidraw_broker_client.devolvidos


def test_o_pro_que_sai_do_p1_nao_derruba_o_pad_do_p1(mesa_v2, monkeypatch):
    mgr, pad, _ = _mesa_so_de_fora(monkeypatch, _Broker())

    monkeypatch.setattr(coop_mod, "externos_que_ganham_virtual", dict)
    mgr.sync(force=True)

    assert PRO not in mgr._players
    assert pad.paradas == 0
    assert pad.botoes[-1] == frozenset()
    assert pad.analogicos[-1] == {"lx": 128, "ly": 128, "rx": 128, "ry": 128, "l2": 0, "r2": 0}


def test_o_segundo_de_fora_ganha_pad_proprio(mesa_v2, monkeypatch):
    monkeypatch.setattr(
        coop_mod,
        "externos_que_ganham_virtual",
        lambda _fechados: {
            PRO: (NO_DO_PRO, HIDRAW_DO_PRO, PAR_DO_PRO),
            OITO: ("/dev/input/event32", "/dev/hidraw10", (0x2DC8, 0x6001)),
        },
    )
    mgr, pad, _ = _mesa_so_de_fora(monkeypatch, _Broker())

    no_p1 = [m for m, p in mgr._players.items() if p.no_p1]
    assert len(no_p1) == 1 and mgr._players[no_p1[0]].vpad is pad
    outro = OITO if no_p1 == [PRO] else PRO
    assert outro in mesa_v2 and mgr._players[outro].player_index == 2


def test_o_default_env_leva_os_pares_da_foto():
    from hefesto_dualsense4unix.daemon import launch_env as le

    modo = le.ModoAntecipado(
        native=False, emulacao=True, mascara="dualsense",
        backends=("uhid", "uhid"), motivo="teste", fisicos=2,
    )
    foto = le._FotoDoLancamento(
        ordem=0, native=False, enabled=True, flavor="dualsense", backends=("uhid", "uhid"),
        fisicos=2, modo_vivo=modo, em_cena=frozenset(), identidade=None, permite_uhid=True,
        vpads_previstos=2, leitor=SimpleNamespace(), publicar=lambda _d: None,
        carimbar=lambda: None, foto_ms=0.0, externos=(PAR_DO_PRO,),
    )

    padrao, _estado = le._o_ambiente_padrao(foto)
    assert "0x057e/0x2009" in _ignore(padrao)


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("mascara", ["dualsense", "xbox"])
def test_o_de_fora_sentado_nao_anda_para_o_p1_quando_o_dualsense_cai(mesa_v2, monkeypatch, mascara):
    dualsenses = {P1: "/dev/input/event20"}
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.discover_dualsense_evdevs",
        lambda: dict(dualsenses),
    )
    pad = _PadDoP1()
    pad.flavor = mascara
    daemon = _daemon(_Broker())
    daemon.config.gamepad_flavor = mascara
    daemon._gamepad_device = pad
    daemon.controller.is_connected = lambda: bool(dualsenses)
    registro = ControllerIdentityRegistry(clock=lambda: 1000.0)
    registro.slot_for(P1)
    registro.sync_connected([P1])
    daemon.identity_registry = registro
    mgr = CoopManager(daemon)
    daemon._coop_manager = mgr
    mgr.sync()
    mgr.sync(force=True)
    pro = mgr._players[PRO]
    proprio = pro.vpad
    assert proprio is not None and proprio is not pad and not pro.no_p1
    proprio.flavor = mascara
    numero = pro.player_index

    dualsenses.clear()
    daemon.controller.primary_uniq = None
    registro.sync_connected([])
    assert registro.o_lugar_1_espera()
    mgr.sync(force=True)
    mgr.forward_all()

    assert mgr._players[PRO] is pro and not pro.no_p1
    assert pro.vpad is proprio and pro.player_index == numero
    assert mgr.o_de_fora_no_p1() is None
    assert pad.botoes == []


def test_os_dualsenses_que_saem_juntos_passam_o_p1_ao_de_fora(mesa_v2, monkeypatch):
    dualsenses = {P1: "/dev/input/event20", P2: "/dev/input/event22"}
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.discover_dualsense_evdevs",
        lambda: dict(dualsenses),
    )
    pad: Any = _PadDoP1()
    daemon = _daemon(_Broker())
    daemon._gamepad_device = pad
    daemon.controller.is_connected = lambda: bool(dualsenses)
    daemon.controller.describe_controllers = lambda: [{"connected": bool(dualsenses)}]
    mgr = CoopManager(daemon)
    daemon._coop_manager = mgr
    mgr.sync()
    mgr.sync(force=True)
    assert P2 in mgr._players and not mgr._players[P2].externo

    dualsenses.clear()
    daemon.controller.primary_uniq = None
    mgr.sync(force=True)

    assert P2 not in mgr._players
    assert mgr.o_de_fora_no_p1() is mgr._players[PRO]
    assert mgr._players[PRO].vpad is pad


def test_o_posto_sem_mac_com_o_dualsense_que_o_backend_ve_espera_sem_varrer(mesa_v2, monkeypatch):
    daemon = _daemon(_Broker())
    daemon.controller.is_connected = lambda: True
    daemon.controller.describe_controllers = lambda: [{"connected": True}]
    mgr = CoopManager(daemon)
    daemon._coop_manager = mgr
    mgr.sync()
    mgr.sync(force=True)
    assert P2 in mgr._players
    varreduras: list[int] = []

    def _varrer() -> dict[str, str]:
        varreduras.append(1)
        return {P2: "/dev/input/event22"}

    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.discover_dualsense_evdevs", _varrer
    )

    daemon.controller.primary_uniq = None
    mgr._retry_spawn = False
    mgr.sync(force=True)

    assert varreduras == []
    assert mgr._retry_spawn
    assert P2 in mgr._players


MAC_DO_PAD = "02:fe:00:8a:00:01"


SERIAL_DO_PAD = "hefesto-pad-02fe008a0001"


MAC_DO_EDGE = "aa:bb:cc:00:00:11"


MAC_DO_ADAPTADOR = "aa:bb:cc:00:00:10"


def _escrever(caminho: Path, texto):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(texto, encoding="utf-8")


def _uevent(hid_id, phys = "", uniq = ""):
    linhas = ["DRIVER=playstation", f"HID_ID={hid_id}"]
    if phys:
        linhas.append(f"HID_PHYS={phys}")
    if uniq:
        linhas.append(f"HID_UNIQ={uniq}")
    return "\n".join(linhas) + "\n"


def _usb_device(raiz: Path, rel, *, serial, pid = "0df2") -> Path:
    dev = raiz / rel
    _escrever(dev / "idVendor", "054c\n")
    _escrever(dev / "idProduct", f"{pid}\n")
    _escrever(dev / "busnum", rel.split("/")[-2].removeprefix("usb") + "\n")
    _escrever(dev / "devnum", "2\n")
    if serial:
        _escrever(dev / "serial", serial + "\n")
    return dev


class MesaV3:
    def __init__(self, raiz: Path):
        self.raiz = raiz
        sys = raiz / "sys"
        self.sys = sys
        gadget = _usb_device(
            sys, "devices/platform/vhci_hcd.0/usb3/3-1", serial=SERIAL_DO_PAD, pid="0ce6"
        )
        self.gadget_usb = gadget
        self.gadget_hid = gadget / "3-1:1.0" / "0003:054C:0CE6.0010"
        _escrever(
            self.gadget_hid / "uevent",
            _uevent("0003:0000054C:00000CE6", "usb-vhci_hcd.0-1/input0", MAC_DO_PAD),
        )
        self.uhid_hid = sys / "devices/virtual/misc/uhid/0003:054C:0CE6.0011"
        _escrever(
            self.uhid_hid / "uevent",
            _uevent("0003:0000054C:00000CE6", "hefesto-vpad-1", MAC_DO_PAD),
        )
        self.bt_hid = sys / "devices/virtual/misc/uhid/0005:054C:0DF2.0012"
        _escrever(
            self.bt_hid / "uevent",
            _uevent("0005:0000054C:00000DF2", MAC_DO_ADAPTADOR, MAC_DO_EDGE),
        )
        cabo = _usb_device(
            sys, "devices/pci0000:00/0000:00:14.0/usb1/1-2", serial=""
        )
        self.cabo_hid = cabo / "1-2:1.3" / "0003:054C:0DF2.0013"
        _escrever(
            self.cabo_hid / "uevent",
            _uevent("0003:0000054C:00000DF2", "usb-0000:00:14.0-2/input3", MAC_DO_EDGE),
        )
        usbip = _usb_device(sys, "devices/platform/vhci_hcd.0/usb3/3-2", serial="")
        self.usbip_hid = usbip / "3-2:1.3" / "0003:054C:0DF2.0014"
        _escrever(
            self.usbip_hid / "uevent",
            _uevent("0003:0000054C:00000DF2", "usb-vhci_hcd.0-2/input3", MAC_DO_EDGE),
        )
        self.classe = sys / "class" / "hidraw"
        self.classe.mkdir(parents=True)
        for n, hid in enumerate(
            (self.gadget_hid, self.uhid_hid, self.bt_hid, self.cabo_hid, self.usbip_hid)
        ):
            (hid / "hidraw" / f"hidraw{n}").mkdir(parents=True)
            (self.classe / f"hidraw{n}").mkdir()
            os.symlink(hid, self.classe / f"hidraw{n}" / "device")

    def casos(self) -> list[tuple[str, Path, bool]]:
        return [
            ("gadget", self.gadget_hid, True),
            ("uhid", self.uhid_hid, True),
            ("edge-pelo-radio", self.bt_hid, False),
            ("edge-pelo-cabo", self.cabo_hid, False),
            ("edge-por-usbip", self.usbip_hid, False),
        ]


@pytest.fixture
def mesa_v3(tmp_path: Path) -> MesaV3:
    return MesaV3(tmp_path)


def _campos(hid: Path) -> dict[str, str]:
    return pad_usb.campos_do_uevent((hid / "uevent").read_text(encoding="utf-8"))


def _pergunta_ao_dono(hid: Path, **troca):
    campos = _campos(hid) | troca
    return pad_usb.e_pad_nosso(
        str(hid),
        phys=campos.get("HID_PHYS", ""),
        uniq=campos.get("HID_UNIQ", ""),
        bus=pad_usb.bus_do_hid_id(campos.get("HID_ID", "")),
    )


def _pergunta_ao_broker(hid: Path, **troca):
    campos = _campos(hid) | troca
    bus = pad_usb.bus_do_hid_id(campos.get("HID_ID", ""))
    assert bus is not None
    return broker._e_o_nosso_vpad(campos, str(hid), bus)


class TestEPadNossoTemUmDono:
    def test_reconhece_o_uhid_e_o_gadget_e_recusa_o_edge_fisico(self, mesa_v3):
        for nome, hid, esperado in mesa_v3.casos():
            assert _pergunta_ao_dono(hid) is esperado, nome

    def test_o_gadget_antes_do_probe_e_nosso_pelo_serial(self, mesa_v3):
        assert _pergunta_ao_dono(mesa_v3.gadget_hid, HID_UNIQ=SERIAL_DO_PAD)

    def test_o_gadget_sem_uniq_e_nosso_pelo_serial_do_usb_device(self, mesa_v3):
        assert _pergunta_ao_dono(mesa_v3.gadget_hid, HID_UNIQ="")

    def test_o_espelho_do_broker_responde_igual_em_toda_a_tabela(self, mesa_v3):
        trocas: list[dict[str, str]] = [{}, {"HID_UNIQ": ""}, {"HID_UNIQ": SERIAL_DO_PAD}]
        for nome, hid, _ in mesa_v3.casos():
            for troca in trocas:
                assert _pergunta_ao_dono(hid, **troca) == _pergunta_ao_broker(hid, **troca), (
                    nome,
                    troca,
                )

    def test_o_broker_nunca_toma_o_gadget_por_fisico(self, mesa_v3):
        nao_ha_radio = str(mesa_v3.raiz / "sem-bluetooth")
        for nome, hid, nosso in mesa_v3.casos():
            if nome == "edge-pelo-radio":
                continue
            fisico = broker._pai_hid_e_dualsense_fisico(
                str(hid), _campos(hid), sys_class_bluetooth=nao_ha_radio
            )
            assert fisico is (not nosso)

    def test_o_serial_do_pad_leva_o_mac_inteiro(self):
        assert pad_usb.serial_do_pad(MAC_DO_PAD) == SERIAL_DO_PAD
        with pytest.raises(ValueError):
            pad_usb.serial_do_pad("02:fe")


class TestOsSeisLugaresPerguntamAoDono:
    def test_o_backend_nao_adota_o_gadget(self, mesa_v3, monkeypatch):
        from hefesto_dualsense4unix.core import backend_pydualsense as bp

        monkeypatch.setattr(bp, "RAIZ_CLASS_HIDRAW", str(mesa_v3.classe))
        vistos = {n: bp._is_virtual_hidraw(f"/dev/hidraw{n}".encode()) for n in range(5)}
        assert vistos == {0: True, 1: True, 2: False, 3: False, 4: False}

    def test_o_evdev_nao_adota_o_gadget(self, mesa_v3, monkeypatch):
        from hefesto_dualsense4unix.core import evdev_reader as er

        entradas = {
            "event20": (mesa_v3.gadget_hid / "input" / "input90", MAC_DO_PAD, ""),
            "event21": (mesa_v3.cabo_hid / "input" / "input91", MAC_DO_EDGE, ""),
            "event22": (mesa_v3.usbip_hid / "input" / "input92", MAC_DO_EDGE, ""),
        }
        attrs = {str(link): {"uniq": uniq, "phys": phys} for link, uniq, phys in entradas.values()}
        realpath = os.path.realpath

        def _real(caminho):
            if caminho.startswith("/sys/class/input/"):
                return str(entradas[caminho.split("/")[4]][0])
            return realpath(caminho)

        monkeypatch.setattr(os.path, "realpath", _real)
        monkeypatch.setattr(er, "_read_input_attr", lambda d, a: attrs[d][a])
        assert er._is_virtual_evdev("/dev/input/event20") is True
        assert er._is_virtual_evdev("/dev/input/event21") is False
        assert er._is_virtual_evdev("/dev/input/event22") is False

    def test_o_usb_pai_nao_da_o_pai_do_gadget(self, mesa_v3):
        from hefesto_dualsense4unix.integrations import usb_pai

        achados = usb_pai.usb_pai_por_uniq([MAC_DO_PAD, MAC_DO_EDGE], raiz=str(mesa_v3.classe))
        assert achados[MAC_DO_PAD] == ""
        assert achados[MAC_DO_EDGE].endswith("usb1/1-2")

    def test_a_sinal_da_barra_lista_o_edge_do_radio_e_nao_o_pad(self, mesa_v3):
        from hefesto_dualsense4unix.integrations import sinal_da_barra as sb

        raiz_uhid = mesa_v3.sys / "devices/virtual/misc/uhid"
        (achada,) = sb.instancias_dualsense(str(raiz_uhid))
        assert (achada.instancia, achada.transporte) == ("0012", "bt")


_ATTRS_DO_GRUPO = {
    "gadget": ("idVendor", "idProduct", "bcdDevice", "bcdUSB", "UDC"),
    "0x409": ("manufacturer", "product", "serialnumber"),
    "c.1": ("MaxPower",),
    "hid.usb0": ("protocol", "subclass", "report_length", "report_desc", "no_out_endpoint"),
}


class KernelDeMentira:
    def __init__(self, raiz: Path, *, udcs = 4, sem: frozenset[str] = frozenset(),
                 hs_ocupadas = 0):
        self.raiz = raiz
        self.sem = sem
        self.raizes = broker.RaizesDoPad(
            configfs=str(raiz / "configfs/usb_gadget"),
            plataforma=str(raiz / "platform"),
            classe_udc=str(raiz / "class/udc"),
            dev=str(raiz / "dev"),
        )
        if "libcomposite" not in sem:
            Path(self.raizes.configfs).mkdir(parents=True)
        Path(self.raizes.dev).mkdir(parents=True)
        Path(self.raizes.classe_udc).mkdir(parents=True)
        if "usbip_vudc" not in sem:
            for n in range(udcs):
                (Path(self.raizes.classe_udc) / f"usbip-vudc.{n}").mkdir()
                _escrever(Path(self.raizes.plataforma) / f"usbip-vudc.{n}/usbip_sockfd", "")
        if "vhci_hcd" not in sem:
            vhci = Path(self.raizes.plataforma) / "vhci_hcd.0"
            linhas = ["hub port sta spd dev      sockfd local_busid"]
            linhas += [
                f"hs  {p:04d} {'006' if p < hs_ocupadas else '004'} 000 00000000 000000 0-0"
                for p in range(8)
            ]
            linhas += [f"ss  {p:04d} 004 000 00000000 000000 0-0" for p in range(8, 16)]
            _escrever(vhci / "status", "\n".join(linhas) + "\n")
            _escrever(vhci / "attach", "")
            _escrever(vhci / "detach", "")
        self.rdev: dict[str, int] = {}
        self.anexos: list[str] = []
        self.desligadas: list[str] = []
        self.proximo_menor = 0
        self.concedidos: list[tuple[str, int]] = []
        self.padrao: set[str] = set()
        self.nascem: list = []
        self.sobra, self.vudc_mudo, self.cai_ao_nascer = b"", False, False
        self.lado_do_vhci: list[socket.socket] = []

    def povoar(self, grupo):
        nome = os.path.basename(grupo)
        if os.path.dirname(grupo) == self.raizes.configfs:
            nome = "gadget"
            for sub in ("strings", "configs", "functions"):
                os.mkdir(os.path.join(grupo, sub))
                self.padrao.add(os.path.join(grupo, sub))
        if nome == "c.1":
            os.mkdir(os.path.join(grupo, "strings"))
            self.padrao.add(os.path.join(grupo, "strings"))
        for attr in _ATTRS_DO_GRUPO.get(nome, ()):
            if nome == "hid.usb0" and attr in self.sem:
                continue
            _escrever(Path(grupo) / attr, "0\n" if attr == "no_out_endpoint" else "")
        if nome == "hid.usb0":
            menor = self.proximo_menor
            self.proximo_menor += 1
            _escrever(Path(grupo) / "dev", f"240:{menor}\n")
            no = Path(self.raizes.dev) / f"hidg{menor}"
            no.write_text("", encoding="utf-8")
            self.rdev[str(no)] = os.makedev(240, menor)

    def remover(self, caminho):
        if caminho in self.padrao:
            raise OSError(1, "grupo padrão do configfs não se remove sozinho", caminho)
        padroes = []
        for filho in os.scandir(caminho):
            vazio_padrao = filho.path in self.padrao and not any(os.scandir(filho.path))
            if filho.is_symlink() or (filho.is_dir() and not vazio_padrao):
                raise OSError(39, "o configfs não remove grupo com grupo dentro", caminho)
            if filho.is_dir():
                padroes.append(filho.path)
        for filho in os.scandir(caminho):
            if not filho.is_dir():
                os.unlink(filho.path)
        for sub in padroes:
            os.rmdir(sub)
            self.padrao.discard(sub)
        os.rmdir(caminho)

    def ligar(self):
        vhci = Path(self.raizes.plataforma) / "vhci_hcd.0"
        for porta, menor, rdev in self.nascem:
            linhas = (vhci / "status").read_text().splitlines()
            linhas[porta + 1] = f"hs {porta} 6 3 0 0 1-{porta}"
            _escrever(vhci / "status", "\n".join(linhas))
            hid = f"usb1/1-{porta}/1-{porta}:1.0/0003:054C:0CE6.0001"
            _escrever(vhci / hid / f"hidraw/hidraw{menor}/dev", f"240:{menor}")
            no = Path(self.raizes.dev) / f"hidraw{menor}"
            _escrever(no, "")
            self.rdev[str(no)] = os.makedev(240, rdev)
        servidor, cliente = socket.socketpair()
        vudc_que_responde(servidor.dup(), self.sobra, self.vudc_mudo)
        self.lado_do_vhci.append(cliente.dup())
        return servidor, cliente

    def marcar_a_porta(self, porta, estado) -> None:
        status = Path(self.raizes.plataforma) / "vhci_hcd.0/status"
        linhas = status.read_text().splitlines()
        campos = linhas[porta + 1].split()
        campos[2] = estado
        linhas[porta + 1] = " ".join(campos)
        _escrever(status, "\n".join(linhas) + "\n")

    def ops(self) -> broker.PadUsbOps:
        kernel = self

        class _Ops(broker.PadUsbOps):
            def ligar(self, *args, **kw):
                porta = super().ligar(*args, **kw)
                kernel.marcar_a_porta(porta, "004" if kernel.cai_ao_nascer else "006")
                return porta

            def desmontar(self, nome, porta):
                super().desmontar(nome, porta)
                if porta is not None:
                    kernel.marcar_a_porta(porta, "004")

        return _Ops(
            self.raizes,
            remover=self.remover,
            povoar=self.povoar,
            par_de_sockets=self.ligar,
            abrir=lambda p: os.open(p, os.O_PATH | os.O_CLOEXEC | os.O_NOFOLLOW),
            rdev_de=lambda fd: self.rdev[os.readlink(f"/proc/self/fd/{fd}")],
            conceder=lambda fd, uid: self.concedidos.append(
                (os.readlink(f"/proc/self/fd/{fd}"), uid)
            ),
        )

    def estado(self, **kw) -> broker.BrokerState:
        return broker.BrokerState(allowed_uid=1000, pad_ops=self.ops(), log=lambda *_a, **_k: None)

    def gadget(self, nome) -> Path:
        return Path(self.raizes.configfs) / nome

    def lido(self, caminho: Path):
        return caminho.read_text(encoding="utf-8").strip()


def _descritor():
    from hefesto_dualsense4unix.integrations.uhid_blueprint import CANONICAL_DESCRIPTOR_USB

    return CANONICAL_DESCRIPTOR_USB


PAR_DO_PAD = (0x054C, 0x0CE6)


def _pedido(serial = SERIAL_DO_PAD, descritor: bytes | None = None,
            par: tuple[int, int] = PAR_DO_PAD):
    import json

    corpo = {
        "cmd": "pad_usb_montar",
        "serial": serial,
        "descritor": (_descritor() if descritor is None else descritor).hex(),
        "vendor": par[0],
        "product": par[1],
    }
    return json.dumps(corpo).encode()


def _serial(n):
    return f"hefesto-pad-02fe008a00{n:02x}"


@pytest.fixture
def kernel(tmp_path: Path) -> KernelDeMentira:
    return KernelDeMentira(tmp_path)


class TestOBrokerMontaOGadgetSoHid:
    def test_o_gadget_montado_tem_so_a_funcao_hid_sem_out(self, kernel):
        estado = kernel.estado()
        resposta, fd = estado.handle_line(7, 1000, _pedido())
        assert resposta["ok"] is True
        assert fd is not None
        os.close(fd)
        g = kernel.gadget(str(resposta["gadget"]))
        assert sorted(os.listdir(g / "functions")) == ["hid.usb0"]
        elos = [e for e in os.listdir(g / "configs/c.1") if (g / "configs/c.1" / e).is_symlink()]
        assert elos == ["hid.usb0"]
        hid = g / "functions/hid.usb0"
        assert kernel.lido(hid / "no_out_endpoint") == "1"
        assert kernel.lido(hid / "report_length") == "64"
        assert (hid / "report_desc").read_bytes() == _descritor()
        assert (kernel.lido(g / "idVendor"), kernel.lido(g / "idProduct")) == (
            f"0x{PAR_DO_PAD[0]:04x}", f"0x{PAR_DO_PAD[1]:04x}")
        assert kernel.lido(g / "strings/0x409/serialnumber") == SERIAL_DO_PAD
        assert kernel.lido(g / "UDC") == "usbip-vudc.0"
        porta, _sockfd, devid, velocidade = kernel.lido(
            Path(kernel.raizes.plataforma) / "vhci_hcd.0/attach"
        ).split()
        assert (porta, devid, velocidade) == ("0", "0", "3")
        assert resposta["porta"] == 0
        assert kernel.concedidos == [(str(Path(kernel.raizes.dev) / "hidg0"), 1000)]

    @pytest.mark.parametrize("rdev", [7, 9])
    @pytest.mark.parametrize("p", range(4))
    def test_so_o_hidraw_do_pad_abre_e_antes_do_hidg(self, kernel, monkeypatch, p, rdev):
        monkeypatch.setattr(broker, "PAD_USB_ESPERA_DO_HIDRAW_S", 0.05)
        kernel.nascem, t = [(p + 4, 8, 8), (p, 7, rdev)], time.monotonic()
        _, fd = kernel.estado().handle_line(7, 1000, _pedido(f"hefesto-pad-0{p + 1}-02fe008a0001"))
        os.close(fd)
        abertos = [Path(n).name for n, _ in kernel.concedidos]
        assert abertos == (["hidraw7", "hidg0"] if rdev == 7 else ["hidg0"])
        assert time.monotonic() < t + 2

    @pytest.mark.parametrize("caso", ["atalho", "arquivo", "trocado", "recusou"])
    def test_o_no_que_deixa_de_ser_o_do_pad_nao_ganha_permissao(self, kernel, monkeypatch, caso):
        monkeypatch.setattr(broker, "PAD_USB_ESPERA_DO_HIDRAW_S", 0.02)
        kernel.nascem = [(0, 7, 7)]
        for ponta in kernel.ligar():
            ponta.close()
        no, usb = Path(kernel.raizes.dev) / "hidraw7", Path(kernel.raizes.plataforma) / "vhci_hcd.0/usb1"
        dev = usb / "1-0/1-0:1.0/0003:054C:0CE6.0001/hidraw/hidraw7/dev"
        de_mentira = {"rdev_de": lambda _fd: os.makedev(240, 7)}
        tentou: list[int] = []
        if caso == "atalho":
            no.unlink()
            no.symlink_to("/dev/null")
            dev.write_text("1:3")
        elif caso == "arquivo":
            dev.write_text("0:0")
        elif caso == "trocado":
            de_mentira["abrir"] = lambda p: (
                os.rename(usb / "1-0", usb / "1-9") if (usb / "1-0").exists() else None,
                os.open(p, os.O_PATH))[1]

        def _concede(fd, _uid):
            tentou.append(fd)
            if caso == "recusou":
                raise OSError(5, "o nó recusou")

        ops = broker.PadUsbOps(kernel.raizes, conceder=_concede,
                               **({} if caso in ("atalho", "arquivo") else de_mentira))
        antes = len(os.listdir("/proc/self/fd"))
        assert ops.ceder_hidraw(0, 1000) is None
        assert bool(tentou) is (caso == "recusou")
        assert len(os.listdir("/proc/self/fd")) == antes

    def test_a_permissao_do_no_e_a_mesma_que_a_regra_do_udev_da(self, tmp_path):
        no = tmp_path / "hidraw7"
        no.touch(0o600)
        fd, uid = os.open(no, os.O_PATH), os.getuid()
        broker._conceder_ao_uid(fd, uid)
        os.close(fd)
        assert no.stat().st_mode & 0o7777 == 0o660
        assert os.getxattr(no, "system.posix_acl_access").hex() == (
            f"0200000001000600ffffffff02000600{uid.to_bytes(4, 'little').hex()}"
            "04000600ffffffff10000600ffffffff20000000ffffffff")

    @pytest.mark.parametrize("p", range(4))
    def test_a_sobra_da_ligacao_anterior_nao_chega_ao_pad_novo(self, kernel, p):
        resposta_velha = struct.pack(">6I24x", 3, 540362, 0, 0, 0, 0)
        kernel.sobra = (resposta_velha + b"\x01" * 64) * 3
        kernel.nascem = [(p, 7, 7)]
        resposta, fd = kernel.estado().handle_line(
            7, 1000, _pedido(f"hefesto-pad-0{p + 1}-02fe00000001"))
        assert resposta["ok"] is True and resposta["porta"] == p
        os.close(fd)
        (vhci,) = kernel.lado_do_vhci
        vhci.setblocking(False)
        with pytest.raises(BlockingIOError):
            vhci.recv(1)

    @pytest.mark.parametrize("estraga", ["mudo", "sem_fim"])
    def test_a_fila_que_nao_responde_nao_prende_o_broker_e_o_pad_nasce(
            self, kernel, monkeypatch, estraga):
        monkeypatch.setattr(broker, "PAD_USB_ESPERA_DA_RESPOSTA_S", 0.1)
        monkeypatch.setattr(broker, "_SOBRA_TETO_DE_BYTES", 4096)
        kernel.vudc_mudo = estraga == "mudo"
        kernel.sobra = b"\x01" * 8192 if estraga == "sem_fim" else b""
        kernel.nascem = [(0, 7, 7)]
        ditos: list = []
        monkeypatch.setattr(broker, "_log", lambda evento, **campos: ditos.append((evento, campos)))
        comeco = time.monotonic()
        resposta, fd = kernel.estado().handle_line(7, 1000, _pedido())
        assert time.monotonic() - comeco < 1.5
        assert resposta["ok"] is True
        os.close(fd)
        (dito,) = [c for e, c in ditos if e == "pad_usb_fila_sem_resposta"]
        assert dito["motivo"] == ("prazo" if estraga == "mudo" else "teto")

    def _aparelho_na_porta(self, kernel, porta, serial):
        vhci = Path(kernel.raizes.plataforma) / "vhci_hcd.0"
        linhas = (vhci / "status").read_text().splitlines()
        linhas[porta + 1] = f"hs  {porta:04d} 006 003 00000000 000000 3-{porta + 1}"
        _escrever(vhci / "status", "\n".join(linhas) + "\n")
        aparelho = vhci / f"usb3/3-{porta + 1}"
        aparelho.mkdir(parents=True, exist_ok=True)
        _escrever(aparelho / "authorized", "1")
        _escrever(aparelho / "serial", serial + "\n")
        return aparelho

    @pytest.mark.parametrize("p", range(4))
    @pytest.mark.parametrize("sabe_a_porta", [True, False])
    def test_o_pad_so_se_desliga_depois_de_o_kernel_soltar_o_aparelho(
            self, kernel, monkeypatch, p, sabe_a_porta):
        serial = f"hefesto-pad-0{p + 1}-02fe00000001"
        resposta, fd = kernel.estado().handle_line(7, 1000, _pedido(serial))
        os.close(fd)
        aparelho = self._aparelho_na_porta(kernel, p, serial)
        vizinho = self._aparelho_na_porta(kernel, (p + 1) % 4, "hefesto-pad-09-02fe00000009")
        escritas: list[str] = []
        de_verdade = broker._escrever_attr

        def _anota(caminho, valor):
            escritas.append(os.path.basename(caminho))
            de_verdade(caminho, valor)

        monkeypatch.setattr(broker, "_escrever_attr", _anota)
        kernel.ops().desmontar(resposta["gadget"], p if sabe_a_porta else None)
        assert escritas == (["authorized", "detach", "UDC"] if sabe_a_porta
                            else ["authorized", "UDC"])
        assert (aparelho / "authorized").read_text() == "0"
        assert (vizinho / "authorized").read_text() == "1"

    def test_o_aparelho_preso_no_kernel_nao_prende_o_broker(self, kernel, monkeypatch):
        serial = "hefesto-pad-01-02fe00000001"
        resposta, fd = kernel.estado().handle_line(7, 1000, _pedido(serial))
        os.close(fd)
        self._aparelho_na_porta(kernel, 0, serial)
        solta = threading.Event()
        de_verdade = broker._escrever_attr

        def _preso(caminho, valor):
            if caminho.endswith("/authorized"):
                solta.wait(5.0)
                return
            de_verdade(caminho, valor)

        monkeypatch.setattr(broker, "_escrever_attr", _preso)
        monkeypatch.setattr(broker, "PAD_USB_ESPERA_DO_SOLTAR_S", 0.05)
        comeco = time.monotonic()
        kernel.ops().desmontar(resposta["gadget"], 0)
        solta.set()
        assert time.monotonic() - comeco < 1.0
        assert kernel.lido(Path(kernel.raizes.plataforma) / "vhci_hcd.0/detach") == "0"
        assert os.listdir(kernel.raizes.configfs) == []

    @pytest.mark.parametrize("p", range(4))
    def test_o_kernel_que_recusa_soltar_o_aparelho_fica_no_diario(self, kernel, monkeypatch, p):
        serial = f"hefesto-pad-0{p + 1}-02fe00000001"
        resposta, fd = kernel.estado().handle_line(7, 1000, _pedido(serial))
        os.close(fd)
        self._aparelho_na_porta(kernel, p, serial)
        de_verdade = broker._escrever_attr

        def _recusa(caminho, valor):
            if caminho.endswith("/authorized"):
                raise OSError(errno.EROFS, "sistema de arquivos somente leitura")
            de_verdade(caminho, valor)

        ditos: list = []
        monkeypatch.setattr(broker, "_escrever_attr", _recusa)
        monkeypatch.setattr(broker, "_log", lambda evento, **campos: ditos.append((evento, campos)))
        kernel.ops().desmontar(resposta["gadget"], p)
        assert ("pad_usb_soltar_falhou", {"aparelho": f"3-{p + 1}", "errno": errno.EROFS}) in ditos
        assert kernel.lido(Path(kernel.raizes.plataforma) / "vhci_hcd.0/detach") == str(p)

    def test_o_pad_que_cai_ao_nascer_nao_se_diz_montado(self, kernel):
        kernel.cai_ao_nascer = True
        resposta, fd = kernel.estado().handle_line(7, 1000, _pedido())
        assert (resposta["ok"], resposta["error"], fd) == (False, "pad_usb_falhou", None)
        assert os.listdir(kernel.raizes.configfs) == []

    def test_a_porta_livre_pula_a_linha_torta_e_a_ocupada(self, kernel):
        status = Path(kernel.raizes.plataforma) / "vhci_hcd.0/status"
        _escrever(status, "\n".join([
            "hub port sta spd dev      sockfd local_busid",
            "hs  000x 004 000 00000000 000000 0-0",
            "hs  0000 006 003 00010002 000003 1-1",
            "hs  0001 004 000 00000000 000000 0-0",
        ]) + "\n")
        assert kernel.ops().porta_livre() == 1

    @pytest.mark.parametrize(("hid_id", "bus"), [
        ("0003:0000054C:00000DF2", 3), ("0005:0000054C:00000CE6", 5),
        ("", None), ("zz03:0000054C:00000DF2", None), ("-3:0", None),
    ])
    def test_o_barramento_do_hid_id_e_hex_ou_nao_sei(self, hid_id, bus):
        assert pad_usb.bus_do_hid_id(hid_id) == bus

    def test_o_no_cedido_e_o_do_gadget_e_nao_o_hidg_de_outro(self, kernel):
        alheio = Path(kernel.raizes.dev) / "hidg0"
        alheio.write_text("", encoding="utf-8")
        kernel.rdev[str(alheio)] = os.makedev(240, 9)
        kernel.proximo_menor = 1
        _, fd = kernel.estado().handle_line(7, 1000, _pedido())
        assert fd is not None
        os.close(fd)
        assert kernel.concedidos == [(str(Path(kernel.raizes.dev) / "hidg1"), 1000)]

    def test_o_eof_da_conexao_desmonta_o_gadget_vencida_a_graca(self, kernel, monkeypatch):
        monkeypatch.setattr(broker, "GRACA_DO_PAD_USB_S", 0.0)
        estado = kernel.estado()
        resposta, fd = estado.handle_line(7, 1000, _pedido())
        assert fd is not None
        os.close(fd)
        estado.on_conn_closed(7)
        estado.vencer_a_graca_dos_pads()
        assert os.listdir(kernel.raizes.configfs) == []
        assert kernel.lido(Path(kernel.raizes.plataforma) / "vhci_hcd.0/detach") == str(
            resposta["porta"]
        )

    def test_o_desmontar_pedido_so_vale_para_quem_montou(self, kernel):
        import json

        estado = kernel.estado()
        resposta, fd = estado.handle_line(7, 1000, _pedido())
        assert fd is not None
        os.close(fd)
        pedido = json.dumps({"cmd": "pad_usb_desmontar", "gadget": resposta["gadget"]}).encode()
        alheio, _ = estado.handle_line(8, 1000, pedido)
        assert alheio["error"] == "reject_not_held"
        dono, _ = estado.handle_line(7, 1000, pedido)
        assert dono["ok"] is True
        assert os.listdir(kernel.raizes.configfs) == []

    def test_o_quinto_controle_ganha_porta_e_o_nono_fica_sem(self, tmp_path):
        kernel = KernelDeMentira(tmp_path, udcs=10)
        estado = kernel.estado()
        montados = []
        for n in range(9):
            resposta, fd = estado.handle_line(7, 1000, _pedido(_serial(n)))
            if fd is not None:
                os.close(fd)
                montados.append(resposta["gadget"])
            else:
                assert n == 8 and resposta["error"] == "reject_alem_das_portas"
        assert len(montados) == 8 == broker.PAD_USB_MAX == pad_usb.MAX_PADS_USB
        assert len(os.listdir(kernel.raizes.configfs)) == 8

    def test_sem_porta_livre_no_vhci_o_pad_fica_uhid_sem_gadget_pendurado(self, tmp_path):
        kernel = KernelDeMentira(tmp_path, udcs=8, hs_ocupadas=8)
        estado = kernel.estado()
        resposta, fd = estado.handle_line(7, 1000, _pedido(_serial(0)))
        assert fd is None
        assert resposta["error"] == "pad_usb_falhou" and resposta["errno"] == errno.EBUSY
        assert os.listdir(kernel.raizes.configfs) == []

    @pytest.mark.parametrize(("serial", "ocupadas", "porta"), [
        ("hefesto-pad-03-02fe008a0001", 0, 2),
        ("hefesto-pad-01-02fe008a0002", 0, 0),
        ("hefesto-pad-02-02fe008a0003", 2, 2),
        ("hefesto-pad-09-02fe008a0004", 0, 0),
        ("hefesto-pad-02fe008a0005", 1, 1),
    ])
    def test_o_pad_entra_na_porta_do_numero_dele(self, tmp_path, serial, ocupadas, porta):
        kernel = KernelDeMentira(tmp_path, hs_ocupadas=ocupadas)
        resposta, fd = kernel.estado().handle_line(7, 1000, _pedido(serial))
        assert fd is not None
        os.close(fd)
        assert resposta["porta"] == porta
        assert kernel.lido(Path(kernel.raizes.plataforma) / "vhci_hcd.0/attach").split()[0] == (
            str(porta))

    def test_com_o_vudc_preso_o_pad_fica_sem_vaga_e_nao_sem_contrato(self, tmp_path):
        kernel = KernelDeMentira(tmp_path, udcs=1)
        estado = kernel.estado()
        _, fd = estado.handle_line(7, 1000, _pedido(_serial(0)))
        assert fd is not None
        os.close(fd)
        resposta, fd2 = estado.handle_line(7, 1000, _pedido(_serial(1)))
        assert fd2 is None
        assert resposta["error"] == "pad_usb_sem_udc_livre"
        assert "contrato" not in resposta
        assert len(os.listdir(kernel.raizes.configfs)) == 1

    def test_o_mesmo_serial_nao_monta_dois_pads(self, kernel):
        estado = kernel.estado()
        _, fd = estado.handle_line(7, 1000, _pedido())
        assert fd is not None
        os.close(fd)
        resposta, fd2 = estado.handle_line(7, 1000, _pedido())
        assert fd2 is None
        assert resposta["error"] == "reject_serial_repetido"

    def test_o_broker_nao_monta_descritor_alheio_nem_serial_fora_do_formato(self, kernel):
        estado = kernel.estado()
        teclado = bytes.fromhex("05010906a101050719e029e715002501750195088102c0")
        resposta, fd = estado.handle_line(7, 1000, _pedido(descritor=teclado))
        assert (resposta["error"], fd) == ("reject_bad_descriptor", None)
        resposta, fd = estado.handle_line(7, 1000, _pedido(serial="hefesto-pad-zz"))
        assert (resposta["error"], fd) == ("reject_bad_serial", None)
        assert os.listdir(kernel.raizes.configfs) == []

    def test_o_hash_do_broker_e_o_do_descritor_do_blueprint(self):
        import hashlib

        assert hashlib.sha256(_descritor()).hexdigest() in broker.PAD_USB_DESCRITORES_SHA256

    @pytest.mark.parametrize(
        "sem", ["libcomposite", "usbip_vudc", "vhci_hcd", "no_out_endpoint"]
    )
    def test_sem_o_contrato_o_broker_diz_qual_e_nao_deixa_resto(self, tmp_path, sem):
        kernel = KernelDeMentira(tmp_path, sem=frozenset({sem}))
        estado = kernel.estado()
        resposta, fd = estado.handle_line(7, 1000, _pedido())
        assert fd is None
        assert resposta["error"] == "pad_usb_sem_contrato"
        esperado = "usb_f_hid" if sem == "no_out_endpoint" else sem
        assert resposta["contrato"] == esperado
        if sem != "libcomposite":
            assert os.listdir(kernel.raizes.configfs) == []

    def test_o_broker_sem_raizes_da_suite_nao_ve_o_configfs_da_maquina(self):
        raizes = broker.BrokerState(allowed_uid=1000, log=lambda *_a, **_k: None)._pad_ops.raizes
        for raiz in (raizes.configfs, raizes.plataforma, raizes.classe_udc):
            assert not raiz.startswith("/sys")

    def test_o_cinto_do_broker_desmonta_o_pad_orfao(self, kernel):
        _, fd = kernel.estado().handle_line(7, 1000, _pedido())
        assert fd is not None
        os.close(fd)
        assert kernel.ops().desmontar_todos() == ["hefesto-pad-0"]
        assert os.listdir(kernel.raizes.configfs) == []


class TestOClienteRecebeOPadPeloSocket:
    def test_o_cliente_reabre_o_no_cedido_e_o_eof_desmonta(self, kernel, monkeypatch):
        import socket
        import threading

        monkeypatch.setattr(broker, "GRACA_DO_PAD_USB_S", 0.0)

        from hefesto_dualsense4unix.integrations.hidraw_broker_client import HidrawBrokerClient

        estado = kernel.estado()
        estado.allowed_uid = os.getuid()
        servidor = broker.Broker(estado, None, log=lambda *_a, **_k: None)
        a, b = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
        assert servidor.register_client(a) is not None
        b.settimeout(5.0)
        cliente = HidrawBrokerClient("/nao/existe")
        cliente._sock = b
        passo = threading.Thread(target=servidor.step, kwargs={"timeout": 5.0})
        passo.start()
        fd, resposta = cliente.montar_pad_usb(SERIAL_DO_PAD, _descritor(), PAR_DO_PAD)
        passo.join(5.0)
        assert resposta is not None and resposta["ok"] is True
        assert fd is not None
        try:
            assert os.fstat(fd).st_ino == os.stat(Path(kernel.raizes.dev) / "hidg0").st_ino
            assert fcntl_acesso(fd) == os.O_RDWR
        finally:
            os.close(fd)
        assert os.listdir(kernel.raizes.configfs) == ["hefesto-pad-0"]
        b.close()
        servidor.step(timeout=2.0)
        assert os.listdir(kernel.raizes.configfs) == []


def fcntl_acesso(fd):
    import fcntl

    return fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE




def _aparelho(numero):
    return f"aa:bb:cc:00:00:1{numero}"


def _interface(porta):
    return f"/devices/platform/vhci_hcd.0/usb3/3-{porta}/3-{porta}:1.0"


def _o_no_do_serial(serial) -> tuple[str, str]:
    porta = int(serial.removeprefix(pad_usb.SERIAL_PREFIXO).split("-")[0])
    return f"hidraw{porta}", _interface(porta)


@pytest.fixture
def ensaio(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> EnsaioDoGadget:
    return EnsaioDoGadget(monkeypatch, tmp_path)


class TestOVpadNasceNoGadget:
    def test_o_vpad_nasce_no_gadget_com_as_features_do_probe(self, ensaio):
        pad = ensaio.pad()
        try:
            assert pad.start() is True
            assert pad._gadget is not None
            serial, descritor, identidade = ensaio.pedidos[0]
            assert serial == pad_usb.serial_do_pad(pad.mac, pad.player)
            assert descritor == _descritor()
            assert identidade == IDENTIDADE
            assert sorted(ensaio.guardadas) == [0x05, 0x09, 0x20]
            mac_le = bytes(int(x, 16) for x in reversed(pad.mac.split(":")))
            assert ensaio.guardadas[0x09][1:7] == mac_le
            assert pad.wait_for_bind(0.5) is True
            assert pad.is_bound is False
            ensaio.enumerado = ("hidraw9", INTERFACE_DO_GADGET)
            assert ensaio.esperar(lambda: pad.is_bound)
            assert pad_usb.interface_do_aparelho(IDENTIDADE) == INTERFACE_DO_GADGET
        finally:
            pad.stop()

    def test_a_entrada_sai_crua_e_o_output_do_jogo_chega_ao_controle(self, ensaio, monkeypatch):
        from hefesto_dualsense4unix.integrations import uhid_gamepad

        espiao = _EspiaoDoDiario(uhid_gamepad.logger)
        monkeypatch.setattr(uhid_gamepad, "logger", espiao)
        pedidos: list[tuple[int, int]] = []
        pad = ensaio.pad(rumble_sink=lambda w, s: pedidos.append((w, s)))
        ensaio.enumerado = ("hidraw9", INTERFACE_DO_GADGET)
        try:
            assert pad.start()
            assert ensaio.esperar(lambda: pad.is_bound)
            assert ensaio.jogo is not None
            pad.forward_buttons(frozenset({"cross"}))
            report = ensaio.jogo.recv(512)
            assert len(report) == 64 and report[0] == 0x01
            saida = bytearray(48)
            saida[0] = 0x02
            saida[1] = 0x03
            saida[3], saida[4] = 0x40, 0x80
            import time

            time.sleep(0.6)
            ensaio.jogo.send(bytes([0x08]) + bytes(46))
            ensaio.jogo.send(bytes(saida))
            assert ensaio.esperar(lambda: pad.output_count == 1)
            for _ in range(20):
                pad.pump_ff()
                if pedidos:
                    break
                time.sleep(0.02)
            assert pedidos and pedidos[-1] != (0, 0)
            assert pad.ff_report_estranho_count == 1
            assert pad.ff_report_estranho_amostra == (0x08, 47)
            assert ("warning", "pad_usb_leitura_falhou") not in espiao.eventos
        finally:
            pad.stop()

    def test_o_diario_guarda_o_comeco_do_comando_estranho_uma_vez_por_forma(
            self, ensaio, monkeypatch):
        from hefesto_dualsense4unix.integrations import uhid_gamepad

        espiao = _EspiaoDoDiario(uhid_gamepad.logger)
        monkeypatch.setattr(uhid_gamepad, "logger", espiao)
        pad = ensaio.pad()
        ensaio.enumerado = ("hidraw9", INTERFACE_DO_GADGET)
        try:
            assert pad.start() and ensaio.esperar(lambda: pad.is_bound)
            time.sleep(0.6)
            estranho = bytes((0x08, 0x26, 0x01)) + bytes(45)
            for _ in range(3):
                ensaio.jogo.send(estranho)
            for outro in range(0x10, 0x1B):
                ensaio.jogo.send(bytes((outro,)) + bytes(10))
            assert ensaio.esperar(lambda: pad.ff_report_estranho_count == 14)
            ditos = [campos for (_nivel, evento), campos in zip(espiao.eventos, espiao.campos, strict=True)
                     if evento == "uhid_saida_estranha"]
            assert ditos[0] == {"player": pad.player, "report_id": 0x08, "tamanho": 48,
                                "comeco": "082601" + "00" * 13}
            assert [d["report_id"] for d in ditos] == [0x08, *range(0x10, 0x17)]
        finally:
            pad.stop()

    @pytest.mark.parametrize("do_sdl", [True, False])
    @pytest.mark.parametrize("inteiro", [True, False])
    def test_o_comando_no_formato_do_radio_chega_ao_controle(self, ensaio, inteiro, do_sdl):
        from hefesto_dualsense4unix.core import ds_output_report as rep

        luzes: list[tuple[int, int, int]] = []
        gatilhos: list[tuple[str, bytes]] = []
        pad = ensaio.pad(lightbar_sink=lambda *cor: luzes.append(cor),
                         trigger_sink=lambda lado, bloco: gatilhos.append((lado, bytes(bloco))))
        ensaio.enumerado = ("hidraw9", INTERFACE_DO_GADGET)
        try:
            assert pad.start() and ensaio.esperar(lambda: pad.is_bound)
            comum = bytearray(47)
            comum[0], comum[1] = 0x04, 0x04
            comum[10:14] = bytes((0x21, 0xFC, 0x03, 0x11))
            comum[44:47] = bytes((9, 80, 200))
            time.sleep(0.6)
            relato = bytearray(rep.build_bt_report(comum))
            if do_sdl:
                relato = bytearray(rep.BT_REPORT_LEN)
                relato[0], relato[1] = 0x31, 0x02
                relato[2:2 + len(comum)] = comum
                relato[-4:] = rep.bt_crc32(relato[:-4]).to_bytes(4, "little")
            relato[-1] ^= 0 if inteiro else 0xFF
            ensaio.jogo.send(bytes(relato))
            assert ensaio.esperar(lambda: pad.output_count + pad.ff_report_estranho_count == 1)
            assert pad.output_count == int(inteiro)
            for _ in range(20):
                pad.pump_ff()
                time.sleep(0.01)
            assert luzes == ([(9, 80, 200)] if inteiro else [])
            assert [(lado, b[:4]) for lado, b in gatilhos] == (
                [("right", bytes(comum[10:14]))] if inteiro else [])
        finally:
            pad.stop()

    def test_com_o_controle_mudo_o_pad_segue_falando_com_o_jogo(self, ensaio):
        pad = ensaio.pad()
        ensaio.enumerado = ("hidraw9", INTERFACE_DO_GADGET)
        try:
            assert pad.start() and ensaio.esperar(lambda: pad.is_bound)
            pad.forward_buttons(frozenset({"cross"}))
            relatos = [ensaio.jogo.recv(512)]
            fim = time.monotonic() + 0.5
            while time.monotonic() < fim:
                relatos.append(ensaio.jogo.recv(512))
            assert len(relatos) >= 30 and {(len(r), r[0]) for r in relatos} == {(64, 1)}
            assert relatos[-1][8] & 0x20
            assert relatos[-1][7] != relatos[-2][7]
        finally:
            pad.stop()

    @pytest.mark.parametrize("aberto", [True, False])
    def test_o_pad_do_uhid_so_fala_sem_parar_com_o_jogo_aberto(self, aberto):
        import socket

        from hefesto_dualsense4unix.integrations.uhid_gamepad import UhidDualSense

        nosso, jogo = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        nosso.setblocking(False)
        jogo.setblocking(False)
        pad = UhidDualSense(player=1)
        pad._fd, pad._started, pad._game_open = nosso.fileno(), True, aberto
        pad.forward_buttons(frozenset({"cross"}))
        pad._emit_if_changed()
        pad._iniciar_o_fio_do_uhid(nosso.fileno())
        try:
            time.sleep(0.4)
            relatos = []
            with contextlib.suppress(BlockingIOError):
                while True:
                    relatos.append(jogo.recv(512))
            assert len(relatos) >= 20 if aberto else len(relatos) <= 2
        finally:
            pad._parar_o_fio_do_uhid()
            pad._fd = None
            nosso.close()
            jogo.close()

    def test_sem_o_contrato_o_vpad_nasce_uhid_e_nao_pede_ao_broker(self, ensaio):
        ensaio.falta = ["usbip_vudc"]
        pad = ensaio.pad()
        try:
            assert pad.start() is True
            assert pad._gadget is None
            assert ensaio.pedidos == []
        finally:
            pad.stop()

    @pytest.mark.parametrize(
        "atraso_da_descida_s", [0.0, 0.05], ids=["descida-rapida", "descida-50ms"]
    )
    def test_sem_o_ioctl_o_contrato_vai_ao_doctor_e_o_vpad_nasce_uhid(
        self, ensaio, atraso_da_descida_s
    ):
        ensaio.ioctl_erro = errno.ENOTTY
        ensaio.atraso_da_descida_s = atraso_da_descida_s
        pad = ensaio.pad()
        try:
            assert pad.start() is True
            assert pad._gadget is None
            assert ensaio.esperar(lambda: ensaio.clientes[0].desmontados == ["hefesto-pad-0"])
            assert pad_usb.CONTRATO_DO_IOCTL in pad_usb.contrato_que_faltou_ao_montar()
        finally:
            pad.stop()

    def test_o_gadget_que_nao_enumera_volta_ao_uhid(self, ensaio):
        relogio = [100.0]
        pad = ensaio.pad(time_fn=lambda: relogio[0])
        try:
            assert pad.start()
            relogio[0] += 16.0
            assert ensaio.esperar(lambda: pad._gadget_falhou)
            pad.pump_ff()
            assert pad._gadget is None and pad.is_active
            assert ensaio.esperar(lambda: ensaio.clientes[0].desmontados == ["hefesto-pad-0"])
            assert pad_usb.contrato_que_faltou_ao_montar() == []
        finally:
            pad.stop()

    def test_sem_jogo_o_gadget_desce_com_o_vpad(self, ensaio):
        ensaio.enumerado = ("hidraw9", INTERFACE_DO_GADGET)
        pad = ensaio.pad()
        assert pad.start()
        assert ensaio.esperar(lambda: pad.is_bound)
        pad.stop()
        assert ensaio.clientes[0].desmontados == ["hefesto-pad-0"]
        assert pad_usb.interface_do_aparelho(IDENTIDADE) is None

    def test_com_o_jogo_aberto_o_gadget_espera_e_o_aparelho_o_retoma(self, ensaio):
        ensaio.enumerado = ("hidraw9", INTERFACE_DO_GADGET)
        ensaio.jogo_aberto = True
        pad = ensaio.pad()
        assert pad.start()
        assert ensaio.esperar(lambda: pad.is_bound)
        assert ensaio.jogo is not None
        pad.forward_buttons(frozenset({"cross"}))
        ensaio.jogo.recv(512)
        pad.stop()
        neutro = ensaio.jogo.recv(512)
        assert neutro[0] == 0x01 and neutro[1:5] == bytes([0x80] * 4)
        assert neutro[8] == 0x08
        assert ensaio.clientes[0].desmontados == []
        assert pad_usb.interface_do_aparelho(IDENTIDADE) == INTERFACE_DO_GADGET
        de_volta = ensaio.pad()
        try:
            assert de_volta.start()
            assert len(ensaio.pedidos) == 1
            assert de_volta.is_bound
        finally:
            de_volta.stop()
        assert ensaio.ug._GADGETS_ESTACIONADOS.quantos() == 1
        ensaio.jogo_aberto = False
        assert ensaio.ug._GADGETS_ESTACIONADOS.varrer() == 1
        assert ensaio.clientes[0].desmontados == ["hefesto-pad-0"]

    def test_o_estacionado_desce_quando_o_jogo_fecha(self, ensaio):
        ensaio.enumerado = ("hidraw9", INTERFACE_DO_GADGET)
        ensaio.jogo_aberto = True
        pad = ensaio.pad()
        assert pad.start()
        assert ensaio.esperar(lambda: pad.is_bound)
        pad.stop()
        estacionados = ensaio.ug._GADGETS_ESTACIONADOS
        assert estacionados.varrer() == 0
        ensaio.jogo_aberto = False
        assert estacionados.varrer() == 1
        assert ensaio.clientes[0].desmontados == ["hefesto-pad-0"]


class TestOPadEmUsbNaoQuebraOResto:
    def test_em_enumeracao_o_pad_esta_vivo_para_o_coop(self, ensaio):
        from unittest.mock import MagicMock

        from hefesto_dualsense4unix.daemon.subsystems.gamepad import vpad_vivo

        relogio = [100.0]
        pad = ensaio.pad(time_fn=lambda: relogio[0])
        try:
            assert pad.start()
            assert pad._started is False
            assert vpad_vivo(pad) is True
            relogio[0] += 16.0
            assert ensaio.esperar(lambda: pad._gadget_falhou)
            assert vpad_vivo(pad) is False
        finally:
            pad.stop()
        assert vpad_vivo(MagicMock(_started=False)) is False

    def test_o_estacionado_do_aparelho_que_ficou_sem_adocao_desce_pelo_prazo_da_volta(
        self, ensaio, monkeypatch
    ):
        import time

        monkeypatch.setattr(ensaio.ug, "_GADGET_VARRE_S", 3600.0)
        ensaio.enumerado = ("hidraw9", INTERFACE_DO_GADGET)
        ensaio.jogo_aberto = True
        ensaio.aparelho_presente = True
        pad = ensaio.pad()
        assert pad.start()
        assert ensaio.esperar(lambda: pad.is_bound)
        pad.stop()
        estacionados = ensaio.ug._GADGETS_ESTACIONADOS
        prazo = ensaio.ug._GADGET_RETOMA_S
        t0 = time.monotonic()
        assert estacionados.quantos() == 1
        assert estacionados.varrer(agora=t0 + 1.0) == 0
        ensaio.aparelho_presente = False
        assert estacionados.varrer(agora=t0 + prazo + 1.0) == 0
        assert ensaio.clientes[0].desmontados == []
        ensaio.aparelho_presente = True
        assert estacionados.varrer(agora=t0 + prazo + 2.0) == 0
        assert estacionados.varrer(agora=t0 + 2 * prazo + 1.5) == 0
        assert estacionados.varrer(agora=t0 + 2 * prazo + 2.0) == 1
        assert estacionados.quantos() == 0
        assert ensaio.clientes[0].desmontados == ["hefesto-pad-0"]

    def test_o_aparelho_que_demora_a_voltar_retoma_o_mesmo_gadget(self, ensaio, monkeypatch):
        import time

        monkeypatch.setattr(ensaio.ug, "_GADGET_VARRE_S", 3600.0)
        ensaio.enumerado = ("hidraw9", INTERFACE_DO_GADGET)
        ensaio.jogo_aberto = True
        pad = ensaio.pad()
        assert pad.start()
        assert ensaio.esperar(lambda: pad.is_bound)
        t0 = time.monotonic()
        pad.stop()
        estacionados = ensaio.ug._GADGETS_ESTACIONADOS
        assert ensaio.ug._GADGETS_ESTACIONADOS.quantos() == 1
        for passo in (5.0, 10.0, 14.0):
            assert estacionados.varrer(agora=t0 + passo) == 0
        ensaio.aparelho_presente = True
        assert estacionados.varrer(agora=t0 + 14.5) == 0
        assert ensaio.clientes[0].desmontados == []
        de_volta = ensaio.pad()
        try:
            assert de_volta.start()
            assert len(ensaio.pedidos) == 1
            assert de_volta.is_bound
            assert ensaio.ug._GADGETS_ESTACIONADOS.quantos() == 0
            assert ensaio.ug.o_pad_do_aparelho_nasceu(IDENTIDADE) is False
            assert pad_usb.interface_do_aparelho(IDENTIDADE) == INTERFACE_DO_GADGET
            assert ensaio.clientes[0].desmontados == []
        finally:
            de_volta.stop()

    def test_a_adocao_sem_o_gadget_derruba_o_estacionado_na_hora(self, ensaio, monkeypatch):
        monkeypatch.setattr(ensaio.ug, "_GADGET_VARRE_S", 3600.0)
        ensaio.enumerado = ("hidraw9", INTERFACE_DO_GADGET)
        ensaio.jogo_aberto = True
        ensaio.aparelho_presente = True
        pad = ensaio.pad()
        assert pad.start()
        assert ensaio.esperar(lambda: pad.is_bound)
        pad.stop()
        assert ensaio.ug._GADGETS_ESTACIONADOS.quantos() == 1
        assert ensaio.ug.o_pad_do_aparelho_nasceu("aa:bb:cc:00:00:99") is False
        assert ensaio.clientes[0].desmontados == []
        assert ensaio.ug.o_pad_do_aparelho_nasceu(IDENTIDADE) is True
        assert ensaio.ug._GADGETS_ESTACIONADOS.quantos() == 0
        assert ensaio.clientes[0].desmontados == ["hefesto-pad-0"]
        assert pad_usb.interface_do_aparelho(IDENTIDADE) is None

    def _os_pads_do_jogo(
        self, ensaio: EnsaioDoGadget, monkeypatch: pytest.MonkeyPatch, lugares: tuple[int, ...]
    ) -> dict[int, Any]:
        monkeypatch.setattr(ensaio.ug, "_GADGET_VARRE_S", 3600.0)
        monkeypatch.setattr(ensaio.ug, "HIDRAW_DO_GADGET", _o_no_do_serial)
        monkeypatch.setattr(ensaio.ug, "_enderecos_no_kernel", lambda: frozenset())
        ensaio.jogo_aberto = True
        ensaio.aparelho_presente = True
        pads = {n: ensaio.pad(player=n, identity=_aparelho(n)) for n in lugares}
        for pad in pads.values():
            assert pad.start()
            assert ensaio.esperar(lambda pad=pad: pad.is_bound)
        return pads

    def test_quem_assume_o_lugar_com_o_jogo_aberto_fica_com_o_gadget_do_lugar(
        self, ensaio, monkeypatch
    ):
        pads = self._os_pads_do_jogo(ensaio, monkeypatch, (1, 2, 3, 4))
        mac_do_4 = pads[4].mac
        serial_do_4 = ensaio.pedidos[3][0]
        pads[4].stop()
        pads[1].ancorar_no_aparelho(_aparelho(4))
        novo = ensaio.pad(player=4, identity=_aparelho(1))
        try:
            assert novo.start()
            assert len(ensaio.pedidos) == 4
            assert novo._gadget is not None and novo._gadget.serial == serial_do_4
            assert novo.is_bound
            assert novo.mac == mac_do_4
            assert ensaio.guardadas[0x09][1:7] == ensaio.ug._mac_to_report_bytes(mac_do_4)
            assert ensaio.ug.o_pad_do_aparelho_nasceu(_aparelho(1), 4) is False
            assert [c.desmontados for c in ensaio.clientes] == [[], [], [], []]
            assert pad_usb.interface_do_aparelho(_aparelho(1)) == _interface(4)
            assert pad_usb.interface_do_aparelho(_aparelho(4)) == _interface(1)
        finally:
            novo.stop()
            for n in (1, 2, 3):
                pads[n].stop()

    def test_dois_que_trocam_de_lugar_trocam_de_gadget_sem_derrubar_nenhum(
        self, ensaio, monkeypatch
    ):
        pads = self._os_pads_do_jogo(ensaio, monkeypatch, (2, 3))
        macs = {n: pad.mac for n, pad in pads.items()}
        for pad in pads.values():
            pad.stop()
        novos = {}
        try:
            for lugar, dono in ((2, 3), (3, 2)):
                novos[lugar] = ensaio.pad(player=lugar, identity=_aparelho(dono))
                assert novos[lugar].start()
                ensaio.ug.o_pad_do_aparelho_nasceu(_aparelho(dono), lugar)
            assert len(ensaio.pedidos) == 2
            assert {n: pad.mac for n, pad in novos.items()} == macs
            assert [c.desmontados for c in ensaio.clientes] == [[], []]
            assert ensaio.ug._GADGETS_ESTACIONADOS.quantos() == 0
        finally:
            for pad in novos.values():
                pad.stop()

    def test_o_pad_que_nasce_fora_do_gadget_derruba_o_do_lugar_dele(self, ensaio, monkeypatch):
        pads = self._os_pads_do_jogo(ensaio, monkeypatch, (2, 3))
        for pad in pads.values():
            pad.stop()
        assert ensaio.ug.o_pad_do_aparelho_nasceu(_aparelho(2), 3) is True
        assert [c.desmontados for c in ensaio.clientes] == [[], ["hefesto-pad-1"]]
        assert ensaio.ug._GADGETS_ESTACIONADOS.quantos() == 1

    def test_o_gadget_que_cai_com_o_jogo_aberto_volta_ao_uhid(self, ensaio):
        ensaio.enumerado = ("hidraw9", INTERFACE_DO_GADGET)
        ensaio.jogo_aberto = True
        pad = ensaio.pad()
        try:
            assert pad.start()
            assert ensaio.esperar(lambda: pad.is_bound)
            assert ensaio.jogo is not None
            ensaio.jogo.close()
            pad.forward_buttons(frozenset({"cross"}))
            assert pad._gadget_caiu is False
            ensaio.enumerado = None
            pad.forward_buttons(frozenset({"circle"}))
            assert ensaio.esperar(lambda: pad._gadget_caiu, segundos=6.0)
            pad.pump_ff()
            assert pad._gadget is None and pad.is_active
            assert ensaio.esperar(lambda: ensaio.clientes[0].desmontados == ["hefesto-pad-0"])
            assert ensaio.ug._GADGETS_ESTACIONADOS.quantos() == 0
            assert pad_usb.contrato_que_faltou_ao_montar() == []
        finally:
            pad.stop()


def _sysfs_do_aparelho(raiz: Path) -> tuple[Path, Path]:
    hidraw = raiz / "class" / "hidraw"
    entrada = raiz / "class" / "input"
    hidraw.mkdir(parents=True)
    entrada.mkdir(parents=True)
    return hidraw, entrada


def _hidraw(raiz: Path, classe: Path, nome, devpath, uniq):
    hid = raiz / devpath
    hid.mkdir(parents=True)
    _escrever(hid / "uevent", _uevent("0005:0000054C:00000CE6", uniq=uniq))
    (classe / nome).mkdir()
    (classe / nome / "device").symlink_to(hid)


class TestOAparelhoPresente:
    def _pergunta(self, identidade, hidraw: Path, entrada: Path):
        return pad_usb.aparelho_presente(
            identidade, raiz_class_hidraw=str(hidraw), raiz_class_input=str(entrada)
        )

    def test_o_aparelho_pelo_radio_esta_aqui(self, tmp_path):
        hidraw, entrada = _sysfs_do_aparelho(tmp_path)
        _hidraw(tmp_path, hidraw, "hidraw3", "devices/bt/0005:054C:0CE6.0003", MAC_DO_EDGE)
        assert self._pergunta(MAC_DO_EDGE, hidraw, entrada) is True
        assert self._pergunta(MAC_DO_EDGE.replace(":", "").upper(), hidraw, entrada) is True

    def test_o_aparelho_so_pelo_uniq_do_evdev_esta_aqui(self, tmp_path):
        hidraw, entrada = _sysfs_do_aparelho(tmp_path)
        _escrever(entrada / "input7" / "uniq", MAC_DO_EDGE + "\n")
        assert self._pergunta(MAC_DO_EDGE, hidraw, entrada) is True

    def test_o_aparelho_que_saiu_nao_esta(self, tmp_path):
        hidraw, entrada = _sysfs_do_aparelho(tmp_path)
        _hidraw(tmp_path, hidraw, "hidraw3", "devices/bt/0005:054C:0CE6.0003",
                "aa:bb:cc:00:00:22")
        _escrever(entrada / "input7" / "uniq", "aa:bb:cc:00:00:22\n")
        assert self._pergunta(MAC_DO_EDGE, hidraw, entrada) is False

    def test_o_pad_nosso_com_o_mesmo_uniq_nao_e_o_aparelho(self, tmp_path):
        hidraw, entrada = _sysfs_do_aparelho(tmp_path)
        _hidraw(tmp_path, hidraw, "hidraw4", "devices/virtual/misc/uhid/0005:054C:0CE6.0004",
                MAC_DO_EDGE)
        _escrever(tmp_path / "devices/virtual/misc/uhid/0005:054C:0CE6.0004/uevent",
                  _uevent("0005:0000054C:00000CE6", phys="hefesto-vpad-1", uniq=MAC_DO_EDGE))
        assert self._pergunta(MAC_DO_EDGE, hidraw, entrada) is False

    def test_na_duvida_o_aparelho_esta_aqui(self, tmp_path):
        hidraw, entrada = _sysfs_do_aparelho(tmp_path)
        assert self._pergunta("path:/dev/input/event7", hidraw, entrada) is True
        assert self._pergunta(MAC_DO_EDGE, tmp_path / "nao-existe", entrada) is True


class TestOGetReportEOHidrawDoGadget:
    def test_a_struct_do_get_report_e_a_do_kernel(self):
        pacote = pad_usb.pacote_do_get_report(0x09, b"\x09" + bytes(19))
        assert len(pacote) == 72
        assert pacote[0] == 0x09 and pacote[1] == 0
        assert int.from_bytes(pacote[2:4], "little") == 20
        with pytest.raises(ValueError):
            pad_usb.pacote_do_get_report(0x20, bytes(65))
        chamadas: list[tuple[int, int, bytes]] = []
        pad_usb.escrever_get_report(7, 0x05, b"\x05", ioctl=lambda *a: chamadas.append(a))
        assert chamadas[0][:2] == (7, pad_usb.GADGET_HID_WRITE_GET_REPORT)

    def test_o_get_report_pendente_se_responde_com_a_feature_guardada(self, ensaio, monkeypatch):
        import select

        pad = ensaio.pad()
        try:
            assert pad.start()
            monkeypatch.setattr(pad_usb, "ler_o_id_do_get_report", lambda _fd: 0x20)
            ensaio.guardadas.clear()
            ensaio.ug._drenar_o_gadget(pad, pad._fd, select.POLLPRI)
            assert ensaio.guardadas == {0x20: pad._features[0x20]}
        finally:
            pad.stop()

    def test_o_hidraw_do_gadget_e_o_do_serial_dele_sob_o_vhci(self, tmp_path):
        sys_ = tmp_path / "sys"
        classe = sys_ / "class" / "hidraw"
        classe.mkdir(parents=True)
        series = {}

        def aparelho(nome, usb_device: Path, serial):
            hid = usb_device / f"{usb_device.name}:1.0" / "0003:054C:0CE6.0001"
            hid.mkdir(parents=True)
            (classe / nome).mkdir()
            (classe / nome / "device").symlink_to(hid)
            series[str(usb_device / "serial")] = serial

        vhci = sys_ / "devices" / "platform" / "vhci_hcd.0" / "usb3"
        aparelho("hidraw3", vhci / "3-1", "hefesto-pad-02fe00800001")
        aparelho("hidraw4", vhci / "3-2", "hefesto-pad-02fe00800002")
        fisico = sys_ / "devices" / "pci0000:00" / "usb1"
        aparelho("hidraw1", fisico / "1-4", "hefesto-pad-02fe00800002")

        def ler(caminho):
            return series.get(caminho, "")

        achado = pad_usb.hidraw_do_gadget(
            "hefesto-pad-02fe00800002", raiz_class_hidraw=str(classe), ler=ler
        )
        assert achado == ("hidraw4", "/devices/platform/vhci_hcd.0/usb3/3-2/3-2:1.0")
        assert pad_usb.hidraw_do_gadget(
            "hefesto-pad-02fe00800009", raiz_class_hidraw=str(classe), ler=ler
        ) is None
        assert pad_usb.hidraw_do_gadget("teclado", raiz_class_hidraw=str(classe), ler=ler) is None


def _usb_da_mesa(
    sysfs: Path, pai, nome, *, vid, pid, dev, serial = ""
) -> Path:
    raiz = sysfs / pai / nome
    (raiz / f"{nome}:1.0").mkdir(parents=True)
    (raiz / f"{nome}:1.0" / "uevent").write_text("DEVTYPE=usb_interface\n")
    for attr, valor in {
        "busnum": nome.split("-")[0], "devnum": "2", "idVendor": vid,
        "idProduct": pid, "dev": dev, "serial": serial, "product": "x",
    }.items():
        (raiz / attr).write_text(valor + "\n")
    ligacoes = sysfs / "bus" / "usb" / "devices"
    ligacoes.mkdir(parents=True, exist_ok=True)
    (ligacoes / nome).symlink_to(raiz)
    return raiz


@pytest.fixture
def mesa_do_som(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    sysfs = tmp_path / "sys"
    _usb_da_mesa(sysfs, "devices/platform/vhci_hcd.0/usb3", "3-1", vid="054c", pid="0ce6",
                dev="189:257", serial=pad_usb.serial_do_pad("02:fe:00:80:00:01"))
    _usb_da_mesa(sysfs, "devices/pci0000:00/0000:00:14.0/usb1", "1-2", vid="046d",
                pid="c52b", dev="189:2")
    _usb_da_mesa(sysfs, "devices/pci0000:00/0000:00:14.0/usb1", "1-3", vid="1a2c",
                pid="2124", dev="189:3")
    monkeypatch.setattr(pad_usb, "_INTERFACE_DO_APARELHO", {})
    return sysfs


class TestOSomSeAncoraNoGadget:
    def test_o_aparelho_com_gadget_ancora_nele_e_o_sem_gadget_fica_sem_ancora(self, mesa_do_som):
        from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh

        com, sem = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02"
        interface = "/devices/platform/vhci_hcd.0/usb3/3-1/3-1:1.0"
        pad_usb.registrar_gadget(com, interface)
        propria = eh.ancora_propria(com)
        assert propria is not None and propria.declarado == interface
        assert eh.ancora_propria(sem) is None
        assert eh.a_porta_e_dele(com, propria)
        assert not eh.a_porta_e_dele(sem, propria)

    def test_o_no_de_som_e_o_pad_dao_o_mesmo_container(self, mesa_do_som, tmp_path):
        import re

        from hefesto_dualsense4unix.integrations import audio_ks_dualsense as ks
        from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh

        uniq = "aa:bb:cc:00:00:01"
        pad_usb.registrar_gadget(uniq, "/devices/platform/vhci_hcd.0/usb3/3-1/3-1:1.0")
        ancora = eh.ancora_propria(uniq)
        assert ancora is not None
        props = eh.propriedades_do_endpoint(uniq, ancora, rotulo="Háptica")
        caminho = re.search(r"sysfs\.path=(\S+)", props)
        assert caminho is not None
        sink = (
            "Sink #7\n\tName: alsa_output.usb-Sony_x.HiFi__Speaker__sink\n\tProperties:\n"
            '\t\tdevice.vendor.id = "054c"\n\t\tdevice.product.id = "0ce6"\n'
            f'\t\tsysfs.path = "{caminho.group(1)}"\n'
        )
        udev = tmp_path / "udev"
        udev.mkdir()
        (udev / "c189:257").write_text("1234567\n")
        em_json = pj.json_do_longo(sink)
        controles = ks.controles_no_radio(
            mesa_do_som, usec_pela_pasta(udev), runner=lambda _a: em_json)
        assert len(controles) == 1
        c = controles[0]
        assert (c.container_vid, c.container_pid, c.bus, c.dev, c.usec) == (
            0x054C, 0x0CE6, 3, 2, 1234567,
        )


def test_o_alto_falante_ancora_o_no_do_aparelho_no_gadget_dele(monkeypatch, tmp_path):
    from hefesto_dualsense4unix.integrations import endpoint_de_haptica as eh
    from tests.unit import apoio_a_haptica_chega_a_quem_entra_depois as h

    mesa_v3 = h.mesa.__wrapped__(monkeypatch, tmp_path)  # type: ignore[attr-defined]
    monkeypatch.setattr(pad_usb, "_INTERFACE_DO_APARELHO", {})
    _usb_da_mesa(mesa_v3.sysfs, "devices/platform/vhci_hcd.0/usb5", "5-1", vid="054c",
                 pid="0ce6", dev="189:513", serial=pad_usb.serial_do_pad("02:fe:00:80:00:03"))
    interface = "/devices/platform/vhci_hcd.0/usb5/5-1/5-1:1.0"
    pad_usb.registrar_gadget(h._P3, interface)
    for uniq, lugar in ((h._P3, 3), (h._P4, 4)):
        mesa_v3.assentos[uniq] = lugar
    mesa_v3.volta(h._Controle(h._P3, "bt", "/dev/hidraw3"), h._Controle(h._P4, "bt", "/dev/hidraw4"))
    assert h._ancora_do_aparelho(mesa_v3.servidor, h._P3) == interface
    assert mesa_v3.servidor.do_nome(eh.nome_do_endpoint(h._P4)) == []
    do_gadget = [c for c in mesa_v3.registro() if c.bus == 5]
    assert [(c.bus, c.dev) for c in do_gadget] == [(5, 2)]


def _pelo_vhci(serial: str | None):
    from tests.unit.apoio_o_fisico_nasce_escondido_em_qualquer_maquina import Aparelho, Elo

    hid = "0003:054C:0CE6.0010"
    attrs = {"idVendor": "054c", "idProduct": "0ce6"}
    if serial is not None:
        attrs["serial"] = serial
    return Aparelho(
        f"/devices/platform/vhci_hcd.0/usb3/3-1/3-1:1.0/{hid}/hidraw/hidraw9",
        [
            Elo(hid, "hid", "playstation"),
            Elo("3-1:1.0", "usb", "usbhid"),
            Elo("3-1", "usb", "usb", attrs),
            Elo("usb3", "usb", "usb", {"idVendor": "1d6b", "idProduct": "0002"}),
            Elo("vhci_hcd.0", "platform", "vhci_hcd"),
        ],
    )


@pytest.mark.parametrize("maquina", ["as-duas", "nenhuma", "so-game-devices-udev", "arch-so-steam"])
class TestARegra73AbreOPadEmUsb:
    def _rodar(self, tmp_path: Path, maquina, ap):
        from tests.unit import apoio_o_fisico_nasce_escondido_em_qualquer_maquina as udev

        raiz = udev.montar(tmp_path, terceiros=udev.TERCEIROS_POR_MAQUINA[maquina])
        return udev.rodar(ap, raiz)

    def test_o_pad_em_usb_nasce_aberto_para_o_jogo(self, tmp_path, maquina):
        ap = self._rodar(tmp_path, maquina, _pelo_vhci(pad_usb.serial_do_pad("02:fe:00:80:00:01")))
        assert ap.acl_da_sessao and ap.modo == "0660"

    @pytest.mark.parametrize("serial", [None, "", "8c41f2000000", "HEFESTO"])
    def test_o_edge_fisico_por_usbip_segue_fechado(self, tmp_path, maquina, serial):
        from tests.unit import apoio_o_fisico_nasce_escondido_em_qualquer_maquina as udev

        fechado, motivo = udev._fechado(self._rodar(tmp_path, maquina, _pelo_vhci(serial)))
        assert fechado, motivo

    def test_o_serial_do_hefesto_fora_do_vhci_nao_abre_o_cabo(self, tmp_path, maquina):
        from tests.unit import apoio_o_fisico_nasce_escondido_em_qualquer_maquina as udev

        ap = udev.pelo_cabo("0df2")
        ap.pais[2].attrs["serial"] = pad_usb.serial_do_pad("02:fe:00:80:00:01")
        fechado, motivo = udev._fechado(self._rodar(tmp_path, maquina, ap))
        assert fechado, motivo


def _modulos(tmp_path: Path, carregados: tuple[str, ...]) -> tuple[Path, Path]:
    raiz = tmp_path / "module"
    raiz.mkdir()
    for nome in carregados:
        (raiz / nome).mkdir()
    lib = tmp_path / "lib-modules"
    lib.mkdir()
    (lib / "modules.dep").write_text("kernel/drivers/usb/gadget/udc/dummy_hcd.ko.zst:\n")
    (lib / "modules.builtin").write_text("")
    return raiz, lib


def _doctor_do_pad(tmp_path: Path, raiz: Path, lib: Path):
    import subprocess
    import sys

    doctor = Path(__file__).resolve().parents[2] / "scripts" / "doctor.sh"
    feito = subprocess.run(
        ["bash", "-c",
         f'source "{doctor}"; '
         f"_python_do_produto() {{ printf '%s\\n' '{sys.executable}'; }}; "
         "check_o_pad_em_usb"],
        capture_output=True, text=True, timeout=60, check=False,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path),
             "HEFESTO_RAIZ_MODULOS": str(raiz), "HEFESTO_LIB_MODULES": str(lib)},
    )
    return feito.stdout + feito.stderr


class TestSemOKernelODoctorDizOContrato:
    def test_o_system_check_nomeia_o_que_falta(self, tmp_path):
        from hefesto_dualsense4unix.core import system_check

        raiz, lib = _modulos(tmp_path, ("libcomposite", "usb_f_hid"))
        assert system_check.contrato_do_pad_em_usb(
            raiz_modulos=str(raiz), lib_modules=str(lib)
        ) == ["usbip_vudc", "vhci_hcd"]

    def test_o_doctor_avisa_o_contrato_que_falta(self, tmp_path):
        raiz, lib = _modulos(tmp_path, ("libcomposite", "usb_f_hid", "vhci_hcd"))
        saida = _doctor_do_pad(tmp_path, raiz, lib)
        assert "[WARN]" in saida and "usbip_vudc" in saida
        assert "nasce uhid" in saida

    def test_com_o_contrato_o_doctor_diz_que_o_pad_nasce_em_usb(self, tmp_path):
        raiz, lib = _modulos(tmp_path, pad_usb.MODULOS_DO_GADGET)
        saida = _doctor_do_pad(tmp_path, raiz, lib)
        assert "[ OK ]" in saida and "[WARN]" not in saida

    def test_o_vudc_carregado_com_quatro_vagas_e_avisado(self, tmp_path):
        raiz, lib = _modulos(tmp_path, pad_usb.MODULOS_DO_GADGET)
        (raiz / "usbip_vudc" / "parameters").mkdir()
        (raiz / "usbip_vudc" / "parameters" / "num").write_text("4\n")
        saida = _doctor_do_pad(tmp_path, raiz, lib)
        assert "[WARN]" in saida and "4 vagas" in saida and "do pad 5 em diante" in saida
        (raiz / "usbip_vudc" / "parameters" / "num").write_text("8\n")
        saida = _doctor_do_pad(tmp_path, raiz, lib)
        assert "[ OK ]" in saida and "[WARN]" not in saida

    def test_o_daemon_avisa_uma_vez_e_o_pad_nasce_uhid(self, ensaio, monkeypatch):
        avisos: list[dict[str, Any]] = []
        monkeypatch.setattr(ensaio.ug, "_CONTRATOS_JA_AVISADOS", set())
        monkeypatch.setattr(
            ensaio.ug.logger, "warning",
            lambda evento, **kw: avisos.append({"evento": evento, **kw}),
        )
        ensaio.falta = ["vhci_hcd"]
        for _ in range(2):
            pad = ensaio.pad()
            try:
                assert pad.start() and pad._gadget is None
            finally:
                pad.stop()
        sem = [a for a in avisos if a["evento"] == "pad_usb_sem_contrato_fica_o_uhid"]
        assert sem == [{"evento": "pad_usb_sem_contrato_fica_o_uhid", "contratos": ["vhci_hcd"]}]


def test_a_pergunta_do_jogo_aberto_fica_fora_do_fio_do_aperto(ensaio, monkeypatch):
    import threading
    from types import SimpleNamespace

    fios: list[int] = []

    def jogo_aberto():
        fios.append(threading.get_ident())
        return True

    monkeypatch.setattr(ensaio.ug, "JOGO_ABERTO", jogo_aberto)
    pad = SimpleNamespace(
        _pedido_ao_broker=None, time_fn=lambda: 100.0, _gadget_outra_vez_em=0.0,
        blueprint=object(), player=1, _gadget_outra_vez=True,
    )
    assert ensaio.ug._tentar_o_gadget_outra_vez(pad) is False
    assert threading.get_ident() not in fios
    pedido = pad._pedido_ao_broker
    assert pedido is not None and pedido.esperar(2.0)
    assert fios and ensaio.pedidos == []
    assert ensaio.ug._tentar_o_gadget_outra_vez(pad) is False
    assert pad._gadget_outra_vez is True and pad._pedido_ao_broker is None
    assert threading.get_ident() not in fios


@pytest.mark.parametrize("enumerou", [True, False], ids=["enumerado", "a_caminho"])
@pytest.mark.parametrize("kernel", ["sai", "sai_tarde", "outro_no_lugar", "nunca_sai"])
def test_o_pad_seguinte_espera_o_kernel_tirar_os_nos_do_gadget(
    ensaio, monkeypatch, tmp_path, kernel, enumerou
):
    monkeypatch.setattr(ensaio.ug, "_USB_DO_VHCI", str(tmp_path / "vhci/usb*/*"))
    if kernel != "sai_tarde":
        monkeypatch.setattr(ensaio.ug, "_O_KERNEL_SOLTA_EM_S", 0.4)
    monkeypatch.setattr(ensaio.ug, "JOGO_ABERTO", lambda: False)
    ensaio.enumerado = ("hidraw9", INTERFACE_DO_GADGET) if enumerou else None
    pad = ensaio.pad()
    assert pad.start() and pad._gadget is not None
    assert not enumerou or ensaio.esperar(lambda: pad.is_bound)
    no = tmp_path / "vhci/usb9/9-1"
    no.mkdir(parents=True)
    (no / "serial").write_text(pad._gadget.serial.upper() + "\n")

    def o_kernel_solta():
        no.rename(tmp_path / "velho")

    ensaio.ug.parar_fora_do_tique(pad, estacionar=False)
    assert ensaio.ug.esperar_as_descidas(3.0)
    if kernel == "outro_no_lugar":
        o_kernel_solta()
        no.mkdir()
    elif kernel != "nunca_sai":
        threading.Timer(0.1 if kernel == "sai" else 1.3, o_kernel_solta).start()
    antes = time.monotonic()
    assert ensaio.ug.esperar_os_nos_que_saem()
    levou = time.monotonic() - antes

    assert no.exists() is not kernel.startswith("sai")
    assert (levou < 0.05) is (kernel == "outro_no_lugar") and levou < 2.9
    assert not ensaio.ug._A_SAIR_DO_KERNEL


def test_a_espera_pelo_broker_e_pelo_kernel_cabe_no_teto_de_quem_chama(monkeypatch, tmp_path):
    monkeypatch.setattr(uhid, "_A_SAIR_DO_KERNEL", {(str(tmp_path), tmp_path.stat().st_ino)})
    monkeypatch.setattr(
        uhid._DESCIDA_AO_BROKER, "esperar_quem_desce", lambda _segundos: time.sleep(0.2) or True
    )
    antes = time.monotonic()
    assert uhid.esperar_os_nos_que_saem(0.4)
    assert time.monotonic() - antes < 1.5
    assert not uhid._A_SAIR_DO_KERNEL


@pytest.mark.parametrize("quem", ["gadget_na_fila", "pedido_no_broker"])
def test_o_pad_seguinte_espera_o_gadget_que_ainda_vai_descer(quem):
    fila, pedido = uhid._DescidaAoBroker(), object()
    solta = threading.Event()
    gadget = SimpleNamespace(
        serial="s", _soltar_na_casa=lambda: None, _devolver_ao_broker=lambda: solta.wait(3.0)
    )
    if quem == "gadget_na_fila":
        fila.descer(cast(Any, gadget), object())
    else:
        fila.prometer(fila, pedido)
    assert not fila.esperar_quem_desce(0.05)
    solta.set()
    if quem == "pedido_no_broker":
        fila.cumprir(fila, pedido, None)
    assert fila.esperar_quem_desce(3.0)


@pytest.mark.parametrize("jogo", [True, False])
def test_a_parada_fora_do_tique_pergunta_pelo_jogo_fora_do_fio_de_quem_chama(
    ensaio, monkeypatch, jogo
):
    import threading

    fios: list[int] = []
    resposta = [jogo]
    solta = threading.Event()

    def jogo_aberto():
        fios.append(threading.get_ident())
        solta.wait(2.0)
        return resposta[0]

    ensaio.enumerado = ("hidraw9", INTERFACE_DO_GADGET)
    pad = ensaio.pad()
    assert pad.start()
    assert ensaio.esperar(lambda: pad.is_bound)
    assert ensaio.jogo is not None
    pad.forward_buttons(frozenset({"cross"}))
    ensaio.jogo.recv(512)
    serial = pad._gadget.serial
    estacionados = ensaio.ug._GADGETS_ESTACIONADOS
    monkeypatch.setattr(ensaio.ug, "JOGO_ABERTO", jogo_aberto)
    ensaio.ug.parar_fora_do_tique(pad)
    assert threading.get_ident() not in fios
    neutro = ensaio.jogo.recv(512)
    assert neutro[0] == 0x01 and neutro[1:5] == bytes([0x80] * 4)
    assert estacionados.quantos() == 0 and ensaio.clientes[0].desmontados == []
    assert not ensaio.ug._DESCIDA_AO_BROKER.esperar(serial, 0.05)
    if not jogo:
        solta.set()
        assert ensaio.ug.esperar_as_descidas(3.0)
        assert fios and threading.get_ident() not in fios
        assert estacionados.quantos() == 0
        assert ensaio.clientes[0].desmontados == ["hefesto-pad-0"]
        return
    threading.Timer(0.2, solta.set).start()
    de_volta = ensaio.pad()
    try:
        assert de_volta.start()
        assert fios and threading.get_ident() not in fios
        assert len(ensaio.pedidos) == 1 and de_volta.is_bound
        assert ensaio.clientes[0].desmontados == []
    finally:
        resposta[0] = False
        de_volta.stop()
    assert ensaio.ug.esperar_as_descidas(3.0)
    assert estacionados.quantos() == 0
    assert ensaio.clientes[0].desmontados == ["hefesto-pad-0"]


def _o_pad_herdado(
    ensaio: EnsaioDoGadget, monkeypatch: pytest.MonkeyPatch, jogador, relogio: list[float]
) -> tuple[Any, int, Any]:
    import socket

    from hefesto_dualsense4unix.utils import sd_notify

    monkeypatch.setattr(sd_notify, "_guardadas", {})
    monkeypatch.setattr(sd_notify, "_herdados", {})
    monkeypatch.setattr(sd_notify, "_no_deposito", set())
    monkeypatch.delenv("NOTIFY_SOCKET", raising=False)
    ensaio.enumerado = (f"hidraw{jogador}", _interface(jogador))
    pad = ensaio.pad(player=jogador, identity=_aparelho(jogador), time_fn=lambda: relogio[0])
    kernel, servico = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    herdado = servico.detach()
    nome = ensaio.ug._nome_do_uhid_no_deposito(pad)
    sd_notify._herdados[nome] = herdado
    sd_notify._no_deposito.add(nome)
    return pad, herdado, kernel


@pytest.mark.parametrize("jogador", [1, 2, 3, 4])
def test_o_pad_herdado_no_uhid_volta_ao_usb_so_quando_o_jogo_fecha(ensaio, monkeypatch, jogador):
    relogio = [100.0]
    identidade = _aparelho(jogador)
    ensaio.jogo_aberto = True
    pad, herdado, kernel = _o_pad_herdado(ensaio, monkeypatch, jogador, relogio)

    def bombear():
        relogio[0] += ensaio.ug._GADGET_VARRE_S + 0.1
        pad.pump_ff()
        assert ensaio.esperar(
            lambda: pad._pedido_ao_broker is None or pad._pedido_ao_broker.pronto
        )
        pad.pump_ff()

    try:
        assert pad.start()
        assert pad._fd == herdado and pad._gadget is None and ensaio.pedidos == []
        for _ in range(3):
            bombear()
            assert pad._fd == herdado and pad._gadget is None
        assert ensaio.pedidos == []

        ensaio.jogo_aberto = False
        bombear()
        assert pad._gadget is not None
        assert [p[2] for p in ensaio.pedidos] == [identidade]
        assert ensaio.esperar(lambda: pad.is_bound)
        assert pad_usb.interface_do_aparelho(identidade) == _interface(jogador)
    finally:
        pad.stop()
        kernel.close()


def test_o_pad_herdado_sem_o_contrato_do_nucleo_pergunta_uma_vez_e_fica_no_uhid(
    ensaio, monkeypatch
):
    relogio = [100.0]
    perguntas: list[int] = []

    def contrato() -> list[str]:
        perguntas.append(1)
        return ["dummy_hcd"]

    monkeypatch.setattr(ensaio.ug, "CONTRATO_QUE_FALTA", contrato)
    pad, herdado, kernel = _o_pad_herdado(ensaio, monkeypatch, 2, relogio)
    try:
        assert pad.start()
        for _ in range(4):
            relogio[0] += ensaio.ug._GADGET_VARRE_S + 0.1
            pad.pump_ff()
            assert ensaio.esperar(
                lambda: pad._pedido_ao_broker is None or pad._pedido_ao_broker.pronto
            )
            pad.pump_ff()
        assert len(perguntas) == 1
        assert pad._fd == herdado and pad._gadget is None and ensaio.pedidos == []
        assert pad._gadget_outra_vez is False
    finally:
        pad.stop()
        kernel.close()


@pytest.mark.parametrize(
    ("recusa", "passa"),
    [("pad_usb_sem_udc_livre", True), ("pad_usb_falhou", True),
     ("reject_serial_repetido", True), ("reject_alem_das_portas", True),
     ("pad_usb_sem_contrato", False), ("reject_bad_product", False)],
)
def test_o_pad_recusado_de_passagem_pelo_broker_volta_ao_usb_e_o_recusado_de_vez_para(
    ensaio, monkeypatch, recusa, passa
):
    relogio = [100.0]
    tentativas: list[float] = []
    do_ensaio = ensaio.ug.PEDIR_O_PAD_USB

    def pedir(serial, descritor, identidade, par: tuple[int, int]):
        tentativas.append(relogio[0])
        if len(tentativas) <= 3:
            ensaio.ug._RECUSAS_DO_BROKER[serial] = recusa
            return None
        ensaio.ug._RECUSAS_DO_BROKER.pop(serial, None)
        return do_ensaio(serial, descritor, identidade, par)

    monkeypatch.setattr(ensaio.ug, "_RECUSAS_DO_BROKER", {})
    monkeypatch.setattr(ensaio.ug, "_CLIENTES_RECUSADOS", {})
    monkeypatch.setattr(ensaio.ug, "PEDIR_O_PAD_USB", pedir)
    pad, herdado, kernel = _o_pad_herdado(ensaio, monkeypatch, 3, relogio)
    try:
        assert pad.start()
        for _ in range(40):
            relogio[0] += 1.0
            pad.pump_ff()
            assert ensaio.esperar(
                lambda: pad._pedido_ao_broker is None or pad._pedido_ao_broker.pronto
            )
            pad.pump_ff()
        if not passa:
            assert len(tentativas) == 1 and pad._gadget_outra_vez is False
            assert pad._fd == herdado and pad._gadget is None
            return
        assert len(tentativas) == 4
        intervalos = [b - a for a, b in itertools.pairwise(tentativas)]
        assert intervalos[0] < intervalos[1] < intervalos[2]
        assert pad._gadget is not None and ensaio.esperar(lambda: pad.is_bound)
        assert pad._recusas_passageiras == 0
    finally:
        pad.stop()
        kernel.close()


MACS_V4 = tuple(f"AA:BB:CC:00:00:0{n}" for n in range(1, 5))


UNIQS_V4 = tuple(m.replace(":", "").lower() for m in MACS_V4)


TRANSPORTES = (ConnectionType.USB, ConnectionType.BT, ConnectionType.USB, ConnectionType.BT)


MASCARAS = ("dualsense", "xbox")


NOME = "Acionador de mentira"


FISICO = "usb-0000:00:14.0-9/input0"


VENDOR, PRODUCT = "1234", "abcd"


CHAVE = chave_do_acionador(VENDOR, PRODUCT, NOME, FISICO)


TECLA_1 = ecodes.KEY_ENTER


PEDAL = ecodes.KEY_SPACE


def _handle(transporte: ConnectionType):
    inst = bp._PinnedPyDualSense.__new__(bp._PinnedPyDualSense)
    inst.leftMotor = 0
    inst.rightMotor = 0
    inst.light = DSLight()
    inst.audio = DSAudio()
    inst.triggerL = DSTrigger()
    inst.triggerR = DSTrigger()
    inst.conType = transporte
    inst._suppress_leds = True
    inst._rumble_active = False
    inst._rumble_stop_pending = False
    inst._bt_seq = 0
    inst._raw_trigger_right = None
    inst._raw_trigger_left = None
    inst.connected = True
    return inst


class _No:
    def __init__(self):
        self.teclas: set[int] = set()
        self.l2: int | None = None

    def write(self, tipo, codigo, valor):
        if tipo == ecodes.EV_KEY:
            (self.teclas.add if valor else self.teclas.discard)(codigo)
        elif tipo == ecodes.EV_ABS and codigo == ecodes.ABS_Z:
            self.l2 = valor

    def syn(self):
        pass


def _botao_do_pad(pad: UinputGamepad, nome):
    return str(BOTOES_POR_FLAVOR.get(pad.mascara_no_jogo, BUTTON_TO_UINPUT)[nome])


def _pad_v4(mascara) -> tuple[UinputGamepad, _No]:
    no = _No()
    pad = UinputGamepad(flavor=mascara)
    pad._device = no
    pad._ecodes = ecodes
    return pad, no


class _LeitorV4:
    grab_state = "held"

    def snapshot(self):
        return SimpleNamespace(lx=128, ly=128, rx=128, ry=128, l2_raw=0, r2_raw=0,
                               buttons_pressed=frozenset())


class _Acionador:
    def __init__(self):
        self.fila: list[Any] = []
        self.preso = False
        self.fechado = False
        self.saiu = False
        self.fd, self._escreve = os.pipe()

    def apertar(self, codigo, valor = 1):
        self.fila.append(SimpleNamespace(type=ecodes.EV_KEY, code=codigo, value=valor))
        os.write(self._escreve, b"!")

    def read_one(self):
        if self.saiu:
            raise OSError(19, "No such device")
        if not self.fila:
            return None
        os.read(self.fd, 1)
        return self.fila.pop(0)

    def grab(self):
        self.preso = True

    def ungrab(self):
        self.preso = False

    def close(self):
        if not self.fechado:
            self.fechado = True
            os.close(self.fd)
            os.close(self._escreve)


def _sys_de_mentira(raiz: Path) -> Path:
    for evento, nome, fisico, vendor, product in (
            ("event3", "Teclado da casa", "usb-0000:00:14.0-1/input0", "046d", "c31c"),
            ("event7", NOME, FISICO, VENDOR, PRODUCT)):
        dentro = raiz / evento / "device"
        (dentro / "id").mkdir(parents=True)
        (dentro / "name").write_text(nome + "\n")
        (dentro / "phys").write_text(fisico + "\n")
        (dentro / "id" / "vendor").write_text(vendor + "\n")
        (dentro / "id" / "product").write_text(product + "\n")
    return raiz


class _MesaV4:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, mascara,
                 controle: str | None, teclas: dict[str, str] | None = None):
        monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
        monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
        reader = EvdevReader(device_path=None)
        reader._device_path = None
        backend = bp.PyDualSenseController(evdev_reader=reader)
        backend._handles = {mac: _handle(t) for mac, t in zip(MACS_V4, TRANSPORTES, strict=True)}
        backend._primary_key = MACS_V4[0]
        pads = [_pad_v4(mascara) for _ in UNIQS_V4]
        self.pads = [pad for pad, _ in pads]
        self.nos = [no for _, no in pads]
        self.acionador = _Acionador()
        self.abertos: list[str] = []
        self.em_jogo = False
        self.agora = 0.0

        def abrir(evento):
            self.abertos.append(evento)
            return self.acionador

        self.ponte = gp.PonteDosAcionadores(
            raiz=_sys_de_mentira(tmp_path / "input"), abrir=abrir, relogio=lambda: self.agora)
        declarado = {} if controle is None else {CHAVE: {
            "nome": NOME, "controle": controle,
            "teclas": teclas if teclas is not None else {str(TECLA_1): "cross",
                                                         str(PEDAL): "l2"}}}
        self.daemon = SimpleNamespace(
            store=StateStore(),
            controller=SimpleNamespace(primary_uniq=UNIQS_V4[0]),
            config=SimpleNamespace(coop_enabled=True, gamepad_flavor=mascara),
            identity_registry=None,
            _gamepad_device=self.pads[0],
            _coop_manager=None,
            _hotkey_manager=None,
            _maquina=MaquinaConfig.model_validate({"acionadores": declarado}),
            _ponte_dos_acionadores=self.ponte,
            _janela_de_jogo_em_foco=lambda: self.em_jogo,
        )
        self.coop = CoopManager(self.daemon)
        for n, uniq in enumerate(UNIQS_V4[1:], 2):
            self.coop._players[uniq] = _SecondaryPlayer(
                identity=uniq, evdev_path=f"/dev/input/event{n + 10}",
                reader=cast(Any, _LeitorV4()), player_index=n, vpad=self.pads[n - 1])

    def tique(self):
        estado = SimpleNamespace(raw_lx=128, raw_ly=128, raw_rx=128, raw_ry=128,
                                 l2_raw=0, r2_raw=0)
        gp.andar_os_acionadores(self.daemon)
        gp.dispatch_gamepad(self.daemon, estado, frozenset())
        self.coop.forward_all()

    def com_a_cruz(self) -> list[bool]:
        cruz = [cast(int, getattr(ecodes, _botao_do_pad(pad, "cross"))) for pad in self.pads]
        return [c in no.teclas for c, no in zip(cruz, self.nos, strict=True)]


@pytest.fixture
def mesas():
    criadas: list[_MesaV4] = []
    yield criadas
    for a_mesa in criadas:
        a_mesa.ponte.parar()


@pytest.mark.parametrize("mascara", MASCARAS)
@pytest.mark.parametrize("jogador", range(4))
def test_a_tecla_do_acionador_sai_como_o_botao_escolhido_no_pad_daquele_controle(
    monkeypatch, tmp_path, mesas, mascara,
    jogador,
):
    mesa = _MesaV4(monkeypatch, tmp_path, mascara, UNIQS_V4[jogador])
    mesas.append(mesa)
    mesa.tique()
    assert mesa.abertos == ["event7"]
    assert mesa.com_a_cruz() == [False] * 4

    mesa.acionador.apertar(TECLA_1)
    mesa.tique()
    esperado = [n == jogador for n in range(4)]
    assert mesa.com_a_cruz() == esperado

    mesa.acionador.apertar(TECLA_1, 2)
    mesa.tique()
    assert mesa.com_a_cruz() == esperado

    mesa.acionador.apertar(TECLA_1, 0)
    mesa.tique()
    assert mesa.com_a_cruz() == [False] * 4


@pytest.mark.parametrize("mascara", MASCARAS)
@pytest.mark.parametrize("jogador", range(4))
def test_o_pedal_no_l2_aperta_o_gatilho_inteiro(monkeypatch, tmp_path, mesas, mascara, jogador):
    mesa = _MesaV4(monkeypatch, tmp_path, mascara, UNIQS_V4[jogador])
    mesas.append(mesa)
    mesa.acionador.apertar(PEDAL)
    mesa.tique()
    assert [no.l2 for no in mesa.nos] == [255 if n == jogador else 0 for n in range(4)]
    mesa.acionador.apertar(PEDAL, 0)
    mesa.tique()
    assert [no.l2 for no in mesa.nos] == [0, 0, 0, 0]


def test_sem_o_mapeamento_a_tecla_nao_chega_a_pad_nenhum(monkeypatch, tmp_path, mesas):
    mesa = _MesaV4(monkeypatch, tmp_path, "dualsense", None)
    mesas.append(mesa)
    mesa.acionador.apertar(TECLA_1)
    mesa.tique()
    assert mesa.abertos == []
    assert mesa.com_a_cruz() == [False] * 4


def test_a_tecla_sem_botao_escolhido_nao_vira_botao(monkeypatch, tmp_path, mesas):
    mesa = _MesaV4(monkeypatch, tmp_path, "dualsense", UNIQS_V4[0], {str(PEDAL): "circle"})
    mesas.append(mesa)
    mesa.acionador.apertar(TECLA_1)
    mesa.tique()
    assert mesa.com_a_cruz() == [False] * 4


def test_fora_do_jogo_o_aparelho_e_do_sistema_e_no_jogo_fica_preso(monkeypatch, tmp_path, mesas):
    mesa = _MesaV4(monkeypatch, tmp_path, "dualsense", UNIQS_V4[0])
    mesas.append(mesa)
    mesa.tique()
    assert not mesa.acionador.preso
    mesa.em_jogo, mesa.agora = True, gp.OLHAR_O_FOCO_A_CADA_S
    mesa.tique()
    assert mesa.acionador.preso
    mesa.em_jogo, mesa.agora = False, 2 * gp.OLHAR_O_FOCO_A_CADA_S
    mesa.tique()
    assert not mesa.acionador.preso
    mesa.em_jogo, mesa.agora = True, 3 * gp.OLHAR_O_FOCO_A_CADA_S
    mesa.tique()
    assert mesa.acionador.preso
    from hefesto_dualsense4unix.daemon.subsystems import rumble

    for nome in ("_largar_o_p1_que_nasce", "stop_motion_reader", "soltar_a_ativacao",
                 "_materialize_launch_env"):
        monkeypatch.setattr(gp, nome, lambda d: None)
    monkeypatch.setattr(rumble, "zero_motors_on_mode_exit", lambda d: None)
    mesa.daemon._gamepad_device = None
    gp.stop_gamepad_emulation(cast(Any, mesa.daemon), persist=False, release_grab=False)
    assert not mesa.acionador.preso and mesa.acionador.fechado


def test_o_aparelho_que_sai_da_porta_solta_a_tecla_e_volta_quando_volta(
    monkeypatch, tmp_path, mesas,
):
    mesa = _MesaV4(monkeypatch, tmp_path, "dualsense", UNIQS_V4[0])
    mesas.append(mesa)
    mesa.acionador.apertar(TECLA_1)
    mesa.tique()
    assert mesa.com_a_cruz()[0]
    mesa.acionador.saiu = True
    mesa.tique()
    assert mesa.com_a_cruz() == [False] * 4
    mesa.acionador.saiu = False
    mesa.agora = gp.PROCURAR_O_ACIONADOR_A_CADA_S
    mesa.tique()
    assert mesa.abertos == ["event7", "event7"]


def test_a_declaracao_que_esquece_o_acionador_fecha_o_aparelho(monkeypatch, tmp_path, mesas):
    mesa = _MesaV4(monkeypatch, tmp_path, "dualsense", UNIQS_V4[0])
    mesas.append(mesa)
    mesa.tique()
    bruto = fundir_declaracao(mesa.daemon._maquina.model_dump(), {"acionadores": {CHAVE: None}})
    mesa.daemon._maquina = MaquinaConfig.model_validate(bruto)
    mesa.tique()
    assert mesa.acionador.fechado


def test_daemon_sem_declaracao_nao_cria_ponte_nem_le_o_sys():
    for maquina in (None, MaquinaConfig(), SimpleNamespace(acionadores=object())):
        daemon = SimpleNamespace(_maquina=maquina)
        gp.andar_os_acionadores(daemon)
        assert gp.ponte_dos_acionadores(daemon) is None
        assert not hasattr(daemon, "_ponte_dos_acionadores")


def test_o_maquina_json_guarda_o_acionador_pela_chave_sem_endereco():
    assert CHAVE.startswith(f"{VENDOR}:{PRODUCT}:") and len(CHAVE) == 18
    assert FISICO not in CHAVE
    doc = MaquinaConfig.model_validate({"acionadores": {CHAVE: {
        "controle": UNIQS_V4[2], "teclas": {"28": "cross", "57": "l2"}}}})
    assert doc.acionadores[CHAVE].teclas == {"28": "cross", "57": "l2"}
    junto = fundir_declaracao(doc.model_dump(), {"acionadores": {CHAVE: {"teclas": {"57": None}}}})
    assert MaquinaConfig.model_validate(junto).acionadores[CHAVE].teclas == {"28": "cross"}
    ruins: tuple[dict[str, Any], ...] = (
        {"x": {}}, {CHAVE: {"teclas": {"28": "ps"}}},
        {CHAVE: {"teclas": {"tecla": "cross"}}}, {CHAVE: {"controle": "02fe000000ff"}})
    for ruim in ruins:
        with pytest.raises(ValueError):
            MaquinaConfig.model_validate({"acionadores": ruim})
    assert json.loads(doc.model_dump_json())["acionadores"][CHAVE]["controle"] == UNIQS_V4[2]


def test_dois_acionadores_iguais_em_portas_diferentes_sao_dois():
    outro = chave_do_acionador(VENDOR, PRODUCT, NOME, "usb-0000:00:14.0-4/input0")
    assert outro != CHAVE and outro.split(":")[:2] == CHAVE.split(":")[:2]
    assert chave_do_acionador(VENDOR, PRODUCT, NOME, FISICO) == CHAVE


RAIZ = Path(__file__).resolve().parents[2]


LUGAR = "AA:BB:CC:00:00:F0"


PLASTICOS = ("Cosmic Red", "Starlight Blue", "White", "Galactic Purple")


COLORWAYS = ("cosmic-red", "starlight-blue", "white", "galactic-purple")


@pytest.fixture
def a08():
    from tests.conftest import exigir_gi_real

    exigir_gi_real("importa `interface.pacotes.a08_conexoes`, que carrega o GTK")
    from hefesto_dualsense4unix.interface.pacotes import a08_conexoes

    a08_conexoes._RASCUNHO = None
    yield a08_conexoes
    a08_conexoes._RASCUNHO = None


class _PonteV4:
    def __init__(self):
        self.chamadas: list[dict[str, Any]] = []

    def machine_declare(self, declaracao: dict[str, Any]) -> tuple[bool, str | None]:
        from hefesto_dualsense4unix.utils import maquina

        self.chamadas.append(declaracao)
        maquina.gravar_maquina_com_descartes(declaracao)
        return True, None


def _declarado(teclas: dict[str, str] | None = None) -> MaquinaConfig:
    return MaquinaConfig.model_validate({"acionadores": {CHAVE: {
        "controle": UNIQS_V4[1], "teclas": teclas or {str(TECLA_1): "cross", str(PEDAL): "l2"}}}})


def _cena(a08, monkeypatch: pytest.MonkeyPatch, declaracao: MaquinaConfig) -> dict[str, Any]:
    ctx = SimpleNamespace(mesa=[{"uniq": MACS_V4[i], "nome": PLASTICOS[i], "cor": COLORWAYS[i]}
                                for i in range(4)])
    cena = {"aparelhos": a08._os_acionadores_declarados(declaracao, [{"id": LUGAR}]),
            "lugares": [{"id": LUGAR}],
            "quem_recebe": a08._quem_recebe_da_mesa(ctx, declaracao),
            "colorway_de": a08._colorways_da_mesa(ctx)}
    monkeypatch.setattr(a08, "_CENA_NA_TELA", cena)
    monkeypatch.setattr(a08, "_declaracao", lambda: declaracao)
    return cena


def test_o_clique_no_desenho_escolhe_o_botao_e_o_guardar_declara_pela_chave(a08, monkeypatch):
    from hefesto_dualsense4unix.utils import maquina

    _cena(a08, monkeypatch, _declarado())
    monkeypatch.setattr(a08, "_reler_a_declaracao", lambda: None)
    ponte = _PonteV4()
    assert a08.usar_como_botoes(None, {"alvo": CHAVE}, ponte) == {"armou": True}
    a08.acionador_botao(None, {"entrada": "circle", "forma": {"tecla": str(TECLA_1),
                                                               "acionador-quem": UNIQS_V4[3]}}, ponte)
    a08.acionador_botao(None, {"entrada": "stick_r", "forma": {"tecla": str(PEDAL)}}, ponte)
    with pytest.raises(ValueError):
        a08.acionador_botao(None, {"entrada": "ps", "forma": {"tecla": str(PEDAL)}}, ponte)
    assert ponte.chamadas == []
    a08.acionador_guardar(None, {"forma": {"acionador-quem": UNIQS_V4[3]}}, ponte)
    assert ponte.chamadas == [{"acionadores": {CHAVE: {
        "nome": None, "controle": UNIQS_V4[3],
        "teclas": {str(TECLA_1): "circle", str(PEDAL): "r3"}}}}]
    gravado = maquina.carregar_maquina().acionadores[CHAVE]
    assert (gravado.controle, gravado.teclas) == (UNIQS_V4[3], {str(TECLA_1): "circle",
                                                               str(PEDAL): "r3"})
    assert a08._RASCUNHO is None


def test_a_tecla_nova_chega_numa_thread_e_o_aparelho_nunca_fica_preso(a08, monkeypatch, tmp_path):
    import time

    _cena(a08, monkeypatch, _declarado({str(TECLA_1): "cross"}))
    monkeypatch.setattr(a08, "_RAIZ_DAS_ENTRADAS", str(_sys_de_mentira(tmp_path / "input")))
    acionador = _Acionador()
    abertos: list[str] = []

    def abrir(evento) -> _Acionador:
        abertos.append(evento)
        acionador.apertar(PEDAL, 0)
        acionador.apertar(PEDAL, 1)
        return acionador

    monkeypatch.setattr(a08, "_ABRIR_O_EVENTO", abrir)
    a08.usar_como_botoes(None, {"alvo": CHAVE}, None)
    assert a08.acionador_nova_tecla(None, {}, None) == {"armou": True}
    fim = time.monotonic() + 5
    while a08._RASCUNHO.esperando and time.monotonic() < fim:
        time.sleep(0.01)
    assert abertos == ["event7"] and acionador.fechado and not acionador.preso
    assert a08._RASCUNHO.teclas[-1] == [PEDAL, "Tecla 2", None]
    assert a08._RASCUNHO.sel == PEDAL
    teclas = a08.campos_do_acionador(a08._CENA_NA_TELA)["acionador-teclas"]
    assert f'value="{PEDAL}" data-linha="tecla" checked' in teclas


def test_o_aparelho_desligado_recusa_esperar_a_tecla(a08, monkeypatch, tmp_path):
    _cena(a08, monkeypatch, _declarado())
    (tmp_path / "vazio").mkdir()
    monkeypatch.setattr(a08, "_RAIZ_DAS_ENTRADAS", str(tmp_path / "vazio"))
    monkeypatch.setattr(a08, "_ABRIR_O_EVENTO", lambda e: pytest.fail("abriu sem aparelho"))
    with pytest.raises(RuntimeError, match="não está ligado"):
        a08.acionador_nova_tecla(None, {}, None)


def test_o_aparelho_que_o_sistema_nao_deixa_ler_falha_o_clique_e_nao_fica_esperando(
        a08, monkeypatch, tmp_path):
    _cena(a08, monkeypatch, _declarado())
    monkeypatch.setattr(a08, "_RAIZ_DAS_ENTRADAS", str(_sys_de_mentira(tmp_path / "input")))

    def recusar(evento):
        raise PermissionError(13, "Permission denied", f"/dev/input/{evento}")

    monkeypatch.setattr(a08, "_ABRIR_O_EVENTO", recusar)
    a08.usar_como_botoes(None, {"alvo": CHAVE}, None)
    with pytest.raises(RuntimeError, match=re.escape(FRASE_SEM_PERMISSAO_DE_LER)):
        a08.acionador_nova_tecla(None, {}, None)
    assert not a08._RASCUNHO.esperando


def test_sem_a_cor_lida_os_controles_se_separam_pela_via(a08):
    ctx = SimpleNamespace(mesa=[
        {"uniq": MACS_V4[0], "nome": "DualSense", "cor": "", "via": "USB"},
        {"uniq": MACS_V4[1], "nome": "DualSense", "cor": "", "via": "BT"},
        {"uniq": MACS_V4[2], "nome": "White", "cor": "white", "via": "BT"}])
    assert a08._quem_recebe_da_mesa(ctx, MaquinaConfig()) == [
        (UNIQS_V4[0], "DualSense · USB"), (UNIQS_V4[1], "DualSense · BT"), (UNIQS_V4[2], "White")]


def test_tirar_todas_as_teclas_esquece_o_acionador(a08, monkeypatch):
    _cena(a08, monkeypatch, _declarado())
    monkeypatch.setattr(a08, "_reler_a_declaracao", lambda: None)
    ponte = _PonteV4()
    a08.usar_como_botoes(None, {"alvo": CHAVE}, ponte)
    for linha in a08._RASCUNHO.teclas:
        linha[2] = None
    a08.acionador_guardar(None, {"forma": {}}, ponte)
    assert ponte.chamadas == [{"acionadores": {CHAVE: None}}]


def test_os_quatro_gestos_novos_tem_linha_na_camada(a08):
    from hefesto_dualsense4unix.interface.pacotes import camada

    for nome in ("usar-como-botoes", "acionador-nova-tecla", "acionador-botao",
                 "acionador-guardar"):
        assert ("08-conexoes.html", nome) in camada.CAMADA


def test_o_tique_da_pagina_escreve_a_janela_do_acionador(a08, monkeypatch):
    from hefesto_dualsense4unix.interface import aba08

    monkeypatch.setattr(a08, "cena_do_radio", lambda _ctx: aba08.CENA_DO_RADIO)
    monkeypatch.setattr(a08, "_CENA_NA_TELA", {})
    campos = a08.campos_do_radio(None)
    assert not set(campos) & {c for c in a08.campos_da_secao(aba08.CENA_DO_RADIO)
                              if c.startswith("acionador-")}
    assert campos["acionador-desenho"] == "cosmic-red"
    assert campos["acionador-titulo"] == "Acionador USB · usar como botões de"
    assert ">Pedal<" in campos["acionador-teclas"] and ">L2<" in campos["acionador-teclas"]
    assert 'selected>Cosmic Red' in campos["acionador-quem"]
    assert campos["acionador-brilho"] == (
        "#acionador #ac-cross .peca,#acionador #ac-circle .peca,#acionador #ac-l2 .peca"
        "{fill:var(--purple) !important}")


def test_a_tecla_que_perdeu_o_botao_sai_do_maquina_json(a08, monkeypatch):
    from hefesto_dualsense4unix.utils import maquina

    maquina.gravar_maquina_com_descartes(_declarado().model_dump(exclude_none=True))
    _cena(a08, monkeypatch, _declarado())
    monkeypatch.setattr(a08, "_reler_a_declaracao", lambda: None)
    ponte = _PonteV4()
    a08.usar_como_botoes(None, {"alvo": CHAVE}, ponte)
    next(t for t in a08._RASCUNHO.teclas if t[0] == PEDAL)[2] = None
    a08.acionador_guardar(None, {"forma": {}}, ponte)
    assert ponte.chamadas[-1]["acionadores"][CHAVE]["teclas"] == {str(TECLA_1): "cross",
                                                                  str(PEDAL): None}
    assert maquina.carregar_maquina().acionadores[CHAVE].teclas == {str(TECLA_1): "cross"}


_CLICAR_O_CIRCULO = r"""
(function(){
  const radio = document.querySelectorAll('#acionador .ac-tecla input')[1];
  const g = document.querySelector('#acionador g[data-entrada="circle"]');
  if (!radio || !g) { return 'sem a tecla 2 ou o círculo'; }
  radio.checked = true;
  g.dispatchEvent(new MouseEvent('click', {bubbles: true, cancelable: true}));
  return 'clicou';
})()
"""


def test_o_clique_no_botao_do_desenho_sai_do_ouvinte_do_piloto_com_a_tecla():
    from tests.conftest import exigir_gi_real

    exigir_gi_real("abre a página num WebKit")
    import gi

    gi.require_version("Gtk", "3.0")
    gi.require_version("WebKit2", "4.1")
    from gi.repository import GLib, Gtk, WebKit2

    from hefesto_dualsense4unix.interface import hefesto_vivo, onde

    if not Gtk.init_check(None)[0]:
        pytest.skip("sem sessão gráfica — o WebKit não abre")
    mensagens: list[dict[str, Any]] = []
    respostas: list[str] = []
    ucm = WebKit2.UserContentManager()
    ucm.register_script_message_handler("hefesto")
    ucm.connect("script-message-received::hefesto",
                lambda _u, r: mensagens.append(json.loads(r.get_js_value().to_string())))
    view = WebKit2.WebView.new_with_user_content_manager(ucm)
    janela = Gtk.OffscreenWindow()
    janela.set_default_size(1212, 809)
    janela.add(view)
    janela.show_all()
    fila = [hefesto_vivo.BOOTSTRAP, _CLICAR_O_CIRCULO]

    def seguinte():
        if not fila:
            GLib.timeout_add(300, lambda: (Gtk.main_quit(), False)[1])
            return False
        js = fila.pop(0)

        def respondeu(v, res, _u = None):
            try:
                respostas.append(v.evaluate_javascript_finish(res).to_string())
            except Exception as erro:
                respostas.append(f"ERRO {erro}")
            GLib.idle_add(seguinte)

        view.evaluate_javascript(js, -1, None, None, None, respondeu, None)
        return False

    def carregou(_v, evento):
        if evento == WebKit2.LoadEvent.FINISHED:
            seguinte()

    view.connect("load-changed", carregou)
    view.load_uri(onde.pagina("08-conexoes.html", publicado=False).as_uri())
    guarda = GLib.timeout_add(30000, Gtk.main_quit)
    try:
        Gtk.main()
    finally:
        GLib.source_remove(guarda)
        janela.destroy()
    assert respostas == ["ok", "clicou"]
    gestos = [m for m in mensagens if m.get("gesto") == "acionador-botao"]
    assert len(gestos) == 1
    assert gestos[0]["entrada"] == "circle"
    assert gestos[0]["forma"]["tecla"] == "257"


MAC_1 = "aabbcc001100"


MAC_2 = "aabbcc001122"


class _EcV5:
    EV_SYN = 0x00
    EV_KEY = 0x01
    EV_ABS = 0x03
    EV_FF = 0x15
    EV_UINPUT = 0x0101
    UI_FF_UPLOAD = 1
    UI_FF_ERASE = 2
    ABS_X = 0x00
    ABS_Y = 0x01
    ABS_Z = 0x02
    ABS_RX = 0x03
    ABS_RY = 0x04
    ABS_RZ = 0x05
    ABS_HAT0X = 0x10
    ABS_HAT0Y = 0x11
    BTN_A = 0x130
    BTN_B = 0x131
    BTN_X = 0x133
    BTN_Y = 0x134
    BTN_TL = 0x136
    BTN_TR = 0x137
    BTN_SELECT = 0x13A
    BTN_START = 0x13B
    BTN_MODE = 0x13C
    BTN_THUMBL = 0x13D
    BTN_THUMBR = 0x13E
    FF_RUMBLE = 0x50
    FF_PERIODIC = 0x51
    FF_SQUARE = 0x58
    FF_TRIANGLE = 0x59
    FF_SINE = 0x5A
    FF_GAIN = 0x60


def _event(etype, code, value) -> SimpleNamespace:
    return SimpleNamespace(type=etype, code=code, value=value)


def _rumble_effect(
    effect_id, *, strong, weak, duration_ms = 0
) -> SimpleNamespace:
    return SimpleNamespace(
        type=_EcV5.FF_RUMBLE,
        id=effect_id,
        ff_replay=SimpleNamespace(length=duration_ms, delay=0),
        u=SimpleNamespace(
            ff_rumble_effect=SimpleNamespace(strong_magnitude=strong, weak_magnitude=weak),
            ff_periodic_effect=SimpleNamespace(magnitude=0),
        ),
    )


def _periodic_effect(effect_id, *, magnitude, duration_ms = 0) -> SimpleNamespace:
    return SimpleNamespace(
        type=_EcV5.FF_PERIODIC,
        id=effect_id,
        ff_replay=SimpleNamespace(length=duration_ms, delay=0),
        u=SimpleNamespace(
            ff_rumble_effect=SimpleNamespace(strong_magnitude=0, weak_magnitude=0),
            ff_periodic_effect=SimpleNamespace(magnitude=magnitude),
        ),
    )


class _FakeUInput:
    instances: ClassVar[list[_FakeUInput]] = []
    fail_with_ff = False

    def __init__(self, events: dict[int, list[Any]], **kwargs):
        if type(self).fail_with_ff and _EcV5.EV_FF in events:
            raise OSError("EV_FF não suportado (fake)")
        self.events = events
        self.kwargs = kwargs
        self.writes: list[tuple[int, int, int]] = []
        self.closed = False
        self.queue: deque[SimpleNamespace] = deque()
        self.pending_uploads: dict[int, SimpleNamespace] = {}
        self.pending_erases: dict[int, int] = {}
        self.uploads_done: list[SimpleNamespace] = []
        self.erases_done: list[SimpleNamespace] = []
        type(self).instances.append(self)

    def write(self, etype, code, value):
        self.writes.append((etype, code, value))

    def syn(self):
        return

    def close(self):
        self.closed = True

    def read_one(self) -> SimpleNamespace | None:
        return self.queue.popleft() if self.queue else None

    def begin_upload(self, request_id) -> SimpleNamespace:
        return SimpleNamespace(
            request_id=request_id, retval=-1, effect=self.pending_uploads[request_id]
        )

    def end_upload(self, upload: SimpleNamespace):
        self.uploads_done.append(upload)

    def begin_erase(self, request_id) -> SimpleNamespace:
        return SimpleNamespace(
            request_id=request_id, retval=-1, effect_id=self.pending_erases[request_id]
        )

    def end_erase(self, erase: SimpleNamespace):
        self.erases_done.append(erase)


    def game_uploads(self, effect: SimpleNamespace, *, request_id):
        self.pending_uploads[request_id] = effect
        self.queue.append(_event(_EcV5.EV_UINPUT, _EcV5.UI_FF_UPLOAD, request_id))

    def game_erases(self, effect_id, *, request_id):
        self.pending_erases[request_id] = effect_id
        self.queue.append(_event(_EcV5.EV_UINPUT, _EcV5.UI_FF_ERASE, request_id))

    def game_plays(self, effect_id, *, repeats = 1):
        self.queue.append(_event(_EcV5.EV_FF, effect_id, repeats))

    def game_stops(self, effect_id):
        self.queue.append(_event(_EcV5.EV_FF, effect_id, 0))

    def game_sets_gain(self, gain):
        self.queue.append(_event(_EcV5.EV_FF, _EcV5.FF_GAIN, gain))


def _install_fake_evdev(monkeypatch: pytest.MonkeyPatch) -> type[_FakeUInput]:
    _FakeUInput.instances = []
    _FakeUInput.fail_with_ff = False
    mod = types.ModuleType("evdev")
    mod.UInput = _FakeUInput  # type: ignore[attr-defined]
    mod.AbsInfo = _AbsInfo  # type: ignore[attr-defined]
    mod.ecodes = _EcV5  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "evdev", mod)
    monkeypatch.setattr("hefesto_dualsense4unix.integrations.uinput_gamepad.a_conta_que_espera_o_login", lambda: None)
    return _FakeUInput


def _make_vpad(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[UinputGamepad, _FakeUInput, list[tuple[int, int]], list[float]]:
    _install_fake_evdev(monkeypatch)
    sink_calls: list[tuple[int, int]] = []
    clock = [100.0]
    gp = UinputGamepad.for_flavor(
        "dualsense", rumble_sink=lambda weak, strong: sink_calls.append((weak, strong))
    )
    gp.time_fn = lambda: clock[0]
    assert gp.start() is True
    return gp, _FakeUInput.instances[0], sink_calls, clock


class TestVpadFF:
    def test_upload_play_sink_recebe_convertido(self, monkeypatch):
        gp, dev, sink, _ = _make_vpad(monkeypatch)
        dev.game_uploads(_rumble_effect(0, strong=0xFFFF, weak=0x8000), request_id=7)
        dev.game_plays(0)

        gp.pump_ff()

        assert [u.retval for u in dev.uploads_done] == [0]
        assert sink == [(0x80, 0xFF)], "vibracao.rumble.ff: o forte vai à esquerda, o fraco à direita"

    def test_stop_zera_o_rumble(self, monkeypatch):
        gp, dev, sink, _ = _make_vpad(monkeypatch)
        dev.game_uploads(_rumble_effect(0, strong=0xFFFF, weak=0xFFFF), request_id=1)
        dev.game_plays(0)
        gp.pump_ff()
        dev.game_stops(0)

        gp.pump_ff()

        assert sink == [(0xFF, 0xFF), (0, 0)]

    def test_duracao_expira_zera_sem_stop(self, monkeypatch):
        gp, dev, sink, clock = _make_vpad(monkeypatch)
        dev.game_uploads(_rumble_effect(0, strong=0x4000, weak=0, duration_ms=100), request_id=1)
        dev.game_plays(0)
        gp.pump_ff()
        assert sink == [(0, 0x40)]

        clock[0] += 0.050
        gp.pump_ff()
        assert sink == [(0, 0x40)]

        clock[0] += 0.060
        gp.pump_ff()
        assert sink == [(0, 0x40), (0, 0)]

    def test_duracao_zero_toca_ate_o_jogo_mandar_parar(self, monkeypatch):
        gp, dev, sink, clock = _make_vpad(monkeypatch)
        dev.game_uploads(
            _rumble_effect(0, strong=0x8000, weak=0, duration_ms=0), request_id=1
        )
        dev.game_plays(0)
        gp.pump_ff()
        assert sink == [(0, 0x80)]

        for _ in range(4):
            clock[0] += 29
            gp.pump_ff()
        assert sink == [(0, 0x80)]

        dev.game_stops(0)
        gp.pump_ff()
        assert sink == [(0, 0x80), (0, 0)]

    def test_play_com_repeticoes_estica_o_deadline(self, monkeypatch):
        gp, dev, sink, clock = _make_vpad(monkeypatch)
        dev.game_uploads(_rumble_effect(0, strong=0x4000, weak=0, duration_ms=100), request_id=1)
        dev.game_plays(0, repeats=3)
        gp.pump_ff()

        clock[0] += 0.150
        gp.pump_ff()
        assert sink == [(0, 0x40)]

        clock[0] += 0.200
        gp.pump_ff()
        assert sink[-1] == (0, 0)

    def test_reupload_do_mesmo_id_atualiza_magnitudes(self, monkeypatch):
        gp, dev, sink, _ = _make_vpad(monkeypatch)
        dev.game_uploads(_rumble_effect(0, strong=0xFFFF, weak=0xFFFF), request_id=1)
        dev.game_plays(0)
        gp.pump_ff()
        dev.game_uploads(_rumble_effect(0, strong=0x2000, weak=0x1000), request_id=2)

        gp.pump_ff()

        assert sink == [(0xFF, 0xFF), (0x10, 0x20)]

    def test_erase_para_efeito_em_curso(self, monkeypatch):
        gp, dev, sink, _ = _make_vpad(monkeypatch)
        dev.game_uploads(_rumble_effect(3, strong=0xFFFF, weak=0), request_id=1)
        dev.game_plays(3)
        gp.pump_ff()
        dev.game_erases(3, request_id=2)

        gp.pump_ff()

        assert [e.retval for e in dev.erases_done] == [0]
        assert sink == [(0, 0xFF), (0, 0)]

    def test_gain_escala_o_rumble(self, monkeypatch):
        gp, dev, sink, _ = _make_vpad(monkeypatch)
        dev.game_sets_gain(0x8000)
        dev.game_uploads(_rumble_effect(0, strong=0xFFFF, weak=0xFFFF), request_id=1)
        dev.game_plays(0)

        gp.pump_ff()

        assert sink == [(0x80, 0x80)]

    def test_periodic_mapeia_para_os_dois_motores(self, monkeypatch):
        gp, dev, sink, _ = _make_vpad(monkeypatch)
        dev.game_uploads(_periodic_effect(0, magnitude=0x4000), request_id=1)
        dev.game_plays(0)

        gp.pump_ff()

        assert sink == [(0x80, 0x80)]

    def test_efeitos_simultaneos_somam_com_clamp(self, monkeypatch):
        gp, dev, sink, _ = _make_vpad(monkeypatch)
        dev.game_uploads(_rumble_effect(0, strong=0xC000, weak=0x1000), request_id=1)
        dev.game_uploads(_rumble_effect(1, strong=0xC000, weak=0x1000), request_id=2)
        dev.game_plays(0)
        dev.game_plays(1)

        gp.pump_ff()

        assert sink == [(0x20, 0xFF)]

    def test_throttle_sink_so_quando_muda(self, monkeypatch):
        gp, dev, sink, _ = _make_vpad(monkeypatch)
        dev.game_uploads(_rumble_effect(0, strong=0x8000, weak=0x8000), request_id=1)
        dev.game_plays(0)
        gp.pump_ff()
        gp.pump_ff()
        gp.pump_ff()

        assert sink == [(0x80, 0x80)]

    def test_ambiente_sem_ff_degrada_sem_crash(self, monkeypatch):
        fake = _install_fake_evdev(monkeypatch)
        fake.fail_with_ff = True
        sink: list[tuple[int, int]] = []
        gp = UinputGamepad.for_flavor("xbox", rumble_sink=lambda w, s: sink.append((w, s)))

        assert gp.start() is True
        assert gp.ff_supported is False
        dev = fake.instances[0]
        assert _EcV5.EV_FF not in dev.events

        gp.pump_ff()
        gp.forward_analog(lx=1, ly=2, rx=3, ry=4, l2=5, r2=6)
        assert sink == []
        assert len(dev.writes) == 6

    def test_sink_que_lanca_nao_derruba_o_pump(self, monkeypatch):
        _install_fake_evdev(monkeypatch)

        def _boom(_weak, _strong):
            raise RuntimeError("HID caiu")

        gp = UinputGamepad.for_flavor("dualsense", rumble_sink=_boom)
        assert gp.start() is True
        dev = _FakeUInput.instances[0]
        dev.game_uploads(_rumble_effect(0, strong=0xFFFF, weak=0), request_id=1)
        dev.game_plays(0)

        gp.pump_ff()

    def test_stop_do_vpad_zera_rumble_fisico(self, monkeypatch):
        gp, dev, sink, _ = _make_vpad(monkeypatch)
        dev.game_uploads(_rumble_effect(0, strong=0xFFFF, weak=0xFFFF), request_id=1)
        dev.game_plays(0)
        gp.pump_ff()

        gp.stop()

        assert sink == [(0xFF, 0xFF), (0, 0)]
        assert dev.closed is True

    def test_xbox_flavor_tambem_anuncia_ff(self, monkeypatch):
        fake = _install_fake_evdev(monkeypatch)
        gp = UinputGamepad.for_flavor("xbox")
        assert gp.start() is True
        assert _EcV5.EV_FF in fake.instances[0].events
        assert gp.ff_supported is True


class _FakeBackend:
    def __init__(self, uniqs: tuple[str, ...] = (MAC_1, MAC_2)):
        self._uniqs = list(uniqs)
        self._target: int | None = None
        self.rumbles: list[tuple[str | None, int, int]] = []
        self.target_calls: list[int | None] = []
        self.primary_uniq: str | None = uniqs[0] if uniqs else None

    def set_output_target(self, index: int | None) -> int | None:
        self.target_calls.append(index)
        self._target = index
        return index

    def get_output_target_index(self) -> int | None:
        return self._target

    def set_rumble_for(self, uniq, weak, strong):
        if uniq not in self._uniqs:
            return False
        self.rumbles.append((uniq, weak, strong))
        return True

    def set_rumble(self, weak, strong):
        self.rumbles.append((None, weak, strong))


def _make_daemon(
    *,
    policy = "balanceado",
    rumble_active: tuple[int, int] | None = None,
    battery = 80,
    controller: Any | None = None,
):
    ctrl_state = SimpleNamespace(battery_pct=battery)
    return SimpleNamespace(
        config=SimpleNamespace(
            rumble_active=rumble_active,
            rumble_policy=policy,
            rumble_policy_custom_mult=0.7,
        ),
        controller=controller if controller is not None else _FakeBackend(),
        store=SimpleNamespace(snapshot=lambda: SimpleNamespace(controller=ctrl_state)),
        _last_auto_mult=0.7,
        _last_auto_change_at=0.0,
    )


class TestApplyGameRumble:
    def test_rumble_fixado_manual_vence_o_ff(self):
        daemon = _make_daemon(rumble_active=(10, 20))
        gp_mod.apply_game_rumble(daemon, 200, 200)
        assert daemon.controller.rumbles == []

    def test_politica_global_aplica_multiplicador(self):
        daemon = _make_daemon(policy="custom")
        daemon.config.rumble_policy_custom_mult = 0.5
        gp_mod.apply_game_rumble(daemon, 200, 100)
        assert daemon.controller.rumbles == [(None, 100, 50)]

    def test_target_por_mac_via_api_por_uniq_sem_flip(self):
        backend = _FakeBackend()
        daemon = _make_daemon(controller=backend)
        gp_mod.apply_game_rumble(daemon, 255, 255, target_uniq=MAC_2)

        assert backend.rumbles == [(MAC_2, 255, 255)]
        assert backend.target_calls == []
        assert backend.get_output_target_index() is None

    def test_target_nao_toca_selecao_previa_da_usuaria(self):
        backend = _FakeBackend()
        backend.set_output_target(0)
        backend.target_calls.clear()
        daemon = _make_daemon(controller=backend)
        gp_mod.apply_game_rumble(daemon, 100, 100, target_uniq=MAC_2)

        assert backend.rumbles == [(MAC_2, 100, 100)]
        assert backend.get_output_target_index() == 0
        assert backend.target_calls == []

    def test_mac_pedido_e_nao_casado_nao_vira_broadcast(self):
        backend = _FakeBackend()
        daemon = _make_daemon(controller=backend)
        gp_mod.apply_game_rumble(daemon, 90, 90, target_uniq="ffffffffffff")
        assert backend.rumbles == []
        assert backend.target_calls == []

    def test_sem_endereco_pedido_broadcast_continua_legitimo(self):
        rumbles: list[tuple[int, int]] = []
        controller = SimpleNamespace(
            set_rumble=lambda weak, strong: rumbles.append((weak, strong))
        )
        daemon = _make_daemon(controller=controller)
        gp_mod.apply_game_rumble(daemon, 80, 90, target_uniq=None)
        assert rumbles == [(80, 90)]

    def test_sink_do_primario_mira_o_primario(self):
        backend = _FakeBackend()
        daemon = _make_daemon(controller=backend)
        sink = gp_mod.make_primary_rumble_sink(daemon)
        sink(64, 128)
        assert backend.rumbles == [(MAC_1, 64, 128)]


class TestCoopPlayerRumbleSink:
    def test_sink_do_jogador_mira_o_mac_dele(self):
        backend = _FakeBackend()
        daemon = _make_daemon(controller=backend)
        mgr = CoopManager(daemon)
        sink = mgr._make_player_rumble_sink(MAC_2)
        sink(32, 200)
        assert backend.rumbles == [(MAC_2, 32, 200)]

    def test_identidade_sem_mac_cai_em_broadcast(self):
        backend = _FakeBackend()
        daemon = _make_daemon(controller=backend)
        mgr = CoopManager(daemon)
        sink = mgr._make_player_rumble_sink("path:/dev/input/event9")
        sink(10, 20)
        assert backend.rumbles == [(None, 10, 20)]
        assert backend.target_calls == []


@pytest.fixture
def flag(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(session_mod, "config_dir", lambda ensure=False: tmp_path)
    return tmp_path / _GAMEPAD_EMULATION_FLAG_FILE


@pytest.fixture
def daemon() -> Daemon:
    return Daemon(controller=FakeControllerV6(), config=DaemonConfig())


class _VpadV6:
    def __init__(self, flavor):
        self.flavor = flavor
        self.backend = "uhid"

    def stop(self):  # pragma: no cover
        return


def _perfil_de_jogo(flavor: str | None) -> Profile:
    mode: dict[str, Any] = {"kind": "gamepad"}
    if flavor is not None:
        mode["gamepad_flavor"] = flavor
    return Profile.model_validate(
        {
            "name": "Ficticio07",
            "version": 1,
            "match": {"type": "criteria", "window_class": ["steam_app_9931993"]},
            "priority": 97,
            "mode": mode,
        }
    )


def _vpad_obedece(daemon: Daemon, monkeypatch: pytest.MonkeyPatch) -> list[str | None]:
    pedidos: list[str | None] = []

    def _desfecho(enabled, flavor: str | None = None, *, origin = "manual"):
        pedidos.append(flavor)
        daemon.config.gamepad_emulation_enabled = enabled
        if not enabled:
            daemon._gamepad_device = None
            return EMU_DESLIGADO
        alvo = flavor or daemon.config.gamepad_flavor
        daemon.config.gamepad_flavor = alvo
        daemon._gamepad_device = _VpadV6(alvo)
        return EMU_APLICADO

    monkeypatch.setattr(daemon, "set_gamepad_emulation_desfecho", _desfecho)
    return pedidos


def _vpad_desobedece(daemon: Daemon, monkeypatch: pytest.MonkeyPatch, *, desfecho):

    def _fixo(enabled, flavor: str | None = None, *, origin = "manual"):
        return desfecho

    monkeypatch.setattr(daemon, "set_gamepad_emulation_desfecho", _fixo)


def test_a_regua_ve_o_arquivo(flag):
    assert not flag.exists()
    save_gamepad_emulation(True, "xbox")
    assert flag.read_text(encoding="utf-8").strip() == "xbox"
    assert load_gamepad_emulation() == (True, "xbox")


def test_a_mascara_do_perfil_nao_vira_o_padrao_da_maquina(daemon, flag, monkeypatch):
    save_gamepad_emulation(True, "xbox")
    _vpad_obedece(daemon, monkeypatch)

    perfil = _perfil_de_jogo("dualsense")
    assert daemon.apply_profile_mode(perfil.mode, profile=perfil) == "aplicado"

    assert daemon._gamepad_device is not None
    assert daemon._gamepad_device.flavor == "dualsense"
    assert flag.read_text(encoding="utf-8").strip() == "xbox", (
        "o perfil de um jogo voltou a promover a máscara dele a padrão da "
        "máquina — é o contágio que tirou o giroscópio do FICTICIO03")


def test_o_boot_devolve_o_xbox_que_o_vazamento_deixou(daemon, flag, monkeypatch):
    from hefesto_dualsense4unix.daemon.lifecycle import (
        _a_mascara_do_usuario_sem_o_vazamento,
    )

    save_gamepad_emulation(True, "xbox")

    assert _a_mascara_do_usuario_sem_o_vazamento("xbox") == "dualsense"
    assert flag.read_text(encoding="utf-8").strip() == "dualsense"
    assert _a_mascara_do_usuario_sem_o_vazamento("dualsense") == "dualsense"


def test_perfil_sem_opiniao_de_mascara_nao_escreve_nada(daemon, flag, monkeypatch):
    save_gamepad_emulation(True, "xbox")
    _vpad_obedece(daemon, monkeypatch)

    perfil = _perfil_de_jogo(None)
    daemon.apply_profile_mode(perfil.mode, profile=perfil)

    assert flag.read_text(encoding="utf-8").strip() == "xbox"


def test_sem_opiniao_e_sem_vpad_de_pe_nao_carimba_o_default(daemon, flag, monkeypatch):
    save_gamepad_emulation(True, "xbox")
    daemon.config.gamepad_emulation_enabled = False
    daemon._gamepad_device = None
    _vpad_desobedece(daemon, monkeypatch, desfecho="falhou")

    perfil = _perfil_de_jogo(None)
    daemon.apply_profile_mode(perfil.mode, profile=perfil)

    assert daemon._gamepad_device is None
    assert flag.read_text(encoding="utf-8").strip() == "xbox"


def test_o_desligado_de_proposito_do_usuario_nao_e_ressuscitado(
    daemon, tmp_path, flag, monkeypatch
):
    save_gamepad_emulation(False)
    assert (tmp_path / _GAMEPAD_DISABLED_FLAG_FILE).exists()
    _vpad_obedece(daemon, monkeypatch)

    perfil = _perfil_de_jogo("dualsense")
    daemon.apply_profile_mode(perfil.mode, profile=perfil)

    assert not flag.exists()
    assert (tmp_path / _GAMEPAD_DISABLED_FLAG_FILE).exists()


@pytest.mark.parametrize("desfecho", ["falhou", "recusado_steam_input"])
def test_so_grava_o_que_o_vpad_vestiu_de_verdade(daemon, flag, monkeypatch, desfecho):
    save_gamepad_emulation(True, "xbox")
    daemon.config.gamepad_emulation_enabled = True
    daemon._gamepad_device = _VpadV6("xbox")
    _vpad_desobedece(daemon, monkeypatch, desfecho=desfecho)

    perfil = _perfil_de_jogo("dualsense")
    daemon.apply_profile_mode(perfil.mode, profile=perfil)

    assert flag.read_text(encoding="utf-8").strip() == "xbox"


def test_mascara_adiada_por_jogo_aberto_nao_chega_ao_disco(daemon, flag, monkeypatch):
    save_gamepad_emulation(True, "xbox")
    daemon.config.gamepad_emulation_enabled = True
    daemon._gamepad_device = _VpadV6("xbox")
    daemon._game_signal = type("Sinal", (), {"authority": "game"})()
    _vpad_desobedece(daemon, monkeypatch, desfecho=EMU_BLOQUEADO_POR_JOGO)

    perfil = _perfil_de_jogo("dualsense")
    assert (
        daemon.apply_profile_mode(perfil.mode, profile=perfil) == "adiado_jogo_aberto"
    )

    assert flag.read_text(encoding="utf-8").strip() == "xbox"
    assert daemon._gamepad_device.flavor == "xbox"


def test_a_mascara_do_perfil_atravessa_o_modo_nativo(daemon, flag, monkeypatch):
    save_gamepad_emulation(True, "xbox")
    daemon.config.gamepad_emulation_enabled = True
    daemon.config.gamepad_flavor = "dualsense"
    daemon._gamepad_device = _VpadV6("dualsense")

    monkeypatch.setattr(daemon, "_release_controller_to_game", lambda **_k: None)
    monkeypatch.setattr(daemon, "_reapply_last_profile", lambda: None)
    monkeypatch.setattr(daemon, "_zero_rumble_motors", lambda: None)
    monkeypatch.setattr(session_mod, "save_native_mode", lambda *a, **k: None)

    daemon.set_native_mode(True, origin="profile")
    assert daemon._native_emu_stash["gamepad"] == [True, "dualsense"]

    pedidos: list[tuple[bool, str | None]] = []

    def _voltou(
        enabled,
        flavor: str | None = None,
        *,
        origin = "manual",
        caminho: str | None = None,
    ):
        pedidos.append((enabled, flavor))
        return "aplicado"

    monkeypatch.setattr(daemon, "set_gamepad_emulation_desfecho", _voltou)
    daemon.set_native_mode(False, reapply=False, restore_stash=True, origin="profile")

    assert pedidos == [(True, "dualsense")]


pytestmark = pytest.mark.skipif(
    os.geteuid() == 0, reason="root grava todo nó: a saída da frente não tem o que medir"
)


MAC_P1 = "aabbcc000011"


OS_DE_TRAS = {
    "aabbcc000022": "/dev/input/event7",
    "aabbcc000033": "/dev/input/event9",
    "aabbcc000044": "/dev/input/event11",
}


class _LeitorV7:

    def __init__(self, device_path = None, target_uniq: str | None = None):
        self.device_path = device_path
        self.grab_state = "off"

    def start(self):
        return True

    def set_grab(self, grab):
        self.grab_state = "held" if grab else "off"
        return True

    def stop(self):
        self.grab_state = "off"


class _PadV7:

    def __init__(self, nome, abertos: set[str], fd: int | None = None):
        self.nome = nome
        self.flavor = "dualsense"
        self.backend = "uinput"
        self._abertos = abertos
        self._fd = fd
        abertos.add(nome)

    def stop(self):
        self._abertos.discard(self.nome)
        fd, self._fd = self._fd, None
        if fd is not None:
            os.close(fd)

    def start(self):
        return True

    def forward_buttons(self, _apertados: frozenset[str]):
        ...

    def forward_analog(self, **_eixos):
        ...


def _o_coop_na_mesa(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch, fabrica: Callable[..., Any] | None = None
):
    daemon = mesa.daemon
    daemon.config.coop_enabled = True
    monkeypatch.setattr(daemon.controller, "primary_uniq", MAC_P1, raising=False)
    monkeypatch.setattr("hefesto_dualsense4unix.core.evdev_reader.EvdevReader", _LeitorV7)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.InputDirWatch.poll", lambda _self: False
    )
    monkeypatch.setattr("hefesto_dualsense4unix.core.sysfs_leds.discover", dict)
    mesa_de_pe = {MAC_P1: Path("/dev/input/event5"),
                  **{mac: Path(no) for mac, no in OS_DE_TRAS.items()}}
    monkeypatch.setattr(coop_mod, "descobrir_os_nos", lambda: coop_mod.NosVistos(dict(mesa_de_pe), {}))
    monkeypatch.setattr(daemon, "_calibration_by_uniq",
                        {mac: bytes(41) for mac in OS_DE_TRAS}, raising=False)

    def _registra(_flavor, *, identity: str | None = None, **_kw) -> _PadV7:
        return _PadV7(f"pad:{identity}", mesa.abertos)

    monkeypatch.setattr(virtual_pad, "make_virtual_pad", fabrica or _registra)
    return get_coop_manager(daemon)


def _os_de_tras_de_pe(mesa: _Mesa) -> set[str]:
    return {nome for nome in mesa.abertos if nome.startswith("pad:")}


async def _o_tique_do_coop(coop, condicao: Callable[[], bool]):
    prazo = time.monotonic() + _PRAZO_S
    while True:
        coop.sync()
        if condicao():
            return True
        if time.monotonic() >= prazo:
            return False
        await asyncio.sleep(0.02)


def _fds_no(no, fds: list[int]) -> list[int]:
    abertos: list[int] = []
    for fd in fds:
        with contextlib.suppress(OSError):
            if os.readlink(f"/proc/self/fd/{fd}") == no:
                abertos.append(fd)
    return abertos


_TRES = {f"pad:{mac}" for mac in OS_DE_TRAS}


def _os_tiques(coop, monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    tiques: list[bool] = []
    sync = coop.sync

    def _contado(*args, **kwargs):
        tiques.append(True)
        sync(*args, **kwargs)

    monkeypatch.setattr(coop, "sync", _contado)
    return tiques


async def _a_mesa_de_quatro(mesa: _Mesa, coop) -> list[Any]:
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    mesa.subir_os_tres()
    assert await _o_tique_do_coop(coop, lambda: _os_de_tras_de_pe(mesa) == _TRES), (
        f"a mesa de quatro não subiu: {sorted(mesa.abertos)}"
    )
    await asyncio.sleep(0.1)
    return [jogador.reader for jogador in coop._players.values()]


def _so_o_p1(mesa: _Mesa, coop):
    return coop.player_count() == 1 and not _os_de_tras_de_pe(mesa)


async def test_a_saida_desmonta_o_p2_ao_p4_na_hora_e_a_volta_os_traz(tmp_path, monkeypatch):
    mesa = _Mesa(tmp_path, monkeypatch)
    coop = _o_coop_na_mesa(mesa, monkeypatch)
    try:
        leitores = await _a_mesa_de_quatro(mesa, coop)
        tiques = _os_tiques(coop, monkeypatch)
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: _so_o_p1(mesa, coop)), (
            f"a conta saiu da frente e o P2 ao P4 seguiram de pé: {sorted(_os_de_tras_de_pe(mesa))}"
        )
        assert not tiques
        assert "gamepad" not in mesa.abertos
        assert all(leitor.grab_state == "off" for leitor in leitores)
        assert mesa.daemon.config.coop_enabled
        mesa.modo(0o600)
        assert await _ate(lambda: mesa.abertos >= set(_PASSOS))
        assert await _o_tique_do_coop(coop, lambda: _os_de_tras_de_pe(mesa) == _TRES), (
            f"a conta voltou à frente e o co-op só trouxe {sorted(_os_de_tras_de_pe(mesa))}"
        )
        assert coop.player_count() == 4
    finally:
        await _soltar(mesa.daemon)
        coop.disable()


@pytest.mark.parametrize(("quem", "mascara"), [
    (MAC_P1, "xbox"), *zip(OS_DE_TRAS, ("dualsense", "xbox", "dualsense"), strict=True),
])
async def test_quem_volta_com_a_leitura_em_voo_ganha_o_lugar(tmp_path, monkeypatch, quem, mascara):
    mesa = _Mesa(tmp_path, monkeypatch)
    mesa.daemon.config.gamepad_flavor = mascara

    def _veste(flavor, *, identity=None, **_kw):
        pad = _PadV7(f"pad:{identity}", mesa.abertos)
        pad.flavor = flavor
        return pad

    coop = _o_coop_na_mesa(mesa, monkeypatch, _veste)
    ler, fora, nasce, avisos = coop_mod.descobrir_os_nos, set(), [], []

    def _ler():
        nos = ler()
        for mac in fora:
            nos[0].pop(mac)
        if nasce:
            avisos.append(nasce.pop())
            fora.clear()
        return nos

    try:
        await _a_mesa_de_quatro(mesa, coop)
        if quem == MAC_P1:
            monkeypatch.setattr(mesa.daemon.controller, "primary_uniq", next(iter(OS_DE_TRAS)))
        primario = mesa.daemon.controller.primary_uniq
        todos = {f"pad:{mac}" for mac in (MAC_P1, *OS_DE_TRAS) if mac != primario}
        monkeypatch.setattr(coop_mod, "descobrir_os_nos", _ler)
        coop._watch = types.SimpleNamespace(poll=lambda: bool(avisos and avisos.pop()))
        for _ in range(3):
            fora.add(quem)
            avisos.append(True)
            assert await _o_tique_do_coop(coop, lambda: not coop._descobrindo and (
                _os_de_tras_de_pe(mesa) == todos - {f"pad:{quem}"}))
            nasce.append(True)
            coop.sync(force=True)
            assert await _ate(lambda: not coop._descobrindo)
            assert not avisos and not fora
            assert await _o_tique_do_coop(coop, lambda: _os_de_tras_de_pe(mesa) == todos)
    finally:
        await _soltar(mesa.daemon)
        coop.disable()


async def test_o_tique_com_a_conta_fora_da_frente_nao_traz_a_mesa_de_volta(tmp_path, monkeypatch):
    mesa = _Mesa(tmp_path, monkeypatch)
    coop = _o_coop_na_mesa(mesa, monkeypatch)
    try:
        await _a_mesa_de_quatro(mesa, coop)
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: _so_o_p1(mesa, coop))
        for _ in range(10):
            coop.sync()
            await asyncio.sleep(0.03)
        assert _so_o_p1(mesa, coop), (
            f"o tique subiu a mesa com a conta fora da frente: {sorted(_os_de_tras_de_pe(mesa))}"
        )
        mesa.modo(0o600)
        assert await _ate(lambda: mesa.abertos >= set(_PASSOS))
        assert await _o_tique_do_coop(coop, lambda: _os_de_tras_de_pe(mesa) == _TRES)
    finally:
        await _soltar(mesa.daemon)
        coop.disable()


def _o_p1_pedido(daemon) -> OP1QueNasce:
    return OP1QueNasce(
        key="dualsense", flavor="dualsense", identity=MAC_P1, mascara_do_p1="dualsense",
        caminho=None, caminho_pedido=None, caminho_e_escolha=False, origin="profile", carta=1,
        kwargs={"allow_uhid": True},
    )


async def test_o_p1_que_abriu_o_no_antes_da_borda_nao_se_instala_depois_da_borda(
    tmp_path, monkeypatch
):
    mesa = _Mesa(tmp_path, monkeypatch)
    daemon = mesa.daemon
    no_do_pad = str(mesa.nos[1])
    abriu, solta = threading.Event(), threading.Event()
    fds: list[int] = []
    nasceram: list[str] = []

    def _fabrica(_flavor, *, identity: str | None = None, **_kw) -> _PadV7 | None:
        try:
            fd = os.open(no_do_pad, os.O_WRONLY | os.O_CLOEXEC)
        except PermissionError:
            nasceram.append("EACCES")
            return None
        fds.append(fd)
        abriu.set()
        solta.wait(5.0)
        nasceram.append("pad")
        return _PadV7("p1_do_fio", mesa.abertos, fd)

    monkeypatch.setattr(virtual_pad, "make_virtual_pad", _fabrica)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(daemon)
    assert getattr(daemon, "_o_olhar_da_acl", None) is not None
    fio = virtual_pad.FioDeNascimento()
    daemon._fio_de_nascimento = fio
    coop = get_coop_manager(daemon)
    try:
        coop.pedir_o_p1(_o_p1_pedido(daemon))
        assert await asyncio.to_thread(abriu.wait, 3.0)
        await asyncio.sleep(0.05)
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: coop._p1_que_nasce is None)
        solta.set()
        assert await _ate(lambda: "p1_do_fio" not in mesa.abertos and nasceram == ["pad"]), (
            f"o P1 que abriu o nó antes da borda seguiu de pé depois: {sorted(mesa.abertos)}"
        )
        coop.forward_all()
        assert daemon._gamepad_device is None
        assert not _fds_no(no_do_pad, fds)
        abriu.clear()
        coop.pedir_o_p1(_o_p1_pedido(daemon))
        assert await _ate(lambda: len(nasceram) == 2)
        coop.forward_all()
        assert nasceram[1] == "EACCES"
        assert daemon._gamepad_device is None
    finally:
        solta.set()
        fio.parar()
        await _soltar(daemon)


async def test_o_p2_que_abriu_o_no_no_fio_antes_da_borda_nunca_se_instala(tmp_path, monkeypatch):
    mesa = _Mesa(tmp_path, monkeypatch)
    daemon = mesa.daemon
    no_do_pad = str(mesa.nos[1])
    abriu, solta = threading.Event(), threading.Event()
    fds: list[int] = []
    pedidos: list[str | None] = []

    def _fabrica(_flavor, *, identity: str | None = None, **_kw) -> _PadV7:
        pedidos.append(identity)
        fd = os.open(no_do_pad, os.O_WRONLY | os.O_CLOEXEC)
        fds.append(fd)
        abriu.set()
        solta.wait(5.0)
        return _PadV7(f"pad:{identity}", mesa.abertos, fd)

    coop = _o_coop_na_mesa(mesa, monkeypatch, _fabrica)
    instalados: list[str] = []
    instalar = coop._instalar_o_pad

    def _instalar(jogador, vpad, ms):
        if vpad is not None:
            instalados.append(jogador.identity)
        instalar(jogador, vpad, ms)

    monkeypatch.setattr(coop, "_instalar_o_pad", _instalar)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(daemon)
    mesa._partida("gamepad", "_gamepad_device")()
    fio = virtual_pad.FioDeNascimento()
    daemon._fio_de_nascimento = fio
    try:
        assert await _o_tique_do_coop(coop, abriu.is_set)
        assert coop.player_count() == 4 and pedidos == ["aabbcc000022"]
        await asyncio.sleep(0.05)
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: coop.player_count() == 1)
        solta.set()
        assert await _ate(lambda: not _fds_no(no_do_pad, fds))
        coop.forward_all()
        assert not instalados
        assert not _os_de_tras_de_pe(mesa), f"ficou de pé: {sorted(_os_de_tras_de_pe(mesa))}"
        assert pedidos == ["aabbcc000022"]
    finally:
        solta.set()
        fio.parar()
        await _soltar(daemon)
        coop.disable()


@pytest.mark.parametrize(("largada", "escolhida"), [("dualsense", "xbox"), ("xbox", "dualsense")])
def test_o_pad_largado_ao_nascer_nao_troca_a_ordem_dos_quatro_no_jogo(
    monkeypatch, largada, escolhida
):
    livres, feitos = list(range(40)), []
    nascendo, solta = threading.Event(), threading.Event()

    def _fabrica(flavor, *, player: int) -> SimpleNamespace:
        nos = [livres.pop(0) for _ in range(4 if flavor == "dualsense" else 1)]
        feitos.append(("nasce", flavor))
        if not nascendo.is_set():
            nascendo.set()
            solta.wait(5.0)

        def _parar() -> None:
            livres[:] = sorted([*livres, *nos])
            feitos.append(("para", flavor))

        return SimpleNamespace(no=nos[0], player=player, stop=_parar)

    monkeypatch.setattr(virtual_pad, "make_virtual_pad", _fabrica)
    fio = virtual_pad.FioDeNascimento()
    try:
        largado = fio.pedir(largada, player=1)
        assert nascendo.wait(3.0)
        largado.descartar()
        pedidos = [fio.pedir(escolhida, player=n) for n in (1, 2, 3, 4)]
        solta.set()
        assert all(p.esperar(3.0) for p in pedidos)
    finally:
        solta.set()
        fio.parar()
    assert feitos == [("nasce", largada), ("para", largada), *[("nasce", escolhida)] * 4]
    na_lista_do_jogo = sorted((p.pad for p in pedidos), key=lambda pad: pad.no)
    assert [pad.player for pad in na_lista_do_jogo] == [1, 2, 3, 4]


class _Handlers(IpcHandlersMixin):
    def __init__(self, daemon):
        self.daemon = daemon


class _CoopFalso:
    def __init__(self, players = 2, *, active = True):
        self._players = players
        self._active = active
        self.syncs: list[bool] = []
        self.pedidos_de_reconectar: list[Any] = []
        self.disables = 0

    def sync(self, *, force = False, origem: str | None = None, nos = None):
        self.syncs.append(force)

    def atender_o_reconectar(self, params) -> list[str]:
        self.pedidos_de_reconectar.append(params)
        return []

    def disable(self):
        self.disables += 1

    def player_count(self):
        return self._players

    def should_be_active(self):
        return self._active


def _daemon_v8(coop: _CoopFalso, *, enabled = True):
    chamadas: list[bool] = []

    def _set_coop_enabled(valor, *, origin = "manual"):
        chamadas.append(valor)
        d.config.coop_enabled = bool(valor)
        return bool(valor)

    d = SimpleNamespace(
        config=SimpleNamespace(coop_enabled=enabled),
        _coop_manager=coop,
        set_coop_enabled=_set_coop_enabled,
        setters=chamadas,
    )
    return d


class TestCoopSetRecusaDesligar:
    @pytest.mark.asyncio
    async def test_desligar_e_recusado_em_voz_alta(self):
        coop = _CoopFalso(players=3)
        d = _daemon_v8(coop)

        resultado = await _Handlers(d)._handle_coop_set({"enabled": False})

        assert resultado["status"] == "recusado"
        assert resultado["enabled"] is True
        assert resultado["motivo"] == COOP_SEMPRE_LIGADO_MOTIVO
        assert d.setters == []
        assert d.config.coop_enabled is True
        assert coop.disables == 0

    @pytest.mark.asyncio
    async def test_a_recusa_preserva_o_contrato_players(self):
        resultado = await _Handlers(_daemon_v8(_CoopFalso(players=4)))._handle_coop_set(
            {"enabled": False}
        )

        assert resultado["players"] == 4

    @pytest.mark.asyncio
    async def test_ligar_continua_ligando_e_reconciliando(self):
        coop = _CoopFalso(players=2)
        d = _daemon_v8(coop, enabled=False)

        resultado = await _Handlers(d)._handle_coop_set({"enabled": True})

        assert resultado == {"status": "ok", "enabled": True, "players": 2, "guardado": True}
        assert d.setters == [True]

    @pytest.mark.asyncio
    async def test_enabled_nao_booleano_continua_sendo_erro(self):
        with pytest.raises(ValueError, match="boolean"):
            await _Handlers(_daemon_v8(_CoopFalso()))._handle_coop_set({"enabled": "talvez"})


class TestCoopSyncTemDono:
    @pytest.mark.asyncio
    async def test_roda_o_ciclo_cheio_e_devolve_os_jogadores(self):
        coop = _CoopFalso(players=4)

        resultado = await _Handlers(_daemon_v8(coop))._handle_coop_sync({})

        assert coop.syncs == [True]
        assert resultado == {"status": "ok", "players": 4, "active": True}
        assert coop.pedidos_de_reconectar == [{}]

    @pytest.mark.asyncio
    async def test_nao_liga_nao_desliga_e_nao_persiste(self):
        coop = _CoopFalso()
        d = _daemon_v8(coop)

        await _Handlers(d)._handle_coop_sync({})

        assert d.setters == []
        assert coop.disables == 0

    @pytest.mark.asyncio
    async def test_com_o_coop_suspenso_reconciliar_nao_ressuscita_nada(self):
        coop = _CoopFalso(players=1, active=False)

        resultado = await _Handlers(_daemon_v8(coop))._handle_coop_sync({})

        assert resultado["active"] is False
        assert resultado["players"] == 1

    @pytest.mark.asyncio
    async def test_sem_daemon_falha_com_mensagem(self):
        with pytest.raises(ValueError, match="daemon não disponível"):
            await _Handlers(None)._handle_coop_sync({})


class TestCliCoopOff:
    def test_off_explica_e_nao_desliga(self, monkeypatch):
        from typer.testing import CliRunner

        import hefesto_dualsense4unix.app.ipc_bridge as bridge
        from hefesto_dualsense4unix.cli.cmd_coop import app as coop_app

        chamadas: list[str] = []

        def _bomba(method, *_a, **_k):
            chamadas.append(method)
            raise AssertionError(f"o `coop off` falou com o daemon: {method}")

        monkeypatch.setattr(bridge, "_run_call", _bomba)

        resultado = CliRunner().invoke(coop_app, ["off"])

        assert chamadas == []
        assert resultado.exit_code == 2
        assert "o co-op local fica sempre ligado" in resultado.stdout
        assert "cada controle conectado é um jogador" in resultado.stdout
        assert "desconectado" in resultado.stdout

    def test_on_continua_falando_com_o_daemon(self, monkeypatch):
        from typer.testing import CliRunner

        import hefesto_dualsense4unix.app.ipc_bridge as bridge
        from hefesto_dualsense4unix.cli.cmd_coop import app as coop_app

        chamadas: list[tuple[str, dict[str, Any] | None]] = []

        def _fake(
            method,
            params: dict[str, Any] | None = None,
            timeout: float | None = None,
        ):
            chamadas.append((method, params))
            return {"status": "ok", "enabled": True, "players": 3}

        monkeypatch.setattr(bridge, "_run_call", _fake)

        resultado = CliRunner().invoke(coop_app, ["on"])

        assert resultado.exit_code == 0
        assert chamadas == [("coop.set", {"enabled": True})]
        assert "3" in resultado.stdout


ADAPTADOR_A = "AA:BB:CC:00:00:A1"


ADAPTADOR_B = "AA:BB:CC:00:00:B2"


FONE = "AA:BB:CC:00:00:77"


_TAB = "\t"


def _controle(i):
    return f"AA:BB:CC:00:00:0{i}"


def _chave(mac):
    return mac.replace(":", "").lower()


@pytest.fixture
def raizes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> m.Raizes:
    lar = tmp_path / "lar"
    r = m.Raizes(
        lar=lar,
        config=lar / ".config",
        estado=lar / ".local/state",
        dados=lar / ".local/share",
        cache=lar / ".cache",
        execucao=tmp_path / "run",
        bluez=tmp_path / "var/lib/bluetooth",
        varlib=tmp_path / "var/lib/hefesto-dualsense4unix",
        guardado_do_root=tmp_path / "var/lib/hefesto-memoria-guardada",
        sistema=tmp_path / "sistema",
        repositorio=RAIZ,
    )
    for nome, valor in (("HOME", lar), ("XDG_CONFIG_HOME", r.config),
                        ("XDG_STATE_HOME", r.estado), ("XDG_DATA_HOME", r.dados),
                        ("XDG_CACHE_HOME", r.cache), ("XDG_RUNTIME_DIR", r.execucao),
                        ("HEFESTO_MEMORIA_BLUEZ", r.bluez),
                        ("HEFESTO_MEMORIA_VARLIB", r.varlib),
                        ("HEFESTO_MEMORIA_GUARDADO_ROOT", r.guardado_do_root),
                        ("HEFESTO_MEMORIA_SISTEMA", r.sistema)):
        monkeypatch.setenv(nome, str(valor))
    monkeypatch.setenv(m.ENV_ENSAIO, "1")
    lar.mkdir(parents=True)
    return r


class SistemaDeMentira(m.Sistema):
    def __init__(self, daemon_de_pe = True):
        self.de_pe = daemon_de_pe
        self.chamadas: list[str] = []
        self.bluetooth: list[m.Bluetooth] = []

    def daemon_ativo(self):
        return self.de_pe

    def parar_daemon(self):
        self.chamadas.append("parar")
        self.de_pe = False

    def subir_daemon(self):
        self.chamadas.append("subir")
        self.de_pe = True

    def steam_aberta(self):
        return False

    def rodar_parte_do_root(self, raizes: m.Raizes, verbo, pasta_root: Path | None,
                            seco) -> dict[str, Any]:
        assert raizes.raizes_do_root_desviadas
        bt = m.Bluetooth(raizes)
        assert not bt.de_verdade
        self.bluetooth.append(bt)
        return m.executar_parte_do_root(raizes, verbo, pasta_root, seco=seco, bluetooth=bt)


def _info(classe, chave):
    return (f"[General]\nName=Aparelho\nClass={classe}\nTrusted=true\n\n"
            f"[LinkKey]\nKey={chave}\nType=4\nPINLength=0\n")


def _plantar_pareamento(r: m.Raizes, adaptador, aparelho, classe,
                        chave = "00112233445566778899AABBCCDDEEFF"):
    pasta = r.bluez / adaptador / aparelho
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta / "info").write_text(_info(classe, chave), encoding="utf-8")
    (pasta / "attributes").write_text("[1]\nUUID=x\n", encoding="utf-8")
    cache = r.bluez / adaptador / "cache"
    cache.mkdir(exist_ok=True)
    (cache / aparelho).write_text(
        "[General]\nName=Aparelho\n\n[ServiceRecords]\n0x00010000=3601\n", encoding="utf-8")
    (r.bluez / adaptador / "settings").write_text("[General]\nAlias=Sala\n", encoding="utf-8")


def _perfil(nome, macs: list[str]) -> dict[str, Any]:
    dado: dict[str, Any] = {"name": nome, "priority": 5, "lightbar": {"r": 1, "g": 2, "b": 3}}
    if macs:
        dado["controllers"] = {_chave(mac): {"mic": {"muted": True}} for mac in macs}
    return dado


def _concreto(padrao):
    return padrao.replace("*", "de-mentira")


def plantar_a_mesa(r: m.Raizes, n, transporte, com_ajustes) -> list[str]:
    macs = [_controle(i) for i in range(1, n + 1)]
    no_radio = {"usb": [], "bt": macs, "misto": macs[: max(1, n // 2)]}[transporte]
    fila = {"version": 3, "order": [
        {"addr": _chave(mac), "kind": "dualsense", "rank": i} for i, mac in enumerate(macs)]}
    for lugar in m.lugares(m.CONTROLES):
        if lugar.ato == m.PAREAMENTOS:
            for mac in no_radio:
                _plantar_pareamento(r, ADAPTADOR_A, mac, "0x002508")
            _plantar_pareamento(r, ADAPTADOR_A, FONE, "0x240404")
            _plantar_pareamento(r, ADAPTADOR_B, "AA:BB:CC:00:00:78", "0x002540")
            continue
        base: Path = getattr(r, lugar.raiz)
        alvo = base / _concreto(lugar.caminho)
        alvo.parent.mkdir(parents=True, exist_ok=True)
        if lugar.ato == m.TIRAR_A_CHAVE:
            texto = json.dumps(_perfil("corrida", macs if com_ajustes else []),
                               indent=2, ensure_ascii=False) + "\n"
            alvo.write_text(texto, encoding="utf-8")
            (alvo.parent / "neutro.json").write_text(
                json.dumps(_perfil("neutro", []), indent=2) + "\n", encoding="utf-8")
        elif lugar.caminho.endswith(("bt-bonds", ".historico")) or "pre-uninstall" in lugar.caminho:
            for mac in no_radio or macs[:1]:
                f = alvo / "20260925-120000" / ADAPTADOR_A / mac / "info"
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(_info("0x002508", "AB" * 16), encoding="utf-8")
        else:
            alvo.write_text(json.dumps({"fila": fila, "lugar": lugar.chave}) + "\n",
                            encoding="utf-8")
    cfg = r.config / m.SLUG
    (cfg / "session.json").write_text('{"last_profile": "corrida"}', encoding="utf-8")
    (cfg / "paused.flag").write_text("", encoding="utf-8")
    (r.estado / m.SLUG / "gabinete.json").write_text("{}", encoding="utf-8")
    return macs


def _fora_das_pastas_guardadas(retrato: dict[str, str]) -> dict[str, str]:
    return {k: v for k, v in retrato.items()
            if m.NOME_DO_GUARDADO not in k and "hefesto-memoria-guardada" not in k}


def _arvore(tmp_path: Path) -> dict[str, str]:
    return _fora_das_pastas_guardadas(m.retrato(tmp_path))


def test_o_inventario_aponta_para_onde_os_donos_gravam(raizes):
    from hefesto_dualsense4unix.daemon.subsystems import (
        conexoes,
        external_identity,
        external_mask,
        identity,
    )
    from hefesto_dualsense4unix.integrations import bluez_dbus, diario_do_radio
    from hefesto_dualsense4unix.utils import maquina, xdg_paths

    def caminho(chave) -> Path:
        lugar = next(lg for lg in m.INVENTARIO if lg.chave == chave)
        return getattr(raizes, lugar.raiz) / lugar.caminho

    assert caminho("fila-dos-numeros") == identity.ControllerIdentityRegistry._path()
    assert caminho("fila-dos-numeros") == external_identity.ExternalIdentityRegistry._path()
    assert caminho("mascaras-por-aparelho") == external_mask._o_arquivo_de_mascaras()
    assert caminho("declaracao-da-mesa") == maquina.caminho_da_maquina()
    assert caminho("lugares-dos-adaptadores") == bluez_dbus._memoria_dos_lugares()
    assert caminho("conexao-zumbi") == conexoes.caminho_do_diario()
    assert (raizes.config / m.SLUG / "profiles") == xdg_paths.profiles_dir()
    assert raizes.varlib.name == diario_do_radio.DIARIO_DO_ROOT.parent.name
    assert diario_do_radio.DIARIO_DO_ROOT.parent == m.VARLIB_DO_PRODUTO
    diario = next(lg for lg in m.INVENTARIO if lg.chave == "diario-do-radio")
    assert fnmatch.fnmatch(diario_do_radio.NOME_DO_DIARIO, Path(diario.caminho).name)
    assert fnmatch.fnmatch(diario_do_radio.NOME_DO_DIARIO + ".1", Path(diario.caminho).name)


def test_o_que_os_roteiros_root_gravam_no_var_lib_tem_lugar_no_inventario():
    do_varlib = [lg.caminho for lg in m.INVENTARIO if lg.raiz == "varlib"]
    roteiros = [*sorted((RAIZ / "scripts").glob("*.sh")), RAIZ / "install.sh", RAIZ / "uninstall.sh"]
    vistos = set()
    for roteiro in roteiros:
        texto = roteiro.read_text(encoding="utf-8")
        vistos |= set(re.findall(r"/var/lib/hefesto-dualsense4unix/([A-Za-z0-9._-]+)", texto))
    assert {"le-desligado", "trava-na-busca-le.tsv"} <= vistos
    for nome in sorted(vistos):
        assert any(fnmatch.fnmatch(nome, caminho) for caminho in do_varlib)


def test_as_raizes_seguem_a_regra_do_platformdirs(raizes):
    from hefesto_dualsense4unix.utils import xdg_paths

    do_ambiente = m.Raizes.do_ambiente()
    assert do_ambiente.config / m.SLUG == xdg_paths.config_dir()
    assert do_ambiente.estado / m.SLUG == xdg_paths.state_dir()
    assert do_ambiente.dados / m.SLUG == xdg_paths.data_dir()
    assert do_ambiente.cache / m.SLUG == xdg_paths.cache_dir()
    assert xdg_paths._DIRS.appname == m.SLUG


def test_o_heroic_e_o_mesmo_que_a_cura_por_estrada_acha(raizes):
    from hefesto_dualsense4unix.integrations import cura_por_estrada

    for rel in m.PASTAS_DO_HEROIC:
        pasta = raizes.lar / rel
        pasta.mkdir(parents=True)
        (pasta / "config.json").write_text("{}", encoding="utf-8")
        achada = cura_por_estrada._pasta_do_heroic(raizes.lar)
        assert achada is not None
        assert achada / "config.json" in m._achar_heroic(raizes)


def test_o_heroic_do_xdg_desviado_entra_no_inventario(raizes, tmp_path, monkeypatch):
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo
    from hefesto_dualsense4unix.integrations import cura_por_estrada

    desviado = dataclasses.replace(raizes, config=tmp_path / "xdg-config")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(desviado.config))
    casa = desviado.config / "heroic"
    casa.mkdir(parents=True)
    config = casa / "config.json"
    config.write_text(json.dumps({"defaultSettings": {"enviromentOptions": [
        {"key": "SDL_JOYSTICK_HIDAPI", "value": "0"}]}}), encoding="utf-8")
    assert censo.pastas_lidas("Heroic") == (casa,)
    rede = {p for p, tipo in cura_por_estrada.estradas_possiveis(raizes.lar)
            if tipo == cura_por_estrada.HEROIC_CONFIG}
    assert rede == {config}
    assert m._achar_heroic(desviado) == [config]
    assert str(config) in {r.onde for r in m._rastros_nos_lancadores(desviado)}


def test_a_memoria_de_controle_classificada_tem_lugar_no_inventario():
    chaves = {lg.chave: lg for lg in m.INVENTARIO}
    for nome, (classe, razao) in m.CLASSIFICACAO.items():
        if classe != m.CONTROLES:
            continue
        chave = razao.split(" ", 1)[0]
        assert chave in chaves
        lugar = chaves[chave]
        assert lugar.alcance == m.CONTROLES
        assert Path(nome).name in lugar.caminho or fnmatch.fnmatch(
            Path(nome).name, Path(lugar.caminho).name)


@pytest.mark.parametrize(
    ("info", "e_controle"),
    [
        ("[General]\nClass=0x002508\n", True),
        ("[General]\nClass=0x002504\n", True),
        ("[General]\nClass=0x240404\n", False),
        ("[General]\nClass=0x002540\n", False),
        ("[General]\nClass=0x002580\n", False),
        ("[General]\nClass=0x0025C8\n", False),
        ("[General]\nAppearance=0x03c4\n", True),
        ("[General]\nAppearance=0x03c2\n", False),
        ("[General]\nName=Wireless Controller\n", False),
        ("lixo sem seção", False),
    ],
)
def test_so_aparelho_com_classe_de_controle_e_esquecido(info, e_controle):
    assert m.e_controle_pelo_info(info) is e_controle


@pytest.mark.parametrize("n", [1, 2, 3, 4])
@pytest.mark.parametrize("transporte", ["usb", "bt", "misto"])
@pytest.mark.parametrize("com_ajustes", [True, False], ids=["com-ajustes", "sem-ajustes"])
def test_esquecer_e_devolver_devolvem_a_arvore_identica(
    raizes, tmp_path, n, transporte, com_ajustes
):
    macs = plantar_a_mesa(raizes, n, transporte, com_ajustes)
    antes = _arvore(tmp_path)
    sistema = SistemaDeMentira()

    relato = m.guardar(raizes, m.CONTROLES, sistema)

    for lugar in m.lugares(m.CONTROLES, m.USUARIO):
        for caminho in m.achar(raizes, lugar):
            if lugar.ato == m.TIRAR_A_CHAVE:
                dado = json.loads(caminho.read_text(encoding="utf-8"))
                assert m.CHAVE_DOS_AJUSTES_POR_CONTROLE not in dado
            else:
                pytest.fail(f"{lugar.chave}: {caminho} ficou no lugar depois do esquecer")
    for lugar in m.lugares(m.CONTROLES, m.ROOT):
        if lugar.ato == m.PAREAMENTOS:
            assert m.pareamentos_de_controle(raizes.bluez) == []
        else:
            assert not list(raizes.varlib.glob(lugar.caminho))
    perfil = json.loads((raizes.config / m.SLUG / "profiles/de-mentira.json")
                        .read_text(encoding="utf-8"))
    assert perfil["lightbar"] == {"r": 1, "g": 2, "b": 3}
    assert (raizes.bluez / ADAPTADOR_A / FONE / "info").is_file()
    assert (raizes.bluez / ADAPTADOR_A / "cache" / FONE).is_file()
    assert (raizes.bluez / ADAPTADOR_B / "AA:BB:CC:00:00:78" / "info").is_file()
    assert (raizes.config / m.SLUG / "session.json").is_file()
    assert (raizes.estado / m.SLUG / "gabinete.json").is_file()
    assert sistema.chamadas == ["parar", "subir"]
    esquecido = [bt for bt in sistema.bluetooth if bt.chamadas]
    if transporte == "usb":
        assert esquecido == []
    else:
        assert esquecido[0].chamadas == [
            "mask --runtime bluetooth.service",
            "stop --job-mode=replace-irreversibly bluetooth.service",
            "unmask --runtime bluetooth.service",
            "start bluetooth.service",
            "reset-failed hefesto-bt-agent.service",
            "start hefesto-bt-agent.service",
        ]
    assert relato.pasta is not None and relato.pasta.parent == raizes.guardado

    m.devolver(raizes, sistema)

    assert _arvore(tmp_path) == antes
    assert len(macs) == n
    assert sistema.chamadas == ["parar", "subir", "parar", "subir"]


def test_o_seco_nao_toca_em_nada(raizes, tmp_path):
    plantar_a_mesa(raizes, 4, "misto", True)
    antes = m.retrato(tmp_path)
    sistema = SistemaDeMentira()
    relato = m.guardar(raizes, m.CONTROLES, sistema, seco=True)
    assert m.retrato(tmp_path) == antes
    assert sistema.chamadas == []
    assert any("controllers.json" in linha for linha in relato.linhas)
    assert any("pareamento do controle" in linha for linha in relato.linhas)


def test_o_devolver_nao_planta_chave_velha_sobre_pareamento_vivo(raizes, tmp_path):
    plantar_a_mesa(raizes, 2, "bt", True)
    sistema = SistemaDeMentira()
    m.guardar(raizes, m.CONTROLES, sistema)
    novo = raizes.bluez / ADAPTADOR_B / _controle(1)
    _plantar_pareamento(raizes, ADAPTADOR_B, _controle(1), "0x002508",
                        chave="FFEEDDCCBBAA99887766554433221100")
    vivo = m.retrato(novo)

    relato = m.devolver(raizes, sistema)

    assert m.retrato(novo) == vivo
    assert not (raizes.bluez / ADAPTADOR_A / _controle(1)).exists()
    assert (raizes.bluez / ADAPTADOR_A / _controle(2) / "info").is_file()
    assert any("já está pareado de novo" in linha for linha in relato.linhas)


def test_o_teste_que_produziu_arquivos_nao_perde_nada(raizes):
    plantar_a_mesa(raizes, 1, "usb", True)
    sistema = SistemaDeMentira()
    relato = m.guardar(raizes, m.CONTROLES, sistema)
    fila_nova = raizes.config / m.SLUG / "controllers.json"
    fila_nova.write_text('{"version": 3, "order": []}', encoding="utf-8")
    m.devolver(raizes, sistema)
    assert relato.pasta is not None
    guardadas = list((relato.pasta / "depois-do-teste").rglob("controllers.json"))
    assert len(guardadas) == 1
    assert guardadas[0].read_text(encoding="utf-8") == '{"version": 3, "order": []}'


def test_o_que_o_teste_criou_onde_nao_havia_nada_sai_no_devolver(raizes, tmp_path):
    plantar_a_mesa(raizes, 2, "misto", True)
    cfg = raizes.config / m.SLUG
    for rel in ("controller_masks.json", "maquina.json"):
        (cfg / rel).unlink()
    import shutil

    shutil.rmtree(cfg / "profiles/.historico")
    diario_novo = raizes.estado / m.SLUG / "radio-diario.jsonl.1"
    assert not diario_novo.exists()
    antes = _arvore(tmp_path)
    sistema = SistemaDeMentira()
    relato = m.guardar(raizes, m.CONTROLES, sistema)
    assert relato.pasta is not None

    (cfg / "controller_masks.json").write_text('{"aa:bb:cc:00:00:01": "xbox"}',
                                              encoding="utf-8")
    (cfg / "maquina.json").write_text('{"mesa": {}}', encoding="utf-8")
    (cfg / "profiles/.historico/neutro").mkdir(parents=True)
    (cfg / "profiles/.historico/neutro/1.json").write_text("{}", encoding="utf-8")
    (cfg / "profiles/novo.json").write_text(json.dumps(_perfil("novo", [])), encoding="utf-8")
    neutro = cfg / "profiles/neutro.json"
    neutro.write_text(json.dumps(_perfil("neutro", [_controle(1)]), indent=2) + "\n",
                      encoding="utf-8")
    diario_novo.write_text('{"ev": "novo"}\n', encoding="utf-8")

    relato2 = m.devolver(raizes, sistema)

    assert _arvore(tmp_path) == antes
    depois = relato.pasta / "depois-do-teste"
    for nome in ("controller_masks.json", "maquina.json", "novo.json", "neutro.json",
                 "radio-diario.jsonl.1", "1.json"):
        assert list(depois.rglob(nome))
    assert str(cfg / "profiles/novo.json") in relato2.tirados


def test_esquecer_duas_vezes_desfaz_na_ordem_certa(raizes, tmp_path):
    plantar_a_mesa(raizes, 2, "misto", True)
    antes = _arvore(tmp_path)
    sistema = SistemaDeMentira()
    primeira = m.guardar(raizes, m.CONTROLES, sistema, agora=1_790_000_000).pasta
    (raizes.config / m.SLUG / "controllers.json").write_text('{"order": ["teste"]}',
                                                              encoding="utf-8")
    segunda = m.guardar(raizes, m.CONTROLES, sistema, agora=1_790_000_100).pasta
    casa = m.guardar(raizes, m.CASA, sistema, agora=1_790_000_200).pasta
    assert primeira and segunda and casa

    assert m.devolver(raizes, sistema, alcance=m.CONTROLES).pasta == segunda
    assert m.devolver(raizes, sistema, alcance=m.CONTROLES).pasta == primeira
    assert _arvore(tmp_path) == antes
    assert m.escolher_pasta(raizes, None, m.CONTROLES) == segunda
    assert m.escolher_pasta(raizes, None, m.CASA) == casa


def test_o_devolver_a_seco_nao_toca_em_nada(raizes, tmp_path):
    plantar_a_mesa(raizes, 3, "misto", True)
    sistema = SistemaDeMentira()
    m.guardar(raizes, m.CONTROLES, sistema)
    cfg = raizes.config / m.SLUG
    (cfg / "controllers.json").write_text('{"order": []}', encoding="utf-8")
    (cfg / "profiles/novo.json").write_text("{}", encoding="utf-8")
    _plantar_pareamento(raizes, ADAPTADOR_B, _controle(1), "0x002508", chave="12" * 16)
    antes = m.retrato(tmp_path)
    chamadas = list(sistema.chamadas)

    relato = m.devolver(raizes, sistema, seco=True)

    assert m.retrato(tmp_path) == antes
    assert sistema.chamadas == chamadas
    texto = "\n".join(relato.linhas)
    assert f"devolver por cima        {cfg / 'controllers.json'}" in texto
    assert f"tirar (não existia)      {cfg / 'profiles/novo.json'}" in texto
    assert "já está pareado de novo" in texto
    assert "gravaria a lápide" in texto


def test_o_devolver_enterra_a_chave_velha_para_o_autorestore(raizes, tmp_path):
    plantar_a_mesa(raizes, 2, "bt", True)
    sistema = SistemaDeMentira()
    m.guardar(raizes, m.CONTROLES, sistema)
    _plantar_pareamento(raizes, ADAPTADOR_B, _controle(1), "0x002508", chave="34" * 16)

    m.devolver(raizes, sistema)

    lapides = raizes.varlib / "bt-bonds" / ".lapides"
    linhas = lapides.read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 1
    quando, adaptador, controle = linhas[0].split()
    assert int(quando) > 0 and (adaptador, controle) == (ADAPTADOR_A, _controle(1))
    assert oct(lapides.stat().st_mode & 0o777) == oct(0o600)
    assert (raizes.bluez / ADAPTADOR_A / _controle(2) / "info").is_file()


def test_a_parte_do_root_que_cai_no_meio_deixa_o_manifesto(raizes, tmp_path, monkeypatch):
    plantar_a_mesa(raizes, 2, "bt", True)
    antes = _arvore(tmp_path)
    sistema = SistemaDeMentira()
    real = m.mover
    contador = {"n": 0}

    def mover_que_cai(origem: Path, destino: Path):
        contador["n"] += 1
        if contador["n"] == 2:
            raise OSError(28, "disco cheio")
        real(origem, destino)

    monkeypatch.setattr(m, "mover", mover_que_cai)
    with pytest.raises(OSError):
        m.guardar(raizes, m.CONTROLES, sistema)
    monkeypatch.setattr(m, "mover", real)
    assert sistema.chamadas == ["parar", "subir"]

    m.devolver(raizes, sistema)

    assert _arvore(tmp_path) == antes


def test_sem_privilegio_nada_se_move(raizes, tmp_path):
    class SemPrivilegio(SistemaDeMentira):
        def rodar_parte_do_root(self, raizes: m.Raizes, verbo, pasta_root: Path | None,
                                seco) -> dict[str, Any]:
            raise m.RecusaError("sudo: a password is required")

    plantar_a_mesa(raizes, 2, "misto", True)
    antes = m.retrato(tmp_path)
    sistema = SemPrivilegio()
    for alcance in m.ALCANCES:
        with pytest.raises(m.RecusaError):
            m.guardar(raizes, alcance, sistema)
    assert m.retrato(tmp_path) == antes
    assert not raizes.guardado.exists()
    assert sistema.chamadas == []


def test_com_a_steam_aberta_a_casa_recusa(raizes, tmp_path):
    class ComSteam(SistemaDeMentira):
        aberta = True

        def steam_aberta(self):
            return self.aberta

    plantar_a_mesa(raizes, 1, "usb", True)
    instalar_de_mentira(raizes)
    antes = m.retrato(tmp_path)
    sistema = ComSteam()
    with pytest.raises(m.RecusaError, match="Steam"):
        m.guardar(raizes, m.CASA, sistema)
    assert m.retrato(tmp_path) == antes and sistema.chamadas == []
    sistema.aberta = False
    m.guardar(raizes, m.CASA, sistema)
    sistema.aberta = True
    depois_do_guardar = m.retrato(tmp_path)
    with pytest.raises(m.RecusaError, match="Steam"):
        m.devolver(raizes, sistema)
    assert m.retrato(tmp_path) == depois_do_guardar


def test_a_guarda_do_ensaio_recusa_o_lar_de_verdade(raizes, monkeypatch):
    import pwd

    real = Path(pwd.getpwuid(os.getuid()).pw_dir)
    com_lar_real = m.Raizes(**{**raizes.__dict__, "lar": real})
    with pytest.raises(m.RecusaError):
        m.conferir_o_ensaio(com_lar_real)
    com_config_real = m.Raizes(**{**raizes.__dict__, "config": real / ".config"})
    with pytest.raises(m.RecusaError):
        m.conferir_o_ensaio(com_config_real)
    com_bluez_real = m.Raizes(**{**raizes.__dict__, "bluez": m.BLUEZ_REAL})
    with pytest.raises(m.RecusaError):
        m.guardar(com_bluez_real, m.CONTROLES, SistemaDeMentira())


def test_raizes_do_root_meio_desviadas_recusam(raizes):
    meio = m.Raizes(**{**raizes.__dict__, "bluez": m.BLUEZ_REAL})
    with pytest.raises(m.RecusaError):
        m.Sistema().rodar_parte_do_root(meio, "esquecer",
                                        meio.guardado_do_root / "20260925-120000-controles",
                                        seco=True)


def test_a_pasta_do_root_fora_da_forma_recusa(raizes):
    for pasta in (raizes.guardado_do_root / "../../etc", Path("/etc"),
                  raizes.guardado_do_root / "qualquer-nome"):
        with pytest.raises(m.RecusaError):
            m.executar_parte_do_root(raizes, "esquecer", pasta, seco=True)


def test_o_sistema_de_verdade_e_inerte_no_ensaio(raizes):
    s = m.Sistema()
    assert s.ensaio
    assert s.daemon_ativo() is False
    assert s.steam_aberta() is False
    assert s._systemctl_do_usuario("stop", m.UNIT_DO_DAEMON) == 3


def test_no_ensaio_a_parte_do_root_nunca_chama_o_sudo(raizes, monkeypatch):
    chamadas: list[list[str]] = []

    def run_que_anota(argv: list[str], **_) -> subprocess.CompletedProcess[str]:
        chamadas.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, stdout="{}", stderr="")

    monkeypatch.setattr(m.subprocess, "run", run_que_anota)
    reais = m.Raizes(**{**raizes.__dict__, "bluez": m.BLUEZ_REAL, "varlib": m.VARLIB_DO_PRODUTO,
                        "guardado_do_root": m.GUARDADO_DO_ROOT_REAL})
    with pytest.raises(m.RecusaError, match="ensaio"):
        m.Sistema().rodar_parte_do_root(reais, "olhar", None, seco=True)
    assert m.Sistema().olhar_o_bluez(reais) is None
    assert chamadas == []


def _localconfig(appids: list[str]):
    blocos = "".join(
        f'{_TAB * 5}"{a}"\n{_TAB * 5}{{\n{_TAB * 6}"LaunchOptions"{_TAB * 2}'
        f'"VKD3D_CONFIG=dxr %command%"\n{_TAB * 6}"playtime"{_TAB * 2}"42"\n{_TAB * 5}}}\n'
        for a in appids)
    return ('"UserLocalConfigStore"\n{\n'
            f'{_TAB}"Software"\n{_TAB}{{\n{_TAB * 2}"Valve"\n{_TAB * 2}{{\n'
            f'{_TAB * 3}"Steam"\n{_TAB * 3}{{\n{_TAB * 4}"apps"\n{_TAB * 4}{{\n'
            f"{blocos}{_TAB * 4}}}\n{_TAB * 3}}}\n{_TAB * 2}}}\n{_TAB}}}\n}}\n")


def _config_vdf():
    return ('"InstallConfigStore"\n{\n'
            f'{_TAB}"Software"\n{_TAB}{{\n{_TAB * 2}"Valve"\n{_TAB * 2}{{\n'
            f'{_TAB * 3}"Steam"\n{_TAB * 3}{{\n{_TAB * 4}"CompatToolMapping"\n{_TAB * 4}{{\n'
            f"{_TAB * 4}}}\n{_TAB * 3}}}\n{_TAB * 2}}}\n{_TAB}}}\n}}\n")


AMBIENTE_DA_PONTE = {
    "SDL_GAMECONTROLLER_IGNORE_DEVICES": "0x054c/0x0ce6",
    "PROTON_DISABLE_HIDRAW": "0x054C/0x0CE6",
}


def instalar_de_mentira(r: m.Raizes):
    from hefesto_dualsense4unix.integrations import cura_por_estrada, proton_pin
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    steam = r.lar / ".steam/steam"
    (steam / "steamapps").mkdir(parents=True, exist_ok=True)
    (steam / "steam.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    vdf = steam / "userdata/12345/config/localconfig.vdf"
    vdf.parent.mkdir(parents=True, exist_ok=True)
    texto = (vdf.read_text(encoding="utf-8") if vdf.is_file()
             else _localconfig(["9900100", "9900200"]))
    novo, _aplicados, _ = slo.apply_wrapper_vdf_text(texto)
    vdf.write_text(novo, encoding="utf-8")
    cfg = steam / "config/config.vdf"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    base = cfg.read_text(encoding="utf-8") if cfg.is_file() else _config_vdf()
    nome = proton_pin.parse_pin_conf(
        (RAIZ / "assets/proton-pin.conf").read_text(encoding="utf-8"))["name"]
    travado, mudancas = proton_pin.build_compat_tool_mapping(
        base, tool_name=nome, appids=["9900100", "9900200"])
    cfg.write_text(travado, encoding="utf-8")
    estado = r.estado / m.SLUG
    estado.mkdir(parents=True, exist_ok=True)
    (estado / "proton-pin-lock.json").write_text(
        json.dumps({"tool_name": nome, "changes": mudancas}), encoding="utf-8")
    heroic = r.lar / ".config/heroic/config.json"
    heroic.parent.mkdir(parents=True, exist_ok=True)
    if not heroic.is_file():
        heroic.write_text(json.dumps({"defaultSettings": {"enviromentOptions": [
            {"key": "MANGOHUD", "value": "1"}]}}), encoding="utf-8")
    cura_por_estrada._escrever_no_heroic(heroic, dict(AMBIENTE_DA_PONTE))
    override = r.dados / "flatpak/overrides/net.lutris.Lutris"
    override.parent.mkdir(parents=True, exist_ok=True)
    if not override.is_file():
        override.write_text("[Context]\ndevices=all;\n", encoding="utf-8")
    cura_por_estrada._escrever_no_override(override, dict(AMBIENTE_DA_PONTE))
    for rel in (".config/systemd/user/hefesto-dualsense4unix.service",
                ".config/autostart/hefesto-dualsense4unix.desktop",
                ".local/bin/hefesto-dualsense4unix",
                ".local/share/hefesto-dualsense4unix/bin/hefesto-launch",
                ".config/wireplumber/wireplumber.conf.d/"
                "51-hefesto-dualsense-no-default-source.conf"):
        (r.lar / rel).parent.mkdir(parents=True, exist_ok=True)
        (r.lar / rel).write_text("# do install\n", encoding="utf-8")
    (estado / "gabinete.json").write_text("{}", encoding="utf-8")
    (r.config / m.SLUG / "profiles").mkdir(parents=True, exist_ok=True)
    (r.config / m.SLUG / "profiles/fallback.json").write_text(
        json.dumps(_perfil("fallback", []), indent=2) + "\n", encoding="utf-8")
    for rel in ("etc/udev/rules.d/73-hefesto-ps5-controller.rules",
                "etc/modprobe.d/hefesto-dualsense-storm.conf",
                "etc/systemd/system/hefesto-hidraw-broker.service",
                "usr/local/lib/hefesto-dualsense4unix/bt_bonds_snapshot.sh"):
        (r.sistema / rel).parent.mkdir(parents=True, exist_ok=True)
        (r.sistema / rel).write_text("# do install\n", encoding="utf-8")
    (r.sistema / "etc/kernelstub").mkdir(parents=True, exist_ok=True)
    (r.sistema / "etc/kernelstub/configuration").write_text(
        '{"user": {"kernel_options": ["usbcore.quirks=054c:0ce6:gn,054c:0df2:gn"]}}',
        encoding="utf-8")
    r.varlib.mkdir(parents=True, exist_ok=True)


def desinstalar_de_mentira(r: m.Raizes, monkeypatch: pytest.MonkeyPatch):
    import shutil

    from hefesto_dualsense4unix.integrations import cura_por_estrada, proton_pin
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    for vdf in slo.discover_vdfs(r.lar):
        limpo, _mudadas = slo.transform_vdf_text(vdf.read_text(encoding="utf-8"), "strip")
        vdf.write_text(limpo, encoding="utf-8")
    monkeypatch.setattr(proton_pin, "_steam_gate", lambda: None)
    feito = proton_pin.unlock_games_from_pinned_proton(home=r.lar)
    assert feito["status"] == "unlocked"
    estado = r.estado / m.SLUG
    _feitos, completo = cura_por_estrada.desfazer_as_estradas([estado / "launch_env"], r.lar)
    assert completo
    for nome in ("launch_env", "wrapper-visto.json", "opcoes-escritas.json",
                 "teclado-na-tela.conf", "gabinete.json",
                 "lugares-dos-adaptadores.json", "conexao-zumbi.json", "radio-diario.jsonl",
                 "radio-diario.jsonl.1", "kernel.log", "kernel-watch.boot",
                 "camadas-vulkan.json"):
        alvo = estado / nome
        if alvo.is_dir():
            shutil.rmtree(alvo)
        elif alvo.exists():
            alvo.unlink()
    backup = r.config / f"{m.SLUG}.backup-1790000000"
    backup.mkdir()
    for sobra in sorted(estado.iterdir()):
        (backup / "estado").mkdir(exist_ok=True)
        shutil.move(str(sobra), str(backup / "estado" / sobra.name))
    estado.rmdir()
    for pasta in (r.config / m.SLUG, r.dados / m.SLUG, r.cache / m.SLUG):
        if pasta.is_dir():
            shutil.copytree(pasta, backup / pasta.name, dirs_exist_ok=True)
            shutil.rmtree(pasta)
    shutil.rmtree(r.execucao / m.SLUG, ignore_errors=True)
    for rel in (".config/systemd/user/hefesto-dualsense4unix.service",
                ".config/autostart/hefesto-dualsense4unix.desktop",
                ".local/bin/hefesto-dualsense4unix",
                ".config/wireplumber/wireplumber.conf.d/"
                "51-hefesto-dualsense-no-default-source.conf"):
        (r.lar / rel).unlink(missing_ok=True)
    for rel in ("etc/udev/rules.d/73-hefesto-ps5-controller.rules",
                "etc/modprobe.d/hefesto-dualsense-storm.conf",
                "etc/systemd/system/hefesto-hidraw-broker.service"):
        (r.sistema / rel).unlink()
    shutil.rmtree(r.sistema / "usr/local/lib/hefesto-dualsense4unix")
    (r.sistema / "etc/kernelstub/configuration").write_text(
        '{"user": {"kernel_options": []}}', encoding="utf-8")
    if r.varlib.is_dir():
        shutil.rmtree(r.varlib)


def test_a_casa_inteira_da_a_volta_completa(raizes, tmp_path, monkeypatch):
    r = raizes
    plantar_a_mesa(r, 4, "misto", True)
    instalar_de_mentira(r)
    (r.estado / m.SLUG / "camadas-vulkan.json").write_text(json.dumps(
        {"9900100": {"EOSOverlay.json": {"feito": "religada", "escolha": "manter"}}}),
        encoding="utf-8")
    antes = _arvore(tmp_path)
    sistema = SistemaDeMentira()

    relato = m.guardar(r, m.CASA, sistema)
    assert relato.pasta is not None
    assert (r.estado / m.SLUG / "proton-pin-lock.json").is_file()
    assert (r.config / m.SLUG / "controllers.json").is_file()
    assert m.pareamentos_de_controle(r.bluez) == []
    manifesto = m.Manifesto.ler(relato.pasta)
    guardados = {i.chave for i in manifesto.itens}
    assert {"configuracao-inteira", "steam-opcoes-e-entrada", "steam-proton-pinado",
            "heroic-ambiente", "flatpak-ambiente", "conexao-zumbi",
            "camadas-vulkan"} <= guardados
    origens = " ".join(i.origem for i in manifesto.itens)
    assert "proton-pin-lock.json" not in origens and "gabinete.json" not in origens

    desinstalar_de_mentira(r, monkeypatch)

    rastros = m.conferir_a_casa(r)
    defeitos = sorted(x.onde.replace(str(tmp_path), "") for x in rastros if not x.de_proposito)
    assert defeitos == []
    de_proposito = {x.o_que for x in rastros if x.de_proposito}
    assert "o backup que o uninstall faz" in de_proposito

    instalar_de_mentira(r)
    (r.config / m.SLUG / "controllers.json").write_text('{"order": []}', encoding="utf-8")
    _plantar_pareamento(r, ADAPTADOR_A, _controle(1), "0x002508", chave="99" * 16)

    relato2 = m.devolver(r, sistema)
    depois = _arvore(tmp_path)
    for chave_do_lugar in ("configuracao-inteira", "steam-opcoes-e-entrada",
                           "steam-proton-pinado", "heroic-ambiente", "flatpak-ambiente"):
        for item in (i for i in manifesto.itens if i.chave == chave_do_lugar):
            assert m.retrato(Path(item.origem)) == item.retrato
    assert (r.estado / m.SLUG / "proton-pin-lock.json").is_file()
    assert "99" * 16 in (r.bluez / ADAPTADOR_A / _controle(1) / "info").read_text(
        encoding="utf-8")
    for i in (2,):
        rel = f"var/lib/bluetooth/{ADAPTADOR_A}/{_controle(i)}/info"
        assert depois[rel] == antes[rel]
    assert any("EOSOverlay.json" in linha for linha in relato2.linhas)
    assert relato2.sobrescritos


def test_o_limpa_ve_o_device_ks_num_prefixo(raizes):
    compat = raizes.lar / ".steam/steam/steamapps/compatdata/9900100/pfx"
    compat.mkdir(parents=True)
    (raizes.lar / ".steam/steam/steam.sh").write_text("", encoding="utf-8")
    (compat / "system.reg").write_text(
        "WINE REGISTRY Version 2\n[System\\\\CurrentControlSet\\\\Enum\\\\USB\\\\"
        f"VID_054C&PID_0CE6\\\\{m.MARCA_DO_DEVICE_KS}&1&2&0] 1\n", encoding="utf-8")
    rastros = m.conferir_a_casa(raizes)
    assert any("device de áudio KS" in r.o_que for r in rastros)


@pytest.fixture
def bluez_so_do_root(raizes: m.Raizes) -> Iterator[Path]:
    _plantar_pareamento(raizes, ADAPTADOR_A, _controle(1), "0x002508")
    (raizes.bluez / ADAPTADOR_A / "settings").write_text(
        "[General]\nAlias=Nintendo Sala\n", encoding="utf-8")
    os.chmod(raizes.bluez, 0o000)
    try:
        yield raizes.bluez
    finally:
        os.chmod(raizes.bluez, 0o755)


def test_o_limpa_com_privilegio_ve_o_controle_e_o_nome_do_adaptador(raizes, bluez_so_do_root):

    class ComPrivilegio(SistemaDeMentira):
        def olhar_o_bluez(self, raizes: m.Raizes) -> dict[str, Any] | None:
            os.chmod(raizes.bluez, 0o755)
            try:
                return super().olhar_o_bluez(raizes)
            finally:
                os.chmod(raizes.bluez, 0o000)

    rastros = m.conferir_a_casa(raizes, ComPrivilegio())
    sobras = {r.onde: r for r in rastros if not r.de_proposito and not r.nao_sei}
    assert str(bluez_so_do_root / ADAPTADOR_A / _controle(1)) in sobras
    nome = sobras[str(bluez_so_do_root / ADAPTADOR_A / "settings")]
    assert "Nintendo Sala" in nome.o_que
    assert not any(r.nao_sei for r in rastros)


def test_o_verbo_olhar_do_root_so_le(raizes, tmp_path):
    plantar_a_mesa(raizes, 2, "bt", True)
    antes = m.retrato(tmp_path)
    dado = m.executar_parte_do_root(raizes, "olhar", None, seco=False)
    assert m.retrato(tmp_path) == antes
    assert sorted(tuple(p) for p in dado["pareamentos"]) == [
        (ADAPTADOR_A, _controle(1)), (ADAPTADOR_A, _controle(2))]
    with pytest.raises(m.RecusaError):
        m.executar_parte_do_root(raizes, "esquecer", None, seco=True)


def test_o_limpa_diz_as_copias_ao_lado_como_de_proposito(raizes):
    instalar_de_mentira(raizes)
    steam = (raizes.lar / ".steam/steam").resolve()
    vdf = steam / "userdata/12345/config/localconfig.vdf"
    cfg = steam / "config/config.vdf"
    reg = steam / "steamapps/compatdata/9900100/pfx/system.reg"
    reg.parent.mkdir(parents=True)
    reg.write_text("WINE REGISTRY Version 2\n", encoding="utf-8")
    for arquivo, sufixo in ((vdf, "hefesto-launch-1"), (vdf, "steam-input-2"),
                            (cfg, "hefesto-proton-3"), (reg, "hefesto-audio-ks")):
        arquivo.with_name(f"{arquivo.name}.bak.{sufixo}").write_text("x", encoding="utf-8")
    vdf.with_name(vdf.name + ".bak.de-outro-programa").write_text("x", encoding="utf-8")
    rastros = {r.onde: r for r in m.conferir_a_casa(raizes)}
    assert rastros[f"{vdf}.bak.*"].de_proposito
    assert rastros[f"{vdf}.bak.*"].o_que.startswith("2 cópia(s)")
    assert rastros[f"{cfg}.bak.*"].de_proposito
    assert rastros[f"{reg}.bak.*"].de_proposito


def test_os_overrides_moram_onde_os_donos_escrevem(raizes, tmp_path):
    from hefesto_dualsense4unix.integrations import cura_por_estrada, sandbox_dos_lancadores

    r = m.Raizes(**{**raizes.__dict__, "dados": tmp_path / "dados-em-outro-lugar"})
    usuario, _sistema = sandbox_dos_lancadores._raizes(r.lar, None)
    override = usuario / "overrides" / "net.lutris.Lutris"
    override.parent.mkdir(parents=True)
    override.write_text("[Context]\ndevices=all;\n", encoding="utf-8")
    cura_por_estrada._escrever_no_override(override, dict(AMBIENTE_DA_PONTE))
    assert m._achar_overrides(r) == [override]


def test_a_cli_esquece_e_devolve(raizes, tmp_path):
    from typer.testing import CliRunner

    from hefesto_dualsense4unix.cli.app import app

    plantar_a_mesa(raizes, 2, "misto", True)
    antes = _arvore(tmp_path)
    runner = CliRunner()
    r1 = runner.invoke(app, ["esquecer-controles"])
    assert r1.exit_code == 0
    assert not (raizes.config / m.SLUG / "controllers.json").exists()
    r2 = runner.invoke(app, ["esquecer-controles", "--restaurar"])
    assert r2.exit_code == 0
    assert _arvore(tmp_path) == antes
    r3 = runner.invoke(app, ["esquecer-controles", "qualquer"])
    assert r3.exit_code == 2


MAC_A = "aa:bb:cc:00:be:ef"


MAC_B = "aa:bb:cc:00:be:f0"


MAC_DS = "aa:bb:cc:00:00:01"


MAC_DS_B = "aa:bb:cc:00:00:02"


MAC_DS_C = "aa:bb:cc:00:00:03"


_KEY_A = MAC_A.replace(":", "")


BOOT = "boot-atual"


@pytest.fixture
def _hermetico(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from hefesto_dualsense4unix.utils import xdg_paths

    target = tmp_path / "config"

    def fake_config_dir(ensure = False) -> Path:
        if ensure:
            target.mkdir(parents=True, exist_ok=True)
        return target

    monkeypatch.setattr(xdg_paths, "config_dir", fake_config_dir)
    monkeypatch.setattr(ei_mod, "_read_boot_id", lambda: BOOT)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: BOOT)
    return target


class _RelogioV10:
    def __init__(self):
        self.agora = 1000.0

    def __call__(self):
        return self.agora

    def passar_o_prazo(self):
        self.agora += id_mod.prazo_do_lugar_guardado() + 1.0


def _arquivo(tmp_path: Path) -> Path:
    return tmp_path / "config" / "controllers.json"


def _fila_no_disco(tmp_path: Path, kind) -> dict[str, int]:
    dados = json.loads(_arquivo(tmp_path).read_text(encoding="utf-8"))
    return {
        str(e["addr"]): int(e["rank"])
        for e in dados[id_mod.ORDER_FIELD]
        if isinstance(e, dict) and e.get("kind") == kind
    }


def _gravar_fila(
    tmp_path: Path,
    *,
    dualsense: dict[str, int] | None = None,
    externos: dict[str, int] | None = None,
    version = None,
    boot = BOOT,
):
    entradas: list[dict[str, object]] = [
        {"addr": addr, "kind": id_mod.KIND_DUALSENSE, "rank": rank}
        for addr, rank in (dualsense or {}).items()
    ]
    entradas += [
        {"addr": addr, "kind": id_mod.KIND_EXTERNAL, "rank": rank}
        for addr, rank in (externos or {}).items()
    ]
    _arquivo(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    _arquivo(tmp_path).write_text(
        json.dumps(
            {
                "version": (
                    id_mod.CONTROLLERS_SCHEMA_VERSION if version is None else version
                ),
                "boot_id": boot,
                id_mod.ORDER_FIELD: entradas,
            }
        ),
        encoding="utf-8",
    )


@pytest.mark.usefixtures("_hermetico")
def test_slot_comeca_acima_da_reserva_dos_dualsense():
    r = ExternalIdentityRegistry()
    assert r.slot_for(MAC_A, reserve=2) == 3
    assert r.slot_for(MAC_B, reserve=2) == 4
    assert r.slot_for(MAC_A, reserve=2) == 3


@pytest.mark.usefixtures("_hermetico")
def test_disconnect_reserva_e_replug_recupera_o_numero():
    r = ExternalIdentityRegistry()
    assert r.slot_for(MAC_A, reserve=1) == 2
    r.sync_connected([])
    assert r.peek(MAC_A) == 2
    r.sync_connected([MAC_A])
    assert r.slot_for(MAC_A, reserve=1) == 2


@pytest.mark.usefixtures("_hermetico")
def test_reserva_maior_depois_nao_renumera_slot_ja_atribuido():
    r = ExternalIdentityRegistry()
    assert r.slot_for(MAC_A, reserve=1) == 2
    assert r.slot_for(MAC_A, reserve=5) == 2
    assert r.slot_for(MAC_B, reserve=5) == 6


@pytest.mark.usefixtures("_hermetico")
def test_dualsense_novo_nao_colide_com_slot_de_externo():
    ds = id_mod.ControllerIdentityRegistry()
    ext = ExternalIdentityRegistry()
    ds.set_external_reserve_provider(lambda: set(ext.snapshot().values()))

    assert ds.slot_for(MAC_DS) == 1
    assert ds.slot_for(MAC_DS_B) == 2
    assert ext.slot_for(MAC_A, reserve=2) == 3
    assert ds.slot_for(MAC_DS_C) == 4
    assert ds.slot_for(MAC_DS) == 1
    assert ds.slot_for(MAC_DS_B) == 2
    assert ext.peek(MAC_A) == 3


@pytest.mark.usefixtures("_hermetico")
def test_peek_e_leitura_pura():
    r = ExternalIdentityRegistry()
    assert r.peek(MAC_A) is None
    assert r.snapshot() == {}
    assert r.peek(None) is None
    assert r.peek("") is None


@pytest.mark.usefixtures("_hermetico")
def test_compact_reescreve_so_as_chaves_do_mapping():
    r = ExternalIdentityRegistry()
    r.slot_for(MAC_A, reserve=0)
    r.slot_for(MAC_B, reserve=0)
    key_a, key_b = MAC_A.replace(":", ""), MAC_B.replace(":", "")
    r.compact({key_a: 5, "aabbcc00ff00": 9})
    assert r.snapshot() == {key_a: 5, key_b: 2}


@pytest.mark.usefixtures("_hermetico")
def test_compact_persiste_no_disco_quando_muda(tmp_path):
    r = ExternalIdentityRegistry()
    r.slot_for(MAC_A, reserve=0)
    r.sync_connected([MAC_A])
    key_a = MAC_A.replace(":", "")
    r.compact({key_a: 7})
    assert _fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL) == {key_a: 7}


@pytest.mark.usefixtures("_hermetico")
def test_identidade_sem_mac_e_volatil_nunca_persistida(tmp_path):
    r = ExternalIdentityRegistry()
    assert r.slot_for("path:/dev/input/event9", reserve=0) == 1
    r.slot_for(MAC_A, reserve=0)
    r.sync_connected([MAC_A])
    assert list(_fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL)) == [
        MAC_A.replace(":", "")
    ]


@pytest.mark.usefixtures("_hermetico")
def test_persistencia_atravessa_o_boot_e_so_o_schema_renumera(tmp_path):
    r = ExternalIdentityRegistry()
    r.slot_for(MAC_A, reserve=2)
    r.sync_connected([MAC_A])

    novo = ExternalIdentityRegistry()
    novo.load()
    assert novo.snapshot() == {_KEY_A: 3}
    assert novo.slot_for(MAC_A, reserve=2) == 3

    data = json.loads(_arquivo(tmp_path).read_text(encoding="utf-8"))
    data["boot_id"] = "boot-antigo"
    _arquivo(tmp_path).write_text(json.dumps(data), encoding="utf-8")
    outro_boot = ExternalIdentityRegistry()
    outro_boot.load()
    assert outro_boot.snapshot() == {_KEY_A: 3}

    data["version"] = 0
    _arquivo(tmp_path).write_text(json.dumps(data), encoding="utf-8")
    frio = ExternalIdentityRegistry()
    frio.load()
    assert frio.snapshot() == {}
    assert frio.peek(MAC_A) is None


@pytest.mark.usefixtures("_hermetico")
def test_schema_antigo_nao_ressuscita_pelo_save_do_outro_lado(tmp_path):
    _gravar_fila(
        tmp_path,
        dualsense={MAC_DS.replace(":", ""): 2},
        externos={_KEY_A: 1},
        version=2,
    )

    ds = id_mod.ControllerIdentityRegistry()
    ds.load()
    ext = ExternalIdentityRegistry()
    ext.load()
    assert ds.snapshot() == {} and ext.snapshot() == {}

    ds.sync_connected([MAC_DS])
    data = json.loads(_arquivo(tmp_path).read_text(encoding="utf-8"))
    assert data["version"] == id_mod.CONTROLLERS_SCHEMA_VERSION
    assert _fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL) == {}

    ds2 = id_mod.ControllerIdentityRegistry()
    ds2.load()
    ext2 = ExternalIdentityRegistry()
    ext2.load()
    assert ds2.snapshot() == {MAC_DS.replace(":", ""): 1}
    assert ext2.snapshot() == {}
    assert ext2.slot_for(MAC_A, reserve=1) == 2


@pytest.mark.usefixtures("_hermetico")
def test_os_dois_registros_gravam_a_mesma_versao_de_schema(tmp_path):
    ext = ExternalIdentityRegistry()
    ext.slot_for(MAC_A, reserve=0)
    ext.sync_connected([MAC_A])
    data = json.loads(_arquivo(tmp_path).read_text(encoding="utf-8"))
    assert data["version"] == id_mod.CONTROLLERS_SCHEMA_VERSION

    ds = id_mod.ControllerIdentityRegistry()
    ds.sync_connected([MAC_DS])
    data = json.loads(_arquivo(tmp_path).read_text(encoding="utf-8"))
    assert data["version"] == id_mod.CONTROLLERS_SCHEMA_VERSION
    assert _fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL) == {_KEY_A: 1}


@pytest.mark.usefixtures("_hermetico")
def test_namespaces_coexistem_no_mesmo_arquivo(tmp_path):
    ds = id_mod.ControllerIdentityRegistry()
    ds.slot_for(MAC_DS)
    ds.sync_connected([MAC_DS])

    ext = ExternalIdentityRegistry()
    ext.slot_for(MAC_A, reserve=1)
    ext.sync_connected([MAC_A])

    assert _fila_no_disco(tmp_path, id_mod.KIND_DUALSENSE) == {
        MAC_DS.replace(":", ""): 1
    }
    assert _fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL) == {
        MAC_A.replace(":", ""): 2
    }

    ds2 = id_mod.ControllerIdentityRegistry()
    ds2.load()
    ds2.slot_for(MAC_DS)
    ds2.sync_connected([MAC_DS])
    assert _fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL) == {
        MAC_A.replace(":", ""): 2
    }
    assert _fila_no_disco(tmp_path, id_mod.KIND_DUALSENSE) == {
        MAC_DS.replace(":", ""): 1
    }


def _entry(uniq: str | None, hidraw: str | None, path) -> dict[str, Any]:
    return {
        "name": "Nintendo Co., Ltd. Pro Controller",
        "vid": "057e",
        "pid": "2009",
        "bus": "bluetooth",
        "uniq": uniq,
        "driver": "nintendo",
        "evdev_path": path,
        "hidraw": hidraw,
    }


@pytest.fixture()
def led_escritas(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, int]]:
    import hefesto_dualsense4unix.core.external_leds as leds_mod

    monkeypatch.setattr(ei_mod, "EXTERNAL_PLAYER_LED_ENABLED", True)
    escritas: list[tuple[str, int]] = []
    monkeypatch.setattr(
        leds_mod,
        "apply_player_number",
        lambda hidraw, slot, *a, **k: (escritas.append((hidraw, slot)), True)[1],
    )
    return escritas


def _sync(
    monkeypatch: pytest.MonkeyPatch,
    inventario: list[dict[str, Any]],
    *,
    ds_slots: dict[str, int] | None = None,
    authority: str | None = None,
    auto_enabled = True,
) -> ExternalLedSync:
    monkeypatch.setattr(
        er_mod,
        "discover_external_gamepads",
        lambda: [dict(e) for e in inventario],
    )
    identity_registry = SimpleNamespace(
        snapshot=lambda: dict(ds_slots or {}), auto_enabled=auto_enabled
    )
    daemon_kwargs: dict[str, Any] = {"identity_registry": identity_registry}
    if authority is not None:
        daemon_kwargs["display_authority"] = authority
    daemon = SimpleNamespace(**daemon_kwargs)
    return ExternalLedSync(daemon, ExternalIdentityRegistry())


@pytest.mark.usefixtures("_hermetico")
def test_tick_escreve_uma_vez_e_cacheia_por_valor(monkeypatch, led_escritas):
    sync = _sync(
        monkeypatch,
        [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
        ds_slots={"m1": 1, "m2": 2},
    )

    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 3)]

    for i in range(1, 6):
        sync.tick(now=float(i * 10))
    assert led_escritas == [("/dev/hidraw6", 3)]


@pytest.mark.usefixtures("_hermetico")
def test_tick_rate_limita_por_dispositivo(monkeypatch, led_escritas):
    import hefesto_dualsense4unix.core.external_leds as leds_mod

    sync = _sync(monkeypatch, [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")])
    tentativas: list[float] = []

    def falha(_hidraw, _slot, *a, **k):
        tentativas.append(1.0)
        return False

    monkeypatch.setattr(leds_mod, "apply_player_number", falha)
    sync.tick(now=0.0)
    sync.tick(now=LED_MIN_INTERVAL_SEC / 2)
    assert len(tentativas) == 1
    sync.tick(now=LED_MIN_INTERVAL_SEC + 0.1)
    assert len(tentativas) == 2


@pytest.mark.usefixtures("_hermetico")
def test_tick_replug_com_hidraw_novo_reescreve(monkeypatch, led_escritas):
    inventario = [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")]
    sync = _sync(monkeypatch, inventario)
    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 1)]

    monkeypatch.setattr(er_mod, "discover_external_gamepads", lambda: [])
    sync.tick(now=10.0)
    monkeypatch.setattr(
        er_mod,
        "discover_external_gamepads",
        lambda: [_entry(MAC_A, "/dev/hidraw9", "/dev/input/event300")],
    )
    sync.tick(now=20.0)
    assert led_escritas == [("/dev/hidraw6", 1), ("/dev/hidraw9", 1)]


@pytest.mark.usefixtures("_hermetico")
def test_tick_telemetria_external_led_written(monkeypatch, led_escritas):
    eventos: list[tuple[str, dict[str, Any]]] = []

    class _SpyLogger:
        def info(self, evento, **kw):
            eventos.append((evento, kw))

        def debug(self, *_a, **_kw): ...

        def warning(self, *_a, **_kw): ...

    monkeypatch.setattr(ei_mod, "logger", _SpyLogger())
    sync = _sync(
        monkeypatch,
        [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
        ds_slots={"m1": 1},
    )
    sync.tick(now=0.0)

    escritos = [kw for ev, kw in eventos if ev == "external_led_written"]
    assert escritos == [{"slot": 2, "uniq": MAC_A, "hidraw": "/dev/hidraw6"}]


@pytest.mark.usefixtures("_hermetico")
def test_externo_sem_mac_gui_bate_com_led_do_tick(monkeypatch, led_escritas):
    import hefesto_dualsense4unix.daemon.ipc_handlers as ih_mod

    ds_snapshot = {"dsa": 1, "dsb": 2}
    monkeypatch.setattr(
        er_mod,
        "_evdev_owner_dir",
        lambda _p: "/sys/devices/usb1/1-2/1-2:1.0/0003:057E:2009.0004",
    )
    inventario = [_entry(None, "/dev/hidraw6", "/dev/input/event261")]
    sync = _sync(monkeypatch, inventario, ds_slots=ds_snapshot)

    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 3)]

    monkeypatch.setattr(ih_mod, "_steam_hidraw_holders", lambda: {})
    inv = ih_mod._external_inventory(
        dualsense_count=1, slot_resolver=sync._registry.peek
    )
    assert inv[0]["player_slot"] == 3, "GUI deve exibir o MESMO número do LED"


@pytest.mark.usefixtures("_hermetico")
@pytest.mark.parametrize("barramento", ["usb", "bluetooth"], ids=["cabo", "rádio"])
def test_externo_nao_rouba_o_slot_1_dos_dualsense_presentes(monkeypatch, led_escritas, barramento):
    ds = id_mod.ControllerIdentityRegistry()
    ext = ExternalIdentityRegistry()
    ds.set_external_reserve_provider(lambda: set(ext.snapshot().values()))
    pro = {**_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261"), "bus": barramento}
    monkeypatch.setattr(er_mod, "discover_external_gamepads", lambda: [dict(pro)])
    sync = ExternalLedSync(SimpleNamespace(identity_registry=ds), ext)

    ds.sync_connected([MAC_DS, MAC_DS_B])
    sync.tick(now=0.0)

    assert ds.snapshot() == {
        MAC_DS.replace(":", ""): 1,
        MAC_DS_B.replace(":", ""): 2,
    }
    assert ext.snapshot() == {_KEY_A: 3}, "plataforma.slot_jogador: o externo CONTINUA a contagem"
    assert led_escritas == [("/dev/hidraw6", 3)]


@pytest.mark.usefixtures("_hermetico")
@pytest.mark.parametrize("barramento", ["usb", "bluetooth"], ids=["cabo", "rádio"])
def test_o_numero_do_pro_fica_quando_outro_controle_sai_ou_entra(
    monkeypatch, led_escritas, barramento
):
    ds = id_mod.ControllerIdentityRegistry()
    ext = ExternalIdentityRegistry()
    ds.set_external_reserve_provider(lambda: set(ext.snapshot().values()))
    pro = {**_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261"), "bus": barramento}
    outro = {**_entry(MAC_B, "/dev/hidraw7", "/dev/input/event262"), "bus": barramento}
    na_mesa = [dict(pro)]
    monkeypatch.setattr(er_mod, "discover_external_gamepads", lambda: [dict(e) for e in na_mesa])
    sync = ExternalLedSync(SimpleNamespace(identity_registry=ds), ext)
    ds.sync_connected([MAC_DS, MAC_DS_B])
    sync.tick(now=0.0)
    assert ext.snapshot() == {_KEY_A: 3}
    ds.sync_connected([MAC_DS])
    sync.tick(now=10.0)
    assert ext.peek(MAC_A) == 3, "combinacao.slot_jogador.estabilidade: quem saiu guarda o lugar"
    ds.segurar_os_prazos(True)
    ds.sync_connected([MAC_DS, MAC_DS_C])
    ds.slot_for(MAC_DS_C)
    na_mesa.append(dict(outro))
    sync.tick(now=20.0)
    na_mesa.remove(outro)
    sync.tick(now=30.0)
    assert ext.peek(MAC_A) == 3, "combinacao.slot_jogador.estabilidade: o Pro mudou de número"
    assert {n for h, n in led_escritas if h == "/dev/hidraw6"} == {3}, (
        f"combinacao.slot_jogador.estabilidade: a luz do Pro mudou: {led_escritas}")


@pytest.mark.usefixtures("_hermetico")
def test_o_numero_previsto_do_segundo_de_fora_e_o_que_ele_ganha_ao_sentar():
    ext = ExternalIdentityRegistry()
    assert ext.slot_for(MAC_A) == 1
    ext.set_dualsense_presence_provider(lambda: {1})
    ext.set_dualsense_numbers_provider(lambda: {1})
    previsto = ext.numero_ao_sentar(MAC_B)
    assert ext.snapshot() == {_KEY_A: 1}
    assert ext.peek(MAC_A) == 2
    assert previsto == ext.slot_for(MAC_B, reserve=1) == 3


@pytest.mark.usefixtures("_hermetico")
@pytest.mark.parametrize("mascara", ["dualsense", "xbox"])
@pytest.mark.parametrize("barramento", ["usb", "bluetooth"], ids=["cabo", "rádio"])
@pytest.mark.parametrize(
    ("quando", "numero"),
    [("primeiro", 1), ("depois", 3), ("lembrado", 3), ("antes_do_registro", 3)],
)
def test_o_de_fora_tem_um_numero_so_na_luz_no_nome_e_na_ordem(
    monkeypatch, mesa_v2, led_escritas, mascara, barramento, quando, numero
):
    ds, ext, relogio = id_mod.ControllerIdentityRegistry(), ExternalIdentityRegistry(), _RelogioV10()
    ext._clock = relogio
    ds.set_external_reserve_provider(lambda: set(ext.snapshot().values()))
    daemon = _daemon(_Broker())
    daemon.config.gamepad_flavor = mascara
    daemon.identity_registry, daemon.external_registry = ds, ext
    daemon._gamepad_device = _Vpad(P1)
    daemon._gamepad_device.flavor = mascara
    mgr = daemon._coop_manager = CoopManager(daemon)
    pro = {**_entry(":".join(re.findall("..", PRO)), HIDRAW_DO_PRO, NO_DO_PRO), "bus": barramento}
    na_mesa: list[dict[str, Any]] = []
    monkeypatch.setattr(er_mod, "discover_external_gamepads", lambda: [dict(e) for e in na_mesa])
    luz = ExternalLedSync(daemon, ext)
    nomes: dict[str, list[int]] = {P1: [], P2: [], PRO: []}

    def _nasce(_flavor, *, identity: str, player: int, **_kw: Any) -> _Vpad:
        nomes[identity].append(player)
        pad = _Vpad(identity)
        pad.flavor = mascara
        return pad

    def _o_p1_volta(*_a: Any) -> None:
        daemon._gamepad_device = _nasce(
            mascara, identity=P1, player=coop_mod.numero_do_nome_do_primario(daemon))

    monkeypatch.setattr("hefesto_dualsense4unix.integrations.virtual_pad.make_virtual_pad", _nasce)
    monkeypatch.setattr(gamepad_mod, "stop_gamepad_emulation",
                        lambda d, **_kw: setattr(d, "_gamepad_device", None))
    monkeypatch.setattr(mgr, "_reerguer_o_p1", _o_p1_volta)

    if quando in ("primeiro", "lembrado"):
        na_mesa.append(pro)
        luz.tick(now=0.0)
    if quando == "lembrado":
        na_mesa.clear()
        luz.tick(now=10.0)
        relogio.passar_o_prazo()
    ds.sync_connected([P1, P2])
    ds.liberar_as_lampadas()
    if quando in ("depois", "lembrado"):
        na_mesa.append(pro)
        luz.tick(now=20.0)
    for _ in range(4):
        mgr.sync(force=True)
    na_mesa[:] = [pro]
    luz.tick(now=30.0)
    mgr.sync(force=True)

    numeros = mgr.numeros_de_jogador()
    assert numeros[PRO] == numero == ext.peek(PRO) == led_escritas[-1][1]
    assert sorted(numeros.values()) == [1, 2, 3]
    assert nomes[PRO] == [numero]
    assert [mgr._carta_da_chave(c) for _lugar, c in sorted(mgr._mesa_do_jogo.items())] == [1, 2, 3]


O_P1_CEDE_A_VEZ = "D-3012-O-P1-CEDE-A-VEZ-A-QUEM-VEM-ANTES-NA-CARTA"
SO_OS_DUALSENSE = "D-3012-A-LUZ-DO-CO-OP-E-SO-DOS-DUALSENSE"


class _MesaDaCarta:
    def __init__(self, monkeypatch, *, barramento = "usb", chega = True, segura = "held"):
        self.ds, self.ext = id_mod.ControllerIdentityRegistry(), ExternalIdentityRegistry()
        self.ds.set_external_reserve_provider(lambda: set(self.ext.snapshot().values()))
        luz = bp.PyDualSenseController()
        luz.set_auto_output_provider(id_mod.make_auto_output_provider(self.ds))
        luz._handles = {mac: SimpleNamespace(
            conType=SimpleNamespace(name="USB_01"), light=DSLight(), audio=DSAudio(),
            writeReport=len) for mac in (P1, P2)}
        self.daemon = daemon = _daemon(_Broker())
        daemon.controller.set_coop_outputs = luz.set_coop_outputs
        daemon.identity_registry, daemon.external_registry = self.ds, self.ext
        daemon._gamepad_device = None
        daemon._coop_adiantado = False
        daemon._fio_de_nascimento = virtual_pad.FioDeNascimento()
        self.mgr = daemon._coop_manager = CoopManager(daemon)
        self.mgr._fio_do_laco = threading.get_ident()
        self.nascidos: list[tuple[str, int, str, str]] = []
        self.agora = 1000.0
        coop_mod.calibration_cache(daemon)[P2] = b"\x05" + bytes(40)
        pro = {**_entry(":".join(re.findall("..", PRO)), HIDRAW_DO_PRO, NO_DO_PRO),
               "bus": barramento}
        monkeypatch.setattr(er_mod, "discover_external_gamepads", lambda: [dict(pro)])
        monkeypatch.setattr(coop_mod.time, "monotonic", lambda: self.agora)
        monkeypatch.setattr(virtual_pad, "make_virtual_pad", self._nasce)
        monkeypatch.setattr(gamepad_mod, "instalar_o_p1", self._instala)
        if not chega:
            monkeypatch.setattr(coop_mod, "externos_que_ganham_virtual", lambda _fechados: {})
        if segura != "held":
            monkeypatch.setattr(_Leitor, "set_grab", lambda leitor, _grab: setattr(
                leitor, "grab_state", "held" if leitor.target_uniq != PRO else segura) or True)
        ExternalLedSync(daemon, self.ext).tick(now=0.0)
        self.ds.sync_connected([P1, P2])

    def _nasce(self, flavor, *, identity: str, player: int, caminho, **_kw: Any) -> _Vpad:
        self.nascidos.append((identity, player, flavor, caminho))
        pad = _Vpad(identity)
        pad.flavor = flavor
        return pad

    def _instala(self, daemon, pad, contexto, _ms) -> None:
        daemon._gamepad_device = pad
        daemon.config.gamepad_flavor = daemon.config.gamepad_caminho = contexto.key

    def escolhe(self, mascara) -> None:
        self.mgr.pedir_o_p1(OP1QueNasce(
            key=mascara, flavor=mascara, identity=P1, mascara_do_p1=mascara, caminho=None,
            caminho_pedido=mascara, caminho_e_escolha=False, origin="manual", carta=2,
            kwargs={"player": coop_mod.numero_do_nome_do_primario(self.daemon),
                    "caminho": mascara}))

    def anda(self, quantos: int, passos: int = 300) -> list[tuple[str, int, str, str]]:
        for _ in range(passos):
            self.mgr.forward_all()
            if self.daemon._coop_adiantado:
                self.daemon._coop_adiantado = False
                self.mgr.sync()
            if len(self.nascidos) >= quantos and not self.mgr._falta_um_pad():
                break
            time.sleep(0.002)
        return self.nascidos


@pytest.mark.usefixtures("_hermetico")
@pytest.mark.parametrize("barramento", ["usb", "bluetooth"], ids=["cabo", "rádio"])
@pytest.mark.parametrize(("antes", "mascara"), [("xbox", "dualsense"), ("dualsense", "xbox")])
def test_o_de_fora_com_a_carta_1_nasce_antes_do_p1_e_ninguem_se_recria(
    monkeypatch, mesa_v2, antes, mascara, barramento
):
    monkeypatch.setattr(gamepad_mod, "stop_gamepad_emulation",
                        lambda d, **_kw: setattr(d, "_gamepad_device", None))
    mesa = _MesaDaCarta(monkeypatch, barramento=barramento)
    mesa.daemon.config.gamepad_flavor = mesa.daemon.config.gamepad_caminho = antes
    esperado = [(q, n, mascara, mascara) for n, q in enumerate((PRO, P1, P2), 1)]
    try:
        with structlog.testing.capture_logs() as diario:
            mesa.escolhe(mascara)
            assert mesa.anda(3) == esperado, O_P1_CEDE_A_VEZ
            for _ in range(3):
                mesa.ds.sync_connected([P1, P2])
                mesa.agora += 2.0
                mesa.mgr.sync()
                mesa.mgr.forward_all()
            for jogo in (False, True):
                monkeypatch.setattr(mesa.mgr, "_jogo_com_a_autoridade", lambda jogo=jogo: jogo)
                mesa.mgr.recriar_os_pads_na_ordem(
                    motivo="modo_escolhido", reerguer=lambda: mesa.escolhe(mascara))
                esperado = [*esperado, *esperado[:3]]
                assert mesa.anda(len(esperado)) == esperado, O_P1_CEDE_A_VEZ
                mesa.mgr.sync()
            assert not mesa.mgr.publicar_os_numeros(escrever=True), SO_OS_DUALSENSE
            monkeypatch.setattr(mesa.mgr, "_jogo_com_a_autoridade", lambda: False)
            mesa.mgr.desmontar_na_saida_da_frente()
            mesa.daemon._gamepad_device = None
            mesa.agora += 2 * coop_mod.ESPERA_PELA_ORDEM_S
            mesa.escolhe(mascara)
            esperado = [*esperado, *esperado[:3]]
            assert mesa.anda(len(esperado)) == esperado, "a volta da navegação não espera de novo"
    finally:
        mesa.daemon._fio_de_nascimento.parar()
    assert mesa.nascidos == esperado
    assert "coop_ordem_recriada" not in [linha["event"] for linha in diario]
    assert set(mesa.ds.snapshot()) == {P1, P2}, SO_OS_DUALSENSE
    assert mesa.mgr.numeros_de_jogador() == {PRO: 1, P1: 2, P2: 3}


@pytest.mark.usefixtures("_hermetico")
@pytest.mark.parametrize("quem", ["não_chega", "não_segura", "falha_ao_segurar", "fica_nativo",
                                  "recusa_o_nó", "jogo_aberto"])
def test_o_p1_nao_espera_quem_nao_vem(monkeypatch, mesa_v2, quem):
    mesa = _MesaDaCarta(monkeypatch, chega=quem != "não_chega", segura={
        "não_segura": "pending", "falha_ao_segurar": "failed"}.get(quem, "held"))
    mesa.daemon._hidraw_broker_client.aceita = quem != "fica_nativo"
    monkeypatch.setattr(mesa.mgr, "_jogo_com_a_autoridade", lambda: quem == "jogo_aberto")
    tentativas: list[str] = []
    if quem == "recusa_o_nó":
        monkeypatch.setattr(_Leitor, "start",
                            lambda leitor: leitor.target_uniq != PRO or tentativas.append(PRO))
    try:
        mesa.escolhe("dualsense")
        if quem in ("não_segura", "recusa_o_nó"):
            assert mesa.anda(1, passos=20) == []
            assert len(tentativas) <= 2, "cada tique reabre o nó que recusou"
            mesa.agora += coop_mod.ESPERA_PELA_ORDEM_S
        assert mesa.anda(1)[0] == (P1, 2, "dualsense", "dualsense")
    finally:
        mesa.daemon._fio_de_nascimento.parar()


MAC_SINTETIZADO = "02:fe:00:20:09:03"


_KEY_SINTETIZADO = MAC_SINTETIZADO.replace(":", "")


@pytest.mark.usefixtures("_hermetico")
def test_identidade_sintetizada_ganha_numero_mas_nunca_vai_ao_disco(tmp_path):
    r = ExternalIdentityRegistry()
    assert r.slot_for(MAC_SINTETIZADO, reserve=2) == 3
    r.slot_for(MAC_A, reserve=2)
    r.sync_connected([MAC_SINTETIZADO, MAC_A])

    assert _fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL) == {_KEY_A: 4}


@pytest.mark.usefixtures("_hermetico")
def test_load_expulsa_identidade_sintetizada_ja_gravada(tmp_path):
    _gravar_fila(
        tmp_path,
        dualsense={MAC_DS.replace(":", ""): 1, MAC_DS_B.replace(":", ""): 2},
        externos={_KEY_A: 3, _KEY_SINTETIZADO: 4},
    )

    ext = ExternalIdentityRegistry()
    ext.load()
    assert ext.snapshot() == {_KEY_A: 3}
    assert ext.peek(MAC_SINTETIZADO) is None

    ds = id_mod.ControllerIdentityRegistry()
    ds.load()
    assert ds.snapshot() == {
        MAC_DS.replace(":", ""): 1,
        MAC_DS_B.replace(":", ""): 2,
    }

    ext.sync_connected([MAC_A])
    assert _fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL) == {_KEY_A: 3}
    assert _fila_no_disco(tmp_path, id_mod.KIND_DUALSENSE) == {
        MAC_DS.replace(":", ""): 1,
        MAC_DS_B.replace(":", ""): 2,
    }


@pytest.mark.usefixtures("_hermetico")
def test_identidade_sintetizada_ausente_solta_o_slot():
    r = ExternalIdentityRegistry()
    assert r.slot_for(MAC_SINTETIZADO, reserve=2) == 3
    r.sync_connected([MAC_SINTETIZADO])

    r.sync_connected([])
    assert r.peek(MAC_SINTETIZADO) == 3

    r.sync_connected([])
    assert r.snapshot() == {}

    assert r.slot_for(MAC_B, reserve=2) == 3


@pytest.mark.usefixtures("_hermetico")
def test_poda_nao_toca_reserva_de_mac_de_hardware():
    relogio = _RelogioV10()
    r = ExternalIdentityRegistry(clock=relogio)
    assert r.slot_for(MAC_A, reserve=2) == 3
    for _ in range(20):
        r.sync_connected([])
    assert r.snapshot() == {_KEY_A: 3}
    relogio.passar_o_prazo()
    assert r.slot_for(MAC_B, reserve=2) == 3
    assert r.snapshot()[MAC_B.replace(":", "")] == 4


@pytest.mark.usefixtures("_hermetico")
def test_dois_aparelhos_do_mesmo_oui_nunca_se_fundem():
    relogio = _RelogioV10()
    r = ExternalIdentityRegistry(clock=relogio)
    assert MAC_A[:8] == MAC_B[:8]
    assert r.slot_for(MAC_A, reserve=2) == 3
    r.sync_connected([MAC_A])
    r.sync_connected([])
    relogio.passar_o_prazo()
    assert r.slot_for(MAC_B, reserve=2) == 3
    assert r.snapshot() == {_KEY_A: 3, MAC_B.replace(":", ""): 4}


@pytest.mark.usefixtures("_hermetico")
def test_quatro_controles_e_o_fantasma_do_outro_modo_ninguem_no_slot_5(
    tmp_path,
    monkeypatch,
    led_escritas,
):
    _gravar_fila(
        tmp_path,
        dualsense={MAC_DS.replace(":", ""): 1, MAC_DS_B.replace(":", ""): 2},
        externos={_KEY_A: 3, _KEY_SINTETIZADO: 4},
    )

    ds = id_mod.ControllerIdentityRegistry()
    ds.load()
    ext = ExternalIdentityRegistry()
    ext.load()
    ds.set_external_reserve_provider(lambda: set(ext.snapshot().values()))
    monkeypatch.setattr(
        er_mod,
        "discover_external_gamepads",
        lambda: [
            _entry(MAC_A, "/dev/hidraw0", "/dev/input/event2"),
            _entry(MAC_B, "/dev/hidraw8", "/dev/input/event259"),
        ],
    )
    sync = ExternalLedSync(SimpleNamespace(identity_registry=ds), ext)

    ds.sync_connected([MAC_DS, MAC_DS_B])
    sync.tick(now=0.0)

    numeros = sorted(ds.snapshot().values()) + sorted(ext.snapshot().values())
    assert numeros == [1, 2, 3, 4]
    assert ext.peek(MAC_B) == 4
    assert led_escritas == [("/dev/hidraw0", 3), ("/dev/hidraw8", 4)]

    sync.tick(now=LED_MIN_INTERVAL_SEC * 2)
    assert _fila_no_disco(tmp_path, id_mod.KIND_EXTERNAL) == {
        _KEY_A: 3,
        MAC_B.replace(":", ""): 4,
    }


@pytest.mark.usefixtures("_hermetico")
def test_externo_sem_mac_conta_como_conectado(monkeypatch, led_escritas):
    dono = "/sys/devices/usb1/1-2/1-2:1.0/0003:057E:2009.0004"
    monkeypatch.setattr(er_mod, "_evdev_owner_dir", lambda _p: dono)
    inventario = [_entry(None, "/dev/hidraw6", "/dev/input/event261")]
    sync = _sync(monkeypatch, inventario)
    for i in range(4):
        sync.tick(now=float(i * 10))

    key = f"dev:{dono}"
    assert sync._registry.snapshot() == {key: 1}
    assert sync._registry.snapshot_connected() == {key}
    assert sync._registry._volatile_absences == {}, (
        "quem está PRESENTE nunca arma o contador de ausências"
    )
    assert led_escritas == [("/dev/hidraw6", 1)]


@pytest.mark.usefixtures("_hermetico")
def test_tick_enumeracao_quebrada_nao_derruba(monkeypatch, led_escritas):
    def explode() -> list[dict[str, Any]]:
        raise RuntimeError("evdev sumiu")

    monkeypatch.setattr(er_mod, "discover_external_gamepads", explode)
    sync = ExternalLedSync(SimpleNamespace(), ExternalIdentityRegistry())
    sync.tick(now=0.0)
    assert led_escritas == []


VID_NINTENDO = 0x057E


PID_PRO_CONTROLLER = 0x2009


BUS_USB = 0x03


DONO_PRO = "/sys/devices/usb1/1-2/1-2:1.0/0003:057E:2009.0001"


DONO_CLONE = "/sys/devices/usb1/1-6/1-6:1.0/0003:057E:2009.0006"


def _uniq_sintetico(vid, pid, bus):
    octetos = (0x02, vid >> 8, vid & 0xFF, pid >> 8, pid & 0xFF, bus)
    return ":".join(f"{b:02X}" for b in octetos)


def _entry_degradado(path, hidraw) -> dict[str, Any]:
    entry = _entry(
        _uniq_sintetico(VID_NINTENDO, PID_PRO_CONTROLLER, BUS_USB), hidraw, path
    )
    entry["bus"] = "usb"
    return entry


def _donos(monkeypatch: pytest.MonkeyPatch, mapa: dict[str, str]):
    monkeypatch.setattr(er_mod, "_evdev_owner_dir", lambda p: mapa.get(p))


@pytest.mark.usefixtures("_hermetico")
def test_identity_for_entry_e_a_mesma_chave_da_deduplicacao(monkeypatch):
    node_pro = "/dev/input/event30"
    node_clone = "/dev/input/event34"
    node_irmao = "/dev/input/event31"
    _donos(
        monkeypatch,
        {node_pro: DONO_PRO, node_irmao: DONO_PRO, node_clone: DONO_CLONE},
    )
    pro = _entry_degradado(node_pro, "/dev/hidraw2")
    clone = _entry_degradado(node_clone, "/dev/hidraw5")
    irmao = _entry_degradado(node_irmao, "/dev/hidraw2")

    assert pro["uniq"] == clone["uniq"], "premissa: o kernel dá o MESMO endereço"
    assert ei_mod.identity_for_entry(pro) == f"dev:{DONO_PRO}"
    assert ei_mod.identity_for_entry(pro) != ei_mod.identity_for_entry(clone)
    assert ei_mod.identity_for_entry(irmao) == ei_mod.identity_for_entry(pro)
    real = _entry(MAC_A, "/dev/hidraw2", node_clone)
    assert ei_mod.identity_for_entry(real) == _KEY_A
    carimbada = {**pro, ei_mod.EXTERNAL_IDENTITY_FIELD: "dev:veio-pronta"}
    assert ei_mod.identity_for_entry(carimbada) == "dev:veio-pronta"


@pytest.mark.usefixtures("_hermetico")
def test_dois_clones_degradados_recebem_slots_e_leds_distintos(monkeypatch, led_escritas):
    node_pro = "/dev/input/event30"
    node_clone = "/dev/input/event34"
    _donos(monkeypatch, {node_pro: DONO_PRO, node_clone: DONO_CLONE})
    inventario = [
        _entry_degradado(node_pro, "/dev/hidraw2"),
        _entry_degradado(node_clone, "/dev/hidraw5"),
    ]
    sync = _sync(monkeypatch, inventario)

    sync.tick(now=0.0)

    assert sync._registry.snapshot() == {
        f"dev:{DONO_PRO}": 1,
        f"dev:{DONO_CLONE}": 2,
    }, "identidade.req_dev_info.fallback: dois aparelhos, dois slots"
    assert led_escritas == [("/dev/hidraw2", 1), ("/dev/hidraw5", 2)]


@pytest.mark.usefixtures("_hermetico")
def test_clones_degradados_seguem_volateis_e_nunca_vao_ao_disco(
    tmp_path, monkeypatch, led_escritas
):
    node_pro = "/dev/input/event30"
    node_clone = "/dev/input/event34"
    _donos(monkeypatch, {node_pro: DONO_PRO, node_clone: DONO_CLONE})
    inventario = [
        _entry_degradado(node_pro, "/dev/hidraw2"),
        _entry_degradado(node_clone, "/dev/hidraw5"),
    ]
    sync = _sync(monkeypatch, inventario)

    sync.tick(now=0.0)
    sync.tick(now=LED_MIN_INTERVAL_SEC * 2)

    assert sorted(sync._registry.snapshot().values()) == [1, 2]
    assert not _arquivo(tmp_path).exists()


@pytest.mark.usefixtures("_hermetico")
def test_dois_clones_degradados_chegam_distintos_na_gui(monkeypatch, led_escritas):
    import hefesto_dualsense4unix.daemon.ipc_handlers as ih_mod
    from hefesto_dualsense4unix.app.actions.external_controllers import (
        external_key,
        slot_of,
    )

    node_pro = "/dev/input/event30"
    node_clone = "/dev/input/event34"
    _donos(monkeypatch, {node_pro: DONO_PRO, node_clone: DONO_CLONE})
    inventario = [
        _entry_degradado(node_pro, "/dev/hidraw2"),
        _entry_degradado(node_clone, "/dev/hidraw5"),
    ]
    sync = _sync(monkeypatch, inventario)
    sync.tick(now=0.0)

    monkeypatch.setattr(ih_mod, "_steam_hidraw_holders", lambda: {})
    inv = ih_mod._external_inventory(
        dualsense_count=0, slot_resolver=sync._registry.peek
    )

    assert [(e["hidraw"], slot_of(e, 0, i)) for i, e in enumerate(inv)] == (
        led_escritas
    )
    chaves = [external_key(e) for e in inv]
    assert len(set(chaves)) == 2
    achado = next(e for e in inv if external_key(e) == chaves[1])
    assert achado["hidraw"] == "/dev/hidraw5"


@pytest.mark.usefixtures("_hermetico")
def test_um_aparelho_que_troca_de_node_nao_vira_controle_novo(monkeypatch, led_escritas):
    dono = DONO_PRO
    primeiro = "/dev/input/event41"
    irmao = "/dev/input/event42"
    _donos(monkeypatch, {primeiro: dono, irmao: dono})
    sync = _sync(monkeypatch, [_entry(None, "/dev/hidraw2", primeiro)])
    sync.tick(now=0.0)

    monkeypatch.setattr(
        er_mod,
        "discover_external_gamepads",
        lambda: [_entry(None, "/dev/hidraw2", irmao)],
    )
    sync.tick(now=LED_MIN_INTERVAL_SEC * 2)

    assert sync._registry.snapshot() == {f"dev:{dono}": 1}
    assert led_escritas == [("/dev/hidraw2", 1)]


@pytest.mark.usefixtures("_hermetico")
def test_sem_fiacao_authority_ausente_e_byte_identico_ao_head(monkeypatch, led_escritas):
    sync = _sync(monkeypatch, [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")])
    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 1)]
    sync.tick(now=10.0)
    assert led_escritas == [("/dev/hidraw6", 1)]


@pytest.mark.usefixtures("_hermetico")
def test_daemon_repinta_escritor_estrangeiro_detectado_por_classe_led(
    monkeypatch, tmp_path, led_escritas
):
    import hefesto_dualsense4unix.core.external_leds as leds_mod

    inst = "0003:057E:2009.000E"
    leds_root = tmp_path / "leds"
    for i in range(1, 5):
        node = leds_root / f"{inst}:green:player-{i}"
        node.mkdir(parents=True)
        (node / "brightness").write_text("0", encoding="ascii")
    monkeypatch.setattr(leds_mod, "LEDS_ROOT", str(leds_root))
    monkeypatch.setattr(leds_mod, "hid_instance_for_hidraw", lambda h: inst)

    eventos: list[tuple[str, dict[str, Any]]] = []

    class _SpyLogger:
        def info(self, evento, **kw):
            eventos.append((evento, kw))

        def debug(self, *_a, **_kw): ...

        def warning(self, *_a, **_kw): ...

    monkeypatch.setattr(ei_mod, "logger", _SpyLogger())

    sync = _sync(
        monkeypatch,
        [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
        authority="daemon",
    )
    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 1)]

    for i, aceso in enumerate(["1", "0", "1", "0"], start=1):
        (leds_root / f"{inst}:green:player-{i}" / "brightness").write_text(
            aceso, encoding="ascii"
        )

    sync.tick(now=0.5)
    assert led_escritas == [("/dev/hidraw6", 1)]

    sync.tick(now=2.1)
    assert led_escritas == [("/dev/hidraw6", 1), ("/dev/hidraw6", 1)]
    repintados = [kw for ev, kw in eventos if ev == "external_led_repintado"]
    assert repintados == [{"uniq": MAC_A, "intruso": -1}]


@pytest.mark.usefixtures("_hermetico")
def test_daemon_leitura_falha_e_skip_como_hoje(monkeypatch, led_escritas):
    import hefesto_dualsense4unix.core.external_leds as leds_mod

    monkeypatch.setattr(leds_mod, "hid_instance_for_hidraw", lambda h: None)
    sync = _sync(
        monkeypatch,
        [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
        authority="daemon",
    )
    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 1)]
    sync.tick(now=10.0)
    assert led_escritas == [("/dev/hidraw6", 1)]


@pytest.mark.usefixtures("_hermetico")
def test_authority_game_numera_device_novo_e_leva_o_cacheado_ao_numero_novo(
    monkeypatch, led_escritas
):
    sync = _sync(
        monkeypatch,
        [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
        authority="game",
    )
    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 1)]

    sync._last_value[(MAC_A, "/dev/hidraw6")] = 99

    monkeypatch.setattr(
        er_mod,
        "discover_external_gamepads",
        lambda: [
            _entry(MAC_A, "/dev/hidraw6", "/dev/input/event261"),
            _entry(MAC_B, "/dev/hidraw7", "/dev/input/event262"),
        ],
    )
    sync.tick(now=5.0)
    assert led_escritas == [("/dev/hidraw6", 1), ("/dev/hidraw6", 1), ("/dev/hidraw7", 2)], (
        "D-2112-A-LUZ-DO-CONTROLE-DE-FORA-SENTADO-SEGUE-O-NUMERO: em jogo, o cacheado com número velho "
        "vai ao número do Hefesto; B novo numera"
    )
    sync.tick(now=10.0)
    assert len(led_escritas) == 3


@pytest.mark.usefixtures("_hermetico")
def test_queda_game_para_daemon_reacende_incondicionalmente(monkeypatch, led_escritas):
    sync = _sync(
        monkeypatch,
        [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
        authority="game",
    )
    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 1)]

    sync.tick(now=0.1)
    assert led_escritas == [("/dev/hidraw6", 1)]

    sync._daemon.display_authority = "daemon"
    sync.tick(now=0.2)
    assert led_escritas == [("/dev/hidraw6", 1), ("/dev/hidraw6", 1)]


@pytest.mark.usefixtures("_hermetico")
def test_auto_numbers_off_para_de_escrever_e_limpa_cache(monkeypatch, led_escritas):
    sync = _sync(monkeypatch, [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")])
    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 1)]

    sync._daemon.identity_registry.auto_numbers_enabled = False
    sync.tick(now=1.0)
    assert led_escritas == [("/dev/hidraw6", 1)]
    assert sync._last_value == {}

    sync._daemon.identity_registry.auto_numbers_enabled = True
    sync.tick(now=1.5)
    assert led_escritas == [("/dev/hidraw6", 1), ("/dev/hidraw6", 1)]


@pytest.mark.usefixtures("_hermetico")
def test_auto_colors_off_nao_congela_a_numeracao_dos_externos(monkeypatch, led_escritas):
    sync = _sync(
        monkeypatch,
        [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
        ds_slots={"m1": 1, "m2": 2},
        auto_enabled=False,
    )
    sync.tick(now=0.0)
    assert led_escritas == [("/dev/hidraw6", 3)]
    assert sync._registry.snapshot() == {_KEY_A: 3}


@pytest.mark.usefixtures("_hermetico")
def test_numeracao_off_ainda_atribui_o_slot(monkeypatch, led_escritas):
    sync = _sync(
        monkeypatch,
        [_entry(MAC_A, "/dev/hidraw6", "/dev/input/event261")],
        ds_slots={"m1": 1},
    )
    sync._daemon.identity_registry.auto_numbers_enabled = False
    sync.tick(now=0.0)
    assert led_escritas == []
    assert sync._registry.snapshot() == {_KEY_A: 2}


@pytest.mark.usefixtures("_hermetico")
def test_wire_external_registry_exige_identity_registry():
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
    from hefesto_dualsense4unix.testing import FakeController

    daemon = Daemon(
        controller=FakeController(transport="usb"),
        config=DaemonConfig(ipc_enabled=False, udp_enabled=False),
    )
    assert daemon.identity_registry is None
    daemon._wire_external_registry()
    assert daemon.external_registry is None
    assert daemon._external_led_sync is None


async def test_sync_external_leds_e_noop_sem_fiacao():
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
    from hefesto_dualsense4unix.testing import FakeController

    daemon = Daemon(
        controller=FakeController(transport="usb"),
        config=DaemonConfig(ipc_enabled=False, udp_enabled=False),
    )
    await daemon._sync_external_leds()


MAC_NINTENDO_FAKE = "aa:bb:cc:00:99:01"


MAC_CLONE_8BITDO = "e4:17:d8:00:00:09"


def _imu_entry(uniq: str | None, hidraw: str | None, *, bus = "usb") -> dict[str, Any]:
    return {
        "name": "Nintendo Co., Ltd. Pro Controller",
        "vid": "057e",
        "pid": "2009",
        "bus": bus,
        "uniq": uniq,
        "driver": "nintendo",
        "evdev_path": "/dev/input/event7",
        "hidraw": hidraw,
    }


@pytest.fixture()
def oui_nintendo_forjada():
    from hefesto_dualsense4unix.core.linhagem_nintendo import e_pro_genuino

    assert e_pro_genuino(
        uniq=MAC_NINTENDO_FAKE,
        nome="Nintendo Co., Ltd. Pro Controller",
        vid="057e",
        pid="2009",
    ), "a faixa forjada tem de passar pelo predicado REAL, sem desvio nenhum"
    return "aabbcc"


@pytest.fixture()
def imu_escritas(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, int]]:
    import hefesto_dualsense4unix.core.external_leds as leds_mod

    chamadas: list[tuple[str, int]] = []

    def _fake(hidraw, *, packet_num = 0):
        chamadas.append((hidraw, packet_num))
        return True

    monkeypatch.setattr(leds_mod, "enable_imu", _fake)
    return chamadas


@pytest.mark.usefixtures("_hermetico")
@pytest.mark.parametrize("barramento", ["usb", "bluetooth"], ids=["cabo", "rádio"])
def test_a_escrita_crua_do_pro_sai_inteira_no_hidraw_so_pelo_cabo(
    barramento, oui_nintendo_forjada, tmp_path
):
    import hefesto_dualsense4unix.core.external_leds as leds_mod

    no = tmp_path / "hidraw5"
    no.write_bytes(b"")
    ExternalImuEnabler().tick([_imu_entry(MAC_NINTENDO_FAKE, str(no), bus=barramento)], now=0.0)

    esperado = leds_mod.build_enable_imu_packet() if barramento == "usb" else b""
    assert no.read_bytes() == esperado, f"plataforma.escrita_crua pelo {barramento}"


@pytest.mark.parametrize(
    ("uniq", "marca", "genuino"),
    [(MAC_NINTENDO_FAKE, "Nintendo", True), (MAC_CLONE_8BITDO, "8BitDo", False)],
    ids=["pro", "sn30"],
)
def test_pelo_radio_a_faixa_do_endereco_separa_o_genuino_do_clone(
    uniq, marca, genuino, oui_nintendo_forjada
):
    from hefesto_dualsense4unix.app.actions.external_controllers import brand_of
    from hefesto_dualsense4unix.core.linhagem_nintendo import e_pro_genuino

    entrada = _imu_entry(uniq, "/dev/hidraw5", bus="bluetooth")
    assert brand_of(entrada) == marca, "plataforma.distinguir_clone"
    assert e_pro_genuino(
        uniq=uniq, nome=entrada["name"], vid=entrada["vid"], pid=entrada["pid"]
    ) is genuino, "plataforma.distinguir_clone"


@pytest.mark.usefixtures("_hermetico")
class TestExternalImuEnabler:
    def test_oui_nintendo_real_usb_envia_uma_vez(self, oui_nintendo_forjada, imu_escritas):
        enabler = ExternalImuEnabler()
        inventario = [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="usb")]
        enabler.tick(inventario, now=0.0)
        assert imu_escritas == [("/dev/hidraw5", 0)]
        enabler.tick(inventario, now=100.0)
        enabler.tick(inventario, now=200.0)
        assert imu_escritas == [("/dev/hidraw5", 0)]

    def test_faixa_do_clone_zero_escrita(self, oui_nintendo_forjada, imu_escritas):
        enabler = ExternalImuEnabler()
        inventario = [_imu_entry(MAC_CLONE_8BITDO, "/dev/hidraw5", bus="usb")]
        enabler.tick(inventario, now=0.0)
        assert imu_escritas == []

    def test_bus_bluetooth_zero_escrita_fase1(self, oui_nintendo_forjada, imu_escritas):
        enabler = ExternalImuEnabler()
        inventario = [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="bluetooth")]
        enabler.tick(inventario, now=0.0)
        assert imu_escritas == []

    def test_sem_uniq_zero_escrita(self, oui_nintendo_forjada, imu_escritas):
        enabler = ExternalImuEnabler()
        inventario = [_imu_entry(None, "/dev/hidraw5", bus="usb")]
        enabler.tick(inventario, now=0.0)
        assert imu_escritas == []

    def test_sem_hidraw_zero_escrita(self, oui_nintendo_forjada, imu_escritas):
        enabler = ExternalImuEnabler()
        inventario = [_imu_entry(MAC_NINTENDO_FAKE, None, bus="usb")]
        enabler.tick(inventario, now=0.0)
        assert imu_escritas == []

    def test_backoff_no_maximo_duas_tentativas_espacadas(self, oui_nintendo_forjada, monkeypatch):
        import hefesto_dualsense4unix.core.external_leds as leds_mod

        tentativas: list[float] = []

        def _falha(hidraw, *, packet_num = 0):
            tentativas.append(1.0)
            return False

        monkeypatch.setattr(leds_mod, "enable_imu", _falha)
        enabler = ExternalImuEnabler()
        inventario = [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="usb")]

        enabler.tick(inventario, now=0.0)
        assert len(tentativas) == 1
        enabler.tick(inventario, now=1.0)
        assert len(tentativas) == 1
        enabler.tick(inventario, now=2.5)
        assert len(tentativas) == 2
        enabler.tick(inventario, now=100.0)
        assert len(tentativas) == 2

    def test_replug_reinicia_a_adocao(self, oui_nintendo_forjada, imu_escritas):
        enabler = ExternalImuEnabler()
        inventario = [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="usb")]
        enabler.tick(inventario, now=0.0)
        assert imu_escritas == [("/dev/hidraw5", 0)]

        enabler.tick([], now=10.0)
        enabler.tick(inventario, now=20.0)
        assert imu_escritas == [("/dev/hidraw5", 0), ("/dev/hidraw5", 0)]

    def test_telemetria_enviado_e_falhou(self, oui_nintendo_forjada, monkeypatch):
        eventos: list[tuple[str, dict[str, Any]]] = []

        class _SpyLogger:
            def info(self, evento, **kw):
                eventos.append(("info", evento, kw))

            def warning(self, evento, **kw):
                eventos.append(("warning", evento, kw))

            def debug(self, *_a, **_kw): ...

        monkeypatch.setattr(ei_mod, "logger", _SpyLogger())

        import hefesto_dualsense4unix.core.external_leds as leds_mod

        monkeypatch.setattr(leds_mod, "enable_imu", lambda hidraw, **k: True)
        ok_enabler = ExternalImuEnabler()
        ok_enabler.tick(
            [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="usb")], now=0.0
        )
        sucesso = [
            kw
            for nivel, ev, kw in eventos
            if nivel == "info" and ev == "external_imu_enable_enviado"
        ]
        assert sucesso == [
            {"uniq": "aabbcc009901", "bus": "usb", "tentativa": 1}
        ]

        eventos.clear()
        monkeypatch.setattr(leds_mod, "enable_imu", lambda hidraw, **k: False)
        falha_enabler = ExternalImuEnabler()
        falha_enabler.tick(
            [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="usb")], now=0.0
        )
        falha = [
            kw
            for nivel, ev, kw in eventos
            if nivel == "warning" and ev == "external_imu_enable_falhou"
        ]
        assert falha == [{"uniq": "aabbcc009901", "bus": "usb", "tentativa": 1}]

    def test_enable_imu_explode_nunca_propaga(self, oui_nintendo_forjada, monkeypatch):
        import hefesto_dualsense4unix.core.external_leds as leds_mod

        def _explode(hidraw, **k):
            raise OSError("EIO")

        monkeypatch.setattr(leds_mod, "enable_imu", _explode)
        enabler = ExternalImuEnabler()
        enabler.tick(
            [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="usb")], now=0.0
        )

    def test_tick_enumeracao_vazia_nao_levanta(self, oui_nintendo_forjada):
        ExternalImuEnabler().tick([], now=0.0)


@pytest.mark.usefixtures("_hermetico")
class TestExternalLedSyncChamaImuEnabler:
    def test_tick_do_led_sync_dispara_enable_imu(
        self,
        monkeypatch,
        oui_nintendo_forjada,
        imu_escritas,
        led_escritas,
    ):
        sync = _sync(
            monkeypatch,
            [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="usb")],
        )
        sync.tick(now=0.0)
        assert imu_escritas == [("/dev/hidraw5", 0)]
        assert led_escritas == [("/dev/hidraw5", 1)]

    def test_auto_player_colors_off_nao_bloqueia_o_enable_imu(
        self,
        monkeypatch,
        oui_nintendo_forjada,
        imu_escritas,
    ):
        sync = _sync(
            monkeypatch,
            [_imu_entry(MAC_NINTENDO_FAKE, "/dev/hidraw5", bus="usb")],
            auto_enabled=False,
        )
        sync.tick(now=0.0)
        assert imu_escritas == [("/dev/hidraw5", 0)]


MAC_1_V11 = "AA:BB:CC:00:00:01"


MAC_2_V11 = "AA:BB:CC:00:00:02"


UNIQ_1 = "aabbcc000001"


_BLOCO = bytes([0x21, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10])


_BLOCO_L_V11 = bytes([0x26, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0])


class _FakeNode:
    def __init__(self):
        self.rgb_calls: list[tuple[int, int, int]] = []
        self.player_calls: list[tuple[bool, ...]] = []
        self.invalidated = 0

    def set_rgb(self, r, g, b):
        self.rgb_calls.append((r, g, b))
        return True

    def set_players(self, bits: tuple[bool, ...]):
        self.player_calls.append(tuple(bits))
        return True

    def invalidate_cache(self):
        self.invalidated += 1


def _fake_handle() -> SimpleNamespace:
    return SimpleNamespace(
        triggerL=DSTrigger(),
        triggerR=DSTrigger(),
        light=DSLight(),
        audio=DSAudio(),
        _raw_trigger_left=None,
        _raw_trigger_right=None,
    )


def _ctl_com(handle, node: _FakeNode | None = None) -> bp.PyDualSenseController:
    ctl = bp.PyDualSenseController()
    ctl._handles = {MAC_1_V11: handle}
    if node is not None:
        ctl._sysfs = {MAC_1_V11: node}
    return ctl


class TestCamadaGameNoMerge:
    def test_game_vence_override_auto_e_default(self):
        ctl = _ctl_com(_fake_handle(), _FakeNode())
        ctl._desired_default.led = (9, 9, 9)
        ctl._desired_by_uniq[UNIQ_1] = bp._DesiredOutput(led=(7, 7, 7))
        ctl.set_auto_output_provider(
            lambda _uniq: bp._DesiredOutput(led=(0, 0, 153))
        )

        assert ctl.set_game_output_for(MAC_1_V11, led=(0, 255, 0)) is True

        assert ctl._merged_desired_for_key(MAC_1_V11).led == (0, 255, 0)

    def test_merge_por_campo_game_parcial_herda_o_resto(self):
        ctl = _ctl_com(_fake_handle(), _FakeNode())
        ctl._desired_default.led = (10, 20, 30)

        ctl.set_game_output_for(MAC_1_V11, player_leds=(True, False, False, False, True))

        merged = ctl._merged_desired_for_key(MAC_1_V11)
        assert merged.led == (10, 20, 30)
        assert merged.player_leds == (True, False, False, False, True)

    def test_escreve_no_hardware_pela_rota_sysfs(self):
        node = _FakeNode()
        ctl = _ctl_com(_fake_handle(), node)

        ctl.set_game_output_for(
            MAC_1_V11, led=(1, 2, 3), player_leds=(False, True, False, False, False)
        )

        assert node.rgb_calls == [(1, 2, 3)]
        assert node.player_calls == [(False, True, False, False, False)]

    def test_reassert_reafirm_a_cor_do_jogo_nao_a_paleta(self):
        node = _FakeNode()
        ctl = _ctl_com(_fake_handle(), node)
        ctl.set_auto_output_provider(
            lambda _uniq: bp._DesiredOutput(led=(0, 0, 153))
        )
        ctl.set_game_output_for(MAC_1_V11, led=(0, 255, 0))
        node.rgb_calls.clear()

        ctl.reassert_resolved_outputs()

        assert node.rgb_calls == [(0, 255, 0)]

    def test_sem_mac_devolve_false(self):
        ctl = bp.PyDualSenseController()
        assert ctl.set_game_output_for("/dev/hidraw3", led=(1, 1, 1)) is False

    def test_desconectado_fica_registrado_para_o_hotplug(self):
        ctl = bp.PyDualSenseController()

        assert ctl.set_game_output_for(MAC_1_V11, led=(4, 4, 4)) is True

        assert ctl._game_output_by_uniq[UNIQ_1].led == (4, 4, 4)


class TestGameTriggersCrus:
    def test_pendura_o_bloco_no_handle(self):
        handle = _fake_handle()
        ctl = _ctl_com(handle)

        assert ctl.set_game_trigger_for(MAC_1_V11, "right", _BLOCO) is True

        assert handle._raw_trigger_right == _BLOCO
        assert ctl._game_triggers_by_uniq[UNIQ_1] == {"right": _BLOCO}

    def test_bloco_de_tamanho_errado_e_recusado(self):
        handle = _fake_handle()
        ctl = _ctl_com(handle)

        assert ctl.set_game_trigger_for(MAC_1_V11, "right", b"\x21\x01") is False

        assert handle._raw_trigger_right is None
        assert ctl._game_triggers_by_uniq == {}

    def test_build_common_embute_o_bloco_verbatim(self):
        from pydualsense.enums import ConnectionType

        inst = bp._PinnedPyDualSense.__new__(bp._PinnedPyDualSense)
        inst.leftMotor = 0
        inst.rightMotor = 0
        inst.light = DSLight()
        inst.audio = DSAudio()
        inst.triggerL = DSTrigger()
        inst.triggerR = DSTrigger()
        inst.conType = ConnectionType.USB
        inst._suppress_leds = True
        inst._rumble_active = False
        inst._rumble_stop_pending = False
        inst._bt_seq = 0
        inst._raw_trigger_right = _BLOCO
        inst._raw_trigger_left = _BLOCO_L_V11

        report = inst.prepareReport()

        assert bytes(report[11:22]) == _BLOCO
        assert bytes(report[22:33]) == _BLOCO_L_V11

    def test_hotplug_rependura_o_trigger_do_jogo(self):
        ctl = bp.PyDualSenseController()
        ctl.set_game_trigger_for(MAC_1_V11, "right", _BLOCO)
        handle = _fake_handle()
        ctl._handles = {MAC_1_V11: handle}

        ctl._reapply_desired(MAC_1_V11, handle)

        assert handle._raw_trigger_right == _BLOCO


class TestFimDaSessao:
    def test_devolve_paleta_player_e_invalida_o_cache(self):
        node = _FakeNode()
        ctl = _ctl_com(_fake_handle(), node)
        ctl.set_auto_output_provider(
            lambda _uniq: bp._DesiredOutput(
                led=(0, 0, 153), player_leds=(True, False, False, False, False)
            )
        )
        ctl.set_game_output_for(
            MAC_1_V11, led=(0, 255, 0), player_leds=(False, False, True, False, False)
        )
        node.rgb_calls.clear()
        node.player_calls.clear()

        assert ctl.end_game_session_for(MAC_1_V11) is True

        assert node.invalidated == 1
        assert node.rgb_calls == [(0, 0, 153)]
        assert node.player_calls == [(True, False, False, False, False)]
        assert ctl._game_output_by_uniq == {}

    def test_trigger_volta_ao_perfil_quando_ha_perfil(self):
        handle = _fake_handle()
        ctl = _ctl_com(handle)
        ctl._desired_default.trigger_right = TriggerEffect(
            mode=2, forces=(15, 30, 0, 0, 0, 0, 0)
        )
        ctl.set_game_trigger_for(MAC_1_V11, "right", _BLOCO)

        ctl.end_game_session_for(MAC_1_V11)

        assert handle._raw_trigger_right is None
        assert handle.triggerR.mode == TriggerModes(2)
        assert handle.triggerR.forces[0] == 15
        assert ctl._game_triggers_by_uniq == {}

    def test_trigger_sem_perfil_volta_a_off(self):
        handle = _fake_handle()
        ctl = _ctl_com(handle)
        ctl.set_game_trigger_for(MAC_1_V11, "left", _BLOCO_L_V11)
        handle.triggerL.forces[0] = 99

        ctl.end_game_session_for(MAC_1_V11)

        assert handle._raw_trigger_left is None
        assert handle.triggerL.mode == TriggerModes.Off
        assert handle.triggerL.forces == [0] * 7

    def test_sem_posse_e_no_op(self):
        node = _FakeNode()
        ctl = _ctl_com(_fake_handle(), node)
        ctl.set_auto_output_provider(
            lambda _uniq: bp._DesiredOutput(led=(0, 0, 153))
        )

        assert ctl.end_game_session_for(MAC_1_V11) is True

        assert node.rgb_calls == []
        assert node.invalidated == 0

    def test_paleta_sem_opiniao_nao_escreve_cor(self):
        node = _FakeNode()
        ctl = _ctl_com(_fake_handle(), node)
        ctl.set_game_output_for(MAC_1_V11, led=(0, 255, 0))
        node.rgb_calls.clear()

        ctl.end_game_session_for(MAC_1_V11)

        assert node.rgb_calls == []
        assert node.invalidated == 1


class TestRetencaoNaoSobreviveAoClose:
    def test_close_purga_a_retencao_do_cliente(self):
        node = _FakeNode()
        ctl = _ctl_com(_fake_handle(), node)
        autoridade = {"valor": "daemon"}
        ctl.set_game_authority_provider(lambda: autoridade["valor"])

        assert ctl.set_game_output_for(MAC_1_V11, led=(9, 99, 9)) is True
        assert ctl._retained_game_outputs[UNIQ_1] == {"led": (9, 99, 9)}
        assert node.rgb_calls == []

        assert ctl.end_game_session_for(MAC_1_V11) is True
        assert ctl._retained_game_outputs == {}

        autoridade["valor"] = "game"
        node.rgb_calls.clear()
        ctl.replay_retained_game_outputs()

        assert node.rgb_calls == []

    def test_close_purga_a_retencao_mesmo_com_camada_game_presente(self):
        ctl = _ctl_com(_fake_handle(), _FakeNode())
        ctl._retained_game_outputs[UNIQ_1] = {"led": (9, 9, 9)}
        ctl.set_game_output_for(MAC_1_V11, led=(0, 255, 0))

        ctl.end_game_session_for(MAC_1_V11)

        assert ctl._retained_game_outputs == {}

    def test_desconectado_ainda_purga_a_retencao(self):
        ctl = bp.PyDualSenseController()
        ctl._retained_game_outputs[UNIQ_1] = {"player_leds": (True,) * 5}

        assert ctl.end_game_session_for(MAC_1_V11) is True

        assert ctl._retained_game_outputs == {}


class _FakeReplicaBackend:
    def __init__(self, primary = MAC_1_V11):
        self.primary_uniq: str | None = primary
        self.triggers: list[tuple[str, str, bytes]] = []
        self.outputs: list[tuple[str, Any, Any]] = []
        self.ends: list[str] = []

    def set_game_trigger_for(self, uniq, side, block):
        self.triggers.append((uniq, side, bytes(block)))
        return True

    def set_game_output_for(self, uniq, *, led = None, player_leds = None):
        self.outputs.append((uniq, led, player_leds))
        return True

    def end_game_session_for(self, uniq):
        self.ends.append(uniq)
        return True


def _daemon_v11(backend: Any | None = None):
    return SimpleNamespace(controller=backend if backend is not None else _FakeReplicaBackend())


class TestFiacaoP1:
    def test_sinks_do_p1_miram_o_primario_resolvido_na_hora(self):
        backend = _FakeReplicaBackend()
        sinks = gp_mod.make_primary_replica_sinks(_daemon_v11(backend))

        sinks["trigger_sink"]("right", _BLOCO)
        sinks["lightbar_sink"](1, 2, 3)
        sinks["player_led_sink"]((True, False, False, False, False))
        sinks["session_end_sink"]()

        assert backend.triggers == [(MAC_1_V11, "right", _BLOCO)]
        assert backend.outputs == [(MAC_1_V11, (1, 2, 3), None)]
        assert backend.ends == [MAC_1_V11]

    def test_hotplug_muda_o_alvo_do_p1(self):
        backend = _FakeReplicaBackend()
        daemon = _daemon_v11(backend)
        sinks = gp_mod.make_primary_replica_sinks(daemon)
        sinks["lightbar_sink"](1, 1, 1)
        backend.primary_uniq = MAC_2_V11

        sinks["lightbar_sink"](2, 2, 2)

        assert [o[0] for o in backend.outputs] == [MAC_1_V11, MAC_2_V11]

    def test_close_encerra_todo_replicado_apos_troca_de_primario(self):
        ctl = bp.PyDualSenseController()
        ctl._primary_key = MAC_1_V11
        sinks = gp_mod.make_primary_replica_sinks(_daemon_v11(ctl))

        sinks["lightbar_sink"](0, 255, 0)
        sinks["trigger_sink"]("right", _BLOCO)
        assert ctl._game_output_by_uniq[UNIQ_1].led == (0, 255, 0)
        assert ctl._game_triggers_by_uniq[UNIQ_1] == {"right": _BLOCO}

        ctl._primary_key = MAC_2_V11
        sinks["lightbar_sink"](255, 0, 0)

        sinks["session_end_sink"]()

        assert ctl._game_output_by_uniq == {}
        assert ctl._game_triggers_by_uniq == {}

        ctl._handles = {MAC_1_V11: _fake_handle()}
        assert ctl._merged_desired_for_key(MAC_1_V11).led is None

    def test_sem_primario_descarta_sem_broadcast(self):
        backend = _FakeReplicaBackend(primary=MAC_1_V11)
        backend.primary_uniq = None
        sinks = gp_mod.make_primary_replica_sinks(_daemon_v11(backend))

        sinks["lightbar_sink"](9, 9, 9)
        sinks["trigger_sink"]("left", _BLOCO_L_V11)
        sinks["session_end_sink"]()

        assert backend.outputs == []
        assert backend.triggers == []
        assert backend.ends == []

    def test_backend_sem_api_nao_explode(self):
        daemon = _daemon_v11(SimpleNamespace(primary_uniq=MAC_1_V11))
        sinks = gp_mod.make_primary_replica_sinks(daemon)

        sinks["trigger_sink"]("right", _BLOCO)
        sinks["lightbar_sink"](1, 2, 3)
        sinks["player_led_sink"]((True, True, True, True, True))
        sinks["session_end_sink"]()


class TestFiacaoCoop:
    def test_sinks_do_jogador_miram_o_mac_dele(self):
        backend = _FakeReplicaBackend()
        mgr = CoopManager(_daemon_v11(backend))
        sinks = mgr._make_player_replica_sinks(MAC_2_V11)

        sinks["trigger_sink"]("left", _BLOCO_L_V11)
        sinks["lightbar_sink"](4, 5, 6)
        sinks["player_led_sink"]((False, True, False, False, False))
        sinks["session_end_sink"]()

        assert backend.triggers == [(MAC_2_V11, "left", _BLOCO_L_V11)]
        assert backend.outputs == [(MAC_2_V11, (4, 5, 6), None)]
        assert backend.ends == [MAC_2_V11]

    def test_identidade_sem_mac_descarta_sem_broadcast(self):
        backend = _FakeReplicaBackend()
        mgr = CoopManager(_daemon_v11(backend))
        sinks = mgr._make_player_replica_sinks("path:/dev/input/event9")

        sinks["lightbar_sink"](1, 1, 1)
        sinks["session_end_sink"]()

        assert backend.outputs == []
        assert backend.ends == []


class TestContadoresPorVpadNoStateFull:

    def test_vpad_uhid_expoe_os_contadores(self):
        from hefesto_dualsense4unix.integrations.uhid_gamepad import UhidDualSense

        pad = UhidDualSense(player=3)
        assert pad.ff_play_count == 0
        assert pad.output_count == 0
        assert pad.trigger_replicas == 0
        assert pad.lightbar_replicas == 0
        assert pad.player_led_replicas == 0


UNIQ_BRANCO = "aabbcc000001"


UNIQ_ROXO = "aabbcc000002"


MAC_8BITDO = "aabbcc0000fe"


BOOT_V12 = "boot-teste-r15"


@pytest.fixture
def isolated_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from hefesto_dualsense4unix.utils import xdg_paths

    def fake_config_dir(ensure = False) -> Path:
        if ensure:
            tmp_path.mkdir(parents=True, exist_ok=True)
        return tmp_path

    monkeypatch.setattr(xdg_paths, "config_dir", fake_config_dir)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: BOOT_V12)
    monkeypatch.setattr(ei_mod, "_read_boot_id", lambda: BOOT_V12)
    return tmp_path


class _FakeDaemon:
    def __init__(self, ds, ext):
        self.display_authority = "daemon"
        self.identity_registry = ds
        self.external_registry = ext


def _server(tmp_path: Path, ds, ext) -> IpcServer:
    fc = FakeController(transport="usb")
    fc.connect()
    store = StateStore()
    store.update_controller_state(
        ControllerState(
            battery_pct=100, l2_raw=0, r2_raw=0, connected=True, transport="usb"
        )
    )
    return IpcServer(
        controller=fc,
        store=store,
        profile_manager=ProfileManager(controller=fc, store=store),
        socket_path=tmp_path / "r15.sock",
        daemon=_FakeDaemon(ds, ext),
    )


class TestRenumerarNaoPresoNaReservaOffline:
    @pytest.mark.asyncio
    async def test_conectados_descem_para_1_a_n_e_reserva_vai_para_o_fim(self, isolated_config):
        ds = ControllerIdentityRegistry()
        ds._ordem[UNIQ_BRANCO] = 2
        ds._ordem[UNIQ_ROXO] = 3
        ds.sync_connected({UNIQ_BRANCO, UNIQ_ROXO})

        ext = ExternalIdentityRegistry()
        ext._ordem[MAC_8BITDO] = 1
        ext.sync_connected([])

        server = _server(isolated_config, ds, ext)
        resultado = await server._handle_identity_renumber({})

        assert resultado["ok"] is True
        assert ds.snapshot() == {UNIQ_BRANCO: 1, UNIQ_ROXO: 2}
        assert ext.snapshot() == {MAC_8BITDO: 3}
        assert resultado["renumbered"] == {
            UNIQ_BRANCO: 1,
            UNIQ_ROXO: 2,
            MAC_8BITDO: 3,
        }

    @pytest.mark.asyncio
    async def test_ja_compacto_responde_vazio(self, isolated_config):
        ds = ControllerIdentityRegistry()
        ds.slot_for(UNIQ_BRANCO)
        ds.slot_for(UNIQ_ROXO)
        ds.sync_connected({UNIQ_BRANCO, UNIQ_ROXO})

        server = _server(isolated_config, ds, ExternalIdentityRegistry())
        resultado = await server._handle_identity_renumber({})
        assert resultado == {"ok": True, "renumbered": {}}

    @pytest.mark.asyncio
    async def test_registro_sem_snapshot_connected_degrada(self, isolated_config):

        class _RegistroAntigo:
            def __init__(self):
                self.mapa = {MAC_8BITDO: 4}

            def snapshot(self) -> dict[str, int]:
                return dict(self.mapa)

            def compact(self, mapping: dict[str, int]):
                self.mapa.update(mapping)

        antigo = _RegistroAntigo()
        server = _server(isolated_config, None, antigo)
        resultado = await server._handle_identity_renumber({})
        assert resultado == {"ok": True, "renumbered": {MAC_8BITDO: 1}}
        assert antigo.mapa == {MAC_8BITDO: 1}


class TestSnapshotConnected:
    def test_dualsense_e_externos_expoem_os_conectados(self, isolated_config):
        ds = ControllerIdentityRegistry()
        ds.slot_for(UNIQ_BRANCO)
        ds.slot_for(UNIQ_ROXO)
        ds.sync_connected({UNIQ_BRANCO})
        assert ds.snapshot_connected() == {UNIQ_BRANCO}
        assert set(ds.snapshot()) == {UNIQ_BRANCO, UNIQ_ROXO}

        ext = ExternalIdentityRegistry()
        ext.slot_for(MAC_8BITDO, reserve=2)
        ext.sync_connected([MAC_8BITDO])
        assert ext.snapshot_connected() == {MAC_8BITDO}
        ext.sync_connected([])
        assert ext.snapshot_connected() == set()
        assert ext.snapshot() == {MAC_8BITDO: 3}


class TestNumeracaoGlobalComAutoDesligado:
    def test_dualsense_ganha_slot_com_a_cor_desligada(self, isolated_config):
        ds = ControllerIdentityRegistry()
        ds.configure(enabled=False)
        provider = id_mod.make_auto_output_provider(ds)
        ext = ExternalIdentityRegistry()
        ds.set_external_reserve_provider(lambda: set(ext.snapshot().values()))

        provider(UNIQ_BRANCO)
        provider(UNIQ_ROXO)
        piso = max(ds.snapshot().values())
        assert piso == 2
        assert ext.slot_for(MAC_8BITDO, reserve=piso) == 3


MACS_V13 = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")


MASCARAS_V13 = ("dualsense", "xbox", "nintendo")


SONY_VENDOR = 0x054C


_EcV13 = _EC


TECLAS_DO_XBOX = frozenset({
    _EcV13.BTN_A, _EcV13.BTN_B, _EcV13.BTN_X, _EcV13.BTN_Y, _EcV13.BTN_TL, _EcV13.BTN_TR,
    _EcV13.BTN_SELECT, _EcV13.BTN_START, _EcV13.BTN_MODE, _EcV13.BTN_THUMBL, _EcV13.BTN_THUMBR,
})


EIXOS_DO_XBOX = frozenset({
    _EcV13.ABS_X, _EcV13.ABS_Y, _EcV13.ABS_Z, _EcV13.ABS_RX, _EcV13.ABS_RY, _EcV13.ABS_RZ,
    _EcV13.ABS_HAT0X, _EcV13.ABS_HAT0Y,
})


class _NoGravadoV13:
    criados: ClassVar[list[_NoGravadoV13]] = []

    def __init__(self, events: dict[int, list[Any]], **kwargs):
        self.events = events
        self.kwargs = kwargs
        self.fd = -1
        self.escritas: list[tuple[int, int, int]] = []
        type(self).criados.append(self)

    @property
    def teclas(self) -> frozenset[int]:
        return frozenset(self.events.get(_EcV13.EV_KEY, ()))

    @property
    def eixos(self) -> frozenset[int]:
        return frozenset(codigo for codigo, _info in self.events.get(_EcV13.EV_ABS, ()))

    @property
    def vidpid(self) -> tuple[int, int]:
        return int(self.kwargs["vendor"]), int(self.kwargs["product"])

    def write(self, etype, code, value):
        self.escritas.append((etype, code, value))

    def syn(self):
        return

    def close(self):
        return

    def read_one(self):
        return None


@pytest.fixture
def _hermetico_v13(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from hefesto_dualsense4unix.utils import xdg_paths

    alvo = tmp_path / "config"

    def _config_dir(ensure = False) -> Path:
        if ensure:
            alvo.mkdir(parents=True, exist_ok=True)
        return alvo

    monkeypatch.setattr(xdg_paths, "config_dir", _config_dir)
    monkeypatch.setattr(session_mod, "config_dir", _config_dir)


@pytest.fixture
def _evdev_que_grava_v13(monkeypatch: pytest.MonkeyPatch):
    _NoGravadoV13.criados = []
    mod = types.ModuleType("evdev")
    mod.UInput = _NoGravadoV13  # type: ignore[attr-defined]
    mod.AbsInfo = _AbsInfo  # type: ignore[attr-defined]
    mod.ecodes = _EcV13  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "evdev", mod)
    monkeypatch.setattr(uhid_gamepad, "uhid_available", lambda: False)


def _no_de(pad) -> _NoGravadoV13:
    no = pad._device
    assert isinstance(no, _NoGravadoV13)
    return no


def _pad_v13(mascara: str | None, caminho: str | None, **kw):
    pad = make_virtual_pad(mascara, caminho=caminho, **kw)
    assert pad is not None
    return pad


@pytest.mark.usefixtures("_hermetico_v13")
@pytest.mark.usefixtures("_evdev_que_grava_v13")
class TestNoModoXboxOAparelhoEOXbox360:
    @pytest.mark.parametrize("jogador", [1, 2, 3, 4])
    @pytest.mark.parametrize("mascara", MASCARAS_V13)
    def test_toda_mascara_nasce_xbox_360(self, mascara, jogador):
        pad = _pad_v13(mascara, CAMINHO_XBOX, player=jogador)
        try:
            no = _no_de(pad)
            assert no.vidpid == (XBOX360_VENDOR, XBOX360_PRODUCT), (
                f"P{jogador} com a máscara {mascara} no modo Xbox registrou "
                f"{no.vidpid[0]:04x}:{no.vidpid[1]:04x} no uinput, sem hidraw: "
                "é o pad que o FICTICIO03 e o Future Knight não usaram"
            )
            assert no.kwargs["name"] == XBOX360_NAME
            assert (no.teclas, no.eixos) == (TECLAS_DO_XBOX, EIXOS_DO_XBOX)
            assert pad.flavor == mascara
            assert pad.mascara_no_jogo == "xbox"
            assert pad.caminho == CAMINHO_XBOX
            assert motivo_da_degradacao(pad) is None
        finally:
            pad.stop()

    @pytest.mark.parametrize("mascara", MASCARAS_V13)
    def test_o_modo_unico_dos_quatro_nao_escapa_do_caminho(self, mascara):
        for jogador, mac in enumerate(MACS_V13, start=1):
            pad = _pad_v13(mascara, CAMINHO_XBOX, identity=mac, player=jogador)
            try:
                assert _no_de(pad).vidpid == (XBOX360_VENDOR, XBOX360_PRODUCT)
                assert pad.flavor == mascara
            finally:
                pad.stop()


@pytest.mark.usefixtures("_hermetico_v13")
@pytest.mark.usefixtures("_evdev_que_grava_v13")
class TestForaDoModoXboxNadaMuda:
    @pytest.mark.parametrize("caminho", [None, CAMINHO_DUALSENSE])
    @pytest.mark.parametrize(
        ("mascara", "vendor", "no_jogo"),
        [("dualsense", XBOX360_VENDOR, "xbox"), ("xbox", XBOX360_VENDOR, "xbox"),
         ("nintendo", NINTENDO_VENDOR, "nintendo")],
    )
    def test_a_mascara_e_o_aparelho(self, caminho, mascara, vendor, no_jogo):
        pad = _pad_v13(mascara, caminho)
        try:
            assert _no_de(pad).vidpid[0] == vendor
            assert pad.mascara_no_jogo == no_jogo
        finally:
            pad.stop()

    def test_a_regra_tem_um_dono_e_so_o_modo_escolhido_veste(self):
        assert mascara_no_jogo(CAMINHO_XBOX, "dualsense") == "xbox"
        assert mascara_no_jogo(CAMINHO_XBOX, "nintendo") == "xbox"
        assert mascara_no_jogo(" XBOX ", "nintendo") == "xbox"
        for caminho in (None, "", "qualquer", CAMINHO_DUALSENSE):
            for mascara in MASCARAS_V13:
                assert mascara_no_jogo(caminho, mascara) == mascara


@pytest.mark.usefixtures("_hermetico_v13")
@pytest.mark.usefixtures("_evdev_que_grava_v13")
def test_a_combinacao_invisivel_nao_nasce_em_par_nenhum():
    invisiveis = []
    for caminho in (None, CAMINHO_DUALSENSE, CAMINHO_XBOX):
        for mascara in MASCARAS_V13:
            pad = _pad_v13(mascara, caminho)
            try:
                vendor = _no_de(pad).vidpid[0]
                if caminho == CAMINHO_XBOX and vendor in (SONY_VENDOR, NINTENDO_VENDOR):
                    invisiveis.append((caminho, mascara, hex(vendor)))
            finally:
                pad.stop()
    assert invisiveis == []


@pytest.mark.usefixtures("_hermetico_v13")
@pytest.mark.usefixtures("_evdev_que_grava_v13")
class TestOPadVestidoFalaXbox:
    @pytest.mark.parametrize(
        ("botao", "tecla"),
        [("cross", _EcV13.BTN_A), ("circle", _EcV13.BTN_B), ("square", _EcV13.BTN_X),
         ("triangle", _EcV13.BTN_Y)],
    )
    def test_os_botoes_saem_na_tabela_do_xbox(self, botao, tecla):
        pad = _pad_v13("nintendo", CAMINHO_XBOX)
        try:
            no = _no_de(pad)
            pad.forward_buttons(frozenset({botao}))
            apertos = [code for tipo, code, valor in no.escritas if tipo == _EcV13.EV_KEY and valor]
            assert apertos == [tecla], f"{botao} saiu como {[hex(c) for c in apertos]}"
            assert tecla in no.teclas
        finally:
            pad.stop()

    def test_o_gatilho_continua_analogico(self):
        pad = _pad_v13("nintendo", CAMINHO_XBOX)
        try:
            no = _no_de(pad)
            pad.forward_analog(lx=128, ly=128, rx=128, ry=128, l2=200, r2=0)
            assert (_EcV13.EV_ABS, _EcV13.ABS_Z, 200) in no.escritas
            assert not any(code in (_EcV13.BTN_TL2, _EcV13.BTN_TR2) for _t, code, _v in no.escritas)
        finally:
            pad.stop()

    def test_a_vibracao_do_jogo_tem_por_onde_chegar(self):
        def _sink(_fraco, _forte):
            return

        pad = _pad_v13("dualsense", CAMINHO_XBOX, rumble_sink=_sink)
        try:
            assert _EcV13.FF_RUMBLE in _no_de(pad).events.get(_EcV13.EV_FF, ())
            assert pad.rumble_sink is _sink and pad.ff_supported
        finally:
            pad.stop()

    def test_vestir_depois_de_nascer_recusa(self):
        pad = UinputGamepad.for_flavor("dualsense")
        assert pad.start()
        try:
            with pytest.raises(RuntimeError):
                pad.vestir("xbox")
        finally:
            pad.stop()


def _daemon_do_p1(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.launch_env.materialize_launch_env", lambda _d: None
    )
    monkeypatch.setattr(gp, "_set_controller_grab", lambda *_a: None)
    d = Daemon(
        controller=FakeControllerV13(transport="usb"),
        config=DaemonConfig(ipc_enabled=False, udp_enabled=False),
    )
    d.controller.primary_uniq = MACS_V13[0]
    d._coop_manager = SimpleNamespace(
        sync=lambda **_k: None,
        disable=lambda: None,
        player_count=lambda: 1,
        algum_boneco_ficou_para_tras=lambda: False,
    )
    d._game_signal = SimpleNamespace(authority="daemon")
    return d


@pytest.mark.usefixtures("_hermetico_v13")
@pytest.mark.usefixtures("_evdev_que_grava_v13")
class TestNenhumJuizRecriaEmLaco:
    @pytest.mark.parametrize("cartao", ["dualsense", "nintendo"])
    def test_o_p1_do_modo_xbox_fica_de_pe(self, cartao, monkeypatch):
        d = _daemon_do_p1(monkeypatch)
        gp.start_gamepad_emulation_desfecho(d, cartao, origin="profile", caminho="xbox")
        pad = d._gamepad_device
        assert _no_de(pad).vidpid == (XBOX360_VENDOR, XBOX360_PRODUCT)
        try:
            for _ in range(10):
                assert gp.reconciliar_as_mascaras(d) is None
            assert (
                gp.start_gamepad_emulation_desfecho(
                    d, cartao, origin="profile", caminho="xbox"
                )
                == gp.EMU_JA_ESTAVA
            )
            assert d._gamepad_device is pad
            assert len(_NoGravadoV13.criados) == 1
        finally:
            gp.stop_gamepad_emulation(d, persist=False)

    @pytest.mark.parametrize("mascara", MASCARAS_V13)
    def test_os_jogadores_2_a_4_do_modo_xbox_ficam_de_pe(self, mascara, monkeypatch):
        monkeypatch.setattr(
            "hefesto_dualsense4unix.daemon.launch_env.materialize_launch_env", lambda _d: None
        )
        daemon = SimpleNamespace(
            config=SimpleNamespace(
                coop_enabled=True,
                gamepad_flavor=mascara,
                gamepad_caminho=CAMINHO_XBOX,
                gamepad_emulation_enabled=True,
            ),
            is_native_mode=lambda: False,
            _gamepad_device=None,
            controller=SimpleNamespace(hidraw_path=lambda uniq=None: None),
            bus=SimpleNamespace(publish=lambda _t, _d: None),
        )
        manager = CoopManager(daemon)
        daemon._coop_manager = manager
        for numero, mac in enumerate(MACS_V13[1:], start=2):
            leitor = SimpleNamespace(
                grab_state="held", set_grab=lambda g: True, stop=lambda: None,
                snapshot=lambda: None,
            )
            jogador = _SecondaryPlayer(
                identity=mac, evdev_path=f"/dev/input/event{numero}", reader=leitor,
                player_index=numero,
            )
            manager._players[mac] = jogador
            manager._promote_player(jogador)
        try:
            for mac in MACS_V13[1:]:
                vpad = manager._players[mac].vpad
                assert vpad is not None
                assert _no_de(vpad).vidpid == (XBOX360_VENDOR, XBOX360_PRODUCT)
            assert manager.algum_boneco_ficou_para_tras() is False
        finally:
            for mac in MACS_V13[1:]:
                vpad = manager._players[mac].vpad
                if vpad is not None:
                    vpad.stop()

    def test_voltar_ao_modo_dualsense_recria_o_cartao_dualsense(self):
        pad = _pad_v13("dualsense", CAMINHO_XBOX, identity=MACS_V13[0])
        try:
            assert not vpad_ficou_para_tras(
                pad.flavor, MACS_V13[0], "dualsense", vpad=pad, caminho=CAMINHO_XBOX
            )
            assert vpad_ficou_para_tras(
                pad.flavor, MACS_V13[0], "dualsense", vpad=pad, caminho=CAMINHO_DUALSENSE
            )
        finally:
            pad.stop()


def _vidpid_do_p1(d) -> tuple[int, int]:
    return _no_de(d._gamepad_device).vidpid


@pytest.mark.usefixtures("_hermetico_v13")
@pytest.mark.usefixtures("_evdev_que_grava_v13")
class TestATrocaDeModoComOPadDePe:
    def test_o_cartao_dualsense_vai_ao_xbox_360_e_volta(self, monkeypatch):
        monkeypatch.setattr(uhid_gamepad, "uhid_available", lambda: True)
        for nome, feito in (("start", lambda self: True), ("stop", lambda self: None),
                            ("wait_for_bind", lambda self, timeout_s=2.0: True)):
            monkeypatch.setattr(uhid_gamepad.UhidDualSense, nome, feito)
        monkeypatch.setattr(gp, "controller_allows_uhid", lambda _d: True)
        d = _daemon_do_p1(monkeypatch)
        try:
            gp.start_gamepad_emulation_desfecho(
                d, "dualsense", origin="profile", caminho=CAMINHO_DUALSENSE
            )
            assert d._gamepad_device.backend == "uhid"
            assert (
                gp.start_gamepad_emulation_desfecho(
                    d, "dualsense", origin="profile", caminho=CAMINHO_XBOX
                )
                == gp.EMU_APLICADO
            )
            assert _vidpid_do_p1(d) == (XBOX360_VENDOR, XBOX360_PRODUCT)
            gp.start_gamepad_emulation_desfecho(
                d, "dualsense", origin="profile", caminho=CAMINHO_DUALSENSE
            )
            assert d._gamepad_device.backend == "uhid"
        finally:
            gp.stop_gamepad_emulation(d, persist=False)

    def test_o_cartao_nintendo_vira_xbox_360_quando_o_modo_muda(self, monkeypatch):
        d = _daemon_do_p1(monkeypatch)
        try:
            gp.start_gamepad_emulation_desfecho(
                d, "nintendo", origin="profile", caminho=CAMINHO_DUALSENSE
            )
            assert _vidpid_do_p1(d)[0] == NINTENDO_VENDOR
            gp.start_gamepad_emulation_desfecho(
                d, "nintendo", origin="profile", caminho=CAMINHO_XBOX
            )
            gp.reconciliar_as_mascaras(d)
            assert _vidpid_do_p1(d) == (XBOX360_VENDOR, XBOX360_PRODUCT)
            vestido = d._gamepad_device
            criados = len(_NoGravadoV13.criados)
            for _ in range(10):
                assert gp.reconciliar_as_mascaras(d) is None
            assert (
                gp.start_gamepad_emulation_desfecho(
                    d, "nintendo", origin="profile", caminho=CAMINHO_XBOX
                )
                == gp.EMU_JA_ESTAVA
            )
            assert d._gamepad_device is vestido
            assert len(_NoGravadoV13.criados) == criados
        finally:
            gp.stop_gamepad_emulation(d, persist=False)

    def test_o_pro_sem_modo_escolhido_fica_pro_e_nao_entra_em_laco(self, monkeypatch):
        d = _daemon_do_p1(monkeypatch)
        try:
            gp.start_gamepad_emulation_desfecho(d, "nintendo", origin="profile", caminho=None)
            assert _vidpid_do_p1(d)[0] == NINTENDO_VENDOR
            pad = d._gamepad_device
            for _ in range(10):
                assert gp.reconciliar_as_mascaras(d) is None
            assert (
                gp.start_gamepad_emulation_desfecho(d, "nintendo", origin="profile", caminho=None)
                == gp.EMU_JA_ESTAVA
            )
            assert d._gamepad_device is pad
            assert len(_NoGravadoV13.criados) == 1
        finally:
            gp.stop_gamepad_emulation(d, persist=False)

    def test_o_juiz_do_coop_ve_o_pro_ficar_para_tras(self):
        pad = _pad_v13("nintendo", CAMINHO_DUALSENSE, identity=MACS_V13[1], player=2)
        try:
            assert _no_de(pad).vidpid[0] == NINTENDO_VENDOR
            assert vpad_ficou_para_tras(
                pad.flavor, MACS_V13[1], "nintendo", vpad=pad, caminho=CAMINHO_XBOX
            )
        finally:
            pad.stop()


@pytest.mark.usefixtures("_hermetico_v13")
@pytest.mark.usefixtures("_evdev_que_grava_v13")
def test_a_mira_virtual_chega_ao_xbox_360(monkeypatch):
    from hefesto_dualsense4unix.core import roteador_de_movimento as rot
    from hefesto_dualsense4unix.core.virtual_motion import REGISTRO
    from tests.unit.apoio_o_movimento_vale_em_qualquer_mascara import (
        _arranjo,
        _daemon_do_tamanho_do_real,
        _Hub,
    )

    pad = _pad_v13("dualsense", CAMINHO_XBOX, identity=MACS_V13[0])
    no = _no_de(pad)
    try:
        monkeypatch.setattr(gp, "_reconciliar_launch", lambda _d: None)
        monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda _d: None)
        monkeypatch.setattr(gp, "primary_identity", lambda _d: MACS_V13[0])
        monkeypatch.setattr(REGISTRO, "estado", lambda _u: SimpleNamespace(giroscopio=True))
        store = SimpleNamespace(udp_trigger_thresholds=(0, 0))
        rot.definir_ativo(store, _arranjo(sensibilidade_h=10))
        daemon = _daemon_do_tamanho_do_real(
            _Hub(velocidade=(0.0, 120.0, 0.0)), store=store, _gamepad_device=pad,
            _mouse_device=None,
        )
        estado = SimpleNamespace(raw_lx=128, raw_ly=128, raw_rx=128, raw_ry=128,
                                 l2_raw=0, r2_raw=0)
        gp.dispatch_gamepad(daemon, estado, frozenset())
        rx = [valor for tipo, code, valor in no.escritas
              if tipo == _EcV13.EV_ABS and code == _EcV13.ABS_RX]
        assert no.vidpid == (XBOX360_VENDOR, XBOX360_PRODUCT)
        assert rx and rx[-1] != 128
    finally:
        pad.stop()


_P1_V14, _P2_V14, _P4_V14 = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:04"


def _ponte_que_anota(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, Any]]:
    from hefesto_dualsense4unix.app import ipc_bridge

    pedidos: list[tuple[str, Any]] = []

    def _safe_call(method, params = None) -> tuple[bool, Any]:
        pedidos.append((method, params))
        return True, {"status": "ok"}

    monkeypatch.setattr(ipc_bridge, "_safe_call", _safe_call)
    return pedidos


def test_a_ponte_leva_o_toque(monkeypatch):
    from hefesto_dualsense4unix.app import ipc_bridge

    pedidos = _ponte_que_anota(monkeypatch)
    ipc_bridge.mira_set_detalhado(toque="zonas", uniq=_P2_V14)
    ipc_bridge.mira_set_detalhado(toque="nenhum", uniq=_P2_V14)
    assert pedidos == [
        ("mira.set", {"toque": "zonas", "uniq": _P2_V14}),
        ("mira.set", {"toque": "nenhum", "uniq": _P2_V14}),
    ]


def test_os_chamadores_de_hoje_mandam_o_mesmo_corpo(monkeypatch):
    from hefesto_dualsense4unix.app import ipc_bridge

    pedidos = _ponte_que_anota(monkeypatch)
    ipc_bridge.mira_set_detalhado(ligada=True, uniq=_P1_V14)
    ipc_bridge.mira_set_detalhado(sensibilidade_h=9, uniq=_P1_V14)
    assert ipc_bridge.mira_set_detalhado(uniq=_P1_V14) is None
    assert pedidos == [
        ("mira.set", {"ligada": True, "uniq": _P1_V14}),
        ("mira.set", {"sensibilidade_h": 9, "uniq": _P1_V14}),
    ]
    padrao = inspect.signature(ipc_bridge.mira_set_detalhado).parameters
    assert "inclinacao" not in padrao
    assert padrao["toque"].default is None


BURACO = SimpleNamespace(type=ecodes.EV_SYN, code=ecodes.SYN_DROPPED, value=0)


FIM_DO_QUADRO = SimpleNamespace(type=ecodes.EV_SYN, code=ecodes.SYN_REPORT, value=0)


class _NoQueGuarda(_No):

    def __init__(self, cruz):
        super().__init__()
        self.cruz = cruz
        self.cruzes: list[int] = []
        self.gatilhos: list[int] = []

    def write(self, tipo, codigo, valor):
        if tipo == ecodes.EV_KEY and codigo == self.cruz:
            self.cruzes.append(valor)
        elif tipo == ecodes.EV_ABS and codigo == ecodes.ABS_Z and valor != self.l2:
            self.gatilhos.append(valor)
        super().write(tipo, codigo, valor)


class _AcionadorDoKernel(_Acionador):

    def __init__(self):
        super().__init__()
        self.ativas: list[int] = []

    def active_keys(self) -> list[int]:
        return list(self.ativas)

    def chegar(self, *eventos):
        for ev in eventos:
            self.fila.append(ev)
            os.write(self._escreve, b"!")


def _guardar(pad) -> _NoQueGuarda:
    no = _NoQueGuarda(cast(int, getattr(ecodes, _botao_do_pad(pad, "cross"))))
    pad._device = no
    return no


@pytest.fixture
def mesa_de(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    criadas: list[_MesaV4] = []

    def montar(mascara, jogador) -> tuple[_MesaV4, list[_NoQueGuarda]]:
        mesa = _MesaV4(monkeypatch, tmp_path / f"m{len(criadas)}", mascara, UNIQS_V4[jogador])
        aparelho = _AcionadorDoKernel()
        mesa.acionador = aparelho
        criadas.append(mesa)
        return mesa, [_guardar(pad) for pad in mesa.pads]

    yield montar
    for a_mesa in criadas:
        a_mesa.ponte.parar()


@pytest.fixture
def despertador():
    acordou = threading.Event()
    evdev_reader.definir_o_despertador(acordou.set)
    yield acordou
    evdev_reader.definir_o_despertador(None)


def _tocar(mesa: _MesaV4, codigo, vezes = 1):
    for _ in range(vezes):
        mesa.acionador.apertar(codigo)
        mesa.acionador.apertar(codigo, 0)


@pytest.mark.parametrize("mascara", MASCARAS)
@pytest.mark.parametrize("jogador", range(4))
def test_o_toque_na_mesma_leitura_da_um_quadro_com_o_botao_e_o_seguinte_sem(
    mesa_de, mascara, jogador,
):
    mesa, nos = mesa_de(mascara, jogador)
    mesa.tique()
    _tocar(mesa, TECLA_1)
    mesa.tique()
    assert [no.cruzes for no in nos] == [[1] if n == jogador else [] for n in range(4)]
    mesa.tique()
    assert [no.cruzes for no in nos] == [[1, 0] if n == jogador else [] for n in range(4)]
    assert mesa.com_a_cruz() == [False] * 4


@pytest.mark.parametrize("mascara", MASCARAS)
@pytest.mark.parametrize("jogador", range(4))
def test_o_toque_no_pedal_do_l2_da_o_gatilho_cheio_num_quadro_so(mesa_de, mascara, jogador):
    mesa, nos = mesa_de(mascara, jogador)
    mesa.tique()
    nos[jogador].gatilhos.clear()
    _tocar(mesa, PEDAL)
    mesa.tique()
    assert [no.l2 for no in nos] == [255 if n == jogador else 0 for n in range(4)]
    mesa.tique()
    assert [no.l2 for no in nos] == [0] * 4
    assert nos[jogador].gatilhos == [255, 0]


@pytest.mark.parametrize("jogador", range(4))
def test_o_aperto_acorda_a_entrega_sem_esperar_a_volta_do_laco(mesa_de, despertador, jogador):
    mesa, _nos = mesa_de("dualsense", jogador)
    mesa.tique()
    despertador.clear()
    mesa.acionador.apertar(TECLA_1)
    assert despertador.wait(2.0)
    assert mesa.ponte.apertados(UNIQS_V4[jogador]) == frozenset({"cross"})


def test_o_toque_entregue_pede_o_quadro_que_o_solta(mesa_de, despertador):
    mesa, nos = mesa_de("xbox", 1)
    mesa.tique()
    _tocar(mesa, TECLA_1)
    mesa.ponte._fio.parar()  # type: ignore[union-attr]
    mesa.ponte._fio = None
    despertador.clear()
    mesa.tique()
    assert nos[1].cruzes == [1]
    assert despertador.is_set()


@pytest.mark.parametrize("jogador", range(4))
def test_dois_toques_na_mesma_leitura_viram_um_quadro(mesa_de, jogador):
    mesa, nos = mesa_de("dualsense", jogador)
    mesa.tique()
    _tocar(mesa, TECLA_1, vezes=2)
    mesa.tique()
    mesa.tique()
    assert nos[jogador].cruzes == [1, 0]


def test_o_toque_de_antes_do_pad_nascer_nao_chega(mesa_de):
    mesa, nos = mesa_de("dualsense", 0)
    pad = mesa.daemon._gamepad_device
    mesa.daemon._gamepad_device = None
    mesa.tique()
    _tocar(mesa, TECLA_1)
    mesa.tique()
    mesa.daemon._gamepad_device = pad
    mesa.tique()
    assert nos[0].cruzes == []


@pytest.mark.parametrize("jogador", (1, 2, 3))
def test_o_toque_do_pad_que_saiu_nao_vai_ao_pad_novo(mesa_de, jogador):
    mesa, _nos = mesa_de("xbox", jogador)
    mesa.tique()
    _tocar(mesa, TECLA_1)
    novo, _no = _pad_v4("xbox")
    guardado = _guardar(novo)
    mesa.coop._players[UNIQS_V4[jogador]].vpad = novo
    mesa.tique()
    assert guardado.cruzes == []


@pytest.mark.parametrize("jogador", range(4))
def test_o_toque_no_assentamento_nao_chega(mesa_de, jogador):
    mesa, nos = mesa_de("dualsense", jogador)
    mesa.tique()
    _tocar(mesa, TECLA_1)
    mesa.daemon._input_ready_at = 1.0
    mesa.tique()
    assert nos[jogador].cruzes == []
    mesa.acionador.apertar(TECLA_1)
    mesa.tique()
    assert nos[jogador].cruzes == [1]


@pytest.mark.parametrize("jogador", range(4))
def test_o_buraco_rele_o_kernel_e_nao_inventa_aperto(mesa_de, jogador):
    mesa, nos = mesa_de("dualsense", jogador)
    aparelho = cast(_AcionadorDoKernel, mesa.acionador)
    mesa.tique()
    aparelho.chegar(BURACO, SimpleNamespace(type=ecodes.EV_KEY, code=TECLA_1, value=1),
                    FIM_DO_QUADRO)
    mesa.tique()
    mesa.tique()
    assert nos[jogador].cruzes == []
    aparelho.ativas = [TECLA_1]
    aparelho.chegar(BURACO, FIM_DO_QUADRO)
    mesa.tique()
    assert nos[jogador].cruzes == [1]


KEYS = (
    "AA:BB:CC:00:00:01",
    "AA:BB:CC:00:00:02",
    "AA:BB:CC:00:00:03",
    "AA:BB:CC:00:00:04",
)


TRANSPORTE = ("USB", "USB", "BT", "BT")


UNIQS_V16 = tuple(k.replace(":", "").lower() for k in KEYS)


P1_V16, P2_V16, P3, P4 = UNIQS_V16


EXTERNO = "aabbcc0000fe"


BOOT_V16 = "boot-teste-o-assento-guardado"


VINTE_SEGUNDOS = 20.0


class RelogioV16:
    def __init__(self):
        self.agora = 1000.0

    def __call__(self):
        return self.agora

    def avancar(self, segundos):
        self.agora += segundos

    def passar_o_prazo(self):
        self.avancar(prazo_do_lugar_guardado() + 1.0)


@pytest.fixture
def config_isolado_v16(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from hefesto_dualsense4unix.utils import xdg_paths

    def fake_config_dir(ensure = False) -> Path:
        if ensure:
            tmp_path.mkdir(parents=True, exist_ok=True)
        return tmp_path

    monkeypatch.setattr(xdg_paths, "config_dir", fake_config_dir)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: BOOT_V16)
    monkeypatch.setattr(ei_mod, "_read_boot_id", lambda: BOOT_V16)
    return tmp_path


class MesaV16:
    def __init__(self, transportes: tuple[str, ...] = TRANSPORTE):
        self.transportes = transportes
        self.relogio = RelogioV16()
        self.reg = ControllerIdentityRegistry(clock=self.relogio)
        self.backend = PyDualSenseController(evdev_reader=_null_evdev())
        self.handles = {
            key: _FakeHandle(transport_name=nome)
            for key, nome in zip(KEYS, transportes, strict=True)
        }
        self.backend._handles = {}  # type: ignore[assignment]
        self.backend.set_auto_output_provider(make_auto_output_provider(self.reg))
        for key in KEYS:
            self.backend._handles[key] = self.handles[key]  # type: ignore[index]
            self.tique()
            self.relogio.avancar(id_mod.JANELA_DE_ONDA_SEC * 2)
        self.backend._primary_key = KEYS[0]
        self.reg.liberar_as_lampadas()

    def tique(self):
        self.reg.sync_connected(
            [
                str(info["uniq"])
                for info in self.backend.describe_controllers()
                if info.get("connected") and isinstance(info.get("uniq"), str)
            ]
        )

    def sai(self, indice):
        key = KEYS[indice]
        if self.transportes[indice] == "USB":
            del self.backend._handles[key]  # type: ignore[attr-defined]
        else:
            self.handles[key].connected = False
        self.tique()

    def volta(self, indice):
        key = KEYS[indice]
        self.handles[key].connected = True
        self.backend._handles[key] = self.handles[key]  # type: ignore[index]
        self.tique()

    def tela(self) -> dict[str, int]:
        return self.reg.numeros_da_mesa()

    def player_slot(self, uniq) -> int | None:
        handlers = IpcHandlersMixin.__new__(IpcHandlersMixin)
        handlers.daemon = SimpleNamespace(identity_registry=self.reg)  # type: ignore[attr-defined]
        return handlers._player_slot_for(uniq)

    def volta_antes_do_tique(self, indice):
        key = KEYS[indice]
        self.handles[key].connected = True
        self.backend._handles[key] = self.handles[key]  # type: ignore[index]

    def cartas(self, leitura) -> dict[str, int]:
        handlers = IpcHandlersMixin.__new__(IpcHandlersMixin)
        handlers.daemon = SimpleNamespace(identity_registry=self.reg)  # type: ignore[attr-defined]
        handlers.controller = self.backend  # type: ignore[attr-defined]
        entradas = [
            e for e in self.backend.describe_controllers()
            if e.get("connected") and isinstance(e.get("uniq"), str)
        ]
        if leitura == "estado":
            handlers._enrich_controllers_per_controller(entradas, None, entradas=False)
        else:
            handlers._carimbar_o_numero(entradas)
        return {str(e["uniq"]): e["player_slot"] for e in entradas}

    def aparelho(self) -> dict[str, tuple[object, object]]:
        fora: dict[str, tuple[object, object]] = {}
        for key in self.backend._handles:  # type: ignore[attr-defined]
            if not self.handles[key].connected:
                continue
            saida = self.backend._merged_desired_for_key(key)
            fora[self.backend._key_to_uniq(key) or key] = (saida.player_leds, saida.led)
        return fora


def lampada(numero) -> tuple[object, object]:
    return (player_led_pattern(numero), player_slot_color(numero))


TRANSPORTES_DO_P2 = pytest.mark.parametrize(
    "transporte_do_p2", ["USB", "BT"], ids=["p2-no-cabo", "p2-no-radio"]
)


@pytest.mark.usefixtures("config_isolado_v16")
class TestALinha17:
    @staticmethod
    def _mesa(transporte_do_p2) -> MesaV16:
        return MesaV16(("USB", transporte_do_p2, "BT", "BT"))

    @TRANSPORTES_DO_P2
    def test_o_p2_fora_a_20_s_os_outros_tres_nao_andam(self, transporte_do_p2):
        mesa = self._mesa(transporte_do_p2)
        mesa.sai(1)
        mesa.relogio.avancar(VINTE_SEGUNDOS)
        mesa.tique()

        assert mesa.tela() == {P1_V16: 1, P3: 3, P4: 4}
        assert [mesa.player_slot(u) for u in (P1_V16, P3, P4)] == [1, 3, 4]
        mesa.reg.liberar_as_lampadas()
        assert mesa.aparelho() == {P1_V16: lampada(1), P3: lampada(3), P4: lampada(4)}

    @TRANSPORTES_DO_P2
    def test_o_p2_volta_como_p2(self, transporte_do_p2):
        mesa = self._mesa(transporte_do_p2)
        mesa.sai(1)
        mesa.relogio.avancar(VINTE_SEGUNDOS)
        mesa.volta(1)

        assert mesa.tela() == {P1_V16: 1, P2_V16: 2, P3: 3, P4: 4}
        assert mesa.aparelho() == {
            P1_V16: lampada(1), P2_V16: lampada(2), P3: lampada(3), P4: lampada(4)
        }

    @TRANSPORTES_DO_P2
    def test_depois_do_prazo_a_num01_volta(self, transporte_do_p2):
        mesa = self._mesa(transporte_do_p2)
        mesa.sai(1)
        mesa.relogio.passar_o_prazo()
        mesa.tique()

        assert mesa.tela() == {P1_V16: 1, P3: 2, P4: 3}
        assert mesa.aparelho()[P4] == lampada(4)
        mesa.reg.liberar_as_lampadas()
        assert mesa.aparelho() == {P1_V16: lampada(1), P3: lampada(2), P4: lampada(3)}

        mesa.volta(1)
        assert mesa.tela() == {P1_V16: 1, P3: 2, P4: 3, P2_V16: 4}
        mesa.reg.liberar_as_lampadas()
        assert mesa.aparelho() == {
            P1_V16: lampada(1), P3: lampada(2), P4: lampada(3), P2_V16: lampada(4)
        }
        assert [mesa.reg.numero_de_jogador(u) for u in (P1_V16, P2_V16, P3, P4)] == [1, 4, 2, 3]

        mesa.sai(2)
        mesa.relogio.avancar(VINTE_SEGUNDOS)
        mesa.tique()
        assert mesa.tela() == {P1_V16: 1, P4: 3, P2_V16: 4}
        mesa.relogio.passar_o_prazo()
        mesa.tique()
        assert mesa.tela() == {P1_V16: 1, P4: 2, P2_V16: 3}

    def test_o_prazo_e_o_do_posto_de_primario(self):
        assert prazo_do_lugar_guardado() == PRIMARIO_RESERVA_SEC
        assert prazo_do_lugar_guardado() > VINTE_SEGUNDOS


@pytest.mark.usefixtures("config_isolado_v16")
class TestOsQuatroLugares:
    @pytest.mark.parametrize("quem_sai", [0, 1, 2, 3], ids=["p1", "p2", "p3", "p4"])
    def test_dentro_do_prazo_ninguem_anda_e_depois_a_fila_fecha(self, quem_sai):
        mesa = MesaV16()
        mesa.sai(quem_sai)
        mesa.relogio.avancar(VINTE_SEGUNDOS)
        mesa.tique()

        ficaram = [u for i, u in enumerate(UNIQS_V16) if i != quem_sai]
        assert mesa.tela() == {u: UNIQS_V16.index(u) + 1 for u in ficaram}
        assert mesa.reg.slot_for(UNIQS_V16[quem_sai], assign=False) == quem_sai + 1

        mesa.relogio.passar_o_prazo()
        assert mesa.tela() == {u: n for n, u in enumerate(ficaram, start=1)}

    def test_quatro_saem_e_o_primeiro_a_voltar_nao_rouba_o_1(self):
        mesa = MesaV16()
        for indice in range(4):
            mesa.sai(indice)
        mesa.relogio.avancar(VINTE_SEGUNDOS)
        mesa.volta(2)
        assert mesa.tela() == {P3: 3}


@pytest.mark.usefixtures("config_isolado_v16")
class TestAMesaMista:
    @staticmethod
    def _mista(relogio: RelogioV16) -> tuple[ControllerIdentityRegistry, ExternalIdentityRegistry]:
        ds = ControllerIdentityRegistry(clock=relogio)
        ext = ExternalIdentityRegistry(clock=relogio)
        ExternalLedSync(SimpleNamespace(identity_registry=ds), ext)
        ds.set_external_reserve_provider(lambda: set(ext.snapshot().values()))
        ds.sync_connected([P1_V16, P2_V16])
        relogio.avancar(id_mod.JANELA_DE_ONDA_SEC * 2)
        piso = max(ds.snapshot().values())
        assert ext.slot_for(EXTERNO, reserve=piso) == 3
        ext.sync_connected([EXTERNO])
        return ds, ext

    def test_o_dualsense_sai_e_o_externo_nao_anda(self):
        relogio = RelogioV16()
        ds, ext = self._mista(relogio)
        ds.sync_connected([P1_V16])
        relogio.avancar(VINTE_SEGUNDOS)
        assert ext.peek(EXTERNO) == 3

        relogio.passar_o_prazo()
        assert ext.peek(EXTERNO) == 2

    def test_o_externo_sai_e_o_dualsense_depois_dele_nao_anda(self):
        relogio = RelogioV16()
        ds, ext = self._mista(relogio)
        ds.sync_connected([P1_V16, P2_V16, P3])
        assert ds.numeros_da_mesa()[P3] == 4
        ext.sync_connected([])
        relogio.avancar(VINTE_SEGUNDOS)
        assert ds.numeros_da_mesa()[P3] == 4

        relogio.passar_o_prazo()
        assert ds.numeros_da_mesa()[P3] == 3


@pytest.mark.usefixtures("config_isolado_v16")
class TestQuemNaoGuardaLugar:
    def test_o_controle_sem_mac_nao_guarda_lugar(self):
        relogio = RelogioV16()
        reg = ControllerIdentityRegistry(clock=relogio)
        sem_mac = "/dev/hidraw7"
        reg.sync_connected([P1_V16, sem_mac])
        relogio.avancar(id_mod.JANELA_DE_ONDA_SEC * 2)
        reg.sync_connected([P1_V16, sem_mac, P3])
        reg.sync_connected([P1_V16, P3])
        assert reg.numeros_da_mesa() == {P1_V16: 1, P3: 2}
        assert reg.guardados() == {}


@pytest.mark.usefixtures("config_isolado_v16")
class TestOGestoDoUsuarioTrocaSobreOQueOUsuarioVe:
    def test_o_3_para_o_p4_troca_o_p3_e_o_p4_e_mais_ninguem(self):
        mesa = MesaV16()
        mesa.sai(1)
        assert mesa.tela() == {P1_V16: 1, P3: 3, P4: 4}

        IpcHandlersMixin._set_number_locked(mesa.reg, None, P4, 3)

        assert mesa.tela() == {P1_V16: 1, P3: 4, P4: 3}
        assert P2_V16 in mesa.reg.guardados()

    def test_o_4_que_um_ligado_tem_e_troca_e_nao_recusa(self):
        mesa = MesaV16()
        mesa.sai(1)

        IpcHandlersMixin._set_number_locked(mesa.reg, None, P3, 4)

        assert mesa.tela() == {P1_V16: 1, P3: 4, P4: 3}

    def test_o_lugar_vazio_e_troca_com_quem_saiu(self):
        mesa = MesaV16()
        mesa.sai(1)

        IpcHandlersMixin._set_number_locked(mesa.reg, None, P4, 2)

        assert mesa.tela() == {P1_V16: 1, P3: 3, P4: 2}
        mesa.volta(1)
        assert mesa.tela() == {P1_V16: 1, P2_V16: 4, P3: 3, P4: 2}

    def test_o_numero_que_so_o_lugar_guardado_tem_acima_da_conta_e_recusado(self):
        mesa = MesaV16()
        mesa.sai(3)

        with pytest.raises(_NumeroForaDaMesaError):
            IpcHandlersMixin._set_number_locked(mesa.reg, None, P1_V16, 4)

        assert mesa.tela() == {P1_V16: 1, P2_V16: 2, P3: 3}
        assert P4 in mesa.reg.guardados()

    def test_quem_saiu_nao_e_alvo_do_clique(self):
        mesa = MesaV16()
        mesa.sai(1)

        with pytest.raises(_NumeroAlvoAusenteError):
            IpcHandlersMixin._set_number_locked(mesa.reg, None, P2_V16, 1)

        assert mesa.tela() == {P1_V16: 1, P3: 3, P4: 4}

    def test_a_troca_sobrevive_ao_congelamento_da_mesa(self):
        mesa = MesaV16()
        mesa.sai(1)
        IpcHandlersMixin._set_number_locked(mesa.reg, None, P4, 3)

        mesa.relogio.avancar(id_mod.JANELA_MESA_ESTAVEL_SEC + 1.0)
        mesa.tique()

        assert mesa.tela() == {P1_V16: 1, P3: 4, P4: 3}

    def test_a_troca_com_o_externo_guardado(self):
        relogio = RelogioV16()
        ds, ext = TestAMesaMista._mista(relogio)
        ds.sync_connected([P1_V16, P2_V16, P3])
        ext.sync_connected([])
        assert ds.numeros_da_mesa()[P3] == 4

        IpcHandlersMixin._set_number_locked(ds, ext, P3, 3)

        assert ds.numeros_da_mesa()[P3] == 3
        ext.sync_connected([EXTERNO])
        assert ext.peek(EXTERNO) == 4

    def test_a_troca_de_dois_nao_mexe_em_quem_esta_atras_do_externo_guardado(self):
        relogio = RelogioV16()
        ds, ext = TestAMesaMista._mista(relogio)
        ds.sync_connected([P1_V16, P2_V16, P3])
        ext.sync_connected([])
        assert ds.numeros_da_mesa() == {P1_V16: 1, P2_V16: 2, P3: 4}

        IpcHandlersMixin._set_number_locked(ds, ext, P2_V16, 1)

        assert ds.numeros_da_mesa() == {P1_V16: 2, P2_V16: 1, P3: 4}

    def test_renumerar_solta_o_lugar_guardado(self):
        mesa = MesaV16()
        mesa.sai(1)

        IpcHandlersMixin._renumber_locked(mesa.reg, None)

        assert mesa.tela() == {P1_V16: 1, P3: 2, P4: 3}
        assert mesa.reg.guardados() == {}

    def test_renumerar_solta_tambem_o_lugar_do_externo(self):
        relogio = RelogioV16()
        ds, ext = TestAMesaMista._mista(relogio)
        ds.sync_connected([P1_V16, P2_V16, P3])
        ext.sync_connected([])

        IpcHandlersMixin._renumber_locked(ds, ext)

        assert ds.numeros_da_mesa()[P3] == 3
        assert ext.lugares_da_mesa() == set()


@pytest.mark.usefixtures("config_isolado_v16")
class TestGenteNovaRefazAMesa:
    NOVO_KEY = "AA:BB:CC:00:00:05"
    NOVO = "aabbcc000005"

    def _chega_o_novo(self, mesa: MesaV16, *, tique = True):
        mesa.handles[self.NOVO_KEY] = _FakeHandle(transport_name="BT")
        mesa.backend._handles[self.NOVO_KEY] = mesa.handles[self.NOVO_KEY]  # type: ignore[index]
        if tique:
            mesa.tique()

    @pytest.mark.parametrize("quem_sai", [0, 1, 2, 3], ids=["p1", "p2", "p3", "p4"])
    def test_a_mesa_cheia_nao_da_o_5_a_quem_chega(self, quem_sai):
        mesa = MesaV16()
        mesa.sai(quem_sai)
        mesa.relogio.avancar(5.0)
        self._chega_o_novo(mesa)

        tela = mesa.tela()
        assert sorted(tela.values()) == [1, 2, 3, 4]
        assert tela[self.NOVO] == 4
        assert mesa.reg.guardados() == {}
        mesa.reg.liberar_as_lampadas()
        assert mesa.aparelho()[self.NOVO] == lampada(4)

    def test_o_novo_que_o_provider_poe_antes_do_tique_que_ve_a_saida(self):
        mesa = MesaV16()
        del mesa.backend._handles[KEYS[1]]  # type: ignore[attr-defined]
        self._chega_o_novo(mesa, tique=False)
        mesa.backend._merged_desired_for_key(self.NOVO_KEY)
        mesa.tique()

        assert mesa.tela() == {P1_V16: 1, P3: 2, P4: 3, self.NOVO: 4}
        assert mesa.reg.guardados() == {}

    def test_o_novo_que_o_provider_poe_com_o_lugar_ja_guardado(self):
        mesa = MesaV16()
        mesa.sai(1)
        assert P2_V16 in mesa.reg.guardados()
        self._chega_o_novo(mesa, tique=False)

        mesa.backend._merged_desired_for_key(self.NOVO_KEY)

        assert mesa.tela() == {P1_V16: 1, P3: 2, P4: 3, self.NOVO: 4}
        assert mesa.reg.guardados() == {}

    def test_o_controle_sem_serial_que_volta_nao_e_gente_nova(self):
        relogio = RelogioV16()
        reg = ControllerIdentityRegistry(clock=relogio)
        cru = "/dev/hidraw9"
        reg.set_cracha_provider(lambda u: KEYS[1] if u == cru else None)
        mesa: list[str] = []
        for uniq in (P1_V16, cru, P3, P4):
            mesa.append(uniq)
            reg.sync_connected(mesa)
            relogio.avancar(id_mod.JANELA_DE_ONDA_SEC * 2)
        assert reg.numeros_da_mesa() == {P1_V16: 1, P2_V16: 2, P3: 3, P4: 4}

        reg.sync_connected([P1_V16, P3, P4])
        reg.slot_for(cru, autoridade_de_presenca=False)

        numeros = reg.numeros_da_mesa()
        assert (numeros[P3], numeros[P4]) == (3, 4)
        reg.sync_connected([P1_V16, cru, P3, P4])
        assert reg.numeros_da_mesa() == {P1_V16: 1, P2_V16: 2, P3: 3, P4: 4}

    def test_quem_so_volta_nao_e_gente_nova(self):
        mesa = MesaV16()
        mesa.sai(1)
        mesa.sai(2)
        mesa.relogio.avancar(5.0)
        mesa.volta(2)

        assert mesa.tela() == {P1_V16: 1, P3: 3, P4: 4}
        assert P2_V16 in mesa.reg.guardados()

    def test_o_externo_novo_refaz_a_mesa_dos_dualsense(self):
        relogio = RelogioV16()
        ds = ControllerIdentityRegistry(clock=relogio)
        ext = ExternalIdentityRegistry(clock=relogio)
        ExternalLedSync(SimpleNamespace(identity_registry=ds), ext)
        ds.set_external_reserve_provider(lambda: set(ext.snapshot().values()))
        ds.sync_connected([P1_V16, P2_V16, P3])
        relogio.avancar(id_mod.JANELA_DE_ONDA_SEC * 2)
        ds.sync_connected([P1_V16, P3])
        assert ds.numeros_da_mesa() == {P1_V16: 1, P3: 3}

        ext.sync_connected([EXTERNO])
        ext.slot_for(EXTERNO, reserve=max(ds.snapshot().values()))

        assert ds.numeros_da_mesa() == {P1_V16: 1, P3: 2}
        assert ext.peek(EXTERNO) == 3

    def test_o_dualsense_novo_refaz_a_mesa_dos_externos(self):
        relogio = RelogioV16()
        ds, ext = TestAMesaMista._mista(relogio)
        ext.sync_connected([])
        relogio.avancar(id_mod.JANELA_DE_ONDA_SEC * 2)

        ds.sync_connected([P1_V16, P2_V16, P3])

        assert ds.numeros_da_mesa()[P3] == 3
        assert ext.lugares_da_mesa() == set()


@pytest.mark.usefixtures("config_isolado_v16")
class TestOJogoNaoPerdeOControleDeQuemFicou:
    VPAD_DO_P1 = "vpad-do-p1"

    @staticmethod
    def _cartas(reg: ControllerIdentityRegistry, *uniqs) -> dict[str, int]:
        coop = CoopManager.__new__(CoopManager)
        coop._daemon = SimpleNamespace(identity_registry=reg)  # type: ignore[attr-defined]
        return {u: coop._numero_da_carta(u) for u in uniqs}  # type: ignore[misc]

    def test_o_p2_sai_com_o_jogo_aberto_e_ninguem_e_recriado(self):
        mesa = MesaV16()
        mesa.sai(1)
        cartas = self._cartas(mesa.reg, P1_V16, P3, P4)
        cartas[self.VPAD_DO_P1] = cartas.pop(P1_V16)
        sentados = {0: self.VPAD_DO_P1, 2: P3, 3: P4}
        assert planejar_a_ordem(sentados, cartas) == ([], True)

        mesa.volta(1)
        cartas = {self.VPAD_DO_P1: 1, **self._cartas(mesa.reg, P2_V16, P3, P4)}
        assert planejar_a_ordem(sentados, cartas, [P2_V16]) == ([], True)

    def test_o_p1_sai_e_o_vpad_do_p1_segue_com_quem_ficou(self):
        mesa = MesaV16()
        mesa.sai(0)
        cartas = self._cartas(mesa.reg, P2_V16, P3, P4)
        cartas[self.VPAD_DO_P1] = cartas.pop(P2_V16)
        assert cartas == {self.VPAD_DO_P1: 2, P3: 3, P4: 4}
        sentados = {0: self.VPAD_DO_P1, 2: P3, 3: P4}
        assert planejar_a_ordem(sentados, cartas) == ([], True)


@pytest.mark.usefixtures("config_isolado_v16")
@pytest.mark.parametrize("leitura", ["estado", "lista"])
@pytest.mark.parametrize("voltam", [(0,), (1,), (2,), (3,), (0, 2), (1, 2, 3)],
                         ids=["p1", "p2", "p3", "p4", "p1-p3", "p2-p3-p4"])
@pytest.mark.parametrize("transportes", [TRANSPORTE, ("BT", "USB", "USB", "BT")],
                         ids=["cabo-primeiro", "radio-primeiro"])
def test_quem_volta_depois_do_prazo_nao_repete_carta_antes_do_tique(voltam, leitura, transportes):
    mesa = MesaV16(transportes)
    for indice in voltam:
        mesa.sai(indice)
    mesa.relogio.passar_o_prazo()
    mesa.tique()
    mesa.reg.liberar_as_lampadas()
    for indice in voltam:
        mesa.volta_antes_do_tique(indice)

    antes = mesa.cartas(leitura)
    assert sorted(antes.values()) == [1, 2, 3, 4]
    mesa.tique()
    assert mesa.cartas(leitura) == antes


class _SomQueOuve:
    def __init__(self):
        self.trocados: list[tuple[str, ...]] = []

    def a_tela_trocou(self, chaves: tuple[str, ...]):
        self.trocados.append(tuple(chaves))


def _o_que_cada_um_diz(mesa: MesaV16) -> dict[str, tuple[int | None, int | None, int | None]]:
    from hefesto_dualsense4unix.daemon.subsystems.base import numero_do_assento_na_mesa

    daemon = SimpleNamespace(identity_registry=mesa.reg)
    conectados = [e for e in mesa.backend.describe_controllers() if e.get("connected")]
    tela = mesa.cartas("estado")
    luz = {
        u: next((n for n in range(1, 8) if player_led_pattern(n) == bits), None)
        for u, (bits, _cor) in mesa.aparelho().items()
    }
    return {
        str(e["uniq"]): (
            tela.get(str(e["uniq"])),
            luz.get(str(e["uniq"])),
            numero_do_assento_na_mesa(conectados, str(e["uniq"]), daemon=daemon),
        )
        for e in conectados
    }


def _uma_voz_so(mesa: MesaV16, passo):
    vozes = _o_que_cada_um_diz(mesa)
    for uniq, (tela, luz, vez) in vozes.items():
        assert tela == luz == vez, f"{passo}: {uniq} tela={tela} luz={luz} nós={vez}"
    numeros = [tela for tela, _luz, _vez in vozes.values()]
    assert len(set(numeros)) == len(numeros), f"{passo}: número repetido {vozes}"


MODOS_DA_LUZ = ("automatico", "personalizado", "perfil-do-jogo", "o-jogo-escreve")


def _no_modo(mesa: MesaV16, modo):
    from hefesto_dualsense4unix.daemon.subsystems import gamepad

    from hefesto_dualsense4unix.core.controller import OutputSpec

    if modo == "personalizado":
        mesa.reg.configure(enabled=False)
    if modo == "perfil-do-jogo":
        mesa.backend.apply_output_defaults(OutputSpec(player_leds=player_led_pattern(4)))
    if modo == "o-jogo-escreve":
        daemon = SimpleNamespace(
            controller=mesa.backend, identity_registry=mesa.reg, display_authority="game")
        for uniq in UNIQS_V16:
            gamepad.apply_game_player_leds(daemon, player_led_pattern(4), target_uniq=uniq)  # type: ignore[arg-type]


@pytest.mark.usefixtures("config_isolado_v16")
@pytest.mark.parametrize("modo", MODOS_DA_LUZ)
@pytest.mark.parametrize(
    "transportes",
    [("USB", "USB", "BT", "BT"), ("BT", "USB", "BT", "USB"), ("USB",) * 4, ("BT",) * 4],
    ids=["cabo-cabo-radio-radio", "misturada", "so-cabo", "so-radio"],
)
@pytest.mark.parametrize("primeiro", range(4))
def test_a_tela_a_luz_e_a_ordem_dos_nos_dizem_o_mesmo_numero(transportes, primeiro, modo):
    mesa = MesaV16(transportes)
    _no_modo(mesa, modo)
    segundo = (primeiro + 2) % 4
    _uma_voz_so(mesa, "mesa cheia")
    mesa.sai(primeiro)
    _uma_voz_so(mesa, "saiu um")
    mesa.relogio.passar_o_prazo()
    mesa.tique()
    _uma_voz_so(mesa, "o prazo passou antes da cor")
    mesa.reg.liberar_as_lampadas()
    _uma_voz_so(mesa, "a cor chegou")
    mesa.volta(primeiro)
    mesa.reg.liberar_as_lampadas()
    _uma_voz_so(mesa, "voltou e a cor chegou")
    mesa.sai(segundo)
    _uma_voz_so(mesa, "outro saiu")
    mesa.relogio.passar_o_prazo()
    mesa.tique()
    mesa.reg.liberar_as_lampadas()
    _uma_voz_so(mesa, "a mesa assentou")


@pytest.mark.usefixtures("config_isolado_v16")
@pytest.mark.parametrize("alvo, numero", [(3, 1), (1, 4), (2, 1)])
def test_a_troca_na_tela_vale_na_hora_e_so_para_os_trocados(alvo, numero):
    mesa = MesaV16()
    mesa.sai(0)
    mesa.relogio.passar_o_prazo()
    mesa.tique()
    mesa.reg.liberar_as_lampadas()
    mesa.volta(0)
    mesa.reg.liberar_as_lampadas()
    antes = _o_que_cada_um_diz(mesa)
    som = _SomQueOuve()
    from hefesto_dualsense4unix.daemon.subsystems.base import a_troca_da_tela_vale_na_hora

    daemon = SimpleNamespace(identity_registry=mesa.reg, _alto_falante_subsystem=som)
    mudou = IpcHandlersMixin._set_number_locked(mesa.reg, None, UNIQS_V16[alvo], numero)
    a_troca_da_tela_vale_na_hora(daemon, mesa.reg, mudou)

    depois = _o_que_cada_um_diz(mesa)
    _uma_voz_so(mesa, "logo depois da troca")
    assert depois[UNIQS_V16[alvo]][0] == numero
    trocados = {u for u in depois if depois[u] != antes[u]}
    assert len(trocados) == 2 and UNIQS_V16[alvo] in trocados
    assert som.trocados and {
        "".join(c for c in k.lower() if c in "0123456789abcdef") for k in som.trocados[-1]
    } == trocados


def test_saida_e_volta_de_outro_nao_contam_como_troca_na_tela():
    import ast

    import hefesto_dualsense4unix as pacote

    raiz = Path(pacote.__file__).parent
    alvo = "a_troca_da_tela_vale_na_hora"
    chamadas: list[tuple[str, str]] = []

    def _olhar(no: ast.AST, arquivo, dono, nomes: set[str]):
        if isinstance(no, ast.FunctionDef | ast.AsyncFunctionDef):
            dono = no.name
        if (
            (isinstance(no, ast.Name) and no.id in nomes)
            or (isinstance(no, ast.Attribute) and no.attr == alvo)
            or (isinstance(no, ast.Constant) and no.value == alvo)
        ):
            chamadas.append((arquivo, dono))
        for filho in ast.iter_child_nodes(no):
            _olhar(filho, arquivo, dono, nomes)

    for fonte in sorted(raiz.rglob("*.py")):
        arvore = ast.parse(fonte.read_text(encoding="utf-8"))
        nomes = {alvo} | {
            apelido.asname for no in ast.walk(arvore) if isinstance(no, ast.ImportFrom)
            for apelido in no.names if apelido.name == alvo and apelido.asname
        }
        _olhar(arvore, fonte.relative_to(raiz).as_posix(), "", nomes)
    assert chamadas == [("daemon/ipc_handlers.py", "_handle_identity_number_set")]


DICA_DO_JOGADOR = (
    "Dá o número do jogador a este controle, o das cinco luzinhas. "
    "Dar um número que já é de outro faz os dois trocarem"
)


def test_a_dica_do_jogador_nao_diz_que_o_jogo_manda_no_numero():
    import hefesto_dualsense4unix.interface as interface

    raiz = Path(interface.__file__).parent
    fontes = [raiz / "aba04.py", *(p for p in [raiz / "paginas" / "04-iluminacao.html"] if p.exists())]
    for fonte in fontes:
        texto = fonte.read_text(encoding="utf-8")
        assert f'data-dica="{DICA_DO_JOGADOR}"' in texto
        assert "jogo acender" not in texto


class _PonteDaTela:
    def __init__(self):
        self.chamadas: list[tuple[str, tuple[object, ...]]] = []

    def __getattr__(self, nome):
        def _anotar(*args, **_kw):
            self.chamadas.append((nome, args))
            if nome == "identity_number_set":
                return True, ""
            return True

        return _anotar


@pytest.mark.parametrize("modo_da_luz", ["automatico", "personalizado"])
def test_o_numero_da_aba_iluminacao_vale_tambem_no_modo_automatico(monkeypatch, modo_da_luz):
    interface = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix" / "interface"
    monkeypatch.syspath_prepend(str(interface))
    import pacotes
    from pacotes import a04_iluminacao

    monkeypatch.setattr(a04_iluminacao.perfil, "ativo_que_vale",
                        lambda _nome: {"leds": {"modo": modo_da_luz}})
    ctx = pacotes.Contexto(state={"active_profile": "jogo", "coop": {"players": 2}},
                           mesa=[], conectados=[], estados={})
    ponte = _PonteDaTela()

    a04_iluminacao.player(ctx, {"uniq": "aa:bb:cc:00:00:02", "player": "1"}, ponte)

    assert ("identity_number_set", ("aa:bb:cc:00:00:02", 1)) in ponte.chamadas
    if modo_da_luz == "automatico":
        with pytest.raises(RuntimeError, match="modo automático"):
            a04_iluminacao._nao_no_automatico(ctx)


def test_o_modo_automatico_da_luz_apaga_a_coluna_menos_o_numero_do_jogador():
    import html
    import re

    import hefesto_dualsense4unix.interface as interface

    raiz = Path(interface.__file__).parent
    pagina = raiz / "paginas" / "04-iluminacao.html"
    if not pagina.exists():
        pytest.skip("a página 04 não foi gerada nesta árvore")
    texto = pagina.read_text(encoding="utf-8")
    governos = {html.unescape(g) for g in re.findall(r'data-governa="([^"]*)"', texto)}
    governos |= set(re.findall(r'\[data-campo="modo-da-luz-ext"\][^{]*:is\(([^{]*)\)\{', texto))
    assert governos == {".luz-grade .ctrl > :not(.players)"}
    coluna = texto.split('<div class="ctrl" data-controle="p1"', 1)[1].split(
        '<div class="ctrl" data-controle="p2"', 1)[0]
    filhos = re.findall(r'\n {0,12}<div class="([^"]+)"', coluna)
    assert "players" in filhos and len(filhos) > 1
    assert 'data-gesto="player"' in coluna.split('<div class="players"', 1)[1].split("</div>", 1)[0]


PID_DO_OUTRO = 300


COR_DO_JOGO = (0, 200, 40)


COR_DO_OUTRO = (10, 20, 230)


COMBINACOES = [
    (jogadores, via, caminho)
    for jogadores in (2, 3, 4)
    for via in ("cabo", "radio")
    for caminho in ("uhid", "gadget")
]


UM_A_QUATRO = [
    (player, via, caminho)
    for player in (1, 2, 3, 4)
    for via in ("cabo", "radio")
    for caminho in ("uhid", "gadget")
]


class _Contador:
    def __init__(self, leitor, trava: threading.Event | None = None):
        self.leitor = leitor
        self.trava = trava
        self.fios: list[threading.Thread] = []

    def __call__(self):
        self.fios.append(threading.current_thread())
        if self.trava is not None and len(self.fios) == 1:
            assert self.trava.wait(10.0)
        return self.leitor()


def _dois_jogos(tmp_path: Path, via) -> tuple[_Proc, Any, Any, Any]:
    proc = _Proc(tmp_path)
    proc._criar(PID_DO_OUTRO, "Outro.exe", "Z:\\outro\\Outro.exe")
    ctl, nos, daemon = _mesa(via, proc)
    return proc, ctl, nos, daemon


def _jogo_de(player):
    return PID_DO_JOGO if player % 2 else PID_DO_OUTRO


def _cor_de(player) -> tuple[int, int, int]:
    return COR_DO_JOGO if player % 2 else COR_DO_OUTRO


@pytest.mark.parametrize("quem_abre_primeiro", [PID_DO_JOGO, PID_DO_OUTRO])
@pytest.mark.parametrize(("jogadores", "via", "caminho"), COMBINACOES)
def test_dois_jogos_cada_um_pinta_o_proprio_controle(
    jogadores, via, caminho, quem_abre_primeiro, tmp_path
):
    proc, ctl, nos, daemon = _dois_jogos(tmp_path, via)
    pads = {n: _pad(daemon, n, caminho) for n in range(1, jogadores + 1)}
    ordem = [quem_abre_primeiro, PID_DO_OUTRO + PID_DO_JOGO - quem_abre_primeiro]
    for pid in ordem:
        seus = tuple(n for n in pads if _jogo_de(n) == pid)
        proc.segura(pid, True, players=seus)
        for n in seus:
            _escreve(pads[n], caminho, _numero(n), _cor_de(n))
        _espera_os_autores(ctl)

    _abre_o_portao(ctl, daemon)

    for n in pads:
        assert _o_que_vale(ctl, n) == (player_led_pattern(n), _cor_de(n))
        assert _cor_de(n) in nos[n].rgb_calls


@pytest.mark.parametrize("via", ["cabo", "radio"])
@pytest.mark.parametrize("caminho", ["uhid", "gadget"])
def test_a_rajada_nos_dois_pads_varre_uma_vez_e_no_fio_de_fundo(via, caminho, tmp_path):
    proc, ctl, _nos, daemon = _dois_jogos(tmp_path, via)
    proc.segura(PID_DO_JOGO, True, players=(1,))
    proc.segura(PID_DO_OUTRO, True, players=(2,))
    contador = _Contador(daemon.leitor)
    ctl.set_quem_segura_o_pad(contador)
    ctl._espera_da_rajada_s = 0.5
    pads = {n: _pad(daemon, n, caminho) for n in (1, 2)}

    for i in range(10):
        n = 1 + i % 2
        cor = (0, 200, i) if n == 1 else (i, 20, 230)
        _escreve(pads[n], caminho, _numero(n), cor)
        assert contador.fios == []
    _espera_os_autores(ctl)

    assert len(contador.fios) == 1
    assert contador.fios[0] is not threading.current_thread()
    _abre_o_portao(ctl, daemon)
    assert _o_que_vale(ctl, 1) == (player_led_pattern(1), (0, 200, 8))
    assert _o_que_vale(ctl, 2) == (player_led_pattern(2), (9, 20, 230))


@pytest.mark.parametrize(("player", "via", "caminho"), UM_A_QUATRO)
def test_a_abertura_com_a_escrita_sem_autor_usa_a_resposta_do_tique(player, via, caminho, tmp_path):
    proc, ctl, nos, daemon = _dois_jogos(tmp_path, via)
    proc.segura(PID_DO_JOGO, True)
    trava = threading.Event()
    contador = _Contador(daemon.leitor, trava)
    ctl.set_quem_segura_o_pad(contador)
    ctl._espera_da_rajada_s = 0.0
    pad = _pad(daemon, player, caminho)
    try:
        _escreve(pad, caminho, _numero(player), COR_DO_JOGO)
        prazo = time.monotonic() + 5.0
        while not contador.fios:
            assert time.monotonic() < prazo
            time.sleep(0.005)
        assert ctl._retido_sem_autor

        _abre_o_portao(ctl, daemon)

        assert all(fio is not threading.current_thread() for fio in contador.fios)
        assert _o_que_vale(ctl, player) == (player_led_pattern(player), COR_DO_JOGO)
        assert COR_DO_JOGO in nos[player].rgb_calls
    finally:
        trava.set()
    _espera_os_autores(ctl)
    assert _o_que_vale(ctl, player) == (player_led_pattern(player), COR_DO_JOGO)


def test_um_jogo_com_dois_pads_e_o_autor_dos_dois(tmp_path):
    proc = _Proc(tmp_path)
    proc.segura(PID_DO_JOGO, True, players=(1, 2))
    _ctl, _nos, daemon = _mesa("cabo", proc)

    jogos = daemon.leitor()

    assert {chave: segurador.pid for chave, segurador in jogos.items()} == {
        MACS[1]: PID_DO_JOGO,
        MACS[2]: PID_DO_JOGO,
    }


def test_cada_pad_virtual_responde_pelo_fisico_do_seu_jogador():
    p1, p2, p3, sem_dono = (SimpleNamespace(nome=f"pad{n}") for n in range(4))
    daemon = SimpleNamespace(
        controller=SimpleNamespace(primary_uniq=MACS[1]),
        _gamepad_device=p1,
        _coop_manager=SimpleNamespace(
            _players={
                "b": SimpleNamespace(identity=MACS[2], vpad=p2),
                "c": SimpleNamespace(identity=MACS[3], vpad=p3),
                "d": SimpleNamespace(identity=MACS[4], vpad=None),
                "e": SimpleNamespace(vpad=sem_dono),
            }
        ),
    )

    pads = _os_pads_por_alvo(daemon)

    assert {chave: pads[chave] for chave in (MACS[1], MACS[2], MACS[3])} == {
        MACS[1]: p1,
        MACS[2]: p2,
        MACS[3]: p3,
    }
    assert MACS[4] not in pads
    assert list(pads.values()).count(sem_dono) == 1
    jogo = SimpleNamespace(pid=PID_DO_JOGO, nome="Jogo.exe")
    assert bp.PyDualSenseController()._jogos_por_alvo({chave: jogo for chave in pads}) == {
        MACS[n].replace(":", "").lower(): (PID_DO_JOGO, "Jogo.exe") for n in (1, 2, 3)
    }


RAIZ_V18 = pathlib.Path(__file__).resolve().parents[2]


sys.path.insert(0, str(RAIZ_V18 / "src/hefesto_dualsense4unix/interface"))


_A_DIREITA = (0.0, -180.0, 0.0)


_PARADO = (0.0, 0.0, 0.0)


class _NaMao:
    def __init__(self, acel: tuple[float, float, float] = _DEITADO,
                 giro: tuple[float, float, float] | None = None):
        self.acel = acel
        self.giro = giro
        self._lado = 1.0

    def start(self):
        return True

    def stop(self):
        pass

    def snapshot(self):
        if self.giro is not None:
            return SimpleNamespace(x=self.giro[0], y=self.giro[1], z=self.giro[2])
        self._lado = -self._lado
        return SimpleNamespace(x=self._lado, y=0.5 * self._lado, z=0.0)

    def consume_angulo(self) -> tuple[tuple[float, float, float], float]:
        giro = self.snapshot()
        return (giro.x * 0.01, giro.y * 0.01, giro.z * 0.01), 0.01

    def accel_snapshot(self):
        return SimpleNamespace(x=self.acel[0], y=self.acel[1], z=self.acel[2])


def _mesa_v18(tmp_path: Path, hub: SensorHub, movimento: ProfileMovimentoConfig,
          monkeypatch: pytest.MonkeyPatch) -> tuple[Daemon, IpcServer]:
    controle = FakeController(transport="bt")
    controle.primary_uniq = _P1  # type: ignore[attr-defined]
    controle.describe_controllers = lambda: [  # type: ignore[attr-defined]
        {"index": 0, "connected": True, "transport": "bt", "is_primary": True,
         "uniq": _P1},
    ]
    daemon = Daemon(controller=controle)
    gerente = ProfileManager(controller=controle, store=daemon.store)
    servidor = IpcServer(
        controller=controle, store=daemon.store, profile_manager=gerente,
        socket_path=tmp_path / "circulo.sock", daemon=daemon,
    )
    servidor._sensor_hub = hub
    daemon._ipc_server = servidor
    gerente.apply_movimento(Profile(name="Anel", match=MatchAny(type="any"),
                                    movimento=movimento))
    daemon._last_state = _estado()  # type: ignore[attr-defined]
    monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    return daemon, servidor


def _tiques(daemon: Daemon, hub: SensorHub, n = 2):
    gp.dispatch_gamepad(daemon, _estado(), frozenset())
    hub.reconciliar()
    for _ in range(n):
        gp.dispatch_gamepad(daemon, _estado(), frozenset())


def _o_p1(servidor: IpcServer) -> dict[str, Any]:
    corpo = asyncio.run(servidor._handle_daemon_state_full({}))
    (p1,) = [c for c in corpo["controllers"] if c.get("uniq") == _P1]
    return p1


def test_1_o_p1_gira_e_o_state_full_diz_o_que_o_no_recebeu(monkeypatch, tmp_path, _evdev_que_grava):
    movimento = _NaMao(_DEITADO)
    hub = _hub({_P1: movimento}, {})  # type: ignore[dict-item]
    daemon, servidor = _mesa_v18(
        tmp_path, hub, ProfileMovimentoConfig(destino="analogico_esquerdo"), monkeypatch)
    pad = make_virtual_pad("dualsense", identity=_P1, caminho=CAMINHO_XBOX)
    assert pad is not None
    no = pad._device  # type: ignore[attr-defined]
    assert isinstance(no, _NoGravado)
    daemon._gamepad_device = pad
    try:
        _tiques(daemon, hub)
        movimento.giro = _A_DIREITA
        gp.dispatch_gamepad(daemon, _estado(), frozenset())
        p1 = _o_p1(servidor)
        no_x = no.ultimo(_EC.EV_ABS, _EC.ABS_X)
        assert no_x is not None and no_x > 128
        assert p1["inputs"]["lx"] == 128
        assert p1["no_jogo"] is not None
        assert p1["no_jogo"]["lx"] == no_x
        assert p1["no_jogo"]["lx"] > 128
    finally:
        pad.stop()


def test_4_a_mira_no_direito_move_o_rx_do_jogo(monkeypatch, tmp_path, _evdev_que_grava):
    movimento = _NaMao(_DEITADO, giro=(0.0, 150.0, 0.0))
    hub = _hub({_P1: movimento}, {})  # type: ignore[dict-item]
    daemon, servidor = _mesa_v18(
        tmp_path, hub, ProfileMovimentoConfig(destino="analogico_direito", sensibilidade=12),
        monkeypatch)
    pad = make_virtual_pad("dualsense", identity=_P1, caminho=CAMINHO_XBOX)
    assert pad is not None
    no = pad._device  # type: ignore[attr-defined]
    daemon._gamepad_device = pad
    try:
        _tiques(daemon, hub)
        p1 = _o_p1(servidor)
        no_rx = no.ultimo(_EC.EV_ABS, _EC.ABS_RX)
        assert no_rx is not None and no_rx != 128
        assert p1["inputs"]["rx"] == 128
        assert p1["no_jogo"]["rx"] == no_rx
    finally:
        pad.stop()


_BYTE_DO_LX = 1


@pytest.fixture
def _uhid() -> Iterator[tuple[Any, list[bytes]]]:
    pad = uhid_gamepad.UhidDualSense(player=1, blueprint=None)
    pad._fd = os.open(os.devnull, os.O_WRONLY)
    reports: list[bytes] = []
    enviar = pad.send_report

    def _gravar(report):
        reports.append(bytes(report))
        return enviar(report)

    pad.send_report = _gravar  # type: ignore[method-assign]
    try:
        yield pad, reports
    finally:
        fd, pad._fd = pad._fd, None
        if fd is not None:
            os.close(fd)


def test_2_o_uhid_diz_o_byte_do_report(monkeypatch, tmp_path, _uhid):
    pad, reports = _uhid
    movimento = _NaMao(_DEITADO)
    hub = _hub({_P1: movimento}, {})  # type: ignore[dict-item]
    daemon, servidor = _mesa_v18(
        tmp_path, hub, ProfileMovimentoConfig(destino="analogico_esquerdo"), monkeypatch)
    daemon._gamepad_device = pad
    _tiques(daemon, hub)
    movimento.giro = _A_DIREITA
    gp.dispatch_gamepad(daemon, _estado(), frozenset())
    assert reports
    lx_do_report = reports[-1][_BYTE_DO_LX]
    assert lx_do_report > 128
    p1 = _o_p1(servidor)
    assert p1["no_jogo"]["lx"] == lx_do_report
    assert p1["inputs"]["lx"] == 128


def _o_coop(monkeypatch: pytest.MonkeyPatch, giro: dict[str, tuple[float, float, float]],
            cedidos: frozenset[str] = frozenset()) -> tuple[IpcServer, dict[str, Any]]:
    from hefesto_dualsense4unix.daemon.subsystems import coop as co
    from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager, _SecondaryPlayer

    class _Leitor:
        grab_state = "held"

        def snapshot(self):
            return SimpleNamespace(buttons_pressed=frozenset(), l2_raw=0, r2_raw=0,
                                   lx=128, ly=128, rx=128, ry=128)

    class _HubDoGiro:
        def aceleracao_do_movimento(self, uniq):
            return _DEITADO

        def velocidade_do_movimento(self, uniq):
            return giro[uniq]

        def angulo_do_movimento(self, uniq):
            x, y, z = giro[uniq]
            return (x * 0.01, y * 0.01, z * 0.01), 0.01

    monkeypatch.setattr(
        REGISTRO, "estado",
        lambda uniq: SimpleNamespace(giroscopio=uniq != _P3, acelerometro=True),
    )
    store = SimpleNamespace(udp_trigger_thresholds=(0, 0))
    rot.definir_ativo(store, rot.montar(ProfileMovimentoConfig(destino="analogico_esquerdo")))
    hub = _HubDoGiro()
    daemon = SimpleNamespace(
        _ipc_server=SimpleNamespace(_garantir_sensor_hub=lambda: hub), store=store,
        _mouse_device=None, _gamepad_device=None,
    )
    from types import MethodType

    daemon._garantir_sensor_hub = MethodType(Daemon._garantir_sensor_hub, daemon)
    gerente = CoopManager.__new__(CoopManager)
    gerente._daemon = daemon  # type: ignore[attr-defined]
    gerente._players = {}  # type: ignore[attr-defined]
    monkeypatch.setattr(co.CoopManager, "_recolher_os_cedidos", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_promote_pending", lambda self: None)
    pads: dict[str, Any] = {}
    for n, uniq in enumerate((_P2, _P3, _P4), start=2):
        pad = make_virtual_pad("dualsense", identity=uniq, caminho=CAMINHO_XBOX, player=n)
        assert pad is not None
        pads[uniq] = pad
        gerente._players[uniq] = _SecondaryPlayer(  # type: ignore[attr-defined]
            identity=uniq, evdev_path=f"/dev/input/event{n}", reader=_Leitor(),  # type: ignore[arg-type]
            player_index=n, vpad=pad,
        )
    gerente.forward_all()
    for uniq in cedidos:
        gerente._players[uniq].cedido_ao_primario = True  # type: ignore[attr-defined]
    daemon._coop_manager = gerente
    servidor = IpcServer.__new__(IpcServer)
    servidor.daemon = daemon  # type: ignore[assignment]
    return servidor, pads


def _entradas() -> list[dict[str, Any]]:
    return [{"uniq": u, "is_primary": False} for u in (_P2, _P3, _P4)]


def test_3_os_jogadores_2_a_4_cada_um_o_seu(monkeypatch, _evdev_que_grava):
    servidor, pads = _o_coop(
        monkeypatch, {_P2: _A_DIREITA, _P3: _A_DIREITA, _P4: _PARADO})
    try:
        entradas = _entradas()
        servidor._merge_no_jogo(entradas)
        lido = {e["uniq"]: e["no_jogo"] for e in entradas}
        for uniq, pad in pads.items():
            no_x = pad._device.ultimo(_EC.EV_ABS, _EC.ABS_X)
            assert lido[uniq] is not None and lido[uniq]["lx"] == no_x
        assert lido[_P2]["lx"] > 128
        assert lido[_P3]["lx"] == 128
        assert lido[_P4]["lx"] == 128
    finally:
        for pad in pads.values():
            pad.stop()


def test_5_quem_nao_tem_pad_diz_none(monkeypatch, _evdev_que_grava):
    servidor, pads = _o_coop(
        monkeypatch, {_P2: _A_DIREITA, _P3: _PARADO, _P4: _PARADO},
        cedidos=frozenset({_P2}))
    try:
        servidor.daemon._coop_manager._players[_P4].vpad = None
        entradas = [*_entradas(), {"uniq": _P1, "is_primary": True}]
        servidor._merge_no_jogo(entradas)
        lido = {e["uniq"]: e["no_jogo"] for e in entradas}
        assert pads[_P2].eixos_no_jogo[0] > 128
        assert lido[_P2] is None
        assert lido[_P3] is not None
        assert lido[_P4] is None
        assert lido[_P1] is None
    finally:
        for pad in pads.values():
            pad.stop()
    for pad in pads.values():
        assert pad.eixos_no_jogo is None


def test_5b_o_uhid_parado_diz_none(_uhid):
    pad, _reports = _uhid
    pad.forward_analog(lx=200, ly=128, rx=128, ry=128, l2=0, r2=0)
    assert pad.eixos_no_jogo == (200, 128, 128, 128)
    pad.stop()
    assert pad.eixos_no_jogo is None


UNIQ = _P1


MESA = [{"uniq": UNIQ, "pref": "p1", "nome": "White", "via": "USB", "cor": "white"}]


NO_GAMEPAD = {"gamepad_emulation": {"enabled": True}}


@pytest.fixture(scope="module")
def a02():
    from pacotes import a02_controles

    return a02_controles


def _anel(a02, monkeypatch: pytest.MonkeyPatch, mira: dict[str, Any],
          estado: dict[str, Any] | None = None, no_jogo = "de_nascenca") -> dict[str, str]:
    import pacotes

    campos = {*a02.CAMPOS_DO_JOGO.values(), *a02.ACENDE_O_JOGO.values()}
    monkeypatch.setattr(a02, "_ENDERECOS", frozenset(campos), raising=False)
    entrada = {
        "uniq": UNIQ, "player": 1, "connected": True, "transport": "usb",
        "battery_pct": 95, "is_primary": True, "audio": {},
        "inputs": {"lx": 128, "ly": 128, "rx": 128, "ry": 128},
        "no_jogo": ({"lx": 200, "ly": 128, "rx": 64, "ry": 128}
                    if no_jogo == "de_nascenca" else no_jogo),
        "mira": mira,
    }
    ctx = pacotes.Contexto(state=estado if estado is not None else NO_GAMEPAD,
                           mesa=MESA, conectados=[entrada], estados={})
    card = a02.pacote(ctx)["cards"][UNIQ]
    return {campo: card[campo] for campo in campos}


def test_6_a_mira_no_esquerdo_acende_o_esquerdo(a02, monkeypatch):
    anel = _anel(a02, monkeypatch, {"ligada": True, "destino": "analogico_esquerdo"})
    assert anel["pos-ana-e-jogo"] == f"{round(200 / 255 * 100, 1)},{round(128 / 255 * 100, 1)}"
    assert anel["ana-e-jogo"] == "sim"
    assert anel["ana-d-jogo"] == "" and anel["pos-ana-d-jogo"] == ""


def test_6_a_mira_no_direito_acende_o_direito(a02, monkeypatch):
    anel = _anel(a02, monkeypatch, {"ligada": True, "destino": "analogico_direito"})
    assert anel["pos-ana-d-jogo"] == f"{round(64 / 255 * 100, 1)},{round(128 / 255 * 100, 1)}"
    assert anel["ana-d-jogo"] == "sim" and anel["ana-e-jogo"] == ""


def test_6_a_mira_no_cursor_nao_acende(a02, monkeypatch):
    anel = _anel(a02, monkeypatch, {"ligada": True, "destino": "mouse"})
    assert anel["ana-e-jogo"] == "" and anel["ana-d-jogo"] == ""


def test_6_a_mira_desligada_com_destino_nao_acende(a02, monkeypatch):
    anel = _anel(a02, monkeypatch, {"ligada": False, "destino": "analogico_direito"})
    assert anel["ana-d-jogo"] == ""


@pytest.mark.parametrize("caso", ["nativo", "navegacao", "sem_no_jogo"])
def test_6_sem_pad_nada_acende(a02, monkeypatch, caso):
    mira = {"ligada": True, "destino": "analogico_direito"}
    estado = {"nativo": {"native_mode": True},
              "navegacao": {"gamepad_emulation": {"enabled": False}, "connected": True},
              "sem_no_jogo": NO_GAMEPAD}[caso]
    anel = _anel(a02, monkeypatch, mira, estado,
                 no_jogo=None if caso == "sem_no_jogo" else "de_nascenca")
    assert anel == {"pos-ana-e-jogo": "", "pos-ana-d-jogo": "",
                    "ana-e-jogo": "", "ana-d-jogo": ""}


def test_6_sem_o_endereco_na_pagina_o_pacote_cala(a02, monkeypatch):
    import pacotes

    monkeypatch.setattr(a02, "_ENDERECOS", frozenset(), raising=False)
    ctx = pacotes.Contexto(state=NO_GAMEPAD, mesa=MESA, conectados=[{
        "uniq": UNIQ, "is_primary": True, "connected": True, "inputs": {},
        "no_jogo": {"lx": 200, "ly": 128, "rx": 128, "ry": 128},
        "mira": {"ligada": True, "destino": "analogico_esquerdo"}}], estados={})
    card = a02.pacote(ctx)["cards"][UNIQ]
    assert not ({*a02.CAMPOS_DO_JOGO.values(), *a02.ACENDE_O_JOGO.values()} & set(card))


FICTICIO07 = 9931993


JOGADORES = (1, 2, 3, 4)


_EXE_DO_FICTICIO07 = (
    b"MZ\0" + "WinDualSense".encode("utf-16-le")
    + b"\0\0\x4c\x05\xe6\x0c\0\0\0\0\0\0\0\0\0\0\0\0\x4c\x05\xf2\x0d\0"
)


_EXE_QUE_SO_NOMEIA_O_EDGE = (
    b"MZ\0" + "DualSense Edge Wireless Controller".encode("utf-16-le")
    + b"\0\0\x4c\x05\xf2\x0d\0"
)


O_PAD_VESTE_SO_O_COMUM = "plataforma.vpad.modelo: D-2212-O-PAD-VIRTUAL-VESTE-SO-O-DUALSENSE-COMUM"


ENV_DO_COMUM: dict[str, str] = {
    "SDL_GAMECONTROLLER_IGNORE_DEVICES": "0x28de/0x11ff",
    "__GL_SHADER_DISK_CACHE": "1",
    "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP": "1",
    "SDL_GAMECONTROLLER_USE_BUTTON_LABELS": "0",
    "SDL_ACCELEROMETER_AS_JOYSTICK": "0",
    "PROTON_KEEP_SONY_AUDIO_ENDPOINT_VISIBLE": "1",
    "PROTON_ENABLE_MHWILDS_USB_AUDIO": "1",
    "PROTON_DUALSENSE_BT_HAPTICS": "0",
}


SHA_DO_DESCRITOR = "4f48767516627510521512af13c20a064877465122b7bcc7cac1f3b608d37994"


SHA_DOS_FEATURES = {
    0x05: "f8ca61e4506db188bfcb51ed5e1b6069b0ce1c531928fb7ca8e9342e77c3bfff",
    0x20: "017f562e62570b840906a4c78ebfd4bd834d0f931e3c7112c84f04349806fc56",
}


_OS_JOGOS_QUE_PEDIAM_O_EDGE = {"biblioteca-sony": _EXE_DO_FICTICIO07,
                               "so-nomeia-o-edge": _EXE_QUE_SO_NOMEIA_O_EDGE}


def _o_jogo(tmp_path: Path, exe) -> Path:
    raiz = tmp_path / "Ficticio07Adventure"
    arquivo = raiz / "GameApp" / "Binaries" / "Win64" / "GameApp-Win64-Shipping.exe"
    arquivo.parent.mkdir(parents=True)
    arquivo.write_bytes(exe)
    return raiz


def _o_que_nasceu(evento) -> tuple[int, int, int, int]:
    _tamanho, barramento = struct.unpack("<HH", evento[260:264])
    vendor, produto, versao, _pais = struct.unpack("<IIII", evento[264:280])
    return vendor, produto, versao, barramento


@pytest.mark.parametrize("via", ["cabo", "radio"])
@pytest.mark.parametrize("jogador", JOGADORES)
def test_nenhum_caminho_do_pad_virtual_nasce_edge(gravador, tmp_path, jogador, via):
    from hefesto_dualsense4unix.broker import hidraw_broker as broker
    from hefesto_dualsense4unix.integrations.uinput_gamepad import FLAVORS

    blueprint = canonical_blueprint()
    identidade = f"{'aa:bb:cc' if via == 'cabo' else '02:fe:00'}:00:00:{jogador:02x}"
    pelo_molde = uhid_gamepad.UhidDualSense.for_flavor(
        "dualsense", player=jogador, blueprint=blueprint, identity=identidade)
    assert pelo_molde is not None
    assert _o_que_nasceu(pelo_molde._create2_event(blueprint["descriptor"])) == (
        VENDOR_SONY, 0x0CE6, 0x0111, 0x03), O_PAD_VESTE_SO_O_COMUM

    pad = uhid_gamepad.UhidDualSense(player=jogador, blueprint=blueprint, identity=identidade)
    try:
        assert pad.start() is True, f"plataforma.vpad do P{jogador} pelo {via}"
    finally:
        pad.stop()
    assert [(p["vendor"], p["product"]) for p in gravador.pedidos] == [(VENDOR_SONY, 0x0CE6)], (
        f"{O_PAD_VESTE_SO_O_COMUM}: o gadget do P{jogador} pediu {gravador.pedidos}")
    criado = Path(uhid_gamepad.UHID_NODE).read_bytes()
    assert _o_que_nasceu(criado[:280]) == (VENDOR_SONY, 0x0CE6, 0x0111, 0x03), (
        f"{O_PAD_VESTE_SO_O_COMUM}: o uhid do P{jogador} nasceu fora do comum")

    assert [p for _v, p in broker.PAD_USB_VESTIDOS] == [0x0CE6], O_PAD_VESTE_SO_O_COMUM
    assert FLAVORS["dualsense"]["product"] == 0x0CE6, O_PAD_VESTE_SO_O_COMUM


_A_MESA_MISTURADA = {1: "radio", 2: "cabo", 3: "radio", 4: "cabo"}


def _o_gadget_que_o_broker_monta(tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                 pedido: dict[str, Any], nome) -> dict[str, str | bytes]:
    from hefesto_dualsense4unix.broker import hidraw_broker as broker

    escritos: dict[str, str | bytes] = {}
    monkeypatch.setattr(broker, "_escrever_attr",
                        lambda caminho, valor: escritos.__setitem__(caminho, valor))

    def povoar(grupo):
        if grupo.endswith(nome):
            for filho in ("strings", "configs", "functions"):
                (Path(grupo) / filho).mkdir()

    raiz = tmp_path / "configfs"
    raiz.mkdir(exist_ok=True)
    descritor = bytes.fromhex(pedido["descritor"])
    par = (pedido["vendor"], pedido["product"])
    assert hashlib.sha256(descritor).hexdigest() in broker.PAD_USB_DESCRITORES_SHA256
    assert par in broker.PAD_USB_VESTIDOS
    broker.PadUsbOps(broker.RaizesDoPad(configfs=str(raiz)), povoar=povoar).montar(
        nome, pedido["serial"], descritor, "usbip-vudc.0", par)
    g = raiz / nome
    return {str(Path(c).relative_to(g)): v for c, v in escritos.items()}


_PELO_HIDRAW = "a:b1,b:b2,x:b0,y:b3,rightx:a2,righty:a5,lefttrigger:a3,righttrigger:a4"
_PELO_DRIVER = "a:b0,b:b1,x:b3,y:b2,rightx:a3,righty:a4,lefttrigger:a2,righttrigger:a5"
_DE_FABRICA = "a:b0,b:b1,x:b2,y:b3,rightx:a3,righty:a4,lefttrigger:a2,righttrigger:a5"
_A_TABELA_DO_SDL = (
    ("030000004c050000e60c000000000000", _PELO_HIDRAW),
    ("030000004c050000e60c000000010000", _PELO_HIDRAW),
    ("030000004c050000e60c000011010000", _PELO_HIDRAW),
    ("030000004c050000e60c000011810000", _PELO_DRIVER),
    ("030000005e0400008e02000000000000", _DE_FABRICA),
    ("030000005e0400008e02000003000000", _DE_FABRICA),
)


def _o_mapa_que_o_sdl_escolhe(barramento: int, vendor: int, produto: int, versao: int) -> str:
    guid = struct.pack("<8H", barramento, 0, vendor, 0, produto, 0, versao, 0).hex()
    do_par = [(g, m) for g, m in _A_TABELA_DO_SDL if g[:24] == guid[:24]]
    return next((m for g, m in do_par if g == guid), do_par[0][1])


def _a_versao_do_descritor_do_gadget() -> int:
    fonte = (ROOT / "assets/dkms/usb-f-hid/f_hid.c").read_text(encoding="utf-8")
    achados = re.findall(r"\.bcdHID\s*= cpu_to_le16\((0x[0-9a-f]+)\)", fonte)
    assert len(achados) == 1
    return int(achados[0], 16)


@pytest.mark.parametrize("via", ["cabo", "radio"])
@pytest.mark.parametrize("jogador", JOGADORES)
def test_o_sdl_sem_o_hidraw_acha_o_mapa_certo_do_nosso_pad(jogador, via):
    blueprint = canonical_blueprint()
    identidade = f"{'aa:bb:cc' if via == 'cabo' else '02:fe:00'}:00:00:{jogador:02x}"
    pad = uhid_gamepad.UhidDualSense(player=jogador, blueprint=blueprint, identity=identidade)
    vendor, produto, versao, barramento = _o_que_nasceu(
        pad._create2_event(blueprint["descriptor"]))
    pelo_gadget = _a_versao_do_descritor_do_gadget()
    for caminho, dita in (("uhid", versao), ("cabo virtual", pelo_gadget)):
        assert _o_mapa_que_o_sdl_escolhe(
            barramento, vendor, produto, dita | 0x8000) == _PELO_DRIVER, (
            f"P{jogador} pelo {via}, {caminho}: a versão {dita:#06x} troca os botões no SDL")
    for sem_entrada in (0x0100, 0x0101):
        assert _o_mapa_que_o_sdl_escolhe(
            barramento, vendor, produto, sem_entrada | 0x8000) == _PELO_HIDRAW


def test_a_mascara_xbox_diz_a_versao_que_o_sdl_conhece():
    from hefesto_dualsense4unix.integrations import uinput_gamepad

    assert _o_mapa_que_o_sdl_escolhe(
        0x03, XBOX360_VENDOR, XBOX360_PRODUCT, uinput_gamepad.DEVICE_VERSION) == _DE_FABRICA
    assert uinput_gamepad.DEVICE_VERSION == 0x0003


@pytest.mark.parametrize("ordem", [(1, 2, 3, 4), (4, 3, 2, 1), (3, 1, 4, 2)])
def test_o_dualsense_pelo_radio_chega_ao_jogo_como_o_comum_no_cabo(
    gravador, tmp_path, monkeypatch,
    ordem,
):
    blueprint = canonical_blueprint()
    vistos: dict[int, list[tuple[int, int, int, int]]] = {j: [] for j in ordem}
    gadgets: dict[int, list[dict[str, str | bytes]]] = {j: [] for j in ordem}
    volta = (*ordem, ordem[0])
    for vez, jogador in enumerate(volta):
        via = _A_MESA_MISTURADA[jogador]
        identidade = f"{'aa:bb:cc' if via == 'cabo' else '02:fe:00'}:00:00:{jogador:02x}"
        pedidos_antes = len(gravador.pedidos)
        pad = uhid_gamepad.UhidDualSense(player=jogador, blueprint=blueprint, identity=identidade)
        try:
            assert pad.start() is True
        finally:
            pad.stop()
        novos = gravador.pedidos[pedidos_antes:]
        assert len(novos) == 1
        gadgets[jogador].append(
            _o_gadget_que_o_broker_monta(tmp_path, monkeypatch, novos[0], f"hefesto-pad-{vez}"))
        criado = Path(uhid_gamepad.UHID_NODE).read_bytes()[:280]
        assert criado[4:132].rstrip(b"\0").decode().endswith(f"(Hefesto P{jogador})")
        vistos[jogador].append(_o_que_nasceu(criado))
    for jogador in ordem:
        via = _A_MESA_MISTURADA[jogador]
        for nasceu in vistos[jogador]:
            assert nasceu == (VENDOR_SONY, 0x0CE6, 0x0111, uhid_gamepad.BUS_USB), (
                f"{O_PAD_VESTE_SO_O_COMUM}: o uhid do P{jogador} pelo {via} chegou como {nasceu}")
        for gadget in gadgets[jogador]:
            assert (gadget["idVendor"], gadget["idProduct"]) == ("0x054c", "0x0ce6"), (
                f"{O_PAD_VESTE_SO_O_COMUM}: o gadget do P{jogador} pelo {via}")
            assert gadget["bcdUSB"] == "0x0200"
            assert gadget["strings/0x409/product"] == "DualSense Wireless Controller"
            descritor = gadget["functions/hid.usb0/report_desc"]
            assert isinstance(descritor, bytes)
            assert hashlib.sha256(descritor).hexdigest() == SHA_DO_DESCRITOR
    assert len(vistos[ordem[0]]) == 2


@pytest.mark.parametrize("jogador", JOGADORES)
def test_o_pad_virtual_e_o_comum_de_hoje(jogador):
    blueprint = canonical_blueprint()
    pad = uhid_gamepad.UhidDualSense.for_flavor(
        "dualsense", player=jogador, blueprint=blueprint,
        identity=f"aa:bb:cc:00:00:{jogador:02x}")
    assert pad is not None
    evento = pad._create2_event(blueprint["descriptor"])
    nome = evento[4:132].rstrip(b"\0").decode()
    tamanho = struct.unpack("<H", evento[260:262])[0]
    descritor = evento[280:280 + tamanho]

    assert nome == f"DualSense Wireless Controller (Hefesto P{jogador})"
    assert evento[132:196].rstrip(b"\0") == b"hefesto-vpad"
    assert (tamanho, hashlib.sha256(descritor).hexdigest()) == (289, SHA_DO_DESCRITOR)
    for numero, sha in SHA_DOS_FEATURES.items():
        assert hashlib.sha256(blueprint["features"][numero]).hexdigest() == sha, hex(numero)


@pytest.mark.parametrize("vpads", [1, 2, 4])
def test_a_env_do_pad_e_a_do_comum(vpads):
    base: dict[str, Any] = {"native_mode": False, "emulation_enabled": True, "flavor": "dualsense",
                            "backends": ["uhid"] * vpads, "fisicos": vpads}

    assert le.compose_env(**base) == ENV_DO_COMUM, O_PAD_VESTE_SO_O_COMUM


@pytest.mark.parametrize("mascara", ["dualsense", "xbox"])
@pytest.mark.parametrize("muda, vai", [
    ({}, True),
    ({"native_mode": True}, False),
    ({"emulation_enabled": False}, False),
    ({"backends": []}, False),
    ({"backends": ["uhid"] * 3}, False),
])
def test_a_saida_do_proton_para_o_fisico_so_sai_com_todos_cobertos(mascara, muda, vai):
    base: dict[str, Any] = {"native_mode": False, "emulation_enabled": True, "flavor": mascara,
                            "backends": ["uhid"] * 4, "fisicos": 4}
    env = le.compose_env(**{**base, **muda})
    assert env.get("PROTON_DUALSENSE_BT_HAPTICS") == ("0" if vai else None)


@pytest.mark.parametrize("nativos", [[], ["de antes"]])
def test_o_ambiente_padrao_guarda_a_saida_do_proton_para_o_perfil_nativo(monkeypatch, nativos):
    modo = le.ModoAntecipado(native=False, emulacao=True, mascara="dualsense",
                             backends=("uhid",), motivo="teste", fisicos=1)
    monkeypatch.setattr(le, "_load_profiles", lambda _leitor: [])
    monkeypatch.setattr(le, "_nativos_fora_da_antecipacao", lambda _perfis: nativos)
    foto = SimpleNamespace(modo_do_computador=None, modo_vivo=modo, externos=(), leitor=None)
    env, _estado = le._o_ambiente_padrao(foto)
    assert env.get("PROTON_DUALSENSE_BT_HAPTICS") == (None if nativos else "0")


def _perfil_do_ficticio07() -> Profile:
    return Profile(
        name="Ficticio07",
        match=MatchCriteria(window_class=[f"steam_app_{FICTICIO07}"]),
        priority=80,
        mode=ProfileModeConfig(kind="gamepad", gamepad_flavor="dualsense"),
    )


def _daemon_uhid() -> SimpleNamespace:
    return SimpleNamespace(
        is_native_mode=lambda: False,
        config=SimpleNamespace(gamepad_emulation_enabled=True, gamepad_flavor="dualsense"),
        _gamepad_device=SimpleNamespace(backend="uhid"),
        _coop_manager=None,
        controller=SimpleNamespace(),
    )


@pytest.mark.parametrize("jogo", sorted(_OS_JOGOS_QUE_PEDIAM_O_EDGE))
def test_o_jogo_que_pedia_o_edge_recebe_o_comum(tmp_path, monkeypatch, jogo):
    from hefesto_dualsense4unix.integrations import prontuario_dos_jogos

    pasta = tmp_path / "launch_env"
    pasta.mkdir()
    raiz = _o_jogo(tmp_path, _OS_JOGOS_QUE_PEDIAM_O_EDGE[jogo])
    agora = dt.datetime(2026, 10, 22, 20, 7, 16)
    monkeypatch.setattr(le, "launch_env_dir", lambda ensure=False: pasta)
    monkeypatch.setattr(le, "_ESCREVENTE", None)
    monkeypatch.setattr(le, "_dt", SimpleNamespace(datetime=SimpleNamespace(now=lambda: agora)))
    monkeypatch.setattr(le, "_receitas_dos_jogos", dict)
    monkeypatch.setattr(le, "_device_ks_nos_lancadores", dict)
    monkeypatch.setattr(le, "steam_input_appids", lambda path=None: set())
    monkeypatch.setattr(le, "_steam_profiles", lambda d: [(FICTICIO07, _perfil_do_ficticio07())])
    monkeypatch.setattr(cura_por_estrada, "curar_todas_as_estradas", lambda **k: [])
    monkeypatch.setattr(prontuario_dos_jogos, "jogos_instalados",
                        lambda home=None, **k: [(str(FICTICIO07), "Ficticio07", raiz)])

    le.materialize_launch_env(_daemon_uhid())

    texto = (pasta / f"steam_app_{FICTICIO07}.env").read_text(encoding="utf-8")
    valores = dict(
        linha.split("=", 1) for linha in texto.splitlines() if linha and not linha.startswith("#"))
    assert valores == ENV_DO_COMUM, f"{O_PAD_VESTE_SO_O_COMUM}: o jogo {jogo} mudou a env"
    nomes = sorted(p.name for p in pasta.iterdir())
    assert nomes == ["default.env", f"steam_app_{FICTICIO07}.env"]
    for nome in nomes:
        escrito = (pasta / nome).read_text(encoding="utf-8").lower()
        assert "0df2" not in escrito, f"{O_PAD_VESTE_SO_O_COMUM}: o jogo {jogo} vestiu o Edge"


O_FISICO_FICA_FORA_DO_JOGO = (
    "plataforma.vpad.modelo: com o pad e o físico no mesmo 054c:0ce6, o físico some do jogo pelo "
    "broker e pela regra do nó, nunca pelo par (D-2212-O-PAD-VIRTUAL-VESTE-SO-O-DUALSENSE-COMUM)"
)


_O_FISICO_DA_MESA = {1: ("radio", "0CE6"), 2: ("cabo", "0CE6"), 3: ("radio", "0DF2"), 4: ("cabo", "0DF2")}


_O_BROKER_DE_PE = "/run/hefesto-hidraw-broker/broker.sock"


_A_MARCA_DO_RENASCE = "/run/hefesto-hidraw-broker/renasce-fechado/$id"


_O_ADAPTADOR = "aa:bb:cc:00:00:01"


@dataclass
class _NoNaMesa:
    quem: str
    hid: str
    pai: str
    uevent: dict[str, str]
    nos: list[Any]


def _os_nos(hid, base, pais: list[Any], n, nome) -> list[Any]:
    from tests.unit import apoio_o_fisico_nasce_escondido_em_qualquer_maquina as udev

    do_hid = [udev.Elo(hid, "hid", "playstation"), *pais]
    nos = [udev.Aparelho(f"{base}/{hid}/hidraw/hidraw{n}", do_hid)]
    for k, (sufixo, especie) in enumerate(((" ", "ID_INPUT_JOYSTICK"),
                                           (" Motion Sensors", "ID_INPUT_ACCELEROMETER"),
                                           (" Touchpad", "ID_INPUT_TOUCHPAD"))):
        entrada = udev.Elo(f"input{10 * n + k}", "input", "",
                           {"id/vendor": "054c", "name": f"{nome}{sufixo}".rstrip()})
        kernels = [f"event{10 * n + k}", *([f"js{n}"] if k == 0 else [])]
        nos += [udev.Aparelho(f"{base}/{hid}/input/input{10 * n + k}/{kernel}", [entrada, *do_hid],
                              env={especie: "1"}, subsistema="input") for kernel in kernels]
    return nos


def _o_fisico_na_mesa(jogador, via, pid, n) -> _NoNaMesa:
    from tests.unit import apoio_o_fisico_nasce_escondido_em_qualquer_maquina as udev

    nome = "DualSense Edge Wireless Controller" if pid == "0DF2" else "DualSense Wireless Controller"
    controle = f"aa:bb:cc:00:01:{jogador:02x}"
    quem = f"P{jogador} {nome} pelo {via}"
    if via == "radio":
        hid = f"0005:054C:{pid}.{n:04X}"
        base = "/devices/virtual/misc/uhid"
        uevent = {"HID_ID": f"0005:0000054C:0000{pid}", "HID_PHYS": _O_ADAPTADOR,
                  "HID_UNIQ": controle}
        return _NoNaMesa(quem, hid, f"{base}/{hid}", uevent, _os_nos(hid, base, [], n, nome))
    hid = f"0003:054C:{pid}.{n:04X}"
    porta = f"3-{jogador}"
    base = f"/devices/pci0000:00/0000:00:08.1/0000:0c:00.3/usb3/{porta}/{porta}:1.3"
    pais = [udev.Elo(f"{porta}:1.3", "usb", "usbhid"),
            udev.Elo(porta, "usb", "usb", {"idVendor": "054c", "idProduct": pid.lower()}),
            udev.Elo("usb3", "usb", "usb", {"idVendor": "1d6b", "idProduct": "0003"})]
    uevent = {"HID_ID": f"0003:0000054C:0000{pid}", "HID_PHYS": f"usb-0000:0c:00.3-{jogador}/input3",
              "HID_UNIQ": controle}
    return _NoNaMesa(quem, hid, f"{base}/{hid}", uevent, _os_nos(hid, base, pais, n, nome))


def _os_pads_na_mesa(raiz: Path, jogador, n) -> list[_NoNaMesa]:
    from hefesto_dualsense4unix.core.numeros_da_sony import HID_PHYS_DO_PAD
    from tests.unit import apoio_o_fisico_nasce_escondido_em_qualquer_maquina as udev

    mac = uhid_gamepad.vpad_mac(f"aa:bb:cc:00:01:{jogador:02x}", jogador)
    serial = pad_usb.serial_do_pad(mac)
    porta = f"9-{jogador}"
    base = f"/devices/platform/vhci_hcd.0/usb9/{porta}/{porta}:1.0"
    (raiz / base.strip("/")).parent.mkdir(parents=True, exist_ok=True)
    (raiz / base.strip("/")).parent.joinpath("serial").write_text(serial + "\n", encoding="utf-8")
    pais = [udev.Elo(f"{porta}:1.0", "usb", "usbhid"),
            udev.Elo(porta, "usb", "usb", {"idVendor": "054c", "idProduct": "0ce6", "serial": serial}),
            udev.Elo("usb9", "usb", "usb", {"idVendor": "1d6b", "idProduct": "0002"}),
            udev.Elo("vhci_hcd.0", "platform", "vhci_hcd")]
    nome = "DualSense Wireless Controller"
    gadget = f"0003:054C:0CE6.{n:04X}"
    de_reserva = f"0003:054C:0CE6.{n + 1:04X}"
    return [
        _NoNaMesa(f"o gadget do P{jogador}", gadget, f"{raiz}{base}/{gadget}",
                  {"HID_ID": "0003:0000054C:00000CE6", "HID_PHYS": f"usb-vhci_hcd.0-{jogador}/input0",
                   "HID_UNIQ": ""},
                  _os_nos(gadget, base, pais, n, nome)),
        _NoNaMesa(f"o uhid de reserva do P{jogador}", de_reserva,
                  f"/devices/virtual/misc/uhid/{de_reserva}",
                  {"HID_ID": "0003:0000054C:00000CE6", "HID_PHYS": HID_PHYS_DO_PAD, "HID_UNIQ": mac},
                  _os_nos(de_reserva, "/devices/virtual/misc/uhid", [], n + 1,
                          f"{nome} (Hefesto P{jogador})")),
    ]


@pytest.mark.parametrize("marca", [False, True], ids=["sem-marca", "com-marca"])
@pytest.mark.parametrize("maquina", ["as-duas", "nenhuma", "arch-so-steam"])
@pytest.mark.parametrize("ordem", [(1, 2, 3, 4), (4, 3, 2, 1), (3, 1, 4, 2)])
def test_o_fisico_fica_fora_do_jogo_com_o_pad_no_mesmo_par(tmp_path, ordem, maquina, marca):
    from tests.unit import apoio_o_fisico_nasce_escondido_em_qualquer_maquina as udev

    raiz = udev.montar(tmp_path / "udev", terceiros=udev.TERCEIROS_POR_MAQUINA[maquina])
    existentes = {_O_BROKER_DE_PE, *([_A_MARCA_DO_RENASCE] if marca else [])}
    radio = tmp_path / "bluetooth" / "hci0"
    radio.mkdir(parents=True)
    (radio / "address").write_text(_O_ADAPTADOR + "\n", encoding="ascii")
    fisicos: list[_NoNaMesa] = []
    pads: list[_NoNaMesa] = []
    for vez, jogador in enumerate((*ordem, ordem[0])):
        via, pid = _O_FISICO_DA_MESA[jogador]
        if vez == len(ordem):
            via = "cabo" if via == "radio" else "radio"
        fisicos.append(_o_fisico_na_mesa(jogador, via, pid, 3 * vez + 1))
        pads += _os_pads_na_mesa(tmp_path / "sysfs", jogador, 3 * vez + 2)

    for acao in ("add", "change"):
        for fisico in fisicos:
            for no in fisico.nos:
                no = udev.Aparelho(no.devpath, no.pais, acao=acao, env=dict(no.env),
                                   subsistema=no.subsistema)
                fechado, motivo = udev._fechado(udev.rodar(no, raiz, existentes=existentes))
                assert fechado, f"{O_FISICO_FICA_FORA_DO_JOGO}: {fisico.quem}, {no.kernel}: {motivo}"
        for pad in pads:
            for no in pad.nos:
                no = udev.Aparelho(no.devpath, no.pais, acao=acao, env=dict(no.env),
                                   subsistema=no.subsistema)
                aberto = udev.rodar(no, raiz, existentes=existentes)
                assert aberto.acl_da_sessao

    for fisico in fisicos:
        assert broker._pai_hid_e_dualsense_fisico(
            fisico.pai, fisico.uevent, sys_class_bluetooth=str(radio.parent)
        ), f"{O_FISICO_FICA_FORA_DO_JOGO}: o broker não esconderia {fisico.quem}"
    for pad in pads:
        assert not broker._pai_hid_e_dualsense_fisico(
            pad.pai, pad.uevent, sys_class_bluetooth=str(radio.parent)
        ), f"{O_FISICO_FICA_FORA_DO_JOGO}: o broker esconderia {pad.quem} como se fosse o físico"

    env = le.compose_env(native_mode=False, emulation_enabled=True, flavor="dualsense",
                         backends=["uhid"] * len(ordem), fisicos=len(ordem))
    assert env.get("SDL_GAMECONTROLLER_IGNORE_DEVICES") == "0x28de/0x11ff", (
        f"{O_FISICO_FICA_FORA_DO_JOGO}: o SDL perde o pad junto com o físico, ou vê o da Steam: {env}")
    assert "PROTON_DISABLE_HIDRAW" not in env, (
        f"{O_FISICO_FICA_FORA_DO_JOGO}: o Proton perde o hidraw do pad junto com o do físico")


def test_o_gravador_nao_le_a_funcao_hid_da_maquina(monkeypatch, request):
    from hefesto_dualsense4unix.integrations import pad_usb

    de_fabrica = (pad_usb.MARCA_SEM_A_QUAL_O_JOGO_CAI,)

    def medir(*_a):
        pad_usb._MARCAS_QUE_FALTAM[0] = de_fabrica
        return False

    monkeypatch.setattr(pad_usb, "medir_a_marca_do_f_hid", medir)
    monkeypatch.setattr(pad_usb, "_MARCAS_QUE_FALTAM", [de_fabrica])
    gravador = request.getfixturevalue("gravador")
    pad = uhid_gamepad.UhidDualSense(
        player=1, blueprint=canonical_blueprint(), identity="aa:bb:cc:00:00:01")
    try:
        assert pad.start() is True
    finally:
        pad.stop()
    assert len(gravador.pedidos) == 1


@pytest.mark.parametrize("jogador", JOGADORES)
def test_o_pad_pede_o_gadget_do_comum(gravador, jogador):
    pad = uhid_gamepad.UhidDualSense(
        player=jogador, blueprint=canonical_blueprint(),
        identity=f"aa:bb:cc:00:00:{jogador:02x}")
    try:
        assert pad.start() is True
    finally:
        pad.stop()

    assert [(p["vendor"], p["product"]) for p in gravador.pedidos] == [(VENDOR_SONY, 0x0CE6)]


def test_o_que_o_jogo_escreve_chega_ao_controle(fake_uhid):
    sinks = _Sinks()
    pad, relogio = _pad_em_sessao(fake_uhid, **sinks.kwargs())
    fake_uhid.reads.append(_output_event(_edge_report(flag0=0x03, weak=0x40, strong=0xC0)))
    fake_uhid.reads.append(_output_event(_edge_report(
        flag0=0x0C, flag1=0x14, trigger_r=_BLOCO_R, trigger_l=_BLOCO_L,
        rgb=(0, 0, 255), player_mask=0x04)))

    pad.pump_ff()
    relogio.t += 1.0
    pad.pump_ff()

    assert sinks.rumbles == [(0x40, 0xC0)]
    assert sorted(sinks.triggers) == [("left", _BLOCO_L), ("right", _BLOCO_R)]
    assert sinks.cores == [(0, 0, 255)]
    assert sinks.players == [(False, False, True, False, False)]


MASCARAS_V20 = pytest.mark.parametrize("mascara", ["dualsense", "xbox"])


VIAS = pytest.mark.parametrize("via", ["usb", "bt"])


NEUTRO = {"lx": 128, "ly": 128, "rx": 128, "ry": 128, "l2": 0, "r2": 0}


QUADRO_DO_DUALSENSE = {"lx": 7, "ly": 128, "rx": 128, "ry": 128, "l2": 0, "r2": 0}


class _Backend(SimpleNamespace):
    def set_o_p1_com_o_de_fora(self, pergunta):
        self.p1_com_o_de_fora = pergunta

    def set_primary_change_observer(self, fn):
        self.observador = fn


def _mesa_com_o_pro(
    monkeypatch: pytest.MonkeyPatch, mascara, *, jogo
) -> tuple[CoopManager, Any, dict[str, str]]:
    dualsenses: dict[str, str] = {}
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.discover_dualsense_evdevs",
        lambda: dict(dualsenses),
    )
    pad: Any = _PadDoP1()
    pad.flavor = mascara
    daemon: Any = _daemon(_Broker())
    daemon.config.gamepad_flavor = mascara
    daemon._gamepad_device = pad
    daemon.display_authority = "game" if jogo else "daemon"
    daemon.controller = _Backend(
        primary_uniq=None,
        _evdev=SimpleNamespace(_device_path=None),
        is_connected=lambda: bool(dualsenses),
    )
    mgr = CoopManager(daemon)
    daemon._coop_manager = mgr
    mgr.sync()
    mgr.sync(force=True)
    assert mgr.o_de_fora_no_p1() is mgr._players[PRO]
    return mgr, pad, dualsenses


def _chega_o_dualsense(mgr: CoopManager, dualsenses: dict[str, str]):
    ctrl: Any = mgr._daemon.controller
    dualsenses[P1] = "/dev/input/event20"
    if not ctrl.p1_com_o_de_fora():
        ctrl.primary_uniq = P1
        ctrl.observador(None, P1)


@pytest.mark.usefixtures("config_isolado")
class TestOBackendDeixaOPostoComODeFora:
    @VIAS
    def test_o_dualsense_que_chega_nao_senta_no_posto_enquanto_o_de_fora_segue(
        self, monkeypatch, via
    ):
        relogio = Relogio()
        ensaio = MesaDoJogo(monkeypatch, relogio=relogio, tempo=relogio, jogo=True)
        segue = [True]
        ensaio.inst.set_o_p1_com_o_de_fora(lambda: segue[0])
        ensaio.mesa.sentar(UNIQS[0], transporte=via)
        ensaio.connect()
        ensaio.inst.seguir_a_carta()

        assert ensaio.inst.primary_uniq is None
        assert ensaio.inst.read_state().connected

        segue[0] = False
        ensaio.inst.seguir_a_carta()
        assert ensaio.inst.primary_uniq == UNIQS[0]

    @VIAS
    def test_o_dualsense_deposto_que_volta_nao_retoma_o_posto_do_de_fora(self, monkeypatch, via):
        relogio = Relogio()
        ensaio = MesaDoJogo(monkeypatch, relogio=relogio, tempo=relogio, jogo=True)
        segue = [False]
        ensaio.inst.set_o_p1_com_o_de_fora(lambda: segue[0])
        ensaio.mesa.sentar(UNIQS[0], transporte=via)
        ensaio.connect()
        ensaio.inst.seguir_a_carta()
        assert ensaio.inst.primary_uniq == UNIQS[0]

        ensaio.mesa.levantar(UNIQS[0])
        ensaio.connect()
        segue[0] = True
        relogio.avancar(5.0)
        ensaio.mesa.sentar(UNIQS[0], transporte=via)
        ensaio.connect()
        ensaio.inst.seguir_a_carta()
        assert ensaio.inst.primary_uniq is None
        assert ensaio.inst.read_state().connected

        segue[0] = False
        ensaio.inst.seguir_a_carta()
        assert ensaio.inst.primary_uniq == UNIQS[0]


@pytest.mark.usefixtures("mesa_v2")
class TestComOJogoQuemJogaFicaNoLugar:
    @MASCARAS_V20
    def test_o_pro_segue_no_p1_e_o_dualsense_senta_no_p2(self, monkeypatch, mascara):
        mgr, pad, dualsenses = _mesa_com_o_pro(monkeypatch, mascara, jogo=True)
        pro = mgr._players[PRO]

        _chega_o_dualsense(mgr, dualsenses)
        mgr.sync(force=True)
        mgr.forward_all()

        daemon: Any = mgr._daemon
        assert daemon.controller.primary_uniq is None
        assert pro.no_p1 and pro.vpad is pad and pro.player_index == 1
        assert mgr._players[P1].player_index == 2 and mgr._players[P1].vpad is not pad
        assert coop_mod.o_p1_e_do_de_fora(mgr._daemon)

    @MASCARAS_V20
    def test_o_despacho_do_posto_vazio_nao_pisa_no_pro(self, monkeypatch, mascara):
        mgr, _pad, dualsenses = _mesa_com_o_pro(monkeypatch, mascara, jogo=True)
        _chega_o_dualsense(mgr, dualsenses)
        mgr.sync(force=True)
        pisou: list[str] = []

        def _apertos(*_a) -> tuple[frozenset[str], frozenset[str]]:
            pisou.append("despacho")
            return frozenset(), frozenset()

        monkeypatch.setattr(gamepad_mod, "_apertos_do_primario", _apertos)
        for nome in ("_avisar_troca_de_modo", "bater_a_vibracao", "_bater_os_eventos_do_jogo"):
            monkeypatch.setattr(gamepad_mod, nome, lambda _d: None)

        gamepad_mod.dispatch_gamepad(mgr._daemon, SimpleNamespace(), frozenset())

        assert pisou == []

    @MASCARAS_V20
    def test_sem_jogo_a_carta_manda(self, monkeypatch, mascara):
        mgr, pad, dualsenses = _mesa_com_o_pro(monkeypatch, mascara, jogo=False)
        pro = mgr._players[PRO]

        _chega_o_dualsense(mgr, dualsenses)
        mgr.sync(force=True)

        daemon: Any = mgr._daemon
        assert daemon.controller.primary_uniq == P1
        assert not pro.no_p1 and pro.vpad is not pad and pro.player_index >= 2

    @MASCARAS_V20
    def test_o_jogo_que_fecha_devolve_a_carta(self, monkeypatch, mascara):
        mgr, pad, dualsenses = _mesa_com_o_pro(monkeypatch, mascara, jogo=True)
        pro = mgr._players[PRO]
        _chega_o_dualsense(mgr, dualsenses)
        mgr.sync(force=True)

        daemon: Any = mgr._daemon
        daemon.display_authority = "daemon"
        ctrl = daemon.controller
        assert not ctrl.p1_com_o_de_fora()
        ctrl.primary_uniq = P1
        ctrl.observador(None, P1)
        mgr.sync(force=True)

        assert not pro.no_p1 and pro.vpad is not pad and pro.player_index >= 2


@pytest.mark.usefixtures("mesa_v2")
class TestOQuadroNeutroVemAntes:
    @MASCARAS_V20
    def test_nenhum_neutro_depois_do_primeiro_quadro_do_dualsense(self, monkeypatch, mascara):
        mgr, pad, dualsenses = _mesa_com_o_pro(monkeypatch, mascara, jogo=False)
        pad.analogicos.clear()

        _chega_o_dualsense(mgr, dualsenses)
        pad.forward_analog(**QUADRO_DO_DUALSENSE)
        mgr.forward_all()
        mgr.sync(force=True)
        mgr.forward_all()

        assert QUADRO_DO_DUALSENSE in pad.analogicos
        depois = pad.analogicos[pad.analogicos.index(QUADRO_DO_DUALSENSE) + 1 :]
        assert NEUTRO not in depois
        assert NEUTRO in pad.analogicos[: pad.analogicos.index(QUADRO_DO_DUALSENSE)]


RANK_DO_PRO = 2


P3_V20 = "aabbcc000005"


def _registro(relogio: Relogio, outros: tuple[str, ...]) -> ControllerIdentityRegistry:
    registro = ControllerIdentityRegistry(clock=relogio)
    registro.slot_for(P1)
    registro.set_external_reserve_provider(lambda: {RANK_DO_PRO})
    registro.set_external_presence_provider(lambda: {RANK_DO_PRO})
    for uniq in outros:
        registro.slot_for(uniq)
    registro.sync_connected([P1, *outros])
    assert registro.posto_na_fila(P1) == 1
    return registro


def _o_prazo_passa(relogio: Relogio):
    relogio.avancar(prazo_do_lugar_guardado() + 1.0)


@pytest.mark.usefixtures("mesa_v2", "config_isolado")
class TestOP1VagoSoDepoisDoPrazo:
    @MASCARAS_V20
    def test_o_pro_do_p2_assume_o_p1_quando_o_lugar_vence(self, monkeypatch, mascara):
        mgr, pad, dualsenses, registro, relogio = _mesa_com_o_dualsense_no_p1(
            monkeypatch, mascara, jogo=False
        )
        pro = mgr._players[PRO]
        proprio: Any = pro.vpad
        proprio.flavor = mascara

        _o_dualsense_sai(mgr, dualsenses, registro)
        relogio.avancar(prazo_do_lugar_guardado() - 1.0)
        for _ in range(3):
            mgr.sync(force=True)
        assert pro.vpad is proprio and not pro.no_p1
        assert mgr.o_de_fora_no_p1() is None

        relogio.avancar(2.0)
        mgr.sync(force=True)
        assert pro.no_p1 and pro.vpad is pad and pro.player_index == 1
        assert mgr.numeros_de_jogador()[PRO] == 1

    @MASCARAS_V20
    def test_com_o_jogo_o_prazo_para_e_so_o_renumerar_solta_o_p1(self, monkeypatch, mascara):
        mgr, pad, dualsenses, registro, relogio = _mesa_com_o_dualsense_no_p1(
            monkeypatch, mascara, jogo=True
        )
        pro = mgr._players[PRO]
        proprio: Any = pro.vpad
        proprio.flavor = mascara

        _o_dualsense_sai(mgr, dualsenses, registro)
        for _ in range(3):
            _o_prazo_passa(relogio)
            mgr.sync(force=True)
        assert pro.vpad is proprio and not pro.no_p1

        registro.soltar_os_lugares_guardados()
        mgr.sync(force=True)
        assert pro.no_p1 and pro.vpad is pad and pro.player_index == 1

    @MASCARAS_V20
    def test_o_guardado_de_outro_numero_nao_segura_o_p1(self, monkeypatch, mascara):
        mgr, pad, dualsenses, registro, relogio = _mesa_com_o_dualsense_no_p1(
            monkeypatch, mascara, jogo=False, outros=(P3_V20,)
        )
        pro = mgr._players[PRO]
        proprio: Any = pro.vpad
        proprio.flavor = mascara

        _o_dualsense_sai(mgr, dualsenses, registro, ficam=(P3_V20,))
        relogio.avancar(prazo_do_lugar_guardado() - 5.0)
        registro.sync_connected([])
        relogio.avancar(6.0)
        mgr.sync(force=True)

        assert registro.guardados().keys() == {P3_V20}
        assert pro.no_p1 and pro.vpad is pad and pro.player_index == 1

    @MASCARAS_V20
    def test_o_registro_que_nao_responde_segura_o_p1(self, monkeypatch, mascara):
        mgr, pad, dualsenses, registro, relogio = _mesa_com_o_dualsense_no_p1(
            monkeypatch, mascara, jogo=False
        )
        pro = mgr._players[PRO]
        proprio: Any = pro.vpad
        proprio.flavor = mascara
        _o_dualsense_sai(mgr, dualsenses, registro)
        _o_prazo_passa(relogio)

        calado = [True]
        de_verdade = registro.o_lugar_1_espera

        def _ilegivel():
            if calado[0]:
                raise RuntimeError("registro ocupado")
            return de_verdade()

        monkeypatch.setattr(registro, "o_lugar_1_espera", _ilegivel)
        mgr.sync(force=True)
        assert pro.vpad is proprio and not pro.no_p1

        calado[0] = False
        mgr.sync(force=True)
        assert pro.no_p1 and pro.vpad is pad and pro.player_index == 1

    @MASCARAS_V20
    def test_quem_espera_fora_da_mesa_nao_senta_no_p1_vago(self, monkeypatch, mascara):
        mgr, pad, dualsenses, registro, relogio = _mesa_com_o_dualsense_no_p1(
            monkeypatch, mascara, jogo=False
        )
        pro = mgr._players[PRO]
        proprio: Any = pro.vpad
        paradas: list[str] = []
        proprio.stop = lambda: paradas.append("parou")
        _o_dualsense_sai(mgr, dualsenses, registro)
        _o_prazo_passa(relogio)
        assert not registro.o_lugar_1_espera()

        pro.a_espera = True
        mgr._sentar_o_de_fora_no_p1(True)
        assert not pro.no_p1 and pro.vpad is proprio and paradas == []
        assert mgr.o_de_fora_no_p1() is None and pad is not proprio

        pro.a_espera = False
        mgr._sentar_o_de_fora_no_p1(True)
        assert pro.no_p1 and pro.vpad is pad and paradas == ["parou"]


def _o_dualsense_sai(
    mgr: CoopManager,
    dualsenses: dict[str, str],
    registro: ControllerIdentityRegistry,
    ficam: tuple[str, ...] = (),
):
    daemon: Any = mgr._daemon
    dualsenses.clear()
    daemon.controller.primary_uniq = None
    registro.sync_connected(list(ficam))
    assert registro.o_lugar_1_espera()


def _mesa_com_o_dualsense_no_p1(
    monkeypatch: pytest.MonkeyPatch,
    mascara,
    *,
    jogo,
    outros: tuple[str, ...] = (),
) -> tuple[CoopManager, Any, dict[str, str], ControllerIdentityRegistry, Relogio]:
    dualsenses = {P1: "/dev/input/event20"}
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.discover_dualsense_evdevs",
        lambda: dict(dualsenses),
    )
    pad: Any = _PadDoP1()
    pad.flavor = mascara
    daemon: Any = _daemon(_Broker())
    daemon.config.gamepad_flavor = mascara
    daemon._gamepad_device = pad
    daemon.display_authority = "game" if jogo else "daemon"
    daemon.controller.is_connected = lambda: bool(dualsenses)
    relogio = Relogio()
    registro = _registro(relogio, outros)
    daemon.identity_registry = registro
    mgr = CoopManager(daemon)
    daemon._coop_manager = mgr
    mgr.sync()
    mgr.sync(force=True)
    assert mgr._players[PRO].vpad is not pad and mgr._players[PRO].player_index == 2
    return mgr, pad, dualsenses, registro, relogio


@pytest.mark.usefixtures("mesa_v2", "config_isolado")
class TestOP1GuardadoNaoSeTomaNaVolta:
    @MASCARAS_V20
    @pytest.mark.parametrize("jogo", [False, True], ids=["sem-jogo", "com-jogo"])
    def test_o_pro_que_volta_com_o_p1_guardado_senta_no_pad_proprio(
        self, monkeypatch, mascara, jogo
    ):
        mgr, pad, dualsenses, registro, relogio = _mesa_com_o_dualsense_no_p1(
            monkeypatch, mascara, jogo=jogo
        )

        _o_dualsense_sai(mgr, dualsenses, registro)
        mgr._teardown_player(PRO)
        mgr.sync(force=True)
        pro = mgr._players[PRO]
        recriado: Any = pro.vpad
        if recriado is not None and recriado is not pad:
            recriado.flavor = mascara
        for _ in range(2):
            mgr.sync(force=True)
        assert not pro.no_p1 and pro.vpad is not None and pro.vpad is not pad
        assert mgr.o_de_fora_no_p1() is None

        proprio: Any = pro.vpad
        paradas: list[str] = []
        proprio.stop = lambda: paradas.append("parou")
        if jogo:
            registro.soltar_os_lugares_guardados()
        else:
            _o_prazo_passa(relogio)
        mgr.sync(force=True)
        assert pro.no_p1 and pro.vpad is pad and pro.player_index == 1
        assert paradas == ["parou"]


@pytest.mark.usefixtures("mesa_v2")
class TestOAvisoDoHotplugNaoDesmontaNinguem:
    @MASCARAS_V20
    def test_o_de_fora_que_espera_no_p1_sai_no_sync_e_nao_no_aviso(self, monkeypatch, mascara):
        mgr, _pad, dualsenses = _mesa_com_o_pro(monkeypatch, mascara, jogo=False)
        pro = mgr._players[PRO]
        pro.a_espera = True

        dualsenses[P1] = "/dev/input/event20"
        mgr.ceder_ao_primario(None, P1)
        assert mgr._players.get(PRO) is pro

        daemon: Any = mgr._daemon
        daemon.controller.primary_uniq = P1
        mgr.sync(force=True)
        assert mgr.o_de_fora_no_p1() is None


DS_1 = "aabbcc000001"


DS_2 = "aabbcc000002"


DS_3 = "aabbcc000003"


EXT_1 = "aabbcc0000fe"


EXT_2 = "aabbcc0000ff"


BOOT_V21 = "boot-teste-ilegivel"


@pytest.fixture
def casa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from hefesto_dualsense4unix.utils import xdg_paths

    alvo = tmp_path / "config"

    def _config_dir(ensure = False) -> Path:
        if ensure:
            alvo.mkdir(parents=True, exist_ok=True)
        return alvo

    monkeypatch.setattr(xdg_paths, "config_dir", _config_dir)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: BOOT_V21)
    monkeypatch.setattr(ei_mod, "_read_boot_id", lambda: BOOT_V21)
    for dono in (ControllerIdentityRegistry, ExternalIdentityRegistry):
        if not str(dono._path()).startswith(str(tmp_path)):
            pytest.exit("a régua ia escrever no config_dir de verdade", returncode=3)
    return alvo


def _arquivo_v21(casa: Path) -> Path:
    return casa / "controllers.json"


def _guardados(casa: Path) -> list[Path]:
    return sorted(p for p in casa.iterdir() if SUFIXO_DO_ILEGIVEL in p.name)


def _avisos(logs: Iterable[Mapping[str, Any]]) -> list[Any]:
    return [e["event"] for e in logs if e.get("log_level") == "warning"]


def _fila_no_disco_v21(casa: Path, kind) -> dict[str, int]:
    doc = json.loads(_arquivo_v21(casa).read_text(encoding="utf-8"))
    return {
        str(e["addr"]): int(e["rank"])
        for e in doc[id_mod.ORDER_FIELD]
        if isinstance(e, dict) and e.get("kind") == kind
    }


def _dualsense_grava(uniq) -> ControllerIdentityRegistry:
    r = ControllerIdentityRegistry()
    r.load()
    r.slot_for(uniq)
    r.sync_connected({uniq})
    return r


def _externo_grava(uniq) -> ExternalIdentityRegistry:
    r = ExternalIdentityRegistry()
    r.load()
    r.slot_for(uniq)
    r.sync_connected({uniq})
    return r


DONOS: list[tuple[str, Callable[[str], Any], str, str, str]] = [
    ("dualsense", _dualsense_grava, id_mod.KIND_DUALSENSE, DS_1, DS_2),
    ("externos", _externo_grava, id_mod.KIND_EXTERNAL, EXT_1, EXT_2),
]


DONO_IDS = [d[0] for d in DONOS]


def _a_escrita_seguinte(casa: Path, grava: Callable[[str], Any], uniq) -> list[Any]:
    with structlog.testing.capture_logs() as logs:
        grava(uniq)
    return _avisos(logs)


@pytest.mark.parametrize("dono", DONOS, ids=DONO_IDS)
def test_o_arquivo_truncado_avisa_e_o_original_fica_guardado_ao_lado(casa, dono):
    rotulo, grava, kind, primeiro, segundo = dono
    grava(primeiro)
    inteiro = _arquivo_v21(casa).read_text(encoding="utf-8")
    truncado = inteiro[: len(inteiro) // 2]
    _arquivo_v21(casa).write_text(truncado, encoding="utf-8")

    avisos = _a_escrita_seguinte(casa, grava, segundo)

    assert "identidade_ilegivel" in avisos, f"[{rotulo}] a carga não avisou: {avisos}"
    assert "identidade_ilegivel_guardado" in avisos, f"[{rotulo}] a escrita não avisou: {avisos}"
    guardados = _guardados(casa)
    assert len(guardados) == 1, (
        f"[{rotulo}] o original não ficou ao lado: {sorted(p.name for p in casa.iterdir())}"
    )
    assert guardados[0].name.startswith("controllers.json.ilegivel-")
    assert guardados[0].read_text(encoding="utf-8") == truncado
    assert _fila_no_disco_v21(casa, kind) == {segundo: 1}, (
        f"[{rotulo}] a fila nova não foi gravada"
    )


@pytest.mark.parametrize("dono", DONOS, ids=DONO_IDS)
@pytest.mark.parametrize(
    "bytes_ilegiveis",
    [b'["aabbcc000001", "dualsense"]', b"\xff\xfe\x00{", b"", b"null"],
    ids=["documento-lista", "bytes-sem-texto", "vazio", "null"],
)
def test_documento_que_nao_e_objeto_ou_nao_e_texto_fica_guardado(casa, dono, bytes_ilegiveis):
    _rotulo, grava, kind, primeiro, _segundo = dono
    casa.mkdir(parents=True, exist_ok=True)
    _arquivo_v21(casa).write_bytes(bytes_ilegiveis)

    avisos = _a_escrita_seguinte(casa, grava, primeiro)

    assert "identidade_ilegivel" in avisos
    assert [g.read_bytes() for g in _guardados(casa)] == [bytes_ilegiveis]
    assert _fila_no_disco_v21(casa, kind) == {primeiro: 1}


@pytest.mark.parametrize("dono", DONOS, ids=DONO_IDS)
def test_dois_ilegiveis_no_mesmo_segundo_nao_se_apagam(casa, monkeypatch, dono):
    _rotulo, grava, _kind, primeiro, _segundo = dono
    monkeypatch.setattr("time.strftime", lambda _fmt: "20261016-120000")
    casa.mkdir(parents=True, exist_ok=True)
    for conteudo in ("{um", "{dois"):
        _arquivo_v21(casa).write_text(conteudo, encoding="utf-8")
        grava(primeiro)

    assert sorted(g.read_text(encoding="utf-8") for g in _guardados(casa)) == ["{dois", "{um"]


@pytest.mark.parametrize("dono", DONOS, ids=DONO_IDS)
def test_sem_poder_guardar_o_ilegivel_nada_se_escreve(casa, monkeypatch, dono):
    _rotulo, grava, _kind, primeiro, _segundo = dono
    casa.mkdir(parents=True, exist_ok=True)
    _arquivo_v21(casa).write_text("{quebrado", encoding="utf-8")

    def _recusa(_caminho: Path) -> Path:
        raise PermissionError("somente leitura")

    monkeypatch.setattr(id_mod, "guardar_a_fila_ilegivel", _recusa)
    avisos = _a_escrita_seguinte(casa, grava, primeiro)

    assert "identidade_ilegivel_nao_guardado" in avisos
    assert _arquivo_v21(casa).read_text(encoding="utf-8") == "{quebrado"
    assert _guardados(casa) == []


@pytest.mark.parametrize("dono", DONOS, ids=DONO_IDS)
def test_o_arquivo_ausente_e_o_comeco_limpo_sem_aviso(casa, dono):
    _rotulo, grava, kind, primeiro, _segundo = dono

    avisos = _a_escrita_seguinte(casa, grava, primeiro)

    assert avisos == []
    assert _guardados(casa) == []
    assert _fila_no_disco_v21(casa, kind) == {primeiro: 1}


@pytest.mark.parametrize("dono", DONOS, ids=DONO_IDS)
def test_o_arquivo_legivel_de_outra_versao_segue_descartado_sem_guardar(casa, dono):
    _rotulo, grava, kind, primeiro, _segundo = dono
    casa.mkdir(parents=True, exist_ok=True)
    _arquivo_v21(casa).write_text(
        json.dumps({"version": CONTROLLERS_SCHEMA_VERSION - 1, "slots": {DS_3: 1}}),
        encoding="utf-8",
    )

    avisos = _a_escrita_seguinte(casa, grava, primeiro)

    assert "identidade_ilegivel" not in avisos
    assert _guardados(casa) == []
    assert _fila_no_disco_v21(casa, kind) == {primeiro: 1}


def test_a_fila_legivel_dos_dois_lados_segue_intacta_entre_os_donos(casa):
    _dualsense_grava(DS_1)
    externo = ExternalIdentityRegistry()
    externo.load()
    externo.slot_for(EXT_1, reserve=1)
    externo.sync_connected({EXT_1})

    assert _fila_no_disco_v21(casa, id_mod.KIND_DUALSENSE) == {DS_1: 1}
    assert _fila_no_disco_v21(casa, id_mod.KIND_EXTERNAL) == {EXT_1: 2}
    assert _guardados(casa) == []


def test_o_ilegivel_guardado_e_memoria_de_controle_que_o_esquecer_leva(casa):
    from fnmatch import fnmatch

    from hefesto_dualsense4unix.utils import memoria_dos_controles as m

    casa.mkdir(parents=True, exist_ok=True)
    _arquivo_v21(casa).write_text('{"version": 3, "order": [{"addr": "aabbcc0000', encoding="utf-8")
    _dualsense_grava(DS_1)
    (guardado,) = _guardados(casa)

    relativo = f"{m.SLUG}/{guardado.name}"
    donos = [lg for lg in m.lugares(m.CONTROLES) if fnmatch(relativo, lg.caminho)]
    assert donos
    assert all(lg.raiz == "config" and lg.ato == m.MOVER for lg in donos)


ROOT = Path(__file__).resolve().parents[2]


DOCTOR = ROOT / "scripts" / "doctor.sh"


APP_ID = "hefesto-dualsense4unix"


UNIQS_V22 = ("aabbcc0000a1", "aabbcc0000a2", "aabbcc0000a3", "aabbcc0000a4")


class _UInputDeMentira:
    def __init__(self, events: dict[int, list[Any]], **kwargs):
        self.events = events
        self.kwargs = kwargs
        self.fd = -1

    def write(self, etype, code, value):
        return

    def syn(self):
        return

    def close(self):
        return

    def read_one(self):
        return None


@dataclass
class Jogador:
    nasce: str = "pelo_modo"
    mascara: str | None = None


class _HandlersV22(IpcHandlersMixin):
    def __init__(self, daemon):
        self.daemon = daemon  # type: ignore[assignment]
        self.store = daemon.store
        self.controller = daemon.controller


@pytest.fixture
def fabrica(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, bool]]:
    mod = types.ModuleType("evdev")
    mod.UInput = _UInputDeMentira  # type: ignore[attr-defined]
    mod.AbsInfo = _AbsInfo  # type: ignore[attr-defined]
    mod.ecodes = _EcV5  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "evdev", mod)
    ar = {"uhid": True}
    monkeypatch.setattr(uhid_gamepad, "uhid_available", lambda: ar["uhid"])

    def _uhid(flavor, *, player, identity = None, **_kw):
        if not ar["uhid"]:
            return None, "uhid_indisponivel"
        return UhidDualSense(player=player, identity=identity), None

    monkeypatch.setattr(vp, "_try_uhid", _uhid)
    yield ar


def _pad_v22(jogador: Jogador, uniq, numero, caminho: str | None):
    if jogador.nasce == "antigo":
        pad = UinputGamepad.for_flavor("dualsense")
        assert pad.start()
        return pad
    nasce_com = {"pelo_modo": caminho, "sem_caminho": None, "no_xbox": "xbox"}[jogador.nasce]
    pad = vp.make_virtual_pad(
        jogador.mascara or "dualsense", identity=uniq, player=numero, caminho=nasce_com
    )
    assert pad is not None
    return pad


async def _estado_v22(
    caminho: str | None,
    jogadores: list[Jogador],
    *,
    nativo = False,
    controlar_o_pc = False,
) -> dict[str, Any]:
    daemon = Daemon(controller=FakeController(transport="usb"))
    daemon.controller.primary_uniq = UNIQS_V22[0]  # type: ignore[attr-defined]
    daemon.controller.describe_controllers = lambda: [  # type: ignore[attr-defined]
        {
            "index": i,
            "connected": True,
            "transport": "usb" if i % 2 == 0 else "bt",
            "is_primary": i == 0,
            "uniq": UNIQS_V22[i],
        }
        for i in range(len(jogadores))
    ]
    daemon.config.gamepad_flavor = "dualsense"
    daemon.config.gamepad_caminho = caminho
    if nativo:
        daemon.identity_registry = ControllerIdentityRegistry()
        for uniq in UNIQS_V22[: len(jogadores)]:
            daemon.identity_registry.slot_for(uniq)
        daemon._native_mode = True
        daemon.config.gamepad_emulation_enabled = False
        daemon.config.coop_enabled = False
        return await _HandlersV22(daemon)._handle_daemon_state_full({})
    if controlar_o_pc:
        daemon.config.gamepad_emulation_enabled = False
        daemon.config.coop_enabled = True
        estado = await _HandlersV22(daemon)._handle_daemon_state_full({})
        return json.loads(json.dumps(estado))
    daemon.config.gamepad_emulation_enabled = True
    daemon.config.coop_enabled = True
    daemon._gamepad_device = _pad_v22(jogadores[0], UNIQS_V22[0], 1, caminho)
    manager = CoopManager(daemon)
    for numero, (uniq, jogador) in enumerate(zip(UNIQS_V22[1:], jogadores[1:], strict=False), 2):
        manager._players[uniq] = _SecondaryPlayer(
            identity=uniq,
            evdev_path=f"/dev/input/event{20 + numero}",
            reader=types.SimpleNamespace(grab_state="held"),  # type: ignore[arg-type]
            player_index=numero,
            vpad=_pad_v22(jogador, uniq, numero, caminho),
        )
    daemon._coop_manager = manager  # type: ignore[assignment]
    estado = await _HandlersV22(daemon)._handle_daemon_state_full({})
    return json.loads(json.dumps(estado))


def _resumo(linhas: list[modo.ModoDoJogador]) -> list[tuple[int, str | None, str, str]]:
    return [(linha.jogador, linha.pedido, linha.no_ar, linha.veredito) for linha in linhas]


@pytest.mark.usefixtures("fabrica")
class TestOModoContraOAr:
    async def test_xbox_pedido_e_uinput_no_ar_e_ok(self):
        estado = await _estado_v22("xbox", [Jogador()])
        assert _resumo(modo_contra_o_ar(estado)) == [(1, "xbox", "uinput", OK)]

    async def test_as_16h16_xbox_pedido_e_uhid_no_ar_sem_motivo_e_falha(self):
        estado = await _estado_v22("xbox", [Jogador("sem_caminho"), Jogador(), Jogador(), Jogador()])
        emulacao = estado["gamepad_emulation"]
        assert (emulacao["caminho"], emulacao["backend"], emulacao["degraded"]) == (
            "xbox",
            "uhid",
            False,
        )
        assert _resumo(modo_contra_o_ar(estado)) == [
            (1, "xbox", "uhid", FALHA),
            (2, "xbox", "uinput", OK),
            (3, "xbox", "uinput", OK),
            (4, "xbox", "uinput", OK),
        ]

    async def test_dualsense_pedido_e_uinput_com_o_motivo_e_aviso(self, fabrica):
        fabrica["uhid"] = False
        (linha,) = modo_contra_o_ar(await _estado_v22("dualsense", [Jogador()]))
        assert (linha.no_ar, linha.motivo, linha.veredito) == (
            "uinput",
            "uhid_indisponivel",
            AVISO,
        )
        assert "uhid_indisponivel" in linha.frase()

    async def test_o_pad_antigo_sem_uhid_e_aviso_com_sem_uhid(self):
        (linha,) = modo_contra_o_ar(await _estado_v22("dualsense", [Jogador("antigo")]))
        assert (linha.no_ar, linha.motivo, linha.veredito) == ("uinput", "sem_uhid", AVISO)

    async def test_conexao_nativa_sem_pad_e_ok(self):
        linhas = modo_contra_o_ar(await _estado_v22(None, [Jogador(), Jogador()], nativo=True))
        assert linhas
        assert all((ln.pedido, ln.no_ar, ln.veredito) == ("nativo", "nenhum", OK) for ln in linhas)

    async def test_quatro_jogadores_quatro_linhas_certas(self):
        estado = await _estado_v22(
            "dualsense",
            [Jogador(), Jogador(mascara="xbox"), Jogador("no_xbox"), Jogador("antigo")],
        )
        assert _resumo(modo_contra_o_ar(estado)) == [
            (1, "dualsense", "uhid", OK),
            (2, "dualsense", "uinput", FALHA),
            (3, "dualsense", "uinput", FALHA),
            (4, "dualsense", "uinput", AVISO),
        ]

    async def test_o_mesmo_arranjo_no_modo_xbox(self):
        estado = await _estado_v22(
            "xbox",
            [Jogador(), Jogador(mascara="xbox"), Jogador(), Jogador(mascara="xbox")],
        )
        assert [ln.veredito for ln in modo_contra_o_ar(estado)] == [OK, OK, OK, OK]

    async def test_o_daemon_que_nao_diz_o_modo_nunca_e_ok(self):
        estado = await _estado_v22("xbox", [Jogador()])
        del estado["gamepad_emulation"]["caminho"]
        (linha,) = modo_contra_o_ar(estado)
        assert (linha.pedido, linha.veredito) == (None, AVISO)
        assert "não medido" in linha.frase()

    async def test_o_jogador_esperando_o_controle_e_aviso(self):
        estado = await _estado_v22("xbox", [Jogador(), Jogador()])
        dois = next(i for i in estado["coop"]["mesa"] if i["player"] == 2)
        dois.update(vpad_backend=None, aguardando_grab=True)
        estado["rumble_ff"]["per_vpad"] = [
            b for b in estado["rumble_ff"]["per_vpad"] if b["player"] != 2
        ]
        linhas = {ln.jogador: ln for ln in modo_contra_o_ar(estado)}
        assert (linhas[2].no_ar, linhas[2].motivo, linhas[2].veredito) == (
            "nenhum",
            "aguardando_grab",
            AVISO,
        )

    async def test_controlar_o_pc_nao_tem_jogador_nem_pad(self):
        estado = await _estado_v22(None, [Jogador(), Jogador()], controlar_o_pc=True)
        assert estado["native_mode"] is False
        assert estado["gamepad_emulation"]["enabled"] is False
        assert modo_contra_o_ar(estado) == []

    async def test_a_nativa_com_pad_no_ar_e_falha_e_concorda(self):
        estado = await _estado_v22("xbox", [Jogador()])
        estado["native_mode"] = True
        (linha,) = modo_contra_o_ar(estado)
        assert linha.veredito == FALHA
        assert linha.frase() == "P1: Conexão Nativa pedida, pad uinput no ar, sem queda dita"

    async def test_a_frase_diz_so_jogador_modo_e_backend(self):
        estado = await _estado_v22(
            "dualsense",
            [Jogador(), Jogador(mascara="xbox"), Jogador("no_xbox"), Jogador("antigo")],
        )
        frases = [ln.frase() for ln in modo_contra_o_ar(estado)]
        assert frases[0] == "P1: modo DualSense, pad uhid"
        assert frases[2] == "P3: modo DualSense pedido, pad uinput no ar, sem queda dita"
        for frase in frases:
            assert not re.search(r"/dev/|/sys/|event\d|input\d|hidraw|aabbcc|02:fe", frase)


_XBOX = "Microsoft X-Box 360 pad (Hefesto - Dualsense4Unix virtual)"


_EDGE = "Sony Interactive Entertainment DualSense Edge Wireless Controller"


def _k(hora, nome, n, dia = "2026-09-27"):
    return f"{dia}T{hora}-03:00 maquina kernel: input: {nome} as /devices/virtual/input/input{n}"


def _d(
    hora,
    evento,
    nome: str | None = None,
    dia = "2026-09-27",
    *,
    chegou: str | None = None,
):
    carimbo = f"{dia}T{hora}"
    recebido = f"{dia}T{chegou}" if chegou else carimbo[:26]
    prefixo = f"{recebido}-03:00 maquina hefesto-dualsense4unix[4242]: {carimbo} [info     ] "
    if evento == "daemon_starting":
        return prefixo + "daemon_starting                paused=False poll_hz=60"
    mascara, produto, fornecedor = (
        ("xbox", "0x28e", "0x45e") if nome == _XBOX else ("dualsense", "0xdf2", "0x54c")
    )
    return (
        prefixo + f"uinput_device_created          ff=True flavor={mascara} name='{nome}' "
        f"product={produto} vendor={fornecedor}"
    )


NOITE_KERNEL = [
    _k("05:20:07.008124", _EDGE, 681),
    _k("05:20:12.705122", _EDGE, 682),
    _k("05:20:13.647124", _XBOX, 683),
    _k("05:20:49.575271", _EDGE, 684),
    _k("05:20:51.410124", _XBOX, 685),
    _k("05:21:23.253150", _EDGE, 686),
    _k("05:21:24.358119", "input-remapper Compx 2.4G Wireless Receiver forwarded", 687),
    _k("05:21:29.028122", _XBOX, 690),
    _k("05:28:25.205126", "Hefesto - Dualsense4Unix Virtual Keyboard", 695),
    _k("05:28:27.037122", _XBOX, 696),
    _k("05:28:28.878121", _EDGE, 697),
    _k("05:28:29.761130", _XBOX, 698),
    _k("05:28:31.115122", _EDGE, 699),
    _k("05:29:00.903119", _XBOX, 700),
    _k("05:29:32.782164", _EDGE, 701),
    _k("05:30:02.183129", _XBOX, 702),
]


NOITE_DAEMON_ANTES = [
    _d("05:20:07.686900", "uinput_device_created", _EDGE),
    _d("05:20:13.212180", "uinput_device_created", _EDGE),
    _d("05:20:43.930153", "uinput_device_created", _XBOX),
    _d("05:20:50.049183", "uinput_device_created", _EDGE),
    _d("05:21:21.116152", "uinput_device_created", _XBOX),
    _d("05:21:23.353703", "uinput_device_created", _EDGE),
    _d("05:21:59.183170", "uinput_device_created", _XBOX),
]


NOITE_DAEMON_DEPOIS = [
    _d("05:28:24.572934", "daemon_starting"),
    _d("05:28:27.503171", "uinput_device_created", _XBOX),
    _d("05:28:29.358168", "uinput_device_created", _EDGE),
    _d("05:28:30.252157", "uinput_device_created", _XBOX),
    _d("05:29:00.540162", "uinput_device_created", _EDGE),
    _d("05:29:31.087151", "uinput_device_created", _XBOX),
    _d("05:30:01.462988", "uinput_device_created", _EDGE),
    _d("05:30:02.711163", "uinput_device_created", _XBOX),
]


BOOT_V22 = "2026-09-28"


BOOT_KERNEL = [
    _k("03:01:35.422250", _XBOX, 625, BOOT_V22),
    _k("03:27:14.799166", _EDGE, 630, BOOT_V22),
    _k("03:27:19.951163", _EDGE, 632, BOOT_V22),
    _k("03:27:20.491642", _EDGE, 633, BOOT_V22),
    _k("03:27:21.493164", _XBOX, 634, BOOT_V22),
]


BOOT_DAEMON = [
    _d("03:01:27.417737", "daemon_starting", dia=BOOT_V22),
    _d("03:01:35.426089", "uinput_device_created", _XBOX, BOOT_V22),
    _d("03:27:14.798617", "uinput_device_created", _EDGE, BOOT_V22),
    _d("03:27:19.951382", "uinput_device_created", _EDGE, BOOT_V22),
    _d("03:27:20.490557", "uinput_device_created", _EDGE, BOOT_V22),
    _d("03:27:21.492428", "uinput_device_created", _XBOX, BOOT_V22),
]


PARADA_DAEMON = [
    _d("23:37:39.482631", "daemon_starting"),
    _d("23:42:37.803397", "uinput_device_created", _XBOX, chegou="23:42:37.803458"),
    _d("23:46:14.581312", "uinput_device_created", _EDGE, chegou="23:46:14.581687"),
    _d("23:46:18.957654", "uinput_device_created", _XBOX, chegou="23:46:20.805317"),
]


PARADA_KERNEL = [
    _k("23:42:37.804161", _XBOX, 483),
    _k("23:46:14.581168", _EDGE, 491),
    _k("23:46:20.804240", _XBOX, 494),
]


def _atrasos(medidas: list[modo.HoraDoPad]) -> list[tuple[str, float | None, str]]:
    return [
        (m.hora, None if m.atraso_s is None else round(m.atraso_s, 2), m.veredito)
        for m in medidas
    ]


class TestAHoraDoPad:
    def test_a_noite_de_27_09_antes_do_restart(self):
        medidas = hora_do_pad(NOITE_KERNEL, NOITE_DAEMON_ANTES)
        assert _atrasos(medidas) == [
            ("05:20:07", 0.68, OK),
            ("05:20:12", 0.51, OK),
            ("05:20:13", 30.28, FALHA),
            ("05:20:49", 0.47, OK),
            ("05:20:51", 29.71, FALHA),
            ("05:21:23", 0.1, OK),
            ("05:21:29", 30.16, FALHA),
        ]
        assert medidas[4].frase() == (
            "o pad Xbox das 05:20:51 levou 29,7 s para nascer: algo pediu vibração "
            "antes de ele estar de pé"
        )
        assert medidas[0].frase() == "o pad DualSense das 05:20:07 nasceu em 0,7 s"

    def test_so_conta_desde_o_ultimo_daemon_starting(self):
        medidas = hora_do_pad(NOITE_KERNEL, NOITE_DAEMON_ANTES + NOITE_DAEMON_DEPOIS)
        assert _atrasos(medidas) == [
            ("05:28:27", 0.47, OK),
            ("05:28:28", 0.48, OK),
            ("05:28:29", 0.49, OK),
            ("05:28:31", 29.43, FALHA),
            ("05:29:00", 30.18, FALHA),
            ("05:29:32", 28.68, FALHA),
            ("05:30:02", 0.53, OK),
        ]

    def test_depois_da_cura_o_kernel_carimbado_depois_ainda_casa(self):
        medidas = hora_do_pad(BOOT_KERNEL, BOOT_DAEMON)
        assert [m.veredito for m in medidas] == [OK] * 5
        assert all(m.atraso_s is not None and m.atraso_s < 0.01 for m in medidas)

    def test_o_journald_parado_nao_vira_nao_medido(self):
        medidas = hora_do_pad(PARADA_KERNEL, PARADA_DAEMON)
        assert [m.veredito for m in medidas] == [OK, OK, OK]
        assert medidas[2].hora == "23:46:18"
        assert medidas[2].atraso_s is not None and medidas[2].atraso_s < 0.01

    def test_a_parada_so_na_linha_do_kernel_e_nao_medido(self):
        daemon = [
            *PARADA_DAEMON[:3],
            _d("23:46:18.957654", "uinput_device_created", _XBOX, chegou="23:46:18.957700"),
        ]
        assert [m.veredito for m in hora_do_pad(PARADA_KERNEL, daemon)] == [OK, OK, AVISO]

    def test_as_duas_chegadas_longe_demais_e_nao_medido(self):
        daemon = [
            *PARADA_DAEMON[:3],
            _d("23:46:18.957654", "uinput_device_created", _XBOX, chegou="23:46:26.304240"),
        ]
        assert [m.veredito for m in hora_do_pad(PARADA_KERNEL, daemon)] == [OK, OK, AVISO]

    def test_pad_sem_linha_do_kernel_e_aviso_nunca_ok(self):
        (medida,) = hora_do_pad([], BOOT_DAEMON[:2])
        assert (medida.atraso_s, medida.veredito) == (None, AVISO)
        assert "não foi medido" in medida.frase()

    def test_o_nome_e_quem_casa(self):
        (medida,) = hora_do_pad(
            [_k("05:28:25.205126", "Hefesto - Dualsense4Unix Virtual Keyboard", 695)],
            [_d("05:28:27.503171", "uinput_device_created", _XBOX)],
        )
        assert medida.veredito == AVISO

    def test_o_limite_e_dois_segundos(self):
        assert modo.LIMITE_DO_NASCIMENTO_S == 2.0

    def test_le_o_dmesg_com_virgula_e_o_diario_em_json(self):
        kernel = [
            f"2026-09-27T05:20:51,410124-03:00 input: {_XBOX} as /devices/virtual/input/input685"
        ]
        daemon = [
            json.dumps(
                {
                    "ff": True,
                    "flavor": "xbox",
                    "name": _XBOX,
                    "event": "uinput_device_created",
                    "level": "info",
                    "timestamp": "2026-09-27T05:21:21.116152",
                }
            )
        ]
        (medida,) = hora_do_pad(kernel, daemon)
        assert (medida.mascara, round(medida.atraso_s or 0, 2), medida.veredito) == (
            "xbox",
            29.71,
            FALHA,
        )


@pytest.fixture
def lar(tmp_path: Path) -> Path:
    pasta = tmp_path / "lar"
    pasta.mkdir()
    return pasta


def _servir(sock_path: Path, result: dict[str, Any] | list[dict[str, Any]]) -> threading.Thread:
    fila = list(result) if isinstance(result, list) else [result]
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(sock_path))
    srv.listen(4)
    srv.settimeout(10.0)

    def _laco():
        try:
            while True:
                try:
                    conn, _ = srv.accept()
                except OSError:
                    return
                with conn:
                    conn.settimeout(5.0)
                    buf = b""
                    while not buf.endswith(b"\n"):
                        pedaco = conn.recv(65536)
                        if not pedaco:
                            break
                        buf += pedaco
                    pedido = json.loads(buf or b"{}")
                    if pedido.get("method") != "daemon.state_full":
                        continue
                    atual = fila.pop(0) if len(fila) > 1 else fila[0]
                    resposta = {"jsonrpc": "2.0", "id": pedido.get("id"), "result": atual}
                    conn.sendall(json.dumps(resposta).encode("utf-8") + b"\n")
        finally:
            srv.close()

    fio = threading.Thread(target=_laco, daemon=True)
    fio.start()
    return fio


def _bin(lar: Path, kernel: list[str], diario: list[str]) -> Path:
    binario = lar / "bin"
    binario.mkdir(exist_ok=True)
    (lar / "kernel.txt").write_text("\n".join(kernel) + "\n", encoding="utf-8")
    (lar / "diario.txt").write_text("\n".join(diario) + "\n", encoding="utf-8")
    journal = binario / "journalctl"
    journal.write_text(
        "#!/bin/sh\n"
        f'case "$*" in\n'
        f'  *--user*) cat "{lar}/diario.txt" ;;\n'
        f'  *_TRANSPORT=kernel*) cat "{lar}/kernel.txt" ;;\n'
        "esac\n",
        encoding="utf-8",
    )
    journal.chmod(0o755)
    python = binario / "python3"
    python.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
    python.chmod(0o755)
    return binario


def _doctor(lar: Path, funcao, binario: Path | None = None, doctor: Path = DOCTOR):
    caminho = f"{binario}:/usr/bin:/bin" if binario else "/usr/bin:/bin"
    escolha = (
        f"_python_do_produto() {{ printf '%s\\n' '{binario}/python3'; }}; " if binario else ""
    )
    res = subprocess.run(
        ["bash", "-c", f'set --; source "$DOCTOR_SH"; {escolha}{funcao}'],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env={
            "PATH": caminho,
            "DOCTOR_SH": str(doctor),
            "XDG_RUNTIME_DIR": str(lar),
            "HOME": str(lar),
        },
    )
    assert res.returncode == 0
    return res.stdout


def _socket(lar: Path) -> Path:
    pasta = lar / APP_ID
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta / f"{APP_ID}.sock"


_NO_OU_ENDERECO = re.compile(
    r"/dev/|/sys/|/devices/|event\d|input\d|hidraw|aabbcc|02:fe|([0-9a-f]{2}:){3}", re.I
)


@pytest.mark.usefixtures("fabrica")
class TestODoctorPergunta:
    def test_daemon_parado_e_info(self, lar):
        for funcao in ("check_o_modo_no_ar", "check_a_hora_do_pad"):
            saida = _doctor(lar, funcao, _bin(lar, NOITE_KERNEL, NOITE_DAEMON_DEPOIS))
            assert "daemon parado" in saida
            assert "[FAIL]" not in saida and "[WARN]" not in saida

    async def test_as_16h16_reprovam_no_doctor(self, lar):
        estado = await _estado_v22("xbox", [Jogador("sem_caminho"), Jogador(), Jogador(), Jogador()])
        fio = _servir(_socket(lar), estado)
        saida = _doctor(lar, "check_o_modo_no_ar", _bin(lar, [], []))
        linhas = saida.splitlines()
        assert "[FAIL] P1: modo Xbox pedido, pad uhid no ar, sem queda dita" in linhas
        assert "[ OK ] P2: modo Xbox, pad uinput" in linhas
        assert sum(1 for ln in linhas if ln.startswith("[ OK ] P")) == 3
        assert not _NO_OU_ENDERECO.search(saida)
        fio.join(timeout=0.1)

    async def test_a_falha_de_um_instante_nao_reprova(self, lar):
        no_meio = await _estado_v22("xbox", [Jogador("sem_caminho"), Jogador()])
        de_pe = await _estado_v22("xbox", [Jogador(), Jogador()])
        _servir(_socket(lar), [no_meio, de_pe])
        saida = _doctor(lar, "check_o_modo_no_ar", _bin(lar, [], []))
        assert "[FAIL]" not in saida
        assert "[ OK ] P1: modo Xbox, pad uinput" in saida.splitlines()

    async def test_controlar_o_pc_no_doctor_nao_e_ipc_mudo(self, lar):
        _servir(_socket(lar), await _estado_v22(None, [Jogador(), Jogador()], controlar_o_pc=True))
        saida = _doctor(lar, "check_o_modo_no_ar", _bin(lar, [], []))
        assert "[WARN]" not in saida and "[FAIL]" not in saida
        assert "[ OK ] emulação desligada: nenhum jogador com pad e nenhum pad no ar" in saida

    async def test_a_queda_com_motivo_e_aviso_no_doctor(self, lar, fabrica):
        fabrica["uhid"] = False
        _servir(_socket(lar), await _estado_v22("dualsense", [Jogador()]))
        saida = _doctor(lar, "check_o_modo_no_ar", _bin(lar, [], []))
        assert "[WARN] P1: modo DualSense, pad uinput (queda dita: uhid_indisponivel)" in saida

    def test_a_noite_reprova_a_hora_no_doctor(self, lar):
        _servir(_socket(lar), {"connected": True})
        diario = NOITE_DAEMON_ANTES + NOITE_DAEMON_DEPOIS
        saida = _doctor(lar, "check_a_hora_do_pad", _bin(lar, NOITE_KERNEL, diario))
        falhas = [ln for ln in saida.splitlines() if ln.startswith("[FAIL]")]
        assert len(falhas) == 3
        assert "[FAIL] o pad Xbox das 05:29:00 levou 30,2 s para nascer" in saida
        assert "[ OK ] o pad Xbox das 05:30:02 nasceu em 0,5 s" in saida
        assert not _NO_OU_ENDERECO.search(saida)

    def test_o_boot_curado_passa_e_o_sem_kernel_avisa(self, lar):
        _servir(_socket(lar), {"connected": True})
        saida = _doctor(lar, "check_a_hora_do_pad", _bin(lar, BOOT_KERNEL[:1], BOOT_DAEMON))
        assert "[ OK ] o pad Xbox das 03:01:35 nasceu em 0,0 s" in saida
        assert saida.count("[WARN]") == 4
        assert "[FAIL]" not in saida

    def test_o_diario_do_kernel_fora_de_alcance_e_uma_linha_so(self, lar):
        _servir(_socket(lar), {"connected": True})
        saida = _doctor(lar, "check_a_hora_do_pad", _bin(lar, [], BOOT_DAEMON))
        avisos = [ln for ln in saida.splitlines() if ln.startswith("[WARN]")]
        assert avisos == [
            "[WARN] o diário do kernel não está ao alcance deste usuário (ele pede o "
            "grupo systemd-journal ou adm) — a hora de nascer de 5 pad(s) não foi medida"
        ]
        assert "[ OK ]" not in saida

    def test_o_diario_do_daemon_vazio_nao_e_nenhum_pad(self, lar):
        _servir(_socket(lar), {"connected": True})
        saida = _doctor(lar, "check_a_hora_do_pad", _bin(lar, BOOT_KERNEL, []))
        assert "o diário do daemon não tem a subida dele" in saida
        assert "nenhum pad uinput nasceu" not in saida

    def test_a_medida_que_morre_calada_avisa(self, lar):
        _servir(_socket(lar), {"connected": True})
        binario = _bin(lar, BOOT_KERNEL, BOOT_DAEMON)
        (binario / "python3").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        saida = _doctor(lar, "check_a_hora_do_pad", binario)
        assert "[WARN] a medida da hora de cada pad não respondeu" in saida
        assert "o diário do daemon não tem a subida dele" not in saida

    def test_a_medida_que_morre_calada_avisa_com_uma_venv_ao_lado(self, lar):
        copia = lar / "scripts" / "doctor.sh"
        copia.parent.mkdir()
        shutil.copy2(DOCTOR, copia)
        venv = lar / ".venv" / "bin"
        venv.mkdir(parents=True)
        (venv / "python").write_text(
            "#!/bin/sh\ncat >/dev/null\necho 'ok|o pad Xbox das 03:01:35 nasceu em 0,0 s'\n",
            encoding="utf-8",
        )
        (venv / "python").chmod(0o755)
        _servir(_socket(lar), {"connected": True})
        binario = _bin(lar, BOOT_KERNEL, BOOT_DAEMON)
        (binario / "python3").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        saida = _doctor(lar, "check_a_hora_do_pad", binario, doctor=copia)
        assert "[WARN] a medida da hora de cada pad não respondeu" in saida
        assert "[ OK ]" not in saida

    def test_a_linha_que_a_funcao_nao_le_avisa(self, lar):
        colorida = (
            "2026-09-28T03:01:35.426089-03:00 maquina hefesto-dualsense4unix[4242]: "
            "\x1b[2m2026-09-28T03:01:35.426089\x1b[0m [\x1b[32m\x1b[1minfo     \x1b[0m] "
            f"\x1b[1muinput_device_created\x1b[0m flavor=xbox name='{_XBOX}'"
        )
        _servir(_socket(lar), {"connected": True})
        binario = _bin(lar, BOOT_KERNEL, [BOOT_DAEMON[0], colorida])
        saida = _doctor(lar, "check_a_hora_do_pad", binario)
        assert "[WARN] a medida da hora de cada pad quebrou" in saida
        assert "nenhum pad uinput nasceu" not in saida


FN_ESQUERDO, FN_DIREITO, TRASEIRA_ESQUERDA, TRASEIRA_DIREITA = 0x10, 0x20, 0x40, 0x80


TODOS = FN_ESQUERDO | FN_DIREITO | TRASEIRA_ESQUERDA | TRASEIRA_DIREITA


NOMES = {
    FN_ESQUERDO: "fn_esquerdo",
    FN_DIREITO: "fn_direito",
    TRASEIRA_ESQUERDA: "traseira_esquerda",
    TRASEIRA_DIREITA: "traseira_direita",
}


MASCARAS_V23 = (FN_ESQUERDO, FN_DIREITO, TRASEIRA_ESQUERDA, TRASEIRA_DIREITA, TODOS)


def _nomes(mascara) -> frozenset[str]:
    return frozenset(nome for bit, nome in NOMES.items() if mascara & bit)


def _edge(mascara, *, radio, edge = True) -> pydualsense:
    ds = pydualsense()
    ds.state = DSState()
    ds.battery = DSBattery()
    ds.is_edge = edge
    ds.connected = True
    ds.conType = ConnectionType.BT if radio else ConnectionType.USB
    relatorio = [0] * (78 if radio else 64)
    relatorio[0] = 0x31 if radio else 0x01
    base = 1 if radio else 0
    for i in range(1, 5):
        relatorio[base + i] = 0x80
    relatorio[base + 8] = 0x08
    relatorio[base + 10] = mascara
    ds.readInput(relatorio)
    return ds


class _SemEvdev:
    def is_available(self):
        return False


class _EvdevSoDaCruz(EvdevReader):
    def __init__(self):
        super().__init__(device_path=None)

    def is_available(self):
        return True

    def snapshot(self) -> EvdevSnapshot:
        return EvdevSnapshot(l2_raw=0, r2_raw=0, buttons_pressed=frozenset({"cross"}))


def _backend(ds: pydualsense, *, evdev) -> PyDualSenseController:
    leitor: Any = _EvdevSoDaCruz() if evdev else _SemEvdev()
    backend = PyDualSenseController(evdev_reader=leitor)
    backend._ds = ds
    return backend


@pytest.fixture
def fazer_uhid() -> Iterator[Callable[[int], tuple[UhidDualSense, list[bytes]]]]:
    abertos: list[UhidDualSense] = []

    def fazer(n) -> tuple[UhidDualSense, list[bytes]]:
        pad = UhidDualSense(player=n, blueprint=None)
        pad._fd = os.open(os.devnull, os.O_WRONLY)
        reports: list[bytes] = []
        enviar = pad.send_report

        def gravar(report):
            reports.append(bytes(report))
            return enviar(report)

        pad.send_report = gravar  # type: ignore[method-assign]
        abertos.append(pad)
        return pad, reports

    yield fazer
    for pad in abertos:
        fd, pad._fd = pad._fd, None
        if fd is not None:
            os.close(fd)


@pytest.fixture
def _so_o_caminho_do_botao(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    monkeypatch.setattr(co.CoopManager, "_recolher_os_cedidos", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_promote_pending", lambda self: None)


def _bits_do_pad(reports: list[bytes]):
    assert reports
    return reports[-1][10] & TODOS


@pytest.mark.usefixtures("_so_o_caminho_do_botao")
def test_os_nomes_do_edge_sao_os_do_estado_da_pydualsense():
    assert BOTOES_DO_EDGE == {
        "L4": "fn_esquerdo",
        "R4": "fn_direito",
        "L5": "traseira_esquerda",
        "R5": "traseira_direita",
    }


@pytest.mark.usefixtures("_so_o_caminho_do_botao")
@pytest.mark.parametrize("radio", [False, True], ids=["cabo", "radio"])
@pytest.mark.parametrize("evdev", [True, False], ids=["com-evdev", "sem-evdev"])
@pytest.mark.parametrize("mascara", MASCARAS_V23)
def test_o_relatorio_do_edge_chega_ao_estado_do_controle(mascara, evdev, radio):
    estado = _backend(_edge(mascara, radio=radio), evdev=evdev).read_state()
    assert estado.buttons_pressed & frozenset(NOMES.values()) == _nomes(mascara)
    if evdev:
        assert "cross" in estado.buttons_pressed


@pytest.mark.usefixtures("_so_o_caminho_do_botao")
@pytest.mark.parametrize("radio", [False, True], ids=["cabo", "radio"])
def test_o_dualsense_comum_nao_ganha_traseira(radio):
    ds = _edge(TODOS, radio=radio)
    ds.is_edge = False
    estado = _backend(ds, evdev=True).read_state()
    assert not estado.buttons_pressed & frozenset(NOMES.values())


@pytest.mark.usefixtures("_so_o_caminho_do_botao")
@pytest.mark.parametrize("mascara", MASCARAS_V23)
def test_o_pad_comum_nao_leva_as_traseiras_nem_os_fn_do_edge(mascara, fazer_uhid):
    pad, reports = fazer_uhid(1)
    pad.forward_buttons(_nomes(mascara) | {"ps"})
    assert reports[-1][10] == 0x01, O_PAD_VESTE_SO_O_COMUM
    pad.forward_buttons(frozenset())
    assert reports[-1][10] == 0


def _daemon_do_p1_v23(pad, controle) -> SimpleNamespace:
    controle._evdev = EvdevReader(device_path=Path("/nao/existe/event-do-p1"))
    return SimpleNamespace(
        controller=controle,
        store=SimpleNamespace(udp_trigger_thresholds=(0, 0)),
        _gamepad_device=pad,
        _mouse_device=None,
        _input_ready_at=0.0,
    )


@pytest.mark.usefixtures("_so_o_caminho_do_botao")
@pytest.mark.parametrize("radio", [False, True], ids=["cabo", "radio"])
@pytest.mark.parametrize("mascara", MASCARAS_V23)
def test_o_p1_edge_nao_poe_bit_do_edge_no_pad_comum(mascara, radio, fazer_uhid):
    pad, reports = fazer_uhid(1)
    backend = _backend(_edge(mascara, radio=radio), evdev=False)
    estado = backend.read_state()
    assert estado.buttons_pressed & frozenset(NOMES.values()) == _nomes(mascara)
    gp.dispatch_gamepad(cast(Any, _daemon_do_p1_v23(pad, backend)), estado, frozenset())
    assert _bits_do_pad(reports) == 0, O_PAD_VESTE_SO_O_COMUM


@pytest.mark.usefixtures("_so_o_caminho_do_botao")
@pytest.mark.parametrize("radio", [False, True], ids=["cabo", "radio"])
@pytest.mark.parametrize("mascara", MASCARAS_V23)
def test_o_edge_do_p2_ao_p4_nao_poe_bit_do_edge_no_pad_comum(mascara, radio, fazer_uhid):
    pad, reports = fazer_uhid(2)
    backend = _backend(_edge(0, radio=radio), evdev=False)
    backend._handles[P2] = _edge(mascara, radio=radio)
    gerente = co.CoopManager.__new__(co.CoopManager)
    gerente._daemon = SimpleNamespace(
        controller=backend,
        store=SimpleNamespace(udp_trigger_thresholds=(0, 0)),
        _gamepad_device=None,
        _mouse_device=None,
        _input_ready_at=0.0,
    )
    gerente._players = {
        P2: co._SecondaryPlayer(
            identity=P2,
            evdev_path="/dev/input/event-do-p2",
            reader=EvdevReader(device_path=Path("/nao/existe/event-do-p2")),
            player_index=2,
            vpad=cast(Any, pad),
        )
    }
    gerente.forward_all()
    assert _bits_do_pad(reports) == 0, O_PAD_VESTE_SO_O_COMUM


def _gerente_dos_outros(daemon, uniqs, pads) -> co.CoopManager:
    gerente = co.CoopManager.__new__(co.CoopManager)
    gerente._daemon = daemon
    gerente._players = {
        uniqs[n]: co._SecondaryPlayer(
            identity=uniqs[n], evdev_path=f"/dev/input/event-do-p{n}",
            reader=EvdevReader(device_path=Path(f"/nao/existe/event-do-p{n}")),
            player_index=n, vpad=cast(Any, pads[n]))
        for n in (2, 3, 4)}
    return gerente


@pytest.mark.usefixtures("_so_o_caminho_do_botao")
@pytest.mark.parametrize("radio", [False, True], ids=["cabo", "radio"])
@pytest.mark.parametrize("modo", ["dualsense", "xbox", "nintendo"])
@pytest.mark.parametrize("dono", [1, 2, 3, 4])
def test_a_peca_do_edge_sai_pelo_pad_no_destino_escolhido_e_so_no_dono(dono, modo, radio, fazer_uhid):
    from hefesto_dualsense4unix.core import remapeamento_de_botao as remap

    pads, saidas = {}, {}
    for n in range(1, 5):
        if modo == "dualsense":
            pads[n], saidas[n] = fazer_uhid(n)
        else:
            pads[n], saidas[n] = _pad_v4(modo)
    uniqs = {n: f"aabbcc00000{n}" for n in range(1, 5)}

    def cruz(n: int) -> bool:
        if modo == "dualsense":
            return bool(saidas[n]) and bool(saidas[n][-1][8] & 0x20)
        return ecodes.BTN_SOUTH in saidas[n].teclas

    for bit, peca in NOMES.items():
        backend = _backend(_edge(bit if dono == 1 else 0, radio=radio, edge=dono == 1), evdev=False)
        for n in (2, 3, 4):
            backend._handles[uniqs[n]] = _edge(
                bit if dono == n else 0, radio=radio is (n != 3), edge=dono == n)
        daemon = _daemon_do_p1_v23(pads[1], backend)
        remap.definir_ativo(daemon.store, remap.resolver(dict.fromkeys(NOMES.values(), "cross")))
        gerente = _gerente_dos_outros(daemon, uniqs, pads)
        gp.dispatch_gamepad(cast(Any, daemon), backend.read_state(), frozenset())
        gerente.forward_all()
        assert [n for n in range(1, 5) if cruz(n)] == [dono], (peca, modo)
        solto = (backend._ds if dono == 1 else backend._handles[uniqs[dono]]).state
        solto.L4 = solto.R4 = solto.L5 = solto.R5 = False
        gp.dispatch_gamepad(cast(Any, daemon), backend.read_state(), frozenset())
        gerente.forward_all()
        assert not cruz(dono), (peca, modo)


@pytest.mark.usefixtures("_so_o_caminho_do_botao")
@pytest.mark.parametrize("radio", [False, True], ids=["cabo", "radio"])
@pytest.mark.parametrize("modo", ["dualsense", "xbox", "nintendo"])
@pytest.mark.parametrize("dono", [1, 2, 3, 4])
def test_o_toque_do_edge_solto_na_parada_do_servico_chega_uma_vez(
        dono, modo, radio, fazer_uhid, monkeypatch):
    from hefesto_dualsense4unix.core import remapeamento_de_botao as remap
    from hefesto_dualsense4unix.core import volta_do_leitor as vl

    pads = {n: fazer_uhid(n)[0] if modo == "dualsense" else _pad_v4(modo)[0] for n in range(1, 5)}
    escritos: list[tuple[int, frozenset[str]]] = []
    for n, pad in pads.items():
        monkeypatch.setattr(pad, "forward_buttons", lambda b, n=n: escritos.append((n, b)))
    uniqs = {n: f"aabbcc00000{n}" for n in range(1, 5)}
    backend = _backend(_edge(0, radio=radio, edge=dono == 1), evdev=False)
    backend._handles.update({uniqs[n]: _edge(0, radio=radio is (n != 3), edge=dono == n)
                             for n in (2, 3, 4)})
    daemon = _daemon_do_p1_v23(pads[1], backend)
    if modo == "dualsense":
        remap.definir_ativo(daemon.store, remap.resolver(dict.fromkeys(NOMES.values(), "cross")))
    gerente = _gerente_dos_outros(daemon, uniqs, pads)
    de_antes = backend.read_state()
    acordou: list[int] = []
    monkeypatch.setattr(vl, "_acordar_quem_entrega_ao_jogo", lambda: acordou.append(1))

    def entrega() -> list[tuple[int, frozenset[str]]]:
        escritos.clear()
        gp.dispatch_gamepad(cast(Any, daemon), de_antes, frozenset(), manter=False)
        gerente.forward_all(manter=False)
        return [(n, b) for n, b in escritos if n == dono or b]

    na_mao = backend._ds if dono == 1 else backend._handles[uniqs[dono]]
    for evento in (na_mao.l4_changed, na_mao.r4_changed, na_mao.l5_changed, na_mao.r5_changed):
        evento.available = True
    base = 1 if na_mao.conType == ConnectionType.BT else 0

    def relatos(*mascaras: int) -> None:
        lote = []
        for mascara in mascaras:
            cru = [0] * (78 if base else 64)
            cru[base + 1:base + 5], cru[base + 8], cru[base + 10] = [0x80] * 4, 0x08, mascara
            lote.append((cru, bytes(cru)))
        vl.ler_o_lote(na_mao, lote)

    solto = frozenset[str]()
    agora = [100.0]
    monkeypatch.setattr(vl, "monotonic", lambda: agora[0])
    relatos(0)
    assert entrega() == [(dono, solto)]
    for bit, peca in NOMES.items():
        chega = frozenset({"cross" if modo == "dualsense" else peca})
        relatos(0, bit, 0)
        agora[0] += vl.PRAZO_DO_APERTO_S * 4
        assert entrega() == [(dono, chega), (dono, solto)], (peca, "solto na parada")
        assert entrega() == [(dono, solto)], (peca, "tocou de novo")
        relatos(bit)
        assert entrega() == [(dono, chega)], (peca, "o laço parado segurou o aperto")
        relatos(0)
        assert entrega() == [(dono, solto)], (peca, "o laço parado segurou a soltura")
    assert len(acordou) == 4 * len(NOMES)
    relatos(FN_ESQUERDO, 0)
    daemon._input_ready_at = 1.0
    assert entrega() == [(dono, solto)], "o toque de antes do assentamento virou fantasma"


@pytest.mark.usefixtures("_so_o_caminho_do_botao")
def test_o_controle_de_fora_nao_pergunta_pelo_edge():
    perguntas: list[str | None] = []

    def ler(uniq: str | None) -> set[str]:
        perguntas.append(uniq)
        return {"fn_esquerdo"}

    gerente = co.CoopManager.__new__(co.CoopManager)
    gerente._daemon = SimpleNamespace(controller=SimpleNamespace(pecas_do_edge_agora=ler))
    de_fora = co._SecondaryPlayer(
        identity="aabbcc0000fe",
        evdev_path="/dev/input/event-do-pro",
        reader=cast(Any, None),
        player_index=2,
        externo=True,
    )
    assert gerente._pecas_do_edge(de_fora) == (frozenset(), frozenset())
    assert perguntas == []


NO_2 = "/dev/hidraw6"


NO_3 = "/dev/hidraw8"


STEAM = 44275


MAC_2_V24 = "aa:bb:cc:12:34:02"


UNIQ_2 = "aabbcc123402"


MAC_3 = "aa:bb:cc:12:34:03"


UNIQ_3 = "aabbcc123403"


class _MesaV24:
    def __init__(self):
        self.donos = {NO_2: [STEAM], NO_3: [STEAM]}

    def sonda(self, nos) -> dict[str, list[int]]:
        return {n: list(p) for n, p in self.donos.items() if n in set(nos)}

    @staticmethod
    def alcancavel(_no):
        return False

    @staticmethod
    def vivo(pid):
        return pid == STEAM

    @staticmethod
    def firma(no) -> tuple[int, int]:
        return (int(no.rsplit("hidraw", 1)[-1]), 0)


class _Controle:
    def __init__(self):
        self.reescritos: list[list[str]] = []

    @staticmethod
    def nos_hidraw_por_uniq() -> dict[str, str]:
        return {UNIQ_2: NO_2, UNIQ_3: NO_3}

    def reafirmar_barra_e_numero(self, uniqs: list[str]) -> dict[str, bool]:
        self.reescritos.append(list(uniqs))
        chaves = {UNIQ_2: MAC_2_V24, UNIQ_3: MAC_3}
        return {chaves[u]: True for u in uniqs}


def _cartorio(*condenados) -> CartorioDoNascimento:
    cartorio = CartorioDoNascimento()
    leituras = []
    for uniq, mac, inst in ((UNIQ_2, MAC_2_V24, "000C"), (UNIQ_3, MAC_3, "000E")):
        alvo = Instancia(
            instancia=inst, uniq=mac, adaptador="aa:bb:cc:00:00:ce", hw_version="0x0811",
            input_n=None, hidraw=NO_2 if uniq == UNIQ_2 else NO_3, transporte="bt",
        )
        condenado = uniq in condenados
        leituras.append(
            Leitura(
                alvo=alvo,
                confianca=CONFIANCA_SUSPEITA if condenado else CONFIANCA_LIMPA,
                porque="teste",
                pids_do_escritor=(STEAM,) if condenado else (),
            )
        )
    cartorio.observar([leitura.alvo for leitura in leituras], 0.0)
    cartorio.carimbar(leituras, 0.0)
    return cartorio


def _daemon_v24(controle: _Controle, cartorio: CartorioDoNascimento) -> SimpleNamespace:
    async def _run_blocking(fn, *args):
        return fn(*args)

    mesa = _MesaV24()
    daemon = SimpleNamespace(
        controller=controle,
        _run_blocking=_run_blocking,
        is_native_mode=lambda: False,
        _cartorio_do_nascimento=cartorio,
    )
    daemon._vigia_do_sequestro = ec.VigiaDoSequestro(
        sonda=mesa.sonda, alcancavel=mesa.alcancavel, vivo=mesa.vivo, firma=mesa.firma
    )
    return daemon


def _rodar(daemon: SimpleNamespace, passos) -> list[dict[str, Any]]:
    async def _roteiro() -> list[dict[str, Any]]:
        with structlog.testing.capture_logs() as registros:
            for i in range(passos):
                await conn.vigiar_o_sequestro(daemon, agora=float(i))
        return registros

    return asyncio.run(_roteiro())


def test_o_diario_diz_escrita_aceita_e_o_nascimento_condenado():
    daemon = _daemon_v24(_Controle(), _cartorio(UNIQ_3))
    registros = _rodar(daemon, 1)
    eventos = [r["event"] for r in registros]
    assert "sequestro_corrigido" not in eventos
    linha = next(r for r in registros if r["event"] == "sequestro_reescrito")
    assert linha["escrita_aceita"] == {"aa:bb:cc:00:00:02": True, "aa:bb:cc:00:00:03": True}
    assert linha["nascimento_condenado"] == ["aa:bb:cc:00:00:03"]


def test_sem_condenado_o_campo_nao_aparece():
    daemon = _daemon_v24(_Controle(), _cartorio())
    linha = next(r for r in _rodar(daemon, 1) if r["event"] == "sequestro_reescrito")
    assert "nascimento_condenado" not in linha


def test_o_condenado_continua_sendo_reescrito():
    controle = _Controle()
    _rodar(_daemon_v24(controle, _cartorio(UNIQ_2, UNIQ_3)), 3)
    assert controle.reescritos == [[UNIQ_2, UNIQ_3]] * 3


def test_nenhum_endereco_inteiro_no_diario():
    daemon = _daemon_v24(_Controle(), _cartorio(UNIQ_3))
    texto = repr(_rodar(daemon, 1))
    for inteiro in ("12:34", "1234", UNIQ_2, UNIQ_3):
        assert inteiro not in texto
    linha = next(r for r in _rodar(_daemon_v24(_Controle(), _cartorio()), 1)
                 if r["event"] == "sequestro_reescrito")
    assert linha["uniqs"] == ["aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03"]


def test_o_sequestro_longo_deixa_prova_nos_marcos():
    registros = _rodar(_daemon_v24(_Controle(), _cartorio()), 12)
    segue = [r for r in registros if r["event"] == "sequestro_segue"]
    assert sorted(r["no"] for r in segue) == [NO_2, NO_3]
    assert all(r["reescritas"] == 10 and r["pids"] == [STEAM] for r in segue)
    assert conn.MARCOS_DA_REESCRITA[:3] == (10, 100, 1_000)


def _alvo_do_radio() -> Instancia:
    return Instancia(
        instancia="000E", uniq=MAC_3, adaptador="aa:bb:cc:00:00:ce", hw_version="0x0811",
        input_n=None, hidraw=NO_3, transporte="bt",
    )


def test_o_carimbo_nao_afirma_a_lampada_pelas_duas_portas():
    alvo = _alvo_do_radio()
    pelo_diario = sdb.veredito_do_nascimento(
        instancias=[alvo],
        nascimentos={
            "000e": sdb.Nascimento(
                instancia="000E", quando=0.0, no=NO_3, transporte="bt",
                escritor=(STEAM,), sujo=True,
            )
        },
    )[0]
    cartorio = CartorioDoNascimento()
    cartorio.observar([], 0.0)
    cartorio.observar([alvo], 1.0)
    pela_sonda = cartorio.carimbar(
        [Leitura(alvo=alvo, confianca=CONFIANCA_LIMPA, porque="limpa")], 1.2,
        nos_segurados={NO_3},
    )[0].leitura
    for leitura in (pelo_diario, pela_sonda):
        assert leitura.pede_reconexao
        assert "pode não obedecer" in leitura.porque
        assert "a barra não obedece" not in leitura.porque
        assert "só a reconexão" not in leitura.porque


_DEGRAU = "degrau-de-mentira"


class _Diario:
    def __init__(self):
        self.linhas: list[tuple[str, str, dict[str, Any]]] = []

    def _anotar(self, nivel) -> Callable[..., None]:
        def _dizer(evento, **campos):
            self.linhas.append((nivel, evento, campos))

        return _dizer

    def __getattr__(self, nivel) -> Callable[..., None]:
        if nivel.startswith("_") or nivel == "linhas":
            raise AttributeError(nivel)
        return self._anotar(nivel)

    def dos(self, evento) -> list[dict[str, Any]]:
        return [campos for _n, e, campos in self.linhas if e == evento]


@pytest.fixture
def ensaio_v25(
    mesa: SimpleNamespace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> SimpleNamespace:
    monkeypatch.setattr(xdg_paths, "config_dir", lambda ensure=False: tmp_path)
    diario = _Diario()
    monkeypatch.setattr(hotkey, "logger", diario)
    luzes: list[list[Any]] = []

    async def _luz(daemon, cores):
        luzes.append(list(cores))

    monkeypatch.setattr(hotkey, "_sinalizar_lightbar", _luz)
    monkeypatch.setattr(hotkey, "_appid_do_jogo_da_vez", lambda _d: None)
    escada = SimpleNamespace(passo=None, subiu=[], de_pe=[])
    monkeypatch.setattr(
        ponte_tentativa, "avancar_por_gesto", lambda daemon, jogo_vivo: escada.passo)
    monkeypatch.setattr(
        ponte_tentativa, "degrau_subiu", lambda daemon, degrau: escada.subiu.append(degrau))
    monkeypatch.setattr(
        ponte_tentativa, "gesto_deixou_de_pe",
        lambda daemon, **campos: escada.de_pe.append(campos))
    velho = _Pad(None, "dualsense", vp.CAMINHO_DUALSENSE)
    mesa.daemon._gamepad_device = velho
    mesa.daemon.config.gamepad_emulation_enabled = True
    return SimpleNamespace(m=mesa, diario=diario, luzes=luzes, escada=escada, velho=velho)


def _o_p1_novo(b: SimpleNamespace):
    novo = b.m.estado.pads.get("None")
    atual = b.m.daemon._gamepad_device
    return atual if atual is not None and atual is novo and atual is not b.velho else None


def _pisca_de_falha(b: SimpleNamespace) -> list[list[Any]]:
    return [seq for seq in b.luzes if seq and seq[0][0] == hotkey.COR_AVISO_RISCO]


def test_o_ps_r3_com_o_p1_em_voo_nao_acusa_e_anda_o_degrau(ensaio_v25):
    b = ensaio_v25
    b.escada.passo = SimpleNamespace(
        caminho=hotkey.PONTE_XBOX, degrau=_DEGRAU, motivo="teste", pulados=[])
    _no_laco(b.m, hotkey.build_next_bridge_callback(b.m.daemon))
    assert b.diario.dos("ponte_nao_subiu") == []
    assert _pisca_de_falha(b) == []
    novo = _o_p1_novo(b)
    assert novo is not None and novo.caminho == vp.CAMINHO_XBOX
    assert b.m.estado.pedidos == ["hefesto-nascimento-do-pad"]
    assert b.escada.subiu == [_DEGRAU]
    assert [c["caminho"] for c in b.escada.de_pe] == [hotkey.PONTE_XBOX]
    trocas = b.diario.dos("ponte_trocada_por_gesto")
    assert len(trocas) == 1 and trocas[0]["efetiva"] == hotkey.PONTE_XBOX
    assert trocas[0]["ok"] is True
    assert b.m.estado.ordem.index("respondeu") > b.m.estado.ordem.index(_PEDIDO)


def test_o_ps_r3_com_o_fio_que_falha_acusa_com_a_ponte_que_ficou(ensaio_v25, monkeypatch):
    b = ensaio_v25
    b.escada.passo = SimpleNamespace(
        caminho=hotkey.PONTE_XBOX, degrau=_DEGRAU, motivo="teste", pulados=[])
    fabrica = vp.make_virtual_pad

    def _o_xbox_nao_sobe(flavor, **kw):
        pad = fabrica(flavor, **kw)
        return None if kw.get("caminho") == vp.CAMINHO_XBOX else pad

    monkeypatch.setattr(vp, "make_virtual_pad", _o_xbox_nao_sobe)
    _no_laco(b.m, hotkey.build_next_bridge_callback(b.m.daemon))
    acusadas = b.diario.dos("ponte_nao_subiu")
    assert len(acusadas) == 1
    assert acusadas[0]["pedida"] == hotkey.PONTE_XBOX
    assert acusadas[0]["efetiva"] == hotkey.PONTE_DUALSENSE
    assert len(_pisca_de_falha(b)) == 1
    assert b.escada.subiu == [] and b.escada.de_pe == []


def test_dois_apertos_no_meio_do_voo_andam_dois_degraus(ensaio_v25):
    b = ensaio_v25
    daemon = b.m.daemon
    daemon._gamepad_device = _Pad(None, "nintendo", None)
    daemon.config.gamepad_flavor = "nintendo"
    daemon.config.gamepad_caminho = None
    gesto = hotkey.build_next_bridge_callback(daemon)

    async def _dois():
        primeiro = asyncio.ensure_future(gesto())
        limite = time.monotonic() + _GUARDA_S
        while _PEDIDO not in b.m.estado.ordem:
            assert time.monotonic() < limite
            await asyncio.sleep(_TIQUE_S)
        assert not b.m.estado.soltar.is_set()
        assert hotkey.ponte_atual(daemon) == hotkey.PONTE_DUALSENSE
        await gesto()
        await primeiro

    _no_laco(b.m, _dois)
    pedidas = [(c["de"], c["para"]) for c in b.diario.dos("ponte_troca_pedida_por_gesto")]
    assert pedidas == [
        (hotkey.MODO_NINTENDO, hotkey.PONTE_DUALSENSE),
        (hotkey.PONTE_DUALSENSE, hotkey.PONTE_XBOX),
    ]
    novo = _o_p1_novo(b)
    assert novo is not None and novo.caminho == vp.CAMINHO_XBOX
    assert b.diario.dos("ponte_nao_subiu") == []
    assert _pisca_de_falha(b) == []
    trocas = b.diario.dos("ponte_trocada_por_gesto")
    assert [t["efetiva"] for t in trocas] == [hotkey.PONTE_XBOX]


def test_o_segundo_aperto_para_mouse_e_teclado_larga_o_pad_em_voo_sem_acusar(ensaio_v25):
    b = ensaio_v25
    daemon = b.m.daemon
    gesto = hotkey.build_next_bridge_callback(daemon)

    async def _dois():
        primeiro = asyncio.ensure_future(gesto())
        limite = time.monotonic() + _GUARDA_S
        while _PEDIDO not in b.m.estado.ordem:
            assert time.monotonic() < limite
            await asyncio.sleep(_TIQUE_S)
        assert daemon._gamepad_device is None
        await gesto()
        await primeiro

    _no_laco(b.m, _dois)
    pedidas = [(c["de"], c["para"]) for c in b.diario.dos("ponte_troca_pedida_por_gesto")]
    assert pedidas == [
        (hotkey.PONTE_DUALSENSE, hotkey.PONTE_XBOX),
        (hotkey.PONTE_XBOX, hotkey.PONTE_MOUSE_TECLADO),
    ]
    assert hotkey.ponte_atual(daemon) == hotkey.PONTE_MOUSE_TECLADO
    assert b.diario.dos("ponte_nao_subiu") == []
    assert _pisca_de_falha(b) == []
    trocas = b.diario.dos("ponte_trocada_por_gesto")
    assert [t["efetiva"] for t in trocas] == [hotkey.PONTE_MOUSE_TECLADO]


def test_o_ps_r3_sem_o_p1_em_voo_da_o_veredito_na_hora(ensaio_v25):
    b = ensaio_v25
    _soltar_v25(b.m)
    fio = threading.Thread(
        target=lambda: asyncio.run(hotkey.build_next_bridge_callback(b.m.daemon)()))
    fio.start()
    fio.join(timeout=_GUARDA_S)
    assert not fio.is_alive()
    assert gp.o_p1_que_nasce(b.m.daemon) is None
    assert hotkey.ponte_atual(b.m.daemon) == hotkey.PONTE_XBOX
    trocas = b.diario.dos("ponte_trocada_por_gesto")
    assert len(trocas) == 1 and trocas[0]["efetiva"] == hotkey.PONTE_XBOX
    assert b.diario.dos("ponte_nao_subiu") == [] and _pisca_de_falha(b) == []


def test_a_ponte_de_pe_conta_o_pedido_em_voo_e_o_descartado_volta_a_mouse_e_teclado(ensaio_v25):
    b = ensaio_v25
    daemon = b.m.daemon
    daemon._gamepad_device = None
    daemon.config.gamepad_emulation_enabled = False
    assert hotkey.ponte_atual(daemon) == hotkey.PONTE_MOUSE_TECLADO

    async def _pedir_e_descartar() -> tuple[str, str]:
        hotkey._aplicar_ponte(daemon, hotkey.PONTE_XBOX)
        em_voo = hotkey.ponte_atual(daemon)
        hotkey._aplicar_ponte(daemon, hotkey.PONTE_MOUSE_TECLADO)
        return em_voo, hotkey.ponte_atual(daemon)

    em_voo, depois = _no_laco(b.m, _pedir_e_descartar)
    assert em_voo == hotkey.PONTE_XBOX
    assert depois == hotkey.PONTE_MOUSE_TECLADO


_P1_V26 = "aabbcc000001"


_PEDIDAS = ("xbox", "nintendo")


@pytest.fixture
def _lar_v26(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(xdg_paths, "config_dir", lambda ensure=False: tmp_path)
    yield


@pytest.fixture
def ensaio_v26(mesa: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    monkeypatch.setattr(mesa.daemon.controller, "primary_uniq", _P1_V26, raising=False)
    original = vp.make_virtual_pad

    def _fabrica(flavor, **kwargs):
        if kwargs.get("identity") == _P1_V26:
            flavor = em.mascara_efetiva(_P1_V26, flavor)
            kwargs = {**kwargs, "identity": None}
        return original(flavor, **kwargs)

    monkeypatch.setattr(vp, "make_virtual_pad", _fabrica)
    gravadas: list[tuple[str | None, Any]] = []

    def _gravar(modo, **kw):
        pad = mesa.daemon._gamepad_device
        mesa.gravados.append((modo, pad))
        gravadas.append((kw.get("mascara"), pad))
        return "Ensaio"

    monkeypatch.setattr(mesa.daemon, "gravar_o_modo_escolhido", _gravar)
    tabelas: list[Any] = []
    monkeypatch.setattr(mesa.daemon, "_devolver_as_tabelas_do_perfil",
                        lambda: tabelas.append(mesa.daemon._gamepad_device))
    velho = _Pad(None, "dualsense", vp.CAMINHO_DUALSENSE)
    mesa.daemon._gamepad_device = velho
    mesa.daemon.config.gamepad_emulation_enabled = True
    return SimpleNamespace(m=mesa, velho=velho, gravadas=gravadas, tabelas=tabelas)


def _o_p1_novo_v26(b: SimpleNamespace):
    novo = b.m.estado.pads.get("None")
    atual = b.m.daemon._gamepad_device
    return atual if atual is not None and atual is novo else None


def _mascara_pela_ipc(b: SimpleNamespace, flavor):
    ipc = _Ipc(b.m.daemon)
    cast(Any, ipc).store = None
    return _no_laco(b.m, lambda: ipc._handle_gamepad_mask_set({"flavor": flavor}))


@pytest.mark.usefixtures("_lar_v26")
@pytest.mark.parametrize("pedida", _PEDIDAS)
def test_o_modo_pela_ipc_diz_falhou_e_nao_grava(ensaio_v26, pedida):
    ensaio_v26.m.estado.falhar = True
    resposta = _mascara_pela_ipc(ensaio_v26, pedida)
    _respondeu_depois_do_pad(ensaio_v26.m)
    assert resposta["status"] == "failed" and resposta["enabled"] is False
    assert resposta["motivo"] == "aparelho_nao_vestiu"
    assert ensaio_v26.gravadas == []


@pytest.mark.usefixtures("_lar_v26")
@pytest.mark.parametrize("pedida", _PEDIDAS)
def test_o_modo_pela_ipc_responde_depois_do_pad_vestido(ensaio_v26, pedida):
    resposta = _mascara_pela_ipc(ensaio_v26, pedida)
    novo = _o_p1_novo_v26(ensaio_v26)
    assert novo is not None and novo.flavor == pedida
    _respondeu_depois_do_pad(ensaio_v26.m)
    assert resposta["status"] == "ok" and resposta["flavor"] == pedida
    assert ensaio_v26.gravadas == [(pedida, novo)]


@pytest.mark.usefixtures("_lar_v26")
@pytest.mark.parametrize("ponte", [hotkey.PONTE_XBOX, hotkey.PONTE_DUALSENSE])
def test_o_ps_r3_repetido_em_voo_grava_o_modo_uma_vez_depois_do_pad(ensaio_v26, ponte):
    if ponte == hotkey.PONTE_DUALSENSE:
        ensaio_v26.velho.caminho = vp.CAMINHO_XBOX
        ensaio_v26.velho.flavor = "xbox"
    hotkey._aplicar_ponte(ensaio_v26.m.daemon, ponte)
    _tique(ensaio_v26.m)
    assert gp.o_p1_que_nasce(ensaio_v26.m.daemon) is not None
    hotkey._aplicar_ponte(ensaio_v26.m.daemon, ponte)
    assert ensaio_v26.m.gravados == []
    assert ensaio_v26.tabelas == []
    _ate_v26(ensaio_v26.m, lambda: _o_p1_novo_v26(ensaio_v26) is not None)
    _tique(ensaio_v26.m)
    novo = _o_p1_novo_v26(ensaio_v26)
    assert len(ensaio_v26.m.estado.pedidos) == 1
    _ninguem_esperou_o_p1(ensaio_v26.m, "", "o PS + R3 ou o tique")
    assert ensaio_v26.m.gravados == [("gamepad", novo)]
    assert ensaio_v26.tabelas == [novo]


@pytest.mark.usefixtures("_lar_v26")
def test_dois_pedidos_iguais_pela_ipc_esperam_o_mesmo_pad(ensaio_v26):
    ensaio_v26.m.daemon._gamepad_device = None
    ensaio_v26.m.daemon.config.gamepad_emulation_enabled = False
    ipc = _Ipc(ensaio_v26.m.daemon)
    params = {"enabled": True, "caminho": "xbox", "origin": "manual"}

    async def _dois() -> list[Any]:
        primeiro = asyncio.ensure_future(ipc._handle_gamepad_emulation_set(dict(params)))
        limite = time.monotonic() + _GUARDA_S
        while _PEDIDO not in ensaio_v26.m.estado.ordem:
            assert time.monotonic() < limite
            await asyncio.sleep(_TIQUE_S)
        assert not ensaio_v26.m.estado.soltar.is_set()
        segundo = asyncio.ensure_future(ipc._handle_gamepad_emulation_set(dict(params)))
        return list(await asyncio.gather(primeiro, segundo))

    respostas = _no_laco(ensaio_v26.m, _dois)
    novo = _o_p1_novo_v26(ensaio_v26)
    assert novo is not None and len(ensaio_v26.m.estado.pedidos) == 1
    _respondeu_depois_do_pad(ensaio_v26.m)
    assert all(r["status"] == "ok" and r["enabled"] is True for r in respostas)
    assert ensaio_v26.m.gravados == [("gamepad", novo)]
    assert ensaio_v26.tabelas == [novo]


@pytest.mark.usefixtures("_lar_v26")
@pytest.mark.parametrize("rota", ["gamepad.emulation.set", "gamepad.mask.set"])
def test_o_teto_da_interface_e_o_prazo_do_daemon_com_folga(rota):
    teto = getattr(protocolo_do_ipc, "TETO_DO_GESTO_QUE_PEDE_O_P1_S", None)
    prazo = getattr(protocolo_do_ipc, "PRAZO_DO_P1_QUE_NASCE_S", None)
    assert teto is not None and prazo is not None
    assert getattr(gp, "PRAZO_DO_P1_QUE_NASCE_S", None) is prazo
    espera = inspect.signature(gp.esperar_o_p1_que_nasce).parameters["prazo_s"].default
    assert espera == prazo
    assert ipc_bridge.TETOS[rota] == teto > prazo, (
        f"{rota}: a interface desiste aos {ipc_bridge.TETOS[rota]} s, e o daemon "
        f"espera o P1 por {prazo} s")


@pytest.mark.usefixtures("_lar_v26")
@pytest.mark.parametrize("modo", ["gamepad", "desktop", "native"])
def test_a_transicao_de_modo_espera_cada_passo_pelo_teto_dele(monkeypatch, modo):
    from hefesto_dualsense4unix.app.actions.jogar import painel
    from hefesto_dualsense4unix.interface.pacotes import a01_jogar, ponte

    chamadas: list[tuple[str, Any]] = []

    def _safe_call(rota, _params = None, timeout = None) -> tuple[bool, Any]:
        chamadas.append((rota, timeout))
        return True, {"status": "ok"}

    monkeypatch.setattr(ipc_bridge, "_safe_call", _safe_call)
    plano = painel.plano_do_modo(modo)
    assert plano
    assert a01_jogar._aplicar(ponte, plano) is True
    assert [m for m, _ in chamadas] == [m for m, _ in plano]
    for metodo, prazo in chamadas:
        assert prazo == ipc_bridge.teto(metodo)
    if modo == "gamepad":
        assert dict(chamadas)["gamepad.emulation.set"] == (
            protocolo_do_ipc.TETO_DO_GESTO_QUE_PEDE_O_P1_S)


_SALVAR_EMULACAO_REAL = session.save_gamepad_emulation


_PREFERENCIA_REAL = session.load_gamepad_preference


class _VpadV27:
    def __init__(self, mascara, identity: str | None, caminho: str | None):
        self.flavor = mascara
        self.identity = identity
        self.backend = "uhid" if vp.quer_uhid(caminho, mascara) else "uinput"
        vp._pendurar_o_caminho(self, vp.caminho_resolvido(caminho, mascara))
        self.parado = False

    def stop(self):
        self.parado = True


def _fabrica(flavor, *, identity = None, caminho = None, **_kw) -> _VpadV27:
    return _VpadV27(em.mascara_efetiva(identity, flavor), identity, caminho)


def _parar(
    daemon, *, persist = True, release_grab = True, materializar = True,
    estacionar = True,
):
    if daemon._gamepad_device is not None:
        daemon._gamepad_device.stop()
    daemon._gamepad_device = None
    daemon.config.gamepad_emulation_enabled = False


class _Store:
    native_mode_active = False

    def bump(self, *_a, **_k):
        return None


class _Daemon:
    def __init__(self):
        self.config = SimpleNamespace(
            gamepad_flavor="dualsense",
            gamepad_emulation_enabled=False,
            gamepad_caminho=None,
            gamepad_caminho_global=None,
            coop_enabled=True,
            rumble_active=(0, 0),
        )
        self.controller = SimpleNamespace(
            primary_uniq=P1, hidraw_path=lambda uniq=None: None
        )
        self._gamepad_device: Any = None
        self._mouse_device = None
        self._coop_manager: Any = None
        self.store = _Store()
        self._emu_lock = threading.Lock()
        self._native_mode = False
        self._emu_manual_ts = 0.0
        self._mode_from_profile: Any = None
        self._mascara_adiada_por_jogo: Any = None
        self._gamepad_multi_log = ""
        self._last_rebackend_ts = float("-inf")
        self.display_authority = "unknown"
        self._devolver_as_tabelas_do_perfil = lambda: None
        for nome in (
            "set_gamepad_emulation",
            "set_gamepad_emulation_desfecho",
            "aplicar_gamepad_para_multiplos_controles",
            "_log_gamepad_multi",
            "_restore_emulation_from_stash",
            "_esquecer_mascara_adiada",
        ):
            setattr(self, nome, functools.partial(getattr(lifecycle.Daemon, nome), self))

    def set_native_mode(self, enabled, **_kw):
        self._native_mode = bool(enabled)
        return True

    def is_native_mode(self):
        return self._native_mode

    def contar_controles_fisicos(self):
        return 2


def _dublar_a_borda(monkeypatch: pytest.MonkeyPatch, nascidos: list[Any]):
    def _fabrica_que_conta(flavor, **kw) -> _VpadV27:
        pad = _fabrica(flavor, **kw)
        nascidos.append(pad)
        return pad

    monkeypatch.setattr(vp, "make_virtual_pad", _fabrica_que_conta)
    dubles: dict[str, Any] = {
        "_set_controller_grab": lambda d, g: None,
        "_materialize_launch_env": lambda d: None,
        "start_motion_reader": lambda d, dev: None,
        "read_primary_calibration": lambda d: None,
        "make_primary_rumble_sink": lambda d: None,
        "make_primary_replica_sinks": lambda d: {},
        "controller_allows_uhid": lambda d: True,
        "vpad_vivo": lambda dev: True,
        "_deve_promover_backend": lambda *a, **k: False,
    }
    for nome, valor in dubles.items():
        monkeypatch.setattr(gp, nome, valor)


@pytest.fixture
def _ensaio(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    _dublar_a_borda(monkeypatch, [])
    monkeypatch.setattr(gp, "stop_gamepad_emulation", _parar)
    monkeypatch.setattr(coop_mod, "numero_do_nome_do_primario", lambda d, fallback=1: 1)
    monkeypatch.setattr(
        coop_mod, "get_coop_manager",
        lambda d: SimpleNamespace(sync=lambda force=False, origem=None: None),
    )
    monkeypatch.setattr(session, "save_gamepad_emulation", lambda *a, **k: None)
    monkeypatch.setattr(session, "load_gamepad_preference", lambda: (None, None))
    (xdg_paths.config_dir(ensure=True) / em.ARQUIVO_DE_MASCARAS_DE_ANTES).unlink(missing_ok=True)
    yield


def _mesa_no_modo_xbox(mascara: str | None = None) -> _Daemon:
    d = _Daemon()
    if mascara is not None:
        d.config.gamepad_flavor = mascara
    desfecho = gp.start_gamepad_emulation_desfecho(d, None, origin="profile", caminho="xbox")
    assert desfecho == gp.EMU_APLICADO
    assert vp.caminho_do_vpad(d._gamepad_device) == "xbox"
    assert gp.caminho_da_sessao(d) == "xbox"
    return d


def _pela_ordem_do_coop(d: _Daemon):
    coop = coop_mod.CoopManager(d)  # type: ignore[arg-type]
    coop._derrubar_para_renascer(coop_mod._CHAVE_DO_P1)
    coop._reerguer_o_p1()


def _pelo_revive(d: _Daemon):
    _parar(d)
    d.config.gamepad_emulation_enabled = True
    assert gp.upgrade_primary_vpad_to_uhid(d) is True  # type: ignore[arg-type]


def _pela_saida_do_modo_nativo(d: _Daemon):
    _parar(d)
    d._native_emu_stash = {"gamepad": [True, "dualsense"]}  # type: ignore[attr-defined]
    d._restore_emulation_from_stash()


def _por_dois_controles_na_mesa(d: _Daemon):
    _parar(d)
    assert d.aplicar_gamepad_para_multiplos_controles() == lifecycle.APLICADO


def _pelo_juiz_das_mascaras(d: _Daemon):
    d.config.gamepad_flavor = "dualsense"
    assert gp.reconciliar_as_mascaras(d) == gp.EMU_APLICADO


RESTARTS: dict[str, tuple[Any, str | None]] = {
    "ordem_do_coop": (_pela_ordem_do_coop, None),
    "revive_pos_falha_total": (_pelo_revive, None),
    "saida_do_modo_nativo": (_pela_saida_do_modo_nativo, None),
    "dois_controles_na_mesa": (_por_dois_controles_na_mesa, None),
    "mascara_reconciliada": (_pelo_juiz_das_mascaras, "nintendo"),
}


@pytest.mark.usefixtures("_ensaio")
@pytest.mark.parametrize("motivo", sorted(RESTARTS))
def test_todo_restart_renasce_no_modo_do_dono(motivo):
    restart, mascara = RESTARTS[motivo]
    d = _mesa_no_modo_xbox(mascara)
    with structlog.testing.capture_logs() as diario:
        restart(d)

    assert d._gamepad_device is not None
    assert vp.caminho_do_vpad(d._gamepad_device) == "xbox"
    assert gp.caminho_da_sessao(d) == "xbox"
    assert {"event": "p1_reerguido", "motivo": motivo, "caminho": "xbox"} in [
        {k: r.get(k) for k in ("event", "motivo", "caminho")} for r in diario
    ]


@pytest.mark.usefixtures("_ensaio")
@pytest.mark.parametrize(
    ("dono", "backend"), [("dualsense", "uhid"), ("xbox", "uinput")], ids=["dualsense", "xbox"]
)
def test_a_promocao_segue_o_dono_e_nao_o_pad_velho(dono, backend):
    d = _Daemon()
    d.config.gamepad_emulation_enabled = True
    d.config.gamepad_caminho = dono
    velho = _VpadV27("dualsense", P1, "dualsense")
    velho.backend = "uinput"
    d._gamepad_device = velho
    from hefesto_dualsense4unix.integrations import uhid_gamepad

    assert vp.motivo_da_degradacao(velho) is not None
    with pytest.MonkeyPatch.context() as mp, structlog.testing.capture_logs() as diario:
        mp.setattr(uhid_gamepad, "uhid_available", lambda: True)
        assert gp.upgrade_primary_vpad_to_uhid(d) is True  # type: ignore[arg-type]
    assert d._gamepad_device.backend == backend
    assert vp.caminho_do_vpad(d._gamepad_device) == dono
    assert {"event": "p1_reerguido", "motivo": "promocao_uhid", "caminho": dono} in [
        {k: r.get(k) for k in ("event", "motivo", "caminho")} for r in diario
    ]


@pytest.fixture
def _arquivo_do_caminho() -> Iterator[Any]:
    pasta = xdg_paths.config_dir(ensure=True)
    alvo = pasta / "gamepad_caminho.flag"
    marca = pasta / session.MARCA_DO_CAMINHO_DEVOLVIDO
    alvo.unlink(missing_ok=True)
    marca.unlink(missing_ok=True)
    yield alvo
    alvo.unlink(missing_ok=True)
    marca.unlink(missing_ok=True)


class _DaemonDoGesto:
    def __init__(self):
        self.config = SimpleNamespace(gamepad_caminho=None, gamepad_caminho_global=None)

    def _janela_de_jogo_em_foco(self):
        return False


def test_o_gesto_fora_do_jogo_grava_com_a_origem(_arquivo_do_caminho):
    gp._guardar_o_caminho(_DaemonDoGesto(), "xbox", origin="manual")  # type: ignore[arg-type]

    assert session.load_gamepad_caminho_com_origem() == ("xbox", "gesto_fora_do_jogo")


def test_a_escolha_do_usuario_com_origem_sobrevive_aos_boots(_arquivo_do_caminho):
    gp._guardar_o_caminho(_DaemonDoGesto(), "xbox", origin="manual")  # type: ignore[arg-type]

    for _boot in range(2):
        lido = lifecycle._a_escolha_do_usuario_sem_o_vazamento(
            *session.load_gamepad_caminho_com_origem()
        )
        assert lido == "xbox"
    assert session.load_gamepad_caminho_com_origem() == ("xbox", "gesto_fora_do_jogo")


def test_o_legado_sem_origem_volta_uma_vez(_arquivo_do_caminho):
    _arquivo_do_caminho.write_text("xbox\n", encoding="utf-8")

    primeiro = lifecycle._a_escolha_do_usuario_sem_o_vazamento(
        *session.load_gamepad_caminho_com_origem()
    )
    assert primeiro == "dualsense"
    assert session.load_gamepad_caminho_com_origem() == ("dualsense", "migracao_unica")

    _arquivo_do_caminho.write_text("xbox\n", encoding="utf-8")
    segundo = lifecycle._a_escolha_do_usuario_sem_o_vazamento(
        *session.load_gamepad_caminho_com_origem()
    )
    assert segundo == "xbox"


def test_arquivo_ilegivel_e_ninguem_escolheu(_arquivo_do_caminho):
    _arquivo_do_caminho.write_text("{quebrado", encoding="utf-8")
    assert session.load_gamepad_caminho_com_origem() == (None, None)


@pytest.mark.parametrize("modo", ["dualsense", "xbox"])
def test_o_gesto_do_modo_grava_fora_do_fio_do_laco(modo, _lar_v27, monkeypatch):
    _dublar_a_borda(monkeypatch, [])
    monkeypatch.setattr(gp, "stop_gamepad_emulation", _parar)
    monkeypatch.setattr(coop_mod, "numero_do_nome_do_primario", lambda d, fallback=1: 1)
    monkeypatch.setattr(coop_mod, "get_coop_manager", lambda d: SimpleNamespace(
        sync=lambda force=False, origem=None: None))
    no_laco: list[str] = []
    real = os

    def trocar(origem, destino):
        if escrita_inteira.no_fio_do_laco():
            no_laco.append(Path(destino).name)
        real.replace(origem, destino)

    monkeypatch.setattr(escrita_inteira, "os", SimpleNamespace(**{**vars(real), "replace": trocar}))

    async def gesto():
        return gp.start_gamepad_emulation_desfecho(_Daemon(), modo, origin="manual", caminho=modo)

    assert asyncio.run(gesto()) == gp.EMU_APLICADO
    assert escrita_inteira.esperar_a_fila(10.0)
    assert no_laco == [], "A-TROCA-DE-MODO-NAO-GRAVA-NO-DISCO-DENTRO-DO-LACO-01"
    assert session.load_gamepad_emulation() == (True, modo)
    assert session.load_gamepad_caminho_com_origem() == (modo, session.ORIGEM_DO_GESTO_FORA_DO_JOGO)


@pytest.mark.parametrize("modo", ["dualsense", "xbox"])
@pytest.mark.parametrize("espera", [True, False])
def test_o_pad_que_espera_o_login_nao_avisa_falha(modo, espera, _lar_v27, monkeypatch):
    from hefesto_dualsense4unix.integrations import uinput_gamepad as ug

    _dublar_a_borda(monkeypatch, [])
    monkeypatch.setattr(vp, "make_virtual_pad", lambda *_a, **_k: None)
    monkeypatch.setattr(coop_mod, "numero_do_nome_do_primario", lambda d, fallback=1: 1)
    monkeypatch.setattr(ug, "a_conta_que_espera_o_login", lambda: "lingering" if espera else None)

    with structlog.testing.capture_logs() as diario:
        assert gp.start_gamepad_emulation_desfecho(
            _Daemon(), modo, origin="profile", caminho=modo) == gp.EMU_FALHOU
    falha = [(r["log_level"], r.get("causa")) for r in diario
             if r["event"] in ("gamepad_emulation_start_failed", "gamepad_emulation_espera_o_login")]
    assert falha == ([("info", "uinput_espera_o_login")] if espera else [("warning", None)])


@pytest.fixture
def _lar_v27(monkeypatch: pytest.MonkeyPatch, tmp_path):
    for var, sub in (("XDG_CONFIG_HOME", "config"), ("XDG_STATE_HOME", "state")):
        monkeypatch.setenv(var, str(tmp_path / sub))
    casa = xdg_paths.config_dir(ensure=True)
    if not str(casa).startswith(str(tmp_path)):
        pytest.exit(f"a régua ia ler o config_dir de verdade: {casa}", returncode=3)
    return casa


DE_FORA = "Desktop do Usuário"


@pytest.fixture
def _lar_do_boot(monkeypatch: pytest.MonkeyPatch, _lar_v27) -> Iterator[list[Any]]:
    monkeypatch.setattr(session, "load_gamepad_preference", _PREFERENCIA_REAL)
    _SALVAR_EMULACAO_REAL(True, "dualsense")
    session.save_last_profile(DE_FORA)
    loader.save_profile(
        Profile(
            name=DE_FORA,
            match=MatchAny(),
            mode=ProfileModeConfig(kind="gamepad", caminho="xbox"),
        ),
        origem="teste",
    )
    nascidos: list[Any] = []
    _dublar_a_borda(monkeypatch, nascidos)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.launch_env.materialize_launch_env",
        lambda daemon: None,
    )
    yield nascidos


def _config_do_boot() -> lifecycle.DaemonConfig:
    return lifecycle.DaemonConfig(  # type: ignore[arg-type]
        poll_hz=200, ipc_enabled=False, udp_enabled=False,
        autoswitch_enabled=False, mouse_emulation_enabled=False,
        keyboard_emulation_enabled=False, ps_button_action="none",
        mic_button_toggles_system=False,
    )


async def _o_boot(*, com_foco, controle = None, nome = DE_FORA) -> lifecycle.Daemon:
    store = StateStore()
    estado = ControllerState(
        battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
        transport="usb", buttons_pressed=frozenset(),
    )
    daemon = lifecycle.Daemon(
        controller=controle or FakeController(transport="usb", states=[estado]),
        bus=EventBus(), store=store, config=_config_do_boot(),
    )
    corrida = asyncio.create_task(daemon.run())
    try:
        for _ in range(600):
            if store.active_profile == nome and store.counter("poll.tick"):
                break
            await asyncio.sleep(0.01)
        assert store.active_profile == nome
        if com_foco:
            from hefesto_dualsense4unix.profiles.manager import gerente_do_daemon

            gerente_do_daemon(daemon, store=store).activate(
                nome, origin="autoswitch"
            )
    finally:
        daemon.stop()
        await corrida
    return daemon


@pytest.mark.parametrize("com_foco", [False, True], ids=["sem-foco", "com-foco"])
def test_o_boot_nasce_no_modo_do_perfil_uma_vez(com_foco, _lar_do_boot):
    with structlog.testing.capture_logs() as diario:
        daemon = asyncio.run(_o_boot(com_foco=com_foco))

    partidas = [r for r in diario if r["event"] == "gamepad_emulation_started"]
    assert [r.get("caminho") for r in partidas] == ["xbox"]
    assert len(_lar_do_boot) == 1
    assert vp.caminho_do_vpad(_lar_do_boot[0]) == "xbox"
    assert gp.caminho_da_sessao(daemon) == "xbox"
    assert {"event": "modo_do_boot_pelo_perfil", "perfil": DE_FORA, "caminho": "xbox"} in [
        {k: r.get(k) for k in ("event", "perfil", "caminho")} for r in diario
    ]


def test_sem_perfil_que_opine_o_boot_e_o_de_sempre(_lar_do_boot, monkeypatch):
    loader.save_profile(
        Profile(name=DE_FORA, match=MatchAny()), origem="teste"
    )
    with structlog.testing.capture_logs() as diario:
        daemon = asyncio.run(_o_boot(com_foco=False))
    partidas = [r.get("caminho") for r in diario if r["event"] == "gamepad_emulation_started"]
    assert partidas == ["dualsense"]
    assert gp.caminho_da_sessao(daemon) is None


@pytest.mark.parametrize("com_foco", [False, True], ids=["sem-foco", "com-foco"])
def test_o_boot_veste_a_mascara_do_perfil_uma_vez(com_foco, _lar_do_boot):
    loader.save_profile(
        Profile(
            name=DE_FORA,
            match=MatchAny(),
            mode=ProfileModeConfig(kind="gamepad", gamepad_flavor="xbox", caminho="xbox"),
        ),
        origem="teste",
    )
    with structlog.testing.capture_logs() as diario:
        asyncio.run(_o_boot(com_foco=com_foco))

    partidas = [r for r in diario if r["event"] == "gamepad_emulation_started"]
    assert [(r.get("caminho"), r.get("flavor")) for r in partidas] == [("xbox", "xbox")]
    assert len(_lar_do_boot) == 1 and _lar_do_boot[0].flavor == "xbox"


def test_o_boot_restaura_a_escolha_de_janela_e_nasce_no_modo_do_usuario(_lar_do_boot):
    from hefesto_dualsense4unix.profiles.schema import MatchCriteria

    loader.save_profile(
        Profile(
            name="Jogo de janela",
            match=MatchCriteria(window_class=["jogo-de-janela"]),
            mode=ProfileModeConfig(kind="gamepad", caminho="xbox"),
        ),
        origem="teste",
    )
    loader.save_profile(Profile(name="Outro", match=MatchAny()), origem="teste")
    session.save_last_profile("Jogo de janela")
    session.save_active_marker("Outro")
    assert session.resolve_boot_profile() == "Jogo de janela"
    with structlog.testing.capture_logs() as diario:
        daemon = asyncio.run(_o_boot(com_foco=False, nome="Jogo de janela"))

    partidas = [r.get("caminho") for r in diario if r["event"] == "gamepad_emulation_started"]
    assert partidas == ["xbox"]
    assert gp.caminho_da_sessao(daemon) == "xbox"


def _perfis_do_g3():
    loader.save_profile(
        Profile(
            name=DE_FORA,
            match=MatchAny(),
            mode=ProfileModeConfig(kind="gamepad", gamepad_flavor="dualsense", caminho="xbox"),
        ),
        origem="teste",
    )
    loader.save_profile(
        Profile(
            name="Future Knight",
            match=MatchAny(),
            mode=ProfileModeConfig(kind="gamepad", gamepad_flavor="xbox", caminho="xbox"),
        ),
        origem="teste",
    )


def _daemon_do_g3() -> tuple[lifecycle.Daemon, Any]:
    from hefesto_dualsense4unix.profiles.manager import gerente_do_daemon

    controle = FakeController(transport="usb")
    controle.primary_uniq = P1  # type: ignore[attr-defined]
    store = StateStore()
    daemon = lifecycle.Daemon(controller=controle, store=store, config=_config_do_boot())
    return daemon, gerente_do_daemon(daemon, store=store)


@pytest.mark.usefixtures("_ensaio")
@pytest.mark.parametrize("origem", ["autoswitch", "manual", "launch"])
def test_o_perfil_que_entra_veste_o_p1_na_mesma_ativacao(origem, _lar_v27):
    _perfis_do_g3()
    daemon, gerente = _daemon_do_g3()
    gerente.activate(DE_FORA, origin="autoswitch")
    assert daemon._gamepad_device is not None
    assert (daemon._gamepad_device.flavor, vp.caminho_do_vpad(daemon._gamepad_device)) == (
        "dualsense", "xbox")

    gerente.activate("Future Knight", origin=origem)

    assert daemon._gamepad_device.flavor == "xbox"
    assert vp.caminho_do_vpad(daemon._gamepad_device) == "xbox"


@pytest.mark.usefixtures("_ensaio")
@pytest.mark.parametrize("mascara", [None, "dualsense"], ids=["sem-mascara", "dualsense"])
@pytest.mark.parametrize("origem", ["autoswitch", "manual", "launch"])
def test_o_perfil_sem_caminho_nao_herda_o_xbox_do_anterior(origem, mascara, _lar_v27):
    loader.save_profile(
        Profile(
            name=DE_FORA,
            match=MatchAny(),
            mode=ProfileModeConfig(kind="gamepad", caminho="xbox"),
        ),
        origem="teste",
    )
    loader.save_profile(
        Profile(
            name="Jogo sem caminho",
            match=MatchAny(),
            mode=ProfileModeConfig(kind="gamepad", gamepad_flavor=mascara),
        ),
        origem="teste",
    )
    daemon, gerente = _daemon_do_g3()
    gerente.activate(DE_FORA, origin="autoswitch")
    assert gp.caminho_da_sessao(daemon) == "xbox"

    gerente.activate("Jogo sem caminho", origin=origem)

    pad = daemon._gamepad_device
    assert (vp.caminho_do_vpad(pad), pad.backend) == ("dualsense", "uhid")
    assert gp.caminho_da_sessao(daemon) is None


APPID_DO_G3 = 9931993


@pytest.mark.usefixtures("_ensaio")
def test_o_arme_com_o_modo_ja_de_pe_veste_a_mascara_do_jogo(_lar_v27, tmp_path, monkeypatch):
    from hefesto_dualsense4unix.daemon import launch_env as le

    _perfis_do_g3()
    daemon, gerente = _daemon_do_g3()
    gerente.activate(DE_FORA, origin="autoswitch")
    assert daemon._gamepad_device is not None
    assert daemon._gamepad_device.flavor == "dualsense"
    perfil = loader.load_profile("Future Knight")
    (tmp_path / "last_run").write_text(
        f"appid={APPID_DO_G3}\nepoch=1000\npid=1\n", encoding="utf-8"
    )
    monkeypatch.setattr(le, "_steam_profiles", lambda d: [(APPID_DO_G3, perfil)])
    monkeypatch.setattr(le, "steam_input_appids", lambda: set())
    monkeypatch.setattr(le, "materialize_launch_env", lambda d: None)

    resultado = le.arm_launch_profile(daemon, base_dir=tmp_path, now=1001.0)

    assert resultado is not None and resultado["armado"] is True
    assert daemon._gamepad_device.flavor == "xbox"
    assert vp.caminho_do_vpad(daemon._gamepad_device) == "xbox"
    assert resultado["convergiu"] is True


BRANCO, VERMELHO, ROXO, AZUL = UNIQS[:4]


FILA_DO_USUARIO = (BRANCO, VERMELHO, ROXO, AZUL)


def _gravar_a_fila_do_usuario():
    from hefesto_dualsense4unix.daemon.subsystems.identity import ControllerIdentityRegistry

    anterior = ControllerIdentityRegistry(clock=Relogio())
    anterior.sync_connected(list(FILA_DO_USUARIO))


TRANSPORTES_V27 = {
    "usb": ("usb", "usb", "usb", "usb"),
    "bt": ("bt", "bt", "bt", "bt"),
    "mista": ("usb", "bt", "usb", "bt"),
}


def _a_mesa_do_boot(
    monkeypatch: pytest.MonkeyPatch,
    chegada: tuple[str, ...],
    *,
    jogo = False,
    transporte = "bt",
) -> MesaDoJogo:
    from hefesto_dualsense4unix.daemon.subsystems.identity import make_auto_output_provider

    _gravar_a_fila_do_usuario()
    ensaio = MesaDoJogo(monkeypatch, relogio=(r := Relogio()), tempo=r, jogo=jogo)
    ensaio.reg.load()
    ensaio.inst.set_auto_output_provider(make_auto_output_provider(ensaio.reg))
    pelo = dict(zip(FILA_DO_USUARIO, TRANSPORTES_V27[transporte], strict=True))
    for uniq in chegada:
        ensaio.mesa.sentar(uniq, transporte=pelo[uniq])
    return ensaio


def _recriacoes_do_p1(diario: list[dict[str, Any]]) -> list[Any]:
    return [
        r.get("recriar")
        for r in diario
        if r["event"] == "coop_ordem_recriada" and "p1" in (r.get("recriar") or [])
    ]


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("transporte", sorted(TRANSPORTES_V27))
@pytest.mark.parametrize("jogo", [False, True], ids=["sem-jogo", "com-jogo"])
def test_o_p1_e_a_carta_1_e_nao_quem_conectou_primeiro(monkeypatch, jogo, transporte):
    ensaio = _a_mesa_do_boot(
        monkeypatch, (ROXO, BRANCO, VERMELHO, AZUL), jogo=jogo, transporte=transporte
    )
    vpad_do_p1 = ensaio.vpad_do_p1
    with structlog.testing.capture_logs() as diario:
        for _ in range(4):
            ensaio.tique()

    assert ensaio.a_tela() == {u: n + 1 for n, u in enumerate(FILA_DO_USUARIO)}
    assert ensaio.inst.primary_uniq == BRANCO
    assert _recriacoes_do_p1(diario) == []
    assert ensaio.daemon._gamepad_device is vpad_do_p1 and vpad_do_p1.vivo
    assert ensaio.o_jogo_ve() == {n + 1: u for n, u in enumerate(FILA_DO_USUARIO)}
    ensaio.o_jogo_segue_a_tela()


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("transporte", sorted(TRANSPORTES_V27))
@pytest.mark.parametrize("jogo", [False, True], ids=["sem-jogo", "com-jogo"])
def test_o_servico_que_volta_da_a_cada_um_o_numero_guardado_no_primeiro_nascimento(
    monkeypatch, jogo, transporte
):
    ensaio = _a_mesa_do_boot(
        monkeypatch, (BRANCO, AZUL, ROXO, VERMELHO), jogo=jogo, transporte=transporte
    )
    with structlog.testing.capture_logs() as diario:
        ensaio.connect()
        ensaio.inst.read_state()
        for _ in range(2):
            ensaio.coop.sync()
        assert ensaio.a_tela() == {u: n + 1 for n, u in enumerate(FILA_DO_USUARIO)}
        for _ in range(4):
            ensaio.tique()

    assert [r for r in diario if r["event"] == "coop_ordem_recriada"] == []
    nascidos = [(v.identidade, v.player) for v in ensaio.vpads[1:]]  # type: ignore[attr-defined]
    assert list(dict.fromkeys(nascidos)) == [(VERMELHO, 2), (ROXO, 3), (AZUL, 4)]
    ensaio.o_jogo_segue_a_tela()


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("jogo", [False, True], ids=["sem-jogo", "com-jogo"])
def test_o_numero_que_o_usuario_troca_na_tela_leva_o_posto(monkeypatch, jogo):
    ensaio = _a_mesa_do_boot(monkeypatch, (BRANCO, VERMELHO, ROXO, AZUL), jogo=jogo)
    for _ in range(3):
        ensaio.tique()
    assert ensaio.inst.primary_uniq == BRANCO

    ensaio.reg.escolha_da_mao({VERMELHO: 1, BRANCO: 2, ROXO: 3, AZUL: 4})
    ensaio.reg.liberar_as_lampadas()
    assert ensaio.a_tela()[VERMELHO] == 1

    with structlog.testing.capture_logs() as diario:
        assert ensaio.inst.seguir_a_carta() is True
    assert ensaio.inst.primary_uniq == VERMELHO
    assert [r.get("uniq") for r in diario if r["event"] == "primario_segue_a_carta"]
    assert ensaio.inst.seguir_a_carta() is False

    for _ in range(4):
        ensaio.tique()
    assert ensaio.inst.primary_uniq == VERMELHO
    assert ensaio.dono_do_vpad_do_p1() == VERMELHO
    ensaio.o_jogo_segue_a_tela()


class _ControleQueSegueACarta(FakeController):
    def __init__(self, **kw):
        super().__init__(**kw)
        self.perguntas = 0

    def seguir_a_carta(self):
        self.perguntas += 1
        return False


def test_o_tique_lento_pergunta_a_carta(_lar_do_boot):
    estado = ControllerState(
        battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
        transport="usb", buttons_pressed=frozenset(),
    )
    controle = _ControleQueSegueACarta(transport="usb", states=[estado])
    asyncio.run(_o_boot(com_foco=False, controle=controle))
    assert controle.perguntas >= 1


def _numero_aceso(ensaio: MesaDoJogo, uniq) -> int | None:
    from hefesto_dualsense4unix.core.led_control import player_led_pattern

    with ensaio.inst._io_lock:
        bits = ensaio.inst._merged_desired_for_key(uniq, incluir_coop=True).player_leds
    return next((n for n in range(1, 9) if player_led_pattern(n) == bits), None)


def _nome_do_microfone(ensaio: MesaDoJogo, uniq) -> int | None:
    from hefesto_dualsense4unix.daemon.subsystems.base import numero_do_assento_na_mesa

    conectados = [c for c in ensaio.inst.describe_controllers() if c.get("connected")]
    return numero_do_assento_na_mesa(conectados, uniq, daemon=ensaio.daemon)


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("jogo", [False, True], ids=["sem-jogo", "com-jogo"])
def test_a_carta_1_sai_e_os_outros_seguem_2_3_4(monkeypatch, jogo):
    ensaio = _a_mesa_do_boot(monkeypatch, FILA_DO_USUARIO, jogo=jogo)
    for _ in range(3):
        ensaio.tique()
    ficaram = FILA_DO_USUARIO[1:]
    assert {u: _numero_aceso(ensaio, u) for u in FILA_DO_USUARIO} == {
        u: n + 1 for n, u in enumerate(FILA_DO_USUARIO)
    }

    ensaio.mesa.levantar(BRANCO)
    for _ in range(5):
        ensaio.tique()
        assert {u: _numero_aceso(ensaio, u) for u in ficaram} == {
            VERMELHO: 2, ROXO: 3, AZUL: 4
        }
        assert {u: _nome_do_microfone(ensaio, u) for u in ficaram} == {
            VERMELHO: 2, ROXO: 3, AZUL: 4
        }


def test_quem_esta_fora_na_troca_nao_toma_o_numero_de_quem_esta_na_mesa():
    from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager, _SecondaryPlayer
    from hefesto_dualsense4unix.daemon.subsystems.identity import ControllerIdentityRegistry

    registro = ControllerIdentityRegistry(clock=(relogio := Relogio()))
    registro.sync_connected(list(FILA_DO_USUARIO))
    relogio.avancar(2.0)
    registro.sync_connected([BRANCO, VERMELHO, AZUL])
    daemon = SimpleNamespace(
        config=lifecycle.DaemonConfig(coop_enabled=True),
        controller=SimpleNamespace(primary_uniq=BRANCO),
        identity_registry=registro,
    )
    coop = CoopManager(daemon)  # type: ignore[arg-type]
    for uniq, indice in ((ROXO, 4), (VERMELHO, 3), (AZUL, 2)):
        coop._players[uniq] = _SecondaryPlayer(
            identity=uniq, evdev_path="/dev/input/event90", reader=None,  # type: ignore[arg-type]
            player_index=indice,
        )

    assert coop.numeros_de_jogador() == {BRANCO: 1, ROXO: 3, VERMELHO: 2, AZUL: 4}


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("jogo", [False, True], ids=["sem-jogo", "com-jogo"])
def test_o_numero_novo_repinta_a_lampada_sem_hotplug(monkeypatch, jogo):
    ensaio = _a_mesa_do_boot(monkeypatch, FILA_DO_USUARIO, jogo=jogo)
    for _ in range(3):
        ensaio.tique()
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.InputDirWatch.poll", lambda _self: False
    )
    ensaio.reg.escolha_da_mao({BRANCO: 1, ROXO: 2, VERMELHO: 3, AZUL: 4})
    ensaio.reg.liberar_as_lampadas()
    for _ in range(3):
        ensaio.tique()

    assert {u: _numero_aceso(ensaio, u) for u in FILA_DO_USUARIO} == {
        BRANCO: 1, ROXO: 2, VERMELHO: 3, AZUL: 4
    }


MESAS_DO_P1 = [(1,), (1, 2), (1, 2, 3), (1, 2, 3, 4), (1, 3)]


IDS_DO_P1 = ["so-o-p1", "p1-e-p2", "p1-p2-p3", "quatro", "todos-usb"]


TRANSPORTES_DO_P1 = ("cabo", "radio")


TETO_DA_TROCA_S = 0.5


MESAS_DO_TARDIO = [((1, 2), 2), ((1, 2), 1), ((1, 2, 3, 4), 4), ((1, 2, 3, 4), 1),
                   ((1,), 1), ((2, 4), 2), ((1, 3), 3)]


IDS_DO_TARDIO = ["p2-bt", "p1-usb", "quatro-p4", "quatro-p1", "um-so", "todos-bt",
                 "todos-usb"]


PARADAS = ("no_tique", "que_espera")


def _o_p1_no(monkeypatch: pytest.MonkeyPatch, transporte):
    if transporte == "radio":
        p1, p2 = recusado.MESA_MISTA[1], recusado.MESA_MISTA[2]
        monkeypatch.setitem(recusado.MESA_MISTA, 1, p2)
        monkeypatch.setitem(recusado.MESA_MISTA, 2, p1)


def _a_mesa_com_o_p1(
    monkeypatch: pytest.MonkeyPatch, m: Mesa, jogadores: tuple[int, ...], *,
    parando = False,
) -> tuple[list[Any], Any, Any]:
    from hefesto_dualsense4unix.daemon.subsystems import gamepad

    monkeypatch.setattr(gamepad, "_materialize_launch_env", lambda _d: None)
    pads, coop = _a_mesa_de_pe(m, jogadores)
    p1 = pads[jogadores.index(1)]
    daemon = coop._daemon
    daemon._gamepad_device = p1
    daemon.config.gamepad_emulation_enabled = True
    daemon.config.rumble_active = None
    monkeypatch.setattr(daemon, "_is_stopping", lambda: parando, raising=False)
    coop._vpad_do_p1_visto = p1
    return pads, coop, p1


@pytest.mark.parametrize("transporte", TRANSPORTES_DO_P1)
@pytest.mark.parametrize("jogadores", MESAS_DO_P1, ids=IDS_DO_P1)
def test_a_troca_de_ordem_com_o_p1_vivo_nao_prende_o_tique_no_broker_preso(
    monkeypatch, tmp_path, jogadores,
    transporte,
):
    _o_p1_no(monkeypatch, transporte)
    m = _mesa_v28(monkeypatch, tmp_path)
    pads: list[Any] = []
    try:
        pads, coop, p1 = _a_mesa_com_o_p1(monkeypatch, m, jogadores)
        gadget = p1._gadget
        gadget.cliente = hbc.HidrawBrokerClient()
        m.broker.modo = "travado"
        conexoes = m.broker.conexoes
        seguem = [p for p in pads if p is not p1]
        antes = time.perf_counter()
        coop._derrubar_para_renascer(_CHAVE_DO_P1)
        duracao = time.perf_counter() - antes + _tique_v28(m, seguem, 0.1)
        assert duracao < TETO_DA_TROCA_S
        assert not p1.is_active() and coop._daemon._gamepad_device is None
        if seguem:
            assert max(_tique_v28(m, seguem, 0.1) for _ in range(3)) < TETO_DO_TIQUE_S
        assert m.b.esperar(lambda: m.broker.conexoes > conexoes)
        vivos = m.ug._MACS_DOS_VPADS_VIVOS
        assert vivos.vestido_por(p1) is not None
        m.broker.fechar()
        assert _a_descida(m).esperar_tudo(2 * PRESO_S)
        assert vivos.vestido_por(p1) is None
    finally:
        _fechar(m, pads)


@pytest.mark.parametrize("jogadores", MESAS_DO_P1, ids=IDS_DO_P1)
def test_na_parada_do_daemon_o_p1_so_volta_com_o_gadget_devolvido(monkeypatch, tmp_path, jogadores):
    m = _mesa_v28(monkeypatch, tmp_path)
    pads: list[Any] = []
    solta = threading.Event()
    try:
        pads, coop, p1 = _a_mesa_com_o_p1(monkeypatch, m, jogadores, parando=True)
        lento = ClienteLento(solta)
        p1._gadget.cliente = lento
        threading.Timer(0.3, solta.set).start()
        stop_gamepad_emulation(coop._daemon, persist=False)
        assert lento.desmontados and lento.fechado
        assert m.ug._MACS_DOS_VPADS_VIVOS.vestido_por(p1) is None
    finally:
        solta.set()
        _fechar(m, pads)


class _PedidoPreso:
    def __init__(self, m: Mesa, lento: ClienteLento):
        self.de_verdade = m.ug.PEDIR_O_PAD_USB
        self.libera = threading.Event()
        self.no_pedido = threading.Event()
        self.lento = lento
        self.chegou: list[Any] = []

    def __call__(self, *argumentos):
        self.no_pedido.set()
        self.libera.wait(PRESO_S)
        gadget = self.de_verdade(*argumentos)
        if gadget is not None:
            gadget.cliente = self.lento
            self.chegou.append(gadget)
        return gadget


def _o_fio_do_gadget_caido_saiu(pad):
    fio = pad._fio_do_uhid
    pad._acordar_o_fio_do_uhid()
    if fio is not None:
        fio.join(PRESO_S)
        assert not fio.is_alive()


def _parar_v28(m: Mesa, pad, parada) -> threading.Thread | None:
    if parada == "no_tique":
        m.ug.parar_fora_do_tique(pad)
        return None
    fio = threading.Thread(target=pad.stop, daemon=True)
    fio.start()
    return fio


@pytest.mark.parametrize("parada", PARADAS)
@pytest.mark.parametrize(("jogadores", "quem_cai"), MESAS_DO_TARDIO, ids=IDS_DO_TARDIO)
def test_o_gadget_que_chega_para_o_pad_parado_desce_pela_fila(
    monkeypatch, tmp_path, jogadores,
    quem_cai, parada,
):
    m = _mesa_v28(monkeypatch, tmp_path)
    monkeypatch.setattr(m.ug, "_FIO_NO_TIQUE_S", 0.0)
    pads: list[Any] = []
    solta = threading.Event()
    lento = ClienteLento(solta)
    preso = _PedidoPreso(m, lento)
    fio: threading.Thread | None = None
    try:
        pads = _ate_a_queda(m, jogadores, quem_cai, "caiu")
        cai = pads[jogadores.index(quem_cai)]
        _o_fio_do_gadget_caido_saiu(cai)
        m.passar(0.1, pads, assentar=False)
        assert cai._gadget is None and cai._gadget_outra_vez
        assert _a_descida(m).esperar_tudo(2.0)
        monkeypatch.setattr(m.ug, "PEDIR_O_PAD_USB", preso)
        _tique_v28(m, pads, m.ug._GADGET_VARRE_S + 0.5)
        pedido = cai._pedido_ao_broker
        assert pedido is not None and preso.no_pedido.wait(2.0)
        vivos = m.ug._MACS_DOS_VPADS_VIVOS
        mac_de_antes = cai.mac
        fio = _parar_v28(m, cai, parada)
        novo = m.pad(quem_cai)
        pads.append(novo)
        nasceu = threading.Thread(target=novo.start, daemon=True)
        nasceu.start()
        assert not _a_descida(m).esperar_tudo(0.2)
        assert vivos.vestido_por(cai) is not None
        preso.libera.set()
        assert pedido.esperar(1.0)
        assert preso.chegou
        assert not _a_descida(m).esperar_tudo(0.2)
        assert vivos.vestido_por(cai) is not None
        assert nasceu.is_alive()
        solta.set()
        assert _a_descida(m).esperar_tudo(PRESO_S)
        assert lento.desmontados == [preso.chegou[0].gadget] and lento.fechado
        assert vivos.vestido_por(cai) is None
        nasceu.join(PRESO_S)
        _guardar_o_lado_do_jogo(m)
        assert not nasceu.is_alive()
        assert novo.mac == mac_de_antes
        if fio is not None:
            fio.join(PRESO_S)
            assert not fio.is_alive()
    finally:
        preso.libera.set()
        solta.set()
        if fio is not None:
            fio.join(PRESO_S)
        _fechar(m, pads)


def test_o_stop_que_espera_nao_espera_o_pedido_que_ja_respondeu(monkeypatch, tmp_path):
    m = _mesa_v28(monkeypatch, tmp_path)
    monkeypatch.setattr(m.ug, "_FIO_NO_TIQUE_S", 0.0)
    pads: list[Any] = []
    try:
        pads = _ate_a_queda(m, (1, 2), 2, "caiu")
        cai = pads[1]
        _o_fio_do_gadget_caido_saiu(cai)
        m.passar(0.1, pads, assentar=False)
        assert _a_descida(m).esperar_tudo(2.0)
        _tique_v28(m, pads, m.ug._GADGET_VARRE_S + 0.5)
        pedido = cai._pedido_ao_broker
        assert pedido is not None and pedido.esperar(5.0)
        antes = time.monotonic()
        cai.stop()
        assert time.monotonic() - antes < 1.0
        assert _a_descida(m).esperar_tudo(1.0)
        assert m.ug._MACS_DOS_VPADS_VIVOS.vestido_por(cai) is None
    finally:
        _fechar(m, pads)


class _UInputComoOPythonEvdev:
    instancias: ClassVar[list[_UInputComoOPythonEvdev]] = []
    abriu_o_proprio_no: ClassVar[int] = 0

    def __init__(self, events: dict[int, list[Any]], **kwargs):
        self.events = events
        self.kwargs = kwargs
        self.fd, self._aviso = os.pipe()
        os.set_blocking(self.fd, False)
        self.fila: deque[SimpleNamespace] = deque()
        self.uploads_pendentes: dict[int, SimpleNamespace] = {}
        self.uploads_feitos: list[SimpleNamespace] = []
        self.fechado = False
        type(self).instancias.append(self)
        self.device = self._find_device(self.fd)

    def _find_device(self, fd):
        type(self).abriu_o_proprio_no += 1
        return object()

    def write(self, etype, code, value):
        return

    def syn(self):
        return

    def close(self):
        self.fechado = True
        for fd in (self.fd, self._aviso):
            with contextlib.suppress(OSError):
                os.close(fd)

    def read_one(self) -> SimpleNamespace | None:
        with contextlib.suppress(BlockingIOError):
            os.read(self.fd, 1)
        return self.fila.popleft() if self.fila else None

    def begin_upload(self, request_id) -> SimpleNamespace:
        return SimpleNamespace(
            request_id=request_id, retval=-1, effect=self.uploads_pendentes[request_id]
        )

    def end_upload(self, upload: SimpleNamespace):
        self.uploads_feitos.append(upload)

    def o_jogo_manda_um_efeito(self, effect: SimpleNamespace, *, request_id):
        self.uploads_pendentes[request_id] = effect
        self.fila.append(_event(_EcV5.EV_UINPUT, _EcV5.UI_FF_UPLOAD, request_id))
        os.write(self._aviso, b"x")


@pytest.fixture
def evdev_de_mentira(monkeypatch: pytest.MonkeyPatch) -> type[_UInputComoOPythonEvdev]:
    _UInputComoOPythonEvdev.instancias = []
    _UInputComoOPythonEvdev.abriu_o_proprio_no = 0
    mod = types.ModuleType("evdev")
    mod.UInput = _UInputComoOPythonEvdev  # type: ignore[attr-defined]
    mod.AbsInfo = _AbsInfo  # type: ignore[attr-defined]
    mod.ecodes = _EcV5  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "evdev", mod)
    return _UInputComoOPythonEvdev


def _pad_xbox() -> UinputGamepad:
    pad = UinputGamepad.for_flavor("xbox", rumble_sink=lambda _w, _s: None)
    assert pad.start() is True
    return pad


def test_criar_o_pad_nunca_abre_o_proprio_no(evdev_de_mentira):
    pad = _pad_xbox()
    try:
        assert evdev_de_mentira.instancias
        assert evdev_de_mentira.abriu_o_proprio_no == 0
        assert evdev_de_mentira.instancias[0].device is None
    finally:
        pad.stop()


def test_o_pedido_de_vibracao_e_atendido_sem_tique(evdev_de_mentira):
    pad = _pad_xbox()
    aparelho = evdev_de_mentira.instancias[0]
    try:
        inicio = time.monotonic()
        aparelho.o_jogo_manda_um_efeito(
            _rumble_effect(0, strong=0x8000, weak=0x4000), request_id=7
        )
        while not aparelho.uploads_feitos and time.monotonic() - inicio < 1.0:
            time.sleep(0.002)
        esperou = time.monotonic() - inicio
        assert aparelho.uploads_feitos
        assert aparelho.uploads_feitos[0].retval == 0
        assert esperou < 0.5
        assert 0 in pad._ff_effects
    finally:
        pad.stop()


def test_o_stop_encerra_o_fio_antes_de_fechar(evdev_de_mentira):
    pad = _pad_xbox()
    aparelho = evdev_de_mentira.instancias[0]
    fio = pad._ff_fio
    assert fio is not None and fio.is_alive()
    aparelho.o_jogo_manda_um_efeito(_rumble_effect(1, strong=1, weak=1), request_id=8)
    pad.stop()
    assert not fio.is_alive()
    assert aparelho.fechado
    assert pad._ff_fio is None


def test_o_tique_segue_entregando_ao_fisico(evdev_de_mentira):
    entregues: list[tuple[int, int]] = []
    pad = UinputGamepad.for_flavor("xbox", rumble_sink=lambda w, s: entregues.append((w, s)))
    assert pad.start() is True
    aparelho = evdev_de_mentira.instancias[0]
    try:
        aparelho.o_jogo_manda_um_efeito(
            _rumble_effect(0, strong=0x8000, weak=0x4000, duration_ms=500), request_id=9
        )
        inicio = time.monotonic()
        while not aparelho.uploads_feitos and time.monotonic() - inicio < 1.0:
            time.sleep(0.002)
        aparelho.fila.append(_event(_EcV5.EV_FF, 0, 1))
        os.write(aparelho._aviso, b"x")
        while pad._ff_play_count == 0 and time.monotonic() - inicio < 1.0:
            time.sleep(0.002)
        pad.pump_ff()
        assert entregues == [(0x40, 0x80)]
    finally:
        pad.stop()


PAR_V31 = (DUALSENSE_VENDOR, VPAD_PRODUCT)


PAR_DE_ANTES_V31 = (DUALSENSE_VENDOR, 0x0DF2)


P1_V31, P2_V31, P3_V31 = "aabbcc000001", "aabbcc000002", "aabbcc000003"


PRAZO_S = 0.4


PIOR_MEDIDO_S = 0.236


class _BrokerV31:
    def __init__(self, mundo: Mundo, mac, depois_s: float | None):
        self.mundo, self.mac, self.depois_s = mundo, mac, depois_s
        self.desmontou_em: float | None = None

    def desmontar_pad_usb(self, _gadget):
        self.desmontou_em = time.monotonic()
        if self.depois_s is not None:
            self.mundo.soltar_em(self.mac, self.depois_s)
        return True

    def close(self):
        pass


class Mundo:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
        self.kernel = KernelDoHidPlaystation()
        self.kernel.instalar(monkeypatch)
        self.raiz = tmp_path / "bus-hid"
        self.raiz.mkdir()
        self.driver = tmp_path / "drivers" / "playstation"
        self.driver.mkdir(parents=True)
        monkeypatch.setattr(o_cabo_em_espera, "RAIZ_DO_BARRAMENTO_HID", str(self.raiz))
        monkeypatch.setattr(
            uhid_gamepad, "_GADGETS_ESTACIONADOS", uhid_gamepad._GadgetsEstacionados()
        )
        monkeypatch.setattr(uhid_gamepad, "_O_KERNEL_ESPERA_S", PRAZO_S)
        self.dirs: dict[str, Path] = {}
        self.soltou_em: dict[str, float] = {}
        self.create2: list[tuple[float, str]] = []
        self._timers: list[threading.Timer] = []
        self._n = 0
        original = self.kernel._criar

        def criar(device, dados):
            uniq = dados[196:260].split(b"\0", 1)[0].decode("ascii", "replace")
            self.create2.append((time.monotonic(), uniq))
            original(device, dados)

        self.kernel._criar = criar  # type: ignore[method-assign]

    def plantar(self, mac, *, driver = True, na_lista = True):
        self._n += 1
        pasta = self.raiz / f"0003:054C:0CE6.{0x40 + self._n:04X}"
        pasta.mkdir()
        (pasta / "uevent").write_text(
            "DRIVER=playstation\nHID_ID=0003:0000054C:00000CE6\n"
            f"HID_NAME=Sony\nHID_UNIQ={mac}\nMODALIAS=hid:b0003\n",
            encoding="utf-8",
        )
        if driver:
            os.symlink(self.driver, pasta / "driver")
            (pasta / "hidraw" / f"hidraw{self._n}").mkdir(parents=True)
        if na_lista:
            self.kernel.lista[mac_no_report(mac)] = -1
        self.dirs[mac] = pasta

    def soltar(self, mac, pausa_s = 0.0):
        pasta = self.dirs.pop(mac, None)
        if pasta is not None:
            with contextlib.suppress(FileNotFoundError):
                (pasta / "driver").unlink()
        time.sleep(pausa_s)
        self.kernel.lista.pop(mac_no_report(mac), None)
        self.soltou_em[mac] = time.monotonic()
        if pasta is not None:
            shutil.rmtree(pasta / "hidraw", ignore_errors=True)
            shutil.rmtree(pasta, ignore_errors=True)

    def soltar_em(self, mac, segundos, pausa_s = 0.0):
        if segundos <= 0:
            self.soltar(mac, pausa_s)
            return
        timer = threading.Timer(segundos, self.soltar, args=(mac, pausa_s))
        timer.daemon = True
        self._timers.append(timer)
        timer.start()

    def gadget(
        self, identidade, par: tuple[int, int], mac, depois_s: float | None
    ):
        self.plantar(mac)
        broker = _BrokerV31(self, mac, depois_s)
        return uhid_gamepad._GadgetDoPad(
            cliente=broker, fd=90_000 + self._n, gadget=f"hefesto-pad-{self._n}",
            serial=f"serial-{self._n}", identidade=identidade, hidraw=None,
            interface="usb-de-mentira", par=par,
        )

    def estacionar(self, identidade, gadget):
        chave = pad_usb._so_hex(identidade)
        uhid_gamepad._GADGETS_ESTACIONADOS._por_aparelho[chave] = uhid_gamepad._Estacionado(
            gadget
        )

    def nascer(self, identidade, jogador):
        return make_virtual_pad("dualsense", identity=identidade, player=jogador, allow_uhid=True)

    def fechar(self):
        for timer in self._timers:
            timer.cancel()


@pytest.fixture
def mundo(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Mundo]:
    m = Mundo(monkeypatch, tmp_path)
    try:
        yield m
    finally:
        m.fechar()


def _no_uhid(pad, mundo: Mundo):
    assert pad is not None and pad.backend == "uhid", getattr(pad, "fallback_motivo", None)
    assert mundo.kernel.recusas == []
    assert pad.mac in mundo.kernel.macs_na_lista()


def _primeiro(identidade, jogador):
    return vpad_mac(identidade, jogador)


def _segundo(identidade, jogador):
    macs = vpad_macs_do_aparelho(identidade, jogador)
    next(macs)
    return next(macs)


def test_o_prazo_cobre_o_pior_gemeo_medido():
    assert PIOR_MEDIDO_S < uhid_gamepad._O_KERNEL_ESPERA_S <= 2.0


def test_o_pad_nao_nasce_com_o_gemeo_vivo_no_kernel(mundo):
    mac = _primeiro(P2_V31, 2)
    mundo.plantar(mac)
    mundo.soltar_em(mac, 0.1)

    pad = mundo.nascer(P2_V31, 2)

    _no_uhid(pad, mundo)
    assert pad.mac == mac
    assert [uniq for _t, uniq in mundo.create2] == [mac]
    assert mundo.create2[0][0] >= mundo.soltou_em[mac]


def test_o_endereco_so_sai_do_kernel_quando_o_driver_acaba_de_descer(mundo):
    mac = _primeiro(P2_V31, 2)
    mundo.plantar(mac)
    mundo.soltar_em(mac, 0.05, pausa_s=0.2)

    pad = mundo.nascer(P2_V31, 2)

    _no_uhid(pad, mundo)
    assert pad.mac == mac
    assert [uniq for _t, uniq in mundo.create2] == [mac]
    assert mundo.create2[0][0] >= mundo.soltou_em[mac]


def test_o_gemeo_que_nao_sai_muda_o_endereco_nao_o_caminho(mundo):
    mac = _primeiro(P2_V31, 2)
    mundo.plantar(mac)

    comeco = time.monotonic()
    pad = mundo.nascer(P2_V31, 2)
    levou = time.monotonic() - comeco

    _no_uhid(pad, mundo)
    assert pad.mac == _segundo(P2_V31, 2) != mac
    assert [uniq for _t, uniq in mundo.create2] == [pad.mac]
    assert levou >= PRAZO_S
    assert levou < PRAZO_S + 1.0


def test_o_estacionado_de_outro_par_desce_antes_de_o_endereco_ser_escolhido(mundo):
    mac = _primeiro(P2_V31, 2)
    gadget = mundo.gadget(P2_V31, PAR_DE_ANTES_V31, mac, 0.1)
    mundo.estacionar(P2_V31, gadget)

    pad = mundo.nascer(P2_V31, 2)

    _no_uhid(pad, mundo)
    assert pad.mac == mac
    broker = gadget.cliente
    assert broker.desmontou_em is not None and broker.desmontou_em <= mundo.soltou_em[mac]
    assert mundo.create2[0][0] >= mundo.soltou_em[mac]


def test_a_mesa_de_tres_renascendo_junta(mundo):
    identidades = {1: P1_V31, 2: P2_V31, 3: P3_V31}
    saidas = {1: 0.0, 2: 0.063, 3: 0.236}
    comeco = time.monotonic()
    for jogador, identidade in identidades.items():
        mac = _primeiro(identidade, jogador)
        mundo.plantar(mac)
        mundo.soltar_em(mac, max(0.0, saidas[jogador] - (time.monotonic() - comeco)))

    pads = {j: mundo.nascer(i, j) for j, i in identidades.items()}

    for jogador, pad in pads.items():
        assert pad is not None and pad.backend == "uhid"
        assert pad.mac == _primeiro(identidades[jogador], jogador)
    assert mundo.kernel.recusas == []
    assert mundo.kernel.macs_na_lista() == sorted(p.mac for p in pads.values())


def _no_gadget(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(pad_usb, "escrever_get_report", lambda *_a: None)
    monkeypatch.setattr(pad_usb, "medir_a_marca_do_f_hid", lambda: True)
    monkeypatch.setattr(uhid_gamepad, "_vigiar_a_enumeracao", lambda _pad: None)
    monkeypatch.setattr(UhidDualSense, "_iniciar_o_fio_do_uhid", lambda *_a: None)
    monkeypatch.setattr(UhidDualSense, "_parar_o_fio_do_uhid", lambda *_a: None)


def _pad_na_mao(identidade, jogador) -> UhidDualSense:
    pad = UhidDualSense.for_flavor(
        "dualsense", player=jogador, blueprint=canonical_blueprint(), identity=identidade,
    )
    assert pad is not None
    return pad


def test_o_estacionado_do_mesmo_par_volta_com_o_mesmo_endereco_sem_espera(mundo, monkeypatch):
    _no_gadget(monkeypatch)
    monkeypatch.setattr(uhid_gamepad, "_O_KERNEL_ESPERA_S", 1.0)
    mac = _primeiro(P2_V31, 2)
    gadget = mundo.gadget(P2_V31, PAR_V31, mac, None)
    mundo.estacionar(P2_V31, gadget)
    pad = _pad_na_mao(P2_V31, 2)

    comeco = time.monotonic()
    assert pad.start()
    levou = time.monotonic() - comeco

    try:
        assert pad._gadget is gadget
        assert pad.mac == mac
        assert levou < 0.3
        assert mundo.create2 == []
    finally:
        pad.stop()


def test_o_hid_recusado_nao_e_gemeo(mundo, monkeypatch):
    monkeypatch.setattr(uhid_gamepad, "_O_KERNEL_ESPERA_S", 1.0)
    mac = _primeiro(P2_V31, 2)
    mundo.plantar(mac, driver=False, na_lista=False)

    comeco = time.monotonic()
    pad = mundo.nascer(P2_V31, 2)
    levou = time.monotonic() - comeco

    _no_uhid(pad, mundo)
    assert pad.mac == mac
    assert levou < 0.3


def test_a_volta_ao_uhid_no_tique_nao_espera(mundo, monkeypatch):
    _no_gadget(monkeypatch)
    monkeypatch.setattr(uhid_gamepad, "_O_KERNEL_ESPERA_S", 1.0)
    monkeypatch.setattr(pad_usb, "anotar_falha_da_porta", lambda _jogador: 1)
    mac = _primeiro(P2_V31, 2)
    gadget = mundo.gadget(P2_V31, PAR_V31, mac, None)
    mundo.estacionar(P2_V31, gadget)
    pad = _pad_na_mao(P2_V31, 2)
    assert pad.start() and pad._gadget is gadget
    pad._gadget_falhou = True

    comeco = time.monotonic()
    pad.pump_ff()
    levou = time.monotonic() - comeco

    try:
        assert pad._gadget is None and pad._fd is not None
        assert pad.mac == _segundo(P2_V31, 2) != mac
        assert [uniq for _t, uniq in mundo.create2] == [pad.mac]
        assert mundo.kernel.recusas == []
        assert levou < 0.2
    finally:
        pad.stop()


_ECODES = SimpleNamespace(
    EV_SYN=0, SYN_REPORT=0, SYN_DROPPED=3, EV_ABS=3, EV_MSC=4,
    ABS_X=0, ABS_Y=1, ABS_Z=2, ABS_RX=3, ABS_RY=4, ABS_RZ=5,
)


_MAC = {2: "aa:bb:cc:00:00:02", 3: "aa:bb:cc:00:00:03", 4: "aa:bb:cc:00:00:04"}


_SEGURADO = (230, 40, 128, 128, 0, 255)


_CENTRO = (128, 128, 128, 128, 0, 0)


_APERTADO = frozenset({"cross", "r2"})


class _RelogioV32:
    def __init__(self):
        self.agora = 50.0

    def __call__(self):
        return self.agora


class _NoDeMovimento:
    def absinfo(self, _codigo):
        raise OSError(22, "Invalid argument")


def _no_aberto(relogio: _RelogioV32, *, falou = True) -> MotionSensorReader:
    leitor = MotionSensorReader(device_path=Path("/nao/existe"), target_uniq=_MAC[2])
    leitor._relogio_da_taxa = relogio
    no = _NoDeMovimento()
    leitor._active_dev = no
    leitor._on_device_opened(no)
    if falou:
        _pacote(leitor, relogio)
    return leitor


def _pacote(leitor: MotionSensorReader, relogio: _RelogioV32):
    sec = int(relogio.agora)
    usec = round((relogio.agora - sec) * 1e6)
    leitor._handle_event(SimpleNamespace(type=0, code=0, sec=sec, usec=usec), _ECODES)


class _PadDoXbox:
    backend = "uinput"

    def __init__(self):
        self.eixos = _CENTRO
        self.botoes: frozenset[str] = frozenset()

    def forward_analog(self, *, lx, ly, rx, ry, l2, r2):
        self.eixos = (lx, ly, rx, ry, l2, r2)

    def forward_buttons(self, pressed: frozenset[str]):
        self.botoes = frozenset(pressed)

    def pump_ff(self):
        return None


def _pad_do_uhid(relogio: _RelogioV32, caminho, jogador) -> uhid.UhidDualSense:
    leitura, escrita = os.pipe()
    os.set_blocking(leitura, False)
    os.set_blocking(escrita, False)
    pad = uhid.UhidDualSense(
        player=jogador, time_fn=relogio, sleep_fn=lambda _s: None
    )
    pad._fd = escrita
    pad._leitura_de_ensaio = leitura  # type: ignore[attr-defined]
    if caminho == "gadget":
        pad._gadget = uhid._GadgetDoPad(
            cliente=None, fd=-1, gadget="g", serial=f"hefesto-pad-{jogador}"
        )
    return pad


def _fechar_v32(pad):
    fd = getattr(pad, "_fd", None)
    for alvo in (fd, getattr(pad, "_leitura_de_ensaio", None)):
        if isinstance(alvo, int) and alvo >= 0:
            with contextlib.suppress(OSError):
                os.close(alvo)
    if fd is not None:
        pad._fd = None
        pad._gadget = None


def _o_pad(caminho, relogio: _RelogioV32, jogador):
    return _PadDoXbox() if caminho == "xbox" else _pad_do_uhid(relogio, caminho, jogador)


def _segura(pad):
    pad.forward_analog(
        lx=_SEGURADO[0], ly=_SEGURADO[1], rx=_SEGURADO[2], ry=_SEGURADO[3],
        l2=_SEGURADO[4], r2=_SEGURADO[5],
    )
    pad.forward_buttons(_APERTADO)


def _eixos(pad) -> tuple[int, ...]:
    return tuple(pad.eixos if isinstance(pad, _PadDoXbox) else pad._axes)


def _botoes(pad) -> frozenset[str]:
    return frozenset(pad.botoes if isinstance(pad, _PadDoXbox) else pad._buttons)


def _de_fora(numero, pad, relogio_do_mudo, *, no_p1 = False):
    return coop_mod._SecondaryPlayer(
        identity=_MAC.get(numero, "aa:bb:cc:00:00:01"),
        evdev_path=f"/dev/input/event{numero}",
        reader=SimpleNamespace(snapshot=lambda: SimpleNamespace()),  # type: ignore[arg-type]
        player_index=numero,
        vpad=pad,
        externo=True,
        no_p1=no_p1,
        relogio_do_mudo=relogio_do_mudo,
    )


def _laco(jogador):
    leitor = jogador.motion_reader or coop_mod._o_relogio_que_ouve(jogador)
    coop_mod._o_de_fora_calou_ou_voltou(jogador, leitor)
    if o_pad_da_peca_muda_repousa(jogador.vpad, leitor):
        return True
    _segura(jogador.vpad)
    return False


def test_o_no_que_nunca_falou_nunca_e_mudo():
    relogio = _RelogioV32()
    leitor = _no_aberto(relogio, falou=False)
    for _ in range(40):
        relogio.agora += 0.5
        assert leitor.mudo is False


def test_o_no_que_falava_e_cala_declara_o_mudo_no_mesmo_piso_do_hidraw():
    relogio = _RelogioV32()
    leitor = _no_aberto(relogio)
    assert leitor._piso_do_mudo == REPOUSO_DO_MUDO_S
    relogio.agora += REPOUSO_DO_MUDO_S - 0.05
    assert leitor.mudo is False
    relogio.agora += 0.1
    assert leitor.mudo is True
    _pacote(leitor, relogio)
    assert leitor.mudo is False


def test_o_no_que_fala_sem_parar_trinta_segundos_nunca_repousa():
    relogio = _RelogioV32()
    leitor = _no_aberto(relogio)
    for _ in range(30 * 66):
        relogio.agora += 1 / 66
        _pacote(leitor, relogio)
        assert leitor.mudo is False


def test_o_no_fechado_ou_que_acabou_de_reabrir_nao_e_mudo():
    relogio = _RelogioV32()
    leitor = _no_aberto(relogio)
    relogio.agora += 5.0
    assert leitor.mudo is True
    leitor._zerar_a_taxa(aberto=True)
    assert leitor.mudo is False
    _pacote(leitor, relogio)
    relogio.agora += 5.0
    assert leitor.mudo is True
    leitor._active_dev = None
    assert leitor.mudo is False


@pytest.mark.parametrize("caminho", ["xbox", "uhid", "gadget"])
@pytest.mark.parametrize("numero", [2, 3, 4])
def test_o_de_fora_que_cala_vai_ao_centro_e_a_volta_devolve_a_mao(caminho, numero):
    relogio = _RelogioV32()
    pad = _o_pad(caminho, relogio, numero)
    try:
        jogador = _de_fora(numero, pad, _no_aberto(relogio))
        assert _laco(jogador) is False
        assert _eixos(pad) == _SEGURADO and _botoes(pad) == _APERTADO
        relogio.agora += 0.2
        assert _laco(jogador) is False
        assert _eixos(pad) == _SEGURADO
        relogio.agora += 0.3
        assert _laco(jogador) is True
        assert _eixos(pad) == _CENTRO and not _botoes(pad)
        relogio.agora += 3.0
        assert _laco(jogador) is True
        assert _eixos(pad) == _CENTRO and not _botoes(pad)
        _pacote(jogador.relogio_do_mudo, relogio)
        assert _laco(jogador) is False
        assert _eixos(pad) == _SEGURADO and _botoes(pad) == _APERTADO
    finally:
        _fechar_v32(pad)


@pytest.mark.parametrize("caminho", ["uhid", "gadget"])
def test_o_de_fora_que_dirige_o_pad_do_p1_repousa_e_volta_pelo_mesmo_pad(caminho):
    relogio = _RelogioV32()
    pad = _pad_do_uhid(relogio, caminho, 1)
    try:
        jogador = _de_fora(1, pad, _no_aberto(relogio), no_p1=True)
        _laco(jogador)
        relogio.agora += 1.0
        assert _laco(jogador) is True
        assert pad.peca_muda is True and tuple(pad._axes) == _CENTRO
        _pacote(jogador.relogio_do_mudo, relogio)
        assert _laco(jogador) is False
        assert pad.peca_muda is False and tuple(pad._axes) == _SEGURADO
    finally:
        _fechar_v32(pad)


def test_na_mesa_mista_so_quem_calou_vai_ao_centro():
    relogio = _RelogioV32()
    calado = _de_fora(2, _o_pad("uhid", relogio, 2), _no_aberto(relogio))
    falando = _de_fora(3, _o_pad("xbox", relogio, 3), _no_aberto(relogio))
    dualsense_pad = _o_pad("uhid", relogio, 4)
    dualsense: Any = coop_mod._SecondaryPlayer(
        identity=_MAC[4], evdev_path="/dev/input/event4",
        reader=SimpleNamespace(), player_index=4, vpad=dualsense_pad,  # type: ignore[arg-type]
        motion_reader=SimpleNamespace(mudo=False),
    )
    try:
        for jogador in (calado, falando, dualsense):
            _laco(jogador)
        relogio.agora += 0.3
        _pacote(falando.relogio_do_mudo, relogio)
        relogio.agora += 0.3
        _pacote(falando.relogio_do_mudo, relogio)
        assert _laco(calado) is True
        assert _laco(falando) is False
        assert calado.vpad.peca_muda is True
        assert _eixos(falando.vpad) == _SEGURADO
        _laco(dualsense)
        assert dualsense_pad.peca_muda is False
        assert dualsense.calou_pelo_relogio is False
    finally:
        _fechar_v32(calado.vpad)
        _fechar_v32(dualsense_pad)


def test_o_forward_all_do_produto_repousa_o_de_fora_mudo_sem_ler_o_snapshot():
    relogio = _RelogioV32()
    lidos: list[str] = []
    cenarios = []
    for numero, caminho in ((2, "uhid"), (3, "xbox")):
        pad = _o_pad(caminho, relogio, numero)
        _segura(pad)
        jogador = _de_fora(numero, pad, _no_aberto(relogio))
        jogador.reader = SimpleNamespace(snapshot=lambda: lidos.append("snapshot"))
        cenarios.append(jogador)
    relogio.agora += 1.0
    gerente = SimpleNamespace(
        _ordem_pendente=False,
        _recolher_os_cedidos=lambda: None,
        _andar_a_fila=lambda: None,
        _promote_pending=lambda: None,
        _daemon=SimpleNamespace(store=None),
        _players={j.identity: j for j in cenarios},
        _espera=lambda _p: False,
    )
    try:
        with contextlib.suppress(AttributeError):
            coop_mod.CoopManager.forward_all(gerente)  # type: ignore[arg-type]
        assert lidos == []
        for jogador in cenarios:
            assert _eixos(jogador.vpad) == _CENTRO and not _botoes(jogador.vpad)
        assert cenarios[0].vpad.peca_muda is True
    finally:
        for jogador in cenarios:
            _fechar_v32(jogador.vpad)


def test_o_relogio_nasce_com_o_de_fora_que_tem_mac_e_so_com_ele(monkeypatch):
    subiu: list[str | None] = []

    class _Leitor:
        sobe = True

        def __init__(self, device_path: Path | None = None, target_uniq: str | None = None):
            self.alvo = target_uniq
            self.parou = False

        def start(self):
            subiu.append(self.alvo)
            return type(self).sobe

        def stop(self):
            self.parou = True

    monkeypatch.setattr(er, "MotionSensorReader", _Leitor)
    gerente = SimpleNamespace(_relogio_tentado_em={})
    armar = coop_mod.CoopManager._armar_o_relogio_do_de_fora

    de_fora = _de_fora(2, _PadDoXbox(), None)
    de_fora.reader = SimpleNamespace()
    armar(gerente, de_fora)  # type: ignore[arg-type]
    assert subiu == [_MAC[2]] and isinstance(de_fora.relogio_do_mudo, _Leitor)
    armar(gerente, de_fora)  # type: ignore[arg-type]
    assert subiu == [_MAC[2]]

    sem_mac = _de_fora(3, _PadDoXbox(), None)
    sem_mac.identity = "path:/dev/input/event9"
    armar(gerente, sem_mac)  # type: ignore[arg-type]
    de_dualsense = _de_fora(4, _PadDoXbox(), None)
    de_dualsense.externo = False
    armar(gerente, de_dualsense)  # type: ignore[arg-type]
    assert subiu == [_MAC[2]]
    assert sem_mac.relogio_do_mudo is None and de_dualsense.relogio_do_mudo is None

    _Leitor.sobe = False
    sem_no = _de_fora(3, _PadDoXbox(), None)
    armar(gerente, sem_no)  # type: ignore[arg-type]
    assert subiu == [_MAC[2], _MAC[3]] and sem_no.relogio_do_mudo is None


def test_parar_o_relogio_para_o_leitor_e_devolve_o_pad_que_ficou_em_repouso():
    relogio = _RelogioV32()
    pad = _pad_do_uhid(relogio, "uhid", 2)
    try:
        jogador = _de_fora(2, pad, _no_aberto(relogio))
        _laco(jogador)
        relogio.agora += 1.0
        assert _laco(jogador) is True and pad.peca_muda is True
        gerente = SimpleNamespace(_relogio_tentado_em={_MAC[2]: 1.0})
        coop_mod.CoopManager._parar_o_relogio_do_de_fora(gerente, jogador)  # type: ignore[arg-type]
        assert jogador.relogio_do_mudo is None
        assert pad.peca_muda is False and jogador.calou_pelo_relogio is False
        assert gerente._relogio_tentado_em == {}
    finally:
        _fechar_v32(pad)


def test_o_no_que_ainda_nao_existia_e_procurado_de_novo_a_cada_tanto(monkeypatch):
    tentativas: list[str] = []
    sem_relogio = _de_fora(2, _PadDoXbox(), None)
    com_relogio = _de_fora(3, _PadDoXbox(), SimpleNamespace(esquecer_o_silencio=lambda: None))
    em_espera = _de_fora(4, _PadDoXbox(), None)
    em_espera.a_espera = True
    agora = [1000.0]
    monkeypatch.setattr(coop_mod, "time", SimpleNamespace(monotonic=lambda: agora[0]))

    def _armar(jogador):
        tentativas.append(jogador.identity)
        gerente._relogio_tentado_em[jogador.identity] = agora[0]

    gerente = SimpleNamespace(
        _players={j.identity: j for j in (sem_relogio, com_relogio, em_espera)},
        _relogio_tentado_em={},
        _armar_o_relogio_do_de_fora=_armar,
        _daemon=SimpleNamespace(),
    )
    procurar = coop_mod.CoopManager._rearmar_os_relogios_dos_de_fora
    procurar(gerente)  # type: ignore[arg-type]
    assert tentativas == [_MAC[2]]
    agora[0] += coop_mod._RELOGIO_DO_DE_FORA_TENTA_S - 1.0
    procurar(gerente)  # type: ignore[arg-type]
    assert tentativas == [_MAC[2]]
    agora[0] += 1.0
    procurar(gerente)  # type: ignore[arg-type]
    assert tentativas == [_MAC[2], _MAC[2]]


def test_o_tique_do_promote_procura_o_no_que_faltava():
    chamadas: list[str] = []
    gerente = SimpleNamespace(
        _players={},
        _rearmar_os_relogios_dos_de_fora=lambda: chamadas.append("rearmou"),
        _na_ordem_da_carta=lambda _pendentes: [],
    )
    coop_mod.CoopManager._promote_pending(gerente)  # type: ignore[arg-type]
    assert chamadas == ["rearmou"]


def test_o_de_fora_que_some_do_lugar_para_o_relogio_junto_com_os_leitores():
    parados: list[str] = []
    jogador = _de_fora(2, None, object())
    jogador.reader = SimpleNamespace(
        set_grab=_nada, stop=lambda: parados.append("evdev"), ouve_o_no=lambda _n: True
    )
    gerente = SimpleNamespace(
        _parar_o_relogio_do_de_fora=lambda p: parados.append(f"relogio:{p.identity}"),
        _zerar_rumble_do_jogador=lambda _i: None,
        _numero_e_indice=lambda _p: {},
    )
    coop_mod.CoopManager._parar_no_lugar(gerente, jogador)  # type: ignore[arg-type]
    assert "relogio:" + _MAC[2] in parados and jogador.a_espera is True


def _nada(*_args):
    return None


def test_o_de_fora_que_sai_da_mesa_para_o_relogio_junto():
    parado: list[str] = []
    jogador = _de_fora(2, None, SimpleNamespace(stop=lambda: parado.append("relogio")))
    jogador.reader = SimpleNamespace(set_grab=_nada, stop=_nada)
    gerente = SimpleNamespace(
        _players={jogador.identity: jogador}, _relogio_tentado_em={_MAC[2]: 1.0},
        _calib_prazo={}, _calib_sem_leitura=set(), _pronto_desde={},
        _nascendo=None, _tirar_da_fila=_nada, _soltar_o_esconderijo=_nada, _levantar=_nada,
        _revert_single_player_led=_nada, _materialize_launch_env=_nada, player_count=lambda: 0,
    )
    gerente._parar_o_relogio_do_de_fora = functools.partial(
        coop_mod.CoopManager._parar_o_relogio_do_de_fora, gerente  # type: ignore[arg-type]
    )
    coop_mod.CoopManager._teardown_player(gerente, jogador.identity)  # type: ignore[arg-type]
    assert parado == ["relogio"]
    assert jogador.relogio_do_mudo is None and gerente._relogio_tentado_em == {}


@pytest.mark.parametrize("segura", ["held", "pending"])
def test_o_no_que_o_hub_segura_pelo_sensor_desligado_nao_vira_mudo(segura):
    relogio = _RelogioV32()
    pad = _pad_do_uhid(relogio, "uhid", 2)
    hub = SimpleNamespace(estado="off")
    hub.grab_do_movimento = lambda _uniq: hub.estado
    jogador = _de_fora(2, pad, _no_aberto(relogio))
    gerente = SimpleNamespace(
        _players={jogador.identity: jogador},
        _relogio_tentado_em={},
        _daemon=SimpleNamespace(_garantir_sensor_hub=lambda: hub),
    )
    manter = coop_mod.CoopManager._rearmar_os_relogios_dos_de_fora
    try:
        REGISTRO.definir(_MAC[2], giroscopio=False)
        manter(gerente)  # type: ignore[arg-type]
        _pacote(jogador.relogio_do_mudo, relogio)
        relogio.agora += 1.0
        assert _laco(jogador) is False
        assert _eixos(pad) == _SEGURADO and pad.peca_muda is False
        REGISTRO.definir(_MAC[2], giroscopio=True)
        hub.estado = segura
        manter(gerente)  # type: ignore[arg-type]
        relogio.agora += 1.0
        assert _laco(jogador) is False and pad.peca_muda is False
        hub.estado = "off"
        manter(gerente)  # type: ignore[arg-type]
        assert jogador.relogio_surdo is False
        assert _laco(jogador) is False
        _pacote(jogador.relogio_do_mudo, relogio)
        relogio.agora += 1.0
        assert _laco(jogador) is True and pad.peca_muda is True
    finally:
        REGISTRO.definir(_MAC[2], giroscopio=True)
        _fechar_v32(pad)


def _o_disco(*, ultimo_jogo):
    loader.save_profile(Profile(
        name=FREESTYLE, match=MatchAny(),
        mode=ProfileModeConfig(kind="gamepad", caminho="dualsense"),
    ), origem="régua")
    loader.save_profile(Profile(
        name=JOGO, match=MatchCriteria(window_class=[f"steam_app_{APPID}"]), priority=80,
        mode=ProfileModeConfig(kind="gamepad", caminho="xbox"),
    ), origem="régua")
    loader.save_profile(Profile(
        name=DO_USUARIO, match=MatchCriteria(window_class=["zathura"]), priority=60,
        mode=ProfileModeConfig(kind="gamepad", caminho="dualsense"),
    ), origem="régua")
    session.save_last_profile(DO_USUARIO)
    session.save_freestyle_ligado(False)
    session.save_gamepad_emulation(False)
    if ultimo_jogo:
        session.lembrar_o_ultimo_jogo(JOGO)


async def _o_reinicio(nome) -> lifecycle.Daemon:
    store = StateStore()
    estado = ControllerState(
        battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
        transport="usb", buttons_pressed=frozenset(),
    )
    daemon = lifecycle.Daemon(
        controller=FakeController(transport="usb", states=[estado]),
        bus=EventBus(), store=store, config=_config(),
    )
    corrida = asyncio.create_task(daemon.run())
    try:
        for _ in range(600):
            if store.active_profile == nome and store.counter("poll.tick"):
                break
            await asyncio.sleep(0.01)
        assert store.active_profile == nome
    finally:
        daemon.stop()
        await corrida
    return daemon


def test_o_reinicio_depois_do_jogo_sobe_o_pad_dele_com_o_flag_desligado(_lar):
    _o_disco(ultimo_jogo=True)

    daemon = asyncio.run(_o_reinicio(JOGO))

    assert _lar.count("pad") == 1
    assert gp.caminho_da_sessao(daemon) == "xbox"
    assert session.load_gamepad_emulation()[0] is False


def test_sem_ultimo_jogo_o_flag_desligado_governa_o_boot(_lar):
    _o_disco(ultimo_jogo=False)

    asyncio.run(_o_reinicio(DO_USUARIO))

    assert _lar.count("pad") == 0


def test_o_tique_que_chega_antes_do_restauro_tambem_sobe_o_pad_do_ultimo_jogo(_lar, monkeypatch):
    from hefesto_dualsense4unix.daemon import connection
    from hefesto_dualsense4unix.profiles.autoswitch import AutoSwitcher
    from hefesto_dualsense4unix.profiles.manager import gerente_do_daemon

    _o_disco(ultimo_jogo=True)
    restauro = connection.restore_last_profile
    tiques: list[str | None] = []

    async def _o_tique_e_depois_o_restauro(daemon: lifecycle.Daemon):
        sw = AutoSwitcher(
            manager=gerente_do_daemon(daemon, store=daemon.store),
            window_reader=lambda: {},
            store=daemon.store,
            jogo_vivo_reader=lambda: None,
        )
        for i in range(4):
            sw._tick({"wm_class": "com.system76.CosmicTerm", "wm_name": "Terminal"}, 0.5 * i)
        tiques.append(daemon.store.active_profile)
        await restauro(daemon)

    monkeypatch.setattr(connection, "restore_last_profile", _o_tique_e_depois_o_restauro)

    daemon = asyncio.run(_o_reinicio(JOGO))

    assert tiques == [JOGO]
    assert gp.caminho_da_sessao(daemon) == "xbox"
    assert session._ultimo_jogo_cru() == JOGO


PEDIDOS = {1: (40, 0), 2: (204, 127), 3: (40, 0), 4: (0, 90)}


CAMINHOS = pytest.mark.parametrize("caminho", ["uhid", "gadget"])


class _RelogioV34:
    def __init__(self):
        self.agora = 5000.0

    def __call__(self):
        return self.agora


class _DiarioV34:
    def __init__(self):
        self.linhas: list[tuple[str, dict[str, Any]]] = []

    def __getattr__(self, _nivel):
        def anotar(evento, **campos):
            self.linhas.append((evento, campos))
        return anotar

    def de(self, evento) -> list[dict[str, Any]]:
        return [campos for nome, campos in self.linhas if nome == evento]


def _relatorio_de_vibracao(weak, strong):
    corpo = bytearray(48)
    corpo[uhid._VALID_FLAG0_OFFSET] = uhid._VIBRATION_FLAGS
    corpo[uhid._RUMBLE_WEAK_OFFSET] = weak
    corpo[uhid._RUMBLE_STRONG_OFFSET] = strong
    return bytes([uhid._OUTPUT_REPORT_USB]) + bytes(corpo)


def _evento_uhid(report):
    return (
        struct.pack("<I", uhid.UHID_OUTPUT)
        + report.ljust(uhid.HID_MAX_DESCRIPTOR_SIZE, b"\0")
        + struct.pack("<HB", len(report), 1)
    )


class _MesaV34:
    def __init__(self, caminho, relogio: _RelogioV34):
        self.caminho = caminho
        self.pads: list[uhid.UhidDualSense] = []
        self.motores: dict[int, list[tuple[int, int]]] = {}
        self._escritas: dict[int, int] = {}
        self._fds: list[int] = []
        for player in (1, 2, 3, 4):
            pad = uhid.UhidDualSense(
                player=player, identity=f"aa:bb:cc:00:00:0{player}",
                blueprint=canonical_blueprint(), time_fn=relogio, sleep_fn=lambda _s: None,
            )
            motor: list[tuple[int, int]] = []
            pad.rumble_sink = lambda w, s, motor=motor: motor.append((w, s))
            leitura, escrita = os.pipe()
            os.set_blocking(leitura, False)
            self._fds += [leitura, escrita]
            pad._fd = leitura
            pad._started = True
            if caminho == "gadget":
                pad._gadget = uhid._GadgetDoPad(
                    cliente=None, fd=leitura, gadget=f"hefesto-pad-{player}",
                    serial=f"serial-{player}", hidraw=f"hidraw{40 + player}",
                    interface="1-1:1.0",
                )
            self.pads.append(pad)
            self.motores[player] = motor
            self._escritas[player] = escrita

    def o_jogo_vibra(self, pad: uhid.UhidDualSense, weak, strong):
        report = _relatorio_de_vibracao(weak, strong)
        os.write(self._escritas[pad.player],
                 report if self.caminho == "gadget" else _evento_uhid(report))
        self.bombear(pad)

    def bombear(self, pad: uhid.UhidDualSense):
        pad.pump_ff()
        consulta = pad._leitor_consulta
        if consulta is not None:
            consulta.join(5.0)

    def fechar(self):
        for pad in self.pads:
            pad._fd = None
            pad._gadget = None
        for fd in self._fds:
            with contextlib.suppress(OSError):
                os.close(fd)


@pytest.fixture
def relogio() -> _RelogioV34:
    return _RelogioV34()


@pytest.fixture
def diario(monkeypatch: pytest.MonkeyPatch) -> _DiarioV34:
    registro = _DiarioV34()
    monkeypatch.setattr(uhid, "logger", registro)
    return registro


@pytest.fixture
def mesa_de_v34(monkeypatch: pytest.MonkeyPatch, relogio: _RelogioV34) -> Iterator[Any]:
    monkeypatch.setattr(uhid, "_vigiar_a_enumeracao", lambda _pad: None)
    mesas: list[_MesaV34] = []

    def montar(caminho) -> _MesaV34:
        mesa = _MesaV34(caminho, relogio)
        mesas.append(mesa)
        return mesa

    yield montar
    for a_mesa in mesas:
        a_mesa.fechar()


class _ProcDeMentira:
    def __init__(self, raiz: Path):
        self.raiz = raiz / "proc"
        self.raiz.mkdir()
        self.dev = raiz / "dev"
        self.dev.mkdir()

    def no(self, player):
        caminho = self.dev / f"hidraw{40 + player}"
        caminho.touch()
        return str(caminho)

    def jogo(self, pid, nos: list[str], estado = "S"):
        fd = self.raiz / str(pid) / "fd"
        fd.mkdir(parents=True, exist_ok=True)
        for indice, no in enumerate(nos, start=3):
            (fd / str(indice)).symlink_to(no)
        self.estado(pid, estado)

    def estado(self, pid, letra):
        (self.raiz / str(pid) / "stat").write_text(f"{pid} (jogo (x)) {letra} 1 {pid} 0\n")

    def larga(self, pid):
        for link in (self.raiz / str(pid) / "fd").iterdir():
            link.unlink()


@pytest.fixture
def proc(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _ProcDeMentira:
    arvore = _ProcDeMentira(tmp_path)
    monkeypatch.setattr(uhid, "RAIZ_DO_PROC", str(arvore.raiz))
    monkeypatch.setattr(
        uhid, "CONSULTAR_O_LEITOR",
        lambda pad: uhid.o_jogo_le_os_nos([arvore.no(pad.player)], meu_pid=1),
    )
    return arvore


@CAMINHOS
def test_o_motor_que_o_jogo_segura_dura_enquanto_o_jogo_le(
    mesa_de_v34, proc, relogio, diario,
    caminho,
):
    mesa = mesa_de_v34(caminho)
    for pad in mesa.pads:
        proc.jogo(100 + pad.player, [proc.no(pad.player)])
        mesa.o_jogo_vibra(pad, *PEDIDOS[pad.player])
    for _volta in range(120):
        relogio.agora += 0.5
        for pad in mesa.pads:
            mesa.bombear(pad)
    for pad in mesa.pads:
        assert mesa.motores[pad.player] == [PEDIDOS[pad.player]], (
            f"P{pad.player}: o jogo vivo segurava {PEDIDOS[pad.player]} e o motor recebeu "
            f"{mesa.motores[pad.player]}"
        )
        assert pad._leitor_conferido_em is not None
    assert not diario.de("uhid_rumble_preso_expirado")
    assert not diario.de("uhid_rumble_do_jogo_morto")


@pytest.mark.parametrize("fim", ["fecha_o_no", "zumbi", "parado"])
@CAMINHOS
def test_o_jogo_morto_solta_o_motor_uma_vez_com_o_motivo(
    mesa_de_v34, proc, relogio, diario,
    caminho, fim,
):
    mesa = mesa_de_v34(caminho)
    for pad in mesa.pads:
        proc.jogo(100 + pad.player, [proc.no(pad.player)])
        mesa.o_jogo_vibra(pad, *PEDIDOS[pad.player])
    morto = mesa.pads[1]
    if fim == "fecha_o_no":
        proc.larga(100 + morto.player)
    else:
        proc.estado(100 + morto.player, "Z" if fim == "zumbi" else "T")
    for _volta in range(40):
        relogio.agora += 0.5
        for pad in mesa.pads:
            mesa.bombear(pad)
    assert mesa.motores[morto.player] == [PEDIDOS[morto.player], (0, 0)]
    for pad in mesa.pads:
        if pad is not morto:
            assert mesa.motores[pad.player] == [PEDIDOS[pad.player]]
    soltos = diario.de("uhid_rumble_do_jogo_morto")
    assert [linha["player"] for linha in soltos] == [morto.player]
    esperado = "nenhum leitor" if fim == "fecha_o_no" else "parados ou zumbis"
    assert esperado in soltos[0]["motivo"]


@CAMINHOS
def test_uma_consulta_sem_leitor_entre_duas_com_leitor_nao_solta(
    mesa_de_v34, proc, relogio, caminho,
):
    mesa = mesa_de_v34(caminho)
    pad = mesa.pads[0]
    proc.jogo(101, [proc.no(1)])
    mesa.o_jogo_vibra(pad, 40, 0)
    for rodada in range(10):
        if rodada % 2:
            proc.jogo(101, [proc.no(1)])
        else:
            proc.larga(101)
        relogio.agora += uhid._CONFERE_O_LEITOR_S + 0.1
        mesa.bombear(pad)
    assert mesa.motores[1] == [(40, 0)]


@CAMINHOS
def test_o_uhid_close_segue_soltando_na_hora(mesa_de_v34, proc, caminho):
    mesa = mesa_de_v34(caminho)
    for pad in mesa.pads:
        proc.jogo(100 + pad.player, [proc.no(pad.player)])
        mesa.o_jogo_vibra(pad, *PEDIDOS[pad.player])
        pad._handle_event(struct.pack("<I", uhid.UHID_CLOSE))
        assert mesa.motores[pad.player] == [PEDIDOS[pad.player], (0, 0)]


@CAMINHOS
def test_a_bomba_nao_espera_a_consulta(mesa_de_v34, relogio, monkeypatch, caminho):
    solta, bomba = threading.Event(), threading.get_ident()
    esperas: list[str] = []

    def dorme(_pad: uhid.UhidDualSense) -> tuple[bool | None, str]:
        if threading.get_ident() == bomba:
            esperas.append("consultou no próprio fio")
        else:
            solta.wait(60.0)
        return True, "dublê que dorme"

    monkeypatch.setattr(uhid, "CONSULTAR_O_LEITOR", dorme)
    mesa = mesa_de_v34(caminho)
    try:
        for pad in mesa.pads:
            os.write(mesa._escritas[pad.player], _relatorio_de_vibracao(40, 0)
                     if caminho == "gadget" else _evento_uhid(_relatorio_de_vibracao(40, 0)))
        with monkeypatch.context() as vigia:
            vigia.setattr(threading.Thread, "join", lambda *_a, **_k: esperas.append("esperou o fio"))
            for _tique in range(20):
                relogio.agora += uhid._CONFERE_O_LEITOR_S + 0.1
                for pad in mesa.pads:
                    pad.pump_ff()
        assert all(pad._leitor_consulta is not None and pad._leitor_consulta.is_alive()
                   for pad in mesa.pads)
    finally:
        solta.set()
        for pad in mesa.pads:
            if pad._leitor_consulta is not None:
                pad._leitor_consulta.join(5.0)
    assert esperas == []
    for pad in mesa.pads:
        assert mesa.motores[pad.player] == [(40, 0)]


def test_a_consulta_le_o_proc_sem_abrir_nada(tmp_path):
    arvore = _ProcDeMentira(tmp_path)
    no = arvore.no(1)
    assert uhid.o_jogo_le_os_nos([], raiz_proc=str(arvore.raiz))[0] is None
    assert uhid.o_jogo_le_os_nos([no], raiz_proc=str(arvore.raiz), meu_pid=1) == (
        False, "nenhum leitor"
    )
    arvore.jogo(7, [no])
    assert uhid.o_jogo_le_os_nos([no], raiz_proc=str(arvore.raiz), meu_pid=7)[0] is False
    assert uhid.o_jogo_le_os_nos([no], raiz_proc=str(arvore.raiz), meu_pid=1)[0] is True
    arvore.estado(7, "X")
    assert uhid.o_jogo_le_os_nos([no], raiz_proc=str(arvore.raiz), meu_pid=1)[0] is False
    arvore.estado(7, "D")
    assert uhid.o_jogo_le_os_nos([no], raiz_proc=str(arvore.raiz), meu_pid=1)[0] is True
    assert uhid.o_jogo_le_os_nos(
        [no], raiz_proc=str(arvore.raiz), meu_pid=1, orcamento_s=-1.0
    ) == (None, "a varredura estourou o orçamento")
    (arvore.raiz / "9").mkdir()
    arvore.larga(7)
    assert uhid.o_jogo_le_os_nos([no], raiz_proc=str(arvore.raiz), meu_pid=1) == (
        False, "nenhum leitor (1 processos sem leitura)"
    )


def test_no_modo_xbox_o_pad_uinput_mantem_o_pedido_pelo_tempo_do_jogo():
    from evdev import ecodes

    from hefesto_dualsense4unix.integrations.uinput_gamepad import UinputGamepad

    class _Efeito:
        def __init__(self):
            self.id = 0
            self.type = ecodes.FF_RUMBLE
            self.ff_replay = type("R", (), {"length": 60_000, "delay": 0})()
            self.u = type("U", (), {"ff_rumble_effect": type(
                "F", (), {"weak_magnitude": 40 << 8, "strong_magnitude": 0})()})()

    relogio = _RelogioV34()
    for player in (1, 2, 3, 4):
        pad = UinputGamepad.for_flavor("xbox")
        motor: list[tuple[int, int]] = []
        pad.rumble_sink = lambda w, s, motor=motor: motor.append((w, s))
        pad.time_fn = relogio
        pad._ff_supported = True
        pad._ecodes = ecodes
        pad._ff_effects[0] = pad._parse_ff_effect(_Efeito())
        pad._start_ff_effect(0, repeats=1)
        pad._refresh_ff()
        inicio = relogio.agora
        while relogio.agora < inicio + 59.5:
            relogio.agora += 0.5
            pad._refresh_ff()
        assert motor == [(40, 0)], f"P{player}: {motor}"
        relogio.agora = inicio + 60.5
        pad._refresh_ff()
        assert motor == [(40, 0), (0, 0)]
        relogio.agora = inicio


@pytest.mark.parametrize("duvida", ["nao_sei", "a_consulta_cai"])
@CAMINHOS
def test_o_nao_sei_mantem_o_motor(mesa_de_v34, relogio, diario, monkeypatch, caminho, duvida):

    def consulta(_pad: uhid.UhidDualSense) -> tuple[bool | None, str]:
        if duvida == "a_consulta_cai":
            raise OSError("o /proc sumiu")
        return None, "a varredura estourou o orçamento"

    monkeypatch.setattr(uhid, "CONSULTAR_O_LEITOR", consulta)
    mesa = mesa_de_v34(caminho)
    for pad in mesa.pads:
        mesa.o_jogo_vibra(pad, *PEDIDOS[pad.player])
    for _volta in range(120):
        relogio.agora += 0.5
        for pad in mesa.pads:
            mesa.bombear(pad)
    for pad in mesa.pads:
        assert mesa.motores[pad.player] == [PEDIDOS[pad.player]]
    assert not diario.de("uhid_rumble_do_jogo_morto")


@CAMINHOS
def test_o_event_do_pad_conta_como_leitor(tmp_path, monkeypatch, relogio, caminho):
    from hefesto_dualsense4unix.integrations import no_do_vpad

    dev, dev_input = tmp_path / "dev", tmp_path / "dev-input"
    classe = tmp_path / "sys" / "class"
    for pasta in (dev, dev_input, classe / "input"):
        pasta.mkdir(parents=True)
    (dev / "hidraw41").touch()
    (dev_input / "event19").touch()
    monkeypatch.setattr(no_do_vpad, "RAIZ_CLASS_INPUT", str(classe / "input"))
    monkeypatch.setattr(no_do_vpad, "RAIZ_DEV_INPUT", str(dev_input))
    monkeypatch.setattr(no_do_vpad, "RAIZ_DEV", str(dev))
    pad = uhid.UhidDualSense(
        player=1, identity="aa:bb:cc:00:00:01",
        blueprint=canonical_blueprint(), time_fn=relogio, sleep_fn=lambda _s: None,
    )
    if caminho == "gadget":
        (classe / "hidraw" / "hidraw41" / "device" / "input" / "input9" / "event19").mkdir(
            parents=True
        )
        pad._gadget = uhid._GadgetDoPad(
            cliente=None, fd=-1, gadget="hefesto-pad-1", serial="serial-1",
            hidraw="hidraw41", interface="1-1:1.0",
        )
    else:
        monkeypatch.setattr(
            no_do_vpad, "resolver_no_do_vpad",
            lambda **_k: {"hidraw": str(dev / "hidraw41"), "evdev": str(dev_input / "event19")},
        )
    nos = uhid._nos_do_pad(pad)
    pad._gadget = None
    assert str(dev_input / "event19") in nos
    (tmp_path / "p").mkdir()
    arvore = _ProcDeMentira(tmp_path / "p")
    arvore.jogo(101, [str(dev_input / "event19")])
    assert uhid.o_jogo_le_os_nos(nos, raiz_proc=str(arvore.raiz), meu_pid=1)[0] is True


ASSETS = RAIZ / "assets"


LIFECYCLE = RAIZ / "src" / "hefesto_dualsense4unix" / "daemon" / "lifecycle.py"


DOCTOR_V35 = RAIZ / "scripts" / "doctor.sh"


INSTALL_UDEV = RAIZ / "scripts" / "install_udev.sh"


SERVICO = ASSETS / "hefesto-dualsense4unix.service"


_DO_NO_VIRTUAL = re.compile(r'KERNEL=="(uinput|uhid)"')


_MODO = re.compile(r'MODE="(\d+)"')


_como_root = pytest.mark.skipif(
    os.geteuid() == 0, reason="root grava todo nó: a espera não tem o que medir"
)


def _linhas_do_no_virtual() -> list[tuple[str, str, str]]:
    achadas: list[tuple[str, str, str]] = []
    for regra in sorted(ASSETS.glob("*.rules")):
        for linha in regra.read_text(encoding="utf-8").splitlines():
            codigo = linha.strip()
            if not codigo or codigo.startswith("#"):
                continue
            casou = _DO_NO_VIRTUAL.search(codigo)
            if casou:
                achadas.append((regra.name, casou.group(1), codigo))
    return achadas


def test_as_regras_do_no_virtual_so_dao_o_uaccess():
    linhas = _linhas_do_no_virtual()
    assert {no for _, no, _ in linhas} == {"uinput", "uhid"}
    for nome, _, codigo in linhas:
        assert "GROUP=" not in codigo, (
            f"{nome}: o grupo vale para a conta que ficou atrás (a troca de usuário, o ssh, o "
            f"linger) cria teclado virtual na sessão de quem está na frente: {codigo}"
        )
        modo = _MODO.search(codigo)
        if modo is not None:
            assert int(modo.group(1), 8) & 0o077 == 0, (
                f"{nome}: o modo abre o nó ao grupo ou aos outros: {codigo}"
            )
        assert 'TAG+="uaccess"' in codigo, f"{nome}: sem o uaccess, ninguém na frente abre"


def _o_olhar_anotado(abertos: list[object]) -> Callable[[object], int]:

    def _anotar(nos):
        abertos.append(nos)
        return -1

    return _anotar


def test_o_no_ja_gravavel_volta_na_hora_sem_abrir_o_olhar(tmp_path, monkeypatch):
    no = tmp_path / "uinput"
    no.write_bytes(b"")
    no.chmod(0o600)

    abertos: list[object] = []
    monkeypatch.setattr(a_acl_do_login, "_abrir_o_olhar", _o_olhar_anotado(abertos))
    comeco = time.monotonic()
    assert esperar_a_acl_do_login([str(no)], 5.0) is True
    assert time.monotonic() - comeco < 0.5
    assert abertos == []


def test_o_no_ausente_nao_se_espera(tmp_path):
    comeco = time.monotonic()
    assert esperar_a_acl_do_login([str(tmp_path / "uhid")], 5.0) is True
    assert time.monotonic() - comeco < 0.5


@pytest.fixture
def _sessao_a_caminho(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(a_acl_do_login, "_estado_da_conta", lambda _uid: "active")


@_como_root
@pytest.mark.parametrize("estado", ["lingering", "offline", "closing", None])
def test_sem_sessao_da_conta_nao_se_espera(tmp_path, monkeypatch, estado):
    no = tmp_path / "uinput"
    no.write_bytes(b"")
    no.chmod(0o400)

    abertos: list[object] = []
    monkeypatch.setattr(a_acl_do_login, "_estado_da_conta", lambda _uid: estado)
    monkeypatch.setattr(a_acl_do_login, "_abrir_o_olhar", _o_olhar_anotado(abertos))
    comeco = time.monotonic()
    assert esperar_a_acl_do_login([str(no)], 5.0) is False
    assert time.monotonic() - comeco < 0.5
    assert abertos == []


def test_o_estado_da_conta_vem_do_logind_sem_levantar():
    estado = a_acl_do_login._estado_da_conta(os.getuid())
    assert estado is None or estado.isalpha()


@_como_root
@pytest.mark.usefixtures("_sessao_a_caminho")
def test_o_chmod_no_meio_acorda_a_espera(tmp_path):
    no = tmp_path / "uhid"
    no.write_bytes(b"")
    no.chmod(0o400)
    antes = no.read_bytes()

    def _a_acl_chega():
        time.sleep(0.3)
        no.chmod(0o600)

    fio = threading.Thread(target=_a_acl_chega, daemon=True)
    comeco = time.monotonic()
    fio.start()
    try:
        assert esperar_a_acl_do_login([str(no)], 5.0) is True
        esperou = time.monotonic() - comeco
    finally:
        fio.join(5.0)
    assert 0.25 <= esperou < 3.0
    assert no.read_bytes() == antes


@_como_root
@pytest.mark.usefixtures("_sessao_a_caminho")
def test_sem_a_acl_volta_falso_no_prazo(tmp_path):
    no = tmp_path / "uinput"
    no.write_bytes(b"")
    no.chmod(0o400)
    comeco = time.monotonic()
    assert esperar_a_acl_do_login([str(no)], 0.5) is False
    esperou = time.monotonic() - comeco
    assert 0.45 <= esperou < 2.0


def test_os_nos_e_o_prazo_cabem_na_subida_do_servico():
    assert a_acl_do_login.NOS_DO_LOGIN == ("/dev/uinput", "/dev/uhid")
    casou = re.search(r"^TimeoutStartSec=(\d+)", SERVICO.read_text(encoding="utf-8"), re.M)
    assert casou is not None
    metade_da_partida = int(casou.group(1)) / 2
    assert metade_da_partida >= a_acl_do_login.PRAZO_DA_ACL_DO_LOGIN_S


def _a_arvore() -> ast.Module:
    return ast.parse(LIFECYCLE.read_text(encoding="utf-8"))


def _o_run() -> ast.AsyncFunctionDef:
    for no in ast.walk(_a_arvore()):
        if isinstance(no, ast.ClassDef) and no.name == "Daemon":
            for item in no.body:
                if isinstance(item, ast.AsyncFunctionDef) and item.name == "run":
                    return item
    raise AssertionError("Daemon.run sumiu do lifecycle")


def _nome(chamada: ast.Call):
    alvo = chamada.func
    if isinstance(alvo, ast.Attribute):
        return alvo.attr
    if isinstance(alvo, ast.Name):
        return alvo.id
    return ""


def _awaits(raiz: ast.AST, nome) -> list[ast.Await]:
    return [
        no
        for no in ast.walk(raiz)
        if isinstance(no, ast.Await) and isinstance(no.value, ast.Call) and _nome(no.value) == nome
    ]


def _as_esperas_fora_do_laco(raiz: ast.AST) -> list[ast.Await]:
    return [
        no
        for no in _awaits(raiz, "to_thread")
        if isinstance(no.value, ast.Call)
        and any(
            (isinstance(a, ast.Name) and a.id == "esperar_a_acl_do_login")
            or (isinstance(a, ast.Attribute) and a.attr == "esperar_a_acl_do_login")
            for a in no.value.args
        )
    ]


def test_a_subida_espera_a_acl_antes_do_primeiro_subir():
    run = _o_run()
    subidas = [
        no.lineno
        for no in _awaits(run, "subir")
        if isinstance(no.value, ast.Call)
        and any(isinstance(a, ast.Name) and a.id == "self" for a in no.value.args)
    ]
    assert subidas
    ajudantes = {
        no.name: no
        for no in _a_arvore().body
        if isinstance(no, ast.AsyncFunctionDef) and _as_esperas_fora_do_laco(no)
    }
    esperas = _as_esperas_fora_do_laco(run) + [
        no for nome in ajudantes for no in _awaits(run, nome)
    ]
    assert esperas
    assert min(e.lineno for e in esperas) < min(subidas)
    texto = " ".join(
        ast.unparse(e) for e in _as_esperas_fora_do_laco(run)
        + [x for a in ajudantes.values() for x in _as_esperas_fora_do_laco(a)]
    )
    assert "NOS_DO_LOGIN" in texto and "PRAZO_DA_ACL_DO_LOGIN_S" in texto


def _doctor_v35(funcao, *args, env: dict[str, str] | None = None):
    ambiente = {**os.environ, "DOCTOR_SH": str(DOCTOR_V35), **(env or {})}
    roteiro = f'args=("$@"); set --; source "$DOCTOR_SH"; {funcao} "${{args[@]}}"'
    saida = subprocess.run(
        ["bash", "-c", roteiro, "_", *args],
        capture_output=True,
        text=True,
        env=ambiente,
        timeout=30,
        check=False,
    )
    return saida.stdout + saida.stderr


def test_o_doctor_passa_com_a_acl_de_quem_esta_na_frente(tmp_path):
    no = tmp_path / "uinput"
    no.write_bytes(b"")
    no.chmod(0o600)
    saida = _doctor_v35("_o_no_so_abre_a_quem_esta_na_frente", str(no), "gamepad virtual")
    assert "[ OK ]" in saida and "[WARN]" not in saida
    assert "corrida" not in saida


def _no_aberto_ao_grupo(pasta: Path) -> tuple[Path, str]:
    no = pasta / "uhid"
    no.write_bytes(b"")
    no.chmod(0o660)
    grupo = subprocess.run(
        ["stat", "-c", "%G", str(no)], capture_output=True, text=True, check=True
    ).stdout.strip()
    return no, grupo


def _ambiente_da_regra(grupo, regras: Path) -> dict[str, str]:
    return {
        "HEFESTO_DOCTOR_GRUPO_DA_REGRA_ANTIGA": grupo,
        "HEFESTO_DOCTOR_REGRAS_UDEV": str(regras),
    }


def test_o_doctor_avisa_o_no_que_ainda_abre_ao_grupo(tmp_path):
    no, grupo = _no_aberto_ao_grupo(tmp_path)
    regras = tmp_path / "rules.d"
    regras.mkdir()
    (regras / "71-uhid.rules").write_text(
        f'KERNEL=="uhid", SUBSYSTEM=="misc", MODE="0660", GROUP="{grupo}", TAG+="uaccess"\n',
        encoding="utf-8",
    )
    saida = _doctor_v35(
        "_o_no_so_abre_a_quem_esta_na_frente",
        str(no),
        "vibração nas duas máscaras",
        env=_ambiente_da_regra(grupo, regras),
    )
    assert "[WARN]" in saida and "install_udev.sh" in saida


def test_o_doctor_nao_pede_reinstalar_com_a_regra_nova_e_o_no_do_boot(tmp_path):
    no, grupo = _no_aberto_ao_grupo(tmp_path)
    regras = tmp_path / "rules.d"
    regras.mkdir()
    (regras / "71-uhid.rules").write_text(
        'KERNEL=="uhid", SUBSYSTEM=="misc", TAG+="uaccess"\n', encoding="utf-8"
    )
    saida = _doctor_v35(
        "_o_no_so_abre_a_quem_esta_na_frente",
        str(no),
        "vibração nas duas máscaras",
        env=_ambiente_da_regra(grupo, regras),
    )
    assert "[WARN]" not in saida and "install_udev.sh" not in saida
    assert "próximo boot" in saida


def test_o_doctor_le_a_regra_que_o_udev_usa(tmp_path):
    no, grupo = _no_aberto_ao_grupo(tmp_path)
    etc, pacote = tmp_path / "etc", tmp_path / "pacote"
    etc.mkdir()
    pacote.mkdir()
    (pacote / "71-uhid.rules").write_text(
        f'KERNEL=="uhid", SUBSYSTEM=="misc", MODE="0660", GROUP="{grupo}", TAG+="uaccess"\n',
        encoding="utf-8",
    )
    ambiente = {"HEFESTO_DOCTOR_GRUPO_DA_REGRA_ANTIGA": grupo,
                "HEFESTO_DOCTOR_REGRAS_UDEV": f"{etc} {pacote}"}
    saida = _doctor_v35("_o_no_so_abre_a_quem_esta_na_frente", str(no), "vibração", env=ambiente)
    assert "[WARN]" in saida and str(pacote) in saida
    (etc / "71-uhid.rules").write_text(
        'KERNEL=="uhid", SUBSYSTEM=="misc", TAG+="uaccess"\n', encoding="utf-8"
    )
    saida = _doctor_v35("_o_no_so_abre_a_quem_esta_na_frente", str(no), "vibração", env=ambiente)
    assert "[WARN]" not in saida and "próximo boot" in saida


class _DaemonDoBootComLinger:

    def __init__(self):
        self.config = lifecycle.DaemonConfig()
        self.config.mouse_emulation_enabled = False
        self.config.gamepad_emulation_enabled = True
        self.config.keyboard_emulation_enabled = True
        self._stop_event = asyncio.Event()
        self._keyboard_device: object | None = None
        self._o_olhar_da_acl: asyncio.Task[None] | None = None
        self.subidos: list[str] = []
        self.tabelas = 0

    def _start_mouse_emulation(self):
        self.subidos.append("mouse")
        return True

    def _start_gamepad_emulation(self):
        self.subidos.append("gamepad")
        return True

    def _start_keyboard_emulation(self):
        self.subidos.append("keyboard")
        self._keyboard_device = object()
        return True

    def _levar_a_tabela_ao_teclado_novo(self):
        self.tabelas += 1


@_como_root
def test_o_boot_com_linger_sobe_os_nos_quando_a_conta_chega_a_frente(tmp_path, monkeypatch):
    """Medido em 07/12/2026 nesta máquina: o serviço subiu aos 23,6 s (linger) e o login veio aos
    41,5 s; o pad do boot nasceu aos 27,8 s só pelo grupo. Sem o grupo, a ACL chega no login."""
    nos = (tmp_path / "uinput", tmp_path / "uhid")
    for no in nos:
        no.write_bytes(b"")
        no.chmod(0o400)
    monkeypatch.setattr(a_acl_do_login, "NOS_DO_LOGIN", tuple(map(str, nos)))
    monkeypatch.setattr(a_acl_do_login, "_estado_da_conta", lambda _uid: "lingering")
    daemon = _DaemonDoBootComLinger()

    async def _o_login():
        comeco = time.monotonic()
        await lifecycle._a_acl_do_login_antes_do_primeiro_no(daemon)
        assert time.monotonic() - comeco < 0.5
        assert daemon.subidos == []
        await asyncio.sleep(0.2)
        for no in nos:
            no.chmod(0o600)
        tarefa = daemon._o_olhar_da_acl
        assert tarefa is not None
        prazo = time.monotonic() + 3.0
        while daemon.tabelas == 0 and time.monotonic() < prazo:
            await asyncio.sleep(0.05)
        daemon._stop_event.set()
        await asyncio.wait_for(tarefa, 3.0)

    asyncio.run(_o_login())
    assert daemon.subidos == ["gamepad", "keyboard"]
    assert daemon.tabelas == 1


async def _a_primeira_chegada(nos: list[str], parada: asyncio.Event):
    chegou: list[bool] = []

    async def _na_borda(na_frente):
        chegou.append(na_frente)
        parada.set()

    await olhar_a_frente(nos, parada, _na_borda, estava_na_frente=False)
    return chegou == [True]


@_como_root
def test_a_parada_solta_o_olhar_que_espera_a_acl(tmp_path):
    no = tmp_path / "uhid"
    no.write_bytes(b"")
    no.chmod(0o400)
    abertos_antes = len(os.listdir("/proc/self/fd"))

    async def _parar():
        parada = asyncio.Event()
        asyncio.get_running_loop().call_later(0.2, parada.set)
        return await asyncio.wait_for(_a_primeira_chegada([str(no)], parada), 3.0)

    assert asyncio.run(_parar()) is False
    assert len(os.listdir("/proc/self/fd")) <= abertos_antes


@_como_root
def test_a_acl_que_chega_depois_acorda_pelo_inotify(tmp_path):
    no = tmp_path / "uinput"
    no.write_bytes(b"")
    no.chmod(0o400)

    async def _chega() -> tuple[bool, float]:
        loop = asyncio.get_running_loop()
        loop.call_later(0.3, no.chmod, 0o600)
        comeco = time.monotonic()
        ok = await asyncio.wait_for(_a_primeira_chegada([str(no)], asyncio.Event()), 3.0)
        return ok, time.monotonic() - comeco

    ok, esperou = asyncio.run(_chega())
    assert ok is True
    assert 0.25 <= esperou < 2.0


@pytest.fixture
def kernel_v36(monkeypatch: pytest.MonkeyPatch) -> Iterator[KernelDoHidPlaystation]:
    with kernel_de_mentira(monkeypatch) as k:
        yield k


def _o_jogo_nao_ve(ensaio: MesaHonesta, vpad):
    assert not getattr(vpad, "vivo", True)
    assert all(v is not vpad for v in ensaio.jogo.ve()[1].values())


@pytest.mark.usefixtures("config_isolado")
class TestOPadParadoNoTiqueSaiDoJogo:
    @MATRIZ
    def test_quem_sai_e_quem_renasce_atras_dele_saem_do_jogo(
        self, monkeypatch, kernel_v36,
        quantos, transporte,
    ):
        ensaio = montar_honesto(monkeypatch, kernel_v36, quantos, transporte)
        antes = {u: ensaio.vpad_de(u) for u in UNIQS[1:quantos]}
        assert all(getattr(v, "backend", None) == "uhid" for v in antes.values())

        ensaio.mesa.levantar(UNIQS[1])
        _o_prazo_passa_e_o_usuario_renumera(ensaio, 0.0)

        parados = [v for u, v in antes.items() if ensaio.vpad_de(u) is not v]
        assert len(parados) == quantos - 1
        for velho in parados:
            _o_jogo_nao_ve(ensaio, velho)
        ensaio.o_jogo_segue_a_tela()

    @MATRIZ
    def test_a_parada_no_tique_e_a_do_stop_saem_do_jogo_igual(
        self, monkeypatch, kernel_v36,
        quantos, transporte,
    ):
        ensaio = montar_honesto(monkeypatch, kernel_v36, quantos, transporte)
        no_tique = ensaio.vpad_de(UNIQS[quantos - 1])
        posto = ensaio.vpad_do_p1

        parar_fora_do_tique(no_tique)
        esperar_as_descidas()
        _o_jogo_nao_ve(ensaio, no_tique)
        posto.stop()
        _o_jogo_nao_ve(ensaio, posto)


_PRIMEIRO_LIVRE = 900


_IDENTIDADES = {1: "aa:bb:cc:00:00:01", 2: "aa:bb:cc:00:00:02", 3: "aa:bb:cc:00:00:03",
                4: "aa:bb:cc:00:00:04"}


class _Systemd:
    def __init__(self, monkeypatch: pytest.MonkeyPatch):
        nome = f"hefesto-deposito-{os.getpid()}-{id(self)}"
        self.soquete = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
        self.soquete.bind("\0" + nome)
        self.soquete.setblocking(False)
        monkeypatch.setattr(sd_notify, "_guardadas", {"NOTIFY_SOCKET": "@" + nome})
        monkeypatch.setattr(sd_notify, "_herdados", {})
        monkeypatch.setattr(sd_notify, "_no_deposito", set())
        monkeypatch.setattr(sd_notify, "_estado", {"parando": False})
        monkeypatch.delenv("NOTIFY_SOCKET", raising=False)
        self.deposito: dict[str, list[int]] = {}
        self.avisos: list[str] = []

    def receber(self):
        while True:
            fds = array.array("i")
            try:
                dados, anc, _flags, _addr = self.soquete.recvmsg(
                    4096, socket.CMSG_SPACE(16 * fds.itemsize)
                )
            except BlockingIOError:
                return
            for nivel, tipo, bruto in anc:
                if nivel == socket.SOL_SOCKET and tipo == socket.SCM_RIGHTS:
                    fds.frombytes(bruto[: len(bruto) - (len(bruto) % fds.itemsize)])
            aviso = dados.decode()
            self.avisos.append(aviso)
            campos = dict(linha.split("=", 1) for linha in aviso.splitlines() if "=" in linha)
            nome = campos.get("FDNAME", "")
            if campos.get("FDSTORE") == "1":
                self.deposito.setdefault(nome, []).extend(fds)
            elif campos.get("FDSTOREREMOVE") == "1":
                for fd in self.deposito.pop(nome, []):
                    with contextlib.suppress(OSError):
                        os.close(fd)

    def entregar(self) -> dict[str, int]:
        self.receber()
        nomes: list[str] = []
        for i, (nome, fds) in enumerate(sorted(self.deposito.items())):
            os.dup2(fds[0], _PRIMEIRO_LIVRE + i)
            nomes.append(nome)
        ambiente = {
            "LISTEN_PID": str(os.getpid()),
            "LISTEN_FDS": str(len(nomes)),
            "LISTEN_FDNAMES": ":".join(nomes),
        }
        herdados = sd_notify.ler_os_herdados(ambiente, primeiro=_PRIMEIRO_LIVRE)
        sd_notify._herdados.update(herdados)
        sd_notify._no_deposito.update(herdados)
        return herdados

    def fechar(self):
        for fds in self.deposito.values():
            for fd in fds:
                with contextlib.suppress(OSError):
                    os.close(fd)
        self.soquete.close()


class _Uhid:
    def __init__(self, monkeypatch: pytest.MonkeyPatch):
        self.aberturas = 0
        self.kernel: list[socket.socket] = []
        self.servico: list[socket.socket] = []
        real = os.open

        def abrir(caminho, *args, **kwargs):
            if caminho != uhid.UHID_NODE:
                return real(caminho, *args, **kwargs)
            self.aberturas += 1
            kernel, servico = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            kernel.setblocking(False)
            self.kernel.append(kernel)
            self.servico.append(servico)
            return servico.detach()

        monkeypatch.setattr(os, "open", abrir)

    def eventos(self, kernel: socket.socket) -> list[int]:
        tipos: list[int] = []
        with contextlib.suppress(BlockingIOError):
            while True:
                dado = kernel.recv(8192)
                if not dado:
                    break
                tipos.append(struct.unpack("<I", dado[:4])[0])
        return tipos

    def fechar(self):
        for lado in self.kernel:
            lado.close()


@pytest.fixture
def systemd(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Systemd]:
    falso = _Systemd(monkeypatch)
    yield falso
    falso.fechar()


@pytest.fixture
def no_uhid(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Uhid]:
    falso = _Uhid(monkeypatch)
    yield falso
    falso.fechar()


def _pad_v37(player) -> UhidDualSense:
    pad = UhidDualSense(player=player, blueprint=_blueprint())
    pad.identity = _IDENTIDADES[player]
    pad._sem_gadget = True
    return pad


def _blueprint() -> dict[str, Any]:
    return {
        "descriptor": bytes([0x05, 0x01, 0x09, 0x05, 0xA1, 0x01]),
        "features": {
            0x05: bytes([0x05]) + bytes(40),
            0x09: bytes([0x09]) + bytes(19),
            0x20: bytes([0x20]) + bytes(63),
        },
    }


def _cair(pad: UhidDualSense):
    pad._parar_o_fio_do_uhid()
    fd = pad._fd
    pad._fd = None
    if fd is not None:
        os.close(fd)
    uhid._MACS_DOS_VPADS_VIVOS.despir(pad)


def _fechado(fd):
    try:
        os.fstat(fd)
    except OSError:
        return True
    return False


def test_o_servico_que_volta_readota_os_quatro_nos_sem_criar_de_novo(systemd, no_uhid):
    antes = {n: _pad_v37(n) for n in (1, 2, 3, 4)}
    for pad in antes.values():
        assert pad.start() is True
    assert no_uhid.aberturas == 4
    for kernel in no_uhid.kernel:
        assert no_uhid.eventos(kernel)[:1] == [uhid.UHID_CREATE2]
    systemd.receber()
    assert len(systemd.deposito) == 4
    for pad in antes.values():
        _cair(pad)

    herdados = systemd.entregar()
    assert len(herdados) == 4
    depois = {n: _pad_v37(n) for n in (1, 2, 3, 4)}
    try:
        for pad in depois.values():
            assert pad.start() is True
        assert no_uhid.aberturas == 4
        for n, pad in depois.items():
            assert pad._started and pad._fd == herdados[uhid._nome_do_uhid_no_deposito(pad)]
            pad.forward_buttons(frozenset({"cross"}))
            assert uhid.UHID_INPUT2 in no_uhid.eventos(no_uhid.kernel[n - 1])
            assert uhid.UHID_CREATE2 not in no_uhid.eventos(no_uhid.kernel[n - 1])
    finally:
        for pad in depois.values():
            pad.stop()


def test_o_no_uhid_de_quem_mudou_de_dono_volta_pelo_numero_do_jogador(systemd, no_uhid):
    antes = _pad_v37(2)
    assert antes.start() is True
    mac_do_no = antes.mac
    systemd.receber()
    _cair(antes)

    systemd.entregar()
    depois = UhidDualSense(player=2, blueprint=_blueprint())
    depois.identity = "aa:bb:cc:00:00:0b"
    depois._sem_gadget = True
    try:
        assert depois.start() is True
        assert no_uhid.aberturas == 1
        assert depois.mac == mac_do_no
        assert depois._features[0x09][1:7] == uhid._mac_to_report_bytes(mac_do_no)
    finally:
        depois.stop()


def test_o_no_uhid_guardado_pela_versao_de_antes_volta_no_reinicio_do_install(systemd, no_uhid):
    antes = _pad_v37(3)
    assert antes.start() is True
    systemd.receber()
    nome = uhid._nome_do_uhid_no_deposito(antes)
    sem_jogador = sd_notify.nome_no_deposito(
        "hefesto-uhid", f"{antes.product:04x}", antes.mac.replace(":", "").lower())
    systemd.deposito[sem_jogador] = systemd.deposito.pop(nome)
    _cair(antes)

    systemd.entregar()
    depois = _pad_v37(3)
    try:
        assert depois.start() is True
        assert no_uhid.aberturas == 1
        assert sd_notify.herdados_com_prefixo("hefesto-uhid") == []
    finally:
        depois.stop()


def test_o_herdado_de_um_controle_que_nao_voltou_se_fecha(systemd, no_uhid):
    antes = {n: _pad_v37(n) for n in (1, 3)}
    for pad in antes.values():
        assert pad.start() is True
    nome_p3 = uhid._nome_do_uhid_no_deposito(antes[3])
    for pad in antes.values():
        _cair(pad)
    herdados = systemd.entregar()
    p1 = _pad_v37(1)
    try:
        assert p1.start() is True
        assert no_uhid.aberturas == 2
        fechados = sd_notify.fechar_os_herdados_que_sobraram()
        assert fechados == [nome_p3]
        assert _fechado(herdados[nome_p3])
        systemd.receber()
        assert nome_p3 not in systemd.deposito
        assert not _fechado(herdados[uhid._nome_do_uhid_no_deposito(p1)])
    finally:
        p1.stop()


class _NoHerdado:
    def __init__(self, systemd: _Systemd, nome, mac):
        self.nome, self.mac, self.systemd = nome, mac, systemd
        self.kernel, servico = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.kernel.setblocking(False)
        fd = servico.detach()
        assert sd_notify.guardar_descritor(fd, nome)
        os.close(fd)
        self.eventos: list[int] = []
        self.solto = False

    def vivo(self):
        self.systemd.receber()
        with contextlib.suppress(BlockingIOError):
            while not self.solto:
                dado = self.kernel.recv(8192)
                if not dado:
                    self.solto = True
                    break
                self.eventos.append(struct.unpack("<I", dado[:4])[0])
        return not self.solto

    def removido(self):
        return f"FDSTOREREMOVE=1\nFDNAME={self.nome}" in self.systemd.avisos


def _herdados(systemd: _Systemd, jogadores: tuple[int, ...], produto) -> dict[int, _NoHerdado]:
    nos = {}
    for n in jogadores:
        mac = uhid.vpad_mac(_aparelho(n), n)
        nome = sd_notify.nome_no_deposito("hefesto-uhid", produto, f"{n:02d}", mac.replace(":", ""))
        nos[n] = _NoHerdado(systemd, nome, mac)
    systemd.entregar()
    return nos


@pytest.mark.parametrize("jogador", [1, 2, 3, 4])
@pytest.mark.parametrize("caminho", ["vhci", "uhid"])
def test_o_pad_herdado_de_outro_par_sai_antes_do_novo_nascer(
    systemd, ensaio, no_uhid,
    monkeypatch, jogador, caminho,
):
    outro = 1 if jogador != 1 else 2
    nos = _herdados(systemd, (jogador, outro), "0df2")
    velho = nos[jogador]
    monkeypatch.setattr(uhid, "QUIRK_DO_PAR", lambda _par: False)
    monkeypatch.setattr(uhid, "_enderecos_no_kernel", lambda: frozenset(
        no.mac for no in nos.values() if no.vivo()))
    no_nascimento: list[tuple[bool, bool, bool]] = []

    def nascer():
        no_nascimento.append(
            (velho.vivo(), velho.removido(), uhid.UHID_DESTROY in velho.eventos))

    pedir = ensaio.ug.PEDIR_O_PAD_USB
    abrir = os.open

    def pedir_espiando(*args):
        nascer()
        return pedir(*args)

    def abrir_espiando(caminho_do_no, *args, **kwargs):
        if caminho_do_no == uhid.UHID_NODE:
            nascer()
        return abrir(caminho_do_no, *args, **kwargs)

    monkeypatch.setattr(ensaio.ug, "PEDIR_O_PAD_USB", pedir_espiando)
    monkeypatch.setattr(os, "open", abrir_espiando)
    ensaio.enumerado = (f"hidraw{jogador}", _interface(jogador))
    pad = ensaio.pad(player=jogador, identity=_aparelho(jogador))
    pad._sem_gadget = caminho == "uhid"
    assert pad.product == 0x0CE6
    try:
        assert pad.start() is True
        assert (pad._gadget is not None) == (caminho == "vhci")
        assert no_nascimento == [(False, True, True)], (
            f"o P{jogador} novo nasceu com o herdado ainda no núcleo: o jogo vê dois "
            f"jogadores {jogador} (vivo, FDSTOREREMOVE, UHID_DESTROY) = {no_nascimento}")
        assert pad.mac == velho.mac
        assert nos[outro].vivo() and not nos[outro].removido()
        assert sd_notify.herdados_com_prefixo("hefesto-uhid") == [nos[outro].nome]
    finally:
        pad.stop()
        uhid.esperar_as_descidas(5.0)
        for no in nos.values():
            no.kernel.close()


@pytest.mark.parametrize("jogador", [1, 2, 3, 4])
def test_o_pad_herdado_sai_antes_do_xbox_do_mesmo_jogador_nascer(systemd, monkeypatch, jogador):
    from hefesto_dualsense4unix.integrations.uinput_gamepad import UinputGamepad

    nos = _herdados(systemd, (jogador,), "0ce6")
    no_nascimento: list[tuple[bool, bool, bool]] = []

    def criar(self: UinputGamepad, *, with_ff) -> _NoDoUinput | None:
        velho = nos[jogador]
        no_nascimento.append(
            (velho.vivo(), velho.removido(), uhid.UHID_DESTROY in velho.eventos))
        return None if with_ff else _NoDoUinput()

    monkeypatch.setattr(UinputGamepad, "_create_device", criar)
    pad = make_virtual_pad(
        "dualsense", identity=_aparelho(jogador), caminho=CAMINHO_XBOX, player=jogador)
    try:
        assert pad is not None and isinstance(pad, UinputGamepad)
        assert no_nascimento[:1] == [(False, True, True)]
    finally:
        if pad is not None:
            pad.stop()
        nos[jogador].kernel.close()


@pytest.mark.parametrize("jogador", [1, 2, 3, 4])
def test_o_reinicio_adota_o_herdado_do_mesmo_par(systemd, ensaio, no_uhid, monkeypatch, jogador):
    nos = _herdados(systemd, (jogador,), f"{VPAD_PRODUCT:04x}")
    velho = nos[jogador]
    ensaio.enumerado = (f"hidraw{jogador}", _interface(jogador))
    pad = ensaio.pad(player=jogador, identity=_aparelho(jogador))
    try:
        assert pad.start() is True
        assert velho.vivo() and not velho.removido(), (
            f"o P{jogador} do boot soltou o nó que o jogo segura: "
            "D-2511-O-DEPOSITO-DOS-NOS-VALE-NA-QUEDA-E-NO-REINICIO-E-SAI-NO-STOP")
        assert pad.__dict__.get("_no_deposito") == velho.nome
    finally:
        pad.stop()
        uhid.esperar_as_descidas(5.0)
        velho.kernel.close()


def test_o_controle_que_sai_com_o_servico_de_pe_tira_o_no_do_deposito(systemd, no_uhid):
    pad = _pad_v37(2)
    assert pad.start() is True
    nome = uhid._nome_do_uhid_no_deposito(pad)
    no_uhid.eventos(no_uhid.kernel[0])
    pad.stop()
    uhid.esperar_as_descidas(5.0)
    assert uhid.UHID_DESTROY in no_uhid.eventos(no_uhid.kernel[0])
    systemd.receber()
    assert nome not in systemd.deposito
    assert f"FDSTOREREMOVE=1\nFDNAME={nome}" in systemd.avisos


def test_o_servico_que_para_deixa_o_no_ao_systemd(systemd, no_uhid):
    pad = _pad_v37(4)
    assert pad.start() is True
    nome = uhid._nome_do_uhid_no_deposito(pad)
    no_uhid.eventos(no_uhid.kernel[0])
    assert sd_notify.parando() is True
    pad.stop()
    uhid.esperar_as_descidas(5.0)
    assert uhid.UHID_DESTROY not in no_uhid.eventos(no_uhid.kernel[0])
    systemd.receber()
    assert nome in systemd.deposito


def test_os_herdados_so_valem_para_este_processo_e_nao_vazam_aos_filhos():
    leitura, escrita = os.pipe()
    try:
        os.dup2(leitura, _PRIMEIRO_LIVRE)
        flags = fcntl.fcntl(_PRIMEIRO_LIVRE, fcntl.F_GETFD)
        fcntl.fcntl(_PRIMEIRO_LIVRE, fcntl.F_SETFD, flags & ~fcntl.FD_CLOEXEC)
        alheio = {"LISTEN_PID": "1", "LISTEN_FDS": "1", "LISTEN_FDNAMES": "x"}
        assert sd_notify.ler_os_herdados(alheio, primeiro=_PRIMEIRO_LIVRE) == {}
        meu = {"LISTEN_PID": str(os.getpid()), "LISTEN_FDS": "1", "LISTEN_FDNAMES": "x"}
        assert sd_notify.ler_os_herdados(meu, primeiro=_PRIMEIRO_LIVRE) == {"x": _PRIMEIRO_LIVRE}
        assert fcntl.fcntl(_PRIMEIRO_LIVRE, fcntl.F_GETFD) & fcntl.FD_CLOEXEC
    finally:
        for fd in (leitura, escrita, _PRIMEIRO_LIVRE):
            with contextlib.suppress(OSError):
                os.close(fd)


class TestOBrokerSeguraOGadgetNaGraca:
    @pytest.fixture
    def kernel(self, tmp_path):
        from tests.unit.test_pads_virtuais import KernelDeMentira

        return KernelDeMentira(tmp_path)

    def _pedido(self):
        from tests.unit.test_pads_virtuais import _pedido

        return _pedido()

    def test_dentro_da_graca_o_mesmo_serial_herda_o_gadget(self, kernel):
        from hefesto_dualsense4unix.broker import hidraw_broker as broker

        agora = [1000.0]
        estado = broker.BrokerState(
            allowed_uid=1000, pad_ops=kernel.ops(), log=lambda *_a, **_k: None,
            relogio=lambda: agora[0],
        )
        resposta, fd = estado.handle_line(7, 1000, self._pedido())
        assert resposta["ok"] is True and fd is not None
        os.close(fd)
        gadget = resposta["gadget"]
        estado.on_conn_closed(7)
        agora[0] += broker.GRACA_DO_PAD_USB_S - 1.0
        estado.vencer_a_graca_dos_pads()
        assert os.listdir(kernel.raizes.configfs) == [gadget]
        herdou, fd = estado.handle_line(8, 1000, self._pedido())
        assert herdou["ok"] is True and herdou.get("herdado") is True
        assert herdou["gadget"] == gadget and fd is not None
        os.close(fd)
        estado.on_conn_closed(8)
        agora[0] += broker.GRACA_DO_PAD_USB_S + 1.0
        estado.vencer_a_graca_dos_pads()
        assert os.listdir(kernel.raizes.configfs) == []

    def test_vencida_a_graca_o_gadget_desce(self, kernel):
        from hefesto_dualsense4unix.broker import hidraw_broker as broker

        agora = [1000.0]
        estado = broker.BrokerState(
            allowed_uid=1000, pad_ops=kernel.ops(), log=lambda *_a, **_k: None,
            relogio=lambda: agora[0],
        )
        _resposta, fd = estado.handle_line(7, 1000, self._pedido())
        assert fd is not None
        os.close(fd)
        estado.on_conn_closed(7)
        agora[0] += broker.GRACA_DO_PAD_USB_S + 0.1
        estado.vencer_a_graca_dos_pads()
        assert os.listdir(kernel.raizes.configfs) == []
        novo, fd = estado.handle_line(8, 1000, self._pedido())
        assert novo["ok"] is True and novo.get("herdado") is None
        if fd is not None:
            os.close(fd)


def _ultimo_input_do_uhid(kernel: socket.socket) -> bytes | None:
    ultimo: bytes | None = None
    with contextlib.suppress(BlockingIOError):
        while True:
            dado = kernel.recv(8192)
            if not dado:
                break
            if len(dado) < 6:
                continue
            tipo, tamanho = struct.unpack("<IH", dado[:6])
            if tipo == uhid.UHID_INPUT2:
                ultimo = dado[6:6 + tamanho]
    return ultimo


def _largado(report):
    return (
        report[0] == 0x01
        and report[1:7] == bytes(uhid._AXES_NEUTRAL)
        and report[1 + uhid._BUTTONS0_OFFSET] == uhid._DPAD_NEUTRAL
    )


def test_o_no_que_fica_no_deposito_fica_largado(systemd, no_uhid):
    pad = _pad_v37(1)
    assert pad.start() is True
    pad.forward_buttons(frozenset({"cross"}))
    apertado = _ultimo_input_do_uhid(no_uhid.kernel[0])
    assert apertado is not None and not _largado(apertado)
    assert sd_notify.parando() is True
    pad.stop()
    uhid.esperar_as_descidas(5.0)
    ultimo = _ultimo_input_do_uhid(no_uhid.kernel[0])
    assert ultimo is not None and _largado(ultimo)


def test_o_gadget_do_servico_que_volta_e_o_mesmo_serial_da_graca(systemd, monkeypatch, tmp_path):
    from tests.unit.test_pads_virtuais import EnsaioDoGadget

    ensaio = EnsaioDoGadget(monkeypatch, tmp_path)
    no_kernel: set[str] = set()
    monkeypatch.setattr(uhid, "_enderecos_no_kernel", lambda: frozenset(no_kernel))
    antes = ensaio.pad(player=1)
    assert antes.start() is True and antes._gadget is not None
    serial = ensaio.pedidos[0][0]
    marca = uhid._nome_do_gadget_no_deposito(serial)
    systemd.receber()
    assert marca in systemd.deposito
    jogo = ensaio.jogo
    assert jogo is not None
    no_kernel.add(antes.mac.lower())
    assert sd_notify.parando() is True
    antes.stop()
    uhid.esperar_as_descidas(5.0)
    jogo.setblocking(False)
    reports: list[bytes] = []
    with contextlib.suppress(BlockingIOError):
        while True:
            dado = jogo.recv(8192)
            if not dado:
                break
            reports.append(dado)
    assert reports and _largado(reports[-1])
    assert ensaio.clientes[0].desmontados == []
    systemd.receber()
    assert marca in systemd.deposito

    sd_notify._estado["parando"] = False
    systemd.entregar()
    depois = ensaio.pad(player=1)
    try:
        assert depois.start() is True
        assert len(ensaio.pedidos) == 2
        assert ensaio.pedidos[1][0] == serial
        assert depois._gadget is not None
    finally:
        depois.stop()
        uhid.esperar_as_descidas(5.0)


def test_o_servico_que_cai_depois_de_o_pad_mudar_de_dono_volta_no_mesmo_gadget(
    systemd, monkeypatch, tmp_path
):
    from tests.unit.test_pads_virtuais import EnsaioDoGadget

    ensaio = EnsaioDoGadget(monkeypatch, tmp_path)
    monkeypatch.setattr(uhid, "_enderecos_no_kernel", lambda: frozenset())
    antes = ensaio.pad(player=1, identity="aa:bb:cc:00:00:0a")
    assert antes.start() is True and antes._gadget is not None
    serial = ensaio.pedidos[0][0]
    mac_do_gadget = antes.mac
    antes.ancorar_no_aparelho("aa:bb:cc:00:00:0b")
    systemd.receber()
    assert uhid._nome_do_gadget_no_deposito(serial) in systemd.deposito
    antes._parar_o_fio_do_uhid()
    uhid._MACS_DOS_VPADS_VIVOS.despir(antes)

    systemd.entregar()
    depois = ensaio.pad(player=1, identity="aa:bb:cc:00:00:0b")
    try:
        assert depois.start() is True
        assert ensaio.pedidos[1][0] == serial
        assert depois.mac == mac_do_gadget
        assert ensaio.guardadas[0x09][1:7] == uhid._mac_to_report_bytes(mac_do_gadget)
    finally:
        depois.stop()
        uhid.esperar_as_descidas(5.0)


def _a_classe_do_uinput() -> type:
    from evdev.eventio import EventIO

    pilha: list[type] = [EventIO]
    while pilha:
        classe = pilha.pop()
        if classe.__name__ == "UInput":
            return classe
        pilha.extend(classe.__subclasses__())
    raise AssertionError("o python-evdev não tem a classe UInput")


class _NoDoUinput:
    def __init__(self):
        self.fd = os.open(os.devnull, os.O_RDWR)
        self.escritas: list[tuple[int, int, int]] = []
        self.destruido = False

    def write(self, tipo, codigo, valor):
        self.escritas.append((tipo, codigo, valor))

    def syn(self):
        self.escritas.append((0, 0, 0))

    def close(self):
        self.destruido = True
        with contextlib.suppress(OSError):
            os.close(self.fd)
        self.fd = -1


def test_o_pad_uinput_volta_no_mesmo_no_e_fica_largado(systemd, monkeypatch):
    import evdev
    from evdev import ecodes

    from hefesto_dualsense4unix.integrations.uinput_gamepad import UinputGamepad

    criados: list[_NoDoUinput] = []

    def criar(self: UinputGamepad, *, with_ff) -> _NoDoUinput | None:
        if with_ff:
            return None
        no = _NoDoUinput()
        criados.append(no)
        return no

    monkeypatch.setattr(UinputGamepad, "_create_device", criar)
    antes = UinputGamepad.for_flavor("xbox")
    antes.identidade = _IDENTIDADES[2]
    assert antes.start() is True and len(criados) == 1
    systemd.receber()
    nome = antes._nome_no_deposito(False)
    assert nome in systemd.deposito
    antes.forward_buttons(frozenset({"cross"}))
    codigo = antes._resolve_evdev("cross", ecodes)
    assert (ecodes.EV_KEY, codigo, 1) in criados[0].escritas
    assert sd_notify.parando() is True
    antes.stop()
    no = criados[0]
    assert not no.destruido
    assert no.escritas[-1] == (0, 0, 0)
    assert (ecodes.EV_KEY, codigo, 0) in no.escritas and (ecodes.EV_ABS, ecodes.ABS_X, 128) in (
        no.escritas)
    systemd.receber()
    assert nome in systemd.deposito

    sd_notify._estado["parando"] = False
    herdados = systemd.entregar()
    monkeypatch.setattr(evdev, "UInput", _a_classe_do_uinput())
    depois = UinputGamepad.for_flavor("xbox")
    depois.identidade = _IDENTIDADES[2]
    try:
        assert depois.start() is True
        assert len(criados) == 1
        assert depois._device.fd == herdados[nome]
    finally:
        depois.stop()


NOME_DO_GAMEPAD = "Sony Interactive Entertainment DualSense Wireless Controller"


UID = 1000


DAEMON, TECLADO, JOGO_V38 = 5000, 4242, 6000


CABO, RADIO = ("0003", "0CE6"), ("0005", "0CE6")


CABO_EDGE, RADIO_EDGE = ("0003", "0DF2"), ("0005", "0DF2")


DRIVER = "playstation"


class _Mundo:
    def __init__(self, raiz: Path):
        self.raiz = raiz
        self.dev = raiz / "dev"
        self.dev_input = raiz / "dev-input"
        self.sys_hidraw = raiz / "hidraw"
        self.sys_input = raiz / "input"
        self.proc = raiz / "proc"
        self.drivers = raiz / "drivers"
        for pasta in (self.dev, self.dev_input, self.sys_hidraw, self.sys_input, self.proc,
                      self.drivers / DRIVER):
            pasta.mkdir(parents=True)
        self.aparelhos: dict[int, str] = {}

    def fisico(self, n, bus, produto):
        id_hid = f"{bus}:054C:{produto}.000{n}"
        hid = self.raiz / "devices" / f"usb{n}" / id_hid
        entrada = hid / "input" / f"input{n}"
        entrada.mkdir(parents=True)
        (hid / "uevent").write_text(
            f"HID_ID={bus}:0000054C:0000{produto}\nHID_PHYS=usb-0000:00:14.0-{n}/input3\n"
            "HID_UNIQ=aa:bb:cc:00:00:0" + str(n) + "\n", encoding="ascii")
        (hid / "driver").symlink_to(self.drivers / DRIVER)
        (entrada / "name").write_text(NOME_DO_GAMEPAD + "\n", encoding="utf-8")
        classe = self.sys_hidraw / f"hidraw{n}"
        classe.mkdir()
        (classe / "device").symlink_to(hid)
        (classe / "dev").write_text("0:0\n", encoding="ascii")
        for nome in (f"event{n}", f"js{n}"):
            (entrada / nome).mkdir()
            (entrada / nome / "dev").write_text("0:0\n", encoding="ascii")
            (self.sys_input / nome).mkdir()
            (self.sys_input / nome / "dev").write_text("0:0\n", encoding="ascii")
            (self.dev_input / nome).write_bytes(b"")
        (self.dev / f"hidraw{n}").write_bytes(b"")
        self.aparelhos[n] = id_hid
        return str(self.dev / f"hidraw{n}")

    def abrir_a_sessao(self):
        for no in (*self.dev.iterdir(), *self.dev_input.iterdir()):
            no.chmod(0o660)

    def processo(self, pid, comm, *, uid = UID):
        pasta = self.proc / str(pid)
        (pasta / "fd").mkdir(parents=True, exist_ok=True)
        campos = " ".join(["S", *["0"] * 18, "100", "0", "0"])
        (pasta / "stat").write_text(f"{pid} ({comm}) {campos}\n", encoding="ascii")
        (pasta / "status").write_text(
            f"Name:\t{comm}\nUid:\t{uid}\t{uid}\t{uid}\t{uid}\n", encoding="ascii")
        (pasta / "comm").write_text(comm + "\n", encoding="utf-8")

    def segura(self, pid, fd, no):
        (self.proc / str(pid) / "fd" / str(fd)).symlink_to(no)

    def ev(self, n):
        return str(self.dev_input / f"event{n}")

    def js(self, n):
        return str(self.dev_input / f"js{n}")


class _Ops(hb.FsAclOps):
    _e_char_device = staticmethod(stat.S_ISREG)

    def __init__(self, mundo: _Mundo):
        super().__init__(
            sys_class_hidraw=str(mundo.sys_hidraw), dev_input_root=str(mundo.dev_input),
            sys_class_input=str(mundo.sys_input), sys_class_bluetooth=str(mundo.raiz / "bt"),
            sys_bus_hid_drivers=str(mundo.drivers), proc_root=str(mundo.proc))
        self.mundo = mundo
        self.tomados: list[tuple[int, int]] = []
        self.revogados: list[tuple[int, int]] = []
        self.soltos: list[str] = []
        self.presos: list[str] = []
        self.falha_do_unbind = False
        self.falhas_do_bind = 0

    def _tomar_o_fd(self, pid, fd):  # type: ignore[override]
        self.tomados.append((pid, fd))
        return os.open(os.readlink(self.mundo.proc / str(pid) / "fd" / str(fd)), os.O_RDONLY)

    def _revogar_o_fd(self, fd):  # type: ignore[override]
        quem = self.tomados[-1]
        if quem in self.revogados:
            raise OSError(errno.ENODEV, os.strerror(errno.ENODEV))
        self.revogados.append(quem)

    def _mesma_descricao(  # type: ignore[override]
        self, pid_a, fd_a, pid_b, fd_b
    ):
        return False

    def open_entrada(self, node, base):
        return os.open(node, os.O_RDONLY | os.O_CLOEXEC)

    def is_exposed_to(self, node, uid: int | None):
        return stat.S_IMODE(os.stat(node).st_mode) == 0o660

    def soltar_driver_hid(self, aparelho, driver):
        if self.falha_do_unbind:
            raise OSError(errno.EBUSY, os.strerror(errno.EBUSY))
        assert driver == DRIVER
        self.soltos.append(aparelho)

    def prender_driver_hid(self, aparelho, driver):
        if self.falhas_do_bind:
            self.falhas_do_bind -= 1
            raise OSError(errno.EBUSY, os.strerror(errno.EBUSY))
        self.presos.append(aparelho)


class _Cena:
    def __init__(self, tmp_path: Path, fisicos: tuple[tuple[str, str], ...]):
        self.mundo = _Mundo(tmp_path / "mundo")
        self.nos = [self.mundo.fisico(n, bus, produto)
                    for n, (bus, produto) in enumerate(fisicos, start=1)]
        self.ops = _Ops(self.mundo)
        self.diario: list[tuple[str, dict[str, object]]] = []
        self.agora = 1000.0
        m = self.mundo
        self.estado = hb.BrokerState(
            allowed_uid=UID, ops=self.ops, dev_root=str(m.dev),
            dev_input_root=str(m.dev_input), sys_class_hidraw=str(m.sys_hidraw),
            sys_class_input=str(m.sys_input), sys_class_bluetooth=str(m.raiz / "bt"),
            no_nasce_fechado=True, log=lambda e, **c: self.diario.append((e, c)),
            sleep_fn=lambda _s: None, relogio=lambda: self.agora,
            validator=lambda no: os.path.basename(no) if os.path.dirname(no) == str(m.dev)
            else None,
            validator_entrada=lambda no: os.path.basename(no),
        )

    def a_janela(self, *, osk_nos: tuple[int, ...]):
        m = self.mundo
        m.abrir_a_sessao()
        self.estado.entregue = True
        m.processo(TECLADO, "cosmic-osk")
        for n in osk_nos:
            m.segura(TECLADO, 30 + n, m.ev(n))
            m.segura(TECLADO, 40 + n, m.ev(n))

    def o_hefesto_volta(self):
        resposta, fd = self.estado.handle_line(
            1, UID, json.dumps({"cmd": "hide", "node": self.nos[0]}).encode())
        if fd is not None:
            os.close(fd)
        assert resposta["ok"] is True

    def linhas(self, evento) -> list[dict[str, object]]:
        return [c for e, c in self.diario if e == evento]


def _aparelho_v38(cena: _Cena, n):
    return cena.mundo.aparelhos[n]


@pytest.mark.parametrize("modelo", [CABO, RADIO, CABO_EDGE, RADIO_EDGE],
                         ids=["cabo", "radio", "cabo-edge", "radio-edge"])
def test_o_no_revogado_religa_o_driver_do_aparelho_e_o_diario_diz(tmp_path, modelo):
    cena = _Cena(tmp_path, (modelo,))
    cena.a_janela(osk_nos=(1,))
    cena.o_hefesto_volta()
    assert cena.ops.revogados == [(TECLADO, 31), (TECLADO, 41)]
    assert cena.ops.soltos == [_aparelho_v38(cena, 1)]
    assert cena.ops.presos == [_aparelho_v38(cena, 1)]
    assert cena.linhas("driver_hid_religado_apos_revogar") == [{"nodes": cena.nos[0]}]
    assert cena.linhas("religar_adiado") == []


@pytest.mark.parametrize(
    ("mesa", "com_osk"),
    [
        ((CABO, CABO, CABO, RADIO), (1, 2, 3, 4)),
        ((CABO, RADIO, RADIO, RADIO), (1, 2, 3, 4)),
        ((CABO, CABO, RADIO, RADIO), (1, 2, 3, 4)),
        ((CABO, CABO, RADIO, RADIO), (3,)),
        ((CABO_EDGE, RADIO, CABO, RADIO_EDGE), (2, 4)),
    ],
    ids=["3cabos-1radio", "1cabo-3radios", "2e2", "so-o-P3", "mista-com-edge"],
)
def test_cada_aparelho_revogado_religa_so_o_dele_e_os_outros_ficam_de_pe(tmp_path, mesa, com_osk):
    cena = _Cena(tmp_path, mesa)
    cena.a_janela(osk_nos=com_osk)
    cena.o_hefesto_volta()
    esperados = sorted(_aparelho_v38(cena, n) for n in com_osk)
    assert sorted(cena.ops.soltos) == esperados
    assert sorted(cena.ops.presos) == esperados
    de_pe = {_aparelho_v38(cena, n) for n in range(1, len(mesa) + 1)} - set(esperados)
    assert de_pe.isdisjoint(cena.ops.soltos)


def test_sem_revogar_nada_nenhum_driver_se_religa(tmp_path):
    cena = _Cena(tmp_path, (CABO, RADIO))
    cena.a_janela(osk_nos=())
    cena.o_hefesto_volta()
    assert cena.ops.revogados == []
    assert cena.ops.soltos == []


def test_o_cliente_do_hefesto_no_aparelho_nao_segura_o_religar(tmp_path):
    cena = _Cena(tmp_path, (CABO,))
    cena.a_janela(osk_nos=(1,))
    cena.mundo.processo(DAEMON, "hefesto-dualsen")
    cena.mundo.segura(DAEMON, 10, cena.mundo.ev(1))
    cena.estado.lembrar_o_cliente(1, DAEMON)
    cena.o_hefesto_volta()
    assert cena.ops.revogados == [(TECLADO, 31), (TECLADO, 41)]
    assert cena.ops.soltos == [_aparelho_v38(cena, 1)]
    assert cena.linhas("religar_adiado") == []


def test_o_jogo_no_jsn_que_o_revoke_nao_alcanca_pede_o_religar(tmp_path):
    cena = _Cena(tmp_path, (CABO,))
    cena.a_janela(osk_nos=(1,))
    cena.mundo.processo(JOGO_V38, "game.exe")
    cena.mundo.segura(JOGO_V38, 7, cena.mundo.js(1))
    cena.o_hefesto_volta()
    assert cena.ops.soltos == [_aparelho_v38(cena, 1)]
    assert cena.linhas("driver_hid_religado_apos_revogar") == [{"nodes": cena.nos[0]}]


def test_a_lease_no_aparelho_nao_segura_o_religar(tmp_path):
    cena = _Cena(tmp_path, (CABO, RADIO))
    cena.a_janela(osk_nos=(1, 2))
    cena.estado.by_conn[9] = {cena.nos[1]}
    cena.estado.retomar_o_esconderijo()
    assert cena.ops.soltos == [_aparelho_v38(cena, 1), _aparelho_v38(cena, 2)]
    assert cena.linhas("religar_adiado") == []


def test_o_mesmo_aparelho_nao_se_religa_duas_vezes_na_janela(tmp_path):
    cena = _Cena(tmp_path, (CABO,))
    cena.a_janela(osk_nos=(1,))
    cena.estado.retomar_o_esconderijo()
    cena.ops.revogados.clear()
    cena.estado._segurados.clear()
    cena.mundo.abrir_a_sessao()
    cena.estado.entregue = True
    cena.agora += hb.JANELA_DO_RELIGAR_REVOGADO_S - 1
    cena.estado.retomar_o_esconderijo()
    assert cena.ops.soltos == [_aparelho_v38(cena, 1)]
    assert cena.linhas("religar_adiado") == [{"node": cena.nos[0], "motivo": "janela"}]
    cena.ops.revogados.clear()
    cena.mundo.abrir_a_sessao()
    cena.estado.entregue = True
    cena.agora += 2
    cena.estado.retomar_o_esconderijo()
    assert cena.ops.soltos == [_aparelho_v38(cena, 1)] * 2


def test_falha_do_unbind_vai_ao_diario_e_nao_derruba_o_fechamento(tmp_path):
    cena = _Cena(tmp_path, (CABO,))
    cena.a_janela(osk_nos=(1,))
    cena.ops.falha_do_unbind = True
    cena.o_hefesto_volta()
    assert cena.linhas("religar_falhou")[0]["passo"] == "unbind"
    assert cena.linhas("driver_hid_religado_apos_revogar") == []
    assert cena.linhas("entrega_desfeita") != []


def test_o_bind_que_falha_uma_vez_tenta_de_novo(tmp_path):
    cena = _Cena(tmp_path, (CABO,))
    cena.a_janela(osk_nos=(1,))
    cena.ops.falhas_do_bind = 1
    cena.o_hefesto_volta()
    assert cena.ops.presos == [_aparelho_v38(cena, 1)]
    assert cena.linhas("religar_falhou") == []


def test_o_esconder_comum_tambem_religa_o_revogado(tmp_path):
    cena = _Cena(tmp_path, (CABO,))
    cena.mundo.abrir_a_sessao()
    cena.mundo.processo(TECLADO, "cosmic-osk")
    cena.mundo.segura(TECLADO, 31, cena.mundo.ev(1))
    for no in (*cena.mundo.dev.iterdir(), *cena.mundo.dev_input.iterdir()):
        no.chmod(0o600)
    cena.estado._aplicar_entradas(cena.nos[0])
    assert cena.ops.revogados == [(TECLADO, 31)]
    assert cena.ops.soltos == [_aparelho_v38(cena, 1)]


MAC_P1_V39 = "aabbcc001100"


MAC_P2 = "aabbcc001122"


MAC_P3 = "aabbcc001133"


MAC_P4 = "aabbcc001144"


PROFILE_LEDS = (False, False, False, False, True)


class _FakeReader:
    grab_ok: bool = True
    grab_result: str = "held"

    def __init__(self, device_path = None, target_uniq: str | None = None):
        self.device_path = device_path
        self.target_uniq = target_uniq
        self.started = False
        self.grabbed: bool | None = None
        self.stopped = False
        self.grab_state = "off"
        self.snap = SimpleNamespace(
            lx=200, ly=50, rx=128, ry=128, l2_raw=10, r2_raw=20,
            buttons_pressed=frozenset({"cross"}),
        )

    def start(self):
        self.started = True
        return True

    def set_grab(self, grab):
        self.grabbed = grab
        if grab and not type(self).grab_ok:
            self.grab_state = "failed"
            return False
        self.grab_state = type(self).grab_result if grab else "off"
        return True

    def stop(self):
        self.stopped = True

    def snapshot(self):
        return self.snap


class _FakeVpad:
    created: ClassVar[list[_FakeVpad]] = []

    def __init__(self):
        self.started = False
        self.stopped = False
        self.flavor = ""
        self.analog: list[dict[str, int]] = []
        self.buttons: list[frozenset[str]] = []
        self.rumble_sink: Any = None
        self.ff_pumps = 0

    @classmethod
    def for_flavor(cls, flavor, *, rumble_sink = None) -> _FakeVpad:
        inst = cls()
        inst.flavor = flavor
        inst.rumble_sink = rumble_sink
        cls.created.append(inst)
        return inst

    def start(self):
        self.started = True
        return True

    def stop(self):
        self.stopped = True

    def forward_analog(self, **kw):
        self.analog.append(kw)

    def forward_buttons(self, pressed: frozenset[str]):
        self.buttons.append(pressed)

    def pump_ff(self):
        self.ff_pumps += 1


class _FakeLedNode:
    def __init__(self, ok = True):
        self.ok = ok
        self.patterns: list[tuple[bool, bool, bool, bool, bool]] = []

    def set_players(self, bits: tuple[bool, bool, bool, bool, bool]):
        self.patterns.append(bits)
        return self.ok


def _make_daemon_v39(
    *,
    coop = True,
    gamepad = True,
    primary_uniq: str | None = MAC_P1_V39,
    primary_path: str | None = "/dev/input/event5",
    desired_leds: tuple[bool, bool, bool, bool, bool] | None = None,
    slots: dict[str, int] | None = None,
):
    evdev = SimpleNamespace(
        _device_path=Path(primary_path) if primary_path else None
    )
    led_calls: list[tuple[bool, bool, bool, bool, bool]] = []
    controller = SimpleNamespace(
        _evdev=evdev,
        primary_uniq=primary_uniq,
        _desired=SimpleNamespace(player_leds=desired_leds),
        set_player_leds=led_calls.append,
    )
    identity_registry = (
        SimpleNamespace(
            slot_for=lambda uniq, assign=True: (slots or {}).get(uniq)
        )
        if slots is not None
        else None
    )
    return SimpleNamespace(
        config=SimpleNamespace(coop_enabled=coop, gamepad_flavor="dualsense"),
        _gamepad_device=object() if gamepad else None,
        controller=controller,
        _coop_manager=None,
        led_calls=led_calls,
        identity_registry=identity_registry,
    )


@pytest.fixture
def patched(monkeypatch: pytest.MonkeyPatch):
    _FakeReader.grab_ok = True
    _FakeReader.grab_result = "held"
    _FakeVpad.created = []
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.InputDirWatch.poll",
        lambda self: True,
    )
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.EvdevReader", _FakeReader
    )
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.uinput_gamepad.UinputGamepad", _FakeVpad
    )
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.sysfs_leds.discover", lambda: {}
    )


def _set_evdevs(monkeypatch: pytest.MonkeyPatch, mapping: dict[str, str]):
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.discover_dualsense_evdevs",
        lambda: {mac: Path(p) for mac, p in mapping.items()},
    )


def _set_led_nodes(monkeypatch: pytest.MonkeyPatch, *macs) -> dict[str, _FakeLedNode]:
    nodes = {mac: _FakeLedNode() for mac in macs}
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.sysfs_leds.discover", lambda: nodes
    )
    return nodes


def _watch_quiet(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.InputDirWatch.poll",
        lambda self: False,
    )


def test_sync_cria_secundario_excluindo_o_primario(patched, monkeypatch):
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39(primary_uniq=MAC_P1_V39))
    mgr.sync()

    assert mgr.player_count() == 2
    assert list(mgr._players) == [MAC_P2]
    player = mgr._players[MAC_P2]
    assert player.reader.started is True
    assert player.reader.grabbed is True
    assert player.reader.target_uniq == MAC_P2
    assert player.player_index == 2
    assert player.vpad is not None and player.vpad.started is True


def test_sync_exclui_primario_por_mac_mesmo_com_path_stale(patched, monkeypatch):
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39(primary_uniq=MAC_P1_V39, primary_path=None))
    mgr.sync()

    assert list(mgr._players) == [MAC_P2]


def test_sync_terceiro_controle_vira_p3(patched, monkeypatch):
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39())
    mgr.sync()
    assert mgr.player_count() == 2

    _set_evdevs(
        monkeypatch,
        {
            MAC_P1_V39: "/dev/input/event5",
            MAC_P2: "/dev/input/event7",
            MAC_P3: "/dev/input/event9",
        },
    )
    mgr.sync()
    assert mgr.player_count() == 3
    assert set(mgr._players) == {MAC_P2, MAC_P3}
    assert mgr._players[MAC_P3].player_index == 3


def test_sync_recria_quando_node_do_mesmo_mac_muda(patched, monkeypatch):
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39())
    mgr.sync()
    old = mgr._players[MAC_P2]

    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event25"})
    mgr.sync()

    assert old.reader.stopped is True
    assert old.vpad is not None and old.vpad.stopped is True
    assert mgr._players[MAC_P2].evdev_path == "/dev/input/event25"


def test_spawn_sem_grab_confirmado_nao_cria_vpad(patched, monkeypatch):
    _FakeReader.grab_ok = False
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39())
    mgr.sync()

    assert mgr.player_count() == 1
    assert mgr._players == {}
    assert _FakeVpad.created == []

    _FakeReader.grab_ok = True
    mgr.sync()
    assert mgr.player_count() == 2


@pytest.mark.parametrize("recusa", ["start", "set_grab"])
def test_o_jogador_recusado_volta_a_ser_tentado_com_a_pasta_quieta(patched, monkeypatch, recusa):
    from hefesto_dualsense4unix.daemon.subsystems import coop

    ditos: list[str] = []
    monkeypatch.setattr(coop.logger, "warning", lambda evento, **_k: ditos.append(evento))
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39())
    with monkeypatch.context() as recusado:
        recusado.setattr(_FakeReader, recusa, lambda self, *_a: False)
        mgr.sync()
        _watch_quiet(monkeypatch)
        mgr.sync()
        assert mgr.player_count() == 1
    mgr.sync()

    assert mgr.player_count() == 2
    assert len([e for e in ditos if e.endswith(("_unavailable", "_refused"))]) == 1


def test_grab_pendente_registra_jogador_sem_vpad(patched, monkeypatch):
    _FakeReader.grab_result = "pending"
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39())
    mgr.sync()

    player = mgr._players[MAC_P2]
    assert player.vpad is None
    assert _FakeVpad.created == []
    mgr.forward_all()
    assert player.vpad is None


def test_grab_pendente_promovido_quando_held_no_forward_all(patched, monkeypatch):
    _FakeReader.grab_result = "pending"
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39())
    mgr.sync()
    player = mgr._players[MAC_P2]
    assert player.vpad is None

    player.reader.grab_state = "held"
    mgr.forward_all()

    assert player.vpad is not None and player.vpad.started is True
    assert player.vpad.analog[-1] == {
        "lx": 200, "ly": 50, "rx": 128, "ry": 128, "l2": 10, "r2": 20
    }


def test_grab_pendente_promovido_no_sync_em_tick_quieto(patched, monkeypatch):
    _FakeReader.grab_result = "pending"
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39())
    mgr.sync()
    player = mgr._players[MAC_P2]

    _watch_quiet(monkeypatch)
    player.reader.grab_state = "held"
    mgr.sync()

    assert player.vpad is not None and player.vpad.started is True


def test_grab_pendente_que_falha_nunca_cria_vpad_e_respawna(patched, monkeypatch):
    _FakeReader.grab_result = "pending"
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39())
    mgr.sync()
    player = mgr._players[MAC_P2]

    player.reader.grab_state = "failed"
    mgr.forward_all()

    assert MAC_P2 not in mgr._players
    assert _FakeVpad.created == []
    assert player.reader.stopped is True

    _watch_quiet(monkeypatch)
    _FakeReader.grab_result = "held"
    mgr.sync()
    new = mgr._players[MAC_P2]
    assert new.vpad is not None and new.vpad.started is True


def test_sync_derruba_player_cujo_grab_degradou(patched, monkeypatch):
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39())
    mgr.sync()
    player = mgr._players[MAC_P2]

    player.reader.grab_state = "failed"
    mgr.sync()

    assert player.reader.stopped is True
    assert MAC_P2 in mgr._players and mgr._players[MAC_P2] is not player


def test_sync_derruba_e_respawna_player_com_vpad_morto(patched, monkeypatch):
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39())
    mgr.sync()
    player = mgr._players[MAC_P2]
    assert player.vpad is not None

    player.vpad._started = False
    _watch_quiet(monkeypatch)
    mgr.sync()

    assert player.vpad.stopped is True
    assert player.reader.stopped is True
    renascido = mgr._players.get(MAC_P2)
    assert renascido is not None and renascido is not player
    assert renascido.vpad is not None and renascido.vpad is not player.vpad


def test_forward_all_repassa_snapshot_ao_vpad(patched, monkeypatch):
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39())
    mgr.sync()
    mgr.forward_all()

    vpad = mgr._players[MAC_P2].vpad
    assert vpad is not None
    assert vpad.analog[-1] == {"lx": 200, "ly": 50, "rx": 128, "ry": 128, "l2": 10, "r2": 20}
    assert vpad.buttons[-1] == frozenset({"cross"})
    assert vpad.rumble_sink is not None
    assert vpad.ff_pumps == 1


def test_sync_remove_no_hotplug_out(patched, monkeypatch):
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39())
    mgr.sync()
    player = mgr._players[MAC_P2]

    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5"})
    mgr.sync()

    assert mgr.player_count() == 1
    assert player.reader.grabbed is False
    assert player.reader.stopped is True
    assert player.vpad is not None and player.vpad.stopped is True


def test_disable_desmonta_tudo_e_o_coop_volta_no_ciclo_seguinte(patched, monkeypatch):
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    daemon = _make_daemon_v39(coop=True)
    mgr = CoopManager(daemon)
    mgr.sync()
    assert mgr.player_count() == 2

    mgr.disable()

    assert mgr.player_count() == 1
    assert mgr._players == {}
    assert daemon.config.coop_enabled is True

    mgr.sync(force=True)

    assert mgr.player_count() == 2


def test_should_be_active_gates(patched):
    assert CoopManager(_make_daemon_v39(coop=True, gamepad=True)).should_be_active() is True
    assert CoopManager(_make_daemon_v39(coop=False, gamepad=True)).should_be_active() is False
    assert CoopManager(_make_daemon_v39(coop=True, gamepad=False)).should_be_active() is False


def test_sync_sem_gamepad_nao_cria(patched, monkeypatch):
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39(gamepad=False))
    mgr.sync()
    assert mgr.player_count() == 1


def test_padroes_canonicos_por_indice():
    assert player_led_pattern_v39(1) == (False, False, True, False, False)
    assert player_led_pattern_v39(2) == (False, True, False, True, False)
    assert player_led_pattern_v39(3) == (True, False, True, False, True)
    assert player_led_pattern_v39(4) == (True, True, False, True, True)
    assert player_led_pattern_v39(5) == (True, True, True, True, True)


def test_coop_aplica_padrao_canonico_por_jogador(patched, monkeypatch):
    nodes = _set_led_nodes(monkeypatch, MAC_P1_V39, MAC_P2, MAC_P3)
    _set_evdevs(
        monkeypatch,
        {
            MAC_P1_V39: "/dev/input/event5",
            MAC_P2: "/dev/input/event7",
            MAC_P3: "/dev/input/event9",
        },
    )
    mgr = CoopManager(_make_daemon_v39(primary_uniq=MAC_P1_V39))
    mgr.sync()

    assert nodes[MAC_P1_V39].patterns[-1] == player_led_pattern_v39(1)
    assert nodes[MAC_P2].patterns[-1] == player_led_pattern_v39(2)
    assert nodes[MAC_P3].patterns[-1] == player_led_pattern_v39(3)


def test_indice_de_alocacao_do_vpad_e_estavel_e_reusado_apos_saida(patched, monkeypatch):
    _set_led_nodes(monkeypatch, MAC_P1_V39, MAC_P2, MAC_P3, MAC_P4)
    _set_evdevs(
        monkeypatch,
        {
            MAC_P1_V39: "/dev/input/event5",
            MAC_P2: "/dev/input/event7",
            MAC_P3: "/dev/input/event9",
        },
    )
    mgr = CoopManager(_make_daemon_v39())
    mgr.sync()

    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P3: "/dev/input/event9"})
    mgr.sync()
    assert mgr._players[MAC_P3].player_index == 3

    _set_evdevs(
        monkeypatch,
        {
            MAC_P1_V39: "/dev/input/event5",
            MAC_P3: "/dev/input/event9",
            MAC_P4: "/dev/input/event11",
        },
    )
    mgr.sync()
    assert mgr._players[MAC_P4].player_index == 2


def test_lampada_usa_o_espaco_de_numeracao_unico(patched, monkeypatch):
    nodes = _set_led_nodes(monkeypatch, MAC_P1_V39, MAC_P2, MAC_P3, MAC_P4)
    _set_evdevs(
        monkeypatch,
        {
            MAC_P1_V39: "/dev/input/event5",
            MAC_P3: "/dev/input/event9",
            MAC_P4: "/dev/input/event11",
        },
    )
    slots = {MAC_P1_V39: 1, MAC_P2: 2, MAC_P3: 3, MAC_P4: 4}
    mgr = CoopManager(_make_daemon_v39(slots=slots))
    mgr.sync()

    assert mgr._players[MAC_P3].player_index == 2
    assert mgr._players[MAC_P4].player_index == 3
    assert nodes[MAC_P4].patterns[-1] == player_led_pattern_v39(4)
    assert nodes[MAC_P3].patterns[-1] == player_led_pattern_v39(3)
    assert nodes[MAC_P1_V39].patterns[-1] == player_led_pattern_v39(1)


def test_primario_nao_crava_1_quando_o_registro_diz_outro_numero(patched, monkeypatch):
    nodes = _set_led_nodes(monkeypatch, MAC_P1_V39, MAC_P2)
    _set_evdevs(
        monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"}
    )
    mgr = CoopManager(_make_daemon_v39(slots={MAC_P1_V39: 2, MAC_P2: 3}))
    mgr.sync()

    assert nodes[MAC_P1_V39].patterns[-1] == player_led_pattern_v39(2)
    assert nodes[MAC_P2].patterns[-1] == player_led_pattern_v39(3)


def test_nunca_dois_controles_com_o_mesmo_padrao(patched, monkeypatch):
    nodes = _set_led_nodes(monkeypatch, MAC_P1_V39, MAC_P2, MAC_P3)
    _set_evdevs(
        monkeypatch,
        {
            MAC_P1_V39: "/dev/input/event5",
            MAC_P2: "/dev/input/event7",
            MAC_P3: "/dev/input/event9",
        },
    )
    mgr = CoopManager(_make_daemon_v39(slots={MAC_P1_V39: 1, MAC_P2: 1, MAC_P3: 1}))
    mgr.sync()

    acesos = [nodes[m].patterns[-1] for m in (MAC_P1_V39, MAC_P2, MAC_P3)]
    assert len(set(acesos)) == 3


def test_desligar_coop_reverte_player_leds_do_perfil(patched, monkeypatch):
    _set_led_nodes(monkeypatch, MAC_P1_V39, MAC_P2)
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    daemon = _make_daemon_v39(desired_leds=PROFILE_LEDS)
    mgr = CoopManager(daemon)
    mgr.sync()
    assert daemon.led_calls == []

    mgr.disable()
    daemon._gamepad_device = None

    assert daemon.led_calls == [PROFILE_LEDS]
    mgr.sync()
    assert daemon.led_calls == [PROFILE_LEDS]


def test_desligar_coop_sem_padrao_do_perfil_nao_emite_nada(patched, monkeypatch):
    _set_led_nodes(monkeypatch, MAC_P1_V39, MAC_P2)
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    daemon = _make_daemon_v39(desired_leds=None)
    mgr = CoopManager(daemon)
    mgr.sync()

    mgr.disable()
    daemon._gamepad_device = None
    mgr.sync()
    assert daemon.led_calls == []


def test_jogador_derrubado_tem_led_revertido_ao_padrao_do_perfil(patched, monkeypatch):
    nodes = _set_led_nodes(monkeypatch, MAC_P1_V39, MAC_P2)
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39(desired_leds=PROFILE_LEDS))
    mgr.sync()
    assert nodes[MAC_P2].patterns[-1] == player_led_pattern_v39(2)

    mgr._players[MAC_P2].reader.grab_state = "failed"
    _FakeReader.grab_ok = False
    mgr.sync()

    assert MAC_P2 not in mgr._players
    assert nodes[MAC_P2].patterns[-1] == PROFILE_LEDS


def test_sysfs_indisponivel_nao_derruba_o_coop(patched, monkeypatch):
    def _boom() -> dict[str, Any]:
        raise RuntimeError("sem /sys")

    monkeypatch.setattr("hefesto_dualsense4unix.core.sysfs_leds.discover", _boom)
    _set_evdevs(monkeypatch, {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"})
    mgr = CoopManager(_make_daemon_v39(desired_leds=PROFILE_LEDS))
    mgr.sync()

    assert mgr.player_count() == 2
    player = mgr._players[MAC_P2]
    assert player.vpad is not None and player.vpad.started is True


class TestPlayerIndexes:
    def test_primario_e_p1_e_secundarios_seguem_o_indice_do_jogador(self, patched, monkeypatch):
        _set_evdevs(
            monkeypatch,
            {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7",
             MAC_P3: "/dev/input/event9"},
        )
        mgr = CoopManager(_make_daemon_v39(primary_uniq=MAC_P1_V39))
        mgr.sync()

        assert mgr.player_indexes() == {MAC_P1_V39: 1, MAC_P2: 2, MAC_P3: 3}

    def test_indice_reusado_diverge_da_ordem_da_lista(self, patched, monkeypatch):
        _set_evdevs(
            monkeypatch,
            {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7",
             MAC_P3: "/dev/input/event9"},
        )
        mgr = CoopManager(_make_daemon_v39(primary_uniq=MAC_P1_V39))
        mgr.sync()
        assert mgr.player_indexes()[MAC_P2] == 2

        _set_evdevs(
            monkeypatch,
            {MAC_P1_V39: "/dev/input/event5", MAC_P3: "/dev/input/event9",
             MAC_P4: "/dev/input/event11"},
        )
        mgr.sync()

        assert mgr.player_indexes() == {MAC_P1_V39: 1, MAC_P3: 3, MAC_P4: 2}

    def test_jogador_aguardando_grab_ainda_nao_tem_numero(self, patched, monkeypatch):
        _FakeReader.grab_result = "pending"
        _set_evdevs(
            monkeypatch,
            {MAC_P1_V39: "/dev/input/event5", MAC_P2: "/dev/input/event7"},
        )
        mgr = CoopManager(_make_daemon_v39(primary_uniq=MAC_P1_V39))
        mgr.sync()

        assert mgr._players[MAC_P2].vpad is None
        assert mgr.player_indexes() == {MAC_P1_V39: 1}


class TestResolvePlayerNumbers:
    @staticmethod
    def _ctrl(uniq: str | None, connected = True) -> dict[str, Any]:
        return {"uniq": uniq, "connected": connected}

    def test_sem_gamepad_virtual_ninguem_e_jogador(self):
        from hefesto_dualsense4unix.daemon.subsystems.coop import resolve_player_numbers

        daemon = _make_daemon_v39(gamepad=False)
        assert resolve_player_numbers(
            daemon, [self._ctrl(MAC_P1_V39), self._ctrl(MAC_P2)]
        ) == [None, None]

    def test_coop_desligado_todos_sao_o_jogador_1(self):
        from hefesto_dualsense4unix.daemon.subsystems.coop import resolve_player_numbers

        daemon = _make_daemon_v39(coop=False)
        assert resolve_player_numbers(
            daemon, [self._ctrl(MAC_P1_V39), self._ctrl(MAC_P2)]
        ) == [1, 1]

    def test_desconectado_nao_tem_numero(self):
        from hefesto_dualsense4unix.daemon.subsystems.coop import resolve_player_numbers

        daemon = _make_daemon_v39(coop=False)
        assert resolve_player_numbers(
            daemon, [self._ctrl(MAC_P1_V39), self._ctrl(MAC_P2, connected=False)]
        ) == [1, None]

    @pytest.mark.parametrize(("p2", "numero"), [(MAC_P2, 2), (None, None)])
    def test_coop_ligado_usa_o_numero_do_daemon(self, patched, monkeypatch, p2, numero):
        from hefesto_dualsense4unix.daemon.subsystems.coop import resolve_player_numbers

        nos = {MAC_P1_V39: "/dev/input/event5", p2: "/dev/input/event7"}
        _set_evdevs(monkeypatch, {mac: no for mac, no in nos.items() if mac})
        daemon = _make_daemon_v39(primary_uniq=MAC_P1_V39)
        mgr = CoopManager(daemon)
        daemon._coop_manager = mgr
        mgr.sync()

        assert resolve_player_numbers(
            daemon, [self._ctrl(MAC_P1_V39), self._ctrl(p2)]
        ) == [1, numero]


def _backend_real_com_handle() -> tuple[Any, Any]:
    from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
    from hefesto_dualsense4unix.core.evdev_reader import EvdevReader

    reader = EvdevReader(device_path=None)
    reader._device_path = None
    backend = PyDualSenseController(evdev_reader=reader)
    handle = SimpleNamespace(
        connected=True,
        light=SimpleNamespace(playerNumber=None, setColorI=lambda *a: None),
    )
    backend._handles = {"AA:BB:CC:00:00:07": handle}
    backend._primary_key = "AA:BB:CC:00:00:07"
    return backend, handle


def test_profile_player_leds_le_o_default_do_backend_real():
    backend, _handle = _backend_real_com_handle()
    backend.set_player_leds(PROFILE_LEDS)

    daemon = SimpleNamespace(
        config=SimpleNamespace(coop_enabled=True, gamepad_flavor="dualsense"),
        _gamepad_device=object(),
        controller=backend,
        _coop_manager=None,
    )
    mgr = CoopManager(daemon)
    assert mgr._profile_player_leds() == PROFILE_LEDS


def test_profile_player_leds_ignora_override_por_uniq():
    from hefesto_dualsense4unix.core.controller import OutputSpec

    backend, _handle = _backend_real_com_handle()
    backend.set_player_leds(PROFILE_LEDS)
    backend.apply_output_for(
        "aabbcc000007", OutputSpec(player_leds=(True, True, True, True, True))
    )

    daemon = SimpleNamespace(
        config=SimpleNamespace(coop_enabled=True, gamepad_flavor="dualsense"),
        _gamepad_device=object(),
        controller=backend,
        _coop_manager=None,
    )
    mgr = CoopManager(daemon)
    assert mgr._profile_player_leds() == PROFILE_LEDS


def test_revert_do_coop_restaura_o_padrao_do_perfil_no_backend_real():
    from pydualsense.enums import PlayerID

    backend, handle = _backend_real_com_handle()
    backend.set_player_leds(PROFILE_LEDS)
    handle.light.playerNumber = "pisoteado-pelo-coop"

    daemon = SimpleNamespace(
        config=SimpleNamespace(coop_enabled=False, gamepad_flavor="dualsense"),
        _gamepad_device=None,
        controller=backend,
        _coop_manager=None,
    )
    mgr = CoopManager(daemon)
    mgr._leds_overridden = True
    mgr._revert_player_leds()

    bitmask = sum(1 << i for i, on in enumerate(PROFILE_LEDS) if on)
    assert handle.light.playerNumber == PlayerID(bitmask)


QUATRO = (MAC_P1_V39, MAC_P2, MAC_P3, MAC_P4)


def _mesa_com_a_lampada_atrasada(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, quem_volta
):
    from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod
    from hefesto_dualsense4unix.utils import xdg_paths

    monkeypatch.setattr(xdg_paths, "config_dir", lambda ensure=False: tmp_path)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: "boot-da-lampada-atrasada")
    relogio = SimpleNamespace(agora=1000.0)
    reg = id_mod.ControllerIdentityRegistry(clock=lambda: relogio.agora)
    for chegou in range(1, 5):
        reg.sync_connected(QUATRO[:chegou])
        relogio.agora += 1.0
    reg.liberar_as_lampadas()
    ficaram = [m for i, m in enumerate(QUATRO) if i != quem_volta]
    reg.sync_connected(ficaram)
    relogio.agora += id_mod.prazo_do_lugar_guardado() + 1.0
    reg.sync_connected(ficaram)
    reg.liberar_as_lampadas()
    reg.sync_connected(QUATRO)
    return reg


@pytest.mark.parametrize("quem_volta", [0, 1, 2, 3], ids=["p1", "p2", "p3", "p4"])
@pytest.mark.parametrize("volta_no_posto", [True, False], ids=["primario", "secundario"])
def test_a_carta_da_tela_nao_toma_o_numero_que_a_lampada_de_outro_mostra(
    tmp_path, monkeypatch, quem_volta, volta_no_posto
):
    reg = _mesa_com_a_lampada_atrasada(tmp_path, monkeypatch, quem_volta)
    lampadas = {m: n for m in QUATRO if (n := reg.numero_da_lampada(m, assign=False))}
    volta = QUATRO[quem_volta]
    ficaram = [m for m in QUATRO if m != volta]
    primario = volta if volta_no_posto else ficaram[0]
    resultados = []
    for secundarios in ([q for q in QUATRO if q != primario],
                        [q for q in reversed(QUATRO) if q != primario]):
        coop = CoopManager.__new__(CoopManager)
        coop._daemon = SimpleNamespace(
            identity_registry=reg, controller=SimpleNamespace(primary_uniq=primario)
        )
        coop._players = {
            m: SimpleNamespace(identity=m, player_index=i, vpad=object())
            for i, m in enumerate(secundarios, start=2)
        }
        coop._nos_vistos = coop_mod.NosVistos(
            {m: Path(f"/dev/input/event{i}") for i, m in enumerate(QUATRO)}, {}
        )
        numeros = coop.numeros_de_jogador()
        assert sorted(numeros.values()) == [1, 2, 3, 4]
        assert {m: numeros[m] for m in lampadas} == lampadas
        resultados.append(numeros)
    assert resultados[0] == resultados[1]


_FEATURE_09_FISICO = bytes([0x09]) + bytes.fromhex("010000ccbbaa") + bytes(13)


def _blueprint_v40() -> dict[str, Any]:
    return {
        "descriptor": bytes([0x05, 0x01, 0x09, 0x05, 0xA1, 0x01]),
        "features": {
            0x05: bytes([0x05]) + bytes(40),
            0x09: _FEATURE_09_FISICO,
            0x20: bytes([0x20]) + bytes(63),
        },
    }


class _FakeFdV40:
    def __init__(self):
        self.writes: list[bytes] = []
        self.reads: list[bytes] = []


@pytest.fixture()
def fake_uhid_v40(monkeypatch: pytest.MonkeyPatch) -> _FakeFdV40:
    fake = _FakeFdV40()

    def _write(data):
        fake.writes.append(data)
        return len(data)

    def _read():
        if not fake.reads:
            raise BlockingIOError
        return fake.reads.pop(0)

    trocar_o_os_do_uhid(monkeypatch, ao_escrever=_write, ao_ler=_read)
    return fake


def _output_event_v40(report):
    event = struct.pack("<I", UHID_OUTPUT)
    event += report.ljust(HID_MAX_DESCRIPTOR_SIZE, b"\0")[:HID_MAX_DESCRIPTOR_SIZE]
    event += struct.pack("<HB", len(report), 1)
    return event


_HAPTICS_SELECT = 0x02


def _rumble_report(weak, strong, *, valid_flag0 = _HAPTICS_SELECT):
    body = bytearray(47)
    body[0] = valid_flag0
    body[2] = weak
    body[3] = strong
    return bytes([0x02]) + bytes(body)


class TestMacProprio:
    def test_cada_jogador_tem_mac_distinto_e_localmente_administrado(self):
        macs = [player_mac(n) for n in (1, 2, 3, 4)]
        assert len(set(macs)) == 4
        for mac in macs:
            assert int(mac.split(":")[0], 16) & 0x02

    def test_create_reescreve_o_mac_do_fisico(self, fake_uhid_v40):
        pad = UhidDualSense(player=2, blueprint=_blueprint_v40())

        assert pad.start() is True

        esperado = bytes(reversed(bytes.fromhex(player_mac(2).replace(":", ""))))
        assert pad._features[0x09][1:7] == esperado
        assert pad._features[0x09][1:7] != _FEATURE_09_FISICO[1:7]

    def test_nome_e_mac_identificam_o_jogador(self):
        pad = UhidDualSense(player=3, blueprint=_blueprint_v40())
        assert "Wireless Controller" in pad.name
        assert "Hefesto" in pad.name
        assert "P3" in pad.name
        assert pad.mac == "02:fe:00:00:00:03"


class TestProbe:
    def test_get_report_responde_com_o_feature_capturado(self, fake_uhid_v40):
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40())
        pad.start()
        fake_uhid_v40.writes.clear()
        fake_uhid_v40.reads.append(struct.pack("<IIBB", UHID_GET_REPORT, 7, 0x20, 3))

        pad.pump_ff()

        (reply,) = fake_uhid_v40.writes
        tipo, request_id, err = struct.unpack("<IIH", reply[:10])
        assert (tipo, request_id, err) == (UHID_GET_REPORT_REPLY, 7, 0)
        size = struct.unpack("<H", reply[10:12])[0]
        assert reply[12:12 + size] == _blueprint_v40()["features"][0x20]

    def test_set_report_e_respondido(self, fake_uhid_v40):
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40())
        pad.start()
        fake_uhid_v40.writes.clear()
        fake_uhid_v40.reads.append(struct.pack("<IIBB", UHID_SET_REPORT, 9, 0x02, 2))

        pad.pump_ff()

        (reply,) = fake_uhid_v40.writes
        assert struct.unpack("<IIH", reply[:10]) == (UHID_SET_REPORT_REPLY, 9, 0)

    def test_uhid_start_marca_o_bind(self, fake_uhid_v40):
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40())
        pad.start()
        fake_uhid_v40.reads.append(struct.pack("<I", UHID_START) + bytes(8))

        pad.pump_ff()

        assert pad._started is True

    def test_sem_blueprint_nao_cria(self):
        assert UhidDualSense(player=1, blueprint=None).start() is False


class TestRumblePassthrough:
    def test_rumble_do_jogo_chega_ao_controle_fisico(self, fake_uhid_v40):
        recebido: list[tuple[int, int]] = []
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40(),
                            rumble_sink=lambda w, s: recebido.append((w, s)))
        pad.start()
        for weak, strong in ((200, 100), (0, 255), (0, 0)):
            fake_uhid_v40.reads.append(_output_event_v40(_rumble_report(weak, strong)))

        pad.pump_ff()

        assert recebido == [(200, 100), (0, 255), (0, 0)], "vibracao.rumble.passthrough"
        assert pad.ff_last_sent == (0, 0)
        assert pad.ff_play_count == 3

    def test_valor_repetido_nao_reenvia(self, fake_uhid_v40):
        recebido: list[tuple[int, int]] = []
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40(),
                            rumble_sink=lambda w, s: recebido.append((w, s)))
        pad.start()
        for _ in range(3):
            fake_uhid_v40.reads.append(_output_event_v40(_rumble_report(120, 120)))

        pad.pump_ff()

        assert recebido == [(120, 120)]

    def test_report_de_outro_tipo_e_ignorado(self, fake_uhid_v40):
        recebido: list[tuple[int, int]] = []
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40(),
                            rumble_sink=lambda w, s: recebido.append((w, s)))
        pad.start()
        fake_uhid_v40.reads.append(_output_event_v40(bytes([0x31]) + bytes(10)))

        pad.pump_ff()

        assert recebido == []

    @pytest.mark.parametrize(
        ("valid_flag0", "firmware"),
        [
            (0x02, "firmware novo (>=0x0215, use_vibration_v2): HAPTICS_SELECT só"),
            (0x01, "firmware antigo: COMPATIBLE_VIBRATION"),
            (0x03, "SDL/HIDAPI: os dois bits"),
        ],
    )
    def test_rumble_chega_em_qualquer_firmware(self, fake_uhid_v40, valid_flag0, firmware):
        recebido: list[tuple[int, int]] = []
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40(),
                            rumble_sink=lambda w, s: recebido.append((w, s)))
        pad.start()
        fake_uhid_v40.reads.append(
            _output_event_v40(_rumble_report(64, 128, valid_flag0=valid_flag0))
        )

        pad.pump_ff()

        assert recebido == [(64, 128)], f"rumble descartado — {firmware}"

    def test_report_sem_a_flag_de_vibracao_nao_zera_o_rumble(self, fake_uhid_v40):
        recebido: list[tuple[int, int]] = []
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40(),
                            rumble_sink=lambda w, s: recebido.append((w, s)))
        pad.start()
        fake_uhid_v40.reads.append(_output_event_v40(_rumble_report(220, 180)))
        fake_uhid_v40.reads.append(_output_event_v40(_rumble_report(0, 0, valid_flag0=0x04)))

        pad.pump_ff()

        assert recebido == [(220, 180)]
        assert pad.ff_last_sent == (220, 180)

    def test_contador_de_rumble_nao_conta_report_de_led(self, fake_uhid_v40):
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40())
        pad.start()
        fake_uhid_v40.reads.append(_output_event_v40(_rumble_report(0, 0, valid_flag0=0x04)))
        fake_uhid_v40.reads.append(_output_event_v40(_rumble_report(10, 20)))

        pad.pump_ff()

        assert pad.ff_play_count == 1
        assert pad.output_count == 2

    def test_sink_que_explode_nao_derruba_o_pump(self, fake_uhid_v40):
        def _boom(_w, _s):
            raise RuntimeError("controle sumiu no meio")

        pad = UhidDualSense(player=1, blueprint=_blueprint_v40(), rumble_sink=_boom)
        pad.start()
        fake_uhid_v40.reads.append(_output_event_v40(_rumble_report(10, 20)))

        pad.pump_ff()

        assert pad.ff_last_sent == (10, 20)


class TestCicloDeVida:
    def test_stop_zera_o_rumble_antes_de_sumir(self, fake_uhid_v40):
        recebido: list[tuple[int, int]] = []
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40(),
                            rumble_sink=lambda w, s: recebido.append((w, s)))
        pad.start()
        fake_uhid_v40.reads.append(_output_event_v40(_rumble_report(180, 90)))
        pad.pump_ff()

        pad.stop()

        assert recebido[-1] == (0, 0)
        assert pad.is_active() is False

    def test_stop_sem_rumble_pendente_nao_chama_o_sink(self, fake_uhid_v40):
        recebido: list[tuple[int, int]] = []
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40(),
                            rumble_sink=lambda w, s: recebido.append((w, s)))
        pad.start()

        pad.stop()

        assert recebido == []

    def test_start_duas_vezes_e_idempotente(self, fake_uhid_v40):
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40())
        assert pad.start() is True
        writes = len(fake_uhid_v40.writes)

        assert pad.start() is True
        assert len(fake_uhid_v40.writes) == writes

    def test_pump_sem_device_e_no_op(self):
        UhidDualSense(player=1, blueprint=_blueprint_v40()).pump_ff()

    def test_stop_sem_start_e_no_op(self):
        UhidDualSense(player=1, blueprint=_blueprint_v40()).stop()

    def test_uhid_stop_do_kernel_zera_o_rumble(self, fake_uhid_v40):
        recebido: list[tuple[int, int]] = []
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40(),
                            rumble_sink=lambda w, s: recebido.append((w, s)))
        pad.start()
        fake_uhid_v40.reads.append(_output_event_v40(_rumble_report(255, 255)))
        pad.pump_ff()
        fake_uhid_v40.reads.append(struct.pack("<I", uhid_gamepad.UHID_STOP) + bytes(8))

        pad.pump_ff()

        assert recebido[-1] == (0, 0)

    def test_stop_concorrente_no_meio_do_pump_nao_explode(self, fake_uhid_v40, monkeypatch):
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40())
        pad.start()
        chamadas = {"n": 0}
        real_read = uhid_gamepad.os.read

        def _read_que_para_o_pad(fd, size):
            chamadas["n"] += 1
            if chamadas["n"] == 1:
                pad.stop()
                return _output_event_v40(_rumble_report(1, 2))
            return real_read(fd, size)

        monkeypatch.setattr(uhid_gamepad.os, "read", _read_que_para_o_pad)

        pad.pump_ff()

        assert pad.is_active() is False

    def test_blueprint_com_feature_09_curto_nao_abre_o_device(self, fake_uhid_v40):
        bp = _blueprint_v40()
        bp["features"][0x09] = bytes([0x09, 0x11])

        assert UhidDualSense(player=1, blueprint=bp).start() is False
        assert fake_uhid_v40.writes == []

    def test_blueprint_sem_feature_09_nao_vaza_fd(self, fake_uhid_v40):
        bp = _blueprint_v40()
        del bp["features"][0x09]

        assert UhidDualSense(player=1, blueprint=bp).start() is False
        assert fake_uhid_v40.writes == []


class TestBateria:
    def test_sem_dado_nasce_cheio_e_carregando(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)

        pad.forward_analog(**_NEUTRO)

        payload = _ultimo_payload(fake_uhid_v40)
        assert payload[uhid_gamepad._STATUS_OFFSET] == uhid_gamepad._STATUS_DESCONHECIDO
        assert payload[uhid_gamepad._STATUS_OFFSET] != 0x00

    @pytest.mark.parametrize(
        ("percent", "esperado_kernel"),
        [
            (100, 100),
            (95, 95),
            (30, 35),
            (5, 5),
            (0, 5),
        ],
    )
    def test_percentual_vira_o_nivel_representavel_mais_proximo(
        self, fake_uhid_v40, percent, esperado_kernel
    ):
        pad = _pad_ligado(fake_uhid_v40)

        pad.forward_battery(percent)

        status = _ultimo_payload(fake_uhid_v40)[uhid_gamepad._STATUS_OFFSET]
        battery_data = status & 0x0F
        assert min(battery_data * 10 + 5, 100) == esperado_kernel

    def test_carregando_muda_o_nibble_alto(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)

        pad.forward_battery(50, charging=True)

        status = _ultimo_payload(fake_uhid_v40)[uhid_gamepad._STATUS_OFFSET]
        assert (status & 0xF0) >> 4 == 0x1

    def test_valor_repetido_nao_reemite(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)
        pad.forward_battery(80)
        fake_uhid_v40.writes.clear()

        pad.forward_battery(80)

        assert fake_uhid_v40.writes == []


class TestSendReport:
    def test_manda_o_report_cru_sem_padding_de_4kb(self, fake_uhid_v40):
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40())
        pad.start()
        fake_uhid_v40.writes.clear()
        report = bytes([0x01]) + bytes(63)

        assert pad.send_report(report) is True

        (event,) = fake_uhid_v40.writes
        tipo, size = struct.unpack("<IH", event[:6])
        assert tipo == uhid_gamepad.UHID_INPUT2
        assert size == len(report)
        assert event[6:] == report
        assert len(event) < 200

    def test_sem_device_devolve_false(self):
        assert UhidDualSense(player=1, blueprint=_blueprint_v40()).send_report(b"\x01") is False

    def test_report_maior_que_o_maximo_e_recusado(self, fake_uhid_v40):
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40())
        pad.start()

        assert pad.send_report(bytes(HID_MAX_DESCRIPTOR_SIZE + 1)) is False


class TestBlueprint:
    def test_hidraw_que_nao_e_dualsense_e_recusado(self, monkeypatch):
        monkeypatch.setattr(uhid_gamepad, "_is_dualsense", lambda _node: False)

        assert uhid_gamepad.capture_dualsense_blueprint("/dev/hidraw9") is None

    @pytest.mark.parametrize(
        "path", ["/dev/../etc/passwd", "/dev/hidrawX", "/dev/input/js0", ""]
    )
    def test_path_fora_do_padrao_e_recusado(self, path):
        assert uhid_gamepad.capture_dualsense_blueprint(path) is None

    @pytest.mark.parametrize("barramento", ["0003", "0005"], ids=["cabo", "rádio"])
    def test_o_pedido_do_endereco_volta_do_aparelho_nos_dois_transportes(
        self, monkeypatch, tmp_path, barramento
    ):
        aparelho = tmp_path / "hidraw9" / "device"
        aparelho.mkdir(parents=True)
        (aparelho / "uevent").write_text(f"HID_ID={barramento}:0000054C:00000CE6\n")
        (aparelho / "report_descriptor").write_bytes(b"\x05\x01\x09\x05\xa1\x01\xc0")
        monkeypatch.setattr(uhid_gamepad, "RAIZ_DOS_HIDRAW", str(tmp_path))
        fechado: list[bool] = []
        monkeypatch.setattr(hbc, "abrir_hidraw", lambda _p, escrita: SimpleNamespace(
            fd=7, porta="direta", motivo="", fechar=lambda: fechado.append(escrita)))
        endereco = bytes([uhid_gamepad.MAC_FEATURE_ID, 0xF1, 0, 0, 0xCC, 0xBB, 0xAA]) + bytes(13)
        resposta = {uhid_gamepad.MAC_FEATURE_ID: endereco}
        pedidos: list[tuple[int, int, int]] = []

        def pedir(fd, report_id, tamanho):
            pedidos.append((fd, report_id, tamanho))
            return resposta.get(report_id, bytes([report_id]) + bytes(tamanho - 1))

        monkeypatch.setattr(uhid_gamepad, "_hidiocgfeature", pedir)
        planta = uhid_gamepad.capture_dualsense_blueprint("/dev/hidraw9")

        assert (7, uhid_gamepad.MAC_FEATURE_ID, uhid_gamepad.MAC_FEATURE_SIZE) in pedidos, (
            f"identidade.req_dev_info: o pedido do endereço não foi ao aparelho: {pedidos}")
        assert planta is not None and planta["features"][uhid_gamepad.MAC_FEATURE_ID] == endereco, (
            "identidade.req_dev_info: a resposta do aparelho não chegou à planta")
        assert fechado == [True]
        resposta[uhid_gamepad.MAC_FEATURE_ID] = b""
        assert uhid_gamepad.capture_dualsense_blueprint("/dev/hidraw9") is None, (
            "identidade.req_dev_info: sem o endereço do aparelho não há planta")


def _payloads(fake: _FakeFdV40) -> list[bytes]:
    saidas = []
    for event in fake.writes:
        tipo, size = struct.unpack("<IH", event[:6])
        if tipo == uhid_gamepad.UHID_INPUT2 and event[6] == 0x01:
            saidas.append(event[7:6 + size])
    return saidas


def _ultimo_payload(fake: _FakeFdV40):
    payloads = _payloads(fake)
    assert payloads
    return payloads[-1]


def _pad_ligado(fake: _FakeFdV40, **kwargs) -> UhidDualSense:
    pad = UhidDualSense(player=1, blueprint=_blueprint_v40(), **kwargs)
    assert pad.start() is True
    fake.writes.clear()
    return pad


_NEUTRO = {"lx": 0x80, "ly": 0x80, "rx": 0x80, "ry": 0x80, "l2": 0, "r2": 0}


_NEUTRO_BYTES = bytes([0x80, 0x80, 0x80, 0x80, 0, 0])


class TestEncoderAnalogico:
    def test_repouso_espelha_o_report_do_controle_fisico(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)

        pad.forward_analog(lx=127, ly=127, rx=125, ry=124, l2=0, r2=0)

        payload = _ultimo_payload(fake_uhid_v40)
        assert payload[0:6] == bytes([127, 127, 125, 124, 0, 0])
        assert payload[7] & 0x0F == 0x08
        assert payload[8] == 0
        assert payload[9] == 0
        assert len(payload) == 63
        assert len(payload) + 1 == 64

    @pytest.mark.parametrize(
        ("eixo", "offset"),
        [("lx", 0), ("ly", 1), ("rx", 2), ("ry", 3), ("l2", 4), ("r2", 5)],
    )
    def test_cada_eixo_vai_no_seu_offset(self, fake_uhid_v40, eixo, offset):
        pad = _pad_ligado(fake_uhid_v40)

        pad.forward_analog(**{**_NEUTRO, eixo: 200})

        payload = _ultimo_payload(fake_uhid_v40)
        assert payload[offset] == 200
        for outro in range(6):
            if outro != offset:
                assert payload[outro] == _NEUTRO_BYTES[outro]

    def test_gatilhos_no_fundo(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)

        pad.forward_analog(**{**_NEUTRO, "l2": 255, "r2": 255})

        assert _ultimo_payload(fake_uhid_v40)[4:6] == bytes([255, 255])

    def test_touchpad_nasce_sem_toque_fantasma(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)

        pad.forward_analog(**_NEUTRO)

        payload = _ultimo_payload(fake_uhid_v40)
        assert uhid_gamepad._TOUCH_POINT_OFFSETS == (32, 36)
        for offset in uhid_gamepad._TOUCH_POINT_OFFSETS:
            assert payload[offset] & 0x80

    def test_valor_fora_da_faixa_nao_estoura_o_byte(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)

        pad.forward_analog(**{**_NEUTRO, "lx": 300, "ly": -1})

        payload = _ultimo_payload(fake_uhid_v40)
        assert payload[0] == 300 & 0xFF
        assert payload[1] == 0xFF


class TestEncoderBotoes:
    @pytest.mark.parametrize(
        ("botão", "offset", "bit"),
        [
            ("square", 7, 0x10), ("cross", 7, 0x20),
            ("circle", 7, 0x40), ("triangle", 7, 0x80),
            ("l1", 8, 0x01), ("r1", 8, 0x02),
            ("l2_btn", 8, 0x04), ("r2_btn", 8, 0x08),
            ("create", 8, 0x10), ("options", 8, 0x20),
            ("l3", 8, 0x40), ("r3", 8, 0x80),
            ("ps", 9, 0x01), ("mic_btn", 9, 0x04),
            ("touchpad_left_press", 9, 0x02),
            ("touchpad_middle_press", 9, 0x02),
            ("touchpad_right_press", 9, 0x02),
        ],
    )
    def test_cada_botao_liga_so_o_seu_bit(self, fake_uhid_v40, botão, offset, bit):
        pad = _pad_ligado(fake_uhid_v40)

        pad.forward_buttons(frozenset({botão}))

        payload = _ultimo_payload(fake_uhid_v40)
        assert payload[offset] & bit == bit
        assert payload[7] & 0xF0 == (bit if offset == 7 else 0)
        assert payload[7] & 0x0F == 0x08
        assert payload[8] == (bit if offset == 8 else 0)
        assert payload[9] == (bit if offset == 9 else 0)

    def test_combinação_de_botoes_soma_os_bits(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)

        pad.forward_buttons(frozenset({"cross", "circle", "l1", "r3", "ps"}))

        payload = _ultimo_payload(fake_uhid_v40)
        assert payload[7] & 0xF0 == 0x20 | 0x40
        assert payload[8] == 0x01 | 0x80
        assert payload[9] == 0x01

    def test_nome_desconhecido_e_ignorado(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)

        pad.forward_buttons(frozenset({"nao_existe", "cross"}))

        payload = _ultimo_payload(fake_uhid_v40)
        assert payload[7] == 0x20 | 0x08

    def test_soltar_apaga_o_bit(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)
        pad.forward_buttons(frozenset({"cross"}))

        pad.forward_buttons(frozenset())

        payload = _ultimo_payload(fake_uhid_v40)
        assert payload[7] == 0x08
        assert len(_payloads(fake_uhid_v40)) == 2


class TestEncoderDpad:
    @pytest.mark.parametrize(
        ("direcoes", "hat"),
        [
            (("dpad_up",), 0),
            (("dpad_up", "dpad_right"), 1),
            (("dpad_right",), 2),
            (("dpad_down", "dpad_right"), 3),
            (("dpad_down",), 4),
            (("dpad_down", "dpad_left"), 5),
            (("dpad_left",), 6),
            (("dpad_up", "dpad_left"), 7),
            ((), 8),
        ],
    )
    def test_os_oito_sentidos_mais_o_neutro(self, fake_uhid_v40, direcoes, hat):
        pad = _pad_ligado(fake_uhid_v40)
        pad.forward_buttons(frozenset({"cross"}))

        pad.forward_buttons(frozenset(direcoes))

        assert _ultimo_payload(fake_uhid_v40)[7] & 0x0F == hat

    def test_opostos_simultaneos_resolvem_igual_ao_uinput(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)

        pad.forward_buttons(frozenset({"dpad_up", "dpad_down", "dpad_left", "dpad_right"}))

        assert _ultimo_payload(fake_uhid_v40)[7] & 0x0F == 7

    def test_dpad_convive_com_os_botoes_no_mesmo_byte(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)

        pad.forward_buttons(frozenset({"dpad_right", "triangle"}))

        assert _ultimo_payload(fake_uhid_v40)[7] == 0x80 | 0x02


class TestSequencia:
    def test_seq_anda_a_cada_report_emitido(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)

        for valor in (10, 20, 30):
            pad.forward_analog(**{**_NEUTRO, "lx": valor})

        assert [p[6] for p in _payloads(fake_uhid_v40)] == [1, 2, 3]

    def test_seq_da_wrap_em_255(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)
        pad._seq = 254

        pad.forward_analog(**{**_NEUTRO, "lx": 1})
        pad.forward_analog(**{**_NEUTRO, "lx": 2})
        pad.forward_analog(**{**_NEUTRO, "lx": 3})

        assert [p[6] for p in _payloads(fake_uhid_v40)] == [255, 0, 1]

    def test_report_suprimido_nao_gasta_seq(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)
        pad.forward_analog(**_NEUTRO)

        for _ in range(5):
            pad.forward_analog(**_NEUTRO)
        pad.forward_analog(**{**_NEUTRO, "lx": 9})

        assert [p[6] for p in _payloads(fake_uhid_v40)] == [1, 2]


class TestDelta:
    def test_estado_parado_nao_reemite(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)
        pad.forward_analog(**_NEUTRO)
        pad.forward_buttons(frozenset())
        emitidos = len(_payloads(fake_uhid_v40))

        for _ in range(10):
            pad.forward_analog(**_NEUTRO)
            pad.forward_buttons(frozenset())

        assert len(_payloads(fake_uhid_v40)) == emitidos

    def test_analog_e_buttons_no_mesmo_tick_emitem_uma_vez_cada(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)

        pad.forward_analog(**{**_NEUTRO, "lx": 5})
        pad.forward_buttons(frozenset())

        assert len(_payloads(fake_uhid_v40)) == 1

    def test_botoes_diferentes_com_o_mesmo_bit_nao_reemitem(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)
        pad.forward_buttons(frozenset({"touchpad_left_press"}))

        pad.forward_buttons(frozenset({"touchpad_right_press"}))

        assert len(_payloads(fake_uhid_v40)) == 1

    def test_mudanca_volta_a_emitir(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)
        pad.forward_analog(**_NEUTRO)

        pad.forward_analog(**{**_NEUTRO, "ry": 3})

        assert len(_payloads(fake_uhid_v40)) == 2

    def test_pad_parado_nao_emite_nem_guarda_estado(self, fake_uhid_v40):
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40())

        pad.forward_analog(**_NEUTRO)
        pad.forward_buttons(frozenset({"cross"}))

        assert _payloads(fake_uhid_v40) == []

    def test_stop_zera_o_delta(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)
        pad.forward_analog(**{**_NEUTRO, "lx": 7})
        pad.stop()
        pad.start()
        fake_uhid_v40.writes.clear()

        pad.forward_analog(**{**_NEUTRO, "lx": 7})

        assert len(_payloads(fake_uhid_v40)) == 1


class TestForFlavor:
    def test_dualsense_devolve_o_vpad_uhid(self):
        pad = UhidDualSense.for_flavor("dualsense", player=2)

        assert pad is not None
        assert pad.player == 2

    def test_xbox_devolve_none_para_o_chamador_cair_no_uinput(self):
        assert UhidDualSense.for_flavor("xbox") is None

    @pytest.mark.parametrize("flavor", ["ps", "playstation", "ds", "DualSense", " ds "])
    def test_sinonimos_de_playstation_sao_aceitos(self, flavor):
        assert UhidDualSense.for_flavor(flavor) is not None

    @pytest.mark.parametrize("flavor", ["xbox360", "x360", "xinput", "XBOX"])
    def test_sinonimos_de_xbox_recusam(self, flavor):
        assert UhidDualSense.for_flavor(flavor) is None

    def test_sem_flavor_e_dualsense_e_nao_o_default_xbox_do_uinput(self):
        assert UhidDualSense.for_flavor() is not None
        assert UhidDualSense.for_flavor(None) is not None

    def test_repassa_sink_e_blueprint(self):
        sink = lambda w, s: None  # noqa: E731
        blueprint = _blueprint_v40()

        pad = UhidDualSense.for_flavor("dualsense", rumble_sink=sink, blueprint=blueprint)

        assert pad is not None
        assert pad.rumble_sink is sink
        assert pad.blueprint is blueprint

    def test_flavor_desconhecido_recusa(self):
        assert UhidDualSense.for_flavor("nintendo") is None


class TestWaitForBind:
    def test_bind_confirmado_devolve_true(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)
        fake_uhid_v40.reads.append(struct.pack("<I", UHID_START) + bytes(8))

        assert pad.wait_for_bind(timeout_s=1.0) is True
        assert pad.is_bound is True

    def test_sem_bind_devolve_false_no_timeout(self, fake_uhid_v40):
        relogio = iter([0.0, 0.0, 0.5, 1.5])
        pad = _pad_ligado(fake_uhid_v40, time_fn=lambda: next(relogio),
                          sleep_fn=lambda _s: None)

        assert pad.wait_for_bind(timeout_s=1.0) is False
        assert pad.is_bound is False

    def test_bind_que_chega_atrasado_e_esperado(self, fake_uhid_v40):
        tempo = [0.0]

        def _sleep(segundos):
            tempo[0] += segundos
            if tempo[0] >= 0.05:
                fake_uhid_v40.reads.append(struct.pack("<I", UHID_START) + bytes(8))

        pad = _pad_ligado(fake_uhid_v40, time_fn=lambda: tempo[0], sleep_fn=_sleep)

        assert pad.wait_for_bind(timeout_s=5.0) is True

    def test_pad_parado_nao_espera(self, fake_uhid_v40):
        pad = UhidDualSense(player=1, blueprint=_blueprint_v40())

        assert pad.wait_for_bind(timeout_s=99.0) is False

    def test_probe_que_recusa_depois_do_start_devolve_false(self, fake_uhid_v40):
        tempo = [0.0]

        def _sleep(segundos):
            tempo[0] += segundos
            if tempo[0] >= 0.02 and not fake_uhid_v40.reads:
                fake_uhid_v40.reads.append(struct.pack("<I", uhid_gamepad.UHID_STOP)
                                       + bytes(8))

        pad = _pad_ligado(fake_uhid_v40, time_fn=lambda: tempo[0], sleep_fn=_sleep)
        fake_uhid_v40.reads.append(struct.pack("<I", UHID_START) + bytes(8))

        assert pad.wait_for_bind(timeout_s=1.0) is False
        assert pad.is_bound is False

    def test_bind_estavel_sobrevive_ao_intervalo_de_graca(self, fake_uhid_v40):
        tempo = [0.0]

        def _sleep(segundos):
            tempo[0] += segundos

        pad = _pad_ligado(fake_uhid_v40, time_fn=lambda: tempo[0], sleep_fn=_sleep)
        fake_uhid_v40.reads.append(struct.pack("<I", UHID_START) + bytes(8))

        assert pad.wait_for_bind(timeout_s=1.0) is True
        assert tempo[0] >= uhid_gamepad._BIND_SETTLE_S

    def test_stop_derruba_o_bind(self, fake_uhid_v40):
        pad = _pad_ligado(fake_uhid_v40)
        fake_uhid_v40.reads.append(struct.pack("<I", UHID_START) + bytes(8))
        pad.wait_for_bind(timeout_s=1.0)

        pad.stop()

        assert pad.is_bound is False

    @pytest.mark.parametrize("combo", range(16))
    def test_dpad_concorda_com_o_backend_uinput_em_todo_combo(self, combo):
        from hefesto_dualsense4unix.integrations.uhid_gamepad import _HAT_BY_VECTOR
        from hefesto_dualsense4unix.integrations.uinput_gamepad import UinputGamepad

        nomes = ("dpad_up", "dpad_down", "dpad_left", "dpad_right")
        pressed = frozenset(n for i, n in enumerate(nomes) if combo & (1 << i))

        hat = uhid_gamepad._o_hat(pressed)

        assert hat == _HAT_BY_VECTOR[UinputGamepad._dpad_vector(pressed)]


MAC_P1_V41 = "aabbcc001100"


HIDRAW_P1 = "/dev/hidraw-de-ensaio-p1"


HIDRAW_P2 = "/dev/hidraw-de-ensaio-p2"


class _FakePad:
    flavor = "dualsense"

    def stop(self): ...


@pytest.fixture()
def chamadas(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    registro: list[dict[str, Any]] = []

    def _fake_factory(flavor: str | None, **kwargs):
        registro.append({"flavor": flavor, **kwargs})
        return _FakePad()

    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.virtual_pad.make_virtual_pad",
        _fake_factory,
    )
    return registro


class _FakeReaderV41:
    def __init__(self, device_path = None, target_uniq: str | None = None):
        self.device_path = device_path
        self.target_uniq = target_uniq
        self.grab_state = "off"

    def start(self):
        return True

    def set_grab(self, grab):
        self.grab_state = "held" if grab else "off"
        return True

    def stop(self): ...

    def snapshot(self):  # pragma: no cover
        raise NotImplementedError


class _StoreEspiao:
    def __init__(self):
        self.bumps: list[str] = []

    def bump(self, counter, delta = 1):
        self.bumps.append(counter)
        return len(self.bumps)


def _daemon_v41(*, hidraw: dict[str | None, str] | None = None):
    calls: list[str | None] = []

    def _hidraw_path(uniq: str | None = None) -> str | None:
        calls.append(uniq)
        return (hidraw or {}).get(uniq)

    controller = SimpleNamespace(
        _evdev=SimpleNamespace(_device_path=Path("/dev/input/event5")),
        primary_uniq=MAC_P1_V41,
        _desired=SimpleNamespace(player_leds=None),
        set_player_leds=lambda _bits: None,
        hidraw_path=_hidraw_path if hidraw is not None else None,
    )
    return SimpleNamespace(
        store=_StoreEspiao(),
        config=SimpleNamespace(
            coop_enabled=True,
            gamepad_flavor="dualsense",
            gamepad_emulation_enabled=False,
            rumble_active=None,
        ),
        _gamepad_device=None,
        _mouse_device=None,
        controller=controller,
        _coop_manager=None,
        hidraw_calls=calls,
    )


def _pedidos_do_hidraw(daemon, chamadas: list[dict[str, Any]]) -> list[tuple[str | None, int]]:
    pedidos: list[tuple[str | None, int]] = []
    original = daemon.controller.hidraw_path

    def _pede(uniq: str | None = None) -> str | None:
        pedidos.append((uniq, len(chamadas)))
        resposta: str | None = original(uniq)
        return resposta

    daemon.controller.hidraw_path = _pede
    return pedidos


def _esperar_um_pedido(pedidos: list[tuple[str | None, int]]):
    prazo = time.monotonic() + 5.0
    while not pedidos and time.monotonic() < prazo:
        time.sleep(0.01)


class TestControllerAllowsUhid:
    def test_backend_real_libera_o_uhid(self):
        assert controller_allows_uhid(_daemon_v41(hidraw={})) is True

    def test_backend_fake_veta_o_uhid(self):
        assert controller_allows_uhid(_daemon_v41()) is False

    def test_nao_depende_de_controle_conectado(self):
        daemon = _daemon_v41(hidraw={})

        assert controller_allows_uhid(daemon) is True
        assert daemon.hidraw_calls == []


class TestGamepadPrimario:
    def test_p1_recebe_player_1_e_o_uhid_liberado(self, chamadas, monkeypatch):
        monkeypatch.setattr(gamepad_mod, "_set_controller_grab", lambda *_a: None)
        daemon = _daemon_v41(hidraw={None: HIDRAW_P1})
        pedidos = _pedidos_do_hidraw(daemon, chamadas)

        try:
            assert start_gamepad_emulation(daemon, flavor="dualsense", origin="manual") is True
            _esperar_um_pedido(pedidos)
        finally:
            gamepad_mod.stop_motion_reader(daemon)
        assert len(chamadas) == 1
        chamada = chamadas[0]
        assert chamada["flavor"] == "dualsense"
        assert chamada["player"] == 1
        assert chamada["allow_uhid"] is True
        assert callable(chamada["rumble_sink"])
        for sink in (
            "trigger_sink", "lightbar_sink", "player_led_sink", "session_end_sink"
        ):
            assert callable(chamada[sink])
        assert pedidos
        assert {uniq for uniq, _ in pedidos} == {None}
        assert all(nascidos == 1 for _, nascidos in pedidos)

    def test_backend_fake_passa_o_veto_a_factory(self, chamadas, monkeypatch):
        monkeypatch.setattr(gamepad_mod, "_set_controller_grab", lambda *_a: None)
        daemon = _daemon_v41()

        assert start_gamepad_emulation(daemon, flavor="dualsense", origin="manual") is True
        assert chamadas[0]["allow_uhid"] is False

    def test_factory_sem_backend_falha_o_start(self, monkeypatch):
        monkeypatch.setattr(gamepad_mod, "_set_controller_grab", lambda *_a: None)
        monkeypatch.setattr(
            "hefesto_dualsense4unix.integrations.virtual_pad.make_virtual_pad",
            lambda *_a, **_k: None,
        )
        daemon = _daemon_v41(hidraw={None: HIDRAW_P1})

        assert start_gamepad_emulation(daemon, flavor="dualsense", origin="manual") is False
        assert daemon._gamepad_device is None
        assert daemon.config.gamepad_emulation_enabled is False


class TestCoopPorJogador:
    @pytest.fixture(autouse=True)
    def _sem_hardware(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(
            "hefesto_dualsense4unix.core.evdev_reader.EvdevReader", _FakeReaderV41
        )
        monkeypatch.setattr(
            "hefesto_dualsense4unix.core.evdev_reader.InputDirWatch.poll",
            lambda self: True,
        )
        monkeypatch.setattr(
            "hefesto_dualsense4unix.core.evdev_reader.discover_dualsense_evdevs",
            lambda: {MAC_P1_V41: Path("/dev/input/event5"),
                     MAC_P2: Path("/dev/input/event7")},
        )
        monkeypatch.setattr("hefesto_dualsense4unix.core.sysfs_leds.discover", lambda: {})

    def test_secundario_recebe_o_seu_player_e_o_uhid_liberado(self, chamadas):
        daemon = _daemon_v41(hidraw={None: HIDRAW_P1, MAC_P2: HIDRAW_P2})
        daemon._gamepad_device = _FakePad()
        pedidos = _pedidos_do_hidraw(daemon, chamadas)
        mgr = CoopManager(daemon)
        try:
            mgr.sync()
            _esperar_um_pedido(pedidos)
        finally:
            for jogador in mgr._players.values():
                if jogador.motion_reader is not None:
                    jogador.motion_reader.stop()

        assert len(chamadas) == 1
        assert chamadas[0]["player"] == 2
        assert chamadas[0]["allow_uhid"] is True
        assert pedidos
        assert {uniq for uniq, _ in pedidos} == {MAC_P2}
        assert all(nascidos == 1 for _, nascidos in pedidos)

    def test_jogador_sem_mac_tambem_ganha_uhid(self, chamadas, monkeypatch):
        monkeypatch.setattr(
            "hefesto_dualsense4unix.core.evdev_reader.discover_dualsense_evdevs",
            lambda: {MAC_P1_V41: Path("/dev/input/event5"),
                     "path:/dev/input/event7": Path("/dev/input/event7")},
        )
        daemon = _daemon_v41(hidraw={None: HIDRAW_P1})
        daemon._gamepad_device = _FakePad()
        CoopManager(daemon).sync()

        assert chamadas[0]["allow_uhid"] is True
        assert daemon.hidraw_calls == []

    def test_vpad_recusado_derruba_o_jogador_e_agenda_retry(self, monkeypatch):
        monkeypatch.setattr(
            "hefesto_dualsense4unix.integrations.virtual_pad.make_virtual_pad",
            lambda *_a, **_k: None,
        )
        daemon = _daemon_v41(hidraw={None: HIDRAW_P1, MAC_P2: HIDRAW_P2})
        daemon._gamepad_device = _FakePad()
        mgr = CoopManager(daemon)
        mgr.sync()

        assert mgr._players == {}
        assert mgr._retry_spawn is True


class _PadP1:
    def __init__(self, flavor = "dualsense", backend = "uinput"):
        self.flavor = flavor
        self.backend = backend
        self.parado = False

    def stop(self):
        self.parado = True


class _LoggerEspiao:
    def __init__(self):
        self.eventos: list[str] = []

    def info(self, evento, **_kw):
        self.eventos.append(evento)

    def warning(self, evento, **_kw):
        self.eventos.append(evento)

    def debug(self, evento, **_kw):
        self.eventos.append(evento)


class TestRebackendPorReselecao:
    @pytest.fixture(autouse=True)
    def _sem_hardware(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(gamepad_mod, "_set_controller_grab", lambda *_a: None)
        monkeypatch.setattr(uhid_gamepad, "uhid_available", lambda: True)

    def test_reselecionar_dualsense_promove_o_vpad_degradado(self, chamadas):
        daemon = _daemon_v41(hidraw={})
        pad = _PadP1()
        daemon._gamepad_device = pad

        assert start_gamepad_emulation(daemon, flavor="dualsense", origin="manual") is True

        assert pad.parado is True
        assert len(chamadas) == 1
        assert chamadas[0]["allow_uhid"] is True

    def test_apply_identico_com_uhid_saudavel_e_no_op(self, chamadas):
        daemon = _daemon_v41(hidraw={})
        pad = _PadP1(backend="uhid")
        daemon._gamepad_device = pad

        assert start_gamepad_emulation(daemon, flavor="dualsense", origin="manual") is True
        assert pad.parado is False
        assert chamadas == []

    def test_mascara_xbox_segue_no_op(self, chamadas):
        daemon = _daemon_v41(hidraw={})
        pad = _PadP1(flavor="xbox", backend="uinput")
        daemon._gamepad_device = pad

        assert start_gamepad_emulation(daemon, flavor="xbox", origin="manual") is True
        assert pad.parado is False
        assert chamadas == []

    def test_backend_fake_nao_recria_a_toa(self, chamadas):
        daemon = _daemon_v41()
        pad = _PadP1()
        daemon._gamepad_device = pad

        assert start_gamepad_emulation(daemon, flavor="dualsense", origin="manual") is True
        assert pad.parado is False
        assert chamadas == []

    def test_uhid_indisponivel_nao_derruba_o_uinput(self, chamadas, monkeypatch):
        monkeypatch.setattr(uhid_gamepad, "uhid_available", lambda: False)
        daemon = _daemon_v41(hidraw={})
        pad = _PadP1()
        daemon._gamepad_device = pad

        assert start_gamepad_emulation(daemon, flavor="dualsense", origin="manual") is True
        assert pad.parado is False
        assert chamadas == []

    def test_segunda_tentativa_no_cooldown_e_no_op_com_log(self, chamadas, monkeypatch):
        espiao = _LoggerEspiao()
        monkeypatch.setattr(gamepad_mod, "logger", espiao)
        daemon = _daemon_v41(hidraw={})
        daemon._gamepad_device = _PadP1()
        assert start_gamepad_emulation(daemon, flavor="dualsense", origin="manual") is True
        assert len(chamadas) == 1

        pad2 = _PadP1()
        daemon._gamepad_device = pad2
        assert start_gamepad_emulation(daemon, flavor="dualsense", origin="manual") is True

        assert pad2.parado is False
        assert len(chamadas) == 1
        assert "rebackend_suprimido_por_cooldown" in espiao.eventos

    def test_apply_automatico_nunca_promove_sob_falha_estavel(self, chamadas):
        daemon = _daemon_v41(hidraw={})
        pad = _PadP1()
        daemon._gamepad_device = pad

        for _ in range(5):
            daemon._last_rebackend_ts = float("-inf")
            assert (
                start_gamepad_emulation(daemon, flavor="dualsense", origin="profile")
                is True
            )

        assert pad.parado is False
        assert chamadas == []

    def test_acao_explicita_da_usuaria_tenta_uma_vez(self, chamadas):
        daemon = _daemon_v41(hidraw={})
        pad = _PadP1()
        daemon._gamepad_device = pad
        for _ in range(3):
            start_gamepad_emulation(daemon, flavor="dualsense", origin="profile")
        assert chamadas == []

        assert start_gamepad_emulation(daemon, flavor="dualsense", origin="manual") is True

        assert pad.parado is True
        assert len(chamadas) == 1


class TestFallbackNuncaSilencioso:
    @pytest.fixture(autouse=True)
    def _sem_grab(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(gamepad_mod, "_set_controller_grab", lambda *_a: None)

    def _factory_devolvendo(
        self, monkeypatch: pytest.MonkeyPatch, *, flavor, backend
    ):
        pad = SimpleNamespace(flavor=flavor, backend=backend, stop=lambda: None)
        monkeypatch.setattr(
            "hefesto_dualsense4unix.integrations.virtual_pad.make_virtual_pad",
            lambda *_a, **_k: pad,
        )
        return pad

    def test_dualsense_em_uinput_conta_no_store(self, monkeypatch):
        self._factory_devolvendo(monkeypatch, flavor="dualsense", backend="uinput")
        daemon = _daemon_v41(hidraw={})

        assert start_gamepad_emulation(daemon, flavor="dualsense", origin="manual") is True

        assert daemon.store.bumps == ["gamepad.uhid.fallback"]

    def test_uhid_saudavel_nao_conta(self, monkeypatch):
        self._factory_devolvendo(monkeypatch, flavor="dualsense", backend="uhid")
        daemon = _daemon_v41(hidraw={})

        assert start_gamepad_emulation(daemon, flavor="dualsense", origin="manual") is True
        assert daemon.store.bumps == []

    def test_mascara_xbox_nao_conta(self, monkeypatch):
        self._factory_devolvendo(monkeypatch, flavor="xbox", backend="uinput")
        daemon = _daemon_v41(hidraw={})

        assert start_gamepad_emulation(daemon, flavor="xbox", origin="manual") is True
        assert daemon.store.bumps == []

    def test_daemon_sem_store_nao_quebra(self, monkeypatch):
        self._factory_devolvendo(monkeypatch, flavor="dualsense", backend="uinput")
        daemon = _daemon_v41(hidraw={})
        daemon.store = None

        assert start_gamepad_emulation(daemon, flavor="dualsense", origin="manual") is True


class TestStartFalhoRematerializaLaunchEnv:
    def test_default_env_rancoso_perde_o_ignore_no_start_falho(self, monkeypatch, tmp_path):
        from hefesto_dualsense4unix.daemon import launch_env as launch_env_mod

        monkeypatch.setattr(
            launch_env_mod, "launch_env_dir", lambda ensure=False: tmp_path
        )
        rancoso = (
            "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6\n"
            "PROTON_ENABLE_HIDRAW=1\n"
        )
        (tmp_path / "default.env").write_text(rancoso, encoding="utf-8")
        monkeypatch.setattr(
            "hefesto_dualsense4unix.integrations.virtual_pad.make_virtual_pad",
            lambda *_a, **_k: None,
        )
        daemon = _daemon_v41(hidraw={})
        daemon.config.gamepad_emulation_enabled = True

        assert start_gamepad_emulation(daemon, flavor="dualsense", origin="manual") is False

        texto = (tmp_path / "default.env").read_text(encoding="utf-8")
        assert "SDL_GAMECONTROLLER_IGNORE_DEVICES" not in texto
        assert "__GL_SHADER_DISK_CACHE=1" in texto


PAD_DE_PAPEL = "D-1912-O-SERVICO-SIMULADO-EMULA-COM-PAD-DE-PAPEL"


def _o_pad_pedido(modo):
    pad = make_virtual_pad(modo, player=1)
    assert pad is not None
    no = pad._device
    pad.forward_buttons(frozenset({"cross"}))
    pad.stop()
    return no


def _o_mouse(classe):
    from hefesto_dualsense4unix.integrations import uinput_mouse

    return getattr(uinput_mouse, classe)().start()


def _o_teclado():
    from hefesto_dualsense4unix.integrations.uinput_keyboard import UinputKeyboardDevice

    return UinputKeyboardDevice().start()


def _o_modo_mouse():
    from hefesto_dualsense4unix.daemon.subsystems.mouse import TabelaNoJogo

    cfg = SimpleNamespace(mouse_speed=6, mouse_scroll_speed=1, poll_hz=60)
    return TabelaNoJogo({}, {}, ligada=True)._abrir(SimpleNamespace(config=cfg))


def _o_uhid():
    from hefesto_dualsense4unix.integrations.uhid_blueprint import canonical_blueprint

    pad = uhid_gamepad.UhidDualSense.for_flavor("dualsense", player=1, blueprint=canonical_blueprint())
    return pad._criar_o_device(0.0)


_CRIADORES_DE_NO: dict[str, Callable[[], Any]] = {
    "pad uinput": lambda: UinputGamepad.for_flavor("xbox").start(),
    "mouse": lambda: _o_mouse("UinputMouseDevice"),
    "cursor do toque": lambda: _o_mouse("CursorDoToque"),
    "teclado": _o_teclado,
    "o modo mouse que o jogo liga": _o_modo_mouse,
    "pad uhid": _o_uhid,
    "pad usb": lambda: uhid_gamepad._pedir_ao_broker("serial", b"", "aabbcc000001", (1, 2)),
    "o pad xbox que o jogo liga": lambda: _o_pad_pedido("xbox"),
    "o pad dualsense que o jogo liga": lambda: _o_pad_pedido("dualsense"),
}


def test_nenhum_teste_importa_o_python_uinput_que_o_ci_nao_instala():
    import ast

    def _guardados(arvore: ast.AST) -> set[int]:
        dentro: set[int] = set()
        for no in ast.walk(arvore):
            if isinstance(no, ast.Try) and any(
                isinstance(h.type, ast.Name) and h.type.id in ("ImportError", "ModuleNotFoundError")
                for h in no.handlers
            ):
                dentro.update(id(filho) for parte in no.body for filho in ast.walk(parte))
        return dentro

    raiz = Path(__file__).resolve().parents[1]
    achados = []
    for arquivo in sorted(raiz.rglob("*.py")):
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        guardados = _guardados(arvore)
        for no in ast.walk(arvore):
            nomes = (
                [a.name for a in no.names] if isinstance(no, ast.Import)
                else [no.module or ""] if isinstance(no, ast.ImportFrom) else []
            )
            if "uinput" in nomes and id(no) not in guardados:
                achados.append(f"{arquivo.relative_to(raiz)}:{no.lineno}")
    assert not achados


@pytest.mark.parametrize("simulado", ["1", "0"])
@pytest.mark.parametrize("criador", sorted(_CRIADORES_DE_NO))
def test_no_modo_simulado_nenhum_criador_abre_no_de_verdade(
    criador, simulado, monkeypatch, tmp_path,
):
    import evdev

    python_uinput = types.ModuleType("uinput")
    python_uinput.__getattr__ = lambda _nome: (0, 0)  # type: ignore[method-assign]
    monkeypatch.setitem(sys.modules, "uinput", python_uinput)

    from hefesto_dualsense4unix.integrations import hidraw_broker_client, uinput_keyboard, uinput_mouse
    from hefesto_dualsense4unix.integrations import uinput_gamepad as ug
    from hefesto_dualsense4unix.utils import xdg_paths

    abertos: list[str] = []

    class _No:
        fd = -1
        device = None

        def __init__(self, *_a, **kw):
            abertos.append(f"uinput {kw.get('name')}")

        def __getattr__(self, _nome) -> Callable[..., None]:
            return lambda *_a, **_k: None

    abrir = os.open

    def _abrir(caminho, *a, **kw):
        if str(caminho) in (uhid_gamepad.UHID_NODE, "/dev/uinput"):
            abertos.append(str(caminho))
            raise PermissionError(caminho)
        return abrir(caminho, *a, **kw)

    def _montar(_cliente, serial, *_a) -> tuple[None, dict[str, str]]:
        abertos.append(f"gadget {serial}")
        return None, {"error": "de mentira"}

    no_do_uhid = tmp_path / "uhid"
    no_do_uhid.write_bytes(b"")
    for modulo in (ug, uinput_mouse, uinput_keyboard, uhid_gamepad):
        monkeypatch.setattr(modulo, "fake_mode_enabled", xdg_paths.fake_mode_enabled)
    monkeypatch.setenv("HEFESTO_DUALSENSE4UNIX_FAKE", simulado)
    monkeypatch.setattr(uhid_gamepad, "UHID_NODE", str(no_do_uhid))
    monkeypatch.setattr(uhid_gamepad, "_O_KERNEL_ESPERA_S", 0.0)
    monkeypatch.setattr(evdev, "UInput", _No)
    monkeypatch.setattr(python_uinput, "Device", _No)
    monkeypatch.setattr(os, "open", _abrir)
    monkeypatch.setattr(hidraw_broker_client.HidrawBrokerClient, "montar_pad_usb", _montar)

    volta = _CRIADORES_DE_NO[criador]()

    if simulado == "1":
        assert abertos == [], f"{PAD_DE_PAPEL}: {criador} abriu {abertos}"
        assert uhid_gamepad.uhid_available() is False, PAD_DE_PAPEL
        if criador.startswith("o pad"):
            assert isinstance(volta, ug.NoDePapel), f"{PAD_DE_PAPEL}: o simulado segue emulando"
        elif criador in ("pad uinput", "mouse", "cursor do toque", "teclado",
                         "o modo mouse que o jogo liga"):
            assert volta is True, f"{PAD_DE_PAPEL}: o simulado segue emulando no papel"
    else:
        assert abertos


SO_COM_NOME = "D-2012-O-CONTROLE-SO-CHEGA-COM-NOME"
_P1_DO_NOME = "aabbcc0000f1"
_P2_DO_NOME = "aabbcc0000f2"


class _ControleQueGanhaONome:
    def __init__(self, passos: list[tuple[dict[str, str | None], str | None]], via):
        self.passos = passos
        self.vez = 0
        self.via = via

    def _agora(self) -> tuple[dict[str, str | None], str | None]:
        return self.passos[min(self.vez, len(self.passos) - 1)]

    def connect(self):
        self.vez += 1

    def is_connected(self):
        return bool(self._agora()[0])

    def alvos_conectados(self) -> dict[str, str | None]:
        return dict(self._agora()[0])

    def transportes_dos_alvos(self) -> dict[str, str]:
        return dict.fromkeys(self._agora()[0], self.via)

    @property
    def primary_uniq(self) -> str | None:
        return self._agora()[1]

    def get_transport(self):
        return self.via


def _a_volta_do_nome(
    controle: _ControleQueGanhaONome, monkeypatch: pytest.MonkeyPatch
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    from concurrent.futures import ThreadPoolExecutor

    async def _nada(*_a, **_k):
        return 0

    async def _um_passo(*_a, **_k):
        await asyncio.sleep(0.005)
        return False

    for nome in ("vigiar_escritor_cru", "carimbar_o_nascimento", "restore_last_profile",
                 "reaplicar_som_em_todos_os_alvos", "reapply_speaker_after_connect",
                 "reapply_mic_after_connect"):
        monkeypatch.setattr(conn, nome, _nada)
    for nome in ("armar_gatilho_da_cor", "armar_gatilho_da_cor_por_numeracao",
                 "_passar_os_cabos_sem_segurar_a_volta", "avisar_que_a_mesa_mudou",
                 "registrar_gatilho_da_lightbar", "registrar_a_chegada",
                 "nascer_o_microfone_ao_conectar", "anunciar_a_chegada"):
        monkeypatch.setattr(conn, nome, lambda *_a, **_k: 0)
    monkeypatch.setattr(conn, "_wait_online_or_hotplug", _um_passo)
    monkeypatch.setattr(conn, "RECONNECT_PROBE_INTERVAL_SEC", 0.005)
    monkeypatch.setattr(conn, "PASSO_ENQUANTO_UMA_ABERTURA_FALTA_SEC", 0.005)

    async def _ensaio() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        fios = ThreadPoolExecutor(2)
        parar = asyncio.Event()

        async def _bloqueante(funcao, *args):
            return await asyncio.get_running_loop().run_in_executor(fios, funcao, *args)

        daemon = SimpleNamespace(
            controller=controle, bus=EventBus(), store=None, _stop_event=parar,
            _is_stopping=parar.is_set, _run_blocking=_bloqueante, _arm_input_grace=lambda: None,
            is_native_mode=lambda: False, _tasks=[], _hidraw_broker_executor=fios,
        )
        chegadas = daemon.bus.subscribe(conn.EventTopic.CONTROLLER_CONNECTED)
        saidas = daemon.bus.subscribe(conn.EventTopic.CONTROLLER_DISCONNECTED)
        tarefa = asyncio.create_task(
            conn.reconnect_loop(daemon, input_watch=SimpleNamespace(poll=lambda: False))
        )
        fim = time.monotonic() + 5.0
        while controle.vez < len(controle.passos) + 2 and time.monotonic() < fim:
            await asyncio.sleep(0.005)
        parar.set()
        await asyncio.wait({tarefa}, timeout=2.0)
        fios.shutdown(wait=False)
        colhidas: list[list[dict[str, Any]]] = [[], []]
        for fila, colhida in zip((chegadas, saidas), colhidas, strict=True):
            while not fila.empty():
                colhida.append(fila.get_nowait())
        return colhidas[0], colhidas[1]

    with structlog.testing.capture_logs() as diario:
        chegaram, sairam = asyncio.run(_ensaio())
    falhas = [linha for linha in diario if linha["event"] == "volta_da_reconexao_falhou"]
    return chegaram, sairam, falhas


_SEM_NOME_E_DEPOIS_COM_NOME = {
    "o das 23h16:51, sozinho": (
        [({}, None), ({"/dev/hidraw7": None}, None), ({_P1_DO_NOME: _P1_DO_NOME}, _P1_DO_NOME)],
        [_P1_DO_NOME], [],
    ),
    "o P2 que chega com o P1 na mesa": (
        [({_P1_DO_NOME: _P1_DO_NOME}, _P1_DO_NOME),
         ({_P1_DO_NOME: _P1_DO_NOME, "/dev/hidraw9": None}, _P1_DO_NOME),
         ({_P1_DO_NOME: _P1_DO_NOME, _P2_DO_NOME: _P2_DO_NOME}, _P1_DO_NOME)],
        [_P2_DO_NOME], [],
    ),
    "o que sai antes de ganhar o nome": (
        [({}, None), ({"/dev/hidraw7": None}, None), ({}, None)],
        [], [],
    ),
    "o que o boot já viu sem nome": (
        [({"/dev/hidraw7": None}, None), ({_P1_DO_NOME: _P1_DO_NOME}, _P1_DO_NOME)],
        [_P1_DO_NOME], [],
    ),
    "o que chega com nome e sai": (
        [({}, None), ({_P1_DO_NOME: _P1_DO_NOME}, _P1_DO_NOME), ({}, None)],
        [_P1_DO_NOME], [_P1_DO_NOME],
    ),
}


@pytest.mark.parametrize("via", ["usb", "bt"])
@pytest.mark.parametrize("caso", list(_SEM_NOME_E_DEPOIS_COM_NOME))
def test_o_controle_so_chega_e_sai_com_nome(caso, via, monkeypatch):
    passos, quem_chega, quem_sai = _SEM_NOME_E_DEPOIS_COM_NOME[caso]
    controle = _ControleQueGanhaONome(passos, via)
    chegaram, sairam, falhas = _a_volta_do_nome(controle, monkeypatch)
    assert not falhas
    assert [c["uniq"] for c in chegaram] == quem_chega, f"{SO_COM_NOME} ({caso}, {via}): {chegaram}"
    assert all(c["transport"] == via for c in chegaram), f"{SO_COM_NOME}: {chegaram}"
    assert [s["uniq"] for s in sairam] == quem_sai, f"{SO_COM_NOME} ({caso}, {via}): {sairam}"


@pytest.mark.parametrize(("alvos", "primario", "esperado"), [
    ({"/dev/hidraw7": None}, None, []),
    ({_P1_DO_NOME: _P1_DO_NOME}, _P1_DO_NOME, [_P1_DO_NOME]),
    ({}, None, []),
    ({}, _P1_DO_NOME, [_P1_DO_NOME]),
])
def test_a_borda_do_boot_so_sai_com_nome(alvos, primario, esperado):
    controle = _ControleQueGanhaONome([(alvos, primario)], "usb")
    daemon = SimpleNamespace(controller=controle, bus=EventBus())
    fila = daemon.bus.subscribe(conn.EventTopic.CONTROLLER_CONNECTED)
    conn.publicar_a_borda_do_primario(daemon, {}, None)  # type: ignore[arg-type]
    publicados = [fila.get_nowait()["uniq"] for _ in range(fila.qsize())]
    assert publicados == esperado, f"{SO_COM_NOME}: {publicados}"


_TOPICOS_DA_BORDA = {"CONTROLLER_CONNECTED", "CONTROLLER_DISCONNECTED",
                     "controller.connected", "controller.disconnected"}


def _publicacoes_da_borda(arvore: ast.AST, dentro = "") -> Iterator[tuple[str, int]]:
    for filho in ast.iter_child_nodes(arvore):
        nome = filho.name if isinstance(filho, ast.FunctionDef | ast.AsyncFunctionDef) else dentro
        if (isinstance(filho, ast.Call) and isinstance(filho.func, ast.Attribute)
                and filho.func.attr == "publish" and filho.args):
            topico = filho.args[0]
            rotulo = (topico.attr if isinstance(topico, ast.Attribute)
                      else topico.value if isinstance(topico, ast.Constant) else None)
            if rotulo in _TOPICOS_DA_BORDA:
                yield dentro, filho.lineno
        yield from _publicacoes_da_borda(filho, nome)


def test_toda_borda_do_controle_passa_pelo_porteiro_do_endereco():
    raiz = Path(conn.__file__).resolve().parents[1]
    fora: list[str] = []
    for arquivo in sorted(raiz.rglob("*.py")):
        for funcao, linha in _publicacoes_da_borda(ast.parse(arquivo.read_text(encoding="utf-8"))):
            if (arquivo.resolve(), funcao) != (Path(conn.__file__).resolve(), "publicar_a_borda"):
                fora.append(f"{arquivo.relative_to(raiz)}:{linha} ({funcao or 'módulo'})")
    assert not fora, f"{SO_COM_NOME}: borda publicada sem passar por conn.publicar_a_borda: {fora}"


@pytest.mark.parametrize(("uniq", "sai"), [(None, False), ("", False), (_P1_DO_NOME, True)])
def test_o_porteiro_da_borda_cala_quem_nao_tem_endereco(uniq, sai):
    daemon = SimpleNamespace(bus=EventBus())
    for topico in (conn.EventTopic.CONTROLLER_CONNECTED, conn.EventTopic.CONTROLLER_DISCONNECTED):
        fila = daemon.bus.subscribe(topico)
        assert conn.publicar_a_borda(daemon, topico, {"uniq": uniq}) is sai  # type: ignore[arg-type]
        assert fila.qsize() == int(sai), f"{SO_COM_NOME}: {topico} com uniq={uniq!r}"


SEM_SERIE = "O-CONTROLE-SEM-NUMERO-DE-SERIE-TAMBEM-CHEGA-01"
_NO_SEM_SERIE = "/dev/hidraw7"
_OUTRO_NO_SEM_SERIE = "/dev/hidraw8"


class _ControleSemSerie(_ControleQueGanhaONome):
    _posto_vago_de = None
    _key_to_uniq = staticmethod(PyDualSenseController._key_to_uniq)

    @property
    def _primary_key(self) -> str | None:
        return next(iter(self._agora()[0]), None)

    def identidade_sem_endereco(self, chave: str | None = None) -> str | None:
        return PyDualSenseController.identidade_sem_endereco(self, chave)  # type: ignore[arg-type]


def _quem(bordas: list[dict[str, Any]]) -> list[str | None]:
    return [b["uniq"] or b.get("chave") for b in bordas]


_SEM_SERIE_PARA_SEMPRE = {
    "o sem série, sozinho": (
        [({}, None), ({_NO_SEM_SERIE: None}, None), ({}, None)],
        [_NO_SEM_SERIE], [_NO_SEM_SERIE],
    ),
    "o sem série que chega com o P1 na mesa": (
        [({_P1_DO_NOME: _P1_DO_NOME}, _P1_DO_NOME),
         ({_P1_DO_NOME: _P1_DO_NOME, _NO_SEM_SERIE: None}, _P1_DO_NOME),
         ({_P1_DO_NOME: _P1_DO_NOME}, _P1_DO_NOME)],
        [_NO_SEM_SERIE], [_NO_SEM_SERIE],
    ),
    "dois sem série, cada um com a sua": (
        [({}, None), ({_NO_SEM_SERIE: None}, None),
         ({_NO_SEM_SERIE: None, _OUTRO_NO_SEM_SERIE: None}, None),
         ({_OUTRO_NO_SEM_SERIE: None}, None), ({}, None)],
        [_NO_SEM_SERIE, _OUTRO_NO_SEM_SERIE], [_NO_SEM_SERIE, _OUTRO_NO_SEM_SERIE],
    ),
    "o sem série que o boot já viu": (
        [({_NO_SEM_SERIE: None}, None), ({}, None)],
        [], [_NO_SEM_SERIE],
    ),
    "o sem série fica e o P1 sai": (
        [({_NO_SEM_SERIE: None, _P1_DO_NOME: _P1_DO_NOME}, _P1_DO_NOME),
         ({_NO_SEM_SERIE: None}, None), ({}, None)],
        [], [_P1_DO_NOME, _NO_SEM_SERIE],
    ),
}


@pytest.mark.parametrize("via", ["usb", "bt"])
@pytest.mark.parametrize("caso", list(_SEM_SERIE_PARA_SEMPRE))
def test_o_controle_sem_numero_de_serie_chega_e_sai_com_a_mesma_identidade(caso, via, monkeypatch):
    passos, quem_chega, quem_sai = _SEM_SERIE_PARA_SEMPRE[caso]
    chegaram, sairam, falhas = _a_volta_do_nome(_ControleSemSerie(passos, via), monkeypatch)
    assert not falhas
    assert _quem(chegaram) == quem_chega, f"{SEM_SERIE} ({caso}, {via}): {chegaram}"
    assert all(c["transport"] == via for c in chegaram), f"{SEM_SERIE}: {chegaram}"
    assert _quem(sairam) == quem_sai, f"{SEM_SERIE} ({caso}, {via}): {sairam}"
    sem_endereco = [b for b in (*chegaram, *sairam) if b.get("chave")]
    assert all(b["uniq"] is None for b in sem_endereco), f"{SEM_SERIE}: a chave não é endereço"


def test_o_boot_anuncia_o_controle_sem_numero_de_serie():
    controle = _ControleSemSerie([({_NO_SEM_SERIE: None}, None)], "usb")
    daemon = SimpleNamespace(controller=controle, bus=EventBus())
    fila = daemon.bus.subscribe(conn.EventTopic.CONTROLLER_CONNECTED)
    conn.publicar_a_borda_do_primario(daemon, {}, None)  # type: ignore[arg-type]
    publicados = [fila.get_nowait() for _ in range(fila.qsize())]
    assert publicados == [{"transport": "usb", "uniq": None, "chave": _NO_SEM_SERIE}], SEM_SERIE


@pytest.mark.parametrize("via", ["usb", "bt"])
def test_o_modo_simulado_anuncia_a_chegada_e_a_saida(via):
    controle = FakeController(transport=via)  # type: ignore[arg-type]
    controle.connect()
    daemon = SimpleNamespace(controller=controle, bus=EventBus())
    chegadas = daemon.bus.subscribe(conn.EventTopic.CONTROLLER_CONNECTED)
    saidas = daemon.bus.subscribe(conn.EventTopic.CONTROLLER_DISCONNECTED)
    conn.publicar_a_borda_do_primario(daemon, {}, None)  # type: ignore[arg-type]
    conn.publicar_a_queda_de_cada_alvo(daemon, {}, None, "probe_offline")  # type: ignore[arg-type]
    assert conn.publicar_a_borda(  # type: ignore[arg-type]
        daemon, conn.EventTopic.CONTROLLER_DISCONNECTED, {"reason": "a leitura caiu", "uniq": None}
    ), f"{SEM_SERIE}: a queda da leitura do simulado ficou muda"
    chegou = [chegadas.get_nowait() for _ in range(chegadas.qsize())]
    saiu = [saidas.get_nowait() for _ in range(saidas.qsize())]
    assert [c["transport"] for c in chegou] == [via], f"{SEM_SERIE}: {chegou}"
    assert [s["reason"] for s in saiu] == ["probe_offline", "a leitura caiu"], f"{SEM_SERIE}: {saiu}"
    identidades = {b.get("chave") for b in (*chegou, *saiu)}
    assert len(identidades) == 1 and all(identidades), f"{SEM_SERIE}: {identidades}"
    assert all(b["uniq"] is None for b in (*chegou, *saiu)), f"{SEM_SERIE}: o simulado não tem endereço"


@pytest.mark.parametrize(("chave", "posto", "esperada"), [
    (_NO_SEM_SERIE, None, _NO_SEM_SERIE),
    (_P1_DO_NOME, None, None),
    ("aa:bb:cc:00:00:f1", None, None),
    (None, _NO_SEM_SERIE, _NO_SEM_SERIE),
    (None, _P1_DO_NOME, None),
    (None, None, None),
])
def test_o_backend_so_da_identidade_a_chave_sem_endereco(chave, posto, esperada):
    backend = SimpleNamespace(
        _primary_key=posto, _posto_vago_de=None, _key_to_uniq=PyDualSenseController._key_to_uniq
    )
    dita = PyDualSenseController.identidade_sem_endereco(backend, chave)  # type: ignore[arg-type]
    assert dita == esperada, f"{SEM_SERIE}: {chave!r} com o posto em {posto!r}"
    assert dita is None or bp.PyDualSenseController._key_to_uniq(dita) is None, (
        f"{SEM_SERIE}: a identidade {dita!r} passa por endereço"
    )


_ENDERECO_QUE_O_KERNEL_DA = "aa:bb:cc:00:00:f1"


@pytest.mark.parametrize(("driver", "no_sysfs", "chaves"), [
    ("playstation", _ENDERECO_QUE_O_KERNEL_DA, [_ENDERECO_QUE_O_KERNEL_DA]),
    ("playstation", "", []),
    ("hid-generic", "", ["/dev/hidraw3"]),
])
def test_a_chave_por_caminho_so_nasce_para_quem_o_kernel_ja_terminou(
    driver, no_sysfs, chaves, tmp_path, monkeypatch
):
    from hefesto_dualsense4unix.integrations import usb_pai

    aparelho = tmp_path / "hid"
    aparelho.mkdir()
    (aparelho / "uevent").write_text(f"HID_ID=0003:0000054C:00000CE6\nHID_UNIQ={no_sysfs}\n")
    (tmp_path / driver).mkdir()
    (aparelho / "driver").symlink_to(tmp_path / driver)
    (tmp_path / "hidraw3").mkdir()
    (tmp_path / "hidraw3" / "device").symlink_to(aparelho)
    monkeypatch.setattr(usb_pai, "RAIZ_HIDRAW", str(tmp_path))
    monkeypatch.setattr(bp, "RAIZ_CLASS_HIDRAW", str(tmp_path))
    monkeypatch.setattr(bp, "_is_virtual_hidraw", lambda _p: False)
    lido_antes = SimpleNamespace(product_id=0x0CE6, path=b"/dev/hidraw3", serial_number="")
    monkeypatch.setattr(bp, "_hidraws_da_sony", lambda: [lido_antes])
    achadas = [chave for chave, _no, _edge in PyDualSenseController._enumerate_device_keys()]
    assert achadas == chaves, f"{SEM_SERIE}: o endereço chegou entre as duas leituras ({driver})"
    assert [PyDualSenseController._key_to_uniq(c) is None for c in achadas] == [not no_sysfs] * len(
        achadas
    ), f"{SEM_SERIE}: {achadas}"


def _no_da_sony(raiz: Path, no, hid_id, uniq):
    aparelho = raiz / f"aparelho-{no}"
    aparelho.mkdir()
    (aparelho / "uevent").write_text(f"HID_ID={hid_id}\nHID_UNIQ={uniq}\n")
    (raiz / no).mkdir()
    (raiz / no / "device").symlink_to(aparelho)


def test_o_cabo_e_o_radio_sobem_pela_mesma_probe_e_o_cracha_e_o_mesmo(tmp_path, monkeypatch):
    monkeypatch.setattr(bp, "RAIZ_CLASS_HIDRAW", str(tmp_path))
    monkeypatch.setattr(bp, "_is_virtual_hidraw", lambda _p: False)
    ds, edge = "aa:bb:cc:00:00:f1", "aa:bb:cc:00:00:f2"
    _no_da_sony(tmp_path, "hidraw3", "0003:0000054C:00000CE6", ds)
    _no_da_sony(tmp_path, "hidraw5", "0005:0000054C:00000DF2", edge)

    achadas = PyDualSenseController._enumerate_device_keys()

    assert achadas == [(ds, b"/dev/hidraw3", False), (edge, b"/dev/hidraw5", True)], (
        f"plataforma.probe: o cabo e o rádio existem pelo mesmo código: {achadas}"
    )
    assert [PyDualSenseController._key_to_uniq(c) for c, _n, _e in achadas] == [
        "aabbcc0000f1", "aabbcc0000f2"
    ], "plataforma.probe: o endereço e o tipo saem nos dois transportes"

    shutil.rmtree(tmp_path / "hidraw3")
    _no_da_sony(tmp_path, "hidraw7", "0005:0000054C:00000CE6", ds)
    pelo_radio = PyDualSenseController._enumerate_device_keys()

    assert (ds, b"/dev/hidraw7", False) in pelo_radio, (
        "identidade.cracha_nos_dois_transportes: no rádio a chave é a do cabo"
    )


def test_o_porteiro_deixa_passar_quem_o_backend_diz_que_nao_tera_endereco():
    controle = _ControleSemSerie([({_NO_SEM_SERIE: None}, None)], "usb")
    daemon = SimpleNamespace(controller=controle, bus=EventBus())
    for topico in (conn.EventTopic.CONTROLLER_CONNECTED, conn.EventTopic.CONTROLLER_DISCONNECTED):
        fila = daemon.bus.subscribe(topico)
        assert conn.publicar_a_borda(daemon, topico, {"uniq": None}, _OUTRO_NO_SEM_SERIE)  # type: ignore[arg-type]
        assert conn.publicar_a_borda(daemon, topico, {"uniq": _P1_DO_NOME}, _P1_DO_NOME)  # type: ignore[arg-type]
        assert not conn.publicar_a_borda(daemon, topico, {"uniq": None}, _P1_DO_NOME)  # type: ignore[arg-type]
        saidas = [fila.get_nowait() for _ in range(fila.qsize())]
        assert saidas == [{"uniq": None, "chave": _OUTRO_NO_SEM_SERIE}, {"uniq": _P1_DO_NOME}], (
            f"{SEM_SERIE}: {topico} {saidas}"
        )




@pytest.fixture
def casa_do_jogo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    yield from _seguinte._hermetico.__wrapped__(tmp_path, monkeypatch)


def _a_mesa_do_jogo(
    monkeypatch: pytest.MonkeyPatch, transporte, secundarios, modo = "dualsense"
):
    mesa = _seguinte._Mesa(monkeypatch, transporte, secundarios)
    if modo == "xbox":
        for pad in _seguinte._Nascidos.todos:
            pad.backend = "uinput"
    return mesa


def _o_jogo_aberto(mesa):
    mesa.varredura = {"appid_de_jogo_vivo": _seguinte.JOGO_A}
    assert mesa.tique() == "game"


@pytest.mark.usefixtures("casa_do_jogo")
@pytest.mark.parametrize("secundarios", [1, 2, 3])
def test_a_foto_do_lancamento_nunca_conta_o_p1_que_renasce_como_ausente(monkeypatch, secundarios):
    mesa = _a_mesa_do_jogo(monkeypatch, "bt", secundarios)
    d = mesa.d
    monkeypatch.setattr(
        d.controller, "describe_controllers",
        lambda: [{"connected": True}] * (1 + secundarios), raising=False)
    d.config.coop_enabled = True
    fotos: list[tuple[int, int, bool]] = []

    def foto(_d):
        nativo, ligada, mascara, backends, fisicos = le._snapshot(d)
        env = le.compose_env(
            native_mode=nativo, emulation_enabled=ligada, flavor=mascara,
            backends=backends, fisicos=fisicos)
        fotos.append((len(backends), fisicos, "SDL_GAMECONTROLLER_IGNORE_DEVICES" in env))

    monkeypatch.setattr(le, "materialize_launch_env", foto)
    _o_jogo_aberto(mesa)
    velhos = list(_seguinte._Nascidos.todos)
    _o_handler_do_reconectar(mesa, {PEDIDO_DE_RECONECTAR: True})

    assert all(p.parado for p in velhos)
    assert fotos
    assert all(f == (1 + secundarios, 1 + secundarios, True) for f in fotos)


O_RECONECTAR_RECRIA_NA_ORDEM = "D-2012-O-RECONECTAR-COM-O-JOGO-ABERTO-RECRIA-OS-PADS-NA-ORDEM"


def _o_handler_do_reconectar(mesa, params: dict[str, Any]) -> dict[str, Any]:
    return asyncio.run(_Handlers(mesa.d)._handle_coop_sync(params))


@pytest.mark.usefixtures("casa_do_jogo")
@pytest.mark.parametrize("modo", ["dualsense", "xbox"])
@pytest.mark.parametrize("transporte", ["usb", "bt"])
@pytest.mark.parametrize("secundarios", [1, 2, 3])
def test_o_reconectar_com_o_jogo_aberto_recria_os_pads_na_ordem_sem_renumerar(
    monkeypatch, transporte, secundarios, modo
):
    mesa = _a_mesa_do_jogo(monkeypatch, transporte, secundarios, modo)
    ordem = [_seguinte.MAC_P1, *_seguinte.SECUNDARIOS[:secundarios]]
    numeros = mesa.mesa.numeros_de_jogador()
    _o_jogo_aberto(mesa)
    velhos = list(_seguinte._Nascidos.todos)

    with structlog.testing.capture_logs() as diario:
        resposta = _o_handler_do_reconectar(mesa, {PEDIDO_DE_RECONECTAR: True})

    novos = _seguinte._Nascidos.todos[len(velhos):]
    assert resposta["status"] == "ok"
    assert all(p.parado for p in velhos), O_RECONECTAR_RECRIA_NA_ORDEM
    assert [str(p.identity) for p in novos] == ordem, O_RECONECTAR_RECRIA_NA_ORDEM
    assert mesa.mesa.numeros_de_jogador() == numeros
    assert len(_seguinte._linhas(diario, "coop_pads_recriados_na_ordem")) == 1
    assert len(_seguinte._linhas(diario, "pad_recriado_com_o_jogo_aberto")) == 1


@pytest.mark.usefixtures("casa_do_jogo")
@pytest.mark.parametrize("com_o_jogo", [False, True], ids=["sem-jogo", "jogo-aberto"])
@pytest.mark.parametrize("pedido", [{}, {PEDIDO_DE_RECONECTAR: False}], ids=["salvar", "falso"])
def test_o_coop_sync_sem_o_pedido_nao_para_nenhum_pad(monkeypatch, pedido, com_o_jogo):
    mesa = _a_mesa_do_jogo(monkeypatch, "bt", 3)
    if com_o_jogo:
        _o_jogo_aberto(mesa)
    _o_handler_do_reconectar(mesa, pedido)
    assert [p for p in _seguinte._Nascidos.todos if p.parado] == [], O_RECONECTAR_RECRIA_NA_ORDEM
    assert len(_seguinte._Nascidos.todos) == 4


@pytest.mark.usefixtures("casa_do_jogo")
def test_o_reconectar_sem_jogo_segue_so_a_reconciliacao(monkeypatch):
    mesa = _a_mesa_do_jogo(monkeypatch, "usb", 3)
    _o_handler_do_reconectar(mesa, {PEDIDO_DE_RECONECTAR: True})
    assert [p for p in _seguinte._Nascidos.todos if p.parado] == [], O_RECONECTAR_RECRIA_NA_ORDEM


@pytest.mark.usefixtures("casa_do_jogo")
@pytest.mark.parametrize("gadget", [True, False], ids=["cabo-pelo-gadget", "uinput-ou-uhid"])
@pytest.mark.parametrize("transporte", ["usb", "bt"])
def test_na_fila_o_pad_seguinte_so_nasce_depois_de_o_anterior_enumerar(
    monkeypatch, transporte, gadget
):
    mesa = _a_mesa_do_jogo(monkeypatch, transporte, 3)
    ordem = [_seguinte.MAC_P1, *_seguinte.SECUNDARIOS[:3]]
    fabrica = vp.make_virtual_pad

    def _nasce_enumerando(flavor, **kw):
        pad = fabrica(flavor, **kw)
        pad.gadget_enumerando = gadget
        return pad

    monkeypatch.setattr(vp, "make_virtual_pad", _nasce_enumerando)
    _o_jogo_aberto(mesa)
    velhos = len(_seguinte._Nascidos.todos)
    fio = vp.FioDeNascimento()
    mesa.d._fio_de_nascimento = fio
    coop = mesa.mesa

    def _nascidos() -> list[Any]:
        return _seguinte._Nascidos.todos[velhos:]

    def _andar_ate(quantos):
        prazo = time.monotonic() + 5.0
        while len(_nascidos()) < quantos and time.monotonic() < prazo:
            coop._andar_a_fila()
            time.sleep(0.005)
        coop._andar_a_fila()

    try:
        coop.reconectar_com_o_jogo_aberto()
        for vez, chave in enumerate(ordem, start=1):
            _andar_ate(vez)
            assert [str(p.identity) for p in _nascidos()] == ordem[:vez], O_RECONECTAR_RECRIA_NA_ORDEM
            if gadget:
                for _ in range(20):
                    coop._andar_a_fila()
                    time.sleep(0.005)
                assert len(_nascidos()) == vez, (
                    f"{O_RECONECTAR_RECRIA_NA_ORDEM}: o pad seguinte nasceu antes de {chave} enumerar"
                )
                _nascidos()[-1].gadget_enumerando = False
        _andar_ate(len(ordem))
        assert [str(p.identity) for p in _nascidos()] == ordem, O_RECONECTAR_RECRIA_NA_ORDEM
        assert mesa.d._gamepad_device is _nascidos()[0]
        assert all(
            coop._players[chave].vpad is pad for chave, pad in zip(ordem[1:], _nascidos()[1:], strict=True)
        )
    finally:
        fio.parar()


def test_o_pad_largado_ao_nascer_desce_com_o_jogo_aberto(ensaio):
    ensaio.enumerado = ("hidraw9", INTERFACE_DO_GADGET)
    ensaio.jogo_aberto = True
    pad = ensaio.pad()
    assert pad.start()
    assert ensaio.esperar(lambda: pad.is_bound)
    vp.FioDeNascimento.parar_agora(pad)
    assert ensaio.clientes[0].desmontados == ["hefesto-pad-0"]
    assert ensaio.ug._GADGETS_ESTACIONADOS.quantos() == 0


@pytest.mark.parametrize("estacionar", [True, False], ids=["parada-comum", "reconectar"])
def test_o_reconectar_desce_o_gadget_para_o_jogo_rever_o_pad(ensaio, monkeypatch, estacionar):
    ensaio.enumerado = ("hidraw9", INTERFACE_DO_GADGET)
    ensaio.jogo_aberto = True
    pad = ensaio.pad()
    assert pad.start()
    assert ensaio.esperar(lambda: pad.is_bound)

    perguntas: list[int] = []
    monkeypatch.setattr(ensaio.ug, "JOGO_ABERTO", lambda: perguntas.append(1) or True)
    ensaio.ug.parar_fora_do_tique(pad, estacionar=estacionar)

    assert "_descer_com_o_jogo_aberto" not in pad.__dict__
    if estacionar:
        assert ensaio.esperar(lambda: ensaio.ug._GADGETS_ESTACIONADOS.quantos() == 1)
        assert ensaio.clientes[0].desmontados == []
    else:
        assert ensaio.esperar(lambda: ensaio.clientes[0].desmontados == ["hefesto-pad-0"]), (
            f"{O_RECONECTAR_RECRIA_NA_ORDEM}: o gadget ficou estacionado e o jogo não revê o pad")
        assert ensaio.ug._GADGETS_ESTACIONADOS.quantos() == 0 and perguntas == []
    de_volta = ensaio.pad()
    try:
        assert de_volta.start()
        assert len(ensaio.pedidos) == (1 if estacionar else 2), (
            f"{O_RECONECTAR_RECRIA_NA_ORDEM}: o pad que renasce retomou o gadget velho")
    finally:
        de_volta.stop()


@pytest.mark.usefixtures("casa_do_jogo")
@pytest.mark.parametrize("transporte", ["usb", "bt"])
@pytest.mark.parametrize("secundarios", [1, 2, 3])
def test_a_recriacao_na_ordem_para_cada_pad_sem_estacionar_o_gadget(
    monkeypatch, transporte, secundarios
):
    from hefesto_dualsense4unix.integrations import uhid_gamepad as ug

    mesa = _a_mesa_do_jogo(monkeypatch, transporte, secundarios)
    paradas: list[tuple[Any, bool]] = []
    real = ug.parar_fora_do_tique

    def _espia(pad, *, estacionar = True):
        paradas.append((pad, estacionar))
        real(pad, estacionar=estacionar)

    monkeypatch.setattr(ug, "parar_fora_do_tique", _espia)
    _o_jogo_aberto(mesa)
    velhos = list(_seguinte._Nascidos.todos)

    _o_handler_do_reconectar(mesa, {PEDIDO_DE_RECONECTAR: True})

    assert all(p.parado for p in velhos)
    assert sorted(id(p) for p, _e in paradas) == sorted(id(p) for p in velhos), (
        f"{O_RECONECTAR_RECRIA_NA_ORDEM}: pad parado fora da parada que desce o gadget")
    assert [e for _p, e in paradas] == [False] * len(velhos), (
        f"{O_RECONECTAR_RECRIA_NA_ORDEM}: pad estacionado, o jogo não o revê na ordem")


_NA_HORA = "D-2312-O-MODO-ESCOLHIDO-VALE-NA-HORA-COM-O-JOGO-ABERTO"
_OS_MODOS = ("dualsense", "xbox", "navegacao", "nativo")
_OS_PARES_DE_MODO = [(de, para) for de in _OS_MODOS for para in _OS_MODOS if de != para]
_OS_DE_PAD = ("dualsense", "xbox")
_CALIB_DO_JOGO = bytes([0x05]) + bytes(40)


class _JogoQueLe:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, transporte, secundarios):
        self.ordem = [_seguinte.MAC_P1, *_seguinte.SECUNDARIOS[:secundarios]]
        self.apertado: str | None = None
        self.quadros: list[tuple[Any, frozenset[str]]] = []
        jogo = self

        def _le(pad, botoes):
            assert not pad.parado, f"{_NA_HORA}: quadro em pad que já desceu"
            jogo.quadros.append((pad, frozenset(botoes)))

        def _quadro(leitor):
            mac = next((m for m in jogo.ordem if _seguinte.NOS[m] == str(leitor.device_path)), None)
            botoes = frozenset({"cross"}) if mac and mac == jogo.apertado else frozenset()
            return SimpleNamespace(
                lx=128, ly=128, rx=128, ry=128, raw_lx=128, raw_ly=128, raw_rx=128, raw_ry=128,
                l2_raw=0, r2_raw=0, buttons_pressed=botoes, apertos=None)

        class _Rato:
            def __getattr__(self, _nome):
                return lambda *_a, **_k: None

        def _ligar_o_rato(daemon):
            daemon._mouse_device = _Rato()
            daemon.config.mouse_emulation_enabled = True
            return True

        monkeypatch.setattr(_seguinte._Pad, "forward_buttons", _le)
        monkeypatch.setattr(_seguinte._Leitor, "snapshot", _quadro)
        monkeypatch.setattr(
            "hefesto_dualsense4unix.daemon.subsystems.mouse.start_mouse_emulation", _ligar_o_rato)
        monkeypatch.setattr(Daemon, "_ligar_o_teclado_do_perfil", lambda *_a, **_k: None)
        self.mesa = _a_mesa_do_jogo(monkeypatch, transporte, secundarios)
        self.d = self.mesa.d
        self.d.config.coop_enabled = True
        self.coop = coop_mod.get_coop_manager(self.d)
        coop_mod.calibration_cache(self.d).update(dict.fromkeys(self.ordem, _CALIB_DO_JOGO))
        transportes = {"usb": ("usb", "bt"), "bt": ("bt", "usb")}[transporte]
        monkeypatch.setattr(self.d.controller, "describe_controllers", lambda: [
            {"connected": True, "uniq": mac, "transport": transportes[i % 2]}
            for i, mac in enumerate(self.ordem)
        ], raising=False)
        self.d._input_ready_at = None

    def abrir(self, modo):
        if modo != "dualsense":
            self.escolher(modo)
        for _ in range(4):
            self.coop.sync()
        _o_jogo_aberto(self.mesa)

    def fechar(self):
        self.mesa.varredura = {}
        self.mesa.sessao_aberta = False
        self.mesa.relogio.agora += 600.0
        assert self.mesa.tique() != "game"

    def escolher(self, modo):
        from hefesto_dualsense4unix.app.actions.mode_transition import plan_mode_transition

        alvo = {"navegacao": "desktop", "nativo": "native"}.get(modo, "gamepad")
        ipc = _HandlersV22(self.d)
        rotas = {
            "native.mode.set": ipc._handle_native_mode_set,
            "gamepad.emulation.set": ipc._handle_gamepad_emulation_set,
            "desktop.arranjo.apply": ipc._handle_desktop_arranjo_apply,
        }
        for metodo, params in plan_mode_transition(
            alvo, caminho=modo if modo in _OS_DE_PAD else None
        ):
            asyncio.run(rotas[metodo](params))

    def pelo_controle(self, modo):
        hotkey._aplicar_ponte(self.d, {
            "navegacao": hotkey.PONTE_MOUSE_TECLADO, "nativo": hotkey.MODO_NATIVO}.get(modo, modo))

    def perfil(self, modo, origem):
        cfg = ProfileModeConfig(kind="desktop") if modo == "navegacao" else (
            ProfileModeConfig(kind="native") if modo == "nativo"
            else ProfileModeConfig(kind="gamepad", gamepad_flavor=modo, caminho=modo))
        perfil = Profile(
            name="outra_janela", match=MatchCriteria(window_class=["outra"]), priority=50, mode=cfg)
        self.d._emu_manual_ts = float("-inf")
        self.d.store.set_active_profile(perfil.name)
        return self.d.apply_profile_mode(cfg, profile=perfil, origin=origem)

    def de_pe(self) -> list[Any]:
        return [p for p in _seguinte._Nascidos.todos if not p.parado]

    def quem_responde(self, jogador) -> list[int]:
        self.apertado = jogador
        self.quadros.clear()
        botoes = frozenset({"cross"}) if jogador == _seguinte.MAC_P1 else frozenset()
        quadro = SimpleNamespace(
            raw_lx=128, raw_ly=128, raw_rx=128, raw_ry=128, l2_raw=0, r2_raw=0,
            buttons_pressed=botoes)
        gp.dispatch_gamepad(self.d, quadro, botoes)
        self.coop.forward_all()
        self.apertado = None
        apertaram = [pad for pad, vistos in self.quadros if "cross" in vistos]
        return [1 + self.de_pe().index(pad) for pad in apertaram]

    def pelo_fio(
        self, monkeypatch: pytest.MonkeyPatch, *, gadget,
        nao_sobe: Callable[[str, str], bool] = lambda _flavor, _mac: False,
    ):
        fabrica = vp.make_virtual_pad

        def _nasce(flavor, **kw):
            assert not [p for p in self.de_pe() if getattr(p, "gadget_enumerando", False)], (
                f"{_NA_HORA}: nasceu com o anterior enumerando")
            if nao_sobe(str(flavor), str(kw.get("identity"))):
                return None
            pad = fabrica(flavor, **kw)
            pad.gadget_enumerando = gadget
            return pad

        monkeypatch.setattr(vp, "make_virtual_pad", _nasce)
        self.d._fio_de_nascimento = vp.FioDeNascimento()
        self.coop._fio_do_laco = threading.get_ident()
        return self.d._fio_de_nascimento

    def todos_de_pe(self):
        return self.d._gamepad_device is not None and all(
            p.vpad is not None for p in self.coop._players.values())

    def andar_ate(self, pronto: Callable[[], bool]):
        prazo = time.monotonic() + 5.0
        while not pronto():
            assert time.monotonic() < prazo, _NA_HORA
            entregues = [self.d._gamepad_device, *(p.vpad for p in self.coop._players.values())]
            for pad in entregues:
                if pad is not None:
                    pad.gadget_enumerando = False
            self.coop.forward_all()
            gp.fechar_o_p1_que_nasceu(self.d)
            time.sleep(0.005)

    def cada_um_no_seu(self):
        return [self.quem_responde(mac) for mac in self.ordem] == [
            [n] for n in range(1, len(self.ordem) + 1)]


@pytest.fixture
def paradas_do_modo(monkeypatch: pytest.MonkeyPatch) -> list[tuple[Any, bool]]:
    from hefesto_dualsense4unix.integrations import uhid_gamepad as ug

    paradas: list[tuple[Any, bool]] = []
    real = ug.parar_fora_do_tique

    def _espia(pad, *, estacionar = True):
        paradas.append((pad, estacionar))
        real(pad, estacionar=estacionar)

    monkeypatch.setattr(ug, "parar_fora_do_tique", _espia)
    return paradas


@pytest.mark.usefixtures("casa_do_jogo")
@pytest.mark.parametrize("porta", ["tela", "controle", "perfil"])
@pytest.mark.parametrize("secundarios", [0, 1, 2, 3])
@pytest.mark.parametrize(("de", "para"), _OS_PARES_DE_MODO)
def test_o_modo_escolhido_com_o_jogo_aberto_vale_na_hora_e_cada_um_segue_no_seu(
    monkeypatch, paradas_do_modo, de, para, secundarios, porta
):
    jogo = _JogoQueLe(monkeypatch, "usb" if secundarios % 2 else "bt", secundarios)
    jogo.abrir(de)
    numeros = jogo.coop.numeros_de_jogador()
    if de in _OS_DE_PAD:
        assert jogo.cada_um_no_seu()
    velhos = jogo.de_pe()
    antes = len(_seguinte._Nascidos.todos)
    jogo.quadros.clear()
    paradas_do_modo.clear()

    if porta == "perfil":
        assert jogo.perfil(para, "manual") == "aplicado"
    else:
        (jogo.escolher if porta == "tela" else jogo.pelo_controle)(para)
    for _ in range(4):
        jogo.coop.sync()

    assert all(p.parado for p in velhos)
    assert [p for p, _e in paradas_do_modo] == velhos
    assert not any(e for _p, e in paradas_do_modo), (
        f"{_NA_HORA}: pad estacionado, o jogo segue lendo o de antes")
    assert [p for p, vistos in jogo.quadros if not vistos][:len(velhos)] == velhos, (
        f"{_NA_HORA}: pad desceu com botão preso")
    novos = _seguinte._Nascidos.todos[antes:]
    assert [str(p.identity) for p in novos] == (jogo.ordem if para in _OS_DE_PAD else [])
    assert jogo.d.is_native_mode() is (para == "nativo")
    assert (jogo.d._mouse_device is not None) is (para == "navegacao" and porta != "perfil")
    if para in _OS_DE_PAD:
        assert {p.flavor for p in novos} == {para}
        assert jogo.cada_um_no_seu()
        if de in _OS_DE_PAD:
            assert jogo.coop.numeros_de_jogador() == numeros
    else:
        assert jogo.de_pe() == []


@pytest.mark.usefixtures("casa_do_jogo")
@pytest.mark.parametrize("gadget", [True, False], ids=["cabo-pelo-gadget", "uinput-ou-uhid"])
def test_duas_escolhas_seguidas_a_ultima_vale_e_os_pads_nascem_um_por_vez(monkeypatch, gadget):
    jogo = _JogoQueLe(monkeypatch, "bt", 3)
    jogo.abrir("dualsense")
    fio = jogo.pelo_fio(monkeypatch, gadget=gadget)
    def _pedir(modo):
        assert jogo.d.set_gamepad_emulation_desfecho(
            True, modo, origin="manual", caminho=modo) == EMU_APLICADO

    try:
        _pedir("xbox")
        jogo.andar_ate(lambda: jogo.d._gamepad_device is not None
                       and jogo.coop._nascendo is not None and jogo.coop._nascendo[2].pronto)
        marca = len(_seguinte._Nascidos.todos)
        _pedir("dualsense")
        jogo.andar_ate(jogo.todos_de_pe)
        esperar_as_descidas(5.0)
        novos = _seguinte._Nascidos.todos[marca:]
        assert [str(p.identity) for p in novos] == jogo.ordem
        assert {p.flavor for p in jogo.de_pe()} == {"dualsense"}
        assert jogo.de_pe() == novos
        assert jogo.cada_um_no_seu()
    finally:
        fio.parar()


@pytest.mark.usefixtures("casa_do_jogo")
@pytest.mark.parametrize("gadget", [True, False], ids=["cabo-pelo-gadget", "uinput-ou-uhid"])
def test_o_modo_que_nao_sobe_pelo_fio_volta_com_um_pad_por_vez(monkeypatch, gadget):
    jogo = _JogoQueLe(monkeypatch, "bt", 3)
    jogo.abrir("dualsense")
    caiu: list[int] = []

    def _o_p3_nao_sobe(flavor, mac):
        if flavor == "xbox" and mac == jogo.ordem[2]:
            caiu.append(len(_seguinte._Nascidos.todos))
            return True
        return False

    fio = jogo.pelo_fio(monkeypatch, gadget=gadget, nao_sobe=_o_p3_nao_sobe)
    try:
        assert jogo.d.set_gamepad_emulation_desfecho(
            True, "xbox", origin="manual", caminho="xbox") == EMU_APLICADO
        jogo.andar_ate(lambda: bool(caiu) and jogo.todos_de_pe()
                       and jogo.d._gamepad_device.flavor == "dualsense")
        esperar_as_descidas(5.0)
        novos = _seguinte._Nascidos.todos[caiu[0]:]
        assert [str(p.identity) for p in novos] == jogo.ordem
        assert jogo.de_pe() == novos
        assert {p.flavor for p in novos} == {"dualsense"}
        assert jogo.cada_um_no_seu()
    finally:
        fio.parar()


@pytest.mark.usefixtures("casa_do_jogo")
def test_a_entrega_que_anda_a_fila_espera_o_pad_entregue_enumerar(monkeypatch):
    jogo = _JogoQueLe(monkeypatch, "usb", 2)
    jogo.abrir("dualsense")
    fio = jogo.pelo_fio(monkeypatch, gadget=True)
    pedidos: list[str] = []
    monkeypatch.setattr(fio, "pedir", lambda _flavor, **kw: pedidos.append(str(kw["identity"])))
    _p1, segundo, terceiro = jogo.ordem
    jogo.coop._players[terceiro].vpad = None
    entregue = SimpleNamespace(gadget_enumerando=True)
    jogo.coop._nascendo = (
        segundo, jogo.coop._players[segundo], SimpleNamespace(pronto=True, pad=entregue))
    jogo.coop._fila_do_nascimento = (terceiro,)
    monkeypatch.setattr(jogo.coop, "_entregar", lambda *_a: jogo.coop._andar_a_fila())
    jogo.coop._andar_a_fila()
    assert pedidos == [], f"{_NA_HORA}: pedido com o anterior ainda enumerando"
    entregue.gadget_enumerando = False
    jogo.coop._andar_a_fila()
    assert pedidos == [terceiro]


@pytest.mark.usefixtures("casa_do_jogo")
@pytest.mark.parametrize("de", _OS_MODOS)
@pytest.mark.parametrize("cai", [0, 2], ids=["cai-o-p1", "cai-o-p3"])
def test_o_modo_que_nao_sobe_volta_ao_de_antes_com_todos(monkeypatch, de, cai):
    jogo = _JogoQueLe(monkeypatch, "usb", 3)
    jogo.abrir(de)
    gravados: list[str] = []
    monkeypatch.setattr(
        jogo.d, "gravar_o_modo_escolhido", lambda kind, **_k: gravados.append(kind))
    alvo = "xbox" if de != "xbox" else "dualsense"
    fabrica = vp.make_virtual_pad
    caiu: list[bool] = []
    depois_da_queda: list[str] = []

    def _um_nao_sobe(flavor, **kw):
        mac = str(kw.get("identity"))
        if flavor == alvo and mac == jogo.ordem[cai]:
            caiu.append(True)
            return None
        if caiu:
            depois_da_queda.append(mac)
        return fabrica(flavor, **kw)

    monkeypatch.setattr(vp, "make_virtual_pad", _um_nao_sobe)
    jogo.escolher(alvo)
    for _ in range(4):
        jogo.coop.sync()

    assert depois_da_queda == (jogo.ordem if de in _OS_DE_PAD else [])
    assert jogo.d.is_native_mode() is (de == "nativo")
    assert (jogo.d._mouse_device is not None) is (de == "navegacao")
    if de in _OS_DE_PAD:
        assert [str(p.identity) for p in jogo.de_pe()] == jogo.ordem
        assert {p.flavor for p in jogo.de_pe()} == {de}
        assert jogo.cada_um_no_seu()
    else:
        assert jogo.de_pe() == []
    do_modo = {"nativo": "native", "navegacao": "desktop"}.get(de, "gamepad")
    assert (gravados[-1:] or [do_modo]) == [do_modo]
    assert jogo.d.config.gamepad_flavor == ("xbox" if de == "xbox" else "dualsense")


_DA_TROCA = "D-2412-A-VOLTA-DO-MODO-SO-CONTA-QUEM-ESTAVA-NA-TROCA"
_DE_FORA_NA_TROCA = "02fe00000031"


@pytest.mark.usefixtures("casa_do_jogo")
@pytest.mark.parametrize("transporte", ["usb", "bt"])
@pytest.mark.parametrize("quem", ["p2", "p1", "de-fora", "sem-mac"])
@pytest.mark.parametrize("estava", ["estava", "chegou-depois", "estava-e-o-prazo-venceu"])
@pytest.mark.parametrize(("de", "para"), [
    ("dualsense", "xbox"), ("xbox", "dualsense"), ("nativo", "xbox"), ("navegacao", "dualsense")])
def test_a_volta_do_modo_so_conta_quem_estava_na_troca(
    monkeypatch, de, para, estava, quem, transporte
):
    jogo = _JogoQueLe(monkeypatch, transporte, 1)
    d, coop, p2 = jogo.d, jogo.coop, _seguinte.SECUNDARIOS[1]
    chave = {"de-fora": _DE_FORA_NA_TROCA, "sem-mac": "path:/dev/input/event9"}.get(quem, p2)
    nos = {mac: Path(_seguinte.NOS[mac]) for mac in jogo.ordem}
    de_fora: dict[str, Any] = {}
    monkeypatch.setattr(coop_mod, "descobrir_os_nos", lambda: coop_mod.NosVistos(
        dict(nos), dict(de_fora)))
    monkeypatch.setattr(
        coop, "_pedir_o_esconderijo", lambda c, _h: coop._esconderijo.update({c: True}))
    falha: list[str] = []
    fabrica = vp.make_virtual_pad

    def _nasce(flavor, **kw):
        if str(kw.get("identity")) == chave and falha and flavor == para:
            falha.append(chave)
            return None
        return fabrica(flavor, **kw)

    monkeypatch.setattr(vp, "make_virtual_pad", _nasce)

    def _liga(no):
        if quem == "de-fora":
            de_fora[chave] = (no, None, None)
            return
        nos[chave] = Path(no)
        if quem != "sem-mac":
            jogo.ordem.append(chave)

    def _sai():
        nos.pop(chave, None)
        de_fora.pop(chave, None)
        if chave in jogo.ordem:
            jogo.ordem.remove(chave)

    def _sincroniza():
        for _ in range(3):
            coop.sync(force=True)

    if estava != "chegou-depois":
        _liga("/dev/input/event9")
    jogo.abrir(de)
    jogo.escolher(para)
    _sincroniza()
    assert {p.flavor for p in jogo.de_pe()} == {para}
    _sai()
    _sincroniza()
    if estava == "estava-e-o-prazo-venceu":
        d._volta_do_modo.ate = time.monotonic() - 1.0

    falha.append("a partir daqui")
    _liga("/dev/input/event9" if quem == "sem-mac" else "/dev/input/event40")
    if quem == "p1":
        monkeypatch.setattr(d.controller, "primary_uniq", chave, raising=False)
        coop._derrubar_para_renascer(coop_mod._CHAVE_DO_P1)
        coop._reerguer_o_p1()
    _sincroniza()

    modo = de if estava == "estava" else para
    assert len(falha) > 1, "premissa: o pad de quem chegou foi pedido e não nasceu"
    assert d.is_native_mode() is (modo == "nativo"), _DA_TROCA
    assert (d._mouse_device is not None) is (modo == "navegacao"), _DA_TROCA
    assert modo not in _OS_DE_PAD or d.config.gamepad_flavor == modo, _DA_TROCA
    if modo == para and quem == "p1":
        return
    assert {p.flavor for p in jogo.de_pe()} == ({modo} if modo in _OS_DE_PAD else set()), _DA_TROCA
    if modo == para:
        assert len(falha) > 2, f"{_DA_TROCA}: só ele é tentado de novo"
        falha.clear()
        _sincroniza()
        assert coop._players[chave].vpad.flavor == para


@pytest.mark.usefixtures("casa_do_jogo")
def test_a_segunda_troca_conta_quem_ligou_entre_as_duas(monkeypatch):
    jogo = _JogoQueLe(monkeypatch, "usb", 1)
    volta = gamepad_mod.VoltaDoModo("gamepad", lambda _g: None, time.monotonic() + 10.0)
    jogo.d._volta_do_modo = volta
    jogo.coop._nos_vistos = coop_mod.NosVistos({}, {})
    gamepad_mod.marcar_quem_estava_na_troca(jogo.d)
    assert volta.ligados == set(jogo.ordem)
    jogo.coop._nos_vistos = coop_mod.NosVistos(
        {"path:/dev/input/event9": Path("/dev/input/event9")},
        {_DE_FORA_NA_TROCA: ("/dev/input/event8", None, None)})
    gamepad_mod.marcar_quem_estava_na_troca(jogo.d)
    assert volta.ligados == {*jogo.ordem, _DE_FORA_NA_TROCA, "path:/dev/input/event9"}, _DA_TROCA


@pytest.mark.usefixtures("casa_do_jogo")
def test_a_troca_que_passa_do_prazo_grava_o_modo_que_ficou(monkeypatch):
    jogo = _JogoQueLe(monkeypatch, "usb", 3)
    jogo.abrir("dualsense")
    gravados: list[str] = []
    monkeypatch.setattr(
        jogo.d, "gravar_o_modo_escolhido", lambda _k, **kw: gravados.append(kw["caminho"]))
    fabrica = vp.make_virtual_pad

    def _o_ultimo_demora_e_nao_sobe(flavor, **kw):
        if kw.get("identity") == jogo.ordem[3]:
            jogo.d._volta_do_modo.ate = time.monotonic() - 1.0
            return None
        return fabrica(flavor, **kw)

    monkeypatch.setattr(vp, "make_virtual_pad", _o_ultimo_demora_e_nao_sobe)
    jogo.escolher("xbox")
    assert {p.flavor for p in jogo.de_pe()} == {"xbox"}
    assert gravados == ["xbox"], _DA_TROCA


_O_PAR_DO_PAD = "2026-12-24-O-AMBIENTE-DE-UMA-MASCARA-NAO-ESCONDE-O-PAD-DA-OUTRA-01"


@pytest.mark.parametrize("quantos", [1, 2, 3, 4])
@pytest.mark.parametrize("backend", ["uhid", "uinput"])
@pytest.mark.parametrize("mascara", ["dualsense", "xbox", "nintendo"])
def test_o_ambiente_de_uma_mascara_nao_esconde_o_pad_da_outra(mascara, backend, quantos):
    from hefesto_dualsense4unix.integrations import uinput_gamepad as ug

    env = le.compose_env(native_mode=False, emulation_enabled=True, flavor=mascara,
                         backends=[backend] * quantos, fisicos=quantos)
    escondidos = {
        tuple(int(n, 16) for n in par.split("/"))
        for lista in ("SDL_GAMECONTROLLER_IGNORE_DEVICES", "PROTON_DISABLE_HIDRAW")
        for par in env.get(lista, "").split(",") if par}
    dos_pads = {(f["vendor"], f["product"]) for f in ug.FLAVORS.values()} | {
        (VENDOR_SONY, uhid_gamepad.VPAD_PRODUCT)}
    assert len(dos_pads) == 3
    assert not escondidos & dos_pads, _O_PAR_DO_PAD
    assert escondidos == {(0x28DE, 0x11FF)}, _O_PAR_DO_PAD


def _o_que_o_jogo_nao_ve(daemon, mascara) -> tuple[set[str], str | None]:
    env = _env(mascara, le._pares_de_fora(daemon))
    return _ignore(env), env.get("PROTON_DISABLE_HIDRAW")


@pytest.mark.usefixtures("casa_do_jogo")
@pytest.mark.parametrize("recusa", [False, OSError("sem serviço")], ids=["recusou", "caiu"])
@pytest.mark.parametrize("transporte", ["usb", "bt"])
@pytest.mark.parametrize("mascara", _OS_DE_PAD)
def test_o_fisico_que_ninguem_escondeu_aparece_no_dedup(monkeypatch, mascara, transporte, recusa):
    from hefesto_dualsense4unix.integrations import hidraw_broker_client as cliente

    jogo = _JogoQueLe(monkeypatch, transporte, 3)
    atende, recusados = [True], "02"

    class _Servico(_Broker):
        def hide(self, node):
            if not atende[0] and node[-1] in recusados and isinstance(recusa, OSError):
                raise recusa
            return atende[0] or node[-1] not in recusados

    monkeypatch.setattr(cliente, "broker_client_for", lambda _d: servico)
    monkeypatch.setattr(gamepad_mod, "_set_controller_grab", gamepad_mod._broker_sync_grab)
    monkeypatch.setattr(cliente, "broker_call_nonblocking", lambda _d, pedido: pedido())
    monkeypatch.setattr(
        jogo.d.controller, "hidraw_path",
        lambda mac=None: f"/dev/hidraw{jogo.ordem.index(mac or jogo.ordem[0])}", raising=False)
    servico = _Servico()
    jogo.abrir(mascara)
    limpo = gamepad_mod.dedup_status(jogo.d)
    escondidos = _o_que_o_jogo_nao_ve(jogo.d, mascara)
    assert escondidos == ({"0x28de/0x11ff"}, None)
    atende[0] = False
    gamepad_mod.rehide_physical_hidraw(jogo.d)
    limpou, motivos = gamepad_mod.dedup_status(jogo.d)
    assert not limpou
    assert [m for m in motivos if m not in limpo[1]] == [
        "fisico_sem_esconderijo_p1", "fisico_sem_esconderijo_p3"], _O_PAR_DO_PAD
    assert _o_que_o_jogo_nao_ve(jogo.d, mascara) == (escondidos if mascara == "dualsense" else (
        {"0x28de/0x11ff", "0x054c/0x0ce6", "0x054c/0x0df2"}, "0x054C/0x0CE6,0x054C/0x0DF2"))
    jogo.coop._players[jogo.ordem[1]].vpad.flavor = "dualsense"
    assert _o_que_o_jogo_nao_ve(jogo.d, mascara) == escondidos
    jogo.coop._players[jogo.ordem[1]].vpad.flavor = mascara
    atende[0] = True
    gamepad_mod.rehide_physical_hidraw(jogo.d)
    assert gamepad_mod.dedup_status(jogo.d) == limpo
    assert _o_que_o_jogo_nao_ve(jogo.d, mascara) == escondidos

    atende[0] = False
    jogo.escolher("xbox" if mascara == "dualsense" else "dualsense")
    for _ in range(4):
        jogo.coop.sync()
    assert {"fisico_sem_esconderijo_p1", "fisico_sem_esconderijo_p3"} <= set(
        gamepad_mod.dedup_status(jogo.d)[1]), _O_PAR_DO_PAD


@pytest.mark.parametrize(("motivo", "diz"), [
    (None, "cada jogador chega ao jogo uma vez só"),
    ("vpad_ausente,fisico_sem_esconderijo_p2", "hefesto-hidraw-broker.service"),
])
def test_o_doctor_diz_o_fisico_que_ficou_sem_esconderijo(lar, motivo, diz):
    _servir(_socket(lar), {"gamepad_emulation": {
        "enabled": True, "dedup_ok": motivo is None, "dedup_motivo": motivo}})
    saida = _doctor(lar, "check_dedup_ipc")
    assert diz in saida and (motivo or "[ OK ]") in saida, _O_PAR_DO_PAD
    assert "Edge" not in saida


def test_o_retrato_de_quem_prende_a_entrada_nao_le_o_disco(monkeypatch):
    import linecache

    preso, solta = threading.Event(), threading.Event()
    espaco: dict[str, Any] = {"preso": preso, "solta": solta}
    exec(compile(
        "def parado():\n    preso.set()\n    solta.wait(20)\n\n\n"
        "def desce(n):\n    return desce(n - 1) if n else parado()\n",
        "/lar/hefesto_dualsense4unix/fundo.py", "exec"), espaco)
    exec(compile("def de_fora(chama):\n    chama(4)\n", "/lar/outro/fora.py", "exec"), espaco)
    fio = threading.Thread(target=espaco["de_fora"], args=(espaco["desce"],), daemon=True)
    fio.start()
    assert preso.wait(10)
    lidos: list[Any] = []
    monkeypatch.setattr(linecache, "cache", {})
    monkeypatch.setattr(linecache, "checkcache", lambda *a: lidos.append(a))
    monkeypatch.setattr(linecache, "getline", lambda *a, **_k: lidos.append(a) or "")
    monkeypatch.setattr(linecache, "updatecache", lambda *a, **_k: lidos.append(a) or [])
    try:
        assert gamepad_mod.pilha_do_produto(fio.ident) == (
            "parado@fundo.py:3 < desce@fundo.py:7 < desce@fundo.py:7 < desce@fundo.py:7")
        assert gamepad_mod.pilha_do_produto(fio.ident, 9).count("desce@fundo.py:7") == 5
    finally:
        solta.set()
        fio.join(10)
    assert lidos == [], "2026-12-24-O-RETRATO-DE-QUEM-PRENDE-A-ENTRADA-NAO-LE-O-DISCO-01"
    assert gamepad_mod.pilha_do_produto(-1) is None


@pytest.mark.usefixtures("casa_do_jogo")
@pytest.mark.parametrize("secundarios", [0, 1, 2, 3])
@pytest.mark.parametrize(
    ("de", "para"), [(a, b) for a, b in _OS_PARES_DE_MODO if a in _OS_DE_PAD])
def test_a_troca_automatica_espera_o_jogo_fechar_e_depois_vale(monkeypatch, de, para, secundarios):
    jogo = _JogoQueLe(monkeypatch, "bt" if secundarios % 2 else "usb", secundarios)
    jogo.abrir(de)
    velhos = jogo.de_pe()

    assert jogo.perfil(para, "autoswitch") == lifecycle.ADIADO_JOGO_ABERTO
    for _ in range(3):
        jogo.d._drenar_modo_pendente()
        jogo.coop.sync()
    assert jogo.de_pe() == velhos, f"{_NA_HORA}: a troca automática derrubou os pads"
    assert jogo.cada_um_no_seu()
    if para in _OS_DE_PAD:
        return
    jogo.fechar()
    jogo.d._drenar_modo_pendente()
    jogo.coop.sync()
    assert jogo.de_pe() == [], f"{_NA_HORA}: o perfil não valeu com o jogo fechado"
    assert jogo.d.is_native_mode() is (para == "nativo")
    assert (jogo.d._mouse_device is not None) is (para == "navegacao")


@pytest.mark.usefixtures("casa_do_jogo")
def test_o_mouse_do_perfil_e_o_modo_do_jogo_padrao_esperam_o_jogo_fechar(monkeypatch):
    jogo = _JogoQueLe(monkeypatch, "usb", 2)
    jogo.abrir("dualsense")
    velhos = jogo.de_pe()
    jogo.d._emu_manual_ts = float("-inf")
    assert jogo.d.apply_profile_mouse(True, None, None, origin="autoswitch") == (
        lifecycle.ADIADO_JOGO_ABERTO)
    jogo.d._modo_jogo_padrao = lifecycle.ModoJogoPadrao(
        ligou_gamepad=True, dono_anterior=None, wm_class="outra")
    assert jogo.d.reverter_modo_jogo_padrao(wm_class="outra") == lifecycle.ADIADO_JOGO_ABERTO
    assert jogo.de_pe() == velhos
    jogo.fechar()
    assert jogo.d.reverter_modo_jogo_padrao(wm_class="outra") == "aplicado"
    jogo.coop.sync()
    assert jogo.de_pe() == []


@pytest.mark.usefixtures("casa_do_jogo")
def test_o_perfil_escolhido_a_mao_passa_na_frente_da_mascara_que_esperava(monkeypatch):
    jogo = _JogoQueLe(monkeypatch, "bt", 1)
    jogo.abrir("dualsense")
    assert jogo.perfil("xbox", "autoswitch") == lifecycle.ADIADO_JOGO_ABERTO
    assert jogo.perfil("xbox", "manual") == "aplicado"
    assert {p.flavor for p in jogo.de_pe()} == {"xbox"}
    assert jogo.d._mascara_adiada_por_jogo is None


@pytest.mark.parametrize("qual", ["xbox", "dualsense", "nintendo", "mouse", "teclado", "toque"])
def test_o_uinput_sem_acl_antes_do_login_espera_e_nasce_quando_a_acl_chega(
    monkeypatch, tmp_path, qual, _lar_v27
):
    import evdev

    from hefesto_dualsense4unix.daemon.subsystems import mouse as mouse_sub
    from hefesto_dualsense4unix.integrations import a_acl_do_login, uinput_keyboard, uinput_mouse
    from hefesto_dualsense4unix.integrations import uinput_gamepad as ug

    no = tmp_path / "uinput"
    no.write_bytes(b"")
    no.chmod(0o400)
    estado = ["lingering"]
    criados = []

    def _uinput(*_a, name, **_k):
        if not os.access(no, os.W_OK):
            raise evdev.UInputError(f'"{no}" cannot be opened for writing')
        criados.append(name)
        return SimpleNamespace(fd=-1, close=lambda: None, destroy=lambda: None,
                               emit=lambda *_a, **_k: None, syn=lambda: None)

    python_uinput = types.ModuleType("uinput")
    python_uinput.__getattr__ = lambda nome: nome
    python_uinput.Device = _uinput
    monkeypatch.setitem(sys.modules, "uinput", python_uinput)
    for modulo in (ug, uinput_mouse, uinput_keyboard):
        monkeypatch.setattr(modulo, "fake_mode_enabled", lambda: False)
    monkeypatch.setattr(ug, "NO_DO_UINPUT", str(no))
    monkeypatch.setattr(evdev, "UInput", _uinput)
    monkeypatch.setattr(a_acl_do_login, "_estado_da_conta", lambda _uid: estado[0])
    falhas, nasceu, no_virtual = {
        "mouse": (["uinput_mouse_create_failed"], "uinput_mouse_created",
                  uinput_mouse.UinputMouseDevice()),
        "teclado": (["uinput_keyboard_create_failed"], "keyboard_emulator_opened",
                    uinput_keyboard.UinputKeyboardDevice()),
        "toque": (["cursor_do_toque_create_failed"], "cursor_do_toque_criado",
                  uinput_mouse.CursorDoToque()),
    }.get(qual) or (["uinput_device_create_failed"] * 2, "uinput_device_created",
                    ug.UinputGamepad.for_flavor(qual))

    with structlog.testing.capture_logs() as diario:
        assert no_virtual.start() is False
        estado[0] = "active"
        assert no_virtual.start() is False
        no.chmod(0o600)
        assert no_virtual.start() is True
    eventos = [linha["event"] for linha in diario]

    assert eventos[:1 + len(falhas)] == ["uinput_espera_o_login", *falhas]
    assert diario[0]["estado"] == "lingering" and diario[0]["no"] == str(no)
    assert eventos[-1] == nasceu and criados == [no_virtual.name]
    no_virtual.stop()

    no.chmod(0o400)
    estado[0] = "lingering"
    _dublar_a_borda(monkeypatch, [])
    monkeypatch.setattr(vp, "make_virtual_pad", lambda *_a, **_k: no_virtual.start() or None)
    monkeypatch.setattr(coop_mod, "numero_do_nome_do_primario", lambda d, fallback=1: 1)
    with structlog.testing.capture_logs() as subida:
        if qual == "toque":
            mouse_sub.o_cursor_do_toque(SimpleNamespace(), "_cursor_do_toque")
        elif falhas[0] == "uinput_device_create_failed":
            gp.start_gamepad_emulation_desfecho(_Daemon(), "xbox", origin="profile", caminho="xbox")
        else:
            no_virtual.start()
    assert [e["event"] for e in subida].count("uinput_espera_o_login") == 1


MACS_V42 = tuple(f"aabbcc0000{n:02x}" for n in range(1, 5))


EM_TODA_MESA_V42 = pytest.mark.parametrize(
    ("jogador", "mascara"), list(itertools.product(range(4), MASCARAS))
)


class _PortaQueFalha:
    def __init__(self, monkeypatch, tmp_path, mascara):
        from hefesto_dualsense4unix.daemon import battery_journal
        from hefesto_dualsense4unix.integrations import bluez_dbus, diario_do_usb, exame_da_mesa

        self.pasta, self.pedidos, self.iniciadas, self.recusa = tmp_path, [], [], False
        self.carimbos, ler = [], diario_do_usb.carimbo_do_kernel
        monkeypatch.setattr(
            diario_do_usb, "carimbo_do_kernel", lambda q: self.carimbos.append(q) or ler(q)
        )
        self.log = tmp_path / "kernel.log"
        self.log.touch()
        (tmp_path / "hid").mkdir()
        (tmp_path / "usb" / "2-1").mkdir(parents=True)
        self.mesa = [
            {"connected": True, "uniq": mac, "transport": "bt", "battery_state": None}
            for mac in MACS_V42
        ]
        for mac in MACS_V42:
            self.carga(mac, "Discharging")
        monkeypatch.setattr(battery_journal, "RAIZ_POWER_SUPPLY", tmp_path)
        monkeypatch.setattr(exame_da_mesa, "RAIZ_USB", tmp_path / "usb")
        monkeypatch.setattr(exame_da_mesa, "log_do_kernel_watch", lambda: self.log)
        monkeypatch.setattr(bluez_dbus, "dono", lambda: self)
        monkeypatch.setattr(o_cabo_em_espera, "RAIZ_DO_BARRAMENTO_HID", str(tmp_path / "hid"))
        monkeypatch.setattr(o_cabo_em_espera, "impedimentos_da_troca", lambda: [])
        for nome in ("TETO_DA_VOLTA_PELO_EVENTO_SEC", "RECONNECT_ONLINE_CHECK_INTERVAL_SEC"):
            monkeypatch.setattr(conn, nome, 0.01)
        self.daemon = SimpleNamespace(
            controller=SimpleNamespace(
                describe_controllers=lambda: self.mesa,
                iniciar_troca_de_transporte=lambda par, motivo: self.iniciadas.append(par) or True,
            ),
            is_native_mode=lambda: False, _is_stopping=lambda: False,
            _gamepad_device=SimpleNamespace(flavor=mascara),
        )

    def aparelhos(self):
        return [
            SimpleNamespace(
                endereco=o_cabo_em_espera.mac_com_dois_pontos(mac), conectado=True, caminho=mac
            )
            for mac in MACS_V42
        ]

    def __getattr__(self, verbo):
        def _pedir(caminho, quem=""):
            self.pedidos.append((verbo, caminho))
            return SimpleNamespace(feita=not self.recusa, mensagem="", erro="")

        return _pedir

    def carga(self, mac, status, *, pelo_aparelho=None):
        no = self.pasta / f"ps-controller-battery-{o_cabo_em_espera.mac_com_dois_pontos(mac)}"
        no.mkdir(exist_ok=True)
        (no / "status").write_text(status, encoding="utf-8")
        if pelo_aparelho is not None:
            self.mesa[MACS_V42.index(mac)]["battery_state"] = pelo_aparelho

    def falha(self, porta="1-4", ha_s=0.0, dois_pontos=True):
        quando = dt.datetime.now().astimezone() - dt.timedelta(seconds=ha_s)
        carimbo = quando.isoformat(timespec="seconds")
        carimbo = carimbo if dois_pontos else carimbo[:-3] + carimbo[-2:]
        with self.log.open("a", encoding="utf-8") as log:
            log.write(
                f"{carimbo} [USB-71] usb {porta}: device descriptor "
                f"read/64, error -71 · lugar pci-0000:01:00.0-usb-0:4\n"
            )

    def volta(self):
        async def _ensaio():
            await conn._wait_online_or_hotplug(
                self.daemon, conn.InputDirWatch(root=str(self.pasta / "hid"))
            )
            await asyncio.gather(*getattr(self.daemon, "_trocas_em_fundo", ()))

        asyncio.run(_ensaio())
        return self.pedidos


@pytest.mark.parametrize(
    ("discharging", "charging"), [("Discharging", "Charging"), ("descarregando", "carregando")]
)
@EM_TODA_MESA_V42
def test_o_cabo_que_carrega_e_nao_sobe_solta_o_radio_uma_vez(
    monkeypatch, tmp_path, jogador, mascara, discharging, charging
):
    cena, mac = _PortaQueFalha(monkeypatch, tmp_path, mascara), MACS_V42[jogador]
    pelo_aparelho = charging == "carregando"
    cena.carga(mac, "Discharging", pelo_aparelho=discharging if pelo_aparelho else None)
    assert cena.volta() == []
    cena.carga(
        mac, "Charging" if not pelo_aparelho else "Discharging",
        pelo_aparelho=charging if pelo_aparelho else None,
    )
    cena.falha(dois_pontos=pelo_aparelho)
    with structlog.testing.capture_logs() as diario:
        assert cena.volta() == [("desconectar", mac)]
    assert (":" in cena.carimbos[-1][-5:]) == pelo_aparelho
    ditos = [
        (linha["uniq"], linha["porta"])
        for linha in diario
        if linha["event"] == "o_cabo_nao_subiu_solta_o_radio"
    ]
    assert ditos == [(o_cabo_em_espera.mascarar(mac), "1-4")]
    assert cena.iniciadas == [mac]


@EM_TODA_MESA_V42
def test_o_cabo_so_de_energia_deixa_o_controle_no_radio(monkeypatch, tmp_path, jogador, mascara):
    cena, mac = _PortaQueFalha(monkeypatch, tmp_path, mascara), MACS_V42[jogador]
    cena.volta()
    cena.carga(mac, "Charging")
    assert cena.volta() == []
    cena.falha("2-1")
    assert cena.volta() == []
    cena.falha()
    assert cena.volta() == [("desconectar", mac)]


@EM_TODA_MESA_V42
def test_a_falha_de_enumeracao_sem_carga_nao_solta_ninguem(
    monkeypatch, tmp_path, jogador, mascara
):
    cena, mac = _PortaQueFalha(monkeypatch, tmp_path, mascara), MACS_V42[jogador]
    cena.falha()
    cena.falha(ha_s=1.5 * o_cabo_em_espera.JANELA_DO_PAR_PELA_CARGA_S)
    assert cena.volta() == []
    cena.log.write_text("", encoding="utf-8")
    cena.falha(ha_s=1.5 * o_cabo_em_espera.JANELA_DO_PAR_PELA_CARGA_S)
    cena.carga(mac, "Full")
    assert cena.volta() == []
    cena.falha()
    assert cena.volta() == [("desconectar", mac)]


@EM_TODA_MESA_V42
def test_de_dois_no_radio_so_quem_passou_a_carregar_e_solto(
    monkeypatch, tmp_path, jogador, mascara
):
    cena, mac = _PortaQueFalha(monkeypatch, tmp_path, mascara), MACS_V42[jogador]
    cena.carga(MACS_V42[jogador - 1], "Charging")
    cena.volta()
    cena.carga(mac, "Charging")
    cena.falha()
    assert cena.volta() == [("desconectar", mac)]


@EM_TODA_MESA_V42
def test_a_segunda_falha_no_mesmo_plugue_nao_solta_de_novo(
    monkeypatch, tmp_path, jogador, mascara
):
    cena, mac = _PortaQueFalha(monkeypatch, tmp_path, mascara), MACS_V42[jogador]
    outro, uma_vez = MACS_V42[jogador - 1], [("desconectar", MACS_V42[jogador])]
    cena.volta()
    cena.carga(mac, "Charging")
    cena.falha()
    assert cena.volta() == uma_vez
    for status in ("Charging", "Discharging", "Charging"):
        cena.carga(mac, status)
        cena.falha()
        assert cena.volta() == uma_vez
    cena.recusa = True
    cena.carga(outro, "Charging")
    assert cena.volta() == [*uma_vez, ("desconectar", outro)]
    cena.falha()
    assert cena.volta() == [*uma_vez, ("desconectar", outro)]


@EM_TODA_MESA_V42
def test_dois_que_passam_a_carregar_com_uma_porta_so_falhando_ficam_no_radio(
    monkeypatch, tmp_path, jogador, mascara
):
    cena, mac = _PortaQueFalha(monkeypatch, tmp_path, mascara), MACS_V42[jogador]
    outro = MACS_V42[jogador - 1]
    cena.volta()
    cena.carga(mac, "Charging")
    cena.carga(outro, "Charging")
    cena.falha()
    assert cena.volta() == []
    cena.falha("1-6")
    assert sorted(cena.volta()) == sorted([("desconectar", mac), ("desconectar", outro)])


@pytest.mark.parametrize("trava", ["nativo", "sem_a_regra"])
@EM_TODA_MESA_V42
def test_o_modo_nativo_e_a_regra_que_falta_seguram_o_radio(
    monkeypatch, tmp_path, jogador, mascara, trava
):
    cena, mac = _PortaQueFalha(monkeypatch, tmp_path, mascara), MACS_V42[jogador]
    cena.volta()
    cena.daemon.is_native_mode = lambda: trava == "nativo"
    falta = ["a regra"] if trava == "sem_a_regra" else []
    monkeypatch.setattr(o_cabo_em_espera, "impedimentos_da_troca", lambda: falta)
    cena.carga(mac, "Charging")
    cena.falha()
    assert cena.volta() == []
    cena.daemon.is_native_mode = lambda: False
    falta.clear()
    assert cena.volta() == [("desconectar", mac)]


def test_a_linha_cortada_do_diario_do_nucleo_nao_chega_ao_leitor_do_carimbo(monkeypatch, tmp_path):
    cena, corte = _PortaQueFalha(monkeypatch, tmp_path, MASCARAS[0]), 5
    cena.falha("1-6")
    cortada = cena.log.read_bytes()
    cena.log.write_bytes(b"")
    cena.falha()
    inteira = cena.log.read_bytes()
    miolo = o_cabo_em_espera.FIM_DO_DIARIO_DO_NUCLEO_BYTES + corte - len(cortada) - len(inteira)
    cena.log.write_bytes(cortada + b"#" * (miolo - 1) + b"\n" + inteira)
    assert [falha.porta for falha in o_cabo_em_espera.falhas_de_enumeracao(0.0)] == ["1-4"]
    assert len(cena.carimbos) == 1


def _servidor_da_troca(mesa, tmp_path, monkeypatch, diario, de):
    from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
    from hefesto_dualsense4unix.profiles.manager import ProfileManager

    d = mesa.daemon
    monkeypatch.setattr(xdg_paths, "config_dir", lambda ensure=False: tmp_path)
    monkeypatch.setattr(hotkey, "logger", diario)
    monkeypatch.setattr(d.controller, "piscar_aviso_de_modo", lambda _cor: 1, raising=False)
    monkeypatch.setattr(d, "_reapply_last_profile", lambda: None)
    caminho, mascara = vp.par_do_modo(de if de in ("dualsense", "xbox") else "xbox")
    d.config.gamepad_flavor, d.config.gamepad_caminho = mascara, caminho
    if de in ("dualsense", "xbox"):
        d._gamepad_device = _Pad(None, mascara, caminho)
        d.config.gamepad_emulation_enabled = True
    elif de == "nativo":
        d._native_mode = True
        d.store.set_native_mode_active(True, origin="manual")
    else:
        d._mouse_device = SimpleNamespace(stop=lambda: None)
        monkeypatch.setattr(d, "aplicar_o_arranjo_do_desktop", lambda **_k: None)
    hotkey.avisar_troca_de_modo(d)
    return IpcServer(controller=d.controller, store=d.store, daemon=d,
                     profile_manager=ProfileManager(controller=d.controller, store=d.store))


@pytest.mark.parametrize("nasce", [True, False], ids=["nasce", "falha"])
@pytest.mark.parametrize(("de", "para"), [
    (de, para) for de in ("dualsense", "xbox", "nativo", "navegacao")
    for para in ("dualsense", "xbox", "nintendo") if de != para
])
def test_o_modo_pedido_so_se_avisa_quando_chega_e_a_tela_mostra_o_pedido(
    mesa, tmp_path, monkeypatch, de, para, nasce,
):
    from hefesto_dualsense4unix.app.actions.jogar import painel
    from hefesto_dualsense4unix.app.actions.rumble_actions import texto_do_alcance_da_intensidade
    from hefesto_dualsense4unix.core.o_modo_no_ar import FALHA, modo_contra_o_ar
    from hefesto_dualsense4unix.interface.pacotes import a01_jogar, a09_sistema

    d, diario = mesa.daemon, _Diario()
    servidor = _servidor_da_troca(mesa, tmp_path, monkeypatch, diario, de)
    mesa.estado.falhar = not nasce
    vistos: list[tuple[str, str, str]] = []
    planos: list[Any] = []
    falsos: list[tuple[bool, bool, bool]] = []

    async def _trocar() -> None:
        pedido = asyncio.ensure_future(servidor._handle_gamepad_emulation_set(
            {"enabled": True, "origin": "manual", "caminho": vp.par_do_modo(para)[0],
             "flavor": vp.par_do_modo(para)[1]}))
        while not pedido.done():
            await asyncio.sleep(_TIQUE_S)
            if d._gamepad_device is None and gp.o_p1_que_nasce(d) is not None:
                estado = await servidor._handle_daemon_state_full({})
                tela = a01_jogar._estado_da_tela(estado)
                vistos.append((tela["hef-posicao"], tela["modo-aceso"],
                               a01_jogar._o_modo_chega(estado)))
                planos.append(painel.plano_do_interruptor(True, estado))
                com_o_p1 = {**estado, "coop": {}, "rumble_ff": {"vpads": 0, "per_vpad": []}, "controllers": [
                    {"connected": True, "is_primary": True, "player": 1, "uniq": "02:fe:00:00:00:01"}]}
                falsos.append((
                    a09_sistema.linha_do_gamepad_por_jogador(com_o_p1)["cls"] == "falha",
                    texto_do_alcance_da_intensidade(com_o_p1) is not None,
                    [j.veredito for j in modo_contra_o_ar(com_o_p1)] == [FALHA]))
                assert diario.dos("aviso_de_modo_trocado") == []
            elif d._gamepad_device is not None:
                hotkey.avisar_troca_de_modo(d)
        await pedido
        for _ in range(500):
            if gp.o_p1_que_nasce(d) is None:
                break
            await asyncio.sleep(_TIQUE_S)
        estado = await servidor._handle_daemon_state_full({})
        assert a01_jogar._o_modo_chega(estado) == ""

    _no_laco(mesa, _trocar)
    lado = "desligado" if para in painel.NO_DESLIGADO else "ligado"
    chegando = a01_jogar.MODO_CHEGANDO
    volta = {("ligado", de, chegando)} if not nasce and de in ("dualsense", "xbox") else set()
    assert vistos[0] == (lado, para, chegando)
    assert set(vistos) - volta == {(lado, para, chegando)}
    assert all(plano[0][1]["enabled"] is True for plano in planos)
    assert set(falsos) == {(False, False, False)}
    if d._gamepad_device is not None:
        hotkey.avisar_troca_de_modo(d)
    avisos = [a["para"] for a in diario.dos("aviso_de_modo_trocado")]
    assert avisos == ([para] if nasce else [])


@pytest.mark.parametrize("de", ["dualsense", "xbox"])
@pytest.mark.parametrize("para", ["navegacao", "nativo"])
def test_o_modo_sem_pad_pedido_no_meio_do_nascimento_vale_na_hora(
    mesa, tmp_path, monkeypatch, de, para,
):
    from hefesto_dualsense4unix.interface.pacotes import a01_jogar

    d, diario = mesa.daemon, _Diario()
    servidor = _servidor_da_troca(mesa, tmp_path, monkeypatch, diario, de)
    monkeypatch.setattr(d, "aplicar_o_arranjo_do_desktop", lambda **_k: None)
    vistos: list[tuple[str, str]] = []

    async def _ler() -> None:
        estado = await servidor._handle_daemon_state_full({})
        vistos.append((a01_jogar._estado_da_tela(estado)["modo-aceso"],
                       a01_jogar._o_modo_chega(estado)))

    async def _trocar() -> None:
        outro = "xbox" if de == "dualsense" else "dualsense"
        caminho, mascara = vp.par_do_modo(outro)
        pedido = asyncio.ensure_future(servidor._handle_gamepad_emulation_set(
            {"enabled": True, "origin": "manual", "caminho": caminho, "flavor": mascara}))
        while gp.o_p1_que_nasce(d) is None:
            await asyncio.sleep(0)
        await _ler()
        assert vistos.pop() == (outro, a01_jogar.MODO_CHEGANDO)
        if para == "nativo":
            await servidor._handle_native_mode_set({"enabled": True, "origin": "manual"})
        else:
            await servidor._handle_gamepad_emulation_set({"enabled": False, "origin": "manual"})
        await _ler()
        await pedido
        await asyncio.sleep(_TIQUE_S * 5)
        await _ler()

    _no_laco(mesa, _trocar)
    assert vistos == [(para, "")] * 2
    assert d._gamepad_device is None


def _pedir_em_voo(servidor, d, para):
    caminho, mascara = vp.par_do_modo(para)
    return asyncio.ensure_future(servidor._handle_gamepad_emulation_set(
        {"enabled": True, "origin": "manual", "caminho": caminho, "flavor": mascara}))


@pytest.mark.parametrize("perfil", [None, "dualsense", "xbox"])
@pytest.mark.parametrize(("de", "para"), [
    (de, para) for de in ("dualsense", "xbox", "nativo", "navegacao")
    for para in ("dualsense", "xbox", "nintendo") if de != para
])
def test_o_clique_em_ligado_no_meio_do_nascimento_fica_no_modo_que_chega(
    mesa, tmp_path, monkeypatch, de, para, perfil,
):
    from hefesto_dualsense4unix.app.actions.jogar import painel
    from hefesto_dualsense4unix.daemon import ipc_handlers

    d = mesa.daemon
    servidor = _servidor_da_troca(mesa, tmp_path, monkeypatch, _Diario(), de)
    monkeypatch.setattr(servidor, "_caminho_do_perfil_ativo", lambda: perfil)
    monkeypatch.setattr(ipc_handlers, "_no_jogo_em_foco", lambda _s: True)

    async def _trocar() -> None:
        pedido = _pedir_em_voo(servidor, d, para)
        while gp.o_p1_que_nasce(d) is None:
            await asyncio.sleep(0)
        voo = gp.o_p1_que_nasce(d)
        [(metodo, params)] = painel.plano_do_interruptor(
            True, await servidor._handle_daemon_state_full({}))
        assert metodo == "gamepad.emulation.set"
        assert servidor._jogo_tem_toque_proprio(_P1) is (para == "dualsense")
        resposta = await servidor._handle_gamepad_emulation_set(params)
        assert resposta["status"] == "ok"
        assert (voo.desfecho == gp.EMU_APLICADO) is (para not in painel.NO_DESLIGADO)
        await pedido

    _no_laco(mesa, _trocar)
    assert hotkey.mascara_atual(d) == ("dualsense" if para in painel.NO_DESLIGADO else para)
    assert [modo for modo, _pad in mesa.gravados] == ["gamepad"]


@pytest.mark.parametrize("gesto", ["perfil", "mouse"])
@pytest.mark.parametrize("de", ["dualsense", "xbox", "nativo"])
def test_a_navegacao_pedida_no_meio_do_nascimento_larga_o_pad_que_vinha(
    mesa, tmp_path, monkeypatch, de, gesto,
):
    from hefesto_dualsense4unix.daemon.subsystems import mouse
    from hefesto_dualsense4unix.profiles.schema import ProfileModeConfig

    d = mesa.daemon
    servidor = _servidor_da_troca(mesa, tmp_path, monkeypatch, _Diario(), de)
    monkeypatch.setattr(mouse, "start_mouse_emulation", lambda _d: True)

    async def _trocar() -> None:
        pedido = _pedir_em_voo(servidor, d, "xbox" if de == "dualsense" else "dualsense")
        while gp.o_p1_que_nasce(d) is None:
            await asyncio.sleep(0)
        if gesto == "perfil":
            d.apply_profile_mode(ProfileModeConfig(kind="desktop"), origin="manual")
        else:
            await servidor._handle_mouse_emulation_set({"enabled": True, "origin": "manual"})
        assert gp.o_p1_que_nasce(d) is None
        await pedido
        await asyncio.sleep(_TIQUE_S * 5)

    _no_laco(mesa, _trocar)
    assert d._gamepad_device is None


@pytest.mark.parametrize("em_voo", [True, False])
def test_o_modo_do_jogo_que_ligou_o_pad_o_desliga_na_saida(
    mesa, tmp_path, monkeypatch, em_voo,
):
    d = mesa.daemon
    _servidor_da_troca(mesa, tmp_path, monkeypatch, _Diario(), "navegacao")
    monkeypatch.setattr(type(d), "display_authority", "game", raising=False)
    monkeypatch.setattr(d, "_a_troca_automatica_espera_o_jogo", lambda *_a, **_k: False)

    async def _jogar() -> None:
        assert d.aplicar_modo_jogo_padrao(wm_class="jogo") == "aplicado"
        while not em_voo and d._gamepad_device is None:
            await asyncio.sleep(_TIQUE_S)
        assert d._modo_jogo_padrao.ligou_gamepad is True
        d.reverter_modo_jogo_padrao(wm_class="mesa")
        await asyncio.sleep(_TIQUE_S * 5)

    _no_laco(mesa, _jogar)
    assert d._gamepad_device is None
    assert d.config.gamepad_emulation_enabled is False


@pytest.mark.parametrize(("de", "para"), [("dualsense", "xbox"), ("xbox", "dualsense")])
def test_o_freestyle_ligado_no_meio_do_nascimento_fica_no_modo_que_chega(
    mesa, tmp_path, monkeypatch, de, para,
):
    from hefesto_dualsense4unix.profiles.loader import NOME_DO_PADRAO, save_profile
    from hefesto_dualsense4unix.profiles.manager import gerente_do_daemon
    from hefesto_dualsense4unix.profiles.schema import MatchAny, Profile, ProfileModeConfig

    d = mesa.daemon
    servidor = _servidor_da_troca(mesa, tmp_path, monkeypatch, _Diario(), de)
    save_profile(Profile(name=NOME_DO_PADRAO, match=MatchAny(),
                         mode=ProfileModeConfig(kind="gamepad", caminho=de)))
    servidor.profile_manager = gerente_do_daemon(d, store=d.store)
    d.store.set_freestyle_ligado(False)

    async def _trocar() -> None:
        pedido = _pedir_em_voo(servidor, d, para)
        while gp.o_p1_que_nasce(d) is None:
            await asyncio.sleep(0)
        assert (await servidor._handle_freestyle_set({"ligado": True}))["freestyle_ligado"] is True
        assert (await pedido)["status"] == "ok"

    _no_laco(mesa, _trocar)
    assert hotkey.mascara_atual(d) == para
    assert mesa.estado.pedidos == ["hefesto-nascimento-do-pad"]


class _LeitorDoLugar(_LeitorV7):
    nascidos: ClassVar[list[Any]] = []

    def __init__(self, device_path=None, target_uniq: str | None = None):
        super().__init__(device_path, target_uniq)
        self.no_aberto = True
        self.no_existe = False
        self.parado = False
        self.pedidos: list[str] = []
        self.quadro = SimpleNamespace(
            lx=128, ly=128, rx=128, ry=128, l2_raw=0, r2_raw=0,
            buttons_pressed=frozenset(), apertos={},
        )
        self.nascidos.append(self)

    def is_available(self):
        return self.no_aberto

    def request_reopen(self, reason: str = ""):
        self.pedidos.append(reason)
        self.no_aberto = False

    def ouve_o_no(self, caminho):
        achado = self.no_existe if caminho is None else self.device_path == caminho
        return self.no_aberto and achado

    def largou_o_no(self):
        return not self.no_aberto

    def o_no_voltou(self, caminho):
        self.device_path, self.no_aberto = caminho, True

    def stop(self):
        self.parado = True
        self.grab_state = "off"

    def snapshot(self):
        return self.quadro


class _PadDoLugar(_PadV7):
    def __init__(self, nome, abertos, flavor="dualsense"):
        super().__init__(nome, abertos)
        self.flavor = flavor
        self.quadros: list[frozenset[str]] = []

    def forward_buttons(self, apertados):
        self.quadros.append(frozenset(apertados))


class _MesaDoLugar:
    def __init__(self, monkeypatch, *, mascara="dualsense", sinal="desktop", jogos=()):
        self.fora: set[str] = set()
        self.jogos = set(jogos)
        self.perguntas: list[str] = []
        self.pads: dict[str, _PadDoLugar] = {}
        abertos: set[str] = set()
        _LeitorDoLugar.nascidos = []
        monkeypatch.setattr(evdev_reader, "EvdevReader", _LeitorDoLugar)
        monkeypatch.setattr(evdev_reader.InputDirWatch, "poll", lambda _self: True)
        monkeypatch.setattr("hefesto_dualsense4unix.core.sysfs_leds.discover", dict)
        self.nos = {MAC_P1: Path("/dev/input/event5"),
                    **{mac: Path(no) for mac, no in OS_DE_TRAS.items()}}
        monkeypatch.setattr(coop_mod, "descobrir_os_nos", self._ler)

        def _veste(flavor, *, identity=None, **_kw):
            pad = _PadDoLugar(f"pad:{identity}", abertos, flavor)
            self.pads[identity] = pad
            return pad

        monkeypatch.setattr(virtual_pad, "make_virtual_pad", _veste)
        self.pad_do_p1 = _PadDoLugar("pad:p1", abertos, mascara)
        self.daemon = SimpleNamespace(
            config=SimpleNamespace(coop_enabled=True, gamepad_flavor=mascara),
            _gamepad_device=self.pad_do_p1,
            controller=SimpleNamespace(
                _evdev=SimpleNamespace(_device_path=self.nos[MAC_P1]), primary_uniq=MAC_P1,
                _desired=SimpleNamespace(player_leds=None), set_player_leds=lambda _b: None,
                force_rumble_stop=lambda _u: None, em_troca_de_transporte=lambda _u: False,
            ),
            identity_registry=SimpleNamespace(
                slot_for=lambda uniq, assign=True: [MAC_P1, *OS_DE_TRAS].index(uniq) + 1,
                o_lugar_espera=lambda _uniq: True,
            ),
            display_authority=sinal, _coop_adiantado=False,
            _jogos_nos_pads=self._quem_segura,
        )
        self.coop = CoopManager(self.daemon)
        self.daemon._coop_manager = self.coop
        self.ate(lambda: len(self.pads) == 3)

    def _ler(self):
        return coop_mod.NosVistos({m: n for m, n in self.nos.items() if m not in self.fora}, {})

    def _quem_segura(self):
        self.perguntas.append(coop_mod.threading.current_thread().name)
        return {mac: (4242, "jogo") for mac in self.jogos}

    def ate(self, condicao):
        prazo = time.monotonic() + _PRAZO_S
        while time.monotonic() < prazo:
            self.coop.sync(force=True)
            if condicao():
                return True
            time.sleep(0.01)
        return False

    def cai(self, mac):
        self.fora.add(mac)
        assert self.ate(lambda: mac not in self.coop._players or self.coop._players[mac].a_espera)


@pytest.mark.parametrize("mascara", ["dualsense", "xbox"])
@pytest.mark.parametrize("quem", list(OS_DE_TRAS))
def test_o_pad_que_um_processo_segura_guarda_o_lugar_antes_do_sinal_de_jogo(
    monkeypatch, mascara, quem,
):
    mesa = _MesaDoLugar(monkeypatch, mascara=mascara, jogos=[quem])
    try:
        pad = mesa.pads[quem]
        mesa.cai(quem)
        assert _ate_ja(lambda: mesa.daemon._coop_adiantado)
        for _ in range(5):
            mesa.coop.sync(force=True)
        assert mesa.coop._players[quem].vpad is pad and mesa.coop._players[quem].a_espera
        assert f"pad:{quem}" in pad._abertos
    finally:
        mesa.coop.disable()


@pytest.mark.parametrize("quem", list(OS_DE_TRAS))
def test_o_pad_que_ninguem_segura_solta_o_lugar_logo_que_a_resposta_chega(monkeypatch, quem):
    outro = next(mac for mac in OS_DE_TRAS if mac != quem)
    mesa = _MesaDoLugar(monkeypatch, jogos=[outro])
    try:
        mesa.cai(quem)
        assert _ate_ja(lambda: mesa.daemon._coop_adiantado)
        assert mesa.ate(lambda: quem not in mesa.coop._players)
        assert mesa.coop._players[outro].vpad is mesa.pads[outro]
    finally:
        mesa.coop.disable()


@pytest.mark.parametrize("segura", [True, False])
def test_o_posto_do_p1_pergunta_pelo_pad_do_p1_e_nunca_no_fio_de_quem_chama(monkeypatch, segura):
    mesa = _MesaDoLugar(monkeypatch, jogos=[MAC_P1] if segura else list(OS_DE_TRAS))
    try:
        assert mesa.coop.o_posto_do_p1_espera(MAC_P1) is True
        assert _ate_ja(lambda: mesa.daemon._coop_adiantado)
        assert mesa.coop.o_posto_do_p1_espera(MAC_P1) is segura
        assert mesa.perguntas and set(mesa.perguntas) == {"hefesto-quem-joga"}
    finally:
        mesa.coop.disable()


def test_com_o_sinal_de_jogo_o_lugar_nao_pergunta_nada(monkeypatch):
    mesa = _MesaDoLugar(monkeypatch, sinal="game")
    try:
        mesa.cai(MAC_DO_MEIO)
        assert mesa.coop._players[MAC_DO_MEIO].a_espera
        assert mesa.perguntas == []
    finally:
        mesa.coop.disable()


@pytest.mark.parametrize("mascara", ["dualsense", "xbox"])
@pytest.mark.parametrize("quem", list(OS_DE_TRAS))
def test_o_aperto_de_quem_voltou_chega_ao_pad_antes_da_passada_do_coop(monkeypatch, mascara, quem):
    mesa = _MesaDoLugar(monkeypatch, mascara=mascara, sinal="game")
    try:
        leitor, pad = mesa.coop._players[quem].reader, mesa.pads[quem]
        mesa.cai(quem)
        assert not leitor.parado and leitor.pedidos and leitor.grab_state == "held"
        pad.quadros.clear()
        leitor.quadro.buttons_pressed = frozenset({"cross"})
        mesa.coop.forward_all()
        assert pad.quadros == []
        leitor.no_aberto = True
        mesa.coop.forward_all()
        assert mesa.coop._players[quem].a_espera
        assert any("cross" in quadro for quadro in pad.quadros)
        nascidos = len(leitor.nascidos)
        mesa.fora.clear()
        leitor.no_aberto = False
        assert mesa.ate(lambda: not mesa.coop._players[quem].a_espera)
        assert leitor.no_aberto and leitor.device_path == mesa.nos[quem]
        assert mesa.coop._players[quem].reader is leitor and len(leitor.nascidos) == nascidos
    finally:
        mesa.coop.disable()


@pytest.mark.parametrize("mascara", ["dualsense", "xbox"])
@pytest.mark.parametrize("ouve", [True, False])
def test_a_passada_atrasada_nao_cala_o_leitor_que_ja_ouve_o_no_novo(monkeypatch, mascara, ouve):
    mesa = _MesaDoLugar(monkeypatch, mascara=mascara, sinal="game")
    try:
        jogador, pad = mesa.coop._players[MAC_DO_MEIO], mesa.pads[MAC_DO_MEIO]
        novo = mesa.nos[MAC_DO_MEIO] = Path("/dev/input/event29")
        if ouve:
            jogador.reader.device_path = novo
        pad.quadros.clear()
        mesa.coop.sync(force=True)
        assert (jogador.reader.pedidos == []) is ouve
        assert (pad.quadros == []) is ouve
        assert jogador.evdev_path == str(novo) and not jogador.a_espera
        assert jogador.reader.device_path == novo and jogador.reader.grab_state == "held"
    finally:
        mesa.coop.disable()


@pytest.mark.parametrize("mascara", ["dualsense", "xbox"])
@pytest.mark.parametrize("quem", list(OS_DE_TRAS))
def test_a_passada_que_nao_viu_o_no_nao_estaciona_quem_ja_voltou(monkeypatch, mascara, quem):
    mesa = _MesaDoLugar(monkeypatch, mascara=mascara, sinal="game")
    try:
        jogador, pad = mesa.coop._players[quem], mesa.pads[quem]
        paradas: list[str] = []
        jogador.motion_reader = SimpleNamespace(stop=lambda: paradas.append("movimento"))
        mesa.daemon.controller.force_rumble_stop = paradas.append
        jogador.reader.no_existe = True
        pad.quadros.clear()
        mesa.fora.add(quem)
        mesa.coop.sync(force=True)
        assert (jogador.reader.pedidos, pad.quadros, paradas) == ([], [], [])
        assert not jogador.a_espera and mesa.coop._retry_spawn
        jogador.reader.no_existe = False
        mesa.coop.sync(force=True)
        assert jogador.a_espera and "movimento" in paradas and pad.quadros[-1] == frozenset()
    finally:
        mesa.coop.disable()


@pytest.mark.parametrize("mascara", ["dualsense", "xbox"])
@pytest.mark.parametrize("quem", list(OS_DE_TRAS))
def test_a_queda_vista_tarde_nao_reabre_o_leitor_que_ja_largou_o_no(monkeypatch, mascara, quem):
    mesa = _MesaDoLugar(monkeypatch, mascara=mascara, sinal="game")
    try:
        leitor = mesa.coop._players[quem].reader
        leitor.no_aberto = False
        mesa.cai(quem)
        assert mesa.coop._players[quem].a_espera and leitor.pedidos == []
        assert mesa.pads[quem].quadros[-1] == frozenset()
    finally:
        mesa.coop.disable()


@pytest.mark.parametrize("existe", [True, False])
def test_a_lista_vazia_nao_nega_o_no_que_o_leitor_tem_aberto(tmp_path, existe):
    no = tmp_path / "event29"
    if existe:
        no.touch()
    leitor = EvdevReader(device_path=no, target_uniq=P2)
    assert leitor.largou_o_no() and leitor.ouve_o_no(None) is False
    leitor._active_dev = SimpleNamespace(path=str(no))
    assert leitor.ouve_o_no(None) is existe and not leitor.largou_o_no()


@pytest.mark.parametrize("estado", ["aberto", "outro_no", "reabrindo", "fechado"])
def test_o_leitor_diz_o_no_que_ja_ouve(estado):
    no = Path("/dev/input/event29")
    leitor = EvdevReader(device_path=no, target_uniq=P2)
    leitor._active_dev = None if estado == "fechado" else SimpleNamespace(path=str(no))
    if estado == "reabrindo":
        leitor._reopen_flag.set()
    pedido = Path("/dev/input/event7") if estado == "outro_no" else no
    assert leitor.ouve_o_no(pedido) is (estado == "aberto")


def test_o_no_que_nasce_so_adianta_a_passada_com_alguem_a_espera(monkeypatch):
    mesa = _MesaDoLugar(monkeypatch, sinal="game")
    try:
        monkeypatch.setattr(coop_mod, "_ha_aviso_de_no", lambda: True)
        assert mesa.coop.nasceu_um_no_para_quem_espera() is False
        mesa.cai(MAC_DO_MEIO)
        assert mesa.coop.nasceu_um_no_para_quem_espera() is True
        monkeypatch.setattr(coop_mod, "_ha_aviso_de_no", lambda: False)
        assert mesa.coop.nasceu_um_no_para_quem_espera() is False
    finally:
        mesa.coop.disable()


MAC_DO_MEIO = "aabbcc000033"


def _ate_ja(condicao):
    prazo = time.monotonic() + _PRAZO_S
    while not condicao() and time.monotonic() < prazo:
        time.sleep(0.005)
    return condicao()


def test_quem_so_tem_o_caminho_volta_com_um_leitor_do_no_novo(monkeypatch):
    mesa = _MesaDoLugar(monkeypatch, sinal="game")
    try:
        jogador = mesa.coop._players[MAC_DO_MEIO]
        jogador.identity, velho = "path:/dev/input/event9", jogador.reader
        mesa.coop._parar_no_lugar(jogador)
        assert velho.parado and velho.pedidos == []
        mesa.coop._reabrir_no_lugar(jogador, "/dev/input/event12")
        assert jogador.reader is not velho and jogador.reader.grab_state == "held"
        assert jogador.reader.device_path == Path("/dev/input/event12") and not jogador.a_espera
    finally:
        mesa.coop.disable()


@pytest.mark.parametrize("aberto", [None, "/dev/input/event7"])
def test_o_leitor_abre_o_no_que_a_passada_achou_sem_procurar_outra_vez(monkeypatch, aberto):
    acordou: list[bool] = []
    leitor = EvdevReader(device_path=Path("/dev/input/event7"), target_uniq=P2)
    monkeypatch.setattr(leitor, "_wake", lambda: acordou.append(True))
    leitor._device_path = Path(aberto) if aberto else None
    leitor.o_no_voltou(Path("/dev/input/event12"))
    assert leitor._device_path == Path(aberto or "/dev/input/event12")
    assert acordou == ([] if aberto else [True]) and not leitor._reopen_flag.is_set()


@pytest.mark.parametrize("saida", ["o_controle", "o_co_op"])
def test_o_fio_de_quem_joga_acaba_com_quem_sai(monkeypatch, saida):
    mesa = _MesaDoLugar(monkeypatch, jogos=list(OS_DE_TRAS))
    entrou, solta = coop_mod.threading.Event(), coop_mod.threading.Event()

    def devagar():
        entrou.set()
        assert solta.wait(_PRAZO_S)
        return {mac: (4242, "jogo") for mac in OS_DE_TRAS}

    monkeypatch.setattr(mesa.daemon, "_jogos_nos_pads", devagar)
    quem_joga = mesa.coop._quem_joga
    um, outro = [mesa.pads[mac] for mac in OS_DE_TRAS][:2]
    try:
        assert quem_joga.segura_ou_nao_se_sabe(um) and entrou.wait(_PRAZO_S)
        assert quem_joga.segura_ou_nao_se_sabe(outro)
        mesa.daemon._coop_adiantado = False
        if saida == "o_controle":
            for mac in OS_DE_TRAS:
                mesa.coop._teardown_player(mac)
        else:
            quem_joga.segura_ou_nao_se_sabe(mesa.daemon._gamepad_device)
            mesa.coop.disable()
        solta.set()
        assert _ate_ja(lambda: not quem_joga._em_voo)
        assert quem_joga._respostas == {} and quem_joga._pedidos == {}
        assert mesa.daemon._coop_adiantado is False
    finally:
        solta.set()
        mesa.coop.disable()


@pytest.mark.parametrize("jogador", [1, 4])
@pytest.mark.parametrize("erro", [
    "sem_sessao_ativa", "reject_sem_sessao_ativa", "reject_nao_e_quem_esta_na_frente"])
def test_a_recusa_da_sessao_nao_alonga_a_espera_do_pad(
    ensaio, monkeypatch, tmp_path, erro, jogador
):
    import socket
    import threading

    from hefesto_dualsense4unix.integrations import hidraw_broker_client as hbc

    caminho = str(tmp_path / "s")
    escuta = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    escuta.bind(caminho)
    escuta.listen(8)
    escuta.settimeout(5.0)

    def recusar():
        for _ in range(3):
            conexao, _ = escuta.accept()
            with conexao:
                conexao.recv(65536)
                conexao.sendall(f'{{"ok": false, "error": "{erro}"}}\n'.encode())

    fio = threading.Thread(target=recusar, daemon=True)
    fio.start()
    relogio = [100.0]
    do_ensaio, do_broker = ensaio.ug.PEDIR_O_PAD_USB, ensaio.ug._pedir_ao_broker
    tentativas: list[float] = []

    def pedir(*pedido):
        tentativas.append(relogio[0])
        return (do_broker if len(tentativas) <= 3 else do_ensaio)(*pedido)

    cliente = hbc.HidrawBrokerClient
    monkeypatch.setattr(
        hbc, "HidrawBrokerClient", lambda: cliente(caminho, relogio=lambda: relogio[0]))
    monkeypatch.setattr(ensaio.ug, "_RECUSAS_DO_BROKER", {})
    monkeypatch.setattr(ensaio.ug, "_CLIENTES_RECUSADOS", {})
    monkeypatch.setattr(ensaio.ug, "PEDIR_O_PAD_USB", pedir)
    pad, _herdado, kernel = _o_pad_herdado(ensaio, monkeypatch, jogador, relogio)
    try:
        assert pad.start()
        for _ in range(60):
            relogio[0] += 1.0
            pad.pump_ff()
            assert ensaio.esperar(
                lambda: pad._pedido_ao_broker is None or pad._pedido_ao_broker.pronto
            )
            pad.pump_ff()
        assert [b - a for a, b in itertools.pairwise(tentativas)] == [ensaio.ug._GADGET_VARRE_S] * 3
        assert pad._gadget is not None
    finally:
        pad.stop()
        kernel.close()
        escuta.close()
        fio.join(timeout=6)


def _dar_o_numero_pela_tela(ensaio: MesaDoJogo, uniq, numero) -> None:
    ponte = _Handlers(ensaio.daemon)
    ponte._despachar_repintura = lambda _motivo: None
    pedido = {"uniq": uniq, "number": numero}
    assert asyncio.run(ponte._handle_identity_number_set(pedido))["ok"] is True


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("mascara", ["dualsense", "xbox"])
@pytest.mark.parametrize("transporte", ["mista", "radio-primeiro", "usb", "bt"])
@pytest.mark.parametrize(
    ("quantos", "fora", "quem", "numero"),
    [(2, 1, 2, 1), (3, 1, 3, 1), (4, 1, 4, 1), (3, 2, 1, 2), (3, 2, 3, 2), (4, 3, 4, 3), (4, 3, 2, 3)],
)
def test_o_numero_dado_com_o_controle_fora_vale_na_hora_e_a_volta_nao_mexe_em_ninguem(
    monkeypatch, quantos, fora, quem, numero, transporte, mascara
):
    monkeypatch.setitem(VIAS_DO_JOGO, "radio-primeiro", ("bt", "usb", "bt", "usb"))
    ensaio = montar_o_jogo(monkeypatch, quantos, transporte)
    ensaio.daemon.config.gamepad_flavor = mascara
    ensaio.reg.liberar_as_lampadas()
    ausente = UNIQS[fora - 1]
    ensaio.mesa.levantar(ausente)
    for _ in range(3):
        ensaio.tique()

    with structlog.testing.capture_logs() as diario:
        _dar_o_numero_pela_tela(ensaio, UNIQS[quem - 1], numero)
        for _ in range(3):
            ensaio.tique()
        ensaio.o_jogo_segue_a_tela()
        antes = {n: u for n, u in ensaio.o_jogo_ve().items() if u not in (None, ausente)}
        pads = {u: ensaio.vpad_de(u) for u in antes.values()}

        ensaio.mesa.sentar(ausente, transporte=VIAS_DO_JOGO[transporte][fora - 1])
        for _ in range(4):
            ensaio.tique()

    assert ensaio.a_tela()[UNIQS[quem - 1]] == numero and ensaio.a_tela()[ausente] == quem
    ensaio.o_jogo_segue_a_tela()
    assert ensaio.o_jogo_ve() == {**antes, quem: ausente}
    assert all(ensaio.vpad_de(u) is pad for u, pad in pads.items())
    assert "primario_segue_a_carta" not in {r["event"] for r in diario}


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("transporte", list(VIAS_DO_JOGO))
def test_o_pedido_que_nao_mexe_no_um_deixa_a_reserva_do_posto_como_estava(monkeypatch, transporte):
    ensaio = montar_o_jogo(monkeypatch, 4, transporte)
    um, dois, tres, quatro = UNIQS[:4]
    ensaio.mesa.levantar(um)
    for _ in range(3):
        ensaio.tique()
    reserva = ensaio.inst._primario_deposto
    assert reserva is not None and ensaio.inst.primary_uniq == um

    _dar_o_numero_pela_tela(ensaio, tres, 4)
    assert ensaio.inst._primario_deposto == reserva
    for _ in range(3):
        ensaio.tique()
    assert ensaio.o_jogo_ve() == {1: None, 2: dois, 3: quatro, 4: tres}

    ensaio.mesa.sentar(um, transporte=VIAS_DO_JOGO[transporte][0])
    for _ in range(4):
        ensaio.tique()
    assert ensaio.o_jogo_ve() == {1: um, 2: dois, 3: quatro, 4: tres}
    ensaio.o_jogo_segue_a_tela()


class _FioNaMao(vp.FioDeNascimento):
    def __init__(self) -> None:
        super().__init__()
        self.espera, self.nascidos = [], []

    def pedir(self, flavor, **kwargs):
        pedido = vp.PedidoDePad(self)
        self.espera.append((pedido, flavor, kwargs))
        return pedido

    def nasce_um(self) -> None:
        pedido, flavor, kwargs = self.espera.pop(0)
        if not pedido.descartado:
            self.nascidos.append(kwargs["identity"])
            pedido._entregar(vp.make_virtual_pad(flavor, **kwargs), 1.0)


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("volta_no_meio", [False, True])
@pytest.mark.parametrize("transporte", list(VIAS_DO_JOGO))
@pytest.mark.parametrize(("quem", "fora"), [(2, 3), (3, 2), (4, 2)])
def test_o_lugar_trocado_com_quem_saiu_espera_o_pad_que_ainda_nasce(
    monkeypatch, quem, fora, transporte, volta_no_meio
):
    ensaio = montar_o_jogo(monkeypatch, 4, transporte)
    ausente, pediu = UNIQS[fora - 1], UNIQS[quem - 1]
    outros = {u: ensaio.vpad_de(u) for u in UNIQS[1:4] if u not in (ausente, pediu)}
    via = VIAS_DO_JOGO[transporte][fora - 1]
    ensaio.mesa.levantar(ausente)
    for _ in range(3):
        ensaio.tique()
    fio = ensaio.daemon._fio_de_nascimento = _FioNaMao()

    _dar_o_numero_pela_tela(ensaio, pediu, fora)
    for _ in range(3):
        ensaio.tique()
    if volta_no_meio:
        ensaio.mesa.sentar(ausente, transporte=via)
        ensaio.tique()
    while fio.espera:
        fio.nasce_um()
        for _ in range(2):
            ensaio.tique()
    ensaio.o_jogo_segue_a_tela()
    if not volta_no_meio:
        assert ensaio.coop._players[ausente].motion_reader is None
        ensaio.mesa.sentar(ausente, transporte=via)
    for _ in range(4):
        ensaio.tique()

    assert ensaio.o_jogo_ve() == {
        **{n: u for n, u in enumerate(UNIQS[:4], start=1)}, fora: pediu, quem: ausente}
    assert sorted(fio.nascidos) == sorted([ausente, pediu]) and not fio.espera
    assert all(ensaio.vpad_de(u) is pad for u, pad in outros.items())
    assert not ensaio.coop.quem_espera_no_lugar()


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("transporte", list(VIAS_DO_JOGO))
def test_o_lugar_pedido_se_abre_com_o_pad_na_mao_do_jogo_e_a_autoridade_com_o_servico(
    monkeypatch, transporte
):
    ensaio = montar_o_jogo(monkeypatch, 3, transporte, jogo=False)
    monkeypatch.setattr(ensaio.coop._quem_joga, "segura_ou_nao_se_sabe", lambda _pad: True)
    ensaio.mesa.levantar(UNIQS[1])
    for _ in range(3):
        ensaio.tique()
    assert ensaio.coop.quem_espera_no_lugar() == {UNIQS[1]}

    _dar_o_numero_pela_tela(ensaio, UNIQS[2], 2)
    for _ in range(3):
        ensaio.tique()
    assert ensaio.o_jogo_ve() == {1: UNIQS[0], 2: UNIQS[2]}

    ensaio.mesa.sentar(UNIQS[1], transporte=VIAS_DO_JOGO[transporte][1])
    for _ in range(4):
        ensaio.tique()
    assert ensaio.o_jogo_ve() == {1: UNIQS[0], 2: UNIQS[2], 3: UNIQS[1]}


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("transporte", list(VIAS_DO_JOGO))
def test_a_repintura_de_outro_fio_nao_entra_no_meio_da_troca_pedida(monkeypatch, transporte):
    ensaio = montar_o_jogo(monkeypatch, 4, transporte)
    coop, ausente, pediu = ensaio.coop, UNIQS[2], UNIQS[1]
    ensaio.mesa.levantar(ausente)
    for _ in range(3):
        ensaio.tique()
    nascidos = []
    descer, promover = coop._derrubar_para_renascer, coop._promote_player

    def repintar_de_fora() -> None:
        fio = threading.Thread(target=lambda: coop.sync(force=True))
        fio.start()
        fio.join(10)
        assert not fio.is_alive()

    def descer_com_a_repintura_ao_lado(chave, **resto) -> None:
        descer(chave, **resto)
        repintar_de_fora()

    def anotar(player) -> None:
        nascidos.append(player.identity)
        if threading.current_thread() is threading.main_thread():
            repintar_de_fora()
        promover(player)

    monkeypatch.setattr(coop, "_derrubar_para_renascer", descer_com_a_repintura_ao_lado)
    monkeypatch.setattr(coop, "_promote_player", anotar)
    _dar_o_numero_pela_tela(ensaio, pediu, 3)
    repintar_de_fora()
    assert not nascidos
    for _ in range(3):
        ensaio.tique()

    assert nascidos == [ausente, pediu] and coop.quem_espera_no_lugar() == {ausente}
    ensaio.mesa.sentar(ausente, transporte=VIAS_DO_JOGO[transporte][2])
    for _ in range(4):
        ensaio.tique()
    assert ensaio.o_jogo_ve() == {1: UNIQS[0], 2: ausente, 3: pediu, 4: UNIQS[3]}


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("ritmo", ["juntos", "no-meio-do-nascimento", "um-de-cada-vez", "o-posto-atrasa"])
@pytest.mark.parametrize("transporte", list(VIAS_DO_JOGO))
@pytest.mark.parametrize(
    ("quantos", "fora", "pedidos"),
    [
        (3, 1, [(2, 1), (3, 1)]), (4, 1, [(2, 1), (3, 4)]), (4, 1, [(3, 4), (4, 2)]),
        (4, 2, [(3, 2), (3, 4)]), (4, 2, [(1, 3), (4, 2)]), (4, 3, [(4, 3), (1, 2)]),
        (4, 1, [(3, 1), (4, 1)]),
    ],
)
def test_dois_numeros_trocados_em_seguida_com_um_controle_fora_valem_no_jogo(
    monkeypatch, quantos, fora, pedidos, transporte, ritmo
):
    ensaio = montar_o_jogo(monkeypatch, quantos, transporte)
    ausente = UNIQS[fora - 1]
    ensaio.mesa.levantar(ausente)
    for _ in range(3):
        ensaio.tique()
    fio = ensaio.daemon._fio_de_nascimento = _FioNaMao()
    if ritmo == "o-posto-atrasa" and fora != 1:
        ensaio.inst.seguir_o_numero_pedido = lambda _uniqs: False

    def nascem_todos() -> None:
        for _ in range(12):
            ensaio.tique()
            if fio.espera:
                fio.nasce_um()
        assert not fio.espera

    for quem, numero in pedidos:
        _dar_o_numero_pela_tela(ensaio, UNIQS[quem - 1], numero)
        if ritmo == "um-de-cada-vez":
            nascem_todos()
        elif ritmo == "no-meio-do-nascimento":
            ensaio.tique()
        elif ritmo == "o-posto-atrasa":
            ensaio.coop.sync(force=True)
    nascem_todos()
    ensaio.o_jogo_segue_a_tela()
    antes = {n: u for n, u in ensaio.o_jogo_ve().items() if u not in (None, ausente)}
    pads = {u: ensaio.vpad_de(u) for u in antes.values()}

    ensaio.mesa.sentar(ausente, transporte=VIAS_DO_JOGO[transporte][fora - 1])
    nascem_todos()
    ensaio.o_jogo_segue_a_tela()
    assert len(ensaio.o_jogo_ve()) == quantos
    assert {n: u for n, u in ensaio.o_jogo_ve().items() if u != ausente} == antes
    assert all(ensaio.vpad_de(u) is pad for u, pad in pads.items())


@pytest.mark.usefixtures("config_isolado")
@pytest.mark.parametrize("transporte", list(VIAS_DO_JOGO))
def test_o_um_que_saiu_e_perdeu_o_posto_guarda_o_lugar_com_a_calibracao_dele(
    monkeypatch, transporte
):
    ensaio = montar_o_jogo(monkeypatch, 3, transporte)
    um, dois, tres = UNIQS[:3]
    ensaio.vpad_do_p1.calibration_0x05 = b"a-do-um"
    ensaio.mesa.levantar(um)
    for _ in range(3):
        ensaio.tique()
    fio = ensaio.daemon._fio_de_nascimento = _FioNaMao()
    _dar_o_numero_pela_tela(ensaio, dois, 1)
    ensaio.tique()
    _dar_o_numero_pela_tela(ensaio, tres, 1)
    calibracoes = {}
    for _ in range(8):
        ensaio.tique()
        if fio.espera:
            kwargs = fio.espera[0][2]
            calibracoes[kwargs["identity"]] = kwargs["calibration_0x05"]
            fio.nasce_um()
    assert calibracoes[um] == b"a-do-um"
    assert ensaio.coop.quem_espera_no_lugar() == {um}

    ligados = []
    ligar = _LeitorDeSecundarioDoEnsaio.start
    monkeypatch.setattr(
        _LeitorDeSecundarioDoEnsaio, "start", lambda eu: ligados.append(eu.node) or ligar(eu))
    no = ensaio.mesa.sentar(um, transporte=VIAS_DO_JOGO[transporte][0])
    for _ in range(4):
        ensaio.tique()
    assert ligados == [no] and not ensaio.coop.quem_espera_no_lugar()
    assert ensaio.o_jogo_ve() == {1: tres, 2: um, 3: dois}


@pytest.mark.usefixtures("config_isolado")
def test_o_pad_que_nao_nasce_nao_segura_a_troca_de_lugares_para_sempre(monkeypatch):
    monkeypatch.setattr(coop_mod, "_O_PEDIDO_ESPERA_OS_PADS_S", 0.05)
    ensaio = montar_o_jogo(monkeypatch, 4)
    ensaio.mesa.levantar(UNIQS[2])
    for _ in range(3):
        ensaio.tique()
    fio = ensaio.daemon._fio_de_nascimento = _FioNaMao()
    _dar_o_numero_pela_tela(ensaio, UNIQS[1], 3)
    ensaio.tique()
    _dar_o_numero_pela_tela(ensaio, UNIQS[1], 4)
    ensaio.tique()
    assert fio.espera and ensaio.coop._renascem_ate is not None
    time.sleep(0.06)
    ensaio.tique()
    assert ensaio.coop._renascem_ate is None
