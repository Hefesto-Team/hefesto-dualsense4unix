from __future__ import annotations

import os
import shutil
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.integrations.window_backends.base import WindowBackend, WindowInfo
from hefesto_dualsense4unix.integrations.window_backends.null import NullBackend
from hefesto_dualsense4unix.integrations.window_backends.xlib import XlibBackend
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

_unsupported_warned: bool = False

MOTIVO_CASCATA_SEM_LEITURA = "cascata_wayland_sem_leitura"
MOTIVO_JANELA_SEM_CLASSE = "janela_sem_classe"
MOTIVO_BACKEND_SEM_MOTIVO = "backend_sem_motivo"

BACKENDS_QUE_VEEM_O_PROCESSO = frozenset({"xlib"})
BACKENDS_CEGOS_AO_PROCESSO = frozenset({"wlrctl", "cosmic", "kwin", "null"})


def backend_ve_nome_do_processo(backend: str | None) -> bool | None:
    if not isinstance(backend, str) or not backend:
        return None
    if backend in BACKENDS_QUE_VEEM_O_PROCESSO:
        return True
    if backend in BACKENDS_CEGOS_AO_PROCESSO:
        return False
    return None


_SUFIXO_DO_EXE = ".exe"
_PREFIXO_DO_CARREGADOR = "wine"
_TETO_DA_LINHA_DE_COMANDO = 64 * 1024
_PASSOS_ATE_O_WINESERVER = 8
_ESPERA_DA_VARREDURA_S = 2.0


def _app_id_e_de_exe(app_id: str) -> bool:
    return app_id.lower().endswith(_SUFIXO_DO_EXE) and len(app_id) > len(_SUFIXO_DO_EXE)


def _ultimo_da_linha(arg: str) -> str:
    return arg.replace("\\", "/").rsplit("/", 1)[-1]


class ExeDoWine:
    def __init__(
        self,
        proc_dir: Path | str = "/proc",
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._proc = Path(proc_dir)
        self._relogio = relogio
        self._achados: dict[str, int] = {}
        self._sem_resposta_ate: dict[str, float] = {}

    def completar(self, info: WindowInfo) -> WindowInfo:
        app_id = info.app_id or ""
        if info.exe_basename or not _app_id_e_de_exe(app_id):
            return info
        pid = self._pid_do(app_id)
        if pid is None:
            return info
        return replace(info, pid=pid, exe_basename=_ultimo_da_linha(app_id))

    def _pid_do(self, app_id: str) -> int | None:
        guardado = self._achados.get(app_id)
        if guardado is not None and self._e_do_jogo(guardado, app_id):
            return guardado
        self._achados.pop(app_id, None)
        agora = self._relogio()
        if agora < self._sem_resposta_ate.get(app_id, float("-inf")):
            return None
        achado = self._varre(app_id)
        if achado is None:
            self._sem_resposta_ate[app_id] = agora + _ESPERA_DA_VARREDURA_S
            return None
        self._sem_resposta_ate.pop(app_id, None)
        self._achados[app_id] = achado
        return achado

    def _varre(self, app_id: str) -> int | None:
        try:
            nomes = sorted(n for n in os.listdir(self._proc) if n.isdigit())
        except OSError:
            nomes = []
        for nome in nomes:
            if self._e_do_jogo(int(nome), app_id):
                return int(nome)
        return None

    def _e_do_jogo(self, pid: int, app_id: str) -> bool:
        alvo = app_id.lower()
        argumentos = self._linha_de_comando(pid)
        if not any(_ultimo_da_linha(a).lower() == alvo for a in argumentos):
            return False
        return self._e_do_wine(pid)

    def _linha_de_comando(self, pid: int) -> list[str]:
        try:
            with open(self._proc / str(pid) / "cmdline", "rb") as fh:
                bruto = fh.read(_TETO_DA_LINHA_DE_COMANDO)
        except OSError:
            return []
        return [a.decode("utf-8", "replace") for a in bruto.split(b"\0") if a]

    def _e_do_wine(self, pid: int) -> bool:
        if self._nome_do_exe(pid).lower().startswith(_PREFIXO_DO_CARREGADOR):
            return True
        atual = pid
        for _ in range(_PASSOS_ATE_O_WINESERVER):
            atual = self._pai(atual)
            if atual <= 1:
                return False
            if self._nome_do_exe(atual) == "wineserver" or self._comm(atual) == "wineserver":
                return True
        return False

    def _nome_do_exe(self, pid: int) -> str:
        try:
            return os.path.basename(os.readlink(self._proc / str(pid) / "exe"))
        except OSError:
            return ""

    def _comm(self, pid: int) -> str:
        try:
            return (self._proc / str(pid) / "comm").read_text(encoding="utf-8").strip()
        except OSError:
            return ""

    def _pai(self, pid: int) -> int:
        try:
            texto = (self._proc / str(pid) / "stat").read_text(encoding="utf-8")
            return int(texto.rsplit(")", 1)[1].split()[1])
        except (OSError, IndexError, ValueError):
            return 0


class _WaylandCascadeBackend:
    def __init__(self) -> None:
        from hefesto_dualsense4unix.integrations.window_backends.cosmic_toplevel import (
            CosmicToplevelBackend,
        )
        from hefesto_dualsense4unix.integrations.window_backends.kwin_toplevel import (
            KWinBackend,
        )
        from hefesto_dualsense4unix.integrations.window_backends.wlr_toplevel import (
            WlrctlBackend,
        )

        self._cosmic = CosmicToplevelBackend()
        self._wlrctl = WlrctlBackend()
        self._kwin = KWinBackend()
        self._fallback_announced: bool = False
        self.last_failure_reason: str | None = None
        self._last_source: str | None = None
        self._exe_do_wine = ExeDoWine()

    @property
    def backend_name(self) -> str:
        if self._last_source == "cosmic" and self._cosmic.available:
            return "cosmic"
        if self._last_source == "wlrctl" and self._wlrctl.available:
            return "wlrctl"
        if self._last_source == "kwin" and self._kwin.available:
            return "kwin"
        if self._cosmic.available:
            return "cosmic"
        if self._wlrctl.available:
            return "wlrctl"
        if self._kwin.available:
            return "kwin"
        return "null"

    def get_active_window_info(self) -> WindowInfo | None:
        info = self._cosmic.get_active_window_info()
        if info is not None:
            self._last_source = "cosmic"
            self.last_failure_reason = None
            return self._exe_do_wine.completar(info)

        info = self._wlrctl.get_active_window_info()
        if info is not None:
            self._last_source = "wlrctl"
            self.last_failure_reason = None
            if not self._fallback_announced:
                logger.info(
                    "wayland_backend_fallback_wlrctl",
                    hint=(
                        "o compositor não publica zcosmic_toplevel_info_v1; "
                        "wlrctl ativo (wlr-foreign-toplevel-management)."
                    ),
                )
                self._fallback_announced = True
            return self._exe_do_wine.completar(info)

        info = self._kwin.get_active_window_info()
        if info is not None:
            self._last_source = "kwin"
            self.last_failure_reason = None
            return self._exe_do_wine.completar(info)

        self.last_failure_reason = MOTIVO_CASCATA_SEM_LEITURA
        return None

    def fds(self) -> list[int] | None:
        if not self._cosmic.available:
            return None
        return self._cosmic.fds()

    def drenar(self) -> bool:
        return self._cosmic.drenar() if self._cosmic.available else True


def fds_de(backend: object) -> list[int] | None:
    fds = getattr(backend, "fds", None)
    return fds() if callable(fds) else None


def drenar_o(backend: object) -> bool:
    drenar = getattr(backend, "drenar", None)
    return bool(drenar()) if callable(drenar) else True


class _XlibComCosmicBackend:
    def __init__(self, xlib: WindowBackend, wayland: WindowBackend) -> None:
        self._xlib = xlib
        self._wayland = wayland
        self.last_failure_reason: str | None = None
        self._ultima_fonte: str | None = None
        self._anunciado: bool = False

    @property
    def backend_name(self) -> str:
        if self._ultima_fonte == "wayland":
            nome = getattr(self._wayland, "backend_name", None)
            if isinstance(nome, str) and nome:
                return nome
            return "null"
        return getattr(self._xlib, "backend_name", "xlib")

    @property
    def xlib(self) -> WindowBackend:
        return self._xlib

    def conexao_provada(self) -> bool | None:
        fn = getattr(self._xlib, "conexao_provada", None)
        return fn() if callable(fn) else None

    def fds(self) -> list[int] | None:
        do_x, do_wayland = fds_de(self._xlib), fds_de(self._wayland)
        if do_x is None or do_wayland is None:
            return None
        return [*do_x, *do_wayland]

    def drenar(self) -> bool:
        do_x = drenar_o(self._xlib)
        return drenar_o(self._wayland) or do_x

    def get_active_window_info(self) -> WindowInfo | None:
        info = self._xlib.get_active_window_info()
        if info is not None:
            self._ultima_fonte = "xlib"
            self.last_failure_reason = None
            return info

        motivo_do_x = getattr(self._xlib, "last_failure_reason", None)
        info = self._wayland.get_active_window_info()
        if info is not None:
            self._ultima_fonte = "wayland"
            self.last_failure_reason = None
            if not self._anunciado:
                logger.info(
                    "janela_lida_pelo_wayland_nativo",
                    motivo_do_x=motivo_do_x,
                    hint=(
                        "o X não enxergou a janela em foco (app Wayland "
                        "nativo) e a leitura veio do compositor; o nome do "
                        "processo só vem para o jogo do Wine (app_id `.exe`)."
                    ),
                )
                self._anunciado = True
            return info

        self._ultima_fonte = None
        self.last_failure_reason = (
            motivo_do_x
            or getattr(self._wayland, "last_failure_reason", None)
            or MOTIVO_CASCATA_SEM_LEITURA
        )
        return None


_COMPOSITORES_WLROOTS = ("sway", "hyprland", "niri", "river", "wayfire", "labwc", "wlroots")
_SINAIS_DE_WLROOTS = ("SWAYSOCK", "HYPRLAND_INSTANCE_SIGNATURE", "NIRI_SOCKET")


def sem_leitor_de_janela_nativa(
    ambiente: dict[str, str] | None = None, *, tem_wlrctl: bool | None = None
) -> str:
    env = os.environ if ambiente is None else ambiente
    if not env.get("WAYLAND_DISPLAY"):
        return ""
    desktop = env.get("XDG_CURRENT_DESKTOP", "").strip()
    baixo = desktop.lower()
    if "cosmic" in baixo or "kde" in baixo:
        return ""
    e_wlroots = any(n in baixo for n in _COMPOSITORES_WLROOTS) or any(
        env.get(s) for s in _SINAIS_DE_WLROOTS)
    if e_wlroots:
        achou = shutil.which("wlrctl") is not None if tem_wlrctl is None else tem_wlrctl
        if achou:
            return ""
        return (
            f"Neste ambiente ({desktop or 'wlroots'}) falta o wlrctl: o perfil por janela só "
            "vale para janela XWayland."
        )
    return (
        f"Neste ambiente ({desktop or 'Wayland'}) o perfil por janela só vale para janela "
        "XWayland."
    )


def detect_window_backend() -> WindowBackend:
    has_wayland = bool(os.environ.get("WAYLAND_DISPLAY"))
    has_x11 = bool(os.environ.get("DISPLAY"))

    if has_x11 and has_wayland:
        logger.debug("window_backend_selected", backend="xlib+wayland", xwayland=True)
        return _XlibComCosmicBackend(XlibBackend(), _WaylandCascadeBackend())

    if has_x11:
        logger.debug("window_backend_selected", backend="xlib", xwayland=False)
        return XlibBackend()

    if has_wayland:
        logger.debug("window_backend_selected", backend="wayland_cascade")
        return _WaylandCascadeBackend()

    global _unsupported_warned
    if not _unsupported_warned:
        logger.warning("autoswitch_compositor_unsupported")
        _unsupported_warned = True
    else:
        logger.debug("autoswitch_compositor_unsupported")
    return NullBackend()


_UNKNOWN_WINDOW: dict[str, Any] = {
    "wm_class": "unknown",
    "wm_name": "",
    "pid": 0,
    "exe_basename": "",
}


def get_active_window_info() -> dict[str, Any]:
    backend = detect_window_backend()
    info: WindowInfo | None = backend.get_active_window_info()
    if info is None:
        return dict(_UNKNOWN_WINDOW)
    return info.as_dict()


class WindowReaderDiag:
    def __init__(self, backend: WindowBackend) -> None:
        self._backend = backend
        self.last_read_useful: bool = False
        self.useful_reads: int = 0
        self.last_useful_class: str | None = None
        self.last_reason: str | None = None

    @property
    def backend_name(self) -> str:
        name = getattr(self._backend, "backend_name", None)
        if isinstance(name, str) and name:
            return name
        return type(self._backend).__name__.lower()

    def __call__(self) -> dict[str, Any]:
        info: WindowInfo | None = self._backend.get_active_window_info()
        result: dict[str, Any] = (
            dict(_UNKNOWN_WINDOW) if info is None else info.as_dict()
        )
        wm_class = str(result.get("wm_class") or "")
        self.last_read_useful = wm_class not in ("", "unknown")
        if self.last_read_useful:
            self.useful_reads += 1
            self.last_useful_class = wm_class
            self.last_reason = None
        else:
            self.last_reason = self._motivo_da_cegueira(info)
        return result

    def _motivo_da_cegueira(self, info: WindowInfo | None) -> str:
        motivo = getattr(self._backend, "last_failure_reason", None)
        if isinstance(motivo, str) and motivo:
            return motivo
        if info is not None:
            return MOTIVO_JANELA_SEM_CLASSE
        return MOTIVO_BACKEND_SEM_MOTIVO

    def fds(self) -> list[int] | None:
        return fds_de(self._backend)

    def drenar(self) -> bool:
        return drenar_o(self._backend)

    def conexao_provada(self) -> bool | None:
        fn = getattr(self._backend, "conexao_provada", None)
        return fn() if callable(fn) else None

    def _xwayland_morto_com_wayland_vivo(self) -> bool:
        if not isinstance(self._backend, XlibBackend):
            return False
        if not os.environ.get("WAYLAND_DISPLAY"):
            return False
        return self._backend.conexao_provada() is False

    def precisa_de_resgate(self) -> bool:
        if isinstance(self._backend, NullBackend):
            return True
        return self._xwayland_morto_com_wayland_vivo()

    def maybe_recover(self) -> bool:
        if isinstance(self._backend, NullBackend):
            novo = detect_window_backend()
            if isinstance(novo, NullBackend):
                return False
            self._backend = novo
            return True
        if self._xwayland_morto_com_wayland_vivo():
            self._backend = _XlibComCosmicBackend(self._backend, _WaylandCascadeBackend())
            logger.warning(
                "window_backend_xwayland_morto_resgate_wayland",
                hint=(
                    "o servidor X recusou conexão e a sessão é Wayland; "
                    "a detecção de janela passa a cair para a cascata "
                    "cosmic/wlrctl a cada leitura que o X perder. O "
                    "nome do processo não vem por esse caminho (perfis que "
                    "casam por process_name não entram enquanto durar); "
                    "wm_class e título continuam, e o xlib volta a ser o "
                    "preferido assim que voltar a responder."
                ),
            )
            return True
        return False


def build_window_reader() -> WindowReaderDiag:
    return WindowReaderDiag(detect_window_backend())


__all__ = [
    "BACKENDS_CEGOS_AO_PROCESSO",
    "BACKENDS_QUE_VEEM_O_PROCESSO",
    "MOTIVO_BACKEND_SEM_MOTIVO",
    "MOTIVO_CASCATA_SEM_LEITURA",
    "MOTIVO_JANELA_SEM_CLASSE",
    "ExeDoWine",
    "WindowReaderDiag",
    "backend_ve_nome_do_processo",
    "build_window_reader",
    "detect_window_backend",
    "get_active_window_info",
    "sem_leitor_de_janela_nativa",
]
