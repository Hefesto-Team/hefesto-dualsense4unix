"""Testes do FEAT-WINDOW-DETECT-DIAG-01 (diagnóstico do detector de janela)."""
from __future__ import annotations

import time
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems.autoswitch import _build_diag_window_reader
from hefesto_dualsense4unix.integrations import window_detect
from hefesto_dualsense4unix.integrations.window_backends.base import WindowInfo
from hefesto_dualsense4unix.integrations.window_detect import (
    WindowReaderDiag,
    build_window_reader,
)


class _FakeBackend:
    """Backend fake com nome declarado e resposta fixa."""

    def __init__(self, info: WindowInfo | None, name: str = "fake") -> None:
        self._info = info
        self.backend_name = name
        self.calls = 0

    def get_active_window_info(self) -> WindowInfo | None:
        self.calls += 1
        return self._info


class _AnonBackend:
    """Backend fake SEM atributo backend_name (cai no nome da classe)."""

    def get_active_window_info(self) -> WindowInfo | None:
        return None


class TestBackendNamePorCenarioDeEnv:
    """`build_window_reader().backend_name` por cenário de ambiente."""

    def test_x11_puro_reporta_xlib(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("DISPLAY", ":0")
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
        reader = build_window_reader()
        assert isinstance(reader, WindowReaderDiag)
        assert reader.backend_name == "xlib"

    def test_xwayland_reporta_xlib(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("DISPLAY", ":1")
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        assert build_window_reader().backend_name == "xlib"

    def test_wayland_puro_comeca_em_cosmic(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Sem leitura ainda, a cascata reporta o primeiro da fila."""
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        assert build_window_reader().backend_name == "cosmic"

    def test_headless_reporta_null(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
        assert build_window_reader().backend_name == "null"

    def test_backend_sem_nome_cai_no_nome_da_classe(self) -> None:
        reader = WindowReaderDiag(_AnonBackend())
        assert reader.backend_name == "_anonbackend"


class TestCascataBackendNameDinamico:
    """A cascata migra cosmic -> portal -> wlrctl -> null conforme desistem."""

    def _make_cascade(self, monkeypatch: pytest.MonkeyPatch) -> Any:
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        cascade = window_detect.detect_window_backend()
        cascade._cosmic._desligado_de_vez = True
        return cascade

    def test_cosmic_e_o_primeiro_da_fila(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Enquanto ele não desistiu, é dele o nome."""
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        cascade = window_detect.detect_window_backend()
        assert cascade.backend_name == "cosmic"

    def test_leitura_util_do_cosmic_muda_o_nome(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A cascata pergunta ao cosmic ANTES do portal."""
        from unittest.mock import MagicMock

        cascade = self._make_cascade(monkeypatch)
        cascade._cosmic._desligado_de_vez = False
        cascade._cosmic.get_active_window_info = MagicMock(
            return_value=WindowInfo(wm_class="spotify", app_id="spotify")
        )
        cascade._portal.get_active_window_info = MagicMock(
            return_value=WindowInfo(wm_class="nao-devia-ser-perguntado")
        )
        info = cascade.get_active_window_info()
        assert info is not None
        assert info.wm_class == "spotify"
        assert cascade.backend_name == "cosmic"
        cascade._portal.get_active_window_info.assert_not_called()

    def test_cosmic_desiste_e_o_portal_assume(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Num compositor que não é COSMIC, a fila anda sozinha."""
        cascade = self._make_cascade(monkeypatch)
        assert cascade.backend_name == "portal"

    def test_leitura_util_do_wlrctl_muda_o_nome(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from unittest.mock import MagicMock

        cascade = self._make_cascade(monkeypatch)
        cascade._portal.get_active_window_info = MagicMock(return_value=None)
        cascade._wlrctl.get_active_window_info = MagicMock(
            return_value=WindowInfo(wm_class="steam", app_id="steam")
        )
        cascade._wlrctl._available = True

        assert cascade.backend_name == "portal"
        info = cascade.get_active_window_info()
        assert info is not None
        assert cascade.backend_name == "wlrctl"

    def test_portal_desiste_e_wlrctl_disponivel_reporta_wlrctl(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        cascade = self._make_cascade(monkeypatch)
        cascade._portal._consecutive_failures = (
            cascade._portal._UNSUPPORTED_THRESHOLD
        )
        cascade._wlrctl._available = True
        assert cascade.backend_name == "wlrctl"

    def test_todos_indisponiveis_reporta_null(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        cascade = self._make_cascade(monkeypatch)
        cascade._portal._consecutive_failures = (
            cascade._portal._UNSUPPORTED_THRESHOLD
        )
        cascade._wlrctl._available = False
        assert cascade.backend_name == "null"

    def test_wlrctl_que_funcionava_e_sumiu_degrada_o_nome(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Última fonte útil era wlrctl, mas ele ficou indisponível -> null."""
        cascade = self._make_cascade(monkeypatch)
        cascade._last_source = "wlrctl"
        cascade._portal._consecutive_failures = (
            cascade._portal._UNSUPPORTED_THRESHOLD
        )
        cascade._wlrctl._available = False
        assert cascade.backend_name == "null"


class TestLeituraUtil:
    """Metadados por leitura do WindowReaderDiag."""

    def test_leitura_util_atualiza_metadados(self) -> None:
        backend = _FakeBackend(WindowInfo(wm_class="Ficticio07", title="Ficticio07"))
        reader = WindowReaderDiag(backend)

        info = reader()

        assert info["wm_class"] == "Ficticio07"
        assert reader.last_read_useful is True
        assert reader.useful_reads == 1
        assert reader.last_useful_class == "Ficticio07"

    def test_none_do_backend_vira_unknown_nao_util(self) -> None:
        reader = WindowReaderDiag(_FakeBackend(None))

        info = reader()

        assert info["wm_class"] == "unknown"
        assert reader.last_read_useful is False
        assert reader.useful_reads == 0
        assert reader.last_useful_class is None

    def test_unknown_explicito_nao_conta_como_util(self) -> None:
        reader = WindowReaderDiag(_FakeBackend(WindowInfo(wm_class="unknown")))
        reader()
        assert reader.last_read_useful is False
        assert reader.last_useful_class is None

    def test_unknown_depois_de_util_preserva_last_useful_class(self) -> None:
        """Alt-tab para o desktop vazio não apaga a última classe útil."""
        backend = _FakeBackend(WindowInfo(wm_class="Celeste"))
        reader = WindowReaderDiag(backend)
        reader()
        backend._info = None
        reader()

        assert reader.last_read_useful is False
        assert reader.useful_reads == 1
        assert reader.last_useful_class == "Celeste"


class TestStoreWindowDetect:
    """Escritas e properties do StateStore (FEAT-WINDOW-DETECT-DIAG-01)."""

    def test_estado_inicial(self) -> None:
        store = StateStore()
        assert store.window_detect_backend is None
        assert store.window_detect_healthy is False
        assert store.window_detect_last_class is None

    def test_seed_xlib_nasce_saudavel(self) -> None:
        store = StateStore()
        store.set_window_detect_backend("xlib", healthy=True)
        assert store.window_detect_backend == "xlib"
        assert store.window_detect_healthy is True
        assert store.window_detect_last_class is None

    def test_leitura_util_liga_healthy_e_grava_classe(self) -> None:
        store = StateStore()
        store.set_window_detect_backend("wlrctl", healthy=False)
        store.record_window_detect_read("wlrctl", "steam")
        assert store.window_detect_healthy is True
        assert store.window_detect_last_class == "steam"

    def test_unknown_nao_derruba_healthy_nem_apaga_classe(self) -> None:
        """Desktop vazio (unknown) não regride o diagnóstico."""
        store = StateStore()
        store.set_window_detect_backend("xlib", healthy=True)
        store.record_window_detect_read("xlib", "Ficticio07")
        store.record_window_detect_read("xlib", "unknown")
        assert store.window_detect_healthy is True
        assert store.window_detect_last_class == "Ficticio07"

    def test_wm_class_vazia_ou_none_nao_conta(self) -> None:
        store = StateStore()
        store.set_window_detect_backend("portal", healthy=False)
        store.record_window_detect_read("portal", "")
        store.record_window_detect_read("portal", None)
        assert store.window_detect_healthy is False
        assert store.window_detect_last_class is None

    def test_backend_e_regravado_a_cada_leitura(self) -> None:
        """A cascata pode migrar em runtime — o store acompanha."""
        store = StateStore()
        store.set_window_detect_backend("portal", healthy=False)
        store.record_window_detect_read("wlrctl", "unknown")
        assert store.window_detect_backend == "wlrctl"

    def test_novo_seed_zera_last_class(self) -> None:
        store = StateStore()
        store.record_window_detect_read("xlib", "Celeste")
        store.set_window_detect_backend("xlib", healthy=True)
        assert store.window_detect_last_class is None


class TestStoreSinalNuma01:
    """NUMA-01 (bloco 14 do plano) — `window_detect_current_class` +"""

    def test_estado_inicial(self) -> None:
        store = StateStore()
        assert store.window_detect_current_class is None
        assert store.game_window_seen_at is None

    def test_grava_a_classe_crua_a_cada_leitura_inclusive_unknown(self) -> None:
        """Ao contrário do sticky `last_class`, o CRU é regravado SEMPRE —"""
        store = StateStore()
        store.record_window_detect_read("xlib", "steam_app_42")
        assert store.window_detect_current_class == "steam_app_42"
        store.record_window_detect_read("xlib", "unknown")
        assert store.window_detect_current_class == "unknown"
        store.record_window_detect_read("xlib", None)
        assert store.window_detect_current_class is None

    def test_carimba_game_window_seen_at_so_quando_casa_steam_app(self) -> None:
        store = StateStore()
        store.record_window_detect_read("xlib", "Celeste", now=10.0)
        assert store.game_window_seen_at is None
        store.record_window_detect_read("xlib", "steam_app_1599660", now=20.0)
        assert store.game_window_seen_at == 20.0

    def test_game_window_seen_at_e_sticky_ele_mesmo_ate_o_proximo_match(
        self,
    ) -> None:
        """O CARIMBO (não a classe) persiste até o PRÓXIMO steam_app — é a"""
        store = StateStore()
        store.record_window_detect_read("xlib", "steam_app_42", now=5.0)
        store.record_window_detect_read("xlib", "unknown", now=50.0)
        assert store.game_window_seen_at == 5.0

    def test_now_default_usa_o_relogio_real_monotonic(self) -> None:
        """Sem `now` explícito, usa `time.monotonic()` — a chamada de"""
        store = StateStore()
        antes = time.monotonic()
        store.record_window_detect_read("xlib", "steam_app_1")
        depois = time.monotonic()
        assert store.game_window_seen_at is not None
        assert antes <= store.game_window_seen_at <= depois

    def test_set_window_detect_backend_zera_tudo(self) -> None:
        """`set_window_detect_backend` (novo boot do detector) zera TAMBÉM"""
        store = StateStore()
        store.record_window_detect_read("xlib", "steam_app_42", now=5.0)
        store.set_window_detect_backend("xlib", healthy=True)
        assert store.window_detect_current_class is None
        assert store.game_window_seen_at is None


class TestSubsystemDiagReader:
    """`_build_diag_window_reader` semeia e grava no store (reader fake)."""

    class _FakeDiagReader:
        """Duble do WindowReaderDiag retornado por build_window_reader."""

        def __init__(
            self,
            backend_name: str,
            readings: list[dict[str, Any]],
            provou_conexao: bool | None = None,
        ) -> None:
            self.backend_name = backend_name
            self._readings = readings
            self._i = 0
            self._provou_conexao = provou_conexao

        def __call__(self) -> dict[str, Any]:
            reading = self._readings[min(self._i, len(self._readings) - 1)]
            self._i += 1
            return reading

        def conexao_provada(self) -> bool | None:
            return self._provou_conexao

    def _patch_builder(
        self, monkeypatch: pytest.MonkeyPatch, fake: _FakeDiagReader
    ) -> None:
        monkeypatch.setattr(
            "hefesto_dualsense4unix.integrations.window_detect.build_window_reader",
            lambda: fake,
        )

    def test_seed_xlib_com_prova_de_conexao_nasce_saudavel(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """T-01 (ONDA0-Z7): `xlib` só nasce saudável com PROVA de conexão."""
        store = StateStore()
        fake = self._FakeDiagReader(
            "xlib", [{"wm_class": "unknown"}], provou_conexao=True
        )
        self._patch_builder(monkeypatch, fake)

        _build_diag_window_reader(store)

        assert store.window_detect_backend == "xlib"
        assert store.window_detect_healthy is True
        assert store.window_detect_last_class is None

    def test_seed_xlib_sem_prova_de_conexao_nasce_nao_saudavel(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """T-01: `DISPLAY` presente e MORTO não basta mais (item 7 do aceite)."""
        store = StateStore()
        fake = self._FakeDiagReader(
            "xlib", [{"wm_class": "unknown"}], provou_conexao=False
        )
        self._patch_builder(monkeypatch, fake)

        _build_diag_window_reader(store)

        assert store.window_detect_backend == "xlib"
        assert store.window_detect_healthy is False

    def test_seed_null_nasce_nao_saudavel(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        store = StateStore()
        fake = self._FakeDiagReader("null", [{"wm_class": "unknown"}])
        self._patch_builder(monkeypatch, fake)

        _build_diag_window_reader(store)

        assert store.window_detect_backend == "null"
        assert store.window_detect_healthy is False

    def test_leitura_util_grava_no_store_e_propaga_dict(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        store = StateStore()
        fake = self._FakeDiagReader(
            "wlrctl", [{"wm_class": "steam", "wm_name": "Steam"}]
        )
        self._patch_builder(monkeypatch, fake)

        reader = _build_diag_window_reader(store)
        info = reader()

        assert info["wm_class"] == "steam"
        assert store.window_detect_backend == "wlrctl"
        assert store.window_detect_healthy is True
        assert store.window_detect_last_class == "steam"

    def test_unknown_persistente_nao_liga_healthy(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        store = StateStore()
        fake = self._FakeDiagReader("portal", [{"wm_class": "unknown"}])
        self._patch_builder(monkeypatch, fake)

        reader = _build_diag_window_reader(store)
        for _ in range(5):
            reader()

        assert store.window_detect_healthy is False
        assert store.window_detect_last_class is None

    def test_wm_class_nao_string_vira_none(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Leitura defensiva: wm_class não-str não explode nem conta útil."""
        store = StateStore()
        fake = self._FakeDiagReader("xlib", [{"wm_class": 123}])
        self._patch_builder(monkeypatch, fake)

        reader = _build_diag_window_reader(store)
        reader()

        assert store.window_detect_last_class is None
