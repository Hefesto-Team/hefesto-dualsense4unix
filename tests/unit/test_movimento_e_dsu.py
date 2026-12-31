from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from hefesto_dualsense4unix.core.evdev_reader import MotionSensorReader, TouchpadReader
from hefesto_dualsense4unix.daemon.lifecycle import HUB_AUSENTE
from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub
import asyncio
import json
import sys
import pytest
from hefesto_dualsense4unix.core import roteador_de_movimento as rot
from hefesto_dualsense4unix.core.virtual_motion import REGISTRO
from hefesto_dualsense4unix.daemon import ipc_da_calibragem, ipc_handlers
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.profiles.schema import MatchAny, Profile
from hefesto_dualsense4unix.testing import FakeController
from tests.unit.apoio_a_mira_vale_nos_quatro import _Mesa
from tests.unit.apoio_a_mira_vale_nos_quatro import P1
from tests.unit.apoio_a_mira_vale_nos_quatro import P2
from tests.unit.apoio_a_mira_vale_nos_quatro import P3
from tests.unit.apoio_a_mira_vale_nos_quatro import P4
from tests.unit.apoio_a_mira_vale_nos_quatro import QUATRO
import re
from hefesto_dualsense4unix.interface import mesa_viva
from hefesto_dualsense4unix.interface.pacotes import Contexto
from hefesto_dualsense4unix.interface.pacotes import a08_conexoes
from hefesto_dualsense4unix.interface.pacotes import a10_perfis
from hefesto_dualsense4unix.interface.pacotes import a11_calibrar_sensores
from hefesto_dualsense4unix.interface.pacotes import pacote_da_pagina
from hefesto_dualsense4unix.interface.pacotes import perfil
from hefesto_dualsense4unix.profiles.loader import load_profile
from hefesto_dualsense4unix.profiles.loader import save_profile
from hefesto_dualsense4unix.profiles.schema import ControllerOverrides
from hefesto_dualsense4unix.profiles.schema import ProfileMovimentoConfig
from tests.unit.apoio_a_mira_por_movimento_na_tela import _P1
from tests.unit.apoio_a_mira_por_movimento_na_tela import _P2
from tests.unit.apoio_a_mira_por_movimento_na_tela import _P3
from tests.unit.apoio_a_mira_por_movimento_na_tela import _P4
from tests.unit.apoio_a_mira_por_movimento_na_tela import _mira_set
from tests.unit.apoio_a_mira_por_movimento_na_tela import _mesa_de_verdade  # noqa: F401
from tests.unit.apoio_a_mira_por_movimento_na_tela import _hub  # noqa: F401
from tests.unit import apoio_a_mira_por_movimento_na_tela as _apoio_a_mira_por_movimento_na_tela
from tests.unit.apoio_a_mira_por_movimento_na_tela import _servidor_com_perfil
from tests.unit.apoio_a_mira_por_movimento_na_tela import perfis  # noqa: F401
import calibrar
from hefesto_dualsense4unix.core import evdev_reader as er
from hefesto_dualsense4unix.integrations.o_que_o_jogo_ve import PELO_HEFESTO
from hefesto_dualsense4unix.interface.pacotes import a02_controles as a02
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from tests.unit.apoio_do_giro import tique_de
import contextlib
import socket
import struct
import time
import zlib
from collections.abc import Iterator
from hefesto_dualsense4unix.core import protocolo_dsu as dsu
from hefesto_dualsense4unix.daemon.sensor_hub import AmostraDoDsu
from hefesto_dualsense4unix.daemon.servidor_dsu import ServidorDsu
from hefesto_dualsense4unix.daemon.servidor_dsu import SlotDsu
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems.coop import _CHAVE_DO_P1
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager
from hefesto_dualsense4unix.daemon.subsystems.coop import _SecondaryPlayer
from hefesto_dualsense4unix.daemon.subsystems.dsu import montar_a_tabela
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.daemon import servidor_dsu as sd
from hefesto_dualsense4unix.daemon.subsystems import dsu as dsu_m8
from hefesto_dualsense4unix.utils.espera import prontos_ou_acordado
import ast
import os
from hefesto_dualsense4unix.core.ds_output_report import BT_INPUT_CRC_SEED
from hefesto_dualsense4unix.core.ds_output_report import bt_crc32
from hefesto_dualsense4unix.core.physical_report_reader import BUTTONS2_OFFSET
from hefesto_dualsense4unix.core.physical_report_reader import CONTADOR_DE_REPORT_OFFSET
from hefesto_dualsense4unix.core.physical_report_reader import INPUT_REPORT_BT_SIZE
from hefesto_dualsense4unix.core.physical_report_reader import MOTION_WINDOW_LEN
from hefesto_dualsense4unix.core.physical_report_reader import PhysicalReportReader
from hefesto_dualsense4unix.daemon.subsystems.gamepad import read_primary_calibration
from hefesto_dualsense4unix.integrations import uhid_gamepad as uhid
from hefesto_dualsense4unix.core.evdev_reader import DUALSENSE_GYRO_RES_PER_DEG_S
from evdev import ecodes
from hefesto_dualsense4unix.interface.cartao_do_controle import gyro_do_inputs
from hefesto_dualsense4unix.interface.cartao_do_controle import speaker_do_entry
from hefesto_dualsense4unix.interface.cartao_do_controle import touchpad_do_inputs
from hefesto_dualsense4unix.interface.sensores import posicao_normalizada
from hefesto_dualsense4unix.interface.sensores import texto_eixo
from hefesto_dualsense4unix.interface.sensores import texto_toques
from hefesto_dualsense4unix.interface.sensores import texto_volume
from hefesto_dualsense4unix.daemon.udp_server import UdpProtocol
from hefesto_dualsense4unix.daemon.udp_server import RateLimiter
from hefesto_dualsense4unix.daemon.udp_server import UdpHandler
from hefesto_dualsense4unix.daemon.udp_server import UdpServer
from hefesto_dualsense4unix.daemon.udp_server import parse_side
from hefesto_dualsense4unix.testing.fake_controller import FakeControllerCommand


class _Ecodes:
    EV_SYN = 0
    EV_KEY = 1
    EV_ABS = 3
    EV_MSC = 4
    SYN_REPORT = 0
    MSC_TIMESTAMP = 5
    ABS_X = 0
    ABS_Y = 1
    ABS_Z = 2
    ABS_RX = 3
    ABS_RY = 4
    ABS_RZ = 5
    ABS_MT_SLOT = 47
    ABS_MT_POSITION_X = 53
    ABS_MT_POSITION_Y = 54
    ABS_MT_TRACKING_ID = 57
    BTN_TOUCH = 330


def _ev(tipo: int, code: int, value: int) -> Any:
    return SimpleNamespace(type=tipo, code=code, value=value, sec=0, usec=0)


class _Relogio:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


class _LeitorDeVerdade:
    def __init__(self, real: Any) -> None:
        self.real = real
        self.parado = False
        self.grab_state = "off"
        self.grabs: list[bool] = []
        self.drenou: list[str] = []

    def start(self) -> bool:
        return True

    def stop(self) -> None:
        self.parado = True

    def set_grab(self, valor: bool) -> None:
        self.grabs.append(valor)
        self.grab_state = "held" if valor else "off"

    def consume_angulo(self) -> Any:
        self.drenou.append("consume_angulo")
        raise AssertionError("a amostra do DSU não drena o ângulo")

    def consume_motion(self) -> Any:
        self.drenou.append("consume_motion")
        raise AssertionError("a amostra do DSU não drena o cursor")

    def __getattr__(self, nome: str) -> Any:
        return getattr(self.real, nome)


def _toque_real() -> TouchpadReader:
    return TouchpadReader(device_path=Path("/dev/input/nao-existe"), acumular_movimento=False)


def _movimento_real() -> MotionSensorReader:
    return MotionSensorReader(device_path=Path("/dev/input/nao-existe"))


def _dedo(leitor: TouchpadReader, slot: int, ident: int, x: int | None, y: int | None) -> None:
    e = _Ecodes
    eventos = [(e.ABS_MT_SLOT, slot), (e.ABS_MT_TRACKING_ID, ident)]
    if x is not None:
        eventos.append((e.ABS_MT_POSITION_X, x))
    if y is not None:
        eventos.append((e.ABS_MT_POSITION_Y, y))
    for code, valor in eventos:
        leitor._handle_event(_ev(e.EV_ABS, code, valor), e)
    leitor._handle_event(_ev(e.EV_SYN, e.SYN_REPORT, 0), e)


def _hub_m1(
    relogio: _Relogio, *, motion: Any = None, touch: Any = None
) -> tuple[SensorHub, dict[str, _LeitorDeVerdade]]:
    criados: dict[str, _LeitorDeVerdade] = {}

    def fabrica(tipo: str, real: Any) -> Any:
        def _cria(uniq: str, _node: Any) -> Any:
            leitor = _LeitorDeVerdade(real)
            criados[tipo] = leitor
            return leitor

        return _cria

    hub = SensorHub(
        motion_factory=fabrica("motion", motion or _movimento_real()),
        touch_factory=fabrica("touchpad", touch or _toque_real()),
        descobrir_motion=lambda: {"aa": "/dev/input/event9"},
        descobrir_touch=lambda: {"aa": "/dev/input/event10"},
        relogio=relogio,
        auto_manutencao=False,
    )
    hub._watch = SimpleNamespace(poll=lambda: False)
    hub._sensores_desligados = lambda mudou=False: set()  # type: ignore[method-assign]
    return hub, criados


def test_sem_leitor_a_amostra_e_none() -> None:
    hub, _ = _hub_m1(_Relogio())

    assert hub.amostra_do_dsu("aa") is None


def test_dois_toques_seguidos_no_mesmo_x_aparecem_os_dois() -> None:
    toque = _toque_real()
    hub, _ = _hub_m1(_Relogio(), touch=toque)
    hub.amostra_do_dsu("aa")
    hub.reconciliar()

    _dedo(toque, 0, 7, 900, 300)
    primeiro = hub.amostra_do_dsu("aa")
    _dedo(toque, 0, -1, None, None)
    _dedo(toque, 0, 8, None, 301)
    segundo = hub.amostra_do_dsu("aa")

    assert primeiro is not None and segundo is not None
    assert [(p.x, p.y, p.identidade) for p in primeiro.toques] == [(900, 300, 7)]
    assert [(p.x, p.y, p.identidade) for p in segundo.toques] == [(900, 301, 8)]


def test_o_movimento_que_levanta_nao_derruba_o_toque() -> None:
    class _Quebrado:
        def amostra_do_movimento(self) -> Any:
            raise RuntimeError("node sumiu")

    toque = _toque_real()
    hub, _ = _hub_m1(_Relogio(), motion=_Quebrado(), touch=toque)
    hub.amostra_do_dsu("aa")
    hub.reconciliar()
    _dedo(toque, 0, 7, 10, 20)

    amostra = hub.amostra_do_dsu("aa")

    assert amostra is not None
    assert amostra.com_toque and not amostra.com_movimento
    assert [(p.x, p.y) for p in amostra.toques] == [(10, 20)]


def test_o_toque_que_levanta_nao_derruba_o_movimento_e_sem_nenhum_e_none() -> None:
    class _ToqueQuebrado:
        def touch_state(self) -> Any:
            raise RuntimeError("node sumiu")

    class _MovimentoQuebrado:
        def amostra_do_movimento(self) -> Any:
            raise RuntimeError("node sumiu")

    hub, _ = _hub_m1(_Relogio(), touch=_ToqueQuebrado())
    hub.amostra_do_dsu("aa")
    hub.reconciliar()
    amostra = hub.amostra_do_dsu("aa")
    assert amostra is not None and amostra.com_movimento and not amostra.com_toque

    hub2, _ = _hub_m1(_Relogio(), motion=_MovimentoQuebrado(), touch=_ToqueQuebrado())
    hub2.amostra_do_dsu("aa")
    hub2.reconciliar()
    assert hub2.amostra_do_dsu("aa") is None


def test_a_amostra_mantem_o_leitor_vivo_e_cinco_segundos_sem_pedido_o_matam() -> None:
    relogio = _Relogio()
    hub, criados = _hub_m1(relogio)
    hub.amostra_do_dsu("aa")
    hub.reconciliar()
    assert not criados["motion"].parado

    for _ in range(12):
        relogio.agora += 0.5
        assert hub.amostra_do_dsu("aa") is not None
        hub.reconciliar()
    assert not criados["motion"].parado, "o pedido tem de renovar a demanda"

    relogio.agora += 5.5
    hub.reconciliar()
    assert criados["motion"].parado and criados["touchpad"].parado


def test_a_amostra_nao_drena_nada() -> None:
    relogio = _Relogio()
    hub, criados = _hub_m1(relogio)
    hub.amostra_do_dsu("aa")
    hub.reconciliar()

    for _ in range(3):
        hub.amostra_do_dsu("aa")

    assert criados["motion"].drenou == [] and criados["touchpad"].drenou == []


def test_o_carimbo_atravessa_a_volta_do_u32_e_a_epoca_sobe_na_reabertura() -> None:
    leitor = _movimento_real()
    dev = SimpleNamespace(absinfo=lambda code: (_ for _ in ()).throw(OSError("sem node")))
    leitor._on_device_opened(dev)
    assert leitor.amostra_do_movimento().carimbo_us is None
    primeira = leitor.amostra_do_movimento().epoca

    for valor in (0xFFFFFFF0, 0xFFFFFFF8, 0x00000008):
        leitor._handle_event(_ev(_Ecodes.EV_MSC, _Ecodes.MSC_TIMESTAMP, valor), _Ecodes)
    assert leitor.amostra_do_movimento().carimbo_us == 0xFFFFFFF0 + 8 + 16

    leitor._on_device_opened(dev)
    depois = leitor.amostra_do_movimento()
    assert depois.epoca == primeira + 1
    assert depois.carimbo_us is None


def test_o_carimbo_negativo_do_evdev_e_lido_como_u32() -> None:
    leitor = _movimento_real()
    leitor._handle_event(_ev(_Ecodes.EV_MSC, _Ecodes.MSC_TIMESTAMP, -16), _Ecodes)
    leitor._handle_event(_ev(_Ecodes.EV_MSC, _Ecodes.MSC_TIMESTAMP, 16), _Ecodes)

    assert leitor.amostra_do_movimento().carimbo_us == (0xFFFFFFF0) + 32


def test_o_hub_ausente_responde_none() -> None:
    assert HUB_AUSENTE.amostra_do_dsu("aa") is None  # type: ignore[func-returns-value]
    HUB_AUSENTE.segurar_o_dedo("aa")


def test_segurar_o_dedo_grava_o_nó_do_touchpad_e_solta_ao_vencer_o_prazo() -> None:
    relogio = _Relogio()
    hub, criados = _hub_m1(relogio)

    hub.segurar_o_dedo("aa")
    hub.reconciliar()
    assert criados["touchpad"].grabs == [True]
    assert "motion" not in criados

    relogio.agora += 4.0
    hub.segurar_o_dedo("aa")
    relogio.agora += 4.0
    hub.reconciliar()
    assert criados["touchpad"].grabs == [True], "renovado, segue segurado"

    relogio.agora += 5.5
    hub.reconciliar()
    assert criados["touchpad"].parado, "sem demanda, o leitor fecha e o fd solta o grab"


def test_o_prazo_vencido_solta_o_grab_com_o_leitor_vivo() -> None:
    relogio = _Relogio()
    hub, criados = _hub_m1(relogio)
    hub.amostra_do_dsu("aa")
    hub.segurar_o_dedo("aa")
    hub.reconciliar()
    assert criados["touchpad"].grabs == [True]

    for _ in range(4):
        relogio.agora += 2.0
        hub.amostra_do_dsu("aa")
        hub.reconciliar()

    assert not criados["touchpad"].parado
    assert criados["touchpad"].grabs == [True, False]


def test_o_grab_do_movimento_e_o_do_toque_sao_independentes() -> None:
    relogio = _Relogio()
    hub, criados = _hub_m1(relogio)
    hub._sensores_desligados = lambda mudou=False: {"aa"}  # type: ignore[method-assign]
    hub.amostra_do_dsu("aa")
    hub.segurar_o_dedo("aa")
    hub.reconciliar()
    assert criados["motion"].grabs == [True]
    assert criados["touchpad"].grabs == [True]

    hub._sensores_desligados = lambda mudou=False: set()  # type: ignore[method-assign]
    relogio.agora += 1.0
    hub.amostra_do_dsu("aa")
    hub.segurar_o_dedo("aa")
    hub.reconciliar()
    assert criados["motion"].grabs == [True, False], "o movimento solta sozinho"
    assert criados["touchpad"].grabs == [True], "e o toque segue segurado"

    hub._sensores_desligados = lambda mudou=False: {"aa"}  # type: ignore[method-assign]
    relogio.agora += 5.5
    hub.amostra_do_dsu("aa")
    hub.reconciliar()
    assert criados["motion"].grabs == [True, False, True]
    assert criados["touchpad"].grabs[-1] is False, "o prazo do toque venceu sem o pedido"


def test_o_stop_all_solta_tudo() -> None:
    hub, criados = _hub_m1(_Relogio())
    hub.amostra_do_dsu("aa")
    hub.segurar_o_dedo("aa")
    hub.reconciliar()

    hub.stop_all()

    assert criados["motion"].parado and criados["touchpad"].parado
    assert hub._dedo_segurado == {}


sys.path.insert(0, str(Path(__file__).resolve().parents[2]
                       / "src" / "hefesto_dualsense4unix" / "interface"))


_DIR = rot.DESTINO_ANALOGICO_DIREITO


_EM_PE = (0.0, 1.0, 0.0)


_PASSO = 0.02


_A_ESQUERDA = (0.0, 120.0, 0.0)


_PARA_CIMA = (120.0, 0.0, 0.0)


_QUIETO = (0.0, 0.0, 0.0)


def _gesto(*giros: tuple[float, float, float]) -> list[Any]:
    return [(giro, _EM_PE) for giro in giros for _ in range(30)]


def _a_conta(estados: dict[str, str]) -> str:
    import pacotes.a11_calibrar_sensores as a11

    mesa = [{"pref": f"p{n}", "jogador": n} for n in range(1, len(estados) + 1)]
    colunas = {f"p{n}": {a11.CAMPO_DO_ZERO: estados[f"P{n}"]} for n in range(1, len(estados) + 1)}
    return a11._a_conta_ou_a_falha(mesa, colunas)


def test_o_mexeu_chega_a_tela_com_o_que_fazer() -> None:
    import calibrar

    frase = _a_conta({"P1": "pronto", "P2": "mexeu", "P3": "pronto", "P4": "mexeu"})
    assert frase == f"P2, P4: {calibrar.O_QUE_FAZER_QUANDO_MEXEU}"
    assert _a_conta({"P1": "pronto", "P2": "pronto"}) == calibrar.contagem(2)


def test_o_arquivo_com_gravidade_carrega_e_o_campo_nao_volta() -> None:
    dono = SimpleNamespace()
    antigo = {"aabbcc000002": {"giro": [0.1, 0.2, 0.3], "gravidade": [0.0, 1.0, 0.0]}}
    assert rot.carregar_os_zeros(dono, antigo) == 1
    assert rot.zero_de(dono, P2).giro == (0.1, 0.2, 0.3)  # type: ignore[union-attr]
    assert "gravidade" not in json.dumps(rot.zeros_para_gravar(dono))


@pytest.mark.parametrize(
    ("giros", "arranjo", "esperado"),
    [
        ((_A_ESQUERDA, _PARA_CIMA), {}, ("bateu", "bateu", "bateu")),
        ((_PARA_CIMA, _A_ESQUERDA), {}, ("bateu", "bateu", "bateu")),
        (((0.0, -120.0, 0.0), _PARA_CIMA), {}, ("contrario", "contrario", "bateu")),
        ((_A_ESQUERDA, (-120.0, 0.0, 0.0)), {}, ("contrario", "bateu", "contrario")),
        ((_A_ESQUERDA, _QUIETO), {}, ("parado", "bateu", "parado")),
        ((_QUIETO,), {}, ("parado", "parado", "parado")),
        ((_A_ESQUERDA, _PARA_CIMA), {"inverter_horizontal": True},
         ("contrario", "contrario", "bateu")),
        ((_A_ESQUERDA, _PARA_CIMA), {"inverter_vertical": True},
         ("contrario", "bateu", "contrario")),
    ],
)
def test_o_sinal_diz_se_o_gesto_leva_o_analogico_para_o_lado_certo(
    giros: tuple[Any, ...], arranjo: dict[str, Any], esperado: tuple[str, str, str]
) -> None:
    veredito = rot.conferir_o_sinal(_gesto(*giros), rot.ArranjoDeMovimento(**arranjo), _PASSO)
    assert (veredito["estado"], veredito["horizontal"], veredito["vertical"]) == esperado


def test_ir_e_voltar_vale_pelo_primeiro_sentido() -> None:
    ida_e_volta = _gesto(_A_ESQUERDA, (0.0, -120.0, 0.0), _PARA_CIMA)
    assert rot.conferir_o_sinal(ida_e_volta, rot.ArranjoDeMovimento(), _PASSO)["estado"] == "bateu"


@pytest.fixture
def perfis_m2(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    alvo = tmp_path / "profiles"
    alvo.mkdir()

    def _dir(ensure: bool = False) -> Path:
        return alvo

    monkeypatch.setattr(loader, "profiles_dir", _dir)
    return alvo


class _RelogioM2:
    def __init__(self) -> None:
        self.agora = 500.0

    def monotonic(self) -> float:
        return self.agora


@pytest.fixture
def relogio(monkeypatch: pytest.MonkeyPatch) -> _RelogioM2:
    certo = _RelogioM2()
    monkeypatch.setattr(ipc_handlers, "time", certo)
    monkeypatch.setattr(ipc_da_calibragem, "time", certo)
    REGISTRO.definir_jogo(True)
    yield certo  # type: ignore[misc]
    REGISTRO.definir_jogo(False)


def _servidor(tmp_path: Path) -> IpcServer:
    loader.save_profile(Profile(name="Ensaio", match=MatchAny(type="any")))
    controle = FakeController(transport="usb")  # type: ignore[arg-type]
    controle.primary_uniq = P1  # type: ignore[attr-defined]
    daemon = Daemon(controller=controle)
    gerente = ProfileManager(controller=controle, store=daemon.store)
    servidor = IpcServer(
        controller=controle, store=daemon.store, profile_manager=gerente,
        socket_path=tmp_path / "c.sock", daemon=daemon,
    )
    daemon.store.set_active_profile("Ensaio")
    return servidor


def _pede(servidor: IpcServer, metodo: str, **params: Any) -> dict[str, Any]:
    return asyncio.run(servidor._handlers[metodo](params))  # type: ignore[arg-type]


def test_a_rampa_grava_o_piso_so_na_peca_que_mediu(
    perfis_m2: Path, tmp_path: Path, relogio: _RelogioM2
) -> None:
    servidor = _servidor(tmp_path)
    for uniq in (P2, P3):
        _pede(servidor, "mira.set", uniq=uniq, ligada=True)
    assert _pede(servidor, "motion.rampa", uniq=P3, pedido="comecar")["status"] == "subindo"
    relogio.agora += rot.TEMPO_DA_RAMPA_S / 2
    corpo = _pede(servidor, "motion.rampa", uniq=P3, pedido="andou")
    assert corpo["status"] == "ok" and corpo["piso"] == pytest.approx(rot.TETO_DA_RAMPA / 2)
    pecas = loader.load_profile("Ensaio").controllers
    assert pecas["aabbcc000003"].movimento.piso == pytest.approx(rot.TETO_DA_RAMPA / 2)
    assert "piso" not in pecas["aabbcc000002"].movimento.model_fields_set
    assert rot.rampa_agora(servidor.store, P3, relogio.agora) is None


@pytest.mark.parametrize(
    ("caso", "esperado"), [("nativo", "nativo"), ("sem_jogo", "sem_jogo"), ("sem_mira", "sem_mira")]
)
def test_a_rampa_recusa_sem_gravar(
    perfis_m2: Path, tmp_path: Path, relogio: _RelogioM2, monkeypatch: pytest.MonkeyPatch,
    caso: str, esperado: str,
) -> None:
    servidor = _servidor(tmp_path)
    if caso != "sem_mira":
        _pede(servidor, "mira.set", uniq=P2, ligada=True)
    if caso == "nativo":
        monkeypatch.setattr(servidor.daemon, "is_native_mode", lambda: True)
    if caso == "sem_jogo":
        REGISTRO.definir_jogo(False)
    assert _pede(servidor, "motion.rampa", uniq=P2, pedido="comecar")["status"] == esperado
    assert rot.rampa_agora(servidor.store, P2, relogio.agora) is None


def test_ninguem_disse_que_andou_a_rampa_some_sem_gravar(
    perfis_m2: Path, tmp_path: Path, relogio: _RelogioM2
) -> None:
    servidor = _servidor(tmp_path)
    _pede(servidor, "mira.set", uniq=P2, ligada=True)
    _pede(servidor, "motion.rampa", uniq=P2, pedido="comecar")
    relogio.agora += rot.TEMPO_DA_RAMPA_S + 0.1
    assert _pede(servidor, "motion.rampa", uniq=P2, pedido="andou")["status"] == "parada"
    assert "piso" not in loader.load_profile("Ensaio").controllers[
        "aabbcc000002"].movimento.model_fields_set


def test_o_estado_diz_o_sinal_e_a_rampa_de_cada_um(
    perfis_m2: Path, tmp_path: Path, relogio: _RelogioM2
) -> None:
    servidor = _servidor(tmp_path)
    _pede(servidor, "mira.set", uniq=P2, ligada=True)
    _pede(servidor, "motion.rampa", uniq=P2, pedido="comecar")
    servidor._estados_do_sinal()["aabbcc000002"] = {"estado": "contrario"}
    entradas: list[dict[str, Any]] = [{"uniq": P2}, {"uniq": P3}, {"uniq": ""}]
    relogio.agora += 1.0
    servidor._merge_passos_da_calibrar(entradas)
    assert entradas[0]["sinal"]["estado"] == "contrario" and entradas[0]["rampa"]["subindo"]
    assert entradas[1]["sinal"]["estado"] == "nao_medido" and not entradas[1]["rampa"]["subindo"]
    assert entradas[2]["sinal"] is None and entradas[2]["rampa"] is None


@pytest.mark.parametrize("transporte", ["usb", "bt"])
@pytest.mark.parametrize("quem", QUATRO)
def test_a_rampa_sai_so_no_pad_daquele_jogador(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, transporte: str, quem: str
) -> None:
    pecas = {uniq: {"destino": _DIR} for uniq in QUATRO}
    mesa = _Mesa(monkeypatch, tmp_path, transporte, pecas)
    rot.comecar_a_rampa(mesa.daemon.store, quem, mesa.relogio.agora)
    mesa.segundos(rot.TEMPO_DA_RAMPA_S / 2)
    for uniq, pad in mesa.pads.items():
        if uniq == quem:
            assert pad.analog[-1]["rx"] > 128 and pad.analog[-1]["ry"] == 128
        else:
            assert pad.centro(), f"a rampa de {quem} andou o pad de {uniq}"
    mesa.segundos(rot.TEMPO_DA_RAMPA_S / 2 + 0.05)
    assert mesa.pads[quem].centro(), "a rampa não soltou o analógico no prazo"


def test_a_rampa_sobe_no_analogico_do_lado_da_peca(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mesa = _Mesa(monkeypatch, tmp_path, "bt", {P3: {"destino": "analogico_esquerdo"}})
    rot.comecar_a_rampa(mesa.daemon.store, P3, mesa.relogio.agora)
    mesa.segundos(rot.TEMPO_DA_RAMPA_S / 2)
    assert mesa.pads[P3].analog[-1]["lx"] > 128
    assert mesa.pads[P3].analog[-1]["rx"] == 128


def test_a_rampa_ignora_o_gatilho_e_a_peca_parada(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    pecas = {P4: {"destino": _DIR, "gatilho": "l2"}}
    mesa = _Mesa(monkeypatch, tmp_path, "bt", pecas)
    mesa.segundos(rot.TEMPO_DO_PARADO_S + 0.1)
    rot.comecar_a_rampa(mesa.daemon.store, P4, mesa.relogio.agora)
    mesa.segundos(1.0)
    assert mesa.pads[P4].analog[-1]["rx"] > 128


def test_o_sinal_mede_a_peca_e_nao_grava_nada(
    perfis_m2: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    servidor = _servidor(tmp_path)
    monkeypatch.setattr(rot, "SEGUNDOS_DO_SINAL", 0.4)
    monkeypatch.setattr(servidor, "_INTERVALO_DO_ZERO_S", 0.02, raising=False)

    class _Hub:
        def velocidade_do_movimento(self, uniq: str) -> tuple[float, float, float]:
            return (200.0, -200.0, 0.0) if uniq == P2 else _QUIETO

        def aceleracao_do_movimento(self, uniq: str) -> tuple[float, float, float]:
            return _EM_PE

    servidor._sensor_hub = _Hub()  # type: ignore[assignment]

    async def medir() -> None:
        for uniq in (P2, P3):
            await servidor._handlers["motion.sinal"]({"uniq": uniq})
        await asyncio.gather(*servidor._medidas_do_sinal_em_voo)

    asyncio.run(medir())
    estados = servidor._estados_do_sinal()
    assert estados["aabbcc000002"] == {
        "estado": "contrario", "horizontal": "contrario", "vertical": "bateu"}
    assert estados["aabbcc000003"]["estado"] == "parado"
    assert not loader.load_profile("Ensaio").controllers, "o sinal contrário gravou sozinho"


@pytest.mark.parametrize(
    "pedido",
    [{"piso": 1.5}, {"piso": -0.1}, {"piso": True}, {"velocidade_do_jogo": 0},
     {"velocidade_do_jogo": 2001}, {"sensibilidade_h": 11}, {"sensibilidade_v": -1},
     {"sensibilidade": 6}],
)
def test_o_numero_fora_da_faixa_recusa(
    perfis_m2: Path, tmp_path: Path, pedido: dict[str, Any]
) -> None:
    with pytest.raises(ValueError, match=r"mira\.set"):
        _pede(_servidor(tmp_path), "mira.set", uniq=P2, **pedido)
    assert not loader.load_profile("Ensaio").controllers


def test_o_sensibilidade_velho_saiu_do_mira_set(perfis_m2: Path, tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=r"não conhece \['sensibilidade'\]"):
        _pede(_servidor(tmp_path), "mira.set", uniq=P2, sensibilidade=12)
    assert not loader.load_profile("Ensaio").controllers


def test_o_inverter_apaga_o_veredito_que_ele_acabou_de_mudar(
    perfis_m2: Path, tmp_path: Path
) -> None:
    servidor = _servidor(tmp_path)
    estados = servidor._estados_do_sinal()
    estados["aabbcc000002"] = {"estado": "contrario"}
    estados["aabbcc000003"] = {"estado": "contrario"}
    asyncio.run(servidor._handlers["mira.set"]({"uniq": P2, "inverter_horizontal": True}))
    assert "aabbcc000002" not in estados
    assert estados["aabbcc000003"] == {"estado": "contrario"}, "o de outro controle fica"
    estados["aabbcc000002"] = {"estado": "bateu"}
    asyncio.run(servidor._handlers["mira.set"]({"uniq": P2, "sensibilidade_h": 7}))
    assert estados["aabbcc000002"] == {"estado": "bateu"}, "só o inverter muda o sentido"


_DA_CALIBRAGEM = (
    "_estados_do_zero",
    "_handle_motion_calibrate",
    "_medir_o_zero",
    "_merge_zero",
    "_estados_do_sinal",
    "_esquecer_o_sinal",
    "_handle_motion_sinal",
    "_medir_o_sinal",
    "_handle_motion_rampa",
    "_merge_passos_da_calibrar",
)


def test_a_calibragem_mora_no_modulo_dela_e_o_servidor_a_herda():
    for nome in _DA_CALIBRAGEM:
        assert nome in vars(ipc_da_calibragem.IpcDaCalibragemMixin), nome
        assert nome not in vars(ipc_handlers.IpcHandlersMixin), nome
        assert callable(getattr(IpcServer, nome)), nome
    assert issubclass(IpcServer, ipc_da_calibragem.IpcDaCalibragemMixin)


def test_o_ipc_handlers_encolheu_e_nao_volta_a_crescer():
    linhas = len(Path(ipc_handlers.__file__).read_text(encoding="utf-8").splitlines())
    assert linhas <= 5978, f"ipc_handlers.py tem {linhas} linhas: o que entrou tem módulo próprio?"


_registro_limpo = pytest.fixture(name="_registro_limpo")(_apoio_a_mira_por_movimento_na_tela._registro_limpo.__wrapped__)


RAIZ = Path(__file__).resolve().parents[2]




UNIQS = (_P1, _P2, _P3, _P4)


CHAVE = {u: u.replace(":", "") for u in UNIQS}


ORDEM_DO_DAEMON = (_P3, _P1, _P4, _P2)


class _PonteDoServidor:
    def __init__(self, servidor: IpcServer) -> None:
        self.servidor = servidor
        self.respostas: list[dict[str, Any]] = []

    def mira_set_detalhado(self, **kw: Any) -> dict[str, Any]:
        corpo = _mira_set(self.servidor, **kw)
        self.respostas.append(corpo)
        return corpo


def _estado(servidor: IpcServer, transportes: tuple[str, ...] = ("usb", "bt", "bt", "bt"),
            *, nativo: bool = False) -> dict[str, Any]:
    entradas: list[dict[str, Any]] = []
    for uniq in ORDEM_DO_DAEMON:
        n = UNIQS.index(uniq) + 1
        entradas.append({"uniq": uniq, "connected": True, "player": n, "player_slot": n,
                         "transport": transportes[n - 1], "battery_pct": 90,
                         "is_primary": n == 1, "inputs": {}})
    servidor._merge_mira(entradas)
    return {"active_profile": servidor.store.active_profile, "native_mode": nativo,
            "controllers": entradas}


def _ctx(state: dict[str, Any]) -> Contexto:
    mesa = mesa_viva.mesa_do_estado(state, {})
    conectados = [c for c in state["controllers"] if c.get("connected")]
    return Contexto(state=state, mesa=mesa, conectados=conectados, estados={})


def _gestos_para_o_p3(servidor: IpcServer, uniq: str = _P3, *, anda: tuple[int, int] = (8, 3),
                      tremor: int = 7, segurar: str = "l2",
                      inverter: tuple[str, ...] = ("lado",)) -> _PonteDoServidor:
    ponte = _PonteDoServidor(servidor)
    ctx = _ctx(_estado(servidor))
    a11_calibrar_sensores.mira_sensibilidade_h(ctx, {"uniq": uniq, "valor": str(anda[0])}, ponte)
    a11_calibrar_sensores.mira_sensibilidade_v(ctx, {"uniq": uniq, "valor": str(anda[1])}, ponte)
    a11_calibrar_sensores.mira_tremor(ctx, {"uniq": uniq, "valor": str(tremor)}, ponte)
    a11_calibrar_sensores.mira_segurar(ctx, {"uniq": uniq, "valor": segurar}, ponte)
    for lado in inverter:
        ctx = _ctx(_estado(servidor))
        a11_calibrar_sensores.mira_inverter(ctx, {"uniq": uniq, "inverter": lado}, ponte)
    return ponte


def _lado_a_lado(ctx: Contexto, uniq: str) -> dict[str, Any]:
    pref = next(m["pref"] for m in ctx.mesa if m["uniq"] == uniq)
    cal = (pacote_da_pagina(a11_calibrar_sensores.PAGINA, ctx) or {})["colunas"][pref]
    return {"calibrar": cal}


def _a_perfis(ctx: Contexto, uniq: str) -> str:
    a10_perfis._ESCOLHIDO = ""  # type: ignore[attr-defined]
    fora = a10_perfis.pacote(ctx)
    largura = len(a10_perfis.SECOES_DA_COLUNA)
    linhas = list(zip(*[iter(fora["guarda.dica"])] * largura, strict=False))
    posicao = [m["uniq"] for m in ctx.mesa].index(uniq)
    return str(linhas[posicao][a10_perfis.SECOES_DA_COLUNA.index("movimento")])


def _inteiro(anda: tuple[int, int], tremor: int, segurar: str,
             lados: tuple[str, ...] = ()) -> str:
    eixos = ", ".join(f"{rotulo.lower()} {n}" for (_g, rotulo, _c, _d), n
                      in zip(calibrar.EIXOS_DA_MIRA, anda, strict=True))
    partes = [f"{calibrar.ROTULO_SENSIBILIDADE}: {eixos}",
              f"{calibrar.ROTULO_TREMOR}: {tremor} {calibrar.UNIDADE_DO_TREMOR}",
              f"{calibrar.ROTULO_SEGURAR}: {segurar}"]
    if lados:
        partes.append(f"{calibrar.ROTULO_INVERTER}: {', '.join(lados)}")
    return " • ".join(partes)


def _confere_as_quatro(ctx: Contexto, uniq: str, anda: tuple[int, int], tremor: int, segurar: str,
                       lados: tuple[str, ...] = (), gatilho: str | None = None,
                       ) -> None:
    lido = _lado_a_lado(ctx, uniq)
    cal = lido["calibrar"]
    assert (cal["mira-sensibilidade-h-num"], cal["mira-sensibilidade-v-num"]) == (
        str(anda[0]), str(anda[1])), cal
    assert cal["mira-tremor-num"] == str(tremor), cal
    assert cal["mira-segurar"] == (gatilho or calibrar.SEMPRE), cal
    inteiro = _inteiro(anda, tremor, segurar, lados)
    assert _a_perfis(ctx, uniq) == inteiro


@pytest.mark.usefixtures("_registro_limpo")
@pytest.mark.parametrize("transportes", [("usb",) * 4, ("bt",) * 4, ("usb", "bt", "bt", "usb")])
def test_mudar_na_calibrar_e_ler_nas_outras_tres(
        perfis: Path, tmp_path: Path, transportes: tuple[str, ...]) -> None:
    servidor = _servidor_com_perfil(tmp_path)
    for uniq in UNIQS:
        _mira_set(servidor, uniq=uniq, ligada=True)
    _gestos_para_o_p3(servidor)
    ctx = _ctx(_estado(servidor, transportes))
    _confere_as_quatro(ctx, _P3, (8, 3), 7, "L2", ("esquerda e direita",), gatilho="l2")
    for outro in (_P1, _P2, _P4):
        _confere_as_quatro(ctx, outro, (calibrar.EIXO_DA_MIRA[2],) * 2, calibrar.TREMOR[2],
                           calibrar.ROTULO_SEMPRE)


@pytest.mark.usefixtures("_registro_limpo")
def test_cada_um_dos_quatro_lugares_diz_o_proprio(perfis: Path, tmp_path: Path) -> None:
    servidor = _servidor_com_perfil(tmp_path)
    por_lugar = {_P1: ((2, 9), 11), _P2: ((4, 0), 13), _P3: ((8, 3), 7), _P4: ((10, 1), 40)}
    for uniq, (anda, tremor) in por_lugar.items():
        _mira_set(servidor, uniq=uniq, ligada=True)
        _gestos_para_o_p3(servidor, uniq, anda=anda, tremor=tremor, segurar=calibrar.SEMPRE,
                          inverter=())
    ctx = _ctx(_estado(servidor))
    for uniq, (anda, tremor) in por_lugar.items():
        _confere_as_quatro(ctx, uniq, anda, tremor, calibrar.ROTULO_SEMPRE)


@pytest.mark.usefixtures("_registro_limpo")
def test_mudar_de_novo_chega_no_tique_seguinte_sem_reabrir(perfis: Path, tmp_path: Path) -> None:
    servidor = _servidor_com_perfil(tmp_path)
    _mira_set(servidor, uniq=_P3, ligada=True)
    _gestos_para_o_p3(servidor, inverter=())
    _confere_as_quatro(_ctx(_estado(servidor)), _P3, (8, 3), 7, "L2", gatilho="l2")
    _mira_set(servidor, uniq=_P3, sensibilidade_h=4)
    _confere_as_quatro(_ctx(_estado(servidor)), _P3, (4, 3), 7, "L2", gatilho="l2")


@pytest.mark.usefixtures("_registro_limpo")
def test_o_chip_apagado_nao_afirma_a_mira_nas_outras_abas(perfis: Path, tmp_path: Path) -> None:
    servidor = _servidor_com_perfil(tmp_path)
    _mira_set(servidor, uniq=_P3, ligada=False, sensibilidade_h=8)
    ctx = _ctx(_estado(servidor))
    lido = _lado_a_lado(ctx, _P3)
    assert lido["calibrar"]["mira-sensibilidade-h-num"] == "8"
    assert "est-mira" not in a08_conexoes.pacote(ctx)["colunas"][_P3]


@pytest.mark.usefixtures("_registro_limpo")
def test_no_nativo_os_numeros_gravam_e_as_abas_dizem_o_chip_cinza(
        perfis: Path, tmp_path: Path) -> None:

    servidor = _servidor_com_perfil(tmp_path)
    _mira_set(servidor, uniq=_P3, ligada=True)
    servidor.daemon._native_mode = True
    corpo = _mira_set(servidor, uniq=_P3, sensibilidade_v=8)
    assert corpo["gravado"] is True
    ctx = _ctx(_estado(servidor, nativo=True))
    lido = _lado_a_lado(ctx, _P3)
    assert lido["calibrar"]["mira-sensibilidade-v-num"] == "8"


def _enderecos(pagina: str) -> set[str]:
    doc = (RAIZ / "src/hefesto_dualsense4unix/interface/paginas" / pagina).read_text(encoding="utf-8")
    return set(re.findall(r'data-(?:campo|hef)="([^"]+)"', doc))


@pytest.mark.usefixtures("_registro_limpo")
def test_o_endereco_existe_dos_dois_lados(perfis: Path, tmp_path: Path) -> None:
    servidor = _servidor_com_perfil(tmp_path)
    _mira_set(servidor, uniq=_P3, ligada=True)
    ctx = _ctx(_estado(servidor))
    lido = _lado_a_lado(ctx, _P3)
    novos = {"calibrar-sensores.html": {"perfil", "mira-sensibilidade-h-num",
                                        "mira-sensibilidade-v-num", "mira-tremor-num"},
             "10-perfis.html": {"guarda.dica"}}
    for pagina, campos in novos.items():
        faltam = campos - _enderecos(pagina)
        assert not faltam, f"{pagina}: o pacote emite e a página não tem onde pintar: {faltam}"
    assert set(lido) == {"calibrar"}
    assert "est-mira" not in a08_conexoes.pacote(ctx)["colunas"][_P3]
    assert "est-mira" not in _enderecos("08-conexoes.html")


def _grava_perfil(nome: str, **anda_por_peca: tuple[int, int]) -> Profile:
    perfil_novo = Profile(
        name=nome, match=MatchAny(type="any"),
        controllers={CHAVE[u]: ControllerOverrides(movimento=ProfileMovimentoConfig(
            destino="analogico_direito", sensibilidade_h=n[0], sensibilidade_v=n[1]))
            for u, n in ((_P3, anda_por_peca.get("p3")),
                         (_P4, anda_por_peca.get("p4"))) if n is not None})
    save_profile(perfil_novo)
    return perfil_novo


def _troca_para(servidor: IpcServer, nome: str) -> None:
    corpo = asyncio.run(servidor._handlers["profile.switch"]({"name": nome}))
    assert corpo.get("status", "ok") == "ok", corpo


@pytest.mark.usefixtures("_registro_limpo")
def test_trocar_de_perfil_troca_os_numeros_nas_quatro(perfis: Path, tmp_path: Path) -> None:
    servidor = _servidor_com_perfil(tmp_path)
    _grava_perfil("Perfil A", p3=(8, 3))
    _grava_perfil("Perfil B", p3=(4, 6), p4=(10, 0))
    tremor, sempre = calibrar.TREMOR[2], calibrar.ROTULO_SEMPRE
    anda0 = (calibrar.EIXO_DA_MIRA[2],) * 2
    for nome, p3, p4 in (("Perfil B", (4, 6), (10, 0)), ("Perfil A", (8, 3), None),
                         ("Perfil B", (4, 6), (10, 0))):
        _troca_para(servidor, nome)
        ctx = _ctx(_estado(servidor))
        assert perfil.nome_do_ativo(ctx.state) == nome
        _confere_as_quatro(ctx, _P3, p3, tremor, sempre)
        _confere_as_quatro(ctx, _P4, p4 or anda0, tremor, sempre)


@pytest.mark.usefixtures("_registro_limpo")
def test_o_nome_do_perfil_na_calibrar_e_o_perfil_que_gravou(
        perfis: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.interface import pacotes
    from hefesto_dualsense4unix.utils import session

    servidor = _servidor_com_perfil(tmp_path)
    ponte = _PonteDoServidor(servidor)
    ctx = _ctx(_estado(servidor))
    a11_calibrar_sensores.mira_sensibilidade_h(ctx, {"uniq": _P3, "valor": "7"}, ponte)
    gravou_em = ponte.respostas[-1]["perfil"]
    assert gravou_em == "Ensaio"
    assert pacotes.topo(ctx)["perfil"] == gravou_em
    assert load_profile(gravou_em).controllers[CHAVE[_P3]].movimento.sensibilidade_h == 7

    servidor.store.set_active_profile(None)
    monkeypatch.setattr(session, "resolve_boot_profile", lambda: "Ensaio")
    calado = _ctx(_estado(servidor))
    assert calado.state["active_profile"] is None
    a11_calibrar_sensores.mira_sensibilidade_h(calado, {"uniq": _P3, "valor": "9"}, ponte)
    gravou_em = ponte.respostas[-1]["perfil"]
    assert gravou_em == "Ensaio", "o marcador valia e o `mira.set` não gravou nele"
    assert pacotes.topo(calado)["perfil"] == gravou_em, (
        "o chip da Calibrar não diz o perfil em que a Mira acabou de gravar")
    assert load_profile(gravou_em).controllers[CHAVE[_P3]].movimento.sensibilidade_h == 9


@pytest.mark.usefixtures("_registro_limpo")
def test_a_cena_dos_geradores_diz_o_mesmo_que_o_produto() -> None:
    bloco = a11_calibrar_sensores.bloco_de_nascenca()
    assert bloco["sensibilidade_h"] == bloco["sensibilidade_v"] == calibrar.EIXO_DA_MIRA[2]
    assert bloco["zona_morta_graus_s"] == calibrar.TREMOR[2]
    assert a11_calibrar_sensores.resumo_da_mira({}) is None
    assert a11_calibrar_sensores.resumo_da_mira({"ligada": True}) is None
    assert rot.DESTINO_NENHUM


_LINHA_DE_EXEMPLO = ((2, 1.0), (0, -1.0), (1, 1.0))


_NOME_PRO = "Nintendo Co., Ltd. Pro Controller"


@pytest.mark.parametrize(
    ("vendor", "product", "nome", "bcd", "familia"),
    [
        (0x054C, 0x0CE6, "DualSense Wireless Controller Motion Sensors", None, er.FAMILIA_SONY),
        (0x054C, 0x0DF2, "DualSense Edge Wireless Controller Motion Sensors", None,
         er.FAMILIA_SONY),
        (0x057E, 0x2009, f"{_NOME_PRO} (IMU)", 0x0210, er.FAMILIA_PRO),
        (0x057E, 0x2009, f"{_NOME_PRO} (IMU)", 0x0200, er.FAMILIA_8BITDO),
        (0x057E, 0x2009, _NOME_PRO, 0x0210, None),
        (0x054C, 0x0CE6, "DualSense Wireless Controller", None, None),
        (0x045E, 0x028E, "Xbox 360 Controller", None, None),
    ],
)
def test_a_familia_do_no(
    vendor: int, product: int, nome: str, bcd: int | None, familia: str | None
) -> None:
    assert er._familia_pela_identidade(vendor, product, nome, bcd) == familia


def test_a_descoberta_acha_toda_familia_e_deixa_o_virtual_de_fora(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    nos = {
        "/dev/input/event3": (0x054C, 0x0CE6, "DualSense Wireless Controller Motion Sensors",
                              "aa:bb:cc:00:00:01"),
        "/dev/input/event4": (0x057E, 0x2009, f"{_NOME_PRO} (IMU)", "aa:bb:cc:00:00:02"),
        "/dev/input/event5": (0x057E, 0x2009, _NOME_PRO, "aa:bb:cc:00:00:02"),
        "/dev/input/event6": (0x054C, 0x0CE6, "DualSense Wireless Controller Motion Sensors",
                              "aa:bb:cc:00:00:03"),
    }
    monkeypatch.setattr(er, "_nos_de_evento", lambda _lista: sorted(nos))
    monkeypatch.setattr(er, "_identidade_no_sysfs", lambda p: nos.get(str(p)))
    monkeypatch.setattr(er, "_is_virtual_evdev", lambda p: str(p).endswith("event6"))
    achados = {str(v) for v in er.discover_motion_evdevs().values()}
    assert achados == {"/dev/input/event3", "/dev/input/event4"}


def test_a_reconexao_acha_o_no_pelo_endereco_em_qualquer_grafia(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(er, "discover_motion_evdevs",
                        lambda: {"aabbcc000002": Path("/dev/input/event4")})
    leitor = er.MotionSensorReader(device_path=Path("/dev/input/event9"), target_uniq=P2)
    assert leitor._locate() == Path("/dev/input/event4")


def test_o_leitor_real_guarda_a_familia_do_no_que_abriu(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(er, "familia_do_no_de_movimento", lambda _no: "pro")
    leitor = er.MotionSensorReader(device_path=None, target_uniq=P2)
    assert leitor.familia() is None
    leitor._on_device_opened(SimpleNamespace(
        path="/dev/input/event9", absinfo=lambda _c: SimpleNamespace(resolution=1)))
    assert leitor.familia() == "pro"


def test_o_que_nao_se_mediu_nao_entra_na_tabela() -> None:
    assert set(rot.ORIENTACAO_MEDIDA) == {"sony"}, "a tabela só leva família medida no aparelho"
    assert rot.orientar("pro", (1.0, 2.0, 3.0)) is None
    assert rot.orientar("8bitdo", (1.0, 2.0, 3.0)) is None
    vetor = (1.0, 2.0, 3.0)
    assert rot.orientar("sony", vetor) is vetor and rot.orientar(None, vetor) is vetor


def test_a_linha_da_tabela_vira_os_eixos(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(rot.ORIENTACAO_MEDIDA, "pro", _LINHA_DE_EXEMPLO)
    assert rot.orientar("pro", (1.0, 2.0, 3.0)) == (3.0, -1.0, 2.0)


def _mesa_mista(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, transporte: str, familias: dict[str, str]
) -> _Mesa:
    mesa = _Mesa(monkeypatch, tmp_path, transporte,
                 {uniq: {"destino": _DIR} for uniq in QUATRO})
    for uniq, familia in familias.items():
        mesa.nos[uniq].familia = lambda f=familia: f  # type: ignore[attr-defined]
    return mesa


@pytest.mark.parametrize("transporte", ["usb", "bt"])
def test_mesa_mista_cada_um_com_a_tabela_da_sua_familia(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, transporte: str
) -> None:
    monkeypatch.setitem(rot.ORIENTACAO_MEDIDA, "pro", _LINHA_DE_EXEMPLO)
    mesa = _mesa_mista(monkeypatch, tmp_path, transporte,
                       {P1: "sony", P2: "pro", P3: "8bitdo", P4: "sony"})
    assert mesa.gira(P1, (0.0, 180.0, 0.0))["rx"] < 128, "a Sony perdeu o eixo"
    no_do_pro = mesa.gira(P2, (0.0, 0.0, 180.0))
    assert no_do_pro["rx"] == 128 and no_do_pro["ry"] != 128, "o Pro andou pelo eixo da Sony"
    assert mesa.gira(P4, (0.0, -180.0, 0.0))["rx"] > 128, "a mesa misturada calou o P4"


def test_o_pro_andou_e_o_8bitdo_sem_medida_fica_no_centro(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setitem(rot.ORIENTACAO_MEDIDA, "pro", ((1, 1.0), (0, 1.0), (2, 1.0)))
    mesa = _mesa_mista(monkeypatch, tmp_path, "bt", {P2: "pro", P3: "8bitdo"})
    mesa.nos[P2].acel = (1.0, 0.0, 0.0)
    mesa.segundos(rot.SILENCIO_DA_DRENAGEM_S + 0.1)
    assert mesa.gira(P2, (180.0, 0.0, 0.0))["rx"] < 128, "o Pro não andou pela linha dele"
    mesa.nos[P3].giro = (0.0, 180.0, 0.0)
    mesa.tiques(4)
    assert mesa.pads[P3].centro(), "a família sem medida andou com o eixo da Sony"


def test_sem_medida_a_leitura_segue_viva(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    mesa = _mesa_mista(monkeypatch, tmp_path, "usb", {P3: "8bitdo"})
    mesa.nos[P3].giro = (1.0, 2.0, 3.0)
    assert mesa.hub.velocidade_do_movimento(P3) == (1.0, 2.0, 3.0)
    assert mesa.hub.angulo_do_movimento(P3) is None


@pytest.fixture
def perfis_m4(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    alvo = tmp_path / "profiles"
    alvo.mkdir()

    def _dir(ensure: bool = False) -> Path:
        return alvo

    monkeypatch.setattr(loader, "profiles_dir", _dir)
    return alvo


def _servidor_m4(tmp_path: Path, familias: dict[str, str | None]) -> IpcServer:
    loader.save_profile(Profile(name="Ensaio", match=MatchAny(type="any")))
    controle = FakeController(transport="usb")  # type: ignore[arg-type]
    controle.primary_uniq = P1  # type: ignore[attr-defined]
    daemon = Daemon(controller=controle)
    daemon.external_registry = SimpleNamespace(snapshot_connected=lambda: {P2, P3, P4})
    gerente = ProfileManager(controller=controle, store=daemon.store)
    servidor = IpcServer(
        controller=controle, store=daemon.store, profile_manager=gerente,
        socket_path=tmp_path / "p.sock", daemon=daemon,
    )
    servidor._sensor_hub = SensorHub(
        descobrir_motion=lambda: {u.replace(":", ""): Path(f"/dev/input/{u}")
                                  for u, f in familias.items() if f},
        descobrir_touch=dict, descobrir_gamepad=dict, auto_manutencao=False,
        familia_do_no=lambda no: familias.get(Path(str(no)).name),
    )
    daemon._ipc_server = servidor
    daemon.store.set_active_profile("Ensaio")
    return servidor


def _set(servidor: IpcServer, **params: Any) -> dict[str, Any]:
    return asyncio.run(servidor._handlers["mira.set"](params))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("uniq", "frase"),
    [(P2, "não tem sensor de movimento"), (P3, "não vale neste controle")],
)
@pytest.mark.parametrize("pedido", [{"ligada": True}, {"lado": _DIR}])
def test_o_chip_recusa_com_frase_e_nada_vai_ao_disco(
    perfis_m4: Path, tmp_path: Path, uniq: str, frase: str, pedido: dict[str, Any]
) -> None:
    servidor = _servidor_m4(tmp_path, {P3: "8bitdo"})
    corpo = _set(servidor, uniq=uniq, **pedido)
    assert corpo["status"] == "sem_movimento" and frase in corpo["motivo"]
    assert not loader.load_profile("Ensaio").controllers


def test_o_controle_medido_e_o_dualsense_ligam(
    perfis_m4: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(rot.ORIENTACAO_MEDIDA, "pro", _LINHA_DE_EXEMPLO)
    servidor = _servidor_m4(tmp_path, {P4: "pro"})
    assert _set(servidor, uniq=P4, ligada=True)["status"] == "ok"
    assert _set(servidor, uniq=P1, ligada=True)["status"] == "ok"


def test_apagar_e_ajustar_nao_perguntam_pelo_movimento(perfis_m4: Path, tmp_path: Path) -> None:
    servidor = _servidor_m4(tmp_path, {})
    assert _set(servidor, uniq=P2, ligada=False)["status"] == "ok"
    assert _set(servidor, uniq=P2, sensibilidade_h=7)["status"] == "ok"


def test_na_mira_da_mesa_o_chip_de_quem_nao_tem_no_fica_apagado(
    perfis_m4: Path, tmp_path: Path
) -> None:
    servidor = _servidor_m4(tmp_path, {})
    rot.definir_ativo(servidor.store, rot.ArranjoDeMovimento(destino=_DIR))
    entradas: list[dict[str, Any]] = [{"uniq": P1}, {"uniq": P2}]
    servidor._merge_mira(entradas)
    assert entradas[0]["mira"]["virtual"] is True
    assert entradas[1]["mira"]["virtual"] is False
    assert entradas[1]["mira"]["ligada"] is False
    assert entradas[1]["mira"]["destino"] == rot.DESTINO_NENHUM


def test_a_rampa_recusa_quem_a_mira_nao_move(
    perfis_m4: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    servidor = _servidor_m4(tmp_path, {})
    rot.definir_ativo(servidor.store, rot.ArranjoDeMovimento(destino=_DIR))
    monkeypatch.setattr(REGISTRO, "jogo_aberto", lambda: True)
    corpo = asyncio.run(servidor._handlers["motion.rampa"]({"uniq": P2, "pedido": "comecar"}))
    assert corpo["status"] == "sem_mira"
    assert asyncio.run(
        servidor._handlers["motion.rampa"]({"uniq": P1, "pedido": "comecar"})
    )["status"] == "subindo"
    rot.parar_a_rampa(servidor.store, P1, 0.0)


def test_quem_nao_tem_no_nao_diz_que_o_giro_chega_ao_jogo(perfis_m4: Path, tmp_path: Path) -> None:
    servidor = _servidor_m4(tmp_path, {})
    rot.definir_ativo(servidor.store, rot.ArranjoDeMovimento(destino=_DIR))
    pad = SimpleNamespace(flavor="xbox", backend="uinput")
    chave = "funcoes"
    assert servidor._o_que_o_jogo_ve_de(pad, P1, "usb")[chave]["giroscopio"] == PELO_HEFESTO
    assert servidor._o_que_o_jogo_ve_de(pad, P2, "usb")[chave]["giroscopio"] != PELO_HEFESTO


def test_o_estado_nao_paga_o_sysfs_a_cada_volta(perfis_m4: Path, tmp_path: Path) -> None:
    servidor = _servidor_m4(tmp_path, {})
    rot.definir_ativo(servidor.store, rot.ArranjoDeMovimento(destino=_DIR))
    voltas = {"n": 0}
    descobrir = servidor._sensor_hub._descobrir_motion

    def contada() -> dict[str, Any]:
        voltas["n"] += 1
        return descobrir()

    servidor._sensor_hub._descobrir_motion = contada
    for _ in range(50):
        servidor._merge_mira([{"uniq": P2}])
    assert voltas["n"] == 1


def test_a_tela_diz_a_frase_de_quem_recusou() -> None:
    with pytest.raises(RuntimeError, match="não tem sensor"):
        a02._recusa_da_mira({"status": "sem_movimento",
                             "motivo": "Este controle não tem sensor de movimento neste modo"})
    a02._recusa_da_mira({"status": "ok"})


def _inventario(*uniqs: str) -> list[dict[str, Any]]:
    return [{"name": "Controle de fora", "vid": "2dc8", "pid": "6003", "bus": "usb", "uniq": u,
             "driver": "hid-generic", "player_slot": 2 + n} for n, u in enumerate(uniqs)]


def test_o_inventario_dos_externos_leva_o_bloco_da_mira(
    perfis_m4: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.daemon import ipc_handlers

    monkeypatch.setitem(rot.ORIENTACAO_MEDIDA, "pro", _LINHA_DE_EXEMPLO)
    servidor = _servidor_m4(tmp_path, {P3: "8bitdo", P4: "pro"})
    rot.definir_ativo(servidor.store, rot.ArranjoDeMovimento(destino=_DIR))
    monkeypatch.setattr(ipc_handlers, "_external_inventory",
                        lambda *_a, **_k: _inventario(P2, P3, P4))
    lista = asyncio.run(servidor._handlers["controller.list"]({"external": True}))["external"]
    mira = {e["uniq"]: e["mira"] for e in lista}
    assert mira[P2]["motivo"] == rot.FRASE_SEM_SENSOR and mira[P2]["virtual"] is False
    assert mira[P3]["motivo"] == rot.FRASE_SEM_MEDIDA and mira[P3]["virtual"] is False
    assert "motivo" not in mira[P4] and mira[P4]["virtual"] is True and mira[P4]["lado"] == _DIR


def _externo(uniq: str, **mira: Any) -> dict[str, Any]:
    entrada = _inventario(uniq)[0]
    return {**entrada, "mira": {"ligada": False, "virtual": False, "lado": _DIR, **mira}}


def _botoes_da_mira(html: str) -> list[tuple[str, bool, bool]]:
    import re

    return [(lado, "chip-virtual on" in chip, 'aria-disabled="true"' in chip)
            for chip, lado in re.findall(
                r'(<span class="chip-virtual[^"]*"><button.*?data-lado="(\w+)".*?</span>)', html)]


def test_o_cartao_do_externo_tem_os_dois_botoes_da_mira() -> None:
    from hefesto_dualsense4unix.interface.pacotes import Contexto
    from hefesto_dualsense4unix.interface.pacotes import a01_jogar as jogar

    esq = "analogico_esquerdo"
    externos = [
        _externo(P2, motivo=rot.FRASE_SEM_SENSOR),
        _externo(P3, motivo=rot.FRASE_SEM_MEDIDA),
        _externo(P4, ligada=True, virtual=True),
    ]
    ctx = Contexto(state={}, mesa=[], conectados=[], externos=externos)
    cartoes = jogar._html_dos_externos(ctx).split('<div class="ext-cartao"')[1:]
    assert len(cartoes) == 3
    assert "ext-mira" not in cartoes[0], "sem sensor não há botão"
    assert _botoes_da_mira(cartoes[1]) == [(esq, False, True), (_DIR, False, True)]
    assert a02.AVISO_DA_MIRA_SEM_MEDIDA in cartoes[1]
    assert rot.FRASE_SEM_MEDIDA in cartoes[1], "a frase do daemon é a dica do botão"
    assert _botoes_da_mira(cartoes[2]) == [(esq, False, False), (_DIR, True, False)]
    assert a02.AVISO_DA_MIRA_SEM_MEDIDA not in cartoes[2]
    assert f'data-uniq="{P4}"' in cartoes[2], "o clique tem de dizer de qual controle é"


def test_o_cartao_sem_o_bloco_da_mira_nao_leva_botao() -> None:
    assert a02.mira_do_externo(_inventario(P4)[0]) == ("", "")


class _PonteDaMira:
    def __init__(self, corpo: dict[str, Any]) -> None:
        self.corpo = corpo
        self.chamadas: list[dict[str, Any]] = []

    def mira_set_detalhado(self, **kw: Any) -> dict[str, Any]:
        self.chamadas.append(kw)
        return self.corpo


def _clicar(externo: dict[str, Any], lado: str, corpo: dict[str, Any]) -> _PonteDaMira:
    from hefesto_dualsense4unix.interface.pacotes import Contexto

    ponte = _PonteDaMira(corpo)
    ctx = Contexto(state={}, mesa=[], conectados=[], externos=[externo])
    a02.analogico_lado(ctx, {"uniq": externo["uniq"], "lado": lado}, ponte)
    return ponte


def test_o_clique_no_botao_do_externo_liga_o_lado_e_no_aceso_desliga() -> None:
    ok = {"status": "ok"}
    apagado = _clicar(_externo(P4), _DIR, ok)
    assert apagado.chamadas == [{"lado": _DIR, "uniq": P4}]
    aceso = _clicar(_externo(P4, ligada=True, virtual=True), _DIR, ok)
    assert aceso.chamadas == [{"ligada": False, "uniq": P4}]


def test_o_clique_no_botao_cinza_do_externo_diz_a_frase_e_nao_acende() -> None:
    corpo = {"status": "sem_movimento", "motivo": rot.FRASE_SEM_MEDIDA}
    with pytest.raises(RuntimeError, match="não vale neste controle"):
        _clicar(_externo(P3, motivo=rot.FRASE_SEM_MEDIDA), _DIR, corpo)


_P1_M5, _P2_M5 = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02"


_GRAVIDADE = (0.0, 1.0, 0.0)


_TIQUE_S = 1.0 / 60.0


_GIRO_REAL = 30.0


_VIES = (0.0, 1.5, 0.0)


class _Mouse:
    def __init__(self) -> None:
        self.x = 0.0
        self.y = 0.0

    def emit_gyro_move(self, dx: float, dy: float) -> None:
        self.x += dx
        self.y += dy


class _Hub:
    def __init__(self, vies: dict[str, tuple[float, float, float]]) -> None:
        self.vies = vies
        self.real: dict[str, float] = dict.fromkeys(vies, 0.0)
        self.acumulado: dict[str, list[float]] = {u: [0.0, 0.0, 0.0] for u in vies}
        self.segundos: dict[str, float] = dict.fromkeys(vies, 0.0)

    def _cru(self, u: str) -> tuple[float, float, float]:
        v = self.vies[u]
        return (v[0], v[1] + self.real[u], v[2])

    def passar(self, segundos: float) -> None:
        for u in self.vies:
            for i, g in enumerate(self._cru(u)):
                self.acumulado[u][i] += g * segundos
            self.segundos[u] += segundos

    def aceleracao_do_movimento(self, _u: str) -> tuple[float, float, float]:
        return _GRAVIDADE

    def velocidade_do_movimento(self, u: str) -> tuple[float, float, float] | None:
        return self._cru(u) if u in self.vies else None

    def angulo_do_movimento(
        self, u: str
    ) -> tuple[tuple[float, float, float], float] | None:
        if u not in self.vies:
            return None
        a = self.acumulado[u]
        s = self.segundos[u]
        self.acumulado[u] = [0.0, 0.0, 0.0]
        self.segundos[u] = 0.0
        return (a[0], a[1], a[2]), s


class _Ensaio:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, vies: dict[str, tuple[float, float, float]],
                 zeros: dict[str, tuple[float, float, float]],
                 na_navegacao: bool = False) -> None:
        self.agora = 1000.0
        monkeypatch.setattr(gp, "time", SimpleNamespace(monotonic=lambda: self.agora))
        monkeypatch.setattr(REGISTRO, "estado", lambda _u: SimpleNamespace(
            giroscopio=True, acelerometro=True))
        self.store = SimpleNamespace()
        base = rot.montar(ProfileMovimentoConfig.model_validate(
            {"destino": rot.DESTINO_ANALOGICO_DIREITO}))
        self.na_navegacao = na_navegacao
        self.arranjo = base if na_navegacao else rot.para_o_cursor(base)
        rot.definir_ativo(self.store, self.arranjo)
        for u, z in zeros.items():
            rot.definir_o_zero(self.store, u, rot.ZeroDoControle(giro=z))
        self.hub = _Hub(vies)
        self.mouses = {u: _Mouse() for u in vies}

    def tique(self, uniq: str) -> None:
        self.agora += _TIQUE_S
        self.hub.passar(_TIQUE_S)
        daemon = SimpleNamespace(_garantir_sensor_hub=lambda: self.hub, store=self.store,
                                 _mouse_device=self.mouses[uniq])
        gp.aplicar_o_movimento(daemon, self.arranjo, uniq=uniq, lx=128, ly=128, rx=128,
                               ry=128, botoes=frozenset(), na_navegacao=self.na_navegacao)

    def ida_e_volta(self, uniq: str) -> tuple[float, float]:
        self.tique(uniq)
        self.hub.real[uniq] = _GIRO_REAL
        for _ in range(60):
            self.tique(uniq)
        na_ida = self.mouses[uniq].x
        self.hub.real[uniq] = -_GIRO_REAL
        for _ in range(60):
            self.tique(uniq)
        return na_ida, self.mouses[uniq].x


@pytest.mark.parametrize("navegacao", [False, True], ids=["primário", "modo-mouse"])
def test_ida_e_volta_com_o_zero_guardado_devolve_o_cursor_ao_lugar(
        monkeypatch: pytest.MonkeyPatch, navegacao: bool) -> None:
    b = _Ensaio(monkeypatch, {_P1_M5: _VIES}, {_P1_M5: _VIES}, navegacao)
    ida, soma = b.ida_e_volta(_P1_M5)
    assert abs(ida) > 100.0, f"a ida quase não andou ({ida}): a régua mede outra coisa"
    assert abs(soma) < 0.02 * abs(ida), (
        f"o cursor voltou deslocado {soma:.1f} px de {ida:.1f} px: o ângulo não desconta o zero")


@pytest.mark.parametrize("navegacao", [False, True], ids=["primário", "modo-mouse"])
def test_sem_zero_guardado_os_pixels_sao_os_de_hoje(
        monkeypatch: pytest.MonkeyPatch, navegacao: bool) -> None:
    b = _Ensaio(monkeypatch, {_P1_M5: _VIES}, {}, navegacao)
    ida, soma = b.ida_e_volta(_P1_M5)
    esperado = rot.pixels((0.0, _VIES[1] * 2.0, 0.0), b.arranjo)[0]
    assert soma == pytest.approx(esperado, rel=0.05), (soma, esperado)
    assert abs(soma) > 0.02 * abs(ida), "sem zero o viés devia continuar na soma"


@pytest.mark.parametrize("navegacao", [False, True], ids=["primário", "modo-mouse"])
def test_cada_controle_desconta_o_proprio_vies(
        monkeypatch: pytest.MonkeyPatch, navegacao: bool) -> None:
    vies_p2 = (0.0, -2.5, 0.0)
    b = _Ensaio(monkeypatch, {_P1_M5: _VIES, _P2_M5: vies_p2}, {_P2_M5: vies_p2}, navegacao)
    _, soma_p1 = b.ida_e_volta(_P1_M5)
    ida_p2, soma_p2 = b.ida_e_volta(_P2_M5)
    assert abs(soma_p2) < 0.02 * abs(ida_p2), soma_p2
    assert abs(soma_p1) > 0.1 * abs(ida_p2), (
        "o P1 não tem zero guardado e andou como o P2 calibrado")


def test_o_desconto_vale_nos_tres_eixos_do_giro() -> None:
    dono = SimpleNamespace()
    zero = (0.6, -2.4, 1.1)
    rot.definir_o_zero(dono, _P1_M5, rot.ZeroDoControle(giro=zero))
    assert rot.angulo_do_tique(dono, _P1_M5, (9.0, 9.0, 9.0), 10.0) is None
    descontado = rot.angulo_do_tique(dono, _P1_M5, (9.0, 9.0, 9.0), 10.25)
    assert descontado == pytest.approx(
        (9.0 - 0.6 * 0.25, 9.0 + 2.4 * 0.25, 9.0 - 1.1 * 0.25))


def test_sem_zero_o_angulo_e_o_mesmo_objeto_e_o_acumulado_segue_descartado() -> None:
    dono = SimpleNamespace()
    angulo = (1.0, 2.0, 3.0)
    assert rot.angulo_do_tique(dono, _P1_M5, angulo, 5.0) is None
    assert rot.angulo_do_tique(dono, _P1_M5, angulo, 5.1) is angulo
    assert rot.angulo_do_tique(dono, _P1_M5, angulo, 9.0) is None, "o silêncio longo é acumulado"


def test_o_ultimo_instante_da_drenagem_avanca_mesmo_sem_zero() -> None:
    dono = SimpleNamespace()
    rot.angulo_do_tique(dono, _P1_M5, (0.0, 0.0, 0.0), 1.0)
    rot.angulo_do_tique(dono, _P1_M5, (0.0, 0.0, 0.0), 1.2)
    rot.definir_o_zero(dono, _P1_M5, rot.ZeroDoControle(giro=(0.0, 1.0, 0.0)))
    saida = rot.angulo_do_tique(dono, _P1_M5, (0.0, 5.0, 0.0), 1.3)
    assert saida == pytest.approx((0.0, 5.0 - 0.1, 0.0))




_P1_M6, _P2_M6, _P3_M6 = (f"aa:bb:cc:00:00:0{n}" for n in (1, 2, 3))


_VIES_M6 = (0.6, -2.4, 1.1)


def _parado(n: int = 100, vies: tuple[float, float, float] = _VIES_M6) -> list[Any]:
    return [((vies[0] + 0.1 * (i % 2), vies[1], vies[2] - 0.1 * (i % 2)), _GRAVIDADE)
            for i in range(n)]


def test_a_peca_parada_guarda_o_vies() -> None:
    zero = rot.medir_o_zero(_parado())
    assert zero is not None
    assert zero.giro == pytest.approx((0.65, -2.4, 1.05))


def test_a_peca_que_mexe_nao_guarda_nada() -> None:
    amostras = _parado()
    amostras[50] = ((_VIES_M6[0] + 4.0, _VIES_M6[1], _VIES_M6[2]), _GRAVIDADE)
    assert rot.medir_o_zero(amostras) is None
    inclinada = _parado()
    inclinada[50] = (_VIES_M6, (0.0, 0.2, 0.98))
    assert rot.medir_o_zero(inclinada) is None, "a gravidade andou e o zero ficou"


def test_a_peca_que_assenta_no_comeco_guarda_o_repouso_que_veio_depois() -> None:
    amostras = _parado()
    for i in range(30):
        amostras[i] = ((40.0 * (-1) ** i, 25.0, -30.0), (0.3, 0.1, 0.9))
    zero = rot.medir_o_zero(amostras)
    assert zero is not None
    assert zero.giro == pytest.approx((0.65, -2.4, 1.05))
    assert rot.fracao_quieta(amostras) == pytest.approx(0.7)


def test_repouso_mais_curto_que_a_regua_do_parado_nao_e_medida() -> None:
    amostras = _parado()
    for i in range(50):
        amostras[i] = ((40.0 * (-1) ** i, 25.0, -30.0), (0.3, 0.1, 0.9))
    assert rot.medir_o_zero(amostras) is None


def test_poucas_amostras_nao_sao_medida() -> None:
    assert rot.medir_o_zero(_parado(rot.MINIMO_DE_AMOSTRAS_DO_ZERO - 1)) is None


def test_o_desconto_zera_o_vies_e_sem_zero_e_o_mesmo_giro() -> None:
    dono = SimpleNamespace()
    cru = (_VIES_M6[0], _VIES_M6[1], _VIES_M6[2])
    assert rot.descontar_o_vies(dono, _P1_M6, cru) is cru, "sem zero, o giro mudou"
    assert rot.descontar_o_vies(dono, _P1_M6, None) is None
    rot.definir_o_zero(dono, _P1_M6, rot.ZeroDoControle(giro=_VIES_M6))
    assert rot.descontar_o_vies(dono, _P1_M6, cru) == pytest.approx((0.0, 0.0, 0.0))


def test_o_zero_do_p2_nao_vale_para_o_p1_nem_o_p3() -> None:
    dono = SimpleNamespace()
    rot.definir_o_zero(dono, _P2_M6, rot.ZeroDoControle(giro=_VIES_M6))
    assert rot.zero_de(dono, _P1_M6) is None and rot.zero_de(dono, _P3_M6) is None
    assert rot.descontar_o_vies(dono, _P3_M6, _VIES_M6) == _VIES_M6


def test_o_cabo_e_o_bt_acham_o_mesmo_zero() -> None:
    dono = SimpleNamespace()
    rot.definir_o_zero(dono, _P2_M6, rot.ZeroDoControle(giro=_VIES_M6))
    for grafia in (_P2_M6.upper(), _P2_M6.replace(":", ""), _P2_M6.replace(":", "").upper()):
        assert rot.zero_de(dono, grafia) is not None, grafia


def test_o_arquivo_vai_e_volta_e_a_entrada_torta_fica_de_fora() -> None:
    dono = SimpleNamespace()
    rot.definir_o_zero(dono, _P2_M6, rot.ZeroDoControle(giro=_VIES_M6))
    dados = json.loads(json.dumps(rot.zeros_para_gravar(dono)))
    dados["torto"] = {"giro": [1, 2], "gravidade": "x"}
    outro = SimpleNamespace()
    assert rot.carregar_os_zeros(outro, dados) == 1
    zero = rot.zero_de(outro, _P2_M6)
    assert zero is not None and zero.giro == pytest.approx(_VIES_M6)


class _HubM6:
    def __init__(self, giros: dict[str, tuple[float, float, float]]) -> None:
        self.giros = giros

    def aceleracao_do_movimento(self, _u: str) -> tuple[float, float, float]:
        return _GRAVIDADE

    def velocidade_do_movimento(self, u: str) -> tuple[float, float, float] | None:
        return self.giros.get(u)

    def angulo_do_movimento(self, u: str) -> tuple[tuple[float, float, float], float] | None:
        return tique_de(self.giros.get(u))


def test_o_motor_desconta_o_vies_so_de_quem_tem_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
    from hefesto_dualsense4unix.profiles.schema import ProfileMovimentoConfig

    monkeypatch.setattr(REGISTRO, "estado", lambda _u: SimpleNamespace(
        giroscopio=True, acelerometro=True))
    store = SimpleNamespace()
    arranjo = rot.montar(ProfileMovimentoConfig.model_validate(
        {"destino": rot.DESTINO_ANALOGICO_DIREITO, "zona_morta_graus_s": 0.0,
         "teto_graus_s": 20.0, "sensibilidade": 12}))
    rot.definir_ativo(store, arranjo)
    vies_forte = (0.0, 6.0, 0.0)
    hub = _HubM6({_P1_M6: vies_forte, _P2_M6: vies_forte, _P3_M6: vies_forte})
    rot.definir_o_zero(store, _P2_M6, rot.ZeroDoControle(giro=vies_forte))
    daemon = SimpleNamespace(_garantir_sensor_hub=lambda: hub, store=store, _mouse_device=None)
    saida = {u: gp.aplicar_o_movimento(daemon, arranjo, uniq=u, lx=128, ly=128, rx=128, ry=128,
                                       botoes=frozenset()) for u in (_P1_M6, _P2_M6, _P3_M6)}
    assert saida[_P2_M6] == (128, 128, 128, 128), saida
    assert saida[_P1_M6][2:] != (128, 128) and saida[_P3_M6][2:] != (128, 128), saida


def _servidor_m6(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, hub: Any) -> Any:
    from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon
    from hefesto_dualsense4unix.profiles.manager import ProfileManager
    from hefesto_dualsense4unix.testing import FakeController
    from hefesto_dualsense4unix.utils import session

    casa = tmp_path / "config"

    def _config_dir(ensure: bool = False) -> Path:
        if ensure:
            casa.mkdir(parents=True, exist_ok=True)
        return casa

    monkeypatch.setattr(session, "config_dir", _config_dir)
    monkeypatch.setattr(rot, "SEGUNDOS_DO_ZERO", 0.6)
    controle = FakeController(transport="bt")  # type: ignore[arg-type]
    daemon = Daemon(controller=controle)
    gerente = ProfileManager(controller=controle, store=daemon.store)
    servidor = IpcServer(controller=controle, store=daemon.store, profile_manager=gerente,
                         socket_path=tmp_path / "zero.sock", daemon=daemon)
    monkeypatch.setattr(servidor, "_garantir_sensor_hub", lambda: hub)
    return servidor


class _HubDaMesa:
    def __init__(self) -> None:
        self.n = 0

    def velocidade_do_movimento(self, u: str) -> tuple[float, float, float] | None:
        if u == _P3_M6:
            self.n += 1
            return (40.0 if self.n % 7 == 0 else 0.0, 0.0, 0.0)
        return _VIES_M6 if u == _P1_M6 else None

    def aceleracao_do_movimento(self, u: str) -> tuple[float, float, float] | None:
        return _GRAVIDADE if u in (_P1_M6, _P3_M6) else None


def _estados(servidor: Any) -> dict[str, Any]:
    entradas = [{"uniq": u} for u in (_P1_M6, _P2_M6, _P3_M6)] + [{"uniq": None}]
    servidor._merge_zero(entradas)
    return {e["uniq"]: e["zero"] for e in entradas}


def test_o_comecar_mede_guarda_e_o_state_full_diz(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    servidor = _servidor_m6(tmp_path, monkeypatch, _HubDaMesa())
    calibrar = servidor._handlers["motion.calibrate"]

    async def _a_medida() -> list[Any]:
        respostas = [await calibrar({"uniq": u}) for u in (_P1_M6, _P2_M6, _P3_M6)]
        respostas.append(await calibrar({"uniq": _P1_M6}))
        meio = _estados(servidor)
        await asyncio.gather(*list(servidor._medidas_do_zero_em_voo))
        return [respostas, meio]

    respostas, meio = asyncio.run(_a_medida())
    assert [r["status"] for r in respostas] == ["medindo"] * 4
    assert all(z["estado"] == "medindo" for u, z in meio.items() if u)
    fim = _estados(servidor)
    assert fim[_P1_M6] == {"estado": "pronto", "guardado": True}
    assert fim[_P2_M6] == {"estado": "parado", "guardado": False}
    assert fim[_P3_M6] == {"estado": "mexeu", "guardado": False}
    assert fim[None] is None
    gravado = json.loads((tmp_path / "config" / "zeros-dos-sensores.json").read_text("utf-8"))
    assert set(gravado) == {"aabbcc000001"}
    assert gravado["aabbcc000001"]["giro"] == pytest.approx(list(_VIES_M6))
    assert rot.descontar_o_vies(servidor.store, _P1_M6, _VIES_M6) == pytest.approx((0.0, 0.0, 0.0))


def test_o_zero_volta_no_boot_e_o_state_full_diz_pronto(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.utils import session

    servidor = _servidor_m6(tmp_path, monkeypatch, _HubDaMesa())
    session.gravar_os_zeros({"aabbcc000002": {"giro": list(_VIES_M6), "gravidade": [0, 0, 1]}})
    assert rot.carregar_os_zeros(servidor.store, session.ler_os_zeros()) == 1
    assert _estados(servidor)[_P2_M6] == {"estado": "pronto", "guardado": True}


def test_o_pedido_sem_endereco_e_recusado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    servidor = _servidor_m6(tmp_path, monkeypatch, _HubDaMesa())
    for torto in ({}, {"uniq": ""}, {"uniq": "::"}, {"uniq": 3}):
        with pytest.raises(ValueError):
            asyncio.run(servidor._handlers["motion.calibrate"](torto))


def _ctx_m6(zeros: dict[str, Any]) -> Any:
    import pacotes

    entradas = [{"uniq": u, "connected": True, "inputs": {}, "zero": z}
                for u, z in zeros.items()]
    mesa = [{"pref": f"p{i + 1}", "jogador": i + 1, "uniq": e["uniq"], "nome": "DualSense",
             "via": "BT", "transporte": "bt", "conectado": True}
            for i, e in enumerate(entradas)]
    return pacotes.Contexto(state={}, mesa=mesa, conectados=entradas, estados={})


class _Ponte:
    def __init__(self, status: str = "medindo") -> None:
        self.status = status
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    def resultado(self, metodo: str, timeout: float | None = None, **params: Any) -> Any:
        self.chamadas.append((metodo, params))
        return {"status": self.status, "uniq": params.get("uniq"), "segundos": 5.0}


def test_o_comecar_pede_a_medida_de_cada_controle_conectado() -> None:
    import pacotes

    fn = pacotes.gesto_da_pagina("calibrar-sensores.html", "calibrar-comecar")
    assert fn is not None, "o «Começar» continua sem dono"
    p = _Ponte()
    fn(_ctx_m6({_P1_M6: None, _P2_M6: None}), {}, p)
    assert p.chamadas == [("motion.calibrate", {"uniq": _P1_M6}),
                          ("motion.calibrate", {"uniq": _P2_M6})]
    with pytest.raises(ValueError):
        fn(_ctx_m6({}), {}, _Ponte())
    with pytest.raises(RuntimeError):
        fn(_ctx_m6({_P1_M6: None}), {}, _Ponte(status="erro"))


def test_o_comecar_pela_ponte_chega_ao_daemon(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import pacotes
    from pacotes import ponte

    from hefesto_dualsense4unix.app import ipc_bridge

    servidor = _servidor_m6(tmp_path, monkeypatch, _HubDaMesa())

    def _safe_call(method: str, params: Any = None, **_kw: Any) -> tuple[bool, Any]:
        return True, asyncio.run(servidor._handlers[method](dict(params or {})))

    monkeypatch.setattr(ipc_bridge, "_safe_call", _safe_call)
    fn = pacotes.gesto_da_pagina("calibrar-sensores.html", "calibrar-comecar")
    assert fn is not None
    fn(_ctx_m6({_P1_M6: None}), {}, ponte)


def test_o_selo_e_a_fita_seguem_o_estado_de_cada_controle() -> None:
    import pacotes.a11_calibrar_sensores as a11

    carga = a11.pacote(_ctx_m6({
        _P1_M6: {"estado": "pronto", "guardado": True},
        _P2_M6: {"estado": "medindo", "guardado": False},
        _P3_M6: None,
    }))
    assert [carga["colunas"][p]["zero-estado"] for p in ("p1", "p2", "p3")] == [
        "pronto", "medindo", "parado"]
    assert (carga["passo-parado"], carga["passo-medindo"], carga["passo-pronto"]) == (
        "", "sim", "")
    assert "calibrar" not in (carga.get("sem_dono") or {})
    todos = a11.pacote(_ctx_m6({_P1_M6: {"estado": "pronto"}, _P2_M6: {"estado": "pronto"}}))
    assert todos["passo-pronto"] == "sim" and todos["passo-parado"] == ""
    mexeu = a11.pacote(_ctx_m6({_P1_M6: {"estado": "pronto"}, _P2_M6: {"estado": "mexeu"}}))
    assert mexeu["colunas"]["p2"]["zero-estado"] == "mexeu"
    assert mexeu["passo-parado"] == "sim", "um controle mexeu e a fita não voltou ao 1"


UNIQ_CABO = "aa:bb:cc:00:00:01"


UNIQ_RADIO = "aa:bb:cc:00:00:02"


UNIQ_ESTRANHO = "aa:bb:cc:00:00:03"


MAC_VIRTUAL = "02:fe:00:00:00:0"


def _pedido(tipo: int, corpo: bytes) -> bytes:
    pacote = bytearray(b"DSUC")
    pacote += struct.pack("<HHII", 1001, 4 + len(corpo), 0, 24872)
    pacote += struct.pack("<I", tipo) + corpo
    struct.pack_into("<I", pacote, 8, zlib.crc32(bytes(pacote)) & 0xFFFFFFFF)
    return bytes(pacote)


def _pede_portas(*slots: int) -> bytes:
    return _pedido(0x100001, struct.pack("<i", len(slots)) + bytes(slots))


def _pede_dados(slot: int) -> bytes:
    return _pedido(0x100002, bytes([1, slot]) + bytes(6))


class _HubM7:
    def amostra_do_dsu(self, uniq: str) -> AmostraDoDsu | None:
        return None

    def segurar_o_dedo(self, uniq: str) -> None:
        return None


def _slot(uniq: str, numero: int, transporte: str | None) -> SlotDsu:
    return SlotDsu(uniq=uniq, mac=f"{MAC_VIRTUAL}{numero}", transport=transporte)


@pytest.fixture
def mundo() -> Iterator[SimpleNamespace]:
    servidor = ServidorDsu(porta=0, store=StateStore())
    tabela = {
        0: _slot(UNIQ_CABO, 1, "usb"),
        1: _slot(UNIQ_RADIO, 2, "bt"),
        2: _slot(UNIQ_ESTRANHO, 3, "serial"),
    }
    servidor.publicar(tabela, _HubM7())
    servidor.iniciar()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    sock.settimeout(0.05)

    def envia(pacote: bytes) -> None:
        sock.sendto(pacote, ("127.0.0.1", servidor.porta))

    def recebe(segundos: float) -> list[bytes]:
        fim = time.monotonic() + segundos
        achados: list[bytes] = []
        while time.monotonic() < fim:
            with contextlib.suppress(TimeoutError):
                achados.append(sock.recvfrom(2048)[0])
        return achados

    yield SimpleNamespace(servidor=servidor, envia=envia, recebe=recebe, tabela=tabela)
    sock.close()
    servidor.parar()


def test_a_porta_diz_cabo_radio_e_desconhecido(mundo: SimpleNamespace) -> None:
    mundo.envia(_pede_portas(0, 1, 2, 3))
    respostas = mundo.recebe(0.5)
    assert [r[20] for r in respostas] == [0, 1, 2, 3]
    assert [r[23] for r in respostas] == [1, 2, 0, 0]
    assert [r[21] for r in respostas] == [2, 2, 2, 0]


def test_os_dados_dizem_cabo_radio_e_desconhecido(mundo: SimpleNamespace) -> None:
    visto: dict[int, int] = {}
    for slot in (0, 1, 2):
        mundo.envia(_pede_dados(slot))
        pacotes = [p for p in mundo.recebe(0.3) if len(p) == 100 and p[20] == slot]
        assert pacotes, f"o slot {slot} não mandou dados"
        assert {p[23] for p in pacotes} == {pacotes[0][23]}
        visto[slot] = pacotes[0][23]
    assert visto == {0: 1, 1: 2, 2: 0}


def test_o_pacote_de_despedida_nao_inventa_usb(mundo: SimpleNamespace) -> None:
    mundo.envia(_pede_dados(1))
    assert [p for p in mundo.recebe(0.3) if len(p) == 100 and p[20] == 1]
    mundo.servidor.publicar({0: mundo.tabela[0]}, _HubM7())
    ultimo = [p for p in mundo.recebe(0.5) if len(p) == 100 and p[20] == 1][-1]
    assert (ultimo[21], ultimo[23]) == (0, 0)


def test_a_conversao_do_transporte_e_um_dono_so() -> None:
    assert dsu.conexao_do_transporte("usb") == dsu.CONEXAO_USB == 1
    assert dsu.conexao_do_transporte("bt") == dsu.CONEXAO_BLUETOOTH == 2
    for desconhecido in (None, "", "wifi", "USB"):
        assert dsu.conexao_do_transporte(desconhecido) == dsu.CONEXAO_NENHUMA == 0


def test_a_tabela_do_laco_leva_o_transporte_do_backend() -> None:
    cabo, radio = UNIQ_CABO, UNIQ_RADIO
    radio_p3, cabo_p4 = "aa:bb:cc:00:00:04", "aa:bb:cc:00:00:05"

    class Coop:
        def player_indexes(self) -> dict[str, int]:
            return {cabo: 1, radio: 2, radio_p3: 3, cabo_p4: 4}

    daemon: Any = SimpleNamespace(
        _gamepad_device=object(),
        config=SimpleNamespace(coop_enabled=True),
        _coop_manager=Coop(),
    )
    entradas = [
        {"uniq": cabo, "connected": True, "transport": "usb", "is_primary": True},
        {"uniq": radio, "connected": True, "transport": "bt", "is_primary": False},
        {"uniq": radio_p3, "connected": True, "transport": "bt", "is_primary": False},
        {"uniq": cabo_p4, "connected": True, "transport": "usb", "is_primary": False},
    ]
    tabela = montar_a_tabela(daemon, entradas)
    assert {slot: s.transport for slot, s in tabela.items()} == {
        0: "usb",
        1: "bt",
        2: "bt",
        3: "usb",
    }


CENAS_DE_QUEM_JOGA = {
    "um": ([1], [1], [1]),
    "dois": ([1, 2], [1, 2], [1, 2]),
    "quatro": ([1, 2, 3, 4], [1, 2, 3, 4], [1, 2, 3, 4]),
    "o primeiro fora": ([2], [2], [2]),
    "o primeiro saiu e o lugar dele espera": ([1, 2], [2], [2]),
    "o primeiro ligado sem jogar": ([2], [1, 2], [2]),
    "o terceiro chegou antes": ([3, 1, 2], [1, 2, 3], [3, 1, 2]),
    "todos em Controlar o PC": ([], [1, 2], []),
}


def mesa_de_quem_joga(no_jogo: list[int], ligados: list[int]) -> tuple[Any, list[dict[str, Any]]]:
    uniqs = {n: f"aa:bb:cc:00:00:0{n}" for n in range(1, 5)}
    daemon = Daemon(controller=FakeController(transport="usb"))
    controle: Any = daemon.controller
    primario = min(no_jogo or ligados)
    controle.primary_uniq = uniqs[primario]
    entradas = [{"index": i, "uniq": uniqs[n], "connected": True, "is_primary": n == primario,
                 "transport": "usb" if n % 2 else "bt"} for i, n in enumerate(ligados)]
    controle.describe_controllers = lambda: entradas
    daemon.identity_registry = SimpleNamespace(  # type: ignore[assignment]
        slot_for=lambda uniq, assign=False: int(uniq[-1]))
    daemon.config.coop_enabled = True
    if no_jogo:
        daemon._gamepad_device = object()  # type: ignore[assignment]
    coop = CoopManager(daemon)
    for n in no_jogo:
        if n != primario:
            coop._players[uniqs[n]] = _SecondaryPlayer(
                identity=uniqs[n], evdev_path="", player_index=n,
                reader=SimpleNamespace(), vpad=object())  # type: ignore[arg-type]
    coop._mesa_do_jogo = {
        lugar: _CHAVE_DO_P1 if n == primario else uniqs[n] for lugar, n in enumerate(no_jogo)}
    daemon._coop_manager = coop  # type: ignore[assignment]
    return daemon, entradas


@pytest.mark.parametrize("cena", CENAS_DE_QUEM_JOGA)
def test_quem_joga_e_a_tabela_do_servidor_na_ordem_do_jogo(cena: str) -> None:
    no_jogo, ligados, certo = CENAS_DE_QUEM_JOGA[cena]
    daemon, entradas = mesa_de_quem_joga(no_jogo, ligados)
    lista = dsu_m8.quem_joga(daemon, entradas)
    tabela = montar_a_tabela(daemon, entradas)
    assert lista == certo
    assert {n - 1: f"aa:bb:cc:00:00:0{n}" for n in lista} == {
        lugar: s.uniq for lugar, s in tabela.items()}

    class Servico(ipc_handlers.IpcHandlersMixin):
        store, controller = daemon.store, daemon.controller

    servico: Any = Servico()
    servico.daemon = daemon
    assert asyncio.run(servico._handle_daemon_state_full({}))["dsu_jogadores"] == certo


def test_na_conexao_nativa_quem_joga_segue_o_numero() -> None:
    daemon, entradas = mesa_de_quem_joga([3, 1, 2], [1, 2, 3])
    daemon._gamepad_device = None
    daemon._native_mode = True
    assert dsu_m8.quem_joga(daemon, entradas) == [1, 2, 3]


_INSCRICAO = _pedido(0x100002, bytes([1, 0]) + b"\0" * 6)


class _Esperas:
    def __init__(self) -> None:
        self.prazos: list[float | None] = []

    def __call__(self, sock: Any, despertador: int, prazo: float | None) -> list[Any]:
        self.prazos.append(prazo)
        return prontos_ou_acordado(sock, despertador, prazo)


def _mandar(porta: int, pacote: bytes) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.sendto(pacote, ("127.0.0.1", porta))


def test_o_fio_sem_cliente_espera_uma_vez_sem_prazo_e_o_parar_o_acorda() -> None:
    esperas = _Esperas()
    servidor = sd.ServidorDsu(porta=0, esperar=esperas)
    servidor.iniciar()
    try:
        time.sleep(1.0)
    finally:
        comeco = time.monotonic()
        servidor.parar()
        parou_em = time.monotonic() - comeco
    assert esperas.prazos == [None], esperas.prazos[:5]
    assert parou_em < 0.2, f"o parar esperou o fio {parou_em * 1000:.0f} ms"


async def _espera(condicao: Any, limite: float = 2.0) -> bool:
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if condicao():
            return True
        await asyncio.sleep(0.005)
    return bool(condicao())


@pytest.mark.asyncio
async def test_a_tabela_so_vive_com_o_emulador(monkeypatch: pytest.MonkeyPatch) -> None:
    montagens: list[float] = []

    def montar(_daemon: Any, entradas: Any = None) -> dict[int, sd.SlotDsu]:
        montagens.append(time.monotonic())
        return {}

    monkeypatch.setattr(dsu_m8, "montar_a_tabela", montar)
    monkeypatch.setattr(dsu_m8, "hub_do_laco", lambda _d: None)
    monkeypatch.setattr(sd, "PRAZO_DA_INSCRICAO_S", 0.3)
    monkeypatch.setattr(sd, "LIMPEZA_S", 0.05)
    esperas = _Esperas()
    original = sd.ServidorDsu.__init__

    def com_esperas(self: Any, **ajustes: Any) -> None:
        original(self, esperar=esperas, **ajustes)

    monkeypatch.setattr(sd.ServidorDsu, "__init__", com_esperas)
    bus = EventBus()
    bus.bind_loop(asyncio.get_running_loop())
    daemon: Any = SimpleNamespace(
        config=SimpleNamespace(dsu_port=0), store=StateStore(), bus=bus,
        _servidor_dsu=None, _tarefa_dsu=None,
    )
    await dsu_m8.start_dsu(daemon)
    tabela = daemon._tarefa_dsu
    try:
        await asyncio.sleep(1.0)
        assert len(montagens) <= 1, f"{len(montagens)} montagens sem emulador"
        assert not tabela.viva

        antes = len(montagens)
        pediu = time.monotonic()
        _mandar(daemon._servidor_dsu.porta, _INSCRICAO)
        assert await _espera(lambda: len(montagens) > antes)
        assert montagens[antes] - pediu < 0.05, "a tabela demorou a nascer com o cliente"
        assert tabela.viva

        antes = len(montagens)
        bus.publish(EventTopic.CONTROLLER_CONNECTED, {"uniq": "aa:bb:cc:00:00:01"})
        assert await _espera(lambda: len(montagens) > antes, limite=0.3)

        assert await _espera(lambda: not tabela.viva, limite=2.0), "o último cliente saiu"
        quietas = len(montagens)
        await asyncio.sleep(0.3)
        assert len(montagens) == quietas
        assert esperas.prazos[-1] is None, "o fio não voltou à espera sem prazo"
    finally:
        await dsu_m8.stop_dsu(daemon)
    assert daemon._tarefa_dsu is None and daemon._servidor_dsu is None


_GIRO_E_ACELEROMETRO = slice(1 + 15, 1 + 15 + 12)


_CARIMBO = slice(1 + 15 + 12, 1 + 15 + 16)


_CALIBRACAO_DO_FISICO = bytes([0x05]) + bytes(range(0xA0, 0xA0 + 40))


_CALIBRACAO_CANONICA = bytes([0x05]) + bytes(range(40))


def _report(
    transporte: str, contador: int, giro_e_acel: bytes, carimbo: int, clique: bool = False
) -> bytes:
    janela = bytearray(MOTION_WINDOW_LEN)
    janela[0:12] = giro_e_acel
    janela[12:16] = carimbo.to_bytes(4, "little")
    if transporte == "cabo":
        cru = bytearray(64)
        cru[0], base = 0x01, 1
        cru[53] = 0x29
    else:
        cru = bytearray(INPUT_REPORT_BT_SIZE)
        cru[0], cru[1], base = 0x31, 0x01, 2
    cru[base : base + 6] = bytes([0x80, 0x80, 0x80, 0x80, 0, 0])
    inicio = base + CONTADOR_DE_REPORT_OFFSET
    cru[inicio : inicio + 4] = contador.to_bytes(4, "little")
    cru[base + 15 : base + 15 + MOTION_WINDOW_LEN] = janela
    cru[base + BUTTONS2_OFFSET] = 0x02 if clique else 0
    if transporte != "cabo":
        cru[-4:] = bt_crc32(cru[:-4], seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    return bytes(cru)


class _Fio:
    def __init__(
        self, calibracao: bytes | None = None, jogador: int = 1, lido: Any = None,
    ) -> None:
        self.relogio = _Relogio()
        self._leitura, self._escrita = os.pipe()
        os.set_blocking(self._leitura, False)
        os.set_blocking(self._escrita, False)
        self.pad = uhid.UhidDualSense(
            player=jogador,
            calibration_0x05=calibracao,
            time_fn=self.relogio,
            sleep_fn=lambda _s: None,
        )
        self.pad._fd = self._escrita
        self.pad.set_motion_streaming(True)
        self.pad._game_open = True
        self.jogo = True
        self.leitor = PhysicalReportReader(
            lambda: None, self.pad, time_fn=self.relogio, jogo_aberto=lambda: self.jogo,
            pad_lido=lido and lido(self.pad),
        )

    def chega(self, report: bytes) -> None:
        self.relogio.agora += 0.004
        self.leitor._processar(report, self.relogio.agora)

    def o_jogo_leu(self) -> list[bytes]:
        return [r for r in self.tudo_que_o_jogo_leu() if any(r[_CARIMBO])]

    def tudo_que_o_jogo_leu(self) -> list[bytes]:
        lidos: list[bytes] = []
        with contextlib.suppress(BlockingIOError):
            pedaco = os.read(self._leitura, 65536)
            i = 0
            while i + 6 <= len(pedaco):
                tipo, tamanho = struct.unpack_from("<IH", pedaco, i)
                assert tipo == uhid.UHID_INPUT2
                lidos.append(pedaco[i + 6 : i + 6 + tamanho])
                i += 6 + tamanho
        return lidos

    def fechar(self) -> None:
        self.pad._fd = None
        for fd in (self._leitura, self._escrita):
            with contextlib.suppress(OSError):
                os.close(fd)


@pytest.fixture
def abrir() -> Iterator[type[_Fio]]:
    abertos: list[_Fio] = []

    class _Aberto(_Fio):
        def __init__(
            self, calibracao: bytes | None = None, jogador: int = 1, lido: Any = None,
        ) -> None:
            super().__init__(calibracao, jogador, lido)
            abertos.append(self)

    yield _Aberto
    for fio in abertos:
        fio.fechar()


_GIRO_A = bytes([0x10, 0x01, 0x20, 0x02, 0x30, 0x03, 0x40, 0x04, 0x50, 0x05, 0x60, 0x06])


_GIRO_B = bytes([0x11, 0x81, 0x21, 0x82, 0x31, 0x83, 0x41, 0x84, 0x51, 0x85, 0x61, 0x86])


@pytest.mark.parametrize("jogador", [1, 2, 3, 4])
@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_o_giro_e_o_acelerometro_do_fisico_chegam_ao_jogo_e_andam(
    abrir: type[_Fio], transporte: str, jogador: int,
) -> None:
    fio = abrir(jogador=jogador)
    fio.chega(_report(transporte, 1, bytes(12), 4000))
    fio.o_jogo_leu()
    fio.chega(_report(transporte, 2, _GIRO_A, 5250))
    fio.chega(_report(transporte, 3, _GIRO_B, 6500))
    lidos = fio.o_jogo_leu()
    assert [r[_GIRO_E_ACELEROMETRO] for r in lidos] == [_GIRO_A, _GIRO_B], (
        "movimento.giroscopio.jogo e movimento.acelerometro.jogo")
    assert _GIRO_A != _GIRO_B


def _o_giro_chegou(lidos: list[bytes]) -> bool:
    return any(r[_GIRO_E_ACELEROMETRO] in (_GIRO_A, _GIRO_B) for r in lidos)


@pytest.mark.parametrize("jogador", [1, 2, 3, 4])
@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_sem_jogo_aberto_o_movimento_nao_vai_ao_pad_e_os_botoes_vao(
    abrir: type[_Fio], transporte: str, jogador: int,
) -> None:
    fio = abrir(jogador=jogador)
    fio.jogo = False
    for n in range(1, 201):
        fio.chega(_report(transporte, n, _GIRO_A if n % 2 else _GIRO_B, 4000 + n * 1250))
    assert not _o_giro_chegou(fio.tudo_que_o_jogo_leu())
    assert fio.pad.motion_forward_count == 0
    assert fio.pad.motion_streaming is False
    fio.pad.forward_buttons(frozenset({"cross"}))
    fio.chega(_report(transporte, 201, _GIRO_A, 300000, clique=True))
    lidos = fio.tudo_que_o_jogo_leu()
    assert any(r[1 + 7] & 0x20 for r in lidos)
    assert any(r[1 + BUTTONS2_OFFSET] & 0x02 for r in lidos)
    assert not _o_giro_chegou(lidos)


@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_o_repasse_do_movimento_vira_com_o_jogo_no_primeiro_relato(
    abrir: type[_Fio], transporte: str,
) -> None:
    fio = abrir()
    fio.jogo = False
    fio.chega(_report(transporte, 1, _GIRO_A, 4000))
    fio.chega(_report(transporte, 2, _GIRO_B, 5250))
    assert not _o_giro_chegou(fio.tudo_que_o_jogo_leu())
    fio.jogo = True
    fio.chega(_report(transporte, 3, _GIRO_A, 6500))
    assert [r[_GIRO_E_ACELEROMETRO] for r in fio.o_jogo_leu()] == [_GIRO_A]
    fio.chega(_report(transporte, 4, _GIRO_B, 7750))
    assert [r[_GIRO_E_ACELEROMETRO] for r in fio.o_jogo_leu()] == [_GIRO_B]
    fio.jogo = False
    fio.chega(_report(transporte, 5, _GIRO_A, 9000))
    fio.chega(_report(transporte, 6, _GIRO_B, 10250))
    assert not _o_giro_chegou(fio.tudo_que_o_jogo_leu())
    assert fio.pad.motion_streaming is False


def test_todo_leitor_do_servico_pergunta_o_jogo_ao_sinal_de_jogo() -> None:
    raiz = Path(__file__).resolve().parents[2] / "src" / "hefesto_dualsense4unix"
    achados: dict[str, str] = {}
    for arquivo in sorted(raiz.rglob("*.py")):
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
            if not (isinstance(no, ast.Call) and getattr(no.func, "id", getattr(no.func, "attr", "")) == "PhysicalReportReader"):
                continue
            jogo = next((k.value for k in no.keywords if k.arg == "jogo_aberto"), None)
            corpo = jogo.body if isinstance(jogo, ast.Lambda) else None
            chama = corpo.func.id if isinstance(corpo, ast.Call) and isinstance(corpo.func, ast.Name) else ""
            lido = next((k.value for k in no.keywords if k.arg == "pad_lido"), None)
            pergunta = lido.func.id if isinstance(lido, ast.Call) and isinstance(lido.func, ast.Name) else ""
            achados[f"{arquivo.relative_to(raiz)}:{no.lineno}"] = f"{chama} {pergunta}"
    assert len(achados) >= 2
    certo = "_autoridade_do_jogo quem_le_o_movimento"
    assert {lugar: chama for lugar, chama in achados.items() if chama != certo} == {}


SO_O_PAD_QUE_UM_JOGO_LE = "D-2112-O-MOVIMENTO-VAI-SO-AO-PAD-QUE-UM-JOGO-LE"


def _segura(raiz: Path, pid: int, comm: str, no: Path) -> None:
    pasta = raiz / str(pid) / "fd"
    pasta.mkdir(parents=True, exist_ok=True)
    (pasta.parent / "comm").write_text(comm, encoding="utf-8")
    (pasta.parent / "cmdline").write_text(comm, encoding="utf-8")
    (pasta / str(len(list(pasta.iterdir())) + 3)).symlink_to(no)


O_PAD_QUE_CHEGA_RECEBE_ATE_A_VARREDURA = "D-2112-O-PAD-QUE-CHEGA-RECEBE-O-MOVIMENTO-ATE-A-PRIMEIRA-VARREDURA"


def _nos_de_mentira(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, jogadores: Any,
) -> tuple[dict[tuple[int, str], Path], dict[str, int], dict[str, Any]]:
    from hefesto_dualsense4unix.integrations import no_do_vpad
    from hefesto_dualsense4unix.integrations import quem_segura_o_pad as qsp

    classe, dev, raiz = tmp_path / "sys" / "class", tmp_path / "dev", tmp_path / "proc"
    monkeypatch.setattr(no_do_vpad, "RAIZ_CLASS_INPUT", str(classe / "input"))
    monkeypatch.setattr(no_do_vpad, "RAIZ_DEV_INPUT", str(dev / "input"))
    (dev / "input").mkdir(parents=True)
    raiz.mkdir()
    nos: dict[tuple[int, str], Path] = {}
    for j in jogadores:
        for k, sufixo in enumerate(("", " Motion Sensors", " Touchpad")):
            entrada = classe / "hidraw" / f"hidraw{j}" / "device" / "input" / f"input{j}{k}"
            (entrada / f"event{j}{k}").mkdir(parents=True)
            (entrada / "uevent").write_text("", encoding="utf-8")
            (entrada / "name").write_text(f"DualSense Wireless Controller{sufixo}\n", encoding="utf-8")
        nos[j, "evdev"], nos[j, "movimento"] = dev / "input" / f"event{j}0", dev / "input" / f"event{j}1"
        nos[j, "hidraw"] = dev / f"hidraw{j}"
        for no in (nos[j, "evdev"], nos[j, "movimento"], nos[j, "hidraw"]):
            no.write_text("", encoding="utf-8")
    jogador: dict[str, int] = {}
    monkeypatch.setattr(qsp, "resolver_no_do_vpad", lambda uniq, **_k: {
        "evdev": str(nos[jogador[uniq], "evdev"]), "hidraw": str(nos[jogador[uniq], "hidraw"])})
    return nos, jogador, {"raiz_proc": str(raiz), "meu_pid": 1}


@pytest.mark.parametrize("no_lido", ["movimento", "hidraw"])
@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_com_jogo_aberto_o_movimento_vai_so_ao_pad_que_um_jogo_le(
    abrir: type[_Fio], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, transporte: str, no_lido: str,
) -> None:
    from hefesto_dualsense4unix.integrations import quem_segura_o_pad as qsp

    assert SO_O_PAD_QUE_UM_JOGO_LE and O_PAD_QUE_CHEGA_RECEBE_ATE_A_VARREDURA
    nos, jogador, opcoes = _nos_de_mentira(tmp_path, monkeypatch, (1, 2, 3))
    raiz = Path(opcoes["raiz_proc"])
    quem = qsp.QuemSeguraOsPads()
    fios = {j: abrir(jogador=j, lido=lambda pad: lambda: quem.le_o_movimento(pad)) for j in (1, 2)}
    pads = {f"p{j}": fio.pad for j, fio in fios.items()}
    jogador.update({fio.pad.mac: j for j, fio in fios.items()})
    _segura(raiz, 30, "steam", nos[1, "hidraw"])
    _segura(raiz, 40, "jogo.exe", nos[1, "evdev"])
    _segura(raiz, 40, "jogo.exe", nos[2, "evdev"])
    quem(pads, **opcoes)
    for n in range(1, 101):
        for fio in fios.values():
            fio.chega(_report(transporte, n, _GIRO_A if n % 2 else _GIRO_B, 4000 + n * 1250, clique=n == 100))
    for fio in fios.values():
        lidos = fio.tudo_que_o_jogo_leu()
        assert not _o_giro_chegou(lidos) and fio.pad.motion_forward_count == 0
        assert any(r[1 + BUTTONS2_OFFSET] & 0x02 for r in lidos)
    with open(nos[2, no_lido], "rb"):
        _segura(raiz, 40, "jogo.exe", nos[2, no_lido])
        assert _ate(lambda: quem.le_o_movimento(fios[2].pad))
        for fio in fios.values():
            fio.chega(_report(transporte, 101, _GIRO_A, 300000))
        assert [r[_GIRO_E_ACELEROMETRO] for r in fios[2].o_jogo_leu()] == [_GIRO_A]
        assert not _o_giro_chegou(fios[1].tudo_que_o_jogo_leu())
        quem(pads, **opcoes)
        assert quem.le_o_movimento(fios[2].pad) and not quem.le_o_movimento(fios[1].pad)
    (raiz / "40" / "fd" / "5").unlink()
    assert _ate(lambda: (quem(pads, **opcoes), not quem.le_o_movimento(fios[2].pad))[1])
    for fio in fios.values():
        fio.chega(_report(transporte, 102, _GIRO_B, 301250))
        assert not _o_giro_chegou(fio.tudo_que_o_jogo_leu())
    assert fios[2].pad.motion_streaming is False
    volta = abrir(jogador=1, lido=lambda pad: lambda: quem.le_o_movimento(pad))
    jogador[volta.pad.mac] = 3
    pads["p1"] = volta.pad
    with open(nos[3, no_lido], "rb"):
        _segura(raiz, 50, "jogo.exe", nos[3, no_lido])
        volta.chega(_report(transporte, 1, _GIRO_A, 400000))
        assert [r[_GIRO_E_ACELEROMETRO] for r in volta.o_jogo_leu()] == [_GIRO_A]
        quem(pads, **opcoes)
        volta.chega(_report(transporte, 2, _GIRO_B, 401250))
        assert [r[_GIRO_E_ACELEROMETRO] for r in volta.o_jogo_leu()] == [_GIRO_B]
        assert not quem.le_o_movimento(fios[2].pad)


def test_a_abertura_por_quem_nao_e_jogo_sai_na_varredura_que_a_viu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.integrations import quem_segura_o_pad as qsp

    nos, jogador, opcoes = _nos_de_mentira(tmp_path, monkeypatch, (1,))
    pad = SimpleNamespace(mac="aa:bb:cc:00:00:01", name="DualSense Wireless Controller")
    jogador[pad.mac] = 1
    quem = qsp.QuemSeguraOsPads(aviso=qsp.AvisoDeAbertura(fio=False))
    quem({"p1": pad}, **opcoes)
    assert not quem.le_o_movimento(pad)
    with open(nos[1, "hidraw"], "rb"):
        _segura(Path(opcoes["raiz_proc"]), 30, "steam", nos[1, "hidraw"])
        quem({"p1": pad}, **opcoes)
        assert not quem.le_o_movimento(pad)
        quem({"p1": pad}, **opcoes)
        assert not quem.le_o_movimento(pad)


O_GIRO_SEGUE_PELA_STEAM_NA_EXCECAO = "O-GIRO-SEGUE-PELA-STEAM-QUANDO-O-STEAM-INPUT-E-A-EXCECAO-01"


@pytest.mark.parametrize("no_lido", ["movimento", "hidraw"])
@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_na_excecao_do_steam_input_a_steam_que_le_o_pad_leva_o_giro_e_nao_segura_o_motor(
    abrir: type[_Fio], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, transporte: str, no_lido: str,
) -> None:
    from hefesto_dualsense4unix.integrations import quem_segura_o_pad as qsp

    assert O_GIRO_SEGUE_PELA_STEAM_NA_EXCECAO
    nos, jogador, opcoes = _nos_de_mentira(tmp_path, monkeypatch, (1, 2, 3, 4))
    daemon = SimpleNamespace(_steam_input_excecao=False)
    quem = qsp.leitor_do_dono(daemon)
    fios = {j: abrir(jogador=j, lido=lambda pad: lambda: quem.le_o_movimento(pad)) for j in (1, 2, 3, 4)}
    pads = {f"p{j}": fio.pad for j, fio in fios.items()}
    jogador.update({fio.pad.mac: j for j, fio in fios.items()})
    for j in fios:
        _segura(Path(opcoes["raiz_proc"]), 30, "steam", nos[j, no_lido])
    for n, excecao in enumerate((False, True, False), start=1):
        daemon._steam_input_excecao = excecao
        assert quem(pads, **opcoes) == {}
        for fio in fios.values():
            fio.chega(_report(transporte, n, _GIRO_A, 4000 + n * 1250))
            assert [r[_GIRO_E_ACELEROMETRO] for r in fio.o_jogo_leu()] == ([_GIRO_A] if excecao else [])


class _PadQueConta:
    player = 1
    game_open = True

    def __init__(self) -> None:
        self.streaming: list[bool] = []
        self.janelas: list[bytes] = []

    def set_motion_streaming(self, on: bool) -> None:
        self.streaming.append(bool(on))

    def forward_motion(self, janela: bytes, **_como: bool) -> None:
        self.janelas.append(bytes(janela))


def _ate(condicao: Any, prazo: float = 3.0) -> bool:
    import time

    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.005)
    return bool(condicao())


class _Descritores:
    def __init__(self) -> None:
        self._nossos: set[str] = set()

    def anotar(self, par: tuple[int, int]) -> tuple[int, int]:
        self._nossos.update(os.readlink(f"/proc/self/fd/{fd}") for fd in par)
        return par

    def __call__(self) -> int:
        abertos = 0
        for fd in os.listdir("/proc/self/fd"):
            with contextlib.suppress(OSError):
                abertos += os.readlink(f"/proc/self/fd/{fd}") in self._nossos
        return abertos


@pytest.fixture
def descritores(monkeypatch: pytest.MonkeyPatch) -> _Descritores:
    from hefesto_dualsense4unix.core import physical_report_reader as modulo

    contados, novo = _Descritores(), modulo._novo_wake_pipe
    monkeypatch.setattr(modulo, "_novo_wake_pipe", lambda: contados.anotar(novo()))
    return contados


def test_o_controle_que_sai_e_volta_noutra_porta_segue_o_jogo_sem_descritor_preso(
    descritores: _Descritores,
) -> None:
    pad = _PadQueConta()
    jogo = [True]
    portas: list[str] = ["/dev/mentira-porta-1"]
    escritas: list[int] = []

    def abrir(_caminho: str) -> int:
        leitura, escrita = descritores.anotar(os.pipe())
        escritas.append(escrita)
        return leitura

    leitor = PhysicalReportReader(
        lambda: portas[-1], pad, opener=abrir, jogo_aberto=lambda: jogo[0]
    )
    leitor.start()
    try:
        assert _ate(lambda: pad.streaming == [True]), pad.streaming
        os.write(escritas[-1], _report("cabo", 1, _GIRO_A, 4000))
        assert _ate(lambda: len(pad.janelas) == 1)
        portas.append("/dev/mentira-porta-2")
        os.close(escritas[-1])
        assert _ate(lambda: pad.streaming == [True, False, True]), pad.streaming
        os.write(escritas[-1], _report("radio", 2, _GIRO_B, 5250))
        assert _ate(lambda: len(pad.janelas) == 2)
        assert pad.janelas[-1][:12] == _GIRO_B
        jogo[0] = False
        portas.append("/dev/mentira-porta-3")
        os.close(escritas[-1])
        assert _ate(lambda: len(escritas) == 3 and pad.streaming[-1] is False)
        os.write(escritas[-1], _report("cabo", 3, _GIRO_A, 6500))
        assert _ate(lambda: leitor._reports_seen == 3)
        assert len(pad.janelas) == 2
        assert pad.streaming == [True, False, True, False, False]
    finally:
        leitor.stop()
        with contextlib.suppress(OSError):
            os.close(escritas[-1])
    assert pad.streaming[-1] is False
    assert descritores() == 0


def _doctor_do_movimento(jogo: str, tmp_path: Path) -> str:
    import subprocess

    doctor = Path(__file__).resolve().parents[2] / "scripts" / "doctor.sh"
    res = subprocess.run(
        ["bash", "-c",
         f'set --; source "{doctor}"; '
         "_vpad_motion_event_nodes() { printf 'event4242\\n'; }; "
         "_a_emulacao_do_daemon() { printf 'enabled=True\\nflavor=dualsense\\nbackend=uhid\\n"
         f"jogo={jogo}\\n'; }}; "
         "_motion_node_sample() { printf 'silencio\\n'; }; "
         "check_vpad_motion"],
        capture_output=True, text=True, timeout=60, check=False,
        env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "XDG_RUNTIME_DIR": str(tmp_path)},
    )
    assert res.returncode == 0, res.stderr
    return res.stdout


def test_o_doctor_sem_jogo_nao_acusa_o_giroscopio_parado_e_com_jogo_amostra(
    tmp_path: Path,
) -> None:
    sem_jogo = _doctor_do_movimento("daemon", tmp_path)
    assert "[WARN]" not in sem_jogo, sem_jogo
    assert "sem jogo aberto" in sem_jogo
    com_jogo = _doctor_do_movimento("game", tmp_path)
    assert "event4242" in com_jogo and "[WARN]" in com_jogo, com_jogo


def _blueprint() -> dict[str, Any]:
    return {
        "descriptor": bytes([0x05, 0x01, 0x09, 0x05, 0xA1, 0x01]),
        "features": {
            0x05: _CALIBRACAO_CANONICA,
            0x09: bytes([0x09]) + bytes.fromhex("aabbcc000001") + bytes(13),
            0x20: bytes([0x20]) + bytes(63),
        },
    }


def _daemon_com_o_fisico(calibracao: bytes | None) -> Any:
    controle = SimpleNamespace(read_calibration=lambda: calibracao)
    return SimpleNamespace(controller=controle)


def test_a_calibracao_que_o_jogo_le_e_a_do_fisico_lida_pelo_daemon() -> None:
    lida = read_primary_calibration(_daemon_com_o_fisico(_CALIBRACAO_DO_FISICO))
    pad = uhid.UhidDualSense(player=1, blueprint=_blueprint(), calibration_0x05=lida)
    assert pad._features_com_mac_proprio()[0x05] == _CALIBRACAO_DO_FISICO


def test_o_fisico_sem_calibracao_deixa_o_jogo_com_a_canonica() -> None:
    lida = read_primary_calibration(_daemon_com_o_fisico(None))
    pad = uhid.UhidDualSense(player=1, blueprint=_blueprint(), calibration_0x05=lida)
    assert pad._features_com_mac_proprio()[0x05] == _CALIBRACAO_CANONICA


def _relato(
    transporte: str, n: int, *, toque: bool = False, mic: bool = False,
    bateria: int = 0x08, fone: int = 0x01,
) -> bytes:
    cru = bytearray(_report(transporte, n, _GIRO_A if n % 2 else _GIRO_B, 4000 + n * 1250))
    base = 1 if transporte == "cabo" else 2
    cru[base + BUTTONS2_OFFSET] = (0x02 if toque else 0) | (0x04 if mic else 0)
    cru[base + 52], cru[base + 53] = bateria, fone
    if transporte != "cabo":
        cru[-4:] = bt_crc32(bytes(cru[:-4]), seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    return bytes(cru)


class _PadDoLote:
    game_open = True

    def __init__(self, jogador: int = 1) -> None:
        self.player = jogador
        self.toques: list[bool] = []
        self.mics: list[bool] = []
        self.baterias: list[Any] = []
        self.fones: list[int] = []
        self.janelas: list[bytes] = []
        self.streaming: list[bool] = []

    def set_motion_streaming(self, on: bool) -> None:
        self.streaming.append(bool(on))

    forward_motion = _PadQueConta.forward_motion

    def forward_touchpad_click(self, pressed: bool) -> None:
        self.toques.append(pressed)

    def forward_mic_button(self, pressed: bool) -> None:
        self.mics.append(pressed)

    def forward_battery(self, percentual: Any, *, charging: bool, from_reader: bool) -> None:
        self.baterias.append(percentual)

    def forward_jack(self, status: int) -> None:
        self.fones.append(status)


class _Abridor:
    def __init__(self, descritores: _Descritores | None = None) -> None:
        self._descritores = descritores
        self.aberturas = 0
        self.vivos: list[int] = []

    def __call__(self, _caminho: str) -> int:
        leitura, escrita = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        if self._descritores is not None:
            self._descritores.anotar((leitura.fileno(), escrita.fileno()))
        self.aberturas += 1
        self.vivos.append(escrita.detach())
        return leitura.detach()

    def escrever(self, relato: bytes) -> None:
        for fd in list(self.vivos):
            try:
                os.write(fd, relato)
            except OSError:
                self.vivos.remove(fd)
                with contextlib.suppress(OSError):
                    os.close(fd)

    def fechar(self) -> None:
        for fd in self.vivos:
            with contextlib.suppress(OSError):
                os.close(fd)
        self.vivos.clear()


class _Controle:
    def __init__(
        self, caminho: str, transporte: str = "cabo", *, jogador: int = 1,
        com_hidapi: bool = False, pad: Any = None,
    ) -> None:
        from hefesto_dualsense4unix.core import backend_pydualsense as bk

        self.transporte = transporte
        self.caminho = caminho
        lado, self._escrita = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self._escrita.setblocking(False)
        lado.setblocking(False)
        self._lado = lado
        dispositivo: Any = (
            _HidapiDeMentira(lado) if com_hidapi else bk._DispositivoPorFd(lado.detach())
        )
        self.handle = bk._PinnedPyDualSense(caminho.encode(), is_edge=False, dispositivo=dispositivo)
        tipo = bk.ConnectionType.USB if transporte == "cabo" else bk.ConnectionType.BT
        self.handle.determineConnectionType = lambda: self.handle._fixar_o_transporte(tipo)
        self.handle.init()
        self.abridor = _Abridor()
        self.jogo = [False]
        self.pad = pad if pad is not None else _PadDoLote(jogador)
        self.contadores: list[int] = []
        self.leitor = PhysicalReportReader(
            lambda: self.caminho, self.pad, opener=self.abridor,
            jogo_aberto=lambda: self.jogo[0],
        )
        observar = self.leitor._observe_contador

        def contar(report: bytes, base: int) -> None:
            inicio = base + CONTADOR_DE_REPORT_OFFSET
            self.contadores.append(int.from_bytes(report[inicio : inicio + 4], "little"))
            observar(report, base)

        self.leitor._observe_contador = contar  # type: ignore[method-assign]

    def chega(self, relato: bytes) -> None:
        self._escrita.send(relato)
        self.abridor.escrever(relato)

    def ligar(self) -> None:
        from hefesto_dualsense4unix.core.physical_report_reader import fonte_do_lote

        assert _ate(lambda: getattr(fonte_do_lote(self.caminho), "voltas", 0) > 0)
        self.leitor.start()

    def fechar(self) -> None:
        self.leitor.stop()
        self.handle.close()
        self.abridor.fechar()
        self._escrita.close()
        with contextlib.suppress(OSError):
            self._lado.close()


class _HidapiDeMentira:
    def __init__(self, lado: Any) -> None:
        self._lado = lado

    def read(self, length: int, timeout_ms: int = 0) -> bytes | None:
        try:
            return bytes(self._lado.recv(length))
        except BlockingIOError:
            return None

    def write(self, data: Any) -> int:
        return len(bytes(data))

    def close(self) -> None:
        self._lado.close()


@pytest.fixture
def controles(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[_Controle]]:
    from hefesto_dualsense4unix.core import backend_pydualsense as bk

    real = bk._ler_sem_espera

    def sem_espera(dispositivo: Any) -> None:
        if isinstance(dispositivo, _HidapiDeMentira):
            return
        real(dispositivo)

    monkeypatch.setattr(bk, "_ler_sem_espera", sem_espera)
    feitos: list[_Controle] = []
    yield feitos
    for controle in feitos:
        controle.fechar()


@pytest.mark.parametrize("com_hidapi", [False, True], ids=["fd_do_broker", "hidapi"])
@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_sem_jogo_o_lote_entrega_todo_relato_e_o_clique_curto_nao_se_perde(
    controles: list[_Controle], transporte: str, com_hidapi: bool,
) -> None:
    from hefesto_dualsense4unix.core.physical_report_reader import fonte_do_lote

    controle = _Controle(f"/dev/mentira-lote-{transporte}-{com_hidapi}", transporte,
                         com_hidapi=com_hidapi)
    controles.append(controle)
    controle.ligar()
    assert _ate(lambda: controle.leitor.no_lote)
    for n in range(1, 65):
        controle.chega(_relato(transporte, n, toque=n == 10, mic=n == 20,
                               bateria=0x08 if n < 40 else 0x05, fone=0x01 if n < 50 else 0x00))
    assert _ate(lambda: controle.contadores[-1:] == [64])
    assert controle.contadores == list(range(1, 65))
    assert controle.pad.toques == [False, True, False]
    assert controle.pad.mics == [False, True, False]
    assert controle.pad.baterias == [85, 55]
    assert controle.pad.fones == [0x01, 0x00]
    assert controle.pad.janelas == []
    assert controle.abridor.aberturas == 0
    fonte = fonte_do_lote(controle.caminho)
    assert fonte is not None and fonte.assinantes == 1
    controle.handle.close()
    assert _ate(lambda: controle.abridor.aberturas == 1, prazo=0.25)
    assert fonte_do_lote(controle.caminho) is None


@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_a_virada_do_jogo_nao_perde_nem_repete_relato_e_o_movimento_chega_no_primeiro_do_fd(
    controles: list[_Controle], transporte: str,
) -> None:
    import threading
    import time

    from hefesto_dualsense4unix.core.physical_report_reader import avisar_que_o_jogo_mudou

    controle = _Controle(f"/dev/mentira-virada-{transporte}", transporte)
    controles.append(controle)
    controle.ligar()
    assert _ate(lambda: controle.leitor.no_lote)
    parar = threading.Event()
    escritos: list[float] = []

    def alimentar() -> None:
        n = 0
        while not parar.is_set():
            n += 1
            controle.chega(_relato(transporte, n, toque=bool(n % 2)))
            escritos.append(time.monotonic())
            time.sleep(0.002)

    fio = threading.Thread(target=alimentar, daemon=True)
    fio.start()
    try:
        for jogo in (True, False, True, False):
            time.sleep(0.15)
            controle.jogo[0] = jogo
            avisar_que_o_jogo_mudou()
            if jogo:
                assert _ate(lambda: controle.abridor.vivos != [] and controle.pad.janelas != [])
            else:
                assert _ate(lambda: controle.leitor.no_lote)
        time.sleep(0.1)
    finally:
        parar.set()
        fio.join()
    total = len(escritos)
    assert _ate(lambda: controle.contadores[-1:] == [total]), controle.contadores[-3:]
    assert controle.contadores == list(range(1, total + 1))
    assert controle.abridor.aberturas == 2
    assert controle.abridor.vivos == []
    carimbos = [int.from_bytes(j[12:16], "little") for j in controle.pad.janelas]
    assert carimbos == sorted(set(carimbos))
    assert controle.pad.streaming == [False, True, False, True, False]
    alternou = [a != b for a, b in zip(controle.pad.toques, controle.pad.toques[1:], strict=False)]
    assert all(alternou)


class _PadXbox:
    backend = "uinput"
    player = 1

    def forward_analog(self, **_eixos: int) -> None:
        return None

    def forward_buttons(self, _apertados: frozenset[str]) -> None:
        return None


def test_no_modo_xbox_o_lote_segue_o_mudo_e_sem_pad_virtual_ninguem_assina(
    controles: list[_Controle],
) -> None:
    from hefesto_dualsense4unix.core.physical_report_reader import fonte_do_lote
    from hefesto_dualsense4unix.daemon.subsystems.gamepad import start_motion_reader

    sem_pad = _Controle("/dev/mentira-sem-pad", "radio")
    controles.append(sem_pad)
    daemon = SimpleNamespace(controller=SimpleNamespace(hidraw_path=lambda: sem_pad.caminho),
                             _motion_reader=None)
    start_motion_reader(daemon, None)
    assert daemon._motion_reader is None
    fonte = fonte_do_lote(sem_pad.caminho)
    assert fonte is not None
    assert _ate(lambda: fonte.voltas > 3)
    assert fonte.assinantes == 0
    xbox = _Controle("/dev/mentira-xbox", "cabo", pad=_PadXbox())
    controles.append(xbox)
    xbox.ligar()
    assert _ate(lambda: xbox.leitor.no_lote)
    for n in range(1, 11):
        xbox.chega(_relato("cabo", n, toque=n == 5, mic=n == 6))
    assert _ate(lambda: xbox.contadores[-1:] == [10])
    assert _ate(lambda: xbox.leitor.mudo, prazo=2.0)
    assert xbox.leitor.no_lote
    xbox.chega(_relato("cabo", 11))
    assert _ate(lambda: not xbox.leitor.mudo)
    xbox.jogo[0] = True
    assert _ate(lambda: xbox.abridor.vivos != [])
    xbox.chega(_relato("cabo", 12))
    assert _ate(lambda: xbox.contadores[-1:] == [12])
    assert xbox.contadores == list(range(1, 13))
    assert xbox.leitor.quedas_do_lote == 0


class _FonteNaMao:
    def __init__(self, caminho: str) -> None:
        import threading
        import time

        from hefesto_dualsense4unix.core.physical_report_reader import FonteDoLote

        self.andando = andando = threading.Event()
        andando.set()

        class _NaMao(FonteDoLote):
            volta_em = property(lambda f: time.monotonic() if andando.is_set() else f.em,
                                lambda f, em: setattr(f, "em", em))

        self._acordou = threading.Event()
        self.fonte = _NaMao(caminho, self._acordou.set).publicar()
        self.fila: list[bytes] = []
        self._parar = threading.Event()
        self._fio = threading.Thread(target=self._girar, daemon=True)
        self._fio.start()

    def _girar(self) -> None:
        import time

        while not self._parar.is_set():
            if self.andando.is_set():
                comecou = time.monotonic()
                lote, self.fila = self.fila, []
                self.fonte.entregar(lote, comecou)
            self._acordou.wait(0.008)
            self._acordou.clear()

    def entregue(self) -> bool:
        if self.fila:
            return False
        volta = self.fonte.voltas
        return _ate(lambda: self.fonte.voltas >= volta + 2, prazo=0.5)

    def parar(self) -> None:
        self._parar.set()
        self._fio.join()
        self.fonte.encerrar()


def test_o_fio_do_controle_parado_ou_morto_devolve_o_leitor_ao_proprio_descritor_com_fato_no_log(
) -> None:
    import structlog

    mao = _FonteNaMao("/dev/mentira-rede")
    abridor = _Abridor()
    pad = _PadDoLote()
    leitor = PhysicalReportReader(lambda: "/dev/mentira-rede", pad, opener=abridor,
                                  jogo_aberto=lambda: False)
    try:
        with structlog.testing.capture_logs() as registros:
            leitor.start()
            assert _ate(lambda: leitor.no_lote)
            mao.fila.append(_relato("radio", 1, toque=True))
            assert _ate(lambda: pad.toques == [True])
            mao.andando.clear()
            assert _ate(lambda: abridor.vivos != [], prazo=2.0)
            assert leitor.quedas_do_lote == 1
            abridor.escrever(_relato("radio", 2, toque=False, mic=True))
            assert _ate(lambda: pad.toques == [True, False] and pad.mics[-1:] == [True])
            mao.andando.set()
            assert _ate(lambda: leitor.no_lote)
            assert _ate(lambda: _sem_par(abridor))
            mao.parar()
            assert _ate(lambda: abridor.aberturas == 2 and not leitor.no_lote, prazo=0.25)
        eventos = [r["event"] for r in registros]
        assert "motion_reader_lote_parou" in eventos
        assert "motion_reader_lote_caiu" in eventos
    finally:
        leitor.stop()
        abridor.fechar()
        mao.parar()


def _sem_par(abridor: _Abridor) -> bool:
    abridor.escrever(b"")
    return abridor.vivos == []


@pytest.mark.parametrize("ordem", [(1, 2, 3, 4), (4, 2, 1, 3)])
def test_p1_a_p4_no_cabo_e_no_radio_fecham_o_descritor_sem_jogo_reabrem_com_jogo_e_seguem_noutra_porta(
    ordem: tuple[int, ...], descritores: _Descritores,
) -> None:
    from hefesto_dualsense4unix.core.physical_report_reader import avisar_que_o_jogo_mudou

    transporte = {1: "cabo", 2: "radio", 3: "radio", 4: "cabo"}
    portas = {j: [f"/dev/mentira-p{j}-porta-1"] for j in ordem}
    maos = {j: _FonteNaMao(portas[j][-1]) for j in ordem}
    abridores = {j: _Abridor(descritores) for j in ordem}
    pads = {j: _PadDoLote(j) for j in ordem}
    jogo = [False]
    leitores = {
        j: PhysicalReportReader(lambda _j=j: portas[_j][-1], pads[j], opener=abridores[j],
                                jogo_aberto=lambda: jogo[0])
        for j in ordem
    }
    try:
        for leitor in leitores.values():
            leitor.start()
        assert _ate(lambda: all(lt.no_lote for lt in leitores.values()))
        assert descritores() == 2 * len(ordem)
        assert all(a.aberturas == 0 for a in abridores.values())
        for j in ordem:
            maos[j].fila.append(_relato(transporte[j], 1, toque=True))
        assert _ate(lambda: all(p.toques == [True] for p in pads.values()))
        jogo[0] = True
        avisar_que_o_jogo_mudou()
        assert _ate(lambda: all(len(a.vivos) == 1 for a in abridores.values()))
        assert descritores() == 4 * len(ordem)
        for j in ordem:
            abridores[j].escrever(_relato(transporte[j], 2))
        assert _ate(lambda: all(len(p.janelas) == 1 for p in pads.values()))
        jogo[0] = False
        avisar_que_o_jogo_mudou()
        for j in ordem:
            abridores[j].escrever(_relato(transporte[j], 3))
        assert _ate(lambda: all(lt.no_lote for lt in leitores.values()))
        assert _ate(lambda: all(_sem_par(a) for a in abridores.values()))
        assert descritores() == 2 * len(ordem)
        volta = ordem[1]
        velha = maos[volta]
        maos[volta] = _FonteNaMao(f"/dev/mentira-p{volta}-porta-2")
        portas[volta].append(maos[volta].fonte.caminho)
        velha.parar()
        assert _ate(lambda: maos[volta].fonte.assinantes == 1)
        assert velha.fonte.assinantes == 0
        assert _ate(lambda: leitores[volta].no_lote)
        assert abridores[volta].aberturas == 1
        maos[volta].fila.append(_relato("radio" if transporte[volta] == "cabo" else "cabo", 4))
        assert _ate(maos[volta].entregue)
        assert pads[volta].toques[-1:] == [False]
        jogo[0] = True
        avisar_que_o_jogo_mudou()
        assert _ate(lambda: len(abridores[volta].vivos) == 1)
        abridores[volta].escrever(_relato("radio" if transporte[volta] == "cabo" else "cabo", 5))
        assert _ate(lambda: len(pads[volta].janelas) == 2)
        assert all(p.janelas[0][:12] in (_GIRO_A, _GIRO_B) for p in pads.values())
    finally:
        for leitor in leitores.values():
            leitor.stop()
        for abridor in abridores.values():
            abridor.fechar()
        for mao in maos.values():
            mao.parar()
    assert descritores() == 0


def test_a_borda_do_sinal_de_jogo_acorda_o_leitor_do_lote_na_hora() -> None:
    from hefesto_dualsense4unix.daemon.subsystems.game_signal import GameSignal

    sinal = GameSignal()
    mao = _FonteNaMao("/dev/mentira-borda")
    abridor = _Abridor()
    leitor = PhysicalReportReader(lambda: "/dev/mentira-borda", _PadDoLote(), opener=abridor,
                                  jogo_aberto=lambda: sinal.authority == "game")
    try:
        leitor.start()
        assert _ate(lambda: leitor.no_lote)
        mao.andando.clear()
        sinal.evaluate("game", session_open=True)
        assert _ate(lambda: abridor.aberturas == 1, prazo=0.2)
    finally:
        leitor.stop()
        abridor.fechar()
        mao.parar()


def _carimbo(janela: bytes) -> int:
    return int.from_bytes(janela[12:16], "little")


@pytest.mark.parametrize("abertura", ["rapida", "com_uma_volta_no_meio"])
def test_o_relato_que_chega_enquanto_o_descritor_reabre_e_o_primeiro_movimento_pelo_lote(
    abertura: str,
) -> None:
    from hefesto_dualsense4unix.core.physical_report_reader import avisar_que_o_jogo_mudou

    caminho = f"/dev/mentira-reabre-{abertura}"
    mao = _FonteNaMao(caminho)
    abridor = _Abridor()
    pad = _PadDoLote()
    jogo = [False]

    def abrir(c: str) -> int:
        mao.fila.append(_relato("radio", 5))
        if abertura == "com_uma_volta_no_meio":
            assert _ate(mao.entregue, prazo=1.0)
        return abridor(c)

    leitor = PhysicalReportReader(lambda: caminho, pad, opener=abrir, jogo_aberto=lambda: jogo[0])
    try:
        leitor.start()
        assert _ate(lambda: leitor.no_lote)
        mao.fila.append(_relato("radio", 4, toque=True))
        assert _ate(lambda: pad.toques == [True])
        jogo[0] = True
        avisar_que_o_jogo_mudou()
        assert _ate(lambda: len(pad.janelas) == 1)
        assert _carimbo(pad.janelas[0]) == _carimbo(_relato("radio", 5)[2 + 15:])
        assert _ate(lambda: mao.fonte.assinantes == 0 and abridor.vivos != [])
        for n in (3, 5, 6):
            abridor.escrever(_relato("radio", n))
        assert _ate(lambda: len(pad.janelas) == 2)
        assert [_carimbo(j) for j in pad.janelas] == [
            _carimbo(_relato("radio", n)[2 + 15:]) for n in (5, 6)
        ]
        assert pad.toques == [True, False]
    finally:
        leitor.stop()
        abridor.fechar()
        mao.parar()


def test_o_controle_que_volta_com_o_contador_do_comeco_nao_fica_mudo() -> None:
    caminho = "/dev/mentira-contador-do-comeco"
    mao = _FonteNaMao(caminho)
    abridor = _Abridor()
    pad = _PadDoLote()
    leitor = PhysicalReportReader(lambda: caminho, pad, opener=abridor, jogo_aberto=lambda: False)
    nova: _FonteNaMao | None = None
    try:
        leitor.start()
        assert _ate(lambda: leitor.no_lote)
        mao.fila.append(_relato("radio", 1_000_000, toque=True))
        assert _ate(lambda: pad.toques == [True])
        mao.parar()
        assert _ate(lambda: abridor.vivos != [])
        abridor.escrever(_relato("cabo", 1, mic=True))
        assert _ate(lambda: pad.toques == [True, False] and pad.mics[-1:] == [True])
        nova = _FonteNaMao(caminho)
        assert _ate(lambda: leitor.no_lote and nova is not None and nova.fonte.assinantes == 1)
        nova.fila.append(_relato("cabo", 2, toque=True))
        assert _ate(lambda: pad.toques == [True, False, True] and pad.mics[-1:] == [False])
    finally:
        leitor.stop()
        abridor.fechar()
        mao.parar()
        if nova is not None:
            nova.parar()


_NOMES_DO_RITMO = {
    "REPORT_THREAD_THROTTLE_SEC",
    "REPORT_THREAD_THROTTLE_MAX_SEC",
    "LIMITE_DO_LOTE_S",
    "PRAZO_DA_VIRADA_S",
}


_FUNCOES_DO_RITMO = {
    "FonteDoLote",
    "_girar_a_volta",
    "_dormir_a_volta",
    "_esvaziar_a_fila",
    "_fonte_que_serve",
    "_seguir_pelo_lote",
    "_receber_o_lote",
    "_alcancar_o_lote",
    "_mudar_para_o_lote",
}


def _ritmos_medidos(volta: str | None) -> list[float]:
    import subprocess
    import sys
    import textwrap

    import hefesto_dualsense4unix

    roteiro = textwrap.dedent(f"""
        import importlib.util, re, sys
        from pathlib import Path
        import hefesto_dualsense4unix.core as core
        arquivo = Path(core.__file__).parent / "ritmo_do_fio.py"
        texto = arquivo.read_text(encoding="utf-8")
        if {volta is not None!r}:
            texto, trocas = re.subn(
                r"(?m)^(VOLTA_DO_LEITOR_S: Final\\[float\\] = )[0-9.]+", r"\\g<1>{volta}", texto)
            assert trocas == 1
        nome = "hefesto_dualsense4unix.core.ritmo_do_fio"
        modulo = importlib.util.module_from_spec(importlib.util.spec_from_loader(nome, None))
        exec(compile(texto, str(arquivo), "exec"), modulo.__dict__)
        sys.modules[nome] = modulo
        from hefesto_dualsense4unix.core import backend_pydualsense as bk
        from hefesto_dualsense4unix.core import physical_report_reader as prr
        print(modulo.VOLTA_DO_LEITOR_S, bk.REPORT_THREAD_THROTTLE_SEC,
              bk.REPORT_THREAD_THROTTLE_MAX_SEC, prr.LIMITE_DO_LOTE_S, prr.PRAZO_DA_VIRADA_S)
    """)
    ambiente = {
        k: v for k, v in os.environ.items() if k != "HEFESTO_DUALSENSE4UNIX_REPORT_THROTTLE_SEC"
    }
    ambiente["PYTHONPATH"] = str(Path(hefesto_dualsense4unix.__file__).resolve().parents[1])
    saida = subprocess.run(
        [sys.executable, "-c", roteiro], env=ambiente, capture_output=True, text=True,
        timeout=60, check=False,
    )
    assert saida.returncode == 0, saida.stderr[-2000:]
    return [float(x) for x in saida.stdout.split()[-5:]]


def test_o_ritmo_do_fio_da_saida_e_do_lote_do_movimento_sai_de_uma_constante_so() -> None:
    import hefesto_dualsense4unix.core.backend_pydualsense as bk
    import hefesto_dualsense4unix.core.physical_report_reader as prr

    hoje = _ritmos_medidos(None)
    trocado = _ritmos_medidos("0.011")
    escala = trocado[0] / hoje[0]
    assert escala != 1.0
    for antes, depois in zip(hoje[1:], trocado[1:], strict=True):
        assert depois == pytest.approx(antes * escala)
    for modulo in (bk, prr):
        arvore = ast.parse(Path(str(modulo.__file__)).read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            alvo = None
            if isinstance(no, ast.Assign | ast.AnnAssign):
                alvos = no.targets if isinstance(no, ast.Assign) else [no.target]
                nomes = {a.id for a in alvos if isinstance(a, ast.Name)}
                alvo = nomes & _NOMES_DO_RITMO
            elif isinstance(no, ast.FunctionDef | ast.ClassDef) and no.name in _FUNCOES_DO_RITMO:
                alvo = {no.name}
            if not alvo:
                continue
            soltos = [
                c.value for c in ast.walk(no)
                if isinstance(c, ast.Constant) and isinstance(c.value, float) and c.value
            ]
            assert soltos == [], (modulo.__name__, alvo, soltos)


def test_o_lote_sai_depois_da_escrita_da_volta_e_nao_atrasa_luz_vibracao_nem_gatilho(
    controles: list[_Controle],
) -> None:
    from hefesto_dualsense4unix.core.physical_report_reader import fonte_do_lote

    controle = _Controle("/dev/mentira-ordem-da-volta", "cabo")
    controles.append(controle)
    handle = controle.handle
    eventos: list[tuple[int, str]] = []
    volta = [0]
    esvaziar = handle._esvaziar_a_fila

    def contar_a_volta() -> list[Any]:
        volta[0] += 1
        return esvaziar()

    def preparar() -> list[int]:
        return [0x02, volta[0] & 0xFF] + [0] * 46

    def escrever(_quadro: list[int], geracao: int | None = None) -> int:
        eventos.append((volta[0], "escrita"))
        return 48

    handle._esvaziar_a_fila = contar_a_volta
    handle.prepareReport = preparar
    handle.writeReport = escrever
    fonte = fonte_do_lote(controle.caminho)
    assert fonte is not None
    fonte.assinar(lambda _relatos, _comecou: eventos.append((volta[0], "lote")))
    assert _ate(lambda: sum(1 for _v, e in eventos if e == "lote") >= 6)
    voltas = sorted({v for v, _e in eventos})[1:-1]
    assert voltas
    for v in voltas:
        assert [e for w, e in eventos if w == v] == ["escrita", "lote"], (v, eventos)


pytest.importorskip("evdev")


UNIQ = "aabbcc000021"


FORMATO = "llHHi"


TAMANHO = struct.calcsize(FORMATO)


class _Evento:
    __slots__ = ("code", "sec", "type", "usec", "value")

    def __init__(self, sec: int, usec: int, tipo: int, code: int, value: int) -> None:
        self.sec, self.usec, self.type, self.code, self.value = sec, usec, tipo, code, value


class _NoDeMentira:
    def __init__(self, fd: int, escrita: int) -> None:
        self.fd = fd
        self.escrita = escrita
        self.no_kernel: dict[int, int] = {}

    def read(self) -> Iterator[_Evento]:
        dados = os.read(self.fd, TAMANHO * 64)
        for i in range(0, len(dados) - TAMANHO + 1, TAMANHO):
            yield _Evento(*struct.unpack_from(FORMATO, dados, i))

    def absinfo(self, code: int) -> SimpleNamespace:
        return SimpleNamespace(value=self.no_kernel.get(code, 0), resolution=0)

    def relatos(self, giros: list[int]) -> None:
        for n, giro in enumerate(giros):
            quadro = (
                (ecodes.EV_ABS, ecodes.ABS_RX, giro),
                (ecodes.EV_ABS, ecodes.ABS_RY, -giro),
                (ecodes.EV_SYN, ecodes.SYN_REPORT, 0),
            )
            os.write(self.escrita, b"".join(
                struct.pack(FORMATO, 100, n * 4000, tipo, codigo, valor)
                for tipo, codigo, valor in quadro
            ))
            self.no_kernel.update({ecodes.ABS_RX: giro, ecodes.ABS_RY: -giro})

    def pendente(self) -> bool:
        try:
            return bool(os.read(self.fd, TAMANHO))
        except BlockingIOError:
            return False


@pytest.fixture
def montagem() -> Iterator[tuple[SensorHub, MotionSensorReader, _NoDeMentira]]:
    leitura, escrita = os.pipe()
    os.set_blocking(leitura, False)
    leitor = MotionSensorReader(device_path=Path("/dev/input/mentira"), target_uniq=UNIQ)
    leitor._SELECT_TIMEOUT_S = 0.01
    leitor._wake_r, leitor._wake_w = leitor._novo_wake_pipe()
    no = _NoDeMentira(leitura, escrita)
    leitor._active_dev = no
    hub = SensorHub(
        auto_manutencao=False,
        descobrir_motion=dict,
        descobrir_touch=dict,
        descobrir_gamepad=dict,
    )
    hub._motion[UNIQ] = leitor
    yield hub, leitor, no
    leitor.stop()
    os.close(leitura)
    if no.escrita >= 0:
        os.close(no.escrita)


def _giro(valor: int) -> tuple[float, float]:
    return valor / DUALSENSE_GYRO_RES_PER_DEG_S, -valor / DUALSENSE_GYRO_RES_PER_DEG_S


def test_quem_so_serve_a_extensao_nao_le_o_relato_e_tira_a_foto_do_kernel(montagem) -> None:
    hub, leitor, no = montagem
    hub.pedir_o_movimento(UNIQ)
    hub.reconciliar()
    no.relatos([80, 160, 240])

    assert no.fd not in leitor._wait_ready(no), (
        "o fio do leitor acordou pelo relato, mas o único consumidor é a extensão, que lê no tique"
    )
    visto = hub.movimento_visto(UNIQ)
    assert visto is not None and visto[0][:2] == _giro(240)
    assert leitor._taxa_ultimo_kernel is None, "o tique processou relato a relato em vez da foto"
    assert no.pendente()


def test_quem_pede_ao_vivo_le_na_hora_e_descarta_o_relato_velho(montagem) -> None:
    hub, leitor, no = montagem
    hub.pedir_o_movimento(UNIQ)
    hub.reconciliar()
    no.relatos([80, 160])
    epoca = leitor._epoca

    giro = hub.velocidade_do_movimento(UNIQ)

    assert giro is not None and giro[:2] == _giro(160)
    assert not no.pendente()
    assert leitor._epoca == epoca + 1
    no.relatos([320])
    assert no.fd in leitor._wait_ready(no)
    hub.reconciliar()
    assert no.fd in leitor._wait_ready(no)


def _acordadas_do_fio(leitor: MotionSensorReader, no: _NoDeMentira, relatos: int) -> int:
    acordadas = 0
    for n in range(relatos):
        no.relatos([80 * (n % 50 + 1)])
        if no.fd in leitor._wait_ready(no):
            acordadas += 1
            for evento in no.read():
                leitor._handle_event(evento, ecodes)
        while no.pendente():
            pass
    return acordadas


@pytest.mark.parametrize("quem", ["a tela", "a tela e a extensão"])
def test_a_tela_sozinha_nao_acorda_o_fio_e_mostra_o_giro_andando(montagem, quem) -> None:
    hub, leitor, no = montagem
    hub.leitura(UNIQ)
    if quem != "a tela":
        hub.pedir_o_movimento(UNIQ)
    hub.reconciliar()

    assert _acordadas_do_fio(leitor, no, 100) == 0, (
        "o fio do leitor acorda a cada relato para uma tela que só pinta de vez em quando"
    )
    for giro in (160, 320, 80):
        no.relatos([giro])
        visto = hub.leitura(UNIQ)["gyro"]
        assert (visto["x"], visto["y"]) == tuple(round(v, 2) for v in _giro(giro))
    hub.reconciliar()
    assert _acordadas_do_fio(leitor, no, 10) == 0


PEDIDOS_AO_VIVO = {
    "a mira do jogo": lambda hub: hub.angulo_do_movimento(UNIQ),
    "a calibragem": lambda hub: hub.velocidade_do_movimento(UNIQ),
    "a aceleração": lambda hub: hub.aceleracao_do_movimento(UNIQ),
    "o servidor DSU": lambda hub: hub.amostra_do_dsu(UNIQ),
    "os Hz da Conexões": lambda hub: hub.hz_do_movimento(UNIQ),
}


@pytest.mark.parametrize("a_tela_chega", ["antes", "depois"])
@pytest.mark.parametrize("quem", list(PEDIDOS_AO_VIVO))
def test_com_a_tela_aberta_quem_precisa_de_cada_amostra_segue_ao_vivo(
    montagem, quem, a_tela_chega,
) -> None:
    hub, leitor, no = montagem
    if a_tela_chega == "antes":
        hub.leitura(UNIQ)
        hub.reconciliar()
    PEDIDOS_AO_VIVO[quem](hub)
    for _ in range(3):
        hub.leitura(UNIQ)
        hub.reconciliar()
        hub.leitura(UNIQ)
        assert _acordadas_do_fio(leitor, no, 50) == 50, f"{quem} perde amostra com a janela aberta"


def test_o_jogo_que_fecha_devolve_o_leitor_ao_ritmo_da_tela(montagem) -> None:
    hub, leitor, no = montagem
    agora = [100.0]
    hub._relogio = lambda: agora[0]
    hub.leitura(UNIQ)
    hub.angulo_do_movimento(UNIQ)
    hub.reconciliar()
    assert _acordadas_do_fio(leitor, no, 10) == 10

    agora[0] += hub._DEMANDA_TTL_S + 1.0
    hub.leitura(UNIQ)
    hub.reconciliar()
    assert _acordadas_do_fio(leitor, no, 10) == 0

    agora[0] += hub._DEMANDA_TTL_S + 1.0
    hub.reconciliar()
    assert UNIQ not in hub._motion, "a janela fechou e o leitor continuou aberto"


def test_o_controle_que_sai_no_tique_acorda_o_fio(montagem) -> None:
    hub, leitor, no = montagem
    hub.pedir_o_movimento(UNIQ)
    hub.reconciliar()
    os.close(no.escrita)
    no.escrita = -1

    assert no.fd in leitor._wait_ready(no)


def test_quem_chega_durante_a_reconciliacao_segue_ao_vivo(montagem, monkeypatch) -> None:
    hub, leitor, _no = montagem
    hub.pedir_o_movimento(UNIQ)
    hub.reconciliar()
    original = hub._reconciliar_grabs

    def chega_no_meio(desligados: set[str]) -> None:
        hub.velocidade_do_movimento(UNIQ)
        original(desligados)

    monkeypatch.setattr(hub, "_reconciliar_grabs", chega_no_meio)
    hub._demanda.clear()
    hub.reconciliar()

    assert leitor._no_tique is False


_P1_M12, _P2_M12 = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02"


_GRAVIDADE_M12 = (0.0, 0.0, 1.0)


_VIES_M12 = (0.6, -2.4, 1.1)


_ANTES = (0.1, 0.2, 0.3)


class _HubM12:
    def velocidade_do_movimento(self, u: str) -> tuple[float, float, float] | None:
        return _VIES_M12 if u in (_P1_M12, _P2_M12) else None

    def aceleracao_do_movimento(self, u: str) -> tuple[float, float, float] | None:
        return _GRAVIDADE_M12 if u in (_P1_M12, _P2_M12) else None


def _servidor_m12(casa: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon
    from hefesto_dualsense4unix.profiles.manager import ProfileManager
    from hefesto_dualsense4unix.testing import FakeController
    from hefesto_dualsense4unix.utils import session

    def _config_dir(ensure: bool = False) -> Path:
        if ensure:
            casa.mkdir(parents=True, exist_ok=True)
        return casa

    monkeypatch.setattr(session, "config_dir", _config_dir)
    monkeypatch.setattr(rot, "SEGUNDOS_DO_ZERO", 0.6)
    controle = FakeController(transport="bt")  # type: ignore[arg-type]
    daemon = Daemon(controller=controle)
    gerente = ProfileManager(controller=controle, store=daemon.store)
    servidor = IpcServer(controller=controle, store=daemon.store, profile_manager=gerente,
                         socket_path=tmp_path / "zero.sock", daemon=daemon)
    monkeypatch.setattr(servidor, "_garantir_sensor_hub", lambda: _HubM12())
    return servidor


def _medir(servidor: Any, uniq: str) -> dict[str, Any]:
    async def _a_medida() -> None:
        await servidor._handlers["motion.calibrate"]({"uniq": uniq})
        await asyncio.gather(*list(servidor._medidas_do_zero_em_voo))

    asyncio.run(_a_medida())
    entradas = [{"uniq": uniq}]
    servidor._merge_zero(entradas)
    zero: dict[str, Any] = entradas[0]["zero"]
    return zero


def _casa_sem_escrita(tmp_path: Path) -> Path:
    casa = tmp_path / "somente-leitura"
    casa.mkdir()
    casa.chmod(0o500)
    assert not os.access(casa, os.W_OK), "a máquina de teste roda como root: o diretório escreve"
    return casa


def test_disco_sem_escrita_deixa_o_estado_parado_e_nenhum_zero(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    casa = _casa_sem_escrita(tmp_path)
    try:
        servidor = _servidor_m12(casa, tmp_path, monkeypatch)
        zero = _medir(servidor, _P1_M12)
        assert zero == {"estado": "parado", "guardado": False}, zero
        assert rot.zero_de(servidor.store, _P1_M12) is None, (
            "o zero ficou na memória sem ter ido ao disco: some no próximo início")
        assert list(casa.iterdir()) == []
    finally:
        casa.chmod(0o700)


def test_disco_sem_escrita_devolve_o_zero_anterior_intacto(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    casa = _casa_sem_escrita(tmp_path)
    try:
        servidor = _servidor_m12(casa, tmp_path, monkeypatch)
        anterior = rot.ZeroDoControle(giro=_ANTES)
        rot.definir_o_zero(servidor.store, _P1_M12, anterior)
        zero = _medir(servidor, _P1_M12)
        assert zero["estado"] == "parado", zero
        assert rot.zero_de(servidor.store, _P1_M12) is anterior, "o zero anterior não voltou"
        assert zero["guardado"] is True, "o anterior continua valendo e a tela diz isso"
    finally:
        casa.chmod(0o700)


def test_o_zero_de_um_controle_nao_mexe_no_do_outro_quando_o_disco_falha(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    casa = _casa_sem_escrita(tmp_path)
    try:
        servidor = _servidor_m12(casa, tmp_path, monkeypatch)
        do_p2 = rot.ZeroDoControle(giro=_ANTES)
        rot.definir_o_zero(servidor.store, _P2_M12, do_p2)
        _medir(servidor, _P1_M12)
        assert rot.zero_de(servidor.store, _P2_M12) is do_p2
        assert rot.zero_de(servidor.store, _P1_M12) is None
    finally:
        casa.chmod(0o700)


def test_com_o_disco_bom_o_zero_vai_ao_arquivo_e_o_estado_e_pronto(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    casa = tmp_path / "config"
    servidor = _servidor_m12(casa, tmp_path, monkeypatch)
    zero = _medir(servidor, _P1_M12)
    assert zero == {"estado": "pronto", "guardado": True}, zero
    gravado = json.loads((casa / "zeros-dos-sensores.json").read_text("utf-8"))
    assert gravado["aabbcc000001"]["giro"] == pytest.approx(list(_VIES_M12))








def _inputs(**extra: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "lx": 128,
        "ly": 128,
        "rx": 128,
        "ry": 128,
        "l2_raw": 0,
        "r2_raw": 0,
        "buttons": [],
    }
    base.update(extra)
    return base


_GYRO = {"x": 143.2, "y": -412.0, "z": 22.8}


_TOUCH = {"touching": True, "x": 1440, "y": 270, "width": 1920, "height": 1080}


def test_gyro_do_inputs_le_os_tres_eixos() -> None:
    assert gyro_do_inputs(_inputs(gyro=_GYRO)) == (143.2, -412.0, 22.8)


@pytest.mark.parametrize(
    "inputs",
    [None, {}, _inputs(), _inputs(gyro={"x": 1.0}), _inputs(gyro="lixo")],
)
def test_gyro_ausente_ou_malformado_vira_none(inputs: Any) -> None:
    assert gyro_do_inputs(inputs) is None


def test_touchpad_do_inputs_normaliza_pelos_limites_do_payload() -> None:
    lido = touchpad_do_inputs(_inputs(touchpad=_TOUCH))

    assert lido is not None
    tocando, fx, fy = lido
    assert tocando is True
    assert fx == pytest.approx(0.75)
    assert fy == pytest.approx(0.25)


def test_touchpad_com_limites_proprios_nao_usa_1920x1080() -> None:
    bloco = {"touching": True, "x": 500, "y": 250, "width": 1000, "height": 500}

    lido = touchpad_do_inputs(_inputs(touchpad=bloco))

    assert lido is not None
    _tocando, fx, fy = lido
    assert (fx, fy) == pytest.approx((0.5, 0.5))


@pytest.mark.parametrize("inputs", [None, _inputs(), _inputs(touchpad={"x": 1})])
def test_touchpad_ausente_ou_malformado_vira_none(inputs: Any) -> None:
    assert touchpad_do_inputs(inputs) is None


def test_texto_do_eixo_tem_largura_fixa() -> None:
    larguras = {len(texto_eixo(v)) for v in (0.0, -9.9, 143.2, -412.0, 1999.9)}

    assert larguras == {7}


def test_posicao_normalizada_grampeia_fora_de_faixa() -> None:
    assert posicao_normalizada(9999, -50, 1920, 1080) == (1.0, 0.0)
    assert posicao_normalizada(10, 10, 0, 0) == (0.0, 0.0)


@pytest.mark.parametrize(
    ("n", "esperado"), [(0, "Sem toque"), (1, "1 toque"), (2, "2 toques")]
)
def test_texto_toques(n: int, esperado: str) -> None:
    assert texto_toques(n) == esperado


@pytest.mark.parametrize(
    "entrada",
    [
        {"speaker": {"volume": 180, "muted": False}},
        {"inputs": _inputs(speaker={"volume": 180, "muted": False})},
    ],
)
def test_speaker_lido_do_entry_ou_do_inputs(entrada: dict[str, Any]) -> None:
    assert speaker_do_entry(entrada) == (180, False)


@pytest.mark.parametrize(
    "entrada",
    [
        None,
        {},
        {"speaker": "lixo"},
        {"speaker": {}},
        {"speaker": {"volume": "alto"}},
        {"speaker": {"volume": True}},
    ],
)
def test_speaker_ausente_ou_malformado_vira_none(entrada: Any) -> None:
    assert speaker_do_entry(entrada) is None


def test_speaker_sem_mute_no_payload_nao_chuta() -> None:
    assert speaker_do_entry({"speaker": {"volume": 255}}) == (255, None)


def test_texto_volume_sem_mute_lido_mostra_so_a_porcentagem() -> None:
    assert texto_volume(255, None) == "100 %"
    assert texto_volume(0, None) == "0 %"


UNIQ_DO_DESTINO = "aabbcc000001"


class _FakeComCamadaDoJogo(FakeController):
    def uniqs_do_destino(self) -> list[str]:
        return [UNIQ_DO_DESTINO]

    def set_game_trigger_for(self, uniq: str, side: str, bloco: bytes) -> bool:
        self.commands.append(
            FakeControllerCommand("set_game_trigger_for", (uniq, side, bytes(bloco)))
        )
        return True

    def soltar_o_gatilho_do_jogo_for(self, uniq: str, side: str, bloco: bytes) -> bool:
        self.commands.append(
            FakeControllerCommand("soltar_o_gatilho_do_jogo_for", (uniq, side, bytes(bloco)))
        )
        return True


def _gatilhos(fc: FakeController) -> list[tuple[str, bytes]]:
    return [
        (c.payload[1], c.payload[2])
        for c in fc.commands
        if c.kind == "set_game_trigger_for"
    ]


def test_rate_limiter_aceita_ate_o_limite():
    rl = RateLimiter(rate_global=100, rate_per_ip=10)
    for _ in range(10):
        assert rl.allow("1.2.3.4", now=0.0) is True
    assert rl.allow("1.2.3.4", now=0.0) is False


def test_rate_limiter_por_ip_isolado():
    rl = RateLimiter(rate_global=100, rate_per_ip=3)
    for _ in range(3):
        assert rl.allow("a", now=0.0) is True
    for _ in range(3):
        assert rl.allow("b", now=0.0) is True
    assert rl.allow("a", now=0.0) is False
    assert rl.allow("b", now=0.0) is False


def test_rate_limiter_global_protege():
    rl = RateLimiter(rate_global=5, rate_per_ip=100)
    for i in range(5):
        assert rl.allow(f"ip{i}", now=0.0) is True
    assert rl.allow("ip5", now=0.0) is False


def test_rate_limiter_sweep_remove_ips_inativos():
    rl = RateLimiter(rate_global=100, rate_per_ip=3)
    rl.allow("volatile", now=0.0)
    assert "volatile" in rl.per_ip
    rl._sweep(now=2.0)
    assert "volatile" not in rl.per_ip


def test_rate_limiter_janela_desliza():
    rl = RateLimiter(rate_global=100, rate_per_ip=5)
    for _ in range(5):
        rl.allow("x", now=0.0)
    assert rl.allow("x", now=0.5) is False
    assert rl.allow("x", now=1.1) is True


def _mk_handler() -> tuple[UdpHandler, FakeController, StateStore]:
    fc = _FakeComCamadaDoJogo(transport="usb")
    fc.connect()
    store = StateStore()
    handler = UdpHandler(controller=fc, store=store)
    return handler, fc, store


def _datagram(payload: dict) -> bytes:
    return json.dumps(payload).encode("utf-8")


def test_trigger_update_aplica_trigger():
    handler, fc, _ = _mk_handler()
    payload = {
        "version": 1,
        "instructions": [
            {"type": "TriggerUpdate", "parameters": ["right", "Rigid", 5, 200]}
        ],
    }
    handler.handle_datagram(_datagram(payload), ("127.0.0.1", 12345))
    triggers = _gatilhos(fc)
    assert len(triggers) == 1
    assert triggers[0][0] == "right"
    assert [c for c in fc.commands if c.kind == "set_trigger"] == []


def test_rgb_update_aplica_led():
    handler, fc, _ = _mk_handler()
    payload = {
        "version": 1,
        "instructions": [{"type": "RGBUpdate", "parameters": [0, 255, 128, 0]}],
    }
    handler.handle_datagram(_datagram(payload), ("127.0.0.1", 12345))
    leds = [c for c in fc.commands if c.kind == "set_led"]
    assert leds[-1].payload == (255, 128, 0)


def test_reset_solta_so_o_que_o_udp_pintou_sem_mandar_off():
    handler, fc, _ = _mk_handler()
    pintar = {
        "version": 1,
        "instructions": [
            {"type": "TriggerUpdate", "parameters": ["right", "Rigid", 5, 200]}
        ],
    }
    handler.handle_datagram(_datagram(pintar), ("127.0.0.1", 12345))
    payload = {
        "version": 1,
        "instructions": [{"type": "ResetToUserSettings", "parameters": []}],
    }
    handler.handle_datagram(_datagram(payload), ("127.0.0.1", 12345))
    soltos = [c.payload for c in fc.commands if c.kind == "soltar_o_gatilho_do_jogo_for"]
    assert soltos == [(UNIQ_DO_DESTINO, "right", _gatilhos(fc)[0][1])]
    assert [c for c in fc.commands if c.kind == "set_trigger"] == []


def test_versao_invalida_dropa_com_contador():
    handler, fc, store = _mk_handler()
    payload = {"version": 2, "instructions": []}
    handler.handle_datagram(_datagram(payload), ("127.0.0.1", 12345))
    assert store.counter("udp.unsupported_version") == 1
    assert _gatilhos(fc) == []


def test_parse_error_incrementa_contador():
    handler, _, store = _mk_handler()
    handler.handle_datagram(b"not json", ("127.0.0.1", 12345))
    assert store.counter("udp.parse_error") == 1


def test_oversize_dropa():
    handler, _, store = _mk_handler()
    big = b"x" * 5000
    handler.handle_datagram(big, ("127.0.0.1", 12345))
    assert store.counter("udp.oversize") == 1


def test_instrucao_desconhecida_incrementa_contador():
    handler, _, store = _mk_handler()
    payload = {
        "version": 1,
        "instructions": [{"type": "FutureFancy", "parameters": []}],
    }
    handler.handle_datagram(_datagram(payload), ("127.0.0.1", 12345))
    assert store.counter("udp.unknown_instruction") == 1


def test_instrucao_erro_captura_e_bump():
    handler, fc, store = _mk_handler()
    payload = {
        "version": 1,
        "instructions": [
            {"type": "TriggerUpdate", "parameters": ["right", "ModeInexistente"]}
        ],
    }
    handler.handle_datagram(_datagram(payload), ("127.0.0.1", 12345))
    assert store.counter("udp.error.TriggerUpdate") == 1
    assert _gatilhos(fc) == []


def test_rate_limit_drop_conta_em_store():
    fc = FakeController(transport="usb")
    fc.connect()
    store = StateStore()
    rl = RateLimiter(rate_global=2, rate_per_ip=2)
    handler = UdpHandler(controller=fc, store=store, rate_limiter=rl)
    payload = _datagram({"version": 1, "instructions": []})
    for _ in range(5):
        handler.handle_datagram(payload, ("127.0.0.1", 1))
    assert store.counter("udp.rate_limited") == 3


def test_player_led_propaga_bitmask_ao_controller():
    handler, fc, store = _mk_handler()
    payload = {
        "version": 1,
        "instructions": [{"type": "PlayerLED", "parameters": [0, 21]}],
    }
    handler.handle_datagram(_datagram(payload), ("127.0.0.1", 12345))
    pl_cmds = [c for c in fc.commands if c.kind == "set_player_leds"]
    assert len(pl_cmds) == 1, "set_player_leds deve ser chamado exatamente 1x"
    assert pl_cmds[0].payload == (True, False, True, False, True)
    assert fc.last_player_leds == (True, False, True, False, True)
    assert store.counter("udp.applied.PlayerLED") == 1
    assert store.counter("udp.player_led") == 1


def test_mic_led_propaga_estado_ao_controller():
    handler, fc, store = _mk_handler()
    payload = {
        "version": 1,
        "instructions": [{"type": "MicLED", "parameters": [1]}],
    }
    handler.handle_datagram(_datagram(payload), ("127.0.0.1", 12345))
    mic_cmds = [c for c in fc.commands if c.kind == "set_mic_led"]
    assert len(mic_cmds) == 1, "set_mic_led deve ser chamado exatamente 1x"
    assert mic_cmds[0].payload is True
    assert fc.mic_led_history == [True]
    assert store.counter("udp.applied.MicLED") == 1
    assert store.counter("udp.mic_led.1") == 1


def test_rgb_update_clampa_valores_fora_de_range():
    handler, fc, _ = _mk_handler()
    payload = {
        "version": 1,
        "instructions": [{"type": "RGBUpdate", "parameters": [0, -10, 300, 128]}],
    }
    handler.handle_datagram(_datagram(payload), ("127.0.0.1", 12345))
    leds = [c for c in fc.commands if c.kind == "set_led"]
    assert len(leds) == 1
    assert leds[-1].payload == (0, 255, 128)


def test_trigger_threshold_grava_limiar_no_store():
    handler, _, store = _mk_handler()
    payload = {
        "version": 1,
        "instructions": [{"type": "TriggerThreshold", "parameters": ["right", 128]}],
    }
    handler.handle_datagram(_datagram(payload), ("127.0.0.1", 12345))
    assert store.udp_trigger_threshold_de(UNIQ_DO_DESTINO) == (0, 128)
    assert store.counter("udp.applied.TriggerThreshold") == 1


def test_trigger_threshold_aceita_layout_numerado():
    handler, _, store = _mk_handler()
    payload = {
        "version": 1,
        "instructions": [{"type": "TriggerThreshold", "parameters": [0, 1, 200]}],
    }
    handler.handle_datagram(_datagram(payload), ("127.0.0.1", 12345))
    assert store.udp_trigger_threshold_de(UNIQ_DO_DESTINO) == (200, 0)
    assert store.counter("udp.error.TriggerThreshold") == 0


def test_trigger_threshold_clampa_e_rejeita_lado_invalido():
    handler, _, store = _mk_handler()
    payload = {
        "version": 1,
        "instructions": [
            {"type": "TriggerThreshold", "parameters": ["left", 999]},
            {"type": "TriggerThreshold", "parameters": ["meio", 10]},
        ],
    }
    handler.handle_datagram(_datagram(payload), ("127.0.0.1", 12345))
    assert store.udp_trigger_threshold_de(UNIQ_DO_DESTINO) == (255, 0)
    assert store.counter("udp.error.TriggerThreshold") == 1


def test_reset_to_user_settings_zera_a_deadzone():
    handler, _, store = _mk_handler()
    payload = {
        "version": 1,
        "instructions": [
            {"type": "TriggerThreshold", "parameters": ["left", 90]},
            {"type": "TriggerThreshold", "parameters": ["right", 90]},
            {"type": "ResetToUserSettings", "parameters": []},
        ],
    }
    handler.handle_datagram(_datagram(payload), ("127.0.0.1", 12345))
    assert store.udp_trigger_threshold_de(UNIQ_DO_DESTINO) == (0, 0)


def test_envelope_numerado_sem_version_e_type_inteiro():
    handler, fc, store = _mk_handler()
    pkt = {
        "instructions": [
            {"type": 1, "parameters": [0, 2, 15, 0, 9, 6, 7, 10]},
            {"type": 2, "parameters": [0, 255, 80, 0]},
            {"type": 3, "parameters": [0, True, False, True, False, True]},
            {"type": 4, "parameters": [0, 1, 128]},
            {"type": 5, "parameters": [0, 0]},
        ]
    }
    handler.handle_datagram(_datagram(pkt), ("127.0.0.1", 12345))

    assert store.counter("udp.unsupported_version") == 0
    assert store.counter("udp.envelope_numerado") == 1
    for nome in ("TriggerUpdate", "RGBUpdate", "PlayerLED", "TriggerThreshold", "MicLED"):
        assert store.counter(f"udp.applied.{nome}") == 1, nome
        assert store.counter(f"udp.error.{nome}") == 0, nome

    gatilhos = _gatilhos(fc)
    assert gatilhos[-1][0] == "right"
    assert [c for c in fc.commands if c.kind == "set_led"][-1].payload == (255, 80, 0)
    assert fc.last_player_leds == (True, False, True, False, True)
    assert fc.mic_led_history == [True]
    assert store.udp_trigger_threshold_de(UNIQ_DO_DESTINO) == (128, 0)


def test_trigger_update_numerado_traduz_modos_com_assinatura_identica():
    from hefesto_dualsense4unix.core.trigger_effects import (
        bloco_do_efeito,
        galloping,
        resistance,
    )

    handler, fc, store = _mk_handler()
    pkt = {
        "instructions": [
            {"type": 1, "parameters": [0, 1, 13, 5, 6]},
            {"type": 1, "parameters": [0, 2, 15, 0, 9, 6, 7, 10]},
        ]
    }
    handler.handle_datagram(_datagram(pkt), ("127.0.0.1", 12345))
    gatilhos = _gatilhos(fc)
    assert gatilhos[0] == ("left", bloco_do_efeito(resistance(5, 6)))
    assert gatilhos[1] == ("right", bloco_do_efeito(galloping(0, 9, 6, 7, 10)))
    assert store.counter("udp.error.TriggerUpdate") == 0


def test_trigger_update_numerado_custom_value_vira_custom_do_hefesto():
    handler, fc, _ = _mk_handler()
    pkt = {"instructions": [{"type": 1, "parameters": [0, 1, 12, 3, 10, 200]}]}
    handler.handle_datagram(_datagram(pkt), ("127.0.0.1", 12345))
    bloco = _gatilhos(fc)[-1][1]
    assert bloco == bytes([0x05, 10, 200, 0, 0, 0, 0, 0, 0, 0, 0])


def test_trigger_update_numerado_modo_pronto_se_aproxima_em_vez_de_falhar():
    from hefesto_dualsense4unix.core.trigger_effects import bloco_do_efeito, resistance

    handler, fc, store = _mk_handler()
    pkt = {"instructions": [{"type": 1, "parameters": [0, 1, 4]}]}
    handler.handle_datagram(_datagram(pkt), ("127.0.0.1", 12345))
    assert store.counter("udp.error.TriggerUpdate") == 0
    assert store.counter("udp.trigger.aproximado") == 1
    assert _gatilhos(fc) == [("left", bloco_do_efeito(resistance(0, 5)))]


def test_ordinal_ambiguo_entre_mods_nao_age_errado():
    handler, fc, store = _mk_handler()
    pkt = {"instructions": [{"type": 6, "parameters": [0, 1, 128]}]}
    handler.handle_datagram(_datagram(pkt), ("127.0.0.1", 12345))
    assert store.counter("udp.unknown_instruction") == 1
    assert store.udp_trigger_threshold_de(UNIQ_DO_DESTINO) == (0, 0)
    assert [c for c in fc.commands if c.kind != "connect"] == []


def test_mic_led_pulse_degrada_com_contador_proprio():
    handler, fc, store = _mk_handler()
    pkt = {"instructions": [{"type": 5, "parameters": [0, 1]}]}
    handler.handle_datagram(_datagram(pkt), ("127.0.0.1", 12345))
    assert store.counter("udp.mic_led.pulse_degradado") == 1
    assert fc.mic_led_history == [True]


def test_indice_sem_jogador_e_descartado_e_contado():
    handler, fc, store = _mk_handler()
    pkt = {"instructions": [{"type": 2, "parameters": [1, 10, 20, 30]}]}
    handler.handle_datagram(_datagram(pkt), ("127.0.0.1", 12345))
    assert store.counter("udp.indice_sem_jogador") == 1
    assert store.counter("udp.applied.RGBUpdate") == 0
    assert store.counter("udp.error.RGBUpdate") == 0
    assert [c for c in fc.commands if c.kind == "set_led"] == []


def test_dialeto_do_hefesto_intacto_com_version_e_type_string():
    handler, fc, store = _mk_handler()
    payload = {
        "version": 1,
        "instructions": [
            {"type": "TriggerUpdate", "parameters": ["right", "Rigid", 5, 200]},
            {"type": "PlayerLED", "parameters": [0, 21]},
            {"type": "MicLED", "parameters": [1]},
        ],
    }
    handler.handle_datagram(_datagram(payload), ("127.0.0.1", 12345))
    assert store.counter("udp.envelope_numerado") == 0
    assert fc.last_player_leds == (True, False, True, False, True)
    assert fc.mic_led_history == [True]
    assert _gatilhos(fc)[-1][0] == "right"


def test_version_presente_e_diferente_de_1_continua_dropando():
    handler, fc, store = _mk_handler()
    payload = {"version": 2, "instructions": [{"type": 2, "parameters": [0, 1, 2, 3]}]}
    handler.handle_datagram(_datagram(payload), ("127.0.0.1", 12345))
    assert store.counter("udp.unsupported_version") == 1
    assert [c for c in fc.commands if c.kind != "connect"] == []


def test_parse_side_cobre_os_dois_dialetos():
    assert parse_side("Left") == "left"
    assert parse_side("right") == "right"
    assert parse_side(1) == "left"
    assert parse_side(2) == "right"
    assert parse_side("2") == "right"
    assert parse_side(0) is None
    assert parse_side(True) is None
    assert parse_side("meio") is None
    assert parse_side(None) is None


def test_deadzone_corta_o_gatilho_no_gamepad_virtual():
    from types import SimpleNamespace

    from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp

    class _Pad:
        def __init__(self) -> None:
            self.analog: dict[str, int] = {}

        def forward_analog(self, **kw: int) -> None:
            self.analog = kw

        def forward_buttons(self, pressed: frozenset) -> None:
            return

    handler, _, store = _mk_handler()
    pad = _Pad()
    daemon = SimpleNamespace(
        store=store,
        controller=SimpleNamespace(primary_uniq=UNIQ_DO_DESTINO),
        _gamepad_device=pad,
        _launch_reconcile_next_at=float("inf"),
    )
    estado = SimpleNamespace(
        raw_lx=128, raw_ly=128, raw_rx=128, raw_ry=128, l2_raw=100, r2_raw=100
    )

    gp.dispatch_gamepad(daemon, estado, frozenset())
    assert (pad.analog["l2"], pad.analog["r2"]) == (100, 100)

    handler.handle_datagram(
        _datagram(
            {
                "version": 1,
                "instructions": [
                    {"type": "TriggerThreshold", "parameters": ["left", 150]}
                ],
            }
        ),
        ("127.0.0.1", 12345),
    )
    gp.dispatch_gamepad(daemon, estado, frozenset())
    assert (pad.analog["l2"], pad.analog["r2"]) == (0, 100)

    estado.l2_raw = 150
    gp.dispatch_gamepad(daemon, estado, frozenset())
    assert pad.analog["l2"] == 150


def test_connection_made_nao_levanta_assertion_com_mock_transport():
    handler, _, _ = _mk_handler()
    proto = UdpProtocol(handler)

    class _FakeTransport(asyncio.BaseTransport):
        pass

    fake = _FakeTransport()
    proto.connection_made(fake)
    assert proto.transport is fake


@pytest.mark.asyncio
async def test_udp_server_recebe_datagrama_real(tmp_path):
    fc = _FakeComCamadaDoJogo(transport="usb")
    fc.connect()
    store = StateStore()
    UdpServer(controller=fc, store=store, host="127.0.0.1", port=0)
    loop = asyncio.get_running_loop()

    from hefesto_dualsense4unix.daemon.udp_server import UdpProtocol
    from hefesto_dualsense4unix.daemon.udp_server import UdpHandler as UdpHandlerCls

    handler = UdpHandlerCls(controller=fc, store=store, rate_limiter=RateLimiter())
    transport, _ = await loop.create_datagram_endpoint(
        lambda: UdpProtocol(handler),
        local_addr=("127.0.0.1", 0),
    )
    try:
        addr = transport.get_extra_info("sockname")
        port = addr[1]

        send_transport, _ = await loop.create_datagram_endpoint(
            asyncio.DatagramProtocol, remote_addr=("127.0.0.1", port)
        )
        payload = {
            "version": 1,
            "instructions": [
                {"type": "TriggerUpdate", "parameters": ["left", "Rigid", 3, 150]}
            ],
        }
        send_transport.sendto(json.dumps(payload).encode("utf-8"))
        await asyncio.sleep(0.05)
        send_transport.close()

        assert len(_gatilhos(fc)) >= 1
    finally:
        transport.close()


def test_trigger_update_sem_camada_do_jogo_nao_vira_gesto():
    fc = FakeController(transport="usb")
    fc.connect()
    store = StateStore()
    handler = UdpHandler(controller=fc, store=store)
    payload = {
        "version": 1,
        "instructions": [
            {"type": "TriggerUpdate", "parameters": ["right", "Rigid", 5, 200]}
        ],
    }
    handler.handle_datagram(_datagram(payload), ("127.0.0.1", 12345))
    assert store.counter("udp.error.TriggerUpdate") == 1
    assert [c for c in fc.commands if c.kind == "set_trigger"] == []
