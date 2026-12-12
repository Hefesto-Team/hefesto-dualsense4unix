from __future__ import annotations

import threading

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

_steam_missing_warned = False
_steam_missing_lock = threading.Lock()


def _warn_steam_missing_once() -> None:
    global _steam_missing_warned
    with _steam_missing_lock:
        if _steam_missing_warned:
            return
        _steam_missing_warned = True
    logger.warning("steam_binary_not_found", hint="instalar steam ou configurar PATH")


def _steam_de_outro_lar() -> bool:
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    todas = slo.processos_da_steam()
    return bool(todas) and all(x.lar and not slo.do_meu_lar(x.lar) for x in todas)


def open_or_focus_steam() -> bool:
    from hefesto_dualsense4unix.integrations import steam_launch_options as slo

    try:
        if _steam_de_outro_lar():
            logger.info("ps_button_action_steam", outcome="steam_de_outro_lar")
            return False
        if not slo.ha_porta_de_reabrir():
            _warn_steam_missing_once()
            return False
        de_pe = slo.reopen_steam()
    except Exception as exc:
        logger.warning("open_or_focus_steam_unexpected", err=str(exc))
        return False
    logger.info("ps_button_action_steam", outcome="de_pe" if de_pe else "nao_subiu")
    return de_pe


__all__ = ["open_or_focus_steam"]
