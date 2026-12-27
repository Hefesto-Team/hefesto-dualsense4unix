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
    PID_NINTENDO_PRO,
    PID_XBOX360,
    VENDOR_MICROSOFT,
    VENDOR_NINTENDO,
    VENDOR_SONY,
)
from hefesto_dualsense4unix.core.rumble import pedido_mais_forte
from hefesto_dualsense4unix.integrations import classe_do_rumble, entrega_a_parte
from hefesto_dualsense4unix.integrations import entrega_a_parte_filho as filho
from hefesto_dualsense4unix.integrations.virtual_pad import tirar_do_descanso
from hefesto_dualsense4unix.utils import sd_notify
from hefesto_dualsense4unix.utils.espera import prontos_para_ler
from hefesto_dualsense4unix.utils.logging_config import get_logger
from hefesto_dualsense4unix.utils.xdg_paths import fake_mode_enabled

logger = get_logger(__name__)

XBOX360_VENDOR = VENDOR_MICROSOFT
XBOX360_PRODUCT = PID_XBOX360
XBOX360_NAME = "Microsoft X-Box 360 pad (Hefesto - Dualsense4Unix virtual)"

DUALSENSE_VENDOR = VENDOR_SONY
DUALSENSE_PRODUCT = PID_DUALSENSE

DUALSENSE_NAME = "Sony Interactive Entertainment DualSense Wireless Controller"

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

NO_DO_UINPUT = "/dev/uinput"

_ESPERA_O_LOGIN = object()


class NoDePapel:
    fd = -1
    device = None

    def __init__(self, nome: str) -> None:
        logger.info("no_de_papel_no_modo_simulado", name=nome)

    def __getattr__(self, _nome: str) -> Callable[..., None]:
        return lambda *_a, **_k: None


@functools.cache
def _uinput_sem_no_proprio(base: type) -> type:
    class _UInputSemNoProprio(base):  # type: ignore[misc]
        def _find_device(self, _fd: int) -> None:
            return None

    _UInputSemNoProprio.__name__ = f"{base.__name__}SemNoProprio"
    return _UInputSemNoProprio

_CONFERE_O_LEITOR_S = 3.0

_MORTO_POR_SEGUIDAS = 2

FLAVORS: dict[str, dict[str, Any]] = {
    "dualsense": {
        "name": DUALSENSE_NAME,
        "vendor": DUALSENSE_VENDOR,
        "product": DUALSENSE_PRODUCT,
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


def a_conta_que_espera_o_login() -> str | None:
    from hefesto_dualsense4unix.integrations.a_acl_do_login import _estado_da_conta

    if not os.path.exists(NO_DO_UINPUT) or os.access(NO_DO_UINPUT, os.W_OK):
        return None
    estado = _estado_da_conta(os.getuid())
    return None if estado == "active" else estado


def o_no_espera_o_login(nome: str) -> bool:
    estado = a_conta_que_espera_o_login()
    if estado is None:
        return False
    logger.info("uinput_espera_o_login", no=NO_DO_UINPUT, estado=estado, name=nome)
    return True


def _fechar_o_no(device: Any, no_deposito: str | None) -> None:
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
    if not isinstance(flavor, str):
        return None
    key = flavor.strip().lower()
    if key in FLAVORS:
        return key
    return FLAVOR_SINONIMOS.get(key)


def nomes_de_flavor_aceitos() -> tuple[str, ...]:
    return tuple(sorted(set(FLAVORS) | set(FLAVOR_SINONIMOS)))


def normalize_flavor(flavor: str | None) -> str:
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

_SO_NA_ROUPA_NINTENDO = frozenset({"mic_btn"})

_BOTOES_DA_NINTENDO: dict[str, str] = {**BOTOES_POSICIONAIS, **_TRASEIRAS_DO_HID_PLAYSTATION}

_BOTOES_DA_SONY: dict[str, str] = {
    nome: codigo for nome, codigo in _BOTOES_DA_NINTENDO.items()
    if nome not in _SO_NA_ROUPA_NINTENDO
}

BOTOES_POR_FLAVOR: dict[str, dict[str, str]] = {
    "dualsense": _BOTOES_DA_SONY,
    "xbox": {**BUTTON_TO_UINPUT, **_TRASEIRAS_DO_XPAD},
    "nintendo": _BOTOES_DA_NINTENDO,
}


def _capacidades_ff(ecodes: Any) -> list[Any]:
    return [
        ecodes.FF_RUMBLE,
        ecodes.FF_PERIODIC,
        ecodes.FF_SQUARE,
        ecodes.FF_TRIANGLE,
        ecodes.FF_SINE,
        ecodes.FF_GAIN,
    ]


def _capacidades_padrao(*, with_ff: bool) -> dict[int, Any]:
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
    def __call__(self, *, with_ff: bool) -> dict[int, Any]: ...


CAPACIDADES_POR_FLAVOR: dict[str, _FabricaDeCapacidades] = {
    "dualsense": _capacidades_padrao,
    "xbox": _capacidades_padrao,
    "nintendo": _capacidades_procon,
}


def _build_capabilities(*, with_ff: bool, flavor: str = DEFAULT_FLAVOR) -> dict[int, Any]:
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
    fraco: int
    forte: int
    duracao_ms: int
    forma: classe_do_rumble.FormaDoPeriodico | None = None


@dataclass
class UinputGamepad(entrega_a_parte.PadAParte):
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
    _gatilhos_no_jogo: list[bool | None] = field(default_factory=lambda: [False, False])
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
        return self.aparelho or self.flavor

    def vestir(self, aparelho: str) -> None:
        if self._device is not None:
            raise RuntimeError("o pad já nasceu; vestir é antes do start()")
        spec = FLAVORS[aparelho]
        self.aparelho = aparelho
        self.name = spec["name"]
        self.vendor = spec["vendor"]
        self.product = spec["product"]

    def start(self) -> bool:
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
            if device is _ESPERA_O_LOGIN:
                return False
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
        so_hex = re.sub(r"[^0-9a-f]", "", (self.identidade or "").lower())
        if len(so_hex) != 12:
            return None
        return sd_notify.nome_no_deposito(
            "hefesto-uinput", self.mascara_no_jogo, f"{self.vendor:04x}{self.product:04x}",
            "ff1" if com_ff else "ff0", so_hex,
        )

    def _adotar_o_herdado(self) -> tuple[Any, bool] | None:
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
        fd = getattr(device, "fd", None)
        nome = self._nome_no_deposito(self._ff_supported)
        if isinstance(fd, int) and fd >= 0 and nome and sd_notify.guardar_descritor(fd, nome):
            self.__dict__["_no_deposito"] = nome

    def _iniciar_o_fio_da_vibracao(self) -> None:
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
            if not self.nada_a_entregar():
                tirar_do_descanso()

    def _create_device(self, *, with_ff: bool) -> Any | None:
        if fake_mode_enabled():
            return NoDePapel(self.name)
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
            if o_no_espera_o_login(self.name):
                return _ESPERA_O_LOGIN
            logger.warning("uinput_device_create_failed", err=str(exc), ff=with_ff)
            return None

    def stop(self) -> None:
        resto = self.parar_sem_esperar()
        if resto is not None:
            resto()

    def parar_sem_esperar(self) -> Callable[[], None] | None:
        fio = getattr(self, "_ff_fio", None)
        if self._device is None and fio is None:
            return None
        if fio is not None:
            self._ff_pare.set()
        with self._escrita_trava:
            self.recolher_a_entrega()
            device = self.__dict__.pop("_device", None)
            self._device = None
        no_deposito: str | None = self.__dict__.pop("_no_deposito", None)
        return lambda: self._terminar_a_parada(fio, device, no_deposito)

    def _terminar_a_parada(
        self, fio: threading.Thread | None, device: Any, no_deposito: str | None = None
    ) -> None:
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
        self._gatilhos_no_jogo = [False, False]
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
        return self._ff_supported

    @property
    def ff_play_count(self) -> int:
        return self._ff_play_count

    @property
    def ff_nao_nulo_count(self) -> int:
        return self._ff_nao_nulo_count

    @property
    def ff_maior_pedido(self) -> tuple[int, int]:
        return self._ff_maior_pedido

    @property
    def ff_descartado_count(self) -> int:
        return self._ff_descartado_count

    @property
    def onda_do_periodico(self) -> str | None:
        return self._ff_onda

    @property
    def ff_forma_do_periodico(self) -> dict[str, Any] | None:
        forma = self._ff_ultima_forma
        return None if forma is None else asdict(forma)

    @property
    def ff_por_classe(self) -> dict[str, int]:
        return dict(self._ff_linha.contagem)

    @property
    def ff_ultimos_trechos(self) -> list[tuple[str, int, int, int]]:
        return list(self._ff_linha.ultimos)

    @property
    def ff_last_sent(self) -> tuple[int, int]:
        return self._ff_last_sent

    @property
    def backend(self) -> str:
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
        with self._escrita_trava:
            self._comecar_o_quadro()
            self._eixos_ditos = (lx, ly, rx, ry, l2, r2)
            if not self._publicar():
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
        emitido = False
        for idx, code in enumerate((ec.ABS_X, ec.ABS_Y, ec.ABS_RX, ec.ABS_RY)):
            if last is None or axes[idx] != last[idx]:
                self._device.write(ec.EV_ABS, code, axes[idx])
                emitido = True
        for idx, code in ((4, ec.BTN_TL2), (5, ec.BTN_TR2)):
            antes = self._gatilhos_no_jogo[idx - 4]
            agora = self._gatilho_apertado(axes[idx], bool(antes))
            if agora != antes:
                self._gatilhos_no_jogo[idx - 4] = agora
                self._device.write(ec.EV_KEY, code, 1 if agora else 0)
                emitido = True
        if emitido:
            self._device.syn()
        self._last_axes = axes

    @staticmethod
    def _gatilho_apertado(valor: int, antes: bool) -> bool:
        if antes:
            return valor > LIMIAR_DO_GATILHO_SOLTO
        return valor >= LIMIAR_DO_GATILHO

    def forward_buttons(self, pressed: frozenset[str]) -> None:
        with self._escrita_trava:
            self._assumir_o_quadro()
            self._botoes_ditos = pressed
            if not self._publicar():
                self._forward_buttons(pressed)

    _eixos_ditos: tuple[int, int, int, int, int, int] = (128, 128, 128, 128, 0, 0)
    _botoes_ditos: frozenset[str] = frozenset()

    def _trava_da_entrega(self) -> threading.RLock:
        return self._escrita_trava

    def _no_da_entrega(self) -> tuple[int, int, int, bytes] | None:
        fd = getattr(self._device, "fd", None)
        if not isinstance(fd, int) or fd < 0 or self._ecodes is None:
            return None
        return filho.NO_UINPUT, fd, 0, self._os_codigos(self._ecodes)

    def _os_codigos(self, ec: Any) -> bytes:
        from hefesto_dualsense4unix.integrations.uhid_gamepad import ONDE_ESTAO_OS_BOTOES

        eixos = [ec.ABS_X, ec.ABS_Y, ec.ABS_RX, ec.ABS_RY]
        ditos = []
        if self.mascara_no_jogo == "nintendo":
            ditos = [(filho.GATILHO, onde, codigo, LIMIAR_DO_GATILHO, LIMIAR_DO_GATILHO_SOLTO)
                     for onde, codigo in ((4, ec.BTN_TL2), (5, ec.BTN_TR2))]
        else:
            eixos += [ec.ABS_Z, ec.ABS_RZ]
        ditos += [(filho.EIXO, onde, codigo, 0, 0) for onde, codigo in enumerate(eixos)]
        ditos += [(filho.HAT_X, 0, ec.ABS_HAT0X, 0, 0), (filho.HAT_Y, 0, ec.ABS_HAT0Y, 0, 0)]
        for onde, bits in ONDE_ESTAO_OS_BOTOES:
            for nome, bit in bits.items():
                codigo = self._resolve_evdev(nome, ec)
                if codigo is not None:
                    ditos.append((filho.BOTAO, onde, codigo, bit, 0))
        return b"".join(filho.CODIGO.pack(*dito) for dito in ditos)

    def _a_regra(self) -> bytes:
        from hefesto_dualsense4unix.integrations.uhid_gamepad import (
            corpo_dos_comandos,
            os_bits_dos_botoes,
        )

        return entrega_a_parte.regra(
            corpo_dos_comandos(self._eixos_ditos, self._botoes_ditos), self._passa,
            os_bits_dos_botoes(self._botoes_ditos ^ self._passa.crus), False)

    def _publicar(self) -> bool:
        entrega = self._entrega
        if entrega is None:
            return False
        if entrega.estado() != filho.ABERTO:
            self.recolher_a_entrega()
            return False
        return entrega.dizer(filho.OP_REGRA, self._a_regra())

    def _voltar_da_entrega(self, entrega: entrega_a_parte.Canal) -> None:
        from hefesto_dualsense4unix.integrations.uhid_gamepad import botoes_do_corpo

        if entrega.contas()[1]:
            corpo = entrega.corpo_no_jogo()
            lx, ly, rx, ry, l2, r2 = corpo[:6]
            self._last_axes = (lx, ly, rx, ry, l2, r2)
            self._last_buttons = botoes_do_corpo(corpo)
            self._gatilhos_no_jogo = [None, None]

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


    def nada_a_entregar(self) -> bool:
        fio = getattr(self, "_ff_fio", None)
        return not self._ff_supported or (
            fio is not None and fio.is_alive() and self._ff_last_sent == (0, 0)
            and not self._ff_playing and not self._ff_devidos)

    def pump_ff(self) -> None:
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
        try:
            atraso_ms = int(getattr(effect.ff_replay, "delay", 0) or 0)
        except (TypeError, ValueError):
            return 0.0
        return max(0, atraso_ms) / 1000.0

    def _start_ff_effect(self, effect_id: int, *, repeats: int) -> None:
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
        inicio = self._ff_inicio.pop(effect_id, None)
        self._ff_playing.pop(effect_id, None)
        if inicio is not None and self.time_fn() < inicio:
            self._ff_devidos.discard(effect_id)

    def _soltar_o_motor_do_jogo_morto(self) -> None:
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
        if self._device is None:
            return None
        ultimo = self._last_axes
        entrega = self._entrega
        if entrega is not None and entrega.contas()[1]:
            lx, ly, rx, ry = entrega.corpo_no_jogo()[:4]
            return lx, ly, rx, ry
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
