"""Emulação de mouse+teclado via python-uinput a partir do DualSense (FEAT-MOUSE-01/02).

Cria um device virtual uinput expondo:
  - BTN_LEFT, BTN_RIGHT, BTN_MIDDLE
  - REL_X, REL_Y (movimento) e REL_WHEEL, REL_HWHEEL (rolagem)
  - KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT (D-pad → setas)
  - KEY_ENTER, KEY_ESC (Circle → Enter, Square → Esc — FEAT-MOUSE-02)

Mapeamento canônico (FEAT-MOUSE-01/02, decidido pelo usuário):

| DualSense                | Saída emulada          | evdev code    |
|--------------------------|------------------------|---------------|
| Cross (X) e L2           | Botão esquerdo         | BTN_LEFT      |
| Triangle () e R2        | Botão direito          | BTN_RIGHT     |
| R3                       | Botão do meio          | BTN_MIDDLE    |
| Circle ()               | Enter                  | KEY_ENTER     |
| Square (□)               | Esc                    | KEY_ESC       |
| D-pad up/down/left/right | Setas do teclado       | KEY_*         |
| Analógico esquerdo       | Movimento              | REL_X/REL_Y   |
| Analógico direito        | Rolagem                | REL_WHEEL/REL_HWHEEL |

Política:
  - `dispatch()` é chamado a cada tick do poll loop (default 60 Hz) com o
    snapshot dos sticks + triggers analógicos + conjunto de botões canônicos.
    O período do tick vem de `poll_hz` (passado pelo daemon na criação — não
    é hardcodado aqui).
  - Botões têm edge-trigger (press/release só no delta). Estado anterior
    guardado na instância POR CÓDIGO (`_codigos_apertados`, `_setas_apertadas`).
  - Movimento (FEAT-MOUSE-CURSOR-FEEL-01): pipeline float com normalização
    radial, deadzone radial REESCALADA (dz=20/128, resposta contínua a partir
    de zero na borda), curva expo (`m ** MOUSE_EXPO`) e velocidade-alvo em
    px/s reais (`curved * mouse_speed * MOUSE_PX_PER_SEC_STEP`). O delta por
    tick é acumulado com carry fracionário (`_stick_carry_*`) — sub-pixel
    nunca é truncado fora, então toda velocidade > 0 eventualmente move.

    Tabela nível → px/s máximos (deflexão total):

    | speed |  px/s | speed |  px/s |
    |-------|-------|-------|-------|
    |   1   |   125 |   7   |   875 |
    |   2   |   250 |   8   |  1000 |
    |   3   |   375 |   9   |  1125 |
    |   4   |   500 |  10   |  1250 |
    |   5   |   625 |  11   |  1375 |
    |   6   |   750 |  12   |  1500 |

  - Rolagem usa deadzone maior (40/128) e é rate-limited a 1 evento por 50ms
    (via `time.monotonic`, imune a NTP jumps).
  - Device só é criado via `start()` quando toggle explícito é ligado. Default OFF.
"""
from __future__ import annotations

import contextlib
import functools
import math
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any, TypeVar, cast

from hefesto_dualsense4unix.core.ativacao_de_botao import LIMIAR_DO_GATILHO
from hefesto_dualsense4unix.core.limites_do_mouse import (
    MOUSE_SPEED_MAX,
    MOUSE_SPEED_MIN,
    SCROLL_SPEED_MAX,
    SCROLL_SPEED_MIN,
)
from hefesto_dualsense4unix.core.taxa_do_laco import DEFAULT_POLL_HZ
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

_M = TypeVar("_M", bound=Callable[..., Any])


def _um_escritor_por_vez(metodo: _M) -> _M:
    """O método roda sob a trava de escrita do nó: o report inteiro (eixos, botões e `syn`) e o
    fechamento do nó são de um fio só por vez (o fio da entrada e o tique do laço)."""

    @functools.wraps(metodo)
    def sob_a_trava(self: Any, *args: Any, **kwargs: Any) -> Any:
        with self._escrita_trava:
            return metodo(self, *args, **kwargs)

    return cast("_M", sob_a_trava)

DEVICE_NAME = "Hefesto - Dualsense4Unix Virtual Mouse+Keyboard"

STICK_CENTER = 128
MOVE_DEADZONE = 20
SCROLL_DEADZONE = 40
SCROLL_RATE_LIMIT_SEC = 0.050
DEFAULT_MOUSE_SPEED = 6
DEFAULT_SCROLL_SPEED = 1

EIXO_ESQUERDO = "l3_direcao"
EIXO_DIREITO = "r3_direcao"
TOKEN_CURSOR = "__CURSOR__"
TOKEN_ROLAGEM = "__ROLAGEM__"
EIXOS = (EIXO_ESQUERDO, EIXO_DIREITO)
TOKEN_DE_FABRICA_DO_EIXO: dict[str, str] = {
    EIXO_ESQUERDO: TOKEN_CURSOR,
    EIXO_DIREITO: TOKEN_ROLAGEM,
}

MOUSE_EXPO = 1.6
MOUSE_PX_PER_SEC_STEP = 125.0

TOUCHPAD_SENSITIVITY = 0.45

BUTTON_TO_UINPUT: dict[str, str] = {
    "cross": "BTN_LEFT",
    "triangle": "BTN_RIGHT",
    "r3": "BTN_MIDDLE",
    "l2": "BTN_LEFT",
    "r2": "BTN_RIGHT",
}

DPAD_TO_KEY: dict[str, str] = {
    "dpad_up": "KEY_UP",
    "dpad_down": "KEY_DOWN",
    "dpad_left": "KEY_LEFT",
    "dpad_right": "KEY_RIGHT",
}

EDGE_KEY_MAP: dict[str, str] = {
    "circle": "KEY_ENTER",
    "square": "KEY_ESC",
}


def gatilho_apertado(bruto: int) -> bool:
    """O gatilho de curso `bruto` (0-255) conta como apertado? O DONO da pergunta."""
    return bruto >= LIMIAR_DO_GATILHO


PRECISAO_DO_GATILHO = 127
TRAVA_SEM_NOTICIA_S = 1.0

_ATRIBUTO_DO_AJUSTE = "_ajuste_do_cursor_da_mesa"


@dataclass(frozen=True, slots=True)
class AjusteDoCursor:
    """O que o perfil muda no cursor. O padrão é o de hoje: zona morta 20, curva 1,6, nada mais."""

    zona_morta: int = MOVE_DEADZONE
    curva: float = MOUSE_EXPO
    precisao_botao: str | None = None
    precisao: float = 0.3
    permanencia_s: float = 0.0
    clique_travado: str | None = None

    @property
    def algum(self) -> bool:
        return (
            self.zona_morta != MOVE_DEADZONE or self.curva != MOUSE_EXPO
            or self.precisao_botao is not None or self.permanencia_s > 0
            or self.clique_travado is not None
        )


def montar_o_ajuste(secao: Any) -> AjusteDoCursor | None:
    """A seção `cursor` do perfil como ajuste. ``None`` = o cursor de sempre."""
    if secao is None:
        return None
    padrao = AjusteDoCursor()
    ajuste = AjusteDoCursor(
        zona_morta=int(getattr(secao, "zona_morta", padrao.zona_morta)),
        curva=float(getattr(secao, "curva", padrao.curva)),
        precisao_botao=getattr(secao, "precisao_botao", None) or None,
        precisao=int(getattr(secao, "precisao", 30)) / 100.0,  # (noqa-acento)
        permanencia_s=int(getattr(secao, "permanencia_ms", 0) or 0) / 1000.0,
        clique_travado=getattr(secao, "clique_travado", None) or None,
    )
    return ajuste if ajuste.algum else None


def definir_ajuste_ativo(dono: Any, ajuste: AjusteDoCursor | None) -> None:
    """Guarda o ajuste ATIVO no dono (o ``StateStore``); cada ativação de perfil conta uma época."""
    if dono is None:
        return
    _, epoca = ajuste_ativo(dono)
    setattr(dono, _ATRIBUTO_DO_AJUSTE, (ajuste, epoca + 1))


def ajuste_ativo(dono: Any) -> tuple[AjusteDoCursor | None, int]:
    """O ajuste que vale AGORA e a época dele (muda a cada ativação de perfil)."""
    valor = getattr(dono, _ATRIBUTO_DO_AJUSTE, None)
    if isinstance(valor, tuple) and len(valor) == 2:
        return valor
    return None, 0


def botoes_do_cursor(dono: Any) -> frozenset[str]:
    """Os botões que o ajuste ativo prende ao cursor (a precisão e o clique travado).

    São do cursor: não clicam, não viram seta e, com o mouse virtual de pé, não viram tecla.
    """
    ajuste, _ = ajuste_ativo(dono)
    if ajuste is None:
        return frozenset()
    return frozenset(b for b in (ajuste.precisao_botao, ajuste.clique_travado) if b)


def _build_capabilities() -> list[tuple[Any, ...]]:
    """Lista de eventos que o uinput device expõe. Import lazy.

    `REL_X`/`REL_Y` ficam SEMPRE declarados, mesmo quando nenhuma linha move o
    cursor: sem eles o udev não classifica o nó como mouse e o clique não chega a
    lugar nenhum. Declarar não é emitir — quem decide emitir é :meth:`UinputMouseDevice.dispatch`.
    """
    import uinput

    rels = [
        uinput.REL_X,
        uinput.REL_Y,
        uinput.REL_WHEEL,
        uinput.REL_HWHEEL,
    ]
    buttons = [
        uinput.BTN_LEFT,
        uinput.BTN_RIGHT,
        uinput.BTN_MIDDLE,
    ]
    keys = [
        uinput.KEY_UP,
        uinput.KEY_DOWN,
        uinput.KEY_LEFT,
        uinput.KEY_RIGHT,
        uinput.KEY_ENTER,
        uinput.KEY_ESC,
    ]
    return [*rels, *buttons, *keys]


def _compute_move_px_per_sec(
    lx: int, ly: int, speed: int,
    zona_morta: int = MOVE_DEADZONE, expoente: float = MOUSE_EXPO,
) -> tuple[float, float]:
    """Converte o stick esquerdo (0-255 por eixo) em velocidade-alvo (px/s)."""
    nx = (lx - STICK_CENTER) / STICK_CENTER
    ny = (ly - STICK_CENTER) / STICK_CENTER
    mag = math.hypot(nx, ny)
    dz = zona_morta / STICK_CENTER
    if mag <= dz:
        return 0.0, 0.0
    m = min(1.0, (mag - dz) / (1.0 - dz))
    curved = m ** expoente
    vel = curved * (speed * MOUSE_PX_PER_SEC_STEP)
    return vel * (nx / mag), vel * (ny / mag)


def _eixos_que_fazem(
    token: str, do_mouse: dict[str, str], mudos: frozenset[str],
) -> tuple[str, ...]:
    """Os analógicos cuja linha vale `token`; sem escolha no perfil, vale o de fábrica."""
    return tuple(
        eixo for eixo in EIXOS
        if eixo not in mudos
        and do_mouse.get(eixo, TOKEN_DE_FABRICA_DO_EIXO[eixo]) == token)


def _compute_scroll_step(raw: int) -> int:
    """Converte valor 0-255 de um analógico em passo de rolagem discreto."""
    offset = raw - STICK_CENTER
    if abs(offset) < SCROLL_DEADZONE:
        return 0
    return 1 if offset > 0 else -1


@dataclass
class UinputMouseDevice:
    """Wrapper do device virtual de mouse+teclado. Lazy-creates no `start()`."""

    name: str = DEVICE_NAME
    mouse_speed: int = DEFAULT_MOUSE_SPEED
    scroll_speed: int = DEFAULT_SCROLL_SPEED
    poll_hz: int = DEFAULT_POLL_HZ

    _mapa_botoes: dict[str, str] = field(
        default_factory=lambda: dict(BUTTON_TO_UINPUT))
    _mapa_dpad: dict[str, str] = field(default_factory=lambda: dict(DPAD_TO_KEY))
    _mapa_tap: dict[str, str] = field(default_factory=lambda: dict(EDGE_KEY_MAP))

    _device: Any = None
    _uinput_mod: Any = None
    _codigos_apertados: frozenset[str] = field(default_factory=frozenset)
    _setas_apertadas: frozenset[str] = field(default_factory=frozenset)
    _eixos_do_cursor: tuple[str, ...] = (EIXO_ESQUERDO,)
    _eixos_da_rolagem: tuple[str, ...] = (EIXO_DIREITO,)
    _last_scroll_at: float = -math.inf
    _prev_edge_keys: frozenset[str] = field(default_factory=frozenset)
    _tp_carry_x: float = 0.0
    _tp_carry_y: float = 0.0
    _giro_carry_x: float = 0.0
    _giro_carry_y: float = 0.0
    _stick_carry_x: float = 0.0
    _stick_carry_y: float = 0.0
    _ajuste: AjusteDoCursor | None = None
    _epoca: int = 0
    _fator: float = 1.0
    _preso: bool = False
    _travador_antes: bool = False
    _codigos_reais: frozenset[str] = field(default_factory=frozenset)
    _andou: bool = False
    _ultimo_movimento: float = -math.inf
    _ultimo_dispatch: float = -math.inf
    _escolha_do_mouse: dict[str, str] = field(default_factory=dict)
    _mudos: frozenset[str] = field(default_factory=frozenset)
    _cedidos: frozenset[str] = field(default_factory=frozenset)
    _quem_emite_o_teclado: Callable[[], Iterable[str]] | None = None
    _teclado_emitia: frozenset[str] = field(default_factory=frozenset)
    _escrita_trava: threading.RLock = field(
        default_factory=threading.RLock, repr=False, compare=False)

    @_um_escritor_por_vez
    def start(self) -> bool:
        """Cria o device. Retorna False se /dev/uinput indisponível ou módulo ausente."""
        if self._device is not None:
            return True
        try:
            import uinput
        except ImportError:
            logger.warning("python-uinput não instalado — emulação de mouse indisponível")
            return False
        try:
            caps = _build_capabilities()
            self._device = uinput.Device(caps, name=self.name)
            self._uinput_mod = uinput
            self._stick_carry_x = 0.0
            self._stick_carry_y = 0.0
            logger.info("uinput_mouse_created", name=self.name)
            return True
        except Exception as exc:
            logger.warning("uinput_mouse_create_failed", err=str(exc))
            return False

    @_um_escritor_por_vez
    def stop(self) -> None:
        if self._device is None:
            return
        with contextlib.suppress(Exception):
            self._device.destroy()
        self._device = None
        self._uinput_mod = None
        self._codigos_apertados = frozenset()
        self._setas_apertadas = frozenset()
        self._last_scroll_at = -math.inf
        self._prev_edge_keys = frozenset()
        self._tp_carry_x = 0.0
        self._tp_carry_y = 0.0
        self._giro_carry_x = 0.0
        self._giro_carry_y = 0.0
        self._stick_carry_x = 0.0
        self._stick_carry_y = 0.0
        self._preso = False
        self._travador_antes = False
        self._codigos_reais = frozenset()
        self._andou = False
        self._fator = 1.0

    def is_active(self) -> bool:
        return self._device is not None

    def set_speed(self, mouse_speed: int | None = None,
                  scroll_speed: int | None = None) -> None:
        """Ajusta velocidades em runtime (sem recriar device)."""
        if mouse_speed is not None:
            self.mouse_speed = max(MOUSE_SPEED_MIN, min(MOUSE_SPEED_MAX,
                                                        int(mouse_speed)))
        if scroll_speed is not None:
            self.scroll_speed = max(SCROLL_SPEED_MIN, min(SCROLL_SPEED_MAX,
                                                          int(scroll_speed)))

    @_um_escritor_por_vez
    def definir_ajuste(self, ajuste: AjusteDoCursor | None, epoca: int = 0) -> None:
        """Troca o ajuste do cursor. Cada ativação de perfil (época nova) solta o clique travado."""
        if ajuste == self._ajuste and epoca == self._epoca:
            return
        self._ajuste = ajuste
        self._epoca = epoca
        self._fator = 1.0
        self._andou = False
        self._travador_antes = False
        self.soltar_o_clique_travado()

    @_um_escritor_por_vez
    def soltar_o_clique_travado(self) -> None:
        """Solta o clique que o travador prendeu (a soltura é garantida: perfil, jogo, queda)."""
        if not self._preso:
            return
        self._preso = False
        restante = self._codigos_reais
        soltar = self._codigos_apertados - restante
        self._codigos_apertados = restante
        if self._device is None or self._uinput_mod is None or not soltar:
            return
        for codigo in sorted(soltar):
            ev = getattr(self._uinput_mod, codigo, None)
            if ev is not None:
                self._device.emit(ev, 0, syn=False)
        self._device.syn()

    @_um_escritor_por_vez
    def set_button_actions(
        self,
        do_mouse: dict[str, str] | None,
        calados: frozenset[str] | None = None,
    ) -> None:
        """Troca o que os botões fazem NESTE device. `None` volta ao de fábrica.

        FEAT-ACOES-DE-BOTAO-01 (01/09/2026). `do_mouse` é a primeira sacola do
        `core/acoes_de_botao.resolver()` — botão -> `BTN_*` —, e é o perfil que
        a decide. Sem chamada, o device segue com os três mapas de fábrica, que
        é o comportamento de sempre.

        OS TRÊS MAPAS SÃO RECONSTRUÍDOS DO ZERO a cada chamada, e não remendados:
        um `update()` deixaria vivo o botão que a escolha ANTERIOR tinha posto e
        a nova tirou — o perfil trocaria de dono e o botão continuaria clicando.

        UM BOTÃO ESTÁ EM UM MAPA SÓ. `BTN_*` é do mouse; `KEY_*` do d-pad e do
        tap continuam vindo do padrão, porque quem os troca é o teclado virtual
        (a segunda sacola do `resolver`), e não este device. Pôr a mesma tecla
        nos dois faria o botão emitir duas vezes.

        `calados` É A SEGUNDA SACOLA QUE FALTAVA — 06/09/2026, ONDA3-MOTOR-01, e
        a sacola nasce de um defeito medido: `do_mouse` **não distingue "não é do
        mouse" de "foi calado"**. Um botão posto em `— Nada —` não entra
        em `do_mouse` (o `resolver()` o pula de propósito), logo a subtração
        acima não o alcançava e ele **voltava ao valor de fábrica**. Escapavam
        SEIS dos vinte e dois — as quatro direções do d-pad, o Círculo e o
        Quadrado —, e os outros dezesseis calavam porque os mapas que os
        atendem são SUBSTITUÍDOS inteiros.

        O usuário escolhia `— Nada —`, a tela confirmava, e o botão continuava fazendo
        o que fazia: perda silenciosa de escolha do usuário. Quem monta a sacola é
        `core/acoes_de_botao.botoes_calados()`; `None` aqui quer dizer "ninguém
        informou", e é o contrato de antes byte a byte.
        """
        self.soltar_o_que_segura()
        self._stick_carry_x = 0.0
        self._stick_carry_y = 0.0
        self._quem_emite_o_teclado = None
        self._cedidos = frozenset()
        self._teclado_emitia = frozenset()
        if do_mouse is None:
            self._escolha_do_mouse = {}
            self._mudos = frozenset()
            self._cedidos = frozenset()
            self._mapa_botoes = dict(BUTTON_TO_UINPUT)
            self._mapa_dpad = dict(DPAD_TO_KEY)
            self._mapa_tap = dict(EDGE_KEY_MAP)
            self.definir_os_eixos((EIXO_ESQUERDO,), (EIXO_DIREITO,))
            return
        self._escolha_do_mouse = dict(do_mouse)
        self._mudos = frozenset(calados or ())
        self.definir_os_eixos(
            _eixos_que_fazem(TOKEN_CURSOR, do_mouse, self._mudos),
            _eixos_que_fazem(TOKEN_ROLAGEM, do_mouse, self._mudos))
        self._mapa_botoes = {b: t for b, t in do_mouse.items() if b not in EIXOS}
        self._montar_o_dpad_e_o_tap(self._o_teclado_emite())

    @_um_escritor_por_vez
    def definir_os_eixos(
        self, do_cursor: tuple[str, ...], da_rolagem: tuple[str, ...],
    ) -> None:
        """Os eixos do cursor e da rolagem, sem soltar o que se segura; a troca zera o resto."""
        if (do_cursor, da_rolagem) == (self._eixos_do_cursor, self._eixos_da_rolagem):
            return
        self._eixos_do_cursor, self._eixos_da_rolagem = tuple(do_cursor), tuple(da_rolagem)
        self._stick_carry_x = 0.0
        self._stick_carry_y = 0.0
        self._last_scroll_at = -math.inf

    @_um_escritor_por_vez
    def ceder_ao_teclado(
        self, do_teclado: Iterable[str], quem_emite_o_teclado: Callable[[], Iterable[str]]
    ) -> None:
        """Os botões de `do_teclado` deixam o de fábrica do d-pad e do tap que o teclado emite.

        `quem_emite_o_teclado` devolve os botões que o teclado virtual de pé emite agora (vazio
        sem teclado): o device que nasce depois, com o de fábrica dele, não leva o botão.

        Vale para a tabela entregue por último em :meth:`set_button_actions`, que a zera.
        """
        self.soltar_o_que_segura()
        self._cedidos = frozenset(do_teclado)
        self._quem_emite_o_teclado = quem_emite_o_teclado
        self._montar_o_dpad_e_o_tap(self._o_teclado_emite())

    def _o_teclado_emite(self) -> frozenset[str]:
        """Os botões cedidos que o teclado virtual emite agora. Sem a pergunta, nenhum.

        D-2511-O-BOTAO-COM-ACAO-DE-TECLADO-CALA-O-DE-FABRICA-DO-MOUSE: o dono único da conta. O
        d-pad e o tap de fábrica do botão em `do_teclado` saem do mouse só enquanto o teclado de pé
        tem a ação dele; sem teclado, ou com um teclado sem a tabela, o de fábrica segue. Lida a
        cada `dispatch`; o jogo aberto passa `calados | do_teclado`.
        """
        if self._quem_emite_o_teclado is None:
            return frozenset()
        try:
            return self._cedidos & frozenset(self._quem_emite_o_teclado())
        except Exception:
            return frozenset()

    def _montar_o_dpad_e_o_tap(self, teclado_emite: frozenset[str]) -> None:
        """O d-pad e o tap de fábrica, sem o do mouse, o calado e o que o teclado emite."""
        fora = self._mudos | teclado_emite
        self._mapa_dpad = {b: k for b, k in DPAD_TO_KEY.items()
                           if b not in self._escolha_do_mouse and b not in fora}
        self._mapa_tap = {b: k for b, k in EDGE_KEY_MAP.items()
                          if b not in self._escolha_do_mouse and b not in fora}
        self._teclado_emitia = teclado_emite

    def _acompanhar_o_teclado(self) -> None:
        """O teclado ligou, desligou ou trocou de tabela: o d-pad e o tap refazem a conta."""
        if self._quem_emite_o_teclado is None or not self._cedidos:
            return
        emite = self._o_teclado_emite()
        if emite != self._teclado_emitia:
            self.soltar_o_que_segura()
            self._montar_o_dpad_e_o_tap(emite)

    @_um_escritor_por_vez
    def soltar_o_que_segura(self) -> None:
        """Solta todo clique e toda seta que segura: a tabela trocou ou o laço o largou."""
        segurados = self._codigos_apertados | self._setas_apertadas
        self._codigos_apertados = frozenset()
        self._codigos_reais = frozenset()
        self._setas_apertadas = frozenset()
        self._preso = False
        if self._device is None or self._uinput_mod is None or not segurados:
            return
        for codigo in sorted(segurados):
            ev = getattr(self._uinput_mod, codigo, None)
            if ev is not None:
                self._device.emit(ev, 0, syn=False)
        self._device.syn()

    @_um_escritor_por_vez
    def dispatch(
        self,
        *,
        lx: int,
        ly: int,
        rx: int,
        ry: int,
        l2: int,
        r2: int,
        buttons: frozenset[str],
        now: float | None = None,
    ) -> None:
        """Aplica um snapshot de estado no device virtual.

        Args:
            lx, ly, rx, ry: sticks esquerdo e direito (0-255); cada um faz o que a linha dele
                    diz (`__CURSOR__` move, `__ROLAGEM__` rola; os dois na mesma ação somam).
            l2, r2: trigger analógico (0-255) — a partir do LIMIAR_DO_GATILHO
                    o botão `l2`/`r2` conta como apertado, e a LINHA dele
                    na tabela diz o que sai (cada gatilho tem a sua).
            buttons: conjunto canônico Hefesto - DualSense4Unix pressionado agora.
            now: timestamp monotônico opcional (injetável em testes). Default
                 usa `time.monotonic()`.
        """
        if self._device is None or self._uinput_mod is None:
            return
        if now is None:
            now = time.monotonic()
        self._acompanhar_o_teclado()

        emulated = self._resolve_emulated_set(buttons, l2, r2)
        ajuste = self._ajuste
        if ajuste is not None:
            buttons, emulated = self._ajudar(ajuste, buttons, emulated, l2, r2, now)
        self._emit_buttons(emulated)
        self._emit_dpad(buttons)
        self._emit_edge_keys(buttons)
        pares = {EIXO_ESQUERDO: (lx, ly), EIXO_DIREITO: (rx, ry)}
        if self._eixos_do_cursor:
            self._emit_move([pares[e] for e in self._eixos_do_cursor], now)
        if self._eixos_da_rolagem:
            self._emit_scroll([pares[e] for e in self._eixos_da_rolagem], now)
        self._prev_edge_keys = frozenset(b for b in buttons if b in self._mapa_tap)
        if ajuste is not None and ajuste.permanencia_s > 0:
            self._conferir_a_permanencia(ajuste, now)

    def _ajudar(
        self, ajuste: AjusteDoCursor, buttons: frozenset[str], emulated: frozenset[str],
        l2: int, r2: int, now: float,
    ) -> tuple[frozenset[str], frozenset[str]]:
        """A precisão e o clique travado deste tique. Devolve os botões que SOBRAM para a tabela.

        O botão da precisão e o do travador são do cursor: um botão tem um modo só, então
        eles não clicam nem viram seta ao mesmo tempo.
        """
        if self._preso and (now - self._ultimo_dispatch) > TRAVA_SEM_NOTICIA_S:
            self.soltar_o_clique_travado()
        self._ultimo_dispatch = now
        bruto = {"l2": l2, "r2": r2}
        precisao = ajuste.precisao_botao
        if precisao is None:
            self._fator = 1.0
        else:
            apertado = (
                bruto[precisao] >= PRECISAO_DO_GATILHO if precisao in bruto
                else precisao in buttons)
            self._fator = ajuste.precisao if apertado else 1.0
        travador = ajuste.clique_travado
        if travador is not None:
            apertado = (
                gatilho_apertado(bruto[travador]) if travador in bruto else travador in buttons)
            if apertado and not self._travador_antes:
                self._preso = not self._preso
            self._travador_antes = apertado
        consumidos = frozenset(b for b in (precisao, travador) if b is not None)
        return buttons - consumidos, emulated - consumidos

    def _notou_movimento(self, now: float) -> None:
        """O cursor foi pedido a andar neste instante (a permanência conta daqui)."""
        self._andou = True
        self._ultimo_movimento = now

    def _conferir_a_permanencia(self, ajuste: AjusteDoCursor, now: float) -> None:
        """Parado por `permanencia_s` depois de andar: um clique; outro só andando de novo."""
        if not self._andou or (now - self._ultimo_movimento) < ajuste.permanencia_s:
            return
        self._andou = False
        if "BTN_LEFT" in self._codigos_apertados or self._device is None:
            return
        u = self._uinput_mod
        self._device.emit(u.BTN_LEFT, 1)
        self._device.emit(u.BTN_LEFT, 0)

    def _resolve_emulated_set(
        self, buttons: frozenset[str], l2: int, r2: int
    ) -> frozenset[str]:
        """Os botões apertados agora, com os gatilhos analógicos já viraram `l2`/`r2`.

        Cada gatilho é uma LINHA própria da tabela (`l2`, `r2`), sem espelho no
        Cruz ou no Triângulo: o que ele faz é o que o perfil escolheu para ele.
        """
        resolved = set(buttons)
        if gatilho_apertado(l2):
            resolved.add("l2")
        if gatilho_apertado(r2):
            resolved.add("r2")
        return frozenset(resolved)

    def _emit_buttons(self, emulated: frozenset[str]) -> None:
        """Edge-triggered press/release dos botões do mouse, POR CÓDIGO `BTN_*`."""
        u = self._uinput_mod
        reais = frozenset(
            self._mapa_botoes[b] for b in emulated if b in self._mapa_botoes)
        self._codigos_reais = reais
        agora = reais | {"BTN_LEFT"} if self._preso else reais
        antes = self._codigos_apertados

        newly_pressed = agora - antes
        newly_released = antes - agora

        for codigo in sorted(newly_pressed):
            ev = getattr(u, codigo, None)
            if ev is not None:
                self._device.emit(ev, 1, syn=False)
        for codigo in sorted(newly_released):
            ev = getattr(u, codigo, None)
            if ev is not None:
                self._device.emit(ev, 0, syn=False)

        self._codigos_apertados = agora
        if newly_pressed or newly_released:
            self._device.syn()

    def _emit_dpad(self, buttons: frozenset[str]) -> None:
        """Edge-triggered D-pad → KEY_UP/DOWN/LEFT/RIGHT, POR CÓDIGO `KEY_*`."""
        u = self._uinput_mod
        agora = frozenset(self._mapa_dpad[b] for b in buttons if b in self._mapa_dpad)
        antes = self._setas_apertadas

        newly_pressed = agora - antes
        newly_released = antes - agora

        for codigo in sorted(newly_pressed):
            ev = getattr(u, codigo, None)
            if ev is not None:
                self._device.emit(ev, 1, syn=False)
        for codigo in sorted(newly_released):
            ev = getattr(u, codigo, None)
            if ev is not None:
                self._device.emit(ev, 0, syn=False)

        self._setas_apertadas = agora
        if newly_pressed or newly_released:
            self._device.syn()

    def _emit_edge_keys(self, buttons: frozenset[str]) -> None:
        """Circle/Square como tap edge-triggered (FEAT-MOUSE-02).

        Em cada transição False→True emite press+release imediatos da tecla
        mapeada (KEY_ENTER/KEY_ESC). Hold do botão NÃO repete — só uma borda
        de subida gera nova emissão.
        """
        u = self._uinput_mod
        edge_now = {b for b in buttons if b in self._mapa_tap}
        newly_pressed = edge_now - self._prev_edge_keys

        if not newly_pressed:
            return

        for name in newly_pressed:
            ev = getattr(u, self._mapa_tap[name], None)
            if ev is None:
                continue
            self._device.emit(ev, 1, syn=False)
            self._device.emit(ev, 0, syn=False)
        self._device.syn()

    def _emit_move(
        self, pares: list[tuple[int, int]], now: float | None = None,
    ) -> None:
        """Os sticks do cursor → REL_X/REL_Y (pipeline float, FEAT-MOUSE-CURSOR-FEEL-01).

        `pares` traz o `(x, y)` de cada analógico em `__CURSOR__`; as velocidades somam.

        Integra a velocidade-alvo (px/s de `_compute_move_px_per_sec`) pelo
        período do tick (`1/poll_hz`) com carry fracionário: emite a parte
        inteira e leva o resto ao próximo tick. `int()` trunca em direção ao
        zero — simétrico para deltas negativos. Dentro da deadzone os carries
        são zerados para o resíduo não vazar como drift ao voltar a mover.
        """
        ajuste = self._ajuste
        vx = vy = 0.0
        for x, y in pares:
            if ajuste is None:
                dx, dy = _compute_move_px_per_sec(x, y, self.mouse_speed)
            else:
                dx, dy = _compute_move_px_per_sec(
                    x, y, self.mouse_speed, ajuste.zona_morta, ajuste.curva)
            vx += dx
            vy += dy
        if vx == 0.0 and vy == 0.0:
            self._stick_carry_x = 0.0
            self._stick_carry_y = 0.0
            return
        if ajuste is not None:
            self._notou_movimento(time.monotonic() if now is None else now)
        period = 1.0 / max(1, self.poll_hz)
        self._stick_carry_x += vx * period * self._fator
        self._stick_carry_y += vy * period * self._fator
        ix = int(self._stick_carry_x)
        iy = int(self._stick_carry_y)
        self._stick_carry_x -= ix
        self._stick_carry_y -= iy
        if ix == 0 and iy == 0:
            return
        u = self._uinput_mod
        if ix != 0:
            self._device.emit(u.REL_X, ix, syn=False)
        if iy != 0:
            self._device.emit(u.REL_Y, iy, syn=False)
        self._device.syn()

    def _emit_scroll(self, pares: list[tuple[int, int]], now: float) -> None:
        """Os sticks da rolagem → REL_WHEEL/REL_HWHEEL com deadzone e rate-limit 50ms."""
        step_v = sum(_compute_scroll_step(y) for _x, y in pares)
        step_h = sum(_compute_scroll_step(x) for x, _y in pares)
        if step_v == 0 and step_h == 0:
            return
        if (now - self._last_scroll_at) < SCROLL_RATE_LIMIT_SEC / self._fator:
            return

        u = self._uinput_mod
        if step_v != 0:
            self._device.emit(u.REL_WHEEL, -step_v * self.scroll_speed, syn=False)
        if step_h != 0:
            self._device.emit(u.REL_HWHEEL, step_h * self.scroll_speed, syn=False)
        self._device.syn()
        self._last_scroll_at = now

    @_um_escritor_por_vez
    def emit_touchpad_move(self, raw_dx: int, raw_dy: int, now: float | None = None) -> None:
        """Move o cursor a partir de um delta bruto do touchpad (B4)."""
        if self._device is None or self._uinput_mod is None:
            return
        if raw_dx == 0 and raw_dy == 0:
            return
        if self._ajuste is not None:
            self._notou_movimento(time.monotonic() if now is None else now)
        factor = TOUCHPAD_SENSITIVITY * (self.mouse_speed / DEFAULT_MOUSE_SPEED) * self._fator
        self._tp_carry_x += raw_dx * factor
        self._tp_carry_y += raw_dy * factor
        ix = int(self._tp_carry_x)
        iy = int(self._tp_carry_y)
        self._tp_carry_x -= ix
        self._tp_carry_y -= iy
        if ix == 0 and iy == 0:
            return
        u = self._uinput_mod
        if ix != 0:
            self._device.emit(u.REL_X, ix, syn=False)
        if iy != 0:
            self._device.emit(u.REL_Y, iy, syn=False)
        self._device.syn()

    @_um_escritor_por_vez
    def emit_gyro_move(self, px_x: float, px_y: float, now: float | None = None) -> None:
        """Move o cursor a partir de um deslocamento já em PIXELS float."""
        if self._device is None or self._uinput_mod is None:
            return
        if px_x == 0.0 and px_y == 0.0:
            return
        if self._ajuste is not None:
            self._notou_movimento(time.monotonic() if now is None else now)
        self._giro_carry_x += px_x * self._fator
        self._giro_carry_y += px_y * self._fator
        ix = int(self._giro_carry_x)
        iy = int(self._giro_carry_y)
        self._giro_carry_x -= ix
        self._giro_carry_y -= iy
        if ix == 0 and iy == 0:
            return
        u = self._uinput_mod
        if ix != 0:
            self._device.emit(u.REL_X, ix, syn=False)
        if iy != 0:
            self._device.emit(u.REL_Y, iy, syn=False)
        self._device.syn()


NOME_DO_CURSOR_DO_TOQUE = "Hefesto - DualSense4Unix Touch Cursor"

CLIQUE_SEM_NOTICIA_S = 0.5


@dataclass
class CursorDoToque:
    """O ponteiro que o touchpad move com o controle virtual de pé (nó próprio, com o esquerdo).

    Quem o cria é o daemon (`Daemon._garantir_cursor_do_toque`); quem o move é o tique
    (`gamepad.aplicar_o_toque`), em pixels float, com o carry sub-pixel daqui. O clique é
    dividido entre as peças: fica apertado enquanto uma o segurar e der notícia
    (:data:`CLIQUE_SEM_NOTICIA_S`, :meth:`conferir`). O ajuste é o do cursor dos analógicos
    (:class:`AjusteDoCursor`): precisão por peça, clique travado e permanência
    (:meth:`definir_ajuste`, :meth:`ajudar`).
    """

    name: str = NOME_DO_CURSOR_DO_TOQUE
    _device: Any = None
    _uinput_mod: Any = None
    _carry_x: float = 0.0
    _carry_y: float = 0.0
    _clicando: dict[str, float] = field(default_factory=dict)
    _botao: bool = False
    _ajuste: AjusteDoCursor | None = None
    _epoca: int = 0
    _fatores: dict[str, float] = field(default_factory=dict)
    _travador_antes: dict[str, bool] = field(default_factory=dict)
    _preso: bool = False
    _ultimo_ajudar: float = 0.0
    _andou: bool = False
    _ultimo_movimento: float = 0.0
    _escrita_trava: threading.RLock = field(
        default_factory=threading.RLock, repr=False, compare=False)

    @_um_escritor_por_vez
    def start(self) -> bool:
        """Cria o nó. False sem `/dev/uinput` ou sem o módulo — o tique segue."""
        if self._device is not None:
            return True
        try:
            import uinput
        except ImportError:
            logger.warning("python-uinput não instalado — cursor do toque indisponível")
            return False
        try:
            self._device = uinput.Device(
                [uinput.REL_X, uinput.REL_Y, uinput.BTN_LEFT], name=self.name
            )
            self._uinput_mod = uinput
        except Exception as exc:
            logger.warning("cursor_do_toque_create_failed", err=str(exc))
            return False
        logger.info("cursor_do_toque_criado", name=self.name)
        return True

    @_um_escritor_por_vez
    def stop(self) -> None:
        """Solta o botão, se estava apertado, e destrói o nó. Idempotente."""
        if self._device is None:
            return
        if self._botao and self._uinput_mod is not None:
            with contextlib.suppress(Exception):
                self._device.emit(self._uinput_mod.BTN_LEFT, 0)
        with contextlib.suppress(Exception):
            self._device.destroy()
        self._device = None
        self._uinput_mod = None
        self._carry_x = 0.0
        self._carry_y = 0.0
        self._clicando = {}
        self._botao = False
        self._preso = False
        self._andou = False
        self._fatores = {}
        self._travador_antes = {}

    @_um_escritor_por_vez
    def definir_ajuste(self, ajuste: AjusteDoCursor | None, epoca: int = 0) -> None:
        """Troca o ajuste do cursor. Cada ativação de perfil (época nova) solta o clique travado."""
        if ajuste == self._ajuste and epoca == self._epoca:
            return
        self._ajuste = ajuste
        self._epoca = epoca
        self._fatores = {}
        self._travador_antes = {}
        self._andou = False
        self._preso = False
        self.conferir()

    @_um_escritor_por_vez
    def ajudar(
        self, peca: str, botoes: frozenset[str], l2: int, r2: int, agora: float | None = None
    ) -> None:
        """A precisão e o clique travado deste tique, de quem aperta o botão (a `peca`).

        O botão da precisão e o do travador são lidos como o cursor dos analógicos os lê: o
        gatilho vale a partir da metade do curso. Não tira o botão do jogo: quem manda é o jogo.
        """
        ajuste = self._ajuste
        if ajuste is None:
            self._fatores.pop(peca, None)
            return
        agora = time.monotonic() if agora is None else agora
        if self._preso and (agora - self._ultimo_ajudar) > TRAVA_SEM_NOTICIA_S:
            self._preso = False
        self._ultimo_ajudar = agora
        bruto = {"l2": l2, "r2": r2}
        precisao = ajuste.precisao_botao
        if precisao is None:
            self._fatores.pop(peca, None)
        else:
            apertado = (
                bruto[precisao] >= PRECISAO_DO_GATILHO if precisao in bruto
                else precisao in botoes)
            self._fatores[peca] = ajuste.precisao if apertado else 1.0
        travador = ajuste.clique_travado
        if travador is not None:
            apertado = (
                gatilho_apertado(bruto[travador]) if travador in bruto else travador in botoes)
            if apertado and not self._travador_antes.get(peca, False):
                self._preso = not self._preso
            self._travador_antes[peca] = apertado
        self.conferir(agora)

    @_um_escritor_por_vez
    def mover(
        self, px_x: float, px_y: float, peca: str | None = None, agora: float | None = None
    ) -> None:
        """Anda o cursor em pixels float, guardando o resto sub-pixel.

        A precisão da `peca` (o botão da peça apertado) reduz o passo; a permanência conta daqui.
        """
        if self._device is None or self._uinput_mod is None:
            return
        fator = self._fatores.get(peca, 1.0) if peca is not None else 1.0
        if px_x or px_y:
            self._andou = True
            self._ultimo_movimento = time.monotonic() if agora is None else agora
        self._carry_x += px_x * fator
        self._carry_y += px_y * fator
        ix = int(self._carry_x)
        iy = int(self._carry_y)
        self._carry_x -= ix
        self._carry_y -= iy
        if ix == 0 and iy == 0:
            return
        u = self._uinput_mod
        if ix != 0:
            self._device.emit(u.REL_X, ix, syn=False)
        if iy != 0:
            self._device.emit(u.REL_Y, iy, syn=False)
        self._device.syn()

    @_um_escritor_por_vez
    def clicar(self, peca: str, apertado: bool, agora: float | None = None) -> None:
        """O clique do touchpad da `peca`; o botão só muda na borda da mesa."""
        agora = time.monotonic() if agora is None else agora
        if apertado:
            self._clicando[peca] = agora
        else:
            self._clicando.pop(peca, None)
        self.conferir(agora)

    @_um_escritor_por_vez
    def conferir(self, agora: float | None = None) -> None:
        """Solta o clique de quem parou de dar notícia, e acerta o botão."""
        agora = time.monotonic() if agora is None else agora
        if self._clicando:
            self._clicando = {
                p: t for p, t in self._clicando.items() if agora - t <= CLIQUE_SEM_NOTICIA_S
            }
        if self._preso and (agora - self._ultimo_ajudar) > TRAVA_SEM_NOTICIA_S:
            self._preso = False
        querido = bool(self._clicando) or self._preso
        if querido != self._botao:
            if self._device is not None and self._uinput_mod is not None:
                self._device.emit(self._uinput_mod.BTN_LEFT, 1 if querido else 0)
            self._botao = querido
        ajuste = self._ajuste
        if ajuste is not None and ajuste.permanencia_s > 0:
            self._conferir_a_permanencia(ajuste, agora)

    def _conferir_a_permanencia(self, ajuste: AjusteDoCursor, agora: float) -> None:
        """Parado por `permanencia_s` depois de andar: um clique; outro só andando de novo."""
        if not self._andou or (agora - self._ultimo_movimento) < ajuste.permanencia_s:
            return
        self._andou = False
        if self._botao or self._device is None or self._uinput_mod is None:
            return
        self._device.emit(self._uinput_mod.BTN_LEFT, 1)
        self._device.emit(self._uinput_mod.BTN_LEFT, 0)


__all__ = [
    "BUTTON_TO_UINPUT",
    "CLIQUE_SEM_NOTICIA_S",
    "DEFAULT_MOUSE_SPEED",
    "DEFAULT_POLL_HZ",
    "DEFAULT_SCROLL_SPEED",
    "DEVICE_NAME",
    "DPAD_TO_KEY",
    "EDGE_KEY_MAP",
    "EIXO_DIREITO",
    "EIXO_ESQUERDO",
    "MOUSE_EXPO",
    "MOUSE_PX_PER_SEC_STEP",
    "MOVE_DEADZONE",
    "NOME_DO_CURSOR_DO_TOQUE",
    "PRECISAO_DO_GATILHO",
    "SCROLL_DEADZONE",
    "SCROLL_RATE_LIMIT_SEC",
    "TOKEN_CURSOR",
    "TOKEN_ROLAGEM",
    "TOUCHPAD_SENSITIVITY",
    "TRAVA_SEM_NOTICIA_S",
    "AjusteDoCursor",
    "CursorDoToque",
    "UinputMouseDevice",
    "_compute_move_px_per_sec",
    "_compute_scroll_step",
    "ajuste_ativo",
    "botoes_do_cursor",
    "definir_ajuste_ativo",
    "gatilho_apertado",
    "montar_o_ajuste",
]

