from __future__ import annotations

import asyncio
import json
import pathlib
import subprocess
import sys
from types import SimpleNamespace
from typing import Any
import pytest
from hefesto_dualsense4unix.core.sysfs_leds import norm_mac
from hefesto_dualsense4unix.daemon.subsystems import bt_mic
from hefesto_dualsense4unix.daemon.subsystems import hotkey
from hefesto_dualsense4unix.daemon.subsystems import recado_do_microfone
from hefesto_dualsense4unix.integrations import audio_control
from hefesto_dualsense4unix.integrations import dualsense_bt_audio as bt
from hefesto_dualsense4unix.integrations import eleicao_de_microfone as ele
import contextlib
import types
from pathlib import Path
from hefesto_dualsense4unix.daemon.subsystems import luz_do_mic as luz
from hefesto_dualsense4unix.integrations import canal_do_microfone as canal
from hefesto_dualsense4unix.integrations import eleicao_de_microfone as elm
from hefesto_dualsense4unix.integrations import quem_ouve_o_microfone as qom
from hefesto_dualsense4unix.integrations.fontes_de_captura import CasamentoUSB
from hefesto_dualsense4unix.integrations.fontes_de_captura import fontes_dualsense
from tests.unit import pactl_json_de_mentira as pj
from tests.unit.apoio_a_luz_do_mic_diz_quem_te_escuta import _Controle
from tests.unit.apoio_a_luz_do_mic_diz_quem_te_escuta import _Daemon
from tests.unit.apoio_a_luz_do_mic_diz_quem_te_escuta import _MedidorFalso
import functools
import os
import tempfile
from collections.abc import Awaitable
from collections.abc import Callable
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.core.events import EventTopic
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.integrations import tela_do_jogo as tj
from hefesto_dualsense4unix.integrations import transiente_do_jogo as tr
from hefesto_dualsense4unix.mods import porta as modulo_porta
from hefesto_dualsense4unix.mods.porta import CODE_INVALID_PARAMS
from hefesto_dualsense4unix.mods.porta import CODE_SEM_PERMISSAO
from hefesto_dualsense4unix.mods.porta import Porta
from tests.unit.test_extensoes import _Cliente
from tests.unit.apelidos_de_mentira import ApelidosQueLembram
import socket
import threading
import time
from hefesto_dualsense4unix.core.ds_output_report import BT_CRC_SEED
from hefesto_dualsense4unix.core.ds_output_report import BT_INPUT_CRC_SEED
from hefesto_dualsense4unix.core.ds_output_report import bt_crc32
from hefesto_dualsense4unix.integrations import microfone_filtrado
from unittest.mock import MagicMock
from unittest.mock import patch
from pydantic import ValidationError
from hefesto_dualsense4unix.app.draft_config import DraftConfig
from hefesto_dualsense4unix.profiles.schema import MatchAny
from hefesto_dualsense4unix.profiles.schema import Profile
from hefesto_dualsense4unix.profiles.schema import ProfileMicConfig
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import NoDualSenseBT
from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.core.backend_pydualsense import byte_do_volume_do_microfone
import itertools
import struct
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import campo_do_controle
from hefesto_dualsense4unix.integrations.nivel_do_microfone import APLICACAO_ID
from hefesto_dualsense4unix.integrations.nivel_do_microfone import CHAVE_DO_PAPEL
from hefesto_dualsense4unix.integrations.nivel_do_microfone import CHAVE_DO_PICO
from hefesto_dualsense4unix.integrations.nivel_do_microfone import ENTRA_S
from hefesto_dualsense4unix.integrations.nivel_do_microfone import LIMIAR_ENTRA
from hefesto_dualsense4unix.integrations.nivel_do_microfone import LIMIAR_SAI
from hefesto_dualsense4unix.integrations.nivel_do_microfone import MUDEZ_S
from hefesto_dualsense4unix.integrations.nivel_do_microfone import NOME_DO_MEDIDOR
from hefesto_dualsense4unix.integrations.nivel_do_microfone import PAPEL_DO_MEDIDOR
from hefesto_dualsense4unix.integrations.nivel_do_microfone import SEGURA_S
from hefesto_dualsense4unix.integrations.nivel_do_microfone import TAXA_HZ
from hefesto_dualsense4unix.integrations.nivel_do_microfone import VALOR_DO_PICO
from hefesto_dualsense4unix.integrations.nivel_do_microfone import Histerese
from hefesto_dualsense4unix.integrations.nivel_do_microfone import NivelDoMicrofone
from hefesto_dualsense4unix.integrations.nivel_do_microfone import argv_do_medidor
from hefesto_dualsense4unix.integrations.nivel_do_microfone import propriedades_do_medidor
from hefesto_dualsense4unix.integrations.quem_ouve_o_microfone import StreamDeCaptura
from hefesto_dualsense4unix.integrations.quem_ouve_o_microfone import e_stream_do_hefesto
from hefesto_dualsense4unix.integrations.fontes_de_captura import e_de_outro_controle
from hefesto_dualsense4unix.integrations.fontes_de_captura import escolher_fonte
from hefesto_dualsense4unix.integrations.fontes_de_captura import identidade_no_nome
import fcntl
import io
from typing import ClassVar
from hefesto_dualsense4unix.integrations import dualsense_bt_audio as canal_bt
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import PRIORIDADE_SESSAO_DA_PONTE
from hefesto_dualsense4unix.integrations.fontes_de_captura import PREFIXO_SOURCE_PONTE_BT
from hefesto_dualsense4unix.integrations.fontes_de_captura import sufixo_da_ponte_bt
from hefesto_dualsense4unix.integrations.fontes_de_captura import sufixo_do_canal_do_mic
from hefesto_dualsense4unix.integrations.quem_ouve_o_microfone import PREFIXO_PROPRIEDADE_HEFESTO
from hefesto_dualsense4unix.integrations.quem_ouve_o_microfone import ouvintes_por_fonte
from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.daemon import lifecycle
from hefesto_dualsense4unix.daemon.subsystems import mic_da_mesa
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import STATUS_MIC_MUDO
from tests.unit.apoio_o_botao_do_mic_so_obedece_a_mao import _backend
from tests.unit.apoio_o_botao_do_mic_so_obedece_a_mao import _Handle
from tests.unit.apoio_o_botao_do_mic_so_obedece_a_mao import _report
from hefesto_dualsense4unix.integrations import ganho_do_microfone as gm
import signal
from dataclasses import dataclass
from hefesto_dualsense4unix.cli import cmd_mic
import shutil
from collections.abc import Iterator
from hefesto_dualsense4unix.integrations import canal_do_microfone
from hefesto_dualsense4unix.integrations import dualsense_bt_audio
from hefesto_dualsense4unix.integrations import eleicao_de_microfone
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import SourceVirtualPipeWire
import inspect
from hefesto_dualsense4unix.integrations import dualsense_bt_audio as dba
from hefesto_dualsense4unix.integrations import fontes_de_captura
from hefesto_dualsense4unix.integrations import laco_de_audio
from hefesto_dualsense4unix.integrations import monitor_do_microfone
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import marca_do_aparelho
from hefesto_dualsense4unix.app.actions.emulation_actions import EmulationActionsMixin as Mixin
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems.bt_mic import BtMicSubsystem
from hefesto_dualsense4unix.daemon.subsystems.bt_mic import RegistroDePedidosDeCanal
from hefesto_dualsense4unix.testing import FakeController
from collections.abc import AsyncIterator
import structlog
from hefesto_dualsense4unix.cli.ipc_client import IpcClient
from hefesto_dualsense4unix.core.backend_pydualsense import _PinnedPyDualSense
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager
from hefesto_dualsense4unix.integrations import uhid_gamepad
from hefesto_dualsense4unix.integrations.uhid_gamepad import UhidDualSense
from hefesto_dualsense4unix.profiles import loader as loader_module
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.utils import maquina
from tests.unit.apoio_o_botao_do_mic_grava_no_perfil import ESPERA_DAS_GUARDAS_S
from tests.unit.apoio_o_botao_do_mic_grava_no_perfil import FREESTYLE
from tests.unit.apoio_o_botao_do_mic_grava_no_perfil import _Daemon as _DaemonM19
from tests.unit.apoio_o_botao_do_mic_grava_no_perfil import _drenar
from tests.unit.apoio_o_botao_do_mic_grava_no_perfil import _Eleitor
from tests.unit.apoio_o_botao_do_mic_grava_no_perfil import _Kernel
from tests.unit.apoio_o_botao_do_mic_grava_no_perfil import _reconectar
from tests.unit.apoio_o_botao_do_mic_grava_no_perfil import casa  # noqa: F401
from tests.unit.apoio_o_botao_e_a_luz_do_microfone_no_jogo import _blueprint
from tests.unit.apoio_o_botao_e_a_luz_do_microfone_no_jogo import _evento_de_output
from tests.unit.apoio_o_botao_e_a_luz_do_microfone_no_jogo import _UhidPorFd
from tests.unit.apoio_o_botao_e_a_luz_do_microfone_no_jogo import uhid  # noqa: F401
from structlog.testing import capture_logs
from hefesto_dualsense4unix.core.formas_do_endereco import mascarar
from hefesto_dualsense4unix.profiles.manager import PEDIDOS_DO_VOLUME_DO_MIC
from hefesto_dualsense4unix.utils.logging_config import EVENTOS_DE_ESTADO_NORMAL
from hefesto_dualsense4unix.utils.logging_config import desce_o_estado_normal
from hefesto_dualsense4unix.utils.logging_config import AgregadoDoDiario
from hefesto_dualsense4unix.core.evdev_reader import EixoAbsoluto
from hefesto_dualsense4unix.core.evdev_reader import EvdevReader


P1 = "aa:bb:cc:00:00:a1"


P2 = "aa:bb:cc:00:00:b7"


P3 = "aa:bb:cc:00:00:c3"


P4 = "aa:bb:cc:00:00:d9"


MESA_DO_USUARIO: tuple[tuple[str, str], ...] = (
    (P1, "bluetooth"),
    (P2, "usb"),
    (P3, "usb"),
    (P4, "bluetooth"),
)


PLACA = "alsa_input.pci-0000_00_1f.3.analog-stereo"


TERCEIRO = "alsa_input.um_terceiro_que_o_wireplumber_escolheu"


def _n(uniq: str) -> str:
    return norm_mac(uniq) or uniq


def _canal(uniq: str) -> str:
    return f"hefesto_mic_{_n(uniq)[-6:]}"


@pytest.fixture
def _ninguem_roda_processo(monkeypatch: pytest.MonkeyPatch) -> Any:
    def _recusa(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError(f"um teste desta régua tentou rodar processo: {args!r}")

    monkeypatch.setattr(subprocess, "run", _recusa)
    monkeypatch.setattr(subprocess, "Popen", _recusa)
    hotkey._CANAL_POR_UNIQ.clear()
    yield
    hotkey._CANAL_POR_UNIQ.clear()


class _PipeWire:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.publicados: dict[str, str] = {_n(u): _canal(u) for u, _ in MESA_DO_USUARIO}
        self.ativo: str | None = PLACA
        self.escritas: list[str] = []
        self.reeleger_para: str | None = None
        self.responde = True
        monkeypatch.setattr(ele, "_rodar", self._rodar)
        monkeypatch.setattr(ele, "fonte_se_sustenta", lambda *_a: True)
        monkeypatch.setattr(ele, "outra_captura_elegivel", self._outra_captura)
        monkeypatch.setattr(ele, "casamento_usb_agora", lambda _uniqs: None)
        monkeypatch.setattr(ele, "SETTLE_PASSOS", 2)
        monkeypatch.setattr(ele, "SETTLE_PASSO_S", 0.0)
        monkeypatch.setattr(ele, "ESPERA_DO_CANAL_PASSOS", 1)
        monkeypatch.setattr(ele, "ESPERA_DO_CANAL_PASSO_S", 0.0)
        monkeypatch.setattr(audio_control, "fonte_de_captura_do_uniq", self._fonte_do_uniq)
        monkeypatch.setattr(audio_control, "volume_da_captura", lambda **_k: 100)
        monkeypatch.setattr(hotkey, "_fonte_esta_muda", lambda _fonte: False)

    def _outra_captura(self, _espera: Any = None) -> str | None:
        for nome in [PLACA, *self.publicados.values()]:
            baixa = nome.lower()
            if (
                baixa.startswith("hefesto_mic_")
                or "dualsense" in baixa
                or baixa.endswith(".monitor")
            ):
                continue
            return nome
        return None

    def _listagem(self) -> str:
        nomes = [PLACA, *self.publicados.values()]
        return "\n".join(
            f"{i}\t{nome}\tmodule-pipe-source.c\ts16le 1ch 48000Hz\tSUSPENDED"
            for i, nome in enumerate(nomes, start=40)
        )

    def _rodar(self, argv: list[str]) -> tuple[int, str]:
        if not self.responde:
            return (127, "")
        if argv[:2] == ["pactl", "get-default-source"]:
            return (0, self.ativo or "")
        if argv[:2] == ["pactl", "set-default-source"]:
            self.escritas.append(argv[2])
            self.ativo = self.reeleger_para or argv[2]
            return (0, "")
        if argv[:4] == ["pactl", "list", "sources", "short"]:
            return (0, self._listagem())
        raise AssertionError(f"pactl que esta régua não conhece: {argv}")

    def _fonte_do_uniq(self, uniq: str, **_k: Any) -> str | None:
        if not self.responde:
            return None
        return self.publicados.get(_n(uniq))


class _Backend:
    def __init__(self) -> None:
        self.mudo: dict[str, bool] = {_n(u): True for u, _ in MESA_DO_USUARIO}
        self.leds: dict[str, bool] = {}
        self.escritas_de_luz: list[tuple[str, bool]] = []

    def describe_controllers(self) -> list[dict[str, Any]]:
        return [{"uniq": u, "connected": True, "transport": t} for u, t in MESA_DO_USUARIO]

    def audio_status_for(self, uniq: str | None = None) -> dict[str, Any]:
        return {"mic_mudo": self.mudo.get(_n(uniq or ""))}

    def set_microphone_mute(self, muted: bool | None, *, uniq: str | None = None) -> bool:
        if isinstance(muted, bool):
            self.mudo[_n(uniq or "")] = muted
        return True

    def set_mic_led(self, aceso: Any, *, uniq: str | None = None) -> None:
        self.leds[_n(uniq or "")] = bool(aceso)
        self.escritas_de_luz.append((_n(uniq or ""), bool(aceso)))


class _DaemonM21:
    def __init__(self, backend: _Backend) -> None:
        self.controller = backend
        self._tasks: list[Any] = []
        self.config = SimpleNamespace(mic_button_toggles_system=True)
        self._parando = False

    def _is_stopping(self) -> bool:
        return self._parando

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        return fn(*args)


class _PonteDeMentira:
    def __init__(self, uniq: str, caminho: str) -> None:
        self.no = SimpleNamespace(uniq=uniq, caminho=caminho)
        self.ditos: list[bool | None] = []

    def dizer_o_pedido_do_usuario(self, ligado: bool | None) -> None:
        self.ditos.append(ligado)


class _GerenciadorDeMentira:
    def __init__(self) -> None:
        self.pontes: dict[str, Any] = {}

    def reconciliar(self, nos: list[Any]) -> None:
        vivos = {no.caminho for no in nos}
        for caminho in [c for c in self.pontes if c not in vivos]:
            del self.pontes[caminho]
        for no in nos:
            self.pontes.setdefault(no.caminho, _PonteDeMentira(no.uniq, no.caminho))

    def dormir(self, _segundos: float) -> bool:
        return True

    def parar(self) -> None:
        self.pontes.clear()


@pytest.fixture()
def mesa(monkeypatch: pytest.MonkeyPatch) -> Any:
    pipewire = _PipeWire(monkeypatch)
    registro = bt_mic.RegistroDePedidosDeCanal()
    sub = bt_mic.BtMicSubsystem(registro=registro)
    sub._gerenciador = _GerenciadorDeMentira()
    backend = _Backend()
    sub._backend = backend
    anteriores = ele.registrar_dizedor_do_no_ar(
        sub.no_ar, sub.esquecer_a_palavra, sub.palavra_no_ar
    )
    pedidor_anterior = ele.registrar_pedidor_de_canal(sub.pedir_canal)
    try:
        yield SimpleNamespace(
            pipewire=pipewire,
            registro=registro,
            sub=sub,
            backend=backend,
            daemon=_DaemonM21(backend),
        )
    finally:
        ele.registrar_dizedor_do_no_ar(*anteriores)
        ele.registrar_pedidor_de_canal(pedidor_anterior)


def _apertar(m: Any, uniq: str, *, ligado: bool) -> Any:
    m.backend.mudo[_n(uniq)] = not ligado
    return asyncio.run(hotkey.ligar_o_microfone(m.daemon, uniq, ligado=ligado))


def _voltas_do_canal(m: Any, voltas: int) -> None:
    reais = hotkey._uniqs_conectados
    contagem = {"n": 0}

    def _contando(daemon: Any) -> list[str]:
        contagem["n"] += 1
        if contagem["n"] > voltas:
            m.daemon._parando = True
        return reais(daemon)

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(hotkey, "_uniqs_conectados", _contando)
        mp.setattr(hotkey, "CANAL_TTL_S", 0.0)
        mp.setattr(hotkey, "CONFERE_O_AR_S", 0.0)
        asyncio.run(hotkey.canal_do_microfone_loop(m.daemon))
    m.daemon._parando = False


def _eleito(m: Any) -> str | None:
    return m.daemon._eleitor_de_microfone.eleito


@pytest.mark.usefixtures("_ninguem_roda_processo")
def test_liga_um_liga_outro_e_os_dois_ficam_no_ar(mesa: Any) -> None:
    assert _apertar(mesa, P1, ligado=True).feito
    assert _apertar(mesa, P4, ligado=True).feito

    assert mesa.registro.no_ar() == {_n(P1): True, _n(P4): True}
    assert mesa.backend.leds == {_n(P1): True, _n(P4): True}
    assert _eleito(mesa) == P4
    assert mesa.pipewire.ativo == _canal(P4)


@pytest.mark.usefixtures("_ninguem_roda_processo")
def test_os_quatro_da_mesa_do_usuario_no_ar_e_cada_ponte_de_radio_recebe_o_sim(
    mesa: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    for uniq, _ in MESA_DO_USUARIO:
        assert _apertar(mesa, uniq, ligado=True).feito

    assert mesa.registro.no_ar() == {_n(u): True for u, _ in MESA_DO_USUARIO}
    assert mesa.backend.leds == {_n(u): True for u, _ in MESA_DO_USUARIO}
    assert _eleito(mesa) == P4

    radio = [(u, f"/dev/hidraw{i}") for i, (u, t) in enumerate(MESA_DO_USUARIO) if t == "bluetooth"]
    monkeypatch.setattr(
        bt, "nos_dualsense_bluetooth",
        lambda: [SimpleNamespace(uniq=u, caminho=c) for u, c in radio],
    )
    monkeypatch.setattr(mesa.sub, "_reconciliar_o_cabo", lambda _nos: None)
    mesa.sub._registro.novidade.set()
    mesa.sub._loop()

    pontes = mesa.sub._gerenciador.pontes
    assert sorted(p.no.uniq for p in pontes.values()) == sorted(u for u, _ in radio)
    for ponte in pontes.values():
        assert ponte.ditos[-1:] == [True]
    assert mesa.registro.no_ar() == {_n(u): True for u, _ in MESA_DO_USUARIO}


@pytest.mark.usefixtures("_ninguem_roda_processo")
def test_desligar_o_padrao_passa_o_padrao_ao_ultimo_que_continua_no_ar(mesa: Any) -> None:
    for uniq in (P1, P2, P3):
        assert _apertar(mesa, uniq, ligado=True).feito
    ato = _apertar(mesa, P3, ligado=False)

    assert ato.feito
    assert _eleito(mesa) == P2
    assert mesa.pipewire.ativo == _canal(P2)
    assert mesa.registro.no_ar() == {_n(P1): True, _n(P2): True, _n(P3): False}
    assert mesa.backend.leds == {_n(P1): True, _n(P2): True, _n(P3): False}


@pytest.mark.usefixtures("_ninguem_roda_processo")
def test_desligar_quem_nao_e_o_padrao_tira_so_ele_do_ar(mesa: Any) -> None:
    _apertar(mesa, P1, ligado=True)
    _apertar(mesa, P4, ligado=True)
    escritas = list(mesa.pipewire.escritas)

    ato = _apertar(mesa, P1, ligado=False)

    assert ato.feito
    assert mesa.pipewire.escritas == escritas
    assert _eleito(mesa) == P4
    assert mesa.registro.no_ar() == {_n(P1): False, _n(P4): True}
    assert mesa.backend.leds == {_n(P1): False, _n(P4): True}
    recado = recado_do_microfone.publicar(mesa.daemon)["recados"][P1]
    assert (recado["gesto"], recado["ok"], recado["motivo"]) == ("devolver", True, "")


@pytest.mark.usefixtures("_ninguem_roda_processo")
@pytest.mark.parametrize(
    "ordem", [(P4, P1), (P1, P4)], ids=["o-padrao-primeiro", "o-padrao-por-ultimo"]
)
def test_desligar_todos_o_padrao_volta_para_a_maquina(
    mesa: Any, ordem: tuple[str, str]
) -> None:
    _apertar(mesa, P1, ligado=True)
    _apertar(mesa, P4, ligado=True)
    primeiro, segundo = ordem

    assert _apertar(mesa, primeiro, ligado=False).feito
    restante = P1 if primeiro == P4 else P4
    assert _eleito(mesa) == restante
    assert mesa.pipewire.ativo == _canal(restante)

    assert _apertar(mesa, segundo, ligado=False).feito
    assert _eleito(mesa) is None
    assert mesa.pipewire.ativo == PLACA
    assert mesa.registro.no_ar() == {_n(P1): False, _n(P4): False}
    assert mesa.backend.leds == {_n(P1): False, _n(P4): False}


@pytest.mark.usefixtures("_ninguem_roda_processo")
def test_perder_o_padrao_para_um_terceiro_nao_tira_do_ar(mesa: Any) -> None:
    _apertar(mesa, P1, ligado=True)
    mesa.pipewire.reeleger_para = TERCEIRO

    ato = _apertar(mesa, P4, ligado=True)

    assert ato.feito is False
    assert _eleito(mesa) is None
    assert mesa.registro.no_ar() == {_n(P1): True}
    assert mesa.backend.leds == {_n(P1): True, _n(P4): False}
    assert hotkey._no_ar_da_sessao(mesa.daemon).todos() == [P1]


@pytest.mark.usefixtures("_ninguem_roda_processo")
def test_o_mesmo_controle_em_duas_grafias_e_um_controle_so(mesa: Any) -> None:
    _apertar(mesa, P1, ligado=True)
    ato = _apertar(mesa, _n(P1), ligado=False)

    assert ato.feito
    assert _eleito(mesa) is None
    assert mesa.pipewire.ativo == PLACA
    assert hotkey._no_ar_da_sessao(mesa.daemon).todos() == []


@pytest.mark.usefixtures("_ninguem_roda_processo")
def test_a_ponte_de_um_cai_a_luz_dele_apaga_e_o_outro_nao_e_tocado(mesa: Any) -> None:
    _apertar(mesa, P1, ligado=True)
    _apertar(mesa, P4, ligado=True)
    _voltas_do_canal(mesa, 1)
    luzes_antes = len(mesa.backend.escritas_de_luz)
    del mesa.pipewire.publicados[_n(P1)]

    _voltas_do_canal(mesa, 1)
    assert hotkey._no_ar_da_sessao(mesa.daemon).todos() == [P1, P4]

    _voltas_do_canal(mesa, 1)
    assert hotkey._no_ar_da_sessao(mesa.daemon).todos() == [P4]
    assert mesa.backend.leds[_n(P1)] is False
    assert _n(P1) not in mesa.registro.no_ar()
    depois = mesa.backend.escritas_de_luz[luzes_antes:]
    assert [e for e in depois if e[0] == _n(P4)] == []
    assert mesa.registro.no_ar() == {_n(P4): True}
    assert _eleito(mesa) == P4


@pytest.mark.usefixtures("_ninguem_roda_processo")
def test_quem_nasce_antes_do_canal_nao_sai_do_ar_esperando_por_ele(mesa: Any) -> None:
    _apertar(mesa, P1, ligado=True)
    del mesa.pipewire.publicados[_n(P4)]
    mesa.backend.mudo[_n(P4)] = False

    assert asyncio.run(hotkey.nascer_no_ar(mesa.daemon, P4)) is True
    _voltas_do_canal(mesa, 3)
    assert hotkey._no_ar_da_sessao(mesa.daemon).todos() == [P1, P4]
    assert mesa.registro.no_ar() == {_n(P1): True, _n(P4): True}

    mesa.pipewire.publicados[_n(P4)] = _canal(P4)
    _voltas_do_canal(mesa, 1)
    assert hotkey._CANAL_POR_UNIQ[P4].get("canal_ativo") is True

    del mesa.pipewire.publicados[_n(P4)]
    _voltas_do_canal(mesa, 2)
    assert hotkey._no_ar_da_sessao(mesa.daemon).todos() == [P1]


@pytest.mark.usefixtures("_ninguem_roda_processo")
def test_nao_saber_se_o_canal_existe_nunca_tira_do_ar(mesa: Any) -> None:
    _apertar(mesa, P1, ligado=True)
    _apertar(mesa, P4, ligado=True)
    mesa.pipewire.responde = False

    _voltas_do_canal(mesa, 3)

    assert hotkey._no_ar_da_sessao(mesa.daemon).todos() == [P1, P4]
    assert mesa.registro.no_ar() == {_n(P1): True, _n(P4): True}
    assert mesa.backend.leds == {_n(P1): True, _n(P4): True}


@pytest.mark.usefixtures("_ninguem_roda_processo")
def test_a_aba_controles_mostra_cada_microfone_no_ar(mesa: Any) -> None:
    raiz = pathlib.Path(__file__).resolve().parents[2]
    interface = raiz / "src" / "hefesto_dualsense4unix" / "interface"
    if str(interface) not in sys.path:
        sys.path.insert(0, str(interface))
    import mesa_viva
    from pacotes import a02_controles as a02

    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin

    class _Handlers(IpcHandlersMixin):  # type: ignore[misc]
        def __init__(self, d: _DaemonM21) -> None:
            self.controller = d.controller
            self.daemon = d

    _apertar(mesa, P1, ligado=True)
    _apertar(mesa, P4, ligado=True)
    _voltas_do_canal(mesa, 1)

    ativo = mesa_viva.selo_do_mic(False, True)
    mudo = mesa_viva.selo_do_mic(True, True)
    handlers = _Handlers(mesa.daemon)
    selos = {}
    for uniq in (P1, P2, P4):
        entrada: dict[str, Any] = {}
        handlers._merge_audio(entrada, uniq)
        selos[uniq] = a02.selo_composto(entrada["audio"])

    assert selos == {P1: ativo, P2: mudo, P4: ativo}


UM = "aabbcc0000f1"


OUTRO = "aabbcc0000f2"


RADIO = "aabbcc0000f3"


_ALSA = "alsa_input.usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller"


PLACA_UM = f"{_ALSA}-00.iec958-stereo"


PLACA_OUTRO = f"{_ALSA}-00.2.iec958-stereo"


PLACA_DE_FORA_DA_MESA = f"{_ALSA}-00.3.iec958-stereo"


CANAL_UM = canal.nome_do_canal(UM)


CANAL_OUTRO = canal.nome_do_canal(OUTRO)


CANAL_RADIO = canal.nome_do_canal(RADIO)


USB_DA_MESA = CasamentoUSB(
    por_uniq={UM: "1-1", OUTRO: "1-2"},
    por_no={PLACA_UM: "1-1", PLACA_OUTRO: "1-2"},
)


def _short(nos: dict[int, str]) -> str:
    return "".join(
        f"{indice}\t{nome}\tPipeWire\ts16le 1ch 48000Hz\tRUNNING\n" for indice, nome in nos.items()
    )


def _bloco(indice: int, fonte: int, props: dict[str, str], *, corked: bool = False) -> str:
    linhas = [
        f"Source Output #{indice}",
        "\tDriver: PipeWire",
        f"\tSource: {fonte}",
        f"\tCorked: {'yes' if corked else 'no'}",
        "\tProperties:",
    ]
    linhas += [f'\t\t{chave} = "{valor}"' for chave, valor in props.items()]
    return "\n".join(linhas) + "\n"


def _de_fora(nome: str, pid: int) -> dict[str, str]:
    return {
        "client.api": "pipewire-pulse",
        "application.name": nome,
        "application.process.id": str(pid),
        "application.process.binary": "gravador",
        "node.name": nome,
    }


def _o_alimentador(uniq: str, pid: int) -> dict[str, str]:
    return {
        **canal.propriedades_do_canal(uniq),
        "application.name": "hefesto-canal-do-microfone",
        "application.process.id": str(pid),
        "application.process.binary": "pacat",
    }


@pytest.fixture
def proc(tmp_path: Path) -> Path:
    raiz = tmp_path / "proc"
    for pid in (4001, 4002, 4003):
        pasta = raiz / str(pid)
        pasta.mkdir(parents=True)
        (pasta / "cmdline").write_bytes(b"gravador\0--ao-vivo")
        (pasta / "stat").write_text(f"{pid} (gravador) S 1 0 0 0 -1 0\n", encoding="utf-8")
    return raiz


def _mesa_de_mentira(
    monkeypatch: pytest.MonkeyPatch,
    nos: dict[int, str],
    streams: list[str],
    usb: CasamentoUSB | None,
) -> None:

    def pactl(argv: list[str]) -> tuple[int, str]:
        chave = " ".join(argv[1:])
        if chave == "--format=json list source-outputs":
            return (0, pj.json_do_longo("".join(streams)))
        if chave == "list sources short":
            return (0, _short(nos))
        return (127, "")

    monkeypatch.setattr(qom, "_rodar", pactl)
    monkeypatch.setattr(qom, "casamento_usb_agora", lambda _uniqs: usb)
    monkeypatch.setattr(elm, "casamento_usb_agora", lambda _uniqs: usb)
    monkeypatch.setattr(elm, "fontes_de_captura_agora", lambda: fontes_dualsense(_short(nos)))


NOS_DOS_DOIS = {700: CANAL_UM, 701: CANAL_OUTRO, 710: PLACA_UM, 711: PLACA_OUTRO}


def test_o_gravador_na_placa_do_a_acende_o_a_e_so_o_a(
    monkeypatch: pytest.MonkeyPatch, proc: Path
) -> None:
    _mesa_de_mentira(
        monkeypatch,
        NOS_DOS_DOIS,
        [
            _bloco(1500, 710, _de_fora("Gravador de fora", 4001)),
            _bloco(1501, 710, _de_fora("Gravador parado", 4002), corked=True),
        ],
        USB_DA_MESA,
    )

    leitura = qom.ler_quem_ouve([UM, OUTRO], proc)

    assert leitura.por_uniq == {UM: ["Gravador de fora"], OUTRO: []}
    assert leitura.pausados_por_uniq == {UM: ["Gravador parado"], OUTRO: []}
    assert leitura.alguem_ouve(UM) is True
    assert leitura.alguem_ouve(OUTRO) is False


def test_o_gravador_no_canal_do_b_nao_acende_o_a(
    monkeypatch: pytest.MonkeyPatch, proc: Path
) -> None:
    _mesa_de_mentira(
        monkeypatch,
        NOS_DOS_DOIS,
        [_bloco(1500, 701, _de_fora("Gravador de fora", 4001))],
        USB_DA_MESA,
    )

    leitura = qom.ler_quem_ouve([UM, OUTRO], proc)

    assert leitura.por_uniq == {UM: [], OUTRO: ["Gravador de fora"]}


def test_o_alimentador_do_canal_na_placa_nao_acende_ninguem(
    monkeypatch: pytest.MonkeyPatch, proc: Path
) -> None:
    _mesa_de_mentira(
        monkeypatch,
        NOS_DOS_DOIS,
        [_bloco(1500, 710, _o_alimentador(UM, 4003))],
        USB_DA_MESA,
    )

    leitura = qom.ler_quem_ouve([UM, OUTRO], proc)

    assert leitura.por_uniq == {UM: [], OUTRO: []}
    assert leitura.alguem_ouve(UM) is False


def test_o_laco_inteiro_pisca_o_a_pelo_gravador_da_placa(
    monkeypatch: pytest.MonkeyPatch, proc: Path
) -> None:
    _mesa_de_mentira(
        monkeypatch,
        NOS_DOS_DOIS,
        [_bloco(1500, 710, _de_fora("Gravador de fora", 4001))],
        USB_DA_MESA,
    )
    real = qom.quem_ouve_agora
    monkeypatch.setattr(qom, "quem_ouve_agora", lambda uniqs: real(uniqs, proc))
    medidor = _MedidorFalso(lambda seguidos: {u: u == UM for u in seguidos})
    peca_b = types.ModuleType(luz.MODULO_DO_NIVEL)
    peca_b.NivelDoMicrofone = lambda: medidor  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, luz.MODULO_DO_NIVEL, peca_b)
    for nome, valor in (
        ("REDE_S", 0.001),
        ("SEM_RETRATO_S", 0.001),
        ("SEM_RESPOSTA_ATE_SOLTAR_S", 0.05),
    ):
        monkeypatch.setattr(luz, nome, valor)
    controle = _Controle(uniqs=[UM, OUTRO], mudo={UM: False, OUTRO: False})

    async def correr() -> list[tuple[str | None, int | None]]:
        tarefa = asyncio.create_task(
            luz.luz_do_mic_loop(_Daemon(controle))  # type: ignore[arg-type]
        )
        try:
            while controle.voltas < 12:
                await asyncio.sleep(0.002)
            return list(controle.escritas)
        finally:
            tarefa.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await tarefa

    escritas = asyncio.run(correr())

    ultima = {uniq: valor for uniq, valor in escritas}
    assert ultima[UM] == luz.PISCANDO
    assert ultima[OUTRO] == luz.ACESA
    assert luz.quem_ouve_este_mic(UM)
    assert luz.quem_ouve_este_mic(OUTRO) == []


def test_no_radio_o_canal_e_o_unico_no_e_a_conta_e_a_de_sempre(
    monkeypatch: pytest.MonkeyPatch, proc: Path
) -> None:
    _mesa_de_mentira(
        monkeypatch,
        {700: CANAL_RADIO},
        [_bloco(1500, 700, _de_fora("Gravador de fora", 4001))],
        CasamentoUSB(),
    )

    leitura = qom.ler_quem_ouve([RADIO], proc)

    assert leitura.por_uniq == {RADIO: ["Gravador de fora"]}
    assert leitura.sem_canal == ()


def test_a_placa_de_outro_aparelho_nao_acende_o_do_radio(
    monkeypatch: pytest.MonkeyPatch, proc: Path
) -> None:
    _mesa_de_mentira(
        monkeypatch,
        {700: CANAL_RADIO, 710: PLACA_DE_FORA_DA_MESA},
        [_bloco(1500, 710, _de_fora("Gravador de fora", 4001))],
        CasamentoUSB(por_uniq={RADIO: ""}, por_no={PLACA_DE_FORA_DA_MESA: "1-9"}),
    )

    leitura = qom.ler_quem_ouve([RADIO], proc)

    assert leitura.por_uniq == {RADIO: []}


def test_dois_nos_do_kernel_sem_dono_nao_acendem_um_controle_so(
    monkeypatch: pytest.MonkeyPatch, proc: Path
) -> None:
    nos = {700: CANAL_RADIO, 710: f"{_ALSA}-00.a", 711: f"{_ALSA}-00.b"}
    _mesa_de_mentira(
        monkeypatch,
        nos,
        [
            _bloco(1500, 710, _de_fora("Gravador um", 4001)),
            _bloco(1501, 711, _de_fora("Gravador dois", 4002)),
        ],
        None,
    )

    leitura = qom.ler_quem_ouve([RADIO], proc)

    assert leitura.por_uniq == {RADIO: []}


def test_antes_do_canal_subir_a_placa_entra_uma_vez_so(
    monkeypatch: pytest.MonkeyPatch, proc: Path
) -> None:
    _mesa_de_mentira(
        monkeypatch,
        {710: PLACA_UM},
        [_bloco(1500, 710, _de_fora("Gravador de fora", 4001))],
        USB_DA_MESA,
    )

    leitura = qom.ler_quem_ouve([UM], proc)

    assert leitura.por_uniq == {UM: ["Gravador de fora"]}


RAIZ = Path(__file__).resolve().parents[2]


INSTALL = (RAIZ / "install.sh").read_text(encoding="utf-8")


P = ("aa:bb:cc:00:00:31", "aa:bb:cc:00:00:32", "aa:bb:cc:00:00:33", "aa:bb:cc:00:00:34")


L, A = 64, 36


EXT = tv.PREFIXO_DA_EXTENSAO + "a"


class _PortalDeMentira:
    def __init__(self) -> None:
        self.chamadas: list[str] = []
        self.aberta = False

    def abrir(self) -> bool:
        self.chamadas += ["SelectSources", "Start"]
        self.aberta = True
        return True

    def quadro(self) -> tj.Quadro | None:
        return tj.Quadro(L, A, L * 4, "BGRx", bytes((30, 30, 200, 0)) * (L * A))

    def fechar(self) -> None:
        if self.aberta:
            self.chamadas.append("Close")
        self.aberta = False

    def interromper(self) -> None:
        return None

    def conta(self, nome: str) -> int:
        return self.chamadas.count(nome)


async def _esperar(condicao: Callable[[], bool], segundos: float = 5.0) -> bool:
    for _ in range(int(segundos / 0.02)):
        if condicao():
            return True
        await asyncio.sleep(0.02)
    return bool(condicao())


Roteiro = Callable[[Porta, EventBus, list[_Cliente]], Awaitable[Any]]


def _com_a_porta(portal: _PortalDeMentira, roteiro: Roteiro, *, extensoes: int = 1,
                 permissoes: tuple[str, ...] = ("ler:jogo.tela",)) -> Any:
    async def corrida() -> Any:
        with tempfile.TemporaryDirectory(prefix="tc") as pasta:
            caminho = Path(pasta) / "mods.sock"
            bus = EventBus()
            bus.bind_loop(asyncio.get_running_loop())

            async def escritor(_m: str, _p: dict[str, Any]) -> Any:
                return {"status": "ok"}

            porta = Porta(caminho, bus, escritor=escritor, o_jogo_escreve=lambda _u, _c: False,
                          uniq_do_posto=lambda: P[0], fonte_da_tela=lambda: portal,
                          apelidos=ApelidosQueLembram())
            await porta.iniciar()
            clientes: list[_Cliente] = []
            try:
                for i in range(extensoes):
                    porta.registrar(f"ficha-{i}", f"imersao{i}", os.getpid(), list(permissoes))
                    cliente = _Cliente(caminho)
                    clientes.append(cliente)
                    await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": f"ficha-{i}"})
                return await roteiro(porta, bus, clientes)
            finally:
                for cliente in clientes:
                    cliente.fechar()
                await porta.parar()

    return asyncio.run(corrida())


async def _pedir(cliente: _Cliente, metodo: str, params: dict[str, Any]) -> dict[str, Any]:
    return await asyncio.to_thread(cliente.pedir, metodo, params)


def test_a_subida_e_a_assinatura_sem_tela_ver_nao_abrem_o_portal() -> None:
    portal = _PortalDeMentira()

    async def roteiro(_porta: Porta, _bus: EventBus, clientes: list[_Cliente]) -> Any:
        await asyncio.sleep(0.4)
        na_subida = list(portal.chamadas)
        aceito = await _pedir(clientes[0], "eventos.assinar", {"topicos": ["jogo.tela"]})
        await asyncio.sleep(1.0)
        return na_subida, aceito

    na_subida, aceito = _com_a_porta(portal, roteiro)
    assert na_subida == []
    assert aceito["result"] == {"assinados": ["jogo.tela"]}
    assert portal.conta("SelectSources") == 0 and portal.conta("Start") == 0


def test_o_tela_ver_abre_uma_vez_e_o_tela_parar_fecha() -> None:
    portal = _PortalDeMentira()

    async def roteiro(_porta: Porta, _bus: EventBus, clientes: list[_Cliente]) -> Any:
        cliente = clientes[0]
        await _pedir(cliente, "eventos.assinar", {"topicos": ["jogo.tela"]})
        visto = await _pedir(cliente, "tela.ver", {})
        evento = await asyncio.wait_for(asyncio.to_thread(cliente.evento), 5)
        await asyncio.sleep(0.5)
        abertas = portal.conta("Start")
        parado = await _pedir(cliente, "tela.parar", {})
        fechou = await _esperar(lambda: portal.conta("Close") == 1)
        await asyncio.sleep(0.5)
        return visto, evento, abertas, parado, fechou

    visto, evento, abertas, parado, fechou = _com_a_porta(portal, roteiro)
    assert visto["result"] == {"status": "ok"}
    assert evento["params"]["nome"] == "jogo.tela"
    assert abertas == 1 and portal.conta("SelectSources") == 1
    assert parado["result"] == {"status": "ok"}
    assert fechou and portal.conta("Start") == 1


def test_o_jogo_que_fecha_fecha_a_captura_e_a_assinatura_nao_a_reabre() -> None:
    portal = _PortalDeMentira()

    async def roteiro(_porta: Porta, bus: EventBus, clientes: list[_Cliente]) -> Any:
        cliente = clientes[0]
        await _pedir(cliente, "eventos.assinar", {"topicos": ["jogo.tela"]})
        await _pedir(cliente, "tela.ver", {})
        aberta = await _esperar(lambda: portal.conta("Start") == 1)
        bus.publish(EventTopic.JOGO_FECHOU, {"chave": "steam:1"})
        fechou = await _esperar(lambda: portal.conta("Close") == 1)
        await _pedir(cliente, "eventos.desassinar", {"topicos": ["jogo.tela"]})
        await _pedir(cliente, "eventos.assinar", {"topicos": ["jogo.tela"]})
        await asyncio.sleep(1.0)
        return aberta, fechou

    aberta, fechou = _com_a_porta(portal, roteiro)
    assert aberta and fechou
    assert portal.conta("Start") == 1


def test_a_extensao_que_sai_fecha_a_captura() -> None:
    portal = _PortalDeMentira()

    async def roteiro(_porta: Porta, _bus: EventBus, clientes: list[_Cliente]) -> Any:
        cliente = clientes[0]
        await _pedir(cliente, "eventos.assinar", {"topicos": ["jogo.tela"]})
        await _pedir(cliente, "tela.ver", {})
        aberta = await _esperar(lambda: portal.conta("Start") == 1)
        cliente.fechar()
        clientes.clear()
        return aberta, await _esperar(lambda: portal.conta("Close") == 1)

    assert _com_a_porta(portal, roteiro) == (True, True)


def test_o_tela_ver_e_um_so_para_a_maquina_e_o_evento_chega_as_quatro() -> None:
    portal = _PortalDeMentira()

    async def roteiro(_porta: Porta, _bus: EventBus, clientes: list[_Cliente]) -> Any:
        for cliente in clientes:
            await _pedir(cliente, "eventos.assinar", {"topicos": ["jogo.tela"]})
        await asyncio.sleep(0.4)
        antes = portal.conta("Start")
        await _pedir(clientes[2], "tela.ver", {})
        await _pedir(clientes[0], "tela.ver", {})
        eventos = await asyncio.gather(*(
            asyncio.wait_for(asyncio.to_thread(c.evento), 5) for c in clientes))
        await asyncio.sleep(0.5)
        return antes, eventos

    antes, eventos = _com_a_porta(portal, roteiro, extensoes=4)
    assert antes == 0
    assert [e["params"]["nome"] for e in eventos] == ["jogo.tela"] * 4
    assert portal.conta("SelectSources") == 1 and portal.conta("Start") == 1


def test_o_tela_ver_pede_a_permissao_da_tela() -> None:
    portal = _PortalDeMentira()

    async def roteiro(_porta: Porta, _bus: EventBus, clientes: list[_Cliente]) -> Any:
        return (await _pedir(clientes[0], "tela.ver", {}),
                await _pedir(clientes[0], "tela.parar", {}))

    ver, parar = _com_a_porta(portal, roteiro, permissoes=("ler:jogo.som",))
    assert ver["error"]["code"] == CODE_SEM_PERMISSAO
    assert parar["error"]["code"] == CODE_SEM_PERMISSAO
    assert portal.chamadas == []


def _bloco_do_install(passo: str) -> str:
    marca = INSTALL.index(f'    step "{passo}"')
    inicio = INSTALL.rindex("\nif ", 0, marca) + 1
    fim = INSTALL.index("\nfi\n", marca) + len("\nfi\n")
    return INSTALL[inicio:fim]


def _rodar_os_passos_da_tela(tmp_path: Path, com_tela: int) -> str:
    falsos = tmp_path / "falsos"
    falsos.mkdir()
    for nome in ("dpkg-query", "dpkg", "sudo"):
        (falsos / nome).write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        (falsos / nome).chmod(0o755)
    script = (
        "set -euo pipefail\n"
        f"COM_TELA={com_tela}\nSKIP_UDEV=0\nDESKTOP_IS_COSMIC=1\nDRY_RUN=1\n"
        "step() { echo \"[$1] $2\"; }\n"
        "_pc_portal_no_cosmic() { return 0; }\n"
        "install_portal_cosmic_da_casa() { echo 'FARIA construir o portal da casa'; }\n"
        "escolher_a_tela_do_jogo() { echo 'FARIA abrir a escolha da tela'; }\n"
        + _bloco_do_install("3f-ter") + _bloco_do_install("3f-quater")
    )
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=15,
                       env={"PATH": f"{falsos}:/usr/bin:/bin"}, check=False)
    assert r.returncode == 0
    return r.stdout


def test_o_install_sem_com_tela_nao_monta_o_portal_nem_pergunta_a_tela(tmp_path: Path) -> None:
    assert _rodar_os_passos_da_tela(tmp_path, 0) == ""


def test_o_install_com_tela_monta_o_portal_e_pergunta_a_tela(tmp_path: Path) -> None:
    saida = _rodar_os_passos_da_tela(tmp_path, 1)
    assert "[3f-ter]" in saida and "construir o portal da casa" in saida
    assert "[3f-quater]" in saida and "abrir a escolha da tela" in saida


def _fonte_do_som() -> tuple[tv.FonteDeFora, list[Any]]:
    tocados: list[Any] = []

    def tocar(_u: str, recorte: Any) -> bool:
        tocados.append(recorte)
        return True

    fonte = tv.FonteDeFora(tv.Teto(), modo_de=lambda _u: tv.MODO_DUALSENSE,
                           tocar_som=tocar, relogio=lambda: 0.0)
    return fonte, tocados


@pytest.mark.parametrize("dura_s", [0.01, 0.049, 5.01, 60, "1", True])
def test_o_dura_s_fora_da_faixa_recusa(dura_s: Any) -> None:
    fonte, tocados = _fonte_do_som()
    fonte.registrar_som(EXT, "susto", tv.padrao_de({"golpes": [[0, 300, 60, 1.0]]}))

    async def roteiro(_porta: Porta, _bus: EventBus, clientes: list[_Cliente]) -> Any:
        return await _pedir(clientes[0], "som.tocar",
                            {"uniq": P[0], "som": "susto", "volume": 1.0, "dura_s": dura_s})

    resposta = _som_pela_porta(fonte, roteiro)
    assert resposta["error"]["code"] == CODE_INVALID_PARAMS
    assert "dura_s" in resposta["error"]["message"]
    assert tocados == []


def _som_pela_porta(fonte: tv.FonteDeFora, roteiro: Roteiro) -> Any:
    async def corrida() -> Any:
        with tempfile.TemporaryDirectory(prefix="tc") as pasta:
            caminho = Path(pasta) / "mods.sock"

            async def escritor(_m: str, _p: dict[str, Any]) -> Any:
                return {"status": "ok"}

            porta = Porta(caminho, EventBus(), escritor=escritor,
                          o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: P[0],
                          arbitro=lambda: fonte, apelidos=ApelidosQueLembram())
            await porta.iniciar()
            porta.registrar("ficha", "a", os.getpid(), ["escrever:som"])
            cliente = _Cliente(caminho)
            try:
                await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})
                return await roteiro(porta, EventBus(), [cliente])
            finally:
                cliente.fechar()
                await porta.parar()

    return asyncio.run(corrida())


@pytest.mark.parametrize("uniq", P)
def test_o_dura_s_corta_o_recorte_do_jogo_em_qualquer_controle(uniq: str) -> None:
    fonte, tocados = _fonte_do_som()
    um_segundo = b"\x10\x00\x10\x00" * tr.TAXA
    fonte.guardar_o_estalo(tr.Transiente(2.0, tr.LADO_CENTRO, 0.5,
                                         recorte=tr.recorte_pronto(um_segundo, 2.0)))

    async def roteiro(_porta: Porta, _bus: EventBus, clientes: list[_Cliente]) -> Any:
        return await _pedir(clientes[0], "som.tocar", {
            "uniq": uniq, "som": "recorte", "volume": 1.0, "t": 2.0, "dura_s": 0.25})

    resposta = _som_pela_porta(fonte, roteiro)
    assert resposta["result"]["status"] == "ok"
    assert len(tocados) == 1 and tocados[0].pronto
    assert tocados[0].duracao_s == pytest.approx(0.25, abs=1e-3)
    assert tocados[0].pcm[-4:] == b"\x00\x00\x00\x00"


def test_o_dura_s_corta_o_recorte_que_ainda_se_completa() -> None:
    fonte, tocados = _fonte_do_som()
    recorte = tr.Recorte(3.0)
    fonte.guardar_o_estalo(tr.Transiente(3.0, tr.LADO_CENTRO, 0.5, recorte=recorte))
    fonte.som(EXT, P[3], tv.SOM_DO_RECORTE, 1.0, 0.0, 3.0, dura_s=0.05)
    assert len(tocados) == 1 and not tocados[0].pronto
    recorte.fechar()
    recorte.pcm = b"\x10\x00\x10\x00" * tr.TAXA
    assert tocados[0].pronto
    assert tocados[0].duracao_s == pytest.approx(0.05, abs=1e-3)


def test_o_dura_s_corta_o_som_registrado_e_sem_ele_o_som_fica_inteiro() -> None:
    fonte, tocados = _fonte_do_som()
    fonte.registrar_som(EXT, "susto", tv.padrao_de({"golpes": [[0, 300, 60, 1.0]]}))
    fonte.som(EXT, P[1], "susto", 1.0, 0.0, dura_s=0.1)
    fonte.som(EXT, P[2], "susto", 1.0, 10.0)
    fonte.som(EXT, P[0], "susto", 1.0, 20.0, dura_s=5.0)
    assert [round(r.duracao_s, 3) for r in tocados] == [0.1, 0.3, 0.3]


class _PortalQueCancela(_PortalDeMentira):
    def abrir(self) -> bool:
        self.chamadas.append("SelectSources")
        raise tj.EscolhaCanceladaError("a escolha foi cancelada")


def test_a_escolha_cancelada_so_volta_no_clique_seguinte_nunca_na_assinatura(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(modulo_porta, "Captura", functools.partial(tj.Captura, espera=0.2))
    portal = _PortalQueCancela()

    async def roteiro(_porta: Porta, _bus: EventBus, clientes: list[_Cliente]) -> Any:
        cliente = clientes[0]
        await _pedir(cliente, "eventos.assinar", {"topicos": ["jogo.tela"]})
        await _pedir(cliente, "tela.ver", {})
        primeira = await _esperar(lambda: portal.conta("SelectSources") == 1)
        await _pedir(cliente, "eventos.desassinar", {"topicos": ["jogo.tela"]})
        await asyncio.sleep(0.5)
        await _pedir(cliente, "eventos.assinar", {"topicos": ["jogo.tela"]})
        await _pedir(cliente, "eventos.assinar", {"topicos": ["jogo.tela"]})
        await asyncio.sleep(0.8)
        sem_clique = portal.conta("SelectSources")
        await _pedir(cliente, "tela.ver", {})
        no_clique = await _esperar(lambda: portal.conta("SelectSources") == 2)
        await asyncio.sleep(0.5)
        return primeira, sem_clique, no_clique

    primeira, sem_clique, no_clique = _com_a_porta(portal, roteiro)
    assert primeira
    assert sem_clique == 1
    assert no_clique and portal.conta("SelectSources") == 2


def test_o_jogo_que_fecha_antes_da_assinatura_apaga_o_clique() -> None:
    portal = _PortalDeMentira()

    async def roteiro(_porta: Porta, bus: EventBus, clientes: list[_Cliente]) -> Any:
        cliente = clientes[0]
        await _pedir(cliente, "tela.ver", {})
        await asyncio.sleep(0.4)
        bus.publish(EventTopic.JOGO_FECHOU, {"chave": "steam:1"})
        await asyncio.sleep(0.4)
        await _pedir(cliente, "eventos.assinar", {"topicos": ["jogo.tela"]})
        await asyncio.sleep(1.0)
        sem_clique = portal.conta("Start")
        await _pedir(cliente, "tela.ver", {})
        no_clique = await _esperar(lambda: portal.conta("Start") == 1)
        return sem_clique, no_clique

    sem_clique, no_clique = _com_a_porta(portal, roteiro)
    assert sem_clique == 0
    assert no_clique


def _report_de_audio(quadro: bytes, *, seq: int = 0, crc_ok: bool = True) -> bytes:
    raw = bytearray(bt.INPUT_REPORT_BT_SIZE)
    raw[0] = bt.INPUT_REPORT_BT
    raw[1] = ((seq & 0x0F) << 4) | bt.INPUT_FLAG_AUDIO
    raw[bt.MIC_OPUS_OFFSET : bt.MIC_OPUS_OFFSET + len(quadro)] = quadro
    crc = bt_crc32(raw[:74], seed=BT_INPUT_CRC_SEED)
    if not crc_ok:
        crc ^= 0xFFFF
    raw[74:78] = (crc & 0xFFFFFFFF).to_bytes(4, "little")
    return bytes(raw)


def _report_de_input(status: int = 0, *, seq: int = 0) -> bytes:
    raw = bytearray(bt.INPUT_REPORT_BT_SIZE)
    raw[0] = bt.INPUT_REPORT_BT
    raw[1] = ((seq & 0x0F) << 4) | bt.INPUT_FLAG_HID
    raw[bt.INPUT_OFFSET_AUDIO_STATUS] = status
    raw[74:78] = bt_crc32(raw[:74], seed=BT_INPUT_CRC_SEED).to_bytes(4, "little")
    return bytes(raw)


class _DecodadorFalso:

    def __init__(self, *, falha: bool = False) -> None:
        self.quadros: list[bytes] = []
        self.falha = falha
        self.fechado = False
        self.esqueceu = 0

    def decodificar(self, quadro: bytes) -> bytes | None:
        self.quadros.append(quadro)
        if self.falha:
            return None
        return b"\x00\x01" * bt.MIC_AMOSTRAS_POR_QUADRO

    def esquecer(self) -> None:
        self.esqueceu += 1

    def close(self) -> None:
        self.fechado = True


class _SourceFalsa:

    def __init__(self, *, aceita: bool = True) -> None:
        self.pcm: list[bytes] = []
        self.aceita = aceita
        self.descartes = 0
        self.iniciada = False
        self.parada = False
        self.calou = 0

    def iniciar(self) -> bool:
        self.iniciada = True
        return True

    def parar(self) -> None:
        self.parada = True

    def calar(self) -> None:
        self.calou += 1

    def escrever(self, pcm: bytes) -> bool:
        if not self.aceita:
            self.descartes += 1
            return False
        self.pcm.append(pcm)
        return True


def test_pedido_de_mic_tem_o_tamanho_do_report_descriptor() -> None:
    assert len(bt.montar_pedido_de_mic(True)) == 142
    assert bt.AUDIO_OUTPUT_REPORT_LEN == 142


def test_pedido_de_mic_carrega_o_bloco_tlv_de_audiocontrol() -> None:
    pkt = bt.montar_pedido_de_mic(True, seq=5)
    assert pkt[0] == bt.AUDIO_OUTPUT_REPORT_ID == 0x32
    assert pkt[1] == 5 << 4
    assert pkt[2] == bt.BLOCO_AUDIO_CONTROL | bt.BLOCO_PRESENTE == 0x91
    assert pkt[3] == 1
    assert pkt[4] == bt.AUDIO_CONTROL_MIC_ON == 0b011


def test_pedido_de_desligar_muda_so_o_bit_zero() -> None:
    liga = bt.montar_pedido_de_mic(True, seq=0)
    desliga = bt.montar_pedido_de_mic(False, seq=0)
    assert liga[4] ^ desliga[4] == 0b001
    assert liga[:4] == desliga[:4]
    assert liga[5:138] == desliga[5:138]


def test_pedido_de_mic_tem_crc_de_output_valido() -> None:
    pkt = bt.montar_pedido_de_mic(True, seq=3)
    esperado = bt_crc32(pkt[:138], seed=BT_CRC_SEED)
    assert int.from_bytes(pkt[138:142], "little") == esperado


def test_seq_do_pedido_e_mascarado_em_quatro_bits() -> None:
    assert bt.montar_pedido_de_mic(True, seq=16)[1] == 0
    assert bt.montar_pedido_de_mic(True, seq=15)[1] == 0xF0


def test_pedido_de_mic_nunca_usa_o_report_id_do_kernel() -> None:
    for ligar in (True, False):
        assert bt.montar_pedido_de_mic(ligar)[0] != bt.INPUT_REPORT_BT


def test_extrai_71_bytes_de_opus_do_report_de_audio() -> None:
    quadro = bytes(range(bt.MIC_OPUS_LEN))
    assert bt.frame_opus_do_report(_report_de_audio(quadro)) == quadro, "audio.microfone"


def test_janela_do_opus_encaixa_exatamente_antes_do_crc() -> None:
    assert bt.MIC_OPUS_OFFSET + bt.MIC_OPUS_LEN == bt.INPUT_REPORT_BT_SIZE - 4


def test_report_sem_o_bit_de_audio_nao_e_quadro() -> None:
    assert bt.frame_opus_do_report(_report_de_input()) is None
    assert not bt.eh_report_de_audio(_report_de_input())


def test_report_com_crc_quebrado_e_descartado() -> None:
    ruim = _report_de_audio(bytes(bt.MIC_OPUS_LEN), crc_ok=False)
    assert bt.frame_opus_do_report(ruim) is None


def test_report_de_tamanho_errado_e_descartado() -> None:
    bom = _report_de_audio(bytes(bt.MIC_OPUS_LEN))
    assert bt.frame_opus_do_report(bom[:-1]) is None
    assert bt.frame_opus_do_report(bom + b"\x00") is None


def test_report_de_outro_id_e_descartado() -> None:
    outro = bytearray(_report_de_audio(bytes(bt.MIC_OPUS_LEN)))
    outro[0] = 0x01
    assert bt.frame_opus_do_report(bytes(outro)) is None


def test_status_de_audio_le_mudo_e_fone() -> None:
    assert bt.status_de_audio(_report_de_input(bt.STATUS_MIC_MUDO)) == bt.STATUS_MIC_MUDO
    lido = bt.status_de_audio(_report_de_input(bt.STATUS_FONE_PLUGADO))
    assert lido is not None and lido & bt.STATUS_FONE_PLUGADO


def test_status_de_audio_recusa_o_pacote_de_audio() -> None:
    assert bt.status_de_audio(_report_de_audio(bytes(bt.MIC_OPUS_LEN))) is None


def _sysfs_falso(tmp_path, nome: str, uevent: str):  # type: ignore[no-untyped-def]
    no = tmp_path / nome / "device"
    no.mkdir(parents=True)
    (no / "uevent").write_text(uevent, encoding="utf-8")


def test_descobre_so_dualsense_em_bluetooth(tmp_path) -> None:  # type: ignore[no-untyped-def]
    _sysfs_falso(
        tmp_path,
        "hidraw6",
        "DRIVER=playstation\nHID_ID=0005:0000054C:00000CE6\n"
        "HID_PHYS=aa:bb:cc:00:00:c4\nHID_UNIQ=aa:bb:cc:00:00:f0\n",
    )
    _sysfs_falso(tmp_path, "hidraw1", "HID_ID=0003:0000054C:00000CE6\nHID_UNIQ=aa:bb:cc:dd:ee:ff\n")
    _sysfs_falso(tmp_path, "hidraw2", "HID_ID=0005:0000057E:00002009\nHID_UNIQ=1\n")

    achados = bt.nos_dualsense_bluetooth(str(tmp_path))
    assert [n.caminho for n in achados] == ["/dev/hidraw6"]
    assert achados[0].uniq == "aa:bb:cc:00:00:f0"


def test_vpad_do_hefesto_nunca_entra(tmp_path) -> None:  # type: ignore[no-untyped-def]
    _sysfs_falso(
        tmp_path,
        "hidraw3",
        "HID_ID=0005:0000054C:00000DF2\nHID_PHYS=hefesto-vpad\nHID_UNIQ=02:fe:00:00:00:01\n",
    )
    assert bt.nos_dualsense_bluetooth(str(tmp_path)) == []


def test_sysfs_ausente_devolve_lista_vazia() -> None:
    assert bt.nos_dualsense_bluetooth("/nao/existe/mesmo") == []


def test_nome_curto_e_a_marca_do_aparelho() -> None:
    no = bt.NoDualSenseBT(caminho="/dev/hidraw6", uniq="aa:bb:cc:00:00:f0", produto=0x0CE6)
    assert no.nome_curto == bt.marca_do_aparelho("aa:bb:cc:00:00:f0")
    assert no.nome_curto.startswith("APARELHO")
    assert "0000f0" not in no.nome_curto.lower()


def test_nome_curto_sem_uniq_cai_no_no() -> None:
    no = bt.NoDualSenseBT(caminho="/dev/hidraw9", uniq="", produto=0x0CE6)
    assert no.nome_curto == "hidraw9"


class _ParDeSockets:

    def __init__(self) -> None:
        self.nosso, self.controle = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.escritos: list[bytes] = []
        self._parar = threading.Event()
        self._thread = threading.Thread(target=self._coletar, daemon=True)
        self._thread.start()

    def opener(self, _caminho: str) -> int:
        return os.dup(self.nosso.fileno())

    def emitir(self, report: bytes) -> None:
        self.controle.sendall(report)

    def _coletar(self) -> None:
        self.controle.settimeout(0.1)
        while not self._parar.is_set():
            try:
                dado = self.controle.recv(4096)
            except (TimeoutError, OSError):
                continue
            if not dado:
                return
            self.escritos.append(dado)

    def fechar(self) -> None:
        self._parar.set()
        self._thread.join(timeout=1.0)
        self.nosso.close()
        self.controle.close()


@pytest.fixture()
def par():  # type: ignore[no-untyped-def]
    p = _ParDeSockets()
    yield p
    p.fechar()


def _esperar_m3(cond, prazo: float = 2.0) -> bool:  # type: ignore[no-untyped-def]
    fim = time.monotonic() + prazo
    while time.monotonic() < fim:
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_ponte_decodifica_e_publica_o_audio(par) -> None:  # type: ignore[no-untyped-def]
    dec, src = _DecodadorFalso(), _SourceFalsa()
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:00:00:f0", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(no, opener=par.opener, decodificador=dec, source=src)
    assert ponte.iniciar()
    try:
        quadro = bytes(range(bt.MIC_OPUS_LEN))
        for i in range(3):
            par.emitir(_report_de_audio(quadro, seq=i))
        assert _esperar_m3(lambda: len(src.pcm) >= 3)
        assert dec.quadros == [quadro] * 3
        assert len(src.pcm[0]) == bt.MIC_BYTES_POR_QUADRO
        assert ponte.estatistica().quadros_audio == 3
    finally:
        ponte.parar()


def test_ponte_liga_o_mic_no_start_e_desliga_no_stop(par) -> None:  # type: ignore[no-untyped-def]
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(
        no, opener=par.opener, decodificador=_DecodadorFalso(), source=_SourceFalsa()
    )
    assert ponte.iniciar()
    assert _esperar_m3(lambda: bool(par.escritos))
    primeiro = par.escritos[0]
    assert primeiro[0] == bt.AUDIO_OUTPUT_REPORT_ID
    assert primeiro[4] == bt.AUDIO_CONTROL_MIC_ON, "plataforma.escrita_crua"

    ponte.parar()
    assert _esperar_m3(lambda: len(par.escritos) >= 2)
    assert par.escritos[-1][4] == bt.AUDIO_CONTROL_MIC_OFF


def test_mudo_pct_mede_o_ciclo_de_trabalho_do_gating() -> None:
    assert bt.EstatisticaMic().mudo_pct == 0.0
    st = bt.EstatisticaMic(quadros_input=4, input_mudos=3)
    assert st.mudo_pct == 75.0


def test_ponte_conta_os_reports_mudos(par) -> None:  # type: ignore[no-untyped-def]
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(
        no, opener=par.opener, decodificador=_DecodadorFalso(), source=_SourceFalsa()
    )
    assert ponte.iniciar()
    try:
        for _ in range(3):
            par.emitir(_report_de_input(bt.STATUS_MIC_MUDO))
        par.emitir(_report_de_input(0))
        assert _esperar_m3(lambda: ponte.estatistica().quadros_input == 4)
        assert ponte.estatistica().input_mudos == 3
        assert ponte.estatistica().mudo_pct == 75.0
    finally:
        ponte.parar()


def test_ponte_le_o_mute_do_botao_fisico(par) -> None:  # type: ignore[no-untyped-def]
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(
        no, opener=par.opener, decodificador=_DecodadorFalso(), source=_SourceFalsa()
    )
    assert ponte.iniciar()
    try:
        par.emitir(_report_de_input(bt.STATUS_MIC_MUDO))
        assert _esperar_m3(lambda: ponte.estatistica().mudo is True)
        par.emitir(_report_de_input(0))
        assert _esperar_m3(lambda: ponte.estatistica().mudo is False)
    finally:
        ponte.parar()


def test_quadro_com_crc_ruim_conta_como_invalido_e_nao_publica(par) -> None:  # type: ignore[no-untyped-def]
    dec, src = _DecodadorFalso(), _SourceFalsa()
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(no, opener=par.opener, decodificador=dec, source=src)
    assert ponte.iniciar()
    try:
        par.emitir(_report_de_audio(bytes(bt.MIC_OPUS_LEN), crc_ok=False))
        assert _esperar_m3(lambda: ponte.estatistica().quadros_invalidos == 1)
        assert src.pcm == []
        assert dec.quadros == []
    finally:
        ponte.parar()


def test_decodificador_que_recusa_o_quadro_nao_publica_lixo(par) -> None:  # type: ignore[no-untyped-def]
    dec, src = _DecodadorFalso(falha=True), _SourceFalsa()
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(no, opener=par.opener, decodificador=dec, source=src)
    assert ponte.iniciar()
    try:
        par.emitir(_report_de_audio(bytes(bt.MIC_OPUS_LEN)))
        assert _esperar_m3(lambda: ponte.estatistica().quadros_invalidos == 1)
        assert src.pcm == []
    finally:
        ponte.parar()


def test_ponte_nao_sobe_sem_libopus(par, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]

    def _sem_opus(*_a: object, **_k: object) -> None:
        raise bt.OpusIndisponivelError("teste")

    monkeypatch.setattr(bt, "DecodadorOpus", _sem_opus)
    src = _SourceFalsa()
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(no, opener=par.opener, source=src)
    assert ponte.iniciar() is False
    assert src.iniciada is False


def test_ponte_nao_sobe_sem_hidraw() -> None:
    def _sem_fd(_caminho: str) -> int:
        raise OSError(13, "EACCES")

    src = _SourceFalsa()
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(no, opener=_sem_fd, decodificador=_DecodadorFalso(), source=src)
    assert ponte.iniciar() is False
    assert src.iniciada is False


def test_parar_e_idempotente(par) -> None:  # type: ignore[no-untyped-def]
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(
        no, opener=par.opener, decodificador=_DecodadorFalso(), source=_SourceFalsa()
    )
    assert ponte.iniciar()
    ponte.parar()
    ponte.parar()


def test_descartes_vem_da_source_e_nao_sao_somados(par) -> None:  # type: ignore[no-untyped-def]
    src = _SourceFalsa(aceita=False)
    no = bt.NoDualSenseBT(caminho="/dev/hidrawX", uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(no, opener=par.opener, decodificador=_DecodadorFalso(), source=src)
    assert ponte.iniciar()
    try:
        for i in range(2):
            par.emitir(_report_de_audio(bytes(bt.MIC_OPUS_LEN), seq=i))
        assert _esperar_m3(lambda: ponte.estatistica().quadros_descartados == 2)
        assert ponte.estatistica().quadros_descartados == 2
    finally:
        ponte.parar()


@pytest.mark.parametrize("mudo", [False, True])
def test_o_pedido_do_microfone_sem_voz_em_resposta_se_repete(monkeypatch, mudo) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(bt, "_REARME_S", 0.15)
    monkeypatch.setattr(bt, "_REARME_MIN_INTERVALO_S", 0.15)
    pares = [_ParDeSockets() for _ in range(4)]
    pontes = [_ponte_com(p, _SourceFalsa(), f"1{i}") for i, p in enumerate(pares)]
    calado = _report_de_input(bt.STATUS_MIC_MUDO if mudo else 0)
    diario, agregado = structlog.testing.LogCapture(), AgregadoDoDiario()
    agregado.diario = structlog.wrap_logger(None, processors=[agregado, diario])
    monkeypatch.setattr(bt, "logger", agregado.diario)
    assert all(ponte.iniciar() for ponte in pontes)
    try:
        for _ in range(60):
            for i, p in enumerate(pares):
                p.emitir(calado)
                if i:
                    p.emitir(_report_de_audio(bytes(bt.MIC_OPUS_LEN)))
            time.sleep(0.01)
        assert _esperar_m3(lambda: pontes[0].estatistica().quadros_input == 60)
        repetidos = [ponte.estatistica().rearmes for ponte in pontes]
        assert (repetidos[0] == 0) is mudo and _pedidos_de_ligar(pares[0]) == 1 + repetidos[0]
        assert repetidos[1:] == [0, 0, 0]
        ditos = [e["event"] for e in diario.entries if e.get("ligar") and e["no"] == "/dev/hidraw10"]
        assert ditos == ["bt_mic_pedido", "bt_mic_pedido_repetido"][:1 + (not mudo)]
    finally:
        agregado.fechar_tudo()
        for ponte, p in zip(pontes, pares, strict=True):
            ponte.parar()
            p.fechar()


def test_a_fala_que_se_juntou_sai_numa_ida_so() -> None:
    fala = [_report_de_input(seq=1), *(_report_de_audio(bytes([i]) * bt.MIC_OPUS_LEN) for i in range(40))]
    canos = [os.pipe() for _ in range(4)]
    pontes = []
    for i, (leitura, escrita) in enumerate(canos):
        assert os.write(escrita, b"".join(fala)) == len(fala) * bt.INPUT_REPORT_BT_SIZE
        no = bt.NoDualSenseBT(caminho=f"/dev/hidraw{i}", uniq=f"aa:bb:cc:00:00:0{i}", produto=0x0CE6)
        pontes.append(bt.PonteMicBluetooth(no, opener=lambda _c, fd=leitura: fd, decodificador=_DecodadorFalso(),
                                           source=_SourceFalsa()))
    try:
        for ponte in pontes:
            assert ponte.iniciar() and _esperar_m3(lambda p=ponte: p.estatistica().quadros_audio == 40)
            assert [q[0] for q in ponte._dec.quadros] == [*range(40)] and ponte.estatistica().quadros_input == 1
            assert _esperar_m3(lambda p=ponte: p._source.pcm != [])
            assert [len(pcm) for pcm in ponte._source.pcm] == [40 * 2 * bt.MIC_AMOSTRAS_POR_QUADRO]
        assert not any(os.get_blocking(leitura) for leitura, _escrita in canos)
    finally:
        for ponte, (_leitura, escrita) in zip(pontes, canos, strict=True):
            ponte.parar()
            os.close(escrita)


class _SourceComOuvinte(_SourceFalsa):

    def __init__(self, estado: str) -> None:
        super().__init__()
        self.estado_agora = estado

    def estado(self) -> str:
        return self.estado_agora

    def quem_chega(self) -> float | None:
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        return RETRATO.chegou_alguem_em(("este",))


def _gravam(retrato: Any, fonte: str) -> None:
    alvo = {"este": 1, "a saída do PC": 2}[fonte]
    retrato._ler_injetado = lambda argv: (
        pj.texto(pj.no(1, "este"), pj.no(2, "a saída do PC")) if "sources" in argv
        else pj.texto(pj.fluxo(50, alvo, tipo="source")))
    retrato.reler(["sources"])
    retrato.chegou_aviso("source-outputs", novo=True, qual="50")
    retrato.ver_de_quem_gravam()


@pytest.fixture()
def retrato(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    from hefesto_dualsense4unix.integrations import retrato_do_som

    vez = [0]
    novo = retrato_do_som.RetratoDoSom(
        ler=lambda argv: f"vez {vez[0]}" if "short" in argv else None
    )
    novo.reler(["sources"])
    novo.assumir(None)
    monkeypatch.setattr(retrato_do_som, "RETRATO", novo)

    def mudar() -> None:
        vez[0] += 1
        novo.reler(["sources"])

    novo.mudar = mudar  # type: ignore[attr-defined]
    return novo


@pytest.fixture()
def retrato_morto(monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    from hefesto_dualsense4unix.integrations import retrato_do_som

    novo = retrato_do_som.RetratoDoSom(ler=lambda argv: None)
    monkeypatch.setattr(retrato_do_som, "RETRATO", novo)
    return novo


def _ponte_com(par: _ParDeSockets, src: _SourceFalsa, final: str) -> bt.PonteMicBluetooth:
    no = bt.NoDualSenseBT(
        caminho=f"/dev/hidraw{final}", uniq=f"aa:bb:cc:00:00:{final}", produto=0x0CE6
    )
    return bt.PonteMicBluetooth(no, opener=par.opener, decodificador=_DecodadorFalso(), source=src)


def _pedidos_de_ligar(par: _ParDeSockets) -> int:
    return sum(1 for p in par.escritos if p[4] == bt.AUDIO_CONTROL_MIC_ON)


def test_sem_ouvinte_a_ponte_do_radio_nao_le_relato_e_a_com_ouvinte_le(retrato, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(bt, "GUARDA_SEM_OUVINTE_S", 30.0)
    quieto, ouvido = _ParDeSockets(), _ParDeSockets()
    p1 = _ponte_com(quieto, _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE), "01")
    p2 = _ponte_com(ouvido, _SourceComOuvinte(bt.ESTADO_COM_OUVINTE), "02")
    assert p1.iniciar() and p2.iniciar()
    try:
        for _ in range(40):
            quieto.emitir(_report_de_input(bt.STATUS_MIC_MUDO))
            ouvido.emitir(_report_de_input(0))
        assert _esperar_m3(lambda: p2.estatistica().quadros_input == 40)
        time.sleep(0.2)
        assert p1.estatistica().quadros_input == 0
        assert _pedidos_de_ligar(quieto) == 0
        retrato.mudar()
        assert _esperar_m3(lambda: p1.estatistica().quadros_input == 40)
        assert p1.estatistica().mudo is True
        assert _pedidos_de_ligar(quieto) == 0
    finally:
        p1.parar()
        p2.parar()
        quieto.fechar()
        ouvido.fechar()


def test_o_ouvinte_que_chega_acorda_a_ponte_pelo_evento_e_a_fala_entra(par, retrato) -> None:  # type: ignore[no-untyped-def]
    src = _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE)
    ponte = _ponte_com(par, src, "03")
    assert ponte.iniciar()
    try:
        time.sleep(0.05)
        src.estado_agora = bt.ESTADO_COM_OUVINTE
        retrato.mudar()
        assert _esperar_m3(lambda: _pedidos_de_ligar(par) == 1, prazo=0.4)
        par.emitir(_report_de_audio(bytes(bt.MIC_OPUS_LEN)))
        assert _esperar_m3(lambda: len(src.pcm) == 1, prazo=0.4)
        assert ponte.mic_no_ar
    finally:
        ponte.parar()


def test_quem_chega_liga_o_microfone_do_radio_ja_no_aviso_e_a_releitura_decide(par, retrato, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(bt, "GUARDA_SEM_OUVINTE_S", 30.0)
    src = _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE)
    ponte = _ponte_com(par, src, "0b")
    assert ponte.iniciar()
    try:
        time.sleep(0.05)
        for _ in range(20):
            _gravam(retrato, "a saída do PC")
            time.sleep(0.005)
            retrato.reler(["source-outputs"])
        assert _pedidos_de_ligar(par) == 0
        _gravam(retrato, "este")
        assert _esperar_m3(lambda: _pedidos_de_ligar(par) == 1, prazo=0.4)
        par.emitir(_report_de_audio(bytes(bt.MIC_OPUS_LEN)))
        assert _esperar_m3(lambda: len(src.pcm) == 1, prazo=0.4)
        retrato.reler(["source-outputs"])
        assert _esperar_m3(lambda: not ponte.mic_no_ar, prazo=0.8)
        assert [p[4] == bt.AUDIO_CONTROL_MIC_ON for p in par.escritos] == [False, True, False]
        ponte.dizer_o_pedido_do_usuario(False)
        time.sleep(0.1)
        dormidas = src.calou
        _gravam(retrato, "este")
        time.sleep(0.2)
        assert (_pedidos_de_ligar(par), src.calou) == (1, dormidas)
    finally:
        ponte.parar()


def test_a_palavra_do_usuario_acorda_a_ponte_que_dorme(par, retrato) -> None:  # type: ignore[no-untyped-def]
    ponte = _ponte_com(par, _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE), "04")
    assert ponte.iniciar()
    try:
        time.sleep(0.05)
        ponte.dizer_o_pedido_do_usuario(True)
        assert _esperar_m3(lambda: _pedidos_de_ligar(par) == 1, prazo=0.5)
    finally:
        ponte.parar()


def test_a_ponte_que_dorme_para_sem_esperar_a_guarda(par, retrato) -> None:  # type: ignore[no-untyped-def]
    ponte = _ponte_com(par, _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE), "05")
    assert ponte.iniciar()
    time.sleep(0.05)
    comeco = time.monotonic()
    ponte.parar()
    assert time.monotonic() - comeco < 0.5


def test_o_controle_que_sai_enquanto_a_ponte_dorme_derruba_a_ponte(par, retrato_morto) -> None:  # type: ignore[no-untyped-def]
    ponte = _ponte_com(par, _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE), "06")
    assert ponte.iniciar()
    try:
        par.controle.close()
        assert _esperar_m3(ponte.terminou_sozinha, prazo=3.0)
    finally:
        ponte.parar()


class _SourceQueDemoraAResponder(_SourceComOuvinte):

    def __init__(self) -> None:
        super().__init__(bt.ESTADO_SEM_OUVINTE)
        self.vezes = 0
        self.segurando = threading.Event()
        self.solta = threading.Event()

    def estado(self) -> str:
        self.vezes += 1
        if self.vezes == 2:
            self.segurando.set()
            self.solta.wait(5.0)
        return self.estado_agora


def test_o_parar_que_chega_enquanto_a_ponte_olha_a_fonte_nao_perde_o_acordar(par, retrato, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(bt, "GUARDA_SEM_OUVINTE_S", 30.0)
    src = _SourceQueDemoraAResponder()
    ponte = _ponte_com(par, src, "07")
    assert ponte.iniciar()
    assert src.segurando.wait(2.0)
    duracao: list[float] = []

    def parar() -> None:
        comeco = time.monotonic()
        ponte.parar()
        duracao.append(time.monotonic() - comeco)

    fio = threading.Thread(target=parar, daemon=True)
    fio.start()
    assert _esperar_m3(ponte._parar_evt.is_set)
    time.sleep(0.1)
    src.solta.set()
    fio.join(5.0)
    assert duracao and duracao[0] < 1.0


def test_o_parar_entre_o_ultimo_olhar_e_o_sono_nao_perde_o_acordar(par, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from hefesto_dualsense4unix.integrations import retrato_do_som

    segurando, solta = threading.Event(), threading.Event()

    class _RetratoQueDemora(retrato_do_som.RetratoDoSom):
        @property
        def vivo(self) -> bool:
            if threading.current_thread().name.startswith("hefesto-btmic-"):
                segurando.set()
                solta.wait(5.0)
            return True

    monkeypatch.setattr(retrato_do_som, "RETRATO", _RetratoQueDemora(ler=lambda argv: None))
    monkeypatch.setattr(bt, "GUARDA_SEM_OUVINTE_S", 30.0)
    ponte = _ponte_com(par, _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE), "0a")
    assert ponte.iniciar()
    assert segurando.wait(2.0)
    duracao: list[float] = []

    def parar() -> None:
        comeco = time.monotonic()
        ponte.parar()
        duracao.append(time.monotonic() - comeco)

    fio = threading.Thread(target=parar, daemon=True)
    fio.start()
    assert _esperar_m3(ponte._parar_evt.is_set)
    time.sleep(0.1)
    solta.set()
    fio.join(5.0)
    assert duracao and duracao[0] < 1.0


def test_o_audio_velho_do_descritor_nao_chega_ao_proximo_ouvinte(par, retrato, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(bt, "GUARDA_SEM_OUVINTE_S", 30.0)
    src = _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE)
    ponte = _ponte_com(par, src, "08")
    assert ponte.iniciar()
    try:
        time.sleep(0.05)
        par.emitir(_report_de_audio(bytes(bt.MIC_OPUS_LEN)))
        par.emitir(_report_de_input(0))
        retrato.mudar()
        assert _esperar_m3(lambda: ponte.estatistica().quadros_input == 1)
        assert src.pcm == []
        src.estado_agora = bt.ESTADO_COM_OUVINTE
        retrato.mudar()
        assert _esperar_m3(lambda: _pedidos_de_ligar(par) == 1)
        assert src.calou and ponte._dec.esqueceu
        par.emitir(_report_de_audio(bytes(bt.MIC_OPUS_LEN)))
        assert _esperar_m3(lambda: len(src.pcm) == 1)
    finally:
        ponte.parar()


def test_o_aviso_que_nao_muda_o_ouvinte_nao_faz_a_ponte_ler(par, retrato, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(bt, "GUARDA_SEM_OUVINTE_S", 30.0)
    ponte = _ponte_com(par, _SourceComOuvinte(bt.ESTADO_SEM_OUVINTE), "09")
    assert ponte.iniciar()
    try:
        time.sleep(0.05)
        par.emitir(_report_de_input(0))
        retrato.acordar()
        time.sleep(0.3)
        assert ponte.estatistica().quadros_input == 0
        retrato.mudar()
        assert _esperar_m3(lambda: ponte.estatistica().quadros_input == 1)
    finally:
        ponte.parar()


class _RunnerFalso:
    def __init__(self, modulos: str = "") -> None:
        self.chamadas: list[list[str]] = []
        self.modulos = modulos

    def __call__(self, argv: list[str]) -> str | None:
        self.chamadas.append(argv)
        if argv == ["pactl", "list", "modules", "short"]:
            return self.modulos
        return ""


class _Filho:
    pid = 4242

    def __init__(self) -> None:
        self.terminado = False

    def poll(self) -> int | None:
        return 0 if self.terminado else None

    def terminate(self) -> None:
        self.terminado = True

    def kill(self) -> None:
        self.terminado = True

    def wait(self, timeout: float | None = None) -> int:
        return 0


class _Lancador:
    def __init__(self, *, cria_a_fifo: bool = True) -> None:
        self.lancados: list[list[str]] = []
        self.filhos: list[_Filho] = []
        self.cria_a_fifo = cria_a_fifo

    def __call__(self, argv: list[str]) -> _Filho:
        self.lancados.append(list(argv))
        if self.cria_a_fifo:
            os.mkfifo(argv[2][: -len(".conf")] + ".fifo")
        self.filhos.append(_Filho())
        return self.filhos[-1]


def _fonte(monkeypatch, tmp_path, nome: str = "hef_teste", modulos: str = ""):  # type: ignore[no-untyped-def]
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(bt.shutil, "which", lambda n: f"/usr/bin/{n}")
    monkeypatch.setattr(bt.SourceVirtualPipeWire, "_abrir_fifo", lambda self: True)
    runner, lancar = _RunnerFalso(modulos=modulos), _Lancador()
    src = bt.SourceVirtualPipeWire(nome=nome, descricao="Teste", runner=runner, lancar=lancar)
    return src, runner, lancar


def test_a_fonte_virtual_nao_carrega_modulo_no_servidor(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    pedidos: list[list[str]] = []
    lancados: list[list[str]] = []

    def runner(argv: list[str]) -> str:
        pedidos.append(list(argv))
        return ""

    def lancar(argv: list[str]) -> _Filho:
        lancados.append(list(argv))
        return _Filho()

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(bt.shutil, "which", lambda nome: f"/usr/bin/{nome}")
    monkeypatch.setattr(bt, "_orfaos_se_o_pactl_responde", lambda fonte: [])
    monkeypatch.setattr(bt, "_ESPERA_PELA_FIFO_S", 0.0)
    monkeypatch.setattr(bt.SourceVirtualPipeWire, "_abrir_fifo", lambda self: True)
    fonte = bt.SourceVirtualPipeWire(nome="hefesto_mic_teste", descricao="Teste", runner=runner, lancar=lancar)
    assert fonte.iniciar()
    assert not any("load-module" in a for a in pedidos)
    assert lancados and lancados[0][:2] == ["pipewire", "-c"]
    with open(lancados[0][2], encoding="utf-8") as arquivo:
        conf = arquivo.read()
    assert "libpipewire-module-pipe-tunnel" in conf and "hefesto_mic_teste" in conf
    fonte.parar()


def test_o_conf_do_filho_leva_o_formato_e_o_nome_do_mic(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    src, _runner, lancar = _fonte(monkeypatch, tmp_path)
    assert src.iniciar() is True
    [[programa, opcao, caminho]] = lancar.lancados
    assert (programa, opcao) == ("pipewire", "-c")
    with open(caminho, encoding="utf-8") as arquivo:
        conf = arquivo.read()
    fifo = caminho[: -len(".conf")] + ".fifo"
    assert caminho.endswith("/hefesto-hef_teste.conf")
    assert "tunnel.mode = source" in conf
    assert f'pipe.filename = "{fifo}"' in conf
    assert f"audio.rate = {bt.MIC_TAXA_HZ} audio.channels = {bt.MIC_CANAIS}" in conf
    assert 'node.name = "hef_teste"' in conf and 'node.description = "Teste"' in conf
    assert f'priority.session = "{bt.PRIORIDADE_SESSAO_DA_PONTE}"' in conf
    assert src.module_id == "4242"
    src.parar()
    assert lancar.filhos[0].terminado
    assert not os.path.exists(caminho) and not os.path.exists(fifo)


_MODULOS_COM_ORFAO = (
    "536870912\tmodule-null-sink\tsink_name=hefesto_som_0000f0\t\n"
    "536870919\tmodule-pipe-source\tsource_name=hefesto_mic_0000f0"
    " file=/run/user/1000/hefesto-hefesto_mic_0000f0.fifo format=s16le"
    " rate=48000 channels=1 source_properties=\"device.description='Microfone"
    " DualSense BT' priority.session=1500\"\t\n"
    "536870920\tmodule-pipe-source\tsource_name=hefesto_mic_c311f01"
    " file=/tmp/outro.fifo format=s16le rate=48000 channels=1\t\n"
)


def test_o_modulo_antigo_com_o_mesmo_nome_e_derrubado_antes_do_filho(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    src, runner, lancar = _fonte(monkeypatch, tmp_path, "hefesto_mic_0000f0", _MODULOS_COM_ORFAO)
    assert src.iniciar() is True
    assert ["pactl", "unload-module", "536870919"] in runner.chamadas
    assert ["pactl", "unload-module", "536870920"] not in runner.chamadas
    assert ["pactl", "unload-module", "536870912"] not in runner.chamadas
    assert len(lancar.lancados) == 1
    src.parar()


def test_o_filho_orfao_so_morre_sem_pai_do_hefesto(tmp_path) -> None:  # type: ignore[no-untyped-def]
    conf = "/run/user/1000/hefesto-hefesto_mic_0000f0.conf"

    def processo(pid: int, pai: int, argv: list[str]) -> None:
        pasta = tmp_path / str(pid)
        pasta.mkdir()
        (pasta / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
        (pasta / "stat").write_text(f"{pid} (x y) S {pai} 1 1\n", encoding="utf-8")

    processo(10, 1, ["/usr/lib/systemd/systemd", "--user"])
    processo(20, 1, ["python3", "-m", "hefesto_dualsense4unix", "daemon"])
    processo(30, 10, ["/usr/bin/pipewire", "-c", conf])
    processo(31, 20, ["pipewire", "-c", conf])
    processo(32, 10, ["pipewire", "-c", conf + ".outro"])
    processo(33, os.getpid(), ["pipewire", "-c", conf])
    assert bt.filhos_orfaos(conf, raiz=tmp_path) == [30]


def test_o_filho_que_morre_renasce_com_espera_que_dobra(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    relogio = [1000.0]
    monkeypatch.setattr(bt.time, "monotonic", lambda: relogio[0])
    src, _runner, lancar = _fonte(monkeypatch, tmp_path)
    runner_fontes = "1\thef_teste\tPipeWire\ts16le 1ch 48000Hz\tIDLE"
    monkeypatch.setattr(src, "runner", lambda argv: runner_fontes)
    assert src.iniciar() is True
    assert src.no_ar() is True
    lancar.filhos[-1].terminado = True
    assert src.no_ar() is False
    esperas = []
    for _ in range(6):
        assert src.renascer() is True
        lancar.filhos[-1].terminado = True
        assert src.renascer() is False
        esperas.append(src._proxima - relogio[0])
        relogio[0] = src._proxima
    assert esperas == [5.0, 10.0, 20.0, 40.0, 60.0, 60.0]
    relogio[0] += 2 * bt.RECUO_TETO_S + 1
    assert src.renascer() is True
    assert src._proxima - relogio[0] == 5.0
    src.parar()


def test_o_filho_que_morre_sozinho_fica_no_diario_uma_vez_com_o_codigo(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    from structlog.testing import capture_logs

    relogio = [1000.0]
    monkeypatch.setattr(bt.time, "monotonic", lambda: relogio[0])
    src, _runner, lancar = _fonte(monkeypatch, tmp_path)
    monkeypatch.setattr(src, "runner", lambda argv: "1\thef_teste\tPipeWire\ts16le 1ch 48000Hz\tIDLE")
    assert src.iniciar() is True
    relogio[0] += 2.5
    lancar.filhos[-1].terminado = True
    with capture_logs() as linhas:
        assert src.no_ar() is False
        assert src.no_ar() is False
    mortes = [linha for linha in linhas if linha["event"] == "bt_mic_filho_morreu"]
    assert [(m["rc"], m["viveu_s"], m["log_level"]) for m in mortes] == [(0, 2.5, "warning")]
    src.parar()


def test_o_filho_de_verdade_que_cai_antes_do_piso_e_colhido_e_renasce(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    import subprocess
    import sys

    from structlog.testing import capture_logs

    src, _runner, _lancar = _fonte(monkeypatch, tmp_path)
    monkeypatch.setattr(src, "runner", lambda argv: "1\thef_teste\tPipeWire\ts16le 1ch 48000Hz\tIDLE")
    filhos: list[subprocess.Popen[bytes]] = []

    def lancar(argv: list[str]) -> subprocess.Popen[bytes]:
        os.mkfifo(argv[2][: -len(".conf")] + ".fifo")
        filhos.append(subprocess.Popen([sys.executable, "-c", "import sys; sys.exit(7)"]))
        return filhos[-1]

    src._lancar = lancar
    assert src.iniciar() is True
    pid = filhos[0].pid
    estado = Path(f"/proc/{pid}/stat")
    prazo = time.monotonic() + 5
    while estado.exists() and estado.read_text().rsplit(")", 1)[1].split()[0] != "Z":
        assert time.monotonic() < prazo
        time.sleep(0.01)
    with capture_logs() as linhas:
        assert src.no_ar() is False
    assert not estado.exists()
    assert [(m["rc"], m["log_level"]) for m in linhas if m["event"] == "bt_mic_filho_morreu"] == [(7, "warning")]
    assert src.renascer() is True
    assert len(filhos) == 2 and src._processo is filhos[1]
    src.parar()
    assert filhos[1].poll() is not None


def test_o_no_que_ainda_nao_apareceu_e_a_espera_nao_contam_como_sumico(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    relogio = [1000.0]
    monkeypatch.setattr(bt.time, "monotonic", lambda: relogio[0])
    src, _runner, lancar = _fonte(monkeypatch, tmp_path)
    monkeypatch.setattr(src, "runner", lambda argv: "")
    assert src.iniciar() is True
    assert src.no_ar() is None
    relogio[0] += bt.RECUO_PISO_S
    assert src.no_ar() is False
    assert src.renascer() is True
    lancar.filhos[-1].terminado = True
    assert src.no_ar() is None
    assert len(lancar.lancados) == 2
    relogio[0] = src._proxima
    assert src.no_ar() is False
    assert src.renascer() is True
    src.parar()


def test_o_filho_orfao_morre_pelo_pid_antes_de_o_novo_nascer(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    src, _runner, _lancar = _fonte(monkeypatch, tmp_path)
    passos: list[object] = []
    vivos = {777}
    monkeypatch.setattr(bt, "filhos_orfaos", lambda conf: sorted(vivos) if conf.endswith("/hefesto-hef_teste.conf") else [])
    monkeypatch.setattr(bt.os, "kill", lambda pid, sinal: (passos.append((pid, sinal)), vivos.discard(pid)))
    lancar_de_antes = src._lancar
    src._lancar = lambda argv: (passos.append("filho"), lancar_de_antes(argv))[1]
    assert src.iniciar() is True
    assert passos == [(777, bt.signal.SIGTERM), "filho"]
    src.parar()


def _orfao_que_sai_devagar(monkeypatch, src, lancar, *, ouve_o_term: bool = True):  # type: ignore[no-untyped-def]
    fifo = Path(src._caminho_do_fifo())
    os.mkfifo(fifo)
    vivos, sinais, passos = {777}, [], []
    monkeypatch.setattr(bt, "filhos_orfaos", lambda conf: sorted(vivos))
    monkeypatch.setattr(bt.os, "kill", lambda pid, sinal: sinais.append((pid, sinal)))

    def o_tempo_passa(_segundos: float = 0.0) -> None:
        if not vivos or not sinais or (not ouve_o_term and sinais[-1][1] != bt.signal.SIGKILL):
            return
        vivos.clear()
        passos.append("órfão saiu")
        if sinais[-1][1] == bt.signal.SIGTERM:
            fifo.unlink(missing_ok=True)

    def o_filho_novo_nasce(argv: list[str]) -> _Filho:
        passos.append("filho")
        filho = lancar(argv)
        o_tempo_passa()
        return filho

    monkeypatch.setattr(bt.time, "sleep", o_tempo_passa)
    src._lancar = o_filho_novo_nasce
    return fifo, sinais, passos


def test_o_orfao_que_sai_devagar_nao_apaga_a_fifo_do_filho_novo(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    src, _runner, lancar = _fonte(monkeypatch, tmp_path)
    fifo, sinais, passos = _orfao_que_sai_devagar(monkeypatch, src, lancar)
    assert src.iniciar() is True
    assert passos == ["órfão saiu", "filho"]
    assert fifo.exists()
    assert sinais == [(777, bt.signal.SIGTERM)]
    src.parar()


def test_o_orfao_que_nao_ouve_o_term_leva_o_kill_antes_do_filho_novo(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(bt, "_ESPERA_PELO_ORFAO_S", 0.1)
    src, _runner, lancar = _fonte(monkeypatch, tmp_path)
    fifo, sinais, passos = _orfao_que_sai_devagar(monkeypatch, src, lancar, ouve_o_term=False)
    assert src.iniciar() is True
    assert sinais == [(777, bt.signal.SIGTERM), (777, bt.signal.SIGKILL)]
    assert passos == ["órfão saiu", "filho"]
    assert fifo.exists()
    src.parar()


def test_o_filho_que_nao_sobe_nao_deixa_resto(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    src, _runner, _lancar = _fonte(monkeypatch, tmp_path)

    def nao_sobe(argv: list[str]) -> _Filho:
        raise FileNotFoundError(argv[0])

    src._lancar = nao_sobe
    assert src.iniciar() is False
    assert src.module_id is None
    assert list(tmp_path.rglob("hefesto-hef_teste.*")) == []


def test_a_fifo_que_ainda_nao_tem_leitor_espera_o_filho_abrir(monkeypatch, tmp_path) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(bt.shutil, "which", lambda n: f"/usr/bin/{n}")
    lancar, leitores = _Lancador(), []
    src = bt.SourceVirtualPipeWire(nome="hef_teste", descricao="Teste", runner=_RunnerFalso(), lancar=lancar)

    def o_filho_abre_a_leitura(_segundos: float) -> None:
        if not leitores:
            fifo = lancar.lancados[0][2][: -len(".conf")] + ".fifo"
            leitores.append(os.open(fifo, os.O_RDONLY | os.O_NONBLOCK))

    monkeypatch.setattr(bt.time, "sleep", o_filho_abre_a_leitura)
    try:
        assert src.iniciar() is True
        assert src.escrever(b"\0\0") is True
    finally:
        src.parar()
        for fd in leitores:
            os.close(fd)


def test_o_conf_guarda_o_acento_do_nome_sem_escape() -> None:
    conf = bt.conf_da_fonte("hef_teste", "/run/é.fifo", 48000, 1, bt.propriedades_da_source("Microfone do Zé"))
    assert 'node.description = "Microfone do Zé"' in conf
    assert 'pipe.filename = "/run/é.fifo"' in conf


def test_source_sem_pactl_nao_tenta_nada(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(bt.shutil, "which", lambda _n: None)
    runner, lancar = _RunnerFalso(), _Lancador()
    src = bt.SourceVirtualPipeWire(nome="hef_teste", descricao="Teste", runner=runner, lancar=lancar)
    assert src.iniciar() is False
    assert runner.chamadas == []
    assert lancar.lancados == []


def test_escrita_no_fifo_nunca_bloqueia(tmp_path) -> None:  # type: ignore[no-untyped-def]
    fifo = tmp_path / "f"
    os.mkfifo(fifo)
    leitor = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
    try:
        src = bt.SourceVirtualPipeWire(nome="hef_teste", descricao="Teste")
        src._fifo = str(fifo)
        assert src.escrever(b"\x00" * 64) is True
        for _ in range(4096):
            src.escrever(b"\x00" * 4096)
        assert src.descartes > 0
        src.parar()
    finally:
        os.close(leitor)


CANAL_CRU = "hefesto_mic_aabbcc000001"


O_FILTRO = microfone_filtrado.entrada_do_filtro(CANAL_CRU)


NA_VOZ = "jogo-na-voz"


def _servidor(*, voz: str | None, ouvem: tuple[tuple[str, bool], ...], cru: str = "RUNNING"):  # type: ignore[no-untyped-def]
    def pactl(argv: list[str]) -> str:
        if pj.e_lista_json(argv, "source-outputs"):
            return pj.texto(*(
                pj.fluxo(90 + i, 9 if nome == NA_VOZ else 7, tipo="source", corked=pausado, props={"node.name": nome})
                for i, (nome, pausado) in enumerate(ouvem)
            ), pj.fluxo(99, 8, tipo="source", props={"node.name": "outra-fonte"}))
        linhas = [f"7\t{CANAL_CRU}\tPipeWire\ts16le 1ch 48000Hz\t{cru}"]
        if voz is not None:
            nome = microfone_filtrado.nome_da_voz(CANAL_CRU)
            linhas.append(f"9\t{nome}\tPipeWire\tfloat32le 1ch 48000Hz\t{voz}")
        return "\n".join(linhas)

    return pactl


@pytest.mark.parametrize(("voz", "ouvem", "liga"), [
    ("IDLE", ((O_FILTRO, False),), False),
    ("SUSPENDED", ((O_FILTRO, False), ("jogo", True)), False),
    ("RUNNING", ((O_FILTRO, False), (NA_VOZ, False)), True),
    ("RUNNING", ((O_FILTRO, False),), False),
    ("RUNNING", ((O_FILTRO, False), (NA_VOZ, True)), False),
    ("RUNNING", ((O_FILTRO, False), (microfone_filtrado.escoadouro_da_voz(CANAL_CRU), False)), False),
    ("IDLE", ((O_FILTRO, False), ("jogo", False)), True),
    (None, (("jogo", False),), True),
    ("IDLE", (), True),
])
def test_o_filtro_da_casa_sozinho_nao_liga_o_microfone_pelo_radio(
    voz: str | None, ouvem: tuple[tuple[str, bool], ...], liga: bool
) -> None:
    source = bt.SourceVirtualPipeWire(
        nome=CANAL_CRU, descricao="Teste", runner=_servidor(voz=voz, ouvem=ouvem))
    source._processo = _Filho()
    ponte = bt.PonteMicBluetooth(
        bt.NoDualSenseBT(caminho="/dev/null", uniq="aa:bb:cc:00:00:01", produto=0x0CE6),
        source=source)
    assert ponte._talvez_seguir_a_source(agora=10.0) is liga


def test_quem_ja_abriu_o_microfone_conta_com_a_fonte_ainda_parada() -> None:
    for ouvem, estado in (((("jogo", False),), bt.ESTADO_COM_OUVINTE), ((("jogo", True),), "IDLE"),
                          (((O_FILTRO, False),), "IDLE")):
        source = bt.SourceVirtualPipeWire(
            nome=CANAL_CRU, descricao="Teste", runner=_servidor(voz="IDLE", ouvem=ouvem, cru="IDLE"))
        source._processo = _Filho()
        assert source.estado() == estado


class _FilhoQueGuarda:
    ANEL = 4 << 20

    def __init__(self, fifo: Path) -> None:
        os.mkfifo(fifo)
        self.fd = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
        self.anel = bytearray()
        self.fim = threading.Event()
        self.fio = threading.Thread(target=self._ler, daemon=True)
        self.fio.start()

    def _ler(self) -> None:
        while not self.fim.is_set():
            with contextlib.suppress(BlockingIOError):
                self.anel += os.read(self.fd, 1 << 20)
                del self.anel[:-self.ANEL]
            time.sleep(0.0005)

    def dormir(self) -> None:
        self.fim.set()
        self.fio.join()

    def acordar(self) -> None:
        self.fim.clear()
        self.fio = threading.Thread(target=self._ler, daemon=True)
        self.fio.start()

    def no_cano(self) -> bytes:
        dado = os.read(self.fd, 1 << 20)
        self.anel += dado
        return dado

    def ouviria(self, voz: bytes) -> int:
        time.sleep(0.03)
        return bytes(self.anel).count(voz)

    def fechar(self) -> None:
        self.fim.set()
        self.fio.join()
        os.close(self.fd)


class _MesaDeOuvintes:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, pasta: Path) -> None:
        from hefesto_dualsense4unix.integrations import retrato_do_som

        self.ouvem: list[int] = []
        self.quem = ""
        self.nomes = [f"mic{i}" for i in range(4)]
        self.retrato = retrato_do_som.RetratoDoSom(ler=self._ler)
        self.retrato.reler(["sources", "source-outputs"])
        self.retrato.assumir(None)
        monkeypatch.setattr(retrato_do_som, "RETRATO", self.retrato)
        self.filhos = [_FilhoQueGuarda(pasta / f"{i}.fifo") for i in range(4)]
        self.fontes = []
        for i in range(4):
            fonte = bt.SourceVirtualPipeWire(nome=f"mic{i}", descricao=f"P{i + 1}")
            fonte._processo, fonte._fifo = _Filho(), str(pasta / f"{i}.fifo")
            self.fontes.append(fonte)

    def _ler(self, argv: list[str]) -> str | None:
        if pj.e_lista_json(argv, "sources"):
            return pj.texto(*(pj.no(i, self.nomes[i], estado="RUNNING" if i in self.ouvem else "IDLE")
                              for i in range(4)))
        if pj.e_lista_json(argv, "source-outputs"):
            return pj.texto(*(pj.fluxo(50 + n, i, tipo="source", props={"node.name": self.quem})
                              for n, i in enumerate(self.ouvem)))
        return None

    def chega(self, alvo: int, *, quem: str = "") -> None:
        self.ouvem, self.quem = [alvo], quem
        assert self.retrato.chegou_aviso("source-outputs", novo=True, qual="50")
        self.retrato.ver_de_quem_gravam()

    def mudar(self, *ouvem: int, demora_s: float = 0.0, fala: Any = None) -> None:
        self.ouvem = list(ouvem)
        self.retrato.chegou_aviso("source-outputs")
        fim = time.monotonic() + demora_s
        while time.monotonic() < fim:
            fala()
            time.sleep(0.01)
        self.retrato.reler(["sources", "source-outputs"])

    def fechar(self) -> None:
        for fonte, filho in zip(self.fontes, self.filhos, strict=True):
            fonte.parar()
            filho.fechar()


@pytest.fixture()
def ouvintes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):  # type: ignore[no-untyped-def]
    mesa = _MesaDeOuvintes(monkeypatch, tmp_path)
    yield mesa
    mesa.fechar()


VELHA, NOVA = b"\x11", b"\x22"
QUADRO = bt.MIC_AMOSTRAS_POR_QUADRO * 2


@pytest.mark.parametrize("lugar", range(4))
def test_quem_abre_depois_nao_ouve_o_que_foi_dito_antes(ouvintes, lugar) -> None:  # type: ignore[no-untyped-def]
    fonte, filho = ouvintes.fontes[lugar], ouvintes.filhos[lugar]
    outro = (lugar + 1) % 4
    ouvintes.mudar(lugar, outro)
    for _ in range(20):
        assert fonte.escrever(VELHA * QUADRO)
        assert ouvintes.fontes[outro].escrever(VELHA * QUADRO)
        time.sleep(0.002)
    assert filho.ouviria(VELHA) == 20 * QUADRO
    ouvintes.mudar(outro)
    for _ in range(20):
        assert not fonte.escrever(VELHA * QUADRO)
        assert ouvintes.fontes[outro].escrever(VELHA * QUADRO)
        time.sleep(0.002)
    assert filho.ouviria(VELHA) == 0
    assert ouvintes.filhos[outro].ouviria(VELHA) == 40 * QUADRO
    ouvintes.mudar(outro, lugar, demora_s=0.12, fala=lambda: fonte.escrever(NOVA * QUADRO))
    assert fonte.escrever(NOVA * QUADRO)
    assert filho.ouviria(VELHA) == 0
    assert filho.ouviria(NOVA) >= 4 * QUADRO


class _DecodadorQueRepete(_DecodadorFalso):
    def decodificar(self, quadro: bytes) -> bytes:
        self.quadros.append(quadro)
        return quadro[:1] * QUADRO


def test_o_microfone_ligado_que_ninguem_ouve_nao_decodifica_e_quem_chega_ouve_do_comeco(ouvintes, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    ouvintes.mudar()
    leitura, escrita = os.pipe()
    dec = _DecodadorQueRepete()
    no = bt.NoDualSenseBT(caminho="/dev/hidraw10", uniq="aa:bb:cc:00:00:10", produto=0x0CE6)
    ponte = bt.PonteMicBluetooth(no, opener=lambda _c: leitura, decodificador=dec, source=ouvintes.fontes[0])
    lidas, ler = [], ponte._ler_os_relatos
    ponte._ler_os_relatos = lambda fd: lidas.append(fd) or ler(fd)  # type: ignore[method-assign]
    ditas = itertools.count(1)

    def falar(byte: int) -> None:
        os.write(escrita, 5 * _report_de_input(bt.STATUS_FONE_PLUGADO)
                 + _report_de_audio(bytes([byte]) * bt.MIC_OPUS_LEN))

    ponte.dizer_o_pedido_do_usuario(True)
    assert ponte.iniciar()
    try:
        for _ in range(100):
            falar(200)
            time.sleep(0.01)
        assert _esperar_m3(lambda: ponte.estatistica().quadros_input == 500)
        visto = ponte.estatistica()
        assert (visto.quadros_audio, visto.mudo, visto.fone_plugado) == (100, False, True)
        assert dec.quadros == [] and len(lidas) < 60 and visto.rearmes == 0
        ouvintes.mudar(0, demora_s=0.2, fala=lambda: falar(next(ditas)))
        for _ in range(20):
            falar(next(ditas))
            time.sleep(0.01)
        total = next(ditas) - 1
        assert _esperar_m3(lambda: ouvintes.filhos[0].ouviria(bytes([total])) == QUADRO)
        ouvidas = bytes(ouvintes.filhos[0].anel).replace(b"\0", b"")
        assert ouvidas[0] <= 8 and dec.esqueceu == 1
        assert ouvidas == b"".join(bytes([n]) * QUADRO for n in range(ouvidas[0], total + 1))
        ouvintes.mudar()
        assert _esperar_m3(lambda: ponte._source._calada)
        ate_aqui = len(dec.quadros)
        falar(200)
        assert _esperar_m3(lambda: ponte.estatistica().quadros_audio == 101 + total)
        assert len(dec.quadros) == ate_aqui
        monkeypatch.setattr(bt, "_REARME_S", 0.1)
        assert _esperar_m3(lambda: ponte.estatistica().rearmes == 1)
    finally:
        ponte.parar()
        os.close(escrita)


def test_a_voz_nao_espera_o_servidor_de_som_responder(ouvintes, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    ouvintes.mudar(0, 1, 2, 3)
    assert all(fonte.escrever(VELHA * QUADRO) for fonte in ouvintes.fontes)
    perguntas: list[list[str]] = []
    monkeypatch.setattr(ouvintes.retrato, "_ler_injetado", perguntas.append)
    ouvintes.retrato.escreveu(["pactl", "load-module", "module-pipe-source"])
    ouvintes.retrato._avisar()
    assert all(fonte.escrever(NOVA * QUADRO) for fonte in ouvintes.fontes)
    assert perguntas == []


def test_a_lista_velha_do_som_nao_fica_no_lugar_da_que_chegou(ouvintes, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    ouvintes.mudar(0, 1, 2, 3)
    ler, saem = ouvintes.retrato._ja_analisado, [()]

    def saem_no_meio(tipo: str) -> Any:
        if saem:
            ouvintes.mudar(*saem.pop())
        return ler(tipo)

    monkeypatch.setattr(ouvintes.retrato, "_ja_analisado", saem_no_meio)
    ouvintes.fontes[0].estado()
    assert not saem and [fonte.estado() for fonte in ouvintes.fontes] == ["IDLE"] * 4


@pytest.fixture()
def cota_cheia(monkeypatch: pytest.MonkeyPatch) -> None:
    medir = bt._medir_o_cano
    monkeypatch.setattr(bt, "_medir_o_cano", lambda fd, tamanho: medir(fd, min(tamanho, 8192)))


@pytest.mark.parametrize("lugar", range(4))
def test_com_a_cota_de_canos_cheia_a_voz_velha_tambem_sai(ouvintes, cota_cheia, lugar) -> None:  # type: ignore[no-untyped-def]
    test_quem_abre_depois_nao_ouve_o_que_foi_dito_antes(ouvintes, lugar)


def test_com_a_cota_de_canos_cheia_quem_chega_ouve_so_a_fala_nova(ouvintes, cota_cheia, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    test_quem_chega_ouve_ja_no_aviso_sem_esperar_a_releitura(ouvintes, monkeypatch)


@pytest.mark.parametrize("lugar", range(4))
def test_o_filho_que_dorme_acorda_lavado_antes_de_ouvir_a_fala_nova(ouvintes, lugar) -> None:  # type: ignore[no-untyped-def]
    fonte, filho = ouvintes.fontes[lugar], ouvintes.filhos[lugar]
    processo = fonte._processo
    ouvintes.mudar(lugar)
    assert fonte.escrever(VELHA * QUADRO)
    assert filho.ouviria(VELHA) == QUADRO
    filho.dormir()
    assert fonte.escrever(VELHA * QUADRO)
    ouvintes.mudar()
    assert not fonte.escrever(VELHA * QUADRO)
    assert VELHA not in filho.no_cano()
    ouvintes.mudar(lugar)
    assert not fonte.escrever(NOVA * QUADRO)
    filho.acordar()
    fim = time.monotonic() + 5
    while not fonte.escrever(NOVA * QUADRO) and time.monotonic() < fim:
        assert filho.ouviria(NOVA) == 0
    assert filho.ouviria(VELHA) == 0
    assert filho.ouviria(NOVA) >= QUADRO
    assert fonte._processo is processo and not processo.terminado


def test_o_cano_que_cai_com_o_filho_vivo_nao_perdoa_a_lavagem(ouvintes) -> None:  # type: ignore[no-untyped-def]
    fonte, filho = ouvintes.fontes[0], ouvintes.filhos[0]
    ouvintes.mudar(0)
    assert fonte.escrever(VELHA * QUADRO)
    assert filho.ouviria(VELHA) == QUADRO
    fonte._perder_a_fifo()
    ouvintes.mudar()
    fonte.calar()
    assert filho.ouviria(VELHA) == 0


def test_o_segundo_ouvinte_e_o_som_sem_retrato_nao_perdem_nada(ouvintes) -> None:  # type: ignore[no-untyped-def]
    fonte, filho = ouvintes.fontes[0], ouvintes.filhos[0]
    for ouvem in ((0,), (0, 0), (0,)):
        ouvintes.mudar(*ouvem)
        for _ in range(10):
            assert fonte.escrever(NOVA * QUADRO)
            time.sleep(0.002)
    ouvintes.mudar()
    ouvintes.retrato.soltar()
    assert fonte.escrever(NOVA * QUADRO)
    assert filho.ouviria(NOVA) == 31 * QUADRO


def test_quem_volta_sem_aviso_ouve_so_o_quadro_da_hora(ouvintes) -> None:  # type: ignore[no-untyped-def]
    fonte, filho = ouvintes.fontes[0], ouvintes.filhos[0]
    ouvintes.mudar()
    for _ in range(20):
        fonte.escrever(VELHA * QUADRO)
    ouvintes.ouvem = [0]
    ouvintes.retrato.reler(["sources"])
    assert fonte.escrever(NOVA * QUADRO)
    assert (filho.ouviria(VELHA), filho.ouviria(NOVA)) == (0, QUADRO)


def test_quem_chega_ouve_ja_no_aviso_sem_esperar_a_releitura(ouvintes, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    escoou: list[str] = []
    monkeypatch.setattr(microfone_filtrado, "escoar", lambda canal: escoou.append(canal))
    fonte, filho, retrato = ouvintes.fontes[0], ouvintes.filhos[0], ouvintes.retrato
    ouvintes.mudar()
    for _ in range(20):
        assert not fonte.escrever(VELHA * QUADRO)
    assert retrato.chegou_aviso("source-outputs", novo=True, qual="50")
    assert not fonte.escrever(VELHA * QUADRO)
    time.sleep(bt._DITO_ANTES_DE_CHEGAR_S + 0.01)
    assert not fonte.escrever(NOVA * QUADRO)
    ouvintes.ouvem = [0]
    retrato.ver_de_quem_gravam()
    assert fonte.escrever(NOVA * QUADRO)
    assert (filho.ouviria(VELHA), filho.ouviria(NOVA)) == (0, 2 * QUADRO)
    ouvintes.ouvem = []
    retrato.reler(["source-outputs"])
    assert not fonte.escrever(NOVA * QUADRO)
    assert (filho.ouviria(NOVA), escoou) == (0, [])


def test_quem_chega_so_acorda_o_microfone_de_que_grava_e_o_produto_nao_conta(ouvintes) -> None:  # type: ignore[no-untyped-def]
    fontes, retrato = ouvintes.fontes, ouvintes.retrato
    for lugar, fonte in enumerate(fontes):
        fonte.nome = f"hefesto_mic_aabbcc{lugar:06x}"
    ouvintes.nomes = [f.nome for f in fontes]
    retrato.reler(["sources"])
    for alvo in range(4):
        ouvintes.chega(alvo)
        assert [f.quem_chega() is not None for f in fontes] == [n == alvo for n in range(4)]
        retrato.reler(["source-outputs"])
        assert not any(f.quem_chega() for f in fontes)
    ouvintes.chega(99)
    assert not any(f.quem_chega() for f in fontes)
    for quem in (microfone_filtrado.entrada_do_filtro, microfone_filtrado.escoadouro_da_voz):
        retrato.reler(["source-outputs"])
        ouvintes.chega(2, quem=quem(fontes[2].nome))
        assert not any(f.quem_chega() for f in fontes)


def test_as_leituras_de_fundo_usam_o_retrato_e_nao_esperam_o_servidor_de_som(ouvintes, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from hefesto_dualsense4unix.integrations import retrato_do_som

    mesa = [f"aa:bb:cc:00:00:0{n}" for n in range(4)]
    retrato, perguntas, mudo = ouvintes.retrato, [], [False]

    def ler(argv: list[str]) -> str | None:
        perguntas.append(argv)
        if argv[-1] == "info":
            return "Default Sink: fone\nDefault Source: hefesto_mic_aabbcc000002\n"
        if pj.e_lista_json(argv, "sinks"):
            return pj.texto(pj.no(9, "fone"))
        if pj.e_lista_json(argv, "sources"):
            return pj.texto(*(pj.no(i, f"hefesto_mic_aabbcc00000{i}", mudo=mudo[0]) for i in range(4)))
        return ouvintes._ler(argv)

    monkeypatch.setattr(retrato, "_ler_injetado", ler)
    monkeypatch.setattr(luz.importlib, "import_module", lambda _nome: qom)
    monkeypatch.setattr(luz, "NOME_DE_QUEM_OUVE", "quem_ouve_agora")
    ouvintes.ouvem = [2]
    retrato.reler(["server", "sinks", "sources", "source-outputs"])
    leituras = {
        "canal": lambda: hotkey._ler_o_canal(mesa[2])["canal_mudo"],
        "quem ouve": lambda: sorted(u for u, quem in (luz._quem_ouve(mesa, {}) or {}).items() if quem),
        "fontes": lambda: sorted(luz._fontes_cruas_para(mesa, mesa)),
        "saída": lambda: hotkey._a_saida_muda_do_retrato(mesa[2], tuple(mesa)),
    }
    antes = {nome: ler_de_novo() for nome, ler_de_novo in leituras.items()}
    assert (antes["canal"], antes["quem ouve"], antes["fontes"]) == (False, [mesa[2]], mesa)
    for nome, ler_de_novo in leituras.items():
        for escrita in ("set-source-mute", "set-sink-mute", "load-module"):
            retrato.escreveu(["pactl", escrita, "x", "1"])
        perguntas.clear()
        assert (nome, ler_de_novo(), perguntas) == (nome, antes[nome], [])
    mudo[0] = True
    assert hotkey._ler_o_canal(mesa[2])["canal_mudo"] is False
    retrato.reler(["sources"])
    assert hotkey._ler_o_canal(mesa[2])["canal_mudo"] is True
    retrato.escreveu(["pactl", "set-source-mute", "x", "0"])
    mudo[0] = False
    assert hotkey._fonte_esta_muda("hefesto_mic_aabbcc000002") is False
    retrato.escreveu(["pactl", "set-source-mute", "x", "1"])
    mudo[0] = True
    assert hotkey._ler_o_canal(mesa[2])["canal_mudo"] is False
    monkeypatch.setattr(retrato_do_som, "ESPERA_DO_AVISO_S", 0.0)
    assert hotkey._ler_o_canal(mesa[2])["canal_mudo"] is True
    perguntas.clear()
    assert (hotkey._ler_o_canal(mesa[2])["canal_mudo"], perguntas) == (True, [])


def test_a_releitura_que_falha_nao_deixa_quem_chegou_mudo(ouvintes, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    fonte, retrato = ouvintes.fontes[0], ouvintes.retrato
    ouvintes.mudar()
    fonte.escrever(VELHA * QUADRO)
    monkeypatch.setattr(retrato, "_ler_injetado", lambda argv: None)
    ouvintes.chega(0)
    ouvintes.ouvem = []
    retrato.reler(["source-outputs"])
    time.sleep(bt._DITO_ANTES_DE_CHEGAR_S + 0.01)
    assert fonte.escrever(NOVA * QUADRO)
    monkeypatch.setattr(retrato, "_ler_injetado", ouvintes._ler)
    monkeypatch.setattr(f"{type(retrato).__module__}.INTERVALO_DA_DUVIDA_S", 0.0)
    assert retrato.fluxos("source-outputs") == ()
    assert not fonte.escrever(NOVA * QUADRO)


def test_a_hora_de_quem_chega_e_a_do_aviso_do_servidor(ouvintes, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from hefesto_dualsense4unix.daemon.subsystems import ouvinte_do_som

    async def linhas():  # type: ignore[no-untyped-def]
        yield b"Event 'new' on source-output #50\n"
        yield b"Event 'remove' on source-output #50\n"
        await asyncio.sleep(0.05)

    async def escuta() -> Any:
        return SimpleNamespace(stdout=linhas(), kill=lambda: None, wait=padrao)

    async def padrao() -> Any:
        return SimpleNamespace(saida=None, entrada=None)

    monkeypatch.setattr(ouvinte_do_som.porta_do_som, "abrir_a_escuta_do_som", escuta)
    monkeypatch.setattr(ouvinte_do_som, "ler_o_padrao", padrao)
    monkeypatch.setattr(ouvinte_do_som, "_publicar", lambda *_a: padrao())
    novos: list[tuple[bool, str]] = []
    chegou, vistos = ouvintes.retrato.chegou_aviso, threading.Event()
    monkeypatch.setattr(ouvintes.retrato, "chegou_aviso", lambda tipo, *, novo, qual: (
        novos.append((novo, qual)) or chegou(tipo, novo=novo, qual=qual)))
    monkeypatch.setattr(ouvintes.retrato, "ver_de_quem_gravam", vistos.set)
    antes = time.monotonic()
    asyncio.run(ouvinte_do_som._uma_volta(SimpleNamespace()))
    assert ouvintes.retrato.avisado_em("source-outputs") >= antes
    assert novos == [(True, "50"), (False, "50")]
    assert vistos.wait(1.0)


def test_o_filtro_de_voz_escoa_o_que_guardou_de_quem_saiu(ouvintes, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    lancados: list[list[str]] = []
    fonte = ouvintes.fontes[0]
    fonte.nome = CANAL_CRU
    filtro = microfone_filtrado._Filtro(CANAL_CRU, "voz", "P1", "", _Filho(), nasceu=-9.0)
    monkeypatch.setattr(microfone_filtrado, "_DE_PE", {"p1": filtro})
    monkeypatch.setattr(microfone_filtrado, "_lancar_processo",
                        lambda argv: lancados.append(argv) or _Filho())
    fonte.calar()
    assert lancados == []
    ouvintes.retrato.soltar()
    fonte.escrever(NOVA * QUADRO)
    fonte.calar()
    fonte.calar()
    assert len(lancados) == 1
    assert f"--device={microfone_filtrado.nome_da_voz(CANAL_CRU)}" in lancados[0]
    assert not any("dont-fallback" in a for a in lancados[0])


def test_o_filho_segue_lendo_o_cano_sem_ninguem_ouvindo() -> None:
    assert "node.pause-on-idle = false" in bt.conf_da_fonte(
        nome="n", fifo="/f", taxa_hz=48000, canais=1, propriedades={})


class _PonteFalsa:
    def __init__(self, no: bt.NoDualSenseBT, *, sobe: bool = True) -> None:
        self.no = no
        self.sobe = sobe
        self.parada = False

    def iniciar(self) -> bool:
        return self.sobe

    def parar(self) -> None:
        self.parada = True


def _no(caminho: str) -> bt.NoDualSenseBT:
    return bt.NoDualSenseBT(caminho=caminho, uniq="aa:bb:cc:dd:ee:ff", produto=0x0CE6)


def test_gerenciador_sobe_uma_ponte_por_controle() -> None:
    g = bt.GerenciadorMicBluetooth(fabrica=_PonteFalsa)
    g.reconciliar([_no("/dev/hidraw6"), _no("/dev/hidraw7")])
    assert sorted(g.pontes) == ["/dev/hidraw6", "/dev/hidraw7"]


def test_gerenciador_e_idempotente() -> None:
    g = bt.GerenciadorMicBluetooth(fabrica=_PonteFalsa)
    g.reconciliar([_no("/dev/hidraw6")])
    primeira = g.pontes["/dev/hidraw6"]
    g.reconciliar([_no("/dev/hidraw6")])
    assert g.pontes["/dev/hidraw6"] is primeira


def test_gerenciador_derruba_a_ponte_do_controle_que_sumiu() -> None:
    g = bt.GerenciadorMicBluetooth(fabrica=_PonteFalsa)
    g.reconciliar([_no("/dev/hidraw6")])
    ponte = g.pontes["/dev/hidraw6"]
    g.reconciliar([])
    assert g.pontes == {}
    assert ponte.parada is True


def test_gerenciador_nao_guarda_ponte_que_nao_subiu() -> None:
    g = bt.GerenciadorMicBluetooth(fabrica=lambda no: _PonteFalsa(no, sobe=False))
    g.reconciliar([_no("/dev/hidraw6")])
    assert g.pontes == {}


def test_gerenciador_sobrevive_a_ponte_que_levanta() -> None:
    def _explode(_no: bt.NoDualSenseBT) -> object:
        raise RuntimeError("boom")

    g = bt.GerenciadorMicBluetooth(fabrica=_explode)
    g.reconciliar([_no("/dev/hidraw6")])
    assert g.pontes == {}


def test_dormir_acorda_no_parar() -> None:
    g = bt.GerenciadorMicBluetooth(fabrica=_PonteFalsa)
    t0 = time.monotonic()
    threading.Timer(0.05, g.parar).start()
    assert g.dormir(5.0) is True
    assert time.monotonic() - t0 < 2.0


def test_diagnostico_sem_controle_nao_esta_pronto() -> None:
    d = bt.Diagnostico(controles=[], libopus="1.4", pactl=True, pipe_source=True, broker=True)
    assert d.pronto is False
    assert any("Bluetooth" in i for i in d.impedimentos)


def test_diagnostico_sem_libopus_diz_o_que_instalar() -> None:
    from hefesto_dualsense4unix.integrations import storm_doctor

    d = bt.Diagnostico(
        controles=[_no("/dev/hidraw6")],
        libopus=None,
        pactl=True,
        pipe_source=True,
        broker=True,
    )
    assert d.pronto is False
    gestos = {storm_doctor.gesto_de_instalar(chave) for chave in storm_doctor.PACOTE_POR_FORMATO}
    assert any(any(gesto in linha for gesto in gestos) for linha in d.impedimentos)


def test_diagnostico_completo_esta_pronto() -> None:
    d = bt.Diagnostico(
        controles=[_no("/dev/hidraw6")],
        libopus="libopus 1.4",
        pactl=True,
        pipe_source=True,
        broker=True,
    )
    assert d.pronto is True
    assert d.impedimentos == []


class _ConfigFalsa:

    def __init__(self, **campos: object) -> None:
        self.__dict__.update(campos)


class _GerenciadorFalso:
    def __init__(self) -> None:
        self.reconciliacoes = 0
        self.parado = False
        self.ultimos_nos: object = None
        self._evt = threading.Event()

    def reconciliar(self, nos: object = None) -> None:
        self.reconciliacoes += 1
        self.ultimos_nos = nos

    def dormir(self, _s: float) -> bool:
        return self._evt.wait(0.01)

    def parar(self) -> None:
        self.parado = True
        self._evt.set()


def test_o_microfone_do_controle_nasce_no_ar_e_a_recusa_o_cala() -> None:
    from hefesto_dualsense4unix.daemon.subsystems.bt_mic import (
        BtMicSubsystem,
        RegistroDePedidosDeCanal,
    )

    class _No:
        uniq = "aabbcc000001"
        caminho = "/dev/hidraw9"

    subsystem = BtMicSubsystem(registro=RegistroDePedidosDeCanal())
    subsystem._config = _ConfigFalsa()
    assert [n.uniq for n in subsystem.alvos([_No()])] == ["aabbcc000001"]

    calado = BtMicSubsystem(registro=RegistroDePedidosDeCanal())
    calado._config = _ConfigFalsa(bt_mic_recusados=lambda: frozenset({"aabbcc000001"}))
    assert calado.alvos([_No()]) == []


def test_o_subsystem_esta_sempre_de_pe() -> None:
    from hefesto_dualsense4unix.daemon.subsystems import bt_mic

    assert bt_mic.BtMicSubsystem().is_enabled(_ConfigFalsa()) is True


def test_o_por_controle_vale_pelo_lado_da_recusa() -> None:
    from hefesto_dualsense4unix.daemon.subsystems.bt_mic import (
        BtMicSubsystem,
        RegistroDePedidosDeCanal,
    )

    class _No:
        def __init__(self, uniq: str) -> None:
            self.uniq = uniq
            self.caminho = f"/dev/{uniq}"

    nos = [_No("aabbcc000001"), _No("aabbcc000002")]

    todos = BtMicSubsystem(registro=RegistroDePedidosDeCanal())
    todos._config = _ConfigFalsa(bt_mic_recusados=frozenset)
    assert sorted(n.uniq for n in todos.alvos(nos)) == ["aabbcc000001", "aabbcc000002"]

    um = BtMicSubsystem(registro=RegistroDePedidosDeCanal())
    um._config = _ConfigFalsa(bt_mic_recusados=lambda: frozenset({"aabbcc000002"}))
    assert [no.uniq for no in um.alvos(nos)] == ["aabbcc000001"]


@pytest.mark.asyncio
async def test_subsystem_sobe_e_para_o_gerenciador() -> None:
    from hefesto_dualsense4unix.daemon.subsystems.bt_mic import BtMicSubsystem

    g = _GerenciadorFalso()
    sub = BtMicSubsystem(gerenciador=g)
    await sub.start(None)  # type: ignore[arg-type]
    assert _esperar_m3(lambda: g.reconciliacoes >= 1)
    await sub.stop()
    assert g.parado is True
    await sub.stop()


class TestSchema:
    def test_perfil_sem_secao_mic_continua_valido(self) -> None:
        perfil = Profile(name="p", match=MatchAny())
        assert perfil.mic is None

    def test_secao_mic_persistida(self) -> None:
        perfil = Profile(
            name="live", match=MatchAny(),
            mic=ProfileMicConfig(button_toggles_system=False),
        )
        assert perfil.mic is not None
        assert perfil.mic.button_toggles_system is False

    def test_campo_desconhecido_e_rejeitado(self) -> None:
        with pytest.raises(ValidationError):
            ProfileMicConfig(  # type: ignore[call-arg]
                button_toggles_system=True, ganho_do_preamp=3
            )

    def test_sem_opiniao_continua_sendo_o_default(self) -> None:
        mic = ProfileMicConfig(button_toggles_system=True)
        assert mic.volume is None
        assert mic.muted is None

    @pytest.mark.parametrize("fora", [-1, 101, 255])
    def test_volume_fora_da_faixa_e_recusado(self, fora: int) -> None:
        with pytest.raises(ValidationError):
            ProfileMicConfig(button_toggles_system=True, volume=fora)


class TestDraft:
    def test_o_default_do_rascunho_e_nao_ter_opiniao(self) -> None:
        assert DraftConfig.default().mic.button_toggles_system is None

    def test_round_trip_perfil_para_draft_e_de_volta(self) -> None:
        origem = Profile(
            name="live", match=MatchAny(),
            mic=ProfileMicConfig(button_toggles_system=False),
        )
        draft = DraftConfig.from_profile(origem)
        assert draft.mic.button_toggles_system is False
        assert draft.mic.in_profile is True

        salvo = draft.to_profile("live")
        assert salvo.mic is not None
        assert salvo.mic.button_toggles_system is False

    def test_perfil_sem_secao_nao_ganha_secao_no_save(self) -> None:
        origem = Profile(name="p", match=MatchAny())
        salvo = DraftConfig.from_profile(origem).to_profile("p")
        assert salvo.mic is None


class TestLacoDoBotao:
    @pytest.mark.asyncio
    async def test_flag_desligado_no_runtime_impede_o_toggle(self) -> None:
        import asyncio

        from hefesto_dualsense4unix.core.events import EventBus, EventTopic
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import mic_button_loop

        bus = EventBus()
        bus.bind_loop(asyncio.get_running_loop())
        daemon = MagicMock()
        daemon.bus = bus
        daemon.config = MagicMock(mic_button_toggles_system=False)
        parando = {"v": False}
        daemon._is_stopping = lambda: parando["v"]

        alvo = "hefesto_dualsense4unix.integrations.audio_control._rodar_pelo_recuo"
        with patch(alvo) as pelo_recuo:
            task = asyncio.create_task(mic_button_loop(daemon))
            await asyncio.sleep(0.05)
            bus.publish(EventTopic.BUTTON_DOWN, {"button": "mic_btn"})
            await asyncio.sleep(0.15)
            parando["v"] = True
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await asyncio.wait_for(task, timeout=2.0)

        pelo_recuo.assert_not_called()


_ALVO = "alsa_input.usb-Sony_DualSense-00.iec958-stereo"


_OUTRO = "alsa_input.pci-0000_00_1f.3.analog-stereo"


@pytest.fixture
def sem_espera(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(elm, "SETTLE_PASSOS", 3)
    monkeypatch.setattr(elm, "SETTLE_PASSO_S", 0.0)


class _Pactl:
    def __init__(
        self,
        *,
        ativo: str = "",
        ativo_depois: str | None = None,
        sustenta: bool | None = True,
    ) -> None:
        self.ativo = ativo
        self.ativo_depois = ativo_depois
        self.sustenta = sustenta
        self.escritas: list[str] = []

    def __call__(self, argv: list[str], _prazo: float = 0.0) -> tuple[int, str]:
        if argv[:1] == ["pactl"]:
            if argv[1] == "get-default-source":
                return (0, self.ativo)
            if argv[1] == "set-default-source":
                self.escritas.append(argv[2])
                self.ativo = (self.ativo_depois if self.ativo_depois is not None else argv[2])
                return (0, "")
            return (0, "")
        if argv[:1] == ["bash"]:
            if "--fonte-se-sustenta" in argv:
                if self.sustenta is None:
                    return (1, "")
                return (0, argv[-1] if self.sustenta else "")
            if "--outra-captura-elegivel" in argv:
                return (0, _OUTRO if self.sustenta else "")
        return (0, "")


@pytest.fixture()
def pactl(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> Any:
    dublê = _Pactl()
    script = tmp_path / "fix_wireplumber_default_source.sh"
    script.write_text(
        "#!/usr/bin/env bash\n--fonte-se-sustenta) :;;\n--outra-captura-elegivel) :;;\n"
    )
    monkeypatch.setattr(elm, "_rodar", dublê)
    monkeypatch.setattr(elm, "_script_do_wireplumber", lambda: script)
    return dublê


@pytest.mark.usefixtures("sem_espera")
def test_escrita_aceita_com_ativo_diferente_e_fracasso(pactl: Any) -> None:
    pactl.ativo_depois = _OUTRO
    eleitor = elm.EleitorDeMicrofone()

    r = eleitor._eleger_nome(_ALVO)

    assert pactl.escritas == [_ALVO]
    assert r.ok is False
    assert r.ativo == _OUTRO
    assert "reelegeu" in r.motivo


@pytest.mark.usefixtures("sem_espera")
def test_escrita_com_ativo_igual_e_sucesso(pactl: Any) -> None:
    eleitor = elm.EleitorDeMicrofone()
    r = eleitor._eleger_nome(_ALVO)
    assert r.ok is True
    assert r.ativo == _ALVO


@pytest.mark.usefixtures("sem_espera")
@pytest.mark.parametrize(
    "nao_resposta", ["", "auto_null", "auto_null.monitor", "alsa_output.x.monitor"]
)
def test_as_tres_nao_respostas_nao_contam_como_ativo(
    pactl: Any, nao_resposta: str
) -> None:
    pactl.ativo_depois = nao_resposta
    eleitor = elm.EleitorDeMicrofone()
    r = eleitor._eleger_nome(_ALVO)
    assert r.ok is False
    assert r.ativo is None


@pytest.mark.usefixtures("sem_espera")
def test_sem_o_script_a_eleicao_recusa_em_vez_de_inventar_criterio(
    monkeypatch: pytest.MonkeyPatch, pactl: Any
) -> None:
    monkeypatch.setattr(elm, "_script_do_wireplumber", lambda: None)
    eleitor = elm.EleitorDeMicrofone()

    r = eleitor._eleger_nome(_ALVO)

    assert r.ok is False
    assert pactl.escritas == []
    assert "segundo critério" in r.motivo


@pytest.mark.usefixtures("sem_espera")
def test_flag_que_o_script_do_disco_nao_conhece_nao_e_chamada(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = tmp_path / "fix_wireplumber_default_source.sh"
    script.write_text("#!/usr/bin/env bash\n# um script velho, sem as flags novas\n")
    chamadas: list[list[str]] = []

    def _espiao(argv: list[str]) -> tuple[int, str]:
        chamadas.append(argv)
        return (0, "")

    monkeypatch.setattr(elm, "_rodar", _espiao)
    monkeypatch.setattr(elm, "_script_do_wireplumber", lambda: script)

    assert elm.fonte_se_sustenta(_ALVO) is None
    with pytest.raises(elm.ConsultaIndisponivelError):
        elm.outra_captura_elegivel()
    assert chamadas == []


@pytest.mark.usefixtures("sem_espera")
def test_alvo_que_nao_se_sustenta_nao_e_escrito(pactl: Any) -> None:
    pactl.sustenta = False
    eleitor = elm.EleitorDeMicrofone()

    r = eleitor._eleger_nome(_ALVO)

    assert r.ok is False
    assert pactl.escritas == []
    assert "porta de captura usável" in r.motivo


@pytest.mark.usefixtures("sem_espera")
def test_sem_para_onde_voltar_nao_elege_nada(pactl: Any) -> None:
    pactl.sustenta = False
    eleitor = elm.EleitorDeMicrofone()

    r = eleitor.devolver_o_microfone()

    assert r.ok is False
    assert pactl.escritas == []
    assert "não há microfone para onde voltar" in r.motivo


@pytest.mark.usefixtures("sem_espera")
def test_o_caminho_de_volta_elege_a_melhor_que_nao_e_o_controle(pactl: Any) -> None:
    eleitor = elm.EleitorDeMicrofone()
    r = eleitor.devolver_o_microfone()
    assert r.ok is True
    assert pactl.escritas == [_OUTRO]


@pytest.mark.usefixtures("sem_espera")
def test_a_primeira_eleicao_guarda_o_microfone_de_antes(pactl: Any) -> None:
    pactl.ativo = _OUTRO
    eleitor = elm.EleitorDeMicrofone()

    eleitor.eleger_por_uniq("aabbcc000001", fontes=[_ALVO], uniqs_com_audio=["aabbcc000001"])

    assert eleitor.anterior == _OUTRO


@pytest.mark.usefixtures("sem_espera")
def test_a_memoria_e_gravada_uma_vez_por_sessao(pactl: Any) -> None:
    pactl.ativo = _OUTRO
    eleitor = elm.EleitorDeMicrofone()

    eleitor._eleger_nome(_ALVO)
    assert eleitor.anterior == _OUTRO

    eleitor._eleger_nome(_ALVO)
    assert eleitor.anterior == _OUTRO


@pytest.mark.usefixtures("sem_espera")
def test_a_eleicao_conferida_registra_quem_esta_com_o_microfone(pactl: Any) -> None:
    eleitor = elm.EleitorDeMicrofone()
    assert eleitor.eleito is None

    r = eleitor.eleger_por_uniq("aabbcc000011", fontes=[_ALVO], uniqs_com_audio=["aabbcc000011"])

    assert r.ok is True
    assert eleitor.eleito == "aabbcc000011"


@pytest.mark.usefixtures("sem_espera")
def test_a_eleicao_que_o_wireplumber_desfez_nao_registra_dono(pactl: Any) -> None:
    pactl.ativo_depois = _OUTRO
    eleitor = elm.EleitorDeMicrofone()

    r = eleitor.eleger_por_uniq("aabbcc000011", fontes=[_ALVO], uniqs_com_audio=["aabbcc000011"])

    assert r.ok is False
    assert eleitor.eleito is None


@pytest.mark.usefixtures("sem_espera")
def test_a_devolucao_solta_a_posse_so_quando_o_usuario_foi_conferida(pactl: Any) -> None:
    eleitor = elm.EleitorDeMicrofone()
    eleitor.eleger_por_uniq("aabbcc000011", fontes=[_ALVO], uniqs_com_audio=["aabbcc000011"])
    assert eleitor.eleito == "aabbcc000011"

    assert eleitor.devolver_o_microfone().ok is True
    assert eleitor.eleito is None

    eleitor.eleger_por_uniq("aabbcc000011", fontes=[_ALVO], uniqs_com_audio=["aabbcc000011"])
    assert eleitor.eleito == "aabbcc000011"
    pactl.sustenta = False
    escritas = list(pactl.escritas)

    assert eleitor.devolver_o_microfone().ok is False
    assert eleitor.eleito == "aabbcc000011"

    calou = eleitor.passar_o_padrao([], ["aabbcc000011"], "aabbcc000011")
    assert calou.ok is True and calou.motivo == ""
    assert eleitor.eleito is None
    assert pactl.escritas == escritas


def _no_m6(uniq: str, caminho: str) -> NoDualSenseBT:
    return NoDualSenseBT(caminho=caminho, uniq=uniq, produto=0x0CE6)


def test_dois_controles_com_o_rabo_igual_nao_podem_gerar_o_mesmo_nome() -> None:
    a = _no_m6("aa:bb:cc:00:00:01", "/dev/hidraw3")
    b = _no_m6("02:fe:00:00:00:01", "/dev/hidraw4")

    assert a.uniq != b.uniq
    assert a.nome_curto != b.nome_curto


P2_M7 = "aabbcc000002"


P3_M7 = "aabbcc000003"


FONTE_P2 = "alsa_input.usb-Sony_DualSense-00.mono-fallback"


FONTE_P3 = "alsa_input.usb-Sony_DualSense-01.mono-fallback"


def _handle_real() -> Any:
    from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger

    from hefesto_dualsense4unix.core.backend_pydualsense import _PinnedPyDualSense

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
    h.connected = True
    h.conType = SimpleNamespace(name="USB")
    return h


def _backend_com_dois() -> tuple[Any, Any, Any]:
    from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
    from hefesto_dualsense4unix.core.evdev_reader import EvdevReader

    reader = EvdevReader(device_path=None)
    reader._device_path = None
    inst = PyDualSenseController(evdev_reader=reader)
    h2, h3 = _handle_real(), _handle_real()
    inst._handles = {"AA:BB:CC:00:00:02": h2, "AA:BB:CC:00:00:03": h3}
    inst._primary_key = "AA:BB:CC:00:00:02"
    return inst, h2, h3


class TestARegua:
    def test_o_teto_e_lido_do_protocolo_e_nao_digitado(self) -> None:
        assert rep.TETO_MIC_VOLUME == 0x40
        assert byte_do_volume_do_microfone(100) == rep.TETO_MIC_VOLUME

    def test_zero_e_zero_e_um_por_cento_nao_e_silencio(self) -> None:
        assert byte_do_volume_do_microfone(0) == 0
        assert byte_do_volume_do_microfone(1) >= 1

    def test_a_conta_nunca_desce_quando_a_porcentagem_sobe(self) -> None:
        bytes_ = [byte_do_volume_do_microfone(p) for p in range(101)]
        assert bytes_ == sorted(bytes_)
        assert max(bytes_) == rep.TETO_MIC_VOLUME
        assert min(bytes_) == 0

    def test_lixo_e_fora_de_faixa_nao_viram_byte_invalido(self) -> None:
        assert byte_do_volume_do_microfone(150) == rep.TETO_MIC_VOLUME
        assert byte_do_volume_do_microfone(-5) == 0
        assert byte_do_volume_do_microfone(None) == 0
        assert byte_do_volume_do_microfone("nada") == 0


class TestOByteSaiNoFioComPosse:
    def test_o_byte_e_o_bit_de_validacao_saem_juntos(self) -> None:
        inst, h2, _h3 = _backend_com_dois()
        assert inst.set_microphone_volume(100, uniq=P2_M7) is True

        common = h2._build_common(rumble_asserted=False)
        assert common[rep.COMMON_MIC_VOLUME] == rep.TETO_MIC_VOLUME
        assert common[0] & rep.VALID_FLAG0_MIC_VOLUME

    def test_escrever_o_microfone_nao_mexe_na_vizinhanca(self) -> None:
        inst, h2, _h3 = _backend_com_dois()
        inst.set_microphone_volume(50, uniq=P2_M7)

        common = h2._build_common(rumble_asserted=False)
        outros = (
            rep.VALID_FLAG0_HEADPHONE_VOLUME
            | rep.VALID_FLAG0_SPEAKER_VOLUME
            | rep.VALID_FLAG0_AUDIO_PATH
        )
        assert common[0] & outros == 0
        assert common[rep.COMMON_HEADPHONE_VOLUME] == 0
        assert common[rep.COMMON_SPEAKER_VOLUME] == 0
        assert common[rep.COMMON_AUDIO_PATH] == 0

    def test_o_zero_com_dono_nao_e_a_mesma_coisa_que_sem_dono(self) -> None:
        inst, h2, _h3 = _backend_com_dois()
        antes = h2._build_common(rumble_asserted=False)
        assert antes[0] & rep.VALID_FLAG0_MIC_VOLUME == 0

        assert inst.set_microphone_volume(0, uniq=P2_M7) is True
        depois = h2._build_common(rumble_asserted=False)
        assert depois[rep.COMMON_MIC_VOLUME] == 0
        assert depois[0] & rep.VALID_FLAG0_MIC_VOLUME

    def test_sem_handle_para_o_uniq_ninguem_diz_que_aplicou(self) -> None:
        inst, _h2, _h3 = _backend_com_dois()
        assert inst.set_microphone_volume(70, uniq="aabbcc0000ff") is False


class TestPorControle:
    def test_o_p2_em_zero_e_o_p3_em_cem_ao_mesmo_tempo(self) -> None:
        inst, h2, h3 = _backend_com_dois()
        assert inst.set_microphone_volume(0, uniq=P2_M7) is True
        assert inst.set_microphone_volume(100, uniq=P3_M7) is True

        c2 = h2._build_common(rumble_asserted=False)
        c3 = h3._build_common(rumble_asserted=False)
        assert c2[rep.COMMON_MIC_VOLUME] == 0
        assert c3[rep.COMMON_MIC_VOLUME] == rep.TETO_MIC_VOLUME
        assert c2[0] & rep.VALID_FLAG0_MIC_VOLUME
        assert c3[0] & rep.VALID_FLAG0_MIC_VOLUME


class TestADevolucaoNaoGastaOCampoVizinho:
    def test_devolver_o_alto_falante_nao_apaga_o_ganho_do_microfone(self) -> None:
        inst, h2, _h3 = _backend_com_dois()
        inst.set_microphone_volume(100, uniq=P2_M7)
        inst.set_speaker_volume(180, uniq=P2_M7)

        assert inst.release_speaker_volume(uniq=P2_M7) is True
        common = h2._build_common(rumble_asserted=False)
        assert common[rep.COMMON_MIC_VOLUME] == rep.TETO_MIC_VOLUME
        assert common[0] & rep.VALID_FLAG0_MIC_VOLUME
        assert common[0] & rep.VALID_FLAG0_SPEAKER_VOLUME == 0
        assert common[rep.COMMON_SPEAKER_VOLUME] == 0

    def test_devolver_o_microfone_nao_apaga_o_volume_do_som(self) -> None:
        inst, h2, _h3 = _backend_com_dois()
        inst.set_speaker_volume(180, uniq=P2_M7)
        inst.set_microphone_volume(100, uniq=P2_M7)

        assert inst.release_microphone_volume(uniq=P2_M7) is True
        common = h2._build_common(rumble_asserted=False)
        assert common[0] & rep.VALID_FLAG0_MIC_VOLUME == 0
        assert common[rep.COMMON_MIC_VOLUME] == 0
        assert common[rep.COMMON_SPEAKER_VOLUME] == 180

    def test_a_devolucao_inteira_continua_devolvendo_os_quatro(self) -> None:
        inst, h2, _h3 = _backend_com_dois()
        inst.set_microphone_volume(100, uniq=P2_M7)
        inst.set_speaker_volume(180, uniq=P2_M7)

        h2.release_audio_volumes()
        common = h2._build_common(rumble_asserted=False)
        assert common[0] & rep.VALID_FLAG0_AUDIO_MASK == 0
        assert list(common[4:8]) == [0, 0, 0, 0]


class _Aparelho:
    def __init__(self) -> None:
        self.escritas: list[tuple[int, str | None]] = []

    def set_microphone_volume(self, percentual: int, *, uniq: str | None) -> bool:
        self.escritas.append((int(percentual), uniq))
        return True


@pytest.mark.asyncio
async def test_o_gesto_do_usuario_chega_ao_aparelho_no_controle_certo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
    from hefesto_dualsense4unix.daemon.state_store import StateStore
    from hefesto_dualsense4unix.integrations import audio_control

    monkeypatch.setattr(
        audio_control, "definir_volume_da_captura",
        lambda _v, *, fonte: bool(fonte))
    monkeypatch.setattr(audio_control, "volume_da_captura", lambda *, fonte: 70)
    monkeypatch.setattr(
        audio_control, "fonte_de_captura_do_uniq",
        lambda uniq, **_kw: {P2_M7: FONTE_P2, P3_M7: FONTE_P3}.get(uniq))

    aparelho = _Aparelho()
    aparelho.describe_controllers = lambda: [  # type: ignore[attr-defined]
        {"uniq": P2_M7, "connected": True}, {"uniq": P3_M7, "connected": True}]

    class _Host(IpcHandlersMixin):  # type: ignore[misc]
        def __init__(self) -> None:
            self.controller = aparelho
            self.daemon = SimpleNamespace(controller=aparelho)
            self.store = StateStore()

    res = await _Host()._handle_mic_volume_set({"volume": 70, "uniq": P3_M7})

    assert res["status"] == "ok"
    assert res["aparelho"] is True
    assert aparelho.escritas == [(70, P3_M7)]


@pytest.mark.asyncio
async def test_sem_fonte_ninguem_escreve_nem_no_aparelho(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
    from hefesto_dualsense4unix.daemon.state_store import StateStore
    from hefesto_dualsense4unix.integrations import audio_control

    monkeypatch.setattr(audio_control, "fonte_de_captura_do_uniq", lambda _uniq, **_kw: None)

    aparelho = _Aparelho()
    aparelho.describe_controllers = lambda: [  # type: ignore[attr-defined]
        {"uniq": P2_M7, "connected": True}]

    class _Host(IpcHandlersMixin):  # type: ignore[misc]
        def __init__(self) -> None:
            self.controller = aparelho
            self.daemon = SimpleNamespace(controller=aparelho)
            self.store = StateStore()

    res = await _Host()._handle_mic_volume_set({"volume": 70, "uniq": P2_M7})

    assert res["status"] == "sem_fonte"
    assert aparelho.escritas == []


def test_o_perfil_do_usuario_tambem_chega_ao_aparelho(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon
    from hefesto_dualsense4unix.integrations import audio_control
    from hefesto_dualsense4unix.profiles.manager import PEDIDOS_DO_VOLUME_DO_MIC

    monkeypatch.setattr(audio_control, "definir_volume_da_captura", lambda _v, *, fonte: True)
    monkeypatch.setattr(
        audio_control, "fonte_de_captura_do_uniq",
        lambda uniq: {P2_M7: FONTE_P2, P3_M7: FONTE_P3}.get(uniq))

    aparelho = _Aparelho()
    daemon = Daemon.__new__(Daemon)
    daemon.controller = aparelho  # type: ignore[attr-defined]

    daemon.apply_profile_mic(volume=42, uniq=P3_M7, origin="teste")
    assert PEDIDOS_DO_VOLUME_DO_MIC.esperar(5.0)

    assert aparelho.escritas == [(42, P3_M7)]


def test_o_volume_por_peca_atravessa_o_salvar_e_volta() -> None:
    from hefesto_dualsense4unix.profiles.loader import load_profile, save_profile
    from hefesto_dualsense4unix.profiles.schema import (
        ControllerMicOverride,
        ControllerOverrides,
        MatchAny,
        Profile,
    )

    perfil = Profile(
        name="a-mesa-de-dois",
        match=MatchAny(),
        controllers={
            P2_M7: ControllerOverrides(mic=ControllerMicOverride(volume=0)),
            P3_M7: ControllerOverrides(mic=ControllerMicOverride(volume=100)),
        },
    )
    save_profile(perfil, origem="teste:mic-volume-02")
    de_volta = load_profile("a-mesa-de-dois")

    assert de_volta.controllers is not None
    assert de_volta.controllers[P2_M7].mic is not None
    assert de_volta.controllers[P2_M7].mic.volume == 0
    assert de_volta.controllers[P3_M7].mic is not None
    assert de_volta.controllers[P3_M7].mic.volume == 100
    assert byte_do_volume_do_microfone(
        de_volta.controllers[P3_M7].mic.volume) == rep.TETO_MIC_VOLUME


def e_stream_do_medidor(propriedades: dict[str, str]) -> bool:
    fluxo = StreamDeCaptura(indice=0, fonte=0, corked=False, props=dict(propriedades))
    return e_stream_do_hefesto(fluxo, raiz_proc="/nao-existe")


PISO_MEDIDO_P50 = 0.008713


PISO_MEDIDO_P99 = 0.017502


PISO_MEDIDO_P100 = 0.225800


IMPULSOS_MEDIDOS: list[list[float]] = [
    [0.054153],
    [0.061325, 0.062881, 0.054703, 0.045654, 0.048798],
    [0.117767],
    [0.068130],
    [0.061646, 0.039078],
    [0.041824],
    [0.225800, 0.042267],
    [0.073593, 0.045273],
    [0.045654, 0.039490, 0.040680],
    [0.101288],
]


PASSO_S = 1.0 / TAXA_HZ


class _Relogio:
    def __init__(self, t: float = 1000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t

    def anda(self, segundos: float) -> None:
        self.t += segundos


class _FluxoFalso:
    def __init__(self) -> None:
        self.r, self.w = os.pipe()
        self._abertos = {self.r, self.w}
        self.parado = False

    @property
    def fd(self) -> int:
        return self.r

    def vivo(self) -> bool:
        return not self.parado

    def parar(self) -> None:
        self.parado = True
        self._soltar(self.r)
        self.fechar_escrita()

    def escrever(self, *picos: float) -> None:
        os.write(self.w, b"".join(struct.pack("<f", p) for p in picos))

    def fechar_escrita(self) -> None:
        self._soltar(self.w)

    def _soltar(self, fd: int) -> None:
        if fd in self._abertos:
            self._abertos.discard(fd)
            os.close(fd)


class _Fabrica:
    def __init__(self) -> None:
        self.abertos: list[_FluxoFalso] = []
        self.pedidos: list[tuple[str, str]] = []

    def __call__(self, fonte: str, uniq: str = "") -> _FluxoFalso:
        self.pedidos.append((fonte, uniq))
        fluxo = _FluxoFalso()
        self.abertos.append(fluxo)
        return fluxo


def _fala(padrao: str) -> list[float]:
    return [0.20 if ch == "#" else PISO_MEDIDO_P50 for ch in padrao]


def _transicoes(estados: list[bool | None]) -> int:
    return sum(1 for a, b in itertools.pairwise(estados) if a != b)


AMOSTRAS_PARA_ACENDER = int(ENTRA_S / PASSO_S) + 1


def _acender(hist: Histerese, relogio: _Relogio, pico: float = 0.5) -> bool | None:
    estado: bool | None = None
    for _ in range(AMOSTRAS_PARA_ACENDER):
        estado = hist.aplicar(pico, relogio.t)
        relogio.anda(PASSO_S)
    return estado


def _alimentar(
    medidor: NivelDoMicrofone,
    relogio: _Relogio,
    picos: dict[int, float],
    fabrica: _Fabrica,
    voltas: int = AMOSTRAS_PARA_ACENDER + 1,
) -> None:
    for _ in range(voltas):
        for i, pico in picos.items():
            fabrica.abertos[i].escrever(pico)
        relogio.anda(PASSO_S)
        medidor.bombear(timeout_s=0.2)


def _escrever_ate_acender(
    fluxo: _FluxoFalso,
    medidor: NivelDoMicrofone,
    relogio: _Relogio,
    pico: float = 0.40,
) -> None:
    for _ in range(AMOSTRAS_PARA_ACENDER + 1):
        fluxo.escrever(pico)
        relogio.anda(PASSO_S)
        medidor.bombear(timeout_s=0.2)


def test_a_histerese_nao_pisca_entre_as_silabas() -> None:
    padrao = "....###...####...##...####....###...##" + "." * 30
    relogio = _Relogio()
    hist = Histerese()
    estados: list[bool | None] = []
    for pico in _fala(padrao):
        estados.append(hist.aplicar(pico, relogio.t))
        relogio.anda(PASSO_S)

    assert estados[0] is False
    assert True in estados
    assert estados[-1] is False
    assert _transicoes(estados) == 2


def test_a_histerese_ignora_o_piso_de_silencio_medido() -> None:
    relogio = _Relogio()
    hist = Histerese()
    for _ in range(200):
        estado = hist.aplicar(PISO_MEDIDO_P99, relogio.t)
        relogio.anda(PASSO_S)
    assert estado is False
    assert PISO_MEDIDO_P99 < LIMIAR_SAI


def test_a_sala_vazia_do_usuario_nao_acende_a_luz_nenhuma_vez() -> None:
    relogio = _Relogio()
    hist = Histerese()
    acendeu = 0
    anterior = False
    for rajada in IMPULSOS_MEDIDOS:
        for _ in range(100):
            hist.aplicar(PISO_MEDIDO_P50, relogio.t)
            relogio.anda(PASSO_S)
        for pico in rajada:
            estado = hist.aplicar(pico, relogio.t)
            relogio.anda(PASSO_S)
            if estado is True and not anterior:
                acendeu += 1
            anterior = bool(estado)

    assert acendeu == 0


def test_o_maior_pico_da_sala_vazia_sozinho_nao_acende() -> None:
    assert PISO_MEDIDO_P100 > LIMIAR_ENTRA
    relogio = _Relogio()
    hist = Histerese()
    hist.aplicar(PISO_MEDIDO_P50, relogio.t)
    relogio.anda(PASSO_S)
    assert hist.aplicar(PISO_MEDIDO_P100, relogio.t) is False


def test_o_degrau_de_duracao_pede_amostras_seguidas_e_nao_soltas() -> None:
    alto = LIMIAR_ENTRA * 2

    relogio = _Relogio()
    soltas = Histerese()
    for _ in range(6):
        soltas.aplicar(alto, relogio.t)
        relogio.anda(PASSO_S)
        estado = soltas.aplicar(PISO_MEDIDO_P50, relogio.t)
        relogio.anda(PASSO_S)
    assert estado is False

    relogio = _Relogio()
    seguidas = Histerese()
    estado = None
    for _ in range(int(ENTRA_S / PASSO_S) + 1):
        estado = seguidas.aplicar(alto, relogio.t)
        relogio.anda(PASSO_S)
    assert estado is True


def test_a_histerese_tem_dois_degraus_e_o_de_baixo_e_mais_baixo() -> None:
    meio = (LIMIAR_ENTRA + LIMIAR_SAI) / 2.0
    assert LIMIAR_SAI < LIMIAR_ENTRA

    relogio = _Relogio()
    apagada = Histerese()
    for _ in range(50):
        estado = apagada.aplicar(meio, relogio.t)
        relogio.anda(PASSO_S)
    assert estado is False

    relogio = _Relogio()
    acesa = Histerese()
    assert _acender(acesa, relogio) is True
    for _ in range(50):
        estado = acesa.aplicar(meio, relogio.t)
        relogio.anda(PASSO_S)
    assert estado is True


def test_a_histerese_apaga_quando_o_silencio_passa_de_segura_s() -> None:
    relogio = _Relogio()
    hist = Histerese()
    assert _acender(hist, relogio) is True

    relogio.anda(SEGURA_S * 0.5)
    assert hist.aplicar(PISO_MEDIDO_P50, relogio.t) is True

    relogio.anda(SEGURA_S * 0.6)
    assert hist.aplicar(PISO_MEDIDO_P50, relogio.t) is False


def test_a_histerese_apaga_pelo_tempo_mesmo_sem_amostra_nova() -> None:
    relogio = _Relogio()
    hist = Histerese()
    assert _acender(hist, relogio) is True
    relogio.anda(SEGURA_S * 3)
    assert hist.estado(relogio.t) is False


def test_antes_da_primeira_amostra_a_histerese_diz_nao_sei() -> None:
    assert Histerese().estado(1000.0) is None


def test_amostra_suja_nao_derruba_a_regua() -> None:
    relogio = _Relogio()
    hist = Histerese()
    assert _acender(hist, relogio) is True
    assert hist.aplicar(float("nan"), relogio.t) is True
    assert hist.aplicar(float("inf"), relogio.t) is True


def test_a_peca_a_reconhece_o_nosso_fluxo_pelas_tres_marcas() -> None:
    nosso = {
        "application.name": NOME_DO_MEDIDOR,
        "media.name": "luz-do-mic",
        CHAVE_DO_PICO: VALOR_DO_PICO,
        "application.id": APLICACAO_ID,
        CHAVE_DO_PAPEL: PAPEL_DO_MEDIDOR,
    }
    assert e_stream_do_medidor(nosso) is True

    assert e_stream_do_medidor({CHAVE_DO_PICO: VALOR_DO_PICO}) is True
    assert e_stream_do_medidor({CHAVE_DO_PAPEL: PAPEL_DO_MEDIDOR}) is True
    assert e_stream_do_medidor({"application.id": APLICACAO_ID}) is True


def test_a_peca_a_nao_exclui_quem_esta_mesmo_ouvindo() -> None:
    chrome = {
        "application.name": "Google Chrome input",
        "application.process.binary": "chrome",
        "media.name": "Playback Stream",
    }
    parec_de_estranho = {"application.name": "parec", "application.process.binary": "pacat"}
    assert e_stream_do_medidor(chrome) is False
    assert e_stream_do_medidor(parec_de_estranho) is False
    assert e_stream_do_medidor({}) is False


def test_o_argv_liga_o_modo_de_pico_do_servidor() -> None:
    argv = argv_do_medidor("alsa_input.exemplo", "aabbcc0000ab")
    assert f"--property={CHAVE_DO_PICO}={VALOR_DO_PICO}" in argv

    maior_sem_pico = 0.000245
    assert maior_sem_pico < LIMIAR_ENTRA / 100

    pico_25hz, cru_48khz = 0.013535, 0.013550
    assert abs(pico_25hz - cru_48khz) < 1.0 / 32768


def test_o_argv_pede_a_latencia_que_a_medicao_exigiu() -> None:
    argv = argv_do_medidor("alsa_input.exemplo")
    assert "--latency-msec=100" in argv


def test_o_argv_se_identifica_para_a_peca_a() -> None:
    argv = argv_do_medidor("alsa_input.exemplo", "aabbcc0000ab")
    props = {}
    for arg in argv:
        if arg.startswith("--property="):
            chave, _, valor = arg[len("--property=") :].partition("=")
            props[chave] = valor
    assert e_stream_do_medidor(props) is True
    assert [f"{k}={v}" for k, v in props.items() if k == "hefesto.controle"] == list(
        campo_do_controle("aabbcc0000ab")
    )
    assert f"--client-name={NOME_DO_MEDIDOR}" in argv


@pytest.mark.parametrize("fonte", ["hefesto_mic_aparelho01", "alsa_output.usb-Sony.monitor"])
def test_o_medidor_da_fonte_com_nome_nunca_cai_no_microfone_do_pc(fonte: str) -> None:
    from hefesto_dualsense4unix.integrations.filho_de_som import PROPRIEDADES_DE_NAO_CAIR

    argv = argv_do_medidor(fonte, "aabbcc0000ab")
    assert [f"--property={par}" for par in PROPRIEDADES_DE_NAO_CAIR] == argv[-2:]
    assert set(PROPRIEDADES_DE_NAO_CAIR) == {"node.dont-fallback=true", "node.dont-reconnect=true"}
    assert not any("dont-" in arg for arg in argv_do_medidor("@DEFAULT_MONITOR@"))


def test_o_argv_nao_pede_media_role() -> None:
    argv = argv_do_medidor("alsa_input.exemplo", "aabbcc0000ab")
    assert not any("media.role" in arg for arg in argv)


def test_sem_uniq_nao_se_publica_endereco_inventado() -> None:
    props = propriedades_do_medidor("")
    assert "hefesto.controle" not in props
    assert props[CHAVE_DO_PICO] == VALOR_DO_PICO


def test_a_fonte_entra_como_argumento_e_nunca_como_comando() -> None:
    argv = argv_do_medidor("alsa_input.com espaço; rm -rf /")
    assert argv[0] == "parec"
    assert "--device=alsa_input.com espaço; rm -rf /" in argv


def test_o_parec_nasce_com_cano_na_saida_e_isso_e_a_trava_de_morte(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import subprocess as sp

    from hefesto_dualsense4unix.integrations import nivel_do_microfone as mod

    vistos: dict[str, object] = {}

    class _ProcFalso:
        stdout = os.fdopen(os.open(os.devnull, os.O_RDONLY), "rb")

        def poll(self) -> None:
            return None

    def _popen_espiao(argv: list[str], **kwargs: object) -> _ProcFalso:
        vistos.update(kwargs)
        vistos["argv"] = argv
        return _ProcFalso()

    monkeypatch.setattr(mod.shutil, "which", lambda _nome: "/usr/bin/parec")
    monkeypatch.setattr(mod.subprocess, "Popen", _popen_espiao)
    mod.abrir_fluxo("alsa_input.exemplo", "aabbcc0000ab")

    assert vistos["stdout"] is sp.PIPE
    assert "start_new_session" not in vistos or not vistos["start_new_session"]


@pytest.mark.skipif(not hasattr(os, "fork"), reason="precisa de fork")
def test_o_cano_mata_o_filho_e_o_devnull_o_deixa_vazar() -> None:
    import signal
    import subprocess
    import sys
    import time

    filho = "import sys,time\nwhile True: sys.stdout.write('x'); sys.stdout.flush(); time.sleep(0.02)"
    pai = (
        "import subprocess,sys,time\n"
        "alvo = subprocess.PIPE if sys.argv[1] == 'cano' else subprocess.DEVNULL\n"
        f"p = subprocess.Popen([sys.executable, '-c', {filho!r}], stdout=alvo)\n"
        "print(p.pid, flush=True)\n"
        "time.sleep(60)\n"
    )

    def _sobreviveu(modo: str) -> bool:
        proc = subprocess.Popen(
            [sys.executable, "-c", pai, modo], stdout=subprocess.PIPE, text=True
        )
        try:
            assert proc.stdout is not None
            neto = int(proc.stdout.readline().strip())
            proc.send_signal(signal.SIGKILL)
            proc.wait(timeout=10)
            for _ in range(60):
                time.sleep(0.1)
                try:
                    os.kill(neto, 0)
                except OSError:
                    return False
            os.kill(neto, signal.SIGKILL)
            return True
        finally:
            if proc.poll() is None:  # pragma: no cover
                proc.kill()

    assert _sobreviveu("cano") is False
    assert _sobreviveu("devnull") is True


def _medidor(fabrica: _Fabrica, relogio: _Relogio) -> NivelDoMicrofone:
    return NivelDoMicrofone(abrir=fabrica, agora=relogio, automatico=False)


def test_o_medidor_le_float32_de_um_descritor_de_verdade() -> None:
    fabrica, relogio = _Fabrica(), _Relogio()
    with _medidor(fabrica, relogio) as medidor:
        medidor.seguir({"aaa": "alsa_input.exemplo"})
        medidor.bombear(timeout_s=0.0)
        assert medidor.captando() == {"aaa": None}

        _alimentar(medidor, relogio, {0: 0.30}, fabrica)
        assert medidor.captando() == {"aaa": True}

        for _ in range(int(SEGURA_S / PASSO_S) + 3):
            fabrica.abertos[0].escrever(PISO_MEDIDO_P50)
            relogio.anda(PASSO_S)
            medidor.bombear(timeout_s=0.2)
        assert medidor.captando() == {"aaa": False}


def test_sem_canal_a_resposta_e_nao_sei_e_nunca_falso() -> None:
    fabrica, relogio = _Fabrica(), _Relogio()
    with _medidor(fabrica, relogio) as medidor:
        medidor.seguir({"radio": None})
        medidor.bombear(timeout_s=0.0)
        assert medidor.captando() == {"radio": None}
        assert medidor.captando_em("radio") is None
        assert fabrica.pedidos == []


def test_quem_nao_e_seguido_responde_nao_sei() -> None:
    fabrica, relogio = _Fabrica(), _Relogio()
    with _medidor(fabrica, relogio) as medidor:
        assert medidor.captando_em("ninguem") is None
        assert medidor.captando() == {}


def test_ninguem_ouvindo_nao_abre_processo_nenhum() -> None:
    fabrica, relogio = _Fabrica(), _Relogio()
    with _medidor(fabrica, relogio) as medidor:
        medidor.seguir({})
        medidor.bombear(timeout_s=0.0)
        medidor.bombear(timeout_s=0.0)
        assert fabrica.pedidos == []


def test_quem_sai_da_lista_e_fechado_na_mesma_volta() -> None:
    fabrica, relogio = _Fabrica(), _Relogio()
    with _medidor(fabrica, relogio) as medidor:
        medidor.seguir({"aaa": "alsa_input.exemplo"})
        medidor.bombear(timeout_s=0.0)
        assert len(fabrica.abertos) == 1
        assert fabrica.abertos[0].vivo()

        medidor.seguir({})
        medidor.bombear(timeout_s=0.0)
        assert fabrica.abertos[0].parado
        assert medidor.captando() == {}


def test_trocar_de_fonte_troca_o_fluxo() -> None:
    fabrica, relogio = _Fabrica(), _Relogio()
    with _medidor(fabrica, relogio) as medidor:
        medidor.seguir({"aaa": "fonte-1"})
        medidor.bombear(timeout_s=0.0)
        medidor.seguir({"aaa": "fonte-2"})
        medidor.bombear(timeout_s=0.0)
        assert fabrica.abertos[0].parado
        assert [f for f, _ in fabrica.pedidos] == ["fonte-1", "fonte-2"]


def test_a_mesma_fonte_nao_reabre_nem_zera_a_regua() -> None:
    fabrica, relogio = _Fabrica(), _Relogio()
    with _medidor(fabrica, relogio) as medidor:
        medidor.seguir({"aaa": "alsa_input.exemplo"})
        medidor.bombear(timeout_s=0.0)
        _escrever_ate_acender(fabrica.abertos[0], medidor, relogio)
        assert medidor.captando() == {"aaa": True}

        for _ in range(5):
            medidor.seguir({"aaa": "alsa_input.exemplo"})
            medidor.bombear(timeout_s=0.0)
        assert len(fabrica.abertos) == 1
        assert medidor.captando() == {"aaa": True}


def test_o_fluxo_que_morre_volta_a_nao_sei() -> None:
    fabrica, relogio = _Fabrica(), _Relogio()
    with _medidor(fabrica, relogio) as medidor:
        medidor.seguir({"aaa": "alsa_input.exemplo"})
        medidor.bombear(timeout_s=0.0)
        _escrever_ate_acender(fabrica.abertos[0], medidor, relogio)
        assert medidor.captando() == {"aaa": True}

        fabrica.abertos[0].fechar_escrita()
        relogio.anda(PASSO_S)
        medidor.bombear(timeout_s=0.2)
        assert medidor.captando() == {"aaa": None}


def test_o_fluxo_vivo_que_emudece_volta_a_nao_sei() -> None:
    fabrica, relogio = _Fabrica(), _Relogio()
    with _medidor(fabrica, relogio) as medidor:
        medidor.seguir({"aaa": "alsa_input.exemplo"})
        medidor.bombear(timeout_s=0.0)
        _escrever_ate_acender(fabrica.abertos[0], medidor, relogio)
        assert medidor.captando() == {"aaa": True}

        relogio.anda(MUDEZ_S + 0.5)
        assert medidor.captando() == {"aaa": None}


def test_o_fluxo_que_emudece_e_fechado_e_solta_o_microfone_do_usuario() -> None:
    fabrica, relogio = _Fabrica(), _Relogio()
    with _medidor(fabrica, relogio) as medidor:
        medidor.seguir({"aaa": "alsa_input.exemplo"})
        medidor.bombear(timeout_s=0.0)
        _escrever_ate_acender(fabrica.abertos[0], medidor, relogio)
        assert medidor.captando() == {"aaa": True}
        assert not fabrica.abertos[0].parado

        relogio.anda(MUDEZ_S + 0.5)
        medidor.bombear(timeout_s=0.0)
        assert fabrica.abertos[0].parado
        assert medidor.captando() == {"aaa": None}


def test_o_fluxo_recolhido_por_mudez_nao_reabre_em_rajada() -> None:
    fabrica, relogio = _Fabrica(), _Relogio()
    with _medidor(fabrica, relogio) as medidor:
        medidor.seguir({"aaa": "alsa_input.exemplo"})
        medidor.bombear(timeout_s=0.0)
        relogio.anda(MUDEZ_S + 0.5)
        medidor.bombear(timeout_s=0.0)
        assert len(fabrica.abertos) == 1

        for _ in range(20):
            relogio.anda(PASSO_S)
            medidor.bombear(timeout_s=0.0)
        assert len(fabrica.abertos) == 1


def test_sem_parec_na_maquina_a_resposta_e_nao_sei_sem_rajada() -> None:
    tentativas: list[str] = []

    def sem_parec(fonte: str, uniq: str = "") -> None:
        tentativas.append(fonte)
        return None

    relogio = _Relogio()
    medidor = NivelDoMicrofone(abrir=sem_parec, agora=relogio, automatico=False)
    try:
        medidor.seguir({"aaa": "alsa_input.exemplo"})
        for _ in range(20):
            medidor.bombear(timeout_s=0.0)
            relogio.anda(PASSO_S)
        assert medidor.captando() == {"aaa": None}
        assert len(tentativas) == 1
    finally:
        medidor.parar()


def test_quatro_canais_ao_mesmo_tempo_sao_quatro_respostas() -> None:
    fabrica, relogio = _Fabrica(), _Relogio()
    uniqs = ["aaa", "bbb", "ccc", "ddd"]
    with _medidor(fabrica, relogio) as medidor:
        medidor.seguir({u: f"fonte-{u}" for u in uniqs})
        medidor.bombear(timeout_s=0.0)
        assert len(fabrica.abertos) == 4

        _alimentar(medidor, relogio, {0: 0.40, 2: 0.45, 1: PISO_MEDIDO_P50}, fabrica)
        assert medidor.captando() == {"aaa": True, "bbb": False, "ccc": True, "ddd": None}


def test_parar_e_idempotente_e_fecha_tudo() -> None:
    fabrica, relogio = _Fabrica(), _Relogio()
    medidor = _medidor(fabrica, relogio)
    medidor.seguir({"aaa": "alsa_input.exemplo"})
    medidor.bombear(timeout_s=0.0)
    medidor.parar()
    medidor.parar()
    assert fabrica.abertos[0].parado
    assert medidor.captando() == {}


@pytest.mark.parametrize(
    ("nome", "valor"),
    [
        ("TAXA_HZ", TAXA_HZ),
        ("LIMIAR_ENTRA", LIMIAR_ENTRA),
        ("LIMIAR_SAI", LIMIAR_SAI),
        ("SEGURA_S", SEGURA_S),
        ("ENTRA_S", ENTRA_S),
    ],
)
def test_os_numeros_medidos_estao_na_faixa_que_a_medicao_deixou(
    nome: str, valor: float
) -> None:
    faixas = {
        "TAXA_HZ": (10, 50),
        "LIMIAR_ENTRA": (PISO_MEDIDO_P99 * 2.0, 0.2),
        "LIMIAR_SAI": (PISO_MEDIDO_P99 * 1.2, LIMIAR_ENTRA),
        "SEGURA_S": (0.25, 2.0),
        "ENTRA_S": (0.08, 0.24),
    }
    baixo, alto = faixas[nome]
    assert baixo <= valor <= alto


DELE = "e8:47:3a:00:00:5c"


VIZINHO = "e8:47:3a:00:00:9e"


CANAL_DELE = canal.nome_do_canal(DELE)


PONTE_DELE = f"{bt.PREFIXO_SOURCE_PONTE_BT}{bt.marca_do_aparelho(DELE)}"


CANAL_VELHO_DELE = "hefesto_mic_00005c"


CANAL_DO_VIZINHO = "hefesto_mic_00009e"


PONTE_DO_VIZINHO = "hefesto_dualsense_bt_00009e"


BLUEZ_DO_VIZINHO = "bluez_input.E8_47_3A_00_00_9E.0"


CABO = (
    "alsa_input.usb-Sony_Interactive_Entertainment_DualSense_Wireless_Controller-00."
    "iec958-stereo"
)


def _hex(uniq: str) -> str:
    return uniq.replace(":", "").lower()


@pytest.mark.parametrize("alheio", [CANAL_DO_VIZINHO, PONTE_DO_VIZINHO, BLUEZ_DO_VIZINHO])
def test_o_no_do_vizinho_sozinho_na_lista_nao_e_dele(alheio: str) -> None:
    assert escolher_fonte([alheio], DELE, [DELE]) is None
    assert escolher_fonte([alheio], DELE, [DELE], CasamentoUSB()) is None


@pytest.mark.parametrize(
    "do_dono", [CANAL_DELE, PONTE_DELE, "bluez_input.E8_47_3A_00_00_5C.0"]
)
def test_o_no_dele_continua_sendo_dele(do_dono: str) -> None:
    assert escolher_fonte([do_dono], DELE, [DELE]) == do_dono
    assert escolher_fonte([CANAL_DO_VIZINHO, do_dono], DELE, [DELE]) == do_dono


@pytest.mark.parametrize("sem_identidade", [CABO, "hefesto_dualsense_bt_hidraw3"])
def test_no_sem_identidade_continua_no_um_para_um(sem_identidade: str) -> None:
    assert escolher_fonte([sem_identidade], DELE, [DELE]) == sem_identidade


def test_o_no_sem_identidade_com_dois_controles_de_som_nao_se_chuta() -> None:
    assert escolher_fonte([CABO], DELE, [DELE, VIZINHO]) is None
    assert escolher_fonte([CABO], DELE, [VIZINHO]) is None


def test_o_monitor_da_saida_do_controle_nunca_e_fonte() -> None:
    monitor = CABO.replace("alsa_input.", "alsa_output.") + ".monitor"
    saida = f"12\t{monitor}\tPipeWire\ts16le\tIDLE\n13\t{CABO}\tPipeWire\ts16le\tSUSPENDED\n"
    assert fontes_dualsense(saida) == [CABO]


def test_o_casamento_usb_nao_entrega_no_com_nome_alheio() -> None:
    usb = CasamentoUSB(por_uniq={DELE: "1-2"}, por_no={CANAL_DO_VIZINHO: "1-2"})
    assert escolher_fonte([CANAL_DO_VIZINHO], DELE, [DELE, VIZINHO], usb) is None


def test_a_identidade_que_o_nome_carrega() -> None:
    assert identidade_no_nome(CANAL_DO_VIZINHO) == "00009e"
    assert identidade_no_nome(PONTE_DO_VIZINHO) == "00009e"
    assert identidade_no_nome(BLUEZ_DO_VIZINHO) == _hex(VIZINHO)
    assert identidade_no_nome(CABO) == ""
    assert identidade_no_nome("hefesto_dualsense_bt_hidraw3") == ""
    assert e_de_outro_controle(CANAL_DO_VIZINHO, DELE) is True
    assert e_de_outro_controle(CANAL_DELE, DELE) is False
    assert e_de_outro_controle(CABO, DELE) is False
    assert e_de_outro_controle(CANAL_DELE, "nao-e-um-mac") is True


def test_a_eleicao_pede_o_canal_dele_em_vez_de_eleger_o_do_vizinho(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    publicadas = [CANAL_DO_VIZINHO]
    pedidos: list[str] = []

    def _pedidor(uniq: str) -> bool:
        pedidos.append(uniq)
        publicadas.append(CANAL_DELE)
        return True

    anterior = elm.registrar_pedidor_de_canal(_pedidor)
    try:
        monkeypatch.setattr(elm, "fontes_de_captura_agora", lambda: list(publicadas))
        monkeypatch.setattr(elm, "casamento_usb_agora", lambda _u: None)
        monkeypatch.setattr(elm, "ESPERA_DO_CANAL_PASSO_S", 0.0)
        fontes, usb = elm.EleitorDeMicrofone()._canal_no_ar(DELE, [DELE])
    finally:
        elm.registrar_pedidor_de_canal(anterior)

    assert pedidos == [DELE]
    assert escolher_fonte(fontes, DELE, [DELE], usb) == CANAL_DELE


class _Servidor:
    def __init__(self) -> None:
        self.modulos: dict[str, bt.ModuloDeCaptura] = {}
        self.escritor: dict[str, bool | None] = {}
        self.descarregados: list[str] = []
        self.recusa_descarregar = False
        self.mudo = False
        self.listagens = 0

    def pôr(self, module_id: str, nome: str, *, escreve: bool | None = False) -> None:
        fifo = f"/run/user/1000/hefesto-{nome}.fifo"
        self.modulos[module_id] = bt.ModuloDeCaptura(module_id=module_id, nome=nome, fifo=fifo)
        self.escritor[fifo] = escreve

    def listar(self) -> list[bt.ModuloDeCaptura] | None:
        self.listagens += 1
        return list(self.modulos.values())

    def alguem_escreve(self, fifo: str) -> bool | None:
        return self.escritor.get(fifo)

    def descarregar(self, module_id: str) -> bool:
        if self.recusa_descarregar:
            return False
        self.descarregados.append(module_id)
        self.modulos.pop(module_id, None)
        return True

    def varredor(self) -> bt_mic.VarredorDeCanaisOrfaos:
        return bt_mic.VarredorDeCanaisOrfaos(
            listar=self.listar,
            alguem_escreve=self.alguem_escreve,
            descarregar=self.descarregar,
            mudo=lambda: self.mudo,
        )


NINGUEM: frozenset[str] = frozenset()


def test_o_orfao_sem_pedido_e_sem_escritor_cai_na_segunda_varredura() -> None:
    servidor = _Servidor()
    servidor.pôr("536870930", CANAL_DO_VIZINHO)
    varredor = servidor.varredor()

    assert varredor.varrer(querem=NINGUEM, de_pe=NINGUEM) == []
    assert servidor.descarregados == []
    assert varredor.varrer(querem=NINGUEM, de_pe=NINGUEM) == [CANAL_DO_VIZINHO]
    assert servidor.descarregados == ["536870930"]


def test_o_canal_de_quem_esta_pedido_fica() -> None:
    servidor = _Servidor()
    servidor.pôr("536870931", CANAL_DELE)
    varredor = servidor.varredor()
    for _ in range(3):
        varredor.varrer(querem=frozenset({_hex(DELE)}), de_pe=NINGUEM)
    assert servidor.descarregados == []


def test_o_canal_de_pe_neste_processo_fica() -> None:
    servidor = _Servidor()
    servidor.pôr("536870932", CANAL_DO_VIZINHO)
    varredor = servidor.varredor()
    for _ in range(3):
        varredor.varrer(querem=NINGUEM, de_pe=frozenset({CANAL_DO_VIZINHO}))
    assert servidor.descarregados == []


def test_canal_com_escritor_fica_mesmo_sem_pedido() -> None:
    servidor = _Servidor()
    servidor.pôr("536870933", CANAL_DO_VIZINHO, escreve=True)
    varredor = servidor.varredor()
    for _ in range(3):
        varredor.varrer(querem=NINGUEM, de_pe=NINGUEM)
    assert servidor.descarregados == []


def test_nao_sei_nunca_derruba() -> None:
    servidor = _Servidor()
    servidor.pôr("536870934", CANAL_DO_VIZINHO, escreve=None)
    varredor = servidor.varredor()
    for _ in range(3):
        varredor.varrer(querem=NINGUEM, de_pe=NINGUEM)
    assert servidor.descarregados == []


def test_o_modulo_que_trocou_de_id_recomeca_a_contagem() -> None:
    servidor = _Servidor()
    servidor.pôr("536870935", CANAL_DO_VIZINHO)
    varredor = servidor.varredor()
    varredor.varrer(querem=NINGUEM, de_pe=NINGUEM)
    servidor.modulos.clear()
    servidor.pôr("536870936", CANAL_DO_VIZINHO)
    varredor.varrer(querem=NINGUEM, de_pe=NINGUEM)
    assert servidor.descarregados == []
    varredor.varrer(querem=NINGUEM, de_pe=NINGUEM)
    assert servidor.descarregados == ["536870936"]


def test_com_o_servidor_mudo_nao_se_varre() -> None:
    servidor = _Servidor()
    servidor.pôr("536870937", CANAL_DO_VIZINHO)
    servidor.mudo = True
    varredor = servidor.varredor()
    for _ in range(3):
        varredor.varrer(querem=NINGUEM, de_pe=NINGUEM)
    assert servidor.listagens == 0
    assert servidor.descarregados == []


def test_o_descarregar_que_recusa_tenta_de_novo_na_proxima() -> None:
    servidor = _Servidor()
    servidor.pôr("536870938", CANAL_DO_VIZINHO)
    servidor.recusa_descarregar = True
    varredor = servidor.varredor()
    varredor.varrer(querem=NINGUEM, de_pe=NINGUEM)
    assert varredor.varrer(querem=NINGUEM, de_pe=NINGUEM) == []
    servidor.recusa_descarregar = False
    assert varredor.varrer(querem=NINGUEM, de_pe=NINGUEM) == [CANAL_DO_VIZINHO]


class _GerenciadorDeMentiraM9:
    def __init__(self) -> None:
        self.pontes: dict[str, Any] = {}

    def reconciliar(self, _nos: list[Any]) -> None:
        return None

    def dormir(self, _segundos: float) -> bool:
        return True

    def parar(self) -> None:
        self.pontes.clear()


def _uma_volta(sub: bt_mic.BtMicSubsystem, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bt, "nos_dualsense_bluetooth", lambda: [])
    monkeypatch.setattr(elm, "fontes_de_captura_agora", lambda: [])
    sub._registro.novidade.set()
    sub._loop()


def test_o_laco_do_supervisor_derruba_o_orfao(monkeypatch: pytest.MonkeyPatch) -> None:
    servidor = _Servidor()
    servidor.pôr("536870939", CANAL_DO_VIZINHO)
    sub = bt_mic.BtMicSubsystem(
        registro=bt_mic.RegistroDePedidosDeCanal(), varredor=servidor.varredor()
    )
    sub._gerenciador = _GerenciadorDeMentiraM9()
    _uma_volta(sub, monkeypatch)
    _uma_volta(sub, monkeypatch)
    assert servidor.descarregados == ["536870939"]


def test_o_laco_nao_derruba_o_canal_de_quem_pediu(monkeypatch: pytest.MonkeyPatch) -> None:
    servidor = _Servidor()
    servidor.pôr("536870940", CANAL_DELE)
    registro = bt_mic.RegistroDePedidosDeCanal()
    registro.pedir(DELE)
    sub = bt_mic.BtMicSubsystem(registro=registro, varredor=servidor.varredor())
    sub._gerenciador = _GerenciadorDeMentiraM9()
    sub._backend = type(
        "Backend", (), {"describe_controllers": lambda self: [{"uniq": DELE, "connected": True}]}
    )()
    for _ in range(3):
        _uma_volta(sub, monkeypatch)
    assert servidor.descarregados == []


def test_sem_varredor_injetado_o_gerenciador_de_mentira_nao_varre_nada() -> None:
    sub = bt_mic.BtMicSubsystem(gerenciador=_GerenciadorDeMentiraM9())
    contexto = type("Ctx", (), {"config": None, "controller": None})()
    asyncio.run(sub.start(contexto))  # type: ignore[arg-type]
    try:
        assert sub._varredor is None
    finally:
        asyncio.run(sub.stop())


_MODULOS = (
    "536870912\tmodule-null-sink\tsink_name=hefesto_som_00009e\t\n"
    "536870919\tmodule-pipe-source\tsource_name=hefesto_mic_00009e"
    " file=/run/user/1000/hefesto-hefesto_mic_00009e.fifo format=s16le"
    " rate=48000 channels=1 source_properties=\"device.description='Microfone"
    " - Controle' priority.session=1500\"\t\n"
    "536870920\tmodule-pipe-source\tsource_name=hefesto_dualsense_bt_00005c"
    " file=/run/user/1000/hefesto-hefesto_dualsense_bt_00005c.fifo format=s16le\t\n"
    "536870921\tmodule-pipe-source\tsource_name=outro_programa file=/tmp/x.fifo\t\n"
)


@pytest.fixture()
def recuo(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> Any:
    class _Relogio:
        agora = 1000.0

        def __call__(self) -> float:
            return self.agora

    relogio = _Relogio()
    monkeypatch.setattr(bt, "PACTL", bt.RecuoDoPactl(relogio=relogio))
    monkeypatch.setattr(bt.shutil, "which", lambda _n: "/usr/bin/pactl")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    return relogio


def test_a_lista_de_modulos_da_casa_le_os_dois_prefixos(recuo: Any) -> None:
    modulos = bt.modulos_de_captura_da_casa(lambda _argv: _MODULOS)
    assert modulos == [
        bt.ModuloDeCaptura(
            "536870919", "hefesto_mic_00009e", "/run/user/1000/hefesto-hefesto_mic_00009e.fifo"
        ),
        bt.ModuloDeCaptura(
            "536870920",
            "hefesto_dualsense_bt_00005c",
            "/run/user/1000/hefesto-hefesto_dualsense_bt_00005c.fifo",
        ),
    ]


def test_quem_escreve_no_fifo_e_o_o_wronly_de_verdade(tmp_path: Any) -> None:
    fifo = str(tmp_path / "hefesto-hefesto_mic_00009e.fifo")
    os.mkfifo(fifo)
    como_o_servidor = os.open(fifo, os.O_RDWR | os.O_NONBLOCK)
    try:
        assert bt.alguem_escreve_no_fifo(fifo) is False
        escritor = os.open(fifo, os.O_WRONLY | os.O_NONBLOCK)
        try:
            assert bt.alguem_escreve_no_fifo(fifo) is True
            os.unlink(fifo)
            assert bt.alguem_escreve_no_fifo(fifo) is True
        finally:
            os.close(escritor)
        assert bt.alguem_escreve_no_fifo(fifo) is False
    finally:
        os.close(como_o_servidor)
    assert bt.alguem_escreve_no_fifo("") is None


def _estoura_pela_porta(argv: list[str] | None = None, prazo: float = 5.0) -> None:
    from hefesto_dualsense4unix.integrations import porta_do_som

    def _estoura(pedido: list[str], **opcoes: Any) -> Any:
        raise subprocess.TimeoutExpired(pedido, opcoes["timeout"])

    with patch.object(porta_do_som.subprocess, "run", _estoura), patch.object(
        porta_do_som.shutil, "which", lambda nome: f"/usr/bin/{nome}"
    ), contextlib.suppress(subprocess.TimeoutExpired):
        porta_do_som.rodar_o_comando_do_som(argv or ["pactl", "info"], prazo=prazo)


class _PactlQueTrava:
    def __init__(self) -> None:
        self.chamadas: list[list[str]] = []
        self.mudo = False

    def __call__(self, argv: list[str]) -> str | None:
        self.chamadas.append(argv)
        if self.mudo:
            return _estoura_pela_porta(argv)
        return ""

    def verbos(self) -> list[str]:
        return [argv[1] for argv in self.chamadas if len(argv) > 1]


class _PactlQueTravaNaSonda(_PactlQueTrava):
    def __call__(self, argv: list[str]) -> str | None:
        if argv == ["pactl", "list", "modules", "short"]:
            self.chamadas.append(argv)
            return _estoura_pela_porta(argv)
        return super().__call__(argv)


class _FilhoM9:
    pid = 4242
    terminado = False

    def poll(self) -> int | None:
        return 0 if self.terminado else None

    def terminate(self) -> None:
        self.terminado = True

    def wait(self, timeout: float | None = None) -> int:
        return 0


class _LancadorM9:
    def __init__(self) -> None:
        self.lancados: list[list[str]] = []

    def __call__(self, argv: list[str]) -> _FilhoM9:
        self.lancados.append(list(argv))
        os.mkfifo(argv[2][: -len(".conf")] + ".fifo")
        return _FilhoM9()


def test_o_recuo_cresce_ate_o_teto_e_zera_na_resposta(recuo: Any) -> None:
    esperas = []
    for _ in range(6):
        _estoura_pela_porta()
        esperas.append(bt.PACTL.espera_s)
    assert esperas == [5.0, 10.0, 20.0, 40.0, 60.0, 60.0]
    assert bt.pactl_mudo() is True
    recuo.agora += 61.0
    assert bt.pactl_mudo() is False
    bt.PACTL.respondeu()
    assert bt.PACTL.espera_s == 0.0


def test_a_sondagem_que_estoura_o_prazo_nao_se_repete_no_ciclo_seguinte(recuo: Any) -> None:
    pactl, lancar = _PactlQueTravaNaSonda(), _LancadorM9()
    primeira = bt.SourceVirtualPipeWire(nome=CANAL_DELE, descricao="Teste", runner=pactl, lancar=lancar)
    assert primeira.iniciar() is False
    assert pactl.verbos() == ["list"]
    assert bt.pactl_mudo() is True

    antes = len(pactl.chamadas)
    seguinte = bt.SourceVirtualPipeWire(nome=CANAL_DELE, descricao="Teste", runner=pactl, lancar=lancar)
    assert seguinte.iniciar() is False
    assert len(pactl.chamadas) == antes
    assert lancar.lancados == []


def test_vencido_o_recuo_a_sondagem_vem_antes_do_load(recuo: Any) -> None:
    pactl = _PactlQueTrava()
    pactl.mudo = True
    _estoura_pela_porta()
    recuo.agora += bt.RECUO_PISO_S
    lancar = _LancadorM9()
    source = bt.SourceVirtualPipeWire(nome=CANAL_DELE, descricao="Teste", runner=pactl, lancar=lancar)
    assert source.iniciar() is False
    assert pactl.verbos() == ["list"]
    assert lancar.lancados == []
    assert bt.PACTL.espera_s == 10.0

    recuo.agora += 10.0
    pactl.mudo = False
    source = bt.SourceVirtualPipeWire(nome=CANAL_DELE, descricao="Teste", runner=pactl, lancar=lancar)
    source._abrir_fifo = lambda: True  # type: ignore[method-assign]
    assert source.iniciar() is True
    assert pactl.verbos()[-2:] == ["list", "--format=json"] and len(lancar.lancados) == 1
    assert bt.PACTL.espera_s == 0.0
    source.parar()


def test_parar_e_estado_com_o_servidor_mudo_nao_perguntam(recuo: Any) -> None:
    pactl = _PactlQueTrava()
    source = bt.SourceVirtualPipeWire(nome=CANAL_DELE, descricao="Teste", runner=pactl)
    filho = source._processo = _FilhoM9()
    _estoura_pela_porta()
    assert source.estado() is None
    source.parar()
    assert pactl.chamadas == []
    assert source._processo is None and filho.terminado


class _Decodador:
    def decodificar(self, _quadro: bytes) -> bytes | None:
        return None

    def close(self) -> None:
        return None


def test_o_supervisor_nao_repete_a_sondagem_no_ciclo_seguinte(
    recuo: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    pactl, lancar = _PactlQueTravaNaSonda(), _LancadorM9()
    real = bt.SourceVirtualPipeWire

    def _source(**kw: Any) -> Any:
        return real(runner=pactl, lancar=lancar, **kw)

    monkeypatch.setattr(bt, "SourceVirtualPipeWire", _source)
    monkeypatch.setattr(canal, "SourceVirtualPipeWire", _source)
    monkeypatch.setattr(canal, "_rodar_pactl", lambda _argv: True)

    def _ponte(no: bt.NoDualSenseBT) -> bt.PonteMicBluetooth:
        return bt.PonteMicBluetooth(
            no, opener=lambda _c: os.open(os.devnull, os.O_RDWR), decodificador=_Decodador()
        )

    gerenciador = bt.GerenciadorMicBluetooth(fabrica=_ponte)
    no = bt.NoDualSenseBT(caminho="/dev/hidraw-5c", uniq=DELE, produto=0x0CE6)
    try:
        gerenciador.reconciliar([no])
        gerenciador.reconciliar([no])
    finally:
        gerenciador.parar()
        for uniq in list(canal.de_pe()):
            canal.fechar(uniq)
    assert pactl.chamadas.count(["pactl", "list", "modules", "short"]) == 1
    assert lancar.lancados == []


def test_o_canal_do_cabo_espera_o_servidor_voltar(
    recuo: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    perguntas: list[str] = []
    monkeypatch.setattr(elm, "fontes_de_captura_agora", lambda: perguntas.append("fontes") or [])
    sub = bt_mic.BtMicSubsystem(registro=bt_mic.RegistroDePedidosDeCanal())
    _estoura_pela_porta()
    sub._abrir_os_canais_do_cabo([_hex(DELE)])
    assert perguntas == []
    recuo.agora += bt.RECUO_PISO_S
    sub._abrir_os_canais_do_cabo([_hex(DELE)])
    assert perguntas == ["fontes"]


def test_o_no_velho_de_quem_esta_pedido_cai_como_sobra() -> None:
    servidor = _Servidor()
    servidor.pôr("536870950", CANAL_VELHO_DELE)
    varredor = servidor.varredor()
    querem = frozenset({_hex(DELE)})
    assert varredor.varrer(querem=querem, de_pe=NINGUEM) == []
    assert varredor.varrer(querem=querem, de_pe=NINGUEM) == [CANAL_VELHO_DELE]


def test_com_o_no_velho_e_o_novo_a_eleicao_fica_com_o_novo() -> None:
    assert escolher_fonte([CANAL_VELHO_DELE, CANAL_DELE], DELE, [DELE]) == CANAL_DELE
    assert escolher_fonte(
        [CANAL_VELHO_DELE, "hefesto_dualsense_bt_00005c", PONTE_DELE], DELE, [DELE]
    ) == PONTE_DELE
    assert e_de_outro_controle(CANAL_VELHO_DELE, DELE) is False
    assert e_de_outro_controle(CANAL_DO_VIZINHO, DELE) is True


P1_M10 = "aa:bb:cc:00:00:01"


P2_M10 = "aa:bb:cc:00:00:02"


CABO_1 = f"{_ALSA}-00.iec958-stereo"


CABO_2 = f"{_ALSA}-00.2.iec958-stereo"


def _pactl(*nomes: str) -> str:
    return "\n".join(
        f"{600 + i}\t{nome}\tPipeWire\ts16le 2ch 48000Hz\tSUSPENDED"
        for i, nome in enumerate(nomes)
    )


def _usb_do_cabo() -> CasamentoUSB:
    return CasamentoUSB(
        por_uniq={P1_M10: "usb-1", P2_M10: "usb-2"},
        por_no={CABO_1: "usb-1", CABO_2: "usb-2"},
    )


class SourceDeMentira:
    vivas: ClassVar[list[SourceDeMentira]] = []

    def __init__(self, *, nome: str, descricao: str, **_: object) -> None:
        self.nome = nome
        self.descricao = descricao
        self.iniciou = 0
        self.parou = 0
        SourceDeMentira.vivas.append(self)

    def iniciar(self) -> bool:
        self.iniciou += 1
        return True

    def parar(self) -> None:
        self.parou += 1


class SourceQueRecusa(SourceDeMentira):
    def iniciar(self) -> bool:
        self.iniciou += 1
        return False


PACTL_PEDIDO: list[list[str]] = []


@pytest.fixture
def _mesa_limpa(monkeypatch):
    PACTL_PEDIDO.clear()
    SourceDeMentira.vivas = []
    monkeypatch.setattr(canal, "_rodar_pactl", lambda argv: PACTL_PEDIDO.append(argv) or True)
    for uniq in list(canal.de_pe()):
        canal.fechar(uniq)
    yield
    for uniq in list(canal.de_pe()):
        canal.fechar(uniq)


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_nome_carrega_a_identidade_do_controle() -> None:
    assert canal.nome_do_canal(P1_M10) == f"hefesto_mic_{canal_bt.marca_do_aparelho(P1_M10)}"
    assert canal.nome_do_canal(P2_M10) == f"hefesto_mic_{canal_bt.marca_do_aparelho(P2_M10)}"
    assert "000001" not in canal.nome_do_canal(P1_M10)


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_dois_controles_nao_dividem_o_nome() -> None:
    assert canal.nome_do_canal(P1_M10) != canal.nome_do_canal(P2_M10)


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_separador_do_endereco_nao_muda_o_nome() -> None:
    nomes = {canal.nome_do_canal(f) for f in (P1_M10, P1_M10.upper(), P1_M10.replace(":", "-"))}
    assert len(nomes) == 1


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_sem_endereco_nao_ha_canal() -> None:
    for lixo in ("sem-identidade", "", "abc", "DualSense Wireless Controller"):
        assert canal.nome_do_canal(lixo) == ""


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_caminho_de_volta_reconhece_so_o_nosso() -> None:
    assert sufixo_do_canal_do_mic(canal.nome_do_canal(P1_M10)) == canal_bt.marca_do_aparelho(P1_M10)
    assert sufixo_do_canal_do_mic(f"{PREFIXO_SOURCE_PONTE_BT}000001") == ""
    assert sufixo_do_canal_do_mic("alsa_input.usb-Sony_DualSense-00") == ""
    assert not hasattr(canal, "sufixo_do_canal")


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_os_dois_prefixos_convivem_e_nao_se_confundem() -> None:
    do_radio = f"{PREFIXO_SOURCE_PONTE_BT}000001"
    do_canal = canal.nome_do_canal(P1_M10)
    assert sufixo_da_ponte_bt(do_radio) == "000001"
    assert sufixo_da_ponte_bt(do_canal) == ""
    assert sufixo_do_canal_do_mic(do_canal) == canal_bt.marca_do_aparelho(P1_M10)
    assert sufixo_do_canal_do_mic(do_radio) == ""


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_a_prioridade_vem_do_dono_e_nao_de_um_literal() -> None:
    assert canal.prioridade() == PRIORIDADE_SESSAO_DA_PONTE


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_as_propriedades_ficam_no_espaco_de_nome_do_hefesto() -> None:
    props = canal.propriedades_do_canal(P1_M10)
    assert props
    assert all(k.startswith(PREFIXO_PROPRIEDADE_HEFESTO) for k in props)
    assert f"{PREFIXO_PROPRIEDADE_HEFESTO}uniq" not in props
    assert [f"{k}={v}" for k, v in props.items() if k.endswith("controle")] == list(
        campo_do_controle(P1_M10)
    )


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_pedir_duas_vezes_sobe_um_no_so() -> None:
    a = canal.abrir(P1_M10, "Microfone do P1", fabrica=SourceDeMentira)
    b = canal.abrir(P1_M10, "Microfone do P1", fabrica=SourceDeMentira)
    assert a is not None and a is b
    assert len(SourceDeMentira.vivas) == 1
    assert canal.de_pe() == {P1_M10: canal.nome_do_canal(P1_M10)}


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_dois_controles_sobem_dois_nos() -> None:
    canal.abrir(P1_M10, "P1", fabrica=SourceDeMentira)
    canal.abrir(P2_M10, "P2", fabrica=SourceDeMentira)
    assert canal.de_pe() == {
        P1_M10: canal.nome_do_canal(P1_M10),
        P2_M10: canal.nome_do_canal(P2_M10),
    }


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_fechar_derruba_so_o_pedido() -> None:
    canal.abrir(P1_M10, "P1", fabrica=SourceDeMentira)
    canal.abrir(P2_M10, "P2", fabrica=SourceDeMentira)
    assert canal.fechar(P1_M10) is True
    assert canal.fechar(P1_M10) is False
    assert list(canal.de_pe()) == [P2_M10]


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_que_nao_subiu_nao_fica_pela_metade() -> None:
    assert canal.abrir(P1_M10, "P1", fabrica=SourceQueRecusa) is None
    assert canal.de_pe() == {}


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_gesto_do_usuario_nunca_vira_traceback() -> None:
    class SourceQueExplode(SourceDeMentira):
        def iniciar(self) -> bool:
            raise RuntimeError("o pactl não estava lá")

    assert canal.abrir(P1_M10, "P1", fabrica=SourceQueExplode) is None
    assert canal.de_pe() == {}


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_sem_identidade_nao_sobe_no_nenhum() -> None:
    assert canal.abrir("sem-identidade", "?", fabrica=SourceDeMentira) is None
    assert SourceDeMentira.vivas == []


class ProcessoDeMentira:
    lancados: ClassVar[list[list[str]]] = []

    def __init__(self, argv: list[str], pcm: bytes = b"\x01\x02" * 64) -> None:
        self.argv = argv
        self.stdout = io.BytesIO(pcm)
        self.terminou = 0
        self.matou = 0
        ProcessoDeMentira.lancados.append(argv)

    def terminate(self) -> None:
        self.terminou += 1

    def kill(self) -> None:
        self.matou += 1

    def wait(self, timeout: float | None = None) -> int:
        return 0


class SourceQueGuardaOPcm(SourceDeMentira):
    def __init__(self, *, nome: str, descricao: str, **kw: object) -> None:
        super().__init__(nome=nome, descricao=descricao, **kw)
        self.recebido = bytearray()
        self.taxa_hz = 48000
        self.canais = 1

    def calar(self) -> None:
        self.calou = bytes(self.recebido)

    def escrever(self, pcm: bytes) -> bool:
        self.recebido += pcm
        return True


@pytest.fixture
def _sem_processos_de_mentira():
    ProcessoDeMentira.lancados = []
    yield


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_sem_fonte_o_no_sobe_mudo() -> None:
    source = canal.abrir(P1_M10, "P1", fabrica=SourceQueGuardaOPcm, lancar=ProcessoDeMentira)
    assert canal.de_pe() == {P1_M10: canal.nome_do_canal(P1_M10)}
    assert ProcessoDeMentira.lancados == []
    assert source is not None and bytes(source.recebido) == b""


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_cabo_entra_no_no_pela_porta_publica_do_mecanismo() -> None:
    source = canal.abrir(
        P1_M10, "P1", fonte=CABO_1, fabrica=SourceQueGuardaOPcm, lancar=ProcessoDeMentira
    )
    assert source is not None
    for _ in range(200):
        if source.recebido:
            break
        time.sleep(0.005)
    assert bytes(source.recebido) == b"\x01\x02" * 64
    assert len(ProcessoDeMentira.lancados) == 1
    assert f"--device={CABO_1}" in ProcessoDeMentira.lancados[0]


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_leitor_pergunta_o_formato_ao_no_e_nao_a_uma_constante() -> None:
    argv = canal.argv_do_alimentador(P1_M10, CABO_1, taxa_hz=48000, canais=1)
    assert "--rate=48000" in argv and "--channels=1" in argv
    assert "--format=s16le" in argv and "--raw" in argv
    assert f"--device={CABO_1}" in argv
    assert argv[0] == "parec"


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_leitor_pede_latencia_curta_e_o_numero_e_medido() -> None:
    argv = canal.argv_do_alimentador(P1_M10, CABO_1, taxa_hz=48000, canais=1)
    pedidos = [a for a in argv if a.startswith("--latency-msec=")]
    assert pedidos
    assert 0 < int(pedidos[0].split("=")[1]) <= 85


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_leitor_leva_as_propriedades_uma_por_argv() -> None:
    argv = canal.argv_do_alimentador(P1_M10, CABO_1, taxa_hz=48000, canais=1)
    props = [a for a in argv if a.startswith("--property=")]
    assert len(canal.propriedades_do_canal(P1_M10)) >= 2
    assert (len(props) == len(canal.propriedades_do_canal(P1_M10)) + len(
        canal.PROPRIEDADES_DE_NAO_CAIR) + len(canal.SEM_MEMORIA))
    for pedaco in argv:
        assert " " not in pedaco


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_fechar_mata_o_leitor_antes_de_derrubar_o_no() -> None:
    vivos: list[ProcessoDeMentira] = []

    def lancar(argv: list[str]) -> ProcessoDeMentira:
        processo = ProcessoDeMentira(argv)
        vivos.append(processo)
        return processo

    source = canal.abrir(P1_M10, "P1", fonte=CABO_1, fabrica=SourceQueGuardaOPcm, lancar=lancar)
    assert canal.fechar(P1_M10) is True
    assert vivos and vivos[0].terminou + vivos[0].matou >= 1
    assert source is not None and source.parou == 1
    assert canal.de_pe() == {}


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_leitor_que_nao_lanca_nao_derruba_o_canal() -> None:
    def nao_lanca(_argv: list[str]) -> object:
        raise OSError("parec não está instalado")

    source = canal.abrir(P1_M10, "P1", fonte=CABO_1, fabrica=SourceQueGuardaOPcm, lancar=nao_lanca)
    assert source is not None
    assert canal.de_pe() == {P1_M10: canal.nome_do_canal(P1_M10)}
    assert bytes(source.recebido) == b""


def _fifo_com_livre(caminho: str, livre: int) -> tuple[int, int]:
    os.mkfifo(caminho)
    r = os.open(caminho, os.O_RDONLY | os.O_NONBLOCK)
    w = os.open(caminho, os.O_WRONLY | os.O_NONBLOCK)
    tamanho = fcntl.fcntl(w, canal_bt._F_SETPIPE_SZ, canal_bt._FIFO_BYTES)
    os.write(w, b"\x00" * (tamanho - livre))
    return r, w


def _quanto_entra(caminho: str, *, pedaco: int, livre: int) -> tuple[int, int]:
    r, w = _fifo_com_livre(caminho, livre)
    entrou = perdido = 0
    bloco = b"\x01" * pedaco
    try:
        while True:
            try:
                n = os.write(w, bloco)
            except BlockingIOError:
                perdido = pedaco
                break
            entrou += n
            if n != pedaco:
                perdido = pedaco - n
                break
    finally:
        os.close(r)
        os.close(w)
    return entrou, perdido


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_pedaco_do_cabo_tem_a_duracao_do_quadro_do_radio() -> None:
    assert canal.pedaco_do_bombeador(
        taxa_hz=canal_bt.MIC_TAXA_HZ, canais=canal_bt.MIC_CANAIS
    ) == canal_bt.MIC_BYTES_POR_QUADRO


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_pedaco_acompanha_o_formato_do_no_e_nunca_desalinha_a_amostra() -> None:
    quadro = canal_bt.MIC_BYTES_POR_AMOSTRA
    for taxa, canais in ((48000, 1), (48000, 2), (16000, 1), (44100, 2)):
        pedaco = canal.pedaco_do_bombeador(taxa_hz=taxa, canais=canais)
        assert pedaco % (quadro * canais) == 0
        ms = pedaco / (taxa * canais * quadro) * 1000
        alvo = canal_bt.MIC_AMOSTRAS_POR_QUADRO / canal_bt.MIC_TAXA_HZ * 1000
        assert abs(ms - alvo) < 1.0


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_um_descarte_no_cabo_nao_custa_mais_voz_que_um_no_radio(tmp_path) -> None:
    pedaco = canal.pedaco_do_bombeador(taxa_hz=canal_bt.MIC_TAXA_HZ, canais=canal_bt.MIC_CANAIS)
    livre = canal_bt._FIFO_BYTES // 4
    entrou, perdido = _quanto_entra(str(tmp_path / "cabo.fifo"), pedaco=pedaco, livre=livre)
    assert entrou > 0
    assert perdido <= canal_bt.MIC_BYTES_POR_QUADRO


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_bombeador_le_o_pedaco_do_no_e_nao_de_um_literal() -> None:
    no = SourceQueGuardaOPcm(nome=canal.nome_do_canal(P1_M10), descricao="P1")
    no.canais = 2
    alim = canal._Alimentador(P1_M10, CABO_1, no, lancar=ProcessoDeMentira)
    assert alim.iniciar() is True
    alim.parar()
    assert no.calou == bytes(no.recebido)

    esperado = canal.pedaco_do_bombeador(taxa_hz=no.taxa_hz, canais=no.canais)
    assert alim._pedaco == esperado
    assert (esperado != canal.pedaco_do_bombeador(
        taxa_hz=canal_bt.MIC_TAXA_HZ, canais=canal_bt.MIC_CANAIS
    ))
    assert "--channels=2" in ProcessoDeMentira.lancados[-1]
    assert f"--device={CABO_1}" in ProcessoDeMentira.lancados[-1], "audio.microfone"


def _bloco_m10(indice: int, fonte: int, props: dict[str, str]) -> str:
    return pj.texto(pj.fluxo(indice, fonte, tipo="source", props=props))


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_alimentador_nao_conta_como_ouvinte() -> None:
    so_o_espaco = dict(canal.propriedades_do_canal(P1_M10))
    so_o_espaco["application.name"] = "gravador-qualquer"
    completo = dict(canal.propriedades_do_canal(P1_M10))
    completo["application.name"] = canal.NOME_DO_CLIENTE_ALIMENTADOR
    for props in (so_o_espaco, completo):
        ouvindo, pausados = ouvintes_por_fonte(
            _bloco_m10(1, 600, props), _pactl(CABO_1), raiz_proc="/proc/nao-existe"
        )
        assert ouvindo == {}
        assert pausados == {}


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_as_propriedades_do_alimentador_sao_as_que_a_outra_peca_reconhece() -> None:
    stream = StreamDeCaptura(
        indice=1, fonte=600, corked=False, props=dict(canal.propriedades_do_canal(P1_M10))
    )
    assert e_stream_do_hefesto(stream, raiz_proc="/proc/nao-existe") is True


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_app_do_usuario_no_canal_novo_continua_contando_como_ouvinte(tmp_path) -> None:
    for pid, cmd, ppid in (
        (4242, f"obs --record --device={canal.nome_do_canal(P1_M10)}", 4000),
        (4000, "/usr/bin/bash", 1),
    ):
        d = tmp_path / str(pid)
        d.mkdir()
        (d / "cmdline").write_bytes(cmd.replace(" ", "\0").encode() + b"\0")
        (d / "stat").write_text(f"{pid} (x) S {ppid} 0 0 0")

    stream = StreamDeCaptura(
        indice=1,
        fonte=600,
        corked=False,
        props={"application.name": "OBS Studio", "application.process.id": "4242"},
    )
    assert e_stream_do_hefesto(stream, tmp_path) is False


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_no_com_identidade_chega_a_lista_de_fontes() -> None:
    saida = _pactl(CABO_1, canal.nome_do_canal(P1_M10))
    assert canal.nome_do_canal(P1_M10) in fontes_dualsense(saida)


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_a_regra_0_vence_o_no_do_transporte() -> None:
    fontes = fontes_dualsense(
        _pactl(CABO_1, CABO_2, canal.nome_do_canal(P1_M10), canal.nome_do_canal(P2_M10))
    )
    usb = _usb_do_cabo()
    assert escolher_fonte(fontes, P1_M10, [P1_M10, P2_M10], usb) == canal.nome_do_canal(P1_M10)
    assert escolher_fonte(fontes, P2_M10, [P1_M10, P2_M10], usb) == canal.nome_do_canal(P2_M10)


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_a_regra_0_nao_entrega_o_no_do_vizinho() -> None:
    fontes = fontes_dualsense(_pactl(CABO_1, CABO_2, canal.nome_do_canal(P1_M10)))
    usb = _usb_do_cabo()
    assert escolher_fonte(fontes, P1_M10, [P1_M10, P2_M10], usb) == canal.nome_do_canal(P1_M10)
    assert escolher_fonte(fontes, P2_M10, [P1_M10, P2_M10], usb) == CABO_2


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_as_quatro_regras_antigas_continuam_vivas() -> None:
    fontes = fontes_dualsense(_pactl(CABO_1, CABO_2))
    usb = _usb_do_cabo()
    assert escolher_fonte(fontes, P1_M10, [P1_M10, P2_M10], usb) == CABO_1
    assert escolher_fonte(fontes, P2_M10, [P1_M10, P2_M10], usb) == CABO_2
    ponte = f"{PREFIXO_SOURCE_PONTE_BT}000001"
    assert escolher_fonte([ponte], P1_M10, [P1_M10, P2_M10], None) == ponte


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_a_regra_0_cobre_os_quatro_chamadores_de_uma_vez() -> None:
    fontes = fontes_dualsense(_pactl(CABO_1, CABO_2, canal.nome_do_canal(P1_M10)))
    ouvindo, _ = ouvintes_por_fonte(
        _bloco_m10(1, 602, {"application.name": "Google Chrome input"}),
        _pactl(CABO_1, CABO_2, canal.nome_do_canal(P1_M10)),
        raiz_proc="/proc/nao-existe",
    )
    assert ouvindo == {canal.nome_do_canal(P1_M10): ["Google Chrome input"]}
    assert escolher_fonte(fontes, P1_M10, [P1_M10, P2_M10], _usb_do_cabo()) in ouvindo


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_canal_nasce_mudo_e_o_produto_desmuta() -> None:
    source = canal.abrir(P1_M10, "P1", fabrica=SourceQueGuardaOPcm, lancar=ProcessoDeMentira)
    assert source is not None
    assert ["pactl", "set-source-mute", canal.nome_do_canal(P1_M10), "0"] in PACTL_PEDIDO


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_desmutar_nao_levanta_quando_nao_ha_pactl() -> None:
    def explode(_argv: list[str]) -> bool:
        raise OSError("pactl não está lá")

    assert canal.desmutar(canal.nome_do_canal(P1_M10), rodar=explode) is False


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_canal_sobe_mesmo_que_o_desmute_falhe() -> None:
    source = canal.abrir(
        P1_M10, "P1", fabrica=SourceQueGuardaOPcm, lancar=ProcessoDeMentira,
        rodar=lambda _argv: False,
    )
    assert source is not None
    assert canal.de_pe() == {P1_M10: canal.nome_do_canal(P1_M10)}


HIFI_1 = f"{_ALSA}-00.HiFi__Mic__source"


HIFI_2 = f"{_ALSA}-00.2.HiFi__Mic__source"


MIC_DO_PC = "alsa_input.pci-0000_75_00.6.analog-stereo"


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_leitor_nunca_cai_em_outra_fonte() -> None:
    argv = canal.argv_do_alimentador(P1_M10, CABO_1, taxa_hz=48000, canais=1)
    assert "--property=node.dont-fallback=true" in argv
    assert "--property=node.dont-reconnect=true" in argv


class ParecDeVerdade:
    vivos: ClassVar[list[ParecDeVerdade]] = []

    def __init__(self, argv: list[str]) -> None:
        self.argv = argv
        leitura, self._escrita = os.pipe()
        self.stdout = os.fdopen(leitura, "rb", buffering=0)
        self.terminou = 0
        ParecDeVerdade.vivos.append(self)

    @property
    def fonte(self) -> str:
        return next(a.split("=", 1)[1] for a in self.argv if a.startswith("--device="))

    def morrer(self) -> None:
        if self._escrita >= 0:
            os.close(self._escrita)
            self._escrita = -1

    def terminate(self) -> None:
        self.terminou += 1
        self.morrer()

    def kill(self) -> None:
        self.morrer()

    def wait(self, timeout: float | None = None) -> int:
        return 0

    def poll(self) -> int | None:
        return None if self._escrita >= 0 else 0


class SourceDeCabo(SourceQueGuardaOPcm):
    def no_ar(self) -> bool:
        return True

    def fonte_no_ar(self, _nome: str) -> None:
        return None


class _PlacaDoCabo:
    def __init__(self) -> None:
        self.fontes = [CABO_1, CABO_2]
        self.usb = {CABO_1: "usb-1", CABO_2: "usb-2"}

    def trocar_de_perfil(self) -> None:
        self.fontes = [HIFI_1, HIFI_2]
        self.usb = {HIFI_1: "usb-1", HIFI_2: "usb-2"}

    def pactl(self, argv: list[str]) -> str | None:
        if argv[:4] == ["pactl", "list", "sources", "short"]:
            return _pactl(MIC_DO_PC, *self.fontes)
        return None

    def eleger(self, uniq: str) -> str | None:
        fontes = [f for f in fontes_dualsense(_pactl(MIC_DO_PC, *self.fontes))
                  if not f.startswith(canal.PREFIXO_CANAL)]
        usb = CasamentoUSB(por_uniq={P1_M10: "usb-1", P2_M10: "usb-2"}, por_no=dict(self.usb))
        return escolher_fonte(fontes, uniq, [P1_M10, P2_M10], usb)


@pytest.fixture
def placa(monkeypatch: pytest.MonkeyPatch):
    from hefesto_dualsense4unix.integrations import alto_falante_bt

    ParecDeVerdade.vivos = []
    placa = _PlacaDoCabo()
    monkeypatch.setattr(alto_falante_bt, "rodar_pactl", placa.pactl)
    monkeypatch.setattr(canal, "_a_palavra_do_usuario", lambda _uniq: None)
    monkeypatch.setattr(canal.microfone_filtrado, "voz_no_ar", lambda *_a, **_k: None)
    monkeypatch.setattr(canal, "_filtrar", lambda *_a, **_k: None)
    yield placa
    for uniq in list(canal.de_pe()):
        canal.fechar(uniq)
    for parec in ParecDeVerdade.vivos:
        parec.morrer()


def _esperar_a_morte(*parecs: ParecDeVerdade) -> None:
    for parec in parecs:
        parec.morrer()
    alvos = [a for a in canal._ALIMENTANDO.values() if a._proc in parecs]
    for _ in range(400):
        if all(a.morreu() for a in alvos):
            return
        time.sleep(0.005)


def _abrir_no_cabo(placa: _PlacaDoCabo, uniq: str, fonte: str):
    return canal.abrir(
        uniq, uniq, fonte=fonte, fabrica=SourceDeCabo, lancar=ParecDeVerdade,
        eleger=placa.eleger,
    )


def _vivos_de(fonte: str) -> list[ParecDeVerdade]:
    return [p for p in ParecDeVerdade.vivos if p.fonte == fonte and p.poll() is None]


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_a_placa_que_troca_de_perfil_leva_o_canal_a_fonte_nova_do_controle(placa) -> None:
    _abrir_no_cabo(placa, P1_M10, CABO_1)
    _abrir_no_cabo(placa, P2_M10, CABO_2)
    assert [p.fonte for p in ParecDeVerdade.vivos] == [CABO_1, CABO_2]
    placa.trocar_de_perfil()
    _esperar_a_morte(*ParecDeVerdade.vivos)
    canal.reerguer_o_que_sumiu(lancar=ParecDeVerdade)
    assert len(_vivos_de(HIFI_1)) == 1
    assert len(_vivos_de(HIFI_2)) == 1
    fontes = [p.fonte for p in ParecDeVerdade.vivos]
    assert MIC_DO_PC not in fontes
    assert fontes.count(CABO_1) == 1 and fontes.count(CABO_2) == 1
    canal.reerguer_o_que_sumiu(lancar=ParecDeVerdade)
    assert len(ParecDeVerdade.vivos) == 4


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_nome_que_some_com_o_leitor_vivo_tambem_se_troca(placa) -> None:
    _abrir_no_cabo(placa, P1_M10, CABO_1)
    placa.trocar_de_perfil()
    canal.reerguer_o_que_sumiu(lancar=ParecDeVerdade)
    assert ParecDeVerdade.vivos[0].terminou >= 1
    assert [p.fonte for p in ParecDeVerdade.vivos] == [CABO_1, HIFI_1]


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_sem_fonte_do_controle_o_canal_fica_sem_cabo_e_nunca_le_o_pc(placa) -> None:
    _abrir_no_cabo(placa, P1_M10, CABO_1)
    placa.fontes, placa.usb = [], {}
    _esperar_a_morte(*ParecDeVerdade.vivos)
    canal.reerguer_o_que_sumiu(lancar=ParecDeVerdade)
    assert len(ParecDeVerdade.vivos) == 1
    placa.trocar_de_perfil()
    canal.reerguer_o_que_sumiu(lancar=ParecDeVerdade)
    assert [p.fonte for p in ParecDeVerdade.vivos] == [CABO_1, HIFI_1]


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_a_placa_sumida_sem_outra_se_diz_uma_vez_e_nao_a_cada_volta(placa, caplog) -> None:
    _abrir_no_cabo(placa, P1_M10, CABO_1)
    placa.fontes, placa.usb = [], {}
    _esperar_a_morte(*ParecDeVerdade.vivos)
    with caplog.at_level("WARNING", logger=canal.logger.name):
        for _ in range(4):
            canal.reerguer_o_que_sumiu(lancar=ParecDeVerdade)
        placa.trocar_de_perfil()
        canal.reerguer_o_que_sumiu(lancar=ParecDeVerdade)
    ditas = [r.__dict__.get("eleita") for r in caplog.records
             if r.getMessage() == "canal_do_mic_fonte_sumiu_do_servidor"]
    assert ditas == ["", HIFI_1]


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_a_palavra_que_abre_depois_da_troca_le_a_fonte_nova(placa, monkeypatch) -> None:
    monkeypatch.setattr(canal, "_a_palavra_do_usuario", lambda _uniq: False)
    _abrir_no_cabo(placa, P1_M10, CABO_1)
    assert ParecDeVerdade.vivos == []
    placa.trocar_de_perfil()
    canal.reerguer_o_que_sumiu(lancar=ParecDeVerdade)
    assert ParecDeVerdade.vivos == []
    canal._alimentador_segue_a_palavra(P1_M10, False, lancar=ParecDeVerdade)
    assert [p.fonte for p in ParecDeVerdade.vivos] == [HIFI_1]


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_a_palavra_que_abre_com_o_nome_sumido_se_elege_sem_esperar_a_volta(placa, monkeypatch):
    monkeypatch.setattr(canal, "_a_palavra_do_usuario", lambda _uniq: False)
    _abrir_no_cabo(placa, P1_M10, CABO_1)
    placa.trocar_de_perfil()
    canal._alimentador_segue_a_palavra(P1_M10, False, lancar=ParecDeVerdade)
    assert [p.fonte for p in ParecDeVerdade.vivos] == [HIFI_1]


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_renomear_depois_da_troca_le_a_fonte_nova(placa) -> None:
    _abrir_no_cabo(placa, P1_M10, CABO_1)
    placa.trocar_de_perfil()
    canal.renomear(P1_M10, "Microfone - Controle 2", fabrica=SourceDeCabo, lancar=ParecDeVerdade)
    assert [p.fonte for p in ParecDeVerdade.vivos] == [CABO_1, HIFI_1]
    placa.fontes = [HIFI_2]
    canal.reerguer_o_que_sumiu(lancar=ParecDeVerdade)
    assert MIC_DO_PC not in [p.fonte for p in ParecDeVerdade.vivos]
    assert len(_vivos_de(HIFI_2)) == 0


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_radio_sem_eleitor_nao_e_vigiado(placa) -> None:
    canal.abrir(P1_M10, "P1", fabrica=SourceDeCabo, lancar=ParecDeVerdade)
    placa.trocar_de_perfil()
    canal.reerguer_o_que_sumiu(lancar=ParecDeVerdade)
    assert ParecDeVerdade.vivos == []


@pytest.mark.usefixtures("_mesa_limpa")
@pytest.mark.usefixtures("_sem_processos_de_mentira")
def test_o_dono_do_cabo_abre_o_canal_com_a_eleicao_que_o_abriu(placa, monkeypatch) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import bt_mic
    from hefesto_dualsense4unix.integrations import eleicao_de_microfone as elm

    um, dois = P1_M10.replace(":", ""), P2_M10.replace(":", "")
    monkeypatch.setattr(elm, "fontes_de_captura_agora",
                        lambda: fontes_dualsense(_pactl(MIC_DO_PC, *placa.fontes)))
    monkeypatch.setattr(elm, "casamento_usb_agora", lambda _uniqs: CasamentoUSB(
        por_uniq={um: "usb-1", dois: "usb-2"}, por_no=dict(placa.usb)))
    monkeypatch.setattr(canal_bt, "pactl_mudo", lambda: False)
    monkeypatch.setattr(canal_bt, "descricao_do_microfone", lambda uniq: uniq)
    monkeypatch.setattr(canal, "SourceVirtualPipeWire", SourceDeCabo)
    monkeypatch.setattr(canal, "_lancar_processo", ParecDeVerdade)
    sub = bt_mic.BtMicSubsystem(registro=bt_mic.RegistroDePedidosDeCanal())
    monkeypatch.setattr(sub, "uniqs_na_mesa", lambda: frozenset({um, dois}))
    sub._abrir_os_canais_do_cabo([um, dois])
    assert [p.fonte for p in ParecDeVerdade.vivos] == [CABO_1, CABO_2]
    placa.trocar_de_perfil()
    _esperar_a_morte(*ParecDeVerdade.vivos)
    canal.reerguer_o_que_sumiu()
    assert [p.fonte for p in ParecDeVerdade.vivos][2:] == [HIFI_1, HIFI_2]


MUDO = STATUS_MIC_MUDO


LIVRE = 0x00


_QUATRO = ("aabbcc000001", "aabbcc000002", "aabbcc000003", "aabbcc000004")


_TRANSPORTES = pytest.mark.parametrize("transporte", ["cabo", "radio"])


def _segurar(h: Any, transporte: str, *, status: int, botao: bool = False, n: int = 20) -> None:
    for _ in range(n):
        h._consumir_report(_report(transporte, status=status, botao=botao))


def _borda(backend: Any, uniq: str) -> tuple[int, bool, bool | None]:
    cru = tuple(backend.bordas_do_mic()[uniq])
    return (cru[0], cru[1], cru[3] if len(cru) > 3 else None)


def _apertar_m11(h: Any, transporte: str, *, bit: int) -> None:
    _segurar(h, transporte, status=bit, botao=True, n=5)
    _segurar(h, transporte, status=bit, botao=False, n=20)


@_TRANSPORTES
@pytest.mark.parametrize("jogador", range(4))
def test_o_pedido_do_aperto_e_o_contrario_da_posse_em_voo(transporte: str, jogador: int) -> None:
    uniq = _QUATRO[jogador]
    h = _Handle()
    backend = _backend({uniq: h})
    _segurar(h, transporte, status=LIVRE)
    backend.set_microphone_mute(True, uniq=uniq)

    _apertar_m11(h, transporte, bit=LIVRE)

    seq, pedido, em_voo = _borda(backend, uniq)
    assert seq == 1
    assert pedido is False
    assert em_voo is True


@_TRANSPORTES
@pytest.mark.parametrize("jogador", range(4))
def test_o_pedido_com_a_posse_ja_confirmada_e_o_de_sempre(transporte: str, jogador: int) -> None:
    uniq = _QUATRO[jogador]
    h = _Handle()
    backend = _backend({uniq: h})
    _segurar(h, transporte, status=MUDO)
    backend.set_microphone_mute(True, uniq=uniq)

    _apertar_m11(h, transporte, bit=MUDO)

    _seq, pedido, em_voo = _borda(backend, uniq)
    assert pedido is False
    assert em_voo is False


@_TRANSPORTES
def test_com_a_posse_ao_contrario_do_bit_o_pedido_ainda_e_o_da_posse(transporte: str) -> None:
    uniq = _QUATRO[0]
    h = _Handle()
    backend = _backend({uniq: h})
    _segurar(h, transporte, status=MUDO)
    backend.set_microphone_mute(False, uniq=uniq)

    _apertar_m11(h, transporte, bit=MUDO)

    _seq, pedido, em_voo = _borda(backend, uniq)
    assert pedido is True
    assert em_voo is True


@_TRANSPORTES
def test_onde_o_jogo_e_dono_do_hidraw_a_referencia_e_o_bit(transporte: str) -> None:
    uniq = _QUATRO[1]
    h = _Handle()
    h._output_muted = True
    backend = _backend({uniq: h})
    _segurar(h, transporte, status=LIVRE)
    backend.set_microphone_mute(True, uniq=uniq)

    _apertar_m11(h, transporte, bit=LIVRE)

    _seq, pedido, em_voo = _borda(backend, uniq)
    assert pedido is True
    assert em_voo is False


@_TRANSPORTES
def test_sem_posse_o_pedido_e_o_contrario_do_bit(transporte: str) -> None:
    uniq = _QUATRO[2]
    h = _Handle()
    backend = _backend({uniq: h})
    _segurar(h, transporte, status=LIVRE)
    _apertar_m11(h, transporte, bit=LIVRE)
    _seq, pedido, em_voo = _borda(backend, uniq)
    assert pedido is True
    assert em_voo is False


LATENCIA_S = 0.03


class _AparelhoM11:
    def __init__(self, handle: Any) -> None:
        self.h = handle
        self.bit = False
        self.kernel = False
        self.botao = False
        self._posse_vista: bool | None = None
        self._desde = 0.0
        self._rodando = True

    async def correr(self) -> None:
        relogio = asyncio.get_running_loop().time
        while self._rodando:
            posse = getattr(self.h, "_mic_mute_desejado", None)
            if posse != self._posse_vista:
                self._posse_vista = posse
                self._desde = relogio()
            if posse is not None and relogio() - self._desde >= LATENCIA_S:
                self.bit = posse
            self.h._consumir_report(
                _report("cabo", status=MUDO if self.bit else LIVRE, botao=self.botao)
            )
            await asyncio.sleep(0.005)

    async def apertar(self) -> None:
        self.botao = True
        await asyncio.sleep(0.02)
        self.kernel = not self.kernel
        self.bit = self.kernel
        await asyncio.sleep(0.03)
        self.botao = False

    def parar(self) -> None:
        self._rodando = False


class _Mesa(bp.PyDualSenseController):
    def __new__(cls, *_a: Any) -> Any:
        return object.__new__(cls)

    def __init__(self, handles: dict[str, Any]) -> None:
        self._handles = handles
        self._io_lock = _Lock()
        self._mic_mute_by_uniq: dict[str, bool] = {}
        self.leds: dict[str, bool] = {}

    def describe_controllers(self) -> list[dict[str, Any]]:
        return [{"uniq": u, "connected": True, "transport": t} for u, t in MESA_DO_USUARIO]

    def set_mic_led(self, aceso: Any, *, uniq: str | None = None) -> None:
        self.leds[_n(uniq or "")] = bool(aceso)


class _Lock:
    def __enter__(self) -> None:
        return None

    def __exit__(self, *_a: Any) -> None:
        return None


class _DaemonM11:
    def __init__(self, controller: Any) -> None:
        self.controller = controller
        self.bus = EventBus()
        self._tasks: list[Any] = []
        self.config = SimpleNamespace(mic_button_toggles_system=True)
        self._parando = False

    def _is_stopping(self) -> bool:
        return self._parando

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        return fn(*args)


@pytest.fixture()
def mundo(monkeypatch: pytest.MonkeyPatch) -> Any:
    from hefesto_dualsense4unix.daemon.subsystems import bt_mic
    from hefesto_dualsense4unix.integrations import eleicao_de_microfone as ele

    def _recusa(*a: Any, **k: Any) -> Any:
        raise AssertionError(f"processo no teste: {a!r}")

    monkeypatch.setattr(subprocess, "run", _recusa)
    monkeypatch.setattr(subprocess, "Popen", _recusa)
    monkeypatch.setattr(lifecycle, "INPUT_GRACE_SEC", 0.05)
    monkeypatch.setattr(hotkey, "MIC_SOSSEGO_S", 0.3)
    hotkey._CANAL_POR_UNIQ.clear()
    pipewire = _PipeWire(monkeypatch)
    registro = bt_mic.RegistroDePedidosDeCanal()
    sub = bt_mic.BtMicSubsystem(registro=registro)
    sub._gerenciador = _GerenciadorDeMentira()
    handles = {_n(u): _Handle() for u, _ in MESA_DO_USUARIO}
    mesa = _Mesa(handles)
    sub._backend = mesa
    anteriores = ele.registrar_dizedor_do_no_ar(
        sub.no_ar, sub.esquecer_a_palavra, sub.palavra_no_ar
    )
    pedidor_anterior = ele.registrar_pedidor_de_canal(sub.pedir_canal)
    recados: list[dict[str, Any]] = []

    def _anotar(_daemon: Any, uniq: str, **kw: Any) -> None:
        recados.append({"uniq": uniq, **kw})

    monkeypatch.setattr(recado_do_microfone, "anotar", _anotar)
    try:
        yield SimpleNamespace(
            pipewire=pipewire,
            registro=registro,
            mesa=mesa,
            handles=handles,
            daemon=_DaemonM11(mesa),
            recados=recados,
        )
    finally:
        ele.registrar_dizedor_do_no_ar(*anteriores)
        ele.registrar_pedidor_de_canal(pedidor_anterior)
        hotkey._CANAL_POR_UNIQ.clear()


async def _corrida(mundo: Any, *, aperto_em_s: float) -> _AparelhoM11:
    d = mundo.daemon
    aparelho = _AparelhoM11(mundo.handles[_n(P3)])
    tarefas = [
        asyncio.create_task(aparelho.correr()),
        asyncio.create_task(mic_da_mesa.mic_da_mesa_loop(d)),
        asyncio.create_task(hotkey.mic_button_loop(d)),
    ]
    try:
        for outro in (P1, P2, P4):
            mundo.handles[_n(outro)]._consumir_report(_report("cabo", status=LIVRE, botao=False))
        await asyncio.sleep(0.15)
        assert (await hotkey.ligar_o_microfone(d, P3, ligado=True)).feito
        assert (await hotkey.ligar_o_microfone(d, P2, ligado=True)).feito
        await asyncio.sleep(0.3)
        assert aparelho.bit is False
        mundo.recados.clear()

        await hotkey.ligar_o_microfone(d, P3, ligado=False)
        await asyncio.sleep(aperto_em_s)
        await aparelho.apertar()
        await asyncio.sleep(0.4)
    finally:
        d._parando = True
        aparelho.parar()
        for t in tarefas:
            t.cancel()
        await asyncio.gather(*tarefas, return_exceptions=True)
        for t in list(d._tasks):
            t.cancel()
        await asyncio.gather(*d._tasks, return_exceptions=True)
    return aparelho


@pytest.mark.parametrize("aperto_em_s", [0.0, 0.4])
def test_o_aperto_dentro_da_escrita_e_depois_do_usuario_dao_o_mesmo_ato(
    mundo: Any, aperto_em_s: float
) -> None:
    aparelho = asyncio.run(_corrida(mundo, aperto_em_s=aperto_em_s))

    no_ar = mundo.registro.no_ar()
    assert no_ar.get(_n(P3)) is True
    assert no_ar.get(_n(P2)) is True
    recusas = [r for r in mundo.recados if not r["ok"] or r["motivo"]]
    assert recusas == []
    assert aparelho.bit is False
    assert mundo.handles[_n(P3)]._mic_mute_desejado is None


_NOMES_DO_ECO = ("_ECO_DO_ATO", "ECO_DO_ATO_S", "_marcar_eco_do_ato", "_borda_e_eco_do_ato")


def test_o_laco_do_botao_nao_carrega_o_eco() -> None:
    nomes = set(hotkey.mic_button_loop.__code__.co_names)
    achados = [n for n in _NOMES_DO_ECO if n in nomes]
    assert achados == []
    ainda = [n for n in _NOMES_DO_ECO if hasattr(hotkey, n)]
    assert ainda == []
    assert "ECO_DO_ATO_S" not in hotkey.__all__


def test_a_metade_do_firmware_nao_tem_mais_o_parametro_do_eco() -> None:
    import inspect

    assert "marcar_eco" not in inspect.signature(hotkey._metade_do_firmware).parameters


class _ControleQueMudouDeDono:
    def __init__(self, posse: bool | None) -> None:
        self.posse = posse
        self.escritas: list[bool | None] = []

    def audio_status_for(self, uniq: str | None = None) -> dict[str, bool]:
        return {"mic_mudo": True}

    def microphone_mute_for(self, uniq: str | None = None) -> bool | None:
        return self.posse

    def set_microphone_mute(self, muted: bool | None, *, uniq: str | None = None) -> bool:
        self.escritas.append(muted)
        return True


@pytest.mark.parametrize("posse", [False, None])
def test_a_confirmacao_do_ato_velho_nao_devolve_a_posse_do_ato_novo(
    posse: bool | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hotkey, "PASSO_DA_CONFIRMACAO_S", 0.001)
    controle = _ControleQueMudouDeDono(posse)
    daemon = SimpleNamespace(controller=controle, _is_stopping=lambda: False, _tasks=[])

    async def _run_blocking(fn: Any, *args: Any) -> Any:
        return fn(*args)

    daemon._run_blocking = _run_blocking  # type: ignore[attr-defined]
    recados: list[Any] = []
    monkeypatch.setattr(recado_do_microfone, "anotar", lambda *a, **k: recados.append(k))

    asyncio.run(hotkey._confirmar_e_devolver(daemon, P3, True))  # type: ignore[arg-type]

    assert controle.escritas == []
    assert recados == []


def test_a_confirmacao_do_proprio_ato_devolve_a_posse() -> None:
    controle = _ControleQueMudouDeDono(True)
    daemon = SimpleNamespace(controller=controle, _is_stopping=lambda: False, _tasks=[])

    async def _run_blocking(fn: Any, *args: Any) -> Any:
        return fn(*args)

    daemon._run_blocking = _run_blocking  # type: ignore[attr-defined]
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(hotkey, "PASSO_DA_CONFIRMACAO_S", 0.001)
        asyncio.run(hotkey._confirmar_e_devolver(daemon, P3, True))  # type: ignore[arg-type]
    assert controle.escritas == [None]


class TestOElementoNaoSeDigita:
    def test_o_nome_perde_as_aspas_e_guarda_o_indice(self) -> None:
        assert gm._nome_do_scontrol("'Headset',0") == "Headset,0"
        assert gm._nome_do_scontrol("'Mic Boost',1") == "Mic Boost,1"
        assert gm._nome_do_scontrol("Capture,0") == "Capture,0"

    def test_o_indice_nao_se_perde(self) -> None:
        assert gm._nome_do_scontrol("'Headset',2").endswith(",2")

    def test_o_parser_devolve_elemento_por_cento_e_db(self) -> None:
        texto = (
            "Simple mixer control 'Headset',0\n"
            "  Capabilities: cvolume cswitch\n"
            "  Capture channels: Mono\n"
            "  Mono: Capture 101 [100%] [48.00dB] [on]\n")
        assert gm.elemento_e_ganho_do_scontents(texto) == ("Headset,0", 100, 48.0)

    def test_sem_elemento_de_ganho_nao_se_chuta_zero(self) -> None:
        assert gm.elemento_e_ganho_do_scontents(
            "Simple mixer control 'PCM',0\n  Capabilities: pvolume\n") is None
        assert gm.elemento_e_ganho_do_scontents("") is None


def test_o_ganho_do_microfone_vai_a_placa_do_cabo_pelo_amixer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pedidos: list[list[str]] = []
    nivel = {"agora": 100}

    def amixer(argv: list[str]) -> str:
        pedidos.append(list(argv))
        if argv[3] == "sset":
            nivel["agora"] = int(argv[5].rstrip("%"))
        return ("Simple mixer control 'Headset',0\n  Capabilities: cvolume cswitch\n"
                f"  Mono: Capture 60 [{nivel['agora']}%] [-3.00dB] [on]\n")

    monkeypatch.setattr(gm, "placa_do_controle", lambda _u, _m: "3")
    monkeypatch.setattr(gm.audio_saida, "rodar_leitura", amixer)

    assert gm.definir("aa:bb:cc:00:00:01", 62, ["aa:bb:cc:00:00:01"]) == (62, -3.0)
    assert ["amixer", "-c", "3", "sset", "Headset,0", "62%"] in pedidos, "audio.microfone.ganho"


class TestOGanhoViajaNoPerfil:
    def _perfil_vazio(self):
        from hefesto_dualsense4unix.profiles.schema import MatchManual, Profile

        return Profile(name="regua-do-ganho", match=MatchManual())

    def test_o_campo_existe_nos_dois_niveis(self):
        from hefesto_dualsense4unix.profiles.schema import (ControllerMicOverride, ProfileMicConfig)

        assert "gain" in ProfileMicConfig.model_fields
        assert "gain" in ControllerMicOverride.model_fields

    def test_o_ganho_chega_ao_controllers_do_perfil(self):
        from hefesto_dualsense4unix.app.draft_config import DraftConfig

        prof = self._perfil_vazio()
        d = DraftConfig.from_profile(prof)
        uniq = "aa:bb:cc:00:00:01"
        d2 = d.with_controller_mic(uniq, d.effective_mic_for(uniq).model_copy(update={"gain": 62}))
        p2 = d2.to_profile(prof.name, priority=prof.priority)
        guardado = [v.mic.gain for v in (p2.controllers or {}).values()]
        assert guardado == [62]

    def test_o_salvar_nao_destroi_o_ganho(self):
        from hefesto_dualsense4unix.app.draft_config import DraftConfig

        prof = self._perfil_vazio()
        d = DraftConfig.from_profile(prof)
        uniq = "aa:bb:cc:00:00:01"
        p2 = d.with_controller_mic(
            uniq, d.effective_mic_for(uniq).model_copy(update={"gain": 62})
        ).to_profile(prof.name, priority=prof.priority)
        chave = next(iter(p2.controllers))
        d3 = DraftConfig.from_profile(p2)
        assert d3.effective_mic_for(chave).gain == 62
        p3 = d3.to_profile(prof.name, priority=p2.priority)
        assert p3.controllers[chave].mic.gain == 62

    def test_a_ativacao_do_perfil_escreve_o_ganho_na_placa(self):
        from hefesto_dualsense4unix.profiles import manager as mgr

        escritos = []

        class _Falso:
            @staticmethod
            def definir(uniq, por_cento, na_mesa):
                escritos.append((uniq, por_cento, tuple(na_mesa)))
                return (por_cento, -3.0)

        from hefesto_dualsense4unix import integrations
        from hefesto_dualsense4unix.integrations import ganho_do_microfone

        antes = ganho_do_microfone.definir
        integrations.ganho_do_microfone.definir = _Falso.definir
        try:
            m = mgr.ProfileManager.__new__(mgr.ProfileManager)
            relatorio: dict[str, str] = {}
            secao = type("S", (), {"gain": 62})()
            estado = m._aplicar_ganho_do_mic(secao, "aa:bb:cc:00:00:01", relatorio)
            assert mgr.PEDIDOS_DO_GANHO.esperar(5.0)
        finally:
            integrations.ganho_do_microfone.definir = antes

        assert escritos == [("aa:bb:cc:00:00:01", 62, ("aa:bb:cc:00:00:01",))]
        assert estado == "pedido"
        assert relatorio["mic:ganho:aa:bb:cc:00:00:01"] == "pedido"

    def test_sem_uniq_nao_escreve_na_placa_de_ninguem(self):
        from hefesto_dualsense4unix.profiles import manager as mgr

        m = mgr.ProfileManager.__new__(mgr.ProfileManager)
        relatorio: dict[str, str] = {}
        secao = type("S", (), {"gain": 62})()
        assert m._aplicar_ganho_do_mic(secao, None, relatorio) == "sem_uniq"
        assert relatorio == {"mic:ganho": "sem_uniq"}


UNIQ_A = "e8:47:3a:00:00:11"


UNIQ_B = "e8:47:3a:00:00:22"


@dataclass
class _No:
    caminho: str
    uniq: str


@dataclass
class _Diag:
    controles: list[_No]
    libopus: str | None = "libopus.so.0"
    pactl: bool = True
    pipe_source: bool = True
    broker: bool = True
    pronto_: bool = True

    @property
    def pronto(self) -> bool:
        return self.pronto_

    @property
    def impedimentos(self) -> list[str]:
        return [] if self.pronto_ else ["libopus ausente"]


class _GerenciadorFalsoM13:
    def __init__(self) -> None:
        self.alvos: list[list[str]] = []
        self.parou = False

    def reconciliar(self, nos: list[Any] | None = None) -> None:
        self.alvos.append([getattr(n, "uniq", "") for n in (nos or [])])

    @property
    def pontes(self) -> dict[str, Any]:
        return {}

    def dormir(self, _s: float) -> bool:
        return True

    def parar(self) -> None:
        self.parou = True


@pytest.fixture
def sinais_intactos():
    antes = {s: signal.getsignal(s) for s in (signal.SIGINT, signal.SIGTERM)}
    yield
    for sig, handler in antes.items():
        signal.signal(sig, handler)


def _montar(monkeypatch, *, controles: list[_No], daemon: tuple[frozenset[str], str]):
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio as ponte

    gerenciador = _GerenciadorFalsoM13()
    monkeypatch.setattr(ponte, "diagnosticar", lambda: _Diag(controles=controles))
    monkeypatch.setattr(ponte, "GerenciadorMicBluetooth", lambda: gerenciador)
    monkeypatch.setattr(ponte, "nos_dualsense_bluetooth", lambda: list(controles))
    monkeypatch.setattr(cmd_mic, "_pontes_ja_de_pe", lambda: daemon)
    return gerenciador


def test_a_regua_sabe_dizer_quem_ja_tem_ponte():
    uniqs, situacao = cmd_mic._ler_bloco_bt_mic(
        {"bt_mic": {"enabled": True, "running": True, "uniqs": [UNIQ_A]}}
    )
    assert situacao == cmd_mic._DAEMON_RESPONDE
    assert uniqs == frozenset({"e8473a000011"})


def test_a_regua_sabe_dizer_ninguem():
    uniqs, situacao = cmd_mic._ler_bloco_bt_mic({"bt_mic": {"enabled": False, "running": False}})
    assert (uniqs, situacao) == (frozenset(), cmd_mic._DAEMON_RESPONDE)


def test_a_regua_sabe_dizer_nao_sei():
    assert cmd_mic._ler_bloco_bt_mic({"bt_mic": {"running": True}})[1] == (cmd_mic._DAEMON_VELHO)
    assert cmd_mic._ler_bloco_bt_mic({})[1] == cmd_mic._DAEMON_VELHO


def test_a_reparticao_separa_livre_de_tomado():
    livres, tomados = _livres_de([_No("/dev/hidraw3", UNIQ_A), _No("/dev/hidraw4", UNIQ_B)])
    assert [n.uniq for n in livres] == [UNIQ_B]
    assert [n.uniq for n in tomados] == [UNIQ_A]


def _livres_de(nos: list[_No]):
    return cmd_mic._livres(nos, frozenset({"e8473a000011"}))


def test_recusa_quando_o_daemon_nao_diz_de_quem_sao_as_pontes(monkeypatch, capsys):
    gerenciador = _montar(
        monkeypatch,
        controles=[_No("/dev/hidraw3", UNIQ_A)],
        daemon=(frozenset(), cmd_mic._DAEMON_VELHO),
    )
    rc = cmd_mic._mic_bt(status_apenas=False)
    saida = capsys.readouterr().out
    assert rc == 1
    assert gerenciador.alvos == []
    assert "0x32" in saida and "daemon restart" in saida


def test_recusa_quando_todo_controle_ja_tem_ponte_do_daemon(monkeypatch, capsys):
    gerenciador = _montar(
        monkeypatch,
        controles=[_No("/dev/hidraw3", UNIQ_A)],
        daemon=(frozenset({"e8473a000011"}), cmd_mic._DAEMON_RESPONDE),
    )
    rc = cmd_mic._mic_bt(status_apenas=False)
    saida = capsys.readouterr().out
    assert rc == 0
    assert gerenciador.alvos == []
    corrida = " ".join(saida.split())
    assert "botão do próprio controle" in corrida
    assert "quem subiu é quem derruba" in corrida


def test_sobe_so_no_controle_que_o_daemon_nao_segura(
    monkeypatch, capsys, sinais_intactos
):
    gerenciador = _montar(
        monkeypatch,
        controles=[_No("/dev/hidraw3", UNIQ_A), _No("/dev/hidraw4", UNIQ_B)],
        daemon=(frozenset({"e8473a000011"}), cmd_mic._DAEMON_RESPONDE),
    )
    rc = cmd_mic._mic_bt(status_apenas=False)
    saida = capsys.readouterr().out
    assert rc == 0
    assert gerenciador.alvos == [[UNIQ_B]]
    assert UNIQ_A in saida and "pulo" in saida
    assert gerenciador.parou


def test_sem_daemon_o_caminho_a_mao_continua_livre(
    monkeypatch, capsys, sinais_intactos
):
    gerenciador = _montar(
        monkeypatch,
        controles=[_No("/dev/hidraw3", UNIQ_A), _No("/dev/hidraw4", UNIQ_B)],
        daemon=(frozenset(), cmd_mic._SEM_DAEMON),
    )
    rc = cmd_mic._mic_bt(status_apenas=False)
    assert rc == 0
    assert gerenciador.alvos == [[UNIQ_A, UNIQ_B]]
    assert "pontes do daemon ... nenhuma" in capsys.readouterr().out


def test_bt_status_mostra_quem_ja_segura_e_nao_mexe_em_nada(monkeypatch, capsys):
    gerenciador = _montar(
        monkeypatch,
        controles=[_No("/dev/hidraw3", UNIQ_A)],
        daemon=(frozenset({"e8473a000011"}), cmd_mic._DAEMON_RESPONDE),
    )
    rc = cmd_mic._mic_bt(status_apenas=True)
    assert rc == 0
    assert gerenciador.alvos == []
    assert "e8473a000011" in capsys.readouterr().out


P_M14 = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")


CABO_M14 = "alsa_input.usb-Sony_DualSense_Wireless_Controller-00.HiFi__Mic__source"


EDGE = "alsa_input.usb-Sony_DualSense_Edge_Wireless_Controller-00.HiFi__Mic__source"


class _ServidorM14:
    def __init__(self) -> None:
        self.fontes: dict[str, pj.FilhoDeMentira] = {}
        self.carregados = 0
        self._leitores: list[int] = []

    def reiniciar(self) -> None:
        self.fontes.clear()
        for fd in self._leitores:
            os.close(fd)
        self._leitores.clear()

    def lancar(self, argv: list[str]) -> pj.FilhoDeMentira:
        nome, fifo, _props = pj.fonte_do_conf(argv[2])
        os.mkfifo(fifo)
        self._leitores.append(os.open(fifo, os.O_RDONLY | os.O_NONBLOCK))
        filho = self.fontes[nome] = pj.FilhoDeMentira(argv)
        self.carregados += 1
        return filho

    def __call__(self, argv: list[str]) -> str | None:
        if argv[:4] == ["pactl", "list", "sources", "short"]:
            return "".join(
                f"{i}\t{nome}\tPipeWire\ts16le 1ch 48000Hz\tIDLE\n"
                for i, (nome, filho) in enumerate(self.fontes.items()) if filho.codigo is None)
        return ""


class _Processo:
    def __init__(self, argv: list[str]) -> None:
        self.argv = argv
        self.stdout = io.BytesIO(b"")
        self.codigo: int | None = None

    def poll(self) -> int | None:
        return self.codigo

    def terminate(self) -> None:
        self.codigo = 0

    def kill(self) -> None:
        self.codigo = -9

    def wait(self, timeout: float | None = None) -> int:
        if self.codigo is None:
            self.codigo = 0
        return self.codigo


class _Mundo:
    def __init__(self, servidor: _ServidorM14) -> None:
        self.servidor = servidor
        self.alimentadores: list[_Processo] = []
        self.mudos: list[list[str]] = []
        self.palavras: dict[str, bool | None] = {}

    def lancar(self, argv: list[str]) -> _Processo:
        proc = _Processo(argv)
        self.alimentadores.append(proc)
        return proc

    def rodar(self, argv: list[str]) -> bool:
        self.mudos.append(argv)
        return True

    def abrir(self, uniq: str, fonte: str | None = CABO_M14) -> Any:
        return canal_do_microfone.abrir(
            uniq, "Microfone - Controle 1", fonte=fonte, lancar=self.lancar, rodar=self.rodar,
            filtrar=lambda argv: _Processo(argv),
            fabrica=lambda **kw: SourceVirtualPipeWire(
                runner=self.servidor, lancar=self.servidor.lancar, **kw))

    def vivos(self, uniq: str | None = None) -> list[_Processo]:
        return [
            p for p in self.alimentadores
            if p.codigo is None
            and (uniq is None or campo_do_controle(uniq)[0] in " ".join(p.argv))
        ]


@pytest.fixture
def mundo_m14(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[_Mundo]:
    servidor = _ServidorM14()
    pronto = _Mundo(servidor)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(shutil, "which", lambda _n: "/usr/bin/pipewire")
    monkeypatch.setattr(canal_do_microfone, "_passar_a_escolha_do_usuario", lambda *_a: None)
    monkeypatch.setattr(canal_do_microfone, "_a_palavra_do_usuario", pronto.palavras.get)
    monkeypatch.setattr(canal_do_microfone, "_lancar_processo", pronto.lancar)
    monkeypatch.setattr(canal_do_microfone, "_rodar_pactl", pronto.rodar)
    monkeypatch.setattr(dualsense_bt_audio, "pactl_mudo", lambda: False)
    monkeypatch.setattr(microfone_filtrado, "_lancar_processo", lambda argv: _Processo(argv))
    microfone_filtrado.fechar_todos()
    for uniq in list(canal_do_microfone.de_pe()):
        canal_do_microfone.fechar(uniq)
    yield pronto
    for uniq in list(canal_do_microfone.de_pe()):
        canal_do_microfone.fechar(uniq)
    microfone_filtrado.fechar_todos()
    servidor.reiniciar()


def test_o_cabo_calado_publica_a_fonte_sem_abrir_a_captura(mundo_m14: _Mundo) -> None:
    mundo_m14.palavras[P_M14[0]] = False
    canal = mundo_m14.abrir(P_M14[0])
    assert canal is not None and canal.no_ar() is True
    assert canal_do_microfone.de_pe() == {P_M14[0]: canal.nome}
    assert mundo_m14.vivos() == []
    assert mundo_m14.mudos[-1][-2:] == [canal.nome, "1"]


def test_o_cabo_ligado_ou_sem_palavra_nasce_lendo_o_aparelho(mundo_m14: _Mundo) -> None:
    mundo_m14.palavras[P_M14[0]] = True
    mundo_m14.abrir(P_M14[0])
    mundo_m14.abrir(P_M14[1])
    assert len(mundo_m14.vivos(P_M14[0])) == 1 and len(mundo_m14.vivos(P_M14[1])) == 1


def test_ligar_ergue_o_alimentador_e_desligar_o_derruba(mundo_m14: _Mundo) -> None:
    mundo_m14.palavras[P_M14[0]] = False
    mundo_m14.abrir(P_M14[0])
    canal_do_microfone.escrever_o_mudo(P_M14[0], False, rodar=mundo_m14.rodar, lancar=mundo_m14.lancar)
    assert len(mundo_m14.vivos(P_M14[0])) == 1
    assert mundo_m14.vivos(P_M14[0])[0].argv[1] == f"--device={CABO_M14}"
    canal_do_microfone.escrever_o_mudo(P_M14[0], False, rodar=mundo_m14.rodar, lancar=mundo_m14.lancar)
    assert len(mundo_m14.alimentadores) == 1
    canal_do_microfone.escrever_o_mudo(P_M14[0], True, rodar=mundo_m14.rodar, lancar=mundo_m14.lancar)
    assert mundo_m14.vivos(P_M14[0]) == []
    assert canal_do_microfone.canal_de_pe(P_M14[0]) is not None


def test_o_mudo_ja_escrito_nao_esconde_o_alimentador_fora_da_palavra(mundo_m14: _Mundo) -> None:
    mundo_m14.palavras[P_M14[0]] = True
    mundo_m14.abrir(P_M14[0])
    canal_do_microfone._MUDO_ESCRITO[P_M14[0]] = True
    canal_do_microfone.escrever_o_mudo(P_M14[0], True, rodar=mundo_m14.rodar, lancar=mundo_m14.lancar)
    assert mundo_m14.vivos(P_M14[0]) == []


def test_a_volta_do_servidor_de_som_respeita_o_microfone_desligado(mundo_m14: _Mundo) -> None:
    mundo_m14.palavras[P_M14[0]] = False
    mundo_m14.palavras[P_M14[1]] = True
    mundo_m14.abrir(P_M14[0])
    mundo_m14.abrir(P_M14[1])
    for fonte in canal_do_microfone._DE_PE.values():
        fonte._nasceu -= dualsense_bt_audio.RECUO_PISO_S
    mundo_m14.servidor.reiniciar()
    voltaram = canal_do_microfone.reerguer_o_que_sumiu(
        lancar=mundo_m14.lancar, rodar=mundo_m14.rodar, filtrar=lambda argv: _Processo(argv))
    assert sorted(voltaram) == sorted(P_M14[:2])
    assert mundo_m14.vivos(P_M14[0]) == []
    assert len(mundo_m14.vivos(P_M14[1])) == 1


def test_o_renomear_e_a_volta_do_controle_respeitam_a_palavra(mundo_m14: _Mundo) -> None:
    mundo_m14.palavras[P_M14[0]] = False
    mundo_m14.abrir(P_M14[0])
    novo = canal_do_microfone.renomear(
        P_M14[0], "Microfone - Controle 2", lancar=mundo_m14.lancar, rodar=mundo_m14.rodar,
        fabrica=lambda **kw: SourceVirtualPipeWire(
            runner=mundo_m14.servidor, lancar=mundo_m14.servidor.lancar, **kw))
    assert novo is not None and mundo_m14.vivos() == []
    canal_do_microfone.fechar(P_M14[0])
    mundo_m14.abrir(P_M14[0])
    assert mundo_m14.vivos() == []


def test_o_canal_do_radio_nao_ganha_alimentador_pela_palavra(mundo_m14: _Mundo) -> None:
    mundo_m14.palavras[P_M14[0]] = False
    mundo_m14.abrir(P_M14[0], fonte=None)
    canal_do_microfone.escrever_o_mudo(P_M14[0], False, rodar=mundo_m14.rodar, lancar=mundo_m14.lancar)
    assert mundo_m14.alimentadores == []


def test_os_quatro_na_mesa_misturada_cada_um_pela_propria_palavra(mundo_m14: _Mundo) -> None:
    mundo_m14.palavras.update({P_M14[0]: False, P_M14[1]: True, P_M14[2]: False, P_M14[3]: False})
    for uniq, fonte in ((P_M14[3], EDGE), (P_M14[2], None), (P_M14[1], CABO_M14), (P_M14[0], CABO_M14)):
        mundo_m14.abrir(uniq, fonte=fonte)
    assert [len(mundo_m14.vivos(u)) for u in P_M14] == [0, 1, 0, 0]
    canal_do_microfone.escrever_o_mudo(P_M14[3], False, rodar=mundo_m14.rodar, lancar=mundo_m14.lancar)
    assert mundo_m14.vivos(P_M14[3])[0].argv[1] == f"--device={EDGE}"
    canal_do_microfone.escrever_o_mudo(P_M14[1], True, rodar=mundo_m14.rodar, lancar=mundo_m14.lancar)
    assert [len(mundo_m14.vivos(u)) for u in P_M14] == [0, 0, 0, 1]


def test_o_gesto_pela_porta_da_palavra_ergue_e_derruba_na_hora(mundo_m14: _Mundo) -> None:
    sub = bt_mic.BtMicSubsystem(gerenciador=SimpleNamespace(pontes={}, reconciliar=lambda _a: None))
    anteriores = eleicao_de_microfone.registrar_dizedor_do_no_ar(
        sub.no_ar, sub.esquecer_a_palavra, sub.palavra_no_ar)
    try:
        eleicao_de_microfone.dizer_no_ar(P_M14[0], False)
        mundo_m14.palavras[P_M14[0]] = sub.palavra_no_ar(P_M14[0])
        mundo_m14.abrir(P_M14[0])
        assert mundo_m14.vivos() == []
        inicio = time.perf_counter()
        assert eleicao_de_microfone.dizer_no_ar(P_M14[0], True) is True
        ligar_ms = (time.perf_counter() - inicio) * 1000
        assert len(mundo_m14.vivos(P_M14[0])) == 1
        inicio = time.perf_counter()
        eleicao_de_microfone.dizer_no_ar(P_M14[0], False)
        desligar_ms = (time.perf_counter() - inicio) * 1000
        assert mundo_m14.vivos(P_M14[0]) == []
        assert ligar_ms < 250 and desligar_ms < 250
    finally:
        eleicao_de_microfone.registrar_dizedor_do_no_ar(*anteriores)


def _a_classe():
    for _, classe in inspect.getmembers(dba, inspect.isclass):
        parar = classe.__dict__.get("parar")
        if parar and "_derrubar_o_filho" in inspect.getsource(parar):
            return classe
    raise AssertionError("a classe do microfone por FIFO sumiu")


def test_o_filho_sai_antes_do_descritor(monkeypatch):
    ordem = []
    leitura, escrita = os.pipe()
    os.close(leitura)
    alvo = object.__new__(_a_classe())
    alvo._fd = escrita
    alvo._processo = object()
    alvo._conf = None
    alvo._fifo = None
    alvo.nome = "de_mentira"
    alvo.runner = lambda comando: None
    monkeypatch.setattr(dba, "_derrubar_o_filho", lambda *a: ordem.append("filho") or None)
    fechar = os.close
    monkeypatch.setattr(dba.os, "close", lambda fd: (ordem.append("descritor"), fechar(fd)))
    with contextlib.suppress(AttributeError):
        alvo.parar()
    assert ordem[:2] == ["filho", "descritor"]


MESA = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "02:fe:00:00:00:03", "02:fe:00:00:00:04")


def _cru(uniq: str) -> str:
    return f"hefesto_mic_{marca_do_aparelho(uniq)}"


def _voz(uniq: str) -> str:
    return f"hefesto_mic_voz_{marca_do_aparelho(uniq)}"


class _ProcessoM16:
    def __init__(self, argv: list[str]) -> None:
        self.argv = argv
        self.codigo: int | None = None

    def poll(self) -> int | None:
        return self.codigo

    def terminate(self) -> None:
        self.codigo = 0

    def kill(self) -> None:
        self.codigo = -9

    def wait(self, timeout: float | None = None) -> int:
        if self.codigo is None:
            self.codigo = 0
        return self.codigo


class _Source:
    def __init__(self, nome: str, descricao: str) -> None:
        self.nome = nome
        self.descricao = descricao
        self.parado = False

    def iniciar(self) -> bool:
        return True

    def parar(self) -> None:
        self.parado = True


@pytest.fixture
def filtros(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    lancados: list[_ProcessoM16] = []

    def lancar(argv: list[str]) -> _ProcessoM16:
        proc = _ProcessoM16(list(argv))
        lancados.append(proc)
        return proc

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(microfone_filtrado, "_lancar_processo", lancar)
    monkeypatch.setattr(microfone_filtrado.shutil, "which", lambda _n: "/usr/bin/pipewire")
    monkeypatch.setattr(canal_do_microfone, "_passar_a_escolha_do_usuario", lambda *_a: None)
    monkeypatch.setattr(canal_do_microfone, "_a_palavra_do_usuario", lambda _u: None)
    microfone_filtrado.fechar_todos()
    for uniq in list(canal_do_microfone.de_pe()):
        canal_do_microfone.fechar(uniq)
    yield lancados
    for uniq in list(canal_do_microfone.de_pe()):
        canal_do_microfone.fechar(uniq)
    microfone_filtrado.fechar_todos()


def _abrir(uniq: str, descricao: str = "Microfone - Controle 1") -> Any:
    return canal_do_microfone.abrir(uniq, descricao, fabrica=_Source, rodar=lambda _argv: True)


def _conf(proc: _ProcessoM16) -> str:
    return Path(proc.argv[-1]).read_text(encoding="utf-8")


class TestAVozFiltradaEAFonteDoControle:
    def test_a_voz_vence_o_cru_do_mesmo_controle(self) -> None:
        uniq = MESA[0]
        fontes = [_cru(uniq), _voz(uniq)]
        assert fontes_de_captura.escolher_fonte(fontes, uniq, list(MESA)) == _voz(uniq)
        assert fontes_de_captura.escolher_fonte(fontes[::-1], uniq, list(MESA)) == _voz(uniq)

    def test_sem_a_voz_o_cru_responde(self) -> None:
        uniq = MESA[1]
        assert fontes_de_captura.escolher_fonte([_cru(uniq)], uniq, list(MESA)) == _cru(uniq)

    @pytest.mark.parametrize("quem", range(4))
    def test_quatro_controles_cada_um_com_a_sua_voz(self, quem: int) -> None:
        fontes = [n for u in MESA for n in (_cru(u), _voz(u))]
        uniq = MESA[quem]
        assert fontes_de_captura.escolher_fonte(fontes, uniq, list(MESA)) == _voz(uniq)

    def test_a_voz_de_outro_controle_nunca_e_desta(self) -> None:
        assert fontes_de_captura.escolher_fonte([_voz(MESA[1])], MESA[0], [MESA[0]]) is None

    def test_a_lista_de_fontes_ve_a_voz_e_a_nativa_nao_a_confunde(self) -> None:
        curta = f"1\t{_cru(MESA[0])}\tx\ts16le\tRUNNING\n2\t{_voz(MESA[0])}\tx\tf32le\tIDLE\n"
        assert fontes_de_captura.fontes_dualsense(curta) == [_cru(MESA[0]), _voz(MESA[0])]
        assert fontes_de_captura.fontes_nativas(curta) == []
        assert fontes_de_captura.identidade_no_nome(_voz(MESA[0])) == marca_do_aparelho(MESA[0])

    def test_o_nivel_le_o_cru(self) -> None:
        from hefesto_dualsense4unix.interface.pacotes import a02_controles

        entrada = {"audio": {"canal_fonte": _voz(MESA[2])}}
        assert a02_controles.no_do_nivel(entrada) == _cru(MESA[2])
        assert fontes_de_captura.fonte_crua_da_voz("alsa_input.x") == "alsa_input.x"

    @pytest.mark.parametrize("quem", range(4))
    def test_quem_mede_o_nivel_pede_o_cru_e_quem_pergunta_pelo_jogo_segue_a_voz(
        self, quem: int
    ) -> None:
        fontes = [n for u in MESA for n in (_voz(u), _cru(u))]
        uniq = MESA[quem]
        assert fontes_de_captura.escolher_fonte_crua(fontes, uniq, list(MESA)) == _cru(uniq)
        assert fontes_de_captura.escolher_fonte_crua(fontes[::-1], uniq, list(MESA)) == _cru(uniq)
        assert fontes_de_captura.escolher_fonte(fontes, uniq, list(MESA)) == _voz(uniq)
        assert fontes_de_captura.escolher_fonte_crua([_voz(uniq)], uniq, list(MESA)) == _voz(uniq)
        assert fontes_de_captura.escolher_fonte_crua([_cru(MESA[quem - 1])], uniq, list(MESA)) is None


class _ControleDaMesaMisturada(_Controle):
    def describe_controllers(self) -> list[dict[str, object]]:
        itens = super().describe_controllers()
        for item in itens[2:]:
            item["transport"] = "bt"
        return itens


def test_a_luz_do_mic_mede_o_cru_sem_a_barra_e_a_voz_com_a_barra_de_p1_a_p4(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fontes = [n for u in MESA for n in (_voz(u), _cru(u))]
    monkeypatch.setattr(eleicao_de_microfone, "fontes_de_captura_agora", lambda: list(fontes))
    monkeypatch.setattr(eleicao_de_microfone, "casamento_usb_agora", lambda _mesa: None)
    perguntas_do_jogo: list[dict[str, str]] = []
    medidor = _MedidorFalso(lambda seguidos: dict.fromkeys(seguidos, False))
    peca_a = types.ModuleType(luz.MODULO_DE_QUEM_OUVE)
    peca_a.quem_ouve_agora = lambda uniqs: {u: (["jogo"] if u in MESA[2:] else []) for u in uniqs}  # type: ignore[attr-defined]
    peca_b = types.ModuleType(luz.MODULO_DO_NIVEL)
    peca_b.NivelDoMicrofone = lambda: medidor  # type: ignore[attr-defined]
    peca_b.o_jogo_le = (  # type: ignore[attr-defined]
        lambda alvos: perguntas_do_jogo.append(dict(alvos)) or dict.fromkeys(alvos, False))
    monkeypatch.setitem(sys.modules, luz.MODULO_DE_QUEM_OUVE, peca_a)
    monkeypatch.setitem(sys.modules, luz.MODULO_DO_NIVEL, peca_b)
    for nome, valor in (("REDE_S", 0.001), ("SEM_RETRATO_S", 60.0), ("SEM_RESPOSTA_ATE_SOLTAR_S", 0.05)):
        monkeypatch.setattr(luz, nome, valor)
    controle = _ControleDaMesaMisturada(uniqs=list(MESA), mudo=dict.fromkeys(MESA, False))
    daemon = _Daemon(controle)

    async def correr() -> None:
        tarefa = asyncio.create_task(luz.luz_do_mic_loop(daemon))  # type: ignore[arg-type]
        try:
            while controle.voltas < 8 and not tarefa.done():
                await asyncio.sleep(0.002)
            daemon.bus.subscribe(EventTopic.MICROFONE_NIVEL)
            while controle.voltas < 16 and not tarefa.done():
                await asyncio.sleep(0.002)
            if tarefa.done():
                tarefa.result()
        finally:
            tarefa.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await tarefa

    asyncio.run(correr())

    sem_a_barra = {u: _cru(u) for u in MESA}
    com_a_barra = {u: _voz(u) for u in MESA}
    assert medidor.seguidos[0] == sem_a_barra
    assert medidor.seguidos[-1] == com_a_barra
    assert perguntas_do_jogo and all(p == com_a_barra for p in perguntas_do_jogo)


class TestOFiltroDoPipeWire:
    def test_o_conf_e_o_echo_cancel_com_supressao_de_ruido(self) -> None:
        cru = _cru(MESA[0])
        conf = microfone_filtrado.conf_do_filtro(cru, "Microfone - Controle 1")
        assert "libpipewire-module-echo-cancel" in conf
        assert "library.name = aec/libspa-aec-webrtc" in conf
        assert "webrtc.noise_suppression = true" in conf
        assert "monitor.mode = true" in conf
        assert f'target.object = "{cru}"' in conf
        assert "node.dont-fallback = true" in conf
        assert "node.dont-reconnect" not in conf
        assert f'node.name = "{_voz(MESA[0])}"' in conf
        assert "media.class = Audio/Source" in conf
        assert f"priority.session = {PRIORIDADE_SESSAO_DA_PONTE + 1}" in conf
        assert conf.count('hefesto.papel = "voz-filtrada"') == 2
        assert "stream.dont-remix = true audio.position = [ FL FR ]" in conf.split("sink.props")[1]


    def test_o_filtro_nao_puxa_a_saida_para_um_ciclo_curto(self) -> None:
        for conversa in (False, True):
            conf = microfone_filtrado.conf_do_filtro(_cru(MESA[0]), "Mic", da_conversa=conversa)
            assert conf.count("node.latency = 1024/48000") == 1

    def test_so_a_conversa_ouve_a_saida_do_computador(self) -> None:
        cru = _cru(MESA[0])
        jogo = microfone_filtrado.conf_do_filtro(cru, "x")
        conversa = microfone_filtrado.conf_do_filtro(cru, "x", da_conversa=True)
        sem_a_regra = microfone_filtrado.conf_do_filtro(cru, "x", com_cancelador=True)
        solta = "node.autoconnect = false"
        assert solta in jogo.split("sink.props")[1] and jogo.count(solta) == 1
        assert solta not in conversa + sem_a_regra
        assert f'node.name = "{microfone_filtrado.nome_da_conversa(cru)}"' in conversa
        nomes = [{p.split('"')[1] for p in conf.split("node.name = ")[1:]} for conf in (jogo, conversa)]
        assert len(nomes[0]) == len(nomes[1]) == 3 and not nomes[0] & nomes[1]

    def test_sem_marca_nao_ha_filtro(self) -> None:
        assert microfone_filtrado.conf_do_filtro("alsa_input.x", "x") == ""
        assert microfone_filtrado.abrir(MESA[0], "alsa_input.x", "x") == ""


class TestOFiltroNasceEMorreComOCanal:
    def test_o_canal_sobe_a_voz_filtrada(self, filtros: list[_ProcessoM16]) -> None:
        uniq = MESA[0]
        assert _abrir(uniq) is not None
        assert len(filtros) == 1
        assert filtros[0].argv[:2] == ["pipewire", "-c"]
        assert f'target.object = "{_cru(uniq)}"' in _conf(filtros[0])
        assert microfone_filtrado.voz_de(uniq) == _voz(uniq)

    def test_fechar_o_canal_mata_o_filtro_e_apaga_o_conf(self, filtros: list[_ProcessoM16]) -> None:
        uniq = MESA[1]
        _abrir(uniq)
        conf = Path(filtros[0].argv[-1])
        assert canal_do_microfone.fechar(uniq)
        assert filtros[0].codigo is not None
        assert not conf.exists()
        assert microfone_filtrado.voz_de(uniq) == ""

    def test_quatro_controles_quatro_filtros(self, filtros: list[_ProcessoM16]) -> None:
        for uniq in MESA:
            _abrir(uniq)
        assert microfone_filtrado.de_pe() == {u: _voz(u) for u in MESA}
        canal_do_microfone.fechar(MESA[2])
        assert set(microfone_filtrado.de_pe()) == {MESA[0], MESA[1], MESA[3]}
        _abrir(MESA[2])
        assert microfone_filtrado.voz_de(MESA[2]) == _voz(MESA[2])

    def test_renomear_renasce_a_voz_com_o_rotulo_novo(self, filtros: list[_ProcessoM16]) -> None:
        uniq = MESA[3]
        _abrir(uniq, "Microfone - Controle 4")
        canal_do_microfone.renomear(uniq, "Microfone - Controle 2", fabrica=_Source,
                                    rodar=lambda _argv: True)
        assert filtros[0].codigo is not None
        assert "Voz Limpa - Controle 2" in _conf(filtros[-1])

    def test_filtro_que_morre_devolve_o_cru(self, filtros: list[_ProcessoM16]) -> None:
        uniq = MESA[0]
        _abrir(uniq)
        filtros[0].codigo = 1
        assert microfone_filtrado.voz_de(uniq) == ""


class _Escoadouro(_ProcessoM16):
    def __init__(self, teima: bool) -> None:
        super().__init__([])
        self.teima = teima
        self.passos: list[str] = []

    def terminate(self) -> None:
        self.passos.append("terminate")

    def kill(self) -> None:
        self.passos.append("kill")
        self.teima = False

    def wait(self, timeout: float | None = None) -> int:
        self.passos.append("wait")
        if self.teima:
            raise subprocess.TimeoutExpired("escoa", timeout or 0.0)
        return super().wait()


@pytest.fixture
def escoa_ja(filtros, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(microfone_filtrado, "_NASCE_EM_S", 0.0)


@pytest.mark.usefixtures("escoa_ja")
class TestOEscoadouroSaiComOFiltro:
    @pytest.mark.parametrize("teima", [False, True])
    def test_fechar_o_canal_encerra_so_o_escoadouro_dele(self, teima: bool) -> None:
        escoas = [_Escoadouro(teima) for _ in MESA]
        for uniq, escoa in zip(MESA, escoas, strict=True):
            _abrir(uniq)
            assert microfone_filtrado.escoar(_cru(uniq), lancar=lambda _a, e=escoa: e)
        fim = ["terminate", "wait", *(["kill", "wait"] if teima else [])]
        for n, uniq in enumerate(MESA, 1):
            canal_do_microfone.fechar(uniq)
            assert [e.passos for e in escoas] == [fim] * n + [[]] * (len(MESA) - n)

    def test_o_filtro_que_fecha_no_meio_do_lancamento_nao_deixa_sobra(self) -> None:
        escoa = _Escoadouro(False)
        _abrir(MESA[0])
        assert not microfone_filtrado.escoar(
            _cru(MESA[0]), lancar=lambda _a: canal_do_microfone.fechar(MESA[0]) and escoa)
        assert escoa.passos == ["terminate", "wait"]

    def test_o_parec_sai_junto_com_o_escoadouro(self, monkeypatch, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
        falso, dito = tmp_path / "parec", tmp_path / "parec.pid"
        falso.write_text('#!/bin/sh\necho $$ > "$0.a" && mv "$0.a" "$0.pid"\nexec sleep 30\n')
        falso.chmod(0o755)
        monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
        _abrir(MESA[0])
        assert microfone_filtrado.escoar(_cru(MESA[0]), lancar=subprocess.Popen)
        assert _aguardar(dito.exists)
        parec = Path("/proc", dito.read_text().strip(), "comm")
        assert parec.exists()
        canal_do_microfone.fechar(MESA[0])
        assert _aguardar(lambda: not parec.exists(), 1.5)

    def test_a_volta_do_filtro_colhe_o_escoadouro_que_acabou(self) -> None:
        filho = subprocess.Popen(["sh", "-c", "exit 0"])
        _abrir(MESA[0])
        assert microfone_filtrado.escoar(_cru(MESA[0]), lancar=lambda _a: filho)
        os.waitid(os.P_PID, filho.pid, os.WEXITED | os.WNOWAIT)
        assert filho.returncode is None
        assert microfone_filtrado.voz_no_ar(MESA[0], lambda _n: True, lambda _c: True)
        assert filho.returncode == 0


_ABRIR_O_NO = microfone_filtrado._abrir_o_no
_METADADO = microfone_filtrado._metadado


@pytest.mark.parametrize(("rc", "dito", "desvia"), [
    (0, "update: id:0 key:'hefesto.conversa' value:'1' type:'Spa:String'", True),
    (0, "Found \"default\" metadata 38", False), (127, "", False),
])
def test_a_regra_do_som_diz_que_esta_no_ar(
    rc: int, dito: str, desvia: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    vistos: list[list[str]] = []
    monkeypatch.setattr(microfone_filtrado, "_metadado", _METADADO)
    monkeypatch.setattr(eleicao_de_microfone, "_rodar", lambda argv: vistos.append(argv) or (rc, dito))
    assert microfone_filtrado._a_regra_desvia() is desvia
    assert vistos == [["pw-metadata", "-n", "default", "0", "hefesto.conversa"]]


class _SomDaConversa:
    def __init__(self) -> None:
        self.gravam: dict[str, list[str]] | None = {}
        self.fontes: dict[str, tuple[int, bool | None]] | None = {}
        self.passos: list[tuple[str, ...]] = []
        self.regra = True
        self.abre = True
        self.ao_abrir: Any = lambda: None
        self.ao_desmarcar: Any = lambda: None

    def abrir_o_no(self, nome: str, porcentos: list[int]) -> bool:
        self.passos.append(("abre", nome, *map(str, porcentos)))
        self.ao_abrir()
        return self.abre

    def metadado(self, *argv: str) -> str:
        if argv == ("0", "hefesto.conversa"):
            return "update: id:0 key:'hefesto.conversa' value:'1' type:'Spa:String'" if self.regra else ""
        self.passos.append(argv)
        if argv[0] == "-d":
            self.ao_desmarcar()
        return ""

    def ler(self, argv: list[str]) -> str | None:
        if "list" in argv:
            return None if self.fontes is None else json.dumps([
                {"index": i, "name": nome, "mute": mudo, "properties": {},
                 "volume": {"mono": {"value": 655 * pct, "value_percent": f"{pct}%", "db": "0 dB"}}}
                for i, (nome, (pct, mudo)) in enumerate(self.fontes.items(), 1)])
        self.passos.append(tuple(argv[1:]))
        return ""

    def volta(self) -> None:
        microfone_filtrado.cuidar_das_conversas(gravando=lambda: self.gravam, ler=self.ler)


@pytest.fixture
def conversa(filtros, monkeypatch: pytest.MonkeyPatch) -> _SomDaConversa:  # type: ignore[no-untyped-def]
    som = _SomDaConversa()
    monkeypatch.setattr(microfone_filtrado, "_metadado", som.metadado)
    monkeypatch.setattr(microfone_filtrado, "_abrir_o_no", som.abrir_o_no)
    monkeypatch.setattr(microfone_filtrado, "_ENTRE_TENTATIVAS_S", 0.0)
    return som


def _em_conversa(uniq: str, som: _SomDaConversa) -> None:
    _abrir(uniq)
    som.gravam = {_voz(uniq): ["70"]}
    som.fontes = {_voz(uniq): (54, False)}
    som.volta()
    som.gravam = {_da_conversa(uniq): ["70"]}
    som.passos.clear()


def _da_conversa(uniq: str) -> str:
    return microfone_filtrado.nome_da_conversa(_cru(uniq))


class TestOFiltroDaConversa:
    @pytest.mark.parametrize("quem", range(4))
    def test_nasce_com_a_conversa_e_some_com_ela(
        self, quem: int, filtros: list[_ProcessoM16], conversa: _SomDaConversa
    ) -> None:
        for uniq in MESA:
            _abrir(uniq)
        conversa.volta()
        assert len(filtros) == 4 and conversa.passos == []
        uniq = MESA[quem]
        conversa.gravam = {_voz(uniq): ["70"]}
        conversa.fontes = {_voz(uniq): (54, False)}
        conversa.volta()
        dela, conf = filtros[4], Path(filtros[4].argv[-1])
        assert f'node.name = "{_da_conversa(uniq)}"' in _conf(dela)
        assert {u for u in MESA if microfone_filtrado.conversa_de(u)} == {uniq}
        assert conversa.passos == [
            ("abre", _da_conversa(uniq), "54"), ("70", "hefesto.conversa", "1")]
        assert microfone_filtrado.conversa_do_fluxo("70") == _da_conversa(uniq)
        conversa.passos.clear()
        conversa.gravam = {_da_conversa(uniq): ["70"]}
        conversa.volta()
        assert len(filtros) == 5 and conversa.passos == []
        conversa.fontes = {_voz(uniq): (30, False)}
        conversa.volta()
        assert conversa.passos == [("abre", _da_conversa(uniq), "30")]
        conversa.passos.clear()
        conversa.gravam = {}
        conversa.volta()
        assert dela.codigo is not None and not conf.exists()
        assert conversa.passos == [("-d", "70", "hefesto.conversa")]
        assert microfone_filtrado.conversa_de(uniq) == microfone_filtrado.conversa_do_fluxo("70") == ""
        assert [f.codigo for f in filtros[:4]] == [None] * 4

    def test_a_voz_da_conversa_nasce_muda_sem_memoria_e_fora_das_listas(self) -> None:
        dela = microfone_filtrado.conf_do_filtro(_cru(MESA[0]), "x", da_conversa=True)
        saida = dela.split("source.props")[1]
        for trecho in ("node.param.Props = { mute = true }", "state.restore-props=false",
                       "media.class = Audio/Source/Internal"):
            assert trecho in saida
        jogo = microfone_filtrado.conf_do_filtro(_cru(MESA[0]), "x")
        assert "mute = true" not in jogo and "/Internal" not in jogo

    @pytest.mark.parametrize("mudo", [True, None])
    def test_a_voz_muda_ou_sem_estado_nao_abre_a_conversa(
        self, mudo: bool | None, filtros: list[_ProcessoM16], conversa: _SomDaConversa
    ) -> None:
        _abrir(MESA[0])
        conversa.gravam = {_voz(MESA[0]): ["70"]}
        conversa.fontes = {_voz(MESA[0]): (54, mudo)}
        conversa.volta()
        assert len(filtros) == 1 and conversa.passos == []

    @pytest.mark.parametrize("quem", range(4))
    @pytest.mark.parametrize("fontes", ["muda", "desconhecida", "sem leitura"])
    @pytest.mark.parametrize("fluxos_lidos", [True, False])
    def test_o_mudo_com_a_conversa_aberta_mata_o_filtro_antes_de_devolver_o_fluxo(
        self, quem: int, fontes: str, fluxos_lidos: bool,
        filtros: list[_ProcessoM16], conversa: _SomDaConversa,
    ) -> None:
        uniq = MESA[quem]
        _em_conversa(uniq, conversa)
        mortos: list[bool] = []
        conversa.ao_desmarcar = lambda: mortos.append(filtros[1].codigo is not None)
        conversa.fontes = {"muda": {_voz(uniq): (54, True)}, "desconhecida": {_voz(uniq): (54, None)},
                           "sem leitura": None}[fontes]
        if not fluxos_lidos:
            conversa.gravam = None
        conversa.volta()
        assert mortos == [True] and conversa.passos == [("-d", "70", "hefesto.conversa")]
        assert len(filtros) == 2 and filtros[0].codigo is None

    def test_a_marca_que_sobrou_do_servico_que_caiu_sai_com_o_filtro(
        self, filtros: list[_ProcessoM16], conversa: _SomDaConversa
    ) -> None:
        _abrir(MESA[0])
        conversa.gravam = {_da_conversa(MESA[0]): ["70"]}
        conversa.fontes = {_voz(MESA[0]): (54, False)}
        conversa.volta()
        conversa.fontes = {_voz(MESA[0]): (54, True)}
        conversa.volta()
        assert conversa.passos == [
            ("abre", _da_conversa(MESA[0]), "54"), ("-d", "70", "hefesto.conversa")]

    def test_a_conversa_que_nao_confirma_que_abriu_nao_recebe_o_fluxo(
        self, filtros: list[_ProcessoM16], conversa: _SomDaConversa
    ) -> None:
        _abrir(MESA[0])
        conversa.gravam = {_voz(MESA[0]): ["70"]}
        conversa.fontes = {_voz(MESA[0]): (54, False)}
        conversa.abre = False
        conversa.volta()
        assert filtros[1].codigo is not None
        assert ("70", "hefesto.conversa", "1") not in conversa.passos

    def test_o_mudo_que_chega_enquanto_a_conversa_abre_vence(
        self, filtros: list[_ProcessoM16], conversa: _SomDaConversa
    ) -> None:
        _abrir(MESA[0])
        conversa.gravam = {_voz(MESA[0]): ["70"]}
        conversa.fontes = {_voz(MESA[0]): (54, False)}
        conversa.ao_abrir = lambda: conversa.fontes.update({_voz(MESA[0]): (54, True)})
        conversa.volta()
        assert filtros[1].codigo is not None
        assert ("70", "hefesto.conversa", "1") not in conversa.passos

    @pytest.mark.parametrize(("respostas", "abriu"), [
        ([(0, ""), (0, "false")], True), ([(0, ""), (0, "true")], False),
        ([(1, ""), (0, "false")], False), ([(0, ""), (1, "")], False), ([(0, ""), (0, "")], False),
    ])
    def test_abrir_a_conversa_so_vale_com_o_mudo_lido_de_volta(
        self, respostas: list[tuple[int, str]], abriu: bool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fila, vistos = list(respostas), []

        def rodar(argv: list[str]) -> tuple[int, str]:
            vistos.append(argv)
            rc, dito = fila.pop(0)
            return rc, dito and (
                "    Prop: key Spa:Pod:Object:Param:Props:mute (65540), flags 00000000\n"
                f"      Bool {dito}\n")

        monkeypatch.setattr(microfone_filtrado, "_abrir_o_no", _ABRIR_O_NO)
        monkeypatch.setattr(eleicao_de_microfone, "_rodar", rodar)
        assert microfone_filtrado._abrir_o_no("no", [50, 150]) is abriu
        assert vistos[0] == ["pw-cli", "set-param", "no", "Props",
                             "{ mute = false channelVolumes = [ 0.125000 1.000000 ] }"]

    @pytest.mark.parametrize("quem", range(4))
    @pytest.mark.parametrize("fonte", [None, CABO_M14])
    def test_o_botao_e_a_tela_calam_o_canal_que_alimenta_as_duas_vozes(
        self, quem: int, fonte: str | None, mundo_m14: _Mundo
    ) -> None:
        uniq = P_M14[quem]
        mundo_m14.palavras[uniq] = True
        canal = mundo_m14.abrir(uniq, fonte)
        for da_conversa in (False, True):
            conf = microfone_filtrado.conf_do_filtro(canal.nome, "x", da_conversa=da_conversa)
            assert f'target.object = "{canal.nome}"' in conf and "node.dont-fallback = true" in conf
        canal_do_microfone.escrever_o_mudo(uniq, True, rodar=mundo_m14.rodar, lancar=mundo_m14.lancar)
        assert mundo_m14.mudos[-1][-2:] == [canal.nome, "1"] and mundo_m14.vivos(uniq) == []

    def test_o_canal_que_fecha_leva_o_filtro_da_conversa(
        self, filtros: list[_ProcessoM16], conversa: _SomDaConversa
    ) -> None:
        _em_conversa(MESA[0], conversa)
        canal_do_microfone.fechar(MESA[0])
        assert [f.codigo is None for f in filtros] == [False, False]

    def test_o_filtro_da_conversa_que_cai_nao_renasce_a_cada_evento(
        self, filtros: list[_ProcessoM16], conversa: _SomDaConversa
    ) -> None:
        _abrir(MESA[0])
        conversa.gravam = {_voz(MESA[0]): ["70"]}
        conversa.fontes = {_voz(MESA[0]): (54, False)}
        for _ in range(5):
            conversa.volta()
            filtros[-1].codigo = 1 if len(filtros) > 1 else None
        assert len(filtros) == 2

    def test_sem_a_leitura_dos_fluxos_a_conversa_aberta_segue(
        self, filtros: list[_ProcessoM16], conversa: _SomDaConversa
    ) -> None:
        _em_conversa(MESA[0], conversa)
        conversa.gravam = None
        conversa.volta()
        assert filtros[1].codigo is None and conversa.passos == []

    @pytest.mark.parametrize("livre", [True, False])
    def test_sem_a_regra_a_voz_fica_com_os_dois_filtros_ate_ela_chegar(
        self, livre: bool, filtros: list[_ProcessoM16], conversa: _SomDaConversa,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(qom, "ninguem_ouve", lambda _f: livre)
        monkeypatch.setattr(microfone_filtrado, "_CARENCIA_DO_LINK_S", 0.0)
        conversa.regra = False
        _abrir(MESA[0])
        conversa.gravam = {_voz(MESA[0]): ["70"]}
        conversa.fontes = {_voz(MESA[0]): (54, False)}
        conversa.volta()
        assert len(filtros) == 1 and "node.autoconnect" not in _conf(filtros[0])
        conversa.regra = True
        conversa.volta()
        assert len(filtros) == (2 if livre else 1)
        assert ("node.autoconnect = false" in _conf(filtros[-1])) is livre


def _gravador(indice: int, fonte: int, corked: bool = False, **props: str) -> dict[str, Any]:
    return {"index": indice, "source": fonte, "corked": corked, "properties": {
        "object.id": str(indice + 100), **{k.replace("_", "."): v for k, v in props.items()}}}


def test_quem_grava_se_parte_em_jogo_e_conversa(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    for pid, nome in ((50, "Discord"), (51, "jogo-nativo")):
        (tmp_path / str(pid)).mkdir()
        (tmp_path / str(pid) / "comm").write_text(f"{nome}\n")
        (tmp_path / str(pid) / "cmdline").write_bytes(nome.encode() + b"\0")
        (tmp_path / str(pid) / "stat").write_text(f"{pid} ({nome}) S 1 0 0")
    monkeypatch.setattr(qom.quem_o_jogo_le, "conta_como_jogo",
                        lambda nome, *_a, **_k: nome == "jogo-nativo")
    qom._JA_VISTOS.clear()
    voz, dela = _voz(MESA[0]), _da_conversa(MESA[0])
    fluxos = [
        _gravador(1, 7, application_process_id="50", application_name="Discord"),
        _gravador(2, 7, application_process_id="51", application_name="jogo"),
        _gravador(3, 7, application_process_binary="wine64-preloader", application_name="jogo.exe"),
        _gravador(4, 7, corked=True, application_name="Zoom"),
        _gravador(5, 7, hefesto_papel="voz-filtrada"),
        _gravador(6, 7, application_name="pavucontrol", resample_peaks="true"),
        _gravador(7, 8, application_name="Zoom"),
        _gravador(8, 99, application_name="Meet"),
        _gravador(9, 4294967295, application_name="Meet"),
    ]
    respostas = {"source-outputs": json.dumps(fluxos),
                 "sources": f"7\t{voz}\tx\n8\t{dela}\tx\n"}
    monkeypatch.setattr(qom, "_ler_se_respondeu",
                        lambda argv: next((v for k, v in respostas.items() if k in argv), None))
    monkeypatch.setattr(microfone_filtrado, "conversa_do_fluxo", lambda f: dela if f == "109" else "")
    assert qom.conversas_por_fonte(tmp_path) == {
        voz: ["101"], dela: ["107", "109"], "": ["108"]}
    assert not qom.ninguem_ouve(voz)
    so_na_conversa = json.dumps([_gravador(9, 4294967295, application_name="Meet")])
    assert list(qom.ouvintes_por_fonte(so_na_conversa, respostas["sources"], tmp_path)[0]) == [dela]
    del respostas["source-outputs"]
    assert qom.conversas_por_fonte(tmp_path) is None
    assert not qom.ninguem_ouve("outra")


def test_a_luz_do_mic_segue_acesa_com_a_voz_no_filtro_da_conversa() -> None:
    nos = qom._os_nos_que_carregam_a_voz(
        _voz(MESA[2]), [], MESA[2], list(MESA), None)
    assert {_voz(MESA[2]), _cru(MESA[2]), _da_conversa(MESA[2])} <= set(nos)


def test_a_conversa_e_vista_pelo_evento_do_som_e_nao_por_pesquisa(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.integrations import fontes_de_captura as fontes_mod
    from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

    sub = bt_mic.BtMicSubsystem()
    marcas = {("sources",): 0, ("sources", "source-outputs"): 0}
    esperas: list[tuple[str, ...]] = []
    cuidadas: list[int] = []
    lidas: list[int] = []

    def esperar(marca: int, _prazo: float, tipos: tuple[str, ...]) -> int:
        esperas.append(tipos)
        if len(esperas) == 2:
            marcas[tipos] += 1
        if len(esperas) == 3:
            sub._parar.set()
        return marcas[tipos]

    monkeypatch.setattr(RETRATO, "marca", lambda tipos: marcas[tuple(tipos)])
    monkeypatch.setattr(RETRATO, "esperar", esperar)
    monkeypatch.setattr(microfone_filtrado, "cuidar_das_conversas", lambda: cuidadas.append(len(esperas)))
    monkeypatch.setattr(fontes_mod, "sem_os_nos_nossos", lambda f: lidas.append(1) or f)
    sub._ouvir_as_fontes()
    assert cuidadas == [2] and lidas == []
    assert set(esperas) == {("sources", "source-outputs")}


class TestAEleicaoEsperaAVoz:
    def test_o_cru_chega_antes_e_a_eleicao_espera_a_voz(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from hefesto_dualsense4unix.integrations import eleicao_de_microfone as el
        from hefesto_dualsense4unix.integrations.retrato_do_som import RETRATO

        uniq = MESA[0]
        voltas = [[_cru(uniq)], [_cru(uniq)], [_cru(uniq), _voz(uniq)]]

        def agora() -> list[str]:
            return voltas.pop(0) if len(voltas) > 1 else voltas[0]

        monkeypatch.setattr(el, "fontes_de_captura_agora", agora)
        monkeypatch.setattr(el, "casamento_usb_agora", lambda _c: None)
        monkeypatch.setattr(microfone_filtrado, "voz_de", lambda _u: _voz(uniq))
        monkeypatch.setattr(RETRATO, "esperar", lambda marca, *_a, **_k: marca)
        fontes, _usb = el.EleitorDeMicrofone()._canal_no_ar(uniq, [uniq])
        assert fontes_de_captura.escolher_fonte(fontes, uniq, [uniq]) == _voz(uniq)

    def test_sem_filtro_a_eleicao_nao_espera(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from hefesto_dualsense4unix.integrations import eleicao_de_microfone as el

        uniq = MESA[1]
        monkeypatch.setattr(el, "fontes_de_captura_agora", lambda: [_cru(uniq)])
        monkeypatch.setattr(el, "casamento_usb_agora", lambda _c: None)
        monkeypatch.setattr(microfone_filtrado, "voz_de", lambda _u: "")
        fontes, _usb = el.EleitorDeMicrofone()._canal_no_ar(uniq, [uniq])
        assert fontes == [_cru(uniq)]


SINK_P1 = "alsa_output.usb-Sony_DualSense-00.analog-surround-40"


SINK_P2 = "alsa_output.usb-Sony_DualSense-00.2.analog-surround-40"


SINK_PC = "alsa_output.pci-0000_0c_00.4.analog-stereo"


SINK_TV = "alsa_output.pci-0000_0a_00.1.hdmi-stereo"


DE_CONTROLE = {SINK_P1, SINK_P2}


def _destino(rota: str, sink: str, padrao: str, anterior: str = "",
             sinks: tuple[str, ...] = (SINK_P1, SINK_P2, SINK_PC)) -> str:
    return monitor_do_microfone.destino_da_rota(
        rota, sink_do_controle=sink, sink_padrao=padrao, anterior=anterior,
        saidas_medidas=sinks, e_de_controle=DE_CONTROLE.__contains__)


class TestODestinoDaRota:
    def test_tudo_no_controle_toca_no_alto_falante_dele(self) -> None:
        assert _destino("pc", SINK_P1, SINK_P1) == SINK_P1

    @pytest.mark.parametrize("rota", ["nada", "jogo", ""])
    def test_as_outras_rotas_tocam_no_pc(self, rota: str) -> None:
        assert _destino(rota, SINK_P1, SINK_TV) == SINK_TV

    def test_o_pc_tomado_por_outro_controle_volta_a_saida_guardada(self) -> None:
        assert _destino("nada", SINK_P1, SINK_P2, anterior=SINK_TV) == SINK_TV

    def test_sem_memoria_vai_a_primeira_saida_que_nao_e_de_controle(self) -> None:
        sinks = (SINK_P1, "hefesto_som_X", SINK_P2, SINK_PC)
        assert _destino("jogo", SINK_P1, SINK_P2, sinks=sinks) == SINK_PC

    def test_no_radio_sem_saida_propria_o_pc_responde(self) -> None:
        assert _destino("pc", "", SINK_TV) == SINK_TV


@pytest.fixture
def lacos(monkeypatch: pytest.MonkeyPatch):
    nascidos: list[_ProcessoM16] = []

    def popen(argv: list[str], *_a: Any, **_k: Any) -> _ProcessoM16:
        proc = _ProcessoM16(list(argv))
        nascidos.append(proc)
        return proc

    monkeypatch.setattr(laco_de_audio.subprocess, "Popen", popen)
    monkeypatch.setattr(laco_de_audio.shutil, "which", lambda _n: "/usr/bin/pw-loopback")
    monitor_do_microfone.desligar_todos()
    yield nascidos
    monitor_do_microfone.desligar_todos()


def _tocando_em(proc: _ProcessoM16) -> str:
    return proc.argv[proc.argv.index("--playback") + 1] if "--playback" in proc.argv else ""


class TestORetornoSegueARota:
    def test_seguir_troca_a_saida_e_mantem_a_captura(self, lacos: list[_ProcessoM16]) -> None:
        uniq = MESA[0]
        assert monitor_do_microfone.ligar(uniq, _voz(uniq), destino=SINK_TV)
        assert monitor_do_microfone.seguir(uniq, SINK_P1)
        assert lacos[0].codigo is not None
        assert _tocando_em(lacos[-1]) == SINK_P1
        assert lacos[-1].argv[lacos[-1].argv.index("--capture") + 1] == _voz(uniq)
        assert not monitor_do_microfone.seguir(uniq, SINK_P1)
        assert len(lacos) == 2

    def test_sem_retorno_de_pe_nao_se_liga_nada(self, lacos: list[_ProcessoM16]) -> None:
        assert not monitor_do_microfone.seguir(MESA[1], SINK_P1)
        assert lacos == []


class _Ctx:
    def __init__(self, conectados: list[dict[str, Any]]) -> None:
        self.conectados = conectados

    def por_uniq(self, uniq: str) -> dict[str, Any]:
        return next((c for c in self.conectados if c.get("uniq") == uniq), {})


def _entrada(uniq: str, rota: str) -> dict[str, Any]:
    from hefesto_dualsense4unix.interface.pacotes import a02_controles

    byte = {v: k for k, v in a02_controles.NOME_DO_BOTAO_DA_ROTA.items()}[rota]
    return {"uniq": uniq, "speaker": {"rota": byte},
            "audio": {"mic_mudo": False, "canal_ativo": True, "canal_mudo": False}}


@pytest.fixture
def gesto(monkeypatch: pytest.MonkeyPatch, lacos: list[_ProcessoM16]):
    from hefesto_dualsense4unix.app import audio_saida
    from hefesto_dualsense4unix.interface.pacotes import a02_controles

    estado: dict[str, Any] = {"saida": SINK_TV, "lista": (SINK_P1, SINK_P2, SINK_TV), "json": ""}

    def ler(argv: list[str]) -> str:
        if argv[1:] == ["get-default-sink"]:
            return estado["saida"] + "\n"
        if argv[1:] == ["list", "sinks", "short"]:
            return "".join(f"{i}\t{s}\tPipeWire\ts16le 2ch 48000Hz\tIDLE\n"
                           for i, s in enumerate(estado["lista"]))
        if argv[1:] == ["--format=json", "list", "sinks"]:
            return estado["json"]
        return ""

    monkeypatch.setattr(audio_saida, "rodar_leitura", ler)
    monkeypatch.setattr(audio_saida, "_ler_anterior", lambda: "")
    monkeypatch.setattr(audio_saida, "e_saida_de_controle",
                        lambda nome, _lista: nome in DE_CONTROLE)
    monkeypatch.setattr(a02_controles, "_sink_para_o_som",
                        lambda uniq, _m: {MESA[0]: SINK_P1, MESA[1]: SINK_P2}.get(uniq, ""))
    monkeypatch.setattr(a02_controles.teste_do_microfone, "fonte_do_controle",
                        lambda uniq, **_k: _voz(uniq))
    monkeypatch.setattr(a02_controles.fios, "soltar", lambda _nome, alvo, *args: alvo(*args))
    a02_controles._CAMADA_1.clear()
    a02_controles._ROTA_DO_RETORNO.clear()
    yield a02_controles, estado
    a02_controles._CAMADA_1.clear()
    a02_controles._ROTA_DO_RETORNO.clear()


class TestOGestoDoMicrofone:
    def test_rota_no_controle_o_retorno_sai_no_controle(self, gesto, lacos) -> None:
        a02, _ = gesto
        ctx = _Ctx([_entrada(MESA[0], "pc")])
        a02.mic_retorno(ctx, {"uniq": MESA[0]}, None)
        assert _tocando_em(lacos[-1]) == SINK_P1
        assert lacos[-1].argv[lacos[-1].argv.index("--capture") + 1] == _voz(MESA[0])

    def test_rota_no_pc_o_retorno_sai_no_pc(self, gesto, lacos) -> None:
        a02, _ = gesto
        a02.mic_retorno(_Ctx([_entrada(MESA[0], "nada")]), {"uniq": MESA[0]}, None)
        assert _tocando_em(lacos[-1]) == SINK_TV

    def test_a_saida_do_pc_presa_em_outro_controle_nao_leva_o_retorno(self, gesto, lacos) -> None:
        a02, estado = gesto
        estado["saida"] = SINK_P2
        ctx = _Ctx([_entrada(MESA[0], "jogo"), _entrada(MESA[1], "pc")])
        a02.mic_retorno(ctx, {"uniq": MESA[0]}, None)
        assert _tocando_em(lacos[-1]) == SINK_TV

    def test_a_rota_que_troca_leva_o_retorno_junto(self, gesto, lacos) -> None:
        a02, _ = gesto
        entrada = _entrada(MESA[0], "nada")
        ctx = _Ctx([entrada])
        a02.mic_retorno(ctx, {"uniq": MESA[0]}, None)
        a02._seguir_o_retorno(ctx.conectados, (MESA[0],))
        assert _tocando_em(lacos[-1]) == SINK_TV
        entrada["speaker"] = _entrada(MESA[0], "pc")["speaker"]
        a02._seguir_o_retorno(ctx.conectados, (MESA[0],))
        assert _tocando_em(lacos[-1]) == SINK_P1
        assert sum(p.codigo is None for p in lacos) == 1


SINK_SPDIF = "alsa_output.pci-0000_0c_00.4.iec958-stereo"


def _json_dos_sinks(portas: dict[str, tuple[str, int]]) -> str:
    import json

    return json.dumps([
        {"name": nome, "active_port": "saida", "properties": {"priority.session": str(prio)},
         "ports": [{"name": "saida", "availability": disponivel}]}
        for nome, (disponivel, prio) in portas.items()])


class TestORetornoSemMemoriaVaiASaidaMedida:
    @pytest.mark.parametrize("quem", range(4))
    def test_com_o_pc_preso_em_outro_controle_o_retorno_vai_a_porta_ligada(
        self, gesto, lacos, quem: int
    ) -> None:
        a02, estado = gesto
        uniq = MESA[quem]
        dono = MESA[1] if quem != 1 else MESA[0]
        estado["saida"] = SAIDA_DE_CADA_UM[dono]
        estado["lista"] = (SINK_SPDIF, SINK_P1, SINK_P2, SINK_TV)
        estado["json"] = _json_dos_sinks(
            {SINK_SPDIF: ("availability unknown", 736), SINK_TV: ("available", 696)})
        ctx = _Ctx([_entrada(u, "pc" if u == dono else "jogo") for u in MESA])
        a02.mic_retorno(ctx, {"uniq": uniq}, None)
        assert _tocando_em(lacos[-1]) == SINK_TV


SAIDA_DE_CADA_UM = {MESA[0]: SINK_P1, MESA[1]: SINK_P2, MESA[2]: SINK_TV, MESA[3]: SINK_TV}


class TestOGestoEmTodaAMesa:
    @pytest.mark.parametrize("quem", range(4))
    def test_rota_no_controle_em_cada_jogador(self, gesto, lacos, quem: int) -> None:
        a02, _ = gesto
        uniq = MESA[quem]
        ctx = _Ctx([_entrada(u, "pc" if u == uniq else "nada") for u in MESA])
        a02.mic_retorno(ctx, {"uniq": uniq}, None)
        assert _tocando_em(lacos[-1]) == SAIDA_DE_CADA_UM[uniq]
        assert lacos[-1].argv[lacos[-1].argv.index("--capture") + 1] == _voz(uniq)

    @pytest.mark.parametrize("quem", range(4))
    def test_o_pc_preso_no_controle_de_outro_nao_leva_o_retorno(
        self, gesto, lacos, quem: int
    ) -> None:
        a02, estado = gesto
        uniq = MESA[quem]
        dono = MESA[1] if quem != 1 else MESA[0]
        estado["saida"] = SAIDA_DE_CADA_UM[dono]
        ctx = _Ctx([_entrada(u, "pc" if u == dono else "jogo") for u in MESA])
        a02.mic_retorno(ctx, {"uniq": uniq}, None)
        assert _tocando_em(lacos[-1]) == SINK_TV


class TestOCliqueQueApagaVenceATroca:
    def test_o_retorno_apagado_no_meio_da_troca_fica_apagado(
        self, lacos: list[_ProcessoM16], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        uniq = MESA[2]
        familia = monitor_do_microfone._LACOS
        assert monitor_do_microfone.ligar(uniq, _voz(uniq), destino=SINK_TV)
        real = familia.desligar

        def o_clique_chega_antes(chave: str) -> bool:
            real(chave)
            return real(chave)

        monkeypatch.setattr(familia, "desligar", o_clique_chega_antes)
        assert not monitor_do_microfone.seguir(uniq, SINK_P1)
        assert len(lacos) == 1
        assert not monitor_do_microfone.esta_ligado(uniq)


class TestQuemGravaOCruAcendeALuz:
    @pytest.mark.parametrize("quem", range(4))
    def test_a_voz_e_o_cru_carregam_a_voz(self, quem: int) -> None:
        from hefesto_dualsense4unix.integrations import quem_ouve_o_microfone as qo

        uniq = MESA[quem]
        fontes = [n for u in MESA for n in (_cru(u), _voz(u))]
        nos = qo._os_nos_que_carregam_a_voz(_voz(uniq), fontes, uniq, list(MESA), None)
        assert _voz(uniq) in nos
        assert _cru(uniq) in nos
        assert all(marca_do_aparelho(uniq) in no for no in nos)

    def test_sem_a_voz_o_cru_entra_uma_vez_so(self) -> None:
        from hefesto_dualsense4unix.integrations import quem_ouve_o_microfone as qo

        uniq = MESA[0]
        nos = qo._os_nos_que_carregam_a_voz(_cru(uniq), [_cru(uniq)], uniq, [uniq], None)
        assert nos == [_cru(uniq), _da_conversa(uniq)]


WEBCAM = "alsa_input.usb-Logitech_Webcam-02.analog-stereo"


class _ServidorM16:
    def __init__(self, ativa: str, gravada: str | None, fontes: list[str]) -> None:
        self.ativa = ativa
        self.gravada = gravada
        self.fontes = fontes
        self.escritas: list[str] = []

    def rodar(self, argv: list[str]) -> tuple[int, str]:
        if argv[1:] == ["get-default-source"]:
            return 0, self.ativa
        if argv[1:] == ["list", "sources"] or argv[1:] == ["list", "sources", "short"]:
            return 0, "".join(f"{i}\t{n}\tPipeWire\ts16le 1ch 48000Hz\tIDLE\n"
                              for i, n in enumerate(self.fontes))
        if argv[1] == "set-default-source":
            self.ativa = self.gravada = argv[2]
            self.escritas.append(argv[2])
            return 0, ""
        return 127, ""


@pytest.fixture
def servidor(monkeypatch: pytest.MonkeyPatch):
    from hefesto_dualsense4unix.core import system_check
    from hefesto_dualsense4unix.integrations import eleicao_de_microfone as el

    def montar(ativa: str, gravada: str | None, fontes: list[str]) -> _ServidorM16:
        falso = _ServidorM16(ativa, gravada, fontes)
        monkeypatch.setattr(el, "_rodar", falso.rodar)
        monkeypatch.setattr(system_check, "fonte_configurada_do_wireplumber", lambda: falso.gravada)
        return falso

    return montar


def _nas_fontes(*uniqs: str, com_voz: bool = True) -> list[str]:
    return [n for u in uniqs for n in ((_cru(u), _voz(u)) if com_voz else (_cru(u),))]


class TestOPadraoGravadoNoCruPassaAVoz:
    @pytest.mark.parametrize("quem", range(4))
    def test_padrao_no_cru_do_controle_passa_a_voz_dele(
            self, filtros: list[_ProcessoM16], servidor, quem: int) -> None:
        uniq = MESA[quem]
        _abrir(uniq)
        sv = servidor(_cru(uniq), _cru(uniq), _nas_fontes(uniq))
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [uniq]
        assert sv.escritas == [_voz(uniq)] and sv.ativa == _voz(uniq)

    def test_so_a_escolha_gravada_no_cru_tambem_passa(
            self, filtros: list[_ProcessoM16], servidor) -> None:
        uniq = MESA[0]
        _abrir(uniq)
        sv = servidor(WEBCAM, _cru(uniq), _nas_fontes(uniq))
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [uniq]
        assert sv.escritas == [_voz(uniq)]

    def test_padrao_de_outra_fonte_nao_se_toca(
            self, filtros: list[_ProcessoM16], servidor) -> None:
        uniq = MESA[0]
        _abrir(uniq)
        sv = servidor(WEBCAM, WEBCAM, [*_nas_fontes(uniq), WEBCAM])
        assert canal_do_microfone.acertar_o_padrao_da_voz() == []
        assert sv.escritas == [] and sv.ativa == WEBCAM

    @pytest.mark.parametrize("quem", range(4))
    def test_o_padrao_eleito_sozinho_nao_vira_escolha(
            self, filtros: list[_ProcessoM16], servidor, quem: int) -> None:
        uniq = MESA[quem]
        _abrir(uniq)
        sv = servidor(_cru(uniq), None, _nas_fontes(uniq))
        assert canal_do_microfone.acertar_o_padrao_da_voz() == []
        assert sv.escritas == [] and sv.gravada is None

    def test_a_escolha_gravada_em_outra_fonte_fica(
            self, filtros: list[_ProcessoM16], servidor) -> None:
        uniq = MESA[0]
        _abrir(uniq)
        sv = servidor(_cru(uniq), WEBCAM, [*_nas_fontes(uniq), WEBCAM])
        assert canal_do_microfone.acertar_o_padrao_da_voz() == []
        assert sv.escritas == [] and sv.gravada == WEBCAM

    def test_a_escolha_gravada_se_le_ao_vivo(self, servidor, monkeypatch) -> None:
        from hefesto_dualsense4unix.integrations import eleicao_de_microfone as el

        sv = servidor(WEBCAM, None, [WEBCAM])
        real = sv.rodar

        def com_metadata(argv: list[str]) -> tuple[int, str]:
            if argv[0] == "pw-metadata":
                return 0, "update: id:0 key:'default.configured.audio.source' value:'{ \"name\": \"fonte-x\" }'"
            return real(argv)

        monkeypatch.setattr(el, "_rodar", com_metadata)
        assert el.fonte_gravada_agora() == "fonte-x"

    @pytest.mark.parametrize("quem", range(4))
    def test_a_escolha_que_o_servidor_ja_apagou_nao_volta_pelo_arquivo(
            self, filtros: list[_ProcessoM16], servidor, monkeypatch, quem: int) -> None:
        from hefesto_dualsense4unix.integrations import eleicao_de_microfone as el

        uniq = MESA[quem]
        _abrir(uniq)
        sv = servidor(_cru(uniq), _cru(uniq), _nas_fontes(uniq))
        real = sv.rodar

        def sem_escolha(argv: list[str]) -> tuple[int, str]:
            if argv[0] == "pw-metadata":
                return 0, 'Found "default" metadata 41'
            return real(argv)

        monkeypatch.setattr(el, "_rodar", sem_escolha)
        assert el.fonte_gravada_agora() is None
        assert canal_do_microfone.acertar_o_padrao_da_voz() == []
        assert sv.escritas == []

    def test_padrao_no_cru_de_outro_controle_nao_vai_para_a_voz_deste(
            self, filtros: list[_ProcessoM16], servidor) -> None:
        _abrir(MESA[0])
        sv = servidor(_cru(MESA[1]), _cru(MESA[1]), _nas_fontes(MESA[0], MESA[1]))
        assert canal_do_microfone.acertar_o_padrao_da_voz() == []
        assert sv.escritas == []

    def test_a_mesa_dos_quatro_mexe_so_no_dono_do_padrao(
            self, filtros: list[_ProcessoM16], servidor) -> None:
        for uniq in MESA:
            _abrir(uniq, f"Microfone - Controle {MESA.index(uniq) + 1}")
        sv = servidor(_cru(MESA[2]), _cru(MESA[2]), _nas_fontes(*MESA))
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [MESA[2]]
        assert sv.escritas == [_voz(MESA[2])]

    def test_a_voz_que_ainda_nao_chegou_a_lista_espera(
            self, filtros: list[_ProcessoM16], servidor) -> None:
        uniq = MESA[0]
        _abrir(uniq)
        sv = servidor(_cru(uniq), _cru(uniq), _nas_fontes(uniq, com_voz=False))
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [] and sv.escritas == []
        sv.fontes = _nas_fontes(uniq)
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [uniq]

    def test_a_segunda_volta_nao_escreve_de_novo(
            self, filtros: list[_ProcessoM16], servidor) -> None:
        uniq = MESA[1]
        _abrir(uniq)
        sv = servidor(_cru(uniq), _cru(uniq), _nas_fontes(uniq))
        canal_do_microfone.acertar_o_padrao_da_voz()
        assert canal_do_microfone.acertar_o_padrao_da_voz() == []
        assert sv.escritas == [_voz(uniq)]

    def test_o_cru_que_a_pessoa_escolhe_depois_fica(
            self, filtros: list[_ProcessoM16], servidor) -> None:
        uniq = MESA[2]
        _abrir(uniq)
        sv = servidor(_cru(uniq), _cru(uniq), _nas_fontes(uniq))
        canal_do_microfone.acertar_o_padrao_da_voz()
        sv.ativa = sv.gravada = _cru(uniq)
        assert canal_do_microfone.acertar_o_padrao_da_voz() == []
        assert sv.ativa == _cru(uniq) and sv.escritas == [_voz(uniq)]

    def test_o_canal_que_volta_acerta_de_novo(
            self, filtros: list[_ProcessoM16], servidor) -> None:
        uniq = MESA[0]
        _abrir(uniq)
        sv = servidor(_cru(uniq), _cru(uniq), _nas_fontes(uniq))
        canal_do_microfone.acertar_o_padrao_da_voz()
        canal_do_microfone.fechar(uniq)
        sv.ativa = sv.gravada = _cru(uniq)
        _abrir(uniq)
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [uniq]
        assert sv.escritas == [_voz(uniq), _voz(uniq)]

    def test_o_filtro_que_cai_devolve_o_padrao_ao_cru(
            self, filtros: list[_ProcessoM16], servidor) -> None:
        uniq = MESA[3]
        _abrir(uniq)
        sv = servidor(_cru(uniq), _cru(uniq), _nas_fontes(uniq))
        canal_do_microfone.acertar_o_padrao_da_voz()
        assert sv.ativa == _voz(uniq)
        filtros[0].codigo = 1
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [uniq]
        assert sv.ativa == _cru(uniq) and sv.escritas == [_voz(uniq), _cru(uniq)]

    def test_filtro_que_cai_com_o_padrao_em_outra_fonte_nao_toca_em_nada(
            self, filtros: list[_ProcessoM16], servidor) -> None:
        uniq = MESA[0]
        _abrir(uniq)
        sv = servidor(WEBCAM, WEBCAM, [*_nas_fontes(uniq, com_voz=False), WEBCAM])
        filtros[0].codigo = 1
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [] and sv.escritas == []

    def test_sem_canal_de_pe_nao_se_pergunta_nada(self, filtros: list[_ProcessoM16], servidor) -> None:
        sv = servidor(_cru(MESA[0]), _cru(MESA[0]), _nas_fontes(MESA[0]))
        assert canal_do_microfone.acertar_o_padrao_da_voz() == [] and sv.escritas == []

    def test_a_volta_do_servico_chama_o_acerto(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.bt_mic import BtMicSubsystem

        chamadas: list[str] = []
        monkeypatch.setattr(canal_do_microfone, "reerguer_o_que_sumiu", lambda: [])
        monkeypatch.setattr(canal_do_microfone, "acertar_o_padrao_da_voz",
                            lambda: chamadas.append("acertou") or [])
        BtMicSubsystem.__new__(BtMicSubsystem)._reerguer_os_canais()
        assert chamadas == ["acertou"]


class TestOExceptQueEngoleDizOQueEngoliu:
    def test_a_passagem_da_escolha_que_falha_vai_ao_diario(
            self, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
        from hefesto_dualsense4unix.integrations import eleicao_de_microfone as el

        def quebra(*_a: object, **_k: object) -> bool:
            raise RuntimeError("wpctl sumiu")

        monkeypatch.setattr(el, "passar_a_escolha_gravada_ao_nome_novo", quebra)
        with caplog.at_level("WARNING"):
            canal_do_microfone._passar_a_escolha_do_usuario(MESA[0], _cru(MESA[0]))
        registro = [r for r in caplog.records
                    if r.getMessage() == "canal_do_mic_escolha_nao_passou_ao_nome_novo"]
        assert registro and registro[0].exc_info is not None
        assert "wpctl sumiu" in str(registro[0].exc_info[1])

    def test_o_padrao_que_nao_passa_vai_ao_diario_e_o_controle_seguinte_passa(
            self, filtros: list[_ProcessoM16], servidor, caplog: pytest.LogCaptureFixture) -> None:
        primeiro, segundo = MESA[0], MESA[1]
        _abrir(primeiro)
        _abrir(segundo)
        servidor(_cru(segundo), _cru(segundo), _nas_fontes(primeiro, segundo))
        vistos: list[str] = []

        def passar(uniq: str, origem: str, destino: str) -> bool:
            vistos.append(uniq)
            if uniq == primeiro:
                raise OSError("pactl caiu")
            return True

        with caplog.at_level("WARNING"):
            passaram = canal_do_microfone.acertar_o_padrao_da_voz(passar=passar)
        assert vistos == [primeiro, segundo] and passaram == [segundo]
        assert any(r.getMessage() == "canal_do_mic_padrao_da_voz_nao_passou"
                   and r.exc_info is not None and "pactl caiu" in str(r.exc_info[1])
                   and getattr(r, "origem", None) == _cru(primeiro)
                   and getattr(r, "destino", None) == _voz(primeiro)
                   for r in caplog.records)

    def test_o_censo_de_usb_que_nao_monta_diz_a_causa_e_devolve_nao_sei(
            self, monkeypatch: pytest.MonkeyPatch) -> None:
        from structlog.testing import capture_logs

        from hefesto_dualsense4unix.integrations import eleicao_de_microfone as el
        from hefesto_dualsense4unix.integrations import porta_do_som, usb_pai

        def quebra(*_a: object, **_k: object) -> dict[str, str]:
            raise PermissionError("sem acesso ao sysfs")

        monkeypatch.setattr(el, "_ler", lambda _a: (0, ""))
        monkeypatch.setattr(porta_do_som, "sysfs_por_no", lambda *_a, **_k: {"no": "x"})
        monkeypatch.setattr(usb_pai, "usb_pai_por_uniq", quebra)
        with capture_logs() as linhas:
            assert el.casamento_usb_agora([MESA[0]]) is None
        achada = [x for x in linhas if x["event"] == "eleicao_mic_censo_de_usb_nao_montou"]
        assert achada and achada[0]["log_level"] == "warning" and achada[0]["exc_info"] is True

    def test_a_leitura_da_escolha_gravada_que_falha_diz(
            self, monkeypatch: pytest.MonkeyPatch) -> None:
        from structlog.testing import capture_logs

        from hefesto_dualsense4unix.core import system_check
        from hefesto_dualsense4unix.integrations import eleicao_de_microfone as el

        def quebra() -> str | None:
            raise OSError("o arquivo do WirePlumber não se lê")

        monkeypatch.setattr(el, "_rodar", lambda _a: (127, ""))
        monkeypatch.setattr(system_check, "fonte_configurada_do_wireplumber", quebra)
        with capture_logs() as linhas:
            assert el.fonte_gravada_agora() is None
        falhas = [x for x in linhas if x["event"] == "eleicao_mic_leitura_do_padrao_falhou"]
        assert len(falhas) == 1 and falhas[0]["log_level"] == "warning"


class _WirePlumber:
    SEM_FONTE = 4294967295
    MIC_DO_PC = "alsa_input.pci-0000_75_00.6.analog-stereo"

    def __init__(self) -> None:
        self.fontes: dict[str, int] = {self.MIC_DO_PC: 50}
        self.entradas: dict[str, tuple[str, int]] = {}
        self.leram_o_pc: list[str] = []
        self.lancados: list[_ProcessoM16] = []
        self.atraso = False
        self._proximo = 100

    def _indice(self) -> int:
        self._proximo += 1
        return self._proximo

    def cru_aparece(self, nome: str) -> None:
        self.fontes[nome] = self._indice()
        for entrada, (alvo, _ligada) in list(self.entradas.items()):
            if alvo == nome:
                self.entradas[entrada] = (alvo, self.fontes[nome])

    def falhar_o_link(self, uniq: str) -> None:
        entrada = f"hefesto-voz-entrada-{marca_do_aparelho(uniq)}"
        self.entradas[entrada] = (self.entradas[entrada][0], self.SEM_FONTE)

    def lancar(self, argv: list[str]) -> _ProcessoM16:
        proc = _ProcessoM16(list(argv))
        self.lancados.append(proc)
        conf = Path(argv[-1]).read_text(encoding="utf-8")
        captura = next(ln for ln in conf.splitlines() if "capture.props" in ln)
        entrada = captura.split('node.name = "')[1].split('"')[0]
        alvo = captura.split('target.object = "')[1].split('"')[0]
        if self.atraso:
            ligada = self.SEM_FONTE
        elif alvo in self.fontes:
            ligada = self.fontes[alvo]
        elif "node.dont-fallback = true" in captura:
            return proc
        else:
            ligada = self.fontes[self.MIC_DO_PC]
            self.leram_o_pc.append(entrada)
        self.entradas[entrada] = (alvo, ligada)
        voz = next(ln for ln in conf.splitlines() if "source.props" in ln)
        self.fontes[voz.split('node.name = "')[1].split('"')[0]] = self._indice()
        return proc

    def ligada(self, uniq: str) -> bool:
        entrada = f"hefesto-voz-entrada-{marca_do_aparelho(uniq)}"
        if entrada not in self.entradas:
            return False
        alvo, ligada = self.entradas[entrada]
        return ligada == self.fontes.get(alvo)

    def pactl(self, argv: list[str]) -> str | None:
        if argv == ["pactl", "--format=json", "list", "source-outputs"]:
            return pj.texto(*(
                pj.fluxo(i, ligada, tipo="source", props={"node.name": entrada})
                for i, (entrada, (_alvo, ligada)) in enumerate(self.entradas.items())))
        if argv == ["pactl", "--format=json", "list", "sources"]:
            return pj.texto(*(pj.no(i, nome) for nome, i in self.fontes.items()))
        if argv[:4] == ["pactl", "list", "sources", "short"]:
            return "".join(f"{i}\t{n}\tPipeWire\ts16le\tIDLE\n" for n, i in self.fontes.items())
        return None


class _SourceNoServidor(_Source):
    servidor: _WirePlumber

    def no_ar(self) -> bool:
        return True

    def fonte_no_ar(self, nome: str) -> bool:
        return nome in self.servidor.fontes


@pytest.fixture
def wireplumber(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    from hefesto_dualsense4unix.integrations import alto_falante_bt

    servidor = _WirePlumber()
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(microfone_filtrado, "_lancar_processo", servidor.lancar)
    monkeypatch.setattr(microfone_filtrado.shutil, "which", lambda _n: "/usr/bin/pipewire")
    monkeypatch.setattr(alto_falante_bt, "rodar_pactl", servidor.pactl)
    monkeypatch.setattr(canal_do_microfone, "_passar_a_escolha_do_usuario", lambda *_a: None)
    monkeypatch.setattr(canal_do_microfone, "_a_palavra_do_usuario", lambda _u: None)
    monkeypatch.setattr(_SourceNoServidor, "servidor", servidor, raising=False)
    microfone_filtrado.fechar_todos()
    for uniq in list(canal_do_microfone.de_pe()):
        canal_do_microfone.fechar(uniq)
    yield servidor
    for uniq in list(canal_do_microfone.de_pe()):
        canal_do_microfone.fechar(uniq)
    microfone_filtrado.fechar_todos()


def _abrir_o_canal(uniq: str) -> None:
    canal_do_microfone.abrir(uniq, "Microfone - Controle 1", fabrica=_SourceNoServidor,
                             rodar=lambda _argv: True)


class TestAVozLimpaSeReligaAoCanalCru:
    @pytest.mark.parametrize("quem", range(4))
    def test_o_filtro_que_nasce_antes_do_cru_nunca_le_o_pc_e_volta_ao_cru(
        self, wireplumber, monkeypatch: pytest.MonkeyPatch, quem: int
    ) -> None:
        uniq = MESA[quem]
        _abrir_o_canal(uniq)
        wireplumber.cru_aparece(_cru(uniq))
        assert wireplumber.leram_o_pc == []
        monkeypatch.setattr(microfone_filtrado, "_CARENCIA_DO_LINK_S", 0.0)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 2
        assert wireplumber.ligada(uniq)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 2

    @pytest.mark.parametrize("quem", range(4))
    def test_a_entrada_sem_o_cru_derruba_e_sobe_o_filtro(
        self, wireplumber, monkeypatch: pytest.MonkeyPatch, quem: int
    ) -> None:
        monkeypatch.setattr(microfone_filtrado, "_CARENCIA_DO_LINK_S", 0.0)
        for uniq in MESA:
            wireplumber.cru_aparece(_cru(uniq))
            _abrir_o_canal(uniq)
        wireplumber.falhar_o_link(MESA[quem])
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 5
        assert wireplumber.lancados[quem].codigo is not None
        assert wireplumber.ligada(MESA[quem])
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 5

    def test_a_voz_que_nunca_se_liga_se_refaz_com_espera_que_dobra(
        self, wireplumber, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        carencia = 0.15
        monkeypatch.setattr(microfone_filtrado, "_CARENCIA_DO_LINK_S", carencia)
        monkeypatch.setattr(microfone_filtrado, "_TETO_DA_ESPERA_S", carencia * 4)
        assert [microfone_filtrado._carencia(n) for n in (0, 1, 2, 3, 40)] == [
            carencia, carencia * 2, carencia * 4, carencia * 4, carencia * 4]
        uniq = MESA[0]
        _abrir_o_canal(uniq)
        time.sleep(carencia * 1.2)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 2
        time.sleep(carencia * 0.5)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 2
        time.sleep(carencia * 1.7)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 3
        wireplumber.cru_aparece(_cru(uniq))
        time.sleep(carencia * 4.2)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 4 and wireplumber.ligada(uniq)
        time.sleep(carencia * 4.2)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert microfone_filtrado._QUEDAS_SEGUIDAS == {}
        microfone_filtrado._QUEDAS_SEGUIDAS[uniq] = 5
        canal_do_microfone.fechar(uniq)
        assert microfone_filtrado._QUEDAS_SEGUIDAS == {}

    def test_o_filtro_que_morre_ao_nascer_tambem_espera_a_carencia_dobrada(
        self, wireplumber, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        carencia = 0.15
        monkeypatch.setattr(microfone_filtrado, "_CARENCIA_DO_LINK_S", carencia)
        lancar = wireplumber.lancar

        def morre_ao_nascer(argv: list[str]) -> _ProcessoM16:
            proc = lancar(argv)
            proc.codigo = 1
            return proc

        monkeypatch.setattr(microfone_filtrado, "_lancar_processo", morre_ao_nascer)
        uniq = MESA[1]
        wireplumber.cru_aparece(_cru(uniq))
        _abrir_o_canal(uniq)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 1
        time.sleep(carencia * 1.2)
        canal_do_microfone.reerguer_o_que_sumiu()
        time.sleep(carencia * 0.5)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 2
        monkeypatch.setattr(microfone_filtrado, "_lancar_processo", lancar)
        time.sleep(carencia * 1.7)
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 3 and wireplumber.ligada(uniq)
        assert microfone_filtrado.voz_no_ar(uniq, lambda _n: True, lambda _c: True) is True
        wireplumber.lancados[-1].codigo = 1
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 4

    def test_com_o_link_a_volta_nao_mexe(self, wireplumber, monkeypatch) -> None:
        monkeypatch.setattr(microfone_filtrado, "_CARENCIA_DO_LINK_S", 0.0)
        wireplumber.cru_aparece(_cru(MESA[0]))
        _abrir_o_canal(MESA[0])
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 1

    @pytest.mark.parametrize("com_o_cru", [True, False])
    def test_na_carencia_do_nascimento_a_volta_nao_mexe(self, wireplumber, com_o_cru) -> None:
        if com_o_cru:
            wireplumber.cru_aparece(_cru(MESA[0]))
        wireplumber.atraso = True
        _abrir_o_canal(MESA[0])
        canal_do_microfone.reerguer_o_que_sumiu()
        assert len(wireplumber.lancados) == 1

    def test_a_entrada_ligada_a_outra_fonte_nao_esta_ligada_ao_cru(self) -> None:
        from hefesto_dualsense4unix.integrations.porta_do_som import fluxos_do_texto, nos_do_texto

        cru = _cru(MESA[0])
        nos = nos_do_texto(pj.texto(pj.no(5, cru), pj.no(9, _WirePlumber.MIC_DO_PC)))
        entrada = {"node.name": microfone_filtrado.entrada_do_filtro(cru)}

        def com(alvo: int) -> Any:
            return fluxos_do_texto(pj.texto(pj.fluxo(1, alvo, tipo="source", props=entrada)))

        assert microfone_filtrado.entrada_ligada(cru, com(5), nos) is True
        assert microfone_filtrado.entrada_ligada(cru, com(9), nos) is False
        assert microfone_filtrado.entrada_ligada(cru, com(_WirePlumber.SEM_FONTE), nos) is False
        assert microfone_filtrado.entrada_ligada(cru, (), nos) is None


pytest.importorskip("gi")


PROMOTOR = "51-hefesto-dualsense-no-default-source.conf"


DISABLE_SRC = "52-hefesto-dualsense-disable-source.conf"


CARDS_COM_DUALSENSE = """\
 0 [HDMI           ]: HDA-Intel - HDA ATI HDMI
                      HDA ATI HDMI at 0xfe960000 irq 66
 2 [Controller     ]: USB-Audio - DualSense Wireless Controller
                      Sony Interactive Entertainment DualSense Wireless Controller at usb-0000:0d
"""


CARDS_SEM_DUALSENSE = """\
 0 [HDMI           ]: HDA-Intel - HDA ATI HDMI
                      HDA ATI HDMI at 0xfe960000 irq 66
"""


class _RotuloFalso:
    def __init__(self) -> None:
        self.markup = ""
        self.tooltip = ""

    def set_markup(self, m: str) -> None:
        self.markup = m

    def set_tooltip_text(self, t: str) -> None:
        self.tooltip = t


def _tela(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cards: str
) -> tuple[Mixin, _RotuloFalso]:
    dropins = tmp_path / "wireplumber.conf.d"
    dropins.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(Mixin, "_wp_dropin_dir", staticmethod(lambda: dropins))
    arquivo = tmp_path / "cards"
    arquivo.write_text(cards, encoding="utf-8")
    monkeypatch.setattr(Mixin, "_PLACAS_ALSA", str(arquivo))
    obj = Mixin()
    rotulo = _RotuloFalso()
    monkeypatch.setattr(obj, "_get", lambda _id: rotulo, raising=False)
    return obj, rotulo


@pytest.mark.parametrize(
    ("cards", "esperado"),
    [
        (CARDS_SEM_DUALSENSE, Mixin.MIC_SUPRIMIDO),
        (CARDS_COM_DUALSENSE, Mixin.MIC_SUPRIMIDO),
    ],
)
def test_o_alvo_nao_apaga_o_que_a_nossa_configuracao_ja_sabia(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cards: str, esperado: str
) -> None:
    obj, _rotulo = _tela(tmp_path, monkeypatch, cards)
    obj._wp_dropin_dir().joinpath(PROMOTOR).write_text("x", encoding="utf-8")
    obj._wp_dropin_dir().joinpath(DISABLE_SRC).write_text("x", encoding="utf-8")
    assert obj._mic_state() == esperado


def test_o_escopo_nomeia_as_outras_duas_superficies_do_mesmo_nome() -> None:
    escopo = Mixin.ESCOPO_DO_MICROFONE_DESTA_ABA
    assert "perfil" in escopo
    assert "Bluetooth" in escopo


def test_a_regua_do_alvo_le_o_arquivo_e_nao_um_veredito_cravado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Mixin, "_PLACAS_ALSA", str(tmp_path / "nao-existe"))
    assert Mixin._placas_de_microfone() == 0

    arquivo = tmp_path / "cards"
    arquivo.write_text(CARDS_COM_DUALSENSE, encoding="utf-8")
    monkeypatch.setattr(Mixin, "_PLACAS_ALSA", str(arquivo))
    assert Mixin._placas_de_microfone() == 1

    arquivo.write_text(CARDS_SEM_DUALSENSE, encoding="utf-8")
    assert Mixin._placas_de_microfone() == 0


P1_M18 = "aabbcc0000b1"


HEADSET = "alsa_input.usb-Fabricante_Headset_USB-00.mono-fallback"


P2_M18 = "aabbcc0000b2"


class _ControleNaMesa(FakeController):
    def __init__(self, *uniqs: str) -> None:
        super().__init__(transport="usb")
        self.uniqs = list(uniqs)

    def alvos_conectados(self) -> dict[str, str | None]:
        if not self.is_connected():
            return {}
        return {f"hidraw{i}": u for i, u in enumerate(self.uniqs)}

    def describe_controllers(self) -> list[dict[str, Any]]:
        return [{"uniq": u, "connected": self.is_connected()} for u in self.uniqs]

    def set_mic_led(self, aceso: bool, *, uniq: str | None = None) -> None:  # type: ignore[override]
        del uniq
        self.mic_led_history.append(bool(aceso))


class _EleitorDublado:
    def __init__(self) -> None:
        self.chamadas: list[str] = []
        self.eleito: str | None = None
        self.fonte_do_eleito: str | None = None

    def eleger_o_controle(self, uniq: str, conectados: list[str]) -> Any:
        del conectados
        self.chamadas.append(uniq)
        self.eleito = uniq
        self.fonte_do_eleito = f"hefesto_mic_{uniq[-6:]}"
        return elm.ResultadoDaEleicao(ok=True, alvo=uniq, ativo=self.fonte_do_eleito)


def _config(**extra: Any) -> DaemonConfig:
    return DaemonConfig(  # type: ignore[arg-type]
        poll_hz=200,
        ipc_enabled=False,
        udp_enabled=False,
        autoswitch_enabled=False,
        mouse_emulation_enabled=False,
        keyboard_emulation_enabled=False,
        ps_button_action="none",
        mic_button_toggles_system=False,
        **extra,
    )


class _MesaM18:
    def __init__(self) -> None:
        self.registro = RegistroDePedidosDeCanal()
        self.subsystem = BtMicSubsystem(registro=self.registro)
        self.outro_microfone: str | None = None
        self.eleitor = _EleitorDublado()
        self.pedidos: list[str | None] = []


@pytest.fixture
def mesa_m18(monkeypatch: pytest.MonkeyPatch) -> Iterator[_MesaM18]:
    m = _MesaM18()

    async def _sem_o_supervisor_de_verdade(self: Daemon) -> None:
        m.subsystem._config = self.config

    monkeypatch.setattr(Daemon, "_start_bt_mic", _sem_o_supervisor_de_verdade)
    agendar = hotkey.agendar_o_nascimento_do_microfone

    def _anotar_o_pedido(daemon: Any, *, uniq: str | None) -> Any:
        m.pedidos.append(uniq)
        return agendar(daemon, uniq=uniq)

    monkeypatch.setattr(hotkey, "agendar_o_nascimento_do_microfone", _anotar_o_pedido)
    monkeypatch.setattr(elm, "outra_captura_elegivel", lambda *_a: m.outro_microfone)
    monkeypatch.setattr("hefesto_dualsense4unix.utils.session.load_paused_state", lambda: False)
    anterior_pedidor = elm.registrar_pedidor_de_canal(m.subsystem.pedir_canal)
    anteriores_palavra = elm.registrar_dizedor_do_no_ar(
        m.subsystem.no_ar, m.subsystem.esquecer_a_palavra, m.subsystem.palavra_no_ar
    )
    try:
        yield m
    finally:
        elm.registrar_pedidor_de_canal(anterior_pedidor)
        elm.registrar_dizedor_do_no_ar(*anteriores_palavra)


async def _subir_e_esperar_a_partida(
    mesa_m18: _MesaM18, config: DaemonConfig, uniqs: tuple[str, ...] = (P1_M18,)
) -> Daemon:
    controle = _ControleNaMesa(*uniqs)
    store = StateStore()
    daemon = Daemon(controller=controle, bus=EventBus(), store=store, config=config)
    daemon._eleitor_de_microfone = mesa_m18.eleitor  # type: ignore[attr-defined]
    tarefa = asyncio.create_task(daemon.run())
    try:
        for _ in range(1000):
            if set(uniqs) <= set(mesa_m18.pedidos) or tarefa.done():
                break
            await asyncio.sleep(0.01)
        faltam = [u for u in uniqs if u not in mesa_m18.pedidos]
        assert not faltam
        for _ in range(50):
            em_voo = [t for t in hotkey._NASCIMENTOS_EM_VOO if not t.done()]
            if not em_voo:
                break
            await asyncio.gather(*em_voo, return_exceptions=True)
    finally:
        daemon.stop()
        await asyncio.wait_for(tarefa, timeout=10)
    return daemon


@pytest.mark.asyncio
async def test_o_controle_plugado_na_partida_nasce_no_ar(mesa_m18: _MesaM18) -> None:
    daemon = await _subir_e_esperar_a_partida(mesa_m18, _config())

    assert hotkey._no_ar_da_sessao(daemon).esta(P1_M18)
    assert mesa_m18.registro.no_ar().get(P1_M18) is True
    assert P1_M18 in mesa_m18.registro.abertos()
    assert mesa_m18.eleitor.chamadas == []
    assert mesa_m18.eleitor.eleito is None


@pytest.mark.asyncio
async def test_a_partida_nao_toma_o_microfone_de_quem_tem_headset(
    mesa_m18: _MesaM18,
) -> None:
    mesa_m18.outro_microfone = HEADSET

    daemon = await _subir_e_esperar_a_partida(mesa_m18, _config())

    assert mesa_m18.eleitor.chamadas == []
    assert mesa_m18.eleitor.eleito is None
    assert hotkey._no_ar_da_sessao(daemon).esta(P1_M18)


@pytest.mark.asyncio
async def test_a_recusa_do_usuario_vale_na_partida(mesa_m18: _MesaM18) -> None:
    daemon = await _subir_e_esperar_a_partida(
        mesa_m18, _config(bt_mic_recusados=lambda: frozenset({P1_M18}))
    )

    assert not hotkey._no_ar_da_sessao(daemon).esta(P1_M18)
    assert mesa_m18.registro.no_ar() == {P1_M18: False}
    assert mesa_m18.registro.abertos() == frozenset()
    assert mesa_m18.eleitor.chamadas == []


@pytest.mark.asyncio
async def test_a_partida_nao_passa_por_cima_do_controle_que_o_usuario_escolheu(
    mesa_m18: _MesaM18, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pathlib import Path

    estado = Path.home() / ".local" / "state" / "wireplumber"
    estado.mkdir(parents=True, exist_ok=True)
    (estado / "default-nodes").write_text(
        f"[default-nodes]\ndefault.configured.audio.source=hefesto_mic_{P2_M18[-6:]}\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(Daemon, "aplicar_gamepad_para_multiplos_controles", lambda self: None)
    daemon = await _subir_e_esperar_a_partida(mesa_m18, _config(), (P1_M18, P2_M18))

    assert mesa_m18.eleitor.chamadas == []
    assert mesa_m18.eleitor.eleito == P2_M18
    no_ar = hotkey._no_ar_da_sessao(daemon)
    assert no_ar.esta(P1_M18) and no_ar.esta(P2_M18)


MESA_DE_QUATRO = ("aabbcc0000b1", "aabbcc0000b2", "aabbcc0000b3", "aabbcc0000b4")


@pytest.mark.asyncio
@pytest.mark.parametrize("quantos", [1, 2, 4], ids=["um", "dois", "quatro"])
async def test_a_partida_com_o_connect_lento_nasce_cada_controle_no_ar(
    mesa_m18: _MesaM18, monkeypatch: pytest.MonkeyPatch, quantos: int
) -> None:
    from hefesto_dualsense4unix.daemon import connection

    original = connection.reapply_mic_after_connect

    async def _lento(daemon: Any, *args: Any, **kwargs: Any) -> Any:
        await asyncio.sleep(0.2)
        return await original(daemon, *args, **kwargs)

    monkeypatch.setattr(connection, "reapply_mic_after_connect", _lento)
    nascer = hotkey.nascer_no_ar

    async def _nascer_devagar(daemon: Any, uniq: str) -> bool:
        await asyncio.sleep(0.3)
        return bool(await nascer(daemon, uniq))

    monkeypatch.setattr(hotkey, "nascer_no_ar", _nascer_devagar)
    monkeypatch.setattr(Daemon, "aplicar_gamepad_para_multiplos_controles", lambda self: None)
    uniqs = MESA_DE_QUATRO[:quantos]
    daemon = await _subir_e_esperar_a_partida(mesa_m18, _config(), uniqs)

    no_ar = hotkey._no_ar_da_sessao(daemon)
    fora = [u for u in uniqs if not no_ar.esta(u)]
    assert not fora
    assert mesa_m18.eleitor.chamadas == []


@pytest.mark.asyncio
async def test_a_partida_nao_adota_o_microfone_do_computador_como_do_controle(
    mesa_m18: _MesaM18,
) -> None:
    from pathlib import Path

    estado = Path.home() / ".local" / "state" / "wireplumber"
    estado.mkdir(parents=True, exist_ok=True)
    (estado / "default-nodes").write_text(
        f"[default-nodes]\ndefault.configured.audio.source={HEADSET}\n", encoding="utf-8"
    )

    daemon = await _subir_e_esperar_a_partida(mesa_m18, _config())

    assert mesa_m18.eleitor.chamadas == []
    assert mesa_m18.eleitor.eleito is None
    assert hotkey._no_ar_da_sessao(daemon).esta(P1_M18)


P1_M19 = "aabbcc000011"


P2_M19 = "aabbcc000022"


P3_M19 = "aabbcc000033"


P4_M19 = "aabbcc000044"


OS_QUATRO = (P1_M19, P2_M19, P3_M19, P4_M19)


_FLAG1_LUZ = 0x01


_FLAG1_MUDO = 0x02


_FLAG1_BARRA = 0x04


_BIT_MUDO = 0x10


_BYTE_LUZ = 8


_BYTE_MUDO = 9


_UHID_START = 2


_UHID_CLOSE = 5


def _com_dois_pontos(uniq: str) -> str:
    return ":".join(uniq[i : i + 2] for i in range(0, 12, 2))


class _RelogioM19:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t

    def andar(self, segundos: float) -> None:
        self.t += segundos


def _saida(
    *, luz: int | None = None, mudo: bool | None = None, flag1: int = 0,
    barra: tuple[int, int, int] | None = None,
) -> bytes:
    corpo = bytearray(47)
    corpo[1] = flag1
    if luz is not None:
        corpo[1] |= _FLAG1_LUZ
        corpo[_BYTE_LUZ] = luz
    if mudo is not None:
        corpo[1] |= _FLAG1_MUDO
        corpo[_BYTE_MUDO] = _BIT_MUDO if mudo else 0
    if barra is not None:
        corpo[1] |= _FLAG1_BARRA
        corpo[44:47] = bytes(barra)
    return _evento_de_output(bytes(corpo))


def _eco_do_driver(mudo: bool) -> bytes:
    return _saida(luz=int(mudo), mudo=mudo)


def _pad(
    jogador: int,
    ralos: dict[str, Any],
    relogio: _RelogioM19,
    *,
    fim_de_sessao: Callable[[], None] | None = None,
) -> UhidDualSense:
    pad = UhidDualSense(player=jogador, blueprint=_blueprint())
    pad.time_fn = relogio
    pad.mic_led_sink = ralos["mic_led_sink"]
    pad.mic_mute_sink = ralos["mic_mute_sink"]
    pad.session_end_sink = fim_de_sessao
    assert pad.start()
    pad._game_open = True
    pad._bound_at = relogio() - 10.0
    return pad


def _mandar(pad: UhidDualSense, relogio: _RelogioM19, evento: bytes, passo: float = 0.02) -> None:
    relogio.andar(passo)
    pad._handle_output(evento)
    pad.pump_ff()


def _handle() -> Any:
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
    h._mic_mute_desejado = None
    h._mic_led_desejado = None
    h._raw_trigger_left = None
    h._raw_trigger_right = None
    return h


class _AparelhoM19:
    def __init__(self, uniqs: tuple[str, ...], transportes: tuple[str, ...] = ()) -> None:
        self.uniqs = list(uniqs)
        self.transporte = dict(zip(uniqs, transportes or ("usb",) * len(uniqs), strict=True))
        self.handles = {u: _handle() for u in uniqs}
        self.firmware = dict.fromkeys(uniqs, False)
        self.luzes: list[tuple[str, int | None]] = []
        self.mudos: list[tuple[str, bool | None]] = []
        self.commons_do_mudo: list[tuple[str, bytes]] = []
        self.primary_uniq = uniqs[0]

    def _u(self, uniq: str | None) -> str | None:
        chave = norm_mac(str(uniq or ""))
        return chave if chave in self.handles else None

    def set_microphone_led(self, valor: Any, *, uniq: str | None = None) -> bool:
        u = self._u(uniq)
        if u is None:
            return False
        self.luzes.append((u, valor))
        self.handles[u].set_microphone_led(valor)
        return True

    def set_microphone_mute(self, mudo: bool | None, *, uniq: str | None = None) -> bool:
        u = self._u(uniq)
        if u is None:
            return False
        self.mudos.append((u, mudo))
        self.handles[u].set_microphone_mute(mudo)
        if mudo is not None:
            self.firmware[u] = bool(mudo)
            self.commons_do_mudo.append((u, self.common(u)))
        return True

    def microphone_mute_for(self, uniq: str | None = None) -> bool | None:
        u = self._u(uniq)
        return None if u is None else self.handles[u]._mic_mute_desejado

    def audio_status_for(self, uniq: str | None = None) -> dict[str, bool] | None:
        u = self._u(uniq)
        if u is None:
            return None
        return {"fone_plugado": False, "mic_externo": False, "mic_mudo": self.firmware[u]}

    def describe_controllers(self) -> list[dict[str, Any]]:
        return [
            {"index": i, "connected": True, "transport": self.transporte[u],
             "is_primary": i == 0, "uniq": u, "battery_pct": 90}
            for i, u in enumerate(self.uniqs)
        ]

    def report(self, uniq: str) -> bytearray:
        common = self.handles[uniq]._build_common(rumble_asserted=False)
        if self.transporte[uniq] == "bt":
            return rep.build_bt_report(common)
        return rep.build_usb_report(common)

    def common(self, uniq: str) -> bytes:
        report = self.report(uniq)
        inicio = 3 if report[0] == rep.BT_REPORT_ID else 1
        return bytes(report[inicio : inicio + rep.COMMON_LEN])

    def luzes_de(self, uniq: str) -> list[int | None]:
        return [v for u, v in self.luzes if u == uniq]

    def mudos_de(self, uniq: str) -> list[bool | None]:
        return [m for u, m in self.mudos if u == uniq]


class _EleitorQueAnota:
    def __init__(self) -> None:
        self.__dict__["toques"] = []

    def __getattr__(self, nome: str) -> Any:
        self.toques.append(nome)
        return MagicMock()


class _DaemonDoJogo:
    def __init__(self, aparelho: _AparelhoM19, *, autoridade: str = "unknown") -> None:
        self.bus = EventBus()
        self.controller = aparelho
        self.display_authority = autoridade
        self.config = SimpleNamespace(mic_button_toggles_system=True)
        self._eleitor_de_microfone = _EleitorQueAnota()
        self._tasks: list[asyncio.Task[Any]] = []
        self._parando = False

    def _is_stopping(self) -> bool:
        return self._parando

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        await asyncio.sleep(0)
        return fn(*args)


class _Palavra:
    def __init__(self) -> None:
        self.de_pe: dict[str, bool] = {}
        self.ditos: list[tuple[str, bool]] = []
        self.esquecidos: list[str] = []

    def dizer(self, uniq: str, ligado: bool) -> bool:
        chave = norm_mac(uniq) or uniq
        self.ditos.append((chave, bool(ligado)))
        self.de_pe[chave] = bool(ligado)
        return True

    def esquecer(self, uniq: str) -> bool:
        chave = norm_mac(uniq) or uniq
        self.esquecidos.append(chave)
        self.de_pe.pop(chave, None)
        return True

    def ler(self, uniq: str) -> bool | None:
        return self.de_pe.get(norm_mac(uniq) or uniq)


@pytest.fixture
def palavra() -> Iterator[_Palavra]:
    p = _Palavra()
    anteriores = elm.registrar_dizedor_do_no_ar(p.dizer, p.esquecer, p.ler)
    try:
        yield p
    finally:
        elm.registrar_dizedor_do_no_ar(*anteriores)


@pytest.fixture
def _o_ensaio(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for nome in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_DATA_HOME"):
        monkeypatch.setenv(nome, str(tmp_path / nome.lower()))
    monkeypatch.setattr(luz, "REDE_S", 0.001)
    monkeypatch.setattr(luz, "SEM_RETRATO_S", 0.001)
    monkeypatch.setattr(luz, "SEGURA_A_BORDA_S", 0.2)
    monkeypatch.setattr(luz, "_fontes_para", lambda _uniqs, _mesa: {})
    monkeypatch.setattr(luz, "_fontes_cruas_para", lambda _uniqs, _mesa: {})
    peca_a = types.ModuleType(luz.MODULO_DE_QUEM_OUVE)
    peca_a.quem_ouve_agora = lambda uniqs: {u: [] for u in uniqs}  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, luz.MODULO_DE_QUEM_OUVE, peca_a)
    monkeypatch.setitem(sys.modules, luz.MODULO_DO_NIVEL, types.ModuleType(luz.MODULO_DO_NIVEL))
    registros = (
        luz._LUZ_DO_JOGO, luz._LUZ_DE_FORA, luz._A_PESSOA_MANDOU_EM, luz._DECIDIDO, luz._OUVINTES,
        hotkey._MUDO_DO_JOGO, gp._RETIDO_JA_DITO,
    )
    for r in registros:
        r.clear()
    yield
    for r in registros:
        r.clear()


async def _ate(cond: Callable[[], bool], segundos: float = 3.0) -> None:
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        if cond():
            return
        await asyncio.sleep(0.002)
    assert cond()


@contextlib.asynccontextmanager
async def _lacos(daemon: Any, *extras: Any) -> AsyncIterator[None]:
    tarefas = [
        asyncio.create_task(luz.luz_do_mic_loop(daemon)),
        asyncio.create_task(hotkey.mic_do_jogo_loop(daemon)),
        *[asyncio.create_task(laco(daemon)) for laco in extras],
    ]
    await _ate(lambda: daemon.bus.subscriber_count(str(EventTopic.MIC_DO_JOGO)) >= 2)
    try:
        yield
    finally:
        daemon._parando = True
        todas = [*tarefas, *daemon._tasks]
        for t in todas:
            t.cancel()
        await asyncio.gather(*todas, return_exceptions=True)
        daemon._tasks.clear()
        daemon._parando = False


def _eventos(fila: asyncio.Queue[Any]) -> list[dict[str, Any]]:
    saida: list[dict[str, Any]] = []
    while True:
        try:
            saida.append(fila.get_nowait())
        except asyncio.QueueEmpty:
            return saida


@pytest.mark.usefixtures("_o_ensaio")
class TestALuzDoJogoVaiAoPlastico:
    @pytest.mark.parametrize("transporte", ["usb", "bt"])
    async def test_a_luz_do_p2_chega_ao_p2_literal(
        self, uhid: _UhidPorFd, palavra: _Palavra, transporte: str
    ) -> None:
        aparelho = _AparelhoM19((P1_M19, P2_M19), transportes=("usb", transporte))
        daemon = _DaemonDoJogo(aparelho)
        relogio = _RelogioM19()
        pad = _pad(2, CoopManager(daemon)._make_player_replica_sinks(_com_dois_pontos(P2_M19)),
                   relogio)
        try:
            async with _lacos(daemon):
                await _ate(lambda: aparelho.luzes_de(P2_M19) == [luz.ACESA])
                for valor in (1, 2, 0):
                    _mandar(pad, relogio, _saida(luz=valor))
                    await _ate(lambda v=valor: luz.luz_do_mic_do_jogo(P2_M19) == v)  # type: ignore[misc]
                    await _ate(lambda v=valor: aparelho.luzes_de(P2_M19)[-1] == v)  # type: ignore[misc]
                    common = aparelho.common(P2_M19)
                    assert common[1] & _FLAG1_LUZ
                    assert common[_BYTE_LUZ] == valor
                    assert luz.estado_da_luz_do_mic(P2_M19) == luz.ACESA
                assert aparelho.luzes_de(P1_M19) == [luz.ACESA]
                assert luz.luz_do_mic_do_jogo(P1_M19) is None
        finally:
            pad.stop()
        assert pad.mic_led_do_jogo == 0


@pytest.fixture
def espioes(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[Any]]:
    anotados: dict[str, list[Any]] = {"disco": [], "recado": []}
    monkeypatch.setattr(
        maquina, "gravar_o_mudo_do_microfone",
        lambda *a, **k: anotados["disco"].append(a) or True,
    )
    monkeypatch.setattr(recado_do_microfone, "anotar", lambda *a, **k: anotados["recado"].append(k))
    return anotados


@pytest.mark.usefixtures("_o_ensaio")
class TestOMudoDoJogo:
    @pytest.mark.parametrize("transporte", ["usb", "bt"])
    async def test_cala_e_abre_o_microfone_do_p3(
        self, uhid: _UhidPorFd, palavra: _Palavra, espioes: dict[str, list[Any]],
        transporte: str,
    ) -> None:
        aparelho = _AparelhoM19((P1_M19, P3_M19), transportes=("usb", transporte))
        daemon = _DaemonDoJogo(aparelho)
        relogio = _RelogioM19()
        pad = _pad(3, CoopManager(daemon)._make_player_replica_sinks(_com_dois_pontos(P3_M19)),
                   relogio)
        try:
            async with _lacos(daemon):
                _mandar(pad, relogio, _saida(mudo=True))
                await _ate(lambda: aparelho.mudos_de(P3_M19) == [True, None])
                assert aparelho.firmware[P3_M19] is True
                (quem, common), = aparelho.commons_do_mudo
                assert quem == P3_M19
                assert common[1] & _FLAG1_MUDO and common[_BYTE_MUDO] & _BIT_MUDO
                assert palavra.ditos == [(P3_M19, False)]

                _mandar(pad, relogio, _saida(mudo=False))
                await _ate(lambda: aparelho.mudos_de(P3_M19) == [True, None, False, None])
                assert aparelho.firmware[P3_M19] is False
                assert palavra.esquecidos == [P3_M19]
                assert (P3_M19, True) not in palavra.ditos
        finally:
            pad.stop()
        assert aparelho.mudos_de(P1_M19) == []
        assert daemon._eleitor_de_microfone.toques == []
        assert espioes["disco"] == []
        assert espioes["recado"] == []

    async def test_abrir_nao_mexe_na_palavra_do_usuario_no_ar(
        self, uhid: _UhidPorFd, palavra: _Palavra, espioes: dict[str, list[Any]]
    ) -> None:
        aparelho = _AparelhoM19((P3_M19,))
        aparelho.firmware[P3_M19] = True
        palavra.de_pe[P3_M19] = True
        daemon = _DaemonDoJogo(aparelho)
        relogio = _RelogioM19()
        pad = _pad(3, CoopManager(daemon)._make_player_replica_sinks(P3_M19), relogio)
        try:
            async with _lacos(daemon):
                _mandar(pad, relogio, _saida(mudo=False))
                await _ate(lambda: aparelho.mudos_de(P3_M19) == [False, None])
        finally:
            pad.stop()
        assert palavra.ditos == [] and palavra.esquecidos == []
        assert palavra.de_pe == {P3_M19: True}


class _Ralos:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, Any]] = []

    def ligar(self, pad: UhidDualSense) -> None:
        pad.mic_led_sink = lambda v: self.chamadas.append(("luz", v)) or True
        pad.mic_mute_sink = lambda m: self.chamadas.append(("mudo", m)) or True
        pad.lightbar_sink = lambda r, g, b: self.chamadas.append(("barra", (r, g, b)))

    def do_microfone(self) -> list[tuple[str, Any]]:
        return [c for c in self.chamadas if c[0] in ("luz", "mudo")]


@pytest.fixture
def pad_e_ralos(uhid: _UhidPorFd) -> Iterator[tuple[UhidDualSense, _Ralos, _RelogioM19]]:
    relogio = _RelogioM19()
    ralos = _Ralos()
    pad = UhidDualSense(player=1, blueprint=_blueprint())
    pad.time_fn = relogio
    ralos.ligar(pad)
    assert pad.start()
    pad._game_open = True
    pad._bound_at = relogio() - 10.0
    try:
        yield pad, ralos, relogio
    finally:
        pad.stop()


@pytest.mark.usefixtures("_o_ensaio")
class TestOEcoDoDriver:
    def test_o_eco_depois_da_borda_nao_conta(
        self, pad_e_ralos: tuple[UhidDualSense, _Ralos, _RelogioM19]
    ) -> None:
        pad, ralos, relogio = pad_e_ralos
        pad.forward_mic_button(True)
        antes = pad.output_count
        _mandar(pad, relogio, _eco_do_driver(True), passo=0.005)
        assert ralos.chamadas == []
        assert pad.mic_eco_do_driver == 1
        assert pad.output_count == antes

    def test_o_mesmo_report_sem_borda_e_o_jogo(
        self, pad_e_ralos: tuple[UhidDualSense, _Ralos, _RelogioM19]
    ) -> None:
        pad, ralos, relogio = pad_e_ralos
        _mandar(pad, relogio, _eco_do_driver(True))
        assert ralos.do_microfone() == [("luz", 1), ("mudo", True)]
        assert pad.mic_eco_do_driver == 0

    def test_a_janela_vencida_e_o_jogo(
        self, pad_e_ralos: tuple[UhidDualSense, _Ralos, _RelogioM19]
    ) -> None:
        pad, ralos, relogio = pad_e_ralos
        pad.forward_mic_button(True)
        _mandar(pad, relogio, _eco_do_driver(True), passo=uhid_gamepad.ECO_DO_DRIVER_S + 0.1)
        assert ralos.do_microfone() == [("luz", 1), ("mudo", True)]
        assert pad.mic_eco_do_driver == 0

    def test_a_resposta_do_jogo_depois_do_eco_chega(
        self, pad_e_ralos: tuple[UhidDualSense, _Ralos, _RelogioM19]
    ) -> None:
        pad, ralos, relogio = pad_e_ralos
        pad.forward_mic_button(True)
        _mandar(pad, relogio, _eco_do_driver(True), passo=0.005)
        _mandar(pad, relogio, _eco_do_driver(True), passo=0.02)
        assert pad.mic_eco_do_driver == 1
        assert ralos.do_microfone() == [("luz", 1), ("mudo", True)]

    def test_o_eco_com_a_barra_entrega_so_a_barra(
        self, pad_e_ralos: tuple[UhidDualSense, _Ralos, _RelogioM19]
    ) -> None:
        pad, ralos, relogio = pad_e_ralos
        pad.forward_mic_button(True)
        relogio.andar(0.005)
        corpo = _saida(luz=1, mudo=True, barra=(1, 2, 3))
        pad._handle_output(corpo)
        assert ralos.chamadas == [("barra", (1, 2, 3))]
        assert pad.mic_eco_do_driver == 1

    def test_o_dedo_reentregue_depois_do_start_abre_janela(
        self, pad_e_ralos: tuple[UhidDualSense, _Ralos, _RelogioM19]
    ) -> None:
        pad, ralos, relogio = pad_e_ralos
        pad.forward_mic_button(True)
        _mandar(pad, relogio, _eco_do_driver(True), passo=0.005)
        pad._handle_event(struct.pack("<I", _UHID_START))
        pad._bound_at = relogio() - 10.0
        pad.forward_buttons(frozenset({"cross"}))
        _mandar(pad, relogio, _eco_do_driver(True), passo=0.005)
        assert pad.mic_eco_do_driver == 2
        assert ralos.do_microfone() == []

    def test_o_eco_que_chega_antes_de_o_write_voltar_e_eco(
        self, pad_e_ralos: tuple[UhidDualSense, _Ralos, _RelogioM19], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        pad, ralos, relogio = pad_e_ralos
        real = pad.send_report
        fios: list[threading.Thread] = []

        def _send_com_o_eco_no_meio(report: bytes) -> bool:
            ok = real(report)
            fio = threading.Thread(
                target=pad._handle_output, args=(_eco_do_driver(True),), daemon=True
            )
            fios.append(fio)
            fio.start()
            fio.join(timeout=0.3)
            return ok

        monkeypatch.setattr(pad, "send_report", _send_com_o_eco_no_meio)
        relogio.andar(0.005)
        pad.forward_mic_button(True)
        monkeypatch.setattr(pad, "send_report", real)
        for fio in fios:
            fio.join(timeout=5.0)
            assert not fio.is_alive()
        pad.pump_ff()
        assert ralos.do_microfone() == []
        assert pad.mic_eco_do_driver == 1

    def test_o_report_que_nao_saiu_nao_abre_janela(
        self, pad_e_ralos: tuple[UhidDualSense, _Ralos, _RelogioM19], monkeypatch: pytest.MonkeyPatch
    ) -> None:
        pad, ralos, relogio = pad_e_ralos
        monkeypatch.setattr(pad, "send_report", lambda _r: False)
        pad.forward_mic_button(True)
        _mandar(pad, relogio, _eco_do_driver(True), passo=0.005)
        assert pad.mic_eco_do_driver == 0
        assert ralos.do_microfone() == [("luz", 1), ("mudo", True)]


class _KernelComLuz(_Kernel):
    def __init__(self, uniqs: tuple[str, ...], **kw: Any) -> None:
        super().__init__(uniqs, **kw)
        self._em: dict[str, float] = {}
        self._seq_visto = dict(self._seq)
        self.segurar = False
        self.luzes: list[tuple[str, Any]] = []

    @property
    def primary_uniq(self) -> str:
        return self.uniqs[0]

    def apertar(self, uniq: str) -> float:
        super().apertar(uniq)
        self._em[uniq] = time.monotonic()
        if not self.segurar:
            self._seq_visto[uniq] = self._seq[uniq]
        return self._em[uniq]

    def soltar_a_borda(self, uniq: str) -> None:
        self._seq_visto[uniq] = self._seq[uniq]
        self.tocar_o_sino_do_mic()

    def bordas_do_mic(self) -> dict[str, tuple[int, bool, float | None]]:
        return {
            u: (self._seq_visto[u], self._pedido.get(u, self._firmware_mudo[u]), self._em.get(u))
            for u in self.uniqs
        }

    def set_microphone_led(self, valor: Any, *, uniq: str | None = None) -> bool:
        self.luzes.append((norm_mac(str(uniq or "")) or str(uniq), valor))
        return True

    def luzes_de(self, uniq: str) -> list[Any]:
        return [v for u, v in self.luzes if u == uniq]


def _daemon_da_casa(casa: Any, kernel: _KernelComLuz) -> Any:
    store = StateStore()
    store.set_active_profile(FREESTYLE)
    daemon = _DaemonM19(kernel, store, _Eleitor())
    casa.subsystem._config = daemon.config
    return daemon


def _atos(registros: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in registros if r.get("event") == "mic_ato"]


@pytest.mark.usefixtures("_o_ensaio")
class TestOBotaoFisicoSempreVale:
    async def _cena(self, casa: Any, kernel: _KernelComLuz) -> tuple[Any, UhidDualSense, _RelogioM19]:
        daemon = _daemon_da_casa(casa, kernel)
        relogio = _RelogioM19()
        pad = _pad(1, gp.make_primary_replica_sinks(daemon), relogio)
        return daemon, pad, relogio

    @staticmethod
    def _o_aperto_no_pad(pad: UhidDualSense, relogio: _RelogioM19, mudo_do_driver: bool) -> None:
        pad.forward_mic_button(True)
        _mandar(pad, relogio, _eco_do_driver(mudo_do_driver), passo=0.004)
        pad.forward_mic_button(False)

    async def test_o_jogo_que_reafirma_nao_desfaz_o_aperto(
        self, casa: Any, uhid: _UhidPorFd
    ) -> None:
        casa.perfil(FREESTYLE)
        kernel = _KernelComLuz((P1_M19,), transportes=("bt",))
        daemon, pad, relogio = await self._cena(casa, kernel)
        assert await hotkey.nascer_no_ar(daemon, P1_M19) is True
        espiao = daemon.bus.subscribe(str(EventTopic.MIC_DO_JOGO))
        quadro = _saida(luz=0, mudo=False)

        async def _quadros(n: int) -> None:
            for _ in range(n):
                _mandar(pad, relogio, quadro, passo=1 / 60)
                await asyncio.sleep(0)

        try:
            async with _lacos(daemon, hotkey.mic_button_loop, mic_da_mesa.mic_da_mesa_loop):
                await _drenar(ESPERA_DAS_GUARDAS_S)
                await _quadros(30)
                await _ate(lambda: luz.luz_do_mic_do_jogo(P1_M19) == 0)
                with structlog.testing.capture_logs() as registros:
                    kernel.apertar(P1_M19)
                    self._o_aperto_no_pad(pad, relogio, mudo_do_driver=True)
                    await _quadros(300)
                    await _ate(lambda: len(_atos(registros)) == 1)
                    await _drenar(0.4)
                assert _atos(registros)[0]["ligado"] is False
                assert kernel.mudo_no_firmware(P1_M19) is True
                assert luz.luz_do_mic_do_jogo(P1_M19) is None
                assert luz.estado_da_luz_do_mic(P1_M19) == luz.APAGADA
                assert kernel.luzes_de(P1_M19)[-1] == luz.APAGADA
                assert ([sorted(e) for e in _eventos(espiao)] == [
                    ["em", "luz", "uniq"], ["em", "mudo", "uniq"]
                ])
                _mandar(pad, relogio, _saida(luz=1, mudo=False))
                await _ate(lambda: kernel.luzes_de(P1_M19)[-1:] == [1])
                assert luz.luz_do_mic_do_jogo(P1_M19) == 1
                assert kernel.mudo_no_firmware(P1_M19) is True
        finally:
            pad.stop()

    async def test_o_aperto_devolve_a_luz_ao_usuario_mesmo_sem_o_ato(
        self, casa: Any, uhid: _UhidPorFd
    ) -> None:
        casa.perfil(FREESTYLE)
        kernel = _KernelComLuz((P1_M19,))
        daemon, pad, relogio = await self._cena(casa, kernel)
        daemon.config.mic_button_toggles_system = False
        try:
            async with _lacos(daemon, hotkey.mic_button_loop, mic_da_mesa.mic_da_mesa_loop):
                await _drenar(ESPERA_DAS_GUARDAS_S)
                _mandar(pad, relogio, _saida(luz=2))
                await _ate(lambda: kernel.luzes_de(P1_M19)[-1:] == [2])
                kernel.apertar(P1_M19)
                await _ate(lambda: luz.luz_do_mic_do_jogo(P1_M19) is None)
                await _ate(lambda: kernel.luzes_de(P1_M19)[-1] != 2)
        finally:
            pad.stop()

    async def _cena_calada(self, casa: Any) -> tuple[Any, UhidDualSense, _RelogioM19, _KernelComLuz]:
        casa.perfil(FREESTYLE)
        casa.calar_no_dono(P1_M19)
        kernel = _KernelComLuz((P1_M19,), transportes=("usb",))
        daemon, pad, relogio = await self._cena(casa, kernel)
        assert await _reconectar(daemon, P1_M19) is False
        assert kernel.mudo_no_firmware(P1_M19) is True
        return daemon, pad, relogio, kernel

    async def test_o_jogo_que_responde_antes_do_ato_decide_o_aperto(
        self, casa: Any, uhid: _UhidPorFd
    ) -> None:
        daemon, pad, relogio, kernel = await self._cena_calada(casa)
        try:
            async with _lacos(daemon, hotkey.mic_button_loop, mic_da_mesa.mic_da_mesa_loop):
                await _drenar(ESPERA_DAS_GUARDAS_S)
                with structlog.testing.capture_logs() as registros:
                    kernel.segurar = True
                    kernel.apertar(P1_M19)
                    self._o_aperto_no_pad(pad, relogio, mudo_do_driver=True)
                    _mandar(pad, relogio, _saida(luz=1, mudo=True))
                    await _ate(lambda: P1_M19 in hotkey._MUDO_DO_JOGO)
                    kernel.soltar_a_borda(P1_M19)
                    await _ate(lambda: len(_atos(registros)) == 1)
                    await _drenar(0.5)
                assert _atos(registros)[0]["ligado"] is False
                assert any(r.get("event") == "mic_ato_segue_o_jogo" for r in registros)
                assert kernel.mudo_no_firmware(P1_M19) is True
                assert kernel.luzes_de(P1_M19)[-1] == 1
                assert casa.mudo_no_dono(P1_M19) is True
        finally:
            pad.stop()

    async def test_a_resposta_depois_do_ato_fica_com_o_jogo(
        self, casa: Any, uhid: _UhidPorFd
    ) -> None:
        daemon, pad, relogio, kernel = await self._cena_calada(casa)
        try:
            async with _lacos(daemon, hotkey.mic_button_loop, mic_da_mesa.mic_da_mesa_loop):
                await _drenar(ESPERA_DAS_GUARDAS_S)
                with structlog.testing.capture_logs() as registros:
                    kernel.apertar(P1_M19)
                    self._o_aperto_no_pad(pad, relogio, mudo_do_driver=True)
                    await _ate(lambda: len(_atos(registros)) == 1)
                assert _atos(registros)[0]["ligado"] is True
                _mandar(pad, relogio, _saida(luz=1, mudo=True))
                await _ate(lambda: kernel.mudo_no_firmware(P1_M19) is True)
                await _ate(lambda: kernel.luzes_de(P1_M19)[-1:] == [1])
                await _drenar(0.3)
                assert kernel.mudo_no_firmware(P1_M19) is True
        finally:
            pad.stop()

    async def test_o_pedido_velho_nao_ganha_a_luz_nem_o_ato(
        self, casa: Any, uhid: _UhidPorFd
    ) -> None:
        daemon, pad, _relogio, kernel = await self._cena_calada(casa)
        try:
            async with _lacos(daemon, hotkey.mic_button_loop, mic_da_mesa.mic_da_mesa_loop):
                await _drenar(ESPERA_DAS_GUARDAS_S)
                with structlog.testing.capture_logs() as registros:
                    kernel.segurar = True
                    em = kernel.apertar(P1_M19)
                    velho = em - 0.5
                    topico = str(EventTopic.MIC_DO_JOGO)
                    daemon.bus.publish(topico, {"uniq": P1_M19, "luz": 2, "em": velho})
                    daemon.bus.publish(topico, {"uniq": P1_M19, "mudo": True, "em": velho})
                    await _ate(lambda: P1_M19 in hotkey._MUDO_DO_JOGO)
                    await _ate(lambda: luz.luz_do_mic_do_jogo(P1_M19) == 2)
                    kernel.soltar_a_borda(P1_M19)
                    await _ate(lambda: len(_atos(registros)) == 1)
                    await _drenar(0.4)
                assert _atos(registros)[0]["ligado"] is True
                assert luz.luz_do_mic_do_jogo(P1_M19) is None
                assert kernel.luzes_de(P1_M19)[-1] == luz.ACESA
                assert kernel.mudo_no_firmware(P1_M19) is False
                daemon.bus.publish(
                    str(EventTopic.MIC_DO_JOGO), {"uniq": P1_M19, "mudo": True, "em": velho}
                )
                await _drenar(0.3)
                assert kernel.mudo_no_firmware(P1_M19) is False
        finally:
            pad.stop()


async def test_o_clique_da_tela_derruba_o_pedido_do_jogo(
    casa: Any, uhid: _UhidPorFd
) -> None:
    casa.perfil(FREESTYLE)
    kernel = _KernelComLuz((P1_M19,))
    daemon = _daemon_da_casa(casa, kernel)
    async with _lacos(daemon):
        daemon.bus.publish(
            str(EventTopic.MIC_DO_JOGO), {"uniq": P1_M19, "luz": 2, "em": time.monotonic()}
        )
        await _ate(lambda: kernel.luzes_de(P1_M19)[-1:] == [2])
        await hotkey.ligar_o_microfone(daemon, _com_dois_pontos(P1_M19), ligado=True)
        assert luz.luz_do_mic_do_jogo(P1_M19) is None
        await _ate(lambda: kernel.luzes_de(P1_M19)[-1] == luz.ACESA)


def _a_extensao_no_p2(daemon: Any, aparelho: Any) -> Callable[[bool | None], Any]:
    ipc = SimpleNamespace(controller=aparelho, daemon=daemon)

    async def pedir(aceso: bool | None) -> dict[str, Any]:
        pedido = {"uniq": _com_dois_pontos(P2_M19), "aceso": aceso, "de_fora": True}
        resposta: dict[str, Any] = await IpcServer._handle_mic_led_set(ipc, pedido)  # type: ignore[arg-type]
        return resposta

    return pedir


@pytest.mark.parametrize("transporte", ["usb", "bt"])
async def test_a_luz_que_a_extensao_pede_e_camada_do_laco_e_ao_soltar_volta_o_decidido(
    transporte: str,
) -> None:
    aparelho = _AparelhoM19((P1_M19, P2_M19), transportes=("usb", transporte))
    daemon = _DaemonDoJogo(aparelho)
    pedir = _a_extensao_no_p2(daemon, aparelho)

    async with _lacos(daemon):
        await _ate(lambda: aparelho.luzes_de(P2_M19) == [luz.ACESA])
        aparelho.set_microphone_mute(True, uniq=P2_M19)
        await _ate(lambda: aparelho.luzes_de(P2_M19)[-1] == luz.APAGADA)
        escritas = len(aparelho.luzes_de(P2_M19))
        assert (await pedir(True))["status"] == "ok"
        assert luz.luz_do_mic_de_fora(P2_M19) == luz.ACESA
        assert len(aparelho.luzes_de(P2_M19)) == escritas
        await _ate(lambda: aparelho.luzes_de(P2_M19)[-1] == luz.ACESA)
        assert aparelho.common(P2_M19)[_BYTE_LUZ] == luz.ACESA
        daemon.bus.publish(EventTopic.BATTERY_CHANGE, {"uniq": P2_M19})
        await asyncio.sleep(0.05)
        assert luz.estado_da_luz_do_mic(P2_M19) == luz.APAGADA
        assert aparelho.luzes_de(P2_M19)[-1] == luz.ACESA
        await pedir(None)
        await _ate(lambda: aparelho.luzes_de(P2_M19)[-1] == luz.APAGADA)
        assert None not in aparelho.luzes_de(P2_M19)
        assert aparelho.handles[P2_M19]._mic_led_desejado == luz.APAGADA
        assert luz.luz_do_mic_de_fora(P2_M19) is None
        assert aparelho.luzes_de(P1_M19) == [luz.ACESA]


@pytest.mark.parametrize("transporte", ["usb", "bt"])
async def test_a_extensao_nao_apaga_a_luz_com_o_microfone_aberto(transporte: str) -> None:
    aparelho = _AparelhoM19((P1_M19, P2_M19), transportes=("usb", transporte))
    daemon = _DaemonDoJogo(aparelho)
    pedir = _a_extensao_no_p2(daemon, aparelho)

    async with _lacos(daemon):
        await _ate(lambda: aparelho.luzes_de(P2_M19) == [luz.ACESA])
        assert (await pedir(False))["status"] == luz.RECUSA_DO_MICROFONE_ABERTO
        assert luz.luz_do_mic_de_fora(P2_M19) is None
        await asyncio.sleep(0.05)
        assert aparelho.luzes_de(P2_M19) == [luz.ACESA]

        aparelho.set_microphone_mute(True, uniq=P2_M19)
        await _ate(lambda: aparelho.luzes_de(P2_M19)[-1] == luz.APAGADA)
        assert (await pedir(True))["status"] == "ok"
        await _ate(lambda: aparelho.luzes_de(P2_M19)[-1] == luz.ACESA)
        assert (await pedir(False))["status"] == "ok"
        await _ate(lambda: aparelho.luzes_de(P2_M19)[-1] == luz.APAGADA)
        assert luz.luz_do_mic_de_fora(P2_M19) == luz.APAGADA

        aparelho.set_microphone_mute(False, uniq=P2_M19)
        await _ate(lambda: aparelho.luzes_de(P2_M19)[-1] == luz.ACESA)
        assert luz.luz_do_mic_de_fora(P2_M19) is None
        assert aparelho.luzes_de(P1_M19) == [luz.ACESA]


async def test_a_luz_da_extensao_que_vence_o_prazo_volta_ao_decidido_e_a_recusa_diz_o_motivo(
    tmp_path: Path,
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
    from hefesto_dualsense4unix.mods.porta import CODE_O_JOGO_ESCREVE, Porta, RecusaError

    aparelho = _AparelhoM19((P1_M19, P2_M19), transportes=("usb", "bt"))
    daemon = _DaemonDoJogo(aparelho)
    ipc = SimpleNamespace(controller=aparelho, daemon=daemon)
    levados: list[dict[str, Any]] = []

    async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
        assert metodo == "mic.led.set"
        levados.append(pedido)
        return await IpcServer._handle_mic_led_set(ipc, pedido)  # type: ignore[arg-type]

    fonte = tv.FonteDeFora(tv.Teto(), modo_de=lambda _u: tv.MODO_DUALSENSE)
    porta = Porta(
        tmp_path / "mods.sock", daemon.bus, escritor=escritor,
        o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: P1_M19,
    )
    alvo, origem = _com_dois_pontos(P2_M19), tv.PREFIXO_DA_EXTENSAO + "a"

    async with _lacos(daemon):
        await _ate(lambda: aparelho.luzes_de(P2_M19) == [luz.ACESA])
        with pytest.raises(RecusaError) as recusa:
            await porta._acender_a_luz_do_mic(fonte, origem, alvo, {"aceso": False}, 0.0)
        assert recusa.value.codigo == CODE_O_JOGO_ESCREVE
        assert "microfone" in recusa.value.frase and recusa.value.dados == {
            "vence": "microfone", "canal": "luz_do_mic"}
        assert aparelho.luzes_de(P2_M19) == [luz.ACESA]
        fonte.andar(10.0)
        await asyncio.sleep(0.02)

        aparelho.set_microphone_mute(True, uniq=P2_M19)
        await _ate(lambda: aparelho.luzes_de(P2_M19)[-1] == luz.APAGADA)
        pedido = {"aceso": True, "ate_ms": 600}
        assert await porta._acender_a_luz_do_mic(fonte, origem, alvo, pedido, 20.0) == {
            "status": "ok"}
        await _ate(lambda: aparelho.luzes_de(P2_M19)[-1] == luz.ACESA)
        fonte.andar(20.3)
        await asyncio.sleep(0.02)
        assert aparelho.luzes_de(P2_M19)[-1] == luz.ACESA
        fonte.andar(20.7)
        await _ate(lambda: aparelho.luzes_de(P2_M19)[-1] == luz.APAGADA)
        assert levados[-1] == {"uniq": alvo, "aceso": None, "de_fora": True}
        assert None not in aparelho.luzes_de(P2_M19)
        assert luz.luz_do_mic_de_fora(P2_M19) is None
        assert aparelho.handles[P2_M19]._mic_led_desejado == luz.APAGADA


@pytest.mark.usefixtures("_o_ensaio")
class TestOJogoSolta:
    async def test_o_close_devolve_a_luz_e_o_mudo_fica(
        self, uhid: _UhidPorFd, palavra: _Palavra
    ) -> None:
        aparelho = _AparelhoM19((P1_M19,))
        daemon = _DaemonDoJogo(aparelho)
        relogio = _RelogioM19()
        fins: list[int] = []
        pad = _pad(1, gp.make_primary_replica_sinks(daemon), relogio,
                   fim_de_sessao=lambda: fins.append(1))
        espiao = daemon.bus.subscribe(str(EventTopic.MIC_DO_JOGO))
        try:
            async with _lacos(daemon):
                _mandar(pad, relogio, _saida(luz=1, mudo=True))
                await _ate(lambda: aparelho.luzes_de(P1_M19)[-1:] == [1])
                await _ate(lambda: aparelho.mudos_de(P1_M19) == [True, None])
                pad._handle_event(struct.pack("<I", _UHID_CLOSE))
                eventos = _eventos(espiao)
                assert ([k for e in eventos for k in ("luz", "mudo", "solta") if k in e] == [
                    "luz", "mudo", "solta"
                ])
                await _ate(lambda: aparelho.luzes_de(P1_M19)[-1] == luz.APAGADA)
                assert luz.luz_do_mic_do_jogo(P1_M19) is None
                assert aparelho.firmware[P1_M19] is True
                assert fins == []
        finally:
            pad.stop()

    async def test_sem_luz_na_sessao_nada_e_publicado(
        self, uhid: _UhidPorFd, palavra: _Palavra
    ) -> None:
        aparelho = _AparelhoM19((P1_M19,))
        daemon = _DaemonDoJogo(aparelho)
        relogio = _RelogioM19()
        pad = _pad(1, gp.make_primary_replica_sinks(daemon), relogio)
        espiao = daemon.bus.subscribe(str(EventTopic.MIC_DO_JOGO))
        try:
            _mandar(pad, relogio, _saida(mudo=True))
            pad._handle_event(struct.pack("<I", _UHID_CLOSE))
            assert ["solta" in e for e in _eventos(espiao)] == [False]
        finally:
            pad.stop()

    async def test_no_fio_do_uhid_o_tique_entrega_a_soltura(
        self, uhid: _UhidPorFd, palavra: _Palavra
    ) -> None:
        aparelho = _AparelhoM19((P1_M19,))
        daemon = _DaemonDoJogo(aparelho)
        relogio = _RelogioM19()
        pad = _pad(1, gp.make_primary_replica_sinks(daemon), relogio)
        espiao = daemon.bus.subscribe(str(EventTopic.MIC_DO_JOGO))
        try:
            _mandar(pad, relogio, _saida(luz=3))
            pad._fio_do_uhid = threading.current_thread()
            pad._handle_event(struct.pack("<I", _UHID_CLOSE))
            assert ["solta" in e for e in _eventos(espiao)] == [False]
            pad.pump_ff()
            assert ["solta" in e for e in _eventos(espiao)] == [True]
        finally:
            pad._fio_do_uhid = None
            pad.stop()


@pytest.mark.usefixtures("_o_ensaio")
class TestOEnderecoDoPedido:
    async def test_o_radio_que_cai_e_volta_traz_a_luz_do_jogo(
        self, uhid: _UhidPorFd, palavra: _Palavra
    ) -> None:
        aparelho = _AparelhoM19((P1_M19, P2_M19), transportes=("usb", "bt"))
        daemon = _DaemonDoJogo(aparelho)
        relogio = _RelogioM19()
        pad = _pad(2, CoopManager(daemon)._make_player_replica_sinks(_com_dois_pontos(P2_M19)),
                   relogio)
        try:
            async with _lacos(daemon):
                _mandar(pad, relogio, _saida(luz=2))
                await _ate(lambda: aparelho.luzes_de(P2_M19)[-1:] == [2])
                aparelho.uniqs.remove(P2_M19)
                await _ate(lambda: luz.estado_da_luz_do_mic(P2_M19) is None)
                aparelho.handles[P2_M19] = _handle()
                aparelho.uniqs.append(P2_M19)
                _mandar(pad, relogio, _saida(luz=2))
                await _ate(lambda: aparelho.common(P2_M19)[_BYTE_LUZ] == 2)
                assert aparelho.luzes_de(P2_M19)[-1] == 2
                assert luz.luz_do_mic_do_jogo(P2_M19) == 2
                assert pad.mic_led_do_jogo == 1
        finally:
            pad.stop()

    async def test_o_jogador_sem_mac_nunca_difunde(
        self, uhid: _UhidPorFd, palavra: _Palavra
    ) -> None:
        aparelho = _AparelhoM19((P1_M19,))
        daemon = _DaemonDoJogo(aparelho)
        relogio = _RelogioM19()
        espiao = daemon.bus.subscribe(str(EventTopic.MIC_DO_JOGO))
        pad = _pad(2, CoopManager(daemon)._make_player_replica_sinks("path:/dev/input/event9"),
                   relogio)
        try:
            _mandar(pad, relogio, _saida(luz=1, mudo=True))
            assert _eventos(espiao) == []
            assert pad.mic_led_do_jogo == 0 and pad.mic_mudo_do_jogo == 0
            assert pad.mic_do_jogo_retido == 0
        finally:
            pad.stop()


async def test_quatro_jogadores_trinta_segundos(uhid: _UhidPorFd, palavra: _Palavra) -> None:
    aparelho = _AparelhoM19(OS_QUATRO, transportes=("usb", "bt", "bt", "bt"))
    daemon = _DaemonDoJogo(aparelho)
    coop = CoopManager(daemon)
    relogio = _RelogioM19()
    pads = [_pad(1, gp.make_primary_replica_sinks(daemon), relogio)] + [
        _pad(i + 1, coop._make_player_replica_sinks(_com_dois_pontos(u)), relogio)
        for i, u in enumerate(OS_QUATRO[1:], start=1)
    ]
    luz_de: dict[str, int | None] = dict.fromkeys(OS_QUATRO)
    mudo_de: dict[str, bool] = dict.fromkeys(OS_QUATRO, False)
    try:
        async with _lacos(daemon):
            t = 0.0
            passo = 0
            while t < 30.0:
                dono = passo % 4
                u = OS_QUATRO[dono]
                if (passo // 4) % 2:
                    aparelho.transporte[u] = "usb" if aparelho.transporte[u] == "bt" else "bt"
                if passo % 2 == 0:
                    valor = (passo // 2 + dono) % 4
                    _mandar(pads[dono], relogio, _saida(luz=valor), passo=1.5)
                    luz_de[u] = valor
                    await _ate(lambda u=u, v=valor: luz.luz_do_mic_do_jogo(u) == v)  # type: ignore[misc]
                    await _ate(lambda u=u, v=valor: aparelho.luzes_de(u)[-1] == v)  # type: ignore[misc]
                    assert aparelho.common(u)[_BYTE_LUZ] == valor
                else:
                    mudo = not mudo_de[u]
                    _mandar(pads[dono], relogio, _saida(mudo=mudo), passo=1.5)
                    mudo_de[u] = mudo
                    await _ate(lambda u=u, m=mudo: aparelho.firmware[u] is m)  # type: ignore[misc]
                for outro in OS_QUATRO:
                    assert luz.luz_do_mic_do_jogo(outro) == luz_de[outro]
                    assert aparelho.firmware[outro] is mudo_de[outro]
                t += 1.5
                passo += 1
            await _ate(lambda: all(aparelho.microphone_mute_for(u) is None for u in OS_QUATRO))
            for p in pads:
                p.pump_ff()
                assert p._replica_pending == {}
    finally:
        for p in pads:
            p.stop()


@pytest.mark.usefixtures("_o_ensaio")
class TestSemJogoORetido:
    @pytest.mark.parametrize(
        ("autoridade", "aplica"), [("daemon", False), ("game", True), ("unknown", True)]
    )
    def test_a_autoridade_decide(
        self, uhid: _UhidPorFd, autoridade: str, aplica: bool
    ) -> None:
        daemon = _DaemonDoJogo(_AparelhoM19((P1_M19,)), autoridade=autoridade)
        espiao = daemon.bus.subscribe(str(EventTopic.MIC_DO_JOGO))
        relogio = _RelogioM19()
        ralos = gp.make_primary_replica_sinks(daemon)
        pad = _pad(1, ralos, relogio)
        try:
            _mandar(pad, relogio, _saida(luz=2, mudo=True))
            eventos = _eventos(espiao)
            if aplica:
                assert [e.get("luz", e.get("mudo")) for e in eventos] == [2, True]
                assert (pad.mic_led_do_jogo, pad.mic_mudo_do_jogo) == (1, 1)
                assert pad.mic_do_jogo_retido == 0
            else:
                assert eventos == []
                assert pad.mic_do_jogo_retido == 2
                assert (pad.mic_led_do_jogo, pad.mic_mudo_do_jogo) == (0, 0)
                assert ralos["mic_led_sink"](2) is False
        finally:
            pad.stop()

    def test_o_retido_vale_quando_o_jogo_chega(self, uhid: _UhidPorFd) -> None:
        daemon = _DaemonDoJogo(_AparelhoM19((P1_M19,)), autoridade="daemon")
        espiao = daemon.bus.subscribe(str(EventTopic.MIC_DO_JOGO))
        relogio = _RelogioM19()
        pad = _pad(1, gp.make_primary_replica_sinks(daemon), relogio)
        try:
            _mandar(pad, relogio, _saida(luz=2))
            daemon.display_authority = "game"
            _mandar(pad, relogio, _saida(luz=2))
            assert [e.get("luz") for e in _eventos(espiao)] == [2]
        finally:
            pad.stop()

    def test_antes_da_carencia_nada_e_lido(self, uhid: _UhidPorFd) -> None:
        daemon = _DaemonDoJogo(_AparelhoM19((P1_M19,)))
        espiao = daemon.bus.subscribe(str(EventTopic.MIC_DO_JOGO))
        relogio = _RelogioM19()
        pad = _pad(1, gp.make_primary_replica_sinks(daemon), relogio)
        pad._bound_at = relogio()
        try:
            pad._handle_output(_saida(luz=2, mudo=True))
            pad.pump_ff()
            assert _eventos(espiao) == []
            assert pad.mic_led_do_jogo_amostra is None
            assert pad.mic_mudo_do_jogo_amostra is None
            assert (pad.mic_led_do_jogo, pad.mic_do_jogo_retido) == (0, 0)
        finally:
            pad.stop()


class _ControleComMicrofone(FakeController):  # type: ignore[misc]

    def describe_controllers(self) -> list[dict[str, Any]]:
        return [{"index": 0, "connected": True, "transport": "usb",
                 "is_primary": True, "uniq": P1_M19, "battery_pct": 90}]

    def audio_status_for(self, uniq: str | None = None) -> dict[str, bool] | None:
        return {"fone_plugado": False, "mic_externo": False, "mic_mudo": False}


@pytest.fixture
async def servidor_m19(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, uhid: _UhidPorFd
) -> AsyncIterator[tuple[Path, Any]]:
    perfis = tmp_path / "profiles"
    perfis.mkdir()

    def _perfis(ensure: bool = False) -> Path:
        if ensure:
            perfis.mkdir(parents=True, exist_ok=True)
        return perfis

    monkeypatch.setattr(loader_module, "profiles_dir", _perfis)
    fc = _ControleComMicrofone(transport="usb")
    fc.connect()
    store = StateStore()
    daemon = MagicMock()
    daemon._last_state = None
    daemon.config = MagicMock(
        mouse_emulation_enabled=False, mouse_speed=6, mouse_scroll_speed=1,
        rumble_policy="balanceado", rumble_policy_custom_mult=0.7, rumble_active=None,
    )
    daemon._motion_reader = SimpleNamespace(emit_hz=0.0)
    daemon._coop_manager = None
    caminho = tmp_path / "hefesto-dualsense4unix.sock"
    server = IpcServer(
        controller=fc, store=store,
        profile_manager=ProfileManager(controller=fc, store=store),
        socket_path=caminho, daemon=daemon,
    )
    await server.start()
    try:
        yield caminho, daemon
    finally:
        await server.stop()


async def _state_full(caminho: Path) -> dict[str, Any]:
    async with IpcClient.connect(caminho) as cliente:
        resultado: dict[str, Any] = await cliente.call("daemon.state_full")
    return resultado


_CHAVES_DO_PAD = (
    "mic_led_do_jogo", "mic_led_do_jogo_amostra", "mic_mudo_do_jogo",
    "mic_mudo_do_jogo_amostra", "mic_eco_do_driver", "mic_do_jogo_retido",
)


@pytest.mark.usefixtures("_o_ensaio")
class TestOStateFull:
    async def test_o_pad_e_o_controle_dizem_o_que_o_jogo_pediu(
        self, servidor_m19: tuple[Path, Any]
    ) -> None:
        caminho, daemon = servidor_m19
        relogio = _RelogioM19()
        ralos = _Ralos()
        pad = UhidDualSense(player=1, blueprint=_blueprint())
        pad.time_fn = relogio
        ralos.ligar(pad)
        assert pad.start()
        pad._game_open = True
        pad._bound_at = relogio() - 10.0
        pad.forward_mic_button(True)
        _mandar(pad, relogio, _eco_do_driver(True), passo=0.004)
        _mandar(pad, relogio, _saida(luz=2, mudo=True))
        daemon._gamepad_device = pad
        luz._LUZ_DO_JOGO[P1_M19] = (2, time.monotonic())
        try:
            resultado = await _state_full(caminho)
        finally:
            pad.stop()
        item = dict(resultado["rumble_ff"]["per_vpad"][0])
        assert {k: item[k] for k in _CHAVES_DO_PAD} == {
            "mic_led_do_jogo": 1, "mic_led_do_jogo_amostra": 2,
            "mic_mudo_do_jogo": 1, "mic_mudo_do_jogo_amostra": True,
            "mic_eco_do_driver": 1, "mic_do_jogo_retido": 0,
        }
        assert "mic_led_do_jogo_recusado" not in item
        (controle,) = resultado["controllers"]
        assert controle["audio"]["luz_do_mic_do_jogo"] == 2

    async def test_o_pad_dublado_publica_zero_e_nada(self, servidor_m19: tuple[Path, Any]) -> None:
        caminho, daemon = servidor_m19
        daemon._gamepad_device = SimpleNamespace(
            backend="uinput", flavor="xbox360",
            **{nome: MagicMock() for nome in _CHAVES_DO_PAD},
        )
        resultado = await _state_full(caminho)
        item = dict(resultado["rumble_ff"]["per_vpad"][0])
        assert {k: item[k] for k in _CHAVES_DO_PAD} == {
            "mic_led_do_jogo": 0, "mic_led_do_jogo_amostra": None,
            "mic_mudo_do_jogo": 0, "mic_mudo_do_jogo_amostra": None,
            "mic_eco_do_driver": 0, "mic_do_jogo_retido": 0,
        }
        (controle,) = resultado["controllers"]
        assert "luz_do_mic_do_jogo" not in controle["audio"]


VOLUMES = (49, 32, 39, 97)


CABO_M20 = "alsa_input.usb-fake-00.HiFi__Mic__source"


NASCENCA = 100


FRASE = "o volume do perfil não voltou ao canal que renasceu"


A_VOZ_NASCE_NO_VOLUME_DA_CRUA = "D-2112-A-VOZ-NASCE-NO-VOLUME-DA-CRUA"


class _Som:
    def __init__(self) -> None:
        self.nos: dict[str, int] = {}
        self.fantasmas: set[str] = set()
        self.escritas: list[tuple[str, str, int]] = []

    def nasce(self, *nomes: str) -> None:
        for nome in nomes:
            self.fantasmas.discard(nome)
            self.nos[nome] = NASCENCA

    def morre(self, nome: str, *, fantasma: bool = False) -> None:
        self.nos.pop(nome, None)
        if fantasma:
            self.fantasmas.add(nome)

    def __call__(self, argv: list[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
        if argv[:4] == ["pactl", "list", "sources", "short"]:
            nomes = list(self.nos) + sorted(self.fantasmas)
            texto = "".join(f"{i}\t{n}\tPipeWire\ts16le\tIDLE\n" for i, n in enumerate(nomes))
            return subprocess.CompletedProcess(argv, 0, stdout=texto, stderr="")
        if argv[:2] == ["pactl", "set-source-volume"]:
            nome, pct = argv[2], int(argv[3].rstrip("%"))
            if nome not in self.nos:
                self.escritas.append(("recusada", nome, pct))
                return subprocess.CompletedProcess(
                    argv, 1, stdout="", stderr="Failed to get source information: No such entity")
            self.nos[nome] = pct
            self.escritas.append(("escrita", nome, pct))
            return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")
        if argv[:2] == ["pactl", "get-source-volume"] and argv[2] in self.nos:
            pct = self.nos[argv[2]]
            return subprocess.CompletedProcess(
                argv, 0, stdout=f"Volume: mono: 1 / {pct}% / -0.00 dB\n", stderr="")
        return subprocess.CompletedProcess(argv, 1, stdout="", stderr="")

    def escritas_em(self, nome: str) -> list[int]:
        return [pct for ok, no, pct in self.escritas if ok == "escrita" and no == nome]


class _SourceM20:
    def __init__(self, nome: str, descricao: str) -> None:
        self.nome = nome
        self.descricao = descricao

    def iniciar(self) -> bool:
        return True

    def parar(self) -> None:
        return None


class _MundoM20:
    def __init__(self, som: _Som) -> None:
        self.som = som

    def abrir(self, uniq: str, descricao: str = "Microfone - Controle 1", *,
              cabo: bool = False) -> Any:
        return canal_do_microfone.abrir(
            uniq, descricao, fonte=CABO_M20 if cabo else None, fabrica=_SourceM20,
            lancar=_Processo, rodar=lambda _a: True)

    def renomear(self, uniq: str, descricao: str) -> Any:
        return canal_do_microfone.renomear(
            uniq, descricao, fabrica=_SourceM20, lancar=_Processo, rodar=lambda _a: True)

    def perfil(self, uniq: str, volume: int, origem: str = "replug") -> None:
        PEDIDOS_DO_VOLUME_DO_MIC.pedir(uniq, (None, volume, uniq, origem))
        assert PEDIDOS_DO_VOLUME_DO_MIC.esperar(5.0)

    def sobe_a_mesa(self, uniqs: tuple[str, ...]) -> None:
        for uniq in uniqs:
            self.abrir(uniq)
            self.som.nasce(_cru(uniq), _voz(uniq))
        assert audio_control.esperar_os_avisos(5.0)


@pytest.fixture
def mundo_m20(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[_MundoM20]:
    som = _Som()
    monkeypatch.setattr(audio_control, "_rodar_pelo_recuo", som)
    monkeypatch.setattr(audio_control, "PASSO_DO_NO_NASCER_S", 0.005)
    monkeypatch.setattr(audio_control, "TETO_DO_NO_NASCER_S", 4.0)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(shutil, "which", lambda _n: "/usr/bin/pipewire")
    monkeypatch.setattr(microfone_filtrado, "_lancar_processo", _Processo)
    monkeypatch.setattr(canal_do_microfone, "_lancar_processo", _Processo)
    monkeypatch.setattr(canal_do_microfone, "_passar_a_escolha_do_usuario", lambda *_a: None)
    monkeypatch.setattr(canal_do_microfone, "_a_palavra_do_usuario", lambda _u: None)
    from hefesto_dualsense4unix.integrations import dualsense_bt_audio

    monkeypatch.setattr(dualsense_bt_audio, "pactl_mudo", lambda: False)
    audio_control.esquecer_os_volumes_dos_controles()
    microfone_filtrado.fechar_todos()
    for uniq in list(canal_do_microfone.de_pe()):
        canal_do_microfone.fechar(uniq)
    yield _MundoM20(som)
    audio_control.esperar_os_avisos(5.0)
    for uniq in list(canal_do_microfone.de_pe()):
        canal_do_microfone.fechar(uniq)
    microfone_filtrado.fechar_todos()
    audio_control.esquecer_os_volumes_dos_controles()


def _aguardar(condicao: Callable[[], bool], teto_s: float = 5.0) -> bool:
    limite = time.monotonic() + teto_s
    while time.monotonic() < limite:
        if condicao():
            return True
        time.sleep(0.005)
    return condicao()


class TestOCanalRenasceEOVolumeVolta:
    def test_dois_controles_o_de_um_renasce_e_leva_o_volume_dele(self, mundo_m20: _MundoM20) -> None:
        a, b = MESA[0], MESA[1]
        mundo_m20.sobe_a_mesa((a, b))
        mundo_m20.perfil(a, VOLUMES[0])
        mundo_m20.perfil(b, VOLUMES[1])
        assert mundo_m20.som.nos[_voz(a)] == VOLUMES[0]
        assert mundo_m20.som.nos[_voz(b)] == VOLUMES[1]

        escritas_no_outro = len(mundo_m20.som.escritas_em(_voz(b)))
        mundo_m20.som.morre(_voz(a), fantasma=True)
        mundo_m20.som.morre(_cru(a))
        mundo_m20.renomear(a, "Microfone - Controle 3")
        assert _aguardar(lambda: any(e[0] == "recusada" for e in mundo_m20.som.escritas))
        mundo_m20.som.nasce(_cru(a), _voz(a))
        assert audio_control.esperar_os_avisos(5.0)

        assert mundo_m20.som.nos[_voz(a)] == VOLUMES[0]
        assert mundo_m20.som.nos[_voz(b)] == VOLUMES[1]
        assert len(mundo_m20.som.escritas_em(_voz(b))) == escritas_no_outro

    def test_a_escrita_recusada_nao_desiste_e_vale_no_no_que_nasce(self, mundo_m20: _MundoM20) -> None:
        a = MESA[2]
        mundo_m20.sobe_a_mesa((a,))
        mundo_m20.perfil(a, VOLUMES[2])
        mundo_m20.som.morre(_voz(a), fantasma=True)
        mundo_m20.renomear(a, "Microfone - Controle 4")
        assert _aguardar(lambda: any(e[0] == "recusada" for e in mundo_m20.som.escritas))
        mundo_m20.som.nasce(_voz(a))
        assert audio_control.esperar_os_avisos(5.0)
        assert mundo_m20.som.nos[_voz(a)] == VOLUMES[2]

    def test_o_valor_da_tela_volta_no_no_novo(
        self, mundo_m20: _MundoM20, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import asyncio

        from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
        from hefesto_dualsense4unix.daemon.state_store import StateStore

        a = MESA[3]
        mundo_m20.sobe_a_mesa((a,))
        mundo_m20.perfil(a, VOLUMES[3])

        class _Host(IpcHandlersMixin):
            def __init__(self) -> None:
                self.controller: Any = SimpleNamespace()
                self.daemon = SimpleNamespace(controller=self.controller)
                self.store = StateStore()

        resposta = asyncio.run(_Host()._handle_mic_volume_set({"volume": 21, "uniq": a}))
        assert resposta["status"] == "ok"
        assert mundo_m20.som.nos[_voz(a)] == 21

        mundo_m20.som.morre(_voz(a))
        mundo_m20.som.morre(_cru(a))
        mundo_m20.renomear(a, "Microfone - Controle 2")
        mundo_m20.som.nasce(_cru(a), _voz(a))
        assert audio_control.esperar_os_avisos(5.0)
        assert mundo_m20.som.nos[_voz(a)] == 21

    def test_o_pedido_da_tela_sem_fonte_fica_guardado(self, mundo_m20: _MundoM20) -> None:
        import asyncio

        from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
        from hefesto_dualsense4unix.daemon.state_store import StateStore

        a = MESA[0]

        class _Host(IpcHandlersMixin):
            def __init__(self) -> None:
                self.controller: Any = SimpleNamespace()
                self.daemon = SimpleNamespace(controller=self.controller)
                self.store = StateStore()

        resposta = asyncio.run(_Host()._handle_mic_volume_set({"volume": 64, "uniq": a}))
        assert resposta["status"] == "sem_fonte"
        mundo_m20.sobe_a_mesa((a,))
        assert mundo_m20.som.nos[_voz(a)] == 64


class TestAAtivacaoChegaAntesDoNo:
    @pytest.mark.parametrize("cabo", [True, False], ids=["cabo", "radio"])
    def test_o_no_que_nasce_leva_o_volume_pedido(self, mundo_m20: _MundoM20, cabo: bool) -> None:
        a = MESA[1]
        mundo_m20.perfil(a, VOLUMES[1])
        assert mundo_m20.som.escritas == []
        mundo_m20.abrir(a, cabo=cabo)
        mundo_m20.som.nasce(_cru(a), _voz(a))
        assert audio_control.esperar_os_avisos(5.0)
        assert mundo_m20.som.nos[_voz(a)] == VOLUMES[1]

    def test_sem_a_voz_o_cru_e_o_no_do_controle(
        self, mundo_m20: _MundoM20, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(shutil, "which", lambda _n: None)
        a = MESA[2]
        mundo_m20.perfil(a, VOLUMES[2])
        mundo_m20.abrir(a)
        mundo_m20.som.nasce(_cru(a))
        assert audio_control.esperar_os_avisos(5.0)
        assert mundo_m20.som.nos[_cru(a)] == VOLUMES[2]

    @pytest.mark.parametrize("cabo", [True, False], ids=["cabo", "radio"])
    def test_sem_volume_pedido_a_voz_nasce_no_volume_da_crua(
        self, mundo_m20: _MundoM20, cabo: bool
    ) -> None:
        som = mundo_m20.som
        a = MESA[1] if cabo else MESA[3]
        herdado = VOLUMES[1] if cabo else VOLUMES[2]

        def nasce_herdando() -> None:
            som.nos[CABO_M20] = VOLUMES[1]
            som.nos[_cru(a)] = VOLUMES[3]
            som.nos[_voz(a)] = herdado

        with capture_logs() as linhas:
            mundo_m20.abrir(a, cabo=cabo)
            nasce_herdando()
            assert audio_control.esperar_os_avisos(5.0)
            assert som.nos[_voz(a)] == VOLUMES[3]

            som.nos[_voz(a)] = 55
            escritas = list(som.escritas)
            assert audio_control.esperar_os_avisos(1.0)
            assert som.escritas == escritas

            som.morre(_voz(a))
            som.morre(_cru(a))
            mundo_m20.renomear(a, "Microfone - Controle 3")
            nasce_herdando()
            assert audio_control.esperar_os_avisos(5.0)
            assert som.nos[_voz(a)] == VOLUMES[3]

            mundo_m20.perfil(a, VOLUMES[0])
            assert som.nos[_voz(a)] == VOLUMES[0]
        assert som.nos[_cru(a)] == VOLUMES[3] and som.nos[CABO_M20] == VOLUMES[1]
        assert {no for _ok, no, _pct in som.escritas} == {_voz(a)}
        nascimentos = [linha for linha in linhas
                       if linha["event"] == "microfone_voz_volume_inicial"]
        assert [(n["fonte"], n["volume"], n["de"]) for n in nascimentos] == (
            [(_voz(a), VOLUMES[3], "crua")] * 2)

    @pytest.mark.parametrize("cabo", [True, False], ids=["cabo", "radio"])
    def test_o_pedido_que_chega_na_leitura_da_crua_vence_o_nascimento(
        self, mundo_m20: _MundoM20, monkeypatch: pytest.MonkeyPatch, cabo: bool
    ) -> None:
        som = mundo_m20.som
        a = MESA[0] if cabo else MESA[2]
        disparou: list[bool] = []

        def som_com_pedido_no_meio(argv: list[str], **kw: Any) -> Any:
            if argv[:3] == ["pactl", "get-source-volume", _cru(a)] and not disparou:
                disparou.append(True)
                mundo_m20.perfil(a, VOLUMES[0])
            return som(argv, **kw)

        monkeypatch.setattr(audio_control, "_rodar_pelo_recuo", som_com_pedido_no_meio)
        mundo_m20.abrir(a, cabo=cabo)
        som.nos[_cru(a)] = VOLUMES[3]
        som.nos[_voz(a)] = VOLUMES[1]
        assert audio_control.esperar_os_avisos(5.0)
        assert disparou
        assert som.nos[_voz(a)] == VOLUMES[0]


class TestOsQuatroNosDePe:
    def test_cada_voz_da_mesa_nasce_no_volume_da_sua_crua(self, mundo_m20: _MundoM20) -> None:
        cruas = dict(zip(MESA, (VOLUMES[3], 71, 64, 58), strict=True))
        for i, uniq in enumerate(MESA):
            mundo_m20.abrir(uniq, cabo=i == 0)
            mundo_m20.som.nos[_cru(uniq)] = cruas[uniq]
            mundo_m20.som.nos[_voz(uniq)] = VOLUMES[1 + i % 2]
        assert audio_control.esperar_os_avisos(5.0)
        for uniq in MESA:
            assert mundo_m20.som.nos[_voz(uniq)] == cruas[uniq]
            assert mundo_m20.som.escritas_em(_voz(uniq)) == [cruas[uniq]]
        assert {uniq: mundo_m20.som.nos[_cru(uniq)] for uniq in MESA} == cruas

    def test_cada_escrita_leva_o_volume_do_seu_controle(self, mundo_m20: _MundoM20) -> None:
        mundo_m20.sobe_a_mesa(MESA)
        for uniq, volume in zip(MESA, VOLUMES, strict=True):
            mundo_m20.perfil(uniq, volume)
        for uniq, volume in zip(MESA, VOLUMES, strict=True):
            assert mundo_m20.som.nos[_voz(uniq)] == volume
            assert mundo_m20.som.escritas_em(_voz(uniq)) == [NASCENCA, volume]
        assert not [n for n in mundo_m20.som.nos if n.startswith("hefesto_mic_voz_")
                    and n not in {_voz(u) for u in MESA}]

    def test_quatro_renascem_em_ordem_trocada_e_cada_um_volta_ao_seu(self, mundo_m20: _MundoM20) -> None:
        mundo_m20.sobe_a_mesa(MESA)
        for uniq, volume in zip(MESA, VOLUMES, strict=True):
            mundo_m20.perfil(uniq, volume)
        ordem = (2, 0, 3, 1)
        for i in ordem:
            mundo_m20.som.morre(_voz(MESA[i]))
            mundo_m20.som.morre(_cru(MESA[i]))
            mundo_m20.renomear(MESA[i], f"Microfone - Controle {i + 5}")
            mundo_m20.som.nasce(_cru(MESA[i]), _voz(MESA[i]))
        assert audio_control.esperar_os_avisos(8.0)
        for uniq, volume in zip(MESA, VOLUMES, strict=True):
            assert mundo_m20.som.nos[_voz(uniq)] == volume


class TestOFioDoAvisoNaoSobra:
    def test_esquecer_aposenta_na_hora_o_fio_que_espera_o_no(
        self, mundo_m20: _MundoM20, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(audio_control, "PASSO_DO_NO_NASCER_S", 5.0)
        monkeypatch.setattr(audio_control, "TETO_DO_NO_NASCER_S", 60.0)
        a = MESA[0]
        mundo_m20.perfil(a, VOLUMES[0])
        fio = audio_control.avisar_no_de_pe(a, _voz(a))
        assert fio is not None and fio.is_alive()
        audio_control.esquecer_os_volumes_dos_controles()
        assert audio_control.esperar_os_avisos(1.0)

    def test_o_aviso_novo_do_mesmo_controle_aposenta_o_anterior_na_hora(
        self, mundo_m20: _MundoM20, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(audio_control, "PASSO_DO_NO_NASCER_S", 5.0)
        monkeypatch.setattr(audio_control, "TETO_DO_NO_NASCER_S", 60.0)
        a = MESA[1]
        velho = audio_control.avisar_no_de_pe(a, _voz(a))
        novo = audio_control.avisar_no_de_pe(a, _voz(a))
        assert velho is not None and novo is not None
        velho.join(1.0)
        assert not velho.is_alive()
        audio_control.esquecer_os_volumes_dos_controles()


class TestODesfechoSaiEmInfo:
    def test_o_evento_nao_e_dos_que_o_diario_derruba_no_info(self) -> None:
        assert "mic_volume_desfecho" not in EVENTOS_DE_ESTADO_NORMAL
        evento = {"event": "mic_volume_desfecho"}
        assert desce_o_estado_normal(None, "info", evento) is evento

    def test_aplicado_sem_fonte_e_recusado_um_por_episodio_e_por_controle(
        self, mundo_m20: _MundoM20, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        a, b = MESA[0], MESA[1]
        with capture_logs() as linhas:
            mundo_m20.perfil(a, VOLUMES[0])
            mundo_m20.sobe_a_mesa((b,))
            mundo_m20.perfil(b, VOLUMES[1])
            monkeypatch.setattr(audio_control, "TETO_DO_NO_NASCER_S", 0.05)
            mundo_m20.som.morre(_voz(b), fantasma=True)
            mundo_m20.renomear(b, "Microfone - Controle 4")
            assert audio_control.esperar_os_avisos(5.0)
        desfechos = [
            (linha["controle"], linha["desfecho"], linha["origem"])
            for linha in linhas
            if linha["event"] == "mic_volume_desfecho" and linha["log_level"] == "info"
        ]
        controle_a = mascarar(a)
        controle_b = mascarar(b)
        assert (controle_a, "sem_fonte", "replug") in desfechos
        assert (controle_b, "aplicado", "replug") in desfechos
        assert (controle_b, "recusado", "no_de_pe") in desfechos


class TestOPedidoQueChegaNoNoQueAcabouDeSair:
    @pytest.mark.parametrize("cabo", [True, False], ids=["cabo", "radio"])
    def test_a_lista_velha_nao_vira_recusa_e_o_no_novo_leva_o_volume(
        self, mundo_m20: _MundoM20, cabo: bool, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        a = MESA[1] if cabo else MESA[2]
        mundo_m20.sobe_a_mesa((a,))
        mundo_m20.perfil(a, VOLUMES[1])
        recusar = mundo_m20.som.__call__

        def lista_velha_ate_a_recusa(argv: list[str], **kw: Any) -> Any:
            resposta = recusar(argv, **kw)
            if argv[:2] == ["pactl", "set-source-volume"] and resposta.returncode:
                mundo_m20.som.fantasmas.discard(argv[2])
            return resposta

        canal_do_microfone.fechar(a)
        mundo_m20.som.morre(_voz(a), fantasma=True)
        mundo_m20.som.morre(_cru(a))
        monkeypatch.setattr(audio_control, "_rodar_pelo_recuo", lista_velha_ate_a_recusa)
        with capture_logs() as linhas:
            mundo_m20.perfil(a, VOLUMES[3])
        avisos = [linha["event"] for linha in linhas if linha["log_level"] == "warning"]
        desfechos = [linha["desfecho"] for linha in linhas
                     if linha["event"] == "mic_volume_desfecho"]
        assert desfechos == ["sem_fonte"]
        assert avisos == []
        mundo_m20.abrir(a, cabo=cabo)
        mundo_m20.som.nasce(_cru(a), _voz(a))
        assert audio_control.esperar_os_avisos(5.0)
        assert mundo_m20.som.nos[_voz(a)] == VOLUMES[3]


_ECODES = SimpleNamespace(ABS_X=0x00, ABS_Y=0x01, ABS_Z=0x02, ABS_RX=0x03, ABS_RY=0x04, ABS_RZ=0x05)


_FAIXA_STICK = EixoAbsoluto(minimo=0, maximo=255, flat=0, fuzz=0, resolucao=0)


class _DevFalso:
    def __init__(self, valores: dict[int, int], *, ilegivel: bool = False) -> None:
        self.valores = valores
        self.ilegivel = ilegivel
        self.fd = 0
        self.consultas = 0

    def absinfo(self, code: int) -> Any:
        self.consultas += 1
        if self.ilegivel:
            raise OSError(19, "No such device")
        if code not in self.valores:
            raise OSError(22, "Invalid argument")
        return SimpleNamespace(value=self.valores[code])

    def read(self) -> Any:
        return iter([])

    def close(self) -> None: ...


def _reader_publicando(**campos: int) -> EvdevReader:
    reader = EvdevReader(device_path=None)
    reader._eixos = {
        code: _FAIXA_STICK
        for code in (
            _ECODES.ABS_X, _ECODES.ABS_Y, _ECODES.ABS_RX,
            _ECODES.ABS_RY, _ECODES.ABS_Z, _ECODES.ABS_RZ,
        )
    }
    if campos:
        reader._snapshot = reader._with(**campos)
    return reader


class TestAReguaM22:
    def test_kernel_concorda_nao_e_discordancia(self) -> None:
        reader = _reader_publicando(lx=127, ly=126)
        dev = _DevFalso({_ECODES.ABS_X: 127, _ECODES.ABS_Y: 126})
        assert reader._o_kernel_discorda(dev, _ECODES) == {}

    def test_kernel_andou_e_nos_nao_e_nomeia_o_campo(self) -> None:
        reader = _reader_publicando(lx=129)
        dev = _DevFalso({_ECODES.ABS_X: 40})
        divergencia = reader._o_kernel_discorda(dev, _ECODES)
        assert divergencia == {"lx": (129, 40)}

    def test_absinfo_ilegivel_e_nao_sei_e_nao_discorda(self) -> None:
        reader = _reader_publicando(lx=129)
        assert reader._o_kernel_discorda(_DevFalso({}, ilegivel=True), _ECODES) == {}

    def test_ruido_de_um_lsb_nao_e_discordancia(self) -> None:
        reader = _reader_publicando(lx=128)
        dev = _DevFalso({_ECODES.ABS_X: 129})
        assert reader._o_kernel_discorda(dev, _ECODES) == {}

    def test_talo_fantasma_nao_e_discordancia(self) -> None:
        reader = _reader_publicando(lx=128)
        dev = _DevFalso({_ECODES.ABS_X: 0})
        assert reader._o_kernel_discorda(dev, _ECODES) == {}

    def test_o_gatilho_tambem_e_vigiado(self) -> None:
        reader = _reader_publicando(l2_raw=0)
        dev = _DevFalso({_ECODES.ABS_Z: 200})
        assert reader._o_kernel_discorda(dev, _ECODES) == {"l2_raw": (0, 200)}


class TestOLaco:
    @staticmethod
    def _sempre_em_timeout(reader: EvdevReader, monkeypatch: pytest.MonkeyPatch,
                           teto: int = 400) -> dict[str, int]:
        contas = {"voltas": 0}

        def _wait(_dev: object) -> list[object]:
            contas["voltas"] += 1
            if contas["voltas"] > teto:
                reader._stop_flag.set()
            return []

        monkeypatch.setattr(reader, "_wait_ready", _wait)
        return contas

    def test_o_leitor_mudo_larga_o_fd(self, monkeypatch: pytest.MonkeyPatch) -> None:
        reader = _reader_publicando(lx=129)
        self._sempre_em_timeout(reader, monkeypatch)
        dev = _DevFalso({_ECODES.ABS_X: 40})

        assert reader._read_until_signaled(dev, _ECODES) == "mudo"

    def test_controle_parado_na_mesa_nao_e_mudo(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        reader = _reader_publicando(lx=127, ly=126)
        contas = self._sempre_em_timeout(reader, monkeypatch)
        dev = _DevFalso({_ECODES.ABS_X: 127, _ECODES.ABS_Y: 126})

        assert reader._read_until_signaled(dev, _ECODES) == "stop"
        assert contas["voltas"] > 400
        assert dev.consultas > 0

    def test_uma_conferencia_so_nao_basta(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        reader = _reader_publicando(lx=129)
        contas = self._sempre_em_timeout(reader, monkeypatch)

        class _DevQueSeCorrige(_DevFalso):
            def __init__(self) -> None:
                super().__init__({})
                self.conferencias = 0

            def absinfo(self, code: int) -> Any:
                self.consultas += 1
                if code != _ECODES.ABS_X:
                    raise OSError(22, "Invalid argument")
                self.conferencias += 1
                return SimpleNamespace(value=40 if self.conferencias == 1 else 129)

        dev = _DevQueSeCorrige()
        assert reader._read_until_signaled(dev, _ECODES) == "stop"
        assert dev.conferencias >= 2
        assert contas["voltas"] > 400


class TestOQueOVigiaNaoQuebra:
    def test_a_base_nao_sabe_conferir_e_isso_sai_como_concordancia(self) -> None:
        from hefesto_dualsense4unix.core.evdev_reader import _EvdevReconnectLoop

        assert _EvdevReconnectLoop._o_kernel_discorda(
            _EvdevReconnectLoop(), _DevFalso({_ECODES.ABS_X: 40}), _ECODES
        ) == {}


class _FluxoAberto:
    def __init__(self) -> None:
        self.fd, self._ponta = os.pipe()

    def vivo(self) -> bool:
        return True

    def parar(self) -> None:
        os.close(self.fd)
        os.close(self._ponta)


@pytest.mark.parametrize("qual", ["luz", "sistema"])
def test_a_parada_do_medidor_espera_o_fio_dele_fora_do_laco(
    qual: str, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import som_do_sistema

    medidor, fios = NivelDoMicrofone(abrir=lambda _f, _u: _FluxoAberto()), []
    parar = medidor.parar
    monkeypatch.setattr(medidor, "parar", lambda: (fios.append(threading.current_thread()), parar()))
    monkeypatch.setattr(luz, "_medidor", lambda _c: medidor)
    monkeypatch.setattr(luz, "mesa_de_agora", lambda _d: list(MESA))
    monkeypatch.setattr(luz, "_a_medir", lambda *_a: list(MESA))
    monkeypatch.setattr(luz, "_fontes_cruas_para", lambda *_a: {u: _cru(u) for u in MESA})

    async def correr() -> None:
        bus = EventBus()
        fila = bus.subscribe(som_do_sistema.TOPICO)
        daemon: Any = SimpleNamespace(
            bus=bus, controller=SimpleNamespace(), _is_stopping=lambda: False,
            _run_fundo=asyncio.to_thread, _run_blocking=asyncio.to_thread)
        som = som_do_sistema.SomDoSistema(
            bus, novo_medidor=lambda: medidor, runner=lambda _a: None, monitor=lambda _r: "m")
        tarefa = asyncio.create_task(
            luz.luz_do_mic_loop(daemon) if qual == "luz"
            else som_do_sistema.som_do_sistema_loop(daemon, som))
        for _ in range(500):
            if medidor._canais:
                break
            await asyncio.sleep(0.01)
        assert medidor._canais and fila is not None
        tarefa.cancel()
        await asyncio.gather(tarefa, return_exceptions=True)

    asyncio.run(correr())
    assert fios and threading.main_thread() not in fios
    assert medidor._thread is None and not medidor._canais


_A_CONSULTA_DE_VERDADE = {
    nome: getattr(ele, nome) for nome in ("fonte_se_sustenta", "outra_captura_elegivel")
}


class _ServidorOcupado:
    def __init__(self, pipewire: _PipeWire) -> None:
        self.pipewire = pipewire
        self.mudas = 0
        self.no_meio: Callable[[], None] | None = None
        self.solta = threading.Event()
        self.prazos: list[float] = []

    def __call__(self, argv: list[str], prazo: float = 3.0) -> tuple[int, str]:
        if argv[0] != "bash":
            return self.pipewire._rodar(argv)
        self.prazos.append(prazo)
        if self.no_meio is not None:
            self.no_meio()
            self.solta.wait(5.0)
        if len(self.prazos) <= self.mudas:
            return (127, "")
        return (0, argv[-1] if "--fonte-se-sustenta" in argv else PLACA)


@pytest.fixture
def ocupado(mesa: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Any]:
    servidor = _ServidorOcupado(mesa.pipewire)
    script = tmp_path / "wp.sh"
    script.write_text("--fonte-se-sustenta --outra-captura-elegivel")
    monkeypatch.setattr(ele, "_rodar", servidor)
    monkeypatch.setattr(ele, "_script_do_wireplumber", lambda: script)
    monkeypatch.setattr(ele, "PASSO_DA_CONSULTA_S", 0.01)
    for nome, de_verdade in _A_CONSULTA_DE_VERDADE.items():
        monkeypatch.setattr(ele, nome, de_verdade)
    yield servidor
    servidor.solta.set()


@pytest.mark.parametrize("uniq", [u for u, _ in MESA_DO_USUARIO])
def test_a_consulta_do_som_que_demora_e_feita_de_novo(mesa: Any, ocupado: Any, uniq: str) -> None:
    ocupado.mudas = 1

    ato = _apertar(mesa, uniq, ligado=True)

    assert ato.feito, ato.motivo
    assert mesa.pipewire.ativo == _canal(uniq)
    assert mesa.sub.palavra_no_ar(uniq) is True
    assert ocupado.prazos[1] > ocupado.prazos[0]


def test_sem_resposta_ate_o_teto_nada_se_elege(
    mesa: Any, ocupado: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ele, "TETO_DA_CONSULTA_S", 0.2)
    ocupado.mudas = 10_000

    comeco = time.monotonic()
    ato = _apertar(mesa, P2, ligado=True)

    assert 0.2 <= time.monotonic() - comeco < 3.0
    assert len(ocupado.prazos) > 1 and max(ocupado.prazos[1:]) <= 0.2
    assert "às cegas" in ato.motivo and not ato.canal_no_sistema.feita
    assert mesa.pipewire.escritas == [] and mesa.sub.palavra_no_ar(P2) is None


@pytest.mark.parametrize("quem", ["cabo", "radio", "servico"])
def test_quem_sai_no_meio_da_espera_a_encerra_na_hora(
    mesa: Any, ocupado: Any, monkeypatch: pytest.MonkeyPatch, quem: str
) -> None:
    uniq = P1 if quem == "radio" else P2

    def _sai() -> None:
        if quem == "servico":
            mesa.daemon._parando = True
        else:
            ficam = [c for c in _Backend().describe_controllers() if c["uniq"] != uniq]
            monkeypatch.setattr(mesa.backend, "describe_controllers", lambda: ficam)

    ocupado.no_meio = _sai
    comeco = time.monotonic()
    ato = _apertar(mesa, uniq, ligado=True)

    assert time.monotonic() - comeco < 2.0
    assert "saiu antes" in ato.motivo and mesa.pipewire.escritas == []
    assert len(ocupado.prazos) == 1


@pytest.mark.parametrize("anterior", [TERCEIRO, None])
def test_a_volta_do_microfone_tambem_pergunta_de_novo(ocupado: Any, anterior: str | None) -> None:
    ocupado.mudas = 1
    eleitor = ele.EleitorDeMicrofone(anterior=anterior)

    assert eleitor.devolver_o_microfone().ok
    assert ocupado.pipewire.escritas == [anterior or PLACA]


def test_a_tela_espera_o_tempo_que_o_servico_leva_para_ligar_o_microfone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from importlib import util

    from hefesto_dualsense4unix.app import ipc_bridge

    canal_no_ar = ele.ESPERA_DO_CANAL_PASSOS * ele.ESPERA_DO_CANAL_PASSO_S
    assentar = ele.SETTLE_PASSOS * ele.SETTLE_PASSO_S
    assert canal_no_ar + ele.TETO_DA_CONSULTA_S + assentar <= ele.TETO_DA_ELEICAO_S
    monkeypatch.setattr(ele, "TETO_DA_ELEICAO_S", 40.0)
    ficha = util.spec_from_file_location("ponte_relida", ipc_bridge.__file__)
    assert ficha is not None and ficha.loader is not None
    relida = util.module_from_spec(ficha)
    ficha.loader.exec_module(relida)
    assert relida.teto("mic.canal.set") > 40.0


def test_com_o_som_em_dia_ligar_o_microfone_nao_espera_o_teto(
    mesa: Any, ocupado: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ele, "PASSO_DA_CONSULTA_S", 3.0)

    comeco = time.monotonic()
    ato = _apertar(mesa, P2, ligado=True)

    assert ato.feito, ato.motivo
    assert time.monotonic() - comeco < 2.0
    assert len(ocupado.prazos) == 1


def test_a_janela_segue_livre_enquanto_o_microfone_liga() -> None:
    from hefesto_dualsense4unix.interface import pacotes

    respondeu = threading.Event()
    quem: list[threading.Thread] = []

    def _o_servico_demora() -> None:
        quem.append(threading.current_thread())
        respondeu.wait(2.0)

    fio = pacotes.despachar("08-conexoes.html", "custo-mic", {"uniq": P2}, _o_servico_demora)
    livre = fio.is_alive() and fio is not threading.current_thread()
    respondeu.set()
    fio.join(5.0)
    assert livre and quem == [fio]


@pytest.mark.parametrize("pergunta", ["--fonte-se-sustenta", "--outra-captura-elegivel"])
def test_a_consulta_do_som_so_confere_a_porta_de_quem_interessa(
    tmp_path: Path, pergunta: str
) -> None:
    controle = "alsa_input.usb-Sony_DualSense-00.mono"
    fontes = [PLACA, controle, *(f"alsa_output.saida_{i}.monitor" for i in range(12))]
    sem_porta = {"name": TERCEIRO, "active_port": "m",
                 "ports": [{"name": "m", "availability": "not available"}]}
    curta = "".join(f"{i}\t{f}\tPipeWire\n" for i, f in enumerate([TERCEIRO, *fontes]))
    (tmp_path / "curta").write_text(curta)
    longa = [sem_porta, *({"name": f, "ports": []} for f in fontes)]
    (tmp_path / "longa").write_text(json.dumps(longa))
    for nome, corpo in (
        ("pactl", f'case "$*" in *json*) cat {tmp_path}/longa;; *) cat {tmp_path}/curta;; esac'),
        ("python3", f'echo x >> {tmp_path}/pythons\nexec {sys.executable} "$@"'),
    ):
        (tmp_path / nome).write_text(f"#!/bin/bash\n{corpo}\n")
        (tmp_path / nome).chmod(0o755)
    script = Path(__file__).parents[2] / "scripts/fix_wireplumber_default_source.sh"

    def _consulta(*args: str) -> str:
        return subprocess.run(
            ["bash", str(script), *args], capture_output=True, text=True, check=True,
            env={"PATH": f"{tmp_path}:/usr/bin:/bin", "HOME": str(tmp_path)},
        ).stdout.strip()

    if pergunta == "--fonte-se-sustenta":
        assert [_consulta(pergunta, n) for n in (controle, TERCEIRO, "nada")] == [controle, "", ""]
    else:
        assert _consulta(pergunta) == PLACA
    assert len((tmp_path / "pythons").read_text().splitlines()) == 2
