"""Gamepad virtual via python-evdev (W6.3 + FEAT-DSX-GAMEPAD-FLAVOR-01).

Cria `/dev/input/js*` que o kernel registra como um gamepad padrão,
permitindo que jogos recebam o input do DualSense já traduzido/filtrado
pelo daemon (combos sagrados removidos).

Dois **flavors** (a "máscara" que o jogo vê):
  - ``dualsense``: VID Sony + PID do DualSense **Edge** (054c:0df2) → prompts
    PlayStation. O PID é DE PROPÓSITO distinto do físico (0ce6) — invariante
    VPAD-04/VPAD-06, que vale para ESTE backend: o uinput nunca divide VID/PID
    com o físico, senão o ``IGNORE_DEVICES=0x054c/0x0ce6`` da Steam esconde os
    dois e o jogo fica com ZERO controles (117 corridas de estudo). No uhid e
    no pad USB quem separa o pad do físico é a posse (``pad_usb.e_pad_nosso``).
  - ``xbox``: VID/PID Xbox 360 (045e:028e) → **prompts Xbox**. Fallback
    para jogos "XInput-only" (Windows-ports via Proton) que ignoram Sony.

Fluxo do daemon:
  - Controle físico lê input via `EvdevReader` (HOTFIX-2).
  - Daemon decide: combo sagrado (HotkeyManager) consome, resto repassa.
  - `UinputGamepad.forward_*()` aplica os eventos no device virtual.
  - Jogo lê o device virtual com a máscara escolhida.

A tabela de botões segue o VID que o nó mostra: o SDL lê o quadrado e o triângulo
em códigos diferentes conforme o VID. DualSense e Nintendo (VID Sony e Nintendo)
escrevem a posicional do `hid-playstation`; o Xbox escreve a do `xpad`.

FEAT-VPAD-FF-PASSTHROUGH-01 — force-feedback (rumble do JOGO):
  O device virtual anuncia EV_FF (FF_RUMBLE + FF_PERIODIC), então jogos/SDL
  fazem upload de efeitos de vibração NELE. O handshake do kernel
  (UI_FF_UPLOAD/UI_FF_ERASE via EV_UINPUT) e os eventos de play/stop (EV_FF)
  chegam no fd do uinput; `pump_ff()` — chamado a cada tick do poll loop —
  drena tudo isso e entrega o rumble resultante ao `rumble_sink` injetado
  (que escreve nos motores do DualSense físico certo). Por isso o backend
  migrou de python-uinput para python-evdev: o python-uinput não expõe
  `ff_effects_max` nem o handshake de upload — sem eles o kernel recusa
  device com EV_FF, e era exatamente essa a razão de os jogos nunca
  vibrarem o DualSense em "Jogar pelo Hefesto". Ambos os flavors ganham FF
  (o Xbox 360 real também tem rumble; jogos esperam). Ambiente sem suporte
  a FF degrada para o vpad sem EV_FF, sem crash.
"""
from __future__ import annotations

import contextlib
import functools
import importlib
import math
import os
import re
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any, NamedTuple, Protocol

from hefesto_dualsense4unix.core.ativacao_de_botao import LIMIAR_DO_GATILHO, LIMIAR_DO_GATILHO_SOLTO
from hefesto_dualsense4unix.core.numeros_da_sony import (
    PID_DUALSENSE,
    PID_DUALSENSE_EDGE,
    PID_NINTENDO_PRO,
    PID_XBOX360,
    VENDOR_MICROSOFT,
    VENDOR_NINTENDO,
    VENDOR_SONY,
)
from hefesto_dualsense4unix.core.rumble import pedido_mais_forte
from hefesto_dualsense4unix.integrations import classe_do_rumble
from hefesto_dualsense4unix.utils import sd_notify
from hefesto_dualsense4unix.utils.espera import prontos_para_ler
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

XBOX360_VENDOR = VENDOR_MICROSOFT
XBOX360_PRODUCT = PID_XBOX360
XBOX360_NAME = "Microsoft X-Box 360 pad (Hefesto - Dualsense4Unix virtual)"

DUALSENSE_VENDOR = VENDOR_SONY
DUALSENSE_PRODUCT = PID_DUALSENSE
DUALSENSE_NAME = "Sony Interactive Entertainment DualSense Wireless Controller"

DUALSENSE_EDGE_PRODUCT = PID_DUALSENSE_EDGE
DUALSENSE_EDGE_NAME = (
    "Sony Interactive Entertainment DualSense Edge Wireless Controller"
)

NINTENDO_VENDOR = VENDOR_NINTENDO
NINTENDO_PROCON_PRODUCT = PID_NINTENDO_PRO
NINTENDO_PROCON_NAME = (
    "Nintendo Co., Ltd. Pro Controller (Hefesto - Dualsense4Unix virtual)"
)

BUS_USB = 0x03

DEVICE_VERSION = 0x3

MAX_FF_EFFECTS = 16

_FF_MAX_EVENTS_PER_PUMP = 64

_FF_FIO_ACORDA_S = 0.25


@functools.cache
def _uinput_sem_no_proprio(base: type) -> type:
    """A classe do `UInput` que NÃO abre o próprio nó depois de criar."""

    class _UInputSemNoProprio(base):  # type: ignore[misc]
        def _find_device(self, _fd: int) -> None:
            return None

    _UInputSemNoProprio.__name__ = f"{base.__name__}SemNoProprio"
    return _UInputSemNoProprio

_CONFERE_O_LEITOR_S = 3.0

_MORTO_POR_SEGUIDAS = 2

FLAVORS: dict[str, dict[str, Any]] = {
    "dualsense": {
        "name": DUALSENSE_EDGE_NAME,
        "vendor": DUALSENSE_VENDOR,
        "product": DUALSENSE_EDGE_PRODUCT,
    },
    "xbox": {
        "name": XBOX360_NAME,
        "vendor": XBOX360_VENDOR,
        "product": XBOX360_PRODUCT,
    },
    "nintendo": {
        "name": NINTENDO_PROCON_NAME,
        "vendor": NINTENDO_VENDOR,
        "product": NINTENDO_PROCON_PRODUCT,
    },
}
DEFAULT_FLAVOR = "xbox"

DEVICE_NAME = XBOX360_NAME


def _uinput_herdado(fd: int, nome: str) -> Any | None:
    """O `UInput` do python-evdev em volta de um fd que já tem o device criado (o herdado do
    depósito do systemd): escreve, lê o FF e fecha como o criado aqui."""
    try:
        import ctypes

        from evdev import UInput

        uinput_c = importlib.import_module("evdev._uinput")
    except (ImportError, OSError) as exc:
        logger.warning("uinput_herdado_sem_evdev", err=str(exc))
        return None
    try:
        device: Any = UInput.__new__(UInput)
        device.fd = fd
        device.name = nome
        device.device = None
        device.dll = ctypes.CDLL(uinput_c.__file__)
    except (OSError, AttributeError, TypeError) as exc:
        logger.warning("uinput_herdado_ilegivel", err=str(exc))
        return None
    return device


def _fechar_o_no(device: Any, no_deposito: str | None) -> None:
    """O `close` do nó, que o destrói no kernel; o guardado no depósito sai dele antes.

    Com o serviço parando, o nó guardado só fecha o fd daqui, sem `UI_DEV_DESTROY`: o
    depósito o segura até o systemd decidir (o `stop` o fecha, o reinício o devolve).
    """
    if no_deposito and sd_notify.esta_parando() and sd_notify.no_deposito(no_deposito):
        fd = getattr(device, "fd", -1)
        if isinstance(fd, int) and fd >= 0:
            with contextlib.suppress(OSError):
                os.close(fd)
            device.fd = -1
        logger.info("uinput_no_fica_no_deposito", nome=no_deposito)
        return
    if no_deposito:
        sd_notify.soltar_descritor(no_deposito)
    with contextlib.suppress(Exception):
        device.close()


def _sysname_do_uinput(device: Any) -> str | None:
    """O `inputN` que o kernel deu ao pad (`UI_GET_SYSNAME`), sem abrir o nó dele."""
    fd = getattr(device, "fd", None)
    if not isinstance(fd, int) or fd < 0:
        return None
    try:
        uinput_c = importlib.import_module("evdev._uinput")
        return str(uinput_c.get_sysname(fd)) or None
    except (ImportError, OSError, TypeError, ValueError, AttributeError) as exc:
        logger.info("uinput_sem_sysname", err=str(exc))
        return None


def _nos_do_uinput(pad: UinputGamepad) -> list[str]:
    """Os nós pelos quais um jogo lê o pad: os `event` e `js` do `inputN` dele."""
    if not pad._sysname:
        return []
    from hefesto_dualsense4unix.integrations import no_do_vpad

    pasta = os.path.join(no_do_vpad.RAIZ_CLASS_INPUT, pad._sysname)
    try:
        filhos = sorted(os.listdir(pasta))
    except OSError:
        return []
    nos = [
        os.path.join(no_do_vpad.RAIZ_DEV_INPUT, filho)
        for filho in filhos
        if filho.startswith(("event", "js"))
    ]
    return [no for no in nos if os.path.exists(no)]


def _consultar_o_leitor_do_pad(pad: UinputGamepad) -> tuple[bool | None, str]:
    nos = _nos_do_uinput(pad)
    if not nos:
        return None, "o pad sem nó"
    from hefesto_dualsense4unix.integrations.uhid_gamepad import o_jogo_le_os_nos

    return o_jogo_le_os_nos(nos, autor_fora_do_jogo=not pad._jogo_no_motor)


FLAVOR_SINONIMOS: dict[str, str] = {
    "ps": "dualsense",
    "ps5": "dualsense",
    "playstation": "dualsense",
    "sony": "dualsense",
    "ds": "dualsense",
    "xbox360": "xbox",
    "x360": "xbox",
    "xinput": "xbox",
    "switch": "nintendo",
    "pro": "nintendo",
    "procon": "nintendo",
}


def resolver_flavor(flavor: object) -> str | None:
    """A máscara canônica de `flavor`, ou **None** quando ninguém a reconhece."""
    if not isinstance(flavor, str):
        return None
    key = flavor.strip().lower()
    if key in FLAVORS:
        return key
    return FLAVOR_SINONIMOS.get(key)


def nomes_de_flavor_aceitos() -> tuple[str, ...]:
    """Todo nome que :func:`resolver_flavor` reconhece, ordenado."""
    return tuple(sorted(set(FLAVORS) | set(FLAVOR_SINONIMOS)))


def normalize_flavor(flavor: str | None) -> str:
    """Resolve um flavor válido; cai no default se desconhecido/None."""
    if flavor is None:
        return DEFAULT_FLAVOR
    return resolver_flavor(flavor) or DEFAULT_FLAVOR

BUTTON_TO_UINPUT: dict[str, str] = {
    "cross": "BTN_A",
    "circle": "BTN_B",
    "square": "BTN_X",
    "triangle": "BTN_Y",
    "l1": "BTN_TL",
    "r1": "BTN_TR",
    "create": "BTN_SELECT",
    "options": "BTN_START",
    "ps": "BTN_MODE",
    "l3": "BTN_THUMBL",
    "r3": "BTN_THUMBR",
}

_GATILHOS_DIGITAIS = frozenset({"l2_btn", "r2_btn"})


def botoes_posicionais(mapa: dict[str, str] | None = None) -> dict[str, str]:
    """A tabela posicional da Sony: o nome do botão -> o `BTN_*` que o kernel usa.

    Nasce do leitor do físico (`evdev_reader.BOTOES_DO_LEITOR`, invertido), não
    digitada: o pad com VID Sony é, nos botões, o que o `hid-playstation`
    escreve, e o leitor é quem lê o que o driver escreve. Ficam de fora só os
    gatilhos digitais (:data:`_GATILHOS_DIGITAIS`). `mapa` existe para a régua
    provar que a tabela acompanha o leitor.
    """
    if mapa is None:
        from hefesto_dualsense4unix.core.evdev_reader import BOTOES_DO_LEITOR

        mapa = BOTOES_DO_LEITOR
    return {nome: codigo for codigo, nome in mapa.items() if nome not in _GATILHOS_DIGITAIS}


BOTOES_POSICIONAIS: dict[str, str] = botoes_posicionais()

_TRASEIRAS_DO_HID_PLAYSTATION: dict[str, str] = {
    "fn_esquerdo": "BTN_TRIGGER_HAPPY1",
    "fn_direito": "BTN_TRIGGER_HAPPY2",
    "traseira_esquerda": "BTN_TRIGGER_HAPPY3",
    "traseira_direita": "BTN_TRIGGER_HAPPY4",
}
_TRASEIRAS_DO_XPAD: dict[str, str] = {
    "traseira_direita": "BTN_TRIGGER_HAPPY5",
    "fn_direito": "BTN_TRIGGER_HAPPY6",
    "traseira_esquerda": "BTN_TRIGGER_HAPPY7",
    "fn_esquerdo": "BTN_TRIGGER_HAPPY8",
}

TRASEIRAS_POR_FLAVOR: dict[str, dict[str, str]] = {
    "dualsense": _TRASEIRAS_DO_HID_PLAYSTATION,
    "xbox": _TRASEIRAS_DO_XPAD,
    "nintendo": _TRASEIRAS_DO_HID_PLAYSTATION,
}

_BOTOES_DA_SONY: dict[str, str] = {**BOTOES_POSICIONAIS, **_TRASEIRAS_DO_HID_PLAYSTATION}

BOTOES_POR_FLAVOR: dict[str, dict[str, str]] = {
    "dualsense": _BOTOES_DA_SONY,
    "xbox": {**BUTTON_TO_UINPUT, **_TRASEIRAS_DO_XPAD},
    "nintendo": _BOTOES_DA_SONY,
}


def _capacidades_ff(ecodes: Any) -> list[Any]:
    """Os bits de EV_FF, iguais nas três máscaras.

    FF_RUMBLE (motores weak/strong 0-65535), FF_PERIODIC + formas de onda (o
    kernel valida a waveform contra os bits do device; SDL usa efeito periódico
    como fallback de rumble em alguns jogos) e FF_GAIN (ganho global 0-65535
    que a SDL manda por padrão).

    RESSALVA DECLARADA na máscara nintendo: o Pro de verdade anuncia **só**
    `FF_RUMBLE` (`joycon_config_rumble`, `hid-nintendo.c:2321-2322`, um
    `input_ff_create_memless`). O nosso anuncia mais. É superconjunto — nenhum
    jogo perde caminho por isso, e um jogo que só sabe pedir periódico ganha um
    que o Pro real não teria.
    """
    return [
        ecodes.FF_RUMBLE,
        ecodes.FF_PERIODIC,
        ecodes.FF_SQUARE,
        ecodes.FF_TRIANGLE,
        ecodes.FF_SINE,
        ecodes.FF_GAIN,
    ]


def _capacidades_padrao(*, with_ff: bool) -> dict[int, Any]:
    """Capabilities das máscaras `dualsense` e `xbox` (formato python-evdev).

    Eixos 0-255 (igual ao evdev do DualSense) e HAT digital -1..1.

    Este conjunto é uma imitação byte a byte do `xpad`, e é por isso que a
    máscara Xbox funciona: MEDIDO em 07/09/2026, a libSDL2 aplica a este nó o
    mapeamento `a:b0,b:b1,x:b2,y:b3,leftshoulder:b4,rightshoulder:b5,back:b6,
    start:b7,guide:b8,leftstick:b9,rightstick:b10,lefttrigger:a2,leftx:a0,
    lefty:a1,rightx:a3,righty:a4,righttrigger:a5` — os onze botões e os seis
    eixos caem, na ordem de código, exatamente onde a tabela os espera.

    Import local — evita custo no import do módulo e permite ambientes sem a
    lib (o chamador trata ImportError).
    """
    from evdev import AbsInfo, ecodes

    axis = AbsInfo(value=0, min=0, max=255, fuzz=0, flat=0, resolution=0)
    hat = AbsInfo(value=0, min=-1, max=1, fuzz=0, flat=0, resolution=0)
    caps: dict[int, list[Any]] = {
        ecodes.EV_ABS: [
            (ecodes.ABS_X, axis),
            (ecodes.ABS_Y, axis),
            (ecodes.ABS_RX, axis),
            (ecodes.ABS_RY, axis),
            (ecodes.ABS_Z, axis),
            (ecodes.ABS_RZ, axis),
            (ecodes.ABS_HAT0X, hat),
            (ecodes.ABS_HAT0Y, hat),
        ],
        ecodes.EV_KEY: [
            ecodes.BTN_A, ecodes.BTN_B, ecodes.BTN_X, ecodes.BTN_Y,
            ecodes.BTN_TL, ecodes.BTN_TR,
            ecodes.BTN_SELECT, ecodes.BTN_START, ecodes.BTN_MODE,
            ecodes.BTN_THUMBL, ecodes.BTN_THUMBR,
        ],
    }
    if with_ff:
        caps[ecodes.EV_FF] = _capacidades_ff(ecodes)
    return caps


def _capacidades_procon(*, with_ff: bool) -> dict[int, Any]:
    """Capabilities da máscara `nintendo` — e NÃO é a de cima.

    O TERCEIRO SABOR NÃO CABE NO CONJUNTO FIXO, e a prova é uma medição, não
    uma leitura. Com um nó `057e:2009` de pé usando as capabilities do
    `_capacidades_padrao`, a libSDL2 desta máquina aplicou (07/09/2026):

        a:b1,b:b0,back:b9,dpdown:h0.4,...,guide:b11,leftshoulder:b5,
        leftstick:b12,lefttrigger:b7,leftx:a0,lefty:a1,misc1:b4,
        rightshoulder:b6,rightstick:b13,righttrigger:b8,rightx:a2,righty:a3,
        start:b10,x:b2,y:b3

    A SDL casa a própria tabela pelo par VID/PID e **ignora os bytes de versão**
    do GUID — a hipótese de que a versão `0x3` do nosso nó nos deixaria fora do
    catálogo da SDL é FALSA, e foi medida como falsa. Com onze botões e seis
    eixos, aquela tabela lê o nó errado inteiro: `b11`, `b12` e `b13` não
    existem, `lefttrigger:b7` cai no `BTN_START`, e `rightx:a2` cai no
    **gatilho esquerdo**. O analógico direito ficaria colado no dedo do L2.

    O conjunto abaixo é o do aparelho de verdade, lido no fonte C em
    `assets/dkms/hid-nintendo/hid-nintendo.c` (`joycon_input_create:2432-2436`
    para o ramo `procon`):

    * **14 botões**, `procon_button_mappings:494-509` — e os 14 têm de ser
      DECLARADOS mesmo quando nunca são pressionados, porque `bN` é a POSIÇÃO
      na ordem de código: faltar um empurra todos os seguintes;
    * **`BTN_Z` (b4)** é o botão Capture, o `misc1` da tabela da SDL. Um
      DualSense não tem equivalente; ele nasce declarado e mudo, e é essa
      declaração que mantém `leftshoulder` em b5 e não em b4;
    * **sem `ABS_Z`/`ABS_RZ`** (`joycon_config_left_stick`/`_right_stick`
      registram só X/Y/RX/RY) — no Pro os gatilhos são digitais, e é por isso
      que a tabela da SDL diz `lefttrigger:b7`;
    * **HAT** (`joycon_config_dpad`), igual ao das outras duas máscaras.

    O PREÇO, DECLARADO E NÃO ESCONDIDO: **sob esta máscara o L2/R2 deixa de
    ser analógico.** O aparelho imitado não tem esse eixo; um jogo que leia
    aceleração progressiva do gatilho recebe ligado/desligado. Quem quer o
    gatilho adaptativo e a curva escolhe `dualsense` ou `xbox`.

    A ÚNICA divergência de propósito é o domínio dos eixos: 0-255 aqui, contra
    `-32767..32767` do Pro real (`JC_MAX_STICK_MAG`, `hid-nintendo.c:213`). A
    SDL normaliza pelo min/max que o próprio nó declara — foi assim que a
    máscara Xbox sempre funcionou com 0-255 contra o `xpad`, que usa signed —,
    e manter 0-255 evita mexer no domínio de valor do `forward_analog`, que é
    partilhado pelas três máscaras.
    """
    from evdev import AbsInfo, ecodes

    axis = AbsInfo(value=0, min=0, max=255, fuzz=0, flat=0, resolution=0)
    hat = AbsInfo(value=0, min=-1, max=1, fuzz=0, flat=0, resolution=0)
    caps: dict[int, list[Any]] = {
        ecodes.EV_ABS: [
            (ecodes.ABS_X, axis),
            (ecodes.ABS_Y, axis),
            (ecodes.ABS_RX, axis),
            (ecodes.ABS_RY, axis),
            (ecodes.ABS_HAT0X, hat),
            (ecodes.ABS_HAT0Y, hat),
        ],
        ecodes.EV_KEY: [
            ecodes.BTN_SOUTH,
            ecodes.BTN_EAST,
            ecodes.BTN_NORTH,
            ecodes.BTN_WEST,
            ecodes.BTN_Z,
            ecodes.BTN_TL,
            ecodes.BTN_TR,
            ecodes.BTN_TL2,
            ecodes.BTN_TR2,
            ecodes.BTN_SELECT,
            ecodes.BTN_START,
            ecodes.BTN_MODE,
            ecodes.BTN_THUMBL,
            ecodes.BTN_THUMBR,
        ],
    }
    if with_ff:
        caps[ecodes.EV_FF] = _capacidades_ff(ecodes)
    return caps


class _FabricaDeCapacidades(Protocol):
    """A forma dos dois construtores de capabilities — `(*, with_ff)`."""

    def __call__(self, *, with_ff: bool) -> dict[int, Any]: ...


CAPACIDADES_POR_FLAVOR: dict[str, _FabricaDeCapacidades] = {
    "dualsense": _capacidades_padrao,
    "xbox": _capacidades_padrao,
    "nintendo": _capacidades_procon,
}


def _build_capabilities(*, with_ff: bool, flavor: str = DEFAULT_FLAVOR) -> dict[int, Any]:
    """Capabilities da máscara `flavor`, com as traseiras e os Fn do Edge no fim.

    Os quatro vão aos botões extras de `TRASEIRAS_POR_FLAVOR`: a tabela Sony (DualSense e
    Nintendo) segue o Edge do `hid-playstation` do 7.2 (`BTN_TRIGGER_HAPPY1` a `4`); o Xbox, as
    paddles do Elite no `xpad` (`HAPPY5` a `8`). Os códigos vêm depois de todo botão que o SDL
    conta por posição, e nenhum `bN` se desloca. Sabor desconhecido cai no padrão, sem os quatro;
    o código que a `python-evdev` não traz fica de fora, como no `_resolve_evdev`.
    """
    from evdev import ecodes

    construtor = CAPACIDADES_POR_FLAVOR.get(flavor, _capacidades_padrao)
    caps = construtor(with_ff=with_ff)
    traseiras = TRASEIRAS_POR_FLAVOR.get(flavor, {})
    codigos = (getattr(ecodes, nome, None) for nome in traseiras.values())
    caps[ecodes.EV_KEY] = [
        *caps[ecodes.EV_KEY],
        *sorted(c for c in codigos if isinstance(c, int)),
    ]
    return caps


def _forma_do_periodico(periodico: Any, ec: Any) -> classe_do_rumble.FormaDoPeriodico:
    """A onda, o período e o envelope de um ``ff_periodic_effect`` (níveis de 0 a 255)."""
    envelope = getattr(periodico, "envelope", None)

    def _campo(fonte: Any, nome: str) -> int:
        try:
            return int(getattr(fonte, nome, 0) or 0)
        except (TypeError, ValueError):
            return 0

    return classe_do_rumble.FormaDoPeriodico(
        onda=classe_do_rumble.onda_do_codigo(_campo(periodico, "waveform"), ec),
        periodo_ms=_campo(periodico, "period"),
        ataque_ms=_campo(envelope, "attack_length"),
        nivel_do_ataque=min(255, _campo(envelope, "attack_level") >> 7),
        queda_ms=_campo(envelope, "fade_length"),
        nivel_da_queda=min(255, _campo(envelope, "fade_level") >> 7),
    )


class EfeitoDoJogo(NamedTuple):
    """Um efeito que o jogo subiu: os motores em 16 bits, a duração e, no periódico, a forma."""

    fraco: int
    forte: int
    duracao_ms: int
    forma: classe_do_rumble.FormaDoPeriodico | None = None


@dataclass
class UinputGamepad:
    """Wrapper do device virtual. Lazy-creates no `start()`."""

    name: str = DEVICE_NAME
    vendor: int = XBOX360_VENDOR
    product: int = XBOX360_PRODUCT
    bustype: int = BUS_USB
    flavor: str = "xbox"
    rumble_sink: Callable[[int, int], None] | None = None
    time_fn: Callable[[], float] = time.monotonic
    fallback_motivo: str | None = None
    aparelho: str | None = None
    identidade: str | None = None

    _device: Any = None
    _ecodes: Any = None
    _last_buttons: frozenset[str] = field(default_factory=frozenset)
    _last_axes: tuple[int, int, int, int, int, int] | None = None
    _ff_supported: bool = False
    _ff_effects: dict[int, EfeitoDoJogo | tuple[int, int, int]] = field(default_factory=dict)
    _ff_playing: dict[int, float] = field(default_factory=dict)
    _ff_inicio: dict[int, float] = field(default_factory=dict)
    _ff_atrasos: dict[int, float] = field(default_factory=dict)
    _ff_devidos: set[int] = field(default_factory=set)
    _ff_gain: float = 1.0
    _ff_last_sent: tuple[int, int] = (0, 0)
    _ff_play_count: int = 0
    _ff_nao_nulo_count: int = 0
    _ff_maior_pedido: tuple[int, int] = (0, 0)
    _ff_descartado_count: int = 0
    _ff_onda: str | None = None
    _ff_ultima_forma: classe_do_rumble.FormaDoPeriodico | None = None
    _ff_linha: classe_do_rumble.LinhaDoTempo = field(default_factory=classe_do_rumble.LinhaDoTempo)
    _ff_fio: threading.Thread | None = None
    _ff_trava: threading.Lock = field(default_factory=threading.Lock)
    _ff_pare: threading.Event = field(default_factory=threading.Event)
    _sysname: str | None = None
    _leitor_trava: threading.Lock = field(default_factory=threading.Lock)
    _escrita_trava: threading.RLock = field(default_factory=threading.RLock)
    _leitor_consulta: threading.Thread | None = None
    _leitor_conferido_em: float | None = None
    _leitor_mortos: int = 0
    _leitor_motivo: str = ""
    _jogo_no_motor: bool = False

    @classmethod
    def for_flavor(
        cls,
        flavor: str | None = DEFAULT_FLAVOR,
        *,
        rumble_sink: Callable[[int, int], None] | None = None,
    ) -> UinputGamepad:
        """Constrói o gamepad com a máscara (VID/PID/nome) do flavor dado.

        A chave já chega resolvida: quem decide a máscara de cada jogador é a
        fábrica (`virtual_pad.make_virtual_pad`), e este construtor não relê o
        registro de máscaras.
        """
        key = normalize_flavor(flavor)
        spec = FLAVORS[key]
        return cls(
            name=spec["name"],
            vendor=spec["vendor"],
            product=spec["product"],
            flavor=key,
            rumble_sink=rumble_sink,
        )

    @property
    def mascara_no_jogo(self) -> str:
        """O aparelho que o jogo vê: o `aparelho` vestido, ou a própria máscara.

        É por ele, e não pelo `flavor`, que o nó nasce (nome, VID/PID e
        capacidades) e que os botões e gatilhos saem: um Xbox 360 com a tabela
        do Pro trocaria o X e o Y de lugar e mandaria o L2 como botão.
        """
        return self.aparelho or self.flavor

    def vestir(self, aparelho: str) -> None:
        """Veste este pad, ainda não criado, com o aparelho de outra máscara.

        NO-MODO-XBOX-TUDO-FUNCIONA-01. O `flavor` fica: é a escolha do cartão,
        que o daemon compara para decidir se recria. Muda o que o kernel
        registra, e só antes do `start()`: um nó já de pé não troca de VID/PID.
        """
        if self._device is not None:
            raise RuntimeError("o pad já nasceu; vestir é antes do start()")
        spec = FLAVORS[aparelho]
        self.aparelho = aparelho
        self.name = spec["name"]
        self.vendor = spec["vendor"]
        self.product = spec["product"]

    def start(self) -> bool:
        """Cria o device. Retorna False se /dev/uinput indisponível.

        O nó nasce depois de sair o de quem parou antes (`esperar_os_nos_que_saem`).
        """
        if self._device is not None:
            return True
        try:
            from evdev import ecodes
        except ImportError:
            logger.warning("python-evdev não instalado — emulação de gamepad indisponível")
            return False
        from hefesto_dualsense4unix.integrations.uhid_gamepad import esperar_os_nos_que_saem

        esperar_os_nos_que_saem()
        herdado = self._adotar_o_herdado()
        if herdado is not None:
            device, self._ff_supported = herdado
        else:
            device = self._create_device(with_ff=True)
            if device is not None:
                self._ff_supported = True
            else:
                device = self._create_device(with_ff=False)
                if device is None:
                    return False
                self._ff_supported = False
                logger.warning("uinput_ff_indisponivel_vpad_sem_rumble", name=self.name)
            self._guardar_no_deposito(device)
        self._device = device
        self._ecodes = ecodes
        self._sysname = _sysname_do_uinput(device)
        if self._ff_supported:
            self._iniciar_o_fio_da_vibracao()
        logger.info("uinput_device_created", name=self.name, flavor=self.flavor,
                    no_jogo=self.mascara_no_jogo,
                    vendor=hex(self.vendor), product=hex(self.product),
                    ff=self._ff_supported)
        return True

    def _nome_no_deposito(self, com_ff: bool) -> str | None:
        """O ``FDNAME`` do nó deste pad: a roupa, o FF e o aparelho; None sem a identidade."""
        so_hex = re.sub(r"[^0-9a-f]", "", (self.identidade or "").lower())
        if len(so_hex) != 12:
            return None
        return sd_notify.nome_no_deposito(
            "hefesto-uinput", self.mascara_no_jogo, f"{self.vendor:04x}{self.product:04x}",
            "ff1" if com_ff else "ff0", so_hex,
        )

    def _adotar_o_herdado(self) -> tuple[Any, bool] | None:
        """O nó que o serviço anterior guardou no depósito vira o deste pad, sem
        `UI_DEV_CREATE`: o jogo segue com o mesmo `event`. Devolve ``(device, com_ff)``.
        OS-PADS-VIRTUAIS-SOBREVIVEM-A-QUEDA-DO-SERVICO-01."""
        for com_ff in (True, False):
            nome = self._nome_no_deposito(com_ff)
            fd = sd_notify.tomar_herdado(nome)
            if fd is None or nome is None:
                continue
            device = _uinput_herdado(fd, self.name)
            if device is None:
                sd_notify.soltar_descritor(nome)
                with contextlib.suppress(OSError):
                    os.close(fd)
                continue
            self.__dict__["_no_deposito"] = nome
            logger.info("uinput_device_herdado", name=self.name, no_jogo=self.mascara_no_jogo,
                        ff=com_ff)
            return device, com_ff
        return None

    def _guardar_no_deposito(self, device: Any) -> None:
        """Guarda o nó recém-criado no depósito do systemd (sem identidade, não guarda)."""
        fd = getattr(device, "fd", None)
        nome = self._nome_no_deposito(self._ff_supported)
        if isinstance(fd, int) and fd >= 0 and nome and sd_notify.guardar_descritor(fd, nome):
            self.__dict__["_no_deposito"] = nome

    def _iniciar_o_fio_da_vibracao(self) -> None:
        """Sobe o fio que responde a vibração na hora (só com fd de verdade)."""
        fd = getattr(self._device, "fd", None)
        if not isinstance(fd, int) or fd < 0:
            return
        self._ff_pare = threading.Event()
        fio = threading.Thread(
            target=self._atender_a_vibracao,
            args=(self._device, fd, self._ff_pare),
            name=f"hefesto-ff-{self.mascara_no_jogo}",
            daemon=True,
        )
        self._ff_fio = fio
        try:
            fio.start()
        except RuntimeError as exc:
            logger.warning("uinput_fio_da_vibracao_nao_nasceu", err=str(exc),
                           name=self.name)
            self._ff_fio = None

    def _atender_a_vibracao(self, device: Any, fd: int, pare: threading.Event) -> None:
        """O laço do fio: acorda quando o fd tem evento e atende na hora."""
        while not pare.is_set():
            try:
                prontos = prontos_para_ler([fd], _FF_FIO_ACORDA_S)
            except (OSError, ValueError):
                return
            if not prontos or pare.is_set():
                continue
            with self._ff_trava:
                for _ in range(_FF_MAX_EVENTS_PER_PUMP):
                    try:
                        event = device.read_one()
                    except (BlockingIOError, OSError):
                        break
                    if event is None:
                        break
                    try:
                        self._handle_ff_event(event)
                    except Exception as exc:
                        logger.warning("vpad_ff_event_failed", err=str(exc))

    def _create_device(self, *, with_ff: bool) -> Any | None:
        """Cria o UInput do python-evdev; None em falha (o start decide o fallback)."""
        from evdev import UInput

        fabrica = _uinput_sem_no_proprio(UInput) if isinstance(UInput, type) else UInput
        try:
            return fabrica(
                _build_capabilities(with_ff=with_ff, flavor=self.mascara_no_jogo),
                name=self.name,
                vendor=self.vendor,
                product=self.product,
                version=DEVICE_VERSION,
                bustype=self.bustype,
                max_effects=MAX_FF_EFFECTS if with_ff else 0,
            )
        except Exception as exc:
            logger.warning("uinput_device_create_failed", err=str(exc), ff=with_ff)
            return None

    def stop(self) -> None:
        """Fecha o pad UMA vez, mesmo com dois `stop()` ao mesmo tempo."""
        resto = self.parar_sem_esperar()
        if resto is not None:
            resto()

    def parar_sem_esperar(self) -> Callable[[], None] | None:
        """O pad deixa de aceitar escrita agora; o que é lento volta para quem o rodar.

        Aqui fica só a memória: o aviso de parada ao fio do rumble e o nó que sai do pad
        (`is_active` já é falso). Devolve o resto, o `join` do fio do rumble, o rumble zerado
        no físico, o `close` do nó que destrói o dispositivo no kernel e a limpeza do estado,
        ou `None` se o pad já estava fechado. O `stop` roda o resto na hora.
        """
        fio = getattr(self, "_ff_fio", None)
        if self._device is None and fio is None:
            return None
        if fio is not None:
            self._ff_pare.set()
        with self._escrita_trava:
            device = self.__dict__.pop("_device", None)
            self._device = None
        no_deposito: str | None = self.__dict__.pop("_no_deposito", None)
        return lambda: self._terminar_a_parada(fio, device, no_deposito)

    def _terminar_a_parada(
        self, fio: threading.Thread | None, device: Any, no_deposito: str | None = None
    ) -> None:
        """O resto do :meth:`parar_sem_esperar`, no fio de quem o recebeu."""
        if fio is not None:
            fio.join(timeout=2 * _FF_FIO_ACORDA_S + 0.5)
            if self._ff_fio is fio:
                self._ff_fio = None
        if device is None:
            return
        if self._ff_last_sent != (0, 0) and self.rumble_sink is not None:
            with contextlib.suppress(Exception):
                self.rumble_sink(0, 0)
        if no_deposito and sd_notify.esta_parando() and sd_notify.no_deposito(no_deposito):
            self._largar_o_no(device)
        _fechar_o_no(device, no_deposito)
        if self._device is not None:
            return
        self._ecodes = None
        self._last_buttons = frozenset()
        self._last_axes = None
        self._ff_supported = False
        self._ff_effects.clear()
        self._ff_playing.clear()
        self._ff_inicio.clear()
        self._ff_atrasos.clear()
        self._ff_devidos.clear()
        self._ff_gain = 1.0
        self._ff_last_sent = (0, 0)
        self._ff_play_count = 0
        self._ff_nao_nulo_count = 0
        self._ff_maior_pedido = (0, 0)
        self._ff_descartado_count = 0
        self._ff_onda = None
        self._ff_ultima_forma = None
        self._ff_linha = classe_do_rumble.LinhaDoTempo()
        self._sysname = None
        with self._leitor_trava:
            self._leitor_mortos = 0
            self._leitor_conferido_em = None
            self._jogo_no_motor = False

    def is_active(self) -> bool:
        return self._device is not None

    @property
    def ff_supported(self) -> bool:
        """True se o device virtual nasceu com EV_FF (rumble do jogo roteável)."""
        return self._ff_supported

    @property
    def ff_play_count(self) -> int:
        """Nº de play de FF que o JOGO pediu neste vpad (diagnóstico de rumble)."""
        return self._ff_play_count

    @property
    def ff_nao_nulo_count(self) -> int:
        """Nº de pedidos com FORÇA — os que fariam o motor mexer."""
        return self._ff_nao_nulo_count

    @property
    def ff_maior_pedido(self) -> tuple[int, int]:
        """Maior par (weak, strong) pedido pelo jogo — "dava para sentir?"."""
        return self._ff_maior_pedido

    @property
    def ff_descartado_count(self) -> int:
        """Nº de play de efeito que NÃO tínhamos no catálogo (perdido por nós)."""
        return self._ff_descartado_count

    @property
    def onda_do_periodico(self) -> str | None:
        """A onda do ``FF_PERIODIC`` que soa agora (quadrada, triângulo…); ``None`` sem ele."""
        return self._ff_onda

    @property
    def ff_forma_do_periodico(self) -> dict[str, Any] | None:
        """A última forma de ``FF_PERIODIC`` que o jogo subiu, para o IPC; ``None`` sem nenhuma."""
        forma = self._ff_ultima_forma
        return None if forma is None else asdict(forma)

    @property
    def ff_por_classe(self) -> dict[str, int]:
        """Quantos rumbles do jogo de cada classe acabaram neste pad (``classe_do_rumble``)."""
        return dict(self._ff_linha.contagem)

    @property
    def ff_ultimos_trechos(self) -> list[tuple[str, int, int, int]]:
        """Os últimos rumbles que acabaram: ``(classe, duração em ms, fraco, forte)``."""
        return list(self._ff_linha.ultimos)

    @property
    def ff_last_sent(self) -> tuple[int, int]:
        """Último par (weak, strong) 0-255 entregue ao sink (rumble do jogo)."""
        return self._ff_last_sent

    @property
    def backend(self) -> str:
        """Sempre "uinput": device de evdev (sem hidraw). É o backend da máscara"""
        return "uinput"

    def forward_analog(
        self,
        *,
        lx: int,
        ly: int,
        rx: int,
        ry: int,
        l2: int,
        r2: int,
    ) -> None:
        """Aplica valores analógicos no device virtual (só o que MUDOU), um escritor por vez."""
        with self._escrita_trava:
            self._forward_analog(lx, ly, rx, ry, l2, r2)

    def _forward_analog(self, lx: int, ly: int, rx: int, ry: int, l2: int, r2: int) -> None:
        if self._device is None or self._ecodes is None:
            return
        axes = (lx, ly, rx, ry, l2, r2)
        last = self._last_axes
        if axes == last:
            return
        ec = self._ecodes
        if self.mascara_no_jogo == "nintendo":
            self._forward_analog_procon(axes, last, ec)
            return
        codes = (ec.ABS_X, ec.ABS_Y, ec.ABS_RX, ec.ABS_RY, ec.ABS_Z, ec.ABS_RZ)
        emitted = False
        for idx, code in enumerate(codes):
            if last is None or axes[idx] != last[idx]:
                self._device.write(ec.EV_ABS, code, axes[idx])
                emitted = True
        if emitted:
            self._device.syn()
        self._last_axes = axes

    def _forward_analog_procon(
        self,
        axes: tuple[int, int, int, int, int, int],
        last: tuple[int, int, int, int, int, int] | None,
        ec: Any,
    ) -> None:
        """O mesmo trabalho sob a máscara `nintendo`: 4 eixos + 2 botões."""
        emitido = False
        for idx, code in enumerate((ec.ABS_X, ec.ABS_Y, ec.ABS_RX, ec.ABS_RY)):
            if last is None or axes[idx] != last[idx]:
                self._device.write(ec.EV_ABS, code, axes[idx])
                emitido = True
        for idx, code in ((4, ec.BTN_TL2), (5, ec.BTN_TR2)):
            antes = self._gatilho_apertado(last[idx], False) if last else False
            agora = self._gatilho_apertado(axes[idx], antes)
            if agora != antes:
                self._device.write(ec.EV_KEY, code, 1 if agora else 0)
                emitido = True
        if emitido:
            self._device.syn()
        self._last_axes = axes

    @staticmethod
    def _gatilho_apertado(valor: int, antes: bool) -> bool:
        """O gatilho analógico (0-255) como bit, com histerese."""
        if antes:
            return valor > LIMIAR_DO_GATILHO_SOLTO
        return valor >= LIMIAR_DO_GATILHO

    def forward_buttons(self, pressed: frozenset[str]) -> None:
        """Aplica set de botões pressionados (diff com o último), um escritor por vez.

        O pad tem dois escritores, o fio da entrada e o tique do laço: a trava fecha o report
        inteiro (as teclas, o direcional e o ``syn``) antes de o outro escrever.
        """
        with self._escrita_trava:
            self._forward_buttons(pressed)

    def _forward_buttons(self, pressed: frozenset[str]) -> None:
        if self._device is None or self._ecodes is None:
            return

        newly_pressed = pressed - self._last_buttons
        newly_released = self._last_buttons - pressed

        dpad_x, dpad_y = self._dpad_vector(pressed)
        last_dpad_x, last_dpad_y = self._dpad_vector(self._last_buttons)

        ec = self._ecodes
        for name in newly_pressed:
            code = self._resolve_evdev(name, ec)
            if code is not None:
                self._device.write(ec.EV_KEY, code, 1)
        for name in newly_released:
            code = self._resolve_evdev(name, ec)
            if code is not None:
                self._device.write(ec.EV_KEY, code, 0)

        if dpad_x != last_dpad_x:
            self._device.write(ec.EV_ABS, ec.ABS_HAT0X, dpad_x)
        if dpad_y != last_dpad_y:
            self._device.write(ec.EV_ABS, ec.ABS_HAT0Y, dpad_y)

        self._device.syn()
        self._last_buttons = frozenset(pressed)

    def _largar_o_no(self, device: Any) -> None:
        """O nó que fica no depósito do systemd fica largado: nada apertado, eixos no centro.

        Sem isto, o botão e o eixo do último envio seguiriam no jogo até o serviço voltar.
        """
        ec = self._ecodes
        if ec is None:
            return
        try:
            for nome in self._last_buttons:
                code = self._resolve_evdev(nome, ec)
                if code is not None:
                    device.write(ec.EV_KEY, code, 0)
            eixos = [(ec.ABS_X, 128), (ec.ABS_Y, 128), (ec.ABS_RX, 128), (ec.ABS_RY, 128),
                     (ec.ABS_HAT0X, 0), (ec.ABS_HAT0Y, 0)]
            if self.mascara_no_jogo == "nintendo":
                for code in (ec.BTN_TL2, ec.BTN_TR2):
                    device.write(ec.EV_KEY, code, 0)
            else:
                eixos += [(ec.ABS_Z, 0), (ec.ABS_RZ, 0)]
            for code, valor in eixos:
                device.write(ec.EV_ABS, code, valor)
            device.syn()
        except Exception as exc:
            logger.info("uinput_no_largado_falhou", err=str(exc))

    def _resolve_evdev(self, hefesto_name: str, ecodes_mod: Any) -> int | None:
        tabela = BOTOES_POR_FLAVOR.get(self.mascara_no_jogo, BUTTON_TO_UINPUT)
        if hefesto_name in tabela:
            key = tabela[hefesto_name]
            code = getattr(ecodes_mod, key, None)
            return int(code) if isinstance(code, int) else None
        return None


    def pump_ff(self) -> None:
        """Drena o protocolo de FF do vpad e repassa o rumble do jogo ao sink."""
        device = self._device
        if device is None or not self._ff_supported:
            return
        fio = getattr(self, "_ff_fio", None)
        if fio is not None and fio.is_alive():
            with self._ff_trava:
                self._refresh_ff()
            return
        for _ in range(_FF_MAX_EVENTS_PER_PUMP):
            try:
                event = device.read_one()
            except (BlockingIOError, OSError):
                break
            if event is None:
                break
            try:
                self._handle_ff_event(event)
            except Exception as exc:
                logger.warning("vpad_ff_event_failed", err=str(exc))
        self._refresh_ff()

    def _handle_ff_event(self, event: Any) -> None:
        """Trata UM evento vindo do fd do uinput (handshake FF ou play/stop)."""
        ec = self._ecodes
        etype = int(event.type)
        code = int(event.code)
        value = int(event.value)
        if etype == ec.EV_UINPUT and code == ec.UI_FF_UPLOAD:
            upload = self._device.begin_upload(value)
            effect = upload.effect
            efeito = self._parse_ff_effect(effect)
            self._ff_effects[int(effect.id)] = efeito
            if efeito.forma is not None:
                self._ff_ultima_forma = efeito.forma
            self._ff_atrasos[int(effect.id)] = self._atraso_do_efeito(effect)
            upload.retval = 0
            self._device.end_upload(upload)
        elif etype == ec.EV_UINPUT and code == ec.UI_FF_ERASE:
            erase = self._device.begin_erase(value)
            effect_id = int(erase.effect_id)
            self._ff_effects.pop(effect_id, None)
            self._ff_atrasos.pop(effect_id, None)
            self._parar_o_efeito(effect_id)
            self._ff_devidos.discard(effect_id)
            erase.retval = 0
            self._device.end_erase(erase)
        elif etype == ec.EV_FF and code == ec.FF_GAIN:
            self._ff_gain = max(0, min(0xFFFF, value)) / 0xFFFF
        elif etype == ec.EV_FF:
            if value > 0:
                self._start_ff_effect(code, repeats=value)
            else:
                self._parar_o_efeito(code)

    def _parse_ff_effect(self, effect: Any) -> EfeitoDoJogo:
        """Extrai (weak16, strong16, duração_ms, forma do periódico) de um efeito FF do kernel."""
        ec = self._ecodes
        duration_ms = int(effect.ff_replay.length)
        etype = int(effect.type)
        if etype == ec.FF_RUMBLE:
            rumble = effect.u.ff_rumble_effect
            weak = int(rumble.weak_magnitude) & 0xFFFF
            strong = int(rumble.strong_magnitude) & 0xFFFF
            return EfeitoDoJogo(weak, strong, duration_ms)
        if etype == ec.FF_PERIODIC:
            periodico = effect.u.ff_periodic_effect
            magnitude = min(0xFFFF, abs(int(periodico.magnitude)) * 2)
            forma = _forma_do_periodico(periodico, ec)
            return EfeitoDoJogo(magnitude, magnitude, duration_ms, forma)
        return EfeitoDoJogo(0, 0, duration_ms)

    @staticmethod
    def _atraso_do_efeito(effect: Any) -> float:
        """O `replay.delay` do efeito, em segundos (o `ff-memless` do kernel o honra)."""
        try:
            atraso_ms = int(getattr(effect.ff_replay, "delay", 0) or 0)
        except (TypeError, ValueError):
            return 0.0
        return max(0, atraso_ms) / 1000.0

    def _start_ff_effect(self, effect_id: int, *, repeats: int) -> None:
        """Marca o efeito como tocando: começa em agora + atraso, dura duração x repetições.

        O efeito tocado fica DEVIDO até um tique somá-lo: o toque mais curto que o
        intervalo entre dois tiques chega ao controle, em vez de vencer antes da soma.
        """
        params = self._ff_effects.get(effect_id)
        if params is None:
            self._ff_descartado_count += 1
            return
        inicio = self.time_fn() + self._ff_atrasos.get(effect_id, 0.0)
        duration_ms = params[2]
        deadline = (
            math.inf if duration_ms <= 0 else inicio + (duration_ms * max(1, repeats)) / 1000.0
        )
        self._ff_playing[effect_id] = deadline
        self._ff_inicio[effect_id] = inicio
        self._ff_devidos.add(effect_id)
        self._ff_play_count += 1

    def _parar_o_efeito(self, effect_id: int) -> None:
        """O jogo parou o efeito: o que já começou ainda conta o tique devido."""
        inicio = self._ff_inicio.pop(effect_id, None)
        self._ff_playing.pop(effect_id, None)
        if inicio is not None and self.time_fn() < inicio:
            self._ff_devidos.discard(effect_id)

    def _soltar_o_motor_do_jogo_morto(self) -> None:
        """Solta os efeitos quando nenhum jogo lê mais este pad, pelo veredito do uhid.

        O efeito de duração 0 toca até o jogo mandar parar, sem teto de tempo. A pergunta
        «o jogo ainda lê este controle?» sai num fio curto a cada `_CONFERE_O_LEITOR_S`, só
        com motor ligado; duas consultas seguidas sem jogo soltam todo efeito que toca.
        """
        if self._ff_last_sent == (0, 0):
            with self._leitor_trava:
                self._leitor_mortos = 0
                self._leitor_conferido_em = None
                self._jogo_no_motor = False
            return
        if self._leitor_mortos >= _MORTO_POR_SEGUIDAS:
            logger.warning(
                "uinput_rumble_do_jogo_morto",
                name=self.name,
                ultimo=self._ff_last_sent,
                motivo=self._leitor_motivo,
            )
            self._ff_playing.clear()
            self._ff_inicio.clear()
            self._ff_devidos.clear()
            with self._leitor_trava:
                self._leitor_mortos = 0
                self._leitor_conferido_em = None
                self._jogo_no_motor = False
            return
        consulta = self._leitor_consulta
        if consulta is not None and consulta.is_alive():
            return
        agora = self.time_fn()
        conferido = self._leitor_conferido_em
        if conferido is not None and agora - conferido < _CONFERE_O_LEITOR_S:
            return
        self._leitor_conferido_em = agora
        fio = threading.Thread(
            target=self._consultar_o_leitor, name=f"hefesto-leitor-{self.mascara_no_jogo}",
            daemon=True,
        )
        self._leitor_consulta = fio
        fio.start()

    def _consultar_o_leitor(self) -> None:
        """O veredito de `CONSULTAR_O_LEITOR`: o morto soma; o vivo e o «não sei» zeram."""
        try:
            vivo, motivo = CONSULTAR_O_LEITOR(self)
        except Exception as exc:
            vivo, motivo = None, f"a consulta falhou: {exc}"
        with self._leitor_trava:
            self._leitor_motivo = motivo
            if vivo is True and self._ff_last_sent != (0, 0):
                self._jogo_no_motor = True
            if vivo is False and self._ff_last_sent != (0, 0):
                self._leitor_mortos += 1
            else:
                self._leitor_mortos = 0

    def _refresh_ff(self) -> None:
        """Soma os efeitos que tocam e os devidos, expira os vencidos e entrega ao sink."""
        self._soltar_o_motor_do_jogo_morto()
        now = self.time_fn()
        contam = {
            i
            for i, deadline in self._ff_playing.items()
            if self._ff_inicio.get(i, now) <= now < deadline
        }
        contam |= {i for i in self._ff_devidos if self._ff_inicio.get(i, now) <= now}
        self._ff_devidos -= contam
        for effect_id in [i for i, deadline in self._ff_playing.items() if now >= deadline]:
            del self._ff_playing[effect_id]
            self._ff_inicio.pop(effect_id, None)
        weak_total = 0
        strong_total = 0
        onda: str | None = None
        maior_periodico = -1
        for effect_id in contam:
            params = self._ff_effects.get(effect_id)
            if params is None:
                continue
            weak_total += params[0]
            strong_total += params[1]
            forma = getattr(params, "forma", None)
            if isinstance(forma, classe_do_rumble.FormaDoPeriodico) and params[0] > maior_periodico:
                onda, maior_periodico = forma.onda, params[0]
        gain = self._ff_gain
        weak = min(0xFFFF, int(weak_total * gain)) >> 8
        strong = min(0xFFFF, int(strong_total * gain)) >> 8
        pair = (weak, strong)
        self._ff_onda = onda if (weak or strong) else None
        if pair == self._ff_last_sent:
            return
        self._ff_linha.anotar(now, weak, strong, self._ff_onda)
        if weak or strong:
            self._ff_nao_nulo_count += 1
            self._ff_maior_pedido = pedido_mais_forte(self._ff_maior_pedido, pair)
        self._ff_last_sent = pair
        sink = self.rumble_sink
        if sink is None:
            return
        try:
            sink(weak, strong)
        except Exception as exc:
            logger.warning("vpad_ff_sink_failed", err=str(exc))

    @staticmethod
    def _dpad_vector(pressed: frozenset[str]) -> tuple[int, int]:
        x = 0
        y = 0
        if "dpad_left" in pressed:
            x = -1
        elif "dpad_right" in pressed:
            x = 1
        if "dpad_up" in pressed:
            y = -1
        elif "dpad_down" in pressed:
            y = 1
        return x, y

    @property
    def eixos_no_jogo(self) -> tuple[int, int, int, int] | None:
        """Os quatro eixos do último envio ao nó (`_last_axes`); `None` sem nó ou sem envio."""
        if self._device is None:
            return None
        ultimo = self._last_axes
        if ultimo is None:
            return None
        return (ultimo[0], ultimo[1], ultimo[2], ultimo[3])


CONSULTAR_O_LEITOR: Callable[[UinputGamepad], tuple[bool | None, str]] = (
    _consultar_o_leitor_do_pad
)


__all__ = [
    "BOTOES_POR_FLAVOR",
    "BOTOES_POSICIONAIS",
    "BUS_USB",
    "BUTTON_TO_UINPUT",
    "CAPACIDADES_POR_FLAVOR",
    "DEFAULT_FLAVOR",
    "DEVICE_NAME",
    "DEVICE_VERSION",
    "DUALSENSE_EDGE_NAME",
    "DUALSENSE_EDGE_PRODUCT",
    "DUALSENSE_NAME",
    "DUALSENSE_PRODUCT",
    "DUALSENSE_VENDOR",
    "FLAVORS",
    "FLAVOR_SINONIMOS",
    "MAX_FF_EFFECTS",
    "NINTENDO_PROCON_NAME",
    "NINTENDO_PROCON_PRODUCT",
    "NINTENDO_VENDOR",
    "TRASEIRAS_POR_FLAVOR",
    "XBOX360_NAME",
    "XBOX360_PRODUCT",
    "XBOX360_VENDOR",
    "UinputGamepad",
    "botoes_posicionais",
    "nomes_de_flavor_aceitos",
    "normalize_flavor",
    "resolver_flavor",
]
