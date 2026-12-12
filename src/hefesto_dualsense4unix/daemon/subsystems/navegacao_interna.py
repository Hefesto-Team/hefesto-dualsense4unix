from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from hefesto_dualsense4unix.core import filtro_de_botao
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

TIPO_INTERNA = "interna"
TIPO_COMPUTADOR = "computador"
TIPOS = (TIPO_INTERNA, TIPO_COMPUTADOR)

PRAZO_DO_FOCO_S = 1.0

TOQUES: dict[str, str] = {
    "r1": "r1",
    "l1": "l1",
    "cross": "x",
    "circle": "o",
    "square": "quadrado",
    "triangle": "triangulo",
    "dpad_up": "cima",
    "dpad_down": "baixo",
    "dpad_left": "esquerda",
    "dpad_right": "direita",
    "options": "start",
}
BOTOES_QUE_NAVEGAM = frozenset(TOQUES)

BOTOES_DO_ALT_TAB = frozenset({"r1", "l1"})

BOTOES_DE_QUEM_NAVEGA_O_PC = BOTOES_DO_ALT_TAB | frozenset({"options"})


class NavegacaoInterna:
    def __init__(
        self,
        *,
        ligada: bool = True,
        tipo: str = TIPO_INTERNA,
        interna: bool = True,
        uso_geral: bool = True,
        relogio: Callable[[], float] = time.monotonic,
        relogio_das_bordas: Callable[[], float] = time.time,
    ) -> None:
        self.ligada = bool(ligada)
        self.tipo = tipo if tipo in TIPOS else TIPO_INTERNA
        self.interna = bool(interna)
        self.uso_geral = bool(uso_geral)
        self._relogio = relogio
        self._lock = threading.Lock()
        self._foco_ate = float("-inf")
        self._relogio_das_bordas = relogio_das_bordas
        self._vistos: dict[str, dict[str, int]] = {}
        self._bordas_vistas: dict[str, int] = {}
        self._toques: dict[str, dict[str, int]] = {}

    @classmethod
    def da_sessao(cls) -> NavegacaoInterna:
        from hefesto_dualsense4unix.utils.session import (
            load_navegacao_interna,
            load_permitidas,
            save_navegacao_interna,
        )

        ligada, tipo = load_navegacao_interna()
        interna, uso_geral, guardadas = load_permitidas()
        if not guardadas:
            save_navegacao_interna(ligada, tipo, interna=interna, uso_geral=uso_geral)
        return cls(ligada=ligada, tipo=tipo, interna=interna, uso_geral=uso_geral)

    def definir(
        self,
        *,
        ligada: bool | None = None,
        tipo: str | None = None,
        interna: bool | None = None,
        uso_geral: bool | None = None,
    ) -> None:
        if tipo is not None and tipo not in TIPOS:
            raise ValueError(f"tipo de navegação desconhecido: {tipo!r}")
        if ligada is not None:
            self.ligada = bool(ligada)
        if tipo is not None:
            self.tipo = tipo
        if interna is not None:
            self.interna = bool(interna)
        if uso_geral is not None:
            self.uso_geral = bool(uso_geral)
        from hefesto_dualsense4unix.utils.session import save_navegacao_interna

        save_navegacao_interna(
            self.ligada, self.tipo, interna=self.interna, uso_geral=self.uso_geral)
        logger.info("navegacao_interna_definida", ligada=self.ligada, tipo=self.tipo,
                    interna=self.interna, uso_geral=self.uso_geral)

    def declarar_foco(self, ativa: bool) -> None:
        with self._lock:
            self._foco_ate = (
                self._relogio() + PRAZO_DO_FOCO_S if ativa else float("-inf")
            )

    def foco_vivo(self) -> bool:
        with self._lock:
            return self._relogio() <= self._foco_ate

    def age(self) -> bool:
        return self.ligada and self.interna and self.foco_vivo()

    def roubar(self, botoes: frozenset[str]) -> frozenset[str]:
        if not botoes or not self.age():
            return botoes
        return botoes - BOTOES_QUE_NAVEGAM

    def calar_o_alt_tab(
        self, botoes: frozenset[str], *, mouse_ligado: bool
    ) -> frozenset[str]:
        if not botoes or not self.age():
            return botoes
        return botoes - (BOTOES_DE_QUEM_NAVEGA_O_PC if mouse_ligado else BOTOES_QUE_NAVEGAM)

    def contar(
        self,
        apertos_por_uniq: Mapping[str, Mapping[str, int] | None],
        bordas_por_uniq: Mapping[str, object] | None = None,
        dono: object = None,
    ) -> None:
        agindo = self.age()
        with self._lock:
            for uniq, apertos in apertos_por_uniq.items():
                if not isinstance(apertos, Mapping):
                    continue
                filtrados = self._os_que_o_filtro_conta(
                    dono, uniq, (bordas_por_uniq or {}).get(uniq))
                vistos = self._vistos.get(uniq, {})
                toques = self._toques.setdefault(uniq, dict.fromkeys(TOQUES.values(), 0))
                novos: dict[str, int] = {}
                for botao, nome in TOQUES.items():
                    agora = int(apertos.get(botao, 0) or 0)
                    novos[botao] = agora
                    if not agindo or uniq not in self._vistos:
                        continue
                    antes = vistos.get(botao, 0)
                    if filtrados is not None:
                        toques[nome] += filtrados.get(botao, 0)
                    else:
                        toques[nome] += agora - antes if agora >= antes else agora
                self._vistos[uniq] = novos

    def _os_que_o_filtro_conta(
        self, dono: object, uniq: str, bordas: object
    ) -> dict[str, int] | None:
        if not isinstance(bordas, tuple) or (not bordas and uniq not in self._bordas_vistas):
            return None
        vista = self._bordas_vistas.get(uniq, 0)
        if bordas and bordas[-1][0] < vista:
            vista = 0
        novas = [(nome, apertou, quando) for numero, nome, apertou, quando in bordas
                 if numero > vista and nome in BOTOES_QUE_NAVEGAM]
        if bordas:
            self._bordas_vistas[uniq] = bordas[-1][0]
        return filtro_de_botao.apertos_das_bordas(dono, uniq, novas, self._relogio_das_bordas())

    def toques(self, uniqs: Iterable[str] | None = None) -> dict[str, dict[str, int]]:
        with self._lock:
            escolhidos = self._toques if uniqs is None else {
                u: self._toques[u] for u in uniqs if u in self._toques
            }
            return {u: dict(t) for u, t in escolhidos.items()}

    def bloco(self) -> dict[str, Any]:
        return {"interna_ligada": self.ligada, "tipo": self.tipo, "foco": self.foco_vivo(),
                "interna": self.interna, "uso_geral": self.uso_geral}


def da_navegacao(daemon: Any) -> NavegacaoInterna | None:
    nav = getattr(daemon, "_navegacao_interna", None)
    return nav if isinstance(nav, NavegacaoInterna) else None


def alternar_pelo_gesto(daemon: Any, quem: str | None = None) -> bool | None:
    de = {"de": quem} if quem else {}
    nav = da_navegacao(daemon)
    if nav is None:
        return None
    if not nav.foco_vivo():
        logger.info("navegacao_trava_sem_janela", **de)
        return None
    ligar = not nav.ligada
    nav.definir(ligada=ligar)
    logger.info(
        "navegacao_destravada_pelo_controle" if ligar else "navegacao_travada_pelo_controle",
        **de)
    return ligar


def uso_geral_vale(daemon: Any) -> bool:
    nav = da_navegacao(daemon)
    return True if nav is None else nav.uso_geral


def roubar_o_que_navega(
    daemon: Any, botoes: frozenset[str], soltos: frozenset[str]
) -> tuple[frozenset[str], frozenset[str]]:
    nav = da_navegacao(daemon)
    if nav is None:
        return botoes, soltos
    return nav.roubar(botoes), nav.roubar(soltos)
