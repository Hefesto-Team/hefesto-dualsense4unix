from __future__ import annotations

import asyncio
import contextlib
import mmap
import pathlib
import sys
import time
import types
from typing import Any
from unittest.mock import MagicMock
import pytest
from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.daemon import subsystems
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.daemon.subsystems import mouse as sub_mouse
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.schema import MatchAny, MatchManual, Profile
from hefesto_dualsense4unix.testing import FakeController
from pathlib import Path
from types import MethodType
from types import SimpleNamespace
from hefesto_dualsense4unix.core import curva_do_analogico
from hefesto_dualsense4unix.core import roteador_de_movimento as rot
from hefesto_dualsense4unix.core.evdev_reader import PontoDeToque
from hefesto_dualsense4unix.core.evdev_reader import TouchState
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.integrations import entrega_a_parte as ep, entrega_a_parte_filho as epf, uinput_mouse
from hefesto_dualsense4unix.profiles.schema import ProfileCursorConfig, ProfileMovimentoConfig
from collections.abc import Callable, Iterator, Awaitable
from hefesto_dualsense4unix.core.virtual_motion import REGISTRO
from hefesto_dualsense4unix.daemon import sensor_hub as sensor_hub_mod
from hefesto_dualsense4unix.daemon import lifecycle as lifecycle_mod
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.lifecycle import FOLGA_FORA_DO_JOGO_SEC
from hefesto_dualsense4unix.daemon.lifecycle import LEITURA_DO_FOCO_DA_SUPRESSAO_SEC
from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub
from hefesto_dualsense4unix.daemon.subsystems import mouse
from hefesto_dualsense4unix.integrations.uinput_mouse import CursorDoToque
from hefesto_dualsense4unix.utils import session
from hefesto_dualsense4unix.core.ativacao_de_botao import FAIXA_DO_LONGO_MS
from hefesto_dualsense4unix.daemon.subsystems.gamepad import sem_o_gesto_do_ps
from hefesto_dualsense4unix.integrations.hotkey_daemon import DEFAULT_BUFFER_MS, HotkeyConfig, HotkeyManager, quem_faz_o_gesto
import gc
import inspect
from typing import Literal
from hefesto_dualsense4unix.daemon.subsystems import big_picture as dono
from hefesto_dualsense4unix.integrations.uinput_keyboard import UinputKeyboardDevice
from hefesto_dualsense4unix.utils.session import NA_STEAM_BIG_PICTURE
from hefesto_dualsense4unix.utils.session import NA_STEAM_PADRAO
import hefesto_dualsense4unix
from hefesto_dualsense4unix.daemon.subsystems import navegacao_interna as dono_k6
from hefesto_dualsense4unix.interface import navegacao_interna as navj
import threading
from hefesto_dualsense4unix.integrations.uinput_mouse import UinputMouseDevice
import ast
import os
import textwrap
from concurrent.futures import Future
from hefesto_dualsense4unix.core import acoes_do_gesto as ag
from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core import sysfs_leds
from hefesto_dualsense4unix.core.led_control import player_slot_color
from hefesto_dualsense4unix.daemon import ipc_handlers
from hefesto_dualsense4unix.daemon.subsystems import hotkey
from hefesto_dualsense4unix.integrations.uhid_gamepad import UhidDualSense
from hefesto_dualsense4unix.utils import maquina as mq
from hefesto_dualsense4unix.daemon.subsystems import hotkey as hk
from hefesto_dualsense4unix.integrations import ponte_escada as pe
from hefesto_dualsense4unix.integrations import ponte_tentativa as pt
from hefesto_dualsense4unix.core.keyboard_mappings import DEFAULT_BUTTON_BINDINGS
from hefesto_dualsense4unix.core.keyboard_mappings import TOKEN_TOGGLE_OSK
from hefesto_dualsense4unix.daemon.subsystems import keyboard as subsistema
from hefesto_dualsense4unix.daemon.subsystems.keyboard import _OSKController
import math
import random
from hefesto_dualsense4unix.core import acoes_de_botao as acoes
from hefesto_dualsense4unix.core import acessivel
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon.protocolo_do_ipc import CODE_INVALID_PARAMS
from hefesto_dualsense4unix.daemon.subsystems.big_picture import BigPicture
from hefesto_dualsense4unix.daemon.subsystems import dsu
from hefesto_dualsense4unix.daemon.subsystems import gamepad
from hefesto_dualsense4unix.daemon.subsystems import mouse as sub
from hefesto_dualsense4unix.integrations import uhid_gamepad as uhid
from hefesto_dualsense4unix.integrations.uinput_keyboard import DEVICE_NAME as TECLADO
from hefesto_dualsense4unix.integrations.uinput_mouse import DEVICE_NAME as MOUSE
from hefesto_dualsense4unix.mods.porta import CODE_NAO_ESCREVEU, CODE_O_JOGO_ESCREVE, CODE_SEM_PERMISSAO
from hefesto_dualsense4unix.mods.porta import Apelidos
from hefesto_dualsense4unix.mods.porta import Porta
from tests.unit import apoio_as_modificacoes_rodam_fora_do_daemon as _base
from tests.unit import test_pads_virtuais as _pads
from tests.unit.apoio_o_gatilho_vira_clique_sem_ligar_o_cursor import _estado
from tests.unit.apoio_o_gatilho_vira_clique_sem_ligar_o_cursor import _OskDeMentira
from tests.unit.apoio_o_gatilho_vira_clique_sem_ligar_o_cursor import _UinputPorDevice
from hefesto_dualsense4unix.core import remapeamento_de_botao as remap
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager
from hefesto_dualsense4unix.daemon.subsystems.coop import _SecondaryPlayer
from hefesto_dualsense4unix.daemon.lifecycle import SEGUIU_CALOU
from hefesto_dualsense4unix.daemon.lifecycle import SEGUIU_IGUAL
from hefesto_dualsense4unix.daemon.lifecycle import SEGUIU_ESPERA
from hefesto_dualsense4unix.daemon.lifecycle import SEGUIU_SEM_LEITURA
from hefesto_dualsense4unix.daemon.lifecycle import SEGUIU_SEM_OPINIAO
from hefesto_dualsense4unix.daemon.lifecycle import SEGUIU_SOLTOU
from hefesto_dualsense4unix.profiles.schema import MatchCriteria
from hefesto_dualsense4unix.profiles.schema import ProfileModeConfig
from hefesto_dualsense4unix.integrations import jogos_locais
from hefesto_dualsense4unix.integrations import steam_launcher
from hefesto_dualsense4unix.integrations.hotkey_daemon import DEFAULT_COMBO_NEXT
from hefesto_dualsense4unix.profiles.manager import ProfileManager
import shutil
import stat
import subprocess
from hefesto_dualsense4unix.core.keyboard_mappings import TOKEN_CLOSE_OSK
from hefesto_dualsense4unix.integrations import desktop_notifications as avisos
from tests.unit.apoio_o_gatilho_vira_clique_sem_ligar_o_cursor import _saidas
import re
from hefesto_dualsense4unix.daemon.subsystems.navegacao_interna import NavegacaoInterna
from hefesto_dualsense4unix.integrations import desktop_notifications
from hefesto_dualsense4unix.integrations import fora_do_servico
from hefesto_dualsense4unix.integrations import hotkey_daemon
from hefesto_dualsense4unix.profiles import autoswitch
from hefesto_dualsense4unix.app.actions.input_actions import frase_do_teclado_na_tela
from tests.unit.apoio_a_06_o_perfil_lembra_do_mouse_e_do_teclado import PonteDeMentira
from tests.unit.apoio_a_06_o_perfil_lembra_do_mouse_e_do_teclado import _ctx
from tests.unit.apoio_a_06_o_perfil_lembra_do_mouse_e_do_teclado import _semear
from hefesto_dualsense4unix.app.actions import atos_da_bandeja as ab
from hefesto_dualsense4unix.daemon.subsystems import keyboard
from hefesto_dualsense4unix.interface.pacotes import a06_navegacao as a06
from hefesto_dualsense4unix.utils.session import load_big_picture


RAIZ = pathlib.Path(__file__).resolve().parents[2]


sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))
from pacotes import a06_navegacao
from pacotes import a06_navegacao as mod
import onde
import pacotes


class _TecladoDeMentira:
    def __init__(self) -> None:
        self.dispatches: list[frozenset[str]] = []
        self.primes: list[frozenset[str]] = []

    def dispatch(self, botoes: frozenset[str]) -> None:
        self.dispatches.append(frozenset(botoes))

    def prime(self, botoes: frozenset[str]) -> None:
        self.primes.append(frozenset(botoes))

    def stop(self) -> None:
        pass


def _estado_k1() -> ControllerState:
    return ControllerState(  # type: ignore[call-arg]
        battery_pct=80, connected=True, transport="usb", l2_raw=0, r2_raw=0)


async def _roda_o_laco(
    monkeypatch: pytest.MonkeyPatch, *, so_dentro: bool, sempre: bool, no_jogo: bool,
) -> _TecladoDeMentira:
    monkeypatch.setattr("hefesto_dualsense4unix.daemon.lifecycle.INPUT_GRACE_SEC", 0.0)

    class _Snap:
        buttons_pressed = ["cross"]  # noqa: RUF012

    fc = FakeController(transport="usb", states=[_estado_k1() for _ in range(40)])
    evdev = MagicMock()
    evdev.is_available.return_value = True
    evdev.snapshot.return_value = _Snap()
    fc._evdev = evdev
    daemon = Daemon(
        controller=fc,
        config=DaemonConfig(
            poll_hz=200, ipc_enabled=False, udp_enabled=False,
            autoswitch_enabled=False, mouse_emulation_enabled=False,
            keyboard_emulation_enabled=False,
        ),
    )
    teclado = _TecladoDeMentira()
    daemon._keyboard_device = teclado
    daemon._teclado_so_no_jogo = so_dentro
    daemon._teclado_sempre = sempre
    if no_jogo:
        daemon._gamepad_device = MagicMock()
        daemon._dispatch_gamepad_emulation = lambda estado, botoes: None  # type: ignore[method-assign]
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.subsystems.poll.gatilhos_de_cada_controle",
        lambda d: {})

    run_task = asyncio.create_task(daemon.run())
    prazo = time.monotonic() + 5.0
    while len(teclado.dispatches) + len(teclado.primes) < 3 and time.monotonic() < prazo:
        await asyncio.sleep(0.005)
    daemon.stop()
    await run_task
    return teclado


def _digitou(teclado: _TecladoDeMentira) -> bool:
    return any("cross" in d for d in teclado.dispatches)


@pytest.mark.asyncio
async def test_sempre_digita_fora_do_jogo(monkeypatch: pytest.MonkeyPatch) -> None:
    teclado = await _roda_o_laco(monkeypatch, so_dentro=False, sempre=True, no_jogo=False)
    assert _digitou(teclado), "o «Sempre» não digitou fora do jogo"


@pytest.mark.asyncio
async def test_sempre_digita_com_o_jogo_aberto(monkeypatch: pytest.MonkeyPatch) -> None:
    teclado = await _roda_o_laco(monkeypatch, so_dentro=False, sempre=True, no_jogo=True)
    assert _digitou(teclado), f"o «Sempre» não digitou com o jogo aberto: {teclado.dispatches[:2]}"


@pytest.mark.asyncio
async def test_as_tres_de_antes_seguem_iguais(monkeypatch: pytest.MonkeyPatch) -> None:
    so_fora_fora = await _roda_o_laco(monkeypatch, so_dentro=False, sempre=False, no_jogo=False)
    so_fora_dentro = await _roda_o_laco(monkeypatch, so_dentro=False, sempre=False, no_jogo=True)
    so_dentro_fora = await _roda_o_laco(monkeypatch, so_dentro=True, sempre=False, no_jogo=False)
    so_dentro_dentro = await _roda_o_laco(monkeypatch, so_dentro=True, sempre=False, no_jogo=True)
    assert _digitou(so_fora_fora) and not _digitou(so_fora_dentro)
    assert not _digitou(so_dentro_fora) and _digitou(so_dentro_dentro)


def test_a_supressao_do_usuario_cala_o_sempre_com_o_jogo_aberto() -> None:
    teclado = _TecladoDeMentira()
    chamadas: list[frozenset[str]] = []
    daemon: Any = types.SimpleNamespace(
        _tabela_no_jogo=None, _teclado_so_no_jogo=False, _teclado_sempre=True,
        _estava_no_jogo=False, _keyboard_device=teclado,
        _emulation_suppressed=True, _suppress_from_profile=False,
        _dispatch_keyboard_emulation=lambda botoes: chamadas.append(frozenset(botoes)))
    sub_mouse.despachar_no_jogo(daemon, None, frozenset({"cross"}), no_jogo=True)
    assert chamadas == []

    daemon._emulation_suppressed = False
    sub_mouse.despachar_no_jogo(daemon, None, frozenset({"cross"}), no_jogo=True)
    assert chamadas == [frozenset({"cross"})]


def test_o_campo_chega_ao_daemon_na_ativacao_do_perfil() -> None:
    daemon: Any = types.SimpleNamespace(_tabela_no_jogo=None, _teclado_so_no_jogo=False,
                                        _teclado_sempre=False)
    sub_mouse.trocar_a_tabela_no_jogo(
        daemon, types.SimpleNamespace(teclado_sempre=True, teclado_so_no_jogo=None,
                                      tabela_no_jogo=None))
    assert daemon._teclado_sempre is True
    sub_mouse.trocar_a_tabela_no_jogo(
        daemon, types.SimpleNamespace(teclado_sempre=None, teclado_so_no_jogo=None,
                                      tabela_no_jogo=None))
    assert daemon._teclado_sempre is False


def test_o_perfil_de_ontem_nao_ganha_o_campo_e_le_o_mesmo_estado() -> None:

    ontem = Profile.model_validate({"name": "ontem", "match": {"type": "any"},
                                    "teclado_emulado": True})
    assert ontem.teclado_sempre is None
    assert "teclado_sempre" not in ontem.model_dump(mode="json", exclude_none=True)
    dentro = Profile(name="d", match=MatchAny(), teclado_emulado=True, teclado_so_no_jogo=True)
    sempre = Profile(name="s", match=MatchAny(), teclado_emulado=True, teclado_sempre=True)
    assert Profile.model_validate(sempre.model_dump(mode="json")).teclado_sempre is True
    assert mod._o_teclado_em_palavras(True) == mod.TECLADO_SO_FORA
    assert mod._o_teclado_em_palavras(False) == mod.TECLADO_DESATIVADO
    assert mod._o_teclado_em_palavras(True, so_dentro=bool(dentro.teclado_so_no_jogo)) \
        == mod.TECLADO_SO_DENTRO
    assert mod._o_teclado_em_palavras(
        True, sempre=bool(sempre.teclado_sempre)) in {mod.TECLADO_SEMPRE, mod.TECLADO_SO_FORA}


class _Ponte:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    def resultado(self, metodo: str, **params: Any) -> dict[str, Any]:
        self.chamadas.append((metodo, dict(params)))
        return {"status": "ok", "keyboard_emulation": {"enabled": bool(params.get("enabled"))}}

    def chamar(self, metodo: str, **params: Any) -> bool:
        self.chamadas.append((metodo, dict(params)))
        return True

    def profile_reaplicar(self, nome: str) -> bool:
        self.chamadas.append(("profile.reaplicar", {"nome": nome}))
        return True


@pytest.fixture
def ativo() -> Any:

    loader.save_profile(Profile(name="regua", match=MatchManual()), origem="regua")
    return pacotes.Contexto(state={"active_profile": "regua"})


def test_o_gesto_sempre_liga_o_teclado_e_grava_so_o_sempre(ativo: Any) -> None:

    ponte = _Ponte()
    mod.teclado(ativo, {"valor": mod.TECLADO_SEMPRE}, ponte)
    assert ("keyboard.emulation.set", {"enabled": True}) in ponte.chamadas
    gravado = loader.load_profile("regua")
    assert gravado.teclado_emulado is True
    assert gravado.teclado_sempre is True
    assert not gravado.teclado_so_no_jogo


def test_voltar_ao_so_fora_apaga_o_sempre(ativo: Any) -> None:

    mod.teclado(ativo, {"valor": mod.TECLADO_SEMPRE}, _Ponte())
    mod.teclado(ativo, {"valor": mod.TECLADO_SO_FORA}, _Ponte())
    gravado = loader.load_profile("regua")
    assert gravado.teclado_emulado is True
    assert not gravado.teclado_sempre and not gravado.teclado_so_no_jogo
    mod.teclado(ativo, {"valor": mod.TECLADO_SO_DENTRO}, _Ponte())
    gravado = loader.load_profile("regua")
    assert gravado.teclado_so_no_jogo is True and not gravado.teclado_sempre
    mod.teclado(ativo, {"valor": mod.TECLADO_DESATIVADO}, _Ponte())
    assert loader.load_profile("regua").teclado_emulado is False


def test_a_lista_do_desenho_traz_a_quarta_palavra() -> None:
    import aba06

    assert mod.TECLADO_SEMPRE in aba06.OPCOES_TECLADO
    assert len(aba06.OPCOES_TECLADO) == 4
    ponte = _Ponte()
    mod.teclado(__import__("pacotes").Contexto(state={}), {"valor": mod.TECLADO_SEMPRE}, ponte)
    assert ponte.chamadas[0] == ("keyboard.emulation.set", {"enabled": True})


_P1, _P2 = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02")


_CHAVE = {u: u.replace(":", "").lower() for u in (_P1, _P2)}


@pytest.fixture
def perfis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from hefesto_dualsense4unix.profiles import loader as loader_module

    alvo = tmp_path / "profiles"
    alvo.mkdir()

    def _dir(ensure: bool = False) -> Path:
        if ensure:
            alvo.mkdir(parents=True, exist_ok=True)
        return alvo

    monkeypatch.setattr(loader_module, "profiles_dir", _dir)
    return alvo


def _servidor(tmp_path: Path) -> Any:
    from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
    from hefesto_dualsense4unix.profiles.loader import save_profile
    from hefesto_dualsense4unix.profiles.manager import ProfileManager
    from hefesto_dualsense4unix.profiles.schema import MatchAny, Profile
    from hefesto_dualsense4unix.testing import FakeController

    controle = FakeController(transport="bt")  # type: ignore[arg-type]
    controle.primary_uniq = _P1  # type: ignore[attr-defined]
    daemon = Daemon(controller=controle)
    gerente = ProfileManager(controller=controle, store=daemon.store)
    servidor = IpcServer(controller=controle, store=daemon.store, profile_manager=gerente,
                         socket_path=tmp_path / "acess.sock", daemon=daemon)
    daemon._ipc_server = servidor
    perfil = Profile(name="Ensaio", match=MatchAny(type="any"))
    save_profile(perfil)
    servidor.store.set_active_profile(perfil.name)
    return servidor


def _chama(servidor: Any, metodo: str, **params: Any) -> dict[str, Any]:
    return asyncio.run(servidor._handlers[metodo](params))


def _do_disco() -> Any:
    from hefesto_dualsense4unix.profiles.loader import load_profile

    return load_profile("Ensaio")


def test_os_tres_metodos_estao_no_dicionario_do_servidor(perfis: Path, tmp_path: Path) -> None:
    servidor = _servidor(tmp_path)
    for metodo in ("perfil.ativacao.set", "perfil.analogicos.set", "perfil.cursor.set"):
        assert metodo in servidor._handlers, f"`{metodo}` não está no `_handlers`"


def test_a_ativacao_grava_na_peca_e_vale_ao_vivo(perfis: Path, tmp_path: Path) -> None:
    from hefesto_dualsense4unix.core import ativacao_de_botao

    servidor = _servidor(tmp_path)
    corpo = _chama(servidor, "perfil.ativacao.set", uniq=_P2, alternar=["cross"])
    assert corpo["status"] == "ok" and corpo["gravado"] is True, corpo
    assert corpo["alcance"]["tique"] == "aplicado"
    dele = (_do_disco().controllers or {})[_CHAVE[_P2]]
    assert dele.ativacao.alternar == ["cross"]
    assert _do_disco().ativacao is None, "a escolha da peça vazou para o perfil inteiro"
    assert ativacao_de_botao.da_peca(servidor.store, _P2) is not None
    assert ativacao_de_botao.da_peca(servidor.store, _P1) is None
    entradas = [{"uniq": _P1}, {"uniq": _P2}]
    servidor._merge_acessibilidade(entradas)
    dizem = [e["acessibilidade"]["ativacao"] for e in entradas]
    assert dizem == [False, True]


def test_o_campo_omitido_nao_mexe_no_que_ja_esta(perfis: Path, tmp_path: Path) -> None:
    servidor = _servidor(tmp_path)
    _chama(servidor, "perfil.ativacao.set", alternar=["cross"])
    _chama(servidor, "perfil.ativacao.set", repetir=["square"])
    ativacao = _do_disco().ativacao
    assert ativacao.alternar == ["cross"] and ativacao.repetir == ["square"]
    repetido = _chama(servidor, "perfil.ativacao.set", repetir=["square"])
    assert repetido["gravado"] is False, "o mesmo pedido regravou o arquivo"


def test_o_pedido_que_o_modelo_recusa_nao_grava(perfis: Path, tmp_path: Path) -> None:
    servidor = _servidor(tmp_path)
    antes = (perfis / "ensaio.json").read_bytes()
    with pytest.raises(ValueError, match="recusado"):
        _chama(servidor, "perfil.ativacao.set", alternar=["botao_que_nao_existe"])
    with pytest.raises(ValueError, match="não conhece"):
        _chama(servidor, "perfil.cursor.set", velocidade=3)
    with pytest.raises(ValueError, match="do perfil"):
        _chama(servidor, "perfil.cursor.set", uniq=_P1, precisao=50)
    with pytest.raises(ValueError, match="exige ao menos"):
        _chama(servidor, "perfil.analogicos.set")
    assert (perfis / "ensaio.json").read_bytes() == antes


def test_os_analogicos_e_o_cursor_valem_ao_vivo(perfis: Path, tmp_path: Path) -> None:
    servidor = _servidor(tmp_path)
    corpo = _chama(servidor, "perfil.analogicos.set", uniq=_P1, zona_morta=12, mao="direita")
    mao = corpo["analogicos"]["mao"]
    assert corpo["status"] == "ok" and mao == "direita"
    curva = curva_do_analogico.da_peca(servidor.store, _P1)
    assert curva is not None and curva.mao == "direita"
    assert curva_do_analogico.da_peca(servidor.store, _P2) is None

    corpo = _chama(servidor, "perfil.cursor.set", precisao_botao="l1", precisao=40,
                   permanencia_ms=800)
    assert corpo["status"] == "ok" and _do_disco().cursor.precisao == 40
    ajuste, _ = uinput_mouse.ajuste_ativo(servidor.store)
    assert ajuste is not None and ajuste.precisao_botao == "l1"
    assert ajuste.precisao == pytest.approx(0.4) and ajuste.permanencia_s == pytest.approx(0.8)


def test_sem_perfil_a_resposta_diz_e_nada_grava(perfis: Path, tmp_path: Path) -> None:
    servidor = _servidor(tmp_path)
    servidor._perfil_que_grava = lambda: None
    corpo = _chama(servidor, "perfil.cursor.set", precisao=50)
    assert corpo["status"] == "sem_perfil"


class _NoDeMentira:
    def __init__(self, *_a: Any, **_k: Any) -> None:
        self.emitidos: list[tuple[str, int]] = []
        self.destruido = False

    def emit(self, evento: str, valor: int, syn: bool = True) -> None:
        self.emitidos.append((evento, valor))

    def syn(self) -> None:
        pass

    def destroy(self) -> None:
        self.destruido = True


@pytest.fixture
def _uinput_que_grava(monkeypatch: pytest.MonkeyPatch) -> types.ModuleType:
    mod = types.ModuleType("uinput")
    mod.REL_X, mod.REL_Y, mod.BTN_LEFT = "REL_X", "REL_Y", "BTN_LEFT"  # type: ignore[attr-defined]
    mod.Device = _NoDeMentira  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "uinput", mod)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.uinput_keyboard.fake_mode_enabled", lambda: False)
    return mod


def _cursor() -> Any:
    cursor = uinput_mouse.CursorDoToque()
    assert cursor.start()
    return cursor


def _soma(cursor: Any, evento: str) -> int:
    return sum(v for e, v in cursor._device.emitidos if e == evento)


def _botao(cursor: Any) -> list[int]:
    return [v for e, v in cursor._device.emitidos if e == "BTN_LEFT"]


def _ajuste(**campos: Any) -> Any:
    return uinput_mouse.montar_o_ajuste(ProfileCursorConfig(**campos))


def test_a_precisao_reduz_o_passo_de_quem_aperta_o_botao(
        _uinput_que_grava: types.ModuleType) -> None:
    cursor = _cursor()
    cursor.definir_ajuste(_ajuste(precisao_botao="cross", precisao=30), 1)
    cursor.ajudar(_P1, frozenset({"cross"}), 0, 0, 1.0)
    cursor.ajudar(_P2, frozenset(), 0, 0, 1.0)
    cursor.mover(100.0, 0.0, peca=_P1, agora=1.0)
    assert _soma(cursor, "REL_X") == 30, "o passo da peça com o botão apertado não encolheu"
    cursor.mover(100.0, 0.0, peca=_P2, agora=1.0)
    assert _soma(cursor, "REL_X") == 130, "a outra peça herdou a precisão de quem apertou"
    cursor.ajudar(_P1, frozenset(), 0, 0, 1.1)
    cursor.mover(100.0, 0.0, peca=_P1, agora=1.1)
    assert _soma(cursor, "REL_X") == 230, "soltar o botão não devolveu o passo inteiro"


def test_o_gatilho_da_precisao_vale_da_metade_do_curso(
        _uinput_que_grava: types.ModuleType) -> None:
    cursor = _cursor()
    cursor.definir_ajuste(_ajuste(precisao_botao="l2", precisao=50), 1)
    cursor.ajudar(_P1, frozenset(), 100, 0, 1.0)
    cursor.mover(100.0, 0.0, peca=_P1, agora=1.0)
    assert _soma(cursor, "REL_X") == 100, "o gatilho a menos da metade reduziu o passo"
    cursor.ajudar(_P1, frozenset(), uinput_mouse.PRECISAO_DO_GATILHO, 0, 1.1)
    cursor.mover(100.0, 0.0, peca=_P1, agora=1.1)
    assert _soma(cursor, "REL_X") == 150


def test_a_permanencia_clica_parado_depois_de_andar(
        _uinput_que_grava: types.ModuleType) -> None:
    cursor = _cursor()
    cursor.definir_ajuste(_ajuste(permanencia_ms=800), 1)
    cursor.conferir(10.0)
    assert _botao(cursor) == [], "clicou sem o cursor ter andado"
    cursor.mover(50.0, 0.0, peca=_P1, agora=10.0)
    cursor.conferir(10.5)
    assert _botao(cursor) == [], "clicou antes da permanência"
    cursor.conferir(10.9)
    assert _botao(cursor) == [1, 0], "parado por 800 ms depois de andar, o clique não saiu"
    cursor.conferir(12.0)
    assert _botao(cursor) == [1, 0], "clicou duas vezes sem andar de novo"


def test_o_clique_travado_prende_solta_e_some_com_o_perfil(
        _uinput_que_grava: types.ModuleType) -> None:
    cursor = _cursor()
    cursor.definir_ajuste(_ajuste(clique_travado="square"), 1)
    cursor.ajudar(_P1, frozenset({"square"}), 0, 0, 1.0)
    cursor.ajudar(_P1, frozenset({"square"}), 0, 0, 1.1)
    assert _botao(cursor) == [1], "o botão segurado travou mais de uma vez"
    cursor.ajudar(_P1, frozenset(), 0, 0, 1.2)
    cursor.ajudar(_P1, frozenset({"square"}), 0, 0, 1.3)
    assert _botao(cursor) == [1, 0], "o segundo toque não soltou o clique"
    cursor.ajudar(_P1, frozenset(), 0, 0, 1.4)
    cursor.ajudar(_P1, frozenset({"square"}), 0, 0, 1.5)
    assert _botao(cursor) == [1, 0, 1]
    cursor.definir_ajuste(None, 2)
    assert _botao(cursor) == [1, 0, 1, 0], "trocar de perfil deixou o clique preso"


def test_o_clique_travado_solta_se_o_controle_some(
        _uinput_que_grava: types.ModuleType) -> None:
    cursor = _cursor()
    cursor.definir_ajuste(_ajuste(clique_travado="square"), 1)
    cursor.ajudar(_P1, frozenset({"square"}), 0, 0, 1.0)
    cursor.conferir(1.0 + uinput_mouse.TRAVA_SEM_NOTICIA_S + 0.1)
    assert _botao(cursor) == [1, 0], "o controle caiu e o clique ficou preso"


def _toque(*dedos: tuple[int, int]) -> TouchState:
    pontos = tuple(
        PontoDeToque(slot=i, x=x, y=y, identidade=10 + i) for i, (x, y) in enumerate(dedos))
    x, y = dedos[0]
    return TouchState(touching=True, x=x, y=y, largura=1920, altura=942, pontos=pontos)


def test_o_aplicar_o_toque_entrega_o_ajuste_ao_cursor(
        _uinput_que_grava: types.ModuleType) -> None:
    leituras: list[Any] = []

    class _Hub:
        def toque_da_peca(self, uniq: str) -> Any:
            return leituras.pop(0)

    def _andar(botoes: frozenset[str]) -> int:
        store = SimpleNamespace()
        rot.definir_ativo(store, rot.montar(ProfileMovimentoConfig(toque="cursor")))
        uinput_mouse.definir_ajuste_ativo(
            store, _ajuste(precisao_botao="cross", precisao=25))
        cursor = _cursor()
        daemon = SimpleNamespace(
            _ipc_server=SimpleNamespace(_garantir_sensor_hub=lambda: _Hub()), store=store,
            _gamepad_device=None, _mouse_device=None, _cursor_do_toque=cursor)
        daemon._garantir_sensor_hub = MethodType(Daemon._garantir_sensor_hub, daemon)
        daemon._garantir_cursor_do_toque = MethodType(Daemon._garantir_cursor_do_toque, daemon)
        leituras[:] = [(_toque((200 + 100 * i, 400)), False) for i in range(6)]
        for _ in range(6):
            gp.aplicar_o_toque(
                daemon, rot.ativo(store), uniq=_P2, botoes=botoes, l2=0, r2=0)
        return abs(_soma(cursor, "REL_X"))

    solto = _andar(frozenset())
    apertado = _andar(frozenset({"cross"}))
    assert solto > 20, f"o dedo não andou sem o botão ({solto})"
    assert apertado == pytest.approx(solto * 0.25, abs=3), (
        f"a precisão de 25% não chegou ao toque: {apertado} contra {solto}")


def test_o_botao_do_cursor_nao_vira_tecla(monkeypatch: pytest.MonkeyPatch) -> None:

    store = SimpleNamespace()
    uinput_mouse.definir_ajuste_ativo(
        store, _ajuste(precisao_botao="l1", clique_travado="square"))
    recebidos: list[frozenset[str]] = []
    teclado = SimpleNamespace(dispatch=recebidos.append)
    daemon = SimpleNamespace(_keyboard_device=teclado, _mouse_device=object(), store=store,
                             _touchpad_reader=None)
    keyboard.dispatch_keyboard(daemon, frozenset({"l1", "square", "cross"}))  # type: ignore[arg-type]
    assert recebidos == [frozenset({"cross"})], recebidos
    daemon._mouse_device = None
    keyboard.dispatch_keyboard(daemon, frozenset({"l1", "square", "cross"}))  # type: ignore[arg-type]
    assert recebidos[-1] == frozenset({"l1", "square", "cross"})


JOGO = "steam_app_9902455"


AREA_DE_TRABALHO = "cosmic-files"


A_INTERFACE = "hefesto-dualsense4unix"


PRAZO_S = 5.0


class _Relogio:
    def __init__(self) -> None:
        self.agora = 1000.0

    def monotonic(self) -> float:
        return self.agora

    def passa(self, seg: float) -> None:
        self.agora += seg


@pytest.fixture
def relogio(monkeypatch: pytest.MonkeyPatch) -> _Relogio:
    falso = _Relogio()
    monkeypatch.setattr(lifecycle_mod, "time", SimpleNamespace(monotonic=falso.monotonic))
    return falso


@pytest.fixture
def _sem_jogos_de_janela(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.jogos_locais.jogos_de_janela_prontos", lambda: []
    )


def _foco(daemon: Daemon, classe: str | None) -> None:
    daemon.store.record_window_detect_read("x11", classe)


def _passa_e_segue(daemon: Daemon, relogio: _Relogio, seg: float) -> bool:
    relogio.passa(seg)
    return daemon.seguir_o_foco_no_toque()


def _fora_ate_virar(daemon: Daemon, relogio: _Relogio) -> bool:
    daemon.seguir_o_foco_no_toque()
    return _passa_e_segue(
        daemon, relogio, FOLGA_FORA_DO_JOGO_SEC + LEITURA_DO_FOCO_DA_SUPRESSAO_SEC
    )


@pytest.mark.usefixtures("_sem_jogos_de_janela")
def test_o_toque_nasce_do_pad_e_a_area_de_trabalho_o_leva_ao_computador(
    relogio: _Relogio,
) -> None:
    daemon = Daemon(controller=FakeController())
    assert daemon._toque_do_computador is False
    _foco(daemon, AREA_DE_TRABALHO)
    assert _fora_ate_virar(daemon, relogio) is True
    _foco(daemon, JOGO)
    assert _passa_e_segue(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC) is False


@pytest.mark.usefixtures("_sem_jogos_de_janela")
@pytest.mark.parametrize("fora", [AREA_DE_TRABALHO, A_INTERFACE, "firefox"])
def test_qualquer_janela_fora_do_jogo_leva_o_toque_ao_computador(
    relogio: _Relogio, fora: str
) -> None:
    daemon = Daemon(controller=FakeController())
    _foco(daemon, fora)
    assert _fora_ate_virar(daemon, relogio) is True


@pytest.mark.usefixtures("_sem_jogos_de_janela")
def test_o_pisca_do_alt_tab_nao_leva_o_toque(relogio: _Relogio) -> None:
    daemon = Daemon(controller=FakeController())
    _foco(daemon, AREA_DE_TRABALHO)
    daemon.seguir_o_foco_no_toque()
    assert _passa_e_segue(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC) is False
    _foco(daemon, JOGO)
    _passa_e_segue(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC)
    _foco(daemon, AREA_DE_TRABALHO)
    assert _passa_e_segue(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC) is False
    assert daemon._toque_do_computador is False


@pytest.mark.usefixtures("_sem_jogos_de_janela")
@pytest.mark.parametrize("cega", [None, "unknown"])
def test_sem_leitura_do_foco_o_toque_fica_como_esta(relogio: _Relogio, cega: str | None) -> None:
    daemon = Daemon(controller=FakeController())
    _foco(daemon, AREA_DE_TRABALHO)
    _fora_ate_virar(daemon, relogio)
    daemon.store.record_window_detect_read("x11", cega, reason="sem_foco")
    assert _passa_e_segue(daemon, relogio, 5.0) is True
    assert _passa_e_segue(daemon, relogio, 5.0) is True

    outro = Daemon(controller=FakeController())
    outro.store.record_window_detect_read("x11", cega, reason="sem_foco")
    assert _fora_ate_virar(outro, relogio) is False


@pytest.mark.usefixtures("_sem_jogos_de_janela")
def test_a_janela_do_cliente_da_steam_nao_toma_o_toque(relogio: _Relogio) -> None:
    daemon = Daemon(controller=FakeController())
    _foco(daemon, "steam")
    assert _fora_ate_virar(daemon, relogio) is True


class _Leitor:
    ponteiro_do_sistema = False

    def __init__(self) -> None:
        self.dedo = (0, 0)
        self.apertado = False

    def consume_motion(self) -> tuple[int, int]:
        dx, dy = self.dedo
        self.dedo = (0, 0)
        return dx, dy

    def regions_pressed(self) -> frozenset[str]:
        return frozenset({"touchpad_middle_press"}) if self.apertado else frozenset()


class _No:
    def __init__(self) -> None:
        self.eventos: list[tuple[str, int]] = []

    def emit(self, codigo: str, valor: int, syn: bool = True) -> None:
        self.eventos.append((codigo, valor))

    def syn(self) -> None:
        pass

    def destroy(self) -> None:
        pass

    def esquerdo(self) -> int:
        valores = [v for c, v in self.eventos if c == "BTN_LEFT"]
        return valores[-1] if valores else 0

    def andou(self) -> bool:
        return any(c in ("REL_X", "REL_Y") for c, _v in self.eventos)


class _Codigos:
    def __getattr__(self, nome: str) -> str:
        if nome.startswith(("KEY_", "BTN_", "REL_")):
            return nome
        raise AttributeError(nome)


async def _esperar(condicao: Callable[[], bool], o_que: str) -> None:
    limite = time.monotonic() + PRAZO_S
    while not condicao():
        if time.monotonic() >= limite:
            pytest.fail(f"em {PRAZO_S:.0f} s não aconteceu: {o_que}")
        await asyncio.sleep(0.01)


def _estados(n: int) -> list[ControllerState]:
    return [
        ControllerState(battery_pct=80, l2_raw=0, r2_raw=0, connected=True, transport="usb")
        for _ in range(n)
    ]


class _Mesa:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, *, com_leitor: bool = True) -> None:
        monkeypatch.setattr(lifecycle_mod, "INPUT_GRACE_SEC", 0.0)
        monkeypatch.setattr(lifecycle_mod, "FOLGA_FORA_DO_JOGO_SEC", 0.05)
        monkeypatch.setattr(lifecycle_mod, "LEITURA_DO_FOCO_DA_SUPRESSAO_SEC", 0.01)
        monkeypatch.setattr(session, "load_paused_state", lambda: False)
        self.pad = MagicMock()
        self.no = _No()
        self.leitor = _Leitor()
        self.daemon = Daemon(
            controller=FakeController(transport="usb", states=_estados(4000)),
            config=DaemonConfig(
                poll_hz=200,
                ipc_enabled=False,
                udp_enabled=False,
                autoswitch_enabled=False,
                mouse_emulation_enabled=False,
                keyboard_emulation_enabled=False,
            ),
        )
        self.com_leitor = com_leitor
        self.nos_criados = 0

        def _start(cursor: CursorDoToque) -> bool:
            cursor._device, cursor._uinput_mod = self.no, _Codigos()
            self.nos_criados += 1
            return True

        monkeypatch.setattr(CursorDoToque, "start", _start)
        monkeypatch.setattr(CursorDoToque, "stop", lambda cursor: setattr(cursor, "_device", None))
        monkeypatch.setattr(self.daemon, "_evdev_buttons_once", lambda: frozenset({"cross"}))
        monkeypatch.setattr(self.daemon, "_dispatch_gamepad_emulation", lambda *a, **k: None)
        self.tarefa: asyncio.Task[Any] | None = None

    def foco(self, classe: str | None) -> None:
        _foco(self.daemon, classe)

    def dedo(self, dx: int, dy: int) -> None:
        self.leitor.dedo = (dx, dy)

    async def __aenter__(self) -> _Mesa:
        self.tarefa = asyncio.create_task(self.daemon.run())
        await _esperar(lambda: self.daemon.store.counter("poll.tick") > 5, "o laço rodar")
        self.daemon._gamepad_device = self.pad
        if self.com_leitor:
            self.daemon._touchpad_reader = self.leitor
        return self

    async def __aexit__(self, *_: object) -> None:
        self.daemon.stop()
        assert self.tarefa is not None
        await self.tarefa


@pytest.mark.asyncio
async def test_fora_do_jogo_o_dedo_move_o_cursor_e_o_clique_clica(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _Mesa(monkeypatch) as mesa:
        mesa.foco(AREA_DE_TRABALHO)
        await _esperar(lambda: mesa.daemon._toque_do_computador, "o toque virar do computador")
        mesa.dedo(40, 25)
        await _esperar(mesa.no.andou, "toque.touchpad.cursor: o cursor andar")
        mesa.leitor.apertado = True
        await _esperar(lambda: mesa.no.esquerdo() == 1, "o clique apertar")
        mesa.leitor.apertado = False
        await _esperar(lambda: mesa.no.esquerdo() == 0, "o clique soltar")
        assert mesa.daemon._gamepad_device is mesa.pad


@pytest.mark.asyncio
async def test_com_o_jogo_em_foco_nada_vai_ao_mouse_e_o_clique_solta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _Mesa(monkeypatch) as mesa:
        mesa.foco(AREA_DE_TRABALHO)
        await _esperar(lambda: mesa.daemon._toque_do_computador, "o toque virar do computador")
        mesa.leitor.apertado = True
        await _esperar(lambda: mesa.no.esquerdo() == 1, "o clique apertar")
        mesa.foco(JOGO)
        await _esperar(lambda: mesa.no.esquerdo() == 0, "o clique soltar com o jogo em foco")
        assert mesa.daemon._toque_do_computador is False
        antes = len(mesa.no.eventos)
        mesa.dedo(90, 90)
        await asyncio.sleep(0.15)
        assert len(mesa.no.eventos) == antes, "o dedo no jogo não chega ao mouse"
        assert mesa.leitor.dedo == (0, 0), "o movimento se perde, não acumula para depois"


@pytest.mark.asyncio
async def test_o_jogo_em_foco_desde_o_começo_deixa_o_toque_no_pad(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _Mesa(monkeypatch) as mesa:
        mesa.foco(JOGO)
        await asyncio.sleep(0.15)
        mesa.dedo(40, 25)
        mesa.leitor.apertado = True
        await asyncio.sleep(0.15)
        assert mesa.no.eventos == []


@pytest.mark.asyncio
async def test_so_o_touchpad_muda_de_dono_os_botoes_seguem_no_pad(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _Mesa(monkeypatch) as mesa:
        mesa.foco(AREA_DE_TRABALHO)
        await _esperar(lambda: mesa.daemon._toque_do_computador, "o toque virar do computador")
        await asyncio.sleep(0.15)
        assert mesa.no.eventos == [], "o cross do pad não vira clique do mouse"
        assert mesa.daemon._gamepad_device is mesa.pad


@pytest.mark.asyncio
async def test_sem_leitor_de_touchpad_o_toque_vira_e_o_no_nao_nasce(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _Mesa(monkeypatch, com_leitor=False) as mesa:
        mesa.foco(AREA_DE_TRABALHO)
        await _esperar(lambda: mesa.daemon.toque_do_computador, "o toque virar do computador")
        await asyncio.sleep(0.1)
        assert mesa.no.eventos == []
        assert mesa.nos_criados == 0


@pytest.mark.asyncio
async def test_o_nó_nasce_uma_vez_e_cai_com_o_pad_virtual(monkeypatch: pytest.MonkeyPatch) -> None:
    async with _Mesa(monkeypatch) as mesa:
        mesa.foco(AREA_DE_TRABALHO)
        await _esperar(lambda: mesa.daemon._toque_do_computador, "o toque virar do computador")
        mesa.leitor.apertado = True
        await _esperar(lambda: mesa.no.esquerdo() == 1, "o clique apertar")
        mesa.foco(JOGO)
        await _esperar(lambda: mesa.no.esquerdo() == 0, "o clique soltar")
        mesa.foco(AREA_DE_TRABALHO)
        await _esperar(lambda: mesa.no.esquerdo() == 1, "o clique apertar de novo")
        assert mesa.nos_criados == 1, "o alt-tab não recria o nó"
        mesa.daemon._gamepad_device = None
        await _esperar(lambda: mesa.daemon._cursor_do_desktop is None, "o nó cair com o pad")
        assert mesa.no.esquerdo() == 0
        assert mesa.daemon._toque_do_computador is False


@pytest.mark.asyncio
async def test_o_modo_jogo_ligado_pelo_gesto_cala_o_toque_do_computador(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _Mesa(monkeypatch) as mesa:
        mesa.daemon._emulation_suppressed = True
        mesa.foco(AREA_DE_TRABALHO)
        await asyncio.sleep(0.2)
        mesa.dedo(40, 25)
        mesa.leitor.apertado = True
        await asyncio.sleep(0.15)
        assert mesa.no.eventos == []
        assert mesa.daemon._toque_do_computador is False


@pytest.mark.asyncio
async def test_o_sistema_dono_do_cursor_o_no_nao_nasce_e_nada_dobra(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _Mesa(monkeypatch) as mesa:
        mesa.leitor.ponteiro_do_sistema = True
        mesa.foco(AREA_DE_TRABALHO)
        await _esperar(lambda: mesa.daemon._toque_do_computador, "o toque virar do computador")
        mesa.dedo(40, 25)
        mesa.leitor.apertado = True
        await asyncio.sleep(0.15)
        assert mesa.nos_criados == 0, "o sistema já move e clica: o nó próprio sobra"
        assert mesa.no.eventos == []


@pytest.mark.asyncio
async def test_pausado_o_toque_volta_ao_pad_e_o_clique_solta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _Mesa(monkeypatch) as mesa:
        mesa.foco(AREA_DE_TRABALHO)
        await _esperar(lambda: mesa.daemon.toque_do_computador, "o toque virar do computador")
        mesa.leitor.apertado = True
        await _esperar(lambda: mesa.no.esquerdo() == 1, "o clique apertar")
        mesa.daemon._paused = True
        await _esperar(lambda: not mesa.daemon.toque_do_computador, "o toque voltar ao pad")
        await _esperar(lambda: mesa.no.esquerdo() == 0, "o clique soltar na pausa")


@pytest.mark.usefixtures("_sem_jogos_de_janela")
def test_o_helper_do_desktop_nunca_levanta_e_nada_faz_sem_leitor() -> None:
    vazio = SimpleNamespace(_cursor_do_desktop=None, _touchpad_reader=None)
    mouse.dispatch_touchpad_no_desktop(vazio)
    mouse.soltar_o_touchpad_do_desktop(vazio, destruir=True)
    assert vazio._cursor_do_desktop is None
    quebrado = SimpleNamespace(_cursor_do_desktop=False, _touchpad_reader=SimpleNamespace())
    mouse.dispatch_touchpad_no_desktop(quebrado)


_PECAS = (
    ("aa:bb:cc:00:00:01", "usb"),
    ("aa:bb:cc:00:00:02", "bt"),
    ("aa:bb:cc:00:00:03", "usb"),
    ("aa:bb:cc:00:00:04", "bt"),
)


_UNIQS = tuple(u for u, _ in _PECAS)


class _LeitorDoHub:
    def __init__(self) -> None:
        self.grab_state = "off"

    def start(self) -> bool:
        return True

    def stop(self) -> None:
        self.grab_state = "off"

    def touch_state(self) -> Any:
        return SimpleNamespace(touching=False, pontos=())

    def regions_pressed(self) -> frozenset[str]:
        return frozenset()

    def set_grab(self, querido: bool) -> bool:
        self.grab_state = "held" if querido else "off"
        return True


class _Handler(IpcHandlersMixin):
    store: Any
    daemon: Any

    def __init__(self, daemon: Daemon) -> None:
        self.daemon = daemon
        self.store = daemon.store
        self._sensor_hub = None


class _MesaDoHub:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, *, nativo: bool = False) -> None:
        REGISTRO.limpar()
        self.leitores: dict[str, _LeitorDoHub] = {}
        mesa = self

        class _HubDaMesa(SensorHub):
            def __init__(self) -> None:
                super().__init__(
                    motion_factory=lambda uniq, node: SimpleNamespace(
                        start=lambda: True, stop=lambda: None
                    ),
                    touch_factory=mesa._novo_leitor,
                    gamepad_factory=lambda uniq, node: SimpleNamespace(
                        start=lambda: True, stop=lambda: None
                    ),
                    descobrir_motion=dict,
                    descobrir_touch=lambda: {u: Path(f"/dev/input/event-{u}") for u in _UNIQS},
                    descobrir_gamepad=dict,
                    auto_manutencao=False,
                )

        monkeypatch.setattr(sensor_hub_mod, "SensorHub", _HubDaMesa)
        self.daemon = Daemon(
            controller=FakeController(),
            config=DaemonConfig(gamepad_emulation_enabled=True, gamepad_flavor="dualsense"),
        )
        self.daemon._game_signal = SimpleNamespace(authority="game")
        monkeypatch.setattr(self.daemon, "is_native_mode", lambda: nativo)
        self.hub = _Handler(self.daemon)._garantir_sensor_hub()
        self.hub._watch = SimpleNamespace(poll=lambda: False)
        for uniq in _UNIQS:
            self.hub.leitura(uniq)

    def _novo_leitor(self, uniq: str, _node: Any) -> _LeitorDoHub:
        self.leitores[uniq] = _LeitorDoHub()
        return self.leitores[uniq]

    def segurados(self) -> set[str]:
        self.hub.reconciliar()
        return {u for u, leitor in self.leitores.items() if leitor.grab_state == "held"}


@pytest.fixture
def mesa_do_hub(monkeypatch: pytest.MonkeyPatch) -> Any:
    yield _MesaDoHub(monkeypatch)
    REGISTRO.limpar()


@pytest.mark.usefixtures("_sem_jogos_de_janela")
def test_fora_do_foco_do_jogo_o_hub_solta_o_touchpad_de_todos_ao_sistema(
    relogio: _Relogio, mesa_do_hub: _MesaDoHub
) -> None:
    mesa = mesa_do_hub
    _foco(mesa.daemon, JOGO)
    mesa.daemon.seguir_o_foco_no_toque()
    assert mesa.segurados() == set(_UNIQS), "com o jogo em foco o dedo vai ao jogo"
    relogio.passa(LEITURA_DO_FOCO_DA_SUPRESSAO_SEC)
    _foco(mesa.daemon, AREA_DE_TRABALHO)
    assert _fora_ate_virar(mesa.daemon, relogio) is True
    assert mesa.segurados() == set(), "fora do foco do jogo o touchpad segue agarrado"
    _foco(mesa.daemon, JOGO)
    _passa_e_segue(mesa.daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC)
    assert mesa.segurados() == set(_UNIQS), "a volta ao jogo não devolve o dedo ao jogo"


@pytest.mark.usefixtures("_sem_jogos_de_janela")
def test_o_pisca_do_alt_tab_nao_solta_o_touchpad(
    relogio: _Relogio, mesa_do_hub: _MesaDoHub
) -> None:
    mesa = mesa_do_hub
    _foco(mesa.daemon, AREA_DE_TRABALHO)
    _passa_e_segue(mesa.daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC)
    assert mesa.segurados() == set(_UNIQS)


@pytest.mark.usefixtures("_sem_jogos_de_janela")
def test_sem_foco_legivel_o_touchpad_segue_com_o_jogo(
    relogio: _Relogio, mesa_do_hub: _MesaDoHub
) -> None:
    mesa = mesa_do_hub
    mesa.daemon.store.record_window_detect_read("x11", None, reason="sem_foco")
    _fora_ate_virar(mesa.daemon, relogio)
    assert mesa.segurados() == set(_UNIQS)


@pytest.mark.usefixtures("_sem_jogos_de_janela")
def test_no_nativo_o_toque_segue_do_jogo_fora_do_foco(
    relogio: _Relogio, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _MesaDoHub(monkeypatch, nativo=True)
    try:
        _foco(mesa.daemon, AREA_DE_TRABALHO)
        _fora_ate_virar(mesa.daemon, relogio)
        assert mesa.segurados() == set(_UNIQS)
    finally:
        REGISTRO.limpar()


class _HubDaZona:
    def __init__(self) -> None:
        self.pedidos = 0

    def toque_da_peca(self, uniq: str) -> Any:
        from hefesto_dualsense4unix.core.evdev_reader import PontoDeToque, TouchState

        self.pedidos += 1
        ponto = PontoDeToque(slot=0, x=640, y=60, identidade=10)
        return TouchState(
            touching=True, x=640, y=60, largura=1920, altura=1080, pontos=(ponto,)
        ), False


@pytest.mark.usefixtures("_sem_jogos_de_janela")
@pytest.mark.parametrize("uniq", _UNIQS, ids=[f"p{n + 1}" for n in range(4)])
def test_fora_do_foco_do_jogo_a_rota_de_zonas_cede_o_touchpad(uniq: str) -> None:
    from hefesto_dualsense4unix.core import roteador_de_movimento as rot
    from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
    from hefesto_dualsense4unix.profiles.schema import ProfileMovimentoConfig

    store = SimpleNamespace()
    rot.definir_ativo(store, rot.montar(ProfileMovimentoConfig(toque="zonas")))
    hub = _HubDaZona()
    daemon = SimpleNamespace(
        store=store, _garantir_sensor_hub=lambda: hub, _cursor_do_toque=None,
        toque_do_computador=False,
    )
    no_jogo, _l2 = gp.aplicar_o_toque(
        daemon, rot.ativo(store), uniq=uniq, botoes=frozenset(), l2=0
    )
    assert "dpad_up" in no_jogo and hub.pedidos == 1
    daemon.toque_do_computador = True
    fora, _l2 = gp.aplicar_o_toque(daemon, rot.ativo(store), uniq=uniq, botoes=frozenset(), l2=0)
    assert fora == frozenset(), "fora do jogo o dedo virou botão do pad"
    assert hub.pedidos == 1, "fora do jogo a rota renovou o agarre do touchpad"


UM = "aabbcc000001"


OUTRO = "aabbcc000002"


def test_combo_nao_dispara_antes_do_buffer():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("next"))

    assert mgr.observe(["ps", "dpad_up"], now=0.0) is None
    assert fired == []

    assert mgr.observe(["ps", "dpad_up"], now=0.1) is None
    assert fired == []


def test_combo_dispara_apos_buffer():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("next"))

    mgr.observe(["ps", "dpad_up"], now=0.0)
    result = mgr.observe(["ps", "dpad_up"], now=0.2)
    assert result == "next"
    assert fired == ["next"]


def test_combo_so_dispara_uma_vez_enquanto_segurado():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("n"))
    mgr.observe(["ps", "dpad_up"], now=0.0)
    mgr.observe(["ps", "dpad_up"], now=0.2)
    mgr.observe(["ps", "dpad_up"], now=0.3)
    mgr.observe(["ps", "dpad_up"], now=0.5)
    assert fired == ["n"]


def test_combo_pode_redisparar_apos_release():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("n"))
    mgr.observe(["ps", "dpad_up"], now=0.0)
    mgr.observe(["ps", "dpad_up"], now=0.2)
    mgr.observe([], now=0.25)
    mgr.observe(["ps", "dpad_up"], now=0.3)
    mgr.observe(["ps", "dpad_up"], now=0.5)
    assert fired == ["n", "n"]


def test_combo_prev_separado():
    hits = {"next": 0, "prev": 0}
    mgr = HotkeyManager(
        on_next=lambda: hits.__setitem__("next", hits["next"] + 1),
        on_prev=lambda: hits.__setitem__("prev", hits["prev"] + 1),
    )
    mgr.observe(["ps", "dpad_down"], now=0.0)
    mgr.observe(["ps", "dpad_down"], now=0.2)
    assert hits == {"next": 0, "prev": 1}


def test_botao_solo_nao_dispara():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("n"))
    for t in (0.0, 0.1, 0.2, 0.3):
        mgr.observe(["ps"], now=t)
    assert fired == []


def _ao_jogo(mgr: HotkeyManager | None, botoes: frozenset[str]) -> frozenset[str]:
    return sem_o_gesto_do_ps(SimpleNamespace(_hotkey_manager=mgr), UM, botoes)


def test_sem_gerente_de_atalhos_o_jogo_recebe_tudo():
    botoes = frozenset({"ps", "dpad_up"})
    assert _ao_jogo(None, botoes) is botoes


def test_o_combo_cala_o_direcional_e_deixa_o_ps():
    assert _ao_jogo(HotkeyManager(), frozenset({"ps", "dpad_up"})) == {"ps"}


def test_botao_solo_chega_ao_jogo_intacto():
    botoes = frozenset({"cross"})
    assert _ao_jogo(HotkeyManager(), botoes) is botoes


def test_passthrough_in_emulation_entrega_o_combo_ao_jogo():
    mgr = HotkeyManager(config=HotkeyConfig(passthrough_in_emulation=True))
    assert _ao_jogo(mgr, frozenset({"ps", "dpad_up"})) == {"ps", "dpad_up"}


def test_config_customizado():
    mgr = HotkeyManager(
        config=HotkeyConfig(buffer_ms=50, next_profile=("l1", "r1"))
    )
    fired = []
    mgr.on_next = lambda: fired.append("n")
    mgr.observe(["l1", "r1"], now=0.0)
    mgr.observe(["l1", "r1"], now=0.08)
    assert fired == ["n"]


def test_default_buffer_configuracao():
    assert DEFAULT_BUFFER_MS == 150
    cfg = HotkeyConfig()
    assert cfg.buffer_ms == 150


def test_o_ps_de_um_e_o_r3_de_outro_nao_sao_um_combo():
    fired = []
    mgr = HotkeyManager(on_next_bridge=lambda: fired.append("ponte"))
    for t in (0.0, 0.2, 0.4):
        mgr.observe(["ps"], now=t, de=UM)
        mgr.observe(["r3"], now=t, de=OUTRO)
    assert fired == []


def test_o_mesmo_combo_em_dois_controles_dispara_nos_dois():
    fired = []
    mgr = HotkeyManager(on_next_bridge=lambda: fired.append(quem_faz_o_gesto()))
    for t in (0.0, 0.2, 0.4):
        mgr.observe(["ps", "r3"], now=t, de=UM)
        mgr.observe(["ps", "r3"], now=t, de=OUTRO)
    assert fired == [UM, OUTRO], "entrada.combo.ponte"


def test_o_ato_sabe_de_quem_e_o_gesto_e_fora_dele_ninguem():
    vistos = []
    mgr = HotkeyManager(on_ps_solo=lambda: vistos.append(quem_faz_o_gesto()))
    mgr.observe(["ps"], now=0.0, de=OUTRO)
    mgr.observe([], now=0.1, de=OUTRO)
    assert vistos == [OUTRO]
    assert quem_faz_o_gesto() is None


def test_o_ato_que_e_tarefa_leva_o_controle_que_fez_o_gesto():
    vistos = []

    async def _ato():
        await asyncio.sleep(0)
        vistos.append(quem_faz_o_gesto())

    async def _laco():
        mgr = HotkeyManager(on_next_mask=_ato)
        mgr.observe(["ps", "l3"], now=0.0, de=OUTRO)
        mgr.observe(["ps", "l3"], now=0.2, de=OUTRO)
        mgr.observe(["ps"], now=0.2, de=UM)
        for _ in range(3):
            await asyncio.sleep(0)

    asyncio.run(_laco())
    assert vistos == [OUTRO]


def test_o_aperto_de_quem_saiu_e_esquecido():
    fired = []
    mgr = HotkeyManager(on_ps_solo=lambda: fired.append("ps_solo"))
    mgr.observe(["ps"], now=0.0, de=OUTRO)
    mgr.soltar_quem_saiu([UM])
    mgr.observe([], now=0.1, de=OUTRO)
    assert fired == []


def test_sem_de_o_aperto_e_o_de_sempre():
    fired = []
    mgr = HotkeyManager(on_next_bridge=lambda: fired.append(quem_faz_o_gesto()))
    mgr.observe(["ps", "r3"], now=0.0)
    mgr.observe(["ps", "r3"], now=0.2)
    assert fired == [None]


def _o_toque(mgr: HotkeyManager, botao: str, *, ps_antes: float, toque_ms: int, de: str = UM,
             passo: float = 0.02) -> float:
    t = 0.0
    while t < ps_antes:
        mgr.observe(["ps"], now=t, de=de)
        t += passo
    fim = t + toque_ms / 1000
    while t < fim - 1e-9:
        mgr.observe(["ps", botao], now=t, de=de)
        t += passo
    mgr.observe(["ps"], now=t, de=de)
    mgr.observe([], now=t + passo, de=de)
    return t


@pytest.mark.parametrize("toque_ms", [20, 60, 100, 140])
def test_o_toque_curto_com_o_ps_segurado_troca(toque_ms):
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("n"), on_ps_solo=lambda: fired.append("solo"))
    _o_toque(mgr, "dpad_up", ps_antes=0.4, toque_ms=toque_ms)
    assert fired == ["n"], f"toque de {toque_ms} ms com o PS segurado: {fired}"


def test_o_toque_curto_com_o_ps_segurado_dispara_so_uma_vez_e_o_ps_nao_abre_a_steam():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("n"), on_ps_solo=lambda: fired.append("solo"))
    _o_toque(mgr, "dpad_up", ps_antes=0.4, toque_ms=140)
    assert fired == ["n"]


@pytest.mark.parametrize("toque_ms", [20, 60, 100, 140])
def test_os_dois_que_chegam_juntos_seguem_amortecidos(toque_ms):
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("n"))
    _o_toque(mgr, "dpad_up", ps_antes=0.0, toque_ms=toque_ms)
    assert fired == [], f"os dois juntos por {toque_ms} ms dispararam: {fired}"


def test_o_ps_segurado_por_menos_que_o_buffer_ainda_amortece():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append("n"))
    _o_toque(mgr, "dpad_up", ps_antes=0.1, toque_ms=60)
    assert fired == []


def test_o_ps_de_um_controle_nao_adianta_o_acorde_de_outro():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append(quem_faz_o_gesto()))
    for t in (0.0, 0.2, 0.4):
        mgr.observe(["ps"], now=t, de=UM)
    mgr.observe(["dpad_up"], now=0.4, de=OUTRO)
    mgr.observe(["ps", "dpad_up"], now=0.42, de=OUTRO)
    mgr.observe([], now=0.46, de=OUTRO)
    assert fired == []


def test_o_toque_curto_troca_nos_dois_controles_cada_um_com_o_seu_ps():
    fired = []
    mgr = HotkeyManager(on_next=lambda: fired.append(quem_faz_o_gesto()))
    for de in (UM, OUTRO):
        _o_toque(mgr, "dpad_up", ps_antes=0.4, toque_ms=60, de=de)
    assert fired == [UM, OUTRO]


TERCEIRO = "aabbcc000003"


QUARTO = "aabbcc000004"


TIQUE = 1 / 60


class _Saidas:
    def __init__(self) -> None:
        self.de: list[str | None] = []
        self.solos = 0

    def saida(self) -> None:
        self.de.append(quem_faz_o_gesto())

    def solo(self) -> None:
        self.solos += 1


def _gerente(saidas: _Saidas, **campos) -> HotkeyManager:
    return HotkeyManager(on_saida=saidas.saida, on_ps_solo=saidas.solo, on_next=lambda: None,
                         on_next_bridge=lambda: None, on_modo_jogo=lambda: None, **campos)


def _segurar(mgr: HotkeyManager, s: float, *, de: str = UM, t: float = 0.0,
             solto_antes: bool = True, parceiro: tuple[str, float, float] | None = None,
             ) -> tuple[float, list[str | None]]:
    if solto_antes:
        mgr.observe([], now=t, de=de)
        t += TIQUE
    inicio, eventos = t, []
    while t - inicio < s - 1e-9:
        botoes = ["ps"]
        if parceiro is not None and parceiro[1] <= t - inicio < parceiro[2]:
            botoes.append(parceiro[0])
        eventos.append(mgr.observe(botoes, now=t, de=de))
        t += TIQUE
    mgr.observe([], now=t, de=de)
    return t, eventos


@pytest.mark.parametrize("segura_s", [2.05, 3.0, 4.9])
@pytest.mark.parametrize("teto_ms", [700, 0], ids=["teto-de-fabrica", "teto-zero"])
def test_o_ps_solto_entre_2_s_e_o_desligar_do_radio_sai_uma_vez_e_nao_abre_a_steam(
        teto_ms, segura_s):
    saidas = _Saidas()
    mgr = _gerente(saidas, config=HotkeyConfig(ps_toque_curto_teto_ms=teto_ms))
    _, eventos = _segurar(mgr, segura_s)
    assert "ps_saida" not in eventos, "a saída disparou com o PS ainda apertado"
    assert saidas.de == [UM], saidas.de
    assert saidas.solos == 0, "a soltura da saída abriu a Steam"


def test_o_ps_segurado_ate_o_radio_desligar_o_controle_nao_pausa():
    saidas = _Saidas()
    mgr = _gerente(saidas)
    mgr.observe([], now=0.0, de=UM)
    t = TIQUE
    while t < 5.06:
        assert mgr.observe(["ps"], now=t, de=UM) != "ps_saida", t
        t += TIQUE
    mgr.soltar_quem_saiu([])
    assert saidas.de == [], "o controle que se desligou pausou o mouse e o teclado"
    _segurar(mgr, 5.06, t=10.0)
    assert saidas.de == [], "a soltura depois do desligar pausou"


@pytest.mark.parametrize(("segura_s", "solos"), [(0.3, 1), (0.72, 0), (1.2, 0), (1.9, 0)])
def test_as_faixas_vizinhas_do_ps_seguem_como_eram(segura_s, solos):
    saidas = _Saidas()
    mgr = _gerente(saidas, config=HotkeyConfig(ps_toque_curto_teto_ms=700))
    _segurar(mgr, segura_s)
    assert (saidas.de, saidas.solos) == ([], solos)


@pytest.mark.parametrize("parceiro", ["dpad_up", "r3", "options", "cross"])
def test_o_acorde_ou_outro_botao_no_mesmo_aperto_cancela_a_saida(parceiro):
    saidas = _Saidas()
    mgr = _gerente(saidas)
    _segurar(mgr, 3.0, parceiro=(parceiro, 0.4, 0.8))
    assert saidas.de == [], f"PS + {parceiro} e o PS segurado: {saidas.de}"
    _segurar(mgr, 2.2, t=10.0)
    assert saidas.de == [UM], "o aperto seguinte, sozinho, não saiu"


def test_o_ps_que_chega_apertado_nao_sai_ate_ser_visto_solto():
    saidas = _Saidas()
    mgr = _gerente(saidas)
    t, _ = _segurar(mgr, 3.0, solto_antes=False)
    assert saidas.de == [], "o PS que já chegou apertado saiu"
    _segurar(mgr, 2.2, t=t + TIQUE)
    assert saidas.de == [UM]


def test_a_mao_que_nao_veio_de_leitura_nao_arma_a_saida():
    saidas = _Saidas()
    mgr = _gerente(saidas)
    mgr.observe([], now=0.0, de=UM, lido=False)
    _segurar(mgr, 3.0, t=TIQUE, solto_antes=False)
    assert saidas.de == []
    mgr.observe([], now=5.0, de=UM)
    mgr.soltar_quem_saiu([])
    _segurar(mgr, 3.0, t=6.0, solto_antes=False)
    assert saidas.de == [], "o controle que voltou com o PS apertado saiu"


def test_o_toque_com_o_ps_travado_nao_dispara_a_saida():
    saidas = _Saidas()
    mgr = _gerente(saidas, ps_travado_de=lambda _de: 3000)
    t, _ = _segurar(mgr, 0.1)
    while t < 4.0:
        t += TIQUE
        mgr.observe([], now=t, de=UM)
    assert saidas.de == []
    assert saidas.solos == 1, "a janela fechou sem o PS sozinho"


def test_cada_controle_tem_o_proprio_prazo_e_o_ato_sabe_de_quem_e():
    saidas = _Saidas()
    mgr = _gerente(saidas)
    quatro = (UM, OUTRO, TERCEIRO, QUARTO)
    for de in quatro:
        mgr.observe([], now=0.0, de=de)
    t = TIQUE
    while t < 1.2:
        for de in (UM, OUTRO):
            mgr.observe(["ps"], now=t, de=de)
        t += TIQUE
    for de in (UM, OUTRO):
        mgr.observe([], now=t, de=de)
    assert saidas.de == []
    inicio = t + TIQUE
    t = inicio
    while t - inicio < 2.2:
        for de in quatro:
            mgr.observe(["ps"], now=t, de=de)
        t += TIQUE
    for de in quatro:
        mgr.observe([], now=t, de=de)
    assert saidas.de == list(quatro), saidas.de


def test_os_tempos_do_ps_se_cobram_entre_si():
    from hefesto_dualsense4unix.integrations.hotkey_daemon import (
        DEFAULT_PS_SAIDA_MS,
        DEFAULT_PS_TOQUE_CURTO_TETO_MS,
        PS_DESLIGA_PELO_RADIO_MS,
    )

    prazo = HotkeyConfig().ps_saida_ms
    assert prazo == DEFAULT_PS_SAIDA_MS
    assert DEFAULT_PS_TOQUE_CURTO_TETO_MS < prazo <= PS_DESLIGA_PELO_RADIO_MS - 2000
    for longo_ms in FAIXA_DO_LONGO_MS:
        mgr = HotkeyManager(prazo_do_longo_s=lambda _de, ms=longo_ms: ms / 1000)
        no_ps = mgr.prazo_do_atalho_s("ps", UM) * 1000
        assert DEFAULT_PS_TOQUE_CURTO_TETO_MS <= no_ps < prazo, (longo_ms, no_ps)


def test_o_prazo_zero_desliga_a_saida():
    saidas = _Saidas()
    mgr = _gerente(saidas, config=HotkeyConfig(ps_saida_ms=0))
    _segurar(mgr, 3.0)
    assert saidas.de == []


LONGO = "Aperto longo"


CURTO = "Aperto curto"


class _Gestos:

    def __init__(self) -> None:
        self.feitos: list[tuple[str, str | None, str, bool]] = []

    def saida(self) -> None:
        self.feitos.append(("saida", quem_faz_o_gesto(), "", False))

    def solo(self) -> None:
        self.feitos.append(("steam", quem_faz_o_gesto(), "", False))

    def atalho(self, de: str | None, mod: str, *, so_desligar: bool = False) -> None:
        self.feitos.append(("atalho", de, mod, so_desligar))

    def de(self, ato: str) -> list[tuple[str, str | None, str, bool]]:
        return [f for f in self.feitos if f[0] == ato]


def _com_atalho(gestos: _Gestos, mapa: dict | None = None, *, longo_s: float = 0.5,
                **campos) -> HotkeyManager:
    atalhos = {("ps", LONGO): "autoclique"} if mapa is None else mapa
    return HotkeyManager(
        on_saida=gestos.saida, on_ps_solo=gestos.solo, on_next=lambda: None,
        atalhos_das_extensoes=lambda: atalhos, on_atalho_da_extensao=gestos.atalho,
        prazo_do_longo_s=lambda _de: longo_s, **campos)


def _apertar(mgr: HotkeyManager, botao: str, s: float, *, de: str = UM, t: float = 0.0,
             solto_antes: bool = True, parceiro: tuple[str, float, float] | None = None,
             ) -> tuple[float, dict[str, float]]:
    if solto_antes:
        mgr.observe([], now=t, de=de)
        t += TIQUE
    inicio, quando = t, {}
    while t - inicio < s - 1e-9:
        botoes = [botao]
        if parceiro is not None and parceiro[1] <= t - inicio < parceiro[2]:
            botoes.append(parceiro[0])
        evento = mgr.observe(botoes, now=t, de=de)
        if evento:
            quando.setdefault(evento, t - inicio)
        t += TIQUE
    evento = mgr.observe([], now=t, de=de)
    if evento:
        quando.setdefault(evento, t - inicio)
    return t, quando


@pytest.mark.parametrize(("longo_s", "prazo_s"), [(0.5, 0.7), (0.8, 0.8)])
def test_o_ps_segurado_dispara_o_atalho_uma_vez_no_prazo_e_nao_abre_a_steam(longo_s, prazo_s):
    gestos = _Gestos()
    mgr = _com_atalho(gestos, longo_s=longo_s)
    _, quando = _apertar(mgr, "ps", 1.0)
    assert gestos.de("atalho") == [("atalho", UM, "autoclique", False)], gestos.feitos
    assert prazo_s <= quando["atalho_da_extensao"] < prazo_s + TIQUE + 1e-9, quando
    assert gestos.de("steam") == [] and gestos.de("saida") == [], gestos.feitos


def test_o_toque_curto_do_ps_segue_abrindo_a_steam_com_o_atalho_gravado():
    gestos = _Gestos()
    mgr = _com_atalho(gestos)
    _apertar(mgr, "ps", 0.3)
    assert [f[0] for f in gestos.feitos] == ["steam"]


def test_a_saida_vence_o_atalho_do_mesmo_aperto_e_a_extensao_termina_desligada():
    gestos = _Gestos()
    mgr = _com_atalho(gestos)
    _apertar(mgr, "ps", 2.5)
    assert gestos.feitos == [
        ("atalho", UM, "autoclique", False),
        ("saida", UM, "", False),
        ("atalho", UM, "autoclique", True),
    ], gestos.feitos


def test_sem_atalho_disparado_a_saida_nao_mexe_na_extensao():
    gestos = _Gestos()
    mgr = _com_atalho(gestos)
    _apertar(mgr, "ps", 2.5, parceiro=("cross", 0.2, 0.3))
    assert gestos.feitos == [], "o outro botão cancela o atalho e a saída do aperto"
    gestos = _Gestos()
    mgr = _com_atalho(gestos, mapa={("create", LONGO): "autoclique"})
    _apertar(mgr, "ps", 2.5)
    assert gestos.feitos == [("saida", UM, "", False)], gestos.feitos


@pytest.mark.parametrize("parceiro", ["cross", "dpad_up", "r3"])
def test_outro_botao_ou_o_acorde_no_mesmo_aperto_cancela_o_atalho(parceiro):
    gestos = _Gestos()
    mgr = _com_atalho(gestos)
    _apertar(mgr, "ps", 1.2, parceiro=(parceiro, 0.2, 0.4))
    assert gestos.de("atalho") == [], f"PS + {parceiro}: {gestos.feitos}"
    _apertar(mgr, "ps", 1.0, t=5.0)
    assert len(gestos.de("atalho")) == 1, "o aperto seguinte, sozinho, não disparou"


def test_o_ps_que_chega_apertado_nao_dispara_o_atalho_ate_ser_visto_solto():
    gestos = _Gestos()
    mgr = _com_atalho(gestos)
    t, _ = _apertar(mgr, "ps", 1.2, solto_antes=False)
    assert gestos.feitos == []
    _apertar(mgr, "ps", 1.0, t=t + TIQUE)
    assert len(gestos.de("atalho")) == 1


def test_a_mao_que_nao_veio_de_leitura_nao_arma_o_atalho():
    gestos = _Gestos()
    mgr = _com_atalho(gestos, mapa={("create", LONGO): "autoclique"})
    mgr.observe([], now=0.0, de=UM, lido=False)
    _apertar(mgr, "create", 1.0, t=TIQUE, solto_antes=False)
    assert gestos.feitos == []


def test_quatro_controles_cada_um_com_o_proprio_aperto_do_atalho():
    gestos = _Gestos()
    mgr = _com_atalho(gestos)
    quatro = (UM, OUTRO, TERCEIRO, QUARTO)
    for de in quatro:
        mgr.observe([], now=0.0, de=de)
    t = TIQUE
    while t < 0.6:
        for de in (UM, OUTRO):
            mgr.observe(["ps"], now=t, de=de)
        t += TIQUE
    for de in (UM, OUTRO):
        mgr.observe([], now=t, de=de)
    assert gestos.de("atalho") == [], "600 ms em dois controles somaram"
    gestos.feitos.clear()
    inicio = t = t + TIQUE
    while t - inicio < 1.0:
        for de in quatro:
            mgr.observe(["ps"], now=t, de=de)
        t += TIQUE
    for de in quatro:
        mgr.observe([], now=t, de=de)
    assert [f[1] for f in gestos.de("atalho")] == list(quatro), gestos.feitos
    assert gestos.de("steam") == []


def test_o_atalho_noutro_botao_dispara_no_longo_e_no_curto():
    gestos = _Gestos()
    mgr = _com_atalho(gestos, mapa={("create", LONGO): "a", ("l2", CURTO): "b"})
    _, quando = _apertar(mgr, "create", 0.8)
    assert gestos.de("atalho") == [("atalho", UM, "a", False)]
    assert 0.5 <= quando["atalho_da_extensao"] < 0.5 + TIQUE + 1e-9
    _, quando = _apertar(mgr, "l2_btn", 0.2, t=2.0)
    assert gestos.de("atalho")[1:] == [("atalho", UM, "b", False)]
    assert quando["atalho_da_extensao"] >= 0.2 - 1e-9, "o curto disparou antes da soltura"
    _apertar(mgr, "l2_btn", 0.8, t=4.0)
    assert len(gestos.de("atalho")) == 2, "o curto segurado além do prazo disparou"


def test_o_ps_so_aceita_o_aperto_longo():
    gestos = _Gestos()
    mgr = _com_atalho(gestos, mapa={("ps", CURTO): "a"})
    _apertar(mgr, "ps", 0.3)
    assert [f[0] for f in gestos.feitos] == ["steam"]


def test_o_botao_que_solta_e_volta_no_meio_do_aperto_cancela_o_atalho():
    gestos = _Gestos()
    mgr = _com_atalho(gestos, mapa={("create", LONGO): "a"})
    mgr.observe(["cross"], now=0.0, de=UM)
    t = TIQUE
    while t < 1.0:
        cross = [] if 0.2 <= t < 0.3 else ["cross"]
        mgr.observe(["create", *cross], now=t, de=UM)
        t += TIQUE
    mgr.observe([], now=t, de=UM)
    assert gestos.feitos == [], gestos.feitos


def test_o_ps_segurado_alem_do_desligar_do_radio_deixa_a_extensao_desligada():
    gestos = _Gestos()
    mgr = _com_atalho(gestos)
    _apertar(mgr, "ps", 5.5)
    assert gestos.feitos == [
        ("atalho", UM, "autoclique", False),
        ("atalho", UM, "autoclique", True),
    ], gestos.feitos
    gestos = _Gestos()
    mgr = _com_atalho(gestos)
    _apertar(mgr, "ps", 1.8)
    assert gestos.feitos == [("atalho", UM, "autoclique", False)], (
        "abaixo do prazo da saída o atalho fica como deixou")


P1 = "aa:bb:cc:00:00:01"


P2 = "aa:bb:cc:00:00:02"


P3 = "aa:bb:cc:00:00:03"


P4 = "aa:bb:cc:00:00:04"


QUATRO = (P1, P2, P3, P4)


IDS = ("p1", "p2", "p3", "p4")


BP = dono.NOME_DO_TECLADO


class _Ev:
    def __init__(self, nome: str) -> None:
        self.nome = nome


class _Uinput(types.ModuleType):

    def __init__(self) -> None:
        super().__init__("uinput")
        self.saiu: list[tuple[str, str, int]] = []

    def __getattr__(self, nome: str) -> Any:
        if nome.startswith(("KEY_", "BTN_", "REL_", "ABS_")):
            return _Ev(nome)
        raise AttributeError(nome)

    def Device(self, caps: Any, name: str = "", **_: Any) -> Any:  # noqa: N802
        mod = self

        class _Dev:
            def emit(self, ev: Any, valor: int, syn: bool = True) -> None:
                mod.saiu.append((name, getattr(ev, "nome", str(ev)), valor))

            def syn(self) -> None:
                pass

            def destroy(self) -> None:
                pass

        return _Dev()


@pytest.fixture
def _o_daemon_de_cada_caso_sai_com_ele() -> Iterator[None]:
    yield
    gc.collect()


@pytest.fixture
def uinput(monkeypatch: pytest.MonkeyPatch) -> _Uinput:
    mod = _Uinput()
    monkeypatch.setitem(sys.modules, "uinput", mod)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.uinput_keyboard.fake_mode_enabled", lambda: False)
    return mod


def _estado_k5(transporte: Literal["usb", "bt"]) -> ControllerState:
    return ControllerState(
        battery_pct=80, connected=True, transport=transporte, l2_raw=0, r2_raw=0)


def _parado() -> dict[str, int]:
    return {"lx": 128, "ly": 128, "rx": 128, "ry": 128, "l2_raw": 0, "r2_raw": 0}


class _MesaK5:

    def __init__(
        self, monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, *,
        transporte: Literal["usb", "bt"] = "usb",
        mouse: bool = True, na_steam: str = NA_STEAM_BIG_PICTURE, janela: str = "steam",
        ligado: bool = True,
    ) -> None:
        self.aperta: dict[str, set[str]] = {u: set() for u in QUATRO}
        self.na_mesa: list[str] = list(QUATRO)
        self.uinput = uinput
        monkeypatch.setattr("hefesto_dualsense4unix.daemon.lifecycle.INPUT_GRACE_SEC", 0.0)
        mesa = self

        class _Snap:
            @property
            def buttons_pressed(self) -> list[str]:
                return sorted(mesa.aperta[P1])

        fc = FakeController(transport=transporte,
                            states=[_estado_k5(transporte)])
        evdev = MagicMock()
        evdev.is_available.return_value = True
        evdev.snapshot.side_effect = lambda: _Snap()
        fc._evdev = evdev  # type: ignore[attr-defined]
        fc.primary_uniq = P1  # type: ignore[attr-defined]
        fc.alvos_conectados = lambda: {  # type: ignore[attr-defined]
            f"/dev/hidraw{i}": u for i, u in enumerate(mesa.na_mesa)}
        self.daemon = Daemon(
            controller=fc,
            config=DaemonConfig(
                poll_hz=1000, ipc_enabled=False, udp_enabled=False,
                autoswitch_enabled=False, mouse_emulation_enabled=mouse,
                keyboard_emulation_enabled=False,
            ),
        )
        self.daemon.store.record_window_detect_read("x11", janela)
        self.daemon._big_picture = dono.BigPicture(ligado=ligado, na_steam=na_steam)
        self.teclado = UinputKeyboardDevice()
        assert self.teclado.start()
        self.daemon._keyboard_device = self.teclado
        if mouse:
            from hefesto_dualsense4unix.integrations.uinput_mouse import UinputMouseDevice

            self.daemon._mouse_device = UinputMouseDevice(poll_hz=1000)
            assert self.daemon._mouse_device.start()
        monkeypatch.setattr(
            "hefesto_dualsense4unix.daemon.subsystems.poll._snapshots_do_coop", lambda d: {})
        monkeypatch.setattr(
            "hefesto_dualsense4unix.daemon.subsystems.poll._sentados_no_coop",
            lambda d: frozenset())
        monkeypatch.setattr(
            "hefesto_dualsense4unix.daemon.subsystems.poll._entradas_do_hub",
            lambda d: lambda uniq: {"buttons": sorted(mesa.aperta[uniq]), **_parado()})
        self._tarefa: asyncio.Task[Any] | None = None

    async def __aenter__(self) -> _MesaK5:
        self._tarefa = asyncio.create_task(self.daemon.run())
        prazo = time.monotonic() + 10.0
        while self.daemon._reconnect_task is None and time.monotonic() < prazo:
            await asyncio.sleep(0.005)
        assert self.daemon._reconnect_task is not None
        await self.passam_tiques(3)
        self.uinput.saiu.clear()
        return self

    async def __aexit__(self, *_: object) -> None:
        self.daemon.stop()
        assert self._tarefa is not None
        await self._tarefa

    async def passam_tiques(self, n: int = 4) -> None:
        conta, prazo = self.daemon.store.counter, time.monotonic() + 5.0
        tique, volta = conta("poll.tick") + n, conta("poll.volta_do_aperto") + n
        while conta("poll.tick") < tique or (
                self.daemon._retrato_da_navegacao and conta("poll.volta_do_aperto") < volta):
            assert time.monotonic() < prazo, "a entrega não andou"
            await asyncio.sleep(0.005)

    async def aperta_e_solta(self, quem: str, botao: str) -> None:
        self.aperta[quem] = {botao}
        await self.passam_tiques()
        self.aperta[quem] = set()
        await self.passam_tiques()

    def do_big_picture(self) -> list[tuple[str, int]]:
        return [(ev, v) for nome, ev, v in self.uinput.saiu if nome == BP]

    def do_computador(self) -> list[tuple[str, int]]:
        return [(ev, v) for nome, ev, v in self.uinput.saiu if nome != BP]


GESTOS = ("cross", "circle", "dpad_down")


TECLA = {"cross": "KEY_ENTER", "circle": "KEY_ESC", "dpad_down": "KEY_DOWN"}


@pytest.mark.asyncio
@pytest.mark.parametrize("mouse", [True, False], ids=["com-mouse", "sem-mouse"])
@pytest.mark.parametrize("transporte", ["usb", "bt"])
@pytest.mark.parametrize("quem", QUATRO, ids=IDS)
async def test_1_a_cruz_confirma_o_circulo_volta_e_a_seta_anda_um_passo(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str,
    transporte: Literal["usb", "bt"], mouse: bool,
) -> None:
    async with _MesaK5(monkeypatch, uinput, transporte=transporte, mouse=mouse) as mesa:
        for botao in GESTOS:
            mesa.uinput.saiu.clear()
            await mesa.aperta_e_solta(quem, botao)
            assert mesa.do_big_picture() == [(TECLA[botao], 1), (TECLA[botao], 0)], (
                f"o {botao} do {quem} deu {mesa.do_big_picture()} no Big Picture")
            assert mesa.do_computador() == [], (
                f"o {botao} do {quem} saiu também no computador: {mesa.do_computador()}")


@pytest.mark.asyncio
async def test_1_dois_controles_ao_mesmo_tempo_somam_e_soltam_cada_um(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput,
) -> None:
    async with _MesaK5(monkeypatch, uinput) as mesa:
        mesa.aperta[P2] = {"cross"}
        await mesa.passam_tiques()
        mesa.aperta[P4] = {"cross"}
        await mesa.passam_tiques()
        mesa.aperta[P2] = set()
        await mesa.passam_tiques()
        assert ("KEY_ENTER", 0) not in mesa.do_big_picture(), (
            "o P2 soltou o Enter que o P4 ainda segura")
        mesa.aperta[P4] = set()
        await mesa.passam_tiques()
        assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 0)


@pytest.mark.asyncio
@pytest.mark.parametrize("quem", (P2, P3, P4), ids=IDS[1:])
async def test_2_o_controle_que_sai_com_a_cruz_apertada_solta_e_o_que_volta_entrega(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str,
) -> None:
    async with _MesaK5(monkeypatch, uinput) as mesa:
        mesa.aperta[quem] = {"cross"}
        await mesa.passam_tiques()
        assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 1)
        mesa.na_mesa.remove(quem)
        mesa.daemon.store.record_window_detect_read("x11", "firefox")
        await mesa.passam_tiques(3)
        assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 0), (
            f"o {quem} saiu e o Enter dele ficou preso")
        mesa.daemon.store.record_window_detect_read("x11", "steam")
        mesa.na_mesa.append(quem)
        mesa.uinput.saiu.clear()
        await mesa.passam_tiques()
        assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 1), f"o {quem} voltou e não confirma"
        mesa.aperta[quem] = set()
        await mesa.passam_tiques()
        assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 0)


async def _o_que_o_computador_recebe(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str, **mesa_kw: Any,
) -> tuple[list[tuple[str, int]], list[tuple[str, int]]]:
    async with _MesaK5(monkeypatch, uinput, **mesa_kw) as mesa:
        for botao in GESTOS:
            await mesa.aperta_e_solta(quem, botao)
        return mesa.do_big_picture(), mesa.do_computador()


@pytest.mark.asyncio
@pytest.mark.parametrize("quem", QUATRO, ids=IDS)
async def test_3_com_a_steam_atras_o_mouse_e_o_teclado_seguem_como_hoje(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str,
) -> None:
    bp, computador = await _o_que_o_computador_recebe(
        monkeypatch, uinput, quem, janela="firefox")
    _, de_hoje = await _o_que_o_computador_recebe(
        monkeypatch, uinput, quem, janela="firefox", ligado=False)
    assert bp == []
    assert computador == de_hoje and computador, f"com a Steam atrás o {quem} mudou no mouse"


@pytest.mark.asyncio
@pytest.mark.parametrize("quem", QUATRO, ids=IDS)
async def test_4_no_steam_padrao_nenhum_controle_entrega_tecla_ao_big_picture(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str,
) -> None:
    bp, computador = await _o_que_o_computador_recebe(
        monkeypatch, uinput, quem, na_steam=NA_STEAM_PADRAO)
    _, de_hoje = await _o_que_o_computador_recebe(monkeypatch, uinput, quem, ligado=False)
    assert bp == [], f"no Steam padrão o {quem} entregou tecla ao Big Picture"
    assert computador == de_hoje and computador


@pytest.mark.asyncio
@pytest.mark.parametrize("sem_leitor", ["suspensa-sem-teclado", "pad-de-pe-sem-tabela"])
@pytest.mark.parametrize("quem", (P2, P3, P4), ids=IDS[1:])
async def test_6_sem_mouse_teclado_nem_tabela_que_os_leia_os_outros_entregam(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str, sem_leitor: str,
) -> None:
    mesa = _MesaK5(monkeypatch, uinput)
    if sem_leitor == "suspensa-sem-teclado":
        mesa.daemon._emulation_suppressed = True
        mesa.daemon._keyboard_device = None
    else:
        mesa.daemon._gamepad_device = MagicMock()
        sem_pad: Any = lambda state, buttons_pressed: None  # noqa: E731
        mesa.daemon._dispatch_gamepad_emulation = sem_pad  # type: ignore[method-assign]
    async with mesa:
        await mesa.aperta_e_solta(quem, "cross")
        assert mesa.do_big_picture() == [("KEY_ENTER", 1), ("KEY_ENTER", 0)], (
            f"{sem_leitor}: a Cruz do {quem} deu {mesa.do_big_picture()} no Big Picture")


@pytest.mark.usefixtures("_o_daemon_de_cada_caso_sai_com_ele")
def test_5_a_leitura_unica_passa_pelo_gancho_antes_do_modo_do_botao() -> None:
    fonte = inspect.getsource(sub_mouse._maos_dos_outros)
    assert "levar_o_big_picture" in fonte or "_ao_big_picture" in fonte


@pytest.mark.asyncio
@pytest.mark.parametrize("transporte", ["usb", "bt"])
@pytest.mark.parametrize("quem", (P2, P3, P4), ids=IDS[1:])
async def test_7_com_o_servico_pausado_os_outros_soltam_e_calam(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str,
    transporte: Literal["usb", "bt"],
) -> None:
    async with _MesaK5(monkeypatch, uinput, transporte=transporte) as mesa:
        mesa.aperta[quem] = {"cross"}
        await mesa.passam_tiques()
        assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 1)
        mesa.daemon._paused = True
        await mesa.passam_tiques()
        assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 0), (
            f"pausado, o Enter do {quem} ficou preso")
        mesa.aperta[quem] = set()
        await mesa.passam_tiques()
        mesa.uinput.saiu.clear()
        for botao in GESTOS:
            await mesa.aperta_e_solta(quem, botao)
        assert mesa.do_big_picture() == [], (
            f"pausado, o {quem} deu {mesa.do_big_picture()} no Big Picture")


@pytest.mark.asyncio
@pytest.mark.parametrize("quem", (P2, P3, P4), ids=IDS[1:])
async def test_8_com_o_modo_acessivel_valendo_os_outros_soltam_e_calam(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str,
) -> None:
    from hefesto_dualsense4unix.core import acessivel

    pedido = acessivel.ler({acessivel.CAMPO_MAO: "direita", "ate_ms": 2000}, cps_maximo=20)
    assert pedido is not None
    try:
        async with _MesaK5(monkeypatch, uinput) as mesa:
            mesa.aperta[quem] = {"cross"}
            await mesa.passam_tiques()
            assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 1)
            acessivel.ACESSIVEL.pedir("ext-teste", pedido)
            await mesa.passam_tiques()
            assert acessivel.ACESSIVEL.vale() is not None
            assert mesa.do_big_picture()[-1] == ("KEY_ENTER", 0), (
                f"com o Modo acessível, o Enter do {quem} ficou preso")
            mesa.aperta[quem] = set()
            await mesa.passam_tiques()
            mesa.uinput.saiu.clear()
            acessivel.ACESSIVEL.pedir("ext-teste", pedido)
            await mesa.aperta_e_solta(quem, "cross")
            assert acessivel.ACESSIVEL.vale() is not None
            assert mesa.do_big_picture() == [], (
                f"com o Modo acessível, o {quem} deu {mesa.do_big_picture()} no Big Picture")
    finally:
        acessivel.ACESSIVEL.soltar()


@pytest.mark.asyncio
@pytest.mark.parametrize("quem", (P2, P3, P4), ids=IDS[1:])
async def test_9_quem_o_co_op_leva_pelo_pad_nao_entrega_de_novo_pela_leitura_dos_outros(
    monkeypatch: pytest.MonkeyPatch, uinput: _Uinput, quem: str,
) -> None:
    mesa = _MesaK5(monkeypatch, uinput)

    def _vivos(_: Any) -> dict[str, Any]:
        return {quem: types.SimpleNamespace(buttons_pressed=sorted(mesa.aperta[quem]),
                                            **_parado())}

    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.subsystems.poll._snapshots_do_coop", _vivos)
    mesa.daemon._gamepad_device = MagicMock()
    sem_pad: Any = lambda state, buttons_pressed: None  # noqa: E731
    mesa.daemon._dispatch_gamepad_emulation = sem_pad  # type: ignore[method-assign]
    async with mesa:
        await mesa.aperta_e_solta(quem, "cross")
        assert mesa.do_big_picture() == [], (
            f"o {quem} sentado no co-op deu {mesa.do_big_picture()} pela leitura dos outros")


INTERFACE = Path(hefesto_dualsense4unix.__file__).parent / "interface"


DEZ = ("01-jogar.html", "02-controles.html", "03-gatilhos.html", "04-iluminacao.html",
       "05-vibracao.html", "06-navegacao.html", "07-lancadores.html", "08-conexoes.html",
       "09-sistema.html", "10-perfis.html")


class _RelogioK6:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


def _interna(relogio: _RelogioK6, *, ligada: bool = True, foco: bool = True) -> dono_k6.NavegacaoInterna:
    n = dono_k6.NavegacaoInterna(ligada=ligada, tipo=dono_k6.TIPO_INTERNA, relogio=relogio)
    if foco:
        n.declarar_foco(True)
    return n


def _pacotes() -> Any:
    if str(INTERFACE) not in sys.path:
        sys.path.insert(0, str(INTERFACE))

    pacotes._carregar_tudo()
    return pacotes


class _PonteK6:
    def __init__(self, resposta: Any = None, *, cai: bool = False) -> None:
        self.chamadas: list[tuple[str, dict[str, Any]]] = []
        self._resposta = {"status": "ok"} if resposta is None else resposta
        self._cai = cai

    def resultado(self, metodo: str, **parametros: Any) -> Any:
        self.chamadas.append((metodo, parametros))
        if self._cai:
            raise RuntimeError("sem daemon")
        return self._resposta


def _contexto(pac: Any, **bloco_da_navegacao: Any) -> Any:
    estado: dict[str, Any] = {"active_profile": "Régua"}
    if bloco_da_navegacao:
        estado["navegacao"] = dict(bloco_da_navegacao)
    return pac.Contexto(state=estado, mesa=[], conectados=[], estados={})


def test_1_travada_com_o_foco_vivo_a_interna_nao_age_e_o_jogo_fica_com_tudo() -> None:
    relogio = _RelogioK6()
    interna = _interna(relogio, ligada=False)
    assert interna.foco_vivo() is True
    assert interna.age() is False
    botoes = frozenset({"cross", "r1", "l1", "dpad_down", "options", "l2_btn"})
    assert interna.roubar(botoes) == botoes, "travada, nenhum botão sai do jogo"
    assert interna.calar_o_alt_tab(botoes, mouse_ligado=True) == botoes
    assert interna.calar_o_alt_tab(botoes, mouse_ligado=False) == botoes


def test_2_travada_nenhum_toque_se_conta_de_nenhum_controle() -> None:
    interna = _interna(_RelogioK6(), ligada=False)
    interna.contar({P1: {"r1": 0}, P2: {"dpad_down": 0}})
    interna.contar({P1: {"r1": 9, "cross": 4}, P2: {"dpad_down": 7, "options": 2}})
    assert all(not any(t.values()) for t in interna.toques().values()), interna.toques()


def test_3_destravar_devolve_a_interna_e_a_trava_nao_deixa_toque_para_tras() -> None:
    interna = _interna(_RelogioK6(), ligada=False)
    interna.contar({P1: {"r1": 0}})
    interna.contar({P1: {"r1": 5}})
    interna.definir(ligada=True)
    assert interna.age() is True
    assert interna.roubar(frozenset({"r1", "l2_btn"})) == frozenset({"l2_btn"})
    interna.contar({P1: {"r1": 6}})
    assert interna.toques()[P1]["r1"] == 1, "os cinco toques de quando estava travada não voltam"


def _toq(**contas: int) -> dict[str, int]:
    return {k: contas.get(k, 0) for k in ("r1", "l1", "x", "o", "quadrado", "triangulo", "cima",
                                          "baixo", "esquerda", "direita", "start")}


PARADO = {"lx": 128, "ly": 128}


INCLINADO = {"lx": 128 + navj.LIMIAR_BRUTO_DO_ANALOGICO + 20, "ly": 128}


DEDO = {"touchpad": {"touching": True, "x": 960, "y": 540, "width": 1920, "height": 1080}}


class _Janela:
    def __init__(self, *uniqs: str) -> None:
        self.relogio = _RelogioK6()
        self.n = navj.Navegador(relogio=self.relogio)
        self.contas = {u: _toq() for u in uniqs}
        self.n.atos(pagina=DEZ[1], dez=DEZ, toques=self.contas, ativa=True,
                    inputs={u: PARADO for u in uniqs})

    def tique(self, *, apertos: dict[str, dict[str, int]] | None = None,
              inputs: dict[str, dict[str, Any]] | None = None, ativa: bool = True,
              sem: frozenset[str] = frozenset(), mais: float = 0.1) -> list[navj.Ato]:
        self.relogio.agora += mais
        for uniq, botoes in (apertos or {}).items():
            for nome, n in botoes.items():
                self.contas[uniq][nome] += n
        entradas = {u: PARADO for u in self.contas}
        entradas.update(inputs or {})
        toques = {u: dict(c) for u, c in self.contas.items()}
        return self.n.atos(pagina=DEZ[1], dez=DEZ, toques=toques, ativa=ativa, inputs=entradas,
                           sem_selecao=sem)


def _de(atos: list[navj.Ato]) -> set[str]:
    return {a.uniq for a in atos if a.uniq}


def test_4_dois_controles_tocando_juntos_so_um_navega() -> None:
    j = _Janela(P1, P2)
    vistos: list[navj.Ato] = []
    for _ in range(5):
        vistos += j.tique(apertos={P1: {"baixo": 1, "r1": 1}, P2: {"baixo": 1, "r1": 1}})
    assert _de(vistos) == {P1}, f"o segundo controle mexeu na janela junto com o primeiro: {vistos}"
    assert sum(a.tipo == "passo" for a in vistos) == 5
    idas = [a.pagina for a in vistos if a.tipo == "ir"]
    assert idas == [DEZ[2]] * 5, f"o R1 do segundo andou a aba junto (uma aba por R1): {idas}"


def test_5_quem_mexe_primeiro_fica_com_a_navegacao_seja_qual_for_a_ordem() -> None:
    j = _Janela(P1, P2, P3)
    j.tique(apertos={P3: {"x": 1}})
    atos = j.tique(apertos={P1: {"x": 1}, P2: {"x": 1}, P3: {"x": 1}})
    assert _de(atos) == {P3}, atos


def test_6_o_toque_do_outro_ignorado_nao_volta_quando_o_dono_larga() -> None:
    j = _Janela(P1, P2)
    j.tique(apertos={P1: {"baixo": 1}, P2: {"baixo": 3}})
    atos = j.tique(mais=navj.PRAZO_DO_DONO_S + 0.5)
    assert atos == [], f"o que o segundo tocou sem ser o dono voltou depois: {atos}"


def test_7_parado_por_alguns_segundos_o_dono_larga_e_o_outro_assume() -> None:
    j = _Janela(P1, P2)
    j.tique(apertos={P1: {"baixo": 1}})
    assert _de(j.tique(apertos={P2: {"baixo": 1}}, mais=navj.PRAZO_DO_DONO_S - 0.5)) == set(), (
        "antes do prazo o dono segue sendo o primeiro")
    atos = j.tique(apertos={P2: {"baixo": 1}}, mais=1.0)
    assert _de(atos) == {P2}, f"passado o prazo, o segundo controle assume: {atos}"


def test_8_cada_toque_do_dono_renova_o_prazo_dele() -> None:
    j = _Janela(P1, P2)
    vistos: list[navj.Ato] = []
    for _ in range(4):
        vistos += j.tique(apertos={P1: {"direita": 1}, P2: {"direita": 1}},
                          mais=navj.PRAZO_DO_DONO_S - 0.5)
    assert _de(vistos) == {P1}, vistos


def test_9_sem_a_janela_na_frente_o_dono_se_zera() -> None:
    j = _Janela(P1, P2)
    j.tique(apertos={P1: {"baixo": 1}})
    j.tique(apertos={P1: {"baixo": 1}, P2: {"baixo": 1}}, ativa=False)
    atos = j.tique(apertos={P2: {"baixo": 1}})
    assert _de(atos) == {P2}, "voltou o foco, o primeiro a mexer é o dono de novo"


def test_10_um_controle_so_navega_como_antes() -> None:
    j = _Janela(P1)
    atos = j.tique(apertos={P1: {"cima": 2, "x": 1}})
    assert [a.tipo for a in atos] == ["passo", "passo", "x"], atos


def test_11_o_analogico_e_o_dedo_do_outro_nao_andam_a_selecao_do_dono() -> None:
    j = _Janela(P1, P2, P3)
    j.tique(apertos={P1: {"baixo": 1}})
    atos = j.tique(inputs={P2: INCLINADO, P3: DEDO})
    assert atos == [], f"o analógico ou o dedo de quem não é dono andou a seleção: {atos}"
    j.tique(mais=navj.PRAZO_DO_DONO_S + 0.5)
    atos = j.tique(inputs={P2: INCLINADO, P3: DEDO})
    assert _de(atos) == {P2}, f"livre, o primeiro que mexe (o analógico do P2) assume: {atos}"


def test_12_quem_navega_pelo_analogico_ou_pelo_dedo_e_dono_e_segura_os_botoes_dos_outros() -> None:
    for como in (INCLINADO, DEDO):
        j = _Janela(P1, P2)
        assert _de(j.tique(inputs={P2: como})) == {P2}
        atos = j.tique(apertos={P1: {"baixo": 1, "x": 1, "r1": 1}}, inputs={P2: como})
        assert P1 not in _de(atos) and not any(a.tipo == "ir" for a in atos), (
            f"com o P2 navegando por {como}, o P1 mexeu na janela: {atos}")


def test_13_o_start_de_qualquer_controle_guarda_e_nao_toma_a_navegacao() -> None:
    j = _Janela(P1, P2)
    j.tique(apertos={P1: {"baixo": 1}})
    atos = j.tique(apertos={P2: {"start": 1}})
    assert navj.Ato("salvar") in atos, "o Start de quem não navega deixou de guardar (22/10)"
    atos = j.tique(apertos={P1: {"baixo": 1}})
    assert _de(atos) == {P1}, "o Start do P2 tomou a navegação do P1"


def test_14_o_dono_que_sai_libera_a_navegacao_na_hora() -> None:
    j = _Janela(P1, P2)
    j.tique(apertos={P1: {"baixo": 1}})
    del j.contas[P1]
    atos = j.n.atos(pagina=DEZ[1], dez=DEZ, toques={P2: _toq(baixo=1)}, ativa=True,
                    inputs={P2: PARADO})
    assert _de(atos) == {P2}, f"o dono saiu e o outro esperou o prazo: {atos}"


@pytest.mark.parametrize("quem", [P1, P2, P3, P4])
def test_15_de_p1_a_p4_qualquer_um_pode_ser_o_dono(quem: str) -> None:
    todos = (P1, P2, P3, P4)
    j = _Janela(*todos)
    j.tique(apertos={quem: {"baixo": 1}})
    atos = j.tique(apertos={u: {"baixo": 1} for u in todos}, inputs={u: INCLINADO for u in todos})
    assert _de(atos) == {quem}, atos


def test_16_quem_navega_o_pc_com_o_mouse_anda_a_aba_mas_o_cursor_dele_nao_toma_a_vez() -> None:
    j = _Janela(P1, P2)
    atos = j.tique(inputs={P1: INCLINADO}, sem=frozenset({P1}))
    assert atos == []
    atos = j.tique(apertos={P2: {"baixo": 1}}, inputs={P1: INCLINADO}, sem=frozenset({P1}))
    assert _de(atos) == {P2}, atos


def test_17_o_daemon_conta_os_toques_de_todos_e_a_regra_nao_mexe_na_ligada() -> None:
    interna = _interna(_RelogioK6())
    interna.contar({P1: {}, P2: {}})
    interna.contar({P1: {"r1": 1}, P2: {"r1": 1}})
    assert interna.toques()[P1]["r1"] == 1 and interna.toques()[P2]["r1"] == 1
    assert interna.bloco() == {"interna_ligada": True, "tipo": dono_k6.TIPO_INTERNA, "foco": True,
                               "interna": True, "uso_geral": True}


def test_18_o_definir_grava_a_ligada_no_mesmo_arquivo_e_o_tipo_nao_muda() -> None:
    interna = _interna(_RelogioK6(), ligada=True)
    interna.definir(ligada=False)
    assert session.load_navegacao_interna() == (False, dono_k6.TIPO_INTERNA)
    interna.definir(ligada=True)
    assert session.load_navegacao_interna() == (True, dono_k6.TIPO_INTERNA)


def test_19_o_gesto_pede_o_contrario_do_que_a_tela_mostra() -> None:
    pac = _pacotes()
    travar = pac.gesto_da_pagina("01-jogar.html", "travar-navegacao")
    assert travar is not None, "a moldura de toda aba atende o gesto"
    ponte = _PonteK6()
    travar(_contexto(pac, interna_ligada=True, tipo="interna"), {}, ponte)
    assert ponte.chamadas == [("navegacao.interna.set", {"ligada": False, "origin": "manual"})]
    ponte = _PonteK6()
    travar(_contexto(pac, interna_ligada=False, tipo="interna"), {}, ponte)
    assert ponte.chamadas == [("navegacao.interna.set", {"ligada": True, "origin": "manual"})]


def test_20_o_gesto_e_o_mesmo_em_todas_as_dez_abas() -> None:
    pac = _pacotes()
    atendentes = {inspect.unwrap(g)
                  for g in (pac.gesto_da_pagina(aba, "travar-navegacao") for aba in DEZ)}
    assert len(atendentes) == 1 and None not in atendentes, atendentes
    assert ("*", "travar-navegacao") in pac.GESTOS
    assert not any(p != "*" and g == "travar-navegacao" for p, g in pac.GESTOS)


def test_21_sem_o_bloco_do_daemon_o_gesto_recusa_em_vez_de_chutar() -> None:
    pac = _pacotes()
    travar = pac.gesto_da_pagina("06-navegacao.html", "travar-navegacao")
    ponte = _PonteK6()
    with pytest.raises(RuntimeError, match="não respondeu"):
        travar(_contexto(pac), {}, ponte)
    assert ponte.chamadas == []


def test_22_o_daemon_que_cai_ou_recusa_deixa_a_navegacao_como_estava() -> None:
    pac = _pacotes()
    travar = pac.gesto_da_pagina("06-navegacao.html", "travar-navegacao")
    ctx = _contexto(pac, interna_ligada=True, tipo="interna")
    with pytest.raises(RuntimeError, match="como estava"):
        travar(ctx, {}, _PonteK6(cai=True))
    with pytest.raises(RuntimeError, match="como estava"):
        travar(ctx, {}, _PonteK6({"status": "erro"}))


def test_23_o_gesto_declara_o_que_grava() -> None:
    pac = _pacotes()
    assert pac.GESTOS_QUE_MEXEM[("*", "travar-navegacao")] == "navegacao.interna.set"


def test_24_no_nativo_o_botao_segue_vivo_porque_a_interna_e_da_janela() -> None:
    pac = _pacotes()
    estado = {"active_profile": "Régua", "navegacao": {"interna_ligada": True}}
    for aba in DEZ:
        assert pac.camada.recusa_no_nativo(aba, "travar-navegacao", estado) is None, aba
    assert frozenset({"travar-navegacao"}) == pac.camada.GESTOS_DA_MOLDURA


def test_25_o_topo_pinta_o_botao_apertado_so_quando_o_daemon_diz_travada() -> None:
    pac = _pacotes()
    campo = "navegacao-travada"
    assert pac.topo(_contexto(pac, interna_ligada=False, tipo="interna"))[campo] == "true"
    assert pac.topo(_contexto(pac, interna_ligada=True, tipo="interna"))[campo] == "false"
    assert pac.topo(_contexto(pac))[campo] == "false", "sem o bloco do daemon, o botão fica solto"


_ATRASO_S = 0.0003


_VOLTAS = 120


class _NoK7:
    def __init__(self) -> None:
        self.eventos: list[tuple[int, str, int]] = []
        self.destruido = False
        self.escritas_depois_do_fim = 0

    def emit(self, ev: str, valor: int, syn: bool = True) -> None:
        if self.destruido:
            self.escritas_depois_do_fim += 1
            raise OSError("nó fechado")
        time.sleep(_ATRASO_S)
        self.eventos.append((threading.get_ident(), ev, valor))
        if syn:
            self.syn()

    def syn(self) -> None:
        if self.destruido:
            self.escritas_depois_do_fim += 1
            raise OSError("nó fechado")
        time.sleep(_ATRASO_S)
        self.eventos.append((threading.get_ident(), "SYN", 0))

    def destroy(self) -> None:
        self.destruido = True


@pytest.fixture
def no(monkeypatch: pytest.MonkeyPatch) -> _NoK7:
    criado = _NoK7()
    mod = SimpleNamespace(
        Device=lambda *_a, **_k: criado,
        REL_X="REL_X", REL_Y="REL_Y", REL_WHEEL="REL_WHEEL", REL_HWHEEL="REL_HWHEEL",
        BTN_LEFT="BTN_LEFT", BTN_RIGHT="BTN_RIGHT", BTN_MIDDLE="BTN_MIDDLE",
        KEY_UP="KEY_UP", KEY_DOWN="KEY_DOWN", KEY_LEFT="KEY_LEFT", KEY_RIGHT="KEY_RIGHT",
        KEY_ENTER="KEY_ENTER", KEY_ESC="KEY_ESC",
    )
    monkeypatch.setitem(sys.modules, "uinput", mod)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.uinput_keyboard.fake_mode_enabled", lambda: False)
    return criado


def _reports(no: _NoK7) -> list[list[tuple[int, str, int]]]:
    reports: list[list[tuple[int, str, int]]] = []
    atual: list[tuple[int, str, int]] = []
    for evento in no.eventos:
        if evento[1] == "SYN":
            reports.append(atual)
            atual = []
        else:
            atual.append(evento)
    assert not atual, "escrita sem o `syn` que fecha o report"
    return reports


def _dois_fios(*alvos: Any) -> list[BaseException]:
    erros: list[BaseException] = []

    def corpo(alvo: Any) -> None:
        try:
            alvo()
        except BaseException as exc:
            erros.append(exc)

    fios = [threading.Thread(target=corpo, args=(alvo,)) for alvo in alvos]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join(30)
        assert not fio.is_alive()
    return erros


def _um_fio_por_report(no: _NoK7) -> None:
    reports = _reports(no)
    assert reports, "nada foi escrito"
    misturados = [r for r in reports if len({fio for fio, _e, _v in r}) > 1]
    assert not misturados, f"{len(misturados)} reports misturam dois fios: {misturados[0]}"


def _mexer_por_dois(no: _NoK7, entrada: Any, laco: Any) -> None:
    erros = _dois_fios(*(lambda alvo=alvo: [alvo(i) for i in range(_VOLTAS)]
                         for alvo in (entrada, laco)))
    assert erros == [], erros
    _um_fio_por_report(no)


def test_o_cursor_do_toque_mexido_por_dois_fios_nao_mistura_o_report(no: _NoK7) -> None:
    cursor = CursorDoToque()
    assert cursor.start()

    _mexer_por_dois(
        no, lambda i: cursor.mover(1.0 + (i % 3), 1.0, peca="p1", agora=float(i)),
        lambda i: cursor.clicar("p1", i % 2 == 0, agora=float(i)))


def test_o_giro_do_fio_da_entrada_e_o_tique_do_laco_nao_misturam_o_report_do_mouse(
    no: _NoK7,
) -> None:
    mouse = UinputMouseDevice()
    assert mouse.start()

    _mexer_por_dois(
        no, lambda i: mouse.emit_gyro_move(2.0, 2.0, now=float(i)),
        lambda i: mouse.dispatch(lx=255, ly=255, rx=128, ry=128, l2=0, r2=0, now=float(i),
                                 buttons=frozenset({"cross"} if i % 2 == 0 else ())))


NO_TECLADO: dict[str, Any] = {
    "volta": lambda t: t.dispatch(frozenset({"cross"})),
    "soltar": lambda t: t.dispatch(frozenset()),
    "perfil": lambda t: t.set_bindings({"cross": ("KEY_B",)}),
    "ps": lambda t: hotkey._digitar_o_ps(SimpleNamespace(_keyboard_device=t), "KEY_LEFTMETA"),
    "parar": lambda t: t.stop(),
}


@pytest.mark.parametrize(("quem", "porta"), [
    ("volta", "soltar"), ("volta", "perfil"), ("volta", "ps"), ("volta", "parar"), ("ps", "perfil")])
def test_quem_mexe_no_teclado_virtual_espera_quem_escreve(quem: str, porta: str, no: _NoK7) -> None:
    teclado = UinputKeyboardDevice(bindings={"cross": ("KEY_LEFTCTRL", "KEY_A")})
    assert teclado.start()
    fora = threading.Thread(target=NO_TECLADO[porta], args=(teclado,))
    emitir, esperou = teclado._emit_sequence_press, []

    def no_meio(botao: str) -> None:
        emitir(botao)
        if fora.ident is None:
            fora.start()
            fora.join(0.2)
            esperou.append(fora.is_alive())

    teclado._emit_sequence_press = no_meio  # type: ignore[method-assign]
    NO_TECLADO[quem](teclado)
    fora.join(5)
    assert esperou == [True], "outro fio entrou"
    assert no.escritas_depois_do_fim == 0
    assert porta != "perfil" or teclado.bindings == {"cross": ("KEY_B",)}
    _um_fio_por_report(no)


def test_o_analogico_anda_o_cursor_e_os_gatilhos_clicam(no: _NoK7) -> None:
    mouse = UinputMouseDevice()
    assert mouse.start()
    centro = {"lx": 128, "ly": 128, "rx": 128, "ry": 128}
    for agora, (l2, r2) in enumerate(((255, 0), (0, 255), (0, 0))):
        mouse.dispatch(**centro, l2=l2, r2=r2, buttons=frozenset(), now=1.0 + agora / 100)
    botoes = [(nome, valor) for _fio, nome, valor in no.eventos if nome.startswith("BTN_")]
    assert sorted(botoes) == [("BTN_LEFT", 0), ("BTN_LEFT", 1), ("BTN_RIGHT", 0),
                              ("BTN_RIGHT", 1)], f"entrada.emulacao_mouse.gatilhos: {botoes}"
    no.eventos.clear()
    for passo in range(5):
        mouse.dispatch(**{**centro, "lx": 255}, l2=0, r2=0, buttons=frozenset(),
                       now=1.1 + passo / 100)
    andou = [valor for _fio, nome, valor in no.eventos if nome == "REL_X"]
    assert andou and all(v > 0 for v in andou), f"entrada.emulacao_mouse.analogico: {andou}"
    mouse.stop()


def test_fechar_o_cursor_do_toque_no_meio_da_escrita_do_outro_fio_nao_escreve_no_no_fechado(
    no: _NoK7,
) -> None:
    cursor = CursorDoToque()
    assert cursor.start()

    def entrada() -> None:
        for i in range(_VOLTAS):
            cursor.mover(3.0, 3.0, agora=float(i))

    def laco() -> None:
        time.sleep(0.02)
        cursor.stop()

    erros = _dois_fios(entrada, laco)

    assert erros == [], f"o fio da entrada caiu com o nó fechado no meio: {erros!r}"
    assert no.destruido
    assert no.escritas_depois_do_fim == 0, "o nó fechado recebeu escrita do outro fio"


def test_fechar_o_mouse_no_meio_da_escrita_do_outro_fio_nao_escreve_no_no_fechado(
    no: _NoK7,
) -> None:
    mouse = UinputMouseDevice()
    assert mouse.start()

    def entrada() -> None:
        for i in range(_VOLTAS):
            mouse.emit_gyro_move(3.0, 3.0, now=float(i))

    def laco() -> None:
        time.sleep(0.02)
        mouse.stop()

    erros = _dois_fios(entrada, laco)

    assert erros == [], f"o fio da entrada caiu com o nó fechado no meio: {erros!r}"
    assert no.destruido
    assert no.escritas_depois_do_fim == 0, "o nó fechado recebeu escrita do outro fio"


MACS = [f"AA:BB:CC:00:00:0{n}" for n in (1, 2, 3, 4)]


def _provider(ranks: dict[str, int]) -> Any:
    def provider(uniq: str) -> Any:
        slot = ranks.get(uniq)
        return None if slot is None else bp._DesiredOutput(led=player_slot_color(slot))

    provider.numero_do_slot = ranks.get  # type: ignore[attr-defined]
    provider.uniqs_da_mesa = lambda: list(ranks)  # type: ignore[attr-defined]
    return provider


def _mesa_de_quatro(monkeypatch: pytest.MonkeyPatch) -> tuple[bp.PyDualSenseController, list[int]]:
    ctl = bp.PyDualSenseController()
    ctl._handles = dict.fromkeys(MACS)
    ctl.set_auto_output_provider(_provider({f"aabbcc00000{n}": n for n in (1, 2, 3, 4)}))
    ctl.set_game_authority_provider(lambda: "daemon")
    feitas: list[int] = []
    montar = ctl._mesa_de_cores_locked

    def contada(**kw: Any) -> Any:
        feitas.append(1)
        return montar(**kw)

    monkeypatch.setattr(ctl, "_mesa_de_cores_locked", contada)
    return ctl, feitas


def test_uma_leitura_da_mesa_monta_a_tabela_de_cores_uma_vez(
        monkeypatch: pytest.MonkeyPatch) -> None:
    ctl, feitas = _mesa_de_quatro(monkeypatch)
    with ctl._io_lock:
        soltas = [ctl._merged_desired_for_key(k).led for k in MACS]
    assert len(feitas) == len(MACS)
    feitas.clear()
    with ctl._io_lock, ctl.uma_mesa_de_cores():
        juntas = [ctl._merged_desired_for_key(k).led for k in MACS]
        juntas += [ctl._merged_desired_for_key(k).led for k in MACS]
    assert juntas == soltas * 2
    assert len(feitas) <= 2, f"a mesa de quatro montou a tabela {len(feitas)} vezes numa leitura"
    contas: list[str] = []
    resolver = ctl._auto_output_provider
    monkeypatch.setattr(ctl, "_auto_output_provider", lambda u: contas.append(u) or resolver(u))
    with ctl._io_lock, ctl.uma_mesa_de_cores():
        assert [ctl._merged_desired_for_key(k).led for k in MACS * 2] == soltas * 2
    assert sorted(contas) == [f"aabbcc00000{n}" for n in (1, 2, 3, 4)]
    feitas.clear()
    ctl.reassert_resolved_outputs()
    assert len(feitas) <= 2


def _feito(valor: Any) -> Future[Any]:
    futuro: Future[Any] = Future()
    futuro.set_result(valor)
    return futuro


@pytest.mark.parametrize("leitura", [
    lambda c: c.reassert_resolved_outputs(),
    lambda c: c.reescrever_lightbar_por_hidraw(),
    lambda c: c.reafirmar_barra_e_numero([f"aabbcc00000{n}" for n in (1, 2, 3, 4)]),
    lambda c: c.restaurar_lightbar_do_perfil(),
], ids=["reassert", "gatilho_da_cor", "vigia_do_sequestro", "aviso_de_modo_devolve"])
def test_toda_leitura_das_quatro_luzes_monta_a_tabela_uma_vez(
        monkeypatch: pytest.MonkeyPatch, leitura: Any) -> None:
    ctl, feitas = _mesa_de_quatro(monkeypatch)
    ctl._handles = {k: SimpleNamespace(conType="BT") for k in MACS}
    monkeypatch.setattr(bp, "_barra_e_numero_na_vez", lambda *a, **k: (True, None, None))
    monkeypatch.setattr(ctl, "_repintar_a_luz_de_um", lambda *a, **k: None)
    monkeypatch.setattr(ctl, "_repintar_a_luz_de_um_em_futuro",
                        lambda *a, **k: _feito((True, None, None)))
    monkeypatch.setattr(ctl, "_write_partial_output", lambda *a, **k: True)
    leitura(ctl)
    assert 1 <= len(feitas) <= 2, (
        f"a leitura das quatro luzes montou a tabela de cores {len(feitas)} vezes")


def test_a_tabela_da_vez_morre_no_fim_e_nao_vaza_para_outro_fio(
        monkeypatch: pytest.MonkeyPatch) -> None:
    ctl, feitas = _mesa_de_quatro(monkeypatch)
    vistas: list[Any] = []
    with ctl._io_lock, ctl.uma_mesa_de_cores():
        ctl._merged_desired_for_key(MACS[0])
        ctl._desired_by_uniq["aabbcc000001"] = bp._DesiredOutput(led=(1, 2, 3))
        outro = threading.Thread(target=lambda: vistas.extend((
            ctl._resolvido_do_uniq("aabbcc000001").saida.led,
            ctl._cores_da_mesa_locked(incluir_coop=True))))
        outro.start()
        outro.join()
    assert (vistas[0], len(feitas)) == ((1, 2, 3), 2), "o outro fio leu a vez alheia"
    ctl._desired_by_uniq.clear()
    assert ctl._mesa_da_vez is None
    ctl.set_auto_output_provider(_provider({f"aabbcc00000{n}": 5 - n for n in (1, 2, 3, 4)}))
    with ctl._io_lock:
        assert ctl._merged_desired_for_key(MACS[0]).led == player_slot_color(4)


def test_o_pedido_inteiro_da_janela_le_a_mesa_numa_vez_so() -> None:
    ctl = bp.PyDualSenseController()
    dentro: list[Any] = []
    falso = SimpleNamespace(
        controller=ctl,
        _enriquecer_e_medir_o_ar_com_uma_mesa=lambda *a, **k: dentro.append(ctl._mesa_da_vez))
    ipc_handlers.IpcHandlersMixin._enriquecer_e_medir_o_ar(falso, {}, [], None)  # type: ignore[arg-type]
    assert dentro and dentro[0] is not None, "o enriquecimento roda fora da tabela de uma vez"
    assert ctl._mesa_da_vez is None
    sem_mesa = SimpleNamespace(
        controller=object(),
        _enriquecer_e_medir_o_ar_com_uma_mesa=lambda *a, **k: dentro.append("ok"))
    ipc_handlers.IpcHandlersMixin._enriquecer_e_medir_o_ar(sem_mesa, {}, [], None)  # type: ignore[arg-type]
    assert dentro[-1] == "ok"


@pytest.fixture
def pad() -> Iterator[tuple[UhidDualSense, list[bytes], list[int]]]:
    p = UhidDualSense(player=2, blueprint=None)
    p._fd = os.open(os.devnull, os.O_WRONLY)
    enviados: list[bytes] = []
    codificados: list[int] = []
    enviar, codificar = p.send_report, p._encode_body

    def gravar(report: bytes) -> bool:
        enviados.append(bytes(report))
        return enviar(report)

    def contar() -> bytearray:
        codificados.append(1)
        return codificar()

    p.send_report = gravar  # type: ignore[method-assign]
    p._encode_body = contar  # type: ignore[method-assign]
    try:
        yield p, enviados, codificados
    finally:
        os.close(p._fd)
        p._fd = None


def test_o_pad_parado_nao_recodifica_e_o_aperto_chega(
        pad: tuple[UhidDualSense, list[bytes], list[int]]) -> None:
    p, enviados, codificados = pad
    p.forward_buttons(frozenset({"cross"}))
    p.forward_buttons(frozenset({"cross"}))
    assert len(enviados) == 1
    codificados.clear()
    for _ in range(60):
        p.forward_buttons(frozenset({"cross"}))
    assert codificados == [], f"o pad parado recodificou o relato {len(codificados)} vezes"
    assert len(enviados) == 1
    apertados = frozenset({"circle", "dpad_up"})
    mudancas = (
        lambda: p.forward_buttons(frozenset()),
        lambda: p.forward_buttons(apertados),
        lambda: p.forward_battery(40, charging=True),
        lambda: p.forward_jack(0x01),
        lambda: p.forward_mic_button(True),
        lambda: p.forward_touchpad_click(True),
    )
    for n, mudar in enumerate(mudancas, start=2):
        p.forward_buttons(p._buttons)
        mudar()
        assert len(enviados) == n, f"a mudança {n - 1} de entrada deixou de virar relato"
    p._last_body = None
    p.forward_buttons(apertados)
    assert len(enviados) == len(mudancas) + 2, "o pad renascido não reenvia o estado"


def test_toda_entrada_do_relato_do_pad_entra_na_comparacao() -> None:
    def lidos(funcao: Any) -> set[str]:
        arvore = ast.parse(textwrap.dedent(inspect.getsource(funcao)))
        return {n.attr for n in ast.walk(arvore)
                if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                and n.value.id == "self" and not callable(getattr(UhidDualSense, n.attr, None))}

    arvore = ast.parse(textwrap.dedent(inspect.getsource(UhidDualSense._emit_if_changed)))
    chave = next(n.value for n in ast.walk(arvore) if isinstance(n, ast.Assign)
                 and any(isinstance(a, ast.Name) and a.id == "entrada" for a in n.targets))
    comparados = {n.attr for n in ast.walk(chave) if isinstance(n, ast.Attribute)}
    faltam = lidos(UhidDualSense._encode_body) - comparados
    assert not faltam, f"o relato do pad lê {sorted(faltam)} sem que a comparação o veja"


def test_norm_mac_guarda_o_endereco_ja_normalizado() -> None:
    sysfs_leds.norm_mac.cache_clear()
    for _ in range(60):
        assert sysfs_leds.norm_mac("AA:BB:CC:00:00:01") == "aabbcc000001"
    info = sysfs_leds.norm_mac.cache_info()
    assert info.misses == 1 and info.hits == 59, "o endereço igual foi normalizado de novo"
    assert sysfs_leds.norm_mac(None) is None and sysfs_leds.norm_mac("") is None


def _daemon(gestos: dict[str, Any] | None = None) -> Any:
    return SimpleNamespace(_maquina=mq.MaquinaConfig.model_validate({"gestos": gestos or {}}))


def test_a_tabela_dos_gestos_so_se_refaz_quando_a_maquina_ou_o_foco_mudam(
        monkeypatch: pytest.MonkeyPatch) -> None:
    feitas: list[int] = []
    ativos = ag.combos_ativos
    monkeypatch.setattr(ag, "combos_ativos", lambda m: feitas.append(1) or ativos(m))
    d = _daemon()
    primeira = hotkey._os_combos_da_maquina(d)
    for _ in range(60):
        assert hotkey._os_combos_da_maquina(d) == primeira
    assert len(feitas) == 1, f"a tabela dos gestos foi refeita {len(feitas)} vezes sem mudar nada"
    hotkey._os_combos_da_maquina(d).clear()
    assert hotkey._os_combos_da_maquina(d) == primeira, "quem chama estragou a tabela guardada"
    d._maquina = mq.MaquinaConfig.model_validate(
        {"gestos": {"ps_cima": {"faz": "nada", "removido": True}}})
    assert "ps_cima" not in hotkey._os_combos_da_maquina(d), "a máquina nova não chegou ao gesto"
    foco = {"vivo": False}
    monkeypatch.setattr(hotkey_nav(), "da_navegacao",
                        lambda _d: SimpleNamespace(foco_vivo=lambda: foco["vivo"]))
    sem_foco = hotkey._os_combos_da_maquina(d)
    foco["vivo"] = True
    com_foco = hotkey._os_combos_da_maquina(d)
    assert set(com_foco) - set(sem_foco) == {"ps_triangle"}


def hotkey_nav() -> Any:
    from hefesto_dualsense4unix.daemon.subsystems import navegacao_interna
    return navegacao_interna


def test_o_gerente_dos_atalhos_nao_refaz_os_combos_a_cada_relato() -> None:
    da_maquina = {"tabela": {"ps_cima": ("ps", "dpad_up")}}
    lidos: list[int] = []

    def combos() -> dict[str, tuple[str, ...]]:
        lidos.append(1)
        return da_maquina["tabela"]

    mgr = HotkeyManager(combos_da_maquina=combos)
    primeiro = mgr._combos_configurados()
    assert set(primeiro) == {"next"}
    assert mgr._combos_configurados() is not mgr._combos_configurados()
    feitos = mgr._combos_feitos
    for _ in range(60):
        assert mgr._combos_configurados() == primeiro
    assert mgr._combos_feitos is feitos, "os combos iguais foram refeitos a cada relato"
    da_maquina["tabela"] = {"ps_baixo": ("ps", "dpad_down")}
    assert set(mgr._combos_configurados()) == {"prev"}, (
        "a tabela nova da máquina não chegou ao gerente")
    da_maquina["tabela"] = {"ps_cima": ("ps", "dpad_up")}
    assert mgr._combos_configurados() == primeiro
    mgr.config.next_profile = ("ps", "cross")
    assert mgr._combos_configurados()["next"] == frozenset({"ps", "cross"}), (
        "o combo trocado na configuração ficou velho")
    assert len(lidos) > 60


APPID = 4242


EPOCH = 1


QUATRO_JOGOS = [
    ("ficticio03", "dualsense", True),
    ("jogo_ficticio_b", "dualsense", True),
    ("ficticio11", "dualsense", True),
    ("ficticio07", "dualsense", False),
]


class _FakeDevice:
    def __init__(self, flavor: str) -> None:
        self.flavor = flavor


class _FakeStore:
    def __init__(self) -> None:
        self.native_mode_active = False

    def bump(self, chave: str) -> None:
        pass


class _Daemon:
    def __init__(self, flavor: str) -> None:
        self.controller = SimpleNamespace()
        self.store = _FakeStore()
        self.display_authority = "game"
        self.config = SimpleNamespace(gamepad_caminho=None)
        self._mascara = flavor
        self._gamepad_device: Any = _FakeDevice(flavor)
        self.pedidos: list[tuple[bool, str | None, str, str | None]] = []
        self.outros: list[str] = []

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        return fn(*args)

    def set_native_mode(self, enabled: bool, *, origin: str, grava_o_modo: Any = False,
                        **_: Any) -> bool:
        self.outros.append("nativo" if enabled else "sai_do_nativo")
        self.store.native_mode_active = enabled
        if enabled:
            self._gamepad_device = None
        return enabled

    def escolher_o_modo_unico(self, modo: str, *, porta: Any) -> str:
        self.outros.append(modo)
        self.store.native_mode_active = False
        self._gamepad_device = _FakeDevice(modo)
        self.config.gamepad_flavor = modo
        self.config.gamepad_caminho = None
        return "aplicado"

    def set_gamepad_emulation(
        self,
        enabled: bool,
        flavor: str | None = None,
        *,
        origin: str = "manual",
        caminho: str | None = None,
        grava_o_modo: Any = False,
    ) -> bool:
        self.pedidos.append((enabled, flavor, origin, caminho))
        if enabled:
            self.config.gamepad_caminho = caminho or self.config.gamepad_caminho
            self._gamepad_device = _FakeDevice(flavor or self._mascara)
        else:
            self._gamepad_device = None
        return True

    def set_mouse_emulation(self, enabled: bool, *, origin: str = "profile") -> bool:
        return enabled

    def set_keyboard_emulation(self, enabled: bool) -> bool:
        return enabled

    def set_emulation_suppressed(self, value: bool | None = None) -> bool:
        return bool(value)


@pytest.fixture
def _sem_relogio(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hk, "PULSO_SEG", 0.0)


@pytest.fixture
def _appid_fixo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hk, "_appid_do_jogo_da_vez", lambda _d: APPID)
    lista: set[str] = set()
    monkeypatch.setattr(hk, "_o_jogo_na_lista_do_steam_input",
                        lambda appid: appid is not None and str(appid) in lista)

    def _segue(_daemon: Any, appid: Any, alvo: str) -> None:
        if appid is not None:
            (lista.add if alvo == hk.MODO_STEAM_INPUT else lista.discard)(str(appid))

    monkeypatch.setattr(hk, "_a_steam_segue_o_modo", _segue)


def _abrir_como_no_lancamento(daemon: _Daemon, flavor: str, *, carimbo: bool) -> None:
    if carimbo:
        return
    pt.comecar(
        daemon,
        appid=APPID,
        epoch=EPOCH,
        ponte_do_perfil=pe.Ponte(pe.KIND_GAMEPAD, flavor),
        confirmada=None,
        jogo_vivo=True,
        agora=0.0,
    )


async def _apertar_k9(daemon: _Daemon, vezes: int) -> list[str]:
    cb = hk.build_next_bridge_callback(daemon)  # type: ignore[arg-type]
    saida = []
    for _ in range(vezes):
        await cb()
        saida.append(hk.modo_da_barra(daemon, APPID))  # type: ignore[arg-type]
    return saida


@pytest.mark.usefixtures("_sem_relogio")
@pytest.mark.usefixtures("_appid_fixo")
class TestOGestoSeComportaIgual:
    @pytest.mark.asyncio
    async def test_as_quatro_sequencias_convergem(self) -> None:
        sequencias: dict[str, list[str]] = {}
        for nome, flavor, carimbo in QUATRO_JOGOS:
            d = _Daemon(flavor)
            _abrir_como_no_lancamento(d, flavor, carimbo=carimbo)
            sequencias[nome] = await _apertar_k9(d, 6)

        esperado = ["xbox", "mouse_teclado", "nativo", "steam_input", "nintendo", "dualsense"]
        assert sequencias["ficticio07"] == esperado, (
            "o jogo SEM carimbo divergiu — é o defeito que se chamou de "
            f"gambiarra. Sequências: {sequencias}"
        )
        assert len(set(map(tuple, sequencias.values()))) == 1, (
            "o gesto se comportou diferente conforme o jogo tivesse carimbo: "
            f"{sequencias}"
        )

    @pytest.mark.asyncio
    async def test_nenhum_aperto_e_comido(self) -> None:
        for nome, flavor, carimbo in QUATRO_JOGOS:
            d = _Daemon(flavor)
            _abrir_como_no_lancamento(d, flavor, carimbo=carimbo)
            await _apertar_k9(d, 6)
            trocas = len(d.pedidos) + len(d.outros)
            assert trocas == 6, f"{nome}: {trocas} trocas em 6 apertos — aperto(s) comido(s)"


@pytest.mark.usefixtures("_sem_relogio")
@pytest.mark.usefixtures("_appid_fixo")
class TestOPuloSeAnuncia:
    @pytest.mark.asyncio
    async def test_sem_jogo_o_steam_input_pulado_pisca_a_cor_dele(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        pintadas: list[tuple[int, int, int]] = []

        async def _espiao(daemon: Any, cores: list[Any]) -> None:
            pintadas.extend(cor for cor, _ in cores)

        monkeypatch.setattr(hk, "_sinalizar_lightbar", _espiao)
        monkeypatch.setattr(hk, "_appid_do_jogo_da_vez", lambda _d: None)

        d = _Daemon("dualsense")
        d.store.native_mode_active = True
        d._gamepad_device = None
        await hk.build_next_bridge_callback(d)()  # type: ignore[arg-type]

        assert hk.CORES_DO_MODO[hk.MODO_STEAM_INPUT] in pintadas, (
            "o Steam Input foi pulado sem aviso a quem usa")
        assert d.outros == [hk.MODO_NINTENDO], d.outros

    @pytest.mark.asyncio
    async def test_o_journal_diz_qual_degrau_e_quanto_ele_custa(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        avisos: list[tuple[str, dict[str, Any]]] = []
        monkeypatch.setattr(
            pt.logger,
            "warning",
            lambda evento, **kw: avisos.append((evento, kw)),
        )

        d = _Daemon("dualsense")
        _abrir_como_no_lancamento(d, "dualsense", carimbo=False)
        await _apertar_k9(d, 2)

        pulados = [kw for evento, kw in avisos if evento == "ponte_escada_pulou_o_degrau_caro"]
        assert [kw["pulado"] for kw in pulados] == [
            "native/-",
            "gamepad/dualsense+steam_input",
        ], f"o journal não anunciou os dois degraus pulados: {avisos}"
        assert [kw["preco"] for kw in pulados] == [
            pe.SUBIR_REABRINDO_O_JOGO,
            pe.SUBIR_FECHANDO_A_STEAM,
        ], "não disse quanto cada degrau custa"


@pytest.mark.usefixtures("_sem_relogio")
@pytest.mark.usefixtures("_appid_fixo")
class TestONativoNaoSePerdeEleMudaDeLugar:
    def test_a_escada_do_lancamento_nao_foi_tocada(self) -> None:
        assert [d.ponte.chave for d in pe.ESCADA] == [
            "gamepad/dualsense",
            "gamepad/xbox",
            "native/-",
            "gamepad/dualsense+steam_input",
        ], "a ESCADA mudou — a cura era para ser só no gesto"
        assert pe.como_subir(pe.ESCADA[2], jogo_vivo=False) == pe.SUBIR_AGORA
        assert pe.como_subir(pe.ESCADA[2], jogo_vivo=True) == (
            pe.SUBIR_REABRINDO_O_JOGO
        )
        assert pt.comecar(
            _Daemon("dualsense"),
            appid=APPID,
            epoch=EPOCH,
            ponte_do_perfil=None,
            confirmada=None,
            jogo_vivo=False,
            agora=0.0,
        ).armar == pe.ESCADA[0], "o lançamento parou de armar o primeiro degrau"

    def test_achado_o_nativo_nao_e_armado_por_caminho_nenhum(self) -> None:
        armados = []
        for ponte in (
            pe.Ponte(pe.KIND_GAMEPAD, pe.MASCARA_DUALSENSE),
            pe.Ponte(pe.KIND_GAMEPAD, pe.MASCARA_XBOX),
            pe.Ponte(pe.KIND_NATIVE),
        ):
            comeco = pt.comecar(
                _Daemon("dualsense"),
                appid=APPID,
                epoch=EPOCH,
                ponte_do_perfil=ponte,
                confirmada=None,
                jogo_vivo=False,
                agora=0.0,
            )
            armados.append((comeco.motivo, comeco.armar))

        assert all(motivo == pt.COMECO_PERFIL_MANDA for motivo, _ in armados)
        assert all(armar is None for _, armar in armados)

    @pytest.mark.asyncio
    async def test_a_ponte_de_pe_e_guardada_para_o_lancamento_seguinte(self) -> None:
        d = _Daemon("dualsense")
        _abrir_como_no_lancamento(d, "dualsense", carimbo=False)
        await _apertar_k9(d, 2)

        guardado = pt.gesto_em_curso(d)
        assert guardado is not None, "a ponte de pé evaporou com a tentativa"
        assert guardado.a_registrar is True, "não vai chegar ao perfil"
        assert guardado.ponte == pe.Ponte(pe.KIND_GAMEPAD, pe.MASCARA_XBOX), (
            f"guardou a ponte errada: {guardado.ponte.chave}"
        )


@pytest.mark.usefixtures("_sem_relogio")
@pytest.mark.usefixtures("_appid_fixo")
class TestARéguaViveNoTempo:
    @pytest.mark.asyncio
    async def test_o_pulo_alinha_o_modo_e_nao_carimba_nem_depois_dos_181s(
        self,
    ) -> None:
        d = _Daemon("dualsense")
        _abrir_como_no_lancamento(d, "dualsense", carimbo=False)
        await _apertar_k9(d, 2)

        alinhados: list[pe.Ponte] = []
        carimbados: list[pe.Ponte] = []
        for segundo in range(182):
            t = float(segundo)
            resultado = pt.tique(d, jogo_vivo=True, agora=t)
            if resultado.alinhar is not None:
                alinhados.append(resultado.alinhar)
            if resultado.carimbar is not None:
                carimbados.append(resultado.carimbar)

        assert alinhados == [pe.Ponte(pe.KIND_GAMEPAD, pe.MASCARA_XBOX)], (
            f"o `mode` tinha de ser alinhado UMA vez, com `xbox`: {alinhados}"
        )
        assert carimbados == [], (
            "o produto carimbou sozinho um degrau que ninguém confirmou — "
            f"e com isso matou o caminho para o Modo Nativo: {carimbados}"
        )


class _ProcessoDeMentira:
    def __init__(self, pid: int) -> None:
        self.pid = pid
        self.vivo = True
        self.terminado = False

    def poll(self) -> int | None:
        return None if self.vivo else 0

    def terminate(self) -> None:
        self.vivo = False
        self.terminado = True

    def morrer_por_fora(self) -> None:
        self.vivo = False


@pytest.fixture
def mesa(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    monkeypatch.setattr(
        subsistema.shutil, "which",
        lambda nome: f"/usr/bin/{nome}" if nome == "wvkbd-mobintl" else None)

    abertos: list[list[str]] = []
    processos: list[_ProcessoDeMentira] = []

    def _popen(argv: list[str], **_: Any) -> _ProcessoDeMentira:
        abertos.append(list(argv))
        proc = _ProcessoDeMentira(pid=4000 + len(processos))
        processos.append(proc)
        return proc

    monkeypatch.setattr(subsistema.subprocess, "Popen", _popen)
    monkeypatch.setattr(subsistema, "_OSK_SONDA", [(float("-inf"), False)])

    ctrl = _OSKController()
    dev = UinputKeyboardDevice(
        bindings=dict(DEFAULT_BUTTON_BINDINGS),
        virtual_token_callback=ctrl.dispatch_token,
    )
    dev._device = object()
    dev._uinput_mod = object()

    def apertar_l3() -> None:
        dev.dispatch(frozenset({"l3"}))
        dev.dispatch(frozenset())
        assert ctrl.esperar_os_toques(5.0)

    return {"ctrl": ctrl, "dev": dev, "abertos": abertos,
            "processos": processos, "apertar_l3": apertar_l3}


def test_o_preset_de_fabrica_do_l3_e_o_alternador() -> None:
    assert DEFAULT_BUTTON_BINDINGS["l3"] == (TOKEN_TOGGLE_OSK,)


def test_o_segundo_toque_fecha(mesa: dict[str, Any]) -> None:
    mesa["apertar_l3"]()
    assert mesa["abertos"] == [["wvkbd-mobintl"]], (
        f"o primeiro aperto não abriu nada: {mesa['abertos']!r}")
    assert mesa["ctrl"].aberto() is True

    mesa["apertar_l3"]()
    assert len(mesa["abertos"]) == 1, (
        "o segundo aperto ABRIU DE NOVO em vez de fechar — é o defeito clássico "
        f"do alternador que só sabe ir: {mesa['abertos']!r}")
    assert mesa["processos"][0].terminado is True
    assert mesa["ctrl"].aberto() is False


def test_o_terceiro_toque_reabre(mesa: dict[str, Any]) -> None:
    for _ in range(3):
        mesa["apertar_l3"]()
    assert len(mesa["abertos"]) == 2, (
        f"três apertos têm de dar abrir/fechar/abrir: {mesa['abertos']!r}")
    assert mesa["processos"][0].terminado is True
    assert mesa["processos"][1].terminado is False
    assert mesa["ctrl"].aberto() is True


def test_o_release_nao_fecha_o_que_o_press_acabou_de_abrir(
    mesa: dict[str, Any],
) -> None:
    mesa["dev"].dispatch(frozenset({"l3"}))
    mesa["dev"].dispatch(frozenset())
    assert mesa["ctrl"].esperar_os_toques(5.0)
    assert mesa["processos"][0].terminado is False
    assert mesa["ctrl"].aberto() is True


def test_a_janela_morta_por_fora_faz_o_toque_seguinte_abrir(
    mesa: dict[str, Any],
) -> None:
    mesa["apertar_l3"]()
    mesa["processos"][0].morrer_por_fora()

    mesa["apertar_l3"]()
    assert len(mesa["abertos"]) == 2, (
        "com a janela morta por fora, o aperto seguinte tem de ABRIR — veio "
        f"{mesa['abertos']!r}")
    assert mesa["ctrl"].aberto() is True


def test_sem_teclado_instalado_o_segundo_toque_continua_tentando(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(subsistema.shutil, "which", lambda _nome: None)
    monkeypatch.setattr(subsistema, "_OSK_SONDA", [(float("-inf"), False)])
    avisos: list[list[str]] = []
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.desktop_notifications."
        "notify_teclado_na_tela_ausente",
        lambda candidatos: (avisos.append(list(candidatos)) or True))

    ctrl = _OSKController()
    ctrl.dispatch_token(TOKEN_TOGGLE_OSK, "press")
    ctrl.dispatch_token(TOKEN_TOGGLE_OSK, "press")
    assert ctrl.esperar_os_toques(5.0)

    assert ctrl.aberto() is False
    assert len(avisos) == 2, (
        "os dois apertos têm de tentar abrir (o aviso tem dedup próprio no "
        f"`notify`, não aqui) — vieram {len(avisos)}")


def test_o_token_do_alternador_e_virtual_e_nao_vira_tecla(
    mesa: dict[str, Any],
) -> None:
    from hefesto_dualsense4unix.core.keyboard_mappings import is_virtual_token

    assert is_virtual_token(TOKEN_TOGGLE_OSK)
    mesa["apertar_l3"]()
    assert mesa["abertos"] == [["wvkbd-mobintl"]]


_Cliente, curto = _base._Cliente, _base.curto


UM_K11, DOIS, TRES = "aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03"


QUATRO_K11 = "aa:bb:cc:00:00:04"


HZ = 60


PEDIR = "pedir:acessivel"


MAO, ACAO, DONO = "mao", "acao", "extensao:"


SETAS_E_TOQUES = {"KEY_UP", "KEY_DOWN", "KEY_LEFT", "KEY_RIGHT", "KEY_ENTER", "KEY_ESC"}


AUTO = {"inicio_cps": 4, "teto_cps": 20, "ate_o_teto_ms": 3000}


_DE_UM_LADO_AO_OUTRO = (
    ("triangle", "dpad_up"), ("cross", "dpad_down"), ("circle", "dpad_left"),
    ("square", "dpad_right"), ("r1", "l1"), ("r3", "l3"), ("options", "create"),
    ("touchpad_right_press", "touchpad_left_press"))


NA_ESQUERDA = {**dict(_DE_UM_LADO_AO_OUTRO), **{la: ca for ca, la in _DE_UM_LADO_AO_OUTRO},
               "touchpad_middle_press": "touchpad_middle_press", "l2": "r2", "r2": "l2"}


Pedir = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


class _UinputK11(_UinputPorDevice):
    def __init__(self) -> None:
        super().__init__()
        self.de_pe = 0

    def Device(self, caps: Any, name: str = "") -> Any:  # noqa: N802
        aparelho = super().Device(caps, name)
        self.de_pe += 1
        aparelho.destroy = lambda: setattr(self, "de_pe", self.de_pe - 1)
        return aparelho


class _Cena:
    def __init__(self) -> None:
        self.agora = 100.0
        self.uinput = _UinputK11()
        self.outros: dict[str, tuple[frozenset[str], int, int]] = {}
        self.eixos: dict[str, dict[str, int]] = {}
        self.nativo = False
        self.pedido: acessivel.Pedido | None = None
        self.servico = types.SimpleNamespace(
            store=types.SimpleNamespace(), controller=types.SimpleNamespace(primary_uniq=UM_K11),
            config=types.SimpleNamespace(mouse_speed=6, mouse_scroll_speed=1, poll_hz=HZ),
            is_native_mode=lambda: self.nativo, _gamepad_device=None, _motor_acessivel=None,
            _tabela_no_jogo=None, _teclado_so_no_jogo=False, _teclado_sempre=False,
            _estava_no_jogo=False, _keyboard_device=None, _mouse_device=None,
            _teclas_do_analogico=None, _emulation_suppressed=False)

    def pedir(self, dono: str = "ext-a", **params: Any) -> acessivel.Pedido:
        dele = sub.ServicoAcessivel(self.servico)
        pedido = acessivel.ler({MAO: "direita", "ate_ms": 2000, **params},
                             cps_maximo=dele.cps_maximo())
        assert pedido is not None and dele.abrir(pedido)
        acessivel.ACESSIVEL.pedir(dono, pedido)
        self.pedido = pedido
        return pedido

    def tique(self, botoes: frozenset[str] = frozenset(), *, passo: float = 1 / HZ,
              pronto: bool = True, no_jogo: bool = False, renova: bool = False,
              **estado: int) -> None:
        self.agora += passo
        if renova and self.pedido is not None:
            acessivel.ACESSIVEL.pedir("ext-a", self.pedido)
        sub.atender_ao_acessivel(self.servico, pronto)
        lido = _estado(**estado)
        sub.despachar_no_jogo(
            self.servico, lido, sub.botoes_com_os_gatilhos(botoes, lido.l2_raw, lido.r2_raw),
            no_jogo=no_jogo, gatilhos=(lido.l2_raw, lido.r2_raw))

    def mouse(self) -> list[tuple[str, int]]:
        return self.uinput.saiu.get(MOUSE, [])

    def teclado(self) -> list[tuple[str, int]]:
        return self.uinput.saiu.get(TECLADO, [])

    def tudo(self) -> list[tuple[str, int]]:
        return [*self.mouse(), *self.teclado()]

    def limpar(self) -> None:
        for gravado in self.uinput.saiu.values():
            gravado.clear()

    def apertados(self) -> set[str]:
        ultimo: dict[str, int] = {}
        for nome, valor in self.tudo():
            if nome.startswith(("BTN_", "KEY_")):
                ultimo[nome] = valor
        return {nome for nome, valor in ultimo.items() if valor}


@pytest.fixture
def cena(monkeypatch: pytest.MonkeyPatch) -> Iterator[_Cena]:
    c = _Cena()
    mesa = acessivel.ACESSIVEL
    mesa.soltar()
    mesa.atender(True)
    monkeypatch.setitem(sys.modules, "uinput", c.uinput)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.uinput_keyboard.fake_mode_enabled", lambda: False)
    monkeypatch.setattr(mesa, "relogio", lambda: c.agora)
    monkeypatch.setattr(sub, "_agora", lambda: c.agora)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.subsystems.poll.gatilhos_de_cada_controle",
        lambda _d: dict(c.outros))
    centro = {"lx": 128, "ly": 128, "rx": 128, "ry": 128}
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.subsystems.poll._snapshots_do_coop",
        lambda _d: {u: types.SimpleNamespace(**{**centro, **c.eixos.get(u, {})})
                    for u in c.outros})
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.subsystems.poll._sentados_no_coop",
        lambda _d: frozenset())
    yield c
    mesa.soltar()
    mesa.atender(True)


def _pela_porta(curto: Path, cena: _Cena, roteiro: Callable[[Porta, Pedir, Any], Awaitable[Any]],
                *, permissoes: tuple[str, ...] = (PEDIR,), servico: Any = "o da cena") -> Any:
    async def corrida() -> Any:
        async def escritor(_metodo: str, _pedido: dict[str, Any]) -> Any:
            return {"status": "ok"}

        dele = (lambda: sub.ServicoAcessivel(cena.servico)) if servico == "o da cena" else servico
        porta = Porta(curto / "mods.sock", EventBus(), escritor=escritor,
                      o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: UM_K11,
                      servico_acessivel=dele, apelidos=Apelidos(b"chave-do-motor"))
        await porta.iniciar()
        porta.registrar("ficha-a", "ext-a", os.getpid(), list(permissoes))
        porta.registrar("ficha-b", "ext-b", os.getpid(), [PEDIR])
        cliente = _Cliente(curto / "mods.sock")

        async def pedir(metodo: str, params: dict[str, Any]) -> dict[str, Any]:
            return await asyncio.to_thread(cliente.pedir, metodo, params)

        try:
            await pedir("mod.ola", {"ficha": "ficha-a"})
            return await roteiro(porta, pedir, cliente)
        finally:
            cliente.fechar()
            await porta.parar()

    return asyncio.run(corrida())


def _ligar(**params: Any) -> dict[str, Any]:
    return {MAO: "direita", "ate_ms": 1500, **params}


def test_o_reflexo_e_exato_e_cobre_as_22_linhas() -> None:
    assert set(acessivel.REFLEXO) == set(acoes.BOTOES) and len(acoes.BOTOES) == 22
    assert all(acessivel.refletir(acessivel.refletir(b)) == b for b in acoes.BOTOES)
    assert acessivel.refletir("circle") == "dpad_left", "o de fora de um lado é o de fora do outro"
    assert acessivel.refletir("square") == "dpad_right"
    assert acessivel.refletir("touchpad_middle_press") == "touchpad_middle_press"
    assert acessivel.refletir("r2") == "l2" and acessivel.refletir("r3_direcao") == "l3_direcao"


def test_a_lista_de_acoes_e_fechada_e_sai_da_lista_do_produto() -> None:
    assert set(acessivel.ACOES) - acessivel.DO_MOTOR <= set(acoes.ACOES)
    assert {"__ALTERNAR_ROLAGEM__", "__PRENDER_CLIQUE__", "__AUTO_CLIQUE__"} == acessivel.DO_MOTOR
    assert [a for a in acessivel.ACOES if a.startswith("BTN_")] == [
        "BTN_LEFT", "BTN_RIGHT", "BTN_MIDDLE"]
    assert len([a for a in acessivel.ACOES if a.startswith("KEY_")]) == 20
    de_fora = {acoes.TOKEN_STEAM, acoes.TOKEN_PROGRAMA, acoes.TOKEN_SAIR_DO_JOGO,
               acoes.TOKEN_CURSOR, acoes.TOKEN_ROLAGEM, acoes.TOKEN_WASD, acoes.TOKEN_SETAS}
    assert de_fora.isdisjoint(acessivel.ACOES)
    assert {"__TOGGLE_OSK__", acoes.TOKEN_NADA} <= set(acessivel.ACOES)
    assert set(acessivel.BOTOES_DO_MAPA) == set(acoes.BOTOES) - {"ps", "r3_direcao", "l3_direcao"}


def test_a_tecla_gravada_na_janela_entra_no_mapa_e_a_que_nao_se_emite_nao() -> None:
    pedido = acessivel.ler(_ligar(botoes={"cross": "KEY_F2"}), cps_maximo=30)
    assert pedido is not None and dict(pedido.botoes) == {"cross": "KEY_F2"}
    assert pedido.tabela()["cross"] == "KEY_F2"
    for torta in ("KEY_NAO_EXISTE", "KEY_POWER", "KEY_F2+KEY_F3"):
        with pytest.raises(ValueError, match=r"botoes\.cross pede uma ação da lista fechada"):
            acessivel.ler(_ligar(botoes={"cross": torta}), cps_maximo=30)


@pytest.mark.parametrize(("params", "campo"), [
    ({MAO: "as duas"}, MAO),
    (_ligar(ate_ms=0), "ate_ms"),
    (_ligar(ate_ms=2001), "ate_ms"),
    ({MAO: "direita"}, "ate_ms"),
    (_ligar(cursor={"velocidade": 13}), "cursor.velocidade"),
    (_ligar(botoes={"r2": "BTN_LEFT"}, auto_clique=AUTO), "auto_clique"),
    (_ligar(botoes={"ps": "BTN_LEFT"}), "botoes.ps"),
    (_ligar(botoes={"r3_direcao": "BTN_LEFT"}), "botoes.r3_direcao"),
    (_ligar(botoes={"cross": "__STEAM__"}), "botoes.cross"),
    (_ligar(botoes={"cross": "__PROGRAMA__"}), "botoes.cross"),
    (_ligar(botoes={"cross": "__CURSOR__"}), "botoes.cross"),
    (_ligar(botoes={"cross": "KEY_POWER"}), "botoes.cross"),
    (_ligar(auto_clique={**AUTO, "inicio_cps": 21}), "auto_clique.inicio_cps"),
    (_ligar(auto_clique={**AUTO, "teto_cps": 1001}), "auto_clique.teto_cps"),
    (_ligar(auto_clique={**AUTO, ACAO: "__STEAM__"}), "auto_clique.acao"),
    (_ligar(auto_clique={**AUTO, "curso": 200}), "auto_clique.curso"),
    (_ligar(clique=1), "clique"),
    (_ligar(auto_clique={**AUTO, "cps": 12}), "auto_clique.cps"),
    (_ligar(auto_clique={**AUTO, "acelera": "rapido"}), "auto_clique.acelera"),
    (_ligar(auto_clique={**AUTO, "ativar": "sempre"}), "auto_clique.ativar"),
    (_ligar(auto_clique={**AUTO, "acelera": "forca", "ativar": "alternando"}),
     "auto_clique.ativar"),
    (_ligar(auto_clique={**AUTO, "curso_ate_o_teto": 30}), "auto_clique.curso_ate_o_teto"),
    (_ligar(rolagem={"velocidade": 6}), "rolagem.velocidade"),
    (_ligar(rolagem={"segurando": "sim"}), "rolagem.segurando"),
    (_ligar(rolagem={"ritmo": 1}), "rolagem.ritmo"),
    (_ligar(botoes={"cross": "__AUTO_CLIQUE__", "circle": "__AUTO_CLIQUE__"}, auto_clique=AUTO),
     "botoes"),
    (_ligar(botoes={"cross": "__AUTO_CLIQUE__"}), "botoes"),
])
def test_o_pedido_fora_do_contrato_e_recusado_com_o_nome_do_campo(
    curto: Path, cena: _Cena, params: dict[str, Any], campo: str,
) -> None:
    async def roteiro(_porta: Porta, pedir: Pedir, _cliente: Any) -> dict[str, Any]:
        return await pedir("acessivel.ligar", params)

    erro = _pela_porta(curto, cena, roteiro)["error"]
    assert erro["code"] == CODE_INVALID_PARAMS and campo in erro["message"], erro
    assert acessivel.ACESSIVEL.vale() is None and cena.uinput.de_pe == 0


def test_a_porta_confere_a_permissao_o_modo_e_o_dono(curto: Path, cena: _Cena) -> None:
    async def sem_permissao(_porta: Porta, pedir: Pedir, _cliente: Any) -> dict[str, Any]:
        return await pedir("acessivel.ligar", _ligar())

    erro = _pela_porta(curto, cena, sem_permissao, permissoes=("ler:botoes",))["error"]
    assert erro["code"] == CODE_SEM_PERMISSAO and PEDIR in erro["message"], erro

    async def roteiro(_porta: Porta, pedir: Pedir, _cliente: Any) -> None:
        valeu = await pedir("acessivel.ligar", _ligar())
        assert valeu["result"]["status"] == "ok" and acessivel.ACESSIVEL.dono() == "ext-a", valeu
        outra = _Cliente(curto / "mods.sock")
        try:
            await asyncio.to_thread(outra.pedir, "mod.ola", {"ficha": "ficha-b"})
            recusa = await asyncio.to_thread(outra.pedir, "acessivel.ligar", _ligar())
        finally:
            outra.fechar()
        assert recusa["error"]["code"] == CODE_O_JOGO_ESCREVE, recusa
        assert recusa["error"]["data"] == {"canal": acessivel.CANAL, "vence": DONO + "ext-a"}
        assert acessivel.ACESSIVEL.dono() == "ext-a"
        for modo, ligar in (("nativo", True), ("steam_input", False)):
            cena.nativo = ligar
            if not ligar:
                cena.servico.modo_de_mentira = modo
            recusa = await pedir("acessivel.ligar", _ligar())
            assert recusa["error"]["code"] == CODE_O_JOGO_ESCREVE, recusa
            assert recusa["error"]["data"] == {"canal": acessivel.CANAL, "modo": modo}, recusa
            assert acessivel.ACESSIVEL.vale() is None, "o pedido que valia não caiu"
            parado = await pedir("acessivel.ligar", {MAO: "desligada"})
            assert parado["result"] == {"status": "ok", MAO: "desligada", "cps_maximo": 30,
                                        "atende": False, "modo": modo}, parado
            cena.nativo = False

    steam = pytest.MonkeyPatch()
    de_verdade = sub.modo_do_servico
    steam.setattr(sub, "modo_do_servico", lambda d: getattr(d, "modo_de_mentira", None)
                  if not cena.nativo and hasattr(d, "modo_de_mentira") else de_verdade(d))
    try:
        _pela_porta(curto, cena, roteiro)
    finally:
        steam.undo()

    async def sem_par(_porta: Porta, pedir: Pedir, _cliente: Any) -> dict[str, Any]:
        return await pedir("acessivel.ligar", _ligar())

    cena.tique()
    assert cena.uinput.de_pe == 0, "o par do motor ficou de pé depois do desligar"
    cena.uinput.Device = None  # type: ignore[assignment]
    erro = _pela_porta(curto, cena, sem_par)["error"]
    assert erro["code"] == CODE_NAO_ESCREVEU and "não abriram" in erro["message"], erro
    assert acessivel.ACESSIVEL.vale() is None
    erro = _pela_porta(curto, cena, sem_par, servico=None)["error"]
    assert erro["code"] == CODE_NAO_ESCREVEU, erro


def test_a_resposta_diz_o_teto_do_laco_e_os_botoes_fisicos(curto: Path, cena: _Cena) -> None:
    async def roteiro(_porta: Porta, pedir: Pedir, _cliente: Any) -> None:
        parado = await pedir("acessivel.ligar", {MAO: "desligada", "ate_ms": "tanto faz"})
        assert parado["result"] == {
            "status": "ok", MAO: "desligada", "cps_maximo": 30, "atende": True}, parado
        feito = await pedir("acessivel.ligar", {
            MAO: "esquerda", "ate_ms": 1500, "cursor": {"velocidade": 9},
            "botoes": {"cross": "BTN_LEFT", "circle": "KEY_SPACE"},
            "auto_clique": {"inicio_cps": 4, "teto_cps": 120, "ate_o_teto_ms": 3000}})
        assert feito["result"] == {
            "status": "ok", MAO: "esquerda", "cps_maximo": 30,
            "valendo": {
                "ate_ms": 1500, "cursor": {"analogico": "l3_direcao", "velocidade": 9},
                "botoes": {"dpad_down": "BTN_LEFT", "dpad_left": "KEY_SPACE"},
                "auto_clique": {"botao": "l2", ACAO: "BTN_LEFT", "inicio_cps": 4,
                                "teto_cps": 30, "ate_o_teto_ms": 3000, "acelera": "tempo",
                                "curso_ate_o_teto": 255, "ativar": "segurando"}},
            "estado": {"analogico": "cursor", "controles": []}}, feito
        acima = await pedir("acessivel.ligar", _ligar(
            auto_clique={"inicio_cps": 50, "teto_cps": 120, "ate_o_teto_ms": 3000}))
        assert acima["result"]["valendo"]["auto_clique"]["inicio_cps"] == 30, acima
        sem_nada = await pedir("acessivel.ligar", _ligar())
        assert sem_nada["result"]["valendo"] == {
            "ate_ms": 1500, "cursor": {"analogico": "r3_direcao", "velocidade": 6},
            "botoes": {}}, sem_nada

    _pela_porta(curto, cena, roteiro)


@pytest.mark.parametrize((MAO, "da_mao", "da_outra"), [
    ("direita", "raw_rx", "raw_lx"), ("esquerda", "raw_lx", "raw_rx")])
def test_o_analogico_da_mao_move_o_cursor_e_o_outro_nao(
    cena: _Cena, mao: str, da_mao: str, da_outra: str,
) -> None:
    cena.pedir(mao=mao)
    for _ in range(30):
        cena.tique(**{da_outra: 255})
    assert not [e for e in cena.mouse() if e[0].startswith("REL_")], cena.mouse()
    for _ in range(30):
        cena.tique(**{da_mao: 255})
    andou = [v for n, v in cena.mouse() if n == "REL_X"]
    assert andou and all(v > 0 for v in andou), "o analógico da mão não levou o cursor à direita"
    assert not [e for e in cena.mouse() if e[0] in ("REL_WHEEL", "REL_HWHEEL")]


def test_a_velocidade_do_pedido_leva_o_cursor_no_par_que_nasce_e_no_que_renova(
    cena: _Cena,
) -> None:
    def andou(**params: Any) -> int:
        cena.limpar()
        cena.pedir(**params)
        for _ in range(30):
            cena.tique(raw_rx=255)
        return sum(v for n, v in cena.mouse() if n == "REL_X")

    devagar = andou(cursor={"velocidade": 2})
    renovado = andou(cursor={"velocidade": 12})
    acessivel.ACESSIVEL.soltar()
    cena.tique()
    assert cena.uinput.de_pe == 0
    nasceu = andou(cursor={"velocidade": 12})
    assert 0 < devagar < renovado and devagar < nasceu, (devagar, renovado, nasceu)


def test_o_mapa_aceita_todo_botao_menos_o_ps_e_os_analogicos() -> None:
    assert set(NA_ESQUERDA) == set(acessivel.BOTOES_DO_MAPA)


@pytest.mark.parametrize("no_pedido", sorted(NA_ESQUERDA))
def test_na_mao_esquerda_a_acao_sai_pelo_botao_refletido_e_por_nenhum_outro(
    cena: _Cena, no_pedido: str,
) -> None:
    cena.pedir(mao="esquerda", botoes={no_pedido: "KEY_H"})
    fisico = NA_ESQUERDA[no_pedido]
    for botao in sorted(set(acoes.BOTOES) - {fisico, "l3_direcao", "r3_direcao"}):
        gatilho = {"l2_raw": 255} if botao == "l2" else {"r2_raw": 255} if botao == "r2" else {}
        cena.tique(frozenset() if gatilho else frozenset({botao}), **gatilho)
        cena.tique()
    assert cena.tudo() == [], f"{no_pedido} na esquerda saiu por outro botão: {cena.tudo()}"
    gatilho = {"r2_raw": 255} if fisico == "r2" else {}
    cena.tique(frozenset() if gatilho else frozenset({fisico}), **gatilho)
    cena.tique()
    assert cena.teclado() == [("KEY_H", 1), ("KEY_H", 0)], (fisico, cena.teclado())


@pytest.mark.parametrize("transporte", ["usb", "bt"])
def test_o_botao_vira_clique_e_tecla_e_o_que_nao_esta_no_mapa_nao_faz_nada(
    cena: _Cena, transporte: str,
) -> None:
    cena.pedir(botoes={"cross": "BTN_LEFT", "circle": "KEY_SPACE"})
    for _ in range(3):
        cena.tique(frozenset({"cross", "circle"}), transport=transporte)  # type: ignore[arg-type]
    assert cena.mouse() == [("BTN_LEFT", 1)] and cena.teclado() == [("KEY_SPACE", 1)], (
        f"entrada.acao_de_tecla pelo {transporte}")
    cena.tique()
    assert cena.mouse()[-1] == ("BTN_LEFT", 0) and cena.teclado()[-1] == ("KEY_SPACE", 0)
    cena.limpar()
    for botao in ("dpad_up", "dpad_down", "dpad_left", "dpad_right", "square", "triangle",
                  "r3", "l3", "r1", "options"):
        cena.tique(frozenset({botao}))
        cena.tique()
    assert cena.tudo() == [], f"o botão fora do mapa agiu: {cena.tudo()}"
    cena.pedir(botoes={})
    for botao in ("circle", "square", "dpad_up", "cross"):
        cena.tique(frozenset({botao}))
        cena.tique()
    assert SETAS_E_TOQUES.isdisjoint(n for n, _v in cena.tudo()), cena.tudo()
    assert cena.tudo() == []
    cena.pedir(botoes={"cross": "BTN_LEFT"})
    cena.tique(frozenset({"cross"}))
    cena.outros[DOIS] = (frozenset({"cross"}), 0, 0)
    cena.tique(frozenset({"cross"}))
    cena.tique()
    assert cena.mouse() == [("BTN_LEFT", 1)], "o primeiro soltou e o clique caiu"
    cena.outros[DOIS] = (frozenset(), 0, 0)
    cena.tique()
    assert cena.mouse() == [("BTN_LEFT", 1), ("BTN_LEFT", 0)]


def test_o_botao_abre_o_teclado_na_tela_pelo_atendente_do_servico(cena: _Cena) -> None:
    osk = _OskDeMentira()
    cena.servico._osk_controller = osk
    cena.pedir(botoes={"triangle": "__TOGGLE_OSK__"})
    cena.tique(frozenset({"triangle"}))
    cena.tique()
    assert ("__TOGGLE_OSK__", "press") in osk.toques and cena.tudo() == [], osk.toques


def _bordas(cena: _Cena, segundos: float, *, curso: int = 255, atraso: float = 0.0,
            codigo: str = "BTN_LEFT") -> list[float]:
    sorte = random.Random(1)
    comeco = cena.agora
    instantes: list[float] = []
    while cena.agora - comeco < segundos:
        antes = len(cena.mouse())
        cena.tique(passo=1 / HZ + (sorte.uniform(0, atraso) if atraso else 0.0),
                   renova=True, r2_raw=curso)
        instantes += [cena.agora - comeco for evento in cena.mouse()[antes:]
                      if evento == (codigo, 1)]
    return instantes


def _por_segundo(instantes: list[float], segundos: int) -> list[int]:
    return [sum(1 for t in instantes if s <= t < s + 1) for s in range(segundos)]


def test_o_auto_clique_sobe_em_rampa_pelo_tempo_e_recomeca_ao_soltar(cena: _Cena) -> None:
    cena.pedir(auto_clique=AUTO)
    cena.tique()
    assert cena.mouse() == []
    bordas = _bordas(cena, 5.0)
    assert bordas[0] == pytest.approx(1 / HZ), "o primeiro clique não saiu no tique do aperto"
    por_segundo = _por_segundo(bordas, 5)
    assert por_segundo == sorted(por_segundo), f"o ritmo caiu no meio da rampa: {por_segundo}"
    assert 5 <= por_segundo[0] <= 9 and 11 <= por_segundo[1] <= 14, por_segundo
    assert 16 <= por_segundo[2] <= 19 and por_segundo[3:] == [20, 20], por_segundo
    assert abs(len([t for t in bordas if t < 3.0]) - 37) <= 1, "a rampa não é a linha reta"
    cena.tique()
    assert cena.mouse()[-1] == ("BTN_LEFT", 0), "soltar o gatilho não soltou o clique"
    cena.limpar()
    de_novo = _bordas(cena, 1.0)
    assert 5 <= len(de_novo) <= 9, f"soltar e apertar não recomeçou no início: {len(de_novo)}"


def test_o_auto_clique_entrega_o_teto_do_laco_e_nunca_dobra_para_tras(cena: _Cena) -> None:
    pedido = cena.pedir(auto_clique={"inicio_cps": 40, "teto_cps": 40, "ate_o_teto_ms": 0})
    assert pedido.auto_clique is not None and pedido.auto_clique.teto_cps == 30
    assert _por_segundo(_bordas(cena, 4.0), 4) == [30, 30, 30, 30]
    cena.tique()
    cena.limpar()
    atrasado = _bordas(cena, 10.0, atraso=0.002)
    assert len(atrasado) / 10.0 >= 27.5, f"com o tique atrasado saíram {len(atrasado) / 10.0}/s"
    cena.tique()
    cena.limpar()
    cena.pedir(auto_clique={"inicio_cps": 20, "teto_cps": 20, "ate_o_teto_ms": 0})
    vinte = _bordas(cena, 10.0, atraso=0.002)
    assert abs(len(vinte) / 10.0 - 20) <= 0.3, f"20 pedidos viraram {len(vinte) / 10.0}/s"
    for cps in (40, 60, 120):
        batida = acessivel.Clique()
        estados = [batida.tique(float(cps), n / HZ) for n in range(10 * HZ)]
        subidas = sum(1 for antes, agora in zip([False, *estados], estados, strict=False)
                      if agora and not antes)
        assert abs(subidas / 10.0 - 30) <= 0.2, f"{cps} pedidos saturaram em {subidas / 10.0}/s"


def test_o_gatilho_tem_dois_limiares_e_o_clique_dura_meio_periodo(cena: _Cena) -> None:
    cena.pedir(auto_clique={"inicio_cps": 4, "teto_cps": 4, "ate_o_teto_ms": 0})
    assert _bordas(cena, 0.5, curso=29) == [], "o gatilho abaixo do limiar clicou"
    assert len(_bordas(cena, 1.0, curso=255)) in (4, 5)
    assert len(_bordas(cena, 1.0, curso=20)) in (3, 4, 5), "entre os dois limiares o clique parou"
    assert _bordas(cena, 1.0, curso=14) == [], "abaixo da metade o gatilho não soltou"
    cena.limpar()
    cena.tique(r2_raw=255)
    segurado = 0
    while cena.mouse()[-1] == ("BTN_LEFT", 1):
        cena.tique(renova=True, r2_raw=255)
        segurado += 1
    assert segurado == 4, f"a 4 por segundo o clique fica 60 ms apertado, ficou {segurado} tiques"


def test_o_gatilho_de_cada_controle_clica_e_o_gesto_do_ps_nao(cena: _Cena) -> None:
    cena.pedir(auto_clique={"inicio_cps": 10, "teto_cps": 10, "ate_o_teto_ms": 0})
    cena.outros[DOIS] = (frozenset(), 0, 255)
    for _ in range(HZ):
        cena.tique(renova=True)
    assert 9 <= cena.mouse().count(("BTN_LEFT", 1)) <= 11, "o gatilho do segundo não clicou"
    cena.outros.clear()
    cena.tique()
    cena.limpar()
    motor = cena.servico._motor_acessivel
    for _ in range(HZ):
        cena.agora += 1 / HZ
        motor.tick(cena.servico, _estado(r2_raw=255), frozenset(), (0, 0))
    assert cena.mouse() == [], "o gatilho no gesto do PS virou clique"


def _os_pads(relogio: Any) -> list[Any]:
    return [_pads._PadDoXbox(), _pads._PadDoXbox(), _pads._pad_do_uhid(relogio, "uhid", 3),
            _pads._pad_do_uhid(relogio, "gadget", 4)]


def _em_repouso(pad: Any) -> bool:
    return _pads._eixos(pad) == _pads._CENTRO and not _pads._botoes(pad)


JANELA = bytes(range(1, 26))


def test_o_controle_fica_calado_para_o_jogo_de_p1_a_p4(cena: _Cena) -> None:
    relogio = _pads._RelogioV32()
    pads = _os_pads(relogio)
    vibrou: list[int] = []
    entradas = [{"uniq": UM_K11, "connected": True, "is_primary": True, "transport": "usb"}]
    do_dsu = types.SimpleNamespace(
        _gamepad_device=object(), config=types.SimpleNamespace(coop_enabled=False),
        _coop_manager=None)
    try:
        for n, pad in enumerate(pads):
            pad.pump_ff = lambda n=n: vibrou.append(n)
            _pads._segura(pad)
            assert gamepad.o_pad_da_peca_muda_repousa(pad, None) is False
            assert not _em_repouso(pad)
        assert dsu.montar_a_tabela(do_dsu, entradas)
        cena.pedir(botoes={"cross": "BTN_LEFT"})
        assert dsu.montar_a_tabela(do_dsu, entradas) == {}
        for n, pad in enumerate(pads):
            assert gamepad.o_pad_da_peca_muda_repousa(pad, None) is True, n
            assert _em_repouso(pad), f"o pad do jogador {n + 1} não repousou"
            _pads._segura(pad)
            if isinstance(pad, uhid.UhidDualSense):
                assert _em_repouso(pad), "o aperto chegou ao pad em repouso"
                pad.forward_motion(JANELA)
                pad.forward_touchpad_click(True)
                pad.forward_mic_button(True)
                assert pad._motion_window == uhid.janela_em_repouso(JANELA)
                assert pad._motion_window[:6] == bytes(6), "o giro chegou ao report"
                assert not pad._touchpad_click and not pad._mic_button
                pad.soltar_por_mudo()
                pad.voltar_do_mudo()
                assert pad.peca_muda is False and _em_repouso(pad)
                pad.forward_analog(lx=1, ly=2, rx=3, ry=4, l2=5, r2=6)
                assert _em_repouso(pad), "a peça que voltou desfez o repouso do modo"
            assert gamepad.o_pad_da_peca_muda_repousa(pad, None) is True
            assert _em_repouso(pad)
        assert sorted(set(vibrou)) == [0, 1, 2, 3], "a vibração do jogo deixou de ser bombeada"
        cena.agora += 2.5
        for n, pad in enumerate(pads):
            assert gamepad.o_pad_da_peca_muda_repousa(pad, None) is False, n
            _pads._segura(pad)
            assert _pads._eixos(pad) == _pads._SEGURADO, "o aperto de agora não voltou ao jogo"
            if isinstance(pad, uhid.UhidDualSense):
                pad.forward_motion(JANELA)
                pad.forward_touchpad_click(True)
                assert pad._motion_window == JANELA and pad._touchpad_click
        assert dsu.montar_a_tabela(do_dsu, entradas)
    finally:
        for pad in pads:
            _pads._fechar_v32(pad)


def _segurando(cena: _Cena) -> None:
    cena.pedir(botoes={"cross": "KEY_SPACE", "circle": "BTN_RIGHT"},
               auto_clique={"inicio_cps": 1, "teto_cps": 1, "ate_o_teto_ms": 0})
    cena.tique(frozenset({"cross", "circle"}), r2_raw=255)
    assert cena.apertados() == {"KEY_SPACE", "BTN_RIGHT", "BTN_LEFT"} and cena.uinput.de_pe == 2


def _soltou(cena: _Cena, causa: str, **tique: Any) -> None:
    pad = _pads._PadDoXbox()
    cena.tique(frozenset({"cross", "circle"}), r2_raw=255, **tique)
    assert cena.apertados() == set(), f"{causa}: ficou apertado {cena.apertados()}"
    assert cena.uinput.de_pe == 0 and cena.servico._motor_acessivel is None, causa
    assert gamepad.o_pad_da_peca_muda_repousa(pad, None) is False, causa
    cena.limpar()
    cena.tique(frozenset({"cross", "circle"}), r2_raw=255, **tique)
    assert cena.tudo() == [], f"{causa}: o motor seguiu emitindo"


def test_o_prazo_a_pausa_o_modo_nativo_e_o_desligar_soltam_tudo(cena: _Cena) -> None:
    _segurando(cena)
    cena.agora += 2.0
    _soltou(cena, "o prazo vencido")
    assert acessivel.ACESSIVEL.motivo() == acessivel.SOLTOU_PELO_PRAZO
    _segurando(cena)
    _soltou(cena, "a pausa do laço", pronto=False)
    assert acessivel.ACESSIVEL.motivo() == acessivel.SOLTOU_PELO_LACO
    cena.tique(frozenset({"cross"}))
    assert cena.apertados() == {"KEY_SPACE"}, "o laço voltou e o pedido no prazo não voltou"
    _segurando(cena)
    cena.nativo = True
    _soltou(cena, "o Modo Nativo")
    assert acessivel.ACESSIVEL.dono() is None
    assert acessivel.ACESSIVEL.motivo() == acessivel.SOLTOU_PELO_MODO
    cena.nativo = False
    _segurando(cena)
    acessivel.ACESSIVEL.soltar("ext-b")
    assert acessivel.ACESSIVEL.dono() == "ext-a", "quem não é dono soltou o pedido"
    acessivel.ACESSIVEL.soltar("ext-a", acessivel.SOLTOU_PELO_PEDIDO)
    _soltou(cena, "mao: desligada")
    _segurando(cena)
    cena.agora += 1 / HZ
    sub.despachar_no_jogo(cena.servico, None, frozenset(), no_jogo=False)
    assert cena.apertados() == set(), "a queda da leitura deixou tecla apertada"


def test_no_nativo_o_modo_acessivel_fica_onde_os_controles_sao_da_extensao(
    cena: _Cena, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import tato_vivo

    monkeypatch.setattr(tato_vivo, "o_acessivel_e_da",
                        lambda origem: origem == tato_vivo.PREFIXO_DA_EXTENSAO + "ext-a")
    _segurando(cena)
    cena.nativo = True
    cena.tique(frozenset({"cross", "circle"}), r2_raw=255)
    assert acessivel.ACESSIVEL.dono() == "ext-a", "D-2212-A-PILULA-DA-EXTENSAO-VENCE-O-NATIVO"
    assert cena.apertados() == {"KEY_SPACE", "BTN_RIGHT", "BTN_LEFT"}
    monkeypatch.setattr(tato_vivo, "o_acessivel_e_da", lambda _origem: False)
    _soltou(cena, "o Modo Nativo sem a pílula dos Controles")
    assert acessivel.ACESSIVEL.motivo() == acessivel.SOLTOU_PELO_MODO


def _tres_segundos_segurando(cena: _Cena) -> int:
    cena.limpar()
    de_pe = 0
    for i in range(3 * HZ):
        if i % 20 == 0:
            cena.pedir(botoes={"cross": "KEY_SPACE", "circle": "BTN_RIGHT"},
                       auto_clique={"inicio_cps": 1, "teto_cps": 1, "ate_o_teto_ms": 0})
            de_pe = max(de_pe, cena.uinput.de_pe)
        cena.tique(frozenset({"cross", "circle"}), r2_raw=255, raw_rx=255)
    return de_pe


def _supressao_de_verdade(servico: Any, monkeypatch: pytest.MonkeyPatch, *, perfil: bool) -> None:
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.desktop_notifications.notify_emulation_suppressed",
        lambda _v: None)
    for nome in ("set_emulation_suppressed", "apply_profile_suppression"):
        setattr(servico, nome, types.MethodType(getattr(Daemon, nome), servico))
    servico._flush_emulation_devices = lambda: None
    servico._perfil_e_catch_all = lambda _p: False
    servico._suppress_manual_ts = float("-inf")
    servico._native_mode = servico._acessivel_suspenso = False
    servico._emulation_suppressed = servico._suppress_from_profile = perfil
    servico._supressao_do_perfil_pede = perfil
    servico._maquina = {"gestos": {ag.GESTO_DE_SEGURAR: {"faz": ag.SUSPENDER}}}
    servico._supressao_de_jogo_a_soltar = False


@pytest.mark.parametrize("perfil", [False, True], ids=["sem-modo-jogo", "modo-jogo-do-perfil"])
@pytest.mark.parametrize("modo", ["dualsense", "xbox", "navegacao"])
@pytest.mark.parametrize("saida", [ag.GESTO_DE_SEGURAR, "ps_options"])
def test_a_saida_de_emergencia_cala_o_motor_e_o_gesto_de_novo_o_devolve(
    cena: _Cena, monkeypatch: pytest.MonkeyPatch, saida: str, modo: str, perfil: bool,
) -> None:
    monkeypatch.setattr(sub, "modo_do_servico", lambda _d: modo)
    servico = cena.servico
    _supressao_de_verdade(servico, monkeypatch, perfil=perfil)
    atos = hotkey._AtosDoGesto(servico)
    gesto = atos.saida if saida == ag.GESTO_DE_SEGURAR else atos.callback(saida)
    _segurando(cena)
    gesto()
    assert servico._emulation_suppressed, f"{saida} não suspendeu"
    _soltou(cena, f"{saida} no modo {modo}")
    renovado = _tres_segundos_segurando(cena)
    servico._suppress_manual_ts -= 60.0
    servico.apply_profile_suppression(True, profile=None)
    adotado = _tres_segundos_segurando(cena)
    assert cena.tudo() == [] and renovado == adotado == 0 and cena.uinput.de_pe == 0, (
        f"{saida} no modo {modo}: o motor seguiu com a suspensão ({len(cena.tudo())} eventos, "
        f"{renovado} aparelhos abertos pela renovação, {adotado} pelo perfil que adotou)")
    gesto()
    _tres_segundos_segurando(cena)
    assert cena.uinput.de_pe == 2 and _cliques(cena) >= 2 and _rolou(cena)[1], (
        f"{saida} no modo {modo}: o gesto de novo não devolveu o motor ({cena.mouse()[:6]})")


def _trocar_o_modo(servico: Any, troca: str) -> None:
    from hefesto_dualsense4unix.core import acoes_do_gesto as ag

    if troca == "ps-r3":
        assert hotkey._aplicar_ponte(servico, hotkey.PONTE_MOUSE_TECLADO)
    elif troca == "o-jogo-fecha":
        servico.aplicar_o_arranjo_do_desktop(origin="profile")
    elif troca == "sair-pelo-gesto":
        hotkey._AtosDoGesto(servico).fazer(
            "ps_options", ag.EscolhaDoGesto(ag.SAIR_DO_MODO_JOGO), None)
    else:
        keyboard._fazer_o_comando(servico, acoes.TOKEN_SAIR_DO_JOGO)


@pytest.mark.parametrize(
    "troca", ["o-jogo-fecha", "ps-r3", "sair-pelo-gesto", "sair-pelo-teclado"])
def test_a_troca_de_modo_nao_devolve_o_motor_que_o_gesto_calou(
    cena: _Cena, monkeypatch: pytest.MonkeyPatch, troca: str,
) -> None:
    servico = cena.servico
    _supressao_de_verdade(servico, monkeypatch, perfil=True)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.lifecycle._velocidades_ou_as_da_sessao", lambda *_a: (6, 1))
    servico.aplicar_o_arranjo_do_desktop = types.MethodType(
        Daemon.aplicar_o_arranjo_do_desktop, servico)
    servico._perfil_do_arranjo = lambda: None
    servico._guardar_o_arranjo = lambda arranjo: arranjo or "navegacao"
    servico._tabelas_do_arranjo = lambda *_a: None
    servico.set_mouse_emulation = lambda *_a, **_k: True
    servico.set_gamepad_emulation = lambda *_a, **_k: True
    servico.gravar_o_modo_escolhido = lambda *_a, **_k: None
    servico._ligar_o_teclado_do_perfil = lambda *_a, **_k: None
    gesto = hotkey._AtosDoGesto(servico).saida
    _segurando(cena)
    gesto()
    _soltou(cena, "a saída com o jogo aberto")
    _trocar_o_modo(servico, troca)
    assert not servico._emulation_suppressed, f"{troca}: o mouse e o teclado seguiram suspensos"
    renovado = _tres_segundos_segurando(cena)
    assert cena.tudo() == [] and renovado == 0 and cena.uinput.de_pe == 0, (
        f"{troca} devolveu o motor ({len(cena.tudo())} eventos)")
    gesto()
    _tres_segundos_segurando(cena)
    assert cena.uinput.de_pe == 2 and _cliques(cena) >= 2, "o gesto de novo não devolveu o motor"


@pytest.mark.parametrize("perfil", [False, True], ids=["sem-modo-jogo", "modo-jogo-do-perfil"])
def test_o_controle_da_tela_suspende_e_devolve_o_motor(
    cena: _Cena, monkeypatch: pytest.MonkeyPatch, perfil: bool,
) -> None:

    servico = cena.servico
    _supressao_de_verdade(servico, monkeypatch, perfil=perfil)
    tela = types.SimpleNamespace(daemon=servico)

    def pedir(suprimir: bool) -> dict[str, Any]:
        return asyncio.run(
            IpcHandlersMixin._handle_emulation_suppress(tela, {"suppressed": suprimir}))  # type: ignore[arg-type]

    _segurando(cena)
    assert pedir(True)["emulation_suppressed"] is True
    _soltou(cena, "o suspender da tela")
    renovado = _tres_segundos_segurando(cena)
    assert cena.tudo() == [] and renovado == 0, "a tela suspendeu e o motor seguiu"
    assert pedir(False)["emulation_suppressed"] is False
    _tres_segundos_segurando(cena)
    assert cena.uinput.de_pe == 2 and _cliques(cena) >= 2, "a tela devolveu e o motor não voltou"


def test_a_conexao_que_cai_o_parar_tudo_e_o_desligar_soltam_pela_porta(
    curto: Path, cena: _Cena,
) -> None:
    pedido = _ligar(botoes={"cross": "KEY_SPACE", "circle": "BTN_RIGHT"},
                    auto_clique={"inicio_cps": 1, "teto_cps": 1, "ate_o_teto_ms": 0})

    async def segurar(pedir: Pedir) -> None:
        assert (await pedir("acessivel.ligar", pedido))["result"]["status"] == "ok"
        cena.tique(frozenset({"cross", "circle"}), r2_raw=255)
        assert cena.apertados() == {"KEY_SPACE", "BTN_RIGHT", "BTN_LEFT"}

    async def roteiro(porta: Porta, pedir: Pedir, cliente: Any) -> None:
        await segurar(pedir)
        assert (await pedir("acessivel.ligar", {MAO: "desligada"}))["result"]["atende"] is True
        _soltou(cena, "mao: desligada pela porta")
        await segurar(pedir)
        assert porta.parar_tudo("ext-a") is True
        _soltou(cena, "o «Parar tudo»")
        await segurar(pedir)
        cliente.fechar()
        for _ in range(200):
            if acessivel.ACESSIVEL.dono() is None:
                break
            await asyncio.sleep(0.005)
        _soltou(cena, "a conexão que cai")

    _pela_porta(curto, cena, roteiro)


def test_o_pedido_novo_solta_o_que_o_mapa_anterior_segurava(cena: _Cena) -> None:
    cena.pedir(botoes={"cross": "KEY_SPACE"}, auto_clique=AUTO)
    cena.tique(frozenset({"cross"}), r2_raw=255)
    assert cena.apertados() == {"KEY_SPACE", "BTN_LEFT"}
    cena.pedir(botoes={"cross": "KEY_SPACE"}, auto_clique={**AUTO, "teto_cps": 25},
               cursor={"velocidade": 12})
    assert cena.apertados() == {"KEY_SPACE", "BTN_LEFT"}, "trocar o ritmo soltou o que valia"
    assert cena.servico._motor_acessivel._mouse.mouse_speed == 12
    cena.pedir(mao="esquerda", botoes={"cross": "KEY_SPACE"}, auto_clique=AUTO)
    assert cena.apertados() == set()
    assert cena.uinput.de_pe == 2, "o pedido novo recriou o par do motor"
    cena.limpar()
    cena.tique(frozenset({"cross"}), r2_raw=255)
    assert cena.tudo() == [], "o mapa da mão direita seguiu valendo na esquerda"
    cena.tique(frozenset({"dpad_down"}), l2_raw=255)
    assert cena.apertados() == {"KEY_SPACE", "BTN_LEFT"}
    cena.pedir(auto_clique=AUTO)
    for _ in range(4 * HZ):
        cena.tique(renova=True, l2_raw=255, r2_raw=255)
    cena.pedir(mao="esquerda", auto_clique=AUTO)
    cena.limpar()
    for _ in range(HZ):
        cena.tique(renova=True, l2_raw=255, r2_raw=255)
    assert 4 <= cena.mouse().count(("BTN_LEFT", 1)) <= 9, "a troca de mão não recomeçou a rampa"


def test_o_controle_que_sai_e_volta_noutra_porta_nasce_calado_e_clica(cena: _Cena) -> None:
    relogio = _pads._RelogioV32()
    cena.pedir(botoes={"cross": "BTN_LEFT"}, auto_clique=AUTO)
    cena.outros[DOIS] = (frozenset({"cross"}), 0, 255)
    cena.tique()
    assert cena.apertados() == {"BTN_LEFT"}
    cena.outros.clear()
    cena.tique()
    assert cena.apertados() == set(), "o controle saiu e o clique ficou preso"
    assert set(cena.servico._motor_acessivel._de_cada) == {UM_K11}
    novo = _pads._pad_do_uhid(relogio, "uhid", 2)
    try:
        assert gamepad.o_pad_da_peca_muda_repousa(novo, None) is True
        _pads._segura(novo)
        assert _em_repouso(novo)
    finally:
        _pads._fechar_v32(novo)
    cena.outros[TRES] = (frozenset({"cross"}), 0, 0)
    cena.tique()
    assert cena.apertados() == {"BTN_LEFT"}, "o controle que voltou noutra porta não clicou"


def test_a_tabela_do_perfil_e_o_teclado_do_jogo_calam_com_o_modo_valendo(cena: _Cena) -> None:
    chamadas: list[str] = []
    cena.servico._tabela_no_jogo = types.SimpleNamespace(
        tick=lambda *_a: chamadas.append("tick"), soltar=lambda: chamadas.append("soltar"),
        so_a_saida=lambda *_a: chamadas.append("saida"))
    cena.tique(frozenset({"cross"}), no_jogo=True)
    assert chamadas == ["tick"]
    cena.pedir(botoes={"cross": "BTN_LEFT"})
    cena.servico._emulation_suppressed = True
    cena.servico._suppress_from_profile = True
    cena.tique(frozenset({"cross"}), no_jogo=True)
    assert chamadas == ["tick", "soltar"], "a tabela do perfil seguiu agindo com o modo valendo"
    assert cena.mouse() == [("BTN_LEFT", 1)]
    cena.servico._emulation_suppressed = False
    cena.agora += 2.5
    cena.tique(frozenset({"cross"}), no_jogo=True)
    assert chamadas == ["tick", "soltar", "tick"], "o modo acabou e a tabela do perfil não voltou"


@pytest.mark.asyncio
async def test_o_laco_de_verdade_cala_o_computador_e_solta_na_pausa_e_na_parada(
    cena: _Cena, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("hefesto_dualsense4unix.daemon.lifecycle.INPUT_GRACE_SEC", 0.0)
    monkeypatch.setattr(acessivel.ACESSIVEL, "relogio", time.monotonic)
    monkeypatch.setattr(sub, "_agora", time.monotonic)

    class _Snap:
        buttons_pressed = ["cross"]  # noqa: RUF012

    controle = FakeController(transport="usb", states=[_estado(r2_raw=255) for _ in range(40)])
    controle._evdev = MagicMock()
    controle._evdev.is_available.return_value = True
    controle._evdev.snapshot.return_value = _Snap()
    daemon = Daemon(controller=controle, config=DaemonConfig(
        poll_hz=200, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False,
        mouse_emulation_enabled=False, keyboard_emulation_enabled=False))
    feito: list[str] = []
    daemon._mouse_device, daemon._keyboard_device = MagicMock(), MagicMock()
    daemon._dispatch_mouse_emulation = lambda *_a: feito.append("mouse")  # type: ignore[method-assign]
    daemon._dispatch_keyboard_emulation = lambda *_a: feito.append("teclado")  # type: ignore[method-assign]
    daemon._prime_keyboard_emulation = lambda *_a: feito.append("calado")  # type: ignore[method-assign]
    do_big_picture: list[frozenset[str]] = []
    daemon._big_picture = BigPicture(ligado=True, teclado=lambda: types.SimpleNamespace(
        start=lambda: True, stop=lambda: None, dispatch=do_big_picture.append))
    daemon._big_picture.agindo = lambda _d: True  # type: ignore[method-assign]
    dele = sub.ServicoAcessivel(daemon)
    pedido = acessivel.ler(
        {MAO: "direita", "ate_ms": 2000, "botoes": {"cross": "KEY_SPACE"}, "auto_clique": AUTO},
        cps_maximo=dele.cps_maximo())
    assert pedido is not None and dele.cps_maximo() == 100

    async def ate(condicao: Callable[[], bool], frase: str, espera: float = 5.0) -> None:
        prazo = time.monotonic() + espera
        while not condicao() and time.monotonic() < prazo:
            await asyncio.sleep(0.005)
        assert condicao(), frase

    laco = asyncio.create_task(daemon.run())
    try:
        await ate(lambda: feito.count("mouse") >= 3 and "teclado" in feito,
                  "sem pedido, o mouse e o teclado do computador não agiram")
        assert frozenset({"cross"}) in do_big_picture, "o Big Picture de mentira não navegou"
        assert dele.abrir(pedido)
        acessivel.ACESSIVEL.pedir("ext-a", pedido)
        await ate(lambda: ("BTN_LEFT", 1) in cena.mouse() and ("KEY_SPACE", 1) in cena.teclado(),
                  "o laço não moveu o motor")
        feito.clear()
        await ate(lambda: feito.count("calado") >= 5, "o teclado do computador não foi calado")
        assert set(feito) == {"calado"}, f"com o modo valendo o computador agiu: {set(feito)}"
        assert do_big_picture[-1] == frozenset(), "o Big Picture seguiu com o Enter do motor"
        acessivel.ACESSIVEL.pedir("ext-a", pedido)
        daemon._paused = True
        await ate(lambda: cena.uinput.de_pe == 0 and cena.apertados() == set(),
                  "a pausa não soltou o motor antes de o prazo vencer", espera=1.0)
        acessivel.ACESSIVEL.pedir("ext-a", pedido)
        daemon._paused = False
        await ate(lambda: cena.uinput.de_pe == 2, "o laço voltou e o pedido no prazo não voltou")
    finally:
        daemon.stop()
        await laco
    assert acessivel.ACESSIVEL.vale() is None, "a parada do serviço não soltou o pedido"
    assert cena.uinput.de_pe == 0 and daemon._motor_acessivel is None, "a parada deixou o par"


LADOS = pytest.mark.parametrize("lado", ["direita", "esquerda"])


ACORDE = {"segurando": True}


DIRETO = {"inicio_cps": 10, "teto_cps": 10, "ate_o_teto_ms": 0}


def _f(lado: str, botao: str) -> str:
    return botao if lado == "direita" else acessivel.refletir(botao)


def _apertar_k11(cena: _Cena, lado: str, botoes: set[str], curso: int = 0, **estado: int) -> None:
    fisicos = frozenset(_f(lado, b) for b in botoes)
    cena.tique(fisicos, renova=True, **{("r2_raw" if lado == "direita" else "l2_raw"): curso},
               **estado)


def _cliques(cena: _Cena) -> int:
    return cena.mouse().count(("BTN_LEFT", 1))


def _rolou(cena: _Cena) -> tuple[bool, bool]:
    nomes = {n for n, _v in cena.mouse()}
    return bool(nomes & {"REL_WHEEL", "REL_HWHEEL"}), bool(nomes & {"REL_X", "REL_Y"})


@LADOS
def test_o_acorde_e_o_toque_trocam_o_cursor_pela_rolagem(cena: _Cena, lado: str) -> None:
    eixo = {"raw_rx": 255, "raw_ry": 255} if lado == "direita" else {"raw_lx": 255, "raw_ly": 255}
    cena.pedir(**{MAO: lado}, rolagem=ACORDE, botoes={"r3": "__ALTERNAR_ROLAGEM__"},
               auto_clique=AUTO)
    for _ in range(10):
        _apertar_k11(cena, lado, set(), **eixo)
    assert _rolou(cena) == (False, True), cena.mouse()
    cena.limpar()
    _apertar_k11(cena, lado, {"r1"})
    _apertar_k11(cena, lado, {"r1"}, 255)
    for _ in range(20):
        _apertar_k11(cena, lado, {"r1"}, 255, **eixo)
    assert _rolou(cena) == (True, False) and _cliques(cena) == 0, cena.mouse()
    for _ in range(3):
        _apertar_k11(cena, lado, set())
    cena.limpar()
    for _ in range(10):
        _apertar_k11(cena, lado, set(), **eixo)
    assert _rolou(cena) == (False, True), "desfeito o acorde, o analógico não voltou ao cursor"
    for _ in range(10):
        _apertar_k11(cena, lado, {"r3"})
    cena.limpar()
    for _ in range(10):
        _apertar_k11(cena, lado, set(), 255, **eixo)
    assert _rolou(cena) == (True, False), "o toque não trocou para a rolagem"
    assert _cliques(cena) >= 1, "com a rolagem alternada o gatilho parou de clicar"
    for _ in range(3):
        _apertar_k11(cena, lado, set())
    _apertar_k11(cena, lado, {"r1"})
    _apertar_k11(cena, lado, {"r1"}, 255)
    cena.limpar()
    for _ in range(20):
        _apertar_k11(cena, lado, {"r1"}, 255, **eixo)
    assert _rolou(cena) == (False, True)
    for _ in range(3):
        _apertar_k11(cena, lado, set())
    cena.limpar()
    for _ in range(10):
        _apertar_k11(cena, lado, set(), **eixo)
    assert _rolou(cena) == (True, False), "desfeito o acorde, a rolagem alternada não voltou"
    _apertar_k11(cena, lado, {"r3"})
    _apertar_k11(cena, lado, set())
    cena.limpar()
    for _ in range(10):
        _apertar_k11(cena, lado, set(), **eixo)
    assert _rolou(cena) == (False, True), "o segundo toque não devolveu o cursor"


@LADOS
@pytest.mark.parametrize("ordem", ["r1_primeiro", "gatilho_primeiro"])
def test_o_acorde_nao_deixa_escapar_clique_nem_a_acao_do_r1(
    cena: _Cena, lado: str, ordem: str,
) -> None:
    cena.pedir(**{MAO: lado}, rolagem=ACORDE, botoes={"r1": "KEY_H"}, auto_clique=DIRETO)
    primeiro = ({"r1"}, 0) if ordem == "r1_primeiro" else (set(), 255)
    for _ in range(3):
        _apertar_k11(cena, lado, *primeiro)
    for _ in range(20):
        _apertar_k11(cena, lado, {"r1"}, 255)
    for _ in range(30):
        _apertar_k11(cena, lado, set(), 255)
    for _ in range(3):
        _apertar_k11(cena, lado, {"r1"}, 255)
    for _ in range(30):
        _apertar_k11(cena, lado, {"r1"}, 0)
    assert cena.tudo() == [], f"{ordem}: o acorde deixou escapar {cena.tudo()}"
    _apertar_k11(cena, lado, set())
    for _ in range(10):
        _apertar_k11(cena, lado, set(), 255)
    assert _cliques(cena) >= 1, "o gatilho solto e apertado de novo não clicou"


@LADOS
def test_o_toque_curto_nao_se_perde_e_a_janela_vencida_vale(cena: _Cena, lado: str) -> None:
    cena.pedir(**{MAO: lado}, rolagem=ACORDE, botoes={"r1": "KEY_H"}, auto_clique=DIRETO)
    _apertar_k11(cena, lado, set(), 255)
    _apertar_k11(cena, lado, set(), 255)
    for _ in range(20):
        _apertar_k11(cena, lado, set())
    assert _cliques(cena) == 1, cena.mouse()
    _apertar_k11(cena, lado, {"r1"})
    _apertar_k11(cena, lado, {"r1"})
    for _ in range(20):
        _apertar_k11(cena, lado, set())
    assert cena.teclado() == [("KEY_H", 1), ("KEY_H", 0)], cena.teclado()
    cena.limpar()
    primeiro = None
    for n in range(10):
        _apertar_k11(cena, lado, set(), 255)
        if primeiro is None and _cliques(cena):
            primeiro = n
    janela = acessivel.troca.JANELA_DO_ACORDE_S
    assert primeiro == math.ceil(janela * HZ - 1e-9), f"o primeiro clique saiu no tique {primeiro}"
    for _ in range(10):
        _apertar_k11(cena, lado, {"r1"}, 255)
    assert ("KEY_H", 1) in cena.teclado(), "o R1 depois da janela não fez a ação dele"
    assert _rolou(cena)[0] is False


def test_sem_o_acorde_o_primeiro_clique_sai_na_borda(cena: _Cena) -> None:
    cena.pedir(auto_clique=DIRETO)
    _apertar_k11(cena, "direita", set(), 255)
    assert _cliques(cena) == 1


def test_a_troca_nao_solta_o_clique_seguro_nem_deixa_residuo(cena: _Cena) -> None:
    cena.pedir(rolagem=ACORDE, botoes={"cross": "BTN_LEFT"}, auto_clique=DIRETO)
    _apertar_k11(cena, "direita", {"cross"}, raw_rx=150)
    limpo = [v for n, v in cena.mouse() if n == "REL_X"]
    mouse = cena.servico._motor_acessivel._mouse
    _apertar_k11(cena, "direita", {"cross"}, raw_rx=150)
    assert mouse._stick_carry_x != 0.0, "a medida pede um resto no cursor antes da troca"
    for _ in range(10):
        _apertar_k11(cena, "direita", {"cross", "r1"}, 255, raw_rx=150)
    assert mouse._stick_carry_x == 0.0, "a troca para a rolagem guardou o resto do cursor"
    assert ("BTN_LEFT", 0) not in cena.mouse(), "a troca soltou o clique seguro"
    antes = len(cena.mouse())
    _apertar_k11(cena, "direita", {"cross"}, raw_rx=150)
    assert [v for n, v in cena.mouse()[antes:] if n == "REL_X"] == limpo, "a troca deixou resíduo"
    assert cena.apertados() == {"BTN_LEFT"}


def _contar(cena: _Cena, segundos: float, curso: Callable[[float], int]) -> int:
    comeco, antes = cena.agora, _cliques(cena)
    while cena.agora - comeco < segundos - 1e-9:
        _apertar_k11(cena, "direita", set(), curso(cena.agora - comeco))
    feitos = _cliques(cena) - antes
    for _ in range(3):
        _apertar_k11(cena, "direita", set())
    return feitos


def test_a_forca_manda_no_tique_e_respeita_o_teto(cena: _Cena) -> None:
    forca = {"inicio_cps": 4, "teto_cps": 20, "ate_o_teto_ms": 0, "acelera": "forca"}
    pedido = cena.pedir(auto_clique=forca)
    auto = pedido.auto_clique
    assert auto is not None
    ritmos = [auto.ritmo(0.0, c) for c in (40, 80, 120, 160, 200, 255)]
    assert ritmos == sorted(set(ritmos)), ritmos
    for curso in (40, 140, 255):
        esperado = auto.ritmo(0.0, curso) * 2
        assert abs(_contar(cena, 2.0, lambda _t, c=curso: c) - esperado) <= 1.5, curso
    cena.pedir(auto_clique={"inicio_cps": 6, "teto_cps": 12, "ate_o_teto_ms": 0,
                            "acelera": "forca"})
    pela_forca = _contar(cena, 2.0, lambda t: 31 + round(224 * t / 2.0))
    cena.pedir(auto_clique={"inicio_cps": 6, "teto_cps": 12, "ate_o_teto_ms": 2000})
    pelo_tempo = _contar(cena, 2.0, lambda _t: 255)
    assert abs(pela_forca - 18) <= 1 and abs(pelo_tempo - 18) <= 1, (pela_forca, pelo_tempo)
    cena.pedir(auto_clique={**forca, "teto_cps": 100})
    assert abs(_contar(cena, 2.0, lambda _t: 255) - 60) <= 2


def test_alternando_um_aperto_liga_e_o_outro_desliga(cena: _Cena) -> None:
    cena.pedir(auto_clique={**DIRETO, "ativar": "alternando"})
    _apertar_k11(cena, "direita", set(), 255)
    for _ in range(HZ):
        _apertar_k11(cena, "direita", set())
    assert 9 <= _cliques(cena) <= 11, "o dedo solto desligou o auto-clique alternado"
    cena.limpar()
    for _ in range(HZ):
        _apertar_k11(cena, "direita", set(), 255)
    for _ in range(HZ):
        _apertar_k11(cena, "direita", set())
    assert _cliques(cena) == 0, "o segundo aperto não desligou"


def test_o_estado_da_resposta_diz_o_travado_e_a_rolagem(curto: Path, cena: _Cena) -> None:
    pedido = _ligar(auto_clique={**DIRETO, "ativar": "alternando"},
                    botoes={"r3": "__ALTERNAR_ROLAGEM__"})

    async def roteiro(_porta: Porta, pedir: Pedir, _cliente: Any) -> None:
        assert (await pedir("acessivel.ligar", pedido))["result"]["status"] == "ok"
        cena.tique(frozenset({"r3"}), r2_raw=255)
        cena.tique()
        estado = (await pedir("acessivel.ligar", pedido))["result"]["estado"]
        assert estado["analogico"] == "rolagem", estado
        [controle] = estado["controles"]
        assert controle["travado"] is True and controle["ligado"] is True, controle
        assert controle["cps"] == 10 and controle["uniq"] != UM_K11, controle

    _pela_porta(curto, cena, roteiro)


def _travar(cena: _Cena, uniq: str | None = None) -> None:
    cena.pedir(auto_clique={**DIRETO, "ativar": "alternando"},
               botoes={"r3": "__ALTERNAR_ROLAGEM__", "cross": "KEY_SPACE"})
    if uniq is None:
        cena.tique(frozenset({"r3"}), renova=True, r2_raw=255)
    else:
        cena.outros[uniq] = (frozenset({"r3"}), 0, 255)
        cena.tique(renova=True)
        cena.outros[uniq] = (frozenset(), 0, 0)
    for _ in range(5):
        cena.tique(renova=True)
    estado = acessivel.ACESSIVEL.estado()
    assert estado["analogico"] == "rolagem" and any(c["travado"] for c in estado["controles"])


def _causas(cena: _Cena) -> dict[str, Callable[[], None]]:
    def desligada() -> None:
        acessivel.ACESSIVEL.soltar("ext-a", acessivel.SOLTOU_PELO_PEDIDO)

    def prazo() -> None:
        cena.agora += 3.0

    def extensao() -> None:
        acessivel.ACESSIVEL.soltar("ext-a")

    def modo() -> None:
        cena.nativo = True

    def laco() -> None:
        acessivel.ACESSIVEL.atender(False)
        cena.tique(pronto=False)

    def controle() -> None:
        del cena.outros[DOIS]

    def estado_novo() -> None:
        cena.pedir(auto_clique={**DIRETO, "ativar": "alternando"}, botoes={"cross": "KEY_H"})

    def segundo_aperto() -> None:
        cena.outros[DOIS] = (frozenset(), 0, 255)
        cena.tique(renova=True)
        cena.outros[DOIS] = (frozenset(), 0, 0)

    return {
        acessivel.SOLTOU_PELO_PEDIDO: desligada, acessivel.SOLTOU_PELO_PRAZO: prazo,
        acessivel.SOLTOU_PELA_EXTENSAO: extensao, acessivel.SOLTOU_PELO_MODO: modo,
        acessivel.SOLTOU_PELO_LACO: laco, acessivel.SOLTOU_O_CONTROLE: controle,
        acessivel.SOLTOU_O_ESTADO_NOVO: estado_novo,
        acessivel.SOLTOU_O_SEGUNDO_APERTO: segundo_aperto}


def test_cada_causa_da_soltura_solta_tudo(cena: _Cena) -> None:
    casos = _causas(cena)
    assert set(casos) == set(acessivel.CAUSAS_DA_SOLTURA), "causa da soltura sem caso"
    for causa, provocar in casos.items():
        cena.nativo = False
        acessivel.ACESSIVEL.soltar()
        acessivel.ACESSIVEL.atender(True)
        cena.tique()
        _travar(cena, DOIS)
        provocar()
        for _ in range(3):
            cena.tique(pronto=causa != acessivel.SOLTOU_PELO_LACO)
        assert "BTN_LEFT" not in cena.apertados(), f"{causa}: o clique ficou preso"
        assert not any(c["travado"] for c in acessivel.ACESSIVEL.estado()["controles"]), causa
        cena.limpar()
        cena.outros.clear()
    cena.nativo = False


def test_o_estado_e_de_cada_controle(cena: _Cena) -> None:
    cena.pedir(rolagem=ACORDE, auto_clique={**DIRETO, "ativar": "alternando"})
    cena.outros[DOIS] = (frozenset(), 0, 255)
    cena.tique(renova=True)
    cena.outros[DOIS] = (frozenset(), 0, 0)
    cena.limpar()
    for _ in range(HZ):
        cena.tique(frozenset({"r1"}), renova=True, r2_raw=255, raw_ry=255)
    assert _rolou(cena)[0] and 9 <= _cliques(cena) <= 11, "o acorde de um calou o outro"
    cena.limpar()
    cena.tique(renova=True)
    for _ in range(HZ):
        cena.tique(renova=True)
    assert 9 <= _cliques(cena) <= 11, "o primeiro soltou o acorde e o segundo parou"


@pytest.mark.parametrize("modo", ["dualsense", "xbox", "navegacao"])
def test_em_todo_modo_o_motor_da_os_mesmos_eventos(
    cena: _Cena, monkeypatch: pytest.MonkeyPatch, modo: str,
) -> None:
    monkeypatch.setattr(sub, "modo_do_servico", lambda _d: modo)
    cena.pedir(rolagem=ACORDE, auto_clique={**DIRETO, "acelera": "forca"})
    for _ in range(3):
        _apertar_k11(cena, "direita", {"r1"})
    for _ in range(10):
        _apertar_k11(cena, "direita", {"r1"}, 255, raw_ry=255)
    assert _rolou(cena)[0] and _cliques(cena) == 0, modo
    for _ in range(3):
        _apertar_k11(cena, "direita", set())
    cena.limpar()
    assert abs(_contar(cena, 2.0, lambda _t: 255) - 20) <= 1, modo
    cena.pedir(auto_clique={**DIRETO, "ativar": "alternando"})
    cena.limpar()
    _apertar_k11(cena, "direita", set(), 255)
    for _ in range(HZ):
        _apertar_k11(cena, "direita", set())
    assert 9 <= _cliques(cena) <= 11, modo


@LADOS
def test_prender_o_clique_segura_num_toque_e_solta_no_outro(cena: _Cena, lado: str) -> None:
    cena.pedir(**{MAO: lado}, botoes={"square": "__PRENDER_CLIQUE__"})
    for _ in range(10):
        _apertar_k11(cena, lado, {"square"})
    for _ in range(10):
        _apertar_k11(cena, lado, set())
    assert cena.apertados() == {"BTN_LEFT"} and cena.mouse() == [("BTN_LEFT", 1)], cena.mouse()
    _apertar_k11(cena, lado, {"square"})
    _apertar_k11(cena, lado, set())
    assert cena.apertados() == set(), "o segundo toque não soltou o clique preso"
    cena.outros[DOIS] = (frozenset({_f(lado, "square")}), 0, 0)
    cena.tique(renova=True)
    cena.outros[DOIS] = (frozenset(), 0, 0)
    cena.tique(renova=True)
    assert cena.apertados() == {"BTN_LEFT"}, "o segundo controle não prendeu"
    del cena.outros[DOIS]
    cena.tique(renova=True)
    assert cena.apertados() == set(), "o controle saiu e o clique ficou preso"


@LADOS
def test_o_auto_clique_vale_em_qualquer_botao_e_ali_acelera_pelo_tempo(
    cena: _Cena, lado: str,
) -> None:
    pedido = cena.pedir(**{MAO: lado}, botoes={"cross": "__AUTO_CLIQUE__", "r2": "KEY_H"},
                        auto_clique={**AUTO, "acelera": "forca"})
    assert pedido.auto_clique is not None
    assert pedido.auto_clique.botao == _f(lado, "cross") and pedido.auto_clique.acelera == "tempo"
    for _ in range(HZ):
        _apertar_k11(cena, lado, {"cross"})
    assert 5 <= _cliques(cena) <= 9, cena.mouse()
    _apertar_k11(cena, lado, set(), 255)
    assert ("KEY_H", 1) in cena.teclado(), "o gatilho da mão não fez o que o mapa manda"


def _andou(cena: _Cena) -> int:
    return sum(v for n, v in cena.mouse() if n == "REL_X")


def _eixo(lado: str, valor: int) -> dict[str, int]:
    return {"rx": valor} if lado == "direita" else {"lx": valor}


@LADOS
def test_o_analogico_da_mao_de_cada_controle_move_o_cursor_do_motor(
    cena: _Cena, lado: str,
) -> None:
    cena.pedir(**{MAO: lado})
    cena.outros = {u: (frozenset(), 0, 0) for u in (DOIS, TRES, QUATRO_K11)}
    do_posto = {f"raw_{k}": v for k, v in _eixo(lado, 230).items()}
    sozinhos = []
    for quem in (UM_K11, DOIS, TRES, QUATRO_K11):
        cena.limpar()
        cena.eixos = {quem: _eixo(lado, 230)} if quem != UM_K11 else {}
        for _ in range(30):
            cena.tique(renova=True, **(do_posto if quem == UM_K11 else {}))
        sozinhos.append(_andou(cena))
    assert all(a > 0 for a in sozinhos), sozinhos
    cena.limpar()
    cena.eixos = {TRES: _eixo(lado, 230)}
    for _ in range(30):
        cena.tique(renova=True, **do_posto)
    assert abs(_andou(cena) - 2 * sozinhos[0]) <= 1, (_andou(cena), sozinhos)
    del cena.outros[TRES]
    cena.limpar()
    for _ in range(30):
        cena.tique(renova=True)
    assert _andou(cena) == 0, "quem saiu seguiu movendo"
    cena.outros[TRES] = (frozenset(), 0, 0)
    for _ in range(30):
        cena.tique(renova=True)
    assert _andou(cena) > 0, "quem voltou não moveu"


@LADOS
def test_um_controle_rola_pelo_acorde_enquanto_o_outro_move(cena: _Cena, lado: str) -> None:
    cena.pedir(**{MAO: lado}, rolagem=ACORDE, botoes={"cross": "BTN_LEFT"})
    cena.outros[DOIS] = (frozenset({_f(lado, "cross")}), 0, 0)
    cena.eixos[DOIS] = _eixo(lado, 255)
    vertical = {"raw_ry": 255} if lado == "direita" else {"raw_ly": 255}
    _apertar_k11(cena, lado, {"r1"})
    _apertar_k11(cena, lado, {"r1"}, 255)
    assert ("BTN_LEFT", 1) in cena.mouse(), "a Cruz do P2 não clicou"
    cena.limpar()
    for _ in range(10):
        _apertar_k11(cena, lado, {"r1"}, 255, **vertical)
    rolou, moveu = _rolou(cena)
    assert rolou and moveu, cena.mouse()
    for _ in range(3):
        _apertar_k11(cena, lado, set())
    assert ("BTN_LEFT", 0) not in cena.mouse(), "a troca do P1 soltou o clique do P2"


@pytest.mark.parametrize("mouse_ligado", [False, True], ids=["mouse-desligado", "mouse-ligado"])
def test_sem_pad_virtual_o_auto_clique_e_o_cursor_valem_e_o_prazo_devolve(
    cena: _Cena, mouse_ligado: bool,
) -> None:
    do_computador = MagicMock() if mouse_ligado else None
    cena.servico._mouse_device = do_computador
    cena.servico.config.mouse_emulation_enabled = mouse_ligado
    cena.pedir(auto_clique=AUTO)
    for _ in range(HZ):
        _apertar_k11(cena, "direita", set(), 255, raw_rx=255)
    assert _cliques(cena) >= 3 and _andou(cena) > 0, cena.mouse()
    cena.agora += 3.0
    for _ in range(3):
        cena.tique()
    assert not cena.apertados() and cena.servico._motor_acessivel is None
    assert cena.servico._mouse_device is do_computador
    if do_computador is not None:
        assert not do_computador.stop.called


def test_dois_controles_no_gatilho_dao_o_maior_ritmo(cena: _Cena) -> None:
    cena.pedir(auto_clique={"inicio_cps": 4, "teto_cps": 20, "ate_o_teto_ms": 0,
                            "acelera": "forca"})
    _apertar_k11(cena, "direita", set(), 120)
    _apertar_k11(cena, "direita", set(), 120)
    _apertar_k11(cena, "direita", set(), 120)
    cena.outros[DOIS] = (frozenset(), 0, 255)
    cena.limpar()
    for _ in range(2 * HZ):
        _apertar_k11(cena, "direita", set(), 120)
    controles = {c["uniq"]: c["cps"] for c in acessivel.ACESSIVEL.estado()["controles"]}
    maior = max(controles.values())
    assert controles[UM_K11] < controles[DOIS] == maior, controles
    assert abs(_cliques(cena) / 2 - maior) <= 1, (_cliques(cena), controles)
    assert _cliques(cena) / 2 <= acessivel.cps_maximo(HZ)


def _gravar(cena: _Cena, secao: str, campos: dict[str, Any]) -> None:
    from hefesto_dualsense4unix.core import ativacao_de_botao, filtro_de_botao
    from hefesto_dualsense4unix.integrations import uinput_mouse
    from hefesto_dualsense4unix.profiles import schema

    store = cena.servico.store
    if secao == "ativacao":
        modelo = schema.ProfileAtivacaoConfig(**campos)
        ativacao_de_botao.definir_ativo(store, ativacao_de_botao.montar(modelo))
        filtro_de_botao.definir_ativo(store, filtro_de_botao.montar(modelo))
    elif secao == "cursor":
        uinput_mouse.definir_ajuste_ativo(
            store, uinput_mouse.montar_o_ajuste(schema.ProfileCursorConfig(**campos)))
    elif secao == "velocidade":
        cena.servico.config.mouse_speed = campos["cursor"]
        cena.servico.config.mouse_scroll_speed = campos["rolagem"]


SOLTO: dict[str, Any] = {}


CRUZ = {"botoes": {"cross"}}


QUADRADO = {"botoes": {"square"}}


CURSOR_CHEIO = {"raw_rx": 255}


ACORDE_E_ROLA = [{"botoes": {"r1"}}, {"botoes": {"r1"}, "curso": 255},
                 *[{"botoes": {"r1"}, "curso": 255, "raw_ry": 255}] * 10, SOLTO, SOLTO, SOLTO]


ATIV = "ativacao"


FONTE_UNICA: dict[str, tuple[tuple[str, dict[str, Any]] | None, tuple[str, dict[str, Any]],
                             list[dict[str, Any]]]] = {
    f"{ATIV}.repique_ms": (None, (ATIV, {"repique_ms": 100}),
                            [CRUZ, SOLTO, CRUZ, *[SOLTO] * 10]),
    f"{ATIV}.aperto_minimo_ms": (None, (ATIV, {"aperto_minimo_ms": 200}),
                                  [CRUZ, *[SOLTO] * 20]),
    f"{ATIV}.travar": (None, (ATIV, {"travar": ["cross"]}), [CRUZ, *[SOLTO] * 10]),
    f"{ATIV}.alternar": (None, (ATIV, {"alternar": ["cross"]}), [CRUZ, *[SOLTO] * 10]),
    f"{ATIV}.repetir": (None, (ATIV, {"repetir": ["cross"]}), [*[CRUZ] * HZ, SOLTO]),
    f"{ATIV}.longo": (None, (ATIV, {"longo": {"cross": "square"}}),
                       [*[CRUZ] * HZ, *[SOLTO] * 3]),
    f"{ATIV}.duplo": (None, (ATIV, {"duplo": {"cross": "square"}}),
                       [CRUZ, SOLTO, CRUZ, *[SOLTO] * 30]),
    "cursor.zona_morta": (None, ("cursor", {"zona_morta": 60}), [{"raw_rx": 165}] * 30),
    "cursor.curva": (None, ("cursor", {"curva": 3.0}), [{"raw_rx": 200}] * 30),
    "cursor.precisao_botao": (None, ("cursor", {"precisao_botao": "square"}),
                              [{**QUADRADO, **CURSOR_CHEIO}] * 30),
    "cursor.precisao": (("cursor", {"precisao_botao": "square"}),
                        ("cursor", {"precisao_botao": "square", "precisao": 100}),
                        [{**QUADRADO, **CURSOR_CHEIO}] * 30),
    "cursor.permanencia_ms": (None, ("cursor", {"permanencia_ms": 400}),
                              [*[CURSOR_CHEIO] * 10, *[SOLTO] * 40]),
    "cursor.clique_travado": (None, ("cursor", {"clique_travado": "square"}),
                              [QUADRADO, *[SOLTO] * 5]),
    "cursor.velocidade": (None, ("velocidade", {"cursor": 12, "rolagem": 1}),
                          [CURSOR_CHEIO] * 30),
    "rolagem.velocidade": (None, ("velocidade", {"cursor": 6, "rolagem": 5}), ACORDE_E_ROLA),
}


def _rodar(cena: _Cena, roteiro: list[dict[str, Any]]) -> list[tuple[str, int]]:
    cena.limpar()
    for quadro in roteiro:
        quadro = dict(quadro)
        _apertar_k11(cena, "direita", set(quadro.pop("botoes", ())), quadro.pop("curso", 0),
                 **quadro)
    return cena.tudo()


@pytest.mark.parametrize("campo", sorted(acessivel.FONTE_DO_MOTOR))
def test_o_motor_le_da_fonte_unica_no_tique_seguinte(cena: _Cena, campo: str) -> None:
    assert set(FONTE_UNICA) == set(acessivel.FONTE_DO_MOTOR), "linha da fonte única sem caso"
    antes, depois, roteiro = FONTE_UNICA[campo]
    if antes is not None:
        _gravar(cena, *antes)
    cena.pedir(rolagem=ACORDE, botoes={"cross": "KEY_SPACE", "square": "KEY_H"})
    primeiro = _rodar(cena, roteiro)
    _gravar(cena, *depois)
    segundo = _rodar(cena, roteiro)
    assert primeiro != segundo, f"{campo}: o motor não leu o que a janela gravou"


def _o_bloco(cena: _Cena) -> dict[str, Any]:

    entradas: list[dict[str, Any]] = [{"uniq": UM_K11}, {"uniq": DOIS}]
    falso = types.SimpleNamespace(store=cena.servico.store, daemon=cena.servico)
    IpcHandlersMixin._merge_acessibilidade(falso, entradas)  # type: ignore[arg-type]
    return {e["uniq"]: e["acessibilidade"].get("acessivel") for e in entradas}


def test_o_estado_completo_e_a_resposta_saem_da_mesma_funcao(curto: Path, cena: _Cena) -> None:
    pedido = _ligar(auto_clique={**DIRETO, "ativar": "alternando"})
    assert _o_bloco(cena) == {UM_K11: None, DOIS: None}

    async def roteiro(_porta: Porta, pedir: Pedir, _cliente: Any) -> None:
        assert (await pedir("acessivel.ligar", pedido))["result"]["status"] == "ok"
        cena.outros[DOIS] = (frozenset(), 0, 255)
        cena.tique()
        cena.outros[DOIS] = (frozenset(), 0, 0)
        cena.tique()
        resposta = (await pedir("acessivel.ligar", pedido))["result"]
        bloco = _o_bloco(cena)
        itens = resposta["estado"]["controles"]
        assert len(itens) == 2 and itens[1]["travado"], itens
        for uniq, item in zip((UM_K11, DOIS), itens, strict=True):
            assert bloco[uniq]["valendo"] == resposta["valendo"]
            assert {**bloco[uniq]["estado"], "uniq": item["uniq"]} == item, (bloco, item)

    _pela_porta(curto, cena, roteiro)
    for causa, provocar in _causas(cena).items():
        cena.nativo = False
        acessivel.ACESSIVEL.soltar()
        acessivel.ACESSIVEL.atender(True)
        cena.tique()
        _travar(cena, DOIS)
        provocar()
        for _ in range(3):
            cena.tique(pronto=causa != acessivel.SOLTOU_PELO_LACO)
        bloco = _o_bloco(cena)
        if acessivel.ACESSIVEL.vale() is None:
            assert bloco == {UM_K11: None, DOIS: None}, causa
        else:
            assert not any(b["estado"] and b["estado"]["travado"] for b in bloco.values()), causa
        cena.outros.clear()
    cena.nativo = False


def test_o_gatilho_do_auto_clique_segue_a_rampa_com_o_repetir_ligado(cena: _Cena) -> None:
    cena.pedir(auto_clique=AUTO)
    for _ in range(HZ):
        _apertar_k11(cena, "direita", set(), 255)
    sem_repetir = _cliques(cena)
    for _ in range(3):
        _apertar_k11(cena, "direita", set())
    _gravar(cena, ATIV, {"repetir": ["r2"], "repete_por_segundo": 20,
                               "repete_apos_ms": 100})
    cena.limpar()
    for _ in range(HZ):
        _apertar_k11(cena, "direita", set(), 255)
    assert abs(_cliques(cena) - sem_repetir) <= 1, (_cliques(cena), sem_repetir)


STEAM = "steam"


NAVEGAM = frozenset({"dpad_up", "dpad_down", "dpad_left", "dpad_right", "cross", "circle"})


class _RelogioK12:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


class _Teclado:
    def __init__(self, abre: bool = True) -> None:
        self.abre = abre
        self.parado = False
        self.entregas: list[frozenset[str]] = []

    def start(self) -> bool:
        return self.abre

    def stop(self) -> None:
        self.parado = True

    def dispatch(self, botoes: frozenset[str]) -> None:
        self.entregas.append(frozenset(botoes))


def _dono(teclado: _Teclado | None = None, relogio: _RelogioK12 | None = None,
          ligado: bool = True) -> tuple[dono.BigPicture, _Teclado, _RelogioK12]:
    t = teclado or _Teclado()
    r = relogio or _RelogioK12()
    return dono.BigPicture(ligado=ligado, teclado=lambda: t, relogio=r), t, r


def _daemon_k12(modo: str, classe: str | None = STEAM) -> Any:
    return SimpleNamespace(
        store=SimpleNamespace(window_detect_current_class=classe), _modo_de_mentira=modo)


@pytest.fixture
def _o_modo_vivo_e_o_do_duble(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        hotkey, "modo_vigente", lambda d: getattr(d, "_modo_de_mentira", hotkey.MODO_NATIVO))


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
@pytest.mark.parametrize("modo,quem", [
    (hotkey.MODO_NATIVO, hotkey.LE_A_STEAM),
    (hotkey.MODO_STEAM_INPUT, hotkey.LE_A_STEAM),
    (hotkey.PONTE_DUALSENSE, hotkey.LE_O_HEFESTO),
    (hotkey.PONTE_XBOX, hotkey.LE_O_HEFESTO),
    (hotkey.PONTE_MOUSE_TECLADO, hotkey.LE_O_HEFESTO),
    (hotkey.MODO_NINTENDO, hotkey.LE_O_HEFESTO),
])
def test_1_cada_um_dos_cinco_modos_tem_quem_lhe_le_o_controle(modo: str, quem: str) -> None:
    assert hotkey.quem_le_o_controle(_daemon_k12(modo)) == quem
    assert set(hotkey.QUEM_LE_O_CONTROLE) == {
        hotkey.MODO_NATIVO, hotkey.MODO_STEAM_INPUT, hotkey.PONTE_DUALSENSE,
        hotkey.PONTE_XBOX, hotkey.PONTE_MOUSE_TECLADO, hotkey.MODO_NINTENDO,
    }, "a tabela não cobre os seis modos"


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_1_na_duvida_o_controle_e_do_hefesto() -> None:
    assert hotkey.quem_le_o_controle(_daemon_k12("modo que não existe")) == hotkey.LE_O_HEFESTO


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
@pytest.mark.parametrize("modo,age", [
    (hotkey.MODO_NATIVO, False),
    (hotkey.MODO_STEAM_INPUT, False),
    (hotkey.PONTE_DUALSENSE, True),
    (hotkey.PONTE_XBOX, True),
    (hotkey.PONTE_MOUSE_TECLADO, True),
    (hotkey.MODO_NINTENDO, True),
])
def test_1_o_hefesto_so_entra_onde_o_controle_e_dele(modo: str, age: bool) -> None:
    bp, teclado, _ = _dono()
    d = _daemon_k12(modo)
    ficam, _ = bp.rotear(d, None, frozenset({"dpad_down", "cross", "square"}))
    if age:
        assert ficam == frozenset({"square"}), f"no {modo} os botões de navegar não saíram"
        assert teclado.entregas[-1] == frozenset({"dpad_down", "cross"})
    else:
        assert ficam == frozenset({"dpad_down", "cross", "square"}), (
            f"no {modo} a Steam lê o físico, e o Hefesto roubou botão")
        assert teclado.entregas == []


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_2_so_com_a_steam_na_frente() -> None:
    bp, teclado, _ = _dono()
    sozinho = frozenset({"dpad_up", "square"})
    fora = _daemon_k12(hotkey.PONTE_DUALSENSE, classe="firefox")
    assert bp.rotear(fora, None, sozinho) == (sozinho, frozenset())
    sem_janela = _daemon_k12(hotkey.PONTE_DUALSENSE, classe=None)
    assert bp.rotear(sem_janela, None, sozinho) == (sozinho, frozenset())
    jogo = _daemon_k12(hotkey.PONTE_DUALSENSE, classe="steam_app_1234")
    assert bp.rotear(jogo, None, sozinho) == (sozinho, frozenset())
    assert teclado.entregas == []
    for classe in ("steam", "steamwebhelper"):
        d = _daemon_k12(hotkey.PONTE_DUALSENSE, classe=classe)
        assert bp.rotear(d, None, sozinho)[0] == frozenset({"square"}), classe


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_2_desligado_nao_faz_nada_e_nao_abre_teclado() -> None:
    bp, teclado, _ = _dono(ligado=False)
    d = _daemon_k12(hotkey.PONTE_XBOX)
    botoes = frozenset({"dpad_up", "cross"})
    assert bp.rotear(d, None, botoes) == (botoes, frozenset())
    assert teclado.entregas == [] and bp._teclado is None


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_2_sair_da_steam_solta_a_tecla_e_devolve_os_botoes() -> None:
    bp, teclado, _ = _dono()
    na_steam = _daemon_k12(hotkey.PONTE_DUALSENSE)
    bp.rotear(na_steam, None, frozenset({"dpad_down"}))
    assert teclado.entregas[-1] == frozenset({"dpad_down"})
    fora = _daemon_k12(hotkey.PONTE_DUALSENSE, classe="firefox")
    ficam, _ = bp.rotear(fora, None, frozenset({"dpad_down"}))
    assert ficam == frozenset({"dpad_down"}), "fora da Steam o direcional tem de voltar ao pad"
    assert teclado.entregas[-1] == frozenset(), "a tecla ficou presa ao sair da Steam"


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_2_desligar_solta_tudo_e_fecha_o_teclado() -> None:
    bp, teclado, _ = _dono()
    bp.rotear(_daemon_k12(hotkey.PONTE_DUALSENSE), None, frozenset({"cross"}))
    bp.definir(False)
    assert teclado.parado and bp._teclado is None
    assert bp.ligado is False


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_3_so_o_direcional_a_cruz_e_o_circulo_viram_tecla() -> None:
    from hefesto_dualsense4unix.integrations.uinput_keyboard import SUPPORTED_KEYS

    assert dono.BOTOES_QUE_NAVEGAM == NAVEGAM
    assert dono.TECLAS == {
        "dpad_up": ("KEY_UP",), "dpad_down": ("KEY_DOWN",), "dpad_left": ("KEY_LEFT",),
        "dpad_right": ("KEY_RIGHT",), "cross": ("KEY_ENTER",), "circle": ("KEY_ESC",)}
    for teclas in dono.TECLAS.values():
        assert set(teclas) <= set(SUPPORTED_KEYS), "o teclado virtual não tem a tecla"
    bp, _, _ = _dono()
    resto = frozenset({"square", "triangle", "r1", "l1", "r2_btn", "l2_btn", "start"})
    ficam, _ = bp.rotear(_daemon_k12(hotkey.PONTE_DUALSENSE), None, NAVEGAM | resto)
    assert ficam == resto, "um botão que não navega saiu do pad"


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_3_o_toque_curto_vira_aperto_e_solta() -> None:
    bp, teclado, _ = _dono()
    d = _daemon_k12(hotkey.PONTE_XBOX)
    ficam, soltos = bp.rotear(d, None, frozenset(), frozenset({"cross", "square"}))
    assert soltos == frozenset({"square"}), "o toque da Cruz tem de sair da lista de soltos"
    assert ficam == frozenset()
    assert teclado.entregas == [frozenset({"cross"}), frozenset()], teclado.entregas


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_4_o_p2_e_o_p3_navegam_o_big_picture() -> None:
    bp, teclado, _ = _dono()
    d = _daemon_k12(hotkey.PONTE_DUALSENSE)
    bp.rotear(d, None, frozenset({"dpad_up"}))
    bp.rotear(d, P2, frozenset({"cross"}))
    assert teclado.entregas[-1] == frozenset({"dpad_up", "cross"})
    bp.rotear(d, P3, frozenset({"circle", "dpad_up"}))
    assert teclado.entregas[-1] == frozenset({"dpad_up", "cross", "circle"})
    bp.rotear(d, P2, frozenset())
    assert teclado.entregas[-1] == frozenset({"dpad_up", "circle"}), (
        "plataforma.big_picture: soltar a Cruz do P2 não solta a seta do P1 e do P3")


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_4_a_fonte_que_some_nao_deixa_a_tecla_presa() -> None:
    bp, teclado, relogio = _dono()
    d = _daemon_k12(hotkey.PONTE_DUALSENSE)
    bp.rotear(d, P2, frozenset({"dpad_down"}))
    relogio.agora += dono.VALIDADE_DA_FONTE_S + 0.1
    bp.rotear(d, None, frozenset())
    assert teclado.entregas[-1] == frozenset(), "o P2 saiu e a seta ficou apertada"


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_5_sem_uinput_o_hefesto_nao_rouba_botao_nenhum() -> None:
    bp, _, _ = _dono(teclado=_Teclado(abre=False))
    d = _daemon_k12(hotkey.PONTE_DUALSENSE)
    botoes = frozenset({"dpad_up", "cross"})
    assert bp.rotear(d, None, botoes) == (botoes, frozenset())
    assert bp._falhou is True


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_6_o_bloco_diz_ligado_agindo_e_quem_le() -> None:
    bp, _, _ = _dono()
    assert bp.bloco(_daemon_k12(hotkey.PONTE_DUALSENSE)) == {
        "ligado": True, "agindo": True, "quem_le": "hefesto", "na_steam": "big-picture"}
    assert bp.bloco(_daemon_k12(hotkey.MODO_NATIVO)) == {
        "ligado": True, "agindo": False, "quem_le": "steam", "na_steam": "big-picture"}
    assert bp.bloco(_daemon_k12(hotkey.PONTE_XBOX, classe="firefox"))["agindo"] is False
    apagado, _, _ = _dono(ligado=False)
    assert apagado.bloco(_daemon_k12(hotkey.PONTE_XBOX)) == {
        "ligado": False, "agindo": False, "quem_le": None, "na_steam": "big-picture"}


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_7_a_escolha_e_guardada_e_nasce_desligada() -> None:

    assert load_big_picture() is False, "sem arquivo, o Modo Big Picture nasce desligado"
    assert dono.BigPicture.da_sessao().ligado is False
    bp, _, _ = _dono(ligado=False)
    bp.definir(True)
    assert load_big_picture() is True
    assert dono.BigPicture.da_sessao().ligado is True
    bp.definir(False)
    assert load_big_picture() is False


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_7_o_daemon_define_e_devolve_o_bloco() -> None:
    d = Daemon(controller=FakeController(transport="bt"), config=DaemonConfig())
    antes = d.config.mouse_emulation_enabled
    bloco = d.definir_o_big_picture(True)
    assert bloco["ligado"] is True and set(bloco) == {"ligado", "agindo", "quem_le", "na_steam"}
    assert d.config.mouse_emulation_enabled == antes, "ligar o Big Picture mexeu no mouse"

    assert load_big_picture() is True
    assert d.definir_o_big_picture(False)["ligado"] is False
    assert load_big_picture() is False


class _PonteQueAnota:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    def resultado(self, metodo: str, **kw: Any) -> dict[str, Any]:
        self.chamadas.append((metodo, kw))
        return {"status": "ok"}


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_8_a_pilula_steam_liga_e_desliga_o_big_picture_pelo_daemon() -> None:
    from hefesto_dualsense4unix.interface import pacotes

    def com(ligado: bool) -> Any:
        return pacotes.Contexto(state={"navegacao": {"big_picture": {"ligado": ligado}}},
                                mesa=[], conectados=[], estados={})

    ponte = _PonteQueAnota()
    for ctx, gesto, valor in ((com(False), a06.PERMITIR, a06.PERMITIR_STEAM),
                              (com(True), a06.PERMITIR, a06.PERMITIR_STEAM),
                              (com(True), "na-steam", a06.NA_STEAM_BIG_PICTURE)):
        fn = pacotes.gesto_da_pagina("06-navegacao.html", gesto)
        assert fn is not None, f"o gesto «{gesto}» da 06 continua sem atendente"
        fn(ctx, {"valor": valor}, ponte)
    assert ponte.chamadas == [
        ("navegacao.big_picture.set", {"ligado": True, "origin": "manual"}),
        ("navegacao.big_picture.set", {"ligado": False, "origin": "manual"}),
        ("navegacao.big_picture.set",
         {"ligado": True, "na_steam": "big-picture", "origin": "manual"})]
    assert pacotes.gesto_da_pagina("06-navegacao.html", "quem-navega") is None
    permitir = pacotes.gesto_da_pagina("06-navegacao.html", a06.PERMITIR)
    with pytest.raises(ValueError):
        permitir(com(False), {"valor": "Talvez"}, ponte)


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_8_a_pilula_steam_acesa_vem_da_bandeira_do_daemon() -> None:

    def com(bp: bool) -> dict:
        return {"navegacao": {"tipo": "interna", "big_picture": {"ligado": bp}}}

    assert a06.pilula_acesa(com(True), a06.PERMITIR_STEAM) is True
    assert a06.pilula_acesa(com(False), a06.PERMITIR_STEAM) is False
    assert a06.pilula_acesa({}, a06.PERMITIR_STEAM) is None


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_8_a_tela_pinta_o_que_o_daemon_diz_e_nao_afirma_sem_ele() -> None:

    ligado = {"navegacao": {"interna_ligada": False, "tipo": "interna", "foco": False,
                            "big_picture": {"ligado": True, "agindo": False,
                                            "quem_le": "hefesto"}}}
    desligado = {"navegacao": {"interna_ligada": False, "tipo": "interna", "foco": False,
                               "big_picture": {"ligado": False}}}
    assert a06.big_picture_ligado(ligado) is True
    assert a06.big_picture_ligado(desligado) is False
    assert a06.big_picture_ligado({}) is None, "sem o bloco do daemon a tela afirmou um lado"
    assert a06.big_picture_ligado({"navegacao": {"tipo": "interna"}}) is None


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_8_o_big_picture_esta_no_metodo_e_na_prova_da_aba() -> None:

    assert "navegacao.big_picture.set" in a06.METODOS
    provas = [p for p in a06.PROVAS if p["gesto"] == "na-steam"]
    assert {p["chama"][0][2]["na_steam"] for p in provas} == {
        a06.NA_STEAM_BIG_PICTURE, a06.NA_STEAM_PADRAO}


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_9_o_state_full_traz_o_bloco_dentro_do_navegacao() -> None:

    d = Daemon(controller=FakeController(transport="bt"), config=DaemonConfig())
    d.definir_a_navegacao_interna(ligada=False)
    d.definir_o_big_picture(True)

    class _Eu:
        daemon = d
        _navegacao_payload = IpcHandlersMixin._navegacao_payload

    bloco = _Eu()._navegacao_payload()  # type: ignore[no-untyped-call]
    assert bloco is not None and bloco["big_picture"]["ligado"] is True


class _Pad:
    def __init__(self) -> None:
        self.buttons: list[frozenset[str]] = []

    def forward_analog(self, **kw: int) -> None:
        pass

    def forward_buttons(self, pressed: frozenset[str]) -> None:
        self.buttons.append(pressed)


def _ligado_no_daemon(teclado: _Teclado) -> dono.BigPicture:
    return dono.BigPicture(ligado=True, teclado=lambda: teclado)


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_10_o_primario_com_o_pad_virtual_nao_manda_a_seta_ao_pad(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    store = SimpleNamespace(udp_trigger_thresholds=(0, 0), window_detect_current_class=STEAM)
    remap.definir_ativo(store, None)
    pad = _Pad()
    teclado = _Teclado()
    estado = SimpleNamespace(raw_lx=128, raw_ly=128, raw_rx=128, raw_ry=128, l2_raw=0, r2_raw=0)
    daemon = SimpleNamespace(store=store, _gamepad_device=pad, _big_picture=_ligado_no_daemon(
        teclado), _modo_de_mentira=hotkey.PONTE_DUALSENSE)
    gp.dispatch_gamepad(daemon, estado, frozenset({"dpad_down", "r2_btn"}))
    assert pad.buttons == [frozenset({"r2_btn"})], f"o primário mandou {pad.buttons} ao pad"
    assert teclado.entregas[-1] == frozenset({"dpad_down"})


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_a_troca_do_perfil_e_a_da_peca_chegam_ao_pad_de_cada_controle(
        monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    store = SimpleNamespace(udp_trigger_thresholds=(0, 0), window_detect_current_class="jogo")
    remap.definir_ativo(store, {"cross": "circle"}, {OUTRO: {"cross": "triangle"}})
    estado = SimpleNamespace(raw_lx=128, raw_ly=128, raw_rx=128, raw_ry=128, l2_raw=0, r2_raw=0)
    try:
        for uniq, papel in ((UM, "circle"), (OUTRO, "triangle")):
            pad = _Pad()
            daemon = SimpleNamespace(
                store=store, _gamepad_device=pad, controller=SimpleNamespace(primary_uniq=uniq),
                _big_picture=dono.BigPicture(ligado=False), _modo_de_mentira=hotkey.PONTE_DUALSENSE)
            gp.dispatch_gamepad(daemon, estado, frozenset({"cross", "l1"}))
            assert pad.buttons == [frozenset({papel, "l1"})], f"entrada.troca {uniq}: {pad.buttons}"
    finally:
        remap.definir_ativo(store, None)


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
def test_10_o_secundario_navega_o_big_picture_e_o_analogico_segue() -> None:
    store = SimpleNamespace(window_detect_current_class=STEAM)
    remap.definir_ativo(store, None)
    teclado = _Teclado()
    daemon = SimpleNamespace(
        store=store, controller=SimpleNamespace(), identity_registry=None,
        config=SimpleNamespace(coop_enabled=True, gamepad_flavor="dualsense"),
        _gamepad_device=object(), _coop_manager=None, _navegacao_interna=None,
        _big_picture=_ligado_no_daemon(teclado), _modo_de_mentira=hotkey.PONTE_XBOX)
    mgr = CoopManager(daemon)
    snap = SimpleNamespace(lx=200, ly=128, rx=128, ry=128, l2_raw=0, r2_raw=0,
                           buttons_pressed=frozenset({"cross", "l2_btn"}))
    pad = _Pad()
    mgr._players[P2] = _SecondaryPlayer(
        identity=P2, evdev_path="/dev/input/event9",
        reader=SimpleNamespace(grab_state="held", snapshot=lambda: snap),
        player_index=2, vpad=pad)  # type: ignore[arg-type]
    mgr.forward_all()
    assert pad.buttons == [frozenset({"l2_btn"})], f"o P2 mandou {pad.buttons} ao pad"
    assert teclado.entregas[-1] == frozenset({"cross"}), "a Cruz do P2 não virou Enter"


@pytest.mark.usefixtures("_o_modo_vivo_e_o_do_duble")
@pytest.mark.parametrize("transporte", ["usb", "bt"])
def test_10_a_parada_do_daemon_fecha_o_teclado_do_dono(transporte: str) -> None:
    from unittest.mock import MagicMock

    bp, teclado, _ = _dono()
    bp.rotear(_daemon_k12(hotkey.PONTE_DUALSENSE), None, frozenset({"cross"}))
    assert bp._teclado is teclado and not teclado.parado
    d = Daemon(
        controller=FakeController(transport=transporte),
        config=DaemonConfig(
            poll_hz=200, ipc_enabled=False, udp_enabled=False,
            autoswitch_enabled=False, mouse_emulation_enabled=False,
            keyboard_emulation_enabled=False,
        ),
    )
    d._gamepad_device = MagicMock()
    d._dispatch_gamepad_emulation = lambda estado, botoes: None  # type: ignore[method-assign]
    d._big_picture = bp

    async def _rodar_e_parar() -> None:
        tarefa = asyncio.create_task(d.run())
        for _ in range(500):
            if d._reconnect_task is not None:
                break
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.05)
        d.stop()
        await asyncio.wait_for(tarefa, 10)

    asyncio.run(_rodar_e_parar())
    assert teclado.parado and bp._teclado is None, (
        f"pelo {transporte}, a parada do daemon deixou o teclado do Big Picture aberto")


JOGO_DE_LANCADOR = "jogo-de-lancador.x86_64"


_A_PORTA_DO_CADERNO = jogos_locais.jogos_de_janela_prontos


@pytest.fixture
def _sem_notificacao(monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    avisos: list[bool] = []
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.desktop_notifications."
        "notify_emulation_suppressed",
        avisos.append,
    )
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.jogos_locais.jogos_de_janela_prontos", lambda: []
    )
    return avisos


@pytest.fixture
def daemon() -> Daemon:
    return Daemon(controller=FakeController())


def _perfil_de_jogo(flavor: Literal["dualsense", "xbox"] = "dualsense") -> Profile:
    return Profile(
        name="jogo_com_modo_jogo",
        match=MatchCriteria(window_class=[JOGO]),
        priority=80,
        suppress_desktop_emulation=True,
        mode=ProfileModeConfig(kind="gamepad", gamepad_flavor=flavor, caminho=flavor),
    )


def _foco_k13(daemon: Daemon, classe: str) -> None:
    daemon.store.record_window_detect_read("x11", classe)


def _passa_e_segue_k13(daemon: Daemon, relogio: _Relogio, seg: float) -> str:
    relogio.passa(seg)
    return daemon.seguir_o_foco_na_supressao()


def _fora_do_jogo_ate_soltar(daemon: Daemon, relogio: _Relogio) -> str:
    daemon.seguir_o_foco_na_supressao()
    espera = FOLGA_FORA_DO_JOGO_SEC + LEITURA_DO_FOCO_DA_SUPRESSAO_SEC
    return _passa_e_segue_k13(daemon, relogio, espera)


@pytest.mark.usefixtures("_sem_notificacao")
def test_foco_na_area_de_trabalho_devolve_e_foco_no_jogo_cala(
    relogio: _Relogio, daemon: Daemon
) -> None:
    _foco_k13(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    assert daemon._emulation_suppressed is True

    _foco_k13(daemon, AREA_DE_TRABALHO)
    assert _fora_do_jogo_ate_soltar(daemon, relogio) == SEGUIU_SOLTOU
    assert daemon._emulation_suppressed is False

    _foco_k13(daemon, JOGO)
    assert _passa_e_segue_k13(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC) == SEGUIU_CALOU
    assert daemon._emulation_suppressed is True


@pytest.mark.usefixtures("_sem_notificacao")
def test_a_interface_em_foco_devolve_o_mouse(relogio: _Relogio, daemon: Daemon) -> None:
    _foco_k13(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    _foco_k13(daemon, A_INTERFACE)
    _fora_do_jogo_ate_soltar(daemon, relogio)
    assert daemon._emulation_suppressed is False


@pytest.mark.usefixtures("_sem_notificacao")
def test_o_pisca_do_alt_tab_nao_solta(relogio: _Relogio, daemon: Daemon) -> None:
    _foco_k13(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    _foco_k13(daemon, AREA_DE_TRABALHO)
    daemon.seguir_o_foco_na_supressao()
    assert _passa_e_segue_k13(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC) == SEGUIU_ESPERA
    _foco_k13(daemon, JOGO)
    _passa_e_segue_k13(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC)
    _foco_k13(daemon, AREA_DE_TRABALHO)
    _passa_e_segue_k13(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC)
    assert daemon._emulation_suppressed is True


@pytest.mark.usefixtures("_sem_notificacao")
def test_o_gesto_manual_vence_ate_a_troca_de_perfil(relogio: _Relogio, daemon: Daemon) -> None:
    _foco_k13(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    daemon.set_emulation_suppressed(False)
    assert daemon._supressao_do_perfil_pede is False

    _foco_k13(daemon, AREA_DE_TRABALHO)
    _passa_e_segue_k13(daemon, relogio, 5.0)
    _foco_k13(daemon, JOGO)
    assert _passa_e_segue_k13(daemon, relogio, 5.0) == SEGUIU_SEM_OPINIAO
    assert daemon._emulation_suppressed is False

    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="manual")
    assert daemon._emulation_suppressed is True
    assert daemon._supressao_do_perfil_pede is True


@pytest.mark.usefixtures("_sem_notificacao")
def test_o_gesto_manual_que_cala_fica_calado_fora_do_jogo(
    relogio: _Relogio, daemon: Daemon
) -> None:
    daemon.set_emulation_suppressed(True)
    _foco_k13(daemon, AREA_DE_TRABALHO)
    _passa_e_segue_k13(daemon, relogio, 5.0)
    _passa_e_segue_k13(daemon, relogio, 5.0)
    assert daemon._emulation_suppressed is True


@pytest.mark.usefixtures("_sem_notificacao")
@pytest.mark.parametrize("flavor", ["dualsense", "xbox"])
def test_a_regra_e_a_mesma_em_todo_modo_e_nao_toca_o_pad_virtual(
    relogio: _Relogio,
    daemon: Daemon,
    monkeypatch: pytest.MonkeyPatch,
    flavor: Literal["dualsense", "xbox"],
) -> None:
    tocou: list[str] = []
    daemon._gamepad_device = object()
    for nome in ("_stop_gamepad_emulation", "set_gamepad_emulation", "_start_gamepad_emulation"):
        monkeypatch.setattr(daemon, nome, lambda *a, _n=nome, **k: tocou.append(_n), raising=False)
    daemon.config.gamepad_flavor = flavor

    _foco_k13(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(flavor), origin="launch")
    _foco_k13(daemon, AREA_DE_TRABALHO)
    _fora_do_jogo_ate_soltar(daemon, relogio)
    assert daemon._emulation_suppressed is False
    _foco_k13(daemon, JOGO)
    _passa_e_segue_k13(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC)
    assert daemon._emulation_suppressed is True
    assert tocou == []
    assert daemon._gamepad_device is not None


@pytest.mark.usefixtures("_sem_notificacao")
def test_o_vai_e_vem_do_foco_nao_notifica_o_desktop(
    relogio: _Relogio, daemon: Daemon, _sem_notificacao: list[bool]
) -> None:
    _foco_k13(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    avisos_do_perfil = list(_sem_notificacao)
    _foco_k13(daemon, AREA_DE_TRABALHO)
    _fora_do_jogo_ate_soltar(daemon, relogio)
    _foco_k13(daemon, JOGO)
    _passa_e_segue_k13(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC)
    assert _sem_notificacao == avisos_do_perfil


@pytest.mark.usefixtures("_sem_notificacao")
def test_perfil_de_programa_comum_segue_o_que_sempre_fez(
    relogio: _Relogio, daemon: Daemon
) -> None:
    comum = Profile(
        name="navegador_calado",
        match=MatchCriteria(window_class=["firefox"]),
        priority=10,
        suppress_desktop_emulation=True,
    )
    _foco_k13(daemon, "firefox")
    daemon.apply_profile_suppression(True, profile=comum, origin="autoswitch")
    _foco_k13(daemon, AREA_DE_TRABALHO)
    _passa_e_segue_k13(daemon, relogio, 5.0)
    assert _passa_e_segue_k13(daemon, relogio, 5.0) == SEGUIU_SEM_OPINIAO
    assert daemon._emulation_suppressed is True


@pytest.mark.usefixtures("_sem_notificacao")
def test_perfil_novo_sem_a_supressao_solta_ao_sair_do_jogo(
    relogio: _Relogio, daemon: Daemon
) -> None:
    _foco_k13(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    outro = Profile(
        name="outro_jogo",
        match=MatchCriteria(window_class=["steam_app_9"]),
        priority=80,
        mode=ProfileModeConfig(kind="gamepad", gamepad_flavor="dualsense", caminho="dualsense"),
    )
    daemon.apply_profile_suppression(False, profile=outro, origin="autoswitch")
    assert daemon._emulation_suppressed is True
    _foco_k13(daemon, AREA_DE_TRABALHO)
    _fora_do_jogo_ate_soltar(daemon, relogio)
    assert daemon._emulation_suppressed is False
    assert daemon._suppress_from_profile is False
    _foco_k13(daemon, JOGO)
    _passa_e_segue_k13(daemon, relogio, 5.0)
    assert daemon._emulation_suppressed is False


@pytest.mark.usefixtures("_sem_notificacao")
def test_catch_all_sem_opiniao_nao_tira_o_pedido(relogio: _Relogio, daemon: Daemon) -> None:
    _foco_k13(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    geral = Profile(name="perfil_geral", match=MatchAny(), priority=0)
    daemon.apply_profile_suppression(False, profile=geral, origin="autoswitch")
    assert daemon._supressao_do_perfil_pede is True


@pytest.mark.usefixtures("_sem_notificacao")
@pytest.mark.parametrize("cega", [None, "unknown"])
def test_sem_leitura_do_foco_o_modo_jogo_fica_como_esta(
    relogio: _Relogio, daemon: Daemon, cega: str | None
) -> None:
    _foco_k13(daemon, JOGO)
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    daemon.store.record_window_detect_read("x11", cega, reason="sem_foco")
    daemon.seguir_o_foco_na_supressao()
    assert _passa_e_segue_k13(daemon, relogio, 5.0) == SEGUIU_SEM_LEITURA
    assert _passa_e_segue_k13(daemon, relogio, 5.0) == SEGUIU_SEM_LEITURA
    assert daemon._emulation_suppressed is True


@pytest.mark.usefixtures("_sem_notificacao")
def test_detector_que_nunca_leu_nao_solta_o_modo_jogo(
    relogio: _Relogio, daemon: Daemon
) -> None:
    daemon.apply_profile_suppression(True, profile=_perfil_de_jogo(), origin="launch")
    daemon.seguir_o_foco_na_supressao()
    _passa_e_segue_k13(daemon, relogio, 5.0)
    assert _passa_e_segue_k13(daemon, relogio, 5.0) == SEGUIU_SEM_LEITURA
    assert daemon._emulation_suppressed is True


@pytest.mark.usefixtures("_sem_notificacao")
def test_o_caderno_caduco_chega_a_supressao_pela_releitura_fora_do_laco(
    relogio: _Relogio, daemon: Daemon, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(jogos_locais, "jogos_de_janela_prontos", _A_PORTA_DO_CADERNO)
    monkeypatch.setattr(jogos_locais, "_NOMES_DAS_JANELAS", (("velha",), [], {}))
    monkeypatch.setattr(jogos_locais, "_relendo", False)
    monkeypatch.setattr(jogos_locais, "_relido_em", float("-inf"))
    monkeypatch.setattr(jogos_locais, "_assinatura_que_estourou", None)
    monkeypatch.setattr(jogos_locais, "assinatura_das_janelas", lambda *_a, **_k: ("nova",))
    solta = threading.Event()
    fios: list[str] = []

    def reler(*_a: object, **_k: object) -> list[jogos_locais.JogoLocal]:
        fios.append(threading.current_thread().name)
        solta.wait(3.0)
        return [jogos_locais.JogoLocal(
            appid="", nome="Jogo de Lançador", fonte="lancador", chave=JOGO_DE_LANCADOR)]

    monkeypatch.setattr(jogos_locais, "jogos_com_janela", reler)
    perfil = Profile(
        name="jogo_de_lancador",
        match=MatchCriteria(window_class=[JOGO_DE_LANCADOR]),
        priority=80,
        suppress_desktop_emulation=True,
    )

    async def no_laco() -> tuple[list[str], str]:
        do_laco = threading.current_thread().name
        seguiu: list[str] = []
        _foco_k13(daemon, JOGO_DE_LANCADOR)
        daemon.apply_profile_suppression(True, profile=perfil, origin="launch")
        seguiu.append(_fora_do_jogo_ate_soltar(daemon, relogio))
        assert jogos_locais._NOMES_DAS_JANELAS[0] == ("velha",)
        solta.set()
        for _ in range(300):
            if jogos_locais._NOMES_DAS_JANELAS[0] == ("nova",):
                break
            await asyncio.sleep(0.01)
        seguiu.append(_passa_e_segue_k13(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC))
        seguiu.append(_passa_e_segue_k13(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC))
        return seguiu, do_laco

    seguiu, do_laco = asyncio.run(no_laco())
    assert seguiu == [SEGUIU_SOLTOU, SEGUIU_CALOU, SEGUIU_IGUAL]
    assert daemon._emulation_suppressed is True
    assert fios and do_laco not in fios, f"o caderno foi relido no fio do laço: {fios}"


class _UinputDeMentira:
    def __getattr__(self, nome: str) -> Any:
        if not nome.startswith("KEY_"):
            raise AttributeError(nome)
        return ("evento", nome)


class _DeviceDeMentira:
    def __init__(self) -> None:
        self.emitidos: list[tuple[str, int]] = []
        self.syns = 0

    def emit(self, ev: Any, valor: int, syn: bool = True) -> None:
        self.emitidos.append((ev[1], valor))

    def syn(self) -> None:
        self.syns += 1


def _teclado() -> tuple[UinputKeyboardDevice, _DeviceDeMentira]:
    dev = _DeviceDeMentira()
    teclado = UinputKeyboardDevice()
    teclado._device = dev
    teclado._uinput_mod = _UinputDeMentira()
    return teclado, dev


def _daemon_k14(
    *,
    acao_da_maquina: str = "steam",
    comando: Any = None,
    suprimido: bool = False,
    nativo: bool = False,
    teclado: Any = None,
    tecla: str | None = None,
) -> Any:
    gestos = {"ps": {"faz": "nada", "tecla": tecla}} if tecla else {}
    return SimpleNamespace(
        config=SimpleNamespace(
            ps_button_action=acao_da_maquina, ps_button_command=comando or []
        ),
        _emulation_suppressed=suprimido,
        store=SimpleNamespace(native_mode_active=nativo),
        _keyboard_device=teclado,
        _maquina=mq.MaquinaConfig.model_validate({"gestos": gestos}),
    )


@pytest.fixture
def steam(monkeypatch) -> list[str]:
    abriu: list[str] = []
    monkeypatch.setattr(
        steam_launcher, "open_or_focus_steam", lambda: abriu.append("steam") or True
    )
    return abriu


def _perfil(**campos: Any) -> Profile:
    return Profile(name="regua", match={"type": "manual"}, **campos)


class _Gerente(ProfileManager):
    ...


def _gerente_k14(**campos: Any) -> ProfileManager:
    return _Gerente(controller=None, **campos)  # type: ignore[arg-type]


def test_o_ps_entrou_na_lista_do_produto_no_lugar_do_aparelho():
    assert acoes.BOTAO_PS in acoes.BOTOES
    assert len(acoes.BOTOES) == 22, (
        f"a lista tem {len(acoes.BOTOES)} linhas e devia ter 22 — as 21 de "
        f"sempre mais o PS.")
    posicao = acoes.BOTOES.index(acoes.BOTAO_PS)
    assert acoes.BOTOES[posicao - 1] == "create"
    assert acoes.BOTOES[posicao + 1] == "touchpad_left_press"


def test_o_perfil_aceita_o_ps_sem_ninguem_editar_o_validador():
    perfil = _perfil(button_actions={"ps": "KEY_F11"})
    assert perfil.button_actions == {"ps": "KEY_F11"}

    with pytest.raises(ValueError, match="não é uma ação conhecida"):
        _perfil(button_actions={"ps": "__NAO_EXISTE__"})
    with pytest.raises(ValueError, match="não é um dos botões da tela"):
        _perfil(button_actions={"botao_que_nao_existe": "KEY_F11"})


def test_o_de_fabrica_da_linha_do_ps_e_nenhuma_tecla():
    assert acoes.padrao()["ps"] == acoes.TOKEN_SEM_TECLA, (
        f"o de fábrica da linha do PS saiu {acoes.rotulo(acoes.padrao()['ps'])!r}")
    assert acoes.rotulo(acoes.padrao()["ps"]) == "— Sem tecla —"


def test_a_tecla_do_perfil_no_ps_nao_vale_e_o_arquivo_a_guarda():
    escolhas = {"ps": "KEY_F11", "cross": "KEY_E"}
    assert acoes.tabela_efetiva(escolhas) == {**acoes.padrao(), "cross": "KEY_E"}
    assert acoes.sem_o_que_ninguem_faz(escolhas) == escolhas


def test_o_ps_nao_cai_na_terceira_sacola():
    for escolhas in (None, {"ps": acoes.TOKEN_STEAM}, {"ps": "KEY_F11"}):
        do_mouse, do_teclado, sem_dono = acoes.resolver(escolhas)
        assert "ps" not in sem_dono, (
            f"com {escolhas!r} o PS foi listado como sem dono — ele TEM dono, "
            f"e o dono é o callback do `ps_solo`.")
        assert "ps" not in do_mouse
        assert "ps" not in do_teclado


def test_as_outras_vinte_e_uma_linhas_continuam_como_eram():
    _m, _t, sem_dono = acoes.resolver({"cross": acoes.TOKEN_WASD})
    assert "cross" in sem_dono
    _m, _t, sem_dono = acoes.resolver({"cross": acoes.TOKEN_PROGRAMA})
    assert "cross" not in sem_dono
    assert "cross" in acoes.botoes_calados({"cross": acoes.TOKEN_PROGRAMA})
    _m, teclado, sem_dono = acoes.resolver({"l2": "KEY_ESC"})
    assert "l2" not in sem_dono
    assert teclado.get("l2") == ("KEY_ESC",)


def _tocar_o_ps(daemon: Any) -> None:
    gesto = hotkey.build_ps_solo_callback(daemon)
    gesto()
    assert gesto.esperar(5.0)


def test_o_ps_digita_de_verdade_pelo_teclado_virtual(steam):
    teclado, dev = _teclado()
    daemon = _daemon_k14(teclado=teclado, tecla="KEY_F11")
    _tocar_o_ps(daemon)
    assert dev.emitidos == [("KEY_F11", 1), ("KEY_F11", 0)]
    assert steam == []


def test_o_ps_digita_combo(steam):
    teclado, dev = _teclado()
    daemon = _daemon_k14(teclado=teclado, tecla="KEY_LEFTALT+KEY_TAB")
    _tocar_o_ps(daemon)
    assert dev.emitidos == [
        ("KEY_LEFTALT", 1), ("KEY_TAB", 1), ("KEY_TAB", 0), ("KEY_LEFTALT", 0)], (
        "entrada.acao_de_tecla: a combinação")


def test_a_maquina_calada_continua_calando_o_ps_sem_perfil(steam):
    teclado, dev = _teclado()
    daemon = _daemon_k14(acao_da_maquina="none", teclado=teclado)
    _tocar_o_ps(daemon)
    assert dev.emitidos == []
    assert steam == []


def test_o_modo_jogo_pula_as_duas_metades(steam):
    teclado, dev = _teclado()
    daemon = _daemon_k14(teclado=teclado, tecla="KEY_F11", suprimido=True)
    _tocar_o_ps(daemon)
    assert dev.emitidos == []
    assert steam == []


def test_o_modo_nativo_pula_as_duas_metades(steam):
    teclado, dev = _teclado()
    daemon = _daemon_k14(teclado=teclado, tecla="KEY_F11", nativo=True)
    _tocar_o_ps(daemon)
    assert dev.emitidos == []
    assert steam == []


def test_o_combo_continua_ganhando_do_solo(steam):
    teclado, dev = _teclado()
    daemon = _daemon_k14(teclado=teclado, tecla="KEY_F11")
    trocou: list[str] = []
    gesto = hotkey.build_ps_solo_callback(daemon)
    mgr = HotkeyManager(
        on_next=lambda: trocou.append("next"),
        on_ps_solo=gesto,
        config=HotkeyConfig(buffer_ms=0),
    )
    mgr.observe(list(DEFAULT_COMBO_NEXT), now=0.0)
    mgr.observe([], now=0.20)
    assert gesto.esperar(5.0)
    assert trocou == ["next"], "o combo PS+↑ tinha de trocar de perfil."
    assert dev.emitidos == []
    assert steam == []


def test_segurar_para_religar_continua_nao_digitando(steam):
    teclado, dev = _teclado()
    daemon = _daemon_k14(teclado=teclado, tecla="KEY_F11")
    gesto = hotkey.build_ps_solo_callback(daemon)
    mgr = HotkeyManager(
        on_ps_solo=gesto,
        config=HotkeyConfig(buffer_ms=0, ps_toque_curto_teto_ms=1000),
    )
    mgr.observe(["ps"], now=0.0)
    mgr.observe([], now=5.0382)
    assert gesto.esperar(5.0)
    assert dev.emitidos == []
    assert steam == []


def test_sem_teclado_virtual_o_ps_nao_digita(steam):
    daemon = _daemon_k14(teclado=None, tecla="KEY_F11")
    _tocar_o_ps(daemon)
    assert steam == []


def test_o_teclado_parado_nao_conta_como_digitado(steam):
    teclado, dev = _teclado()
    teclado._device = None
    teclado._uinput_mod = None
    daemon = _daemon_k14(teclado=teclado, tecla="KEY_F11")
    assert hotkey._digitar_o_ps(daemon, "KEY_F11") is False
    assert dev.emitidos == []


def test_o_toque_nao_solta_o_que_estava_segurado(steam):
    teclado, dev = _teclado()
    teclado.bindings = {"circle": ("KEY_ENTER",)}
    teclado.dispatch(frozenset({"circle"}))
    assert dev.emitidos == [("KEY_ENTER", 1)]

    daemon = _daemon_k14(teclado=teclado, tecla="KEY_F11")
    _tocar_o_ps(daemon)

    assert dev.emitidos == [("KEY_ENTER", 1), ("KEY_F11", 1), ("KEY_F11", 0)]
    assert teclado._pressed_buttons == frozenset({"circle"})


def test_o_binding_do_ps_nao_fica_no_device(steam):
    teclado, _dev = _teclado()
    antes = dict(teclado.bindings)
    daemon = _daemon_k14(teclado=teclado, tecla="KEY_F11")
    _tocar_o_ps(daemon)
    assert "ps" not in teclado.bindings
    assert teclado.bindings == antes


class _UinputK15(types.ModuleType):
    def __init__(self) -> None:
        super().__init__("uinput")
        self.saiu: list[tuple[str, int]] = []

    def __getattr__(self, nome: str) -> Any:
        if nome.startswith(("KEY_", "BTN_", "REL_")):
            return nome
        raise AttributeError(nome)

    def Device(self, caps: Any, name: str = "") -> Any:  # noqa: N802
        mod = self

        class _Dev:
            def emit(self, ev: Any, valor: int, syn: bool = True) -> None:
                mod.saiu.append((ev, valor))

            def syn(self) -> None:
                pass

            def destroy(self) -> None:
                pass

        return _Dev()


@pytest.fixture
def uinput_k15(monkeypatch: pytest.MonkeyPatch) -> _UinputK15:
    mod = _UinputK15()
    monkeypatch.setitem(sys.modules, "uinput", mod)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.uinput_keyboard.fake_mode_enabled", lambda: False)
    return mod


def _teclado_k15() -> UinputKeyboardDevice:
    teclado = UinputKeyboardDevice()
    assert teclado.start()
    return teclado


def _toques_do_tab_com_o_shift(eventos: list[tuple[str, int]]) -> list[bool]:
    shift = False
    saida: list[bool] = []
    for tecla, valor in eventos:
        if tecla == "KEY_LEFTSHIFT":
            shift = bool(valor)
        elif tecla == "KEY_TAB" and valor == 1:
            saida.append(shift)
    return saida


def test_r1_de_pe_e_l1_tocado_duas_vezes_volta_duas_janelas(uinput_k15: _UinputK15) -> None:
    teclado = _teclado_k15()
    teclado.dispatch(frozenset({"r1"}))
    teclado.dispatch(frozenset({"r1", "l1"}))
    teclado.dispatch(frozenset({"r1"}))
    teclado.dispatch(frozenset({"r1", "l1"}))
    teclado.dispatch(frozenset({"r1"}))
    teclado.dispatch(frozenset())
    alt = [valor for tecla, valor in uinput_k15.saiu if tecla == "KEY_LEFTALT"]
    assert alt == [1, 0], f"o Alt não ficou preso do começo ao fim: {alt}"
    assert uinput_k15.saiu[-1] == ("KEY_LEFTALT", 0), "o Alt não foi solto por último"
    assert _toques_do_tab_com_o_shift(uinput_k15.saiu) == [False, True, True], uinput_k15.saiu
    shift = [valor for tecla, valor in uinput_k15.saiu if tecla == "KEY_LEFTSHIFT"]
    assert shift == [1, 0, 1, 0]


def test_l1_de_pe_e_r1_tocado_duas_vezes_avanca_duas_janelas(uinput_k15: _UinputK15) -> None:
    teclado = _teclado_k15()
    teclado.dispatch(frozenset({"l1"}))
    teclado.dispatch(frozenset({"l1", "r1"}))
    teclado.dispatch(frozenset({"l1"}))
    teclado.dispatch(frozenset({"l1", "r1"}))
    teclado.dispatch(frozenset({"l1"}))
    shift_antes_de_soltar = [v for t, v in uinput_k15.saiu if t == "KEY_LEFTSHIFT"][-1]
    teclado.dispatch(frozenset())
    assert _toques_do_tab_com_o_shift(uinput_k15.saiu) == [True, False, False], uinput_k15.saiu
    assert [v for t, v in uinput_k15.saiu if t == "KEY_LEFTALT"] == [1, 0]
    assert shift_antes_de_soltar == 1, "o Shift do L1 não voltou depois do toque do R1"
    assert uinput_k15.saiu[-1] == ("KEY_LEFTALT", 0)
    for tecla in ("KEY_LEFTALT", "KEY_LEFTSHIFT", "KEY_TAB"):
        valores = [v for t, v in uinput_k15.saiu if t == tecla]
        assert valores.count(1) == valores.count(0), (tecla, valores)


def test_a_tecla_final_so_fica_solta_no_fim(uinput_k15: _UinputK15) -> None:
    teclado = _teclado_k15()
    teclado.dispatch(frozenset({"r1"}))
    teclado.dispatch(frozenset({"r1", "l1"}))
    teclado.dispatch(frozenset({"r1"}))
    teclado.dispatch(frozenset())
    tab = [valor for tecla, valor in uinput_k15.saiu if tecla == "KEY_TAB"]
    assert tab == [1, 0, 1, 0], f"o Tab não foi retocado e solto: {tab}"
    assert [tecla for tecla, _ in uinput_k15.saiu[-2:]] == ["KEY_TAB", "KEY_LEFTALT"]


def test_o_r1_sozinho_e_o_l1_sozinho_seguem_como_antes(uinput_k15: _UinputK15) -> None:
    teclado = _teclado_k15()
    teclado.dispatch(frozenset({"r1"}))
    teclado.dispatch(frozenset())
    assert uinput_k15.saiu == [
        ("KEY_LEFTALT", 1), ("KEY_TAB", 1), ("KEY_TAB", 0), ("KEY_LEFTALT", 0)]
    uinput_k15.saiu.clear()
    teclado.dispatch(frozenset({"l1"}))
    teclado.dispatch(frozenset())
    assert uinput_k15.saiu == [
        ("KEY_LEFTALT", 1), ("KEY_LEFTSHIFT", 1), ("KEY_TAB", 1),
        ("KEY_TAB", 0), ("KEY_LEFTSHIFT", 0), ("KEY_LEFTALT", 0)]


def test_a_tecla_de_botao_sem_modificador_segue_presa_e_dividida(uinput_k15: _UinputK15) -> None:
    teclado = UinputKeyboardDevice(bindings={"cross": ("KEY_A",), "triangle": ("KEY_A",)})
    assert teclado.start()
    teclado.dispatch(frozenset({"cross"}))
    teclado.dispatch(frozenset({"cross", "triangle"}))
    teclado.dispatch(frozenset({"triangle"}))
    assert uinput_k15.saiu == [("KEY_A", 1)]
    teclado.dispatch(frozenset())
    assert uinput_k15.saiu == [("KEY_A", 1), ("KEY_A", 0)]


def test_o_shift_nao_e_tecla_final(uinput_k15: _UinputK15) -> None:
    teclado = UinputKeyboardDevice(bindings={
        "cross": ("KEY_LEFTCTRL", "KEY_LEFTSHIFT"), "circle": ("KEY_LEFTALT", "KEY_LEFTSHIFT")})
    assert teclado.start()
    teclado.dispatch(frozenset({"cross"}))
    teclado.dispatch(frozenset({"cross", "circle"}))
    assert [v for t, v in uinput_k15.saiu if t == "KEY_LEFTSHIFT"] == [1]


def test_o_l1_de_outro_controle_tambem_volta(
    uinput_k15: _UinputK15, monkeypatch: pytest.MonkeyPatch
) -> None:
    tabela = sub_mouse.TabelaNoJogo(
        {"r1": "KEY_LEFTALT+KEY_TAB", "l1": "KEY_LEFTALT+KEY_LEFTSHIFT+KEY_TAB"},
        None, ligada=True)
    daemon: Any = types.SimpleNamespace(
        config=types.SimpleNamespace(mouse_speed=6, mouse_scroll_speed=1, poll_hz=60),
        controller=None, store=None, _tabela_no_jogo=tabela, _teclado_so_no_jogo=False,
        _teclado_sempre=False, _estava_no_jogo=False, _keyboard_device=None,
        _emulation_suppressed=False, _suppress_from_profile=False,
        _hotkey_manager=None, _navegacao_interna=None)
    estado = types.SimpleNamespace(
        raw_lx=128, raw_ly=128, raw_rx=128, raw_ry=128, l2_raw=0, r2_raw=0)
    do_p3 = {"l1": frozenset[str]()}
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.subsystems.poll.gatilhos_de_cada_controle",
        lambda d: {P3: (do_p3["l1"], 0, 0)})
    sub_mouse.despachar_no_jogo(daemon, estado, frozenset({"r1"}), no_jogo=True)
    for _ in range(2):
        do_p3["l1"] = frozenset({"l1"})
        sub_mouse.despachar_no_jogo(daemon, estado, frozenset({"r1"}), no_jogo=True)
        do_p3["l1"] = frozenset()
        sub_mouse.despachar_no_jogo(daemon, estado, frozenset({"r1"}), no_jogo=True)
    sub_mouse.despachar_no_jogo(daemon, estado, frozenset(), no_jogo=True)
    teclas = [(t, v) for t, v in uinput_k15.saiu if t.startswith("KEY_")]
    assert _toques_do_tab_com_o_shift(teclas) == [False, True, True], teclas


RAIZ_K16 = Path(__file__).resolve().parents[2]


DONO_K16 = RAIZ_K16 / "scripts" / "install_osk.sh"


BASH = shutil.which("bash") or "/bin/bash"


CHAVE_GNOME = "org.gnome.desktop.a11y.applications"


AMBIENTES = {
    "gnome-wayland": {"XDG_CURRENT_DESKTOP": "ubuntu:GNOME", "WAYLAND_DISPLAY": "wayland-0"},
    "gnome-x11": {"XDG_CURRENT_DESKTOP": "GNOME", "DISPLAY": ":0", "XDG_SESSION_TYPE": "x11"},
    "kde-wayland": {"XDG_CURRENT_DESKTOP": "KDE", "WAYLAND_DISPLAY": "wayland-0"},
    "kde-x11": {"XDG_CURRENT_DESKTOP": "KDE", "DISPLAY": ":0", "XDG_SESSION_TYPE": "x11"},
    "cosmic": {"XDG_CURRENT_DESKTOP": "COSMIC", "WAYLAND_DISPLAY": "wayland-1"},
    "sway": {"XDG_CURRENT_DESKTOP": "sway", "WAYLAND_DISPLAY": "wayland-1"},
    "x11-puro": {"XDG_CURRENT_DESKTOP": "XFCE", "DISPLAY": ":0", "XDG_SESSION_TYPE": "x11"},
}


TODAS_AS_VARIAVEIS = (
    "XDG_CURRENT_DESKTOP",
    "XDG_SESSION_TYPE",
    "WAYLAND_DISPLAY",
    "DISPLAY",
)


def _ambiente(monkeypatch: pytest.MonkeyPatch, nome: str) -> None:
    for chave in TODAS_AS_VARIAVEIS:
        monkeypatch.delenv(chave, raising=False)
    for chave, valor in AMBIENTES[nome].items():
        monkeypatch.setenv(chave, valor)
    subsistema._OSK_SONDA[0] = (float("-inf"), False)
    subsistema._OSK_SESSAO_DO_GERENTE[0] = (float("-inf"), {})


def _tudo_instalado(monkeypatch: pytest.MonkeyPatch) -> None:
    presentes = {
        "wvkbd-mobintl",
        "onboard",
        "squeekboard",
        "maliit-keyboard",
        "gsettings",
        "busctl",
    }
    monkeypatch.setattr(shutil, "which", lambda n: f"/usr/bin/{n}" if n in presentes else None)


class AmbienteDeMentira:
    def __init__(self, recusa: bool = False) -> None:
        self.gnome = False
        self.kde_visivel = False
        self.kde_ativo = False
        self.kde_disponivel = True
        self.sessao: dict[str, str] = {}
        self.pedidos: list[list[str]] = []
        self.recusa = recusa

    def __call__(self, argv: list[str]) -> subprocess.CompletedProcess[str]:
        self.pedidos.append(list(argv))
        if self.recusa:
            return subprocess.CompletedProcess(argv, 1, "", "recusado")
        saida = ""
        if argv[:3] == ["systemctl", "--user", "show-environment"]:
            saida = "".join(f"{k}={v}\n" for k, v in self.sessao.items())
        elif argv[0] == "gsettings":
            if argv[1] == "get":
                saida = "true\n" if self.gnome else "false\n"
            elif argv[1] == "set":
                self.gnome = argv[-1] == "true"
        elif argv[0] == "busctl":
            verbo = argv[2]
            if verbo == "get-property":
                valor = self.kde_disponivel if argv[-1] == "available" else self.kde_visivel
                saida = f"b {'true' if valor else 'false'}\n"
            elif verbo == "call" and argv[-1] == "forceActivate":
                self.kde_ativo = self.kde_visivel = True
            elif verbo == "set-property" and argv[-3] == "active":
                self.kde_ativo = argv[-1] == "true"
                self.kde_visivel = self.kde_ativo
        return subprocess.CompletedProcess(argv, 0, saida, "")

    def pedidos_de_escrita(self) -> list[list[str]]:
        return [
            p
            for p in self.pedidos
            if p[:2] == ["gsettings", "set"]
            or p[:3] == ["busctl", "--user", "set-property"]
            or p[:3] == ["busctl", "--user", "call"]
        ]


@pytest.fixture
def ambiente_de_mentira(monkeypatch: pytest.MonkeyPatch) -> AmbienteDeMentira:
    ambiente = AmbienteDeMentira()
    monkeypatch.setattr(subsistema, "_comando_do_ambiente", ambiente)
    _tudo_instalado(monkeypatch)
    monkeypatch.setattr(avisos, "notify", lambda **_k: True)
    return ambiente


@pytest.fixture
def avisos_dados(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[Any]]:
    dados: dict[str, list[Any]] = {"ausente": [], "aberto": []}

    def ausente(candidatos: list[str]) -> bool:
        dados["ausente"].append(list(candidatos))
        return True

    def aberto() -> bool:
        dados["aberto"].append(True)
        return True

    monkeypatch.setattr(avisos, "notify_teclado_na_tela_ausente", ausente)
    monkeypatch.setattr(avisos, "notify_teclado_na_tela_aberto", aberto)
    return dados


@pytest.mark.parametrize(
    ("nome", "esperado"),
    [
        ("gnome-wayland", "gnome-shell"),
        ("gnome-x11", "gnome-shell"),
        ("kde-wayland", "kwin"),
        ("kde-x11", "onboard"),
        ("cosmic", "wvkbd-mobintl"),
        ("sway", "wvkbd-mobintl"),
        ("x11-puro", "onboard"),
    ],
)
def test_a_tabela_escolhe_pelo_ambiente_e_nao_pelo_que_esta_instalado(
    monkeypatch: pytest.MonkeyPatch, nome: str, esperado: str
) -> None:
    _ambiente(monkeypatch, nome)
    _tudo_instalado(monkeypatch)
    assert subsistema._osk_candidatos()[0] == esperado
    assert _OSKController()._resolve() == esperado


def test_gnome_so_pede_o_wvkbd_se_o_ambiente_nao_tiver_caminho(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ambiente(monkeypatch, "gnome-wayland")
    monkeypatch.setattr(
        shutil,
        "which",
        lambda n: "/usr/bin/wvkbd-mobintl" if n == "wvkbd-mobintl" else None,
    )
    assert _OSKController()._resolve() is None
    assert subsistema.osk_disponivel_no_sistema() is False


def test_o_gnome_abre_e_fecha_pela_chave_de_acessibilidade(
    monkeypatch: pytest.MonkeyPatch,
    ambiente_de_mentira: AmbienteDeMentira,
    avisos_dados: dict[str, list[Any]],
) -> None:
    _ambiente(monkeypatch, "gnome-wayland")
    controle = _OSKController()
    controle._atender(TOKEN_TOGGLE_OSK)
    assert ambiente_de_mentira.gnome is True
    assert [
        "gsettings",
        "set",
        CHAVE_GNOME,
        "screen-keyboard-enabled",
        "true",
    ] in ambiente_de_mentira.pedidos
    assert avisos_dados["aberto"] == [True]
    assert controle.aberto() is True
    controle._atender(TOKEN_TOGGLE_OSK)
    assert ambiente_de_mentira.gnome is False
    assert [
        "gsettings",
        "set",
        CHAVE_GNOME,
        "screen-keyboard-enabled",
        "false",
    ] in ambiente_de_mentira.pedidos
    assert controle.aberto() is False
    assert not any(p[0] == subsistema._OSK_BIN_WAYLAND for p in ambiente_de_mentira.pedidos)


def test_o_kde_abre_e_fecha_o_teclado_do_kwin_pelo_dbus(
    monkeypatch: pytest.MonkeyPatch,
    ambiente_de_mentira: AmbienteDeMentira,
    avisos_dados: dict[str, list[Any]],
) -> None:
    _ambiente(monkeypatch, "kde-wayland")
    controle = _OSKController()
    controle._atender(TOKEN_TOGGLE_OSK)
    escritas = ambiente_de_mentira.pedidos_de_escrita()
    assert any(
        p[-1] == "forceActivate" and "org.kde.KWin" in p and "/VirtualKeyboard" in p
        for p in escritas
    )
    assert ambiente_de_mentira.kde_visivel is True
    assert avisos_dados["aberto"] == [True]
    controle._atender(TOKEN_CLOSE_OSK)
    assert ambiente_de_mentira.kde_visivel is False
    assert any(p[-3:] == ["active", "b", "false"] for p in ambiente_de_mentira.pedidos_de_escrita())


def test_abrir_com_o_teclado_ja_aberto_nao_pede_de_novo(
    monkeypatch: pytest.MonkeyPatch,
    ambiente_de_mentira: AmbienteDeMentira,
    avisos_dados: dict[str, list[Any]],
) -> None:
    _ambiente(monkeypatch, "gnome-wayland")
    ambiente_de_mentira.gnome = True
    _OSKController().open()
    assert ambiente_de_mentira.pedidos_de_escrita() == []
    assert avisos_dados["aberto"] == []


def test_sem_a_ferramenta_do_ambiente_a_frase_de_ausencia_sai_e_nada_roda(
    monkeypatch: pytest.MonkeyPatch,
    ambiente_de_mentira: AmbienteDeMentira,
    avisos_dados: dict[str, list[Any]],
) -> None:
    _ambiente(monkeypatch, "gnome-wayland")
    monkeypatch.setattr(shutil, "which", lambda _n: None)
    _OSKController().open()
    assert ambiente_de_mentira.pedidos == []
    assert avisos_dados["ausente"] == [["gsettings"]]
    assert avisos_dados["aberto"] == []


def test_o_ambiente_que_recusa_vira_a_frase_de_ausencia_e_nao_silencio(
    monkeypatch: pytest.MonkeyPatch, avisos_dados: dict[str, list[Any]]
) -> None:
    _ambiente(monkeypatch, "kde-wayland")
    _tudo_instalado(monkeypatch)
    monkeypatch.setattr(subsistema, "_comando_do_ambiente", AmbienteDeMentira(recusa=True))
    _OSKController().open()
    assert avisos_dados["ausente"] == [["maliit-keyboard"]]
    assert avisos_dados["aberto"] == []


def test_parar_o_daemon_so_fecha_o_que_o_daemon_abriu(
    monkeypatch: pytest.MonkeyPatch,
    ambiente_de_mentira: AmbienteDeMentira,
    avisos_dados: dict[str, list[Any]],
) -> None:
    _ambiente(monkeypatch, "gnome-wayland")
    ambiente_de_mentira.gnome = True
    _OSKController().close()
    assert ambiente_de_mentira.gnome is True
    assert ambiente_de_mentira.pedidos_de_escrita() == []

    controle = _OSKController()
    ambiente_de_mentira.gnome = False
    controle.open()
    assert ambiente_de_mentira.gnome is True
    controle.close()
    assert ambiente_de_mentira.gnome is False


def test_o_comando_do_ambiente_recusa_sob_a_suite() -> None:
    with pytest.raises(OSError):
        subsistema._comando_do_ambiente(
            ["gsettings", "set", CHAVE_GNOME, "screen-keyboard-enabled", "true"]
        )


def _ferramentas_de_mentira(pasta: Path, nomes: tuple[str, ...]) -> Path:
    pasta.mkdir()
    for nome in nomes:
        alvo = pasta / nome
        alvo.write_text(f'#!/bin/sh\necho "{nome} $*" >> "{pasta}/chamadas"\n', encoding="utf-8")
        alvo.chmod(alvo.stat().st_mode | stat.S_IXUSR)
    return pasta


def _roda_o_dono(
    tmp_path: Path,
    ambiente: str,
    ferramentas: tuple[str, ...],
    instalado: str | None = None,
    pelo_desktop: dict[str, str] | None = None,
) -> tuple[dict[str, str], str]:
    falsas = _ferramentas_de_mentira(tmp_path / "bin", ("sudo", "apt-get", *ferramentas))
    sentinela = tmp_path / "teclado.conf"
    env = {k: v for k, v in os.environ.items() if k not in TODAS_AS_VARIAVEIS}
    env.update(
        {
            "PATH": f"{falsas}:/usr/bin:/bin",
            "HEFESTO_OSK_STATE": str(sentinela),
            "HEFESTO_OSK_AMBIENTE": ambiente,
            "HEFESTO_OSK_GERENCIADOR": "apt",
            "HEFESTO_OSK_SESSAO": "wayland",
        }
    )
    if pelo_desktop is not None:
        for chave in ("HEFESTO_OSK_AMBIENTE", "HEFESTO_OSK_SESSAO"):
            env.pop(chave)
        env.update(pelo_desktop)
    if instalado is not None:
        env["HEFESTO_OSK_INSTALADO"] = instalado
    feito = subprocess.run(
        [BASH, str(DONO_K16), "--yes"], capture_output=True, text=True, env=env, timeout=60, check=False
    )
    assert feito.returncode == 0, feito.stderr
    chamadas = (
        (falsas / "chamadas").read_text(encoding="utf-8") if (falsas / "chamadas").exists() else ""
    )
    gravado = dict(
        linha.split("=", 1)
        for linha in sentinela.read_text(encoding="utf-8").splitlines()
        if "=" in linha and not linha.startswith("#")
    )
    return gravado, chamadas


@pytest.mark.parametrize(("ambiente", "ferramenta"), [("gnome", "gsettings"), ("kde", "busctl")])
def test_o_install_nao_instala_nada_no_gnome_nem_no_kde(
    tmp_path: Path, ambiente: str, ferramenta: str
) -> None:
    gravado, chamadas = _roda_o_dono(tmp_path, ambiente, (ferramenta,))
    assert chamadas == ""
    assert gravado["resultado"] == "do-ambiente"
    assert gravado["ambiente"] == ambiente
    assert gravado["binario"] == ferramenta
    assert gravado["pacote"] == ""


def test_o_install_do_gnome_sem_a_ferramenta_registra_a_falha_e_nao_instala(tmp_path: Path) -> None:
    gravado, chamadas = _roda_o_dono(tmp_path, "gnome", (), instalado="nenhum")
    assert chamadas == ""
    assert gravado["resultado"] == "falhou"
    assert gravado["motivo"] == "sem-ferramenta-do-ambiente"


def test_o_install_fora_do_gnome_e_do_kde_segue_pelo_pacote(tmp_path: Path) -> None:
    gravado, _ = _roda_o_dono(tmp_path, "outro", ())
    assert gravado["pacote"] == "wvkbd"
    assert gravado["ambiente"] == "outro"


@pytest.mark.parametrize(
    ("desktop", "ambiente", "ferramenta"),
    [
        (
            {"XDG_CURRENT_DESKTOP": "ubuntu:GNOME", "WAYLAND_DISPLAY": "wayland-0"},
            "gnome",
            "gsettings",
        ),
        ({"XDG_CURRENT_DESKTOP": "KDE", "WAYLAND_DISPLAY": "wayland-0"}, "kde", "busctl"),
    ],
)
def test_o_install_le_o_ambiente_da_sessao_quando_ninguem_o_forca(
    tmp_path: Path, desktop: dict[str, str], ambiente: str, ferramenta: str
) -> None:
    gravado, chamadas = _roda_o_dono(tmp_path, "", (ferramenta,), pelo_desktop=desktop)
    assert chamadas == ""
    assert gravado["ambiente"] == ambiente
    assert gravado["resultado"] == "do-ambiente"


def test_o_install_em_kde_x11_segue_pelo_pacote_como_o_daemon(tmp_path: Path) -> None:
    desktop = {"XDG_CURRENT_DESKTOP": "KDE", "DISPLAY": ":0", "XDG_SESSION_TYPE": "x11"}
    gravado, _ = _roda_o_dono(tmp_path, "", ("busctl",), instalado="nenhum", pelo_desktop=desktop)
    assert gravado["ambiente"] == "outro"
    assert gravado["pacote"] == "onboard"


@pytest.mark.parametrize("desktop", ["Budgie:GNOME", "GNOME-Flashback:GNOME"])
def test_quem_se_diz_gnome_sem_o_shell_segue_pelo_programa(
    monkeypatch: pytest.MonkeyPatch, desktop: str
) -> None:
    _ambiente(monkeypatch, "sway")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", desktop)
    _tudo_instalado(monkeypatch)
    assert _OSKController()._resolve() == "wvkbd-mobintl"


@pytest.mark.parametrize("desktop", ["Budgie:GNOME", "GNOME-Flashback:GNOME"])
def test_o_install_de_quem_se_diz_gnome_sem_o_shell_segue_pelo_pacote(
    tmp_path: Path, desktop: str
) -> None:
    pelo_desktop = {"XDG_CURRENT_DESKTOP": desktop, "WAYLAND_DISPLAY": "wayland-0"}
    gravado, _ = _roda_o_dono(
        tmp_path, "", ("gsettings",), instalado="nenhum", pelo_desktop=pelo_desktop
    )
    assert gravado["ambiente"] == "outro"
    assert gravado["pacote"] == "wvkbd"


@pytest.mark.parametrize(
    ("exportado", "esperado"),
    [
        ({"XDG_CURRENT_DESKTOP": "ubuntu:GNOME", "WAYLAND_DISPLAY": "wayland-0"}, "gnome-shell"),
        ({"XDG_CURRENT_DESKTOP": "KDE", "WAYLAND_DISPLAY": "wayland-0"}, "kwin"),
    ],
)
def test_o_daemon_que_subiu_antes_da_sessao_le_o_ambiente_exportado_depois(
    monkeypatch: pytest.MonkeyPatch,
    ambiente_de_mentira: AmbienteDeMentira,
    exportado: dict[str, str],
    esperado: str,
) -> None:
    for chave in TODAS_AS_VARIAVEIS:
        monkeypatch.delenv(chave, raising=False)
    subsistema._OSK_SESSAO_DO_GERENTE[0] = (float("-inf"), {})
    ambiente_de_mentira.sessao = dict(exportado)
    assert _OSKController()._resolve() == esperado


def test_o_kwin_sem_metodo_de_entrada_vira_a_frase_de_ausencia(
    monkeypatch: pytest.MonkeyPatch,
    ambiente_de_mentira: AmbienteDeMentira,
    avisos_dados: dict[str, list[Any]],
) -> None:
    _ambiente(monkeypatch, "kde-wayland")
    ambiente_de_mentira.kde_disponivel = False
    _OSKController().open()
    assert not any(p[-1] == "forceActivate" for p in ambiente_de_mentira.pedidos)
    assert avisos_dados["ausente"] == [["maliit-keyboard"]]
    assert avisos_dados["aberto"] == []


DOCTOR = RAIZ_K16 / "scripts" / "doctor.sh"


def _roda_o_doctor(tmp_path: Path, desktop: str, ferramentas: tuple[str, ...]) -> str:
    lar = tmp_path / "lar"
    estado = lar / ".local" / "state" / "hefesto-dualsense4unix"
    estado.mkdir(parents=True)
    (estado / "teclado-na-tela.conf").write_text(
        "resultado=do-ambiente\npacote=\n", encoding="utf-8"
    )
    pasta = tmp_path / "bin"
    pasta.mkdir()
    for nome in ("sed", "head"):
        alvo = shutil.which(nome)
        if alvo:
            (pasta / nome).symlink_to(alvo)
    for nome in ferramentas:
        falso = pasta / nome
        falso.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        falso.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if k not in TODAS_AS_VARIAVEIS}
    env.update(
        {
            "HOME": str(lar),
            "PATH": str(pasta),
            "XDG_CURRENT_DESKTOP": desktop,
            "WAYLAND_DISPLAY": "wayland-0",
        }
    )
    feito = subprocess.run(
        [BASH, "-c", f"source '{DOCTOR}'; check_teclado_na_tela"],
        capture_output=True,
        text=True,
        env=env,
        timeout=60,
        check=False,
    )
    return feito.stdout


@pytest.mark.parametrize(
    ("desktop", "ferramentas"),
    [("ubuntu:GNOME", ("gsettings",)), ("KDE", ("busctl", "maliit-keyboard"))],
)
def test_o_doctor_aceita_o_teclado_do_ambiente_que_o_install_registrou(
    tmp_path: Path, desktop: str, ferramentas: tuple[str, ...]
) -> None:
    saida = _roda_o_doctor(tmp_path, desktop, ferramentas)
    assert "[ OK ]" in saida, saida
    assert "AUSENTE" not in saida and "nunca passou" not in saida


def test_o_doctor_do_gnome_sem_a_ferramenta_diz_qual_falta(tmp_path: Path) -> None:
    saida = _roda_o_doctor(tmp_path, "GNOME", ())
    assert "gsettings" in saida and "[ OK ]" not in saida, saida


CENTRO = 128


TIQUES_DA_PROVA = 60


class _MouseDoDesktop:
    def dispatch(self, **_kw: Any) -> None:
        pass

    def soltar_o_clique_travado(self) -> None:
        pass

    def definir_ajuste(self, *_a: Any) -> None:
        pass

    def stop(self) -> None:
        pass


def _teclas(mod: _UinputPorDevice) -> list[tuple[str, int]]:
    return [(n, v) for n, v in _saidas(mod)[1] if n.startswith("KEY_")]


async def _ate(condicao: Any) -> None:
    prazo = time.monotonic() + PRAZO_S
    while not condicao() and time.monotonic() < prazo:
        await asyncio.sleep(0.005)
    assert condicao(), f"o laço não chegou lá em {PRAZO_S:.0f} s"


async def _rodar_o_laco(
    monkeypatch: pytest.MonkeyPatch,
    mod: _UinputPorDevice,
    *,
    transporte: str = "usb",
    mouse_ligado: bool = False,
    so_no_jogo: bool = False,
    teclado: bool = True,
    suspensa: bool = False,
    token: str = acoes.TOKEN_WASD,
) -> list[tuple[str, int]]:
    monkeypatch.setattr("hefesto_dualsense4unix.daemon.lifecycle.INPUT_GRACE_SEC", 0.0)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.subsystems.poll.gatilhos_de_cada_controle",
        lambda d: {})
    monkeypatch.setattr(sub_mouse, "mover_o_cursor_pelo_giro", lambda *a, **k: None)

    class _Snap:
        buttons_pressed: list[str] = []  # noqa: RUF012

    fc = FakeController(transport=transporte, states=[  # type: ignore[arg-type]
        _estado(raw_lx=32, raw_ly=CENTRO, raw_rx=CENTRO, raw_ry=CENTRO, transport=transporte)
        for _ in range(60)])
    evdev = MagicMock()
    evdev.is_available.return_value = True
    evdev.snapshot.return_value = _Snap()
    fc._evdev = evdev
    daemon = Daemon(
        controller=fc,
        config=DaemonConfig(
            poll_hz=200, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False,
            mouse_emulation_enabled=mouse_ligado, keyboard_emulation_enabled=False,
        ),
    )
    if mouse_ligado:
        daemon._mouse_device = _MouseDoDesktop()
    if teclado:
        daemon._keyboard_device = MagicMock()
    daemon._emulation_suppressed = suspensa
    sub_mouse.trocar_a_tabela_no_jogo(daemon, types.SimpleNamespace(
        button_actions={acoes.EIXO_ESQUERDO: token}, key_bindings=None,
        teclado_so_no_jogo=so_no_jogo))

    run_task = asyncio.create_task(daemon.run())
    await _ate(lambda: daemon.store.counter("poll.tick") >= 3)
    largada = daemon.store.counter("poll.tick")
    await _ate(lambda: bool(_teclas(mod))
               or daemon.store.counter("poll.tick") >= largada + TIQUES_DA_PROVA)
    daemon.stop()
    await run_task
    return _teclas(mod)


@pytest.fixture
def uinput_k17(monkeypatch: pytest.MonkeyPatch) -> _UinputPorDevice:
    mod = _UinputPorDevice()
    monkeypatch.setitem(sys.modules, "uinput", mod)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.uinput_keyboard.fake_mode_enabled", lambda: False)
    return mod


@pytest.mark.asyncio
@pytest.mark.parametrize("transporte", ["usb", "bt"])
@pytest.mark.parametrize("mouse_ligado", [False, True], ids=["sem-mouse", "com-mouse"])
async def test_o_wasd_digita_com_ou_sem_a_emulacao_de_mouse(
    monkeypatch: pytest.MonkeyPatch, uinput_k17: _UinputPorDevice, transporte: str, mouse_ligado: bool,
) -> None:
    saiu = await _rodar_o_laco(
        monkeypatch, uinput_k17, transporte=transporte, mouse_ligado=mouse_ligado)
    assert ("KEY_A", 1) in saiu, (
        f"o analógico em WASD não digitou (mouse ligado={mouse_ligado}, {transporte})")
    assert saiu.count(("KEY_A", 1)) == 1, "a tecla foi apertada mais de uma vez"


@pytest.mark.asyncio
async def test_as_setas_digitam_sem_a_emulacao_de_mouse(
    monkeypatch: pytest.MonkeyPatch, uinput_k17: _UinputPorDevice,
) -> None:
    saiu = await _rodar_o_laco(monkeypatch, uinput_k17, token=acoes.TOKEN_SETAS)
    assert ("KEY_LEFT", 1) in saiu, saiu


@pytest.mark.asyncio
async def test_so_dentro_do_jogo_cala_o_desktop_sem_a_emulacao_de_mouse(
    monkeypatch: pytest.MonkeyPatch, uinput_k17: _UinputPorDevice,
) -> None:
    saiu = await _rodar_o_laco(monkeypatch, uinput_k17, so_no_jogo=True)
    assert not saiu, f"«Só dentro do jogo» digitou no desktop: {saiu}"


@pytest.mark.asyncio
async def test_o_teclado_desativado_cala_o_analogico_sem_a_emulacao_de_mouse(
    monkeypatch: pytest.MonkeyPatch, uinput_k17: _UinputPorDevice,
) -> None:
    saiu = await _rodar_o_laco(monkeypatch, uinput_k17, teclado=False)
    assert not saiu, f"«Desativado» digitou no desktop: {saiu}"


@pytest.mark.asyncio
async def test_a_emulacao_suspensa_cala_o_analogico(
    monkeypatch: pytest.MonkeyPatch, uinput_k17: _UinputPorDevice,
) -> None:
    saiu = await _rodar_o_laco(monkeypatch, uinput_k17, suspensa=True)
    assert not saiu, f"a supressão que quem usa ligou deixou o analógico digitar: {saiu}"


@pytest.mark.asyncio
async def test_a_linha_sem_wasd_nao_abre_teclado_nem_digita(
    monkeypatch: pytest.MonkeyPatch, uinput_k17: _UinputPorDevice,
) -> None:
    saiu = await _rodar_o_laco(monkeypatch, uinput_k17, token=acoes.TOKEN_NADA)
    assert not saiu, saiu


@pytest.mark.parametrize("com_pad", [False, True])
@pytest.mark.parametrize("dono", [1, 2, 3, 4])
def test_a_peca_do_edge_digita_e_clica_no_computador_pela_mao_do_dono(
    monkeypatch: pytest.MonkeyPatch, dono: int, com_pad: bool,
) -> None:
    from hefesto_dualsense4unix.daemon.lifecycle import _as_maos_do_primario

    nas_maos = frozenset({"traseira_esquerda", "fn_direito"})
    uniqs = {n: f"aabbcc00000{n}" for n in (2, 3, 4)}
    monkeypatch.setattr("hefesto_dualsense4unix.daemon.subsystems.poll.gatilhos_de_cada_controle",
                        lambda _d: {u: (frozenset[str](), 0, 0) for u in uniqs.values()})
    daemon: Any = types.SimpleNamespace(
        config=types.SimpleNamespace(mouse_emulation_enabled=True), store=None,
        _gamepad_device=object() if com_pad else None,
        controller=types.SimpleNamespace(botoes_do_edge=lambda u, colher: (
            nas_maos if u == uniqs.get(dono) and colher is not com_pad else frozenset())))
    estado = _estado(buttons_pressed=nas_maos if dono == 1 else frozenset())
    botoes, *_ = _as_maos_do_primario(daemon, frozenset(), estado)
    maos = sub_mouse.ler_as_maos(daemon, estado, botoes)
    assert [m.botoes for m in maos] == [nas_maos if n == dono else frozenset() for n in (1, 2, 3, 4)]
    do_mouse, do_teclado, sem_dono = acoes.resolver(
        {"traseira_esquerda": "KEY_SPACE", "fn_direito": "BTN_LEFT"})
    assert do_teclado["traseira_esquerda"] == ("KEY_SPACE",) and do_mouse["fn_direito"] == "BTN_LEFT"
    assert not nas_maos & set(sem_dono) and not nas_maos & set(acoes.padrao())


@pytest.mark.asyncio
async def test_a_peca_do_edge_ja_na_mao_na_subida_nao_vira_tecla(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(lifecycle_mod, "INPUT_GRACE_SEC", 60.0)
    na_mao = frozenset({"traseira_esquerda"})
    daemon = Daemon(
        controller=FakeController(states=[_estado(buttons_pressed=na_mao)] * 40),
        config=DaemonConfig(poll_hz=200, ipc_enabled=False, udp_enabled=False,
                            autoswitch_enabled=False, mouse_emulation_enabled=False,
                            keyboard_emulation_enabled=False))
    daemon._keyboard_device = MagicMock()
    vistos: list[frozenset[str]] = []
    daemon._prime_keyboard_emulation = vistos.append  # type: ignore[method-assign,assignment]
    laco = asyncio.create_task(daemon.run())
    prazo = time.monotonic() + 30.0
    while not vistos and time.monotonic() < prazo:
        await asyncio.sleep(0.005)
    daemon.stop()
    await laco
    assert vistos and na_mao <= vistos[0], f"a peça segurada na subida digita: {vistos[:1]}"


def test_o_dispatch_mouse_nao_atende_mais_as_teclas_do_analogico(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chamadas: list[Any] = []
    monkeypatch.setattr(
        sub_mouse, "teclas_do_analogico_no_desktop", lambda *a, **k: chamadas.append(a))
    monkeypatch.setattr(sub_mouse, "mover_o_cursor_pelo_giro", lambda *a, **k: None)
    daemon = types.SimpleNamespace(
        _mouse_device=_MouseDoDesktop(), _touchpad_reader=None, store=None)
    sub_mouse.dispatch_mouse(daemon, _estado(), frozenset())
    assert not chamadas


def test_parar_a_emulacao_de_mouse_nao_solta_a_tecla_do_analogico(
    monkeypatch: pytest.MonkeyPatch, uinput_k17: _UinputPorDevice,
) -> None:
    monkeypatch.setattr(
        "hefesto_dualsense4unix.daemon.subsystems.poll.gatilhos_de_cada_controle",
        lambda d: {})
    daemon = types.SimpleNamespace(
        config=types.SimpleNamespace(mouse_emulation_enabled=True),
        _mouse_device=_MouseDoDesktop(), _tabela_no_jogo=None, _teclado_so_no_jogo=False,
        _keyboard_device=MagicMock(), _outros={})
    sub_mouse.trocar_a_tabela_no_jogo(daemon, types.SimpleNamespace(
        button_actions={acoes.EIXO_ESQUERDO: acoes.TOKEN_WASD}, key_bindings=None))
    sub_mouse.teclas_do_analogico_no_desktop(daemon, _estado(raw_lx=32))
    assert ("KEY_A", 1) in _teclas(uinput_k17)
    sub_mouse.stop_mouse_emulation(daemon, persist=False)
    assert ("KEY_A", 0) not in _teclas(uinput_k17), "desligar o mouse soltou a tecla do analógico"
    sub_mouse.fechar_as_teclas_do_analogico(daemon)


PARADAS = [
    ("_mouse_device", lambda d: sub_mouse.stop_mouse_emulation(d, persist=False)),
    ("_keyboard_device", lambda d: subsistema.stop_keyboard_emulation(d)),
    ("_teclas_do_analogico", sub_mouse.fechar_as_teclas_do_analogico),
    ("_mouse_device", lambda d: asyncio.run(subsystems._parar_mouse(d))),
    ("_keyboard_device", lambda d: asyncio.run(subsystems._parar_teclado(d))),
]


@pytest.mark.parametrize(("no", "parar"), PARADAS)
def test_o_no_virtual_so_fecha_com_a_trava_da_volta_que_escreve_nele(no: str, parar: Any) -> None:
    donos: list[int | None] = []

    def fechar() -> None:
        donos.append(gp.trava_da_entrada(daemon).dono)

    daemon = SimpleNamespace(
        config=SimpleNamespace(), **{no: SimpleNamespace(stop=fechar, fechar=fechar)})
    parar(daemon)
    assert donos == [threading.get_ident()], "o nó fechou sem a trava de quem escreve nele"
    assert gp.trava_da_entrada(daemon).dono is None


PAGINA = "06-navegacao.html"


CONTROLES = [
    ("aa:bb:cc:00:00:01", "usb", 1),
    ("aa:bb:cc:00:00:02", "bt", 2),
    ("aa:bb:cc:00:00:03", "usb", 3),
    ("aa:bb:cc:00:00:04", "bt", 4),
]


class _Controle:
    def __init__(self, controles: list[tuple[str, str, int]] = CONTROLES) -> None:
        self._lista = [
            {"connected": True, "transport": via, "is_primary": i == 0,
             "uniq": mac.replace(":", ""), "player_slot": n}
            for i, (mac, via, n) in enumerate(controles)
        ]

    def describe_controllers(self) -> list[dict[str, Any]]:
        return [dict(c) for c in self._lista]


def _daemon_k18(gestos: dict[str, Any] | None = None, *, autoridade: str = "daemon",
            acao_do_ps: str = "fabrica") -> Any:
    chamados: list[tuple[str, tuple[Any, ...]]] = []
    d = SimpleNamespace(
        config=SimpleNamespace(ps_button_action=acao_do_ps, ps_button_command=""),
        _emulation_suppressed=False, store=None, controller=_Controle(),
        _keyboard_device=None, display_authority=autoridade,
        _maquina=mq.MaquinaConfig.model_validate({"gestos": gestos or {}}),
        _hotkey_manager=None,
        chamados=chamados,
    )
    d.set_emulation_suppressed = lambda *a, **_k: chamados.append(("suspender", a))
    return d


@pytest.fixture
def atendentes(monkeypatch: pytest.MonkeyPatch) -> dict[str, list[Any]]:
    feitos: dict[str, list[Any]] = {"chamou": []}

    def _corrotina(nome: str) -> Any:
        async def _feita() -> None:
            feitos["chamou"].append((nome, hotkey_daemon.quem_faz_o_gesto()))
        return _feita

    monkeypatch.setattr(hotkey, "build_profile_cycle_callback",
                        lambda _d, sentido, _trava=None: _corrotina(
                            "perfil+" if sentido > 0 else "perfil-"))
    monkeypatch.setattr(hotkey, "build_next_bridge_callback", lambda _d: _corrotina("modo"))
    monkeypatch.setattr(steam_launcher, "open_or_focus_steam",
                        lambda *a, **k: feitos["chamou"].append(("steam", None)) or True)
    monkeypatch.setattr(autoswitch, "jogo_do_wrapper_vivo", lambda **_k: None)
    monkeypatch.setattr(fora_do_servico, "abrir",
                        lambda argv, **k: feitos["chamou"].append(("abrir", list(argv)))
                        or fora_do_servico.Abertura(caminho="unidade", motivo="régua"))
    return feitos


def _rodar_k18(resultado: Any) -> None:
    if asyncio.iscoroutine(resultado):
        asyncio.run(resultado)


def _apertar_k18(mgr: HotkeyManager, botoes: tuple[str, ...], *, de: str | None = None,
             t0: float = 0.0) -> None:

    async def _cena() -> None:
        mgr.observe(list(botoes), now=t0, de=de)
        mgr.observe(list(botoes), now=t0 + 0.2, de=de)
        mgr.observe([], now=t0 + 0.3, de=de)
        atual = asyncio.current_task()
        pendentes = [t for t in asyncio.all_tasks() if t is not atual]
        if pendentes:
            await asyncio.gather(*pendentes)

    asyncio.run(_cena())


def _listas_do_ensaio() -> dict[str, list[str]]:

    doc = onde.pagina(PAGINA, publicado=False).read_text(encoding="utf-8")
    fora: dict[str, list[str]] = {}
    for m in re.finditer(r'<select\b([^>]*data-gesto="acao-do-gesto"[^>]*)>(.*?)</select>',
                         doc, re.S):
        linha = re.search(r'data-linha="([^"]+)"', m.group(1))
        assert linha, "uma lista da tabela dos gestos nasceu sem `data-linha`"
        fora[linha.group(1)] = re.findall(r"<option[^>]*>([^<]*)</option>", m.group(2))
    return fora


def test_a_lista_do_ensaio_e_o_vocabulario_do_produto() -> None:
    listas = _listas_do_ensaio()
    assert set(listas) == set(ag.TODOS_OS_GESTOS) - {ag.GESTO_DO_PS}, listas.keys()
    rotulos = [r for _g, ops in ag.por_grupo() for _t, r in ops]
    for gesto, ops in listas.items():
        assert ops == rotulos, f"a lista do {gesto} diverge do vocabulário: {ops}"
        assert "Religar o controle" not in ops
        assert ag.rotulo(ag.NADA) in ops, "o «— Nada —» saiu: a §14 o devolveu nos seis"


def test_todo_token_tem_atendente(atendentes: dict[str, list[Any]],
                                  monkeypatch: pytest.MonkeyPatch) -> None:
    rodados: list[str] = []
    monkeypatch.setattr(hotkey, "_rodar_o_script_do_gesto",
                        lambda _d, gesto, caminho, quem: rodados.append(caminho))
    esperado = {
        ag.PERFIL_SEGUINTE: ("perfil+",), ag.PERFIL_ANTERIOR: ("perfil-",),
        ag.MODO_SEGUINTE: ("modo",),
        ag.ABRIR_A_STEAM: ("steam",),
        ag.ABRIR_O_HEFESTO: ("abrir",), ag.REINICIAR_O_SERVICO: ("abrir",),
        ag.PARAR_O_SERVICO: ("abrir",),
    }
    for faz in ag.ACOES:
        atendentes["chamou"].clear()
        rodados.clear()
        d = _daemon_k18()
        d._navegacao_interna = NavegacaoInterna(ligada=False)
        d._navegacao_interna.declarar_foco(True)
        atos = hotkey._AtosDoGesto(d)
        escolha = ag.EscolhaDoGesto(faz, "/x/y.sh" if faz == ag.SCRIPT else None, True)
        _rodar_k18(atos.fazer("ps_options", escolha, None))
        assert atos._fio("ps_options").esperar(5.0)
        nomes = tuple(n for n, _ in atendentes["chamou"])
        if faz in esperado:
            assert nomes == esperado[faz], (faz, nomes)
        elif faz == ag.SUSPENDER:
            assert d.chamados == [("suspender", ())]
        elif faz == ag.SAIR_DO_MODO_JOGO:
            assert d.chamados == [("suspender", (False,))]
        elif faz == ag.SCRIPT:
            assert rodados == ["/x/y.sh"]
        elif faz == ag.TRAVAR_A_NAVEGACAO:
            assert d._navegacao_interna.ligada is True and nomes == ()
        elif faz == ag.NADA:
            assert nomes == () and d.chamados == []
        else:  # pragma: no cover
            pytest.fail(f"o token {faz!r} não tem atendente nesta régua")


def test_o_de_fabrica_e_o_ato_de_antes(atendentes: dict[str, list[Any]]) -> None:
    assert {g.nome_no_gerente: g.botoes for g in ag.GESTOS.values()} == {
        "gamemode": hotkey_daemon.DEFAULT_COMBO_GAMEMODE,
        "next": hotkey_daemon.DEFAULT_COMBO_NEXT,
        "prev": hotkey_daemon.DEFAULT_COMBO_PREV,
        "ponte": hotkey_daemon.DEFAULT_COMBO_PONTE,
        "mascara": hotkey_daemon.DEFAULT_COMBO_MASCARA,
        "ps_solo": ("ps",),
    }
    d = _daemon_k18()
    hotkey.start_hotkey_manager(d)
    mgr = d._hotkey_manager
    assert set(mgr._combos_configurados()) == {
        g.nome_no_gerente for c, g in ag.TODOS_OS_GESTOS.items()
        if c not in ag.DO_PS_SOZINHO and ag.de_fabrica(c)
        and ag.PADRAO[c] != ag.TRAVAR_A_NAVEGACAO}, "sem a janela na frente, a trava não cala botão"
    feitos = []
    for gesto in ("ps_cima", "ps_baixo", "ps_r3"):
        atendentes["chamou"].clear()
        _apertar_k18(mgr, ag.GESTOS[gesto].botoes)
        feitos.append(atendentes["chamou"][0][0])
    assert feitos == ["perfil+", "perfil-", "modo"]
    atendentes["chamou"].clear()
    _apertar_k18(mgr, ag.GESTOS["ps_l3"].botoes)
    assert atendentes["chamou"] == [], "o PS + L3 de fábrica é livre: não faz nada"
    _apertar_k18(mgr, ag.GESTOS["ps_options"].botoes)
    assert d.chamados == [("suspender", ())], "o PS + Options deixou de suspender"


class _PonteDoDaemon:
    def __init__(self, daemon: Any, *, arquivo: str | None = None) -> None:

        class _Servidor(IpcHandlersMixin):
            pass

        self.servidor = _Servidor()
        self.servidor.daemon = daemon  # type: ignore[assignment]
        self.arquivo = arquivo
        self.escolhas: list[str] = []
        self.declarados: list[dict[str, Any]] = []

    def machine_declare(self, maquina: dict[str, Any]) -> tuple[bool, str | None]:
        self.declarados.append(maquina)
        r = asyncio.run(self.servidor._handle_machine_declare({"maquina": maquina}))
        return bool(r.get("ok")), r.get("reason")

    def escolher_arquivo(self, titulo: str, padrao: str = "*", **_: Any) -> str | None:
        self.escolhas.append(f"{titulo}|{padrao}")
        return self.arquivo


def _clicar(ponte: Any, gesto: str, faz: str) -> Any:

    pacotes._carregar_tudo()
    fn = pacotes.gesto_da_pagina(PAGINA, "acao-do-gesto")
    assert fn is not None, "a lista dos gestos voltou a não ter dono"
    ctx = pacotes.Contexto(state={})
    return fn(ctx, {"linha": gesto, "rotulo": ag.rotulo(faz), "valor": faz}, ponte)


def test_escolher_na_tela_muda_o_controle(atendentes: dict[str, list[Any]]) -> None:
    d = _daemon_k18()
    hotkey.start_hotkey_manager(d)
    _clicar(_PonteDoDaemon(d), "ps_options", ag.PERFIL_SEGUINTE)
    assert mq.carregar_maquina().gestos["ps_options"].faz == ag.PERFIL_SEGUINTE
    assert d._maquina.gestos["ps_options"].faz == ag.PERFIL_SEGUINTE, (
        "o daemon não releu a tabela no mesmo pedido")
    _apertar_k18(d._hotkey_manager, ("ps", "options"))
    assert [n for n, _ in atendentes["chamou"]] == ["perfil+"]
    assert d.chamados == []


def test_a_pagina_de_antes_recusa_como_antes() -> None:
    d = _daemon_k18()
    ponte = _PonteDoDaemon(d)
    with pytest.raises(ValueError):
        _clicar(ponte, "", ag.NADA)
    assert ponte.declarados == []


@pytest.mark.parametrize("mac,via,numero", CONTROLES)
def test_o_gesto_de_qualquer_controle_faz_o_escolhido(
        atendentes: dict[str, list[Any]], mac: str, via: str, numero: int) -> None:
    d = _daemon_k18({"ps_l3": {"faz": "perfil_seguinte"}, "ps_cima": {"faz": "modo_seguinte"}})
    hotkey.start_hotkey_manager(d)
    _apertar_k18(d._hotkey_manager, ("ps", "l3"), de=mac)
    _apertar_k18(d._hotkey_manager, ("ps", "dpad_up"), de=mac, t0=1.0)
    assert atendentes["chamou"] == [("perfil+", mac), ("modo", mac)]


def _script(pasta: pathlib.Path, nome: str = "limpa.sh", *, corpo: bytes = b"#!/bin/sh\nexit 0\n",
            modo: int = 0o700) -> pathlib.Path:
    pasta.chmod(0o700)
    arquivo = pasta / nome
    arquivo.write_bytes(corpo)
    arquivo.chmod(modo)
    return arquivo


def test_as_guardas_do_arquivo(tmp_path: pathlib.Path) -> None:
    bom = _script(tmp_path)
    assert ag.conferir_o_script(str(bom)) is None
    assert ag.conferir_o_script("limpa.sh") == ag.CAMINHO_INVALIDO
    assert ag.conferir_o_script(str(tmp_path / "nao-ha.sh")) == ag.SEM_O_ARQUIVO
    assert ag.conferir_o_script(str(bom), uid=os.getuid() + 1) == ag.DE_OUTRO_DONO
    grupo = _script(tmp_path, "g.sh", modo=0o720)
    assert ag.conferir_o_script(str(grupo)) == ag.GRAVAVEL_POR_OUTROS
    assert ag.conferir_o_script(str(_script(tmp_path, "x.sh", modo=0o600))) == ag.SEM_EXECUCAO
    assert ag.conferir_o_script(
        str(_script(tmp_path, "b.sh", corpo=b"echo oi\n"))) == ag.SEM_O_INTERPRETADOR
    tmp_path.chmod(0o770)
    try:
        assert ag.conferir_o_script(str(bom)) == ag.PASTA_GRAVAVEL
    finally:
        tmp_path.chmod(0o700)


@pytest.fixture
def gerenciador(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    estado: dict[str, Any] = {"cmds": [], "recados": [], "rc": 0,
                              "fim": "Finished with result: success"}

    def _run(cmd: Any, env: Any) -> subprocess.CompletedProcess[str]:
        estado["cmds"].append(list(cmd))
        return subprocess.CompletedProcess(list(cmd), estado["rc"], "",
                                           f"Running as unit: x\n{estado['fim']}\n")

    monkeypatch.setattr(fora_do_servico, "contexto_atual",
                        lambda **_k: fora_do_servico.Contexto(
                            gerenciador=True, herdaria="dentro do serviço h.service",
                            oom_do_gerenciador=100))
    monkeypatch.setattr(fora_do_servico, "_executar_esperando", lambda _teto: _run)
    monkeypatch.setattr(desktop_notifications, "notify",
                        lambda **k: estado["recados"].append(k["body"]) or True)
    return estado


def test_o_script_roda_sem_shell_com_teto_e_diz_quem_fez(
        tmp_path: pathlib.Path, gerenciador: dict[str, Any]) -> None:
    arquivo = _script(tmp_path)
    d = _daemon_k18()
    hotkey._rodar_o_script_do_gesto(d, "ps_l3", str(arquivo), "aa:bb:cc:00:00:02")
    assert len(gerenciador["cmds"]) == 1
    cmd = gerenciador["cmds"][0]
    assert cmd[cmd.index("--") + 1:] == [str(arquivo)], cmd
    assert "sh" not in cmd and "-c" not in cmd
    assert "--wait" in cmd and "--property=RuntimeMaxSec=60" in cmd
    assert f"--setenv={ag.VARIAVEL_DO_JOGADOR}=2" in cmd
    assert f"--setenv={ag.VARIAVEL_DO_TRANSPORTE}=bt" in cmd
    assert not any("aa:bb:cc" in a or "aabbcc" in a for a in cmd), "o endereço vazou"
    assert gerenciador["recados"] == []


def test_o_script_que_sai_com_3_roda_uma_vez_e_da_o_recado(
        tmp_path: pathlib.Path, gerenciador: dict[str, Any]) -> None:
    gerenciador["rc"] = 3
    gerenciador["fim"] = ("Finished with result: exit-code\n"
                          "Main processes terminated with: code=exited/status=3")
    hotkey._rodar_o_script_do_gesto(_daemon_k18(), "ps", str(_script(tmp_path)), None)
    assert len(gerenciador["cmds"]) == 1
    assert gerenciador["recados"] == ["limpa.sh: saiu com o código 3."]


def test_o_script_que_passa_do_teto_e_parado(
        tmp_path: pathlib.Path, gerenciador: dict[str, Any]) -> None:
    gerenciador["rc"] = 1
    gerenciador["fim"] = "Finished with result: timeout"
    hotkey._rodar_o_script_do_gesto(_daemon_k18(), "ps", str(_script(tmp_path)), None)
    assert gerenciador["recados"] == ["limpa.sh: passou de 60 s e foi parado."]


def test_a_recusa_do_gerenciador_tenta_a_outra_forma(
        tmp_path: pathlib.Path, gerenciador: dict[str, Any]) -> None:
    gerenciador["rc"] = 1
    gerenciador["fim"] = "Unknown assignment: ExitType=cgroup"
    resultado = fora_do_servico.rodar_e_esperar(
        [str(_script(tmp_path))], env={}, teto_s=60,
        popen=lambda *a, **k: SimpleNamespace(pid=1, wait=lambda timeout=None: 0))
    assert len(gerenciador["cmds"]) == 2
    assert resultado.caminho == "popen" and resultado.saiu_com == 0


@pytest.mark.parametrize("estrago", ["dono", "sumiu"])
def test_o_daemon_confere_de_novo_na_hora_de_rodar(
        tmp_path: pathlib.Path, gerenciador: dict[str, Any],
        monkeypatch: pytest.MonkeyPatch, estrago: str) -> None:
    arquivo = _script(tmp_path)
    if estrago == "sumiu":
        arquivo.unlink()
    else:
        outro = os.getuid() + 1
        monkeypatch.setattr(ag.os, "getuid", lambda: outro)
    hotkey._rodar_o_script_do_gesto(_daemon_k18(), "ps", str(arquivo), None)
    assert gerenciador["cmds"] == []
    motivo = ag.SEM_O_ARQUIVO if estrago == "sumiu" else ag.DE_OUTRO_DONO
    assert gerenciador["recados"] == [f"limpa.sh: {motivo}."]


def test_a_tela_recusa_o_script_sem_permissao_e_nao_grava(tmp_path: pathlib.Path) -> None:
    ruim = _script(tmp_path, "ruim.sh", corpo=b"echo oi\n")
    d = _daemon_k18()
    ponte = _PonteDoDaemon(d, arquivo=str(ruim))
    with pytest.raises(RuntimeError, match="#!"):
        _clicar(ponte, "ps", ag.SCRIPT)
    assert ponte.escolhas == ["Escolher um script|*.sh"]
    assert ponte.declarados == []
    assert "ps" not in mq.carregar_maquina().gestos


def test_cancelar_o_seletor_nao_grava(tmp_path: pathlib.Path) -> None:
    d = _daemon_k18()
    ponte = _PonteDoDaemon(d, arquivo=None)
    assert _clicar(ponte, "ps", ag.SCRIPT) is None
    assert ponte.declarados == []


def test_o_script_escolhido_vai_para_a_maquina(tmp_path: pathlib.Path) -> None:
    bom = _script(tmp_path)
    d = _daemon_k18()
    _clicar(_PonteDoDaemon(d, arquivo=str(bom)), "ps_cima", ag.SCRIPT)
    gesto = mq.carregar_maquina().gestos["ps_cima"]
    assert (gesto.faz, gesto.script) == (ag.SCRIPT, os.path.realpath(bom))


def test_o_perfil_nao_carrega_gesto_nem_script() -> None:
    from pydantic import ValidationError

    from hefesto_dualsense4unix.profiles.schema import Profile

    base = {"name": "x", "match": {"type": "criteria"}}
    for intruso in ({"gestos": {"ps": {"faz": "script", "script": "/x.sh"}}},
                    {"script": "/x.sh"}):
        with pytest.raises(ValidationError):
            Profile.model_validate({**base, **intruso})


def test_a_maquina_so_aceita_a_forma_certa() -> None:
    for ruim in ({"gestos": {"ps_x": {"faz": "nada"}}},
                 {"gestos": {"ps": {"faz": "voar"}}},
                 {"gestos": {"ps": {"faz": "script", "script": "relativo.sh"}}},
                 {"gestos": {"ps": {"faz": "script"}}},
                 {"gestos": {"ps_l3": {"faz": "nada", "tecla": "KEY_F11"}}},
                 {"gestos": {"ps": {"faz": "nada", "tecla": "BTN_LEFT"}}},
                 {"gestos": {"ps": {"faz": "nada", "tecla": "KEY_NAO_EXISTE"}}}):
        with pytest.raises(ValueError):
            mq.MaquinaConfig.model_validate(ruim)
    assert mq.gravar_maquina({"gestos": {"ps": {"faz": "script", "script": "/a/b.sh"}}})
    assert mq.gravar_maquina({"gestos": {"ps": {"faz": "nada"}}})
    assert mq.carregar_maquina().gestos["ps"].script is None
    assert mq.gravar_maquina({"gestos": {"ps": {"faz": "nada", "tecla": "KEY_F11"}}})
    assert mq.carregar_maquina().gestos["ps"].tecla == "KEY_F11"
    assert mq.gravar_maquina({"gestos": {"ps": {"faz": "abrir_a_steam"}}})
    assert mq.carregar_maquina().gestos["ps"].tecla is None
    assert mq.gravar_maquina({"gestos": {"ps": None}})
    assert "ps" not in mq.carregar_maquina().gestos


def _no_disco(perfis: dict[str, str | None], *, faz: str | None = "nada",
              computador: str | None = None, ativo: str | None = None,
              marcado: str | None = None) -> dict[str, bytes]:
    from hefesto_dualsense4unix.profiles import loader

    for quando, (nome, tecla) in enumerate(perfis.items(), 1):
        loader.save_profile(Profile(name=nome, match={"type": "manual"},
                                    button_actions={"ps": tecla} if tecla else None))
        os.utime(loader.arquivo_do_perfil(nome), (quando, quando))
    if ativo:
        session.save_last_profile(ativo)
    if marcado:
        session.save_active_marker(marcado)
    do_global = {"global": {"button_actions": {"ps": computador}}} if computador else {}
    assert mq.gravar_maquina({"computador": {"migrado": True, **do_global},
                              **({"gestos": {"ps": {"faz": faz}}} if faz else {})})
    return {n: loader.arquivo_do_perfil(n).read_bytes() for n in perfis}


A_MIGRACAO: dict[str, tuple[dict[str, Any], tuple[str, Any]]] = {
    "a do computador vence": (
        {"perfis": {"Um": "KEY_F1"}, "computador": "KEY_F9", "ativo": "Um"}, ("nada", "KEY_F9")),
    "sem ato a do computador": (
        {"perfis": {}, "computador": "KEY_F9", "faz": None}, ("nada", "KEY_F9")),
    "a do ativo": (
        {"perfis": {"Um": "KEY_F1", "Dois": "KEY_F2"}, "ativo": "Dois"}, ("nada", "KEY_F2")),
    "o ativo sem tecla segue calado": (
        {"perfis": {"Um": "KEY_F1", "Dois": None}, "ativo": "Dois"}, ("nada", None)),
    "a unica dos perfis": (
        {"perfis": {"Um": "KEY_F1", "Dois": "KEY_F1", "Tres": None}}, ("nada", "KEY_F1")),
    "sem ativo a do gravado por ultimo": (
        {"perfis": {"Um": "KEY_F1", "Dois": "KEY_F2"}}, ("nada", "KEY_F2")),
    "o ato escolhido vence a tecla": (
        {"perfis": {"Um": "KEY_F1"}, "ativo": "Um", "computador": "KEY_F9",
         "faz": ag.MODO_SEGUINTE}, (ag.MODO_SEGUINTE, None)),
    "sem ato a do ativo": (
        {"perfis": {"Um": "KEY_F1", "Dois": "KEY_F2"}, "ativo": "Um", "faz": None},
        ("nada", "KEY_F1")),
    "sem ato a do ultimo em vigor": (
        {"perfis": {"Um": "KEY_F1", "Dois": "KEY_F2", "Tres": None}, "ativo": "Tres",
         "marcado": "Um", "faz": None}, ("nada", "KEY_F1")),
    "quem nunca escolheu": ({"perfis": {"Um": None}, "ativo": "Um", "faz": None},
                            (ag.ABRIR_O_HEFESTO, None)),
}


@pytest.mark.parametrize("caso", list(A_MIGRACAO))
def test_a_tecla_do_ps_sobe_uma_vez_e_o_perfil_fica_como_esta(
        monkeypatch: pytest.MonkeyPatch, caso: str) -> None:
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc

    campos, quer = A_MIGRACAO[caso]
    antes = _no_disco(**campos)
    diario: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(opc.logger, "info", lambda ev, **c: diario.append((ev, c)))
    perdidas = {n: t for n, t in campos["perfis"].items() if t and t != quer[1]}

    def _ps() -> tuple[str, str | None]:
        e = ag.tabela(mq.carregar_maquina())["ps"]
        return e.faz, e.tecla

    for _ in range(2):
        opc.a_tecla_do_ps_sobe_ao_computador()
        assert _ps() == quer
    assert [c["perfis"] for ev, c in diario if ev == "ps_tecla_do_perfil_nao_vale_mais"] == (
        [perdidas] if perdidas else []), "o diário diz uma vez que tecla deixou de valer"
    assert {n: loader.arquivo_do_perfil(n).read_bytes() for n in antes} == antes
    assert mq.gravar_maquina({"gestos": {"ps": {"faz": "nada", "tecla": None}}})
    assert opc.restaurar_o_computador()
    opc.a_tecla_do_ps_sobe_ao_computador()
    assert _ps() == ("nada", None), "a tecla de ontem voltou depois de «Nada»"


def test_a_bandeja_e_o_controle_chamam_o_mesmo_ato(atendentes: dict[str, list[Any]]) -> None:
    from hefesto_dualsense4unix.cli import cmd_tray

    assert cmd_tray._abrir_o_painel is ab.abrir_o_painel
    assert cmd_tray._servico is ab.mexer_no_servico
    assert cmd_tray.LANCADOR_DO_PAINEL is ab.LANCADOR_DO_PAINEL
    for faz, ato in ((ag.ABRIR_O_HEFESTO, "abrir"), (ag.REINICIAR_O_SERVICO, "reiniciar"),
                     (ag.PARAR_O_SERVICO, "parar")):
        atendentes["chamou"].clear()
        atos = hotkey._AtosDoGesto(_daemon_k18())
        atos.fazer("ps_l3", ag.EscolhaDoGesto(faz, None, True), None)
        assert atos._fio("ps_l3").esperar(5.0)
        assert atendentes["chamou"] == [
            ("abrir", [sys.executable, "-m", "hefesto_dualsense4unix.app.actions.atos_da_bandeja",
                       ato])]


def test_o_main_da_bandeja_e_o_ato_do_usuario(monkeypatch: pytest.MonkeyPatch) -> None:

    feitos: list[str] = []
    monkeypatch.setattr(ab, "mexer_no_servico", lambda v: feitos.append(v) or True)
    monkeypatch.setattr(ab, "abrir_o_painel", lambda: feitos.append("painel"))
    assert [ab.main([a]) for a in ("reiniciar", "parar", "abrir")] == [0, 0, 0]
    assert feitos == ["restart", "stop", "painel"]
    assert ab.main(["ativar-de-mentira"]) == 2


def _pintar() -> dict[str, Any]:

    a06_navegacao._A_MAQUINA = None
    return a06_navegacao._o_que_os_gestos_fazem()


def _o_ps_pintado() -> str:

    a06_navegacao._A_MAQUINA = None
    return a06_navegacao._o_que_o_ps_faz()


def test_a_tela_pinta_o_que_a_maquina_diz(tmp_path: pathlib.Path) -> None:
    bom = _script(tmp_path)
    assert mq.gravar_maquina({"gestos": {
        "ps_l3": {"faz": "abrir_o_hefesto"}, "ps": {"faz": "nada"},
        "ps_cima": {"faz": "script", "script": str(bom)}}})
    pintado = _pintar()
    assert pintado["faz-ps_l3"] == ag.ABRIR_O_HEFESTO
    assert "faz-ps" not in pintado, "a tabela voltou a ter a linha do PS sozinho"
    assert _o_ps_pintado() == ag.NADA
    assert pintado["faz-ps_options"] == ag.SUSPENDER
    assert pintado["script-ps_cima"] == "limpa.sh" and pintado["faz-ps_cima"] == ag.SCRIPT
    assert pintado["script-ps"] == "Escolher um script…"
    chaves = list(pintado)
    assert chaves.index("script-ps_cima") < chaves.index("faz-ps_cima")


def test_a_escolha_sobrevive_a_reabrir_a_aba(atendentes: dict[str, list[Any]]) -> None:
    d = _daemon_k18()
    _clicar(_PonteDoDaemon(d), "ps", ag.NADA)
    assert _o_ps_pintado() == ag.NADA
    assert _o_ps_pintado() == ag.NADA


def test_o_ensaio_tem_os_enderecos_da_pintura() -> None:

    doc = onde.pagina(PAGINA, publicado=False).read_text(encoding="utf-8")
    for g in ag.TODOS_OS_GESTOS:
        if g != ag.GESTO_DO_PS:
            assert f'data-campo="faz-{g}" data-hef-alvo="valor"' in doc, g
        assert f'<option data-campo="script-{g}" value="{ag.SCRIPT}"' in doc, g


MODOS = {
    "dualsense": {"gamepad_caminho": "dualsense"},
    "xbox": {"gamepad_caminho": "xbox"},
    "navegacao": {"gamepad_caminho": "mouse_teclado"},
    "steam_input": {"gamepad_caminho": "dualsense", "steam_input": True},
}


JOGOS = {"fechado": ("daemon", None), "com_autoridade": ("game", None),
         "vivo_sem_autoridade": ("daemon", 9972426)}


SEXTOS = {"nada": {"ps": {"faz": "nada"}}, "steam": {"ps": {"faz": "abrir_a_steam"}},
          "nao_declarado": {}, "tecla": {"ps": {"faz": "nada", "tecla": "KEY_F11"}}}


@pytest.mark.parametrize("sexto", list(SEXTOS))
@pytest.mark.parametrize("jogo", list(JOGOS))
@pytest.mark.parametrize("modo", list(MODOS))
def test_o_ps_sozinho_so_age_sem_jogo_e_de_fabrica_abre_o_hefesto(
        monkeypatch: pytest.MonkeyPatch, modo: str, jogo: str, sexto: str) -> None:
    abertas: list[str | None] = []
    autoridade, appid = JOGOS[jogo]
    monkeypatch.setattr(hotkey, "_abrir_o_ato_da_bandeja", lambda ato, _g: abertas.append(ato))
    monkeypatch.setattr(hotkey, "_digitar_o_ps", lambda _d, tecla: abertas.append(tecla))
    monkeypatch.setattr(steam_launcher, "open_or_focus_steam",
                        lambda *a, **k: abertas.append("steam") or True)
    monkeypatch.setattr(autoswitch, "jogo_do_wrapper_vivo", lambda **_k: appid)
    faz = {"steam": ["steam"], "nao_declarado": ["abrir"], "tecla": ["KEY_F11"]}.get(sexto, [])
    for mac, _via, _n in CONTROLES:
        abertas.clear()
        d = _daemon_k18(SEXTOS[sexto], autoridade=autoridade)
        d.config.__dict__.update(MODOS[modo])
        gesto = hotkey.build_ps_solo_callback(d)
        mgr = HotkeyManager(on_ps_solo=gesto)
        mgr.observe(["ps"], now=0.0, de=mac)
        mgr.observe([], now=0.1, de=mac)
        assert gesto.esperar(5.0)
        assert abertas == (faz if jogo == "fechado" else []), (modo, jogo, sexto, mac)


def _segurou(d: Any, de: str) -> None:
    hotkey.start_hotkey_manager(d)
    mgr = d._hotkey_manager

    async def _cena() -> None:
        _segurar(mgr, 2.2, de=de)
        for _ in range(3):
            assert await asyncio.to_thread(
                mgr.on_saida.__self__._fio(ag.GESTO_DE_SEGURAR).esperar, 5.0)
            await asyncio.sleep(0.01)

    asyncio.run(_cena())


@pytest.mark.parametrize("modo", list(MODOS))
@pytest.mark.parametrize("gestos, feito", [
    ({}, "abrir"), ({"ps": {"faz": "nada"}}, "abrir"),
    ({"ps_segurado": {"faz": ag.SUSPENDER}}, "suspender"),
    ({"ps_segurado": {"faz": ag.PERFIL_SEGUINTE}}, "perfil+"),
    ({"ps_segurado": {"faz": "extensao:luz"}}, "extensao"),
    ({"ps_segurado": {"faz": ag.ABRIR_A_STEAM}}, "steam"), ({"ps_segurado": {"faz": ag.NADA}}, None)])
def test_o_ps_segurado_faz_a_escolha_da_tabela(
        atendentes: dict[str, list[Any]], monkeypatch: pytest.MonkeyPatch, modo: str,
        gestos: dict[str, Any], feito: str | None) -> None:
    monkeypatch.setattr(hotkey, "_extensoes_com_gesto", lambda _d: frozenset({"luz"}))
    monkeypatch.setattr(hotkey, "_avisar_a_extensao",
                        lambda *a: atendentes["chamou"].append(("extensao", a)))
    for mac, _via, _n in CONTROLES:
        d = _daemon_k18(gestos)
        d.config.__dict__.update(MODOS[modo])
        atendentes["chamou"].clear()
        _segurou(d, mac)
        nomes = [n for n, _ in (*atendentes["chamou"], *d.chamados)]
        assert nomes == ([feito] if feito else []), (
            "D-3012-O-PS-SEGURADO-E-GESTO-DA-TABELA-E-NASCE-EM-ABRIR-O-HEFESTO", modo, gestos, mac)


@pytest.mark.parametrize("jogo", ["com_autoridade", "vivo_sem_autoridade", "nativo"])
@pytest.mark.parametrize("faz, age", [
    (ag.ABRIR_O_HEFESTO, False), (ag.PERFIL_SEGUINTE, False), (ag.SUSPENDER, True), (ag.MODO_SEGUINTE, True)])
def test_com_o_jogo_aberto_o_ps_segurado_so_faz_a_saida(
        atendentes: dict[str, list[Any]], monkeypatch: pytest.MonkeyPatch, jogo: str, faz: str,
        age: bool) -> None:
    autoridade, appid = JOGOS.get(jogo, ("daemon", None))
    monkeypatch.setattr(autoswitch, "jogo_do_wrapper_vivo", lambda **_k: appid)
    d = _daemon_k18({"ps_segurado": {"faz": faz}}, autoridade=autoridade)
    d._native_mode = jogo == "nativo"
    _segurou(d, CONTROLES[1][0])
    agiu = bool(atendentes["chamou"] or d.chamados)
    assert agiu is (age and (jogo != "nativo" or faz == ag.MODO_SEGUINTE)), (
        "D-3112-COM-O-JOGO-ABERTO-O-PS-SEGURADO-SO-FAZ-A-SAIDA")


def test_o_ps_segurado_se_guarda_no_computador_e_nao_vira_combo() -> None:
    antigo = mq.MaquinaConfig.model_validate({"gestos": {"ps": {"faz": "nada", "tecla": "KEY_F11"}}})
    assert ag.tabela(antigo)["ps_segurado"].faz == ag.ABRIR_O_HEFESTO
    assert ag.tabela(antigo)["ps"].tecla == "KEY_F11"
    assert "ps_segurado" not in ag.combos_ativos(antigo) and ag.botao_livre(antigo, "square")
    ponte = _PonteDoDaemon(_daemon_k18())
    _clicar(ponte, "ps_segurado", ag.SUSPENDER)
    assert _pintar()["faz-ps_segurado"] == ag.SUSPENDER and _o_ps_pintado() == ag.ABRIR_O_HEFESTO
    travas = {"ps_triangle": {"faz": ag.NADA}, "ps_segurado": {"faz": ag.TRAVAR_A_NAVEGACAO}}
    assert ag.combos_do_ato({"gestos": travas}, ag.TRAVAR_A_NAVEGACAO) == [], "a dica diz que tocar trava"
    for torto in ({"faz": "nada", "removido": True}, {"faz": "nada", "tecla": "KEY_F1"}):
        with pytest.raises(ValueError):
            mq.MaquinaConfig.model_validate({"gestos": {"ps_segurado": torto}})


@pytest.mark.parametrize("legado, declarado, faz", [
    ("fabrica", None, ag.ABRIR_O_HEFESTO), ("steam", None, ag.ABRIR_A_STEAM),
    ("none", None, ag.NADA), ("custom", None, "custom"),
    *((legado, ag.PARAR_O_SERVICO, ag.PARAR_O_SERVICO)
      for legado in ("fabrica", "steam", "none", "custom")),
])
def test_o_padrao_do_ps_mora_so_na_tabela_e_o_pedido_do_reload_segue_atendido(
        legado: str, declarado: str | None, faz: str) -> None:
    d = _daemon_k18({"ps": {"faz": declarado}} if declarado else None, acao_do_ps=legado)
    assert hotkey._a_metade_da_maquina(d.config, hotkey._o_ps_do_computador(d)) == faz


def test_quem_nunca_escolheu_segue_a_tabela_e_nao_um_padrao_do_servico(
        monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.daemon.main import montar_a_configuracao

    config = montar_a_configuracao()
    assert config.ps_button_action == "fabrica"
    for faz in (ag.ABRIR_O_HEFESTO, ag.MODO_SEGUINTE):
        monkeypatch.setitem(ag.PADRAO, ag.GESTO_DO_PS, faz)
        assert hotkey._a_metade_da_maquina(config, ag.tabela(None)[ag.GESTO_DO_PS]) == faz


@pytest.mark.parametrize("gesto", list(ag.GESTOS))
def test_o_nada_cala_os_seis(atendentes: dict[str, list[Any]], gesto: str,
                             monkeypatch: pytest.MonkeyPatch) -> None:
    no_fio: list[str] = []
    original = hotkey._AtosDoGesto._fio

    def _anotar(self: Any, g: str) -> Any:
        no_fio.append(g)
        return original(self, g)

    monkeypatch.setattr(hotkey._AtosDoGesto, "_fio", _anotar)
    d = _daemon_k18({gesto: {"faz": "nada"}})
    hotkey.start_hotkey_manager(d)
    mgr = d._hotkey_manager
    _apertar_k18(mgr, ag.GESTOS[gesto].botoes)
    assert mgr.on_ps_solo.esperar(5.0)
    assert atendentes["chamou"] == [] and d.chamados == []
    assert no_fio == [], f"o «— Nada —» de {gesto} foi ao fio dos atos de fora"


def test_o_sexto_que_nao_e_a_steam_vai_ao_laco_com_quem_fez(
        atendentes: dict[str, list[Any]]) -> None:

    async def _cena() -> None:
        d = _daemon_k18({"ps": {"faz": "modo_seguinte"}})
        hotkey.start_hotkey_manager(d)
        mgr = d._hotkey_manager
        mgr.observe(["ps"], now=0.0, de="aa:bb:cc:00:00:03")
        mgr.observe([], now=0.1, de="aa:bb:cc:00:00:03")
        for _ in range(200):
            if atendentes["chamou"]:
                break
            await asyncio.sleep(0.01)

    asyncio.run(_cena())
    assert atendentes["chamou"] == [("modo", "aa:bb:cc:00:00:03")]


class _PonteComMaquina(PonteDeMentira):
    def machine_declare(self, maquina: dict) -> tuple[bool, str | None]:
        self.chamadas.append(("machine.declare", maquina))
        return True, None


ROTULOS = ["__TOGGLE_OSK__", "__OPEN_OSK__", "__CLOSE_OSK__"]


SEM_TECLADO = {"enabled": True, "osk_disponivel": False}


def test_so_quem_nao_tem_recebe_a_frase() -> None:
    assert frase_do_teclado_na_tela(None) == ""
    assert frase_do_teclado_na_tela(True) == "", "mandou instalar o que já está instalado"
    frase = frase_do_teclado_na_tela(False)
    assert "não há teclado na tela instalado" in frase
    assert "escrever texto com o controle exige mapear as letras uma a uma" in frase
    assert "não há como escrever" not in frase
    assert frase.index("wvkbd-mobintl") < frase.index("onboard")


def test_o_modulo_das_acoes_puras_nao_carrega_o_gtk() -> None:
    codigo = (
        "import sys; sys.modules['gi'] = None; "
        "import hefesto_dualsense4unix.app.actions.input_actions as m; "
        "assert m.humanize_button('l1') == 'L1'")
    r = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, f"o módulo ainda carrega o GTK: {r.stderr[-300:]}"


@pytest.fixture
def linha_e_pacotes():

    pacotes._carregar_tudo()
    fn = pacotes.gesto_da_pagina("06-navegacao.html", "linha-de-botao")
    assert fn is not None
    return fn, pacotes


@pytest.mark.parametrize("rotulo", ROTULOS)
@pytest.mark.parametrize("botao", ["cross", "l1", "ps"])
def test_escolher_o_teclado_sem_ele_instalado_guarda_e_responde(
        linha_e_pacotes, botao: str, rotulo: str) -> None:
    fn, pacotes = linha_e_pacotes
    _semear("regua")
    ctx = _ctx(pacotes, keyboard_emulation=SEM_TECLADO)
    with pytest.raises(RuntimeError) as caiu:
        fn(ctx, {"linha": botao, "valor": rotulo}, _PonteComMaquina())
    assert str(caiu.value).startswith("guardei, e não há teclado na tela instalado"), caiu.value


@pytest.mark.parametrize("bloco", [
    {"enabled": True, "osk_disponivel": True},
    {"enabled": True},
    {"enabled": True, "osk_disponivel": None},
], ids=["instalado", "daemon-nao-disse", "daemon-sem-resposta"])
def test_instalado_ou_sem_resposta_a_escolha_nao_responde(linha_e_pacotes, bloco: dict) -> None:
    fn, pacotes = linha_e_pacotes
    _semear("regua")
    ctx = _ctx(pacotes, keyboard_emulation=bloco)
    fn(ctx, {"linha": "cross", "valor": ROTULOS[0]}, PonteDeMentira())


def test_outra_acao_sem_o_teclado_na_maquina_nao_responde(linha_e_pacotes) -> None:
    fn, pacotes = linha_e_pacotes
    _semear("regua")
    ctx = _ctx(pacotes, keyboard_emulation=SEM_TECLADO)
    fn(ctx, {"linha": "cross", "valor": acoes.padrao()["cross"]}, PonteDeMentira())


@pytest.mark.parametrize("classe,andar", [
    (UinputMouseDevice, lambda no: no.emit_touchpad_move(40, -40)),
    (UinputMouseDevice, lambda no: no.emit_gyro_move(5.0, -5.0)),
    (UinputMouseDevice, lambda no: no._emit_move([(255, 0)], 0.1)),
    (CursorDoToque, lambda no: no.mover(40.0, -40.0)),
], ids=["touchpad", "giro", "analogico", "toque"])
def test_o_cursor_anda_numa_escrita_so(monkeypatch, classe: Any, andar: Any) -> None:
    escritas: list[tuple[int, bytes]] = []
    monkeypatch.setattr(uinput_mouse.os, "write", lambda fd, b: escritas.append((fd, b)))
    no = classe()
    no._device = SimpleNamespace(_Device__uinput_fd=77)
    no._uinput_mod = SimpleNamespace(REL_X=(2, 0), REL_Y=(2, 1))
    andar(no)
    [(fd, cru)] = escritas
    eventos = [e[2:] for e in uinput_mouse._EVENTO.iter_unpack(cru)]
    assert (fd, [e[:2] for e in eventos]) == (77, [(2, 0), (2, 1), (0, 0)])
    assert eventos[0][2] > 0 > eventos[1][2] and eventos[2][2] == 0


class _CursorAParte:
    def __init__(self, dono: str | None = "aa") -> None:
        self.lido, self.no = os.pipe()
        self.fonte, self.fisico = os.pipe()
        os.set_blocking(self.lido, False)
        self.dono, self.mouse = dono, UinputMouseDevice(poll_hz=100)
        self.mouse._device = SimpleNamespace(_Device__uinput_fd=self.no, emit=lambda *_a, **_k: None)
        self.mouse._uinput_mod = SimpleNamespace(REL_X=(2, 0), REL_Y=(2, 1), REL_WHEEL=(2, 8), REL_HWHEEL=(2, 6))
        self.mouse.abrir_a_fonte = lambda _dono: os.dup(self.fonte)

    def mandar(self, lx: int) -> None:
        os.write(self.fisico, bytes((1, lx, 128, 128, 128, 0, 0, 0, 8)) + bytes(55))

    def dizer(self, lx: int, *outros: str) -> None:
        donos = [self.dono, *outros]
        self.mouse.dispatch(lx=lx, ly=128, rx=128, ry=128, l2=0, r2=0, buttons=frozenset(),
                            maos=[(lx, 128, 128, 128)] * len(donos), donos=donos, now=time.monotonic())

    def ligar(self, lx: int, *outros: str) -> None:
        fim = time.monotonic() + 5
        while self.mouse._donos_da_entrega != (self.dono, *outros) and time.monotonic() < fim:
            self.dizer(lx, *outros)
            time.sleep(0.005)
        assert self.mouse._entrega is not None

    def andou(self, por: float) -> int:
        with contextlib.suppress(BlockingIOError):
            while os.read(self.lido, 65536):
                pass
        time.sleep(por)
        with contextlib.suppress(BlockingIOError):
            return sum(e[4] for e in uinput_mouse._EVENTO.iter_unpack(os.read(self.lido, 65536)) if e[2:4] == (2, 0))
        return 0

    def ate(self, serve: Any) -> bool:
        return any(serve(self.andou(0.03)) for _ in range(100))


@pytest.fixture
def cursor_a_parte(monkeypatch):
    monkeypatch.setattr(ep, "PROCESSO", ep._Processo())
    cursor = _CursorAParte()
    yield cursor
    cursor.mouse.recolher_a_entrega()
    ep.PROCESSO.parar()
    for fd in (cursor.lido, cursor.no, cursor.fonte, cursor.fisico):
        os.close(fd)


def test_o_cursor_anda_e_para_pelo_controle_sem_esperar_o_servico(cursor_a_parte) -> None:
    c = cursor_a_parte
    c.mandar(250)
    c.ligar(250)
    assert c.ate(lambda n: n > 0)
    c.mandar(6)
    c.mouse._entrega.bater()
    assert c.ate(lambda n: n < 0)
    c.mandar(128)
    c.mouse._entrega.bater()
    assert c.ate(lambda n: n == 0)


def test_o_cursor_para_quando_o_servico_se_cala(cursor_a_parte) -> None:
    c = cursor_a_parte
    c.mandar(250)
    c.ligar(250)
    assert c.ate(lambda n: n > 0)
    fim = time.monotonic() + 0.9
    while time.monotonic() < fim:
        c.mandar(250)
        time.sleep(0.05)
    assert c.andou(0.15) == 0
    c.mandar(250)
    c.dizer(250)
    assert c.ate(lambda n: n > 0)


def test_sem_o_controle_aberto_o_cursor_segue_pelo_servico(cursor_a_parte, monkeypatch) -> None:
    c, andou = cursor_a_parte, []
    c.dono = None
    monkeypatch.setattr(c.mouse, "_emit_move", lambda *a: andou.append(a))
    c.dizer(250)
    assert andou and c.mouse._entrega is None


def test_recolher_o_cursor_devolve_a_fonte_e_o_movimento_ao_servico(cursor_a_parte) -> None:
    c, abertas = cursor_a_parte, []
    c.mouse.abrir_a_fonte = lambda _d: abertas.append(os.dup(c.fonte)) or abertas[-1]
    c.ligar(250)
    os.fstat(abertas[0])
    sub_mouse.soltar_o_mouse(SimpleNamespace(_mouse_device=c.mouse))
    with pytest.raises(OSError):
        os.fstat(abertas[0])
    assert c.mouse._entrega is None


def test_o_processo_a_parte_fica_pronto_antes_do_primeiro_movimento(cursor_a_parte) -> None:
    c, pedidos = cursor_a_parte, []
    abrir = c.mouse.abrir_a_fonte
    c.mouse.abrir_a_fonte = lambda dono: pedidos.append(dono)
    fim = time.monotonic() + 5
    while not pedidos and time.monotonic() < fim:
        c.dizer(128)
        time.sleep(0.005)
    for _ in range(40):
        c.dizer(128)
        c.mouse._entrega_outra_vez = 0.0
        time.sleep(0.005)
    assert pedidos == ["aa"] and c.mouse._entrega is None
    c.mouse.abrir_a_fonte = abrir
    c.mouse.recolher_a_entrega()
    c.ligar(128)
    assert c.andou(0.1) == 0


def test_o_cursor_que_acorda_nao_anda_pela_fila_velha_e_nem_espera_um_quadro(cursor_a_parte) -> None:
    c = cursor_a_parte
    cursor = epf.Cursor(c.no, [epf.Fonte(os.dup(c.fonte))], epf.Lugar(mmap.mmap(-1, epf.QUADRO), 1))
    cursor.seguir(epf.PASSO.pack(1, 1 / 60, 900.0, 0.1, 1.0, 1.0) + epf.MAO.pack(1, 1, *(128,) * 4))
    cursor.drenado_em -= 1.0
    c.mandar(6)
    cursor.passo()
    assert cursor.lugar.contagem[1] == 0 and cursor.proximo - time.monotonic() < 0.006
    c.mandar(250)
    cursor.passo()
    assert next(uinput_mouse._EVENTO.iter_unpack(os.read(c.lido, 4096)))[4] > 0
    os.close(cursor.fontes[0].fd)


def test_quem_abre_devagar_nao_segura_o_cursor_nem_na_chegada_de_outro_controle(cursor_a_parte, monkeypatch) -> None:
    c, porta, andou, abertas = cursor_a_parte, threading.Event(), [], []

    def abrir(_dono: str) -> int:
        assert porta.wait(5)
        abertas.append(os.dup(c.fonte))
        return abertas[-1]

    c.mouse.abrir_a_fonte = abrir
    with monkeypatch.context() as m:
        m.setattr(c.mouse, "_emit_move", lambda *a: andou.append(a))
        c.dizer(250)
        assert andou and c.mouse._entrega is None
    porta.set()
    c.ligar(250)
    porta.clear()
    c.mouse._entrega_outra_vez = 0.0
    antes = c.mouse._entrega
    c.dizer(250, "bb")
    c.mandar(250)
    assert c.mouse._entrega is antes and c.ate(lambda n: n > 0)
    porta.set()
    c.ligar(250, "bb")
    assert c.mouse._entrega is not antes
    porta.clear()
    c.mouse._entrega_outra_vez = 0.0
    c.dizer(250)
    c.mouse.recolher_a_entrega()
    porta.set()
    fim = time.monotonic() + 5
    while len(abertas) < 4 and time.monotonic() < fim:
        time.sleep(0.005)
    time.sleep(0.05)
    for fd in abertas:
        with pytest.raises(OSError):
            os.fstat(fd)
    assert len(abertas) == 4


def test_o_mouse_ligado_abre_a_fonte_de_cada_controle(monkeypatch) -> None:
    from hefesto_dualsense4unix.integrations import hidraw_broker_client as broker

    monkeypatch.setattr(UinputMouseDevice, "start", lambda _s: True)
    monkeypatch.setattr(session, "save_mouse_emulation", lambda *_a, **_k: None)
    monkeypatch.setattr(broker, "make_broker_opener", lambda _d: {"/dev/hidraw7": 7}.__getitem__)
    daemon = SimpleNamespace(
        _mouse_device=None, config=DaemonConfig(),
        controller=SimpleNamespace(hidraw_path={"aa": "/dev/hidraw7", "bb": None}.get))
    assert sub_mouse.start_mouse_emulation(daemon)
    abrir = daemon._mouse_device.abrir_a_fonte
    assert (abrir("aa"), abrir("bb")) == (7, None)
