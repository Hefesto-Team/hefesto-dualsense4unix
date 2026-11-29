"""Testes da factory `detect_window_backend` em `window_detect`.

D-2811-A-JANELA-WAYLAND-NATIVA-SE-LE-EM-TODO-COMPOSITOR: o KDE tem leitor de janela nativa (o KWin
pelo D-Bus, sem ativá-lo) e o GNOME diz que o perfil por janela só vale para janela XWayland.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations.window_backends.null import NullBackend
from hefesto_dualsense4unix.integrations.window_backends.xlib import XlibBackend
from hefesto_dualsense4unix.integrations.window_detect import (
    detect_window_backend,
    get_active_window_info,
)


class TestDetectWindowBackendX11:
    """DISPLAY presente, sem WAYLAND_DISPLAY → XlibBackend."""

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
    """WAYLAND_DISPLAY presente, sem DISPLAY → _WaylandCascadeBackend"""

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
        """O cosmic retorna WindowInfo → cascade devolve sem consultar wlrctl."""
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
        """O cosmic retorna None → cascade tenta wlrctl."""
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
        """Ambos cosmic e wlrctl retornam None → cascade retorna None."""
        from unittest.mock import MagicMock

        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        backend = detect_window_backend()

        backend._cosmic.get_active_window_info = MagicMock(return_value=None)  # type: ignore[attr-defined]
        backend._wlrctl.get_active_window_info = MagicMock(return_value=None)  # type: ignore[attr-defined]

        info = backend.get_active_window_info()
        assert info is None


class TestDetectWindowBackendXWayland:
    """Ambas presentes (XWayland) → o composto, com o xlib na frente."""

    def test_retorna_o_composto_em_xwayland(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """MORDIDA: devolver `XlibBackend()` sozinho aqui e este teste reprova."""
        monkeypatch.setenv("DISPLAY", ":0")
        monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
        backend = detect_window_backend()
        assert type(backend).__name__ == "_XlibComCosmicBackend"

    def test_o_xlib_continua_sendo_o_de_dentro(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """O composto PREFERE o xlib — é o único que resolve o `exe_basename`."""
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
    """Sem DISPLAY e sem WAYLAND_DISPLAY → NullBackend."""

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
        """API legada retorna dict com wm_class=unknown quando sem display."""
        monkeypatch.delenv("DISPLAY", raising=False)
        monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
        info = get_active_window_info()
        assert isinstance(info, dict)
        assert info["wm_class"] == "unknown"
        assert "wm_name" in info
        assert "pid" in info
        assert "exe_basename" in info


class TestNullBackendDireto:
    """NullBackend isolado."""

    def test_get_active_window_info_retorna_none(self) -> None:
        backend = NullBackend()
        assert backend.get_active_window_info() is None


class TestWindowInfoAsDict:
    """WindowInfo.as_dict() mantém compatibilidade com API legada."""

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
    """O KWin de mentira: devolve a janela dita, ou levanta ``OSError`` como o barramento mudo."""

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
    """KDE (KWin) em Wayland: o backend do KWin entra na cascata."""

    def test_a_cascata_traz_o_kwin_e_ele_esta_disponivel_no_kde(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """D-2811-A-JANELA-WAYLAND-NATIVA-SE-LE-EM-TODO-COMPOSITOR:
        MORDIDA: tire o `KWinBackend` da cascata e a sessão KDE fica sem leitor."""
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
        """MORDIDA: tire o `_recuar()` do `OSError` e o KWin é perguntado em todo tique."""
        from hefesto_dualsense4unix.integrations.window_backends import kwin_toplevel

        _sessao_wayland(monkeypatch, "KDE")
        ponte = _PonteDeMentira(None)
        agora = [100.0]
        backend = kwin_toplevel.KWinBackend(ponte=ponte, relogio=lambda: agora[0])

        for _ in range(120):
            assert backend.get_active_window_info() is None
            agora[0] += 0.5

        assert 0 < ponte.chamadas <= 8, ponte.chamadas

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
    """O KWin de mentira do outro lado de um soquete, falando D-Bus de verdade com o ``jeepney``.

    No ``run`` o script corre dentro do tratador da chamada e o ``callDBus`` dele sai antes do
    retorno do ``run``: a chamada de volta chega à ponte enquanto a ponte ainda espera o retorno.
    Guarda em ``recebidas`` o que a ponte mandou (fora o ``Hello`` do próprio ``jeepney``).
    """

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
    """A ponte sobre uma conexão ``jeepney`` real: a ordem das mensagens é a do barramento."""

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
        """MORDIDA: tire o filtro da chamada de volta e a ponte a descarta à espera do ``run``."""
        ponte, _kwin = self._ponte(monkeypatch, tmp_path, ("org.kde.dolphin", "Pasta", 77))
        try:
            assert ponte.janela_ativa(1.0) == ("org.kde.dolphin", "Pasta", 77)
            assert ponte.janela_ativa(1.0) == ("org.kde.dolphin", "Pasta", 77)
        finally:
            ponte.fechar()

    def test_toda_mensagem_ao_kwin_leva_a_bandeira_de_nao_ativar(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
    ) -> None:
        """MORDIDA: tire o ``sem_ativar`` de uma das chamadas da ponte."""
        from jeepney import MessageFlag

        ponte, kwin = self._ponte(monkeypatch, tmp_path, ("firefox", "Aba", 42))
        try:
            assert ponte.janela_ativa(1.0) == ("firefox", "Aba", 42)
        finally:
            ponte.fechar()

        assert len(kwin.recebidas) >= 4
        for mensagem in kwin.recebidas:
            assert mensagem.header.flags & MessageFlag.no_auto_start, mensagem.header.fields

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
    """O script que o KWin carrega mora na pasta de execução do produto, privada e sem link."""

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
        """MORDIDA: devolva o recuo ``os.environ.get("XDG_RUNTIME_DIR") or "/tmp"`` à ponte."""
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
        """MORDIDA: devolva o ``write_text`` que segue link ao gravar o script."""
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
        """MORDIDA: tire a conferência de dono, modo e link da pasta do script."""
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
    """GNOME (Mutter) em Wayland: sem extensão do Shell não há canal, e o produto diz isso."""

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
        """MORDIDA: faça `sem_leitor_de_janela_nativa` devolver `""` no GNOME."""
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
    """O `hefesto doctor` diz, sem leitor, que o perfil por janela só vale para a XWayland."""

    def _blocos(self, monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, list[tuple[str, str]]]]:
        from hefesto_dualsense4unix.cli import cmd_doctor

        vistos: list[tuple[str, list[tuple[str, str]]]] = []
        monkeypatch.setattr(
            cmd_doctor, "_bloco",
            lambda titulo, linhas, **_k: vistos.append((titulo, list(linhas))))
        assert cmd_doctor._print_bloco_janela_nativa() == 0
        return vistos

    def test_no_gnome_a_linha_aparece(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """MORDIDA: tire o `_print_bloco_janela_nativa` e o doctor cala o limite."""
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
