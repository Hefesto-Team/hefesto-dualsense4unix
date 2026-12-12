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
from hefesto_dualsense4unix.integrations.window_backends.cosmic_toplevel import (
    MOTIVO_NENHUMA_ATIVA,
    MOTIVO_SEM_PROTOCOLO,
    MOTIVO_SEM_SOQUETE,
    CosmicToplevelBackend,
)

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
