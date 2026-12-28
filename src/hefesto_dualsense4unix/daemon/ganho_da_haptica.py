from __future__ import annotations

import contextlib
import time
from collections.abc import Callable
from typing import Any

from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

TETO_DO_APARELHO = 0.9
SEGURA_O_PICO_S = 10.0
PASSO_DO_TETO = 0.05

def _chave(uniq: str | None) -> str | None:
    if not uniq:
        return None
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    with contextlib.suppress(Exception):
        return norm_mac(uniq) or None
    return None


class GanhoDaHaptica:
    def __init__(self) -> None:
        self._escritos: dict[str, int] = {}
        self._pelo_carregador: str | None = None
        self._teto: float | None = None
        self._em_economia: frozenset[str] = frozenset()
        self._politicas: dict[str, str] = {}
        self._politica_global: str | None = None
        self._daemon: Any = None
        self._versao = 0
        self._avisados: list[Callable[[], object]] = []
        self._picos: dict[str, tuple[float, float]] = {}
        self._relogio: Callable[[], float] = time.monotonic

    @property
    def versao(self) -> int:
        return self._versao

    def avisar(self, quem: Callable[[], object]) -> Callable[[], None]:
        self._avisados.append(quem)

        def desfazer() -> None:
            with contextlib.suppress(ValueError):
                self._avisados.remove(quem)

        return desfazer

    def _mudou(self) -> None:
        self._versao += 1
        for quem in list(self._avisados):
            with contextlib.suppress(Exception):
                quem()

    def ler_do_perfil(self, controllers: Any) -> None:
        from hefesto_dualsense4unix.profiles.schema import (
            pcts_da_haptica_dos_controles,
            politicas_dos_controles,
        )

        mapa: dict[str, int] = {}
        politicas: dict[str, str] = {}
        with contextlib.suppress(Exception):
            for uniq, pct in pcts_da_haptica_dos_controles(controllers).items():
                chave = _chave(uniq)
                if chave is not None:
                    mapa[chave] = pct
            for uniq, politica in politicas_dos_controles(controllers).items():
                chave = _chave(uniq)
                if chave is not None:
                    politicas[chave] = politica
        mudou = mapa != self._escritos or politicas != self._politicas
        self._escritos = mapa
        self._politicas = politicas
        if mudou:
            self._mudou()

    def ler_do_daemon(self, daemon: Any, *, forcar: bool = False) -> None:
        self.ler_o_teto(daemon)
        controllers: Any = None
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.profiles.loader import load_profile, perfil_em_disco
            from hefesto_dualsense4unix.profiles.manager import nome_do_perfil_que_grava

            store = getattr(daemon, "store", None)
            nome = nome_do_perfil_que_grava(getattr(store, "active_profile", None))
            perfil = perfil_em_disco(nome) if nome else None
            if perfil is None and nome:
                if not forcar and self._pelo_carregador == nome:
                    return
                self._pelo_carregador = nome
                perfil = load_profile(nome)
            else:
                self._pelo_carregador = None
            from hefesto_dualsense4unix.profiles.o_padrao_do_computador import (
                o_computador,
                o_que_vale,
            )

            controllers = (
                getattr(o_que_vale(perfil), "controllers", None)
                if perfil is not None else o_computador().controles or None
            )
        self.ler_do_perfil(controllers)

    def ler_o_teto(self, daemon: Any) -> None:
        self._daemon = daemon
        antes = (self._teto, self._politica_global, self._em_economia)
        teto: float | None = None
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.core.rumble import (
                _orcamento_declarado,
                teto_do_orcamento,
            )

            teto = teto_do_orcamento(_orcamento_declarado(getattr(daemon, "config", None)))
        self._teto = teto
        politica = getattr(getattr(daemon, "config", None), "rumble_policy", None)
        self._politica_global = politica if isinstance(politica, str) else None
        ligados: frozenset[str] = frozenset()
        with contextlib.suppress(Exception):
            from hefesto_dualsense4unix.profiles.schema import controles_em_economia

            ligados = frozenset(c for c in (_chave(u) for u in controles_em_economia()) if c)
        self._em_economia = ligados
        if antes != (self._teto, self._politica_global, self._em_economia):
            self._mudou()

    def _teto_de(self, uniq: str | None) -> float | None:
        if self._teto is not None:
            return self._teto
        chave = _chave(uniq)
        if chave is None or chave not in self._em_economia:
            return None
        from hefesto_dualsense4unix.core.rumble import _ORCAMENTO_COM_TETO, teto_do_orcamento

        return teto_do_orcamento(_ORCAMENTO_COM_TETO)

    def _vale_o_padrao(self, uniq: str | None) -> bool:
        from hefesto_dualsense4unix.core.rumble import vale_o_padrao

        chave = _chave(uniq)
        propria = self._politicas.get(chave) if chave is not None else None
        return vale_o_padrao(propria or self._politica_global)

    def pct_guardado(self, uniq: str | None) -> int:
        from hefesto_dualsense4unix.profiles.schema import HAPTICA_PCT_PADRAO

        chave = _chave(uniq)
        if chave is None:
            return HAPTICA_PCT_PADRAO
        return self._escritos.get(chave, HAPTICA_PCT_PADRAO)

    def pct(self, uniq: str | None) -> int:
        if self._vale_o_padrao(uniq):
            from hefesto_dualsense4unix.profiles.schema import HAPTICA_PCT_PADRAO

            return HAPTICA_PCT_PADRAO
        return self.pct_guardado(uniq)

    def fator_sem_a_economia(self, uniq: str | None) -> float:
        from hefesto_dualsense4unix.profiles.schema import fator_da_haptica

        return fator_da_haptica(self.pct(uniq))

    def fator_nosso(self, uniq: str | None) -> float:
        from hefesto_dualsense4unix.core.rumble import _sob_o_teto

        return _sob_o_teto(self.fator_sem_a_economia(uniq), self._teto_de(uniq))

    def economia_vale_em(self, uniq: str | None) -> bool:
        return self._teto_de(uniq) is not None

    def fator(self, uniq: str | None) -> float:
        return min(self.fator_sem_o_pico(uniq), self._ate_onde_o_pico_deixa(uniq))

    def fator_sem_o_pico(self, uniq: str | None) -> float:
        nosso = self.fator_nosso(uniq)
        if not self.economia_vale_em(uniq) or not self._o_pad_e_xbox(uniq):
            return nosso
        from hefesto_dualsense4unix.core.rumble import ganho_da_via_no_xbox

        return max(nosso, ganho_da_via_no_xbox(self.fator_sem_a_economia(uniq)))

    def _ate_onde_o_pico_deixa(self, uniq: str | None) -> float:
        chave = _chave(uniq)
        visto = self._picos.get(chave) if chave is not None else None
        if visto is None or self._relogio() > visto[1] or visto[0] <= 0.0:
            return float("inf")
        degraus = int(TETO_DO_APARELHO / visto[0] / PASSO_DO_TETO)
        return max(1.0, degraus * PASSO_DO_TETO)

    def ver_o_pico(self, uniq: str | None, pico: float) -> None:
        chave = _chave(uniq)
        if chave is None:
            return
        agora = self._relogio()
        antes = self.fator(chave)
        visto = self._picos.get(chave)
        if visto is None or agora > visto[1] or pico >= visto[0]:
            if pico * self.fator_sem_o_pico(chave) > TETO_DO_APARELHO:
                self._picos[chave] = (float(pico), agora + SEGURA_O_PICO_S)
            elif visto is not None and agora > visto[1]:
                self._picos.pop(chave, None)
        if self.fator(chave) != antes:
            self._mudou()

    def _o_pad_e_xbox(self, uniq: str | None) -> bool:
        daemon = self._daemon
        if daemon is None or not uniq:
            return False
        try:
            from hefesto_dualsense4unix.daemon.subsystems.rumble import _o_pad_do_jogo_de

            return getattr(_o_pad_do_jogo_de(daemon, uniq), "backend", None) == "uinput"
        except Exception:
            return False

    def pct_que_vale(self, uniq: str | None) -> int:
        from hefesto_dualsense4unix.profiles.schema import pct_do_fator_da_haptica

        return pct_do_fator_da_haptica(self.fator_nosso(uniq))


GANHO = GanhoDaHaptica()

