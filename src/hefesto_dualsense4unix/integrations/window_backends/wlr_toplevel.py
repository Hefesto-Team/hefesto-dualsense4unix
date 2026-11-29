"""Backend wlr-foreign-toplevel-management via `wlrctl` (Sway, Hyprland, niri, river).

O COSMIC é do `cosmic_toplevel.py`. O `wlrctl` 0.2.2 não tem `--json` nem `--state`: o filtro é o
`state:active` e cada janela sai como `app_id: título`. Sem o binário, ou sem resposta, devolve
`None` e recua com teto (de 1 s a 30 s) em vez de repetir o processo a cada leitura.
"""
from __future__ import annotations

import shutil
import subprocess
import time

from hefesto_dualsense4unix.integrations.window_backends.base import WindowInfo
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

_WLRCTL_BIN = "wlrctl"
_WLRCTL_TIMEOUT_SECONDS = 1.0
_WLRCTL_PEDIDO = [_WLRCTL_BIN, "toplevel", "list", "state:active"]

RECUO_INICIAL_S = 1.0
RECUO_TETO_S = 30.0

_PROTOCOL_UNSUPPORTED_MARKER = "foreign toplevel management interface not found"


def _agora() -> float:
    return time.monotonic()


def _linha_da_janela(saida: str) -> tuple[str, str] | None:
    """``(app_id, título)`` da primeira linha ``app_id: título``; ``None`` se a saída é vazia.

    O título pode ter ``: `` dentro; o ``app_id`` não, e o primeiro separador é o dele.
    """
    for linha in saida.splitlines():
        linha = linha.strip()
        if not linha:
            continue
        app_id, separador, titulo = linha.partition(": ")
        if not separador:
            app_id, _, titulo = linha.partition(":")
        return app_id.strip(), titulo.strip()
    return None


class WlrctlBackend:
    """Backend de detecção de janela ativa via `wlrctl toplevel list state:active`.

    O ``wlrctl`` que falha (rc diferente de zero, tempo esgotado) recua: a próxima chamada ao
    processo só nasce depois de ``RECUO_INICIAL_S`` dobrando a cada falha seguida, até o teto
    ``RECUO_TETO_S``. Sem o recuo, a cascata sem outro leitor abria um processo a cada tique do
    autoswitch. Uma leitura que responde zera o recuo.
    """

    backend_name: str = "wlrctl"

    def __init__(self) -> None:
        self._available: bool = shutil.which(_WLRCTL_BIN) is not None
        self._missing_warned: bool = False
        self._protocol_unsupported: bool = False
        self._falhas_seguidas: int = 0
        self._so_depois_de: float = 0.0
        if not self._available:
            logger.debug("wlrctl_bin_missing")

    @property
    def available(self) -> bool:
        """True se o backend ainda pode produzir leituras."""
        return self._available

    @property
    def protocol_unsupported(self) -> bool:
        """True se o compositor declarou não expor o protocolo wlr."""
        return self._protocol_unsupported

    def get_active_window_info(self) -> WindowInfo | None:
        """Retorna WindowInfo do toplevel ativo, ou None se indisponível."""
        if not self._available:
            return None
        if _agora() < self._so_depois_de:
            return None

        try:
            result = subprocess.run(
                _WLRCTL_PEDIDO,
                capture_output=True,
                text=True,
                timeout=_WLRCTL_TIMEOUT_SECONDS,
                check=False,
            )
        except FileNotFoundError:
            self._available = False
            return None
        except subprocess.TimeoutExpired:
            logger.debug("wlrctl_timeout")
            self._recuar()
            return None
        except OSError as exc:
            logger.debug("wlrctl_oserror", err=str(exc))
            self._recuar()
            return None

        combined = f"{result.stdout or ''}\n{result.stderr or ''}".lower()
        if _PROTOCOL_UNSUPPORTED_MARKER in combined:
            self._available = False
            self._protocol_unsupported = True
            logger.warning(
                "wlrctl_protocol_unsupported",
                rc=result.returncode,
                hint=(
                    "Compositor sem wlr-foreign-toplevel-management (ex.: "
                    "cosmic-comp, que usa zcosmic_toplevel_info_v1). Jogos "
                    "XWayland/Proton seguem detectáveis via backend xlib."
                ),
            )
            return None

        if result.returncode != 0:
            logger.debug(
                "wlrctl_nonzero",
                rc=result.returncode,
                stderr=(result.stderr or "").strip()[:200],
            )
            self._recuar()
            return None

        self._falhas_seguidas = 0
        self._so_depois_de = 0.0
        lida = _linha_da_janela(result.stdout or "")
        if lida is None:
            return None

        app_id, title = lida
        wm_class = app_id or "unknown"

        return WindowInfo(
            wm_class=wm_class,
            pid=0,
            app_id=app_id,
            title=title,
            exe_basename="",
        )

    def _recuar(self) -> None:
        """Marca uma falha e adia a próxima chamada ao processo, com teto."""
        self._falhas_seguidas += 1
        espera = min(RECUO_TETO_S, RECUO_INICIAL_S * 2 ** (self._falhas_seguidas - 1))
        self._so_depois_de = _agora() + espera


__all__ = ["WlrctlBackend"]
