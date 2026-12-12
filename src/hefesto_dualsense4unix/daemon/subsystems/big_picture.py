from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.session import (
    NA_STEAM_ACEITOS,
    NA_STEAM_BIG_PICTURE,
    NA_STEAM_PADRAO,
)

logger = get_logger(__name__)

TECLAS: dict[str, tuple[str, ...]] = {
    "dpad_up": ("KEY_UP",),
    "dpad_down": ("KEY_DOWN",),
    "dpad_left": ("KEY_LEFT",),
    "dpad_right": ("KEY_RIGHT",),
    "cross": ("KEY_ENTER",),
    "circle": ("KEY_ESC",),
}
BOTOES_QUE_NAVEGAM = frozenset(TECLAS)

NOME_DO_TECLADO = "Hefesto - DualSense4Unix Big Picture Keyboard"

VALIDADE_DA_FONTE_S = 0.5

FONTE_PRIMARIA = "P1"


def _teclado_de_verdade() -> Any:
    from hefesto_dualsense4unix.integrations.uinput_keyboard import UinputKeyboardDevice

    return UinputKeyboardDevice(name=NOME_DO_TECLADO, bindings=dict(TECLAS))


class BigPicture:
    def __init__(
        self,
        *,
        ligado: bool = False,
        na_steam: str = NA_STEAM_BIG_PICTURE,
        teclado: Callable[[], Any] = _teclado_de_verdade,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self.ligado = bool(ligado)
        self.na_steam = na_steam if na_steam in NA_STEAM_ACEITOS else NA_STEAM_BIG_PICTURE
        self._fabrica = teclado
        self._relogio = relogio
        self._teclado: Any = None
        self._falhou = False
        self._lock = threading.Lock()
        self._por_fonte: dict[str, frozenset[str]] = {}
        self._visto: dict[str, float] = {}

    @classmethod
    def da_sessao(cls) -> BigPicture:
        from hefesto_dualsense4unix.utils.session import load_big_picture, load_na_steam

        return cls(ligado=load_big_picture(), na_steam=load_na_steam())

    def definir(self, ligado: bool, na_steam: str | None = None) -> None:
        if na_steam is not None and na_steam not in NA_STEAM_ACEITOS:
            raise ValueError(f"na_steam é um de {', '.join(NA_STEAM_ACEITOS)}")
        self.ligado = bool(ligado)
        if na_steam is not None:
            self.na_steam = na_steam
        from hefesto_dualsense4unix.utils.session import save_big_picture

        save_big_picture(self.ligado, self.na_steam)
        if not self.entrega_a_tecla():
            self.parar()
        logger.info("big_picture_definido", ligado=self.ligado, na_steam=self.na_steam)

    def entrega_a_tecla(self) -> bool:
        return self.ligado and self.na_steam != NA_STEAM_PADRAO

    def parar(self) -> None:
        with self._lock:
            self._por_fonte.clear()
            self._visto.clear()
            teclado, self._teclado = self._teclado, None
            self._falhou = False
        if teclado is not None:
            try:
                teclado.stop()
            except Exception as exc:
                logger.debug("big_picture_teclado_nao_parou", err=str(exc))

    def agindo(self, daemon: Any) -> bool:
        if not self.entrega_a_tecla():
            return False
        classe = getattr(getattr(daemon, "store", None), "window_detect_current_class", None)
        from hefesto_dualsense4unix.profiles.steam_app import e_janela_do_cliente_steam

        if not e_janela_do_cliente_steam(classe):
            return False
        from hefesto_dualsense4unix.daemon.subsystems.hotkey import (
            LE_O_HEFESTO,
            quem_le_o_controle,
        )

        return quem_le_o_controle(daemon) == LE_O_HEFESTO

    def _com_teclado(self) -> bool:
        if self._teclado is not None:
            return True
        if self._falhou:
            return False
        try:
            teclado = self._fabrica()
            aberto = bool(teclado.start())
        except Exception as exc:
            logger.warning("big_picture_teclado_falhou", err=str(exc))
            aberto = False
        if not aberto:
            self._falhou = True
            logger.warning("big_picture_sem_teclado_virtual")
            return False
        self._teclado = teclado
        return True

    def _emitir(self, extra: frozenset[str] = frozenset()) -> None:
        teclado = self._teclado
        if teclado is None:
            return
        uniao: frozenset[str] = frozenset().union(*self._por_fonte.values())
        try:
            if extra - uniao:
                teclado.dispatch(uniao | extra)
            teclado.dispatch(uniao)
        except Exception as exc:
            logger.warning("big_picture_tecla_falhou", err=str(exc))

    def rotear(
        self,
        daemon: Any,
        fonte: str | None,
        botoes: frozenset[str],
        soltos: frozenset[str] = frozenset(),
    ) -> tuple[frozenset[str], frozenset[str]]:
        nome = fonte or FONTE_PRIMARIA
        agora = self._relogio()
        agindo = self.agindo(daemon)
        with self._lock:
            if agindo:
                agindo = self._com_teclado()
            if not agindo:
                if self._por_fonte.pop(nome, None) is not None:
                    self._visto.pop(nome, None)
                    self._emitir()
                return botoes, soltos
            self._por_fonte[nome] = botoes & BOTOES_QUE_NAVEGAM
            self._visto[nome] = agora
            for velha in [f for f, t in self._visto.items() if agora - t > VALIDADE_DA_FONTE_S]:
                self._por_fonte.pop(velha, None)
                self._visto.pop(velha, None)
            self._emitir(soltos & BOTOES_QUE_NAVEGAM)
        return botoes - BOTOES_QUE_NAVEGAM, soltos - BOTOES_QUE_NAVEGAM

    def bloco(self, daemon: Any) -> dict[str, Any]:
        quem = None
        if self.ligado:
            from hefesto_dualsense4unix.daemon.subsystems.hotkey import quem_le_o_controle

            quem = quem_le_o_controle(daemon)
        return {"ligado": self.ligado, "agindo": self.agindo(daemon), "quem_le": quem,
                "na_steam": self.na_steam}


def da_big_picture(daemon: Any) -> BigPicture | None:
    bp = getattr(daemon, "_big_picture", None)
    return bp if isinstance(bp, BigPicture) else None


def levar_o_big_picture(
    daemon: Any,
    fonte: str | None,
    botoes: frozenset[str],
    soltos: frozenset[str] = frozenset(),
) -> tuple[frozenset[str], frozenset[str]]:
    bp = da_big_picture(daemon)
    if bp is None:
        return botoes, soltos
    return bp.rotear(daemon, fonte, botoes, soltos)
