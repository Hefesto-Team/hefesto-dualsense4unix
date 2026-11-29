"""Testes do `WlrctlBackend` (BUG-COSMIC-WLR-BACKEND-REGRESSION-01 e a janela Wayland nativa).

D-2811-A-JANELA-WAYLAND-NATIVA-SE-LE-EM-TODO-COMPOSITOR: o `wlrctl` 0.2.2 responde em texto
(`app_id: título`, filtro `state:active`), e o backend recua com teto quando ele cala.
"""
from __future__ import annotations

import subprocess
from unittest.mock import MagicMock, patch

import pytest

from hefesto_dualsense4unix.integrations.window_backends import wlr_toplevel
from hefesto_dualsense4unix.integrations.window_backends.base import WindowInfo
from hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel import (
    WlrctlBackend,
)


class TestWlrctlBackendInit:
    """Detecção de presença do binário `wlrctl` no init."""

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
    """Cria backend com `_available=True` independente do PATH real."""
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
    """A saída em texto de `wlrctl toplevel list state:active`: uma linha `app_id: título`.

    O wlrctl 0.2.2 (o do apt) não tem `--json` nem `--state`: o filtro é o `state:active` do
    matchspec e cada janela sai como `app_id: título`.
    """

    def test_o_pedido_e_o_matchspec_de_estado_ativo_sem_json(self) -> None:
        """MORDIDA: devolva o `--json --state activated` ao pedido e o wlrctl 0.2.2 o recusa."""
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
        """A saída que o wlrctl 0.2.2 não produz (JSON) não vira janela inventada."""
        backend = _make_backend_available()

        with patch(_RODAR, return_value=_resultado('[{"app_id": "firefox", "title": "X"}]')):
            info = backend.get_active_window_info()

        assert info is None or info.app_id != "firefox"

    def test_stdout_vazio_retorna_none_sem_recuar(self) -> None:
        """Nenhuma janela ativa não é falha: o próximo tique pergunta de novo."""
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
    """O rc diferente de zero repetido recua, com teto, em vez de um processo por tique."""

    def test_em_falha_as_execucoes_caem_de_uma_a_cada_meio_segundo_para_o_teto(self) -> None:
        """MORDIDA: tire o `_recuar()` do rc diferente de zero e o processo nasce em todo tique."""
        backend = _make_backend_available()
        agora = [1000.0]

        with patch(_RELOGIO, side_effect=lambda: agora[0]), patch(
            _RODAR, return_value=_resultado("", 2, "wlrctl: cannot connect to compositor")
        ) as rodar:
            for _ in range(120):
                backend.get_active_window_info()
                agora[0] += 0.5

        assert 0 < rodar.call_count <= 8, rodar.call_count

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
    """Erros transientes do subprocess: timeout, returncode, FileNotFoundError."""

    def test_timeout_retorna_none(self) -> None:
        backend = _make_backend_available()
        with patch(
            "hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel.subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="wlrctl", timeout=1.0),
        ):
            info = backend.get_active_window_info()
        assert info is None

    def test_file_not_found_marca_indisponivel(self) -> None:
        """Se wlrctl some entre init e chamada, marca _available=False."""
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
    """FEAT-WINDOW-DETECT-DIAG-01: compositor sem o protocolo wlr (COSMIC)."""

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
        """Indisponível permanente: o retry a 2 Hz não re-executa o binário."""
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
        """Erro comum (sem o marcador) segue transiente — não desliga o backend."""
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
        """Diagnóstico distingue 'binário ausente' de 'compositor sem protocolo'."""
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
