from __future__ import annotations

import collections
import contextlib
import errno
import fcntl
import glob
import math
import os
import re
import struct
import threading
import time
from collections.abc import Callable, Collection, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from hefesto_dualsense4unix.core import ds_output_report as rep
from hefesto_dualsense4unix.core import system_check
from hefesto_dualsense4unix.core.ds_output_report import USB_REPORT_ID
from hefesto_dualsense4unix.core.numeros_da_sony import (
    BOTOES2_DO_PAD,
    HID_PHYS_DO_PAD,
    PID_DO_PAD,
    PID_DUALSENSE,
    PREFIXO_DO_MAC_DO_PAD,
    VENDOR_SONY,
    VERSAO_HID_DO_DUALSENSE,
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
from hefesto_dualsense4unix.integrations import entrega_a_parte, o_cabo_em_espera, pad_usb, usb_pai
from hefesto_dualsense4unix.integrations import entrega_a_parte_filho as filho
from hefesto_dualsense4unix.integrations.hidraw_broker_client import RECUSAS_DA_SESSAO
from hefesto_dualsense4unix.integrations.virtual_pad import tirar_do_descanso
from hefesto_dualsense4unix.utils import sd_notify
from hefesto_dualsense4unix.utils.espera import prontos_para_ler
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.repo_files import como_atualizar_esta_instalacao
from hefesto_dualsense4unix.utils.xdg_paths import fake_mode_enabled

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

VPAD_PRODUCT = PID_DO_PAD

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


_MAX_EVENTS_PER_PUMP = 64

_UHID_FIO_ACORDA_S = 1.0
_BATIDA_DO_PAD_S = filho.BATIDA_DO_PAD_S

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

ONDE_ESTAO_OS_BOTOES = (
    (_BUTTONS0_OFFSET, _BUTTONS0_BITS), (_BUTTONS1_OFFSET, _BUTTONS1_BITS),
    (_BUTTONS2_OFFSET, _BUTTONS2_BITS))

_TOUCHPAD_BUTTONS = frozenset({
    "touchpad", "touchpad_press",
    "touchpad_left_press", "touchpad_middle_press", "touchpad_right_press",
})
_TOUCHPAD_BIT = 0x02
_O_BIT_DO_BOTAO: dict[str, int] = {
    **{nome: bit << (8 * _BUTTONS0_OFFSET) for nome, bit in _BUTTONS0_BITS.items()},
    **{nome: bit << (8 * _BUTTONS1_OFFSET) for nome, bit in _BUTTONS1_BITS.items()},
    **{nome: 0x0F << (8 * _BUTTONS0_OFFSET)
       for nome in ("dpad_up", "dpad_down", "dpad_left", "dpad_right")},
    **{nome: _TOUCHPAD_BIT << (8 * _BUTTONS2_OFFSET) for nome in _TOUCHPAD_BUTTONS},
}


def corpo_dos_comandos(eixos: Sequence[int], nomes: frozenset[str]) -> bytes:
    corpo = bytearray(_INPUT_PAYLOAD_SIZE)
    corpo[0:6] = bytes(eixos)
    corpo[_BUTTONS0_OFFSET] = _o_hat(nomes) | _bitmask(nomes, _BUTTONS0_BITS)
    corpo[_BUTTONS1_OFFSET] = _bitmask(nomes, _BUTTONS1_BITS)
    corpo[_BUTTONS2_OFFSET] = _bitmask(nomes, _BUTTONS2_BITS)
    return bytes(corpo)


def botoes_do_corpo(corpo: bytes) -> frozenset[str]:
    x, y = next((v for v, hat in _HAT_BY_VECTOR.items() if hat == corpo[_BUTTONS0_OFFSET] & 0x0F),
                (0, 0))
    nomes = {nome for onde, bits in ONDE_ESTAO_OS_BOTOES for nome, bit in bits.items()
             if corpo[onde] & bit}
    nomes |= {nome for nome, vale in (
        ("dpad_left", x < 0), ("dpad_right", x > 0), ("dpad_up", y < 0), ("dpad_down", y > 0),
    ) if vale}
    return frozenset(nomes)


def _o_hat(nomes: Collection[str]) -> int:
    x = -1 if "dpad_left" in nomes else (1 if "dpad_right" in nomes else 0)
    y = -1 if "dpad_up" in nomes else (1 if "dpad_down" in nomes else 0)
    return _HAT_BY_VECTOR[(x, y)]


def os_bits_dos_botoes(nomes: Collection[str]) -> int:
    bits = 0
    for nome in nomes:
        bits |= _O_BIT_DO_BOTAO.get(nome, 0)
    return bits


_ESTRANHOS_DITOS_POR_SESSAO = 8
_COMECO_DO_ESTRANHO = 16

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
CAUSA_DO_ACESSIVEL = "acessivel"


def janela_em_repouso(janela: bytes) -> bytes:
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
    return f"{VPAD_MAC_PREFIXO}:00:00:00:{player:02x}"


def vpad_mac(identity: str | None, player: int) -> str:
    digitos = _somente_hex(identity)
    if len(digitos) != 12:
        return player_mac(player)
    import hashlib

    bruto = bytearray(hashlib.blake2b(digitos.encode("ascii"), digest_size=4).digest())
    bruto[0] |= _VPAD_MAC_BIT_DERIVADO
    return f"{VPAD_MAC_PREFIXO}:" + ":".join(f"{b:02x}" for b in bruto)


def _somente_hex(valor: str | None) -> str:
    if not valor:
        return ""
    baixo = valor.lower()
    if any(ch not in "0123456789abcdef:" for ch in baixo):
        return ""
    return baixo.replace(":", "")


def _bitmask(pressed: frozenset[str], bits: dict[str, int]) -> int:
    mask = 0
    for name, bit in bits.items():
        if name in pressed:
            mask |= bit
    return mask


def _mac_to_report_bytes(mac: str) -> bytes:
    return bytes(reversed(bytes.fromhex(mac.replace(":", ""))))


def _percent_para_nibble(percent: int) -> int:
    if percent >= 100:
        return _BATTERY_MAX_NIBBLE
    nibble = int((percent - 5 + 5) // 10)
    return min(max(nibble, 0), _BATTERY_MAX_NIBBLE - 1)


def _hidiocgfeature(fd: int, report_id: int, size: int) -> bytes:
    buf = bytearray(size)
    buf[0] = report_id
    request = (3 << 30) | (size << 16) | (ord("H") << 8) | 0x07
    ret = fcntl.ioctl(fd, request, buf, True)
    return bytes(buf[:ret]) if ret > 0 else b""


RAIZ_DOS_HIDRAW = usb_pai.RAIZ_HIDRAW


def _is_dualsense(node: str) -> bool:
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
    return not fake_mode_enabled() and os.access(UHID_NODE, os.R_OK | os.W_OK)

def _e_a_parada_do_sdl(body: bytes) -> bool:
    if len(body) <= _RUMBLE_STRONG_OFFSET:
        return False
    if body[_VALID_FLAG0_OFFSET] or body[_VALID_FLAG1_OFFSET]:
        return False
    return not (body[_RUMBLE_WEAK_OFFSET] or body[_RUMBLE_STRONG_OFFSET])


def _fala_de_vibracao(body: bytes) -> bool:
    if len(body) <= _RUMBLE_STRONG_OFFSET:
        return False
    if body[_VALID_FLAG0_OFFSET] & _VIBRATION_FLAGS:
        return True
    return (
        len(body) > rep.COMMON_VALID_FLAG2
        and bool(body[rep.COMMON_VALID_FLAG2] & rep.VALID_FLAG2_COMPATIBLE_VIBRATION2)
    )


@dataclass
class UhidDualSense(entrega_a_parte.PadAParte):
    player: int = 1
    identity: str | None = None
    product: ClassVar[int] = VPAD_PRODUCT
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
    _estranhos_ditos: set[tuple[int, int]] = field(default_factory=set)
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
    _entrada_do_corpo: tuple[Any, ...] | None = None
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
    ) -> UhidDualSense | None:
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
        )

    @property
    def name(self) -> str:
        return f"DualSense Wireless Controller (Hefesto P{self.player})"

    @property
    def flavor(self) -> str:
        return "dualsense"

    @property
    def backend(self) -> str:
        return "uhid"

    @property
    def mac(self) -> str:
        return _MACS_DOS_VPADS_VIVOS.vestido_por(self) or vpad_mac(self.identity, self.player)

    @property
    def ff_last_sent(self) -> tuple[int, int]:
        return self._last_sent

    @property
    def ff_play_count(self) -> int:
        return self._rumble_count

    @property
    def ff_nao_nulo_count(self) -> int:
        return self._rumble_nao_nulo_count

    @property
    def ff_maior_pedido(self) -> tuple[int, int]:
        return self._rumble_maior_pedido

    def registrar_rumble_no_fisico(self, weak: int, strong: int) -> None:
        self._rumble_no_fisico = (int(weak), int(strong))
        self._rumble_no_fisico_em = self.time_fn()

    @property
    def rumble_no_fisico(self) -> tuple[int, int] | None:
        return self._rumble_no_fisico

    @property
    def rumble_no_fisico_ha_s(self) -> float | None:
        quando = self._rumble_no_fisico_em
        if quando is None:
            return None
        return round(max(0.0, self.time_fn() - quando), 1)

    @property
    def ff_descartado_count(self) -> int:
        return self._rumble_descartado_count

    @property
    def ff_descartado_amostra(self) -> tuple[int, int, int, int, int] | None:
        return self._rumble_descartado_amostra

    @property
    def ff_v2_count(self) -> int:
        return self._rumble_v2_count

    @property
    def ff_parada_sdl_count(self) -> int:
        return self._rumble_parada_sdl_count

    @property
    def ff_report_estranho_count(self) -> int:
        return self._output_id_estranho_count

    @property
    def ff_report_estranho_amostra(self) -> tuple[int, int] | None:
        return self._output_id_estranho_amostra

    @property
    def ff_ultimos_reports(self) -> list[tuple[float, int, int, int, int, int, str]]:
        agora = self.time_fn()
        return [
            (round(max(0.0, agora - quando), 1), f0, f1, f2, w, s, ramo)
            for quando, f0, f1, f2, w, s, ramo in self._rumble_anel
        ]

    @property
    def output_count(self) -> int:
        return self._output_count

    @property
    def trigger_replicas(self) -> int:
        return self._trigger_replicas

    @property
    def lightbar_replicas(self) -> int:
        return self._lightbar_replicas

    @property
    def player_led_replicas(self) -> int:
        return self._player_led_replicas

    def _carimbar(self, categoria: str) -> None:
        self._visto_em = {**self._visto_em, categoria: self.time_fn()}

    @property
    def visto_ha_s(self) -> dict[str, float]:
        agora = self.time_fn()
        return {
            categoria: round(max(0.0, agora - quando), 1)
            for categoria, quando in self._visto_em.items()
        }

    @property
    def audio_do_jogo_amostra(self) -> dict[str, int] | None:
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
        return True

    @property
    def game_open(self) -> bool:
        return self._game_open

    def is_active(self) -> bool:
        return self._fd is not None

    @property
    def gadget_enumerando(self) -> bool:
        gadget = self._gadget
        return bool(
            gadget is not None
            and not self._gadget_falhou
            and not self._gadget_caiu
            and gadget.hidraw is None
        )


    def _criar_o_device(self, esperar_o_kernel_s: float = 0.0) -> bool:
        if self._fd is not None:
            return True
        if fake_mode_enabled():
            logger.info("uhid_simulado_nao_abre", name=self.name, player=self.player)
            return False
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
        soltar_os_herdados_do_jogador(self.player, self.mac)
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
        nome = _nome_do_uhid_no_deposito(self)
        if nome not in sd_notify.herdados_com_prefixo(nome):
            antigos = sd_notify.herdados_com_prefixo(_nome_do_uhid_no_deposito(self, ""))
            mac = _o_mac_do_nome(antigos[0]) if antigos else ""
            sem_jogador = sd_notify.nome_no_deposito(
                "hefesto-uhid", f"{self.product:04x}", re.sub(r"[^0-9a-f]", "", self.mac.lower()))
            if mac and _MACS_DOS_VPADS_VIVOS.vestir_este(self, mac):
                nome, features = antigos[0], self._features_com_mac_proprio()
            elif sem_jogador in sd_notify.herdados_com_prefixo(sem_jogador):
                nome = sem_jogador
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
        self._gadget_outra_vez = not self._sem_gadget
        self._gadget_outra_vez_em = self.time_fn()
        self._iniciar_o_fio_do_uhid(fd)
        logger.info("uhid_device_herdado", name=self.name, mac=self.mac, player=self.player,
                    volta_ao_usb=self._gadget_outra_vez)
        return True

    def _features_com_mac_proprio(self) -> dict[int, bytes]:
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
        self._parar_o_fio_do_uhid()
        with self._a_trava_da_saida(), self._lock:
            fd = self._fd
            if fd is None:
                return
            self.recolher_a_entrega()
            self._fd = None
            no_deposito: str | None = self.__dict__.pop("_no_deposito", None)
            neutro = _report_neutro(self) if no_deposito else None
            self._rumble_pico_a_entregar = None
            self._rumble_toque_restante = 0
            self._entregar_o_pendente()
            self._silence_rumble()
            self._end_game_session()
            if not _soltar_o_gadget(self, adiar is not None):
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
            self._estranhos_ditos = set()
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
        event += struct.pack(
            "<IIII", DUALSENSE_VENDOR, self.product, VERSAO_HID_DO_DUALSENSE, 0)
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
        if self._fd is None:
            return
        with self._lock:
            if self._mudo:
                return
            self._comecar_o_quadro()
            self._axes = (lx & 0xFF, ly & 0xFF, rx & 0xFF, ry & 0xFF, l2 & 0xFF, r2 & 0xFF)
            self._emit_if_changed()

    def forward_buttons(self, pressed: frozenset[str]) -> None:
        if self._fd is None:
            return
        with self._lock:
            if self._mudo:
                return
            novos = frozenset(pressed) - self._buttons
            self._pendentes = self._pendentes | novos
            self._assumir_o_quadro()
            self._buttons = frozenset(pressed)
            self._emit_if_changed()

    def forward_motion(self, window: bytes, *, direta: bool = False) -> None:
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
        entrega = self._entrega
        if entrega is not None and direta and self._janela_direta and (
                entrega.estado() == filho.ABERTO):
            self._motion_window = window
            self._motion_count += 1
            return
        with self._lock:
            self._janela_direta = direta
            self._motion_window = janela_em_repouso(window) if self._mudo else bytes(window)
            if self._emit_if_changed(from_reader=True):
                self._motion_count += 1

    def forward_touchpad_click(self, pressed: bool) -> None:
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
        return self._mic_led_do_jogo

    @property
    def mic_led_do_jogo_amostra(self) -> int | None:
        return self._mic_led_do_jogo_amostra

    @property
    def mic_button(self) -> bool:
        return self._mic_button

    @property
    def mic_button_count(self) -> int:
        return self._mic_button_count

    @property
    def touchpad_click(self) -> bool:
        return self._touchpad_click

    @property
    def touchpad_click_count(self) -> int:
        return self._touchpad_click_count

    def set_motion_streaming(self, on: bool) -> None:
        with self._lock:
            alvo = bool(on)
            if alvo == self._motion_streaming:
                return
            self._motion_streaming = alvo
            self._janela_direta = False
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
        return self._motion_streaming

    def soltar_por_mudo(self, causa: str = CAUSA_DA_PECA_MUDA) -> None:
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
        return CAUSA_DA_PECA_MUDA in self._causas_do_repouso

    @property
    def causas_do_repouso(self) -> frozenset[str]:
        return self._causas_do_repouso

    @property
    def repousos_pelo_mudo(self) -> int:
        return self._repousos_pelo_mudo

    @property
    def motion_forward_count(self) -> int:
        return self._motion_count

    @property
    def jack_forward_count(self) -> int:
        return self._jack_forward_count

    @property
    def battery_forward_count(self) -> int:
        return self._battery_forward_count

    @property
    def bateria_anunciada(self) -> tuple[int | None, bool]:
        byte = self._status_byte
        if byte == _STATUS_DESCONHECIDO:
            return (None, False)
        estado = (byte & 0xF0) >> _CHARGING_SHIFT
        return (min((byte & 0x0F) * 10 + 5, 100), estado == 0x1)

    @property
    def jack(self) -> dict[str, bool]:
        byte = self._status1_byte
        return {
            "fone": bool(byte & _STATUS1_HP_DETECT),
            "microfone": bool(byte & _STATUS1_MIC_DETECT),
            "mudo": bool(byte & _STATUS1_MIC_MUTE),
        }

    def _emit_if_changed(self, *, from_reader: bool = False) -> bool:
        with self._lock:
            if self._entrega is not None:
                return self._publicar(from_reader)
            if self._motion_streaming and not from_reader:
                return False
            entrada = (
                self._axes, self._buttons, self._pendentes, self._touchpad_click,
                self._mic_button, self._motion_window, self._status_byte, self._status1_byte,
                self.product,
            )
            if self._last_body is not None and entrada == self._entrada_do_corpo:
                return False
            body = self._encode_body()
            chave = bytes(body)
            self._entrada_do_corpo = entrada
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

    _saiu_em: float = float("-inf")

    def _ate_a_batida(self) -> float:
        if (not self._game_open or self._last_body is None or self._entrega is not None
                or (self._gadget is not None and self._gadget.fila)):
            return _UHID_FIO_ACORDA_S
        falta = self._saiu_em + _BATIDA_DO_PAD_S - time.monotonic()
        return min(max(falta, 0.0), _BATIDA_DO_PAD_S)

    def _bater(self) -> None:
        with self._lock:
            corpo = self._last_body
            if corpo is None or self._ate_a_batida() > 0:
                return
            self._seq = (self._seq + 1) & 0xFF
            relato = bytearray((_INPUT_REPORT_USB, *corpo))
            relato[1 + _SEQ_OFFSET] = self._seq
            self.send_report(bytes(relato))

    _janela_direta: bool = False

    def _trava_da_entrega(self) -> threading.RLock:
        return self._lock

    def _no_da_entrega(self) -> tuple[int, int, int, bytes] | None:
        if self._fd is None:
            return None
        return filho.NO_UHID if self._gadget is None else filho.NO_HIDG, self._fd, self._seq, b""

    def _voltar_da_entrega(self, entrega: entrega_a_parte.Canal) -> None:
        self._last_body = None
        self._entrada_do_corpo = None

    def _a_regra(self) -> bytes:
        passa = entrega_a_parte.NADA if self._mudo else self._passa
        mudados = os_bits_dos_botoes((self._buttons | self._pendentes) ^ passa.crus)
        return entrega_a_parte.regra(
            bytes(self._encode_body()), passa, mudados, self._janela_direta and not self._mudo)

    def _publicar(self, from_reader: bool) -> bool:
        entrega = self._entrega
        assert entrega is not None
        if entrega.estado() != filho.ABERTO:
            self.recolher_a_entrega()
            return self._emit_if_changed(from_reader=from_reader)
        entrada = (
            self._axes, self._buttons, self._pendentes, self._touchpad_click, self._mic_button,
            None if self._janela_direta else self._motion_window, self._status_byte,
            self._status1_byte, self._passa, self._janela_direta, self._mudo)
        if entrada == self._entrada_do_corpo:
            return False
        self._entrada_do_corpo = entrada
        antes = entrega.ultimo
        regra = self._a_regra()
        self._pendentes = frozenset()
        if regra == antes or not entrega.dizer(filho.OP_REGRA, regra):
            return False
        self._abrir_a_janela_do_eco(regra)
        return True

    def _encode_body(self) -> bytearray:
        pressed = self._buttons | self._pendentes
        body = bytearray(corpo_dos_comandos(self._axes, pressed))
        body[_MOTION_WINDOW] = self._motion_window
        body[_STATUS_OFFSET] = self._status_byte
        body[_STATUS1_OFFSET] = self._status1_byte
        buttons2 = _bitmask(pressed, _BUTTONS2_BITS)
        if self._touchpad_click or (pressed & _TOUCHPAD_BUTTONS):
            buttons2 |= _TOUCHPAD_BIT
        if self._mic_button:
            buttons2 |= _BUTTONS2_BITS["mic_btn"]
        buttons2 &= BOTOES2_DO_PAD
        body[_BUTTONS2_OFFSET] = buttons2
        return body

    def forward_jack(self, status1: int) -> None:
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

    def wait_for_bind(self, timeout_s: float = 2.0) -> bool:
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
        return self._started

    def send_report(self, report: bytes) -> bool:
        self._saiu_em = time.monotonic()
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


    def nada_a_entregar(self) -> bool:
        return (
            self._last_sent == (0, 0) and self._rumble_a_entregar is None
            and self._rumble_pico_a_entregar is None and self._rumble_toque_restante <= 0
            and not self._fim_de_sessao_a_entregar and not self._mic_solta_a_entregar
            and not self._replica_pending and not any(self._as_filas().values())
            and not self._gadget_caiu and not self._gadget_falhou)

    def pump_ff(self) -> None:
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
        if not self.nada_a_entregar():
            tirar_do_descanso()

    def _dizer_o_estranho(self, report: bytes) -> None:
        visto = (report[0], len(report))
        if visto in self._estranhos_ditos:
            return
        if len(self._estranhos_ditos) >= _ESTRANHOS_DITOS_POR_SESSAO:
            return
        self._estranhos_ditos.add(visto)
        logger.info("uhid_saida_estranha", player=self.player, report_id=report[0],
                    tamanho=len(report), comeco=bytes(report[:_COMECO_DO_ESTRANHO]).hex())

    def _handle_output(self, data: bytes) -> None:
        payload_size = struct.unpack("<H", data[4 + HID_MAX_DESCRIPTOR_SIZE:
                                                6 + HID_MAX_DESCRIPTOR_SIZE])[0]
        report = data[4:4 + min(payload_size, HID_MAX_DESCRIPTOR_SIZE)]
        report = rep.do_radio_para_o_cabo(report)
        if len(report) < 2 or report[0] != _OUTPUT_REPORT_USB:
            if len(report) >= 1:
                self._output_id_estranho_count += 1
                self._output_id_estranho_amostra = (report[0], len(report))
                self._dizer_o_estranho(report)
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
        if not self._game_open:
            return False
        bound_at = self._bound_at
        if bound_at is None:
            return False
        return (self.time_fn() - bound_at) >= _GAME_REPLICA_GRACE_S

    def _na_graca(self) -> bool:
        bound_at = self._bound_at
        if not self._game_open or bound_at is None:
            return False
        return (self.time_fn() - bound_at) < _GAME_REPLICA_GRACE_S

    @staticmethod
    def _gatilhos_do_report(body: bytes) -> list[tuple[str, bytes]]:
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
        for categoria, bloco in self._gatilhos_do_report(body):
            if categoria not in _GUARDADAS_NA_GRACA:
                continue
            self._as_filas().pop(categoria, None)
            self._replica_pending[categoria] = bloco

    def _as_filas(self) -> dict[str, collections.deque[Any]]:
        filas: dict[str, collections.deque[Any]] | None = self.__dict__.get("_replica_fila")
        if filas is None:
            filas = self.__dict__.setdefault("_replica_fila", {})
        assert filas is not None
        return filas

    def _replicate_from_output(self, body: bytes) -> None:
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
    _recusas_passageiras: int = 0

    @property
    def porta_propria(self) -> bool:
        gadget = self._gadget
        return bool(
            gadget is not None
            and not self._gadget_falhou
            and not self._gadget_caiu
            and gadget.interface is not None
        )

    @property
    def porta_motivo(self) -> str | None:
        if self.porta_propria:
            return None
        return pad_usb.porque_sem_porta(self.identity or "")

    def start(self) -> bool:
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
        _parar_na_casa(self)
        _DESCIDA_AO_BROKER.soltar(self, lambda: _despir_se_parado(self))
        _DESCIDA_AO_BROKER.terminar(self)
        logger.info("vpad_parou", player=self.player)

    def ancorar_no_aparelho(self, identidade: str | None) -> bool:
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
        trava: threading.RLock | None = self.__dict__.get("_trava_da_saida")
        if trava is None:
            trava = self.__dict__.setdefault("_trava_da_saida", threading.RLock())
        assert trava is not None
        return trava

    def _no_fio_do_uhid(self) -> bool:
        fio = self._fio_do_uhid
        return fio is not None and threading.current_thread() is fio

    def _iniciar_o_fio_do_uhid(self, fd: int) -> None:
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
        while not pare.is_set():
            try:
                prontos = prontos_para_ler([fd, despertador], self._ate_a_batida())
            except (OSError, ValueError):
                return
            if pare.is_set():
                return
            self._bater()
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
        if self._pare_o_fio is not None:
            self._pare_o_fio.set()
        despertador: tuple[int, int] | None = self.__dict__.get("_despertador")
        if despertador is not None:
            with contextlib.suppress(OSError):
                os.write(despertador[1], b"x")

    def _parar_o_fio_do_uhid(self, espera_s: float = _UHID_FIO_ACORDA_S + 0.5) -> None:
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
        return self._mic_mudo_do_jogo

    @property
    def mic_mudo_do_jogo_amostra(self) -> bool | None:
        return self._mic_mudo_do_jogo_amostra

    @property
    def mic_do_jogo_retido(self) -> int:
        return self._mic_do_jogo_retido

    @property
    def mic_eco_do_driver(self) -> int:
        return self._mic_eco_do_driver

    def _abrir_a_janela_do_eco(self, body: bytes | bytearray) -> None:
        bit = bool(body[_BUTTONS2_OFFSET] & _BUTTONS2_BITS["mic_btn"])
        if bit and not self._mic_bit_que_saiu:
            self._as_janelas_do_eco().append(self.time_fn())
        self._mic_bit_que_saiu = bit

    def _e_eco_do_driver(self, body: bytes) -> bool:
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
        janelas: collections.deque[float] | None = self.__dict__.get("_janelas_do_eco")
        if janelas is None:
            janelas = self.__dict__.setdefault(
                "_janelas_do_eco", collections.deque(maxlen=_JANELAS_DO_ECO_MAX)
            )
        assert janelas is not None
        return janelas

    def _o_jogo_pede_o_microfone(self, body: bytes) -> None:
        if not self._replicating():
            return
        self._pedido_do_microfone(body[_VALID_FLAG1_OFFSET], body)
        if not self._no_fio_do_uhid():
            self._flush_replicas()

    def _pedido_do_microfone(self, flag1: int, body: bytes) -> None:
        if flag1 & rep.VALID_FLAG1_MIC_MUTE_LED_CONTROL_ENABLE and len(body) > _MIC_LED_OFFSET:
            luz = int(body[_MIC_LED_OFFSET])
            self._mic_led_do_jogo_amostra = luz
            self._queue_replica(_REPLICA_MIC_LED, luz)
        if flag1 & rep.VALID_FLAG1_POWER_SAVE_CONTROL_ENABLE and len(body) > _MIC_MUDO_OFFSET:
            mudo = bool(body[_MIC_MUDO_OFFSET] & rep.POWER_SAVE_MIC_MUTE)
            self._mic_mudo_do_jogo_amostra = mudo
            self._queue_replica(_REPLICA_MIC_MUDO, mudo)

    def _entregar_o_microfone(self, categoria: str, valor: Any) -> None:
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
        if self._fd is None:
            return None
        eixos = self._axes
        return (eixos[0], eixos[1], eixos[2], eixos[3])


_MACS_POR_APARELHO = 64

_O_KERNEL_ESPERA_S = 1.0

_O_KERNEL_PASSO_S = 0.005


def vpad_macs_do_aparelho(identity: str | None, player: int) -> Iterator[str]:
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
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._vestido_por: dict[str, Any] = {}

    def vestir(self, pad: UhidDualSense) -> str:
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
        with self._lock:
            for mac, dono in list(self._vestido_por.items()):
                if dono() is pad or dono() is None:
                    del self._vestido_por[mac]

    def pads(self) -> list[UhidDualSense]:
        with self._lock:
            vivos = [dono() for dono in self._vestido_por.values()]
        unicos: dict[int, UhidDualSense] = {}
        for pad in vivos:
            if pad is not None:
                unicos[id(pad)] = pad
        return list(unicos.values())

    def vestido_por(self, pad: UhidDualSense) -> str | None:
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
_GADGET_FILA_IDADE_S = 0.008
_GADGET_LOG_FILA_S = 60.0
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
    ultimo_log_fila: float = float("-inf")
    episodio_logado: bool = False
    substituidos: int = 0
    minuto_desde: float = float("-inf")
    descartados_no_minuto: int = 0
    substituidos_no_minuto: int = 0
    par: tuple[int, int] = (DUALSENSE_VENDOR, VPAD_PRODUCT)

    def desmontar(self) -> None:
        self._soltar_na_casa()
        self._devolver_ao_broker()

    def _soltar_na_casa(self) -> None:
        _sair_da_fila(self.serial)
        with contextlib.suppress(OSError):
            os.close(self.fd)
        pad_usb.gadget_chegou(self.serial)
        if self.identidade and self.interface:
            pad_usb.esquecer_gadget(self.identidade, self.interface)

    def _devolver_ao_broker(self) -> None:
        _anotar_no_kernel(self.serial)
        with contextlib.suppress(Exception):
            self.cliente.desmontar_pad_usb(self.gadget)
        with contextlib.suppress(Exception):
            self.cliente.close()
        logger.info("pad_usb_desmontado", gadget=self.gadget)


def _entrar_na_fila(serial: str) -> int:
    with _TRAVA_DA_FILA:
        frente = len(_FILA_DA_ENUMERACAO - {serial})
        _FILA_DA_ENUMERACAO.add(serial)
    return frente


def _sair_da_fila(serial: str) -> None:
    with _TRAVA_DA_FILA:
        _FILA_DA_ENUMERACAO.discard(serial)


_RECUSA_DA_SESSAO = RECUSAS_DA_SESSAO | {"broker_fora_do_ar"}
_RECUSA_QUE_NAO_PASSA = frozenset({"reject_bad_serial", "reject_bad_descriptor",
                                   "reject_bad_product", "reject_unknown_cmd",
                                   "reject_malformed", "reject_oversize",
                                   "pad_usb_sem_contrato"})
_RECUSA_PASSAGEIRA_TETO_S = 60.0
_RECUSAS_DO_BROKER: dict[str, str] = {}
_CLIENTES_RECUSADOS: dict[str, Any] = {}
_TRAVA_DAS_RECUSAS = threading.Lock()


def _esquecer_a_recusa_do_serial(serial: str) -> None:
    with _TRAVA_DAS_RECUSAS:
        _RECUSAS_DO_BROKER.pop(serial, None)
        cliente = _CLIENTES_RECUSADOS.pop(serial, None)
    if cliente is not None:
        cliente.close()


def _esquecer_a_recusa(pad: UhidDualSense) -> None:
    pedido, pad._pedido_ao_broker = pad._pedido_ao_broker, None
    if pedido is not None:
        pedido.largar()
    serial, pad._serial_da_recusa = pad._serial_da_recusa, None
    if serial is not None:
        _esquecer_a_recusa_do_serial(serial)


def _pedir_ao_broker(
    serial: str, descritor: bytes, identidade: str, par: tuple[int, int]
) -> _GadgetDoPad | None:
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import HidrawBrokerClient

    if fake_mode_enabled():
        logger.info("pad_usb_simulado_nao_pede", serial=serial)
        return None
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
        if motivo == "pad_usb_com_atraso":
            pad_usb.anotar_o_atraso_do_gadget(par)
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
    from hefesto_dualsense4unix.integrations.quem_o_jogo_le import ha_jogo_aberto

    return ha_jogo_aberto()


PEDIR_O_PAD_USB: Callable[[str, bytes, str, tuple[int, int]], _GadgetDoPad | None] = (
    _pedir_ao_broker
)
HIDRAW_DO_GADGET: Callable[[str], tuple[str, str] | None] = pad_usb.hidraw_do_gadget


def _nos_do_pad(pad: UhidDualSense) -> list[str]:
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
    try:
        with open(os.path.join(raiz_proc, pid, "stat"), encoding="utf-8",
                  errors="replace") as arquivo:
            stat = arquivo.read()
    except OSError:
        return "X"
    campos = stat.rpartition(")")[2].split()
    return campos[0] if campos else "X"


def _o_leitor_e_jogo(raiz: str, pid: str, eu: str) -> tuple[bool, str]:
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
QUIRK_DO_PAR: Callable[[tuple[int, int]], bool] = pad_usb.o_gadget_do_par_atrasa


@dataclass
class _Estacionado:
    gadget: _GadgetDoPad
    aqui_desde: float | None = None
    lugar: int | None = None


class _GadgetsEstacionados:
    def __init__(self) -> None:
        self._trava = threading.Lock()
        self._por_aparelho: dict[str, _Estacionado] = {}
        self._vigia: threading.Thread | None = None

    def estacionar(
        self, identidade: str, gadget: _GadgetDoPad, lugar: int | None = None
    ) -> None:
        chave = pad_usb._so_hex(identidade)
        with self._trava:
            antigo = self._por_aparelho.pop(chave, None)
            self._por_aparelho[chave] = _Estacionado(gadget, lugar=lugar)
            if self._vigia is None or not self._vigia.is_alive():
                self._vigia = threading.Thread(
                    target=self._vigiar, name="hefesto-pad-usb-estacionados", daemon=True
                )
                self._vigia.start()
        if antigo is not None and antigo.gadget is not gadget:
            antigo.gadget.desmontar()

    def retomar(
        self, identidade: str | None, par: tuple[int, int] | None = None, dono: object = None,
        lugar: int | None = None,
    ) -> _GadgetDoPad | None:
        if not identidade:
            return None
        chave = pad_usb._so_hex(identidade)
        with self._trava:
            achado = self._por_aparelho.pop(self._do_lugar_locked(lugar, chave) or chave, None)
        if achado is None:
            return None
        if par is not None and achado.gadget.par != par:
            logger.info("pad_usb_estacionado_desce", gadget=achado.gadget.gadget,
                        motivo="outro_par")
            _DESCIDA_AO_BROKER.descer(achado.gadget, dono)
            return None
        return achado.gadget

    def _do_lugar_locked(self, lugar: int | None, chave: str) -> str | None:
        if lugar is None:
            return None
        achados = [c for c, vaga in self._por_aparelho.items() if vaga.lugar == lugar]
        return chave if chave in achados else next(iter(achados), None)

    def quantos(self) -> int:
        with self._trava:
            return len(self._por_aparelho)

    def a_adocao_decidiu(self, identidade: str | None, lugar: int | None = None) -> bool:
        chave = pad_usb._so_hex(identidade or "")
        if not chave:
            return False
        with self._trava:
            alvo = chave if lugar is None else self._do_lugar_locked(lugar, chave)
            achado = self._por_aparelho.pop(alvo, None) if alvo is not None else None
        if achado is None:
            return False
        logger.info("pad_usb_estacionado_desce", gadget=achado.gadget.gadget,
                    motivo="a_adocao_nao_o_retomou")
        achado.gadget.desmontar()
        return True

    def varrer(self, agora: float | None = None) -> int:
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


def o_pad_do_aparelho_nasceu(identidade: str | None, lugar: int | None = None) -> bool:
    return _GADGETS_ESTACIONADOS.a_adocao_decidiu(identidade, lugar)


_CONTRATOS_JA_AVISADOS: set[tuple[str, ...]] = set()


def _avisar_o_contrato_que_falta(faltam: list[str]) -> None:
    chave = tuple(faltam)
    if chave in _CONTRATOS_JA_AVISADOS:
        return
    _CONTRATOS_JA_AVISADOS.add(chave)
    logger.warning("pad_usb_sem_contrato_fica_o_uhid", contratos=list(faltam))


def _avisar_o_f_hid_sem_marca() -> None:
    if _F_HID_SEM_MARCA_AVISADO:
        return
    _F_HID_SEM_MARCA_AVISADO.append(True)
    faltam = pad_usb.marcas_do_f_hid_que_faltaram() or ()
    logger.warning(
        "pad_usb_f_hid_de_fabrica",
        faltam=list(faltam),
        efeito="; ".join(pad_usb.EFEITO_SEM_A_MARCA[marca] for marca in faltam),
        cura=f"{como_atualizar_esta_instalacao()} (o hefesto-usb-f-hid pelo DKMS)",
    )


_F_HID_SEM_MARCA_AVISADO: list[bool] = []


def _o_f_hid_derruba_o_jogo(pad: UhidDualSense) -> bool:
    pad_usb.medir_a_marca_do_f_hid()
    if pad_usb.MARCA_SEM_A_QUAL_O_JOGO_CAI not in (pad_usb.marcas_do_f_hid_que_faltaram() or ()):
        return False
    pad_usb.anotar_sem_porta(pad.identity or "", "f_hid_de_fabrica")
    logger.warning("pad_usb_f_hid_de_fabrica_fica_o_uhid", player=pad.player)
    return True


def _retomar_o_estacionado(pad: UhidDualSense) -> _GadgetDoPad | None:
    if pad._sem_gadget or pad.blueprint is None:
        return None
    gadget = _GADGETS_ESTACIONADOS.retomar(
        pad.identity, (DUALSENSE_VENDOR, pad.product), pad, pad.player
    )
    if gadget is None:
        return None
    mac = _o_mac_do_nome(gadget.serial)
    if mac and mac != pad.mac.lower() and not _MACS_DOS_VPADS_VIVOS.vestir_este(pad, mac):
        logger.warning("pad_usb_endereco_do_gadget_ocupado", gadget=gadget.gadget,
                       player=pad.player)
    if pad.identity and _ancorar_o_gadget(gadget, pad.identity):
        logger.info("pad_usb_fica_com_o_lugar", gadget=gadget.gadget, player=pad.player)
    return gadget


def _enderecos_no_kernel() -> frozenset[str]:
    base = Path(o_cabo_em_espera.RAIZ_DO_BARRAMENTO_HID)
    try:
        pastas = sorted(base.iterdir())
    except OSError:
        return frozenset()
    achados: set[str] = set()
    for pasta in pastas:
        if not _o_driver_segura_o_endereco(pasta):
            continue
        uniq = o_cabo_em_espera._uniq_do_hid(pasta)
        if uniq:
            achados.add(uniq.lower())
    return frozenset(achados)


def _o_driver_segura_o_endereco(pasta: Path) -> bool:
    if (pasta / "driver").exists():
        return True
    try:
        return any((pasta / "hidraw").iterdir())
    except OSError:
        return False


def _esperar_o_kernel_soltar_o_endereco(
    pad: UhidDualSense, esperar_s: float, retomado: _GadgetDoPad | None = None
) -> bool:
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
        if _o_f_hid_derruba_o_jogo(pad):
            _DESCIDA_AO_BROKER.descer(gadget, pad)
            return False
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
    return sd_notify.nome_no_deposito("hefesto-gadget", serial)


def _marcar_o_gadget_no_deposito(pad: UhidDualSense, gadget: _GadgetDoPad) -> None:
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
    pedido = _o_pedido_do_gadget(pad)
    if pedido is None:
        return None
    return _a_resposta_do_broker(pad, pedido[0], _pedir_na_vez(PEDIR_O_PAD_USB, pedido))


def _o_pedido_do_gadget(pad: UhidDualSense) -> tuple[str, bytes, str, tuple[int, int]] | None:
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
    if _o_f_hid_derruba_o_jogo(pad):
        _avisar_o_f_hid_sem_marca()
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
    if gadget is not None:
        pad._serial_da_recusa = None
        pad._recusas_passageiras = 0
        return gadget
    pad._serial_da_recusa = serial
    with _TRAVA_DAS_RECUSAS:
        recusa = _RECUSAS_DO_BROKER.get(serial)
    if recusa in _RECUSA_DA_SESSAO:
        pad._gadget_outra_vez = True
        pad._gadget_outra_vez_em = pad.time_fn() + _GADGET_VARRE_S
    elif recusa is not None and recusa not in _RECUSA_QUE_NAO_PASSA:
        pad._recusas_passageiras += 1
        espera = _GADGET_VARRE_S * 2 ** min(pad._recusas_passageiras - 1, 8)
        pad._gadget_outra_vez = True
        pad._gadget_outra_vez_em = pad.time_fn() + min(espera, _RECUSA_PASSAGEIRA_TETO_S)
    return None


def _vigiar_a_enumeracao(pad: UhidDualSense) -> None:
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
    if gadget.interface and gadget.identidade:
        pad_usb.registrar_gadget(gadget.identidade, gadget.interface)
        pad_usb.gadget_chegou(gadget.serial)


def _ancorar_o_gadget(gadget: _GadgetDoPad, identidade: str) -> bool:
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
        evento = (
            struct.pack("<I", UHID_OUTPUT)
            + report.ljust(HID_MAX_DESCRIPTOR_SIZE, b"\0")[:HID_MAX_DESCRIPTOR_SIZE]
            + struct.pack("<HB", len(report), 1)
        )
        with pad._a_trava_da_saida():
            pad._handle_event(evento)
    return False


def _fechar_a_rajada(pad: UhidDualSense, gadget: _GadgetDoPad | None) -> None:
    if gadget is None or not gadget.leituras_falhas:
        return
    logger.warning("pad_usb_leitura_falhou", err=gadget.leitura_erro,
                   vezes=gadget.leituras_falhas, player=pad.player)
    gadget.leituras_falhas = 0


def _fio_do_gadget(pad: UhidDualSense) -> Callable[[int, int, threading.Event], None]:
    import select

    def atender(fd: int, despertador: int, pare: threading.Event) -> None:
        sondador = select.poll()
        sondador.register(fd, select.POLLIN | select.POLLPRI)
        sondador.register(despertador, select.POLLIN)
        while not pare.is_set():
            espera = _GADGET_VIGIA_S if not pad._started or pad._last_body is None else (
                pad._ate_a_batida()
            )
            gadget = pad._gadget
            com_fila = gadget is not None and bool(gadget.fila)
            try:
                sondador.modify(
                    fd, select.POLLIN | select.POLLPRI | (select.POLLOUT if com_fila else 0)
                )
                prontos = dict(sondador.poll(math.ceil(espera * 1000)))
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
            else:
                pad._bater()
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
    with pad._lock:
        gadget, fd = pad._gadget, pad._fd
        if gadget is None or fd is None or pad._gadget_caiu or pad._gadget_falhou:
            return False
        fila, agora = gadget.fila, pad.time_fn()
        if fila and _so_a_amostra_muda(fila[-1][1], report):
            fila[-1] = (agora, report)
            gadget.substituidos += 1
            gadget.substituidos_no_minuto += 1
        else:
            fila.append((agora, report))
        _podar_a_fila(pad, gadget)
        _dizer_o_minuto(pad, gadget, agora)
        if len(gadget.fila) > gadget.maior_fundura:
            gadget.maior_fundura = len(gadget.fila)
        if _escoar_a_fila(pad, gadget, fd):
            return True
        pad._last_body = None
        return False


def _podar_a_fila(pad: UhidDualSense, gadget: _GadgetDoPad) -> None:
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
    if not gadget.fila_cheia and agora - gadget.ultimo_log_fila >= _GADGET_LOG_FILA_S:
        logger.warning("pad_usb_fila_parada", player=pad.player, fila=len(fila) + podados,
                       teto_s=_GADGET_FILA_IDADE_S)
        gadget.ultimo_log_fila = agora
        gadget.episodio_logado = True
    gadget.fila_cheia += podados
    gadget.descartados += podados
    gadget.descartados_no_minuto += podados


_AS_BORDAS_DO_REPORT = (
    slice(0, 1),
    slice(2 + _SEQ_OFFSET, 1 + _MOTION_WINDOW_START),
    *(slice(1 + offset, 2 + offset) for offset in _TOUCH_POINT_OFFSETS),
    slice(1 + _MOTION_WINDOW_START + _MOTION_WINDOW_LEN, None),
)


def _so_a_amostra_muda(velho: bytes, novo: bytes) -> bool:
    return len(velho) == len(novo) and all(
        velho[borda] == novo[borda] for borda in _AS_BORDAS_DO_REPORT
    )


def _dizer_o_minuto(pad: UhidDualSense, gadget: _GadgetDoPad, agora: float) -> None:
    if gadget.minuto_desde == float("-inf"):
        gadget.minuto_desde = agora
    if agora - gadget.minuto_desde < _GADGET_LOG_FILA_S:
        return
    if gadget.descartados_no_minuto or gadget.substituidos_no_minuto:
        logger.info("pad_usb_fila_do_minuto", player=pad.player,
                    descartados=gadget.descartados_no_minuto,
                    substituidos=gadget.substituidos_no_minuto,
                    janela_s=round(agora - gadget.minuto_desde, 1))
    gadget.minuto_desde = agora
    gadget.descartados_no_minuto = 0
    gadget.substituidos_no_minuto = 0


def filas_dos_gadgets() -> list[dict[str, Any]]:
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
            "substituidos": gadget.substituidos,
        })
    return sorted(filas, key=lambda f: f["player"] if isinstance(f["player"], int) else 0)


def _escoar_a_fila(pad: UhidDualSense, gadget: _GadgetDoPad, fd: int) -> bool:
    fila = gadget.fila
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
    if gadget.fila_cheia and gadget.episodio_logado:
        logger.info("pad_usb_fila_escoou", player=pad.player, descartados=gadget.fila_cheia)
    gadget.fila_cheia = 0
    gadget.episodio_logado = False
    return True


def _acordar_o_fio_do_gadget(pad: UhidDualSense) -> None:
    despertador: tuple[int, int] | None = pad.__dict__.get("_despertador")
    if despertador is None:
        return
    with contextlib.suppress(OSError):
        os.write(despertador[1], b"f")


def _o_gadget_caiu(
    pad: UhidDualSense, gadget: _GadgetDoPad, falhas: int | None = None
) -> None:
    if falhas is None:
        falhas = gadget.falhas_seguidas
    if pad._gadget_caiu or (falhas - 1) % _GADGET_PERGUNTA_A_CADA:
        return
    if HIDRAW_DO_GADGET(gadget.serial) is None:
        pad._gadget_caiu = True
        pad.recolher_a_entrega()
        if pad._gadget is gadget:
            _largar_o_hidg(gadget)
        logger.warning("pad_usb_caiu_fica_o_uhid", gadget=gadget.gadget, player=pad.player)


def _largar_o_hidg(gadget: _GadgetDoPad) -> None:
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
    pedido = pad._pedido_ao_broker
    if pedido is not None:
        if _ler_o_pedido(pad, pedido):
            return True
        if pad._pedido_ao_broker is not None or not pedido.jogo_abriu:
            return False
    agora = pad.time_fn()
    if agora < pad._gadget_outra_vez_em:
        return False
    pad._gadget_outra_vez_em = agora + _GADGET_VARRE_S
    if pad.blueprint is None:
        pad._gadget_outra_vez = False
        return False
    pad._pedido_ao_broker = _PedidoAoBroker(pad, PEDIR_O_PAD_USB, jogo_antes=True)
    return False


def _ler_o_pedido(pad: UhidDualSense, pedido: _PedidoAoBroker) -> bool:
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
    pad._destruir_o_device()
    pad._sem_gadget = False
    pad._criar_o_device()
    sobra, pad._gadget_na_mao = pad._gadget_na_mao, None
    if sobra is not None:
        _DESCIDA_AO_BROKER.descer(sobra, pad)
    return True


class _PedidoAoBroker:
    def __init__(
        self,
        pad: UhidDualSense,
        pedir: Callable[[str, bytes, str, tuple[int, int]], _GadgetDoPad | None],
        *,
        jogo_antes: bool = False,
    ) -> None:
        self.serial: str | None = None
        self.jogo_abriu = False
        self._jogo_antes = jogo_antes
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
            if self._jogo_antes and JOGO_ABERTO():
                self.jogo_abriu = True
                argumentos = None
            else:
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
        return self._pronto.wait(segundos)

    def tomar(self) -> _GadgetDoPad | None:
        with self._trava:
            gadget, self._gadget = self._gadget, None
        return gadget

    def largar(self) -> None:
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
    def __init__(self, corpo: Callable[[], None], serial: str = "") -> None:
        self._corpo = corpo
        self.serial = serial

    def _soltar_na_casa(self) -> None:
        pass

    def _devolver_ao_broker(self) -> None:
        try:
            self._corpo()
        except Exception:
            logger.warning("pad_desfazer_falhou", exc_info=True)


class _DescidaAoBroker:
    def __init__(self) -> None:
        self._trava = threading.Condition()
        self._fila: collections.deque[tuple[object, Any]] = collections.deque()
        self._prometidas: list[tuple[object, object]] = []
        self._em_voo: tuple[object, Any] | None = None
        self._no_stop: list[tuple[object, Any]] = []
        self._depois: list[tuple[object, Callable[[], None]]] = []
        self._fio: threading.Thread | None = None

    def descer(self, gadget: _GadgetDoPad, dono: object) -> None:
        gadget._soltar_na_casa()
        self._enfileirar(dono, gadget)

    def desfazer(self, dono: object, corpo: Callable[[], None], serial: str = "") -> None:
        self._enfileirar(dono, _DesfazerDoPad(corpo, serial))

    def _enfileirar(self, dono: object, vez: Any) -> None:
        with self._trava:
            self._fila.append((dono, vez))
            if self._fio is None:
                self._fio = threading.Thread(
                    target=self._rodar, name="hefesto-pad-usb-descida", daemon=True
                )
                self._fio.start()

    def prometer(self, dono: object, pedido: object) -> None:
        with self._trava:
            self._prometidas.append((dono, pedido))

    def cumprir(self, dono: object, pedido: object, gadget: _GadgetDoPad | None) -> None:
        if gadget is not None:
            self.descer(gadget, dono)
        with self._trava:
            self._prometidas = [vez for vez in self._prometidas if vez[1] is not pedido]
            self._trava.notify_all()
        self._cumprir(dono)

    def _prometeu(self, dono: object) -> bool:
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
        with self._trava:
            if self._prometeu(dono) or any(vez[0] is dono for vez in self._pendentes()):
                self._depois.append((dono, depois))
                return
        depois()

    def _cumprir(self, dono: object) -> None:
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
        em_voo = [self._em_voo] if self._em_voo is not None else []
        return em_voo + self._no_stop + list(self._fila)

    def terminar(self, dono: object) -> None:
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
        with self._trava:
            return self._trava.wait_for(
                lambda: all(gadget.serial != serial for _, gadget in self._pendentes()),
                segundos,
            )

    def esperar_quem_desce(self, segundos: float) -> bool:
        with self._trava:
            return self._trava.wait_for(
                lambda: not self._pendentes() and not self._prometidas,
                segundos,
            )

    def esperar_tudo(self, segundos: float) -> bool:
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
    if not _DESCIDA_AO_BROKER.esperar(argumentos[0], _DESCIDA_DO_SERIAL_ESPERA_S):
        logger.info("pad_usb_pede_com_a_descida_em_voo", serial=argumentos[0])
    return pedir(*argumentos)


def _report_neutro(pad: UhidDualSense) -> bytes:
    body = bytearray(_INPUT_PAYLOAD_SIZE)
    body[_MOTION_WINDOW] = _MOTION_NEUTRAL
    body[_STATUS_OFFSET] = pad._status_byte
    body[_STATUS1_OFFSET] = pad._status1_byte
    body[0:6] = bytes(_AXES_NEUTRAL)
    body[_BUTTONS0_OFFSET] = _DPAD_NEUTRAL
    body[_SEQ_OFFSET] = (pad._seq + 1) & 0xFF
    return bytes([_INPUT_REPORT_USB]) + bytes(body)


def _nome_do_uhid_no_deposito(pad: UhidDualSense, mac: str | None = None) -> str:
    digitos = re.sub(r"[^0-9a-f]", "", (pad.mac if mac is None else mac).lower())
    return sd_notify.nome_no_deposito(
        "hefesto-uhid", f"{pad.product:04x}", f"{pad.player:02d}", digitos)


def _o_mac_do_nome(nome: str) -> str:
    digitos = nome.rsplit("-", 1)[-1]
    if len(digitos) != 12 or digitos.strip("0123456789abcdef"):
        return ""
    return ":".join(digitos[i:i + 2] for i in range(0, 12, 2))


def soltar_os_herdados_do_jogador(player: int, mac: str = "") -> list[str]:
    so_hex = re.sub(r"[^0-9a-f]", "", mac.lower())
    soltos: list[str] = []
    for nome in sd_notify.herdados_com_prefixo("hefesto-uhid-"):
        partes = nome.split("-")
        do_jogador = len(partes) == 5 and partes[3] == f"{player:02d}"
        do_endereco = len(partes) == 4 and bool(so_hex) and partes[3] == so_hex
        if not (do_jogador or do_endereco):
            continue
        fd = sd_notify.tomar_herdado(nome)
        if fd is None:
            continue
        _desfazer_o_fd(fd, nome)
        soltos.append(nome)
    if soltos:
        logger.info("uhid_herdado_solto_antes_do_novo", player=player, nomes=soltos)
    return soltos


def _desfazer_o_fd(
    fd: int, no_deposito: str | None = None, neutro: bytes | None = None
) -> None:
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
    pad._gadget_outra_vez = False
    _esquecer_a_recusa(pad)
    pad._destruir_o_device(
        (lambda corpo: _DESCIDA_AO_BROKER.desfazer(pad, corpo)) if adiar else None
    )


def _despir_se_parado(pad: UhidDualSense) -> None:
    if pad._fd is None:
        _MACS_DOS_VPADS_VIVOS.despir(pad)


def parar_fora_do_tique(pad: Any, *, estacionar: bool = True) -> None:
    if not isinstance(pad, UhidDualSense):
        sem_esperar = getattr(pad, "parar_sem_esperar", None)
        if sem_esperar is None:
            pad.stop()
            return
        resto = sem_esperar()
        if resto is not None:
            _DESCIDA_AO_BROKER.desfazer(pad, resto)
        return
    if not estacionar:
        pad.__dict__["_descer_com_o_jogo_aberto"] = True
    try:
        _parar_na_casa(pad, adiar=True)
    finally:
        pad.__dict__.pop("_descer_com_o_jogo_aberto", None)
    _DESCIDA_AO_BROKER.soltar(pad, lambda: _despir_se_parado(pad))
    logger.info("vpad_parou", player=pad.player)


def parar_de_vez(pad: Any) -> None:
    if isinstance(pad, UhidDualSense):
        pad.__dict__["_descer_com_o_jogo_aberto"] = True
    pad.stop()


def esperar_as_descidas(segundos: float = _DESCIDA_DO_SERIAL_ESPERA_S) -> bool:
    if _DESCIDA_AO_BROKER.esperar_tudo(segundos):
        return True
    logger.warning("pad_usb_descida_nao_terminou", segundos=segundos)
    return False


_USB_DO_VHCI = "/sys/devices/platform/vhci_hcd.*/usb*/*"
_O_KERNEL_SOLTA_EM_S = 3.0
_A_SAIR_DO_KERNEL: set[tuple[str, int]] = set()


def _anotar_no_kernel(serial: str) -> None:
    for caminho in glob.glob(f"{_USB_DO_VHCI}/serial"):
        with contextlib.suppress(OSError, UnicodeError):
            if Path(caminho).read_text(encoding="utf-8").strip().lower() == serial.lower():
                aparelho = os.path.dirname(caminho)
                _A_SAIR_DO_KERNEL.add((aparelho, os.stat(aparelho).st_ino))


def _segue_no_kernel(aparelho: str, no: int) -> bool:
    try:
        return os.stat(aparelho).st_ino == no
    except OSError:
        return False


def _esperar_o_kernel_soltar(teto: float) -> None:
    a_sair = set(_A_SAIR_DO_KERNEL)
    fim = min(teto, time.monotonic() + _O_KERNEL_SOLTA_EM_S)
    while ficam := sorted(vez[0] for vez in a_sair if _segue_no_kernel(*vez)):
        if time.monotonic() >= fim:
            logger.warning("pad_nasce_com_o_no_velho_no_kernel", nos=ficam)
            break
        time.sleep(0.005)
    _A_SAIR_DO_KERNEL.difference_update(a_sair)


def esperar_os_nos_que_saem(segundos: float = _DESCIDA_ESPERA_S) -> bool:
    teto = time.monotonic() + segundos
    if _DESCIDA_AO_BROKER.esperar_quem_desce(segundos):
        _esperar_o_kernel_soltar(teto)
        return True
    logger.warning("pad_nasce_com_o_no_velho_descendo", segundos=segundos)
    return False


def _soltar_o_gadget(pad: UhidDualSense, adiar: bool = False) -> bool:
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
    if falhou or gadget.hidraw is None or not pad.identity:
        _DESCIDA_AO_BROKER.descer(gadget, pad)
        return True
    identidade, lugar = pad.identity, pad.player
    de_vez = pad.__dict__.get("_descer_com_o_jogo_aberto", False) is True
    with contextlib.suppress(OSError):
        os.write(gadget.fd, _report_neutro(pad))

    def fica() -> bool:
        if de_vez or not JOGO_ABERTO():
            return False
        _GADGETS_ESTACIONADOS.estacionar(identidade, gadget, lugar)
        logger.info("pad_usb_espera_o_jogo_fechar", gadget=gadget.gadget, player=lugar)
        return True

    def na_fila() -> None:
        if not fica():
            gadget.desmontar()

    if adiar:
        _DESCIDA_AO_BROKER.desfazer(pad, na_fila, gadget.serial)
    elif not fica():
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
    "soltar_os_herdados_do_jogador",
    "uhid_available",
    "vpad_mac",
    "vpad_macs_do_aparelho",
]
