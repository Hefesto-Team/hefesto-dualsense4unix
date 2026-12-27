from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

RENOVA_EM_S = 1.0
VALE_POR_S = 3.0
VARREDURAS_POR_PERGUNTA = 3


def _um_jogo_segura(daemon: Any, pad: Any) -> bool:
    from hefesto_dualsense4unix.daemon.lifecycle import _os_pads_por_alvo

    for _ in range(VARREDURAS_POR_PERGUNTA):
        pads = _os_pads_por_alvo(daemon)
        if any(pads.get(alvo) is pad for alvo in daemon._jogos_nos_pads()):
            return True
    return False


class QuemJogaNoPad:
    def __init__(
        self, daemon: Any, ao_responder: Callable[[], None],
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._daemon = daemon
        self._ao_responder = ao_responder
        self._relogio = relogio
        self._trava = threading.Lock()
        self._respostas: dict[int, tuple[Any, bool, float]] = {}
        self._pedidos: dict[int, Any] = {}
        self._em_voo = False

    def segura_ou_nao_se_sabe(self, pad: Any) -> bool:
        if pad is None or not callable(getattr(self._daemon, "_jogos_nos_pads", None)):
            return False
        with self._trava:
            agora = self._relogio()
            self._respostas = {
                chave: r for chave, r in self._respostas.items() if agora - r[2] < VALE_POR_S
            }
            visto = self._respostas.get(id(pad))
            if visto is None or agora - visto[2] >= RENOVA_EM_S:
                self._pedidos[id(pad)] = pad
            nasce = bool(self._pedidos) and not self._em_voo
            self._em_voo = self._em_voo or nasce
        if nasce:
            threading.Thread(
                target=self._responder, name="hefesto-quem-joga", daemon=True
            ).start()
        return visto is None or visto[1]

    def _responder(self) -> None:
        while True:
            with self._trava:
                if not self._pedidos:
                    self._em_voo = False
                    return
                _chave, pad = self._pedidos.popitem()
            try:
                segura = _um_jogo_segura(self._daemon, pad)
            except Exception as exc:
                segura = False
                logger.warning("jogo_no_pad_nao_se_leu", err=str(exc))
            with self._trava:
                self._respostas[id(pad)] = (pad, segura, self._relogio())
            self._ao_responder()
