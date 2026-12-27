from __future__ import annotations

import contextlib
import fcntl
import math
import os
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, ClassVar

from hefesto_dualsense4unix.core import banco_do_udev
from hefesto_dualsense4unix.core import o_dono_do_evento as _ode
from hefesto_dualsense4unix.core.demora_do_aperto import DEMORAS, chave_do_leitor
from hefesto_dualsense4unix.core.numeros_da_sony import PIDS_DUALSENSE, VENDOR_SONY
from hefesto_dualsense4unix.utils.escrita_inteira import (
    correr_fora_do_laco,
    juntar_sem_parar_o_laco,
    no_fio_do_laco,
)
from hefesto_dualsense4unix.utils.espera import (
    caido_ou_acordado,
    prontos_ou_acordado,
    prontos_para_ler,
)
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)

DUALSENSE_VENDOR = VENDOR_SONY
DUALSENSE_PIDS = set(PIDS_DUALSENSE)

FAMILIA_SONY = "sony"
FAMILIA_PRO = "pro"
FAMILIA_8BITDO = "8bitdo"

_SUFIXO_DO_NO_DE_MOVIMENTO_NINTENDO = "(IMU)"

_VERSAO_DO_8BITDO = 0x0200

DUALSENSE_GYRO_RES_PER_DEG_S = 1024

DUALSENSE_ACC_RES_PER_G = 8192


EIXO_MAX_HEFESTO = 255

BORDAS_GUARDADAS = 64

PRAZO_DO_PRIMEIRO_RELATORIO_S = 0.25

Borda = tuple[int, str, bool, float]


def _instante_do(evento: Any) -> float:
    sec, usec = getattr(evento, "sec", None), getattr(evento, "usec", None)
    if isinstance(sec, int | float) and isinstance(usec, int | float):
        return float(sec) + float(usec) / 1e6
    return time.time()


@dataclass
class EvdevSnapshot:
    l2_raw: int = 0
    r2_raw: int = 0
    lx: int = 128
    ly: int = 128
    rx: int = 128
    ry: int = 128
    buttons_pressed: frozenset[str] = field(default_factory=frozenset)
    apertos: dict[str, int] = field(default_factory=dict)
    bordas: tuple[Borda, ...] = ()


@dataclass(frozen=True)
class EixoAbsoluto:
    minimo: int = 0
    maximo: int = 0
    flat: int = 0
    fuzz: int = 0
    resolucao: int = 0

    @property
    def e_a_faixa_do_dualsense(self) -> bool:
        return self.minimo == 0 and self.maximo == EIXO_MAX_HEFESTO


def normalizar_eixo(valor: int, faixa: EixoAbsoluto | None) -> int:
    if faixa is None or faixa.maximo <= faixa.minimo or faixa.e_a_faixa_do_dualsense:
        return valor & 0xFF
    span = faixa.maximo - faixa.minimo
    cru = min(max(valor, faixa.minimo), faixa.maximo)
    return ((cru - faixa.minimo) * (2 * EIXO_MAX_HEFESTO) + span) // (2 * span)


def teclas_do_kernel(dev: Any) -> frozenset[int] | None:
    try:
        return frozenset(int(code) for code in dev.active_keys())
    except Exception as exc:
        logger.debug("evdev_abertura_sem_teclas", err=str(exc))
        return None


def faixas_de_eixo(caps: Any, ev_abs: int) -> dict[int, EixoAbsoluto]:
    faixas: dict[int, EixoAbsoluto] = {}
    try:
        entradas = caps.get(ev_abs, ())
    except Exception:
        return faixas
    if not isinstance(entradas, (list, tuple)):
        return faixas
    for entrada in entradas:
        if isinstance(entrada, tuple) and len(entrada) == 2:
            code, info = entrada
        else:
            code, info = entrada, None
        with contextlib.suppress(Exception):
            faixas[int(code)] = EixoAbsoluto(
                minimo=int(getattr(info, "min", 0) or 0),
                maximo=int(getattr(info, "max", 0) or 0),
                flat=int(getattr(info, "flat", 0) or 0),
                fuzz=int(getattr(info, "fuzz", 0) or 0),
                resolucao=int(getattr(info, "resolution", 0) or 0),
            )
    return faixas


def posicoes_de_eixo(caps: Any, ev_abs: int) -> dict[int, int]:
    posicoes: dict[int, int] = {}
    try:
        entradas = caps.get(ev_abs, ())
    except Exception:
        return posicoes
    if not isinstance(entradas, (list, tuple)):
        return posicoes
    for entrada in entradas:
        if not (isinstance(entrada, tuple) and len(entrada) == 2):
            continue
        code, info = entrada
        valor = getattr(info, "value", None)
        if valor is None or isinstance(valor, bool):
            continue
        with contextlib.suppress(Exception):
            posicoes[int(code)] = int(valor)
    return posicoes


def _read_input_attr(device_dir: str, attr: str) -> str:
    try:
        with open(f"{device_dir}/{attr}", encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def _is_virtual_evdev(event_path: str) -> bool:
    import os

    from hefesto_dualsense4unix.integrations import pad_usb

    try:
        name = os.path.basename(event_path)
        link = os.path.realpath(f"/sys/class/input/{name}/device")
    except Exception:
        return False
    if "/devices/virtual/" not in link:
        if not pad_usb.sob_o_vhci(link):
            return False
        return pad_usb.e_pad_nosso(
            link, phys=_read_input_attr(link, "phys"), uniq=_read_input_attr(link, "uniq")
        )
    if "/misc/uhid/" not in link:
        return True
    phys = _read_input_attr(link, "phys")
    uniq = _read_input_attr(link, "uniq")
    if not phys and not uniq:
        return True
    return pad_usb.e_pad_nosso(link, phys=phys, uniq=uniq)


def libinput_ignora_device(event_path: Path | str | None) -> bool:
    if event_path is None:
        return False
    try:
        st = os.stat(event_path)
    except OSError:
        return False
    valor = banco_do_udev.propriedade_do_devnum("c", st.st_rdev, "LIBINPUT_IGNORE_DEVICE")
    return valor is not None and valor not in ("", "0")


_ABRIDOR_DO_BROKER: Any = None
_ABRIDOR_LOCK = threading.Lock()
_CLIENTE_DO_BROKER: Any = None
SYS_CLASS_INPUT = "/sys/class/input"


def _abridor_do_broker() -> Any:
    global _CLIENTE_DO_BROKER
    if _ABRIDOR_DO_BROKER is not None:
        return _ABRIDOR_DO_BROKER
    with _ABRIDOR_LOCK:
        if _CLIENTE_DO_BROKER is None:
            from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
                HidrawBrokerClient,
            )

            _CLIENTE_DO_BROKER = HidrawBrokerClient()
        return _CLIENTE_DO_BROKER.open_fd


def _no_de_dualsense_no_sysfs(caminho: str) -> bool:
    base = os.path.basename(caminho)
    try:
        with open(f"{SYS_CLASS_INPUT}/{base}/device/id/vendor", encoding="ascii") as fh:
            vendor = int(fh.read().strip(), 16)
        with open(f"{SYS_CLASS_INPUT}/{base}/device/id/product", encoding="ascii") as fh:
            product = int(fh.read().strip(), 16)
    except (OSError, ValueError):
        return False
    return _e_um_dualsense(vendor, product)


def _e_um_dualsense(vendor: int, product: int) -> bool:
    return vendor == DUALSENSE_VENDOR and product in DUALSENSE_PIDS


DEV_INPUT_DIR = "/dev/input"


def _ha_broker_para_pedir() -> bool:
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
        DEFAULT_SOCKET_PATH,
        SOCKET_PATH_ENV,
    )

    return os.path.exists(os.environ.get(SOCKET_PATH_ENV, DEFAULT_SOCKET_PATH))


def _nos_de_evento(list_devices: Any) -> list[str]:
    import glob

    abertos = [str(c) for c in list_devices()]
    if not _ha_broker_para_pedir():
        return abertos
    vistos = set(abertos)
    fechados = [
        caminho
        for caminho in glob.glob(f"{DEV_INPUT_DIR}/event*")
        if caminho not in vistos
        and not os.access(caminho, os.R_OK | os.W_OK)
        and _no_de_dualsense_no_sysfs(caminho)
    ]
    return abertos + fechados


_BTN_GAMEPAD = 0x130


def _controles_por_ler(lidos: list[str]) -> set[str]:
    import glob

    return {
        caminho
        for caminho in set(glob.glob(f"{DEV_INPUT_DIR}/event*")).difference(lidos)
        if _tecla_no_sysfs(caminho, _BTN_GAMEPAD) and not _is_virtual_evdev(caminho)
    }


def _tecla_no_sysfs(caminho: str, tecla: int) -> bool | None:
    import struct

    base = os.path.basename(caminho)
    try:
        with open(
            f"{SYS_CLASS_INPUT}/{base}/device/capabilities/key", encoding="ascii"
        ) as fh:
            palavras = fh.read().split()
    except OSError:
        return None
    bits = struct.calcsize("l") * 8
    indice, deslocamento = divmod(tecla, bits)
    palavras = list(reversed(palavras))
    if indice >= len(palavras):
        return False
    try:
        return bool((int(palavras[indice], 16) >> deslocamento) & 1)
    except ValueError:
        return None


def _sysfs_tem_tecla(caminho: str, tecla: int) -> bool:
    return _tecla_no_sysfs(caminho, tecla) is not False


def _gamepad_do_dualsense_no_sysfs(
    caminho: str,
) -> tuple[int, int, int, str, str] | None:
    base = os.path.basename(caminho)
    raiz = f"{SYS_CLASS_INPUT}/{base}/device"
    try:
        with open(f"{raiz}/id/vendor", encoding="ascii") as fh:
            vendor = int(fh.read().strip(), 16)
        with open(f"{raiz}/id/product", encoding="ascii") as fh:
            product = int(fh.read().strip(), 16)
        if vendor != DUALSENSE_VENDOR or product not in DUALSENSE_PIDS:
            return None
        if _tecla_no_sysfs(caminho, _BTN_GAMEPAD) is not True:
            return None
        with open(f"{raiz}/id/bustype", encoding="ascii") as fh:
            bustype = int(fh.read().strip(), 16)
        with open(f"{raiz}/name", encoding="utf-8", errors="replace") as fh:
            nome = fh.read().strip()
        with open(f"{raiz}/uniq", encoding="utf-8", errors="replace") as fh:
            uniq = fh.read().strip()
    except (OSError, ValueError):
        return None
    return vendor, product, bustype, nome, uniq


def _input_device_do_fd(fd: int, caminho: str) -> Any:
    import evdev._input as _input
    from evdev import InputDevice
    from evdev.device import DeviceInfo

    os.set_blocking(fd, False)
    dev = InputDevice.__new__(InputDevice)
    dev.path = caminho
    dev.fd = fd
    try:
        info_res = _input.ioctl_devinfo(fd)
        dev.info = DeviceInfo(*info_res[:4])
        dev.name = info_res[4]
        dev.phys = info_res[5]
        dev.uniq = info_res[6]
        dev.version = _input.ioctl_EVIOCGVERSION(fd)
        dev._rawcapabilities = _input.ioctl_capabilities(fd)
        dev.ff_effects_count = _input.ioctl_EVIOCGEFFECTS(fd)
    except Exception:
        with contextlib.suppress(Exception):
            dev.close()
        raise
    return dev


def abrir_input_device(
    path: Path | str, *, pede_ao_broker: Any = None
) -> Any:
    from evdev import InputDevice

    caminho = str(path)
    try:
        return InputDevice(caminho)
    except PermissionError:
        if not _no_de_dualsense_no_sysfs(caminho):
            raise
        if pede_ao_broker is not None and not pede_ao_broker(caminho):
            raise
        fd: int | None = None
        with contextlib.suppress(Exception):
            fd = _abridor_do_broker()(caminho)
        if fd is None:
            raise
        dev = _input_device_do_fd(fd, caminho)
        logger.debug("evdev_aberto_pelo_broker", path=caminho)
        return dev


def _event_num(path: Path) -> int:
    import re

    m = re.search(r"(\d+)$", path.name)
    return int(m.group(1)) if m else 0


class InputDirWatch:
    def __init__(self, root: str = "/dev/input", *, dono: Any = None) -> None:
        self._root = root
        self._dono = dono
        self._last: frozenset[str] | None = None
        self._ficha: tuple[int, ...] | None = None
        self.nasceu = False

    def poll(self) -> bool:
        import os

        dono = self._dono if self._dono is not None else _ode.dono_armado()
        ficha = (
            dono.ficha((self._root, _ode.NOMES), (self._root, _ode.CRIACOES))
            if dono is not None
            else None
        )
        if ficha is not None:
            anterior = self._ficha
            changed = ficha != anterior
            self.nasceu = changed and (
                anterior is None or anterior[0] != ficha[0] or anterior[2] != ficha[2]
            )
            self._ficha = ficha
            self._last = None
            return changed
        self._ficha = None
        try:
            current = frozenset(os.listdir(self._root))
        except OSError:
            current = frozenset()
        changed = current != self._last
        self.nasceu = bool(current - (self._last or frozenset()))
        self._last = current
        return changed


def discover_dualsense_evdevs() -> dict[str, Path]:
    return {
        gp.identidade: Path(gp.evdev_path)
        for gp in discover_gamepads(com_sysfs=False)
        if gp.especie == ESPECIE_DUALSENSE
    }


def find_all_dualsense_evdevs() -> list[Path]:
    return sorted(discover_dualsense_evdevs().values(), key=_event_num)


_TRAVA_DA_LIGACAO = threading.Lock()


def ligar_ao_primario(dono: Any) -> None:
    if not dono._evdev_por_ligar:
        return
    with _TRAVA_DA_LIGACAO:
        if not dono._evdev_por_ligar:
            return
        dono._evdev_por_ligar = False
        leitor = dono._evdev
        leitor.retarget(dono.primary_uniq)
        leitor.refresh_device()
        if leitor.is_available():
            leitor.start()
            logger.info("controller_primary_bound", transport=dono._transport, with_evdev=True)
        else:
            logger.info(
                "controller_primary_bound",
                transport=dono._transport,
                with_evdev=False,
                hint="input pode ficar zerado se kernel hid_playstation capturar evdev",
            )


def find_dualsense_evdev() -> Path | None:
    paths = find_all_dualsense_evdevs()
    return paths[0] if paths else None


_BUS_NAMES: dict[int, str] = {0x03: "usb", 0x05: "bluetooth"}

_SYSFS_WALK_MAX_LEVELS = 10


def _bus_name(bustype: int) -> str:
    return _BUS_NAMES.get(bustype, f"0x{bustype:02x}")


def _sysfs_driver_hidraw(device_dir: str) -> tuple[str | None, str | None]:
    import os

    driver: str | None = None
    hidraw: str | None = None
    current = device_dir
    for _ in range(_SYSFS_WALK_MAX_LEVELS):
        if driver is None:
            drv_link = os.path.join(current, "driver")
            if os.path.islink(drv_link):
                with contextlib.suppress(OSError):
                    driver = os.path.basename(os.path.realpath(drv_link)) or None
        if hidraw is None:
            hidraw_dir = os.path.join(current, "hidraw")
            if os.path.isdir(hidraw_dir):
                nodes: list[str] = []
                with contextlib.suppress(OSError):
                    nodes = sorted(
                        n for n in os.listdir(hidraw_dir) if n.startswith("hidraw")
                    )
                if nodes:
                    hidraw = f"/dev/{nodes[0]}"
        if driver is not None and hidraw is not None:
            break
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return driver, hidraw


def _external_device_sysfs(event_path: str) -> tuple[str | None, str | None]:
    import os

    try:
        name = os.path.basename(event_path)
        device_dir = os.path.realpath(f"/sys/class/input/{name}/device")
    except Exception:
        return None, None
    return _sysfs_driver_hidraw(device_dir)


def _is_synthetic_uniq(uniq_raw: str | None, vendor: int, product: int) -> bool:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    hexs = norm_mac(uniq_raw)
    if hexs is None or len(hexs) != 12:
        return False
    return hexs[:10] == f"02{vendor:04x}{product:04x}"


def _evdev_owner_dir(event_path: str) -> str | None:
    import os

    try:
        name = os.path.basename(event_path)
        device_dir = os.path.realpath(f"/sys/class/input/{name}/device")
    except Exception:
        return None
    if not device_dir:
        return None
    parent = os.path.dirname(device_dir)
    if os.path.basename(parent) == "input":
        return os.path.dirname(parent) or None
    return device_dir


def _external_dedup_key(
    event_path: str, uniq_raw: str, vendor: int, product: int
) -> str:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    mac = norm_mac(uniq_raw)
    if mac is not None and not _is_synthetic_uniq(uniq_raw, vendor, product):
        return mac
    dono = _evdev_owner_dir(event_path)
    return f"dev:{dono}" if dono else f"path:{event_path}"


ESPECIE_DUALSENSE = "dualsense"
ESPECIE_EXTERNAL = "external"


@dataclass(frozen=True)
class GamepadDescoberto:
    especie: str
    identidade: str
    evdev_path: str
    name: str
    vid: str
    pid: str
    bus: str
    uniq: str | None
    driver: str | None
    hidraw: str | None
    eixos: dict[int, EixoAbsoluto] = field(default_factory=dict)

    def como_entrada_de_inventario(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "vid": self.vid,
            "pid": self.pid,
            "bus": self.bus,
            "uniq": self.uniq,
            "driver": self.driver,
            "evdev_path": self.evdev_path,
            "hidraw": self.hidraw,
        }


def _int_ou(valor: Any, reserva: int) -> int:
    try:
        return int(valor)
    except Exception:
        return reserva


_INVENTARIO_PELA_GERACAO: dict[
    tuple[bool, str | None, bool],
    tuple[tuple[int, ...], tuple[GamepadDescoberto, ...], frozenset[str]],
] = {}
_INVENTARIO_TRAVA = threading.Lock()


def _esquecer_o_inventario() -> None:
    with _INVENTARIO_TRAVA:
        _INVENTARIO_PELA_GERACAO.clear()


_ode.ao_desarmar(_esquecer_o_inventario)


def _ficha_da_descoberta(com_sysfs: bool) -> tuple[int, ...] | None:
    dono = _ode.dono_armado()
    if dono is None or os.path.normpath(DEV_INPUT_DIR) != dono.raiz_das_entradas:
        return None
    pedidos = [
        (dono.raiz_das_entradas, _ode.NOMES),
        (dono.raiz_das_entradas, _ode.PERMISSOES),
    ]
    if com_sysfs:
        pedidos.append((dono.raiz_dos_nos, _ode.NOMES))
    return dono.ficha(*pedidos)


def _copia_do_descoberto(gp: GamepadDescoberto) -> GamepadDescoberto:
    return replace(gp, eixos=dict(gp.eixos))


def discover_gamepads(
    *, com_sysfs: bool = True, especie: str | None = None, fechados: set[str] | None = None
) -> list[GamepadDescoberto]:
    if especie not in (None, ESPECIE_DUALSENSE, ESPECIE_EXTERNAL):
        raise ValueError(f"discover_gamepads: espécie desconhecida {especie!r}")
    try:
        from evdev import ecodes, list_devices
    except ImportError:
        return []
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    ficha = _ficha_da_descoberta(com_sysfs)
    chave = (com_sysfs, especie, ficha is not None and _ha_broker_para_pedir())
    if ficha is not None:
        with _INVENTARIO_TRAVA:
            guardado = _INVENTARIO_PELA_GERACAO.get(chave)
        if guardado is not None and guardado[0] == ficha:
            if fechados is not None:
                fechados |= guardado[2]
            return [_copia_do_descoberto(gp) for gp in guardado[1]]
    houve_falha = False

    encontrados: dict[tuple[str, str], GamepadDescoberto] = {}
    lidos = _nos_de_evento(list_devices)
    por_ler = _controles_por_ler(lidos)
    for path in sorted(lidos, key=lambda p: _event_num(Path(p))):
        if _is_virtual_evdev(path):
            continue
        if especie == ESPECIE_EXTERNAL and _no_de_dualsense_no_sysfs(path):
            continue
        if not _sysfs_tem_tecla(path, _BTN_GAMEPAD):
            continue
        lido = _gamepad_do_dualsense_no_sysfs(path)
        if lido is not None:
            if especie is not None and especie != ESPECIE_DUALSENSE:
                continue
            vendor, product, bustype, nome, uniq_raw = lido
            identidade = norm_mac(uniq_raw) or f"path:{path}"
            driver, hidraw = (
                _external_device_sysfs(path) if com_sysfs else (None, None)
            )
            encontrados.setdefault(
                (ESPECIE_DUALSENSE, identidade),
                GamepadDescoberto(
                    especie=ESPECIE_DUALSENSE,
                    identidade=identidade,
                    evdev_path=str(path),
                    name=nome,
                    vid=f"{vendor:04x}",
                    pid=f"{product:04x}",
                    bus=_bus_name(bustype),
                    uniq=uniq_raw or None,
                    driver=driver,
                    hidraw=hidraw,
                ),
            )
            continue
        try:
            dev = abrir_input_device(
                path,
                pede_ao_broker=lambda c: _sysfs_tem_tecla(c, _BTN_GAMEPAD),
            )
            try:
                vendor = int(dev.info.vendor)
                product = int(dev.info.product)
                caps = dev.capabilities()
                buttons = caps.get(ecodes.EV_KEY, [])
                if not (
                    ecodes.BTN_GAMEPAD in buttons or ecodes.BTN_SOUTH in buttons
                ):
                    continue
                uniq_raw = str(getattr(dev, "uniq", "") or "").strip()
                if vendor == DUALSENSE_VENDOR and product in DUALSENSE_PIDS:
                    especie_do_no = ESPECIE_DUALSENSE
                    identidade = norm_mac(uniq_raw) or f"path:{path}"
                else:
                    especie_do_no = ESPECIE_EXTERNAL
                    identidade = _external_dedup_key(path, uniq_raw, vendor, product)
                if especie is not None and especie_do_no != especie:
                    continue
                driver, hidraw = (
                    _external_device_sysfs(path) if com_sysfs else (None, None)
                )
                encontrados.setdefault(
                    (especie_do_no, identidade),
                    GamepadDescoberto(
                        especie=especie_do_no,
                        identidade=identidade,
                        evdev_path=str(path),
                        name=str(getattr(dev, "name", "") or ""),
                        vid=f"{vendor:04x}",
                        pid=f"{product:04x}",
                        bus=_bus_name(_int_ou(getattr(dev.info, "bustype", 0), 0)),
                        uniq=uniq_raw or None,
                        driver=driver,
                        hidraw=hidraw,
                        eixos=faixas_de_eixo(caps, ecodes.EV_ABS),
                    ),
                )
            finally:
                dev.close()
        except Exception:
            houve_falha = True
            por_ler.add(str(path))
            continue
    if fechados is not None:
        fechados |= por_ler
    if ficha is not None and not houve_falha:
        with _INVENTARIO_TRAVA:
            _INVENTARIO_PELA_GERACAO[chave] = (
                ficha,
                tuple(_copia_do_descoberto(gp) for gp in encontrados.values()),
                frozenset(por_ler),
            )
    return list(encontrados.values())


def _no_que_abre(caminho: str) -> bool:
    if os.access(caminho, os.R_OK | os.W_OK):
        return True
    return _no_de_dualsense_no_sysfs(caminho) and _ha_broker_para_pedir()


def _e_o_no_de(no: Path, identidade: str) -> bool:
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    caminho = str(no)
    uniq = _read_input_attr(f"{SYS_CLASS_INPUT}/{no.name}/device", "uniq")
    if norm_mac(uniq) != identidade or not _tecla_no_sysfs(caminho, _BTN_GAMEPAD):
        return False
    return not _is_virtual_evdev(caminho) and no.exists() and _no_que_abre(caminho)


def _no_pelo_uniq(identidade: str) -> Path | None:
    import glob

    nos = sorted(map(Path, glob.glob(f"{DEV_INPUT_DIR}/event*")), key=_event_num)
    return next((no for no in nos if _e_o_no_de(no, identidade)), None)


def _e_endereco(identidade: str) -> bool:
    return len(identidade) == 12 and set(identidade) <= set("0123456789abcdef")


def localizar_node_por_identidade(identidade: str) -> Path | None:
    achado = _no_pelo_uniq(identidade)
    if achado is not None or (_e_endereco(identidade) and os.path.isdir(SYS_CLASS_INPUT)):
        return achado
    for gp in discover_gamepads(com_sysfs=False):
        if gp.identidade == identidade:
            return Path(gp.evdev_path)
    return None


def discover_external_gamepads() -> list[dict[str, Any]]:
    return [
        gp.como_entrada_de_inventario()
        for gp in discover_gamepads(especie=ESPECIE_EXTERNAL)
        if gp.especie == ESPECIE_EXTERNAL
    ]


def _posicao_no_kernel(dev: Any, code: int) -> int | None:
    try:
        return int(dev.absinfo(code).value)
    except OSError as exc:
        logger.debug("evdev_eixo_ilegivel", codigo=code, err=str(exc))
        return None


_EVIOCGRAB = 0x40044590


def soltar_no_kernel(dev: Any) -> None:
    if type(dev).__module__.startswith("evdev"):
        fcntl.ioctl(dev.fd, _EVIOCGRAB, 0)
    else:
        dev.ungrab()


_A_SOLTAR: dict[str, _EvdevReconnectLoop] = {}


class NascimentoDoFio:
    def __init__(self) -> None:
        self._vez = threading.Lock()
        self._por_nascer: Any = None
        self._gorou: Any = None

    def nascer(self, fio: threading.Thread) -> None:
        self._por_nascer = fio
        if not (no_fio_do_laco() and correr_fora_do_laco(lambda: self._partir(fio))):
            self._partir(fio)

    def _partir(self, fio: threading.Thread) -> None:
        try:
            fio.start()
        except BaseException:
            self._gorou = fio
            logger.warning("fio_do_leitor_nao_nasceu", fio=fio.name, exc_info=True)
            raise

    def espera(self, fio: Any) -> bool:
        return fio is not None and self._por_nascer is fio and self._gorou is not fio

    def largar(self, fio: Any) -> bool:
        with self._vez:
            if fio is None or self._por_nascer is not fio:
                return False
            self._por_nascer = None
            return True

    def viver(self, alvo: Any) -> None:
        if self.largar(threading.current_thread()):
            alvo()


class _EvdevReconnectLoop:
    _device_path: Path | None
    _stop_flag: threading.Event
    _thread: threading.Thread | None
    _reopen_flag: threading.Event
    _wake_lock: threading.Lock
    _wake_r: int
    _wake_w: int
    _active_dev: Any = None
    _grab: bool = False
    _soltando: bool = False
    _fechando: bool = False
    _stale_watch: Any = None
    _espera_sem_no: Any = None
    _THREAD_NAME: ClassVar[str] = "hefesto-evdev-base"
    _SELECT_TIMEOUT_S: ClassVar[float] = 0.5

    _CONFERIR_MUDO_S: ClassVar[float] = 2.0

    _CONFIRMAR_MUDO: ClassVar[int] = 2

    _TOLERANCIA_MUDO: ClassVar[int] = 2

    _TETO_SEM_AVISO_S: ClassVar[float] = 60.0

    _BUSCAS_DEPOIS_DO_AVISO: ClassVar[int] = 5

    _PASSO_LOGO_S: ClassVar[float] = 0.05

    _FOLGA_DO_AUSENTE: ClassVar[float] = 1.05

    _LOGO_POR_S: ClassVar[float] = 3.0

    _LEITURA_FIRME_S: ClassVar[float] = 0.1

    _RELE_O_KERNEL_NO_BURACO: ClassVar[bool] = False
    _no_buraco: bool = False
    _relido: bool = False
    _no_tique: bool = False

    def __init__(self) -> None:
        self._reopen_flag = threading.Event()
        self._wake_lock = threading.Lock()
        self._leitura_lock = threading.Lock()
        self._wake_r, self._wake_w = -1, -1
        self._grab = False
        self._grab_state: str = "off"
        self._vez_da_captura = threading.Lock()
        self._vez_de_juntar = threading.Lock()
        self._nascimento = NascimentoDoFio()

    @staticmethod
    def _novo_wake_pipe() -> tuple[int, int]:
        r, w = os.pipe()
        os.set_blocking(r, False)
        os.set_blocking(w, False)
        return r, w

    def _wake(self) -> None:
        with self._wake_lock:
            if self._wake_w >= 0:
                with contextlib.suppress(OSError):
                    os.write(self._wake_w, b"w")

    def _drain_wake(self) -> None:
        with contextlib.suppress(OSError):
            while os.read(self._wake_r, 64):
                pass

    def _close_wake_pipe(self) -> None:
        with self._wake_lock:
            for attr in ("_wake_r", "_wake_w"):
                fd = getattr(self, attr, -1)
                if fd >= 0:
                    with contextlib.suppress(OSError):
                        os.close(fd)
                    setattr(self, attr, -1)

    def _wait_ready(self, dev: Any) -> list[Any]:
        if self._no_tique:
            return caido_ou_acordado(dev.fd, self._wake_r, self._SELECT_TIMEOUT_S)
        return prontos_ou_acordado(dev.fd, self._wake_r, self._SELECT_TIMEOUT_S)

    def ler_no_tique(self, ligado: bool) -> None:
        if self._no_tique == ligado:
            return
        try:
            if not ligado:
                self._no_kernel(self._voltar_ao_vivo)
        finally:
            self._no_tique = ligado
            self._wake()

    def foto_do_kernel(self) -> None:
        if self._no_tique:
            self._no_kernel(self._copiar_do_kernel)

    def _no_kernel(self, gesto: Any) -> None:
        with getattr(self, "_leitura_lock", contextlib.nullcontext()):
            dev = self._active_dev
            if dev is None:
                return
            try:
                gesto(dev)
            except OSError as exc:
                self.request_reopen(reason=f"tique:{type(exc).__name__}")

    def _copiar_do_kernel(self, dev: Any) -> None:
        ...

    def _voltar_ao_vivo(self, dev: Any) -> None:
        with contextlib.suppress(BlockingIOError):
            while os.read(dev.fd, 4096):
                pass
        self._copiar_do_kernel(dev)

    def _find_device(self) -> Path | None:  # pragma: no cover
        raise NotImplementedError

    def _handle_event(self, event: Any, ecodes: Any) -> None:  # pragma: no cover
        raise NotImplementedError

    def _reset_on_disconnect(self) -> None:  # pragma: no cover
        raise NotImplementedError

    @property
    def grab_state(self) -> str:
        if self._grab:
            return "pending" if self._soltando or self._grab_state == "off" else self._grab_state
        return "off" if self._soltando or self._grab_state == "failed" else self._grab_state

    def set_grab(self, grab: bool) -> bool:
        self._grab = grab
        dev = self._active_dev
        if dev is None:
            self._grab_state = "pending" if grab else "off"
            return True
        if not grab and self._grab_state == "held":
            _A_SOLTAR[_no_do(dev)] = self
            self._soltando = True
        demora = not grab or self._vez_da_captura.locked() or self._outro_que_solta(dev)
        if demora and no_fio_do_laco() and correr_fora_do_laco(self._acertar_a_captura):
            return True
        return self._acertar_a_captura()

    def _outro_que_solta(self, dev: Any) -> _EvdevReconnectLoop | None:
        outro = _A_SOLTAR.get(_no_do(dev))
        return None if outro is self else outro

    def _acertar_a_captura(self) -> bool:
        with self._vez_da_captura:
            dev, presa = self._active_dev, self._grab_state == "held"
            if dev is None:
                if not self._fechando:
                    _esquecer_a_soltura(self)
                return True
            if not self._grab:
                self._soltar_a_captura(dev, presa)
                return True
            if presa:
                _esquecer_a_soltura(self)
                return True
            return self._prender_a_captura(
                dev, "outro leitor exclusivo? físico ficaria DOBRADO no jogo")

    def _soltar_a_captura(self, dev: Any, presa: bool) -> None:
        try:
            if presa:
                soltar_no_kernel(dev)
        except Exception as exc:
            logger.debug("evdev_ungrab_falhou", err=str(exc))
        finally:
            self._grab_state = "off"
            _esquecer_a_soltura(self)

    def _soltar_se_pediram(self) -> None:
        with self._vez_da_captura:
            if self._active_dev is not None and not self._grab:
                self._soltar_a_captura(self._active_dev, self._grab_state == "held")

    def _prender_a_captura(self, dev: Any, hint: str) -> bool:
        outro = self._outro_que_solta(dev)
        if outro is not None:
            outro._soltar_se_pediram()
        try:
            dev.grab()
            self._grab_state = "held"
            return True
        except Exception as exc:
            self._grab_state = "failed"
            logger.warning(
                "evdev_grab_failed", path=str(self._device_path), err=str(exc), hint=hint)
            return False

    def _reapply_grab(self, dev: Any) -> None:
        with self._vez_da_captura:
            if self._grab:
                self._prender_a_captura(
                    dev, "grab falhou ao reabrir o device; o controle pode dobrar input")

    def _grab_volta_a_pendente(self) -> None:
        if self._grab:
            self._grab_state = "pending"

    def _o_kernel_discorda(
        self, dev: Any, ecodes: Any
    ) -> dict[str, tuple[int, int]]:
        return {}

    def _fora_do_quadro(self, event: Any, dev: Any, ecodes: Any) -> bool:
        if not self._RELE_O_KERNEL_NO_BURACO:
            return False
        if event.type != getattr(ecodes, "EV_SYN", 0):
            return self._no_buraco
        if event.code == getattr(ecodes, "SYN_DROPPED", 3):
            self._no_buraco = True
            return True
        if self._no_buraco and event.code == getattr(ecodes, "SYN_REPORT", 0):
            self._no_buraco = False
            self._relido = self._ressincronizar(dev, ecodes)
        return False

    def _ressincronizar(self, dev: Any, ecodes: Any) -> bool:
        return False

    def _on_device_opened(self, dev: Any) -> None:
        ...

    def _log_prefix(self) -> str:  # pragma: no cover
        raise NotImplementedError

    def is_available(self) -> bool:
        return self._device_path is not None

    def refresh_device(self) -> bool:
        if self._device_path is None:
            self._device_path = _o_no_que_voltou(self, self._find_device())
        return self._device_path is not None

    def is_stale(self) -> bool:
        held = self._device_path
        if held is None:
            return False
        watch = getattr(self, "_stale_watch", None)
        if watch is None:
            watch = InputDirWatch()
            self._stale_watch = watch
            watch.poll()
        elif not watch.poll():
            return False
        current = self._find_device()
        if current is None:
            return False
        return current != held

    def request_reopen(self, reason: str = "watchdog") -> None:
        logger.info(f"{self._log_prefix()}_reopen_requested", reason=reason)
        self._device_path = None
        self._reopen_flag.set()
        self._wake()

    def _o_mesmo_no_voltou(self, caminho: Path) -> bool:
        return False

    def ouve_o_no(self, caminho: Path | None) -> bool:
        ouvido = self._device_path
        if self._active_dev is None or ouvido is None or self._reopen_flag.is_set():
            return False
        return ouvido.exists() if caminho is None else ouvido == caminho

    def largou_o_no(self) -> bool:
        return self._active_dev is None

    def o_no_voltou(self, caminho: Path) -> None:
        if self._device_path is None:
            self._device_path = caminho
            self._wake()

    def start(self) -> bool:
        if not self.is_available():
            prefix = self._log_prefix()
            key = "evdev_reader_unavailable" if prefix == "evdev" else f"{prefix}_unavailable"
            logger.debug(key)
            return False
        if self._thread is not None and self._stop_flag.is_set():
            self._juntar(self._thread)
        if self._thread is not None and (
            self._thread.is_alive() or self._nascimento.espera(self._thread)
        ):
            return True
        self._stop_flag.clear()
        self._reopen_flag.clear()
        if self._wake_r < 0 or self._wake_w < 0:
            self._wake_r, self._wake_w = self._novo_wake_pipe()
        self._thread = threading.Thread(
            target=lambda: self._nascimento.viver(self._run), name=self._THREAD_NAME, daemon=True
        )
        self._nascimento.nascer(self._thread)
        return True

    def stop(self) -> None:
        self._stop_flag.set()
        self._wake()
        thread = self._thread
        if self._nascimento.largar(thread):
            thread = self._thread = None
        fora = self._soltando and no_fio_do_laco()
        if fora and correr_fora_do_laco(lambda: self._juntar(thread)):
            return
        if not juntar_sem_parar_o_laco(thread, lambda: self._juntar(thread)):
            self._juntar(thread)

    def _juntar(self, thread: threading.Thread | None) -> None:
        with self._vez_de_juntar:
            if self._thread is not thread:
                return
            if thread is not None:
                thread.join(timeout=2.0)
                self._thread = None
                if thread.is_alive():
                    return
            self._close_wake_pipe()

    def _read_until_signaled(self, dev: Any, ecodes: Any) -> str:
        self._no_buraco = False
        self._relido = False
        silencio = 0.0
        discordancias = 0
        while True:
            if self._stop_flag.is_set():
                return "stop"
            if self._reopen_flag.is_set():
                self._reopen_flag.clear()
                return "reopen"
            ready = self._wait_ready(dev)
            if self._wake_r in ready:
                self._drain_wake()
                continue
            if self._no_tique and not ready:
                silencio = 0.0
                discordancias = 0
                continue
            if not ready:
                silencio += self._SELECT_TIMEOUT_S
                if silencio < self._CONFERIR_MUDO_S:
                    continue
                silencio = 0.0
                divergencia = self._o_kernel_discorda(dev, ecodes)
                if not divergencia:
                    discordancias = 0
                    continue
                discordancias += 1
                if discordancias < self._CONFIRMAR_MUDO:
                    continue
                logger.warning(
                    f"{self._log_prefix()}_mudo_reabrindo",
                    campos={
                        campo: f"publico={meu} kernel={dele}"
                        for campo, (meu, dele) in sorted(divergencia.items())
                    },
                    conferencias=discordancias,
                )
                return "mudo"
            silencio = 0.0
            discordancias = 0
            for event in dev.read():
                if self._stop_flag.is_set():
                    return "stop"
                if self._fora_do_quadro(event, dev, ecodes):
                    continue
                self._handle_event(event, ecodes)
                if self._relido:
                    self._relido = False
                    break

    def _largar_o_no(self, dev: Any) -> None:
        with getattr(self, "_leitura_lock", contextlib.nullcontext()):
            self._fechando, self._active_dev = True, None
        with self._vez_da_captura:
            with contextlib.suppress(Exception):
                dev.close()
            self._fechando = False
            if not self._grab:
                self._grab_state = "off"
            _esquecer_a_soltura(self)

    def _run(self) -> None:
        try:
            from evdev import ecodes
        except ImportError:
            logger.warning("evdev_module_missing")
            return

        prefix = self._log_prefix()
        backoff = 0.5
        while not self._stop_flag.is_set():
            self._reopen_flag.clear()
            path = self._device_path or _procurar_o_no(self)
            if path is None:
                if prefix == "evdev":
                    logger.debug("evdev_device_not_found_retry", backoff=backoff)
                if _esperar_o_no(self):
                    break
                continue
            try:
                dev = abrir_input_device(path)
            except Exception as exc:
                logger.warning(f"{prefix}_open_failed", err=str(exc), path=str(path))
                self._device_path = None
                if self._stop_flag.wait(backoff):
                    break
                backoff = min(backoff * 2, 5.0)
                continue

            logger.info(f"{prefix}_started", path=str(path), name=dev.name)
            backoff = 0.5
            aberto_em, perdido = time.monotonic(), False
            self._device_path = path
            if self._grab and (outro := self._outro_que_solta(dev)) is not None:
                outro._soltar_se_pediram()
            with getattr(self, "_leitura_lock", contextlib.nullcontext()):
                self._active_dev = dev
                self._reapply_grab(dev)
                self._on_device_opened(dev)
            try:
                reason = self._read_until_signaled(dev, ecodes)
            except OSError as exc:
                logger.warning(f"{prefix}_read_lost", err=str(exc), path=str(path))
                self._reset_on_disconnect()
                self._device_path = None
                perdido = time.monotonic() - aberto_em >= self._LEITURA_FIRME_S
            except Exception as exc:
                logger.warning(f"{prefix}_loop_error", err=str(exc))
                self._reset_on_disconnect()
            else:
                if reason == "stop":
                    logger.debug(f"{prefix}_read_stopped", path=str(path))
                else:
                    logger.debug(f"{prefix}_{reason}_applied", path=str(path))
                    self._reset_on_disconnect()
                    self._device_path = None
            finally:
                self._largar_o_no(dev)
            if not self._stop_flag.is_set() and not (perdido and self._o_mesmo_no_voltou(path)):
                time.sleep(0.1)


def _no_do(dev: Any) -> str:
    return str(getattr(dev, "path", "") or id(dev))


def _esquecer_a_soltura(leitor: _EvdevReconnectLoop) -> None:
    for no in [n for n, quem in list(_A_SOLTAR.items()) if quem is leitor]:
        _A_SOLTAR.pop(no, None)
    leitor._soltando = False


BOTOES_DO_LEITOR: dict[str, str] = {
    "BTN_SOUTH": "cross",
    "BTN_EAST": "circle",
    "BTN_NORTH": "triangle",
    "BTN_WEST": "square",
    "BTN_TL": "l1",
    "BTN_TR": "r1",
    "BTN_TL2": "l2_btn",
    "BTN_TR2": "r2_btn",
    "BTN_SELECT": "create",
    "BTN_START": "options",
    "BTN_MODE": "ps",
    "BTN_THUMBL": "l3",
    "BTN_THUMBR": "r3",
    "BTN_Z": "mic_btn",
}

BOTOES_DO_EDGE: dict[str, str] = {
    "L4": "fn_esquerdo",
    "R4": "fn_direito",
    "L5": "traseira_esquerda",
    "R5": "traseira_direita",
}


class EvdevReader(_EvdevReconnectLoop):
    BUTTON_MAP: ClassVar[dict[str, str]] = BOTOES_DO_LEITOR

    _THREAD_NAME: ClassVar[str] = "hefesto-evdev"
    _RELE_O_KERNEL_NO_BURACO: ClassVar[bool] = True
    _OLHADAS_NO_MESMO_NO_S: ClassVar[tuple[float, ...]] = (0.02, 0.03, 0.05)

    def __init__(self, device_path: Path | None = None, target_uniq: str | None = None) -> None:
        super().__init__()
        self._target_uniq = target_uniq
        self._device_path = device_path
        self._lock = threading.RLock()
        self._snapshot = EvdevSnapshot()
        self._thread: threading.Thread | None = None
        self._stop_flag = threading.Event()
        self._dpad_x = 0
        self._dpad_y = 0
        self._pressed: set[str] = set()
        self._da_abertura: set[str] = set()
        self._relogio: Callable[[], float] = time.time
        self._e_estado_ate = 0.0
        self._apertos: dict[str, int] = {}
        self._bordas: tuple[Borda, ...] = ()
        self._bordas_contadas = 0
        self._instante = 0.0
        self._active_dev: Any = None
        self._eixos: dict[int, EixoAbsoluto] = {}
        self._sintetizar_l2: bool = False
        self._sintetizar_r2: bool = False
        self._ancora: tuple[int, ...] = self._eixos_do_quadro()

    def start(self) -> bool:
        self.refresh_device()
        return super().start()

    def retarget(self, uniq: str | None) -> None:
        from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

        norm = norm_mac(uniq)
        if norm == self._target_uniq:
            return
        self._target_uniq = norm
        if self._device_path is None and (self._thread is None or not self._thread.is_alive()):
            return
        current = self._locate()
        if current is not None and current == self._device_path:
            return
        self.request_reopen(reason="retarget")

    def snapshot(self) -> EvdevSnapshot:
        with self._lock:
            return EvdevSnapshot(
                l2_raw=self._snapshot.l2_raw,
                r2_raw=self._snapshot.r2_raw,
                lx=self._snapshot.lx,
                ly=self._snapshot.ly,
                rx=self._snapshot.rx,
                ry=self._snapshot.ry,
                buttons_pressed=self._snapshot.buttons_pressed,
                apertos=self._snapshot.apertos,
                bordas=self._snapshot.bordas,
            )

    def da_abertura(self) -> frozenset[str]:
        with self._lock:
            return frozenset(self._da_abertura)

    def _o_mesmo_no_voltou(self, caminho: Path) -> bool:
        for pausa in self._OLHADAS_NO_MESMO_NO_S if self._target_uniq else ():
            if self._stop_flag.wait(pausa) or self._device_path is not None:
                return True
            if self._target_uniq and _e_o_no_de(Path(caminho), self._target_uniq):
                self._device_path = Path(caminho)
                return True
        return False

    def _locate(self) -> Path | None:
        if self._target_uniq is not None:
            return localizar_node_por_identidade(self._target_uniq)
        return find_dualsense_evdev()

    def _find_device(self) -> Path | None:
        return self._locate()

    def _on_device_opened(self, dev: Any) -> None:
        try:
            from evdev import ecodes
        except ImportError:  # pragma: no cover
            return
        caps: Any = {}
        with contextlib.suppress(Exception):
            caps = dev.capabilities()
        ev_abs = getattr(ecodes, "EV_ABS", 3)
        eixos = faixas_de_eixo(caps, ev_abs)
        posicoes = posicoes_de_eixo(caps, ev_abs)
        teclas = teclas_do_kernel(dev)
        z = getattr(ecodes, "ABS_Z", None)
        rz = getattr(ecodes, "ABS_RZ", None)
        with self._lock:
            self._eixos = eixos
            self._sintetizar_l2 = bool(eixos) and z is not None and z not in eixos
            self._sintetizar_r2 = bool(eixos) and rz is not None and rz not in eixos
            self._semear_posicao_de_repouso(posicoes, ecodes)
            antes = self._snapshot.buttons_pressed
            if teclas is not None:
                self._semear_os_botoes(teclas, posicoes, ecodes)
            self._e_estado_ate = self._ate_o_primeiro_relatorio(dev, teclas, posicoes)
            mudou = self._snapshot.buttons_pressed != antes
        if mudou:
            _acordar_quem_entrega_ao_jogo()

    def _semear_os_botoes(
        self, teclas: frozenset[int], posicoes: dict[int, int], ecodes: Any
    ) -> None:
        nomes = {nome for code in teclas if (nome := self._keycode_name(code, ecodes))}
        self._dpad_x = posicoes.get(ecodes.ABS_HAT0X, 0)
        self._dpad_y = posicoes.get(ecodes.ABS_HAT0Y, 0)
        self._pressed = nomes | self._direcoes()
        self._da_abertura = set(self._pressed)
        for nome in ("l2_btn", "r2_btn"):
            self._sintetizar_gatilho(nome, int(nome in nomes))
        self._sync_buttons_to_snapshot()
        if self._pressed:
            logger.info("evdev_botoes_da_abertura", botoes=sorted(self._pressed))

    def _ate_o_primeiro_relatorio(
        self, dev: Any, teclas: frozenset[int] | None, posicoes: dict[int, int]
    ) -> float:
        if teclas or any(posicoes.get(code) != 0 for code in self._eixos):
            return 0.0
        if getattr(getattr(dev, "info", None), "vendor", None) == DUALSENSE_VENDOR:
            return math.inf
        return self._relogio() + PRAZO_DO_PRIMEIRO_RELATORIO_S

    _CAMPOS_DE_STICK: ClassVar[frozenset[str]] = frozenset(
        {"lx", "ly", "rx", "ry"}
    )

    _CAMPOS_DE_EIXO: ClassVar[tuple[tuple[str, str], ...]] = (
        ("ABS_X", "lx"),
        ("ABS_Y", "ly"),
        ("ABS_RX", "rx"),
        ("ABS_RY", "ry"),
        ("ABS_Z", "l2_raw"),
        ("ABS_RZ", "r2_raw"),
    )

    def _semear_posicao_de_repouso(self, posicoes: dict[int, int], ecodes: Any) -> None:
        mudancas: dict[str, Any] = {}
        for nome_evdev, campo in self._CAMPOS_DE_EIXO:
            code = getattr(ecodes, nome_evdev, None)
            if code is None or code not in posicoes:
                continue
            cru = posicoes[code]
            faixa = self._eixos.get(code)
            if (
                campo in self._CAMPOS_DE_STICK
                and faixa is not None
                and cru == faixa.minimo
            ):
                continue
            mudancas[campo] = normalizar_eixo(cru, faixa)
        if mudancas:
            self._snapshot = self._with(**mudancas)
            self._ancora = self._eixos_do_quadro()
            logger.debug("evdev_posicao_semeada", **mudancas)

    def _o_kernel_discorda(
        self, dev: Any, ecodes: Any
    ) -> dict[str, tuple[int, int]]:
        divergencia: dict[str, tuple[int, int]] = {}
        with self._lock:
            atual = self._snapshot
            eixos = dict(self._eixos)
        for nome_evdev, campo in self._CAMPOS_DE_EIXO:
            code = getattr(ecodes, nome_evdev, None)
            if code is None:
                continue
            try:
                cru = int(dev.absinfo(int(code)).value)
            except Exception:
                continue
            faixa = eixos.get(int(code))
            if (
                campo in self._CAMPOS_DE_STICK
                and faixa is not None
                and cru == faixa.minimo
            ):
                continue
            do_kernel = normalizar_eixo(cru, faixa)
            publicado = getattr(atual, campo, None)
            if publicado is None:
                continue
            if abs(do_kernel - int(publicado)) > self._TOLERANCIA_MUDO:
                divergencia[campo] = (int(publicado), do_kernel)
        return divergencia

    def _ressincronizar(self, dev: Any, ecodes: Any) -> bool:
        try:
            ativas = [int(code) for code in dev.active_keys()]
        except OSError as exc:
            logger.warning("evdev_ressincronia_sem_teclas", err=str(exc))
            return False
        botoes = {
            nome for code in ativas if (nome := self._keycode_name(code, ecodes)) is not None
        }
        with self._lock:
            declarados = set(self._eixos)
        posicoes: dict[int, int] = {}
        for nome_evdev in (*(n for n, _ in self._CAMPOS_DE_EIXO), "ABS_HAT0X", "ABS_HAT0Y"):
            code = getattr(ecodes, nome_evdev, None)
            if code is not None and int(code) in declarados:
                cru = _posicao_no_kernel(dev, int(code))
                if cru is not None:
                    posicoes[int(code)] = cru
        with self._lock:
            self._instante = self._relogio()
            antes = self._snapshot.buttons_pressed
            for code, cru in posicoes.items():
                self._handle_abs(code, cru, ecodes)
            for nome in sorted(botoes - self._pressed):
                self._contar_o_aperto(nome)
            for nome in sorted((self._pressed & set(self.BUTTON_MAP.values())) - botoes):
                self._anotar_a_borda(nome, False)
            self._pressed = botoes | (self._pressed - set(self.BUTTON_MAP.values()))
            for nome in ("l2_btn", "r2_btn"):
                self._sintetizar_gatilho(nome, int(nome in botoes))
            self._sync_buttons_to_snapshot()
            depois = self._snapshot.buttons_pressed
        logger.info("evdev_ressincronizado", path=str(self._device_path), botoes=len(depois),
                    mudou=depois != antes)
        if depois != antes:
            _acordar_quem_entrega_ao_jogo()
        return True

    def _log_prefix(self) -> str:
        return "evdev"

    def _reset_on_disconnect(self) -> None:
        with self._lock:
            self._pressed.clear()
            self._da_abertura.clear()
            self._e_estado_ate = 0.0
            self._dpad_x = 0
            self._dpad_y = 0
            self._snapshot = self._with(
                buttons_pressed=frozenset(), lx=128, ly=128, rx=128, ry=128, l2_raw=0, r2_raw=0
            )
            self._eixos = {}
            self._sintetizar_l2 = False
            self._sintetizar_r2 = False
            self._ancora = self._eixos_do_quadro()
        self._grab_volta_a_pendente()

    _reset_buttons_on_disconnect = _reset_on_disconnect

    def _handle_event(self, event: Any, ecodes: Any) -> None:
        antes = self._snapshot.buttons_pressed
        self._instante = _instante_do(event)
        if event.type == ecodes.EV_ABS:
            self._handle_abs(event.code, event.value, ecodes)
        elif event.type == ecodes.EV_KEY:
            self._handle_key(event.code, event.value, ecodes)
        elif (
            event.type == ecodes.EV_SYN
            and event.code == ecodes.SYN_REPORT
            and self._o_quadro_andou()
        ):
            DEMORAS.chegou(chave_do_leitor(self), self._instante)
            _acordar_quem_entrega_ao_jogo()
        if event.type == ecodes.EV_SYN:
            self._e_estado_ate = 0.0
        depois = self._snapshot.buttons_pressed
        if depois is not antes and depois != antes:
            DEMORAS.chegou(chave_do_leitor(self), self._instante)
            _acordar_quem_entrega_ao_jogo()

    _CONTAGENS_QUE_ACORDAM: ClassVar[int] = 2

    def _eixos_do_quadro(self) -> tuple[int, ...]:
        s = self._snapshot
        return (s.lx, s.ly, s.rx, s.ry, s.l2_raw, s.r2_raw)

    def _o_quadro_andou(self) -> bool:
        agora = self._eixos_do_quadro()
        limiar = self._CONTAGENS_QUE_ACORDAM
        if all(abs(a - b) < limiar for a, b in zip(agora, self._ancora, strict=True)):
            return False
        self._ancora = agora
        return True

    def _handle_abs(self, code: int, value: int, ecodes: Any) -> None:
        with self._lock:
            if code == ecodes.ABS_X:
                self._snapshot = self._with(lx=self._normalizado(code, value))
            elif code == ecodes.ABS_Y:
                self._snapshot = self._with(ly=self._normalizado(code, value))
            elif code == ecodes.ABS_RX:
                self._snapshot = self._with(rx=self._normalizado(code, value))
            elif code == ecodes.ABS_RY:
                self._snapshot = self._with(ry=self._normalizado(code, value))
            elif code == ecodes.ABS_Z:
                self._snapshot = self._with(l2_raw=self._normalizado(code, value))
            elif code == ecodes.ABS_RZ:
                self._snapshot = self._with(r2_raw=self._normalizado(code, value))
            elif code == ecodes.ABS_HAT0X:
                self._dpad_x = int(value)
                self._refresh_dpad_buttons()
            elif code == ecodes.ABS_HAT0Y:
                self._dpad_y = int(value)
                self._refresh_dpad_buttons()

    def _normalizado(self, code: int, value: int) -> int:
        return normalizar_eixo(int(value), self._eixos.get(code))

    def _handle_key(self, code: int, value: int, ecodes: Any) -> None:
        name = self._keycode_name(code, ecodes)
        if name is None:
            return
        with self._lock:
            if value == 1:
                if name not in self._pressed:
                    self._contar_o_aperto(name)
                self._pressed.add(name)
            elif value == 0:
                if name in self._pressed:
                    self._anotar_a_borda(name, False)
                self._pressed.discard(name)
            self._sintetizar_gatilho(name, value)
            self._sync_buttons_to_snapshot()

    def _sintetizar_gatilho(self, name: str, value: int) -> None:
        if value not in (0, 1):
            return
        nivel = EIXO_MAX_HEFESTO if value == 1 else 0
        if name == "l2_btn" and self._sintetizar_l2:
            self._snapshot = self._with(l2_raw=nivel)
        elif name == "r2_btn" and self._sintetizar_r2:
            self._snapshot = self._with(r2_raw=nivel)

    def _keycode_name(self, code: int, ecodes: Any) -> str | None:
        for evdev_name, hefesto_name in self.BUTTON_MAP.items():
            ev_code = getattr(ecodes, evdev_name, None)
            if ev_code is not None and ev_code == code:
                return hefesto_name
        return None

    def _refresh_dpad_buttons(self) -> None:
        antes = set(self._pressed)
        for d in ("dpad_up", "dpad_down", "dpad_left", "dpad_right"):
            self._pressed.discard(d)
        self._pressed |= self._direcoes()
        for direcao in sorted(self._pressed - antes):
            self._contar_o_aperto(direcao)
        for direcao in sorted(antes - self._pressed):
            self._anotar_a_borda(direcao, False)
        self._sync_buttons_to_snapshot()

    def _direcoes(self) -> set[str]:
        direcoes = set()
        if self._dpad_y:
            direcoes.add("dpad_up" if self._dpad_y < 0 else "dpad_down")
        if self._dpad_x:
            direcoes.add("dpad_left" if self._dpad_x < 0 else "dpad_right")
        return direcoes

    def _contar_o_aperto(self, nome: str) -> None:
        if self._instante < self._e_estado_ate:
            self._da_abertura.add(nome)
            return
        self._apertos = {**self._apertos, nome: self._apertos.get(nome, 0) + 1}
        self._anotar_a_borda(nome, True)

    def _anotar_a_borda(self, nome: str, apertou: bool) -> None:
        if nome in self._da_abertura:
            return
        self._bordas_contadas += 1
        self._bordas = (
            *self._bordas[-(BORDAS_GUARDADAS - 1):],
            (self._bordas_contadas, nome, apertou, self._instante),
        )

    def _sync_buttons_to_snapshot(self) -> None:
        self._da_abertura &= self._pressed
        ps_da_abertura = self._da_abertura & {"ps"}
        self._snapshot = self._with(
            buttons_pressed=frozenset(self._pressed - ps_da_abertura),
            apertos=self._apertos, bordas=self._bordas,
        )

    def _with(self, **changes: Any) -> EvdevSnapshot:
        current = self._snapshot
        fields = ("l2_raw", "r2_raw", "lx", "ly", "rx", "ry", "buttons_pressed", "apertos",
                  "bordas")
        values = {f: changes.get(f, getattr(current, f)) for f in fields}
        return EvdevSnapshot(**values)


def _identidade_no_sysfs(caminho: str) -> tuple[int, int, str, str] | None:
    base = os.path.basename(caminho)
    raiz = f"{SYS_CLASS_INPUT}/{base}/device"
    try:
        with open(f"{raiz}/id/vendor", encoding="ascii") as fh:
            vendor = int(fh.read().strip(), 16)
        with open(f"{raiz}/id/product", encoding="ascii") as fh:
            product = int(fh.read().strip(), 16)
    except (OSError, ValueError):
        return None
    return vendor, product, _read_input_attr(raiz, "name"), _read_input_attr(raiz, "uniq")


def _discover_dualsense_por_nome(marcador: str) -> dict[str, Path]:
    try:
        from evdev import list_devices
    except ImportError:
        return {}
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    found: dict[str, Path] = {}
    for path in sorted(_nos_de_evento(list_devices), key=lambda p: _event_num(Path(p))):
        if _is_virtual_evdev(path):
            continue
        lido = _identidade_no_sysfs(path)
        if lido is None:
            continue
        vendor, product, nome, uniq = lido
        if vendor == DUALSENSE_VENDOR and product in DUALSENSE_PIDS and marcador in nome:
            found.setdefault(norm_mac(uniq) or f"path:{path}", Path(path))
    return found


def discover_dualsense_touchpad_evdevs() -> dict[str, Path]:
    return _discover_dualsense_por_nome("Touchpad")


def discover_dualsense_motion_evdevs() -> dict[str, Path]:
    return _discover_dualsense_por_nome("Motion Sensors")


def _familia_pela_identidade(
    vendor: int, product: int, nome: str, versao: int | None
) -> str | None:
    from hefesto_dualsense4unix.core.linhagem_nintendo import VIDS_NINTENDO

    if _e_um_dualsense(vendor, product) and "Motion Sensors" in nome:
        return FAMILIA_SONY
    if f"{vendor:04x}" in VIDS_NINTENDO and nome.endswith(_SUFIXO_DO_NO_DE_MOVIMENTO_NINTENDO):
        return FAMILIA_8BITDO if versao == _VERSAO_DO_8BITDO else FAMILIA_PRO
    return None


def _versao_no_sysfs(path: str | Path) -> int | None:
    raiz = f"{SYS_CLASS_INPUT}/{Path(path).name}/device"
    try:
        with open(f"{raiz}/id/version", encoding="ascii") as fh:
            return int(fh.read().strip(), 16)
    except (OSError, ValueError) as erro:
        logger.debug("versao_do_no_ilegivel", no=str(path), erro=str(erro))
        return None


def familia_do_no_de_movimento(path: str | Path) -> str | None:
    lido = _identidade_no_sysfs(str(path))
    if lido is None:
        return None
    vendor, product, nome, _uniq = lido
    return _familia_pela_identidade(vendor, product, nome, _versao_no_sysfs(path))


def discover_motion_evdevs() -> dict[str, Path]:
    try:
        from evdev import list_devices
    except ImportError:
        return {}
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    found = dict(discover_dualsense_motion_evdevs())
    for path in sorted(_nos_de_evento(list_devices), key=lambda p: _event_num(Path(p))):
        if _is_virtual_evdev(path):
            continue
        lido = _identidade_no_sysfs(path)
        if lido is None:
            continue
        vendor, product, nome, uniq = lido
        if _familia_pela_identidade(vendor, product, nome, None) not in (None, FAMILIA_SONY):
            found.setdefault(norm_mac(uniq) or f"path:{path}", Path(path))
    return found


def find_dualsense_touchpad_evdev(target_uniq: str | None = None) -> Path | None:
    mapa = discover_dualsense_touchpad_evdevs()
    if target_uniq is not None:
        return mapa.get(target_uniq)
    ordenados = sorted(mapa.values(), key=_event_num)
    return ordenados[0] if ordenados else None


@dataclass(frozen=True)
class PontoDeToque:
    slot: int = 0
    x: int = 0
    y: int = 0
    identidade: int = -1


@dataclass(frozen=True)
class TouchState:
    touching: bool = False
    x: int = 0
    y: int = 0
    largura: int = 1920
    altura: int = 1080
    pontos: tuple[PontoDeToque, ...] = ()


class TouchpadReader(_EvdevReconnectLoop):
    _TOUCHPAD_WIDTH: ClassVar[int] = 1920
    _TOUCHPAD_HEIGHT: ClassVar[int] = 1080
    _REGION_LEFT_LIMIT: ClassVar[int] = 640
    _REGION_RIGHT_LIMIT: ClassVar[int] = 1280
    _THREAD_NAME: ClassVar[str] = "hefesto-touchpad"
    _RELE_O_KERNEL_NO_BURACO: ClassVar[bool] = True

    def __init__(
        self,
        device_path: Path | None = None,
        target_uniq: str | None = None,
        *,
        acumular_movimento: bool = True,
    ) -> None:
        super().__init__()
        self._target_uniq = target_uniq
        self._acumular_movimento = acumular_movimento
        self._device_path = device_path or find_dualsense_touchpad_evdev(target_uniq)
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._stop_flag = threading.Event()
        self._last_abs_x: int = self._TOUCHPAD_WIDTH // 2
        self._last_abs_y: int = self._TOUCHPAD_HEIGHT // 2
        self._regions: frozenset[str] = frozenset()
        self._clique_da_abertura = False
        self._touching: bool = False
        self._motion_last_x: int | None = None
        self._motion_last_y: int | None = None
        self._accum_dx: int = 0
        self._accum_dy: int = 0
        self._mt_slot: int = 0
        self._mt_slots: dict[int, dict[str, int | None]] = {}
        self._mt_publicado: tuple[PontoDeToque, ...] | None = None
        self._ponteiro_do_sistema: bool = False

    @property
    def ponteiro_do_sistema(self) -> bool:
        with self._lock:
            return self._ponteiro_do_sistema

    def regions_pressed(self) -> frozenset[str]:
        with self._lock:
            return self._regions

    def da_abertura(self) -> frozenset[str]:
        with self._lock:
            return self._regions if self._clique_da_abertura else frozenset()

    def touch_state(self) -> TouchState:
        with self._lock:
            return TouchState(
                touching=self._touching,
                x=self._last_abs_x,
                y=self._last_abs_y,
                largura=self._TOUCHPAD_WIDTH,
                altura=self._TOUCHPAD_HEIGHT,
                pontos=(
                    self._mt_publicado
                    if self._mt_publicado is not None
                    else self._pontos_agora()
                ),
            )

    def consume_motion(self) -> tuple[int, int]:
        with self._lock:
            dx, dy = self._accum_dx, self._accum_dy
            self._accum_dx = 0
            self._accum_dy = 0
            return dx, dy

    @classmethod
    def _region_from_x(cls, x: int) -> str:
        if x < cls._REGION_LEFT_LIMIT:
            return "touchpad_left_press"
        if x >= cls._REGION_RIGHT_LIMIT:
            return "touchpad_right_press"
        return "touchpad_middle_press"


    def _find_device(self) -> Path | None:
        return find_dualsense_touchpad_evdev(self._target_uniq)

    def _log_prefix(self) -> str:
        return "touchpad_reader"

    def _on_device_opened(self, dev: Any) -> None:
        caminho = getattr(dev, "path", None) or self._device_path
        do_sistema = libinput_ignora_device(caminho) is False
        with self._lock:
            mudou = do_sistema != self._ponteiro_do_sistema
            self._ponteiro_do_sistema = do_sistema
            if mudou:
                self._accum_dx = 0
                self._accum_dy = 0
        teclas = teclas_do_kernel(dev)
        if teclas is not None:
            from evdev import ecodes

            self._ler_o_dedo(dev, teclas, ecodes)
            with self._lock:
                self._clique_da_abertura = bool(self._regions)
        logger.info(
            "touchpad_reader_dono_do_cursor",
            ponteiro_do_sistema=do_sistema,
            path=str(caminho) if caminho else None,
        )

    def _handle_event(self, event: Any, ecodes: Any) -> None:
        if event.type == getattr(ecodes, "EV_SYN", 0):
            if event.code == getattr(ecodes, "SYN_REPORT", 0):
                with self._lock:
                    self._mt_publicado = self._pontos_agora()
            return
        if event.type == ecodes.EV_ABS:
            if event.code == ecodes.ABS_X:
                with self._lock:
                    self._last_abs_x = int(event.value)
                    self._accumulate_axis_x(int(event.value))
            elif event.code == ecodes.ABS_Y:
                with self._lock:
                    self._last_abs_y = int(event.value)
                    self._accumulate_axis_y(int(event.value))
            else:
                self._handle_multitoque(event, ecodes)
        elif event.type == ecodes.EV_KEY:
            if event.code == ecodes.BTN_LEFT:
                with self._lock:
                    if event.value == 1:
                        self._regions = frozenset(
                            {self._region_from_x(self._last_abs_x)}
                        )
                    elif event.value == 0:
                        self._regions = frozenset()
                        self._clique_da_abertura = False
            elif event.code == ecodes.BTN_TOUCH:
                with self._lock:
                    self._touching = event.value == 1
                    self._motion_last_x = None
                    self._motion_last_y = None

    def _ressincronizar(self, dev: Any, ecodes: Any) -> bool:
        try:
            ativas = frozenset(int(code) for code in dev.active_keys())
        except OSError as exc:
            logger.warning("touchpad_ressincronia_sem_teclas", err=str(exc))
            return False
        self._ler_o_dedo(dev, ativas, ecodes)
        logger.info("touchpad_ressincronizado", path=str(self._device_path),
                    dedo=ecodes.BTN_TOUCH in ativas)
        return True

    def _ler_o_dedo(self, dev: Any, ativas: frozenset[int], ecodes: Any) -> None:
        x = _posicao_no_kernel(dev, ecodes.ABS_X)
        y = _posicao_no_kernel(dev, ecodes.ABS_Y)
        slot = _posicao_no_kernel(dev, ecodes.ABS_MT_SLOT)
        with self._lock:
            self._last_abs_x = self._last_abs_x if x is None else x
            self._last_abs_y = self._last_abs_y if y is None else y
            self._mt_slot = self._mt_slot if slot is None else slot
            self._mt_slots.clear()
            self._touching = ecodes.BTN_TOUCH in ativas
            self._motion_last_x = None
            self._motion_last_y = None
            if ecodes.BTN_LEFT not in ativas:
                self._regions = frozenset()
            elif not self._regions:
                self._regions = frozenset({self._region_from_x(self._last_abs_x)})

    def _handle_multitoque(self, event: Any, ecodes: Any) -> None:
        cod_slot = getattr(ecodes, "ABS_MT_SLOT", None)
        cod_id = getattr(ecodes, "ABS_MT_TRACKING_ID", None)
        cod_x = getattr(ecodes, "ABS_MT_POSITION_X", None)
        cod_y = getattr(ecodes, "ABS_MT_POSITION_Y", None)
        codigo = event.code
        if codigo is None or codigo not in (cod_slot, cod_id, cod_x, cod_y):
            return
        with self._lock:
            if codigo == cod_slot:
                self._mt_slot = int(event.value)
                return
            slot = self._mt_slots.setdefault(
                self._mt_slot, {"identidade": -1, "x": None, "y": None}
            )
            if codigo == cod_id:
                slot["identidade"] = int(event.value)
            elif codigo == cod_x:
                slot["x"] = int(event.value)
            elif codigo == cod_y:
                slot["y"] = int(event.value)

    def _pontos_agora(self) -> tuple[PontoDeToque, ...]:
        saida = []
        for indice in sorted(self._mt_slots):
            slot = self._mt_slots[indice]
            identidade = slot.get("identidade", -1)
            x, y = slot.get("x"), slot.get("y")
            if identidade is None or identidade == -1 or x is None or y is None:
                continue
            saida.append(
                PontoDeToque(
                    slot=indice, x=int(x), y=int(y), identidade=int(identidade)
                )
            )
        return tuple(saida)

    def _acumula_agora(self) -> bool:
        return self._acumular_movimento and not self._ponteiro_do_sistema

    def _accumulate_axis_x(self, value: int) -> None:
        if self._acumula_agora() and self._touching and self._motion_last_x is not None:
            self._accum_dx += value - self._motion_last_x
        self._motion_last_x = value

    def _accumulate_axis_y(self, value: int) -> None:
        if self._acumula_agora() and self._touching and self._motion_last_y is not None:
            self._accum_dy += value - self._motion_last_y
        self._motion_last_y = value

    def _reset_on_disconnect(self) -> None:
        with self._lock:
            self._regions = frozenset()
            self._clique_da_abertura = False
            self._touching = False
            self._mt_slots.clear()
            self._mt_slot = 0
            self._mt_publicado = None
            self._motion_last_x = None
            self._motion_last_y = None
            self._accum_dx = 0
            self._accum_dy = 0


@dataclass(frozen=True)
class GyroSnapshot:
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0


def graus_por_segundo(valor: int, resolucao: int) -> float:
    escala = resolucao if resolucao > 0 else DUALSENSE_GYRO_RES_PER_DEG_S
    return valor / escala


@dataclass(frozen=True)
class AccelSnapshot:
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0


def g_por_unidade(valor: int, resolucao: int) -> float:
    escala = resolucao if resolucao > 0 else DUALSENSE_ACC_RES_PER_G
    return valor / escala


@dataclass(frozen=True)
class AmostraDoMovimento:
    giro: tuple[float, float, float] = (0.0, 0.0, 0.0)
    aceleracao: tuple[float, float, float] = (0.0, 0.0, 0.0)
    carimbo_us: int | None = None
    epoca: int = 0


_EIXOS_DO_GIRO: tuple[tuple[str, str], ...] = (("x", "ABS_RX"), ("y", "ABS_RY"), ("z", "ABS_RZ"))
_EIXOS_DA_ACELERACAO: tuple[tuple[str, str], ...] = (("x", "ABS_X"), ("y", "ABS_Y"), ("z", "ABS_Z"))


class MotionSensorReader(_EvdevReconnectLoop):
    _THREAD_NAME: ClassVar[str] = "hefesto-giro-e-aceleracao"

    _TETO_DO_ANGULO_GRAUS: ClassVar[float] = 36000.0

    _MAIOR_DT_INTEGRAVEL_S: ClassVar[float] = 0.050

    _JANELA_DA_TAXA_S: ClassVar[float] = 1.0

    def __init__(
        self, device_path: Path | None = None, target_uniq: str | None = None
    ) -> None:
        super().__init__()
        self._target_uniq = target_uniq
        from collections import deque

        self._taxa_intervalos: deque[tuple[float, float]] = deque()
        self._taxa_soma = 0.0
        self._taxa_ultimo_kernel: float | None = None
        self._taxa_ultimo_mono: float | None = None
        self._taxa_aberto_em: float | None = None
        self._taxa_perdeu = False
        self._relogio_da_taxa: Any = time.monotonic
        from hefesto_dualsense4unix.core.physical_report_reader import REPOUSO_DO_MUDO_S

        self._piso_do_mudo = REPOUSO_DO_MUDO_S
        self._device_path = device_path or self._locate()
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._stop_flag = threading.Event()
        self._eixos: dict[str, float] = {"x": 0.0, "y": 0.0, "z": 0.0}
        self._accel: dict[str, float] = {"x": 0.0, "y": 0.0, "z": 0.0}
        self._resolucoes: dict[str, int] = {}
        self._resolucoes_accel: dict[str, int] = {}
        self._angulo: dict[str, float] = {"x": 0.0, "y": 0.0, "z": 0.0}
        self._tempo_do_angulo: float = 0.0
        self._ultimo_syn: float | None = None
        self._epoca: int = 0
        self._carimbo_us: int | None = None
        self._carimbo_bruto: int | None = None
        self._familia: str | None = None

    def familia(self) -> str | None:
        return self._familia

    def consume_angulo(self) -> tuple[tuple[float, float, float], float]:
        with self._lock:
            valores = (self._angulo["x"], self._angulo["y"], self._angulo["z"])
            segundos = self._tempo_do_angulo
            self._angulo = {"x": 0.0, "y": 0.0, "z": 0.0}
            self._tempo_do_angulo = 0.0
            return valores, segundos

    def hz_do_movimento(self) -> float | None:
        agora = float(self._relogio_da_taxa())
        janela = self._JANELA_DA_TAXA_S
        with self._lock:
            aberto_em = self._taxa_aberto_em
            if aberto_em is None or self._active_dev is None:
                return None
            if agora - aberto_em < janela:
                return None
            ultimo = self._taxa_ultimo_mono
            silencio = agora - (ultimo if ultimo is not None else aberto_em)
            if silencio >= janela:
                return 0.0
            pacotes = len(self._taxa_intervalos)
            tempo = self._taxa_soma + max(0.0, silencio)
        if pacotes == 0 or tempo <= 0.0:
            return None
        return round(pacotes / tempo, 1)

    @property
    def mudo(self) -> bool:
        with self._lock:
            ultimo = self._taxa_ultimo_mono
            if ultimo is None or self._active_dev is None:
                return False
            return float(self._relogio_da_taxa()) - ultimo >= self._piso_do_mudo

    def esquecer_o_silencio(self) -> None:
        with self._lock:
            self._taxa_ultimo_mono = None

    def _contar_o_pacote(self, carimbo: float) -> None:
        janela = self._JANELA_DA_TAXA_S
        with self._lock:
            anterior = self._taxa_ultimo_kernel
            self._taxa_ultimo_kernel = carimbo
            self._taxa_ultimo_mono = float(self._relogio_da_taxa())
            perdeu, self._taxa_perdeu = self._taxa_perdeu, False
            if anterior is not None and not perdeu:
                dt = carimbo - anterior
                if 0.0 < dt <= 2 * janela:
                    self._taxa_intervalos.append((carimbo, dt))
                    self._taxa_soma += dt
            while self._taxa_intervalos and self._taxa_intervalos[0][0] < carimbo - janela:
                _fim, velho = self._taxa_intervalos.popleft()
                self._taxa_soma -= velho
            if not self._taxa_intervalos:
                self._taxa_soma = 0.0

    def _zerar_a_taxa(self, *, aberto: bool) -> None:
        with self._lock:
            self._taxa_intervalos.clear()
            self._taxa_soma = 0.0
            self._taxa_ultimo_kernel = None
            self._taxa_ultimo_mono = None
            self._taxa_perdeu = False
            self._taxa_aberto_em = float(self._relogio_da_taxa()) if aberto else None

    def snapshot(self) -> GyroSnapshot:
        with self._lock:
            return GyroSnapshot(
                x=self._eixos["x"], y=self._eixos["y"], z=self._eixos["z"]
            )

    def accel_snapshot(self) -> AccelSnapshot:
        with self._lock:
            return AccelSnapshot(
                x=self._accel["x"], y=self._accel["y"], z=self._accel["z"]
            )

    def amostra_do_movimento(self) -> AmostraDoMovimento:
        with self._lock:
            return AmostraDoMovimento(
                giro=(self._eixos["x"], self._eixos["y"], self._eixos["z"]),
                aceleracao=(self._accel["x"], self._accel["y"], self._accel["z"]),
                carimbo_us=self._carimbo_us,
                epoca=self._epoca,
            )

    def _registrar_o_carimbo(self, valor: int) -> None:
        bruto = valor & 0xFFFFFFFF
        with self._lock:
            if self._carimbo_bruto is None or self._carimbo_us is None:
                self._carimbo_us = bruto
            else:
                self._carimbo_us += (bruto - self._carimbo_bruto) & 0xFFFFFFFF
            self._carimbo_bruto = bruto


    def _locate(self) -> Path | None:
        from hefesto_dualsense4unix.core.virtual_motion import chave_de_sensor

        mapa = discover_motion_evdevs()
        if self._target_uniq is not None:
            alvo = chave_de_sensor(self._target_uniq)
            return next((no for uniq, no in mapa.items() if chave_de_sensor(uniq) == alvo), None)
        ordenados = sorted(mapa.values(), key=_event_num)
        return ordenados[0] if ordenados else None

    def _find_device(self) -> Path | None:
        return self._locate()

    def _log_prefix(self) -> str:
        return "motion_sensors"

    def _on_device_opened(self, dev: Any) -> None:
        self._zerar_a_taxa(aberto=True)
        self._familia = familia_do_no_de_movimento(getattr(dev, "path", ""))
        with self._lock:
            self._epoca += 1
            self._carimbo_us = None
            self._carimbo_bruto = None
        resolucoes: dict[str, int] = {}
        resolucoes_accel: dict[str, int] = {}
        try:
            from evdev import ecodes
        except ImportError:  # pragma: no cover
            return
        for destino, eixos in (
            (resolucoes, _EIXOS_DO_GIRO),
            (resolucoes_accel, _EIXOS_DA_ACELERACAO),
        ):
            for eixo, nome in eixos:
                code = getattr(ecodes, nome, None)
                if code is None:
                    continue
                with contextlib.suppress(Exception):
                    info = dev.absinfo(code)
                    destino[eixo] = int(getattr(info, "resolution", 0) or 0)
        with self._lock:
            self._resolucoes = resolucoes
            self._resolucoes_accel = resolucoes_accel

    def _copiar_do_kernel(self, dev: Any) -> None:
        from evdev import ecodes

        def no_kernel(nome: str) -> int:
            return int(dev.absinfo(getattr(ecodes, nome)).value)

        giro = {eixo: no_kernel(nome) for eixo, nome in _EIXOS_DO_GIRO}
        accel = {eixo: no_kernel(nome) for eixo, nome in _EIXOS_DA_ACELERACAO}
        with self._lock:
            self._eixos = {
                eixo: graus_por_segundo(valor, self._resolucoes.get(eixo, 0))
                for eixo, valor in giro.items()
            }
            self._accel = {
                eixo: g_por_unidade(valor, self._resolucoes_accel.get(eixo, 0))
                for eixo, valor in accel.items()
            }

    def _voltar_ao_vivo(self, dev: Any) -> None:
        super()._voltar_ao_vivo(dev)
        with self._lock:
            self._epoca += 1
            self._carimbo_us = None
            self._carimbo_bruto = None
            self._ultimo_syn = None
            self._angulo = {"x": 0.0, "y": 0.0, "z": 0.0}
            self._tempo_do_angulo = 0.0
        self._zerar_a_taxa(aberto=True)

    def _reset_on_disconnect(self) -> None:
        with self._lock:
            self._eixos = {"x": 0.0, "y": 0.0, "z": 0.0}
            self._accel = {"x": 0.0, "y": 0.0, "z": 0.0}
            self._resolucoes = {}
            self._resolucoes_accel = {}
            self._angulo = {"x": 0.0, "y": 0.0, "z": 0.0}
            self._tempo_do_angulo = 0.0
            self._ultimo_syn = None
            self._carimbo_us = None
            self._carimbo_bruto = None
        self._zerar_a_taxa(aberto=False)
        self._grab_volta_a_pendente()

    def _handle_event(self, event: Any, ecodes: Any) -> None:
        if event.type == getattr(ecodes, "EV_MSC", None):
            if event.code == getattr(ecodes, "MSC_TIMESTAMP", None):
                self._registrar_o_carimbo(int(event.value))
            return
        if event.type == ecodes.EV_SYN:
            if event.code == ecodes.SYN_REPORT:
                carimbo = float(event.sec) + float(event.usec) / 1e6
                self._contar_o_pacote(carimbo)
                self._integrar_o_angulo(carimbo)
                _acordar_pelo_movimento(self._target_uniq)
            elif event.code == getattr(ecodes, "SYN_DROPPED", 3):
                self._taxa_perdeu = True
            return
        if event.type != ecodes.EV_ABS:
            return
        for eixo, nome in _EIXOS_DO_GIRO:
            code = getattr(ecodes, nome, None)
            if code is not None and code == event.code:
                with self._lock:
                    self._eixos[eixo] = graus_por_segundo(
                        int(event.value), self._resolucoes.get(eixo, 0)
                    )
                return
        for eixo, nome in _EIXOS_DA_ACELERACAO:
            code = getattr(ecodes, nome, None)
            if code is not None and code == event.code:
                with self._lock:
                    self._accel[eixo] = g_por_unidade(
                        int(event.value), self._resolucoes_accel.get(eixo, 0)
                    )
                return

    def _integrar_o_angulo(self, agora: float) -> None:
        anterior = self._ultimo_syn
        self._ultimo_syn = agora
        if anterior is None:
            return
        dt = agora - anterior
        if dt <= 0.0 or dt > self._MAIOR_DT_INTEGRAVEL_S:
            return
        teto = self._TETO_DO_ANGULO_GRAUS
        with self._lock:
            for eixo in ("x", "y", "z"):
                valor = self._angulo[eixo] + self._eixos[eixo] * dt
                self._angulo[eixo] = max(-teto, min(teto, valor))
            self._tempo_do_angulo += dt


def _o_no_que_voltou(leitor: _EvdevReconnectLoop, caminho: Path | None) -> Path | None:
    if caminho is not None:
        with contextlib.suppress(AttributeError):
            leitor._wake()
    return caminho


def _novo_aviso_de_entrada() -> InputDirWatch:
    return InputDirWatch(DEV_INPUT_DIR)


@dataclass
class _EsperaSemNo:
    aviso: Any
    backoff: float
    logo: float
    acomodacao: int = 0


def _a_espera_de(leitor: _EvdevReconnectLoop) -> _EsperaSemNo:
    espera = getattr(leitor, "_espera_sem_no", None)
    if espera is None:
        espera = _EsperaSemNo(_novo_aviso_de_entrada(), leitor._PASSO_LOGO_S, leitor._LOGO_POR_S)
        leitor._espera_sem_no = espera
    return espera


def _olhar_de_perto(leitor: _EvdevReconnectLoop, espera: _EsperaSemNo, buscas: int) -> None:
    espera.acomodacao = buscas
    espera.backoff = leitor._PASSO_LOGO_S
    espera.logo = leitor._LOGO_POR_S


def _procurar_o_no(leitor: _EvdevReconnectLoop) -> Path | None:
    espera = _a_espera_de(leitor)
    espera.aviso.poll()
    caminho = leitor._find_device()
    if caminho is not None:
        _olhar_de_perto(leitor, espera, 0)
    return caminho


def _esperar_o_no(leitor: _EvdevReconnectLoop) -> bool:
    espera = _a_espera_de(leitor)
    if espera.acomodacao > 0:
        espera.acomodacao -= 1
        segundos = espera.backoff
        espera.backoff = min(espera.backoff * 3, 5.0)
        return _esperar_o_aviso(leitor, espera, segundos)
    return _esperar_o_aviso(leitor, espera, leitor._TETO_SEM_AVISO_S)


def _esperar_o_aviso(leitor: _EvdevReconnectLoop, espera: _EsperaSemNo, teto: float) -> bool:
    inteiro = leitor._SELECT_TIMEOUT_S * leitor._FOLGA_DO_AUSENTE
    esperado = 0.0
    while esperado < teto:
        passo = min(inteiro, leitor._PASSO_LOGO_S) if espera.logo > 0 else inteiro
        try:
            pronto = prontos_para_ler([getattr(leitor, "_wake_r", -1)], passo)
        except (OSError, ValueError):
            if leitor._stop_flag.wait(passo):
                return True
            pronto = []
        if pronto:
            leitor._drain_wake()
            _olhar_de_perto(leitor, espera, leitor._BUSCAS_DEPOIS_DO_AVISO)
            return leitor._stop_flag.is_set()
        if leitor._stop_flag.is_set():
            return True
        if espera.aviso.poll() and getattr(espera.aviso, "nasceu", True):
            _olhar_de_perto(leitor, espera, leitor._BUSCAS_DEPOIS_DO_AVISO)
            return False
        esperado += passo
        espera.logo -= passo
    return leitor._stop_flag.is_set()


_despertador: Callable[[], None] | None = None
_pergunta_do_movimento: Callable[[str | None], bool] | None = None


def definir_o_despertador(
    acordar: Callable[[], None] | None,
    pergunta_do_movimento: Callable[[str | None], bool] | None = None,
) -> None:
    global _despertador, _pergunta_do_movimento
    _despertador = acordar
    _pergunta_do_movimento = pergunta_do_movimento


def _acordar_quem_entrega_ao_jogo() -> None:
    acordar = _despertador
    if acordar is None:
        return
    try:
        acordar()
    except Exception as exc:
        logger.debug("despertador_falhou", err=str(exc))


def _acordar_pelo_movimento(uniq: str | None) -> None:
    pergunta = _pergunta_do_movimento
    if pergunta is None:
        return
    try:
        entra = pergunta(uniq)
    except Exception as exc:
        logger.debug("pergunta_do_movimento_falhou", err=str(exc))
        return
    if entra:
        _acordar_quem_entrega_ao_jogo()


__all__ = [
    "BOTOES_DO_EDGE",
    "DUALSENSE_ACC_RES_PER_G",
    "DUALSENSE_GYRO_RES_PER_DEG_S",
    "DUALSENSE_PIDS",
    "DUALSENSE_VENDOR",
    "EIXO_MAX_HEFESTO",
    "ESPECIE_DUALSENSE",
    "ESPECIE_EXTERNAL",
    "FAMILIA_8BITDO",
    "FAMILIA_PRO",
    "FAMILIA_SONY",
    "AccelSnapshot",
    "AmostraDoMovimento",
    "EixoAbsoluto",
    "EvdevReader",
    "EvdevSnapshot",
    "GamepadDescoberto",
    "GyroSnapshot",
    "MotionSensorReader",
    "PontoDeToque",
    "TouchState",
    "TouchpadReader",
    "definir_o_despertador",
    "discover_dualsense_motion_evdevs",
    "discover_dualsense_touchpad_evdevs",
    "discover_external_gamepads",
    "discover_gamepads",
    "discover_motion_evdevs",
    "faixas_de_eixo",
    "familia_do_no_de_movimento",
    "find_all_dualsense_evdevs",
    "find_dualsense_evdev",
    "find_dualsense_touchpad_evdev",
    "g_por_unidade",
    "graus_por_segundo",
    "ligar_ao_primario",
    "localizar_node_por_identidade",
    "normalizar_eixo",
]
