"""O Modo acessível, puro: o pedido do ``acessivel.ligar``, o estado de cada controle e a batida."""
from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Final

from hefesto_dualsense4unix.core import acoes_de_botao as acoes
from hefesto_dualsense4unix.core import troca_do_analogico as troca
from hefesto_dualsense4unix.core.ativacao_de_botao import (
    LIMIAR_DO_GATILHO,
    LIMIAR_DO_GATILHO_SOLTO,
    PULSO_S,
)
from hefesto_dualsense4unix.core.keyboard_mappings import TOKEN_TOGGLE_OSK
from hefesto_dualsense4unix.core.limites_do_mouse import (
    MOUSE_SPEED_MAX,
    MOUSE_SPEED_MIN,
    SCROLL_SPEED_MAX,
    SCROLL_SPEED_MIN,
)
from hefesto_dualsense4unix.integrations.uinput_mouse import (
    EIXO_DIREITO,
    EIXO_ESQUERDO,
    TOKEN_CURSOR,
)

DIREITA: Final = "direita"
ESQUERDA: Final = "esquerda"
DESLIGADA: Final = "desligada"
CAMPO_MAO: Final = "mao"  # (noqa-acento)
CANAL: Final = "acessivel"  # (noqa-acento)
PERMISSAO: Final = f"pedir:{CANAL}"
CAMPO_ACAO: Final = "acao"  # (noqa-acento)
MAOS: Final = (DIREITA, ESQUERDA)

FAIXA_DO_PRAZO_MS: Final = (1, 2000)
FAIXA_DA_VELOCIDADE: Final = (MOUSE_SPEED_MIN, MOUSE_SPEED_MAX)
FAIXA_DA_ROLAGEM: Final = (SCROLL_SPEED_MIN, SCROLL_SPEED_MAX)
FAIXA_DO_CPS: Final = (1, 1000)
FAIXA_ATE_O_TETO_MS: Final = (0, 60000)
CURSO_CHEIO: Final = 255
FAIXA_DO_CURSO_ATE_O_TETO: Final = (LIMIAR_DO_GATILHO + 1, CURSO_CHEIO)
TETO_DE_BOTOES: Final = 20
TETO_DA_DIVIDA: Final = 2.0
FOLGA: Final = 1e-9

ACELERA_PELO_TEMPO: Final = "tempo"
ACELERA_PELA_FORCA: Final = "forca"
ACELERAS: Final = (ACELERA_PELO_TEMPO, ACELERA_PELA_FORCA)
ATIVA_SEGURANDO: Final = "segurando"
ATIVA_ALTERNANDO: Final = "alternando"
ATIVARES: Final = (ATIVA_SEGURANDO, ATIVA_ALTERNANDO)
NO_CURSOR: Final = "cursor"
NA_ROLAGEM: Final = "rolagem"

SOLTOU_PELO_PEDIDO: Final = "desligada"
SOLTOU_PELO_PRAZO: Final = "prazo"
SOLTOU_PELA_EXTENSAO: Final = "extensão"
SOLTOU_PELO_MODO: Final = "modo"
SOLTOU_PELO_LACO: Final = "laco"
SOLTOU_O_CONTROLE: Final = "controle"
SOLTOU_O_ESTADO_NOVO: Final = "estado_novo"
SOLTOU_O_SEGUNDO_APERTO: Final = "segundo_aperto"

CAUSAS_DA_SOLTURA: Final[Mapping[str, str]] = MappingProxyType({
    SOLTOU_PELO_PEDIDO: "a extensão manda a mão desligada: solta tudo de todos os controles",
    SOLTOU_PELO_PRAZO: "o prazo vence sem renovação: solta tudo de todos os controles",
    SOLTOU_PELA_EXTENSAO: "a conexão cai ou a extensão é desligada: solta tudo de todos",
    SOLTOU_PELO_MODO: "o Modo Nativo ou o Steam Input liga: solta tudo de todos os controles",
    SOLTOU_PELO_LACO: "o serviço pausa ou para: solta tudo de todos os controles",
    SOLTOU_O_CONTROLE: "o controle sai: solta tudo daquele controle, e os outros seguem",
    SOLTOU_O_ESTADO_NOVO: "o estado novo muda a mão, o mapa, o ativar ou o gesto da rolagem: "
                          "solta tudo e vale o estado novo",
    SOLTOU_O_SEGUNDO_APERTO: "o segundo aperto desliga o auto-clique alternado do controle",
})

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
GATILHOS: Final = frozenset(GATILHO_DA_MAO.values())
BOTOES_DO_MAPA: Final = frozenset(acoes.BOTOES) - {acoes.BOTAO_PS, EIXO_DIREITO, EIXO_ESQUERDO}
PECAS_DO_ACORDE: Final = ("r1", GATILHO_DA_MAO[DIREITA])

CLIQUE_ESQUERDO: Final = "BTN_LEFT"
TOKEN_ALTERNAR_ROLAGEM: Final = "__ALTERNAR_ROLAGEM__"
TOKEN_PRENDER_CLIQUE: Final = "__PRENDER_CLIQUE__"
TOKEN_AUTO_CLIQUE: Final = "__AUTO_CLIQUE__"
DO_MOTOR: Final = frozenset({TOKEN_ALTERNAR_ROLAGEM, TOKEN_PRENDER_CLIQUE, TOKEN_AUTO_CLIQUE})


def _acoes_do_pedido() -> tuple[str, ...]:
    """A lista fechada: cliques, teclas só ``KEY_*``, as ações do motor, OSK e nada."""
    do_mouse = [t for t, (grupo, _r) in acoes.ACOES.items()
                if grupo == acoes.GRUPO_MOUSE and t.startswith("BTN_")]
    do_teclado = [t for t, (grupo, _r) in acoes.ACOES.items()
                  if grupo == acoes.GRUPO_TECLADO
                  and all(p.startswith("KEY_") for p in t.split("+"))]
    return (*do_mouse, *do_teclado, *sorted(DO_MOTOR), TOKEN_TOGGLE_OSK, acoes.TOKEN_NADA)


ACOES: Final = _acoes_do_pedido()


def refletir(botao: str) -> str:
    """O botão do outro lado pelo eixo do meio (o de fora pelo de fora); é uma involução."""
    return REFLEXO[botao]


def cps_maximo(poll_hz: int) -> int:
    """O teto de cliques por segundo que o laço entrega: um tique aperta e o seguinte solta."""
    return max(1, int(poll_hz) // 2)


@dataclass(frozen=True)
class AutoClique:
    """O botão que clica sem parar: a ação, a rampa (pelo tempo ou pela força) e o ativar."""

    botao: str
    acao: str
    inicio_cps: float
    teto_cps: float
    ate_o_teto_ms: int
    acelera: str = ACELERA_PELO_TEMPO
    curso_ate_o_teto: int = CURSO_CHEIO
    ativar: str = ATIVA_SEGURANDO

    def ritmo(self, segurado_s: float, curso: int = CURSO_CHEIO) -> float:
        """Em reta do início ao teto, pelo tempo segurado ou pelo curso até ``curso_ate_o_teto``."""
        if self.acelera == ACELERA_PELA_FORCA:
            parte = (curso - LIMIAR_DO_GATILHO) / (self.curso_ate_o_teto - LIMIAR_DO_GATILHO)
        elif self.ate_o_teto_ms <= 0:
            parte = 1.0
        else:
            parte = max(0.0, segurado_s) * 1000.0 / self.ate_o_teto_ms
        parte = min(1.0, max(0.0, parte))
        return self.inicio_cps + (self.teto_cps - self.inicio_cps) * parte

    def valendo(self) -> dict[str, Any]:
        return {"botao": self.botao, CAMPO_ACAO: self.acao, "inicio_cps": _enxuto(self.inicio_cps),
                "teto_cps": _enxuto(self.teto_cps), "ate_o_teto_ms": self.ate_o_teto_ms,
                "acelera": self.acelera, "curso_ate_o_teto": self.curso_ate_o_teto,
                "ativar": self.ativar}


@dataclass(frozen=True)
class Rolagem:
    segurando: bool = False
    velocidade: int | None = None


@dataclass(frozen=True)
class Pedido:
    """O pedido conferido: botões físicos (depois do reflexo) e ritmos no teto do laço."""

    mao: str
    ate_ms: int
    velocidade: int | None = None
    botoes: tuple[tuple[str, str], ...] = ()
    auto_clique: AutoClique | None = None
    rolagem: Rolagem | None = None
    gesto: troca.Gesto = field(init=False, compare=False)

    def __post_init__(self) -> None:
        acorde: tuple[str, ...] = ()
        if self.rolagem is not None and self.rolagem.segurando:
            acorde = tuple(p if self.mao == DIREITA else refletir(p) for p in PECAS_DO_ACORDE)
        object.__setattr__(self, "gesto", troca.Gesto(acorde=acorde))

    def _com(self, acao: str) -> frozenset[str]:
        return frozenset(b for b, a in self.botoes if a == acao)

    @property
    def alterna(self) -> frozenset[str]:
        return self._com(TOKEN_ALTERNAR_ROLAGEM)

    @property
    def analogico(self) -> str:
        return ANALOGICO_DA_MAO[self.mao]

    @property
    def gatilho(self) -> str:
        return GATILHO_DA_MAO[self.mao]

    def velocidades(self, cursor: int, rolagem: int) -> tuple[int, int]:
        """As do pedido; a omitida herda a do serviço AGORA (``cursor.velocidade`` e
        ``rolagem.velocidade`` da Navegação), lida a cada tique."""
        da_rolagem = None if self.rolagem is None else self.rolagem.velocidade
        return (cursor if self.velocidade is None else self.velocidade,
                rolagem if da_rolagem is None else da_rolagem)

    @property
    def prender(self) -> frozenset[str]:
        return self._com(TOKEN_PRENDER_CLIQUE)

    def tabela(self) -> dict[str, str]:
        """As 22 linhas de ``button_actions``, com ``__NADA__`` no que o pedido não usa."""
        linhas = dict.fromkeys(acoes.BOTOES, acoes.TOKEN_NADA)
        linhas[self.analogico] = TOKEN_CURSOR
        for botao, acao in self.botoes:
            linhas[botao] = (CLIQUE_ESQUERDO if acao == TOKEN_PRENDER_CLIQUE
                             else acoes.TOKEN_NADA if acao in DO_MOTOR else acao)
        if self.auto_clique is not None:
            linhas[self.auto_clique.botao] = self.auto_clique.acao
        return linhas

    def o_mesmo_mapa(self, outro: Pedido) -> bool:
        return (self.tabela() == outro.tabela() and self.botoes == outro.botoes
                and self.gesto == outro.gesto and self.mao == outro.mao
                and getattr(self.auto_clique, "ativar", None)
                == getattr(outro.auto_clique, "ativar", None))

    def valendo(self, cursor: int, rolagem: int) -> dict[str, Any]:
        velocidade, da_rolagem = self.velocidades(cursor, rolagem)
        fora: dict[str, Any] = {
            "ate_ms": self.ate_ms,
            "cursor": {"analogico": self.analogico, "velocidade": velocidade},
            "botoes": dict(self.botoes),
        }
        if self.rolagem is not None:
            fora["rolagem"] = {"segurando": list(self.gesto.acorde),
                               "velocidade": da_rolagem}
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


def _um_de(valor: Any, campo: str, aceitos: tuple[str, ...]) -> str:
    if valor not in aceitos:
        raise ValueError(f"{campo} pede " + " ou ".join(f'"{a}"' for a in aceitos))
    return str(valor)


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


_CAMPOS: Final = frozenset({CAMPO_MAO, "ate_ms", "cursor", "rolagem", "botoes", "auto_clique"})
_DO_CURSOR: Final = frozenset({"velocidade"})
_DA_ROLAGEM: Final = frozenset({"segurando", "velocidade"})
_DO_AUTO_CLIQUE: Final = frozenset({
    CAMPO_ACAO, "inicio_cps", "teto_cps", "ate_o_teto_ms", "acelera", "curso_ate_o_teto",
    "ativar"})


def _botoes(params: Mapping[str, Any], mao: str) -> dict[str, str]:
    if "botoes" not in params:
        return {}
    mapa = params["botoes"]
    if not isinstance(mapa, Mapping) or len(mapa) > TETO_DE_BOTOES:
        raise ValueError(f"botoes pede um objeto de até {TETO_DE_BOTOES} pares")
    botoes: dict[str, str] = {}
    for nome, token in mapa.items():
        if nome not in BOTOES_DO_MAPA:
            raise ValueError(f"botoes.{nome} não é botão do mapa")
        botoes[nome if mao == DIREITA else refletir(nome)] = _acao(token, f"botoes.{nome}")
    if sum(a == TOKEN_AUTO_CLIQUE for a in botoes.values()) > 1:
        raise ValueError(f"botoes pede {TOKEN_AUTO_CLIQUE} num botão só")
    return botoes


def _auto_clique(
    params: Mapping[str, Any], mao: str, botoes: Mapping[str, str], cps_maximo: int,
) -> AutoClique | None:
    no_mapa = [b for b, a in botoes.items() if a == TOKEN_AUTO_CLIQUE]
    if "auto_clique" not in params:
        if no_mapa:
            raise ValueError(f"botoes pede o grupo auto_clique com {TOKEN_AUTO_CLIQUE}")
        return None
    grupo = _grupo(params, "auto_clique", _DO_AUTO_CLIQUE)
    botao = no_mapa[0] if no_mapa else GATILHO_DA_MAO[mao]
    if not no_mapa and botao in botoes:
        raise ValueError(f"auto_clique pede o gatilho da mão livre ou {TOKEN_AUTO_CLIQUE}")
    teto = _numero(grupo.get("teto_cps"), "auto_clique.teto_cps", FAIXA_DO_CPS)
    inicio = _numero(grupo.get("inicio_cps"), "auto_clique.inicio_cps", (FAIXA_DO_CPS[0], teto))
    acelera = _um_de(grupo.get("acelera", ACELERA_PELO_TEMPO), "auto_clique.acelera", ACELERAS)
    ativar = _um_de(grupo.get("ativar", ATIVA_SEGURANDO), "auto_clique.ativar", ATIVARES)
    if acelera == ACELERA_PELA_FORCA and ativar == ATIVA_ALTERNANDO:
        raise ValueError(f'auto_clique.ativar pede "{ATIVA_SEGURANDO}" com a força')
    return AutoClique(
        botao=botao,
        acao=_acao(grupo.get(CAMPO_ACAO, CLIQUE_ESQUERDO), f"auto_clique.{CAMPO_ACAO}"),
        inicio_cps=min(inicio, float(cps_maximo)),
        teto_cps=min(teto, float(cps_maximo)),
        ate_o_teto_ms=_inteiro(
            grupo.get("ate_o_teto_ms"), "auto_clique.ate_o_teto_ms", FAIXA_ATE_O_TETO_MS),
        acelera=acelera if botao in GATILHOS else ACELERA_PELO_TEMPO,
        curso_ate_o_teto=_inteiro(
            grupo.get("curso_ate_o_teto", CURSO_CHEIO), "auto_clique.curso_ate_o_teto",
            FAIXA_DO_CURSO_ATE_O_TETO),
        ativar=ativar,
    )


def ler(params: Mapping[str, Any], *, cps_maximo: int) -> Pedido | None:
    """O ``params`` conferido (``None`` com ``desligada``); ``ValueError`` diz o campo. Os nomes
    são os da mão direita, refletidos na esquerda; os ritmos param no ``cps_maximo``."""
    mao = params.get(CAMPO_MAO)
    if mao == DESLIGADA:
        return None
    if mao not in MAOS:
        raise ValueError(f'{CAMPO_MAO} pede "direita", "esquerda" ou "desligada"')
    de_fora = sorted(str(c) for c in params if c not in _CAMPOS)
    if de_fora:
        raise ValueError(f"{de_fora[0]} não é campo do pedido")
    ate_ms = _inteiro(params.get("ate_ms"), "ate_ms", FAIXA_DO_PRAZO_MS)
    velocidade = None
    if "cursor" in params:
        cursor = _grupo(params, "cursor", _DO_CURSOR)
        if "velocidade" in cursor:
            velocidade = _inteiro(
                cursor["velocidade"], "cursor.velocidade", FAIXA_DA_VELOCIDADE)
    da_rolagem = None
    if "rolagem" in params:
        grupo = _grupo(params, "rolagem", _DA_ROLAGEM)
        segurando = grupo.get("segurando", False)
        if not isinstance(segurando, bool):
            raise ValueError("rolagem.segurando pede true ou false")
        da_rolagem = Rolagem(segurando, None if "velocidade" not in grupo else _inteiro(
            grupo["velocidade"], "rolagem.velocidade", FAIXA_DA_ROLAGEM))
    botoes = _botoes(params, mao)
    auto = _auto_clique(params, mao, botoes, cps_maximo)
    return Pedido(mao=mao, ate_ms=ate_ms, velocidade=velocidade,
                  botoes=tuple(sorted(botoes.items())), auto_clique=auto,
                  rolagem=da_rolagem)


class Gatilho:
    """O botão do auto-clique num controle: os dois limiares, a trava do alternando e o ritmo."""

    def __init__(self) -> None:
        self.desde: float | None = None
        self.travado = False
        self.cps = 0.0
        self._segurando = False
        self._agia = False
        self._pico = 0
        self._pico_do_toque = 0

    @property
    def ligado(self) -> bool:
        return self.desde is not None

    def segurando(self, curso: int) -> bool:
        """Aperta a partir do limiar e solta abaixo da metade."""
        apertado = curso >= (LIMIAR_DO_GATILHO_SOLTO if self._segurando else LIMIAR_DO_GATILHO)
        if apertado:
            self._pico = max(self._pico, curso)
        elif self._segurando:
            self._pico_do_toque, self._pico = self._pico, 0
        self._segurando = apertado
        return apertado

    def _desligar(self) -> None:
        self.desde, self.cps, self.travado = None, 0.0, False

    def tique(
        self, auto: AutoClique, curso: int, agora: float, *,
        consumido: bool = False, pulso: bool = False,
    ) -> tuple[float, float]:
        """O ritmo pedido e o de um toque só (que o acorde devolve). Segurando, pede enquanto o
        dedo segura; alternando, um aperto liga e o seguinte desliga."""
        age = self._segurando and not consumido
        borda, self._agia = age and not self._agia, age
        if auto.ativar == ATIVA_ALTERNANDO:
            if borda or pulso:
                if self.travado:
                    self._desligar()
                else:
                    self.travado, self.desde = True, agora
            if not self.travado:
                return 0.0, 0.0
        elif not age:
            self._desligar()
            return 0.0, auto.ritmo(0.0, self._pico_do_toque) if pulso else 0.0
        elif borda:
            self.desde = agora
        assert self.desde is not None
        self.cps = auto.ritmo(agora - self.desde, curso)
        return self.cps, 0.0


class Clique:
    """A batida do auto-clique, uma só: a dívida pelo ritmo, que satura no teto e nunca dobra."""

    def __init__(self) -> None:
        self._ligada = False
        self._antes = 0.0
        self._divida = 0.0
        self._solta_em: float | None = None

    def tique(self, ritmo: float, agora: float, toque: float = 0.0) -> bool:
        """O clique está apertado neste tique? ``ritmo`` é o maior pedido e ``toque`` o de um aperto
        só; cada clique dura meio período, até ``PULSO_S``."""
        if ritmo <= 0.0:
            em_voo = None if self._ligada else self._solta_em
            self._ligada, self._divida = False, 0.0
            if toque > 0.0:
                em_voo = agora + min(PULSO_S, 0.5 / toque)
            self._solta_em = em_voo if em_voo is not None and agora < em_voo - FOLGA else None
            return self._solta_em is not None
        ganho = 0.0
        if self._ligada:
            ganho = max(0.0, ritmo * (agora - self._antes))
            self._divida = min(self._divida + ganho, TETO_DA_DIVIDA)
        else:
            self._ligada, self._divida = True, 1.0
        self._antes = agora
        if self._solta_em is not None:
            if agora < self._solta_em - FOLGA and self._divida + ganho < 1.0 - FOLGA:
                return True
            self._solta_em = None
            return False
        if self._divida < 1.0 - FOLGA:
            return False
        self._divida -= 1.0
        self._solta_em = agora + min(PULSO_S, 0.5 / ritmo)
        return True


@dataclass(frozen=True)
class Retrato:
    uniq: str | None
    ligado: bool = False
    travado: bool = False
    cps: float = 0.0
    clique_preso: bool = False

    def para_a_porta(self) -> dict[str, Any]:
        return {"uniq": self.uniq or "", "ligado": self.ligado,
                "travado": self.travado, "cps": _enxuto(self.cps),
                "clique_preso": self.clique_preso}


class DeUmControle:
    """O estado do modo num controle: auto-clique, acorde, toque que alterna e clique preso."""

    def __init__(self) -> None:
        self.gatilho = Gatilho()
        self.troca = troca.Troca()
        self.no_acorde = False
        self.alternou = False
        self.preso = False
        self._tocados: frozenset[str] = frozenset()
        self._prendendo: frozenset[str] = frozenset()
        self._pulsos: dict[str, float] = {}

    def tique(
        self, pedido: Pedido, botoes: frozenset[str], curso: int, agora: float,
    ) -> tuple[frozenset[str], float, float]:
        """Os botões que agem, o ritmo pedido e o de um toque; ``curso`` é o do auto-clique."""
        auto = pedido.auto_clique
        apertadas = botoes
        if auto is not None and self.gatilho.segurando(curso):
            apertadas = botoes | {auto.botao}
        passo = self.troca.passo(pedido.gesto, apertadas, agora)
        self.no_acorde = passo.trocado
        tocados = pedido.alterna & apertadas
        self.alternou, self._tocados = bool(tocados - self._tocados), tocados
        prendendo = pedido.prender & apertadas
        if prendendo - self._prendendo:
            self.preso = not self.preso
        self._prendendo = prendendo
        for peca in passo.pulsos:
            if auto is None or peca != auto.botao:
                self._pulsos[peca] = agora + PULSO_S
        self._pulsos = {p: ate for p, ate in self._pulsos.items() if agora < ate - FOLGA}
        ritmo = toque = 0.0
        if auto is not None:
            ritmo, toque = self.gatilho.tique(
                auto, curso, agora,
                consumido=auto.botao in passo.consumidas, pulso=auto.botao in passo.pulsos)
        agem = (botoes - passo.consumidas - tocados - pedido.prender) | frozenset(self._pulsos)
        if self.preso and pedido.prender:
            agem |= {min(pedido.prender)}
        return agem, ritmo, toque

    def retrato(self, uniq: str | None) -> Retrato:
        gatilho = self.gatilho
        return Retrato(uniq, gatilho.ligado, gatilho.travado, round(gatilho.cps, 1), self.preso)


class PedidoQueVale:
    """O pedido que vale no processo: um dono por vez, com prazo do relógio; com o laço sem
    atender, fica guardado e não vale."""

    def __init__(self, relogio: Callable[[], float] = time.monotonic) -> None:
        self.relogio = relogio
        self._trava = threading.Lock()
        self._vivo: tuple[str, Pedido, float] | None = None
        self._atende = True
        self._motivo: str | None = None
        self._estado: tuple[bool, tuple[Retrato, ...]] = (False, ())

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
            self._vivo, self._motivo, self._estado = None, motivo, (False, ())
            return True

    def anotar(self, rolando: bool, controles: tuple[Retrato, ...]) -> None:
        self._estado = (rolando, controles)

    def estado(self) -> dict[str, Any]:
        rolando, controles = self._estado if self.vale() is not None else (False, ())
        return {"analogico": NA_ROLAGEM if rolando else NO_CURSOR,
                "controles": [r.para_a_porta() for r in controles]}

    def publicar(
        self, cursor: int, rolagem: int, uniq: str | None = None,
    ) -> dict[str, Any] | None:
        """O ``valendo`` e o ``estado`` que a porta responde e a janela lê, ou ``None`` sem pedido
        que vale. Com ``uniq``, o ``estado`` é o item daquele controle (``None`` fora dele)."""
        pedido = self.vale()
        if pedido is None:
            return None
        estado: Any = self.estado()
        if uniq is not None:
            estado = next((c for c in estado["controles"] if c["uniq"] == uniq), None)
        return {"valendo": pedido.valendo(cursor, rolagem), "estado": estado}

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


ACESSIVEL = PedidoQueVale()

LIDO_NO_TIQUE: Final = "lido_no_tique"
LIDO_NO_AJUSTE: Final = "lido_no_ajuste"
HERDADO_DO_SERVICO: Final = "herdado_do_servico"

FONTE_DO_MOTOR: Final[dict[str, str]] = {
    "ativacao.repique_ms": LIDO_NO_TIQUE,
    "ativacao.aperto_minimo_ms": LIDO_NO_TIQUE,
    "ativacao.travar": LIDO_NO_TIQUE,
    "ativacao.alternar": LIDO_NO_TIQUE,
    "ativacao.repetir": LIDO_NO_TIQUE,
    "ativacao.longo": LIDO_NO_TIQUE,
    "ativacao.duplo": LIDO_NO_TIQUE,
    "cursor.zona_morta": LIDO_NO_AJUSTE,
    "cursor.curva": LIDO_NO_AJUSTE,
    "cursor.precisao_botao": LIDO_NO_AJUSTE,
    "cursor.precisao": LIDO_NO_AJUSTE,
    "cursor.permanencia_ms": LIDO_NO_AJUSTE,
    "cursor.clique_travado": LIDO_NO_AJUSTE,
    "cursor.velocidade": HERDADO_DO_SERVICO,
    "rolagem.velocidade": HERDADO_DO_SERVICO,
}


__all__ = [
    "ACELERAS",
    "ACELERA_PELA_FORCA",
    "ACELERA_PELO_TEMPO",
    "ACESSIVEL",
    "ACOES",
    "ANALOGICO_DA_MAO",
    "ATIVARES",
    "ATIVA_ALTERNANDO",
    "ATIVA_SEGURANDO",
    "BOTOES_DO_MAPA",
    "CAMPO_ACAO",
    "CAMPO_MAO",
    "CAUSAS_DA_SOLTURA",
    "CLIQUE_ESQUERDO",
    "DESLIGADA",
    "DIREITA",
    "DO_MOTOR",
    "ESQUERDA",
    "FAIXA_ATE_O_TETO_MS",
    "FAIXA_DA_ROLAGEM",
    "FAIXA_DA_VELOCIDADE",
    "FAIXA_DO_CPS",
    "FAIXA_DO_CURSO_ATE_O_TETO",
    "FAIXA_DO_PRAZO_MS",
    "FONTE_DO_MOTOR",
    "GATILHOS",
    "GATILHO_DA_MAO",
    "HERDADO_DO_SERVICO",
    "LIDO_NO_AJUSTE",
    "LIDO_NO_TIQUE",
    "MAOS",
    "NA_ROLAGEM",
    "NO_CURSOR",
    "PECAS_DO_ACORDE",
    "REFLEXO",
    "SOLTOU_O_CONTROLE",
    "SOLTOU_O_ESTADO_NOVO",
    "SOLTOU_O_SEGUNDO_APERTO",
    "SOLTOU_PELA_EXTENSAO",
    "SOLTOU_PELO_LACO",
    "SOLTOU_PELO_MODO",
    "SOLTOU_PELO_PEDIDO",
    "SOLTOU_PELO_PRAZO",
    "TETO_DE_BOTOES",
    "TOKEN_ALTERNAR_ROLAGEM",
    "TOKEN_AUTO_CLIQUE",
    "TOKEN_PRENDER_CLIQUE",
    "AutoClique",
    "Clique",
    "DeUmControle",
    "Gatilho",
    "Pedido",
    "PedidoQueVale",
    "Retrato",
    "Rolagem",
    "cps_maximo",
    "ler",
    "refletir",
]
