"""O modo de uma mão: a regra pura do ``uma_mao.ligar`` das extensões (reflexo, pedido, rampa,
dívida do clique e o pedido que vale). Quem emite é ``daemon/subsystems/mouse.py``; quem cala o
controle pergunta :meth:`PedidoQueVale.vale`."""
from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final

from hefesto_dualsense4unix.core import acoes_de_botao as acoes
from hefesto_dualsense4unix.core.ativacao_de_botao import (
    LIMIAR_DO_GATILHO,
    LIMIAR_DO_GATILHO_SOLTO,
    PULSO_S,
)
from hefesto_dualsense4unix.core.keyboard_mappings import TOKEN_TOGGLE_OSK
from hefesto_dualsense4unix.core.limites_do_mouse import MOUSE_SPEED_MAX, MOUSE_SPEED_MIN
from hefesto_dualsense4unix.integrations.uinput_mouse import (
    EIXO_DIREITO,
    EIXO_ESQUERDO,
    TOKEN_CURSOR,
)

DIREITA: Final = "direita"
ESQUERDA: Final = "esquerda"
DESLIGADA: Final = "desligada"
CAMPO_MAO: Final = "mao"  # (noqa-acento)
CAMPO_ACAO: Final = "acao"  # (noqa-acento)
MAOS: Final = (DIREITA, ESQUERDA)

FAIXA_DO_PRAZO_MS: Final = (1, 2000)
FAIXA_DA_VELOCIDADE: Final = (MOUSE_SPEED_MIN, MOUSE_SPEED_MAX)
FAIXA_DO_CPS: Final = (1, 1000)
FAIXA_ATE_O_TETO_MS: Final = (0, 60000)
TETO_DE_BOTOES: Final = 20
TETO_DA_DIVIDA: Final = 2.0
FOLGA: Final = 1e-9

SOLTOU_PELO_PEDIDO: Final = "desligada"
SOLTOU_PELO_PRAZO: Final = "prazo"
SOLTOU_PELA_EXTENSAO: Final = "extensão"
SOLTOU_PELO_MODO: Final = "modo"
SOLTOU_PELO_LACO: Final = "laco"

_PARES: Final = (
    ("triangle", "dpad_up"), ("cross", "dpad_down"), ("circle", "dpad_left"),
    ("square", "dpad_right"), ("r1", "l1"), ("r2", "l2"), ("r3", "l3"),
    (EIXO_DIREITO, EIXO_ESQUERDO), ("options", "create"),
    ("touchpad_right_press", "touchpad_left_press"),
    ("touchpad_middle_press", "touchpad_middle_press"), (acoes.BOTAO_PS, acoes.BOTAO_PS),
)
REFLEXO: Final[Mapping[str, str]] = MappingProxyType(
    {**dict(_PARES), **{la: ca for ca, la in _PARES}})

GATILHO_DA_MAO: Final[Mapping[str, str]] = MappingProxyType({DIREITA: "r2", ESQUERDA: "l2"})
ANALOGICO_DA_MAO: Final[Mapping[str, str]] = MappingProxyType(
    {DIREITA: EIXO_DIREITO, ESQUERDA: EIXO_ESQUERDO})
BOTOES_DO_MAPA: Final = frozenset(acoes.BOTOES) - {
    GATILHO_DA_MAO[DIREITA], acoes.BOTAO_PS, EIXO_DIREITO, EIXO_ESQUERDO}


def _acoes_do_pedido() -> tuple[str, ...]:
    """A lista fechada, de ``acoes_de_botao.ACOES``: cliques, teclas só ``KEY_*``, OSK e nada."""
    do_mouse = [t for t, (grupo, _r) in acoes.ACOES.items()
                if grupo == acoes.GRUPO_MOUSE and t.startswith("BTN_")]
    do_teclado = [t for t, (grupo, _r) in acoes.ACOES.items()
                  if grupo == acoes.GRUPO_TECLADO
                  and all(p.startswith("KEY_") for p in t.split("+"))]
    return (*do_mouse, *do_teclado, TOKEN_TOGGLE_OSK, acoes.TOKEN_NADA)


ACOES: Final = _acoes_do_pedido()
ACAO_DO_AUTO_CLIQUE: Final = "BTN_LEFT"


def refletir(botao: str) -> str:
    """O botão do outro lado pelo eixo do meio (o de fora pelo de fora); é uma involução."""
    return REFLEXO[botao]


def cps_maximo(poll_hz: int) -> int:
    """O teto de cliques por segundo que o laço entrega: um tique aperta e o seguinte solta."""
    return max(1, int(poll_hz) // 2)


@dataclass(frozen=True)
class AutoClique:
    """O gatilho que clica sem parar: o botão físico, a ação e a rampa pelo tempo segurado."""

    botao: str
    acao: str
    inicio_cps: float
    teto_cps: float
    ate_o_teto_ms: int

    def ritmo(self, segurado_s: float) -> float:
        """O ritmo após ``segurado_s``: em reta do início ao teto em ``ate_o_teto_ms``."""
        if self.ate_o_teto_ms <= 0:
            return self.teto_cps
        parte = min(1.0, max(0.0, segurado_s) * 1000.0 / self.ate_o_teto_ms)
        return self.inicio_cps + (self.teto_cps - self.inicio_cps) * parte

    def valendo(self) -> dict[str, Any]:
        return {"botao": self.botao, CAMPO_ACAO: self.acao, "inicio_cps": _enxuto(self.inicio_cps),
                "teto_cps": _enxuto(self.teto_cps), "ate_o_teto_ms": self.ate_o_teto_ms}


@dataclass(frozen=True)
class Pedido:
    """O pedido conferido: botões físicos (depois do reflexo) e ritmos no teto do laço."""

    mao: str
    ate_ms: int
    velocidade: int
    botoes: tuple[tuple[str, str], ...] = ()
    auto_clique: AutoClique | None = None

    @property
    def analogico(self) -> str:
        return ANALOGICO_DA_MAO[self.mao]

    @property
    def gatilho(self) -> str:
        return GATILHO_DA_MAO[self.mao]

    def tabela(self) -> dict[str, str]:
        """As 22 linhas de ``button_actions``: cursor no analógico da mão, a ação do auto-clique no
        gatilho, o mapa e ``__NADA__`` no resto (a linha omitida voltaria ao de fábrica)."""
        linhas = dict.fromkeys(acoes.BOTOES, acoes.TOKEN_NADA)
        linhas[self.analogico] = TOKEN_CURSOR
        linhas.update(self.botoes)
        if self.auto_clique is not None:
            linhas[self.auto_clique.botao] = self.auto_clique.acao
        return linhas

    def o_mesmo_mapa(self, outro: Pedido) -> bool:
        """``outro`` segura as mesmas teclas e cliques nos mesmos botões?"""
        return self.tabela() == outro.tabela()

    def valendo(self) -> dict[str, Any]:
        """O que passou a valer, para a resposta: os nomes físicos e os ritmos entregues."""
        fora: dict[str, Any] = {
            "ate_ms": self.ate_ms,
            "cursor": {"analogico": self.analogico, "velocidade": self.velocidade},
            "botoes": dict(self.botoes),
        }
        if self.auto_clique is not None:
            fora["auto_clique"] = self.auto_clique.valendo()
        return fora


def _enxuto(numero: float) -> float | int:
    return int(numero) if float(numero).is_integer() else round(float(numero), 2)


def _inteiro(valor: Any, campo: str, faixa: tuple[int, int]) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int) or not faixa[0] <= valor <= faixa[1]:
        raise ValueError(f"{campo} pede um inteiro de {faixa[0]} a {faixa[1]}")
    return valor


def _numero(valor: Any, campo: str, faixa: tuple[float, float]) -> float:
    if (isinstance(valor, bool) or not isinstance(valor, (int, float))
            or not faixa[0] <= valor <= faixa[1]):
        raise ValueError(f"{campo} pede um número de {faixa[0]} a {faixa[1]}")
    return float(valor)


def _grupo(params: Mapping[str, Any], campo: str, aceitos: frozenset[str]) -> Mapping[str, Any]:
    grupo = params.get(campo)
    if not isinstance(grupo, Mapping):
        raise ValueError(f"{campo} pede um objeto")
    de_fora = sorted(str(c) for c in grupo if c not in aceitos)
    if de_fora:
        raise ValueError(f"{campo}.{de_fora[0]} não é campo do pedido")
    return grupo


def _acao(token: Any, campo: str) -> str:
    if not isinstance(token, str) or token not in ACOES:
        raise ValueError(f"{campo} pede uma ação da lista fechada")
    return token


_CAMPOS: Final = frozenset({CAMPO_MAO, "ate_ms", "cursor", "botoes", "auto_clique"})
_DO_CURSOR: Final = frozenset({"velocidade"})
_DO_AUTO_CLIQUE: Final = frozenset({CAMPO_ACAO, "inicio_cps", "teto_cps", "ate_o_teto_ms"})


def ler(params: Mapping[str, Any], *, cps_maximo: int, velocidade: int) -> Pedido | None:
    """O ``params`` conferido, ou ``None`` com ``desligada``; ``ValueError`` diz o campo errado.
    Os botões vêm com os nomes da mão direita e saem refletidos na esquerda; os ritmos saem
    limitados por ``cps_maximo``, e ``velocidade`` vale sem ``cursor.velocidade``."""
    mao = params.get(CAMPO_MAO)
    if mao == DESLIGADA:
        return None
    if mao not in MAOS:
        raise ValueError(f'{CAMPO_MAO} pede "direita", "esquerda" ou "desligada"')
    de_fora = sorted(str(c) for c in params if c not in _CAMPOS)
    if de_fora:
        raise ValueError(f"{de_fora[0]} não é campo do pedido")
    ate_ms = _inteiro(params.get("ate_ms"), "ate_ms", FAIXA_DO_PRAZO_MS)
    if "cursor" in params:
        cursor = _grupo(params, "cursor", _DO_CURSOR)
        if "velocidade" in cursor:
            velocidade = _inteiro(
                cursor["velocidade"], "cursor.velocidade", FAIXA_DA_VELOCIDADE)
    botoes: dict[str, str] = {}
    if "botoes" in params:
        mapa = params["botoes"]
        if not isinstance(mapa, Mapping) or len(mapa) > TETO_DE_BOTOES:
            raise ValueError(f"botoes pede um objeto de até {TETO_DE_BOTOES} pares")
        for nome, token in mapa.items():
            if nome not in BOTOES_DO_MAPA:
                raise ValueError(f"botoes.{nome} não é botão do mapa")
            fisico = nome if mao == DIREITA else refletir(nome)
            botoes[fisico] = _acao(token, f"botoes.{nome}")
    auto = None
    if "auto_clique" in params:
        grupo = _grupo(params, "auto_clique", _DO_AUTO_CLIQUE)
        teto = _numero(grupo.get("teto_cps"), "auto_clique.teto_cps", FAIXA_DO_CPS)
        inicio = _numero(
            grupo.get("inicio_cps"), "auto_clique.inicio_cps", (FAIXA_DO_CPS[0], teto))
        auto = AutoClique(
            botao=GATILHO_DA_MAO[mao],
            acao=_acao(grupo.get(CAMPO_ACAO, ACAO_DO_AUTO_CLIQUE), f"auto_clique.{CAMPO_ACAO}"),
            inicio_cps=min(inicio, float(cps_maximo)),
            teto_cps=min(teto, float(cps_maximo)),
            ate_o_teto_ms=_inteiro(
                grupo.get("ate_o_teto_ms"), "auto_clique.ate_o_teto_ms", FAIXA_ATE_O_TETO_MS),
        )
    return Pedido(mao=mao, ate_ms=ate_ms, velocidade=velocidade,
                  botoes=tuple(sorted(botoes.items())), auto_clique=auto)


class Clique:
    """A batida do auto-clique de um controle: histerese do gatilho, rampa pelo tempo e dívida
    de cliques (um aperto por clique devido: satura no teto do laço e nunca dobra)."""

    def __init__(self) -> None:
        self.desde: float | None = None
        self._antes = 0.0
        self._divida = 0.0
        self._solta_em: float | None = None
        self._segurando = False

    def tique(self, auto: AutoClique, curso: int, agora: float) -> bool:
        """O clique está apertado neste tique? Aperta no limiar, solta abaixo da metade; o primeiro
        sai no aperto e cada um dura meio período (até ``PULSO_S``) ou até o seguinte vencer."""
        self._segurando = curso >= (
            LIMIAR_DO_GATILHO_SOLTO if self._segurando else LIMIAR_DO_GATILHO)
        if not self._segurando:
            self.desde = self._solta_em = None
            self._divida = 0.0
            return False
        ganho = 0.0
        if self.desde is None:
            self.desde, self._divida = agora, 1.0
        else:
            ganho = max(0.0, auto.ritmo(agora - self.desde) * (agora - self._antes))
            self._divida = min(self._divida + ganho, TETO_DA_DIVIDA)
        self._antes = agora
        if self._solta_em is not None:
            if agora < self._solta_em - FOLGA and self._divida + ganho < 1.0 - FOLGA:
                return True
            self._solta_em = None
            return False
        if self._divida < 1.0 - FOLGA:
            return False
        self._divida -= 1.0
        self._solta_em = agora + min(PULSO_S, 0.5 / auto.ritmo(agora - self.desde))
        return True


class PedidoQueVale:
    """O pedido de uma mão que vale no processo: um dono por vez, com prazo do relógio (vencido,
    vale «não» sem ninguém apagar); com o laço sem atender, fica guardado e não vale."""

    def __init__(self, relogio: Callable[[], float] = time.monotonic) -> None:
        self.relogio = relogio
        self._trava = threading.Lock()
        self._vivo: tuple[str, Pedido, float] | None = None
        self._atende = True
        self._motivo: str | None = None

    def _de_agora(self) -> tuple[str, Pedido, float] | None:
        vivo = self._vivo
        return vivo if vivo is not None and self.relogio() < vivo[2] else None

    def dono(self) -> str | None:
        """Quem tem o pedido dentro do prazo, ou ninguém."""
        vivo = self._de_agora()
        return None if vivo is None else vivo[0]

    def pedir(self, dono: str, pedido: Pedido) -> None:
        """Guarda o estado de ``dono`` até ``ate_ms``; ``ValueError`` com outro dono no prazo."""
        with self._trava:
            outro = self.dono()
            if outro not in (None, dono):
                raise ValueError(outro)
            self._vivo = (dono, pedido, self.relogio() + pedido.ate_ms / 1000.0)
            self._motivo = None

    def soltar(self, dono: str | None = None, motivo: str = SOLTOU_PELA_EXTENSAO) -> bool:
        """Tira o pedido de ``dono`` (o de qualquer um, sem ``dono``). Diz se havia."""
        with self._trava:
            vivo = self._vivo
            if vivo is None or dono not in (None, vivo[0]):
                return False
            self._vivo, self._motivo = None, motivo
            return True

    def atender(self, sim: bool) -> None:
        """O laço atende neste tique? Pausado, na carência e parado, não."""
        self._atende = bool(sim)

    def vale(self) -> Pedido | None:
        """O pedido que vale agora: tem dono, está no prazo e o laço atende."""
        if self._vivo is None or not self._atende:
            return None
        vivo = self._de_agora()
        return None if vivo is None else vivo[1]

    def motivo(self) -> str:
        """Por que deixou de valer: o que quem soltou disse, o laço parado ou o prazo."""
        if self._motivo is not None:
            return self._motivo
        return SOLTOU_PELO_PRAZO if self._atende else SOLTOU_PELO_LACO


UMA_MAO = PedidoQueVale()


__all__ = [
    "ACOES",
    "ANALOGICO_DA_MAO",
    "BOTOES_DO_MAPA",
    "CAMPO_ACAO",
    "CAMPO_MAO",
    "DESLIGADA",
    "DIREITA",
    "ESQUERDA",
    "FAIXA_ATE_O_TETO_MS",
    "FAIXA_DA_VELOCIDADE",
    "FAIXA_DO_CPS",
    "FAIXA_DO_PRAZO_MS",
    "GATILHO_DA_MAO",
    "MAOS",
    "REFLEXO",
    "SOLTOU_PELA_EXTENSAO",
    "SOLTOU_PELO_LACO",
    "SOLTOU_PELO_MODO",
    "SOLTOU_PELO_PEDIDO",
    "SOLTOU_PELO_PRAZO",
    "TETO_DE_BOTOES",
    "UMA_MAO",
    "AutoClique",
    "Clique",
    "Pedido",
    "PedidoQueVale",
    "cps_maximo",
    "ler",
    "refletir",
]
