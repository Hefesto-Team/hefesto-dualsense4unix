"""Gamepad virtual via /dev/uhid — um DualSense DE VERDADE (SPRINT-UHID-VPAD-01).

Por que este módulo existe
--------------------------
O vpad de `uinput_gamepad.py` é um device de **evdev**: ele não tem hidraw. O SDL,
ao ver a máscara DualSense (VID/PID 054c:0ce6), usa o driver PS5 e procura o
**hidraw** para vibrar — não acha, e a vibração morre. Foi por isso que a máscara
Xbox 360 virou obrigatória para o rumble funcionar, e por isso a matriz de
paridade (`2026-07-13-sprint-paridade-de-features.md`) marcou como MORTO no vpad:
gatilhos adaptativos, lightbar, giroscópio, touchpad e bateria.

O uhid registra um device **HID** no kernel. O driver `hid_playstation` faz bind
nele e constrói o DualSense inteiro — de graça, com o código que já está no
kernel::

    playstation 0003:054C:0CE6.000C: hidraw6: USB HID v1.00 Gamepad [...]
    input: ... P1  /  ... P1 Motion Sensors  /  ... P1 Touchpad  /  ... Headset Jack
    playstation 0003:054C:0CE6.000C: Registered DualSense controller
    leds/: input86:rgb:indicator + input86:white:player-1..5

E o rumble que o jogo pede chega a nós como `UHID_OUTPUT` — de onde o
`rumble_sink` o entrega ao controle físico, igual ao caminho FF do uinput.

Como o device é forjado
-----------------------
O report descriptor e os feature reports (0x05 calibração, 0x09 MAC, 0x20
firmware) são os que o `hid_playstation` pede no probe
(`dualsense_get_mac_address`, `dualsense_get_calibration_data`,
`dualsense_get_firmware_info`). Desde VPAD-03/BT-01 eles vêm do **blueprint
canônico embutido** (`uhid_blueprint.py`) — nenhuma leitura do controle físico
no caminho de criação, então o vpad sobe até sem controle conectado e o EIO do
BT ocioso deixou de existir como modo de falha. A captura do físico
(`capture_dualsense_blueprint`) sobrevive como ferramenta de diagnóstico.

Três detalhes custaram um PoC e não podem se perder:

1. **MAC duplicado faz o probe falhar** com ``Duplicate device found for MAC
   address ... / Failed to create dualsense / probe failed -17``. Cada vpad
   precisa do seu MAC, na faixa localmente administrada (ver `vpad_mac`, e
   `player_mac` para o piso). Desde COOP-QUE-NÃO-DESMONTA-01/E3 esse MAC segue
   o CONTROLE FÍSICO, não o número do jogador: o número é reciclado quando
   alguém sai da mesa, e o MAC não pode ser reciclado junto.
2. **Responder UHID_GET_REPORT é obrigatório** durante o probe — sem isso o
   driver não registra o controle.
3. **UHID_SET_REPORT também precisa de reply**, senão o probe trava.

Degradação: sem `/dev/uhid` (ou sem permissão, ou kernel sem `hid_playstation`),
`start()` devolve False e o chamador cai no `UinputGamepad` — sem crash, mas
avisando que a vibração da máscara DualSense não vai funcionar.
"""
from __future__ import annotations

import collections
import contextlib
import errno
import fcntl
import os
import re
import struct
import threading
import time
from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.core import system_check
from hefesto_dualsense4unix.core.ds_output_report import USB_REPORT_ID
from hefesto_dualsense4unix.core.numeros_da_sony import (
    BOTOES2_DA_ROUPA,
    HID_PHYS_DO_PAD,
    PID_DUALSENSE,
    PID_DUALSENSE_EDGE,
    PREFIXO_DO_MAC_DO_PAD,
    VENDOR_SONY,
    roupa_normalizada,
)
from hefesto_dualsense4unix.core.physical_report_reader import (
    BATTERY_STATUS_OFFSET,
    BUTTONS2_OFFSET,
    CALIBRATION_FEATURE_ID,
    CALIBRATION_FEATURE_SIZE,
    FIRMWARE_FEATURE_ID,
    FIRMWARE_FEATURE_SIZE,
    INPUT_PAYLOAD_USB_SIZE,
    INPUT_REPORT_USB,
    JACK_STATUS_OFFSET,
    MAC_FEATURE_ID,
    MAC_FEATURE_SIZE,
)
from hefesto_dualsense4unix.core.ritmo_do_fio import PISO_DA_VOLTA_S
from hefesto_dualsense4unix.core.rumble import pedido_mais_forte
from hefesto_dualsense4unix.integrations import o_cabo_em_espera, pad_usb, usb_pai
from hefesto_dualsense4unix.utils import sd_notify
from hefesto_dualsense4unix.utils.espera import prontos_para_ler
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.repo_files import como_atualizar_esta_instalacao

logger = get_logger(__name__)

UHID_NODE = "/dev/uhid"

UHID_DESTROY = 1
UHID_START = 2
UHID_STOP = 3
UHID_OPEN = 4
UHID_CLOSE = 5
UHID_OUTPUT = 6
UHID_GET_REPORT = 9
UHID_GET_REPORT_REPLY = 10
UHID_CREATE2 = 11
UHID_INPUT2 = 12
UHID_SET_REPORT = 13
UHID_SET_REPORT_REPLY = 14

HID_MAX_DESCRIPTOR_SIZE = 4096

_CREATE2_HEAD = 128 + 64 + 64 + 2 + 2 + 4 + 4 + 4 + 4
UHID_EVENT_SIZE = 4 + _CREATE2_HEAD + HID_MAX_DESCRIPTOR_SIZE

BUS_USB = 0x03

DUALSENSE_VENDOR = VENDOR_SONY
DUALSENSE_PRODUCT = PID_DUALSENSE

VPAD_PRODUCT = PID_DUALSENSE_EDGE

_FEATURE_SIZES: tuple[tuple[int, int], ...] = (
    (CALIBRATION_FEATURE_ID, CALIBRATION_FEATURE_SIZE),
    (MAC_FEATURE_ID, MAC_FEATURE_SIZE),
    (FIRMWARE_FEATURE_ID, FIRMWARE_FEATURE_SIZE),
)

_OUTPUT_REPORT_USB = USB_REPORT_ID

_VALID_FLAG0_OFFSET = 0
_RUMBLE_WEAK_OFFSET = 2
_RUMBLE_STRONG_OFFSET = 3

_VIBRATION_FLAGS = 0x03

_CONFERE_O_LEITOR_S = 3.0

_MORTO_POR_SEGUIDAS = 2

_ESTADOS_SEM_LEITOR = frozenset("ZTX")

RAIZ_DO_PROC = "/proc"

_TOQUE_MINIMO_TIQUES = 1

_TRIGGER_FLAGS = 0x0C

_LUZ_FLAGS = 0x14

_MAX_EVENTS_PER_PUMP = 64

_UHID_FIO_ACORDA_S = 1.0

_FIO_NO_TIQUE_S = 0.005

_QUEDA_LENTA_MS = 17.0

CONTAGEM: dict[str, int] = {"queda_lenta": 0}

_ANEL_DE_VIBRACAO_MAX = 8

RAMO_V1 = "v1"
RAMO_V2 = "v2"
RAMO_PARADA_SDL = "parada_sdl"
RAMO_DESCARTADO = "descartado"

ATIVIDADE_TRIGGER = "trigger"
ATIVIDADE_LIGHTBAR = "lightbar"
ATIVIDADE_PLAYER_LEDS = "player_leds"
ATIVIDADE_RUMBLE = "rumble"
ATIVIDADE_TOUCHPAD_CLICK = "touchpad_click"
ATIVIDADE_OUTPUT = "output"
ATIVIDADE_JACK = "jack"
ATIVIDADE_AUDIO_DO_JOGO = "audio_do_jogo"

_AUDIO_FLAGS_DO_JOGO = 0xF0

_ATIVIDADE_POR_CATEGORIA: dict[str, str] = {
    "trigger_left": ATIVIDADE_TRIGGER,
    "trigger_right": ATIVIDADE_TRIGGER,
    "lightbar": ATIVIDADE_LIGHTBAR,
    "player_leds": ATIVIDADE_PLAYER_LEDS,
}

_VALID_FLAG1_OFFSET = 1
_TRIGGER_R_BLOCK_OFFSET = 10
_TRIGGER_L_BLOCK_OFFSET = 21
_TRIGGER_BLOCK_LEN = 11
_PLAYER_LEDS_OFFSET = 43
_LIGHTBAR_RGB_OFFSET = 44

_TRIGGER_R_EFFECT_ENABLE = 0x04
_TRIGGER_L_EFFECT_ENABLE = 0x08

_LIGHTBAR_CONTROL_ENABLE = 0x04
_PLAYER_INDICATOR_CONTROL_ENABLE = 0x10

_PLAYER_LEDS_MASK = 0x1F

_REPLICA_MIN_INTERVAL_S = PISO_DA_VOLTA_S

_GAME_REPLICA_GRACE_S = 0.5

_GUARDADAS_NA_GRACA = frozenset({"trigger_right", "trigger_left"})
_REPLICADAS_EM_SEQUENCIA = frozenset({"trigger_right", "trigger_left"})
_SEQUENCIA_MAX = 8

_INPUT_REPORT_USB = INPUT_REPORT_USB

_INPUT_PAYLOAD_SIZE = INPUT_PAYLOAD_USB_SIZE

_SEQ_OFFSET = 6
_BUTTONS0_OFFSET = 7
_BUTTONS1_OFFSET = 8
_BUTTONS2_OFFSET = BUTTONS2_OFFSET

_STICK_CENTER = 0x80
_AXES_NEUTRAL = (_STICK_CENTER, _STICK_CENTER, _STICK_CENTER, _STICK_CENTER, 0, 0)

_BUTTONS0_BITS: dict[str, int] = {
    "square": 0x10,
    "cross": 0x20,
    "circle": 0x40,
    "triangle": 0x80,
}
_BUTTONS1_BITS: dict[str, int] = {
    "l1": 0x01,
    "r1": 0x02,
    "l2_btn": 0x04,
    "r2_btn": 0x08,
    "create": 0x10,
    "options": 0x20,
    "l3": 0x40,
    "r3": 0x80,
}
_BUTTONS2_BITS: dict[str, int] = {
    "ps": 0x01,
    "mic_btn": 0x04,
    "fn_esquerdo": 0x10,
    "fn_direito": 0x20,
    "traseira_esquerda": 0x40,
    "traseira_direita": 0x80,
}

_TOUCHPAD_BUTTONS = frozenset({
    "touchpad", "touchpad_press",
    "touchpad_left_press", "touchpad_middle_press", "touchpad_right_press",
})
_TOUCHPAD_BIT = 0x02

_TOUCH_POINT_OFFSETS = (32, 36)
_TOUCH_INACTIVE = 0x80

_MOTION_WINDOW_START = 15
_MOTION_WINDOW_LEN = 25
_MOTION_WINDOW = slice(_MOTION_WINDOW_START, _MOTION_WINDOW_START + _MOTION_WINDOW_LEN)

_MOTION_NEUTRAL = bytes(
    _TOUCH_INACTIVE if offset in _TOUCH_POINT_OFFSETS else 0
    for offset in range(_MOTION_WINDOW_START, _MOTION_WINDOW_START + _MOTION_WINDOW_LEN)
)

_GIRO_NA_JANELA = slice(0, 6)

CAUSA_DA_PECA_MUDA = "peca_muda"
CAUSA_DE_ACESSIVEL = "acessivel"


def janela_em_repouso(janela: bytes) -> bytes:
    """A janela de movimento da peça muda: giro zero, a última aceleração, os dedos fora."""
    if len(janela) != _MOTION_WINDOW_LEN:
        return _MOTION_NEUTRAL
    repouso = bytearray(janela)
    repouso[_GIRO_NA_JANELA] = bytes(6)
    for offset in _TOUCH_POINT_OFFSETS:
        repouso[offset - _MOTION_WINDOW_START] |= _TOUCH_INACTIVE
    return bytes(repouso)


_CALIBRATION_FEATURE_ID = CALIBRATION_FEATURE_ID
_CALIBRATION_FEATURE_SIZE = CALIBRATION_FEATURE_SIZE

_STATUS_OFFSET = BATTERY_STATUS_OFFSET
_STATUS_DESCONHECIDO = 0x1F

_STATUS1_OFFSET = JACK_STATUS_OFFSET

_STATUS1_NEUTRO = 0x00

_STATUS1_BITS_CONHECIDOS = 0x07

_STATUS1_HP_DETECT = 0x01
_STATUS1_MIC_DETECT = 0x02
_STATUS1_MIC_MUTE = 0x04
_CHARGING_SHIFT = 4
_BATTERY_MAX_NIBBLE = 0x0A

_DPAD_NEUTRAL = 0x08
_HAT_BY_VECTOR: dict[tuple[int, int], int] = {
    (0, -1): 0, (1, -1): 1, (1, 0): 2, (1, 1): 3,
    (0, 1): 4, (-1, 1): 5, (-1, 0): 6, (-1, -1): 7,
    (0, 0): _DPAD_NEUTRAL,
}

_BIND_POLL_INTERVAL_S = 0.01

_BIND_SETTLE_S = 0.05

VPAD_HID_PHYS = HID_PHYS_DO_PAD


VPAD_MAC_PREFIXO = PREFIXO_DO_MAC_DO_PAD

_VPAD_MAC_BIT_DERIVADO = 0x80


def player_mac(player: int) -> str:
    """MAC do vpad DERIVADO DO NÚMERO do jogador (1-based) — o **fallback**."""
    return f"{VPAD_MAC_PREFIXO}:00:00:00:{player:02x}"


def vpad_mac(identity: str | None, player: int) -> str:
    """MAC do vpad deste jogador, ancorado no APARELHO e não no número."""
    digitos = _somente_hex(identity)
    if len(digitos) != 12:
        return player_mac(player)
    import hashlib

    bruto = bytearray(hashlib.blake2b(digitos.encode("ascii"), digest_size=4).digest())
    bruto[0] |= _VPAD_MAC_BIT_DERIVADO
    return f"{VPAD_MAC_PREFIXO}:" + ":".join(f"{b:02x}" for b in bruto)


def _somente_hex(valor: str | None) -> str:
    """Os dígitos hexadecimais de `valor`, minúsculos. `None` → string vazia."""
    if not valor:
        return ""
    baixo = valor.lower()
    if any(ch not in "0123456789abcdef:" for ch in baixo):
        return ""
    return baixo.replace(":", "")


def _bitmask(pressed: frozenset[str], bits: dict[str, int]) -> int:
    """OR dos bits dos botões pressionados que existem no mapa dado."""
    mask = 0
    for name, bit in bits.items():
        if name in pressed:
            mask |= bit
    return mask


def _mac_to_report_bytes(mac: str) -> bytes:
    """MAC textual → os 6 bytes do report 0x09, em little-endian."""
    return bytes(reversed(bytes.fromhex(mac.replace(":", ""))))


def _percent_para_nibble(percent: int) -> int:
    """Bateria em % → o nibble do byte de status, no nível REPRESENTÁVEL mais perto.

    O kernel faz o caminho inverso: ``capacity = min(nibble * 10 + 5, 100)``. Só
    existem 11 níveis (5, 15, …, 95 e 100), então arredondar para o mais próximo
    erra no máximo 5% — truncar erraria 9% e "100%" nunca chegaria a aparecer
    (viraria 95%, com o controle na base carregado).
    """
    if percent >= 100:
        return _BATTERY_MAX_NIBBLE
    nibble = int((percent - 5 + 5) // 10)
    return min(max(nibble, 0), _BATTERY_MAX_NIBBLE - 1)


def _hidiocgfeature(fd: int, report_id: int, size: int) -> bytes:
    """HIDIOCGFEATURE(len) = _IOC(READ|WRITE, 'H', 0x07, len)."""
    buf = bytearray(size)
    buf[0] = report_id
    request = (3 << 30) | (size << 16) | (ord("H") << 8) | 0x07
    ret = fcntl.ioctl(fd, request, buf, True)
    return bytes(buf[:ret]) if ret > 0 else b""


RAIZ_DOS_HIDRAW = usb_pai.RAIZ_HIDRAW


def _is_dualsense(node: str) -> bool:
    """Confere VID/PID no sysfs, e a posse antes: nem todo hidraw é um DualSense físico.

    Sem isto, apontar para o hidraw errado (teclado, mouse, headset) produzia um
    "blueprint" que o hid_playstation ia recusar lá na frente, com um erro que
    não diz nada sobre a causa. O pad nosso vestido de DualSense comum tem o par
    do físico: quem o recusa é a posse (`pad_usb.e_hidraw_de_pad_nosso`).
    """
    if pad_usb.e_hidraw_de_pad_nosso(node, raiz_class_hidraw=RAIZ_DOS_HIDRAW):
        return False
    try:
        with open(f"{RAIZ_DOS_HIDRAW}/{node}/device/uevent") as handle:
            uevent = handle.read()
    except OSError:
        return False
    match = re.search(r"^HID_ID=[0-9A-Fa-f]+:0*([0-9A-Fa-f]+):0*([0-9A-Fa-f]+)",
                      uevent, re.MULTILINE)
    if match is None:
        return False
    vendor, product = int(match.group(1), 16), int(match.group(2), 16)
    return (vendor, product) == (DUALSENSE_VENDOR, DUALSENSE_PRODUCT)


def capture_dualsense_blueprint(hidraw_path: str) -> dict[str, Any] | None:
    """Lê do DualSense físico o mesmo shape do blueprint canônico (DIAGNÓSTICO).

    Fora do caminho de criação desde VPAD-03/BT-01: o vpad usa o blueprint
    canônico embutido (`uhid_blueprint.canonical_blueprint`) e nunca mais lê o
    físico — por BT, um controle ocioso não responde features e cada GET_REPORT
    estoura o timeout de 5 s do hidp com EIO (janelas de minutos), o que
    derrubava o vpad para uinput. A função fica para diagnóstico/recaptura
    (irmã de `scripts/capture_blueprint.py`).

    Devolve ``{"descriptor": bytes, "features": {id: bytes}}`` ou None quando o
    controle não está acessível ou não é um DualSense.
    """
    node = os.path.basename(hidraw_path.rstrip("/"))
    if not re.fullmatch(r"hidraw\d+", node):
        logger.warning("uhid_hidraw_path_invalido", path=hidraw_path)
        return None
    if not _is_dualsense(node):
        logger.warning("uhid_nao_e_dualsense", path=hidraw_path)
        return None

    descriptor_path = f"{RAIZ_DOS_HIDRAW}/{node}/device/report_descriptor"
    try:
        with open(descriptor_path, "rb") as handle:
            descriptor = handle.read()
    except OSError as exc:
        logger.warning("uhid_descriptor_read_failed", path=descriptor_path, err=str(exc))
        return None
    if not descriptor or len(descriptor) > HID_MAX_DESCRIPTOR_SIZE:
        logger.warning("uhid_descriptor_invalido", tamanho=len(descriptor))
        return None

    if b"\x85\x31" in descriptor:
        logger.info("uhid_descriptor_bt_diagnostico", path=hidraw_path,
                    tamanho=len(descriptor))

    features: dict[int, bytes] = {}
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
        PortaFechadaError,
        abrir_hidraw,
    )

    try:
        aberto = abrir_hidraw(hidraw_path, escrita=True)
    except PortaFechadaError as exc:
        logger.warning("uhid_hidraw_open_failed", path=hidraw_path, err=str(exc))
        return None
    logger.debug("uhid_blueprint_porta", path=hidraw_path, porta=aberto.porta,
                 motivo=aberto.motivo)
    try:
        for report_id, size in _FEATURE_SIZES:
            try:
                features[report_id] = _hidiocgfeature(aberto.fd, report_id, size)
            except OSError as exc:
                logger.warning("uhid_feature_read_failed", report=hex(report_id),
                               err=str(exc))
    finally:
        aberto.fechar()

    mac_report = features.get(MAC_FEATURE_ID, b"")
    if len(mac_report) < 7:
        logger.warning("uhid_blueprint_sem_mac", path=hidraw_path,
                       tamanho=len(mac_report))
        return None
    return {"descriptor": descriptor, "features": features}


def uhid_available() -> bool:
    """True quando dá para abrir /dev/uhid para escrita (udev aplicado)."""
    return os.access(UHID_NODE, os.R_OK | os.W_OK)

def _e_a_parada_do_sdl(body: bytes) -> bool:
    """True quando o report é a PARADA de vibração que o SDL emite."""
    if len(body) <= _RUMBLE_STRONG_OFFSET:
        return False
    if body[_VALID_FLAG0_OFFSET] or body[_VALID_FLAG1_OFFSET]:
        return False
    return not (body[_RUMBLE_WEAK_OFFSET] or body[_RUMBLE_STRONG_OFFSET])


def _fala_de_vibracao(body: bytes) -> bool:
    """True quando o report do jogo AUTORIZA os bytes 2-3 como vibração.

    RUMBLE-QUE-NAO-SE-SENTE-01. São DUAS codificações, e o gate histórico
    conhecia só uma.

    * **v1** — `valid_flag0` com `COMPATIBLE_VIBRATION` (0x01) e/ou
      `HAPTICS_SELECT` (0x02): é o :data:`_VIBRATION_FLAGS`;
    * **v2** — `valid_flag2` com `COMPATIBLE_VIBRATION2` (0x04). O firmware
      2.21+ trocou o método de vibração, e quem escreve pode mandar SÓ o bit
      v2. O nosso próprio `core/ds_output_report.py` já nomeia essa constante,
      e o `core/backend_pydualsense.py` já a manipula ao ESCREVER no controle
      físico — mas o caminho de LEITURA (o jogo → vpad) nunca a consultou.

    O flag2 é lido com guarda de tamanho: um report curto (jogo que manda só
    o cabeçalho de vibração) não pode levantar `IndexError` dentro do pump.

    Aceitar o bit v2 NÃO afrouxa o gate que o RUMBLE-PRESO-01 instalou: o
    report de gatilho liga `flag0 & 0x0C`, o de luz liga `flag1 & 0x14` e o de
    brilho/setup de lightbar liga `flag2 & 0x03` — nenhum deles encosta no
    0x04 do flag2. O que era descartado aqui era vibração de verdade.
    """
    if len(body) <= _RUMBLE_STRONG_OFFSET:
        return False
    if body[_VALID_FLAG0_OFFSET] & _VIBRATION_FLAGS:
        return True
    return (
        len(body) > rep.COMMON_VALID_FLAG2
        and bool(body[rep.COMMON_VALID_FLAG2] & rep.VALID_FLAG2_COMPATIBLE_VIBRATION2)
    )


@dataclass
class UhidDualSense:
    """DualSense virtual criado via /dev/uhid, com passthrough de rumble.

    A interface espelha a de `UinputGamepad` (`start`/`stop`/`is_active`/
    `pump_ff`) para o co-op e o gamepad primário trocarem de backend sem
    cirurgia. O que muda: aqui o input vai em **report HID** (INPUT2), não em
    eventos evdev — quem monta o report é `send_report()`.
    """

    player: int = 1
    identity: str | None = None
    product: int = VPAD_PRODUCT
    blueprint: dict[str, Any] | None = None
    calibration_0x05: bytes | None = None
    rumble_sink: Callable[[int, int], None] | None = None
    trigger_sink: Callable[[str, bytes], None] | None = None
    lightbar_sink: Callable[[int, int, int], None] | None = None
    player_led_sink: Callable[[tuple[bool, bool, bool, bool, bool]], None] | None = None
    session_end_sink: Callable[[], None] | None = None
    mic_led_sink: Callable[[int | None], bool | None] | None = None
    mic_mute_sink: Callable[[bool], bool | None] | None = None
    time_fn: Callable[[], float] = time.monotonic
    sleep_fn: Callable[[float], None] = time.sleep

    _fd: int | None = None
    _features: dict[int, bytes] = field(default_factory=dict)
    _last_sent: tuple[int, int] = (0, 0)
    _leitor_consulta: threading.Thread | None = None
    _leitor_conferido_em: float | None = None
    _leitor_mortos: int = 0
    _leitor_motivo: str = ""
    _jogo_no_motor: bool = False
    _output_count: int = 0
    _rumble_count: int = 0
    _rumble_nao_nulo_count: int = 0
    _rumble_maior_pedido: tuple[int, int] = (0, 0)
    _rumble_no_fisico: tuple[int, int] | None = None
    _rumble_no_fisico_em: float | None = None
    _rumble_descartado_count: int = 0
    _rumble_descartado_amostra: tuple[int, int, int, int, int] | None = None
    _rumble_v2_count: int = 0
    _rumble_parada_sdl_count: int = 0
    _output_id_estranho_count: int = 0
    _output_id_estranho_amostra: tuple[int, int] | None = None
    _rumble_anel: list[tuple[float, int, int, int, int, int, str]] = field(
        default_factory=list
    )
    _started: bool = False
    _game_open: bool = False
    _bound_at: float | None = None
    _game_dirty: bool = False
    _replica_last: dict[str, Any] = field(default_factory=dict)
    _replica_pending: dict[str, Any] = field(default_factory=dict)
    _replica_ts: dict[str, float] = field(default_factory=dict)
    _replica_fila: dict[str, collections.deque[Any]] = field(default_factory=dict)
    _trigger_replicas: int = 0
    _lightbar_replicas: int = 0
    _player_led_replicas: int = 0
    _mic_led_do_jogo: int = 0
    _mic_mudo_do_jogo: int = 0
    _mic_do_jogo_retido: int = 0
    _mic_eco_do_driver: int = 0
    _mic_led_do_jogo_amostra: int | None = None
    _mic_mudo_do_jogo_amostra: bool | None = None
    _mic_luz_entregue: bool = False
    _mic_solta_a_entregar: bool = False
    _janelas_do_eco: collections.deque[float] = field(
        default_factory=lambda: collections.deque(maxlen=_JANELAS_DO_ECO_MAX)
    )
    _mic_bit_que_saiu: bool = False
    _visto_em: dict[str, float] = field(default_factory=dict)
    _audio_do_jogo_amostra: tuple[int, int, int, int, int] | None = None
    _lock: threading.RLock = field(default_factory=threading.RLock)
    _axes: tuple[int, int, int, int, int, int] = _AXES_NEUTRAL
    _buttons: frozenset[str] = field(default_factory=frozenset)
    _status_byte: int = _STATUS_DESCONHECIDO
    _status1_byte: int = _STATUS1_NEUTRO
    _jack_forward_count: int = 0
    _battery_forward_count: int = 0
    _motion_window: bytes = _MOTION_NEUTRAL
    _motion_streaming: bool = False
    _mudo: bool = False
    _causas_do_repouso: frozenset[str] = frozenset()
    _repousos_pelo_mudo: int = 0
    _motion_count: int = 0
    _touchpad_click: bool = False
    _touchpad_click_count: int = 0
    _mic_button: bool = False
    _mic_button_count: int = 0
    _motion_invalid_logged: bool = False
    _last_body: bytes | None = None
    _seq: int = 0
    _fio_do_uhid: threading.Thread | None = None
    _pare_o_fio: threading.Event | None = None
    _despertador: tuple[int, int] | None = None
    _trava_da_saida: threading.RLock = field(default_factory=threading.RLock)
    _rumble_a_entregar: tuple[int, int] | None = None
    _rumble_pico_a_entregar: tuple[int, int] | None = None
    _rumble_toque_restante: int = 0
    _fim_de_sessao_a_entregar: bool = False
    _gadget: _GadgetDoPad | None = None
    _gadget_prazo: float | None = None
    _gadget_falhou: bool = False
    _gadget_caiu: bool = False
    _sem_gadget: bool = False
    _gadget_outra_vez: bool = False
    _gadget_outra_vez_em: float = 0.0

    @classmethod
    def for_flavor(
        cls,
        flavor: str | None = None,
        *,
        rumble_sink: Callable[[int, int], None] | None = None,
        trigger_sink: Callable[[str, bytes], None] | None = None,
        lightbar_sink: Callable[[int, int, int], None] | None = None,
        player_led_sink: Callable[[tuple[bool, bool, bool, bool, bool]], None]
        | None = None,
        session_end_sink: Callable[[], None] | None = None,
        player: int = 1,
        blueprint: dict[str, Any] | None = None,
        calibration_0x05: bytes | None = None,
        identity: str | None = None,
        mic_led_sink: Callable[[int | None], bool | None] | None = None,
        mic_mute_sink: Callable[[bool], bool | None] | None = None,
        roupa: int | None = None,
    ) -> UhidDualSense | None:
        """Vpad uhid para o flavor pedido, ou **None** = "use o UinputGamepad".

        No uhid a máscara é sempre DualSense — é a graça do backend: o device tem
        hidraw de verdade, então o SDL usa o driver PS5 e a vibração funciona
        (com uinput+máscara DualSense a vibração é impossível). Forjar um Xbox 360 aqui
        seria pior que o uinput: o `hid_playstation` só faz bind em VID/PID da
        Sony (0ce6, 0df2...), e sem driver o device HID não vira gamepad nenhum.
        Por isso `xbox` devolve None e o chamador segue no `UinputGamepad`, que
        faz Xbox muito bem.

        `flavor=None` significa "sem preferência" e resolve para dualsense — de
        propósito NÃO passa pelo `normalize_flavor`, cujo default é xbox: quem
        chega aqui já escolheu o backend uhid, e herdar aquele default desligaria
        o uhid em silêncio justo no caso comum.

        `identity` é o MAC canônico do controle FÍSICO deste jogador, e serve só
        para ancorar o MAC do pad (`vpad_mac`). A máscara do jogador já chega
        resolvida em `flavor`: quem a decide é a fábrica
        (`virtual_pad.make_virtual_pad`), e este construtor não relê o registro.
        """
        from hefesto_dualsense4unix.integrations.uinput_gamepad import normalize_flavor

        if flavor is not None and normalize_flavor(flavor) != "dualsense":
            return None
        return cls(
            player=player,
            identity=identity,
            blueprint=blueprint,
            calibration_0x05=calibration_0x05,
            rumble_sink=rumble_sink,
            trigger_sink=trigger_sink,
            lightbar_sink=lightbar_sink,
            player_led_sink=player_led_sink,
            session_end_sink=session_end_sink,
            mic_led_sink=mic_led_sink,
            mic_mute_sink=mic_mute_sink,
            product=roupa_normalizada(roupa),
        )

    @property
    def name(self) -> str:
        """O nome HID do vpad, com a substring que os jogos procuram.

        BT-E-VPAD-01, furo 1. Ele era `Hefesto Virtual DualSense P1`, e sob
        Proton esse nome vira o `FriendlyName` do lado Windows — **jogos casam
        pela substring "Wireless Controller"** para achar o controle e o
        device de áudio associado a ele.

        Havia incoerência interna que denunciava o furo: o fallback uinput
        acerta (`Sony Interactive Entertainment DualSense Edge Wireless
        Controller`) e o uhid, que é o caminho bom, não.

        A distinção humana fica — é o que separa este device do físico na
        lista do sistema, e é o que o usuário vê. E nada quebra: o discriminador
        real do daemon nunca foi o nome, é o `phys` (`hefesto-vpad`) e o
        `uniq` (o MAC forjado por jogador).
        """
        return f"DualSense Wireless Controller (Hefesto P{self.player})"

    @property
    def flavor(self) -> str:
        """Sempre "dualsense" — o único flavor que este backend faz (`for_flavor`)."""
        return "dualsense"

    @property
    def backend(self) -> str:
        """Sempre "uhid": o daemon/GUI usa isto para saber que o vpad é o DualSense
        HID real (na roupa de `product`), e não o uinput. O botão de Launch Options
        decide a variante por aqui: "uhid" ⇒ esconder o físico é seguro (a env não
        nomeia a roupa); "uinput" no flavor dualsense = fallback degradado."""
        return "uhid"

    @property
    def mac(self) -> str:
        """O `uniq` que o vpad carimba no feature 0x09 e o kernel republica."""
        return _MACS_DOS_VPADS_VIVOS.vestido_por(self) or vpad_mac(self.identity, self.player)

    @property
    def ff_last_sent(self) -> tuple[int, int]:
        """Último par (weak, strong) entregue ao sink (rumble do jogo)."""
        return self._last_sent

    @property
    def ff_play_count(self) -> int:
        """Nº de pedidos de RUMBLE do jogo (diagnóstico: "o jogo está vibrando?")."""
        return self._rumble_count

    @property
    def ff_nao_nulo_count(self) -> int:
        """Nº de pedidos do jogo com motor NÃO-NULO (`weak` ou `strong` > 0)."""
        return self._rumble_nao_nulo_count

    @property
    def ff_maior_pedido(self) -> tuple[int, int]:
        """Maior par (weak, strong) que o jogo pediu na sessão."""
        return self._rumble_maior_pedido

    def registrar_rumble_no_fisico(self, weak: int, strong: int) -> None:
        """Anota o par que FOI ESCRITO no controle físico (MOTOR-QUE-NAO-SE-VE-01)."""
        self._rumble_no_fisico = (int(weak), int(strong))
        self._rumble_no_fisico_em = self.time_fn()

    @property
    def rumble_no_fisico(self) -> tuple[int, int] | None:
        """Último par (weak, strong) escrito no controle FÍSICO; None = nenhum."""
        return self._rumble_no_fisico

    @property
    def rumble_no_fisico_ha_s(self) -> float | None:
        """Há quantos segundos o último par foi escrito no físico; None = nunca."""
        quando = self._rumble_no_fisico_em
        if quando is None:
            return None
        return round(max(0.0, self.time_fn() - quando), 1)

    @property
    def ff_descartado_count(self) -> int:
        """Nº de reports com motor não-nulo que o gate de vibração DESCARTOU."""
        return self._rumble_descartado_count

    @property
    def ff_descartado_amostra(self) -> tuple[int, int, int, int, int] | None:
        """(flag0, flag1, flag2, weak, strong) do último descarte, ou None."""
        return self._rumble_descartado_amostra

    @property
    def ff_v2_count(self) -> int:
        """Nº de pedidos aceitos SÓ pelo bit v2 (`COMPATIBLE_VIBRATION2`)."""
        return self._rumble_v2_count

    @property
    def ff_parada_sdl_count(self) -> int:
        """Nº de paradas de vibração do SDL honradas (QUEM ESCREVEU-01)."""
        return self._rumble_parada_sdl_count

    @property
    def ff_report_estranho_count(self) -> int:
        """Nº de reports de output com report id diferente de 0x02."""
        return self._output_id_estranho_count

    @property
    def ff_report_estranho_amostra(self) -> tuple[int, int] | None:
        """(report_id, tamanho) do último report de id estranho, ou None."""
        return self._output_id_estranho_amostra

    @property
    def ff_ultimos_reports(self) -> list[tuple[float, int, int, int, int, int, str]]:
        """Os últimos reports de vibração, com a IDADE já resolvida em segundos.

        QUEM ESCREVEU-01. Cada item é
        ``(ha_s, flag0, flag1, flag2, weak, strong, ramo)``. A idade vem
        resolvida (e não o instante cru) pela mesma razão do `visto_ha_s`:
        quem lê é a janela, noutro processo, e a janela não tem este relógio.

        Cópia a cada leitura, e não a lista viva: o anel é escrito na thread do
        poll loop e lido pelo `state_full`.
        """
        agora = self.time_fn()
        return [
            (round(max(0.0, agora - quando), 1), f0, f1, f2, w, s, ramo)
            for quando, f0, f1, f2, w, s, ramo in self._rumble_anel
        ]

    @property
    def output_count(self) -> int:
        """Nº total de reports de output do jogo (rumble + LED + gatilhos + mic)."""
        return self._output_count

    @property
    def trigger_replicas(self) -> int:
        """Nº de efeitos de gatilho do jogo REPLICADOS ao físico (REPLICA-03)."""
        return self._trigger_replicas

    @property
    def lightbar_replicas(self) -> int:
        """Nº de cores de lightbar do jogo REPLICADAS ao físico (REPLICA-03)."""
        return self._lightbar_replicas

    @property
    def player_led_replicas(self) -> int:
        """Nº de padrões de player-LED do jogo REPLICADOS ao físico (REPLICA-03)."""
        return self._player_led_replicas

    def _carimbar(self, categoria: str) -> None:
        """Marca AGORA como o último instante em que ``categoria`` aconteceu.

        PAINEL-DA-VERDADE-01. Reatribui o dicionário em vez de mutá-lo: as
        leituras vêm da thread do IPC e as escritas do pump, e uma
        reatribuição de nome é atômica sob o GIL — um `dict` mutado durante um
        `items()` levanta `RuntimeError` no meio do `state_full`. É barato:
        são seis chaves.
        """
        self._visto_em = {**self._visto_em, categoria: self.time_fn()}

    @property
    def visto_ha_s(self) -> dict[str, float]:
        """Há quantos segundos cada categoria aconteceu pela última vez."""
        agora = self.time_fn()
        return {
            categoria: round(max(0.0, agora - quando), 1)
            for categoria, quando in self._visto_em.items()
        }

    @property
    def audio_do_jogo_amostra(self) -> dict[str, int] | None:
        """Os VALORES da última escrita de áudio do jogo, ou ``None``."""
        amostra = self._audio_do_jogo_amostra
        if amostra is None:
            return None
        flag0, fone, alto_falante, microfone, rota = amostra
        return {
            "flag0": flag0,
            "fone": fone,
            "alto_falante": alto_falante,
            "microfone": microfone,
            "rota": rota,
        }

    @property
    def ff_supported(self) -> bool:
        """No caminho uhid o rumble sempre existe — é hidraw de verdade."""
        return True

    @property
    def game_open(self) -> bool:
        """True enquanto há sessão uhid ABERTA neste vpad (UHID_OPEN..CLOSE)."""
        return self._game_open

    def is_active(self) -> bool:
        return self._fd is not None

    @property
    def gadget_enumerando(self) -> bool:
        """O pad em USB de pé, à espera do `hidraw` do gadget (até `_GADGET_ENUMERA_S`).

        Nesse intervalo o `_started` ainda é False, e quem pergunta pela VIDA
        do pad (`gamepad.vpad_vivo`) tem de ouvir «vivo»: senão o co-op desmonta
        e renasce o jogador a cada tique, e o gadget nunca chega a enumerar.
        """
        gadget = self._gadget
        return bool(
            gadget is not None
            and not self._gadget_falhou
            and not self._gadget_caiu
            and gadget.hidraw is None
        )


    def _criar_o_device(self, esperar_o_kernel_s: float = 0.0) -> bool:
        """O corpo do `start` (que mora no fim da classe): False = indisponível.

        O endereço do pad só vale se o kernel já soltou o gêmeo: o estacionado de outra
        roupa desce primeiro, e o `hid_playstation` que ainda tem o endereço na lista
        se espera até ``esperar_o_kernel_s`` (o `start`; o tique não espera) antes de o
        pad vestir o próximo endereço do aparelho. Só depois saem as features e o
        `UHID_CREATE2`, que carregam o endereço.
        """
        if self._fd is not None:
            return True
        if self.blueprint is None:
            logger.warning("uhid_sem_blueprint", player=self.player)
            return False
        try:
            features = self._features_com_mac_proprio()
            create_event = self._create2_event(self.blueprint["descriptor"])
        except (KeyError, TypeError, ValueError) as exc:
            logger.warning("uhid_blueprint_invalido", err=str(exc), player=self.player)
            return False
        if self._adotar_o_herdado(features):
            return True
        mac = self.mac
        retomado = _retomar_o_estacionado(self) or _o_gadget_da_graca(self)
        if (_esperar_o_kernel_soltar_o_endereco(self, esperar_o_kernel_s, retomado)
                or self.mac != mac):
            features = self._features_com_mac_proprio()
            create_event = self._create2_event(self.blueprint["descriptor"])
        if _o_pad_em_usb(self, features, retomado):
            return True

        try:
            fd = os.open(UHID_NODE, os.O_RDWR)
        except OSError as exc:
            level = "uhid_sem_permissao" if exc.errno == errno.EACCES else "uhid_indisponivel"
            logger.warning(level, err=str(exc), node=UHID_NODE)
            return False

        try:
            os.write(fd, create_event)
        except OSError as exc:
            logger.warning("uhid_create_failed", err=str(exc), player=self.player)
            os.close(fd)
            return False
        os.set_blocking(fd, False)
        nome = _nome_do_uhid_no_deposito(self)
        with self._lock:
            self._features = features
            self._fd = fd
            if sd_notify.guardar_descritor(fd, nome):
                self.__dict__["_no_deposito"] = nome
        self._iniciar_o_fio_do_uhid(fd)
        logger.info("uhid_device_created", name=self.name, mac=self.mac,
                    player=self.player)
        return True

    def _adotar_o_herdado(self, features: dict[int, bytes]) -> bool:
        """O nó que o serviço anterior guardou no depósito do systemd vira o deste pad.

        Sem `UHID_CREATE2`: o kernel segue com o mesmo device, o mesmo `hidraw` e o mesmo
        `event`, e o jogo não vê o controle sair. O `UHID_START` e o `UHID_OPEN` já saíram para
        o serviço anterior (o `hid_playstation` abre o aparelho na probe), e não voltam.
        OS-PADS-VIRTUAIS-SOBREVIVEM-A-QUEDA-DO-SERVICO-01.
        """
        nome = _nome_do_uhid_no_deposito(self)
        if nome not in sd_notify.herdados_com_prefixo(nome):
            antigos = sd_notify.herdados_com_prefixo(_nome_do_uhid_no_deposito(self, ""))
            mac = _o_mac_do_nome(antigos[0]) if antigos else ""
            if mac and _MACS_DOS_VPADS_VIVOS.vestir_este(self, mac):
                nome, features = antigos[0], self._features_com_mac_proprio()
        fd = sd_notify.tomar_herdado(nome)
        if fd is None:
            return False
        try:
            os.set_blocking(fd, False)
        except OSError as exc:
            logger.warning("uhid_herdado_ilegivel", err=str(exc), player=self.player)
            sd_notify.soltar_descritor(nome)
            with contextlib.suppress(OSError):
                os.close(fd)
            return False
        with self._lock:
            self._features = features
            self._fd = fd
            self.__dict__["_no_deposito"] = nome
        self._started = True
        self._bound_at = self.time_fn()
        self._game_open = True
        self._iniciar_o_fio_do_uhid(fd)
        logger.info("uhid_device_herdado", name=self.name, mac=self.mac, player=self.player)
        return True

    def _features_com_mac_proprio(self) -> dict[int, bytes]:
        """Copia os features do blueprint carimbando o MAC do jogador no 0x09."""
        assert self.blueprint is not None
        features = dict(self.blueprint["features"])
        report09 = bytearray(features[MAC_FEATURE_ID])
        if len(report09) < 7:
            raise ValueError(f"feature 0x09 curto demais: {len(report09)} bytes")
        report09[1:7] = _mac_to_report_bytes(self.mac)
        assert len(report09) == len(features[MAC_FEATURE_ID])
        features[MAC_FEATURE_ID] = bytes(report09)
        calib = self.calibration_0x05
        if calib is not None:
            if (
                len(calib) == _CALIBRATION_FEATURE_SIZE
                and calib[0] == _CALIBRATION_FEATURE_ID
            ):
                features[_CALIBRATION_FEATURE_ID] = bytes(calib)
                logger.info("uhid_calibration_por_unidade", player=self.player)
            else:
                logger.warning(
                    "uhid_calibration_invalida_usando_canonica",
                    tamanho=len(calib),
                    player=self.player,
                )
        return features

    def _destruir_o_device(
        self, adiar: Callable[[Callable[[], None]], None] | None = None
    ) -> None:
        """Desfaz o device; com ``adiar``, o `UHID_DESTROY` e o `close` vão a quem a recebe.

        O resto é memória do pad e roda aqui. ``adiar`` recebe o que fala com o kernel, para
        correr fora de quem chamou (:func:`parar_fora_do_tique`).
        """
        self._parar_o_fio_do_uhid()
        with self._a_trava_da_saida(), self._lock:
            fd = self._fd
            if fd is None:
                return
            self._fd = None
            no_deposito: str | None = self.__dict__.pop("_no_deposito", None)
            neutro = _report_neutro(self) if no_deposito else None
            self._rumble_pico_a_entregar = None
            self._rumble_toque_restante = 0
            self._entregar_o_pendente()
            self._silence_rumble()
            self._end_game_session()
            if not _soltar_o_gadget(self):
                if adiar is None:
                    _desfazer_o_fd(fd, no_deposito, neutro)
                else:
                    adiar(lambda: _desfazer_o_fd(fd, no_deposito, neutro))
            self._features = {}
            self._last_sent = (0, 0)
            self._output_count = 0
            self._rumble_count = 0
            self._rumble_nao_nulo_count = 0
            self._rumble_maior_pedido = (0, 0)
            self._rumble_no_fisico = None
            self._rumble_no_fisico_em = None
            self._rumble_descartado_count = 0
            self._rumble_descartado_amostra = None
            self._rumble_v2_count = 0
            self._rumble_parada_sdl_count = 0
            self._output_id_estranho_count = 0
            self._output_id_estranho_amostra = None
            self._rumble_anel = []
            self._started = False
            self._game_open = False
            self._bound_at = None
            self._trigger_replicas = 0
            self._lightbar_replicas = 0
            self._player_led_replicas = 0
            self._visto_em = {}
            self._audio_do_jogo_amostra = None
            self._axes = _AXES_NEUTRAL
            self._buttons = frozenset()
            self._pendentes = frozenset()
            self._last_body = None
            self._seq = 0
            self._motion_window = _MOTION_NEUTRAL
            self._motion_streaming = False
            self._motion_count = 0
            self._status_byte = _STATUS_DESCONHECIDO
            self._battery_forward_count = 0
            self._mic_button = False
            self._mic_button_count = 0
            self._esquecer_o_microfone_do_jogo()

    def _silence_rumble(self) -> None:
        """Zera os motores do controle físico se o jogo os deixou ligados.

        O vpad some e ninguém mais mandaria o stop — sem isto o DualSense fica
        vibrando para sempre (mesma proteção do UinputGamepad.stop).
        """
        self._leitor_mortos = 0
        self._leitor_conferido_em = None
        self._jogo_no_motor = False
        if self._last_sent == (0, 0) or self.rumble_sink is None:
            return
        if self._no_fio_do_uhid():
            self._rumble_a_entregar = (0, 0)
            self._rumble_pico_a_entregar = None
        else:
            with contextlib.suppress(Exception):
                self.rumble_sink(0, 0)
        self._last_sent = (0, 0)

    def _create2_event(self, descriptor: bytes) -> bytes:
        event = struct.pack("<I", UHID_CREATE2)
        event += self.name.encode("utf-8").ljust(128, b"\0")[:128]
        event += VPAD_HID_PHYS.encode("ascii").ljust(64, b"\0")[:64]
        event += self.mac.encode("ascii").ljust(64, b"\0")[:64]
        event += struct.pack("<HH", len(descriptor), BUS_USB)
        event += struct.pack("<IIII", DUALSENSE_VENDOR, self.product, 0x0100, 0)
        event += descriptor.ljust(HID_MAX_DESCRIPTOR_SIZE, b"\0")[:HID_MAX_DESCRIPTOR_SIZE]
        return event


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
        """Guarda os analógicos do controle físico e emite o report (se mudou)."""
        if self._fd is None:
            return
        with self._lock:
            if self._mudo:
                return
            self._axes = (lx & 0xFF, ly & 0xFF, rx & 0xFF, ry & 0xFF, l2 & 0xFF, r2 & 0xFF)
            self._emit_if_changed()

    def forward_buttons(self, pressed: frozenset[str]) -> None:
        """Idem para os botões (vocabulário do `EvdevReader.BUTTON_MAP` + d-pad).

        Nomes desconhecidos são ignorados: o report do DualSense não tem onde
        pôr o que não existe no controle real.
        """
        if self._fd is None:
            return
        with self._lock:
            if self._mudo:
                return
            novos = frozenset(pressed) - self._buttons
            self._pendentes = self._pendentes | novos
            self._buttons = frozenset(pressed)
            self._emit_if_changed()

    def forward_motion(self, window: bytes) -> None:
        """Espelha a janela de MOTION do físico (25 B = payload[15:40]) e emite."""
        if len(window) != _MOTION_WINDOW_LEN:
            if not self._motion_invalid_logged:
                self._motion_invalid_logged = True
                logger.warning(
                    "uhid_motion_window_invalida",
                    tamanho=len(window),
                    player=self.player,
                )
            return
        if self._fd is None:
            return
        with self._lock:
            self._motion_window = janela_em_repouso(window) if self._mudo else bytes(window)
            if self._emit_if_changed(from_reader=True):
                self._motion_count += 1

    def forward_touchpad_click(self, pressed: bool) -> None:
        """Espelha o CLIQUE do touchpad do físico no report do vpad."""
        if self._fd is None:
            return
        with self._lock:
            alvo = bool(pressed) and not self._mudo
            if alvo == self._touchpad_click:
                return
            self._touchpad_click = alvo
            if self._emit_if_changed(from_reader=True) and alvo:
                self._touchpad_click_count += 1
                self._carimbar(ATIVIDADE_TOUCHPAD_CLICK)

    def forward_mic_button(self, pressed: bool) -> None:
        """Espelha o BOTÃO do microfone do físico no report do vpad.

        O-BOTAO-E-A-LUZ-DO-MICROFONE-NO-JOGO-01 — irmão exato do
        `forward_touchpad_click`: mesmo chamador (o `PhysicalReportReader`),
        mesmo byte (`buttons[2]`, bit 0x04 = `DS_BUTTONS2_MIC_MUTE`), por
        BORDA e na hora. O ato do mudo continua do Hefesto; isto só deixa o
        jogo ver o aperto, como vê qualquer DualSense no PC.
        """
        if self._fd is None:
            return
        with self._lock:
            alvo = bool(pressed) and not self._mudo
            if alvo == self._mic_button:
                return
            self._mic_button = alvo
            if self._emit_if_changed(from_reader=True) and alvo:
                self._mic_button_count += 1

    @property
    def mic_led_do_jogo(self) -> int:
        """Nº de pedidos de luz do microfone que o jogo fez e chegaram ao controle."""
        return self._mic_led_do_jogo

    @property
    def mic_led_do_jogo_amostra(self) -> int | None:
        """O `common[8]` do último pedido de luz do jogo; None = nenhum nesta sessão."""
        return self._mic_led_do_jogo_amostra

    @property
    def mic_button(self) -> bool:
        """True enquanto o botão do microfone espelhado do físico está apertado."""
        return self._mic_button

    @property
    def mic_button_count(self) -> int:
        """Nº de APERTOS do botão do microfone que chegaram ao jogo."""
        return self._mic_button_count

    @property
    def touchpad_click(self) -> bool:
        """True enquanto o clique espelhado do físico está pressionado."""
        return self._touchpad_click

    @property
    def touchpad_click_count(self) -> int:
        """Nº de PRESSIONADAS do touchpad entregues ao jogo (TOUCH-CLICK-01)."""
        return self._touchpad_click_count

    def set_motion_streaming(self, on: bool) -> None:
        """Liga/desliga o modo "o reader é o relógio" (GYRO-01)."""
        with self._lock:
            alvo = bool(on)
            if alvo == self._motion_streaming:
                return
            self._motion_streaming = alvo
            logger.info("uhid_motion_streaming", on=alvo, player=self.player)
            if not alvo:
                self._motion_window = _MOTION_NEUTRAL
                self._touchpad_click = False
                self._mic_button = False
                self._status1_byte = _STATUS1_NEUTRO
                self._status_byte = _STATUS_DESCONHECIDO
                self._emit_if_changed()

    @property
    def motion_streaming(self) -> bool:
        """True enquanto um `PhysicalReportReader` dita o ritmo da emissão."""
        return self._motion_streaming

    def soltar_por_mudo(self, causa: str = CAUSA_DA_PECA_MUDA) -> None:
        """A peça calou ou o modo acessível vale: o jogo recebe o repouso até a última
        causa acabar. Analógicos no centro; botões, gatilhos, clique do touchpad e microfone soltos;
        o giro em zero com a última aceleração. Em repouso nada disso se reescreve, e o que sair (a
        reentrega do gadget, a bateria) sai em repouso. Idempotente por causa: a da peça vem do
        `PhysicalReportReader`, a de uma mão do laço.
        """
        with self._lock:
            if causa in self._causas_do_repouso:
                return
            self._causas_do_repouso = self._causas_do_repouso | {causa}
            if causa == CAUSA_DA_PECA_MUDA:
                self._repousos_pelo_mudo += 1
            if self._mudo:
                return
            self._axes = _AXES_NEUTRAL
            self._buttons = frozenset()
            self._pendentes = frozenset()
            self._touchpad_click = False
            self._mic_button = False
            self._motion_window = janela_em_repouso(self._motion_window)
            self._mudo = True
            self._emit_if_changed(from_reader=True)
            logger.info("uhid_repouso_pelo_mudo", player=self.player, causa=causa)

    def voltar_do_mudo(self, causa: str = CAUSA_DA_PECA_MUDA) -> None:
        """A causa acabou: sem outra, o laço volta a escrever e o próximo report leva o real."""
        with self._lock:
            if causa not in self._causas_do_repouso:
                return
            self._causas_do_repouso = self._causas_do_repouso - {causa}
            if self._causas_do_repouso:
                return
            self._mudo = False
            logger.info("uhid_volta_do_mudo", player=self.player, causa=causa)

    @property
    def peca_muda(self) -> bool:
        """True entre o `soltar_por_mudo` e o `voltar_do_mudo` da peça."""
        return CAUSA_DA_PECA_MUDA in self._causas_do_repouso

    @property
    def causas_do_repouso(self) -> frozenset[str]:
        """Por que o pad está em repouso agora; vazio fora dele."""
        return self._causas_do_repouso

    @property
    def repousos_pelo_mudo(self) -> int:
        """Quantos repousos a peça muda já levou ao jogo."""
        return self._repousos_pelo_mudo

    @property
    def motion_forward_count(self) -> int:
        """Nº de janelas de motion emitidas (telemetria GYRO-03)."""
        return self._motion_count

    @property
    def jack_forward_count(self) -> int:
        """Nº de mudanças do byte 53 que SAÍRAM no report (JACK-QUE-NAO-LIGOU-01)."""
        return self._jack_forward_count

    @property
    def battery_forward_count(self) -> int:
        """Nº de mudanças do byte 52 que SAÍRAM no report (BATERIA-QUE-NAO-CHEGOU-01)."""
        return self._battery_forward_count

    @property
    def bateria_anunciada(self) -> tuple[int | None, bool]:
        """``(percentual, carregando)`` que o vpad DIZ AO JOGO; None = não sei.

        BATERIA-QUE-NAO-CHEGOU-01. Não é leitura do controle físico (essa é o
        `battery_pct` da aba Status): é o que o gamepad VIRTUAL declara no byte
        52, decodificado pela conta do kernel — a mesma que o `hid-playstation`
        vai aplicar do outro lado. A diferença é a pergunta inteira: com o
        `forward_battery` órfão, o físico podia estar em 95% e o vpad seguia
        anunciando `_STATUS_DESCONHECIDO` para sempre.
        """
        byte = self._status_byte
        if byte == _STATUS_DESCONHECIDO:
            return (None, False)
        estado = (byte & 0xF0) >> _CHARGING_SHIFT
        return (min((byte & 0x0F) * 10 + 5, 100), estado == 0x1)

    @property
    def jack(self) -> dict[str, bool]:
        """O que o vpad DIZ AO JOGO sobre fone/microfone do controle."""
        byte = self._status1_byte
        return {
            "fone": bool(byte & _STATUS1_HP_DETECT),
            "microfone": bool(byte & _STATUS1_MIC_DETECT),
            "mudo": bool(byte & _STATUS1_MIC_MUTE),
        }

    def _emit_if_changed(self, *, from_reader: bool = False) -> bool:
        """Emite o report 0x01 só quando o payload mudou."""
        with self._lock:
            if self._motion_streaming and not from_reader:
                return False
            body = self._encode_body()
            chave = bytes(body)
            if chave == self._last_body:
                return False
            self._last_body = chave
            self._seq = (self._seq + 1) & 0xFF
            body[_SEQ_OFFSET] = self._seq
            if not self.send_report(bytes([_INPUT_REPORT_USB]) + bytes(body)):
                return False
            self._pendentes = frozenset()
            self._abrir_a_janela_do_eco(body)
            return True

    def _encode_body(self) -> bytearray:
        """Payload do report 0x01 a partir do estado, com o seq ZERADO."""
        body = bytearray(_INPUT_PAYLOAD_SIZE)
        body[_MOTION_WINDOW] = self._motion_window
        body[_STATUS_OFFSET] = self._status_byte
        body[_STATUS1_OFFSET] = self._status1_byte
        body[0:6] = bytes(self._axes)
        pressed = self._buttons | self._pendentes
        body[_BUTTONS0_OFFSET] = self._dpad_hat(pressed) | _bitmask(pressed, _BUTTONS0_BITS)
        body[_BUTTONS1_OFFSET] = _bitmask(pressed, _BUTTONS1_BITS)
        buttons2 = _bitmask(pressed, _BUTTONS2_BITS)
        if self._touchpad_click or (pressed & _TOUCHPAD_BUTTONS):
            buttons2 |= _TOUCHPAD_BIT
        if self._mic_button:
            buttons2 |= _BUTTONS2_BITS["mic_btn"]
        buttons2 &= BOTOES2_DA_ROUPA[self.product]
        body[_BUTTONS2_OFFSET] = buttons2
        return body

    def forward_jack(self, status1: int) -> None:
        """Espelha o byte 53 do físico (fone / microfone / mudo) no vpad."""
        with self._lock:
            novo = int(status1) & _STATUS1_BITS_CONHECIDOS
            if novo == self._status1_byte:
                return
            self._status1_byte = novo
            if self._emit_if_changed(from_reader=True):
                self._jack_forward_count += 1
                self._carimbar(ATIVIDADE_JACK)

    def forward_battery(
        self,
        percent: int | None,
        *,
        charging: bool = False,
        from_reader: bool = False,
    ) -> None:
        """Espelha a bateria do controle físico no vpad (opcional)."""
        if percent is None:
            novo = _STATUS_DESCONHECIDO
        else:
            estado = 0x1 if charging else 0x0
            novo = (estado << _CHARGING_SHIFT) | _percent_para_nibble(percent)
        with self._lock:
            if novo == self._status_byte:
                return
            self._status_byte = novo
            if self._emit_if_changed(from_reader=from_reader):
                self._battery_forward_count += 1

    @staticmethod
    def _dpad_hat(pressed: frozenset[str]) -> int:
        """D-pad → HAT (0-7, 8=neutro)."""
        x = -1 if "dpad_left" in pressed else (1 if "dpad_right" in pressed else 0)
        y = -1 if "dpad_up" in pressed else (1 if "dpad_down" in pressed else 0)
        return _HAT_BY_VECTOR[(x, y)]

    def wait_for_bind(self, timeout_s: float = 2.0) -> bool:
        """Bloqueia até o `hid_playstation` REGISTRAR o controle, ou estourar."""
        if self._fd is None:
            return False
        if self._gadget is not None:
            return True
        deadline = self.time_fn() + timeout_s
        while not self._started:
            self.pump_ff()
            if self._started:
                break
            if self.time_fn() >= deadline:
                logger.warning("uhid_bind_timeout", player=self.player,
                               timeout_s=timeout_s)
                return False
            self.sleep_fn(_BIND_POLL_INTERVAL_S)

        settle_deadline = self.time_fn() + _BIND_SETTLE_S
        while self.time_fn() < settle_deadline:
            self.pump_ff()
            if not self._started:
                logger.warning("uhid_probe_recusou", player=self.player, mac=self.mac)
                return False
            self.sleep_fn(_BIND_POLL_INTERVAL_S)
        return True

    @property
    def is_bound(self) -> bool:
        """True quando o driver fez bind no device (UHID_START recebido)."""
        return self._started

    def send_report(self, report: bytes) -> bool:
        """Entrega um input report HID ao kernel (UHID_INPUT2)."""
        if self._gadget is not None:
            return _enviar_pelo_gadget(self, report)
        if len(report) > HID_MAX_DESCRIPTOR_SIZE:
            logger.warning("uhid_input_grande_demais", tamanho=len(report))
            return False
        event = struct.pack("<IH", UHID_INPUT2, len(report)) + report
        with self._lock:
            fd = self._fd
            if fd is None:
                return False
            try:
                os.write(fd, event)
                return True
            except OSError as exc:
                logger.warning("uhid_input_failed", err=str(exc), player=self.player)
                return False


    def pump_ff(self) -> None:
        """Drena os eventos do uhid; entrega o rumble do jogo ao `rumble_sink`."""
        if self._gadget is not None:
            return _bombear_o_gadget(self)
        if self._gadget_outra_vez and self._fd is not None and _tentar_o_gadget_outra_vez(self):
            return
        fd = self._fd
        if fd is None:
            return
        with self._a_trava_da_saida():
            self._entregar_o_pendente()
            self._flush_replicas()
            self._soltar_o_rumble_do_jogo_morto()
            fio = self._fio_do_uhid
            if fio is not None and fio.is_alive():
                return
            for _ in range(_MAX_EVENTS_PER_PUMP):
                try:
                    data = os.read(fd, UHID_EVENT_SIZE)
                except BlockingIOError:
                    return
                except OSError as exc:
                    if exc.errno != errno.EBADF:
                        logger.warning("uhid_read_failed", err=str(exc), player=self.player)
                    return
                if len(data) < 4:
                    return
                self._handle_event(data)

    def _handle_event(self, data: bytes) -> None:
        event_type = struct.unpack("<I", data[:4])[0]
        if event_type == UHID_START:
            self._started = True
            self._bound_at = self.time_fn()
            with self._lock:
                self._mic_bit_que_saiu = False
                self._as_janelas_do_eco().clear()
            logger.info("uhid_bind_ok", player=self.player, name=self.name)
        elif event_type == UHID_OPEN:
            self._game_open = True
        elif event_type in (UHID_STOP, UHID_CLOSE):
            self._started = self._started and event_type == UHID_CLOSE
            self._game_open = False
            self._silence_rumble()
            self._end_game_session()
        elif event_type == UHID_OUTPUT:
            self._handle_output(data)
        elif event_type == UHID_GET_REPORT:
            self._reply_get_report(data)
        elif event_type == UHID_SET_REPORT:
            self._reply_set_report(data)

    def _handle_output(self, data: bytes) -> None:
        """UHID_OUTPUT = o jogo escreveu no hidraw do vpad (rumble/LED/gatilhos)."""
        payload_size = struct.unpack("<H", data[4 + HID_MAX_DESCRIPTOR_SIZE:
                                                6 + HID_MAX_DESCRIPTOR_SIZE])[0]
        report = data[4:4 + min(payload_size, HID_MAX_DESCRIPTOR_SIZE)]
        if len(report) < 2 or report[0] != _OUTPUT_REPORT_USB:
            if len(report) >= 1:
                self._output_id_estranho_count += 1
                self._output_id_estranho_amostra = (report[0], len(report))
            return
        eco = self._e_eco_do_driver(report[1:])
        if eco and _e_eco_puro(report[1:]):
            return
        self._output_count += 1
        self._carimbar(ATIVIDADE_OUTPUT)
        body = report[1:]
        if (
            len(body) > rep.COMMON_AUDIO_PATH
            and body[_VALID_FLAG0_OFFSET] & _AUDIO_FLAGS_DO_JOGO
            and any(body[rep.COMMON_HEADPHONE_VOLUME : rep.COMMON_AUDIO_PATH + 1])
            and self._replicating()
        ):
            self._carimbar(ATIVIDADE_AUDIO_DO_JOGO)
            self._audio_do_jogo_amostra = (
                body[_VALID_FLAG0_OFFSET] & _AUDIO_FLAGS_DO_JOGO,
                body[rep.COMMON_HEADPHONE_VOLUME],
                body[rep.COMMON_SPEAKER_VOLUME],
                body[rep.COMMON_MIC_VOLUME],
                body[rep.COMMON_AUDIO_PATH],
            )
        if len(body) > _VALID_FLAG1_OFFSET:
            self._replicate_from_output(body)
            if not eco:
                self._o_jogo_pede_o_microfone(body)
        if len(body) <= _RUMBLE_STRONG_OFFSET:
            return
        if _e_a_parada_do_sdl(body):
            self._carimbar(ATIVIDADE_RUMBLE)
            self._rumble_parada_sdl_count += 1
            self._anotar_no_anel(body, 0, 0, RAMO_PARADA_SDL)
            if self._last_sent != (0, 0):
                self._last_sent = (0, 0)
                self._emit_rumble(0, 0)
                logger.info("uhid_parada_do_sdl_honrada", player=self.player)
            return
        weak = body[_RUMBLE_WEAK_OFFSET]
        strong = body[_RUMBLE_STRONG_OFFSET]
        if not _fala_de_vibracao(body):
            if weak or strong:
                self._rumble_descartado_count += 1
                self._rumble_descartado_amostra = (
                    body[_VALID_FLAG0_OFFSET],
                    body[_VALID_FLAG1_OFFSET],
                    body[rep.COMMON_VALID_FLAG2]
                    if len(body) > rep.COMMON_VALID_FLAG2
                    else 0,
                    weak,
                    strong,
                )
                self._anotar_no_anel(body, weak, strong, RAMO_DESCARTADO)
            return
        self._rumble_count += 1
        e_v2 = bool(
            len(body) > rep.COMMON_VALID_FLAG2
            and body[rep.COMMON_VALID_FLAG2] & rep.VALID_FLAG2_COMPATIBLE_VIBRATION2
            and not body[_VALID_FLAG0_OFFSET] & _VIBRATION_FLAGS
        )
        if e_v2:
            self._rumble_v2_count += 1
        self._anotar_no_anel(body, weak, strong, RAMO_V2 if e_v2 else RAMO_V1)
        if weak or strong:
            self._rumble_nao_nulo_count += 1
            self._rumble_maior_pedido = pedido_mais_forte(
                self._rumble_maior_pedido, (weak, strong)
            )
        if weak or strong:
            self._leitor_mortos = 0
        self._carimbar(ATIVIDADE_RUMBLE)
        if (weak, strong) == self._last_sent:
            return
        self._last_sent = (weak, strong)
        self._emit_rumble(weak, strong)

    def _anotar_no_anel(
        self, body: bytes, weak: int, strong: int, ramo: str
    ) -> None:
        """Guarda os BYTES do report de vibração no anel (QUEM ESCREVEU-01)."""
        flag2 = (
            body[rep.COMMON_VALID_FLAG2] if len(body) > rep.COMMON_VALID_FLAG2 else 0
        )
        self._rumble_anel.append(
            (
                self.time_fn(),
                body[_VALID_FLAG0_OFFSET],
                body[_VALID_FLAG1_OFFSET] if len(body) > _VALID_FLAG1_OFFSET else 0,
                flag2,
                int(weak),
                int(strong),
                ramo,
            )
        )
        if len(self._rumble_anel) > _ANEL_DE_VIBRACAO_MAX:
            del self._rumble_anel[:-_ANEL_DE_VIBRACAO_MAX]

    def _soltar_o_rumble_do_jogo_morto(self) -> None:
        """Solta o motor que o jogo pediu só quando nenhum jogo lê mais este pad.

        O tempo não decide: o jogo que segura a vibração sem repetir o pedido a mantém. A
        pergunta «o jogo ainda lê este controle?» sai num fio curto a cada
        `_CONFERE_O_LEITOR_S`, só com motor ligado; a bomba lê o último veredito e nunca
        espera o `/proc`. Duas consultas seguidas sem jogo soltam o motor: a Steam e o
        teclado da tela leem todo pad e não seguram o motor de um jogo que caiu.
        """
        if self._last_sent == (0, 0):
            self._leitor_mortos = 0
            self._leitor_conferido_em = None
            self._jogo_no_motor = False
            return
        if self._leitor_mortos >= _MORTO_POR_SEGUIDAS:
            logger.warning(
                "uhid_rumble_do_jogo_morto",
                player=self.player,
                ultimo=self._last_sent,
                motivo=self._leitor_motivo,
            )
            self._silence_rumble()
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
            target=self._consultar_o_leitor, name=f"hefesto-leitor-p{self.player}", daemon=True
        )
        self._leitor_consulta = fio
        fio.start()

    def _consultar_o_leitor(self) -> None:
        """O veredito de `CONSULTAR_O_LEITOR`: o morto soma; o vivo e o «não sei» zeram.

        O vivo é um jogo lendo o pad, e marca o motor como do jogo: dali em diante, quem
        não é jogo lendo sozinho é morto.
        """
        try:
            vivo, motivo = CONSULTAR_O_LEITOR(self)
        except Exception as exc:
            vivo, motivo = None, f"a consulta falhou: {exc}"
        with self._lock:
            self._leitor_motivo = motivo
            if vivo is True and self._last_sent != (0, 0):
                self._jogo_no_motor = True
            if vivo is False and self._last_sent != (0, 0):
                self._leitor_mortos += 1
            else:
                self._leitor_mortos = 0

    def _emit_rumble(self, weak: int, strong: int) -> None:
        if self._no_fio_do_uhid():
            self._rumble_a_entregar = (weak, strong)
            self._rumble_pico_a_entregar = pedido_mais_forte(
                self._rumble_pico_a_entregar or (0, 0), (weak, strong)
            )
            return
        if self.rumble_sink is None:
            return
        try:
            self.rumble_sink(weak, strong)
        except Exception as exc:
            logger.warning("uhid_rumble_sink_failed", err=str(exc), player=self.player)


    def _replicating(self) -> bool:
        """True quando a replicação está armada: sessão aberta + graça vencida."""
        if not self._game_open:
            return False
        bound_at = self._bound_at
        if bound_at is None:
            return False
        return (self.time_fn() - bound_at) >= _GAME_REPLICA_GRACE_S

    def _na_graca(self) -> bool:
        """True com a sessão aberta e a graça do bind ainda correndo."""
        bound_at = self._bound_at
        if not self._game_open or bound_at is None:
            return False
        return (self.time_fn() - bound_at) < _GAME_REPLICA_GRACE_S

    @staticmethod
    def _gatilhos_do_report(body: bytes) -> list[tuple[str, bytes]]:
        """Os blocos de gatilho que o report 0x02 traz (bits 0x04 e 0x08 do flag0)."""
        flag0 = body[_VALID_FLAG0_OFFSET]
        blocos: list[tuple[str, bytes]] = []
        fim_r = _TRIGGER_R_BLOCK_OFFSET + _TRIGGER_BLOCK_LEN
        if flag0 & _TRIGGER_R_EFFECT_ENABLE and len(body) >= fim_r:
            blocos.append(("trigger_right", bytes(body[_TRIGGER_R_BLOCK_OFFSET:fim_r])))
        fim_l = _TRIGGER_L_BLOCK_OFFSET + _TRIGGER_BLOCK_LEN
        if flag0 & _TRIGGER_L_EFFECT_ENABLE and len(body) >= fim_l:
            blocos.append(("trigger_left", bytes(body[_TRIGGER_L_BLOCK_OFFSET:fim_l])))
        return blocos

    def _guardar_na_graca(self, body: bytes) -> None:
        """Na graça, o ÚLTIMO gatilho do jogo fica pendente até a graça vencer.

        A luz e o player-LED continuam descartados: são o que o kernel escreve na
        sonda, o defeito que a graça cura (`f95107f9d`).
        """
        for categoria, bloco in self._gatilhos_do_report(body):
            if categoria not in _GUARDADAS_NA_GRACA:
                continue
            self._as_filas().pop(categoria, None)
            self._replica_pending[categoria] = bloco

    def _as_filas(self) -> dict[str, collections.deque[Any]]:
        """As filas de gatilho em sequência; o dublê por `__new__` não tem o campo."""
        filas: dict[str, collections.deque[Any]] | None = self.__dict__.get("_replica_fila")
        if filas is None:
            filas = self.__dict__.setdefault("_replica_fila", {})
        assert filas is not None
        return filas

    def _replicate_from_output(self, body: bytes) -> None:
        """Enfileira as categorias presentes no report 0x02 (bits de valid_flag)."""
        if not self._replicating():
            if self._na_graca():
                self._guardar_na_graca(body)
            return
        flag1 = body[_VALID_FLAG1_OFFSET]
        for categoria, bloco in self._gatilhos_do_report(body):
            self._queue_replica(categoria, bloco)
        if flag1 & _PLAYER_INDICATOR_CONTROL_ENABLE and len(body) > _PLAYER_LEDS_OFFSET:
            mask = body[_PLAYER_LEDS_OFFSET] & _PLAYER_LEDS_MASK
            self._queue_replica(
                "player_leds", tuple(bool(mask & (1 << i)) for i in range(5))
            )
        if flag1 & _LIGHTBAR_CONTROL_ENABLE and len(body) >= _LIGHTBAR_RGB_OFFSET + 3:
            self._queue_replica(
                "lightbar",
                (
                    body[_LIGHTBAR_RGB_OFFSET],
                    body[_LIGHTBAR_RGB_OFFSET + 1],
                    body[_LIGHTBAR_RGB_OFFSET + 2],
                ),
            )
        if not self._no_fio_do_uhid():
            self._flush_replicas()

    def _queue_replica(self, categoria: str, valor: Any) -> None:
        """Dedup por valor: igual ao último ENTREGUE (e sem pendência) = drop.

        O gatilho em sequência compara com o último DA FILA: `X → Off → X` dentro
        do intervalo mínimo chega inteiro, porque rearmar a arma é um evento.
        """
        if categoria in _REPLICADAS_EM_SEQUENCIA:
            fila = self._as_filas().setdefault(
                categoria, collections.deque(maxlen=_SEQUENCIA_MAX)
            )
            pendente = self._replica_pending.get(categoria)
            anterior = (
                fila[-1] if fila
                else pendente if pendente is not None
                else self._replica_last.get(categoria)
            )
            if valor != anterior:
                fila.append(valor)
            return
        if valor == self._replica_last.get(categoria) and (
            categoria not in self._replica_pending
        ):
            return
        self._replica_pending[categoria] = valor

    def _flush_replicas(self) -> None:
        """Entrega as pendências respeitando o rate-limit por categoria."""
        filas = self._as_filas()
        if not self._replica_pending and not any(filas.values()):
            return
        if self._na_graca():
            return
        now = self.time_fn()
        for categoria in list(self._replica_pending):
            valor = self._replica_pending[categoria]
            if valor == self._replica_last.get(categoria):
                del self._replica_pending[categoria]
                continue
            ts = self._replica_ts.get(categoria)
            if ts is not None and (now - ts) < _REPLICA_MIN_INTERVAL_S:
                continue
            del self._replica_pending[categoria]
            primeira = categoria not in self._replica_ts
            self._replica_ts[categoria] = now
            self._replica_last[categoria] = valor
            self._forward_replica(categoria, valor, primeira=primeira)
        for categoria, fila in filas.items():
            if fila and fila[-1] != self._replica_last.get(categoria):
                ultimo = fila[-1]
                fila.clear()
                fila.append(ultimo)
            elif len(fila) > 2:
                volta = (fila[-2], fila[-1])
                fila.clear()
                fila.extend(volta)
            while fila and fila[0] == self._replica_last.get(categoria):
                fila.popleft()
            if not fila or categoria in self._replica_pending:
                continue
            ts = self._replica_ts.get(categoria)
            if ts is not None and (now - ts) < _REPLICA_MIN_INTERVAL_S:
                continue
            valor = fila.popleft()
            primeira = categoria not in self._replica_ts
            self._replica_ts[categoria] = now
            self._replica_last[categoria] = valor
            self._forward_replica(categoria, valor, primeira=primeira)

    def _forward_replica(self, categoria: str, valor: Any, *, primeira: bool) -> None:
        """Entrega UMA réplica ao sink da categoria (contadores + telemetria)."""
        if primeira:
            logger.info(
                "uhid_replica_ativa", categoria=categoria, player=self.player
            )
        try:
            if categoria == "trigger_right":
                if self.trigger_sink is None:
                    return
                self._carimbar(_ATIVIDADE_POR_CATEGORIA[categoria])
                self._trigger_replicas += 1
                self._game_dirty = True
                self.trigger_sink("right", valor)
            elif categoria == "trigger_left":
                if self.trigger_sink is None:
                    return
                self._carimbar(_ATIVIDADE_POR_CATEGORIA[categoria])
                self._trigger_replicas += 1
                self._game_dirty = True
                self.trigger_sink("left", valor)
            elif categoria == "lightbar":
                if self.lightbar_sink is None:
                    return
                self._carimbar(_ATIVIDADE_POR_CATEGORIA[categoria])
                self._lightbar_replicas += 1
                self._game_dirty = True
                self.lightbar_sink(valor[0], valor[1], valor[2])
            elif categoria == "player_leds":
                if self.player_led_sink is None:
                    return
                self._carimbar(_ATIVIDADE_POR_CATEGORIA[categoria])
                self._player_led_replicas += 1
                self._game_dirty = True
                self.player_led_sink(valor)
            elif categoria in (_REPLICA_MIC_LED, _REPLICA_MIC_MUDO):
                self._entregar_o_microfone(categoria, valor)
        except Exception as exc:
            logger.warning(
                "uhid_replica_sink_failed",
                categoria=categoria,
                err=str(exc),
                player=self.player,
            )

    def _end_game_session(self) -> None:
        """Fim da sessão (CLOSE/STOP/stop): devolve a posse do output ao perfil."""
        self._replica_pending.clear()
        self._as_filas().clear()
        self._replica_last.clear()
        self._replica_ts.clear()
        self._soltar_a_luz_do_microfone()
        if not self._game_dirty:
            return
        self._game_dirty = False
        logger.info("uhid_game_session_end", player=self.player)
        if self.session_end_sink is None:
            return
        if self._no_fio_do_uhid():
            self._fim_de_sessao_a_entregar = True
            return
        try:
            self.session_end_sink()
        except Exception as exc:
            logger.warning(
                "uhid_session_end_sink_failed", err=str(exc), player=self.player
            )

    def _reply_get_report(self, data: bytes) -> None:
        """struct uhid_get_report_req { __u32 id; __u8 rnum; __u8 rtype; }

        O id que o pad não guarda volta como erro, que o kernel entrega ao `hidraw` como
        `EIO`: o aparelho recusa o id que não serve, e um sucesso zerado é o firmware 0x0000.
        """
        if self._fd is None:
            return
        request_id = struct.unpack("<I", data[4:8])[0]
        report_num = data[8]
        payload = self._features.get(report_num)
        erro = 0
        if payload is None:
            logger.debug("uhid_get_report_recusado", report=hex(report_num),
                         player=self.player)
            payload, erro = b"", errno.EPIPE
        reply = struct.pack("<IIH", UHID_GET_REPORT_REPLY, request_id, erro)
        reply += struct.pack("<H", len(payload))
        reply += payload.ljust(HID_MAX_DESCRIPTOR_SIZE, b"\0")[:HID_MAX_DESCRIPTOR_SIZE]
        with contextlib.suppress(OSError):
            os.write(self._fd, reply)

    def _reply_set_report(self, data: bytes) -> None:
        if self._fd is None:
            return
        request_id = struct.unpack("<I", data[4:8])[0]
        with contextlib.suppress(OSError):
            os.write(self._fd,
                     struct.pack("<IIH", UHID_SET_REPORT_REPLY, request_id, 0))


    _gadget_na_mao: _GadgetDoPad | None = None
    _pedido_ao_broker: _PedidoAoBroker | None = None
    _serial_da_recusa: str | None = None

    @property
    def porta_propria(self) -> bool:
        """O pad está no gadget dele, enumerado: o jogo acha o som do pad pelo USB.

        Sem a porta, o pad é o uhid sem pai USB, e o jogo que procura o áudio do
        controle pelo ContainerId não acha a háptica (`o_que_o_jogo_ve`).
        """
        gadget = self._gadget
        return bool(
            gadget is not None
            and not self._gadget_falhou
            and not self._gadget_caiu
            and gadget.interface is not None
        )

    @property
    def porta_motivo(self) -> str | None:
        """Por que o pad está sem a porta própria (`pad_usb.porque_sem_porta`); None = tem."""
        if self.porta_propria:
            return None
        return pad_usb.porque_sem_porta(self.identity or "")

    def start(self) -> bool:
        """Cria o device HID vestindo um MAC que nenhum outro vpad vivo veste."""
        if self._fd is not None:
            return True
        self._as_janelas_do_eco().clear()
        self._mic_bit_que_saiu = False
        esperar_os_nos_que_saem()
        _DESCIDA_AO_BROKER.esperar_o_aparelho(self, _DESCIDA_DO_SERIAL_ESPERA_S)
        _MACS_DOS_VPADS_VIVOS.vestir(self)
        if self._criar_o_device(_O_KERNEL_ESPERA_S):
            return True
        _MACS_DOS_VPADS_VIVOS.despir(self)
        return False

    def stop(self) -> None:
        """Destrói o device, devolve o gadget dele ao broker e só DEPOIS devolve o MAC."""
        _parar_na_casa(self)
        _DESCIDA_AO_BROKER.soltar(self, lambda: _despir_se_parado(self))
        _DESCIDA_AO_BROKER.terminar(self)
        logger.info("vpad_parou", player=self.player)

    def ancorar_no_aparelho(self, identidade: str | None) -> bool:
        """O pad é do aparelho ``identidade`` (o MAC do físico). True = mudou.

        O-PAR-DO-PAD (12/10/2026): o P1 nasce com o ``primary_uniq`` que houver
        na hora, e no boot ele ainda é vazio; o gadget montava sem dono, a
        âncora nunca se registrava, e o endpoint de háptica do primeiro
        controle ficava sem a porta dele para sempre. Quem sabe o dono
        avisa aqui quando ele chega ou muda, e o gadget e o estacionamento (que
        pergunta pela identidade) passam a valer para ele. ``None`` ou uma
        identidade sem os 12 hex é «não sei», e não apaga o dono que havia.

        O registro acontece sob a trava do pad, a mesma em que o
        ``_destruir_o_device`` solta o gadget: fora da trava, o gadget lido aqui
        podia descer no meio, e a âncora ficava registrada numa interface morta.
        """
        if len(pad_usb._so_hex(identidade or "")) != 12:
            return False
        assert identidade is not None
        with self._lock:
            mudou = pad_usb._so_hex(self.identity or "") != pad_usb._so_hex(identidade)
            if mudou:
                self.identity = identidade
            gadget = self._gadget
            ancorou = gadget is not None and _ancorar_o_gadget(gadget, identidade)
        if gadget is not None and ancorou:
            logger.info("pad_usb_ancorado_no_aparelho", gadget=gadget.gadget,
                        enumerado=gadget.interface is not None, player=self.player)
            return True
        return mudou


    def _a_trava_da_saida(self) -> threading.RLock:
        """A trava da saída, garantida pelo dono: nasce no `__init__` e, se não nasceu, aqui."""
        trava: threading.RLock | None = self.__dict__.get("_trava_da_saida")
        if trava is None:
            trava = self.__dict__.setdefault("_trava_da_saida", threading.RLock())
        assert trava is not None
        return trava

    def _no_fio_do_uhid(self) -> bool:
        """Esta chamada vem do fio do uhid? (Lá, a entrega ao físico fica anotada.)"""
        fio = self._fio_do_uhid
        return fio is not None and threading.current_thread() is fio

    def _iniciar_o_fio_do_uhid(self, fd: int) -> None:
        """Sobe o fio que atende o fd do uhid por prontidão (só com fd de verdade)."""
        try:
            os.fstat(fd)
        except (OSError, TypeError, ValueError):
            return
        try:
            leitura, escrita = os.pipe()
        except OSError as exc:
            logger.warning("uhid_fio_sem_despertador", err=str(exc), player=self.player)
            return
        os.set_blocking(leitura, False)
        os.set_blocking(escrita, False)
        self._despertador = (leitura, escrita)
        pare = threading.Event()
        self._pare_o_fio = pare
        fio = threading.Thread(
            target=self._atender_o_uhid if self._gadget is None else _fio_do_gadget(self),
            args=(fd, leitura, pare),
            name=f"hefesto-uhid-p{self.player}",
            daemon=True,
        )
        self._fio_do_uhid = fio
        try:
            fio.start()
        except RuntimeError as exc:
            logger.warning("uhid_fio_nao_nasceu", err=str(exc), player=self.player)
            self._fio_do_uhid = None
            self.__dict__.pop("_despertador", None)
            for ponta in (leitura, escrita):
                with contextlib.suppress(OSError):
                    os.close(ponta)

    def _atender_o_uhid(self, fd: int, despertador: int, pare: threading.Event) -> None:
        """O laço do fio: acorda quando o fd tem evento e o atende na hora."""
        while not pare.is_set():
            try:
                prontos = prontos_para_ler([fd, despertador], _UHID_FIO_ACORDA_S)
            except (OSError, ValueError):
                return
            if pare.is_set():
                return
            if fd not in prontos:
                continue
            while not pare.is_set():
                try:
                    data = os.read(fd, UHID_EVENT_SIZE)
                except BlockingIOError:
                    break
                except OSError as exc:
                    if exc.errno != errno.EBADF:
                        logger.warning("uhid_read_failed", err=str(exc), player=self.player)
                    return
                if len(data) < 4:
                    return
                with self._a_trava_da_saida():
                    try:
                        self._handle_event(data)
                    except Exception as exc:
                        logger.warning("uhid_evento_falhou", err=str(exc),
                                       player=self.player)

    def _acordar_o_fio_do_uhid(self) -> None:
        """Pede ao fio que saia, sem esperar por ele: o `_parar_o_fio_do_uhid` fecha depois."""
        if self._pare_o_fio is not None:
            self._pare_o_fio.set()
        despertador: tuple[int, int] | None = self.__dict__.get("_despertador")
        if despertador is not None:
            with contextlib.suppress(OSError):
                os.write(despertador[1], b"x")

    def _parar_o_fio_do_uhid(self, espera_s: float = _UHID_FIO_ACORDA_S + 0.5) -> None:
        """Acorda o fio, espera ele sair (até ``espera_s``) e fecha o despertador. Idempotente."""
        fio = self._fio_do_uhid
        if fio is None:
            return
        if self._pare_o_fio is not None:
            self._pare_o_fio.set()
        despertador: tuple[int, int] | None = self.__dict__.pop("_despertador", None)
        if despertador is not None:
            with contextlib.suppress(OSError):
                os.write(despertador[1], b"x")
        if fio is not threading.current_thread():
            fio.join(timeout=espera_s)
            if fio.is_alive():
                logger.warning("uhid_fio_nao_saiu", player=self.player)
        if self._fio_do_uhid is fio:
            self._fio_do_uhid = None
        if despertador is not None:
            for ponta in despertador:
                with contextlib.suppress(OSError):
                    os.close(ponta)

    def _entregar_o_pendente(self) -> None:
        """Entrega ao controle físico o que o fio atendeu: o fim da sessão e a vibração."""
        if self._fim_de_sessao_a_entregar:
            self._fim_de_sessao_a_entregar = False
            if self.session_end_sink is not None:
                try:
                    self.session_end_sink()
                except Exception as exc:
                    logger.warning(
                        "uhid_session_end_sink_failed", err=str(exc), player=self.player
                    )
        if self._mic_solta_a_entregar:
            self._mic_solta_a_entregar = False
            self._dizer_que_o_jogo_soltou_a_luz()
        self._entregar_a_vibracao()

    def _entregar_a_vibracao(self) -> None:
        """A vibração do intervalo: o pico, se ele foi mais forte, e depois o último par.

        O fio guarda o último par e o mais forte desde a última entrega. O toque que
        liga e desliga entre dois tiques sai como o pico e, `_TOQUE_MINIMO_TIQUES`
        tiques depois, o último par.
        """
        pico = self._rumble_pico_a_entregar
        self._rumble_pico_a_entregar = None
        par = self._rumble_a_entregar
        if par is None:
            return
        if pico is not None and pedido_mais_forte(par, pico) != par:
            self._rumble_toque_restante = _TOQUE_MINIMO_TIQUES
            self._emit_rumble(*pico)
            return
        if self._rumble_toque_restante > 0:
            self._rumble_toque_restante -= 1
            if self._rumble_toque_restante > 0:
                return
        self._rumble_a_entregar = None
        self._emit_rumble(*par)

    @property
    def mic_mudo_do_jogo(self) -> int:
        """Nº de pedidos de mudo do jogo que chegaram ao controle."""
        return self._mic_mudo_do_jogo

    @property
    def mic_mudo_do_jogo_amostra(self) -> bool | None:
        """O mudo do último pedido do jogo; None = nenhum nesta sessão."""
        return self._mic_mudo_do_jogo_amostra

    @property
    def mic_do_jogo_retido(self) -> int:
        """Nº de pedidos do microfone retidos (sem jogo: autoridade `daemon`)."""
        return self._mic_do_jogo_retido

    @property
    def mic_eco_do_driver(self) -> int:
        """Nº de 0x02 do driver deste pad depois de uma borda do botão (não contam)."""
        return self._mic_eco_do_driver

    def _abrir_a_janela_do_eco(self, body: bytes | bytearray) -> None:
        """Um report SAIU: se ele traz a subida do botão, o driver vai ecoar.

        Roda sob `_lock`, na thread de quem emitiu (o leitor do físico ou o
        laço). Só ANEXA ao `deque` (atômico no CPython): tomar a trava da
        saída aqui inverteria a ordem das travas do `_destruir_o_device`.
        """
        bit = bool(body[_BUTTONS2_OFFSET] & _BUTTONS2_BITS["mic_btn"])
        if bit and not self._mic_bit_que_saiu:
            self._as_janelas_do_eco().append(self.time_fn())
        self._mic_bit_que_saiu = bit

    def _e_eco_do_driver(self, body: bytes) -> bool:
        """O report tem a assinatura do eco e há uma janela aberta? Consome UMA."""
        if not _tem_a_assinatura_do_eco(body):
            return False
        with self._lock:
            janelas = self._as_janelas_do_eco()
            agora = self.time_fn()
            while janelas and agora - janelas[0] > ECO_DO_DRIVER_S:
                janelas.popleft()
            if not janelas:
                return False
            janelas.popleft()
            self._mic_eco_do_driver += 1
            return True

    def _as_janelas_do_eco(self) -> collections.deque[float]:
        """As janelas do eco, garantidas pelo dono (o molde de `_a_trava_da_saida`).

        Os dublês da suíte que montam o pad sem o `__init__` do dataclass não
        têm o campo; o `setdefault` é atômico sob o GIL.
        """
        janelas: collections.deque[float] | None = self.__dict__.get("_janelas_do_eco")
        if janelas is None:
            janelas = self.__dict__.setdefault(
                "_janelas_do_eco", collections.deque(maxlen=_JANELAS_DO_ECO_MAX)
            )
        assert janelas is not None
        return janelas

    def _o_jogo_pede_o_microfone(self, body: bytes) -> None:
        """Fora do eco, a luz e o mudo do report vão à fila das réplicas."""
        if not self._replicating():
            return
        self._pedido_do_microfone(body[_VALID_FLAG1_OFFSET], body)
        if not self._no_fio_do_uhid():
            self._flush_replicas()

    def _pedido_do_microfone(self, flag1: int, body: bytes) -> None:
        """Enfileira a luz e o mudo que o jogo pediu, com o dedup de sempre."""
        if flag1 & rep.VALID_FLAG1_MIC_MUTE_LED_CONTROL_ENABLE and len(body) > _MIC_LED_OFFSET:
            luz = int(body[_MIC_LED_OFFSET])
            self._mic_led_do_jogo_amostra = luz
            self._queue_replica(_REPLICA_MIC_LED, luz)
        if flag1 & rep.VALID_FLAG1_POWER_SAVE_CONTROL_ENABLE and len(body) > _MIC_MUDO_OFFSET:
            mudo = bool(body[_MIC_MUDO_OFFSET] & rep.POWER_SAVE_MIC_MUTE)
            self._mic_mudo_do_jogo_amostra = mudo
            self._queue_replica(_REPLICA_MIC_MUDO, mudo)

    def _entregar_o_microfone(self, categoria: str, valor: Any) -> None:
        """Entrega UM pedido do microfone ao ralo do jogador e conta o desfecho."""
        luz = categoria == _REPLICA_MIC_LED
        ralo = self.mic_led_sink if luz else self.mic_mute_sink
        if ralo is None:
            return
        desfecho = ralo(valor)
        if not desfecho:
            if desfecho is not None:
                self._mic_do_jogo_retido += 1
            self._replica_last.pop(categoria, None)
            return
        if luz:
            self._mic_led_do_jogo += 1
            self._mic_luz_entregue = True
        else:
            self._mic_mudo_do_jogo += 1

    def _soltar_a_luz_do_microfone(self) -> None:
        """Fim da sessão: se a sessão entregou alguma luz, o jogo a solta."""
        if not self._mic_luz_entregue:
            return
        self._mic_luz_entregue = False
        if self._no_fio_do_uhid():
            self._mic_solta_a_entregar = True
            return
        self._dizer_que_o_jogo_soltou_a_luz()

    def _dizer_que_o_jogo_soltou_a_luz(self) -> None:
        if self.mic_led_sink is None:
            return
        try:
            self.mic_led_sink(None)
        except Exception as exc:
            logger.warning("uhid_mic_solta_falhou", err=str(exc), player=self.player)

    def _esquecer_o_microfone_do_jogo(self) -> None:
        """A próxima vida do pad nasce sem conta, amostra nem janela da anterior."""
        self._mic_led_do_jogo = 0
        self._mic_mudo_do_jogo = 0
        self._mic_do_jogo_retido = 0
        self._mic_eco_do_driver = 0
        self._mic_led_do_jogo_amostra = None
        self._mic_mudo_do_jogo_amostra = None
        self._mic_luz_entregue = False
        self._mic_solta_a_entregar = False
        self._as_janelas_do_eco().clear()
        self._mic_bit_que_saiu = False

    _pendentes: frozenset[str] = frozenset()

    @property
    def eixos_no_jogo(self) -> tuple[int, int, int, int] | None:
        """Os quatro eixos que o report leva ao jogo (`_axes`); `None` sem nó.

        Sem o `_fd` o `_axes` é o `_AXES_NEUTRAL` do pad parado, e não o que o
        jogo recebeu: o pad parado não diz posição nenhuma.
        """
        if self._fd is None:
            return None
        eixos = self._axes
        return (eixos[0], eixos[1], eixos[2], eixos[3])


_MACS_POR_APARELHO = 64

_O_KERNEL_ESPERA_S = 1.0

_O_KERNEL_PASSO_S = 0.005


def vpad_macs_do_aparelho(identity: str | None, player: int) -> Iterator[str]:
    """Os MACs que o vpad deste aparelho pode vestir, na ordem em que o dono os tenta."""
    import hashlib

    yield vpad_mac(identity, player)
    digitos = _somente_hex(identity)
    for n in range(1, _MACS_POR_APARELHO):
        if len(digitos) == 12:
            bruto = bytearray(
                hashlib.blake2b(f"{digitos}/{n}".encode("ascii"), digest_size=4).digest()
            )
            bruto[0] |= _VPAD_MAC_BIT_DERIVADO
            yield f"{VPAD_MAC_PREFIXO}:" + ":".join(f"{b:02x}" for b in bruto)
        else:
            yield f"{VPAD_MAC_PREFIXO}:00:00:{n:02x}:{player:02x}"


class _MacsDosVpadsVivos:
    """Quem veste cada MAC agora, deste lado: o espelho da lista do `hid_playstation`.

    O espelho só sabe dos pads deste processo e solta o MAC quando o pad devolve o
    gadget ao broker; a resposta do broker não é a saída do kernel, que tira o aparelho
    USB depois (0 a 236 ms medidos). Quem entrega o MAC ao pad confere antes o que o
    kernel tem (:func:`_esperar_o_kernel_soltar_o_endereco`) e usa :meth:`trocar`.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._vestido_por: dict[str, Any] = {}

    def vestir(self, pad: UhidDualSense) -> str:
        """Veste em `pad` o primeiro MAC do aparelho dele que ninguém veste."""
        import weakref

        pedido = vpad_mac(pad.identity, pad.player)
        with self._lock:
            ja = self._de(pad)
            if ja is not None:
                return ja
            for mac in vpad_macs_do_aparelho(pad.identity, pad.player):
                dono = self._vestido_por.get(mac)
                if dono is None or dono() is None:
                    self._vestido_por[mac] = weakref.ref(pad)
                    break
            else:
                logger.warning("uhid_mac_sem_alternativa_livre", pedido=pedido,
                               player=pad.player)
                return pedido
        if mac != pedido:
            logger.info("uhid_mac_do_aparelho_ja_vestido", pedido=pedido, vestido=mac,
                        player=pad.player)
        return mac

    def trocar(self, pad: UhidDualSense, no_kernel: Collection[str]) -> str:
        """Veste em `pad` o primeiro MAC do aparelho que ninguém veste e o kernel não tem.

        ``no_kernel`` são os endereços em minúsculas que o `hid_playstation` guarda agora.
        Sem alternativa livre o pad segue com o que veste.
        """
        import weakref

        with self._lock:
            atual = self._de(pad)
            for mac in vpad_macs_do_aparelho(pad.identity, pad.player):
                if mac in no_kernel:
                    continue
                dono = self._vestido_por.get(mac)
                if dono is not None and dono() is not None and dono() is not pad:
                    continue
                if atual is not None and atual != mac:
                    del self._vestido_por[atual]
                self._vestido_por[mac] = weakref.ref(pad)
                return mac
        logger.warning("uhid_mac_sem_alternativa_livre", pedido=atual, player=pad.player)
        return atual or vpad_mac(pad.identity, pad.player)

    def vestir_este(self, pad: UhidDualSense, mac: str) -> bool:
        """Veste ``mac`` em `pad` no lugar do que ele veste; False = outro pad vivo o veste."""
        import weakref

        with self._lock:
            dono = self._vestido_por.get(mac)
            if dono is not None and dono() is not None and dono() is not pad:
                return False
            atual = self._de(pad)
            if atual is not None and atual != mac:
                del self._vestido_por[atual]
            self._vestido_por[mac] = weakref.ref(pad)
        return True

    def despir(self, pad: UhidDualSense) -> None:
        """Devolve o MAC que `pad` veste. Idempotente."""
        with self._lock:
            for mac, dono in list(self._vestido_por.items()):
                if dono() is pad or dono() is None:
                    del self._vestido_por[mac]

    def pads(self) -> list[UhidDualSense]:
        """Os pads vivos que vestem um MAC agora, sem repetição."""
        with self._lock:
            vivos = [dono() for dono in self._vestido_por.values()]
        unicos: dict[int, UhidDualSense] = {}
        for pad in vivos:
            if pad is not None:
                unicos[id(pad)] = pad
        return list(unicos.values())

    def vestido_por(self, pad: UhidDualSense) -> str | None:
        """O MAC que `pad` veste agora, ou None (parado, ou nunca nasceu)."""
        with self._lock:
            return self._de(pad)

    def _de(self, pad: UhidDualSense) -> str | None:
        return next(
            (mac for mac, dono in self._vestido_por.items() if dono() is pad), None
        )


_MACS_DOS_VPADS_VIVOS = _MacsDosVpadsVivos()


_MIC_LED_OFFSET = 8

_MIC_MUDO_OFFSET = 9

_REPLICA_MIC_LED = "mic_led"
_REPLICA_MIC_MUDO = "mic_mudo"

ECO_DO_DRIVER_S = 1.0

_JANELAS_DO_ECO_MAX = 8

_FLAG1_DO_ECO_PURO = (
    rep.VALID_FLAG1_MIC_MUTE_LED_CONTROL_ENABLE
    | rep.VALID_FLAG1_POWER_SAVE_CONTROL_ENABLE
    | rep.VALID_FLAG1_AUDIO_CONTROL2_ENABLE
)


def _tem_a_assinatura_do_eco(body: bytes) -> bool:
    """A forma do 0x02 que o driver manda ao alternar o mudo dele."""
    if len(body) <= _MIC_MUDO_OFFSET:
        return False
    ambos = (
        rep.VALID_FLAG1_MIC_MUTE_LED_CONTROL_ENABLE
        | rep.VALID_FLAG1_POWER_SAVE_CONTROL_ENABLE
    )
    if body[_VALID_FLAG1_OFFSET] & ambos != ambos:
        return False
    luz = body[_MIC_LED_OFFSET]
    if luz not in (0, 1):
        return False
    return bool(body[_MIC_MUDO_OFFSET] & rep.POWER_SAVE_MIC_MUTE) == bool(luz)


def _e_eco_puro(body: bytes) -> bool:
    """O eco veio sozinho: sem vibração, sem gatilho, sem luz, sem som."""
    if body[_VALID_FLAG0_OFFSET]:
        return False
    if len(body) > rep.COMMON_VALID_FLAG2 and body[rep.COMMON_VALID_FLAG2]:
        return False
    if len(body) > _RUMBLE_STRONG_OFFSET and (
        body[_RUMBLE_WEAK_OFFSET] or body[_RUMBLE_STRONG_OFFSET]
    ):
        return False
    return not body[_VALID_FLAG1_OFFSET] & ~_FLAG1_DO_ECO_PURO & 0xFF


_GADGET_ENUMERA_S = 15.0
_GADGET_VARRE_S = 5.0
_GADGET_RETOMA_S = 10.0
_GADGET_VIGIA_S = 0.25
_GADGET_FILA_IDADE_S = 0.1
_GADGET_LEITURA = 512
_GADGET_PERGUNTA_A_CADA = 8
_GADGET_RAJADA_LONGA_S = 60.0
_GADGET_A_CAMINHO_S = _GADGET_ENUMERA_S + 4.0
_GADGET_SEM_DONO_S = 3.0
_FILA_DA_ENUMERACAO: set[str] = set()
_TRAVA_DA_FILA = threading.Lock()
_TRAVA_DA_ANCORA = threading.Lock()
_FEATURES_DO_PROBE = (CALIBRATION_FEATURE_ID, MAC_FEATURE_ID, FIRMWARE_FEATURE_ID)


@dataclass
class _GadgetDoPad:
    """Um gadget de pé: a conexão com o broker é a lease dele."""

    cliente: Any
    fd: int
    gadget: str
    serial: str
    identidade: str = ""
    hidraw: str | None = None
    interface: str | None = None
    escrita_falhou: int = 0
    falhas_seguidas: int = 0
    leituras_falhas: int = 0
    leitura_erro: str = ""
    leitura_falhou_desde: float = 0.0
    a_caminho_s: float = _GADGET_A_CAMINHO_S
    fila: collections.deque[tuple[float, bytes]] = field(default_factory=collections.deque)
    fila_cheia: int = 0
    descartados: int = 0
    maior_fundura: int = 0
    maior_idade_s: float = 0.0
    par: tuple[int, int] = (DUALSENSE_VENDOR, VPAD_PRODUCT)

    def desmontar(self) -> None:
        """Desce o gadget aqui e agora: a parte da casa e a devolução ao broker."""
        self._soltar_na_casa()
        self._devolver_ao_broker()

    def _soltar_na_casa(self) -> None:
        """O que a descida muda deste lado, sem esperar ninguém: o fd, a fila e a âncora."""
        _sair_da_fila(self.serial)
        with contextlib.suppress(OSError):
            os.close(self.fd)
        pad_usb.gadget_chegou(self.serial)
        if self.identidade and self.interface:
            pad_usb.esquecer_gadget(self.identidade, self.interface)

    def _devolver_ao_broker(self) -> None:
        """A volta do gadget ao broker: espera o cliente, até duas vezes o `_TIMEOUT_S` dele."""
        with contextlib.suppress(Exception):
            self.cliente.desmontar_pad_usb(self.gadget)
        with contextlib.suppress(Exception):
            self.cliente.close()
        logger.info("pad_usb_desmontado", gadget=self.gadget)


def _entrar_na_fila(serial: str) -> int:
    """O gadget entra na fila da enumeração; devolve quantos estão à frente dele."""
    with _TRAVA_DA_FILA:
        frente = len(_FILA_DA_ENUMERACAO - {serial})
        _FILA_DA_ENUMERACAO.add(serial)
    return frente


def _sair_da_fila(serial: str) -> None:
    with _TRAVA_DA_FILA:
        _FILA_DA_ENUMERACAO.discard(serial)


_RECUSA_DA_SESSAO = frozenset({"broker_fora_do_ar", "sem_sessao_ativa",
                               "nao_e_quem_esta_na_frente"})
_RECUSAS_DO_BROKER: dict[str, str] = {}
_CLIENTES_RECUSADOS: dict[str, Any] = {}
_TRAVA_DAS_RECUSAS = threading.Lock()


def _esquecer_a_recusa_do_serial(serial: str) -> None:
    """A recusa e o cliente recusado do ``serial`` saem: o próximo pedido é o primeiro."""
    with _TRAVA_DAS_RECUSAS:
        _RECUSAS_DO_BROKER.pop(serial, None)
        cliente = _CLIENTES_RECUSADOS.pop(serial, None)
    if cliente is not None:
        cliente.close()


def _esquecer_a_recusa(pad: UhidDualSense) -> None:
    """O `stop`: larga o pedido em voo e esquece a recusa do serial do pad."""
    pedido, pad._pedido_ao_broker = pad._pedido_ao_broker, None
    if pedido is not None:
        pedido.largar()
    serial, pad._serial_da_recusa = pad._serial_da_recusa, None
    if serial is not None:
        _esquecer_a_recusa_do_serial(serial)


def _pedir_ao_broker(
    serial: str, descritor: bytes, identidade: str, par: tuple[int, int]
) -> _GadgetDoPad | None:
    """O gadget pedido ao broker, numa conexão só dele (a lease), ou None.

    ``par`` é o (VID, PID) do pad: o broker veste o que o pad pede, ou recusa.
    A recusa fica em :data:`_RECUSAS_DO_BROKER`, e o diário a diz quando o
    motivo muda (o pedido repetido antes do login não vira uma linha por volta).
    """
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import HidrawBrokerClient

    with _TRAVA_DAS_RECUSAS:
        cliente = _CLIENTES_RECUSADOS.pop(serial, None)
    if cliente is None:
        cliente = HidrawBrokerClient()
    fd, resposta = cliente.montar_pad_usb(serial, descritor, par)
    if fd is None:
        with contextlib.suppress(Exception):
            cliente.close()
        contrato = (resposta or {}).get("contrato")
        if contrato:
            pad_usb.anotar_contrato_que_faltou(str(contrato))
        motivo = str((resposta or {}).get("error", "broker_fora_do_ar"))
        pad_usb.anotar_sem_porta(identidade, motivo)
        with _TRAVA_DAS_RECUSAS:
            antes = _RECUSAS_DO_BROKER.get(serial)
            _RECUSAS_DO_BROKER[serial] = motivo
            _CLIENTES_RECUSADOS[serial] = cliente
        if antes != motivo:
            logger.info("pad_usb_indisponivel_fica_o_uhid", motivo=motivo)
        return None
    with _TRAVA_DAS_RECUSAS:
        _RECUSAS_DO_BROKER.pop(serial, None)
    return _GadgetDoPad(
        cliente=cliente,
        fd=fd,
        gadget=str((resposta or {}).get("gadget", "")),
        serial=serial,
        identidade=identidade,
        par=par,
    )


def _ha_jogo_aberto() -> bool:
    """A pergunta de todo lançador (`quem_o_jogo_le.ha_jogo_aberto`)."""
    from hefesto_dualsense4unix.integrations.quem_o_jogo_le import ha_jogo_aberto

    return ha_jogo_aberto()


PEDIR_O_PAD_USB: Callable[[str, bytes, str, tuple[int, int]], _GadgetDoPad | None] = (
    _pedir_ao_broker
)
HIDRAW_DO_GADGET: Callable[[str], tuple[str, str] | None] = pad_usb.hidraw_do_gadget


def _nos_do_pad(pad: UhidDualSense) -> list[str]:
    """Os nós pelos quais um jogo lê o pad: o `hidraw` e os `event` irmãos dele."""
    from hefesto_dualsense4unix.integrations import no_do_vpad

    gadget = pad._gadget
    if gadget is not None:
        if not gadget.hidraw:
            return []
        hidraw: str | None = os.path.join(no_do_vpad.RAIZ_DEV, os.path.basename(gadget.hidraw))
        nos: list[str] = [hidraw] if hidraw else []
    else:
        no = no_do_vpad.resolver_no_do_vpad(uniq=pad.mac, nome=pad.name)
        hidraw = no.get("hidraw")
        nos = [n for n in (hidraw, no.get("evdev")) if isinstance(n, str) and n]
    if isinstance(hidraw, str) and hidraw:
        sysfs = os.path.join(os.path.dirname(no_do_vpad.RAIZ_CLASS_INPUT), "hidraw",
                             os.path.basename(hidraw), "device", "input")
        with contextlib.suppress(OSError):
            for entrada in sorted(os.listdir(sysfs)):
                with contextlib.suppress(OSError):
                    nos.extend(
                        os.path.join(no_do_vpad.RAIZ_DEV_INPUT, filho)
                        for filho in sorted(os.listdir(os.path.join(sysfs, entrada)))
                        if filho.startswith("event")
                    )
    return [n for n in dict.fromkeys(nos) if os.path.exists(n)]


def _estado_do_processo(raiz_proc: str, pid: str) -> str:
    """A letra do estado em `/proc/<pid>/stat`, ou `X` quando o processo sumiu."""
    try:
        with open(os.path.join(raiz_proc, pid, "stat"), encoding="utf-8",
                  errors="replace") as arquivo:
            stat = arquivo.read()
    except OSError:
        return "X"
    campos = stat.rpartition(")")[2].split()
    return campos[0] if campos else "X"


def _o_leitor_e_jogo(raiz: str, pid: str, eu: str) -> tuple[bool, str]:
    """O leitor é jogo pelo `quem_o_jogo_le.conta_como_jogo`, e o nome dele."""
    from hefesto_dualsense4unix.integrations.quem_o_jogo_le import conta_como_jogo

    def _ler(arquivo: str) -> str:
        try:
            with open(os.path.join(raiz, pid, arquivo), "rb") as fonte:
                bruto = fonte.read()
        except OSError:
            return ""
        return bruto.replace(b"\0", b" ").decode("utf-8", "replace").strip()

    nome = _ler("comm")
    return (
        conta_como_jogo(nome, _ler("cmdline"), pid=int(pid), meu_pid=int(eu), raiz_proc=raiz),
        nome,
    )


def o_jogo_le_os_nos(
    nos: list[str],
    *,
    raiz_proc: str | None = None,
    meu_pid: int | None = None,
    orcamento_s: float = 0.5,
    autor_fora_do_jogo: bool = False,
) -> tuple[bool | None, str]:
    """`(True, …)` com um jogo lendo, `(False, motivo)` sem nenhum e `(None, motivo)` sem saber.

    Leitor é o processo, fora o daemon, com um descritor num dos `nos` (casado pelo alvo do
    link, sem abrir o nó); o zumbi, o parado e o que sumiu (`Z`, `T`, `X`) não leem. Jogo é o
    leitor que `conta_como_jogo` aceita: a Steam, o teclado da tela e o Hefesto não são. Só
    eles lendo é `False`, ou `None` com `autor_fora_do_jogo` (o motor que nenhum jogo segurou
    é da Steam, que manda a parada). O orçamento estourado é «não sei», nunca «ninguém», e o
    processo sem descritores legíveis entra no motivo pela conta.
    """
    raiz = RAIZ_DO_PROC if raiz_proc is None else raiz_proc
    eu = str(os.getpid() if meu_pid is None else meu_pid)
    alvos = {caminho for no in nos for caminho in (no, os.path.realpath(no))}
    if not alvos:
        return None, "o pad sem nó"
    try:
        pids = [p for p in os.listdir(raiz) if p.isdigit() and p != eu]
    except OSError as exc:
        return None, f"o /proc ilegível: {exc}"
    prazo = time.monotonic() + orcamento_s
    parados: list[str] = []
    fora_do_jogo: list[str] = []
    ilegiveis = 0
    for pid in pids:
        fd_dir = os.path.join(raiz, pid, "fd")
        try:
            descritores = os.listdir(fd_dir)
        except OSError:
            ilegiveis += 1
            continue
        for fd in descritores:
            if time.monotonic() > prazo:
                return None, "a varredura estourou o orçamento"
            try:
                alvo = os.readlink(os.path.join(fd_dir, fd))
            except OSError:
                alvo = ""
            if alvo not in alvos:
                continue
            estado = _estado_do_processo(raiz, pid)
            if estado in _ESTADOS_SEM_LEITOR:
                parados.append(f"{pid}:{estado}")
                break
            e_jogo, nome = _o_leitor_e_jogo(raiz, pid, eu)
            if e_jogo:
                return True, f"o pid {pid} lê ({estado})"
            fora_do_jogo.append(f"{nome or '?'}:{pid}")
            break
    sem_leitura = f" ({ilegiveis} processos sem leitura)" if ilegiveis else ""
    if fora_do_jogo:
        motivo = "só quem não é jogo lê: " + ", ".join(fora_do_jogo) + sem_leitura
        return (None if autor_fora_do_jogo else False), motivo
    if parados:
        return False, "só leitores parados ou zumbis: " + ", ".join(parados) + sem_leitura
    return False, "nenhum leitor" + sem_leitura


def _consultar_o_leitor_do_pad(pad: UhidDualSense) -> tuple[bool | None, str]:
    return o_jogo_le_os_nos(_nos_do_pad(pad), autor_fora_do_jogo=not pad._jogo_no_motor)


CONSULTAR_O_LEITOR: Callable[[UhidDualSense], tuple[bool | None, str]] = (
    _consultar_o_leitor_do_pad
)
JOGO_ABERTO: Callable[[], bool] = _ha_jogo_aberto
APARELHO_PRESENTE: Callable[[str], bool] = pad_usb.aparelho_presente
CONTRATO_QUE_FALTA: Callable[[], list[str]] = system_check.contrato_do_pad_em_usb
QUIRK_DO_PAR: Callable[[tuple[int, int]], bool] = pad_usb.o_par_tem_a_quirk_que_atrasa


@dataclass
class _Estacionado:
    """Um gadget que espera o jogo fechar, e desde quando o aparelho dele está aqui."""

    gadget: _GadgetDoPad
    aqui_desde: float | None = None


class _GadgetsEstacionados:
    """O gadget do aparelho que caiu espera o jogo fechar, e o aparelho que volta o retoma.

    Sem jogo, ele desce. Com jogo, o fantasma se decide pela adoção
    (:meth:`a_adocao_decidiu`, chamada pela fábrica do pad): o pad que nasce sem
    retomá-lo o derruba. Só o aparelho que está aqui sem adoção (a emulação
    desligada) desce pelo prazo, contado da volta dele. O porquê está em
    ``docs/research/o-porque-dos-modulos.md`` (o gadget estacionado).
    """

    def __init__(self) -> None:
        self._trava = threading.Lock()
        self._por_aparelho: dict[str, _Estacionado] = {}
        self._vigia: threading.Thread | None = None

    def estacionar(self, identidade: str, gadget: _GadgetDoPad) -> None:
        chave = pad_usb._so_hex(identidade)
        with self._trava:
            antigo = self._por_aparelho.pop(chave, None)
            self._por_aparelho[chave] = _Estacionado(gadget)
            if self._vigia is None or not self._vigia.is_alive():
                self._vigia = threading.Thread(
                    target=self._vigiar, name="hefesto-pad-usb-estacionados", daemon=True
                )
                self._vigia.start()
        if antigo is not None and antigo.gadget is not gadget:
            antigo.gadget.desmontar()

    def retomar(
        self, identidade: str | None, par: tuple[int, int] | None = None, dono: object = None
    ) -> _GadgetDoPad | None:
        """O gadget estacionado do aparelho, se ele veste ``par`` (None = qualquer).

        O de outra roupa desce na hora: o pad que volta vestido de outro par
        pede o gadget dele, e o serial do aparelho tem de estar livre.
        """
        if not identidade:
            return None
        with self._trava:
            achado = self._por_aparelho.pop(pad_usb._so_hex(identidade), None)
        if achado is None:
            return None
        if par is not None and achado.gadget.par != par:
            logger.info("pad_usb_estacionado_desce", gadget=achado.gadget.gadget,
                        motivo="outra_roupa")
            _DESCIDA_AO_BROKER.descer(achado.gadget, dono)
            return None
        return achado.gadget

    def quantos(self) -> int:
        with self._trava:
            return len(self._por_aparelho)

    def a_adocao_decidiu(self, identidade: str | None) -> bool:
        """O pad do aparelho nasceu e não retomou o gadget: o estacionado é fantasma.

        True = desceu. O pad que retomou já o tirou daqui, e então nada muda.
        """
        chave = pad_usb._so_hex(identidade or "")
        if not chave:
            return False
        with self._trava:
            achado = self._por_aparelho.pop(chave, None)
        if achado is None:
            return False
        logger.info("pad_usb_estacionado_desce", gadget=achado.gadget.gadget,
                    motivo="a_adocao_nao_o_retomou")
        achado.gadget.desmontar()
        return True

    def varrer(self, agora: float | None = None) -> int:
        """Sem jogo, todo gadget estacionado desce; com jogo, só o fantasma sem adoção.

        O fantasma é o do aparelho que está AQUI há `_GADGET_RETOMA_S`, contados
        da primeira varredura que o viu de volta, sem que adoção nenhuma o
        tenha decidido. O que sai de novo zera a conta. Devolve quantos desceram.
        """
        with self._trava:
            if not self._por_aparelho:
                return 0
        if JOGO_ABERTO():
            momento = time.monotonic() if agora is None else agora
            with self._trava:
                chaves = list(self._por_aparelho)
            aqui = {chave: APARELHO_PRESENTE(chave) for chave in chaves}
            descem = []
            with self._trava:
                for chave, presente in aqui.items():
                    vaga = self._por_aparelho.get(chave)
                    if vaga is None:
                        continue
                    if not presente:
                        vaga.aqui_desde = None
                        continue
                    if vaga.aqui_desde is None:
                        vaga.aqui_desde = momento
                    if momento - vaga.aqui_desde >= _GADGET_RETOMA_S:
                        descem.append(self._por_aparelho.pop(chave).gadget)
        else:
            with self._trava:
                descem = [vaga.gadget for vaga in self._por_aparelho.values()]
                self._por_aparelho.clear()
        for gadget in descem:
            logger.info("pad_usb_estacionado_desce", gadget=gadget.gadget)
            gadget.desmontar()
        return len(descem)

    def _vigiar(self) -> None:
        while True:
            time.sleep(_GADGET_VARRE_S)
            self.varrer()
            with self._trava:
                if not self._por_aparelho:
                    self._vigia = None
                    return


_GADGETS_ESTACIONADOS = _GadgetsEstacionados()


def o_pad_do_aparelho_nasceu(identidade: str | None) -> bool:
    """A adoção decidiu: o estacionado que o pad novo não retomou desce. True = desceu."""
    return _GADGETS_ESTACIONADOS.a_adocao_decidiu(identidade)


_CONTRATOS_JA_AVISADOS: set[tuple[str, ...]] = set()


def _avisar_o_contrato_que_falta(faltam: list[str]) -> None:
    """Uma linha por conjunto de contratos: o pad nasce uhid, e o log diz por quê."""
    chave = tuple(faltam)
    if chave in _CONTRATOS_JA_AVISADOS:
        return
    _CONTRATOS_JA_AVISADOS.add(chave)
    logger.warning("pad_usb_sem_contrato_fica_o_uhid", contratos=list(faltam))


def _avisar_o_f_hid_sem_marca() -> None:
    """Uma linha só: o pad sobe no ``usb_f_hid`` sem todas as marcas, mais lento no Proton."""
    if _F_HID_SEM_MARCA_AVISADO:
        return
    _F_HID_SEM_MARCA_AVISADO.append(True)
    logger.warning(
        "pad_usb_f_hid_de_fabrica",
        faltam=list(pad_usb.marcas_do_f_hid_que_faltaram() or ()),
        efeito="o jogo no Proton espera 5 s por pedido de feature",
        cura=f"{como_atualizar_esta_instalacao()} (o hefesto-usb-f-hid pelo DKMS)",
    )


_F_HID_SEM_MARCA_AVISADO: list[bool] = []


def _retomar_o_estacionado(pad: UhidDualSense) -> _GadgetDoPad | None:
    """O estacionado do aparelho sai da vaga antes de o endereço ser escolhido.

    Devolve o da mesma roupa (o :func:`_o_pad_em_usb` o usa); o de outra roupa desce pela
    fila na hora, e o kernel o tira depois, o que a conferência do endereço espera. O pad
    que volta ao uhid (`_sem_gadget`) não retoma nada.
    """
    if pad._sem_gadget or pad.blueprint is None:
        return None
    return _GADGETS_ESTACIONADOS.retomar(pad.identity, (DUALSENSE_VENDOR, pad.product), pad)


def _enderecos_no_kernel() -> frozenset[str]:
    """Os `HID_UNIQ` (minúsculos) dos HID ligados a um driver agora.

    Só o HID com driver está na lista do `hid_playstation`: o recusado guarda o
    endereço no `uevent` sem driver e não recusa ninguém.
    """
    base = Path(o_cabo_em_espera.RAIZ_DO_BARRAMENTO_HID)
    try:
        pastas = sorted(base.iterdir())
    except OSError:
        return frozenset()
    achados: set[str] = set()
    for pasta in pastas:
        if not (pasta / "driver").exists():
            continue
        uniq = o_cabo_em_espera._uniq_do_hid(pasta)
        if uniq:
            achados.add(uniq.lower())
    return frozenset(achados)


def _esperar_o_kernel_soltar_o_endereco(
    pad: UhidDualSense, esperar_s: float, retomado: _GadgetDoPad | None = None
) -> bool:
    """O pad só veste o endereço que o kernel já soltou. True = o endereço mudou.

    O gadget que desceu segue no kernel, com o endereço dele na lista do
    `hid_playstation`, até o aparelho USB sair do hub; o uhid novo com o mesmo
    endereço é recusado (`-EEXIST`). Espera até ``esperar_s`` (zero no tique do
    `pump_ff`) a saída do gêmeo; passado o prazo, o espelho entrega o próximo endereço
    do aparelho. O gadget que o pad vai usar (retomado ou na mão) é dele, não gêmeo.
    """
    if retomado is not None or pad._gadget_na_mao is not None:
        return False
    mac = pad.mac.lower()
    no_kernel = _enderecos_no_kernel()
    if mac not in no_kernel:
        return False
    comeco = time.monotonic()
    while mac in no_kernel and time.monotonic() - comeco < esperar_s:
        time.sleep(_O_KERNEL_PASSO_S)
        no_kernel = _enderecos_no_kernel()
    esperou_ms = round((time.monotonic() - comeco) * 1000)
    if mac not in no_kernel:
        logger.info("vpad_esperou_o_kernel_soltar_o_endereco", player=pad.player,
                    mac=mac, esperou_ms=esperou_ms)
        return False
    novo = _MACS_DOS_VPADS_VIVOS.trocar(pad, no_kernel)
    logger.warning("vpad_endereco_ainda_no_kernel_veste_o_proximo", player=pad.player,
                   pedido=mac, vestido=novo, esperou_ms=esperou_ms)
    return novo != mac


def _o_pad_em_usb(
    pad: UhidDualSense, features: dict[int, bytes], retomado: _GadgetDoPad | None = None
) -> bool:
    """O pad nasce no gadget? False = segue o uhid de sempre, intacto.

    ``retomado`` é o estacionado da mesma roupa que o `_criar_o_device` já tirou da vaga.
    """
    if pad._sem_gadget or pad.blueprint is None:
        return False
    gadget = retomado or _GADGETS_ESTACIONADOS.retomar(
        pad.identity, (DUALSENSE_VENDOR, pad.product), pad
    )
    if gadget is None:
        gadget, pad._gadget_na_mao = pad._gadget_na_mao, None
    if gadget is None:
        gadget = _pedir_o_gadget(pad)
        if gadget is None:
            return False
    if pad_usb.medir_a_marca_do_f_hid() is False:
        _avisar_o_f_hid_sem_marca()
    try:
        for report_id in _FEATURES_DO_PROBE:
            if report_id in features:
                pad_usb.escrever_get_report(gadget.fd, report_id, features[report_id])
    except (OSError, ValueError) as exc:
        if getattr(exc, "errno", None) == errno.ENOTTY:
            pad_usb.anotar_contrato_que_faltou(pad_usb.CONTRATO_DO_IOCTL)
        logger.warning("pad_usb_features_recusadas_fica_o_uhid", err=str(exc),
                       player=pad.player)
        pad_usb.anotar_sem_porta(pad.identity or "", "features_recusadas")
        _DESCIDA_AO_BROKER.descer(gadget, pad)
        return False
    prazo_s = _GADGET_ENUMERA_S
    if gadget.interface is None:
        prazo_s *= 1 + _entrar_na_fila(gadget.serial)
    gadget.a_caminho_s = prazo_s + (_GADGET_A_CAMINHO_S - _GADGET_ENUMERA_S)
    with pad._lock:
        pad._features = features
        pad._fd = gadget.fd
        pad._gadget = gadget
        pad._gadget_prazo = pad.time_fn() + prazo_s
    if gadget.interface is None:
        pad_usb.anotar_gadget_a_caminho(gadget.serial, gadget.identidade, gadget.a_caminho_s)
    pad._iniciar_o_fio_do_uhid(gadget.fd)
    _marcar_o_gadget_no_deposito(pad, gadget)
    logger.info("pad_usb_montado", gadget=gadget.gadget, mac=pad.mac, player=pad.player)
    _vigiar_a_enumeracao(pad)
    return True


def _nome_do_gadget_no_deposito(serial: str) -> str:
    """O ``FDNAME`` da marca do gadget no depósito do systemd: o serial dele."""
    return sd_notify.nome_no_deposito("hefesto-gadget", serial)


def _marcar_o_gadget_no_deposito(pad: UhidDualSense, gadget: _GadgetDoPad) -> None:
    """Deixa no depósito do systemd a marca de que este serviço tem o gadget de ``serial``.

    A marca é um `eventfd` vazio: o gadget mora no broker, e a marca só diz ao serviço que
    volta (a queda, o reinício) que o gadget que o broker segura na graça é dele
    (:func:`_o_gadget_da_graca`). OS-PADS-VIRTUAIS-SOBREVIVEM-A-QUEDA-DO-SERVICO-01.
    """
    nome = _nome_do_gadget_no_deposito(gadget.serial)
    if sd_notify.no_deposito(nome):
        pad.__dict__["_gadget_no_deposito"] = nome
        return
    try:
        marca = os.eventfd(0, os.EFD_CLOEXEC)
    except OSError as exc:
        logger.info("pad_usb_marca_sem_eventfd", err=str(exc), player=pad.player)
        return
    try:
        if sd_notify.guardar_descritor(marca, nome):
            pad.__dict__["_gadget_no_deposito"] = nome
    finally:
        os.close(marca)


def _o_gadget_da_graca(pad: UhidDualSense) -> _GadgetDoPad | None:
    """O gadget que o serviço anterior tinha, pedido ao broker antes da espera pelo endereço.

    Com a marca do serial no depósito (:func:`_marcar_o_gadget_no_deposito`), o endereço que
    o kernel ainda guarda é o do gadget que o broker segura na graça, e não o de um gêmeo:
    esperar por ele e vestir o próximo endereço mudaria o serial, e o jogo veria outro
    controle. O broker devolve o mesmo gadget (``herdado``). None = sem marca, e o pad segue
    como sempre. OS-PADS-VIRTUAIS-SOBREVIVEM-A-QUEDA-DO-SERVICO-01.
    """
    if pad._sem_gadget or pad.blueprint is None or pad._gadget_na_mao is not None:
        return None
    if len(pad_usb._so_hex(pad.mac)) != 12:
        return None
    nome, mac_da_marca = _a_marca_do_jogador(pad)
    if nome is None:
        return None
    marca = sd_notify.tomar_herdado(nome)
    if marca is None:
        return None
    with contextlib.suppress(OSError):
        os.close(marca)
    mac_de_antes = pad.mac
    if mac_da_marca != mac_de_antes.lower() and not _MACS_DOS_VPADS_VIVOS.vestir_este(
            pad, mac_da_marca):
        sd_notify.soltar_descritor(nome)
        return None
    pedido = _o_pedido_do_gadget(pad)
    gadget = (
        _a_resposta_do_broker(pad, pedido[0], _pedir_na_vez(PEDIR_O_PAD_USB, pedido))
        if pedido is not None else None
    )
    if gadget is None:
        sd_notify.soltar_descritor(nome)
        _MACS_DOS_VPADS_VIVOS.vestir_este(pad, mac_de_antes)
        return None
    logger.info("pad_usb_volta_da_graca", gadget=gadget.gadget, player=pad.player,
                veste_o_mac_da_marca=mac_da_marca != mac_de_antes.lower())
    return gadget


def _a_marca_do_jogador(pad: UhidDualSense) -> tuple[str | None, str]:
    """A marca herdada do gadget deste jogador e o MAC do serial da marca; a do MAC de agora vence.

    O serial do gadget leva o MAC que o pad vestia quando o gadget nasceu, e o pad pode ter se
    ancorado noutro aparelho depois (a identidade lembrada no boot, o aparelho que chegou): o
    serviço que volta nasce com a identidade nova e outro MAC, e só o número do jogador no
    serial acha a marca. O-PAD-VOLTA-DA-GRACA-PELA-MARCA-DO-JOGADOR-01.
    """
    exato = _nome_do_gadget_no_deposito(pad_usb.serial_do_pad(pad.mac, pad.player))
    if exato in sd_notify.herdados_com_prefixo(exato):
        return exato, pad.mac.lower()
    prefixo = _nome_do_gadget_no_deposito(f"{pad_usb.SERIAL_PREFIXO}{pad.player:02d}-")
    for nome in sd_notify.herdados_com_prefixo(prefixo):
        mac = _o_mac_do_nome(nome)
        if mac and len(nome) == len(prefixo) + 12:
            return nome, mac
    return None, ""


def _pedir_o_gadget(pad: UhidDualSense) -> _GadgetDoPad | None:
    """O gadget novo do pad, ou None com o motivo anotado (o pad segue no uhid)."""
    pedido = _o_pedido_do_gadget(pad)
    if pedido is None:
        return None
    return _a_resposta_do_broker(pad, pedido[0], _pedir_na_vez(PEDIR_O_PAD_USB, pedido))


def _o_pedido_do_gadget(pad: UhidDualSense) -> tuple[str, bytes, str, tuple[int, int]] | None:
    """Os argumentos do `PEDIR_O_PAD_USB`, ou None com o motivo anotado. Não muda o pad."""
    assert pad.blueprint is not None
    par = (DUALSENSE_VENDOR, pad.product)
    if QUIRK_DO_PAR(par):
        pad_usb.anotar_sem_porta(pad.identity or "", "quirk_do_par")
        logger.info("pad_usb_fica_o_uhid", player=pad.player, motivo="quirk_do_par",
                    par=f"{par[0]:04x}:{par[1]:04x}")
        return None
    if pad_usb.porta_fora(pad.player):
        pad_usb.anotar_sem_porta(pad.identity or "", "porta_fora")
        logger.info("pad_usb_porta_fora", player=pad.player,
                    falhas=pad_usb.FALHAS_ATE_A_PORTA_SAIR)
        return None
    faltam = CONTRATO_QUE_FALTA()
    if faltam:
        _avisar_o_contrato_que_falta(faltam)
        pad_usb.anotar_sem_porta(pad.identity or "", "sem_contrato:" + "+".join(faltam))
        return None
    try:
        serial = pad_usb.serial_do_pad(pad.mac, pad.player)
    except ValueError:
        pad_usb.anotar_sem_porta(pad.identity or "", "sem_serial")
        return None
    return serial, bytes(pad.blueprint["descriptor"]), pad.identity or "", par


def _a_resposta_do_broker(
    pad: UhidDualSense, serial: str, gadget: _GadgetDoPad | None
) -> _GadgetDoPad | None:
    """O pad lê a resposta do pedido: o gadget, ou a recusa.

    A recusa do broker por falta de sessão (:data:`_RECUSA_DA_SESSAO`) arma a
    nova tentativa do gadget que caiu, sem jogo aberto, a cada `_GADGET_VARRE_S`:
    o pad que nasceu antes do login ganha a porta dele quando a sessão abre.
    """
    if gadget is not None:
        pad._serial_da_recusa = None
        return gadget
    pad._serial_da_recusa = serial
    with _TRAVA_DAS_RECUSAS:
        recusa = _RECUSAS_DO_BROKER.get(serial)
    if recusa in _RECUSA_DA_SESSAO:
        pad._gadget_outra_vez = True
        pad._gadget_outra_vez_em = pad.time_fn() + _GADGET_VARRE_S
    return None


def _vigiar_a_enumeracao(pad: UhidDualSense) -> None:
    """O `hidraw` do gadget nasceu do lado do jogo? Então o bind aconteceu."""
    gadget = pad._gadget
    if gadget is None or pad._started:
        return
    achado = gadget.hidraw and gadget.interface and (gadget.hidraw, gadget.interface)
    if not achado:
        achado = HIDRAW_DO_GADGET(gadget.serial)
    if not achado:
        prazo = pad._gadget_prazo
        if prazo is not None and pad.time_fn() >= prazo:
            _sair_da_fila(gadget.serial)
            pad._gadget_falhou = True
            pad_usb.anotar_sem_porta(
                pad.identity or gadget.identidade, "nao_enumerou"
            )
        return
    _sair_da_fila(gadget.serial)
    pad_usb.porta_enumerou(pad.player)
    with _TRAVA_DA_ANCORA:
        gadget.hidraw, gadget.interface = achado
        _registrar_a_ancora(gadget)
        if not gadget.identidade:
            pad_usb.encurtar_a_caminho(gadget.serial, _GADGET_SEM_DONO_S)
    with pad._a_trava_da_saida():
        pad._handle_event(struct.pack("<I", UHID_START))
        pad._handle_event(struct.pack("<I", UHID_OPEN))
    logger.info("pad_usb_enumerou", gadget=gadget.gadget, hidraw=gadget.hidraw,
                player=pad.player)


def _registrar_a_ancora(gadget: _GadgetDoPad) -> None:
    """Gadget enumerado e com dono: o som do aparelho se ancora nele. Sob a trava."""
    if gadget.interface and gadget.identidade:
        pad_usb.registrar_gadget(gadget.identidade, gadget.interface)
        pad_usb.gadget_chegou(gadget.serial)


def _ancorar_o_gadget(gadget: _GadgetDoPad, identidade: str) -> bool:
    """O gadget passa a ser do aparelho ``identidade``. True = o dono mudou.

    A identidade que chega depois da montagem (o P1 que subiu com o
    ``primary_uniq`` vazio) ou que muda (o posto de P1 passou a outro controle)
    leva a âncora junto: o registro velho sai só se ainda for deste gadget, e o
    novo entra já, ou na enumeração, se ainda não veio.
    """
    with _TRAVA_DA_ANCORA:
        antiga = gadget.identidade
        if pad_usb._so_hex(antiga) == pad_usb._so_hex(identidade):
            return False
        if antiga and gadget.interface:
            pad_usb.esquecer_gadget(antiga, gadget.interface)
        gadget.identidade = identidade
        if gadget.interface:
            _registrar_a_ancora(gadget)
        else:
            pad_usb.anotar_gadget_a_caminho(gadget.serial, identidade, gadget.a_caminho_s)
    return True


def _drenar_o_gadget(pad: UhidDualSense, fd: int, eventos: int) -> bool:
    """Atende o `/dev/hidgN`: o GET_REPORT pendente e o output do jogo.

    True = a leitura falhou, e o fio espera `_GADGET_VIGIA_S` antes do `poll`
    seguinte: o `poll` de um gadget que caiu responde na hora, e em 12/10/2026
    o laço sem espera deu 22.155 linhas `pad_usb_leitura_falhou` em um segundo.
    """
    import select

    if eventos & select.POLLPRI:
        try:
            report_id = pad_usb.ler_o_id_do_get_report(fd)
            dados = pad._features.get(report_id)
            if dados is None:
                pad_usb.recusar_get_report(fd, report_id)
            else:
                pad_usb.escrever_get_report(fd, report_id, dados)
        except (OSError, ValueError) as exc:
            logger.debug("pad_usb_get_report_falhou", err=str(exc), player=pad.player)
    if not eventos & select.POLLIN:
        return False
    gadget = pad._gadget
    for _ in range(_MAX_EVENTS_PER_PUMP):
        try:
            report = os.read(fd, _GADGET_LEITURA)
        except OSError as exc:
            if exc.errno in (errno.EAGAIN, errno.EBADF) or gadget is None:
                _fechar_a_rajada(pad, gadget)
                return False
            if pad._gadget_caiu:
                return True
            gadget.leituras_falhas += 1
            gadget.leitura_erro = str(exc)
            agora = time.monotonic()
            if gadget.leituras_falhas == 1:
                gadget.leitura_falhou_desde = agora
            elif agora - gadget.leitura_falhou_desde >= _GADGET_RAJADA_LONGA_S:
                _fechar_a_rajada(pad, gadget)
            if pad._started:
                _o_gadget_caiu(pad, gadget, gadget.leituras_falhas)
            if pad._gadget_caiu:
                if gadget.leituras_falhas > 1 or exc.errno != errno.ENOMEM:
                    _fechar_a_rajada(pad, gadget)
                gadget.leituras_falhas = 0
            return True
        _fechar_a_rajada(pad, gadget)
        if not report:
            return False
        if report[0] != _OUTPUT_REPORT_USB:
            continue
        evento = (
            struct.pack("<I", UHID_OUTPUT)
            + report.ljust(HID_MAX_DESCRIPTOR_SIZE, b"\0")[:HID_MAX_DESCRIPTOR_SIZE]
            + struct.pack("<HB", len(report), 1)
        )
        with pad._a_trava_da_saida():
            pad._handle_event(evento)
    return False


def _fechar_a_rajada(pad: UhidDualSense, gadget: _GadgetDoPad | None) -> None:
    """A rajada de leituras que falharam terminou: uma linha, com a contagem."""
    if gadget is None or not gadget.leituras_falhas:
        return
    logger.warning("pad_usb_leitura_falhou", err=gadget.leitura_erro,
                   vezes=gadget.leituras_falhas, player=pad.player)
    gadget.leituras_falhas = 0


def _fio_do_gadget(pad: UhidDualSense) -> Callable[[int, int, threading.Event], None]:
    """O laço do fio quando o fd é o `/dev/hidgN` (o par do `_atender_o_uhid`)."""
    import select

    def atender(fd: int, despertador: int, pare: threading.Event) -> None:
        sondador = select.poll()
        sondador.register(fd, select.POLLIN | select.POLLPRI)
        sondador.register(despertador, select.POLLIN)
        while not pare.is_set():
            espera = _GADGET_VIGIA_S if not pad._started or pad._last_body is None else (
                _UHID_FIO_ACORDA_S
            )
            gadget = pad._gadget
            com_fila = gadget is not None and bool(gadget.fila)
            try:
                sondador.modify(
                    fd, select.POLLIN | select.POLLPRI | (select.POLLOUT if com_fila else 0)
                )
                prontos = dict(sondador.poll(int(espera * 1000)))
            except (OSError, ValueError) as exc:
                logger.warning("pad_usb_fio_saiu", err=str(exc), player=pad.player)
                return
            if pare.is_set():
                return
            if despertador in prontos:
                with contextlib.suppress(OSError):
                    os.read(despertador, 64)
            if gadget is not None and prontos.get(fd, 0) & select.POLLOUT:
                with pad._lock:
                    _escoar_a_fila(pad, gadget, fd)
            if not pad._started:
                _vigiar_a_enumeracao(pad)
            elif pad._last_body is None:
                with pad._a_trava_da_saida():
                    pad._emit_if_changed(from_reader=True)
            if fd in prontos:
                try:
                    falhou = _drenar_o_gadget(pad, fd, prontos[fd])
                except Exception as exc:
                    logger.warning("pad_usb_evento_falhou", err=str(exc), player=pad.player)
                    falhou = False
                if falhou:
                    pare.wait(_GADGET_VIGIA_S)
            if pad._gadget_caiu:
                return

    def atender_e_fechar(fd: int, despertador: int, pare: threading.Event) -> None:
        try:
            atender(fd, despertador, pare)
        finally:
            _fechar_a_rajada(pad, pad._gadget)

    return atender_e_fechar


def _o_fio_do_gadget_ainda_sai(pad: UhidDualSense) -> bool:
    """Acorda o fio do gadget que caiu e diz se ainda não saiu: com a trava da entrada na mão,
    espera só ``_FIO_NO_TIQUE_S``; vencido ``_UHID_FIO_ACORDA_S + 0.5``, desce sem ele."""
    fio = pad._fio_do_uhid
    if fio is None or fio is threading.current_thread() or not fio.is_alive():
        pad.__dict__.pop("_fio_acordado_em", None)
        return False
    agora = time.monotonic()
    desde = pad.__dict__.setdefault("_fio_acordado_em", agora)
    if desde == agora:
        pad._acordar_o_fio_do_uhid()
        fio.join(timeout=_FIO_NO_TIQUE_S)
        if not fio.is_alive():
            pad.__dict__.pop("_fio_acordado_em", None)
            return False
        return True
    if agora - desde < _UHID_FIO_ACORDA_S + 0.5:
        return True
    pad.__dict__.pop("_fio_acordado_em", None)
    pad._parar_o_fio_do_uhid(espera_s=0.0)
    return False


def _descer_ao_uhid(pad: UhidDualSense) -> None:
    """O pad cujo gadget caiu (ou não enumerou) renasce no uhid; a descida se cronometra."""
    comeco = time.monotonic()
    motivo = "nao_enumerou" if pad._gadget_falhou else "caiu"
    falhas = pad_usb.anotar_falha_da_porta(pad.player) if pad._gadget_falhou else 0
    outra_vez = falhas < pad_usb.FALHAS_ATE_A_PORTA_SAIR
    pad._destruir_o_device()
    pad._sem_gadget = True
    pad._criar_o_device()
    pad._gadget_outra_vez = outra_vez
    pad._gadget_outra_vez_em = pad.time_fn() + _GADGET_VARRE_S
    ms = round((time.monotonic() - comeco) * 1000, 1)
    if motivo == "nao_enumerou":
        logger.warning("pad_usb_nao_enumerou_fica_o_uhid", player=pad.player,
                       prazo_s=_GADGET_ENUMERA_S, ms=ms)
        if not outra_vez:
            logger.warning("pad_usb_porta_fora", player=pad.player, falhas=falhas)
    logger.info("pad_usb_desceu_ao_uhid", player=pad.player, motivo=motivo, ms=ms)
    if ms > _QUEDA_LENTA_MS:
        CONTAGEM["queda_lenta"] += 1


def _bombear_o_gadget(pad: UhidDualSense) -> None:
    """O `pump_ff` do gadget: o mesmo serviço, e a volta ao uhid se caiu ou não enumerou."""
    import select

    if pad._gadget_caiu or pad._gadget_falhou:
        if not _o_fio_do_gadget_ainda_sai(pad):
            _descer_ao_uhid(pad)
        return
    fd = pad._fd
    if fd is None:
        return
    with pad._a_trava_da_saida():
        pad._entregar_o_pendente()
        pad._flush_replicas()
        pad._soltar_o_rumble_do_jogo_morto()
        fio = pad._fio_do_uhid
        if fio is not None and fio.is_alive():
            return
        gadget = pad._gadget
        if gadget is not None and gadget.fila:
            with pad._lock:
                _escoar_a_fila(pad, gadget, fd)
        _vigiar_a_enumeracao(pad)
        _drenar_o_gadget(pad, fd, select.POLLIN | select.POLLPRI)


def _enviar_pelo_gadget(pad: UhidDualSense, report: bytes) -> bool:
    """Um input report no `/dev/hidgN`, sem esperar o endpoint; o report novo nunca se recusa.

    O `f_hid` guarda UM em voo por vez: o report que o endpoint ainda não levou espera na
    fila, pela ordem, e o fio do gadget a escoa no `POLLOUT`. O teto é de idade
    (`_GADGET_FILA_IDADE_S`, :func:`_podar_a_fila`): com o host parado, sai o report mais
    velho que o teto, e a rajada do rádio, que o host leva em milissegundos, fica inteira.
    """
    with pad._lock:
        gadget, fd = pad._gadget, pad._fd
        if gadget is None or fd is None or pad._gadget_caiu or pad._gadget_falhou:
            return False
        gadget.fila.append((pad.time_fn(), report))
        if len(gadget.fila) > gadget.maior_fundura:
            gadget.maior_fundura = len(gadget.fila)
        if _escoar_a_fila(pad, gadget, fd):
            return True
        pad._last_body = None
        return False


def _podar_a_fila(pad: UhidDualSense, gadget: _GadgetDoPad) -> None:
    """Tira da frente da fila o report mais velho que `_GADGET_FILA_IDADE_S`.

    O último report fica sempre: é o estado de agora do controle. A primeira poda do
    episódio vira `pad_usb_fila_parada`; o fim dele, `pad_usb_fila_escoou`
    (:func:`_escoar_a_fila`).
    """
    fila = gadget.fila
    agora = pad.time_fn()
    podados = 0
    while len(fila) > 1 and agora - fila[0][0] > _GADGET_FILA_IDADE_S:
        idade = agora - fila.popleft()[0]
        podados += 1
        if idade > gadget.maior_idade_s:
            gadget.maior_idade_s = idade
    if not podados:
        return
    if not gadget.fila_cheia:
        logger.warning("pad_usb_fila_parada", player=pad.player, fila=len(fila) + podados,
                       teto_s=_GADGET_FILA_IDADE_S)
    gadget.fila_cheia += podados
    gadget.descartados += podados


def filas_dos_gadgets() -> list[dict[str, Any]]:
    """A fila de cada pad vivo no gadget, para o `state_full`: a fundura e a idade.

    ``fundura`` e ``idade_ms`` são as de agora (a idade do report mais velho que espera);
    ``maior_fundura`` e ``maior_idade_ms`` são as maiores desde que o gadget subiu, e
    ``descartados`` conta os reports que o teto de idade tirou. Lê sem trava: um número de
    um tique atrás é aceitável, e a trava do pad não se disputa com o laço.
    """
    agora = time.monotonic()
    filas: list[dict[str, Any]] = []
    for pad in _MACS_DOS_VPADS_VIVOS.pads():
        gadget = pad.__dict__.get("_gadget")
        if not isinstance(gadget, _GadgetDoPad):
            continue
        cabeca: tuple[float, bytes] | None = None
        with contextlib.suppress(IndexError):
            cabeca = gadget.fila[0]
        try:
            relogio = pad.time_fn()
        except Exception:
            relogio = agora
        idade = max(0.0, relogio - cabeca[0]) if cabeca is not None else 0.0
        filas.append({
            "player": pad.player,
            "fundura": len(gadget.fila),
            "idade_ms": round(idade * 1000.0, 1),
            "maior_fundura": gadget.maior_fundura,
            "maior_idade_ms": round(max(gadget.maior_idade_s, idade) * 1000.0, 1),
            "descartados": gadget.descartados,
        })
    return sorted(filas, key=lambda f: f["player"] if isinstance(f["player"], int) else 0)


def _escoar_a_fila(pad: UhidDualSense, gadget: _GadgetDoPad, fd: int) -> bool:
    """Escreve a fila do gadget pela ordem até o endpoint encher. False = a escrita falhou."""
    fila = gadget.fila
    _podar_a_fila(pad, gadget)
    while fila:
        try:
            os.write(fd, fila[0][1])
        except BlockingIOError:
            _acordar_o_fio_do_gadget(pad)
            return True
        except OSError as exc:
            fila.clear()
            if pad._started:
                if not gadget.escrita_falhou:
                    logger.warning("pad_usb_escrita_falhou", err=str(exc),
                                   player=pad.player)
                gadget.escrita_falhou += 1
                gadget.falhas_seguidas += 1
                _o_gadget_caiu(pad, gadget)
            return False
        idade = pad.time_fn() - fila.popleft()[0]
        if idade > gadget.maior_idade_s:
            gadget.maior_idade_s = idade
        gadget.falhas_seguidas = 0
    if gadget.fila_cheia:
        logger.info("pad_usb_fila_escoou", player=pad.player, descartados=gadget.fila_cheia)
    gadget.fila_cheia = 0
    return True


def _acordar_o_fio_do_gadget(pad: UhidDualSense) -> None:
    """Um byte no despertador: o fio passa a esperar o `POLLOUT` da fila."""
    despertador: tuple[int, int] | None = pad.__dict__.get("_despertador")
    if despertador is None:
        return
    with contextlib.suppress(OSError):
        os.write(despertador[1], b"f")


def _o_gadget_caiu(
    pad: UhidDualSense, gadget: _GadgetDoPad, falhas: int | None = None
) -> None:
    """A escrita (ou a leitura) falha: o gadget ainda existe do lado do jogo?

    O broker que cai ou reinicia, ou o ``vhci`` que solta a porta, tira o
    gadget de baixo do pad com o ``_started`` ainda True: sem esta pergunta o
    pad ficaria mudo para sempre. Pergunta na primeira falha e a cada
    ``_GADGET_PERGUNTA_A_CADA`` seguidas; sumido o ``hidraw``, o bombeio do
    tique desmonta e o pad renasce no uhid (o contrato não faltou: não se anota).
    ``falhas`` é a contagem de quem pergunta (a leitura tem a própria); sem essa contagem,
    vale a da escrita.
    """
    if falhas is None:
        falhas = gadget.falhas_seguidas
    if pad._gadget_caiu or (falhas - 1) % _GADGET_PERGUNTA_A_CADA:
        return
    if HIDRAW_DO_GADGET(gadget.serial) is None:
        pad._gadget_caiu = True
        if pad._gadget is gadget:
            _largar_o_hidg(gadget)
        logger.warning("pad_usb_caiu_fica_o_uhid", gadget=gadget.gadget, player=pad.player)


def _largar_o_hidg(gadget: _GadgetDoPad) -> None:
    """O gadget que caiu solta o `/dev/hidgN` na hora em que a queda se sabe.

    A função do gadget já saiu (o broker que reinicia desmonta o órfão), e o `hidg` aberto
    é a única coisa que prende o `usb_f_hid`: sem o tique do controle, o pad o segurava até
    o daemon sair, e a troca a quente do install achava o módulo preso sem gadget nenhum.
    O número do fd fica, apontado para o `/dev/null`, e a descida do tique o fecha como
    sempre: quem já leu o número escreve no nada, nunca num arquivo que o reaproveitou.
    """
    nulo = -1
    try:
        nulo = os.open(os.devnull, os.O_RDWR | os.O_CLOEXEC)
        os.dup2(nulo, gadget.fd, inheritable=False)
    except OSError as exc:
        logger.warning("pad_usb_hidg_nao_largou", err=str(exc), gadget=gadget.gadget)
    finally:
        if nulo >= 0:
            os.close(nulo)


def _tentar_o_gadget_outra_vez(pad: UhidDualSense) -> bool:
    """O pad que voltou ao uhid tenta o gadget uma vez de novo, sem jogo aberto.

    A pergunta pelo jogo sai a cada ``_GADGET_VARRE_S``: com o jogo aberto, o
    pad não troca de pele embaixo dele. O pad (o recusado pela sessão e o
    de gadget que caiu ou não enumerou) pede o gadget ANTES de desfazer o uhid,
    num fio fora do tique (`_PedidoAoBroker`): o broker preso não prende o tique
    dos outros. O tique seguinte lê a resposta; sem gadget, o uhid fica intacto.
    True = o device foi refeito.
    """
    pedido = pad._pedido_ao_broker
    if pedido is not None:
        return _ler_o_pedido(pad, pedido)
    agora = pad.time_fn()
    if agora < pad._gadget_outra_vez_em:
        return False
    pad._gadget_outra_vez_em = agora + _GADGET_VARRE_S
    if JOGO_ABERTO():
        return False
    if pad.blueprint is None:
        pad._gadget_outra_vez = False
        return False
    pad._pedido_ao_broker = _PedidoAoBroker(pad, PEDIR_O_PAD_USB)
    return False


def _ler_o_pedido(pad: UhidDualSense, pedido: _PedidoAoBroker) -> bool:
    """O tique lê o pedido em voo: sem resposta ainda, nada; com o gadget, a troca.

    O jogo que abriu com o pedido em voo já desceu o gadget no fio
    (:attr:`_PedidoAoBroker.jogo_abriu`): a tentativa se rearma para a varredura seguinte.
    """
    if not pedido.pronto:
        return False
    pad._pedido_ao_broker = None
    pad._gadget_outra_vez = pedido.jogo_abriu
    if pedido.jogo_abriu:
        return False
    gadget = pedido.tomar()
    if pedido.serial is None:
        return False
    pad._gadget_na_mao = _a_resposta_do_broker(pad, pedido.serial, gadget)
    if pad._gadget_na_mao is None:
        return False
    return _refazer_o_device(pad)


def _refazer_o_device(pad: UhidDualSense) -> bool:
    """Desfaz o uhid e refaz o device, no gadget na mão se houver. True sempre."""
    pad._destruir_o_device()
    pad._sem_gadget = False
    pad._criar_o_device()
    sobra, pad._gadget_na_mao = pad._gadget_na_mao, None
    if sobra is not None:
        _DESCIDA_AO_BROKER.descer(sobra, pad)
    return True


class _PedidoAoBroker:
    """A nova tentativa do pad no uhid, num fio fora do tique de entrada.

    O-PAD-RECUSADO-NAO-PRENDE-O-TIQUE-NEM-ENCHE-O-DIARIO-01 (24/10/2026): o broker
    de pé e preso (aceita e não responde) faz o cliente esperar o ``_TIMEOUT_S``
    dele, 2 s; dentro do `pump_ff`, eram 2 s de tique preso a cada varredura, por
    pad. O fio pergunta; o tique só lê a resposta (:attr:`pronto`, :meth:`tomar`).
    O pedido que o `stop` larga em voo é promessa do pad na fila da descida
    (:meth:`_DescidaAoBroker.prometer`), e o gadget tardio desce por essa fila; o que chega
    com um jogo aberto desce no fio (:attr:`jogo_abriu`).
    """

    def __init__(
        self,
        pad: UhidDualSense,
        pedir: Callable[[str, bytes, str, tuple[int, int]], _GadgetDoPad | None],
    ) -> None:
        self.serial: str | None = None
        self.jogo_abriu = False
        self._gadget: _GadgetDoPad | None = None
        self._largado = False
        self._decidido = False
        self._prometido_a: _DescidaAoBroker | None = None
        self._dono = pad
        self._trava = threading.Lock()
        self._pronto = threading.Event()
        threading.Thread(
            target=self._perguntar, args=(pad, pedir), daemon=True,
            name=f"hefesto-pad-usb-p{pad.player}",
        ).start()

    def _perguntar(
        self,
        pad: UhidDualSense,
        pedir: Callable[[str, bytes, str, tuple[int, int]], _GadgetDoPad | None],
    ) -> None:
        gadget: _GadgetDoPad | None = None
        try:
            argumentos = _o_pedido_do_gadget(pad)
            if argumentos is not None:
                self.serial = argumentos[0]
                gadget = _pedir_na_vez(pedir, argumentos)
            if gadget is not None and JOGO_ABERTO():
                self.jogo_abriu = True
                descer, gadget = gadget, None
                logger.info("pad_usb_espera_o_jogo_fechar", gadget=descer.gadget,
                            player=pad.player)
                descer.desmontar()
        except Exception:  # pragma: no cover
            logger.debug("pad_usb_pedido_de_novo_falhou", player=pad.player, exc_info=True)
        with self._trava:
            largado = self._largado
            self._decidido = True
            if not largado:
                self._gadget = gadget
        try:
            if largado and self.serial is not None:
                _esquecer_a_recusa_do_serial(self.serial)
        finally:
            fila = self._prometido_a
            if largado and fila is not None:
                fila.cumprir(self._dono, self, gadget)
            self._pronto.set()

    @property
    def pronto(self) -> bool:
        return self._pronto.is_set()

    def esperar(self, segundos: float) -> bool:
        """True = o fio terminou em até ``segundos`` (para quem mede)."""
        return self._pronto.wait(segundos)

    def tomar(self) -> _GadgetDoPad | None:
        with self._trava:
            gadget, self._gadget = self._gadget, None
        return gadget

    def largar(self) -> None:
        """O pad parou: o gadget que chegou (ou que chegar) se desmonta.

        O que já chegou desce pela fila da descida, com o pad por dono: o `stop`
        que espera o desce ele mesmo, e o que para no tique não fala com o broker.
        O que ainda não chegou é promessa do pad na fila: desce pela fila quando chegar.
        """
        with self._trava:
            ja_largado, self._largado = self._largado, True
            gadget, self._gadget = self._gadget, None
            if not ja_largado and not self._decidido:
                self._prometido_a = _DESCIDA_AO_BROKER
                self._prometido_a.prometer(self._dono, self)
        if gadget is not None:
            _DESCIDA_AO_BROKER.descer(gadget, self._dono)


_DESCIDA_ESPERA_S = 5.0
_DESCIDA_DO_SERIAL_ESPERA_S = 4 * _DESCIDA_ESPERA_S


class _DesfazerDoPad:
    """O desfazer de um pad na fila da descida: sem serial, sem gadget, só o corpo."""

    serial = ""

    def __init__(self, corpo: Callable[[], None]) -> None:
        self._corpo = corpo

    def _soltar_na_casa(self) -> None:
        pass

    def _devolver_ao_broker(self) -> None:
        try:
            self._corpo()
        except Exception:
            logger.warning("pad_desfazer_falhou", exc_info=True)


class _DescidaAoBroker:
    """A descida do gadget que o tique solta, num fio só, fora do tique de entrada.

    O irmão do :class:`_PedidoAoBroker`: a parte da casa desce na hora
    (:meth:`_GadgetDoPad._soltar_na_casa`), o pad já está no uhid, e a devolução ao broker
    vai à fila de um fio só, na ordem de chegada; nada no tique espera a resposta. A ordem
    que o broker exige se guarda dos dois lados: o `stop` desce o que é do pad antes de
    voltar (:meth:`terminar`), e o pedido novo do mesmo serial espera a descida dele
    (:func:`_pedir_na_vez`): o broker recusa o serial repetido. O pedido que o `stop`
    larga em voo conta como descida do pad até responder (:meth:`prometer`).
    """

    def __init__(self) -> None:
        self._trava = threading.Condition()
        self._fila: collections.deque[tuple[object, Any]] = collections.deque()
        self._prometidas: list[tuple[object, object]] = []
        self._em_voo: tuple[object, Any] | None = None
        self._no_stop: list[tuple[object, Any]] = []
        self._depois: list[tuple[object, Callable[[], None]]] = []
        self._fio: threading.Thread | None = None

    def descer(self, gadget: _GadgetDoPad, dono: object) -> None:
        """Solta o gadget na casa agora e põe a devolução ao broker na fila. Volta na hora."""
        gadget._soltar_na_casa()
        self._enfileirar(dono, gadget)

    def desfazer(self, dono: object, corpo: Callable[[], None]) -> None:
        """O que o desfazer do pad do ``dono`` tem de lento (o `close` do nó, o `join` do
        rumble) vai à fila, na ordem de chegada. Volta na hora."""
        self._enfileirar(dono, _DesfazerDoPad(corpo))

    def _enfileirar(self, dono: object, vez: Any) -> None:
        with self._trava:
            self._fila.append((dono, vez))
            if self._fio is None:
                self._fio = threading.Thread(
                    target=self._rodar, name="hefesto-pad-usb-descida", daemon=True
                )
                self._fio.start()

    def prometer(self, dono: object, pedido: object) -> None:
        """O pedido do ``dono`` largado em voo: pendente até :meth:`cumprir`."""
        with self._trava:
            self._prometidas.append((dono, pedido))

    def cumprir(self, dono: object, pedido: object, gadget: _GadgetDoPad | None) -> None:
        """O fio do pedido largado respondeu: o gadget que trouxe vai à fila antes de a
        promessa sair, e quem espera o ``dono`` nunca o vê sem nada pendente no meio."""
        if gadget is not None:
            self.descer(gadget, dono)
        with self._trava:
            self._prometidas = [vez for vez in self._prometidas if vez[1] is not pedido]
            self._trava.notify_all()
        self._cumprir(dono)

    def _prometeu(self, dono: object) -> bool:
        """O ``dono`` tem pedido largado em voo? Sob a trava."""
        return any(vez[0] is dono for vez in self._prometidas)

    def _rodar(self) -> None:
        while True:
            with self._trava:
                if not self._fila:
                    self._fio = None
                    self._trava.notify_all()
                    return
                vez = self._em_voo = self._fila.popleft()
            try:
                vez[1]._devolver_ao_broker()
            finally:
                with self._trava:
                    self._em_voo = None
                    self._trava.notify_all()
                self._cumprir(vez[0])

    def soltar(self, dono: object, depois: Callable[[], None]) -> None:
        """O `stop` que não espera (:func:`parar_fora_do_tique`): o do ``dono`` desce no
        fio, e ``depois`` roda quando a última descida dele terminar (já, se não há)."""
        with self._trava:
            if self._prometeu(dono) or any(vez[0] is dono for vez in self._pendentes()):
                self._depois.append((dono, depois))
                return
        depois()

    def _cumprir(self, dono: object) -> None:
        """Roda o ``depois`` do ``dono`` sem descida pendente, e só então o tira da lista:
        quem espera o aparelho, ou a fila inteira, o encontra feito."""
        with self._trava:
            if self._prometeu(dono) or any(vez[0] is dono for vez in self._pendentes()):
                return
            prontos = [item for item in self._depois if item[0] is dono]
        if not prontos:
            return
        for _quem, depois in prontos:
            try:
                depois()
            except Exception:  # pragma: no cover
                logger.debug("pad_usb_descida_depois_falhou", exc_info=True)
        with self._trava:
            self._depois = [item for item in self._depois
                            if all(item is not feito for feito in prontos)]
            self._trava.notify_all()

    def esperar_o_aparelho(self, pad: object, segundos: float) -> bool:
        """O pad novo espera a descida do pad do MESMO aparelho que parou.

        O gadget dele segue no kernel com o MAC do aparelho até o aparelho USB sair do
        hub, e o `hid_playstation` recusa o MAC repetido. A resposta do broker não é essa
        saída: o broker só espera a fila daqui, e quem confere o que o kernel tem é
        :func:`_esperar_o_kernel_soltar_o_endereco`. Esta espera conta o MAC que ainda não
        voltou, a descida pendente e o pedido largado em voo, cujo gadget ainda pode
        chegar. True = nenhum, em até ``segundos``.
        """
        identidade = pad_usb._so_hex(getattr(pad, "identity", None) or "")
        if not identidade:
            return True

        def livre() -> bool:
            donos = [quem for quem, _ in self._depois]
            donos += [quem for quem, _ in self._prometidas]
            donos += [quem for quem, _ in self._pendentes()]
            return not any(
                quem is not pad
                and pad_usb._so_hex(getattr(quem, "identity", None) or "") == identidade
                for quem in donos
            )

        with self._trava:
            if livre():
                return True
            logger.info("vpad_espera_a_descida_do_aparelho", player=getattr(pad, "player", None))
            return self._trava.wait_for(livre, segundos)

    def _pendentes(self) -> list[tuple[object, Any]]:
        """A fila e a que está em voo. Sob a trava."""
        em_voo = [self._em_voo] if self._em_voo is not None else []
        return em_voo + self._no_stop + list(self._fila)

    def em_voo_de(self, dono: object) -> bool:
        """O fio fala agora com o broker por um gadget de ``dono``?"""
        with self._trava:
            return self._em_voo is not None and self._em_voo[0] is dono

    def terminar(self, dono: object) -> None:
        """O `stop`: o pedido largado em voo se espera, o do ``dono`` que está na fila
        desce aqui, e o que está em voo se espera."""
        with self._trava:
            self._trava.wait_for(lambda: not self._prometeu(dono), _DESCIDA_ESPERA_S)
            meus = [vez for vez in self._fila if vez[0] is dono]
            if meus:
                self._fila = collections.deque(vez for vez in self._fila if vez[0] is not dono)
                self._no_stop.extend(meus)
        for vez in meus:
            try:
                vez[1]._devolver_ao_broker()
            finally:
                with self._trava:
                    self._no_stop.remove(vez)
                    self._trava.notify_all()
        with self._trava:
            self._trava.wait_for(
                lambda: self._em_voo is None or self._em_voo[0] is not dono,
                _DESCIDA_ESPERA_S,
            )
        self._cumprir(dono)

    def esperar(self, serial: str, segundos: float) -> bool:
        """True = nenhuma descida do ``serial`` pendente, em até ``segundos``."""
        with self._trava:
            return self._trava.wait_for(
                lambda: all(gadget.serial != serial for _, gadget in self._pendentes()),
                segundos,
            )

    def esperar_os_desfazeres(self, segundos: float) -> bool:
        """True = nenhum desfazer de pad (:class:`_DesfazerDoPad`) pendente, em até ``segundos``."""
        with self._trava:
            return self._trava.wait_for(
                lambda: not any(isinstance(vez, _DesfazerDoPad) for _, vez in self._pendentes()),
                segundos,
            )

    def esperar_tudo(self, segundos: float) -> bool:
        """True = a fila esvaziou, o fio terminou, nenhum pedido largado segue em voo e o
        MAC de quem parou no tique voltou."""
        with self._trava:
            return self._trava.wait_for(
                lambda: not self._pendentes() and not self._prometidas and not self._depois,
                segundos,
            )


_DESCIDA_AO_BROKER = _DescidaAoBroker()


def _pedir_na_vez(
    pedir: Callable[[str, bytes, str, tuple[int, int]], _GadgetDoPad | None],
    argumentos: tuple[str, bytes, str, tuple[int, int]],
) -> _GadgetDoPad | None:
    """O pedido ao broker depois da descida do mesmo serial (o broker recusa o repetido)."""
    if not _DESCIDA_AO_BROKER.esperar(argumentos[0], _DESCIDA_DO_SERIAL_ESPERA_S):
        logger.info("pad_usb_pede_com_a_descida_em_voo", serial=argumentos[0])
    return pedir(*argumentos)


def _report_neutro(pad: UhidDualSense) -> bytes:
    """O 0x01 de um controle largado: eixos no centro, nada apertado."""
    body = bytearray(_INPUT_PAYLOAD_SIZE)
    body[_MOTION_WINDOW] = _MOTION_NEUTRAL
    body[_STATUS_OFFSET] = pad._status_byte
    body[_STATUS1_OFFSET] = pad._status1_byte
    body[0:6] = bytes(_AXES_NEUTRAL)
    body[_BUTTONS0_OFFSET] = _DPAD_NEUTRAL
    body[_SEQ_OFFSET] = (pad._seq + 1) & 0xFF
    return bytes([_INPUT_REPORT_USB]) + bytes(body)


def _nome_do_uhid_no_deposito(pad: UhidDualSense, mac: str | None = None) -> str:
    """O ``FDNAME`` do nó uhid do pad: a roupa, o jogador e o MAC que ele veste (o kernel guarda
    a roupa e o MAC); ``mac=""`` dá o prefixo do jogador, que acha o nó de um MAC antigo."""
    digitos = re.sub(r"[^0-9a-f]", "", (pad.mac if mac is None else mac).lower())
    return sd_notify.nome_no_deposito(
        "hefesto-uhid", f"{pad.product:04x}", f"{pad.player:02d}", digitos)


def _o_mac_do_nome(nome: str) -> str:
    """O MAC dos 12 hex do fim de um ``FDNAME`` do depósito; vazio sem eles."""
    digitos = nome.rsplit("-", 1)[-1]
    if len(digitos) != 12 or digitos.strip("0123456789abcdef"):
        return ""
    return ":".join(digitos[i:i + 2] for i in range(0, 12, 2))


def _desfazer_o_fd(
    fd: int, no_deposito: str | None = None, neutro: bytes | None = None
) -> None:
    """O `UHID_DESTROY` e o `close` do fd do uhid: o que o kernel leva para tirar o nó.

    O nó guardado no depósito do systemd (``no_deposito``) sai do depósito antes. Com o serviço
    parando, só o report ``neutro`` (nada apertado até o serviço voltar) e o `close`: o depósito
    segura o nó, e o systemd o fecha no `stop` ou o devolve no reinício
    (OS-PADS-VIRTUAIS-SOBREVIVEM-A-QUEDA-DO-SERVICO-01).
    """
    if no_deposito and sd_notify.esta_parando() and sd_notify.no_deposito(no_deposito):
        if neutro:
            with contextlib.suppress(OSError):
                os.write(fd, struct.pack("<IH", UHID_INPUT2, len(neutro)) + neutro)
        with contextlib.suppress(OSError):
            os.close(fd)
        logger.info("uhid_no_fica_no_deposito", nome=no_deposito)
        return
    if no_deposito:
        sd_notify.soltar_descritor(no_deposito)
    with contextlib.suppress(OSError):
        os.write(fd, struct.pack("<I", UHID_DESTROY))
    with contextlib.suppress(OSError):
        os.close(fd)


def _parar_na_casa(pad: UhidDualSense, adiar: bool = False) -> None:
    """A parte do `stop` que não fala com o broker: o pedido em voo se larga (o gadget
    tardio desce), e o uhid e o fd descem; o gadget do pad vai à fila da descida.

    Com ``adiar``, o `UHID_DESTROY` e o `close` do fd também vão à fila da descida."""
    pad._gadget_outra_vez = False
    _esquecer_a_recusa(pad)
    pad._destruir_o_device(
        (lambda corpo: _DESCIDA_AO_BROKER.desfazer(pad, corpo)) if adiar else None
    )


def _despir_se_parado(pad: UhidDualSense) -> None:
    """O MAC volta depois da descida, se o pad não voltou ao ar nesse meio-tempo."""
    if pad._fd is None:
        _MACS_DOS_VPADS_VIVOS.despir(pad)


def parar_fora_do_tique(pad: Any) -> None:
    """O `stop` do pad que para no laço do tique, sem esperar o kernel nem o broker.

    No fio de quem chama fica só a memória do pad. O `UHID_DESTROY` e o `close` do uhid, o
    `join` do rumble e o `close` do nó do uinput e a devolução do gadget ao broker correm
    na fila da descida (:class:`_DescidaAoBroker`), na ordem de chegada. O MAC só volta
    quando a descida do pad termina; o `stop` do daemon espera a fila
    (:func:`esperar_as_descidas`). O pad sem `parar_sem_esperar` para como sempre.
    """
    if not isinstance(pad, UhidDualSense):
        sem_esperar = getattr(pad, "parar_sem_esperar", None)
        if sem_esperar is None:
            pad.stop()
            return
        resto = sem_esperar()
        if resto is not None:
            _DESCIDA_AO_BROKER.desfazer(pad, resto)
        return
    _parar_na_casa(pad, adiar=True)
    _DESCIDA_AO_BROKER.soltar(pad, lambda: _despir_se_parado(pad))
    logger.info("vpad_parou", player=pad.player)


def esperar_as_descidas(segundos: float = _DESCIDA_DO_SERIAL_ESPERA_S) -> bool:
    """O daemon que para: só volta com toda descida ao broker feita, em até ``segundos``."""
    if _DESCIDA_AO_BROKER.esperar_tudo(segundos):
        return True
    logger.warning("pad_usb_descida_nao_terminou", segundos=segundos)
    return False


def esperar_os_nos_que_saem(segundos: float = _DESCIDA_ESPERA_S) -> bool:
    """O pad novo só nasce depois de sair do kernel o nó de quem parou antes dele.

    O jogo dá ao nó novo a primeira vaga livre (XInput, SDL) e ignora o quinto: o nó que
    ainda desce na fila (:func:`parar_fora_do_tique`) tomaria a vaga do novo. Roda no
    nascimento, nunca no tique. True = nenhum desfazer pendente, em até ``segundos``.
    """
    if _DESCIDA_AO_BROKER.esperar_os_desfazeres(segundos):
        return True
    logger.warning("pad_nasce_com_o_no_velho_descendo", segundos=segundos)
    return False


def _soltar_o_gadget(pad: UhidDualSense) -> bool:
    """A metade do `_destruir_o_device` do gadget. False = o fd é do uhid."""
    gadget = pad._gadget
    if gadget is None:
        return False
    falhou = pad._gadget_falhou or pad._gadget_caiu
    pad._gadget = None
    pad._gadget_prazo = None
    pad._gadget_falhou = False
    pad._gadget_caiu = False
    marca: str | None = pad.__dict__.pop("_gadget_no_deposito", None)
    if not falhou and sd_notify.esta_parando():
        with contextlib.suppress(OSError):
            os.write(gadget.fd, _report_neutro(pad))
        gadget._soltar_na_casa()
        try:
            gadget.cliente.close()
        except OSError as exc:
            logger.info("pad_usb_conexao_do_gadget_ja_fechada", err=str(exc))
        logger.info("pad_usb_fica_na_graca_do_broker", gadget=gadget.gadget, player=pad.player)
        return True
    if marca:
        sd_notify.soltar_descritor(marca)
    if not falhou and gadget.hidraw is not None and pad.identity and JOGO_ABERTO():
        with contextlib.suppress(OSError):
            os.write(gadget.fd, _report_neutro(pad))
        _GADGETS_ESTACIONADOS.estacionar(pad.identity, gadget)
        logger.info("pad_usb_espera_o_jogo_fechar", gadget=gadget.gadget, player=pad.player)
        return True
    _DESCIDA_AO_BROKER.descer(gadget, pad)
    return True


__all__ = [
    "CONTAGEM",
    "UHID_NODE",
    "VPAD_HID_PHYS",
    "VPAD_MAC_PREFIXO",
    "VPAD_PRODUCT",
    "UhidDualSense",
    "capture_dualsense_blueprint",
    "esperar_as_descidas",
    "o_pad_do_aparelho_nasceu",
    "parar_fora_do_tique",
    "player_mac",
    "uhid_available",
    "vpad_mac",
    "vpad_macs_do_aparelho",
]
