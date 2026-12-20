from __future__ import annotations

import contextlib
import os
import socket
import struct
import threading
import time
from pathlib import Path
import pytest
from hefesto_dualsense4unix.integrations.window_backends import cosmic_toplevel
from hefesto_dualsense4unix.integrations.window_backends.base import WindowInfo
from hefesto_dualsense4unix.integrations.window_backends.cosmic_toplevel import MOTIVO_NENHUMA_ATIVA
from hefesto_dualsense4unix.integrations.window_backends.cosmic_toplevel import MOTIVO_SEM_PROTOCOLO
from hefesto_dualsense4unix.integrations.window_backends.cosmic_toplevel import MOTIVO_SEM_SOQUETE
from hefesto_dualsense4unix.integrations.window_backends.cosmic_toplevel import CosmicToplevelBackend
import asyncio
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any
from hefesto_dualsense4unix.core import o_dono_do_evento as ode
from hefesto_dualsense4unix.daemon import caderno_do_tique
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import autoswitch as sub
from hefesto_dualsense4unix.integrations.window_backends import cosmic_toplevel as ct
from hefesto_dualsense4unix.integrations.window_backends.xlib import XlibBackend
from hefesto_dualsense4unix.profiles import autoswitch as auto
from hefesto_dualsense4unix.profiles import jogo_desinstalado as jd
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.autoswitch import AutoSwitcher
from hefesto_dualsense4unix.profiles.loader import save_profile
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.profiles.schema import MatchAny
from hefesto_dualsense4unix.profiles.schema import MatchCriteria
from hefesto_dualsense4unix.profiles.schema import Profile
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils import session
from hefesto_dualsense4unix.utils.escrita_inteira import esperar_a_fila
from hefesto_dualsense4unix.integrations.api_de_entrada import Familia
from hefesto_dualsense4unix.integrations.api_de_entrada import Veredito
from hefesto_dualsense4unix.integrations.api_de_entrada import escolher_executavel
from hefesto_dualsense4unix.integrations.api_de_entrada import examinar
from hefesto_dualsense4unix.integrations.api_de_entrada import examinar_pasta
from hefesto_dualsense4unix.integrations.api_de_entrada import ler_imports
from hefesto_dualsense4unix.integrations.api_de_entrada import parece_infraestrutura
from unittest.mock import MagicMock
from hefesto_dualsense4unix.profiles import autoswitch as autoswitch_mod
from hefesto_dualsense4unix.integrations import window_detect
import fcntl
import hashlib
import subprocess
from hefesto_dualsense4unix.app.actions import troca_no_fim_do_jogo as troca
from hefesto_dualsense4unix.broker.hidraw_broker import BrokerState
from hefesto_dualsense4unix.daemon import lifecycle
from hefesto_dualsense4unix.integrations import quem_o_jogo_le
from hefesto_dualsense4unix.integrations import uhid_gamepad
import sys
from hefesto_dualsense4unix.daemon import launch_env as le
from hefesto_dualsense4unix.daemon.subsystems.game_signal import GameSignal
from hefesto_dualsense4unix.daemon.subsystems.game_signal import classify
from hefesto_dualsense4unix.integrations import ponte_tentativa as pt
from hefesto_dualsense4unix.integrations import steam_launch_options as slo
from hefesto_dualsense4unix.integrations.window_detect import ExeDoWine
import types
from hefesto_dualsense4unix.integrations.window_backends import xlib
from hefesto_dualsense4unix.integrations.window_backends.null import NullBackend
from hefesto_dualsense4unix.integrations.window_detect import detect_window_backend
from hefesto_dualsense4unix.integrations.window_detect import get_active_window_info
from unittest.mock import patch
from hefesto_dualsense4unix.integrations.window_backends import wlr_toplevel
from hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel import WlrctlBackend


_FONTE = Path(cosmic_toplevel.__file__)


_WL_DISPLAY = 1


_GET_REGISTRY = 1


_SYNC = 0


_BIND = 0


_EV_GLOBAL = 0


_EV_CALLBACK_DONE = 0


_EV_INFO_TOPLEVEL = 0


_EV_TOP_TITLE = 2


_EV_TOP_APP_ID = 3


_EV_TOP_STATE = 8


_EV_TOP_CLOSED = 0


_ATIVADO = 2


_PRIMEIRO_ID_DO_SERVIDOR = 0xFF000000


def _enche(b: bytes) -> bytes:
    return b + b"\x00" * ((-len(b)) % 4)


def _msg(objeto: int, opcode: int, corpo: bytes) -> bytes:
    return struct.pack("<II", objeto, ((8 + len(corpo)) << 16) | opcode) + corpo


def _texto(s: str) -> bytes:
    bruto = s.encode() + b"\x00"
    return struct.pack("<I", len(bruto)) + _enche(bruto)


def _vetor_de_estados(*estados: int) -> bytes:
    dados = struct.pack(f"<{len(estados)}I", *estados) if estados else b""
    return struct.pack("<I", len(dados)) + _enche(dados)


class CompositorDeMentira:
    def __init__(self, tmp: Path, *, publica_o_protocolo: bool = True) -> None:
        self.caminho = str(tmp / "compositor-de-mentira")
        self._publica = publica_o_protocolo
        self._servidor = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._servidor.bind(self.caminho)
        self._servidor.listen(1)
        self._cliente: socket.socket | None = None
        self._info = 0
        self._registro = 0
        self._proximo_do_servidor = _PRIMEIRO_ID_DO_SERVIDOR
        self._janelas: dict[str, int] = {}
        self._titulos: dict[int, str] = {}
        self._apelidos: dict[int, str] = {}
        self._estados: dict[int, tuple[int, ...]] = {}
        self._trava = threading.Lock()
        self._parar = threading.Event()
        self.destruicoes_recebidas: list[int] = []
        self._fio = threading.Thread(target=self._servir, daemon=True)
        self._fio.start()


    def abrir_janela(self, app_id: str, titulo: str, *, ativa: bool = False) -> int:
        with self._trava:
            identidade = self._proximo_do_servidor
            self._proximo_do_servidor += 1
            self._janelas[app_id] = identidade
            self._titulos[identidade] = titulo
            self._apelidos[identidade] = app_id
            self._estados[identidade] = (_ATIVADO,) if ativa else ()
            if self._info:
                self._despejar(identidade)
            return identidade

    def focar(self, app_id: str) -> None:
        with self._trava:
            for nome, identidade in self._janelas.items():
                self._estados[identidade] = (_ATIVADO,) if nome == app_id else ()
                if self._info:
                    self._enviar(
                        _msg(
                            identidade,
                            _EV_TOP_STATE,
                            _vetor_de_estados(*self._estados[identidade]),
                        )
                    )

    def fechar_janela(self, app_id: str) -> None:
        with self._trava:
            identidade = self._janelas.pop(app_id)
            self._enviar(_msg(identidade, _EV_TOP_CLOSED, b""))

    def _despejar(self, identidade: int) -> None:
        self._enviar(_msg(self._info, _EV_INFO_TOPLEVEL, struct.pack("<I", identidade)))
        self._enviar(_msg(identidade, _EV_TOP_TITLE, _texto(self._titulos[identidade])))
        self._enviar(_msg(identidade, _EV_TOP_APP_ID, _texto(self._apelidos[identidade])))
        self._enviar(
            _msg(identidade, _EV_TOP_STATE, _vetor_de_estados(*self._estados[identidade]))
        )

    def parar(self) -> None:
        self._parar.set()
        with contextlib.suppress(OSError):
            self._servidor.close()
        if self._cliente is not None:
            with contextlib.suppress(OSError):
                self._cliente.close()
        with contextlib.suppress(OSError):
            os.unlink(self.caminho)


    def _enviar(self, dados: bytes) -> None:
        if self._cliente is None:
            return
        with contextlib.suppress(OSError):
            self._cliente.sendall(dados)

    def _servir(self) -> None:
        try:
            cliente, _ = self._servidor.accept()
        except OSError:
            return
        self._cliente = cliente
        cliente.settimeout(0.2)
        sobra = b""
        while not self._parar.is_set():
            try:
                dado = cliente.recv(65536)
            except TimeoutError:
                continue
            except OSError:
                return
            if not dado:
                return
            sobra += dado
            while len(sobra) >= 8:
                objeto, palavra = struct.unpack_from("<II", sobra, 0)
                tamanho, opcode = palavra >> 16, palavra & 0xFFFF
                if tamanho < 8 or len(sobra) < tamanho:
                    break
                corpo, sobra = sobra[8:tamanho], sobra[tamanho:]
                with self._trava:
                    self._atender(objeto, opcode, corpo)

    def _atender(self, objeto: int, opcode: int, corpo: bytes) -> None:
        if objeto == _WL_DISPLAY and opcode == _GET_REGISTRY:
            (self._registro,) = struct.unpack_from("<I", corpo, 0)
            self._anunciar_globais()
            return
        if objeto == _WL_DISPLAY and opcode == _SYNC:
            (eco,) = struct.unpack_from("<I", corpo, 0)
            self._enviar(_msg(eco, _EV_CALLBACK_DONE, struct.pack("<I", 1)))
            return
        if objeto == self._registro and opcode == _BIND:
            (n,) = struct.unpack_from("<I", corpo, 4)
            pos = 8 + ((n + 3) & ~3)
            _versao, novo = struct.unpack_from("<II", corpo, pos)
            self._info = novo
            for identidade in self._janelas.values():
                self._despejar(identidade)
            return
        if objeto in self._apelidos:
            self.destruicoes_recebidas.append(objeto)

    def _anunciar_globais(self) -> None:
        publicados = [("wl_compositor", 5)]
        if self._publica:
            publicados.append(("zcosmic_toplevel_info_v1", 3))
        for nome, (interface, versao) in enumerate(publicados, start=1):
            corpo = struct.pack("<I", nome) + _texto(interface) + struct.pack("<I", versao)
            self._enviar(_msg(self._registro, _EV_GLOBAL, corpo))


@pytest.fixture
def compositor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    c = CompositorDeMentira(tmp_path)
    monkeypatch.setenv("WAYLAND_DISPLAY", c.caminho)
    yield c
    c.parar()


class TestOCompositorResponde:
    def test_le_a_janela_ativa(self, compositor: CompositorDeMentira) -> None:
        compositor.abrir_janela("com.system76.CosmicTerm", "Terminal")
        compositor.abrir_janela("spotify", "Spotify Premium", ativa=True)
        backend = CosmicToplevelBackend()
        try:
            info = backend.get_active_window_info()
        finally:
            backend.fechar()
        assert isinstance(info, WindowInfo)
        assert info.wm_class == "spotify"
        assert info.app_id == "spotify"
        assert info.title == "Spotify Premium"
        assert backend.last_failure_reason is None

    def test_o_pid_nao_vem_e_isso_e_dito(self, compositor: CompositorDeMentira) -> None:
        compositor.abrir_janela("spotify", "Spotify", ativa=True)
        backend = CosmicToplevelBackend()
        try:
            info = backend.get_active_window_info()
        finally:
            backend.fechar()
        assert info is not None
        assert info.pid == 0
        assert info.exe_basename == ""

    def test_nenhuma_ativa_diz_o_motivo(self, compositor: CompositorDeMentira) -> None:
        compositor.abrir_janela("spotify", "Spotify")
        backend = CosmicToplevelBackend()
        try:
            assert backend.get_active_window_info() is None
            assert backend.last_failure_reason == MOTIVO_NENHUMA_ATIVA
        finally:
            backend.fechar()


class TestALeituraViveNoTempo:
    def test_segue_a_troca_de_foco(self, compositor: CompositorDeMentira) -> None:
        compositor.abrir_janela("google-chrome", "Chrome", ativa=True)
        compositor.abrir_janela("com.system76.CosmicTerm", "Terminal")
        compositor.abrir_janela("spotify", "Spotify")
        backend = CosmicToplevelBackend()
        try:
            vistos = [self._ler(backend)]
            for alvo in ("com.system76.CosmicTerm", "spotify", "google-chrome"):
                compositor.focar(alvo)
                vistos.append(self._ler(backend, esperado=alvo))
        finally:
            backend.fechar()
        assert vistos == [
            "google-chrome",
            "com.system76.CosmicTerm",
            "spotify",
            "google-chrome",
        ]

    def test_janela_fechada_sai_da_lista(self, compositor: CompositorDeMentira) -> None:
        compositor.abrir_janela("spotify", "Spotify", ativa=True)
        identidade = compositor._janelas["spotify"]
        backend = CosmicToplevelBackend()
        try:
            assert self._ler(backend) == "spotify"
            compositor.fechar_janela("spotify")
            prazo = time.monotonic() + 3.0
            while time.monotonic() < prazo:
                if backend.get_active_window_info() is None:
                    break
                time.sleep(0.05)
            assert backend.get_active_window_info() is None
            time.sleep(0.2)
            assert identidade in compositor.destruicoes_recebidas
        finally:
            backend.fechar()

    @staticmethod
    def _ler(backend: CosmicToplevelBackend, esperado: str | None = None) -> str:
        prazo = time.monotonic() + 3.0
        visto = None
        while time.monotonic() < prazo:
            info = backend.get_active_window_info()
            visto = None if info is None else info.wm_class
            if visto is not None and (esperado is None or visto == esperado):
                return visto
            time.sleep(0.05)
        return visto or "<nada>"


class TestQuandoNaoDaParaLer:
    def test_compositor_sem_o_protocolo_desliga_de_vez(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        c = CompositorDeMentira(tmp_path, publica_o_protocolo=False)
        monkeypatch.setenv("WAYLAND_DISPLAY", c.caminho)
        backend = CosmicToplevelBackend()
        try:
            assert backend.get_active_window_info() is None
            assert backend.last_failure_reason == MOTIVO_SEM_PROTOCOLO
            assert backend.available is False
            assert backend.protocol_unsupported is True
            assert backend.get_active_window_info() is None
        finally:
            backend.fechar()
            c.parar()

    def test_sem_wayland_display_nao_tenta(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
        backend = CosmicToplevelBackend()
        assert backend.get_active_window_info() is None
        assert backend.last_failure_reason == MOTIVO_SEM_SOQUETE
        assert backend.available is True

    def test_soquete_que_nao_existe_nao_desliga_o_backend(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("WAYLAND_DISPLAY", str(tmp_path / "nao-existe"))
        backend = CosmicToplevelBackend()
        assert backend.get_active_window_info() is None
        assert backend.available is True
        assert backend.protocol_unsupported is False


class _XlibDeMentira:
    backend_name = "xlib"

    def __init__(self, info: WindowInfo | None, motivo: str | None) -> None:
        self._info = info
        self.last_failure_reason = motivo
        self.chamadas = 0

    def get_active_window_info(self) -> WindowInfo | None:
        self.chamadas += 1
        return self._info

    def conexao_provada(self) -> bool | None:
        return self._info is not None


class _WaylandDeMentira:
    backend_name = "cosmic"

    def __init__(self, info: WindowInfo | None, motivo: str | None = None) -> None:
        self._info = info
        self.last_failure_reason = motivo
        self.chamadas = 0

    def get_active_window_info(self) -> WindowInfo | None:
        self.chamadas += 1
        return self._info


class TestOCompostoDoXWayland:
    def test_com_o_x_enxergando_o_wayland_nem_e_perguntado(self) -> None:
        from hefesto_dualsense4unix.integrations import window_detect

        xlib = _XlibDeMentira(
            WindowInfo(wm_class="steam_app_9967153", pid=42, exe_basename="FICTICIO03.exe"),
            None,
        )
        wayland = _WaylandDeMentira(WindowInfo(wm_class="nao-devia-ser-perguntado"))
        composto = window_detect._XlibComCosmicBackend(xlib, wayland)  # type: ignore[arg-type]

        info = composto.get_active_window_info()
        assert info is not None
        assert info.wm_class == "steam_app_9967153"
        assert info.exe_basename == "FICTICIO03.exe"
        assert wayland.chamadas == 0
        assert composto.backend_name == "xlib"

    def test_com_o_x_cego_a_leitura_vem_do_compositor(self) -> None:
        from hefesto_dualsense4unix.integrations import window_detect

        xlib = _XlibDeMentira(None, "sem_foco_x")
        wayland = _WaylandDeMentira(
            WindowInfo(wm_class="google-chrome", app_id="google-chrome", title="DOLLSSIÊ")
        )
        composto = window_detect._XlibComCosmicBackend(xlib, wayland)  # type: ignore[arg-type]

        info = composto.get_active_window_info()
        assert info is not None
        assert info.wm_class == "google-chrome"
        assert composto.backend_name == "cosmic"
        assert composto.last_failure_reason is None

    def test_os_dois_calados_preservam_o_motivo_do_x(self) -> None:
        from hefesto_dualsense4unix.integrations import window_detect

        xlib = _XlibDeMentira(None, "sem_conexao_x")
        wayland = _WaylandDeMentira(None, "cosmic_sem_protocolo")
        composto = window_detect._XlibComCosmicBackend(xlib, wayland)  # type: ignore[arg-type]

        assert composto.get_active_window_info() is None
        assert composto.last_failure_reason == "sem_conexao_x"

    def test_o_backend_cosmic_esta_declarado_como_cego_ao_processo(self) -> None:
        from hefesto_dualsense4unix.integrations.window_detect import (
            BACKENDS_CEGOS_AO_PROCESSO,
            backend_ve_nome_do_processo,
        )

        assert CosmicToplevelBackend.backend_name in BACKENDS_CEGOS_AO_PROCESSO
        assert backend_ve_nome_do_processo("cosmic") is False


class TestADesculpaDoDoctorCaiu:
    def test_o_doctor_nao_diz_mais_que_e_limitacao_do_compositor(self) -> None:
        doctor = _FONTE.parents[4] / "scripts" / "doctor.sh"
        texto = doctor.read_text(encoding="utf-8")
        assert "Limitação do compositor (COSMIC exigiria" not in texto


    def test_a_linha_que_o_doctor_le_tem_o_formato_que_ele_espera(
        self, compositor: CompositorDeMentira
    ) -> None:
        compositor.abrir_janela("spotify", "Spotify", ativa=True)
        linha = cosmic_toplevel._linha_para_o_doctor()
        campos = linha.split("|")
        assert campos[0] == "protocolo=sim"
        assert campos[1].startswith("janelas=")
        assert campos[2] == "wm_class=spotify"

    def test_a_linha_diz_nao_quando_o_compositor_nao_publica(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        c = CompositorDeMentira(tmp_path, publica_o_protocolo=False)
        monkeypatch.setenv("WAYLAND_DISPLAY", c.caminho)
        try:
            assert cosmic_toplevel._linha_para_o_doctor().startswith("protocolo=nao")
        finally:
            c.parar()


TETO_S = 0.3


"""O aviso acorda em ms; o teto folga para a máquina carregada, longe dos 2 s da sondagem e dos
30 s da rede."""


TETO_DO_AVISO_S = 1.5


"""O aviso do disco faz a volta inteira (o fio da troca lê a pasta, a escolha e a biblioteca):
com 8 laços no mesmo núcleo a volta leva 0,75 s de parede (06/12/2026). Sem o aviso nada lê
antes dos 30 s da rede, e o relógio mais perto é o dos 2 s da sondagem: o teto fica abaixo dele."""


class _Despertar:
    def __init__(self) -> None:
        self.nosso, self.dele = socket.socketpair()
        self.nosso.setblocking(False)
        self.sem_evento = False

    def fds(self) -> list[int] | None:
        return None if self.sem_evento else [self.nosso.fileno()]

    def drenar(self) -> bool:
        lido = b""
        try:
            while True:
                lido += self.nosso.recv(64)
        except BlockingIOError:
            pass
        return bool(lido)

    def avisar(self) -> None:
        self.dele.send(b"x")


@pytest.fixture
def perfis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    alvo = tmp_path / "perfis"
    alvo.mkdir()
    monkeypatch.setattr(loader, "profiles_dir", lambda ensure=False: alvo)
    monkeypatch.setenv(loader.SEED_SKIP_ENV_VAR, "1")
    save_profile(Profile(name="doom", match=MatchCriteria(window_class=["Doom"]), priority=10))
    save_profile(Profile(name="pessoal", match=MatchAny(), priority=0))
    assert esperar_a_fila(10.0)
    return alvo


@pytest.fixture
def dono(tmp_path: Path) -> Iterator[ode.DonoDoEvento]:
    (tmp_path / "e").mkdir()
    (tmp_path / "n").mkdir()
    assert ode.armar(entradas=str(tmp_path / "e"), nos=str(tmp_path / "n"))
    try:
        armado = ode.dono_armado()
        assert armado is not None
        yield armado
    finally:
        ode.desarmar()


def _troca(janela: dict[str, str], despertar: _Despertar | None, **kw: Any) -> AutoSwitcher:
    fc = FakeController()
    fc.connect()
    leituras: list[float] = []

    def ler() -> dict[str, str]:
        leituras.append(time.monotonic())
        return dict(janela)

    sw = AutoSwitcher(manager=ProfileManager(controller=fc), window_reader=ler,
                      despertar=despertar, **kw)
    sw.leituras = leituras  # type: ignore[attr-defined]
    return sw


async def _ate(condicao: Any, teto_s: float) -> float:
    t0 = time.monotonic()
    while not condicao():
        if time.monotonic() - t0 > teto_s:
            break
        await asyncio.sleep(0.005)
    return time.monotonic() - t0


async def _parar(sw: AutoSwitcher) -> None:
    sw.stop()
    await asyncio.wait_for(sw._task, 2.0)  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_sem_evento_a_janela_se_le_uma_vez_e_o_aviso_le_na_hora(
    perfis: Path, dono: ode.DonoDoEvento,
) -> None:
    despertar = _Despertar()
    sw = _troca({"wm_class": "firefox"}, despertar, poll_interval_sec=0.1, debounce_sec=0.0)
    sw.start()
    await asyncio.sleep(1.5)
    leituras = sw.leituras  # type: ignore[attr-defined]
    assert len(leituras) == 1
    despertar.avisar()
    t0 = time.monotonic()
    gasto = await _ate(lambda: len(leituras) == 2, 1.0)
    assert len(leituras) == 2 and gasto < TETO_S
    assert leituras[1] >= t0
    await _parar(sw)


@pytest.mark.asyncio
@pytest.mark.parametrize("despertar", ["sem-descritor", "nulo-da-subida"])
async def test_o_backend_sem_aviso_segue_sondando(perfis: Path, despertar: str) -> None:
    from hefesto_dualsense4unix.integrations.window_backends.null import NullBackend
    from hefesto_dualsense4unix.integrations.window_detect import WindowReaderDiag

    assert auto.DEFAULT_POLL_INTERVAL_SEC == 2.0
    if despertar == "nulo-da-subida":
        aviso: Any = WindowReaderDiag(NullBackend())
    else:
        aviso = _Despertar()
        aviso.sem_evento = True
        aviso.drenar = lambda: True
    sw = _troca({"wm_class": "firefox"}, aviso, poll_interval_sec=0.1)
    sw.start()
    await asyncio.sleep(0.65)
    await _parar(sw)
    leituras = len(sw.leituras)  # type: ignore[attr-defined]
    assert 5 <= leituras <= 9


@pytest.mark.asyncio
async def test_a_janela_do_jogo_troca_o_perfil_no_aviso_mais_o_debounce(perfis: Path) -> None:
    janela = {"wm_class": "firefox"}
    despertar = _Despertar()
    sw = _troca(janela, despertar, debounce_sec=0.3)
    sw.start()
    await asyncio.sleep(0.2)
    janela["wm_class"] = "Doom"
    despertar.avisar()
    gasto = await _ate(lambda: sw._current_profile == "doom", 2.0)
    await _parar(sw)
    assert sw._current_profile == "doom" and gasto < 0.3 + TETO_S


def test_o_debounce_de_saida_vira_o_prazo_da_espera(perfis: Path) -> None:
    save_profile(Profile(name="desenho", match=MatchCriteria(window_class=["Inkscape"]),
                         priority=10))
    session.save_last_profile("pessoal")
    sw = _troca({}, None, debounce_sec=0.5, debounce_saida_sec=12.0)
    sw._tick({"wm_class": "Inkscape"}, 0.0)
    assert sw._proximo_prazo() == 0.5
    sw._tick({"wm_class": "Inkscape"}, 0.6)
    assert sw._current_profile == "desenho" and sw._proximo_prazo() is None
    sw._tick({"wm_class": "firefox"}, 10.0)
    assert sw._proximo_prazo() == 22.0
    sw._tick({"wm_class": "firefox"}, 22.1)
    assert sw._current_profile == "pessoal"


@pytest.mark.asyncio
async def test_o_perfil_gravado_e_a_escolha_acordam_sem_evento_de_janela(
    perfis: Path, dono: ode.DonoDoEvento,
) -> None:
    loop = asyncio.get_running_loop()
    loop.add_reader(dono.descritor, dono.drenar)
    try:
        sw = _troca({"wm_class": "Quake"}, _Despertar(), debounce_sec=0.0)
        sw.start()
        await asyncio.sleep(0.2)
        leituras = sw.leituras  # type: ignore[attr-defined]
        assert len(leituras) == 1
        save_profile(Profile(name="quake", match=MatchCriteria(window_class=["Quake"]),
                             priority=10))
        gasto = await _ate(lambda: sw._current_profile == "quake", 2 * TETO_DO_AVISO_S)
        assert sw._current_profile == "quake" and gasto < TETO_DO_AVISO_S
        antes = len(leituras)
        session.save_last_profile("pessoal")
        gasto = await _ate(lambda: len(leituras) > antes, 2 * TETO_DO_AVISO_S)
        assert len(leituras) > antes and gasto < TETO_DO_AVISO_S
        antes = len(leituras)
        jd._mexeu()
        gasto = await _ate(lambda: len(leituras) > antes, 2 * TETO_DO_AVISO_S)
        assert len(leituras) > antes and gasto < TETO_DO_AVISO_S
        await _parar(sw)
    finally:
        loop.remove_reader(dono.descritor)


@pytest.mark.asyncio
async def test_a_biblioteca_que_mudou_acorda_so_pelo_ouvinte(perfis: Path) -> None:
    sw = _troca({"wm_class": "Quake"}, _Despertar(), debounce_sec=0.0,
                poll_interval_sec=60.0, rede_sec=60.0)
    sw.start()
    leituras = sw.leituras  # type: ignore[attr-defined]
    await _ate(lambda: len(leituras) >= 1, 5.0)
    await asyncio.sleep(0.5)
    antes = len(leituras)
    assert antes >= 1
    assert loader.prazo_da_semeadura() is None
    jd._mexeu()
    await _ate(lambda: len(leituras) > antes, 3.0)
    await _parar(sw)
    assert len(leituras) > antes


def test_a_memoria_do_servico_acorda_pelo_caderno() -> None:
    store = StateStore()
    acordou: list[int] = []
    jogo = {"appid": None}
    daemon = SimpleNamespace(store=store, controller=None, display_authority="daemon")
    sw = SimpleNamespace(acordar=lambda: acordou.append(1),
                         jogo_em_cena_reader=lambda: jogo["appid"])
    sub._avisar_a_troca_automatica(daemon, sw)
    mudancas = [
        lambda: store.set_active_profile("doom"),
        lambda: store.set_freestyle_ligado(True),
        lambda: store.set_native_mode_active(True, "manual"),
        lambda: store.mark_manual_profile_lock(time.monotonic() + 60),
        lambda: jogo.__setitem__("appid", 440),
        lambda: setattr(daemon, "display_authority", "game"),
    ]
    for i, mudar in enumerate(mudancas, start=1):
        mudar()
        caderno_do_tique.acordar_quem_espera(daemon)
        assert len(acordou) == i
    caderno_do_tique.acordar_quem_espera(daemon)
    assert len(acordou) == len(mudancas)


class _DisplayDeMentira:
    def __init__(self, eventos: list[Any]) -> None:
        self.eventos = list(eventos)

    def pending_events(self) -> int:
        return len(self.eventos)

    def next_event(self) -> Any:
        return self.eventos.pop(0)

    def intern_atom(self, nome: str) -> int:
        return {"_NET_ACTIVE_WINDOW": 300, "_NET_WM_NAME": 301}[nome]


def test_o_drenar_do_x_esvazia_o_buffer_e_ve_so_a_janela_e_o_titulo() -> None:
    from Xlib import X

    x = XlibBackend()
    x._connected = True
    outro = SimpleNamespace(type=X.PropertyNotify, atom=999)
    ativa = SimpleNamespace(type=X.PropertyNotify, atom=300)
    x._display = _DisplayDeMentira([outro, outro, ativa, outro])
    assert x.drenar() is True
    assert x._display.eventos == []
    x._display.eventos = [outro, SimpleNamespace(type=X.ConfigureNotify, atom=300)]
    assert x.drenar() is False


def _mensagem_do_titulo(objeto: int, titulo: str) -> bytes:
    corpo = ct._texto_no_fio(titulo)
    return ct._mensagem(objeto, ct._TOP_EV_TITLE, corpo)


def test_o_drenar_do_cosmic_ve_o_titulo_da_janela_ativa() -> None:
    nosso, dele = socket.socketpair()
    nosso.setblocking(False)
    cosmic = ct.CosmicToplevelBackend()
    cosmic._soquete = nosso
    janela = ct._Janela()
    janela.app_id, janela.ativada = "jogo", True
    cosmic._janelas = {7: janela}
    try:
        assert cosmic.fds() == [nosso.fileno()]
        dele.send(_mensagem_do_titulo(7, "Fase 2"))
        assert cosmic.drenar() is True
        dele.send(_mensagem_do_titulo(7, "Fase 2"))
        assert cosmic.drenar() is False
    finally:
        cosmic.fechar()
        dele.close()


@pytest.mark.asyncio
async def test_o_dono_que_arma_depois_da_subida_liga_as_pastas(
    perfis: Path, tmp_path: Path,
) -> None:
    sw = _troca({"wm_class": "Quake"}, _Despertar(), poll_interval_sec=0.1, debounce_sec=0.0)
    sw.start()
    await asyncio.sleep(0.35)
    leituras = sw.leituras  # type: ignore[attr-defined]
    assert len(leituras) >= 3
    (tmp_path / "e").mkdir()
    (tmp_path / "n").mkdir()
    assert ode.armar(entradas=str(tmp_path / "e"), nos=str(tmp_path / "n"))
    dono = ode.dono_armado()
    assert dono is not None
    loop = asyncio.get_running_loop()
    loop.add_reader(dono.descritor, dono.drenar)
    try:
        await asyncio.sleep(0.3)
        antes = len(leituras)
        await asyncio.sleep(0.5)
        assert len(leituras) == antes
        save_profile(Profile(name="quake", match=MatchCriteria(window_class=["Quake"]),
                             priority=10))
        gasto = await _ate(lambda: sw._current_profile == "quake", 1.0)
        assert sw._current_profile == "quake" and gasto < TETO_S
        await _parar(sw)
    finally:
        loop.remove_reader(dono.descritor)
        ode.desarmar()


def test_a_subida_liga_o_aviso_do_caderno(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.profiles import manager as gerente

    class _Captura:
        def __init__(self, **kwargs: Any) -> None:
            self.jogo_em_cena_reader = kwargs["jogo_em_cena_reader"]
            self.despertar = kwargs["despertar"]

        def disabled(self) -> bool:
            return False

        def start(self) -> None:
            return None

        def acordar(self) -> None:
            return None

    leitor = SimpleNamespace(fds=lambda: None, drenar=lambda: False)
    monkeypatch.setattr(sub, "_ensure_display_env", lambda: None)
    monkeypatch.setattr(sub, "_build_diag_window_reader", lambda store: leitor)
    monkeypatch.setattr(auto, "AutoSwitcher", _Captura)
    monkeypatch.setattr(gerente, "gerente_do_daemon", lambda *a, **k: object())
    daemon = SimpleNamespace(store=StateStore(), controller=None)
    asyncio.run(sub.start_autoswitch(daemon))  # type: ignore[arg-type]
    assert daemon._autoswitch.despertar is leitor
    assert "autoswitch" in daemon._avisos_do_tique
    assert callable(daemon._tirar_o_aviso_do_autoswitch)


def test_a_lista_dos_perfis_se_guarda_pela_ficha_da_pasta(
    perfis: Path, dono: ode.DonoDoEvento, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(loader, "_maybe_seed_presets", lambda: None)
    real = loader._ler_todos_os_perfis
    lidas: list[int] = []

    def contar(*, copiar: bool) -> Any:
        lidas.append(1)
        return real(copiar=copiar)

    monkeypatch.setattr(loader, "_ler_todos_os_perfis", contar)
    for _ in range(10):
        nomes = {p.name for p in loader.perfis_para_consulta()}
    assert lidas == [1]
    save_profile(Profile(name="quake", match=MatchCriteria(window_class=["Quake"]), priority=10))
    nomes = {p.name for p in loader.perfis_para_consulta()}
    assert len(lidas) == 2 and "quake" in nomes


_BASE_SECAO = 0x1000


_OFFSET_CRU = 0x400


def _forjar_pe(
    dlls_importadas: list[str],
    *,
    strings_soltas: list[str] | None = None,
) -> bytes:
    n_descritores = len(dlls_importadas) + 1
    tam_tabela = n_descritores * 20
    corpo = bytearray(tam_tabela)
    nomes = bytearray()
    for i, dll in enumerate(dlls_importadas):
        rva_nome = _BASE_SECAO + tam_tabela + len(nomes)
        struct.pack_into("<I", corpo, i * 20 + 12, rva_nome)
        nomes += dll.encode("latin-1") + b"\0"
    dados_secao = bytes(corpo) + bytes(nomes)
    for extra in strings_soltas or []:
        dados_secao += extra.encode("latin-1") + b"\0"

    optional = bytearray(240)
    struct.pack_into("<H", optional, 0, 0x20B)
    struct.pack_into("<II", optional, 112 + 8, _BASE_SECAO, tam_tabela)

    secao = bytearray(40)
    secao[0:8] = b".rdata\0\0"
    struct.pack_into(
        "<IIII", secao, 8, len(dados_secao), _BASE_SECAO, len(dados_secao), _OFFSET_CRU
    )

    cabecalho_pe = b"PE\0\0" + struct.pack(
        "<HHIIIHH", 0x8664, 1, 0, 0, 0, len(optional), 0x22
    )

    saida = bytearray(_OFFSET_CRU)
    saida[0:2] = b"MZ"
    e_lfanew = 0x80
    struct.pack_into("<I", saida, 0x3C, e_lfanew)
    saida[e_lfanew : e_lfanew + len(cabecalho_pe)] = cabecalho_pe
    pos = e_lfanew + len(cabecalho_pe)
    saida[pos : pos + len(optional)] = optional
    pos += len(optional)
    saida[pos : pos + 40] = secao
    return bytes(saida) + dados_secao


@pytest.fixture
def jogo_ficticio_b(tmp_path: Path) -> Path:
    alvo = tmp_path / "JogoFicticioB" / "JogoFicticioB" / "Binaries" / "Win64"
    alvo.mkdir(parents=True)
    exe = alvo / "JogoFicticioB-Win64-Shipping.exe"
    exe.write_bytes(
        _forjar_pe(
            ["WINMM.dll", "USER32.dll", "SETUPAPI.dll", "KERNEL32.dll"],
            strings_soltas=["XINPUT1_4.dll", "RegisterRawInputDevices"],
        )
    )
    return exe


@pytest.fixture
def jogo_ficticio_c(tmp_path: Path) -> Path:
    alvo = tmp_path / "JogoFicticioC" / "JogoFicticioC" / "Binaries" / "Win64"
    alvo.mkdir(parents=True)
    exe = alvo / "JogoFicticioC-Win64-Shipping.exe"
    exe.write_bytes(
        _forjar_pe(
            ["WINMM.dll", "USER32.dll", "KERNEL32.dll"],
            strings_soltas=["XINPUT1_4.dll", "RegisterRawInputDevices"],
        )
    )
    return exe


@pytest.fixture
def jogo_sdl(tmp_path: Path) -> Path:
    alvo = tmp_path / "Grim Fandango"
    alvo.mkdir(parents=True)
    exe = alvo / "GrimFandango.exe"
    exe.write_bytes(_forjar_pe(["SDL2.dll", "KERNEL32.dll"]))
    return exe


def test_xinput_dinamico_e_visto_mesmo_sem_import(jogo_ficticio_b: Path) -> None:
    evidencia = examinar(jogo_ficticio_b)
    assert "xinput1_4.dll" not in evidencia.imports
    assert Familia.XINPUT in evidencia.familias
    assert evidencia.carrega_xinput_dinamicamente is True


def test_o_quebrado_e_o_que_funciona_sao_indistinguiveis(
    jogo_ficticio_b: Path, jogo_ficticio_c: Path
) -> None:
    a = examinar(jogo_ficticio_b)
    b = examinar(jogo_ficticio_c)
    assert a.familias == b.familias
    assert a.veredito == b.veredito == Veredito.INDECISO


def test_nunca_existe_veredito_so_xinput() -> None:
    assert not hasattr(Veredito, "SO_XINPUT")
    assert {v.value for v in Veredito} == {
        "usa_recursos_do_dualsense",
        "entende_dualsense",
        "indeciso",
        "sem_evidencia",
    }


RECURSOS_DO_DUALSENSE_NOVOS = (Familia.SONY_SDK, Familia.STEAM_INPUT_DS, Familia.HAPTICA_POR_AUDIO)


def _so_o_texto_utf16(texto: str) -> bytes:
    return _forjar_pe(["KERNEL32.dll"]) + texto.encode("utf-16-le") + b"\0\0"


@pytest.mark.parametrize(("familia", "conteudo"), [
    (Familia.SONY_SDK, _forjar_pe(["libScePad.dll", "KERNEL32.dll"])),
    (Familia.SONY_SDK, _forjar_pe(["KERNEL32.dll"], strings_soltas=["libScePad.dll"])),
    (Familia.STEAM_INPUT_DS, _forjar_pe(
        ["steam_api64.dll"], strings_soltas=["SteamAPI_ISteamInput_SetDualSenseTriggerEffect"])),
    (Familia.HAPTICA_POR_AUDIO, _forjar_pe(["KERNEL32.dll"], strings_soltas=["Wireless Controller"])),
    (Familia.HAPTICA_POR_AUDIO, _so_o_texto_utf16("Wireless Controller")),
])
def test_cada_recurso_do_dualsense_acha_o_seu_e_so_o_seu(
        tmp_path: Path, familia: Familia, conteudo: bytes) -> None:
    exe = tmp_path / "Jogo" / "Jogo.exe"
    exe.parent.mkdir()
    exe.write_bytes(conteudo)
    evidencia = examinar(exe)
    assert evidencia.familias & set(RECURSOS_DO_DUALSENSE_NOVOS) == {familia}
    assert evidencia.veredito is Veredito.USA_RECURSOS_DO_DUALSENSE
    assert examinar_pasta(exe.parent).veredito is Veredito.USA_RECURSOS_DO_DUALSENSE


def test_o_sdk_da_sony_ao_lado_do_executavel_conta_e_o_jogo_comum_nao(tmp_path: Path) -> None:
    comum = tmp_path / "Comum" / "Comum.exe"
    comum.parent.mkdir()
    comum.write_bytes(_forjar_pe(["SDL2.dll", "KERNEL32.dll"], strings_soltas=["XINPUT1_4.dll"]))
    evidencia = examinar(comum)
    assert not evidencia.familias & set(RECURSOS_DO_DUALSENSE_NOVOS)
    assert evidencia.veredito is Veredito.ENTENDE_DUALSENSE
    (comum.parent / "LIBSCEPAD.DLL").write_bytes(b"MZ")
    assert Familia.SONY_SDK in examinar(comum).familias
    assert examinar_pasta(comum.parent).veredito is Veredito.USA_RECURSOS_DO_DUALSENSE
    assert examinar(tmp_path / "Comum" / "sumiu.exe").familias == frozenset()


def test_sdl_e_a_unica_evidencia_que_promove(jogo_sdl: Path) -> None:
    evidencia = examinar(jogo_sdl)
    assert Familia.SDL in evidencia.familias
    assert evidencia.veredito is Veredito.ENTENDE_DUALSENSE


def test_o_crash_handler_do_unity_nao_e_o_jogo(tmp_path: Path) -> None:
    raiz = tmp_path / "PEAK"
    (raiz / "PEAK_Data").mkdir(parents=True)
    handler = raiz / "UnityCrashHandler64.exe"
    handler.write_bytes(_forjar_pe(["KERNEL32.dll"]))
    jogo = raiz / "PEAK.exe"
    jogo.write_bytes(_forjar_pe(["KERNEL32.dll"], strings_soltas=["SDL2.dll"]))

    assert parece_infraestrutura("UnityCrashHandler64.exe") is True
    assert parece_infraestrutura("PEAK.exe") is False
    assert escolher_executavel(raiz) == jogo
    assert examinar_pasta(raiz).veredito is Veredito.ENTENDE_DUALSENSE


def test_pasta_sem_executavel_degrada_calada(tmp_path: Path) -> None:
    raiz = tmp_path / "ELDEN RING"
    raiz.mkdir()
    evidencia = examinar_pasta(raiz)
    assert evidencia.executavel is None
    assert evidencia.veredito is Veredito.SEM_EVIDENCIA


def test_arquivo_que_nao_e_pe_devolve_vazio(tmp_path: Path) -> None:
    lixo = tmp_path / "leia-me.txt"
    lixo.write_text("isto não é um PE", encoding="utf-8")
    assert ler_imports(lixo) == ()
    assert examinar(lixo).veredito is Veredito.SEM_EVIDENCIA


EVENTO = "autoswitch_suppressed_by_manual_profile_lock"


LOCK_DE_PE = 10_000.0


@pytest.fixture
def log_spy(monkeypatch: pytest.MonkeyPatch) -> MagicMock:
    spy = MagicMock()
    monkeypatch.setattr(autoswitch_mod, "logger", spy)
    return spy


@pytest.fixture
def relogio_parado(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(autoswitch_mod.time, "monotonic", lambda: 0.0)


def _eventos(log_spy: MagicMock, evento: str = EVENTO) -> list:
    return [c for c in log_spy.info.call_args_list if c[0][0] == evento]


def _store_suprimindo() -> StateStore:
    store = StateStore()
    store.mark_manual_profile_lock(until=LOCK_DE_PE)
    return store


def _switcher(store: StateStore) -> AutoSwitcher:
    return AutoSwitcher(manager=MagicMock(), window_reader=lambda: {}, store=store)


def test_mesmo_candidato_loga_uma_vez(log_spy: MagicMock, relogio_parado: None) -> None:
    sw = _switcher(_store_suprimindo())
    for _ in range(5):
        sw._activate("jogo", {"wm_class": "Doom"})
    assert len(_eventos(log_spy)) == 1


def test_candidato_novo_reloga(log_spy: MagicMock, relogio_parado: None) -> None:
    sw = _switcher(_store_suprimindo())
    sw._activate("jogo", {"wm_class": "Doom"})
    sw._activate("jogo", {"wm_class": "Doom"})
    sw._activate("navegacao", {"wm_class": "firefox"})
    eventos = _eventos(log_spy)
    assert len(eventos) == 2
    assert eventos[0].kwargs["candidate"] == "jogo"
    assert eventos[1].kwargs["candidate"] == "navegacao"


def test_fim_da_supressao_reabre_o_log(
    log_spy: MagicMock, relogio_parado: None
) -> None:
    store = _store_suprimindo()
    sw = _switcher(store)
    sw._activate("jogo", {"wm_class": "Doom"})
    sw._activate("jogo", {"wm_class": "Doom"})

    store.mark_manual_profile_lock(until=0.0)
    sw._activate("jogo", {"wm_class": "Doom"})

    store.mark_manual_profile_lock(until=LOCK_DE_PE)
    sw._activate("jogo", {"wm_class": "Doom"})
    assert len(_eventos(log_spy)) == 2


def test_estado_por_instancia_nao_global(
    log_spy: MagicMock, relogio_parado: None
) -> None:
    store = _store_suprimindo()
    sw1 = _switcher(store)
    sw2 = _switcher(store)
    sw1._activate("jogo", {"wm_class": "Doom"})
    sw2._activate("jogo", {"wm_class": "Doom"})
    assert len(_eventos(log_spy)) == 2


async def test_run_reabre_log_com_candidato_estavel_igual_ao_corrente(
    log_spy: MagicMock,
) -> None:
    store = StateStore()
    jogo = SimpleNamespace(name="jogo")
    fallback = SimpleNamespace(name="fallback")

    script = [
        ("Doom", False),
        ("firefox", True),
        ("Doom", False),
        ("firefox", True),
    ]
    step = {"i": 0}

    def reader() -> dict:
        import time as _t

        i = min(step["i"], len(script) - 1)
        window, travado = script[i]
        store.mark_manual_profile_lock(
            until=(_t.monotonic() + 60.0) if travado else 0.0
        )
        step["i"] += 1
        return {"wm_class": window}

    manager = MagicMock()
    manager.select_for_window.side_effect = lambda info: (
        jogo if info.get("wm_class") == "Doom" else fallback
    )
    sw = AutoSwitcher(
        manager=manager,
        window_reader=reader,
        store=store,
        poll_interval_sec=0.005,
        debounce_sec=0.0,
    )
    sw.start()
    await asyncio.sleep(0.1)
    sw.stop()
    await sw._task  # type: ignore[union-attr]

    assert len(_eventos(log_spy)) == 2


DISPLAY_MORTO = ":9"


def _reader_xlib_com_conexao_provada_morta(
    monkeypatch: pytest.MonkeyPatch, *, wayland_depois: bool
) -> window_detect.WindowReaderDiag:
    monkeypatch.setenv("DISPLAY", DISPLAY_MORTO)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    reader = window_detect.build_window_reader()
    assert reader.backend_name == "xlib"
    assert isinstance(reader._backend, XlibBackend)
    reader()
    if wayland_depois:
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    return reader


class TestOResgateSoDisparaComProva:
    def test_xlib_recem_nascido_nao_precisa_de_resgate(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("DISPLAY", DISPLAY_MORTO)
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
        reader = window_detect.build_window_reader()
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")

        backend = reader._backend
        assert isinstance(backend, XlibBackend)
        assert backend.conexao_provada() is None
        assert reader.precisa_de_resgate() is False

    def test_xlib_provado_morto_com_wayland_que_apareceu_precisa_de_resgate(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        reader = _reader_xlib_com_conexao_provada_morta(monkeypatch, wayland_depois=True)

        backend = reader._backend
        assert isinstance(backend, XlibBackend)
        assert backend.conexao_provada() is False
        assert reader.precisa_de_resgate() is True

    def test_x11_puro_nao_tem_para_onde_ser_resgatado(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        reader = _reader_xlib_com_conexao_provada_morta(monkeypatch, wayland_depois=False)

        assert reader._backend.conexao_provada() is False  # type: ignore[union-attr]
        assert reader.precisa_de_resgate() is False
        assert reader.maybe_recover() is False
        assert reader.backend_name == "xlib"


class TestEmXWaylandOResgateNaoPrecisaExistir:
    def test_a_factory_ja_devolve_o_composto_e_ele_nao_pede_resgate(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("DISPLAY", DISPLAY_MORTO)
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        reader = window_detect.build_window_reader()
        assert type(reader._backend).__name__ == "_XlibComCosmicBackend"
        reader()

        assert reader.conexao_provada() is False
        assert reader.precisa_de_resgate() is False

    def test_o_composto_cai_para_o_wayland_quando_o_x_esta_morto(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from hefesto_dualsense4unix.integrations.window_backends.base import WindowInfo

        monkeypatch.setenv("DISPLAY", DISPLAY_MORTO)
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        composto = window_detect.detect_window_backend()
        composto._wayland = _CascataDeMentira(  # type: ignore[attr-defined]
            WindowInfo(wm_class="com.system76.CosmicTerm", app_id="com.system76.CosmicTerm")
        )

        info = composto.get_active_window_info()
        assert info is not None
        assert info.wm_class == "com.system76.CosmicTerm"
        assert composto.backend_name == "cosmic"


class _CascataDeMentira:
    backend_name = "cosmic"
    last_failure_reason: str | None = None

    def __init__(self, info: Any) -> None:
        self._info = info

    def get_active_window_info(self) -> Any:
        return self._info


class TestOResgateTrocaOBackendEmPlace:
    def test_maybe_recover_troca_xlib_morto_pelo_composto(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        reader = _reader_xlib_com_conexao_provada_morta(monkeypatch, wayland_depois=True)
        xlib_de_antes = reader._backend

        assert reader.maybe_recover() is True
        assert type(reader._backend).__name__ == "_XlibComCosmicBackend"
        assert reader._backend.xlib is xlib_de_antes  # type: ignore[union-attr]

    def test_o_resgate_nao_se_repete_depois_de_trocado(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        reader = _reader_xlib_com_conexao_provada_morta(monkeypatch, wayland_depois=True)
        assert reader.maybe_recover() is True

        assert reader.precisa_de_resgate() is False
        assert reader.maybe_recover() is False

    def test_o_resgate_guarda_o_mesmo_xlib_em_vez_de_criar_outro(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        reader = _reader_xlib_com_conexao_provada_morta(monkeypatch, wayland_depois=True)
        xlib_de_antes = reader._backend
        assert xlib_de_antes.conexao_provada() is False  # type: ignore[union-attr]

        da_factory = window_detect.detect_window_backend()
        assert type(da_factory).__name__ == "_XlibComCosmicBackend"
        assert da_factory.xlib is not xlib_de_antes  # type: ignore[union-attr]
        assert da_factory.xlib.conexao_provada() is None  # type: ignore[union-attr]


class _FakeStore:
    def __init__(self) -> None:
        self.seeds: list[tuple[Any, bool]] = []
        self.reads: list[tuple[Any, Any, Any]] = []

    def set_window_detect_backend(self, name: Any, healthy: bool) -> None:
        self.seeds.append((name, healthy))

    def record_window_detect_read(
        self, name: Any, wm_class: Any, *, reason: Any = None
    ) -> None:
        self.reads.append((name, wm_class, reason))


class TestASaudeNaoVoltaAMentirNoResgate:
    def test_resgate_para_xlib_morto_nao_semeia_saudavel(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.autoswitch import (
            _build_diag_window_reader,
        )

        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
        store = _FakeStore()
        read = _build_diag_window_reader(store)  # type: ignore[arg-type]
        assert store.seeds == [("null", False)]

        monkeypatch.setenv("DISPLAY", DISPLAY_MORTO)
        read()

        assert ("xlib", True) not in store.seeds
        assert store.seeds[-1] == ("xlib", False)

    def test_o_motivo_da_cegueira_chega_ao_store(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from hefesto_dualsense4unix.daemon.subsystems.autoswitch import (
            _build_diag_window_reader,
        )
        from hefesto_dualsense4unix.integrations.window_backends.xlib import (
            MOTIVO_SEM_CONEXAO,
        )

        monkeypatch.setenv("DISPLAY", DISPLAY_MORTO)
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
        store = _FakeStore()
        read = _build_diag_window_reader(store)  # type: ignore[arg-type]
        read()

        assert store.seeds[0] == ("xlib", False)
        assert store.reads[-1] == ("xlib", "unknown", MOTIVO_SEM_CONEXAO)


RAIZ = Path(__file__).resolve().parents[2]


CAMADA = RAIZ / "scripts/lib/camada_de_maquina.sh"


PID_ACIMA_DO_TETO_DO_KERNEL = "4999999"


def _funcao(texto: str, nome: str) -> str:
    inicio = texto.index(f"{nome}() {{")
    fim = texto.index("\n}\n", inicio) + 3
    return texto[inicio:fim]


def _proc(tmp_path: Path, *, jogo: bool) -> Path:
    raiz = tmp_path / ("proc-com-jogo" if jogo else "proc-sem-jogo")
    (raiz / PID_ACIMA_DO_TETO_DO_KERNEL).mkdir(parents=True)
    ambiente = b"HOME=/x\0"
    if jogo:
        ambiente += quem_o_jogo_le.ENV_DO_JOGO.encode() + b"=/compat/1234\0"
    (raiz / PID_ACIMA_DO_TETO_DO_KERNEL / "environ").write_bytes(ambiente)
    (raiz / "self").mkdir()
    return raiz


def _estado_com_a_largada(tmp_path: Path, largada: bool) -> Path:
    estado = tmp_path / "estado"
    if largada:
        pasta = estado / "hefesto-dualsense4unix" / "launch_env"
        pasta.mkdir(parents=True)
        (pasta / "last_run").write_text(
            f"appid=4321\nepoch={int(time.time())}\npid={os.getpid()}\n", encoding="utf-8")
    return estado


def _install_broker_host(
    tmp_path: Path, *, jogo: bool, ja_pendente: str = "", largada: bool = False
) -> tuple[list[str], Path]:
    texto = CAMADA.read_text(encoding="utf-8")
    diario = tmp_path / "sudo.txt"
    pendencia = tmp_path / "runtime" / "troca-no-fim-do-jogo"
    if ja_pendente:
        pendencia.parent.mkdir(parents=True, exist_ok=True)
        pendencia.write_text(ja_pendente, encoding="utf-8")
    roteiro = "\n".join([
        _funcao(texto, "largada_no_disco"),
        _funcao(texto, "jogo_em_cena"),
        _funcao(texto, "arquivo_da_troca_adiada"),
        _funcao(texto, "adiar_para_o_fim_do_jogo"),
        _funcao(texto, "cumprir_a_troca"),
        _funcao(texto, "install_broker_host"),
        f'sudo() {{ printf "%s\\n" "$*" >> "{diario}"; return 0; }}',
        "warn() { :; }",
        "_render_broker_units() { return 0; }",
        "SKIP_UDEV=0",
        "install_broker_host",
    ])
    ambiente = {
        **os.environ,
        "ROOT_DIR": str(RAIZ),
        "HOME": str(tmp_path / "lar"),
        "XDG_STATE_HOME": str(_estado_com_a_largada(tmp_path, largada)),
        "HEFESTO_RAIZ_PROC": str(_proc(tmp_path, jogo=jogo)),
        "HEFESTO_TROCA_NO_FIM_DO_JOGO": str(pendencia),
    }
    feito = subprocess.run(["bash", "-c", roteiro], env=ambiente, capture_output=True,
                           text=True, check=False, timeout=60)
    assert feito.returncode == 0
    linhas = diario.read_text(encoding="utf-8").splitlines() if diario.exists() else []
    return linhas, pendencia


def test_com_jogo_aberto_o_broker_nao_morre_e_a_troca_espera(tmp_path: Path) -> None:
    chamadas, pendencia = _install_broker_host(tmp_path, jogo=True)
    assert not [c for c in chamadas if "SIGKILL" in c or "restart" in c]
    assert any("install -Dm755" in c for c in chamadas)
    assert pendencia.read_text(encoding="utf-8").split() == ["broker"]


def test_com_a_largada_armada_o_install_nao_troca_o_broker(tmp_path: Path) -> None:
    chamadas, pendencia = _install_broker_host(tmp_path, jogo=False, largada=True)
    assert not [c for c in chamadas if "SIGKILL" in c or "restart" in c], LARGADA_E_JOGO
    assert pendencia.read_text(encoding="utf-8").split() == ["broker"]


def test_sem_jogo_o_broker_troca_na_hora_como_antes(tmp_path: Path) -> None:
    chamadas, pendencia = _install_broker_host(tmp_path, jogo=False)
    assert any("kill -s SIGKILL hefesto-hidraw-broker.service" in c for c in chamadas)
    assert any("restart hefesto-hidraw-broker.service" in c for c in chamadas)
    assert not pendencia.exists()


def test_o_install_sem_jogo_cumpre_a_troca_que_um_anterior_adiou(tmp_path: Path) -> None:
    chamadas, pendencia = _install_broker_host(tmp_path, jogo=False, ja_pendente="broker\ndaemon\n")
    assert any("restart hefesto-hidraw-broker.service" in c for c in chamadas)
    assert pendencia.read_text(encoding="utf-8").split() == ["daemon"]


def test_cumprir_o_ultimo_item_apaga_a_pendencia(tmp_path: Path) -> None:
    texto = CAMADA.read_text(encoding="utf-8")
    pendencia = tmp_path / "rt" / "troca"
    roteiro = "".join(_funcao(texto, f) for f in (
        "arquivo_da_troca_adiada", "adiar_para_o_fim_do_jogo", "cumprir_a_troca",
    )) + "adiar_para_o_fim_do_jogo daemon\ncumprir_a_troca recarga\ncumprir_a_troca daemon\n"
    subprocess.run(["bash", "-c", roteiro], check=True, timeout=30,
                   env={**os.environ, "HEFESTO_TROCA_NO_FIM_DO_JOGO": str(pendencia)})
    assert not pendencia.exists()


def test_a_pendencia_nao_repete_o_item(tmp_path: Path) -> None:
    texto = CAMADA.read_text(encoding="utf-8")
    pendencia = tmp_path / "rt" / "troca"
    roteiro = "".join(_funcao(texto, f) for f in (
        "arquivo_da_troca_adiada", "adiar_para_o_fim_do_jogo",
    )) + (
        "adiar_para_o_fim_do_jogo broker\nadiar_para_o_fim_do_jogo daemon\n"
        "adiar_para_o_fim_do_jogo broker\n"
    )
    subprocess.run(["bash", "-c", roteiro], check=True, timeout=30,
                   env={**os.environ, "HEFESTO_TROCA_NO_FIM_DO_JOGO": str(pendencia)})
    assert pendencia.read_text(encoding="utf-8").split() == ["broker", "daemon"]


@pytest.mark.parametrize("jogo", [True, False])
def test_a_pergunta_do_install_e_a_do_produto(tmp_path: Path, jogo: bool) -> None:
    raiz = _proc(tmp_path, jogo=jogo)
    esperado = 0 if jogo else quem_o_jogo_le.SEM_JOGO
    assert quem_o_jogo_le.main(["--ha-jogo", "--proc", str(raiz)]) == esperado
    feito = subprocess.run(
        ["python3", "-I", str(RAIZ / "src/hefesto_dualsense4unix/integrations/quem_o_jogo_le.py"),
         "--ha-jogo", "--proc", str(raiz)],
        capture_output=True, check=False, timeout=30,
    )
    assert feito.returncode == esperado


def _processo_do_proton(
    raiz: Path, pid: int, comm: str, *, prefixo: str = "/compat/ferramenta",
    descritores: tuple[str, ...] | None = ("/dev/null",), extra: bytes = b"",
) -> None:
    pasta = raiz / str(pid)
    pasta.mkdir(parents=True)
    (pasta / "comm").write_text(f"{comm}\n", encoding="utf-8")
    (pasta / "cmdline").write_bytes(comm.encode() + b"\0")
    (pasta / "stat").write_text(f"{pid} ({comm}) S 1 1", encoding="utf-8")
    ambiente = f"{quem_o_jogo_le.ENV_DO_JOGO}={prefixo}\0".encode()
    (pasta / "environ").write_bytes(ambiente + extra)
    if descritores is None:
        return
    (pasta / "fd").mkdir()
    for numero, alvo in enumerate(descritores):
        (pasta / "fd" / str(numero)).symlink_to(alvo)


def _ha_jogo(raiz: Path, tmp_path: Path) -> bool:
    vazia = str(tmp_path / "sem-aparelho")
    return quem_o_jogo_le.ha_jogo_aberto(str(raiz), vazia, vazia, meu_pid=1)


def test_o_compilador_que_ficou_no_wine_nao_conta_como_jogo(tmp_path: Path) -> None:
    raiz = tmp_path / "proc"
    for pid, comm in enumerate(
        ("wineserver", "services.exe", "winedevice.exe", "VBCSCompiler.ex"), start=4999990
    ):
        _processo_do_proton(raiz, pid, comm)
    assert not _ha_jogo(raiz, tmp_path)


@pytest.mark.parametrize("video", ["/dev/dri/renderD128", "/dev/nvidiactl"])
def test_o_prefixo_que_usa_a_placa_de_video_conta_por_inteiro(tmp_path: Path, video: str) -> None:
    raiz = tmp_path / "proc"
    _processo_do_proton(raiz, 4999990, "winedevice.exe")
    _processo_do_proton(raiz, 4999991, "Jogo.exe", descritores=("/dev/null", video))
    _processo_do_proton(raiz, 4999992, "winedevice.exe", prefixo="/compat/outra-ferramenta")
    assert _ha_jogo(raiz, tmp_path)
    conta = {
        pid: quem_o_jogo_le.conta_como_jogo(
            "winedevice.exe", "winedevice.exe", pid=pid, meu_pid=1, raiz_proc=str(raiz))
        for pid in (4999990, 4999992)
    }
    assert conta == {4999990: True, 4999992: False}


@pytest.mark.parametrize("extra", [b"SteamGameId=1234\0", b"UMU_ID=umu-1234\0"])
def test_o_jogo_que_ainda_nao_abriu_o_video_conta_pela_identidade(
    tmp_path: Path, extra: bytes
) -> None:
    raiz = tmp_path / "proc"
    _processo_do_proton(raiz, 4999990, "Jogo.exe", extra=extra)
    _processo_do_proton(raiz, 4999991, "winedevice.exe")
    assert _ha_jogo(raiz, tmp_path)


def test_sem_poder_ler_os_descritores_o_prefixo_conta_como_jogo(tmp_path: Path) -> None:
    raiz = tmp_path / "proc"
    _processo_do_proton(raiz, 4999990, "Jogo.exe", descritores=None)
    assert _ha_jogo(raiz, tmp_path)


def _maquina_com_o_pad(tmp_path: Path, comm: str, cmdline: str, cgroup: str) -> list[str]:
    hid = tmp_path / "sys/class/hidraw/hidraw7/device"
    hid.mkdir(parents=True)
    (hid / "uevent").write_text("HID_PHYS=hefesto-vpad-1\nHID_UNIQ=02:fe:00:00:00:01\n")
    (tmp_path / "dev").mkdir()
    (tmp_path / "dev/hidraw7").write_bytes(b"")
    pasta = tmp_path / "proc/700"
    (pasta / "fd").mkdir(parents=True)
    (pasta / "comm").write_text(comm + "\n")
    (pasta / "cmdline").write_bytes(cmdline.replace(" ", "\0").encode() + b"\0")
    (pasta / "environ").write_bytes(b"HOME=/x\0")
    (pasta / "cgroup").write_text(cgroup)
    (pasta / "stat").write_text(f"700 ({comm}) S 1 700\n")
    (pasta / "fd/3").symlink_to(tmp_path / "dev/hidraw7")
    return [str(tmp_path / r) for r in ("proc", "sys", "dev")]


_EMULADOR = ("retroarch", "/usr/bin/retroarch -L snes9x",
             "0::/user.slice/user-1000.slice/user@1000.service/app.slice/app-r-1.scope\n")


_DE_FUNDO = ("sunshine", "/usr/bin/sunshine",
             "0::/user.slice/user-1000.slice/user@1000.service/app.slice/sunshine.service\n")


def test_o_install_ve_o_emulador_que_segura_o_pad(tmp_path: Path) -> None:
    proc, sys_, dev = _maquina_com_o_pad(tmp_path, *_EMULADOR)
    argv = ["--ha-jogo", "--proc", proc, "--sys", sys_, "--dev", dev]
    assert quem_o_jogo_le.main(argv) == 0
    ambiente = {k: v for k, v in os.environ.items()
                if k not in ("XDG_RUNTIME_DIR", "WAYLAND_DISPLAY")}
    feito = subprocess.run(
        ["python3", "-I", str(RAIZ / "src/hefesto_dualsense4unix/integrations/quem_o_jogo_le.py"),
         *argv],
        capture_output=True, check=False, timeout=30, env=ambiente,
    )
    assert feito.returncode == 0


_DA_SESSAO = "0::/user.slice/user-1000.slice/session-c2.scope\n"


@pytest.mark.parametrize(
    ("leitor", "sai"),
    [
        (_EMULADOR, False),
        (_DE_FUNDO, True),
        (("aw-watcher-afk", "/opt/activitywatch/aw-watcher-afk/aw-watcher-afk", _DA_SESSAO), True),
        (("python3", "/usr/bin/python3 /usr/bin/aw-watcher-input", _DA_SESSAO), True),
    ],
    ids=["emulador", "de-fundo", "aw-watcher", "aw-watcher-em-python"],
)
def test_o_leitor_de_fundo_no_pad_nao_prende_a_troca_adiada(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, leitor: tuple[str, str, str], sai: bool
) -> None:
    proc, sys_, dev = _maquina_com_o_pad(tmp_path, *leitor)
    for nome, raiz in (("RAIZ_PROC", proc), ("RAIZ_SYS", sys_), ("RAIZ_DEV", dev)):
        monkeypatch.setattr(quem_o_jogo_le, nome, raiz)
    monkeypatch.setattr(quem_o_jogo_le, "RAIZ_RUNTIME", str(tmp_path))
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("daemon\n", encoding="utf-8")
    disparos: list[list[str]] = []
    monkeypatch.setattr(troca, "disparar", lambda itens: disparos.append(list(itens)))
    daemon = type("Daemon", (), {})()
    for instante in (0.0, 10.0):
        asyncio.run(lifecycle._a_troca_que_o_jogo_adiou(daemon, relogio=lambda i=instante: i))
    assert disparos == ([["daemon"]] if sai else [])


def test_a_vigia_sobe_numa_unidade_propria_so_com_pendencia(tmp_path: Path) -> None:
    texto = CAMADA.read_text(encoding="utf-8")
    pendencia = tmp_path / "rt" / "troca"
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    diario = tmp_path / "systemd-run.txt"
    (bin_ / "systemd-run").write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{diario}"\n')
    (bin_ / "systemd-run").chmod(0o755)
    python = tmp_path / "python"
    python.write_text("#!/bin/sh\n")
    python.chmod(0o755)
    roteiro = "".join(_funcao(texto, f) for f in (
        "arquivo_da_troca_adiada", "adiar_para_o_fim_do_jogo", "vigiar_o_fim_do_jogo",
    )) + (
        f'vigiar_o_fim_do_jogo "{python}"\n'
        "adiar_para_o_fim_do_jogo daemon\n"
        f'vigiar_o_fim_do_jogo "{python}"\n'
    )
    subprocess.run(["bash", "-c", roteiro], check=True, timeout=30, env={
        **os.environ, "PATH": f"{bin_}:{os.environ['PATH']}",
        "HEFESTO_TROCA_NO_FIM_DO_JOGO": str(pendencia),
    })
    chamadas = diario.read_text(encoding="utf-8").splitlines()
    assert len(chamadas) == 1
    assert "--user" in chamadas[0] and "--unit=hefesto-troca-no-fim-do-jogo" in chamadas[0]
    assert f"--setenv=HEFESTO_TROCA_NO_FIM_DO_JOGO={pendencia}" in chamadas[0]
    assert chamadas[0].endswith("hefesto_dualsense4unix.app.actions.troca_no_fim_do_jogo --esperar")


def _estado(tmp_path: Path, binario: Path) -> BrokerState:
    return BrokerState(
        allowed_uid=os.getuid(),
        ops=object(),
        validator=lambda _n: None,
        dev_root="/dev",
        log=lambda *_a, **_k: None,
        sleep_fn=lambda _s: None,
        binario=str(binario),
        marca_do_reinicio=str(tmp_path / "run" / "reinicio-sem-abrir"),
    )


def test_o_broker_com_o_mesmo_binario_nao_troca(tmp_path: Path) -> None:
    binario = tmp_path / "hefesto-hidraw-broker"
    binario.write_text("velho", encoding="utf-8")
    estado = _estado(tmp_path, binario)
    assert estado._cmd_trocar_se_mudou()["troca"] is False
    assert not estado.trocar
    assert not (tmp_path / "run" / "reinicio-sem-abrir").exists()


def test_o_broker_com_binario_novo_sai_sem_abrir_os_nos(tmp_path: Path) -> None:
    binario = tmp_path / "hefesto-hidraw-broker"
    binario.write_text("velho", encoding="utf-8")
    estado = _estado(tmp_path, binario)
    binario.write_text("novo", encoding="utf-8")
    assert hashlib.sha256(b"novo").hexdigest() != estado._sha_do_binario
    resposta = estado._cmd_trocar_se_mudou()
    assert resposta["ok"] and resposta["troca"] is True
    assert estado.trocar
    assert (tmp_path / "run" / "reinicio-sem-abrir").is_file()


def test_a_troca_colhe_na_ordem_e_ignora_o_estranho() -> None:
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("recarga\nlixo\ndaemon\nbroker\n", encoding="utf-8")
    assert troca.colher_a_troca() == ["broker", "daemon", "recarga"]
    assert not troca.troca_pendente()


def test_a_troca_aplica_o_broker_antes_do_daemon() -> None:
    ordem: list[str] = []

    def rodar(cmd: Any) -> bool:
        ordem.append("daemon" if "restart" in cmd else "recarga")
        return True

    def broker() -> bool:
        ordem.append("broker")
        return True

    feitos = troca.aplicar(["recarga", "broker", "daemon"], pedir_ao_broker=broker, rodar=rodar,
                           jogo_aberto=lambda: False)
    assert ordem == feitos == ["broker", "daemon", "recarga"]


def test_o_jogo_que_abre_depois_da_colheita_fica_com_o_controle() -> None:
    respostas = iter([False, True])
    ordem: list[str] = []
    feitos = troca.aplicar(
        ["broker", "daemon", "recarga"],
        pedir_ao_broker=lambda: ordem.append("broker") is None,
        rodar=lambda cmd: ordem.append(" ".join(cmd)) is None,
        jogo_aberto=lambda: next(respostas),
    )
    assert feitos == ordem == ["broker"]
    assert troca.arquivo_da_troca().read_text(encoding="utf-8").split() == ["daemon", "recarga"]


def test_a_espera_conta_o_jogo_fechado_de_vez() -> None:
    espera = troca.EsperaSemJogo(espera_s=10.0)
    assert not espera.fechou_de_vez(False, 0.0)
    assert not espera.fechou_de_vez(False, 9.0)
    assert not espera.fechou_de_vez(True, 9.5)
    assert not espera.fechou_de_vez(False, 12.0)
    assert not espera.fechou_de_vez(False, 21.0)
    assert espera.fechou_de_vez(False, 22.0)


def test_a_colheita_e_de_um_so() -> None:
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("daemon\n", encoding="utf-8")
    assert troca.colher_a_troca() == ["daemon"]
    assert troca.colher_a_troca() == []
    assert not list(troca.arquivo_da_troca().parent.glob(".*colhida*"))


def test_a_vigia_espera_o_jogo_fechar_de_vez_troca_e_sai() -> None:
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("broker\ndaemon\n", encoding="utf-8")
    agora = [0.0]
    jogo = {0.0: True, 2.0: True, 4.0: False, 6.0: True}
    aplicados: list[list[str]] = []

    def aplicar_os(itens: Any) -> list[str]:
        aplicados.append(list(itens))
        return list(itens)

    rc = troca.esperar(
        jogo_aberto=lambda: jogo.get(agora[0], False),
        aplicar_os=aplicar_os,
        relogio=lambda: agora[0],
        dormir=lambda s: agora.__setitem__(0, agora[0] + s),
        prazo_s=600.0,
    )
    assert rc == 0
    assert aplicados == [["broker", "daemon"]]
    assert agora[0] >= 8.0 + troca.ESPERA_SEM_JOGO_S
    assert not troca.troca_pendente()


def test_a_vigia_sai_no_prazo_e_deixa_a_pendencia() -> None:
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("daemon\n", encoding="utf-8")
    agora = [0.0]
    rc = troca.esperar(
        jogo_aberto=lambda: True,
        aplicar_os=lambda itens: pytest.fail("trocou com o jogo aberto"),
        relogio=lambda: agora[0],
        dormir=lambda s: agora.__setitem__(0, agora[0] + s),
        prazo_s=60.0,
    )
    assert rc == 0
    assert troca.troca_pendente()


def test_a_segunda_vigia_sai_sem_tocar_em_nada() -> None:
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("daemon\n", encoding="utf-8")
    trava = troca.arquivo_da_troca().with_name(f".{troca.ARQUIVO}.vigia")
    with open(trava, "w") as primeira:
        fcntl.flock(primeira, fcntl.LOCK_EX)
        rc = troca.esperar(
            jogo_aberto=lambda: pytest.fail("a segunda vigia perguntou pelo jogo"),
            aplicar_os=lambda itens: pytest.fail("a segunda vigia trocou"),
            dormir=lambda s: pytest.fail("a segunda vigia esperou"),
        )
    assert rc == 0
    assert troca.troca_pendente()


@pytest.mark.parametrize("jogo", [True, False])
def test_o_daemon_dispara_a_troca_so_com_o_jogo_fechado(
    monkeypatch: pytest.MonkeyPatch, jogo: bool
) -> None:
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("broker\ndaemon\n", encoding="utf-8")
    disparos: list[list[str]] = []
    monkeypatch.setattr(uhid_gamepad, "JOGO_ABERTO", lambda: jogo)
    monkeypatch.setattr(troca, "disparar", lambda itens: disparos.append(list(itens)))
    daemon = type("Daemon", (), {})()
    for instante in (0.0, 2.0, 4.0):
        asyncio.run(lifecycle._a_troca_que_o_jogo_adiou(daemon, relogio=lambda i=instante: i))
    assert disparos == []
    for instante in (10.0, 12.0):
        asyncio.run(lifecycle._a_troca_que_o_jogo_adiou(daemon, relogio=lambda i=instante: i))
    if jogo:
        assert disparos == []
        assert troca.troca_pendente()
    else:
        assert disparos == [["broker", "daemon"]]
        assert not troca.troca_pendente()


def test_o_disparo_que_falha_devolve_a_pendencia(monkeypatch: pytest.MonkeyPatch) -> None:
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("daemon\nrecarga\n", encoding="utf-8")
    monkeypatch.setattr(uhid_gamepad, "JOGO_ABERTO", lambda: False)

    def falha(itens: Any) -> None:
        raise OSError("sem systemd-run")

    monkeypatch.setattr(troca, "disparar", falha)
    daemon = type("Daemon", (), {})()
    for instante in (0.0, 10.0):
        asyncio.run(lifecycle._a_troca_que_o_jogo_adiou(daemon, relogio=lambda i=instante: i))
    assert troca.arquivo_da_troca().read_text(encoding="utf-8").split() == ["daemon", "recarga"]


LARGADA_E_JOGO = "D-2012-A-LARGADA-ARMADA-CONTA-COMO-JOGO-ABERTO"


def _largada_no_disco(pasta: Path, *, acabou: bool = False) -> None:
    epoch = int(time.time())
    (pasta / "last_run").write_text(
        f"appid=4321\nepoch={epoch}\npid={os.getpid()}\n", encoding="utf-8")
    if acabou:
        (pasta / "last_exit").write_text(f"epoch={epoch}\npid={os.getpid()}\n", encoding="utf-8")


def _sem_jogo_no_pad(monkeypatch: pytest.MonkeyPatch, pasta: Path) -> None:
    monkeypatch.setattr(le, "launch_env_dir", lambda ensure=False: pasta)
    monkeypatch.setattr(uhid_gamepad, "JOGO_ABERTO", lambda: False)


@pytest.mark.parametrize("largada", ["trava-do-servico", "marcador-do-lancador", None])
def test_a_troca_adiada_espera_a_largada_que_arma_depois_do_jogo_fechar(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, largada: str | None
) -> None:
    _sem_jogo_no_pad(monkeypatch, tmp_path)
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("broker\ndaemon\n", encoding="utf-8")
    disparos: list[list[str]] = []
    monkeypatch.setattr(troca, "disparar", lambda itens: disparos.append(list(itens)))
    daemon = type("Daemon", (), {})()

    def tique(instante: float) -> None:
        asyncio.run(lifecycle._a_troca_que_o_jogo_adiou(daemon, relogio=lambda: instante))

    def armar(armada: bool) -> None:
        if largada == "trava-do-servico":
            daemon._pad_travado_pelo_lancamento = (4321, time.time()) if armada else None
        else:
            _largada_no_disco(tmp_path, acabou=not armada)

    tique(0.0)
    if largada is None:
        tique(10.0)
        assert disparos == [["broker", "daemon"]]
        return
    armar(True)
    for instante in (10.0, 30.0):
        tique(instante)
    assert disparos == [], LARGADA_E_JOGO
    armar(False)
    for instante in (31.0, 40.0):
        tique(instante)
    assert disparos == [], LARGADA_E_JOGO
    tique(41.0)
    assert disparos == [["broker", "daemon"]]


def test_a_vigia_fora_do_servico_espera_a_largada_do_lancador(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _sem_jogo_no_pad(monkeypatch, tmp_path)
    troca.arquivo_da_troca().parent.mkdir(parents=True, exist_ok=True)
    troca.arquivo_da_troca().write_text("daemon\n", encoding="utf-8")
    _largada_no_disco(tmp_path)
    agora = [0.0]
    aplicados: list[tuple[float, list[str]]] = []

    def dormir(passo: float) -> None:
        agora[0] += passo
        if agora[0] == 20.0:
            _largada_no_disco(tmp_path, acabou=True)

    def aplicar_os(itens: Any) -> list[str]:
        aplicados.append((agora[0], list(itens)))
        return list(itens)

    assert troca.esperar(aplicar_os=aplicar_os, relogio=lambda: agora[0], dormir=dormir,
                         prazo_s=120.0) == 0
    assert aplicados == [(30.0, ["daemon"])], LARGADA_E_JOGO


@pytest.mark.parametrize("modulo", ["troca_no_fim_do_jogo", "atualizador", "versao_ao_abrir"])
def test_todo_chamador_que_reinicia_conta_a_largada_armada(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, modulo: str
) -> None:
    import importlib

    pergunta = importlib.import_module(f"hefesto_dualsense4unix.app.actions.{modulo}")._jogo_aberto
    _sem_jogo_no_pad(monkeypatch, tmp_path)
    assert not pergunta()
    _largada_no_disco(tmp_path)
    assert pergunta(), LARGADA_E_JOGO
    _largada_no_disco(tmp_path, acabou=True)
    assert not pergunta()


_AGORA = int(time.time())
_EU = os.getpid()
_MORTO = int(PID_ACIMA_DO_TETO_DO_KERNEL)


@pytest.mark.parametrize(
    ("rodou", "saiu", "armada"),
    [
        (None, None, False),
        (f"appid=4321\nepoch={_AGORA}\npid={_EU}\n", None, True),
        (f"appid=4321\nepoch={_AGORA}\npid={_EU}\n", f"epoch={_AGORA}\npid={_EU}\n", False),
        (f"appid=4321\nepoch={_AGORA}\npid={_EU}\n", f"epoch={_AGORA}\npid=1\n", True),
        (f"appid=4321\nepoch={_AGORA}\npid={_EU}\n", f"epoch={_AGORA - 5}\npid={_EU}\n", True),
        (f"appid=4321\nepoch={_AGORA}\npid={_EU}\n", f"epoch={_AGORA}\n", False),
        (f"appid=4321\nepoch={_AGORA}\npid={_MORTO}\n", None, False),
        (f"appid=4321\nepoch={_AGORA - 1000}\npid={_EU}\n", None, False),
        (f"appid=0\nepoch={_AGORA}\npid={_EU}\n", None, False),
        (f"appid=4321\nepoch= {_AGORA} \npid={_EU}", None, True),
    ],
    ids=["sem-marcador", "armada", "saiu-este", "saiu-o-anterior", "saida-velha",
         "saida-sem-pid", "pid-morto", "marcador-velho", "sem-appid", "espacos"],
)
def test_o_install_le_a_largada_como_o_servico(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, rodou: str | None, saiu: str | None,
    armada: bool,
) -> None:
    from hefesto_dualsense4unix.utils.session import o_jogo_em_cena_no_disco

    pasta = tmp_path / "estado" / "hefesto-dualsense4unix" / "launch_env"
    pasta.mkdir(parents=True)
    for nome, texto in (("last_run", rodou), ("last_exit", saiu)):
        if texto is not None:
            (pasta / nome).write_text(texto, encoding="utf-8")
    monkeypatch.setattr(le, "launch_env_dir", lambda ensure=False: pasta)
    roteiro = _funcao(CAMADA.read_text(encoding="utf-8"), "largada_no_disco") + "largada_no_disco\n"
    no_install = subprocess.run(
        ["bash", "-c", roteiro], check=False, timeout=30,
        env={**os.environ, "XDG_STATE_HOME": str(tmp_path / "estado")},
    ).returncode == 0
    assert (o_jogo_em_cena_no_disco() is not None, no_install) == (armada, armada), LARGADA_E_JOGO


_AVALIADOR = (
    "~/.steam/debian-installation/ubuntu12_32/reaper SteamLaunch AppId={appid} "
    "Install=1 -- ~/.steam/debian-installation/ubuntu12_32/steam-launch-wrapper "
    "-- /.../installscript-evaluator "
)


_JOGO = (
    "~/.steam/debian-installation/ubuntu12_32/reaper SteamLaunch AppId={appid} "
    "-- /.../proton waitforexitandrun /.../Jogo.exe "
)


_APPIDS = (9931993, 9948488)


class _ModuloSemMarker:
    @staticmethod
    def read_last_run_marker() -> None:
        return None

    @staticmethod
    def read_last_run_pid() -> None:
        return None


@pytest.fixture
def _sem_foto_herdada() -> Any:
    slo.invalidar_varredura_de_proc()
    yield
    slo.invalidar_varredura_de_proc()


def _instalar_proc(monkeypatch: pytest.MonkeyPatch, mapa: dict[str, str]) -> None:
    monkeypatch.setattr(slo, "_cmdline_of", lambda pid: mapa.get(str(pid), ""))
    monkeypatch.setattr(slo.os, "listdir", lambda path: [*mapa, "self"])
    monkeypatch.setitem(
        sys.modules, "hefesto_dualsense4unix.daemon.launch_env", _ModuloSemMarker()
    )


@pytest.mark.usefixtures("_sem_foto_herdada")
@pytest.mark.parametrize("appid", _APPIDS)
def test_o_avaliador_segura_a_steam_mas_nao_e_jogo(
    monkeypatch: pytest.MonkeyPatch, appid: int
) -> None:
    _instalar_proc(monkeypatch, {"100": _AVALIADOR.format(appid=appid)})

    assert slo.steam_game_running_appid() is None
    assert slo.steam_game_running() is True


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_o_token_so_vale_nos_argumentos_do_reaper() -> None:
    jogo_com_o_token = _JOGO.format(appid=9931993) + "Install=1 "
    assert slo.e_avaliador_do_install_script(_AVALIADOR.format(appid=9931993))
    assert not slo.e_avaliador_do_install_script(jogo_com_o_token)
    assert not slo.e_avaliador_do_install_script(_JOGO.format(appid=9931993))
    assert not slo.e_avaliador_do_install_script("pgrep -f SteamLaunch AppId= Install=1")


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_o_jogo_de_verdade_continua_sendo_jogo(monkeypatch: pytest.MonkeyPatch) -> None:
    _instalar_proc(monkeypatch, {"100": _JOGO.format(appid=9931993)})

    assert slo.steam_game_running_appid() == 9931993
    assert slo.steam_game_running() is True


@pytest.mark.usefixtures("_sem_foto_herdada")
@pytest.mark.parametrize(
    "mapa",
    [
        {"100": _AVALIADOR.format(appid=9931993), "200": _JOGO.format(appid=9984708)},
        {"100": _JOGO.format(appid=9984708), "200": _AVALIADOR.format(appid=9931993)},
    ],
    ids=["avaliador-com-pid-menor", "avaliador-com-pid-maior"],
)
def test_o_avaliador_nao_esconde_o_jogo_que_convive_com_ele(
    monkeypatch: pytest.MonkeyPatch, mapa: dict[str, str]
) -> None:
    _instalar_proc(monkeypatch, mapa)

    assert slo.steam_game_running_appid() == 9984708


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_a_foto_do_avaliador_nao_esconde_o_jogo_que_nasce_depois(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mapa = {"100": _AVALIADOR.format(appid=9931993)}
    _instalar_proc(monkeypatch, mapa)
    assert slo.steam_game_running_appid() is None

    mapa["200"] = _JOGO.format(appid=9931993)

    assert slo.steam_game_running_appid() == 9931993


APPID = 9931993


EPOCH = 1000


class _DaemonFalso:
    def __init__(self, *, authority: str) -> None:
        self.aplicados: list[tuple[Any, Any, str]] = []
        self.config = SimpleNamespace(gamepad_emulation_enabled=True, gamepad_flavor="xbox")
        self._gamepad_device = SimpleNamespace(backend="uhid", flavor="xbox")
        self._coop_manager = None
        self.controller = SimpleNamespace()
        self.display_authority = authority

    def is_native_mode(self) -> bool:
        return False

    def apply_profile_mode(
        self, mode: Any, *, profile: Any = None, origin: str = "autoswitch"
    ) -> str:
        self.aplicados.append((mode, profile, origin))
        if getattr(mode, "kind", None) == "gamepad":
            self.config.gamepad_flavor = mode.gamepad_flavor
            self._gamepad_device = SimpleNamespace(
                backend="uhid", flavor=mode.gamepad_flavor
            )
        return "aplicado"


def _autoridade_do_tique(monkeypatch: pytest.MonkeyPatch, cmdline: str) -> str:
    with monkeypatch.context() as m:
        _instalar_proc(m, {"100": cmdline})
        appid = slo.steam_game_running_appid()
    bruto = classify(
        window_healthy=True,
        window_class_current=None,
        window_seen_age=None,
        profile_rule_match=False,
        marker=None,
        marker_pid_alive=False,
        exit_marker=None,
        session_open=True,
        now=float(EPOCH),
        appid_de_jogo_vivo=appid,
    )
    return GameSignal().evaluate(bruto, session_open=True)


def _armar(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, autoridade: str) -> tuple[
    dict[str, Any] | None, list[str], _DaemonFalso
]:
    monkeypatch.setattr(le, "launch_env_dir", lambda ensure=False: tmp_path)
    monkeypatch.setattr(le, "materialize_launch_env", lambda daemon: None)
    monkeypatch.setattr(le, "steam_input_appids", lambda path=None: set())
    perfil = Profile(
        name="jogo-com-install-script",
        match=MatchCriteria(window_class=[f"steam_app_{APPID}"]),
        priority=80,
    )
    monkeypatch.setattr(le, "_steam_profiles", lambda d: [(APPID, perfil)])
    (tmp_path / "last_run").write_text(
        f"appid={APPID}\nepoch={EPOCH}\npid=1\n", encoding="utf-8"
    )
    motivos: list[str] = []
    comecar_de_verdade = pt.comecar

    def _comecar_espiado(*args: Any, **kwargs: Any) -> Any:
        comeco = comecar_de_verdade(*args, **kwargs)
        motivos.append(comeco.motivo)
        return comeco

    monkeypatch.setattr(pt, "comecar", _comecar_espiado)
    daemon = _DaemonFalso(authority=autoridade)
    resultado = le.arm_launch_profile(daemon, base_dir=tmp_path, now=EPOCH + 1.0)
    return resultado, motivos, daemon


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_com_o_avaliador_vivo_o_lancamento_arma_o_primeiro_degrau(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    autoridade = _autoridade_do_tique(monkeypatch, _AVALIADOR.format(appid=APPID))

    resultado, motivos, daemon = _armar(monkeypatch, tmp_path, autoridade)

    assert motivos == [pt.COMECO_PRIMEIRO_DEGRAU]
    assert autoridade != "game"
    assert resultado is not None
    assert resultado["escada"] == pt.COMECO_PRIMEIRO_DEGRAU
    assert resultado["armado"] is True
    assert [m.gamepad_flavor for m, _p, _o in daemon.aplicados] == ["dualsense"]


@pytest.mark.usefixtures("_sem_foto_herdada")
def test_contraprova_com_o_jogo_vivo_o_lancamento_nao_arma(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    autoridade = _autoridade_do_tique(monkeypatch, _JOGO.format(appid=APPID))
    assert autoridade == "game"

    resultado, motivos, daemon = _armar(monkeypatch, tmp_path, autoridade)

    assert motivos == [pt.COMECO_JOGO_VIVO]
    assert resultado is not None
    assert resultado["armado"] is False
    assert daemon.aplicados == []


def _processo(
    proc: Path, pid: int, *argv: str, exe: str = "", comm: str = "", ppid: int = 1
) -> None:
    pasta = proc / str(pid)
    pasta.mkdir(parents=True)
    (pasta / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
    (pasta / "comm").write_text((comm or "x") + "\n", encoding="utf-8")
    (pasta / "stat").write_text(
        f"{pid} ({comm or 'x'}) S {ppid} 0 0 0\n", encoding="utf-8"
    )
    if exe:
        os.symlink(exe, pasta / "exe")


def _janela(app_id: str = "jogo.exe") -> WindowInfo:
    return WindowInfo(wm_class=app_id, pid=0, app_id=app_id, title="Jogo", exe_basename="")


@pytest.fixture
def proc(tmp_path: Path) -> Path:
    raiz = tmp_path / "proc"
    raiz.mkdir()
    _processo(raiz, 50, "/usr/bin/python3", "proton", "waitforexitandrun",
              "/jogos/jogo.exe", exe="/usr/bin/python3.12")
    _processo(raiz, 60, "wineserver", "-p", exe="/opt/ge/files/bin/wineserver",
              comm="wineserver")
    _processo(raiz, 70, "Z:\\jogos\\jogo.exe", exe="/opt/ge/files/bin/wine64-preloader",
              comm="jogo.exe", ppid=50)
    return raiz


def test_o_app_id_exe_acha_o_perfil_pelo_processo(proc: Path) -> None:
    info = ExeDoWine(proc).completar(_janela())
    assert (info.pid, info.exe_basename) == (70, "jogo.exe")
    perfil = MatchCriteria(process_name=["Jogo.EXE"])
    assert perfil.matches(info.as_dict())
    assert not perfil.matches(_janela().as_dict())


def test_a_janela_que_nao_e_exe_passa_como_veio(proc: Path) -> None:
    for app_id in ("google-chrome", "jogo.exe.desktop", ".exe", ""):
        info = _janela(app_id)
        assert ExeDoWine(proc).completar(info) is info


def test_quem_so_cita_o_exe_nao_e_o_jogo(proc: Path) -> None:
    os.unlink(proc / "70" / "exe")
    os.symlink("/usr/bin/python3.12", proc / "70" / "exe")
    info = _janela()
    assert ExeDoWine(proc).completar(info) is info


def test_filho_do_wineserver_conta_mesmo_sem_o_carregador_no_nome(proc: Path) -> None:
    os.unlink(proc / "70" / "exe")
    os.symlink("/opt/outro/loader", proc / "70" / "exe")
    (proc / "70" / "stat").write_text("70 (jogo.exe) S 60 0 0\n", encoding="utf-8")
    assert ExeDoWine(proc).completar(_janela()).pid == 70


def test_o_nome_do_processo_com_parentese_nao_quebra_a_arvore(proc: Path) -> None:
    os.unlink(proc / "70" / "exe")
    os.symlink("/opt/outro/loader", proc / "70" / "exe")
    (proc / "70" / "stat").write_text("70 (jogo) x.exe) S 60 0 0\n", encoding="utf-8")
    assert ExeDoWine(proc).completar(_janela()).pid == 70


def test_o_pid_achado_fica_guardado_e_cai_quando_o_processo_sai(proc: Path) -> None:
    detector = ExeDoWine(proc)
    assert detector.completar(_janela()).pid == 70
    os.rename(proc / "70", proc / "71")
    (proc / "71" / "stat").write_text("71 (jogo.exe) S 1 0 0\n", encoding="utf-8")
    assert detector.completar(_janela()).pid == 71


def test_o_nao_achei_espera_antes_de_varrer_de_novo(tmp_path: Path) -> None:
    vazio = tmp_path / "proc"
    vazio.mkdir()
    agora = [100.0]
    detector = ExeDoWine(vazio, relogio=lambda: agora[0])
    assert detector.completar(_janela()).exe_basename == ""
    _processo(vazio, 9, "Z:\\jogo.exe", exe="/x/wine64-preloader", comm="jogo.exe")
    agora[0] = 100.5
    assert detector.completar(_janela()).exe_basename == ""
    agora[0] = 103.0
    assert detector.completar(_janela()).exe_basename == "jogo.exe"


def test_a_cascata_entrega_o_exe_do_jogo(proc: Path) -> None:
    class _Compositor:
        available = True

        def get_active_window_info(self) -> WindowInfo:
            return _janela()

    cascata = window_detect._WaylandCascadeBackend()
    cascata._cosmic = _Compositor()  # type: ignore[assignment]
    cascata._exe_do_wine = ExeDoWine(proc)
    leitura = window_detect.WindowReaderDiag(cascata)()
    assert leitura["exe_basename"] == "jogo.exe"
    assert leitura["pid"] == 70
    assert leitura["wm_class"] == "jogo.exe"


class _FakeProperty:
    def __init__(self, value: list[int]) -> None:
        self.value = value


class _FakeGameWin:
    def get_wm_class(self) -> tuple[str, str]:
        return ("ficticio07", "steam_app_9931993")

    def get_wm_name(self) -> str:
        return "Jogo Fictício 07"

    def get_full_property(self, atom: int, _type: int) -> _FakeProperty:
        return _FakeProperty([4242])


class _FakeRoot:
    def get_full_property(self, atom: int, _type: int) -> _FakeProperty:
        return _FakeProperty([0x1200007])


class _FakeScreen:
    root = _FakeRoot()


class _FakeFocusReply:
    def __init__(self, focus: object) -> None:
        self.focus = focus


class _FakeWindowHandle:
    def __init__(self, wid: int) -> None:
        self.id = wid


class _FakeXDisplay:
    def __init__(self, focus: object) -> None:
        self._focus = focus

    def screen(self) -> _FakeScreen:
        return _FakeScreen()

    def intern_atom(self, name: str) -> int:
        return 1

    def create_resource_object(self, kind: str, wid: int) -> _FakeGameWin:
        assert wid == 0x1200007
        return _FakeGameWin()

    def get_input_focus(self) -> _FakeFocusReply:
        return _FakeFocusReply(self._focus)


def _xlib_backend_with(display: _FakeXDisplay) -> xlib.XlibBackend:
    backend = xlib.XlibBackend()
    backend._display = display
    backend._connected = True
    backend._init_attempted = True
    return backend


def test_focus_gate_focus_zero_int_retorna_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(xlib, "_exe_basename_from_pid", lambda pid: "ficticio07-bin")
    backend = _xlib_backend_with(_FakeXDisplay(focus=0))
    assert backend.get_active_window_info() is None


def test_focus_gate_focus_zero_como_objeto_window_retorna_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(xlib, "_exe_basename_from_pid", lambda pid: "ficticio07-bin")
    backend = _xlib_backend_with(_FakeXDisplay(focus=_FakeWindowHandle(0)))
    assert backend.get_active_window_info() is None


def test_focus_gate_pointer_root_retorna_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(xlib, "_exe_basename_from_pid", lambda pid: "ficticio07-bin")
    backend = _xlib_backend_with(_FakeXDisplay(focus=1))
    assert backend.get_active_window_info() is None


def test_focus_valido_mantem_comportamento_atual(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(xlib, "_exe_basename_from_pid", lambda pid: "ficticio07-bin")
    backend = _xlib_backend_with(
        _FakeXDisplay(focus=_FakeWindowHandle(0x1200007))
    )
    info = backend.get_active_window_info()
    assert info is not None
    assert info.wm_class == "steam_app_9931993"
    assert info.title == "Jogo Fictício 07"
    assert info.pid == 4242
    assert info.exe_basename == "ficticio07-bin"


def test_focus_gate_loga_uma_vez_por_episodio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(xlib, "_exe_basename_from_pid", lambda pid: "ficticio07-bin")
    eventos: list[str] = []
    monkeypatch.setattr(
        xlib.logger,
        "info",
        lambda evt, **kw: eventos.append(evt),
    )

    backend = _xlib_backend_with(_FakeXDisplay(focus=0))
    for _ in range(4):
        backend.get_active_window_info()
    backend._display = _FakeXDisplay(focus=_FakeWindowHandle(0x1200007))
    backend.get_active_window_info()
    backend._display = _FakeXDisplay(focus=0)
    backend.get_active_window_info()

    assert eventos.count("x11_focus_gate_no_x_focus") == 2


class _DisplayMorto:
    def __init__(self, exc: Exception | None = None) -> None:
        from Xlib.error import ConnectionClosedError

        self._exc = exc or ConnectionClosedError("server")
        self.fechado = False

    def get_input_focus(self) -> Any:
        raise self._exc

    def close(self) -> None:
        self.fechado = True


def test_conexao_morta_derruba_o_display_na_primeira_falha(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    backend = _xlib_backend_with(_FakeXDisplay(focus=0))
    morto = _DisplayMorto()
    backend._display = morto

    assert backend.get_active_window_info() is None
    assert backend._connected is False
    assert backend._init_attempted is False
    assert backend._display is None
    assert morto.fechado is True


def test_erro_pontual_nao_custa_a_conexao_viva() -> None:
    backend = _xlib_backend_with(_FakeXDisplay(focus=0))
    backend._display = _DisplayMorto(exc=RuntimeError("BadWindow pontual"))

    assert backend.get_active_window_info() is None
    assert backend._connected is True
    assert backend._init_attempted is True


def test_falhas_consecutivas_derrubam_o_display() -> None:
    backend = _xlib_backend_with(_FakeXDisplay(focus=0))
    backend._display = _DisplayMorto(exc=RuntimeError("erro estranho"))

    for _ in range(xlib._MAX_QUERY_FAILURES):
        assert backend.get_active_window_info() is None

    assert backend._connected is False
    assert backend._init_attempted is False


def test_leitura_util_zera_o_contador_de_falhas() -> None:
    backend = _xlib_backend_with(_FakeXDisplay(focus=_FakeWindowHandle(0x1200007)))
    vivo = backend._display

    for _ in range(xlib._MAX_QUERY_FAILURES - 1):
        backend._display = _DisplayMorto(exc=RuntimeError("pontual"))
        assert backend.get_active_window_info() is None
        backend._display = vivo
        assert backend.get_active_window_info() is not None

    assert backend._connected is True
    assert backend._query_failures == 0


def test_apos_o_drop_uma_conexao_nova_volta_a_ler(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(xlib, "_exe_basename_from_pid", lambda pid: "ficticio07-bin")
    monkeypatch.setenv("DISPLAY", ":1")
    backend = _xlib_backend_with(_FakeXDisplay(focus=0))
    backend._display = _DisplayMorto()
    assert backend.get_active_window_info() is None

    import Xlib.display as _xdisplay

    monkeypatch.setattr(
        _xdisplay,
        "Display",
        lambda *a, **kw: _FakeXDisplay(focus=_FakeWindowHandle(0x1200007)),
    )
    info = backend.get_active_window_info()
    assert info is not None
    assert info.wm_class == "steam_app_9931993"


def test_reconexao_falhada_respeita_o_backoff(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DISPLAY", ":1")
    backend = _xlib_backend_with(_FakeXDisplay(focus=0))
    backend._display = _DisplayMorto()
    assert backend.get_active_window_info() is None

    tentativas: list[bool] = []

    def _connect_falha(*a: Any, **kw: Any) -> Any:
        tentativas.append(True)
        raise OSError("X ainda fora do ar")

    import Xlib.display as _xdisplay

    monkeypatch.setattr(_xdisplay, "Display", _connect_falha)
    for _ in range(5):
        assert backend.get_active_window_info() is None

    assert len(tentativas) == 1


def test_log_de_reconexao_e_um_por_episodio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DISPLAY", ":1")
    eventos: list[str] = []
    monkeypatch.setattr(
        xlib.logger, "info", lambda evt, **kw: eventos.append(evt)
    )
    backend = _xlib_backend_with(_FakeXDisplay(focus=0))

    import Xlib.display as _xdisplay

    def _connect_falha(*a: Any, **kw: Any) -> Any:
        raise OSError("X fora do ar")

    monkeypatch.setattr(_xdisplay, "Display", _connect_falha)
    backend._display = _DisplayMorto()
    backend.get_active_window_info()
    backend.get_active_window_info()

    assert eventos.count("x11_reconnect_attempt") == 1


FOCO_MEDIDO = 35651599


NET_ACTIVE_MEDIDO = 44040223


ROOT_ID = 0x1


class _FakeXWin:
    def __init__(
        self,
        wid: int,
        *,
        wm_class: tuple[str, str] | None = None,
        parent: Any = None,
        title: str = "",
        pid: int = 0,
    ) -> None:
        self.id = wid
        self._wm_class = wm_class
        self._parent = parent
        self._title = title
        self._pid = pid

    def get_wm_class(self) -> tuple[str, str] | None:
        return self._wm_class

    def get_wm_name(self) -> str:
        return self._title

    def get_full_property(self, atom: int, _type: int) -> _FakeProperty | None:
        return _FakeProperty([self._pid]) if self._pid else None

    def query_tree(self) -> Any:
        return types.SimpleNamespace(parent=self._parent)


class _FakeRootWin(_FakeXWin):
    def __init__(self, net_active: int) -> None:
        super().__init__(ROOT_ID)
        self._net_active = net_active

    def get_full_property(self, atom: int, _type: int) -> _FakeProperty | None:
        return _FakeProperty([self._net_active]) if self._net_active else None


class _FakeArvoreDisplay:
    def __init__(self, *, foco: int, janelas: dict[int, _FakeXWin], net_active: int):
        self._foco = foco
        self._janelas = janelas
        self._root = _FakeRootWin(net_active)
        self._janelas.setdefault(ROOT_ID, self._root)

    def screen(self) -> Any:
        return types.SimpleNamespace(root=self._root)

    def intern_atom(self, name: str) -> int:
        return 1

    def create_resource_object(self, kind: str, wid: int) -> _FakeXWin:
        return self._janelas[wid]

    def get_input_focus(self) -> _FakeFocusReply:
        return _FakeFocusReply(_FakeWindowHandle(self._foco))


def _backend_arvore(display: _FakeArvoreDisplay) -> xlib.XlibBackend:
    backend = xlib.XlibBackend()
    backend._display = display
    backend._connected = True
    backend._init_attempted = True
    return backend


def test_foco_em_filha_sobe_ate_o_top_level(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(xlib, "_exe_basename_from_pid", lambda pid: "mmj-bin")
    topo = _FakeXWin(
        0x400001,
        wm_class=("mmj", "steam_app_9942223"),
        title="Jogo Fictício 11",
        pid=4242,
    )
    frame = _FakeXWin(0x400002, parent=topo)
    filha = _FakeXWin(0x400003, parent=frame)
    display = _FakeArvoreDisplay(
        foco=filha.id,
        janelas={w.id: w for w in (topo, frame, filha)},
        net_active=topo.id,
    )
    topo._parent = display._root

    info = _backend_arvore(display).get_active_window_info()

    assert info is not None
    assert info.wm_class == "steam_app_9942223"
    assert info.title == "Jogo Fictício 11"
    assert info.pid == 4242
    assert info.exe_basename == "mmj-bin"


def test_desacordo_medido_ao_vivo_retorna_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(xlib, "_exe_basename_from_pid", lambda pid: "python3")
    gui = _FakeXWin(
        FOCO_MEDIDO, wm_class=("main.py", "Main.py"), title="Hefesto", pid=7
    )
    steam = _FakeXWin(NET_ACTIVE_MEDIDO, wm_class=("steam", "steam"), title="Steam")
    display = _FakeArvoreDisplay(
        foco=gui.id,
        janelas={gui.id: gui, steam.id: steam},
        net_active=steam.id,
    )

    assert _backend_arvore(display).get_active_window_info() is None


def test_foco_sem_top_level_na_arvore_retorna_none(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(xlib, "_exe_basename_from_pid", lambda pid: "x")
    orfa = _FakeXWin(0x500001, parent=None)
    display = _FakeArvoreDisplay(
        foco=orfa.id, janelas={orfa.id: orfa}, net_active=0x400001
    )

    assert _backend_arvore(display).get_active_window_info() is None


def test_net_active_ausente_retorna_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(xlib, "_exe_basename_from_pid", lambda pid: "x")
    topo = _FakeXWin(0x600001, wm_class=("a", "steam_app_9931993"))
    display = _FakeArvoreDisplay(
        foco=topo.id, janelas={topo.id: topo}, net_active=0
    )

    assert _backend_arvore(display).get_active_window_info() is None


def test_subida_para_na_raiz(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(xlib, "_exe_basename_from_pid", lambda pid: "x")
    filha = _FakeXWin(0x700001)
    display = _FakeArvoreDisplay(
        foco=filha.id, janelas={filha.id: filha}, net_active=0x700001
    )
    filha._parent = display._root

    assert _backend_arvore(display).get_active_window_info() is None


def test_profundidade_maxima_barra_arvore_patologica(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(xlib, "_exe_basename_from_pid", lambda pid: "x")
    a = _FakeXWin(0x800001)
    b = _FakeXWin(0x800002, parent=a)
    a._parent = b
    display = _FakeArvoreDisplay(
        foco=a.id, janelas={a.id: a, b.id: b}, net_active=0x800001
    )

    assert _backend_arvore(display).get_active_window_info() is None


def test_log_do_desacordo_uma_vez_por_episodio(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(xlib, "_exe_basename_from_pid", lambda pid: "x")
    eventos: list[str] = []
    monkeypatch.setattr(xlib.logger, "info", lambda evt, **kw: eventos.append(evt))

    gui = _FakeXWin(FOCO_MEDIDO, wm_class=("main.py", "Main.py"))
    steam = _FakeXWin(NET_ACTIVE_MEDIDO, wm_class=("steam", "steam"))
    janelas = {gui.id: gui, steam.id: steam}
    discorda = _FakeArvoreDisplay(foco=gui.id, janelas=dict(janelas), net_active=steam.id)
    concorda = _FakeArvoreDisplay(
        foco=steam.id, janelas=dict(janelas), net_active=steam.id
    )

    backend = _backend_arvore(discorda)
    for _ in range(4):
        backend.get_active_window_info()
    backend._display = concorda
    assert backend.get_active_window_info() is not None
    backend._display = discorda
    backend.get_active_window_info()

    assert eventos.count("x11_foco_discorda_do_net_active") == 2


class TestDetectWindowBackendX11:
    def test_retorna_xlib_backend(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("DISPLAY", ":0")
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
        backend = detect_window_backend()
        assert isinstance(backend, XlibBackend)

    def test_tipo_correto(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("DISPLAY", ":99")
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
        backend = detect_window_backend()
        assert type(backend).__name__ == "XlibBackend"


class TestDetectWindowBackendWayland:
    def test_retorna_wayland_cascade_backend(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        backend = detect_window_backend()
        assert type(backend).__name__ == "_WaylandCascadeBackend"

    def test_cascade_compoe_cosmic_e_wlrctl(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        backend = detect_window_backend()
        assert type(backend._cosmic).__name__ == "CosmicToplevelBackend"  # type: ignore[attr-defined]
        assert type(backend._wlrctl).__name__ == "WlrctlBackend"  # type: ignore[attr-defined]
        assert not hasattr(backend, "_portal")

    def test_nao_e_xlib(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
        backend = detect_window_backend()
        assert not isinstance(backend, XlibBackend)

    def test_nao_e_null(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        backend = detect_window_backend()
        assert not isinstance(backend, NullBackend)

    def test_cascade_usa_cosmic_se_respondeu(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from unittest.mock import MagicMock

        from hefesto_dualsense4unix.integrations.window_backends.base import WindowInfo

        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        backend = detect_window_backend()

        cosmic_info = WindowInfo(wm_class="from_cosmic", app_id="from_cosmic")
        backend._cosmic.get_active_window_info = MagicMock(return_value=cosmic_info)  # type: ignore[attr-defined]
        wlrctl_spy = MagicMock()
        backend._wlrctl.get_active_window_info = wlrctl_spy  # type: ignore[attr-defined]

        info = backend.get_active_window_info()
        assert info is cosmic_info
        wlrctl_spy.assert_not_called()

    def test_cascade_cai_para_wlrctl_se_cosmic_falha(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from unittest.mock import MagicMock

        from hefesto_dualsense4unix.integrations.window_backends.base import WindowInfo

        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        backend = detect_window_backend()

        wlr_info = WindowInfo(wm_class="from_wlrctl", app_id="from_wlrctl")
        backend._cosmic.get_active_window_info = MagicMock(return_value=None)  # type: ignore[attr-defined]
        backend._wlrctl.get_active_window_info = MagicMock(return_value=wlr_info)  # type: ignore[attr-defined]

        info = backend.get_active_window_info()
        assert info is wlr_info

    def test_cascade_retorna_none_se_ambos_falham(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from unittest.mock import MagicMock

        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        backend = detect_window_backend()

        backend._cosmic.get_active_window_info = MagicMock(return_value=None)  # type: ignore[attr-defined]
        backend._wlrctl.get_active_window_info = MagicMock(return_value=None)  # type: ignore[attr-defined]

        info = backend.get_active_window_info()
        assert info is None


class TestDetectWindowBackendXWayland:
    def test_retorna_o_composto_em_xwayland(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("DISPLAY", ":0")
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        backend = detect_window_backend()
        assert type(backend).__name__ == "_XlibComCosmicBackend"

    def test_o_xlib_continua_sendo_o_de_dentro(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("DISPLAY", ":0")
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        backend = detect_window_backend()
        assert isinstance(backend.xlib, XlibBackend)  # type: ignore[union-attr]
        assert backend.backend_name == "xlib"  # type: ignore[union-attr]

    def test_nao_usa_a_cascata_sozinha_em_xwayland(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("DISPLAY", ":1")
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        backend = detect_window_backend()
        assert type(backend).__name__ != "_WaylandCascadeBackend"


class TestDetectWindowBackendNenhum:
    def test_retorna_null_backend(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
        backend = detect_window_backend()
        assert isinstance(backend, NullBackend)

    def test_null_retorna_none(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
        backend = detect_window_backend()
        assert backend.get_active_window_info() is None

    def test_get_active_window_info_legado_sem_display(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
        info = get_active_window_info()
        assert isinstance(info, dict)
        assert info["wm_class"] == "unknown"
        assert "wm_name" in info
        assert "pid" in info
        assert "exe_basename" in info


class TestNullBackendDireto:
    def test_get_active_window_info_retorna_none(self) -> None:
        backend = NullBackend()
        assert backend.get_active_window_info() is None


class TestWindowInfoAsDict:
    def test_as_dict_campos_completos(self) -> None:
        from hefesto_dualsense4unix.integrations.window_backends.base import WindowInfo

        info = WindowInfo(
            wm_class="Firefox",
            pid=1234,
            app_id="firefox",
            title="Mozilla Firefox",
            exe_basename="firefox-bin",
        )
        d = info.as_dict()
        assert d["wm_class"] == "Firefox"
        assert d["wm_name"] == "Mozilla Firefox"
        assert d["pid"] == 1234
        assert d["exe_basename"] == "firefox-bin"

    def test_as_dict_defaults(self) -> None:
        from hefesto_dualsense4unix.integrations.window_backends.base import WindowInfo

        info = WindowInfo()
        d = info.as_dict()
        assert d["wm_class"] == "unknown"
        assert d["pid"] == 0


def _sessao_wayland(monkeypatch: pytest.MonkeyPatch, desktop: str) -> None:
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", desktop)


class _PonteDeMentira:
    def __init__(self, resposta: tuple[str, str, int] | None) -> None:
        self.resposta = resposta
        self.chamadas = 0

    def janela_ativa(self, prazo_s: float) -> tuple[str, str, int]:
        self.chamadas += 1
        if self.resposta is None:
            raise OSError("o KWin não respondeu qual janela está ativa")
        return self.resposta

    def fechar(self) -> None:
        return None


class TestKdeEmWaylandSemDisplay:
    def test_a_cascata_traz_o_kwin_e_ele_esta_disponivel_no_kde(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _sessao_wayland(monkeypatch, "KDE")
        backend = detect_window_backend()
        assert type(backend._kwin).__name__ == "KWinBackend"  # type: ignore[attr-defined]
        assert backend._kwin.available is True  # type: ignore[attr-defined]
        for outro in (backend._cosmic, backend._wlrctl):  # type: ignore[attr-defined]
            monkeypatch.setattr(type(outro), "available", property(lambda _s: False))
        assert backend.backend_name == "kwin"  # type: ignore[attr-defined]

    def test_fora_do_kde_o_kwin_nao_conta_como_leitor(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _sessao_wayland(monkeypatch, "GNOME")
        backend = detect_window_backend()
        assert backend._kwin.available is False  # type: ignore[attr-defined]

    def test_a_cascata_le_a_janela_do_kwin_quando_cosmic_e_wlrctl_calam(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from unittest.mock import MagicMock

        _sessao_wayland(monkeypatch, "KDE")
        backend = detect_window_backend()
        backend._cosmic.get_active_window_info = MagicMock(return_value=None)  # type: ignore[attr-defined]
        backend._wlrctl.get_active_window_info = MagicMock(return_value=None)  # type: ignore[attr-defined]
        backend._kwin._ponte = _PonteDeMentira(("org.kde.dolphin", "Início", 4242))  # type: ignore[attr-defined]

        info = backend.get_active_window_info()

        assert info is not None
        assert info.wm_class == "org.kde.dolphin"
        assert info.title == "Início"
        assert info.pid == 4242
        assert backend.backend_name == "kwin"  # type: ignore[attr-defined]

    def test_o_kwin_mudo_recua_com_teto_em_vez_de_perguntar_a_cada_tique(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from hefesto_dualsense4unix.integrations.window_backends import kwin_toplevel

        _sessao_wayland(monkeypatch, "KDE")
        ponte = _PonteDeMentira(None)
        agora = [100.0]
        backend = kwin_toplevel.KWinBackend(ponte=ponte, relogio=lambda: agora[0])

        for _ in range(120):
            assert backend.get_active_window_info() is None
            agora[0] += 0.5

        assert 0 < ponte.chamadas <= 8

    def test_o_kwin_que_volta_a_responder_zera_o_recuo(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from hefesto_dualsense4unix.integrations.window_backends import kwin_toplevel

        _sessao_wayland(monkeypatch, "KDE")
        ponte = _PonteDeMentira(None)
        agora = [0.0]
        backend = kwin_toplevel.KWinBackend(ponte=ponte, relogio=lambda: agora[0])
        backend.get_active_window_info()
        agora[0] = 10.0
        ponte.resposta = ("kitty", "kitty", 7)

        info = backend.get_active_window_info()

        assert info is not None and info.wm_class == "kitty"
        assert backend._falhas_seguidas == 0

    def test_o_script_e_o_mesmo_no_plasma_5_e_6_e_chama_de_volta_o_nome_unico(self) -> None:
        from hefesto_dualsense4unix.integrations.window_backends import kwin_toplevel

        script = kwin_toplevel.script_da_janela_ativa(":1.77")

        assert "workspace.activeWindow" in script and "workspace.activeClient" in script
        assert 'callDBus(":1.77", "/hefesto", "org.hefesto.Janela", "Resultado"' in script
        assert "resourceClass" in script and "caption" in script and "pid" in script

    def test_a_resposta_do_kwin_vira_classe_titulo_e_pid(self) -> None:
        from hefesto_dualsense4unix.integrations.window_backends import kwin_toplevel

        assert kwin_toplevel._janela_do_corpo(("firefox", "Mozilla Firefox", 99.0)) == (
            "firefox", "Mozilla Firefox", 99)
        with pytest.raises(OSError):
            kwin_toplevel._janela_do_corpo(("só uma",))

    def test_sem_jeepney_o_kwin_se_desliga_calado(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from hefesto_dualsense4unix.integrations.window_backends import kwin_toplevel

        class _SemJeepney:
            def janela_ativa(self, prazo_s: float) -> tuple[str, str, int]:
                raise ImportError("jeepney")

            def fechar(self) -> None:
                return None

        _sessao_wayland(monkeypatch, "KDE")
        backend = kwin_toplevel.KWinBackend(ponte=_SemJeepney())

        assert backend.get_active_window_info() is None
        assert backend.available is False


class _KWinNoSoquete:
    def __init__(self, lado: Any, janela: tuple[str, str, int]) -> None:
        import threading

        self._lado = lado
        self._janela = janela
        self._serial = 1000
        self.recebidas: list[Any] = []
        self._fio = threading.Thread(target=self._servir, daemon=True)
        self._fio.start()

    def _enviar(self, mensagem: Any) -> None:
        self._serial += 1
        self._lado.sendall(mensagem.serialise(serial=self._serial))

    def _servir(self) -> None:
        from jeepney import DBusAddress, HeaderFields, new_method_call, new_method_return
        from jeepney.low_level import Parser

        leitor = Parser()
        while True:
            try:
                dados = self._lado.recv(4096)
            except OSError:
                return
            if not dados:
                return
            leitor.add_data(dados)
            while (mensagem := leitor.get_next_message()) is not None:
                membro = mensagem.header.fields.get(HeaderFields.member)
                if membro == "Hello":
                    self._enviar(new_method_return(mensagem, "s", (":1.99",)))
                    continue
                self.recebidas.append(mensagem)
                if membro == "loadScript":
                    self._enviar(new_method_return(mensagem, "i", (3,)))
                elif membro == "run":
                    volta = DBusAddress(
                        "/hefesto", bus_name=":1.99", interface="org.hefesto.Janela")
                    self._enviar(new_method_call(volta, "Resultado", "ssi", self._janela))
                    self._enviar(new_method_return(mensagem))
                else:
                    self._enviar(new_method_return(mensagem, "b", (True,)))


class TestAPonteDoKWin:
    def _ponte(
        self, monkeypatch: pytest.MonkeyPatch, pasta: Path, janela: tuple[str, str, int]
    ) -> tuple[Any, _KWinNoSoquete]:
        import socket

        from jeepney.io.blocking import DBusConnection

        from hefesto_dualsense4unix.integrations.window_backends import kwin_toplevel

        nosso, do_kwin = socket.socketpair()
        kwin = _KWinNoSoquete(do_kwin, janela)
        conexao = DBusConnection(nosso)
        monkeypatch.setattr("jeepney.io.blocking.open_dbus_connection", lambda bus: conexao)
        return kwin_toplevel.PonteJeepney(onde_escrever=pasta), kwin

    def test_a_chamada_de_volta_que_chega_antes_do_retorno_do_run_nao_se_perde(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        ponte, _kwin = self._ponte(monkeypatch, tmp_path, ("org.kde.dolphin", "Pasta", 77))
        try:
            assert ponte.janela_ativa(1.0) == ("org.kde.dolphin", "Pasta", 77)
            assert ponte.janela_ativa(1.0) == ("org.kde.dolphin", "Pasta", 77)
        finally:
            ponte.fechar()

    def test_toda_mensagem_ao_kwin_leva_a_bandeira_de_nao_ativar(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        from jeepney import MessageFlag

        ponte, kwin = self._ponte(monkeypatch, tmp_path, ("firefox", "Aba", 42))
        try:
            assert ponte.janela_ativa(1.0) == ("firefox", "Aba", 42)
        finally:
            ponte.fechar()

        assert len(kwin.recebidas) >= 4
        for mensagem in kwin.recebidas:
            assert mensagem.header.flags & MessageFlag.no_auto_start

    def test_o_kwin_fora_do_ar_vira_oserror_e_nao_um_numero_torto(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        from jeepney import new_error

        ponte, _kwin = self._ponte(monkeypatch, tmp_path, ("firefox", "Aba", 42))
        conexao = ponte._abrir()

        def _erro(mensagem: Any, timeout: float) -> Any:
            return new_error(mensagem, "org.freedesktop.DBus.Error.ServiceUnknown", "s", ("sem",))

        monkeypatch.setattr(conexao, "send_and_get_reply", _erro)
        with pytest.raises(OSError):
            ponte.janela_ativa(1.0)


class TestOScriptDoKWinNuncaCaiNoTmp:
    def _ponte_sem_pasta(
        self, monkeypatch: pytest.MonkeyPatch, pasta: Path | None
    ) -> Any:
        import socket

        from jeepney.io.blocking import DBusConnection

        from hefesto_dualsense4unix.integrations.window_backends import kwin_toplevel

        nosso, do_kwin = socket.socketpair()
        _KWinNoSoquete(do_kwin, ("firefox", "Aba", 42))
        conexao = DBusConnection(nosso)
        monkeypatch.setattr("jeepney.io.blocking.open_dbus_connection", lambda bus: conexao)
        return kwin_toplevel.PonteJeepney(onde_escrever=pasta)

    def test_sem_xdg_runtime_dir_o_script_vai_para_a_pasta_de_execucao_do_produto(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        from types import SimpleNamespace

        from hefesto_dualsense4unix.utils import xdg_paths

        execucao = tmp_path / "run" / "hefesto-dualsense4unix"
        monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
        monkeypatch.setattr(xdg_paths, "_DIRS", SimpleNamespace(
            user_runtime_dir=str(execucao), user_cache_dir=str(tmp_path / "cache")))
        ponte = self._ponte_sem_pasta(monkeypatch, None)
        try:
            assert ponte.janela_ativa(1.0) == ("firefox", "Aba", 42)
        finally:
            ponte.fechar()

        assert ponte._script == execucao / "kwin-janela-ativa.js"
        assert not str(ponte._script).startswith("/tmp/hefesto-dualsense4unix")
        assert ponte._script.stat().st_mode & 0o777 == 0o600

    def test_o_link_plantado_no_lugar_do_script_nao_escreve_no_alvo(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        pasta = tmp_path / "privada"
        pasta.mkdir(mode=0o700)
        alvo = tmp_path / "alvo.txt"
        alvo.write_text("intacto\n", encoding="utf-8")
        (pasta / "kwin-janela-ativa.js").symlink_to(alvo)
        ponte = self._ponte_sem_pasta(monkeypatch, pasta)
        try:
            assert ponte.janela_ativa(1.0) == ("firefox", "Aba", 42)
        finally:
            ponte.fechar()

        assert alvo.read_text(encoding="utf-8") == "intacto\n"
        assert not (pasta / "kwin-janela-ativa.js").is_symlink()

    @pytest.mark.parametrize("estrago", ["link", "aberta"])
    def test_a_pasta_que_nao_e_privada_recusa_o_script(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, estrago: str
    ) -> None:
        de_verdade = tmp_path / "de-verdade"
        de_verdade.mkdir(mode=0o700)
        pasta = tmp_path / "plantada"
        if estrago == "link":
            pasta.symlink_to(de_verdade)
        else:
            pasta.mkdir()
            pasta.chmod(0o777)
        ponte = self._ponte_sem_pasta(monkeypatch, pasta)

        with pytest.raises(OSError):
            ponte.janela_ativa(1.0)

        assert not (de_verdade / "kwin-janela-ativa.js").exists()
        assert not (pasta / "kwin-janela-ativa.js").exists()


class TestGnomeEmWaylandSemDisplay:
    def test_gnome_nao_tem_leitor_e_a_cascata_responde_sem_leitura(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from hefesto_dualsense4unix.integrations import window_detect

        _sessao_wayland(monkeypatch, "GNOME")
        backend = detect_window_backend()
        backend._cosmic.get_active_window_info = lambda: None  # type: ignore[attr-defined]
        backend._wlrctl.get_active_window_info = lambda: None  # type: ignore[attr-defined]

        assert backend.get_active_window_info() is None
        assert backend.last_failure_reason == window_detect.MOTIVO_CASCATA_SEM_LEITURA  # type: ignore[attr-defined]

    def test_a_frase_do_limite_diz_que_so_a_janela_xwayland_vale(self) -> None:
        from hefesto_dualsense4unix.integrations import window_detect

        frase = window_detect.sem_leitor_de_janela_nativa(
            {"WAYLAND_DISPLAY": "wayland-0", "XDG_CURRENT_DESKTOP": "GNOME"})

        assert "GNOME" in frase
        assert "só vale para janela XWayland" in frase

    @pytest.mark.parametrize("desktop", ["KDE", "COSMIC", "X-Cinnamon:COSMIC"])
    def test_cosmic_e_kde_tem_leitor_e_nao_dizem_limite(self, desktop: str) -> None:
        from hefesto_dualsense4unix.integrations import window_detect

        assert window_detect.sem_leitor_de_janela_nativa(
            {"WAYLAND_DISPLAY": "wayland-0", "XDG_CURRENT_DESKTOP": desktop}) == ""

    def test_x11_puro_nao_entra(self) -> None:
        from hefesto_dualsense4unix.integrations import window_detect

        assert window_detect.sem_leitor_de_janela_nativa(
            {"DISPLAY": ":0", "XDG_CURRENT_DESKTOP": "GNOME"}) == ""

    def test_wlroots_com_wlrctl_le_e_sem_ele_diz_que_falta(self) -> None:
        from hefesto_dualsense4unix.integrations import window_detect

        env = {"WAYLAND_DISPLAY": "wayland-1", "XDG_CURRENT_DESKTOP": "sway"}
        assert window_detect.sem_leitor_de_janela_nativa(env, tem_wlrctl=True) == ""
        sem = window_detect.sem_leitor_de_janela_nativa(env, tem_wlrctl=False)
        assert "falta o wlrctl" in sem and "XWayland" in sem

    def test_o_wlroots_sem_desktop_se_acha_pelo_soquete_do_compositor(self) -> None:
        from hefesto_dualsense4unix.integrations import window_detect

        sem = window_detect.sem_leitor_de_janela_nativa(
            {"WAYLAND_DISPLAY": "wayland-1", "SWAYSOCK": "/run/user/1000/sway.sock"},
            tem_wlrctl=False)
        assert "falta o wlrctl" in sem


class TestODoctorDizOLimiteDaJanelaNativa:
    def _blocos(self, monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, list[tuple[str, str]]]]:
        from hefesto_dualsense4unix.cli import cmd_doctor

        vistos: list[tuple[str, list[tuple[str, str]]]] = []
        monkeypatch.setattr(
            cmd_doctor, "_bloco",
            lambda titulo, linhas, **_k: vistos.append((titulo, list(linhas))))
        assert cmd_doctor._print_bloco_janela_nativa() == 0
        return vistos

    def test_no_gnome_a_linha_aparece(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _sessao_wayland(monkeypatch, "GNOME")

        vistos = self._blocos(monkeypatch)

        assert len(vistos) == 1
        tag, mensagem = vistos[0][1][0]
        assert tag == "[INFO]"
        assert "GNOME" in mensagem and "só vale para janela XWayland" in mensagem

    def test_no_kde_nao_ha_limite_a_dizer(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _sessao_wayland(monkeypatch, "KDE")

        assert self._blocos(monkeypatch) == []

    def test_o_bloco_esta_no_roteiro_do_doctor(self) -> None:
        from pathlib import Path

        fonte = (Path(__file__).resolve().parents[2]
                 / "src/hefesto_dualsense4unix/cli/cmd_doctor.py").read_text(encoding="utf-8")
        assert "_print_bloco_janela_nativa()" in fonte.split("def _rodar_o_doctor(")[1]


class TestWlrctlBackendInit:
    def test_bin_ausente_marca_unavailable(self) -> None:
        with patch(
            "hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel.shutil.which",
            return_value=None,
        ):
            backend = WlrctlBackend()
        assert backend._available is False

    def test_bin_presente_marca_available(self) -> None:
        with patch(
            "hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel.shutil.which",
            return_value="/usr/bin/wlrctl",
        ):
            backend = WlrctlBackend()
        assert backend._available is True

    def test_bin_ausente_get_info_retorna_none_sem_chamar_subprocess(self) -> None:
        with patch(
            "hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel.shutil.which",
            return_value=None,
        ):
            backend = WlrctlBackend()

        with patch(
            "hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel.subprocess.run"
        ) as mock_run:
            info = backend.get_active_window_info()
        assert info is None
        mock_run.assert_not_called()


def _make_backend_available() -> WlrctlBackend:
    with patch(
        "hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel.shutil.which",
        return_value="/usr/bin/wlrctl",
    ):
        return WlrctlBackend()


_RODAR = "hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel.subprocess.run"


_RELOGIO = "hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel._agora"


def _resultado(stdout: str, rc: int = 0, stderr: str = "") -> MagicMock:
    falso = MagicMock(spec=subprocess.CompletedProcess)
    falso.returncode = rc
    falso.stdout = stdout
    falso.stderr = stderr
    return falso


class TestWlrctlBackendParsing:
    def test_o_pedido_e_o_matchspec_de_estado_ativo_sem_json(self) -> None:
        backend = _make_backend_available()

        with patch(_RODAR, return_value=_resultado("firefox: Mozilla Firefox\n")) as rodar:
            backend.get_active_window_info()

        assert rodar.call_args.args[0] == ["wlrctl", "toplevel", "list", "state:active"]

    def test_caminho_feliz_retorna_window_info(self) -> None:
        backend = _make_backend_available()

        with patch(_RODAR, return_value=_resultado("firefox: Mozilla Firefox\n")):
            info = backend.get_active_window_info()

        assert isinstance(info, WindowInfo)
        assert info.wm_class == "firefox"
        assert info.app_id == "firefox"
        assert info.title == "Mozilla Firefox"
        assert info.pid == 0
        assert info.exe_basename == ""

    def test_o_titulo_pode_ter_dois_pontos_dentro(self) -> None:
        backend = _make_backend_available()

        with patch(_RODAR, return_value=_resultado("org.kde.dolphin: Início: /home/x\n")):
            info = backend.get_active_window_info()

        assert info is not None
        assert info.app_id == "org.kde.dolphin"
        assert info.title == "Início: /home/x"

    def test_so_a_primeira_linha_vale(self) -> None:
        backend = _make_backend_available()

        with patch(_RODAR, return_value=_resultado("steam: Steam\nkitty: kitty\n")):
            info = backend.get_active_window_info()

        assert info is not None and info.app_id == "steam"

    def test_o_json_de_antes_nao_e_a_saida_da_ferramenta(self) -> None:
        backend = _make_backend_available()

        with patch(_RODAR, return_value=_resultado('[{"app_id": "firefox", "title": "X"}]')):
            info = backend.get_active_window_info()

        assert info is None or info.app_id != "firefox"

    def test_stdout_vazio_retorna_none_sem_recuar(self) -> None:
        backend = _make_backend_available()

        with patch(_RODAR, return_value=_resultado("   \n  ")) as rodar:
            assert backend.get_active_window_info() is None
            assert backend.get_active_window_info() is None

        assert rodar.call_count == 2

    def test_sem_app_id_o_wm_class_e_unknown(self) -> None:
        backend = _make_backend_available()

        with patch(_RODAR, return_value=_resultado(": Sem nome\n")):
            info = backend.get_active_window_info()

        assert info is not None
        assert info.wm_class == "unknown"
        assert info.app_id == ""
        assert info.title == "Sem nome"


class TestWlrctlRecuaQuandoFalha:
    def test_em_falha_as_execucoes_caem_de_uma_a_cada_meio_segundo_para_o_teto(self) -> None:
        backend = _make_backend_available()
        agora = [1000.0]

        with patch(_RELOGIO, side_effect=lambda: agora[0]), patch(
            _RODAR, return_value=_resultado("", 2, "wlrctl: cannot connect to compositor")
        ) as rodar:
            for _ in range(120):
                backend.get_active_window_info()
                agora[0] += 0.5

        assert 0 < rodar.call_count <= 8

    def test_o_recuo_tem_teto(self) -> None:
        backend = _make_backend_available()
        agora = [0.0]

        with patch(_RELOGIO, side_effect=lambda: agora[0]), patch(
            _RODAR, return_value=_resultado("", 2)
        ):
            for _ in range(40):
                backend.get_active_window_info()
                agora[0] = backend._so_depois_de

        assert backend._so_depois_de - agora[0] == 0
        assert wlr_toplevel.RECUO_TETO_S == 30.0
        agora[0] -= 1
        assert backend._so_depois_de - agora[0] <= wlr_toplevel.RECUO_TETO_S

    def test_a_leitura_que_responde_zera_o_recuo(self) -> None:
        backend = _make_backend_available()
        agora = [0.0]

        with patch(_RELOGIO, side_effect=lambda: agora[0]):
            with patch(_RODAR, return_value=_resultado("", 2)):
                backend.get_active_window_info()
            assert backend._falhas_seguidas == 1
            agora[0] = backend._so_depois_de + 0.1
            with patch(_RODAR, return_value=_resultado("kitty: kitty\n")):
                info = backend.get_active_window_info()

        assert info is not None
        assert backend._falhas_seguidas == 0
        assert backend._so_depois_de == 0.0

    def test_tempo_esgotado_tambem_recua(self) -> None:
        backend = _make_backend_available()
        agora = [0.0]

        with patch(_RELOGIO, side_effect=lambda: agora[0]), patch(
            _RODAR, side_effect=subprocess.TimeoutExpired(cmd="wlrctl", timeout=1.0)
        ) as rodar:
            backend.get_active_window_info()
            agora[0] += 0.5
            backend.get_active_window_info()

        assert rodar.call_count == 1


class TestWlrctlBackendErrosSubprocess:
    def test_timeout_retorna_none(self) -> None:
        backend = _make_backend_available()
        with patch(
            "hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="wlrctl", timeout=1.0),
        ):
            info = backend.get_active_window_info()
        assert info is None

    def test_file_not_found_marca_indisponivel(self) -> None:
        backend = _make_backend_available()
        assert backend._available is True

        with patch(
            "hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel.subprocess.run",
            side_effect=FileNotFoundError,
        ):
            info = backend.get_active_window_info()

        assert info is None
        assert backend._available is False

    def test_returncode_nao_zero_retorna_none(self) -> None:
        backend = _make_backend_available()

        fake_result = MagicMock(spec=subprocess.CompletedProcess)
        fake_result.returncode = 2
        fake_result.stdout = ""
        fake_result.stderr = "wlrctl: cannot connect to compositor"

        with patch(
            "hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel.subprocess.run",
            return_value=fake_result,
        ):
            info = backend.get_active_window_info()
        assert info is None

    def test_oserror_retorna_none(self) -> None:
        backend = _make_backend_available()
        with patch(
            "hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel.subprocess.run",
            side_effect=OSError("dummy"),
        ):
            info = backend.get_active_window_info()
        assert info is None


class TestWlrctlProtocoloNaoSuportado:
    def _fake_result(self, rc: int) -> MagicMock:
        fake = MagicMock(spec=subprocess.CompletedProcess)
        fake.returncode = rc
        fake.stdout = ""
        fake.stderr = "Foreign Toplevel Management interface not found!"
        return fake

    @pytest.mark.parametrize("rc", [0, 1])
    def test_interface_not_found_marca_indisponivel(self, rc: int) -> None:
        backend = _make_backend_available()

        with patch(
            "hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel.subprocess.run",
            return_value=self._fake_result(rc),
        ):
            info = backend.get_active_window_info()

        assert info is None
        assert backend.available is False
        assert backend.protocol_unsupported is True

    def test_apos_deteccao_nao_chama_mais_subprocess(self) -> None:
        backend = _make_backend_available()

        with patch(
            "hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel.subprocess.run",
            return_value=self._fake_result(0),
        ) as mock_run:
            backend.get_active_window_info()
            backend.get_active_window_info()
            backend.get_active_window_info()

        assert mock_run.call_count == 1

    def test_stderr_generico_nao_marca_protocolo(self) -> None:
        backend = _make_backend_available()

        fake = MagicMock(spec=subprocess.CompletedProcess)
        fake.returncode = 2
        fake.stdout = ""
        fake.stderr = "wlrctl: cannot connect to compositor"

        with patch(
            "hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel.subprocess.run",
            return_value=fake,
        ):
            info = backend.get_active_window_info()

        assert info is None
        assert backend.available is True
        assert backend.protocol_unsupported is False

    def test_bin_ausente_nao_e_protocolo_nao_suportado(self) -> None:
        with patch(
            "hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel.shutil.which",
            return_value=None,
        ):
            backend = WlrctlBackend()
        assert backend.available is False
        assert backend.protocol_unsupported is False


@pytest.mark.parametrize(
    "saida,expected_wm_class",
    [
        ("code: main.py\n", "code"),
        ("Spotify: Spotify Premium\n", "Spotify"),
        (": X\n", "unknown"),
        ("kitty: kitty\n", "kitty"),
    ],
)
def test_parametrizado_app_id_variantes(saida: str, expected_wm_class: str) -> None:
    backend = _make_backend_available()

    with patch(_RODAR, return_value=_resultado(saida)):
        info = backend.get_active_window_info()

    assert info is not None
    assert info.wm_class == expected_wm_class


def _medida_do_nativo() -> Any:
    import importlib.util

    caminho = Path(__file__).resolve().parents[2] / "scripts" / "medir_o_dualsense_nativo.py"
    molde = importlib.util.spec_from_file_location("medir_o_dualsense_nativo", caminho)
    assert molde is not None and molde.loader is not None
    modulo = importlib.util.module_from_spec(molde)
    molde.loader.exec_module(modulo)
    return modulo


def _jogo_ficticio(raiz: Path, executavel: bytes, *, sdk: bool = False) -> Path:
    pasta = raiz / "Jogo Fictício" / "Binaries" / "Win64"
    pasta.mkdir(parents=True)
    (pasta / "Jogo-Ficticio.exe").write_bytes(b"MZ" + b"\0" * 64 + executavel + b"\0" * 64)
    if sdk:
        (pasta / "libScePad.dll").write_bytes(b"MZ")
    (raiz / "Jogo Fictício" / "_CommonRedist").mkdir()
    (raiz / "Jogo Fictício" / "_CommonRedist" / "Componente.exe").write_bytes(b"DualSense")
    (pasta / "CrashReportClient.exe").write_bytes(b"DualSense")
    return raiz / "Jogo Fictício"


@pytest.mark.parametrize(("executavel", "sdk", "indicios", "veredito"), [
    (b"", True, {"sdk_da_sony"}, "nativo_provavel"),
    ("Wireless Controller".encode("utf-16-le"), False, {"haptica_por_audio"}, "provavel"),
    (b"DualSense", False, {"nome_dualsense"}, "talvez"),
    (b"XInputGetState", False, set(), "sem_indicio"),
], ids=["sdk-da-sony", "haptica-por-audio-utf16", "so-o-nome", "nada"])
def test_a_medida_do_nativo_le_o_executavel_e_larga_o_redistribuivel(
        tmp_path: Path, executavel: bytes, sdk: bool, indicios: set[str], veredito: str) -> None:
    medida = _medida_do_nativo()
    pasta = _jogo_ficticio(tmp_path, executavel, sdk=sdk)
    assert medida.indicios_da_pasta(pasta) == indicios
    assert medida.veredito(medida.indicios_da_pasta(pasta)) == veredito


def test_a_agulha_partida_entre_dois_blocos_ainda_e_achada(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    medida = _medida_do_nativo()
    monkeypatch.setattr(medida, "BLOCO", 8)
    arquivo = tmp_path / "Jogo.exe"
    arquivo.write_bytes(b"0123" + b"libScePad" + b"4567")
    assert medida.achar_agulhas(arquivo, {"sdk_da_sony": (b"libScePad",)}) == {"sdk_da_sony"}


def test_a_medida_acha_os_jogos_pelas_bibliotecas_da_steam(tmp_path: Path) -> None:
    medida = _medida_do_nativo()
    steam = tmp_path / ".local" / "share" / "Steam"
    outra = tmp_path / "Biblioteca Fictícia"
    for raiz in (steam, outra):
        (raiz / "steamapps" / "common").mkdir(parents=True)
    (steam / "steamapps" / "libraryfolders.vdf").write_text(
        f'"libraryfolders"\n{{\n\t"0"\n\t{{\n\t\t"path"\t\t"{steam}"\n\t}}\n'
        f'\t"1"\n\t{{\n\t\t"path"\t\t"{outra}"\n\t}}\n}}\n', encoding="utf-8")
    (outra / "steamapps" / "appmanifest_9912345.acf").write_text(
        '"AppState"\n{\n\t"appid"\t\t"9912345"\n\t"name"\t\t"Jogo Fictício"\n'
        '\t"installdir"\t\t"Jogo Fictício"\n}\n', encoding="utf-8")
    _jogo_ficticio(outra / "steamapps" / "common", b"", sdk=True)
    achados = list(medida.jogos(medida.bibliotecas(medida.raizes_da_steam(tmp_path))))
    assert [(appid, nome) for appid, nome, _ in achados] == [("9912345", "Jogo Fictício")]
