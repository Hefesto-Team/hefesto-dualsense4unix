"""Leitor de input do DualSense via evdev.

Contorna o conflito com `hid_playstation` kernel driver: quando o kernel
assume o controle como joystick (`/dev/input/event*`), `pydualsense` não
recebe reports de input — mas o próprio kernel expõe tudo via evdev.

Usado pelo `PyDualSenseController` como fonte primária de input; o
pydualsense mantém o caminho de output (`set_trigger`, `set_led`,
`set_rumble`), que continua funcionando via HID-raw.

Thread dedicada lê eventos e atualiza um snapshot protegido por RLock.
"""
from __future__ import annotations

import contextlib
import os
import threading
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, ClassVar

from hefesto_dualsense4unix.core import banco_do_udev
from hefesto_dualsense4unix.core import o_dono_do_evento as _ode
from hefesto_dualsense4unix.core.numeros_da_sony import PIDS_DUALSENSE, VENDOR_SONY
from hefesto_dualsense4unix.utils.espera import prontos_ou_acordado, prontos_para_ler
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

Borda = tuple[int, str, bool, float]


def _instante_do(evento: Any) -> float:
    """O carimbo que o kernel pôs no evento (o relógio de parede do evdev); sem ele, o de agora."""
    sec, usec = getattr(evento, "sec", None), getattr(evento, "usec", None)
    if isinstance(sec, int | float) and isinstance(usec, int | float):
        return float(sec) + float(usec) / 1e6
    return time.time()


@dataclass
class EvdevSnapshot:
    """Snapshot imutável do estado lido via evdev. ``bordas`` são as últimas ``BORDAS_GUARDADAS``
    de aperto e soltura: ``(número que só sobe, botão, apertou, instante)``."""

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
    """A faixa que um node evdev DECLARA para um eixo, lida do `absinfo`.

    Não é metadado decorativo: é o que separa "centro do analógico" de "talo à
    esquerda". O DualSense declara `0..255` e o Nintendo Pro declara
    `-32767..32767` — o mesmo valor CRU `0` significa *extremo esquerdo* num e
    *centro* no outro (medição de 06/08/2026, LUGAR-À-MESA-01).

    `flat` (zona morta declarada pelo aparelho; 0 no DualSense, 500 no Pro) e
    `fuzz` viajam junto porque quem for tratá-los depois precisa do número do
    APARELHO, não de uma tabela de "controles conhecidos" — que é a versão que
    só funciona numa máquina. **Nenhum dos dois é aplicado hoje**, e isso é
    escolha declarada: aplicar zona morta é decisão de produto, não de leitura.
    """

    minimo: int = 0
    maximo: int = 0
    flat: int = 0
    fuzz: int = 0
    resolucao: int = 0

    @property
    def e_a_faixa_do_dualsense(self) -> bool:
        """True se a faixa declarada já É a faixa canônica da casa (0..255)."""
        return self.minimo == 0 and self.maximo == EIXO_MAX_HEFESTO


def normalizar_eixo(valor: int, faixa: EixoAbsoluto | None) -> int:
    """Converte o valor CRU de um eixo para os 0..255 do domínio Hefesto.

    Sem isto, `EvdevReader._handle_abs` fazia `valor & 0xFF` — que é a
    identidade para quem já nasce em 0..255 e um moedor de carne para quem não
    nasce: no Nintendo Pro (-32767..32767) o CENTRO do analógico vira `0`, que
    em 0..255 significa **talo à esquerda e para cima**. O personagem anda
    sozinho para o canto e não para.

    Duas propriedades, e as duas têm teste:

    1. **O DualSense sai bit a bit idêntico ao de hoje.** Faixa `0..255` (e
       faixa ilegível/ausente) cai no MESMO `& 0xFF` de sempre — inclusive para
       valor fora da faixa, onde `& 0xFF` e um `clamp` discordariam. Este é um
       caminho quente de input de TODOS os controles: mudar o número de quem já
       funcionava para consertar quem não funciona é o defeito, não a cura.
    2. **A conversão é do APARELHO**, montada do `absinfo` do node aberto — não
       de uma lista de VID/PID conhecidos, que funcionaria só nesta mesa.

    Aritmética inteira com arredondamento meio-para-cima
    (`(x*510 + span) // (2*span)`): o centro do Pro dá exatamente **128**, e não
    os 127 que um `//` cru devolveria. Valor fora da faixa é grampeado — vindo
    de um aparelho com faixa declarada, ele é ruído, não intenção.
    """
    if faixa is None or faixa.maximo <= faixa.minimo or faixa.e_a_faixa_do_dualsense:
        return valor & 0xFF
    span = faixa.maximo - faixa.minimo
    cru = min(max(valor, faixa.minimo), faixa.maximo)
    return ((cru - faixa.minimo) * (2 * EIXO_MAX_HEFESTO) + span) // (2 * span)


def faixas_de_eixo(caps: Any, ev_abs: int) -> dict[int, EixoAbsoluto]:
    """Mapa `código evdev -> faixa declarada` a partir do `capabilities()`."""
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
    """Mapa `código evdev -> valor CRU do eixo AGORA`, do mesmo `absinfo`.

    SEMENTE-DO-REPOUSO-01 (medido 15/08/2026). O irmão do `faixas_de_eixo`: lá
    se lê a FORMA do eixo (min/max/flat/fuzz), aqui se lê a POSIÇÃO que o
    kernel já tem guardada. As duas vêm da mesma leitura, e é por isso que
    descartar esta era barato de fazer e caro de perceber — o `EvdevSnapshot`
    nascia com os sticks em 128 e só era corrigido por EVENTO, e **o evdev não
    emite evento para valor que não muda**. Um eixo parado desde antes do open
    chegava ao jogo como centro perfeito, fosse qual fosse a posição real.

    O caso que mediu: numa janela de 20 s com quatro controles na mesa, o
    `ABS_Y` de um DualSense no cabo ficou parado em **124** pelos 5001 quadros
    — zero transições — e o vpad publicou **128**. Os outros 15 eixos da mesma
    janela chegaram com erro ZERO, porque se mexeram e o evento veio. O
    `EVIOCGABS` do MESMO nó, no mesmo instante, devolvia 124: o kernel sabia
    (`docs/data/ensaios-brutos/2026-08-15-A1-entrada-em-repouso.txt`, seções 1
    e 2; célula `entrada.stick@dualsense` do mapa de canais).

    Fica em função separada de `EixoAbsoluto` de propósito: a faixa é
    PROPRIEDADE DO NÓ e sobrevive à conexão inteira (`self._eixos` a guarda), a
    posição é um INSTANTE e vale só no open. Guardá-las na mesma estrutura
    convidaria alguém a ler mais tarde um valor congelado no open como se fosse
    o estado de agora.

    Tolerante pelo mesmo contrato do `faixas_de_eixo`: eixo sem `absinfo`
    legível, ou com `value` que não converte para inteiro, fica FORA do mapa —
    e quem consome não semeia aquele eixo, caindo no comportamento histórico.
    """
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
    """Atributo (`phys`/`uniq`) do input device no sysfs ("" se ilegível)."""
    try:
        with open(f"{device_dir}/{attr}", encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def _is_virtual_evdev(event_path: str) -> bool:
    """True se o evdev é virtual NOSSO (vpad/teclado) ou de uinput, não físico.

    FEAT-DSX-GAMEPAD-FLAVOR-01 — CRÍTICO: o gamepad virtual com máscara DualSense
    tem o MESMO VID/PID/nome/caps do controle real, então sem este filtro o
    `find_dualsense_evdev` poderia retornar o PRÓPRIO device virtual do daemon
    (feedback loop: o daemon lendo a própria saída). Devices uinput vivem sob
    `/sys/devices/virtual/input/` — esses seguem SEMPRE virtuais (Steam Input,
    teclado do daemon).

    BLUEZ-UHID-01 (2026-07-19): a subárvore `/devices/virtual/misc/uhid/` deixou
    de implicar "nosso vpad" — com BlueZ ≥5.73 (UserspaceHID default) o
    bluetoothd cria os HIDs dos controles BT FÍSICOS via /dev/uhid, no mesmo
    lugar. Nesse lugar, quem decide é a IDENTIDADE do vpad: uniq com o prefixo do MAC
    forjado 02:fe. Atributos ilegíveis → True (na dúvida, o risco maior é o
    feedback loop de auto-adoção).

    PERNA-MORTA-PHYS-01 (2026-08-12) — **a perna do `phys` não decide nada
    aqui, e isto é MEDIDO**. Este texto dizia "phys `hefesto-vpad` (blueprint)
    **ou** uniq 02:fe", como se fossem dois sinais independentes. São um só: o
    `ps_allocate_input_dev` do `hid_playstation` copia `bustype`, `vendor`,
    `product`, `version`, `uniq` e `name` para o `input_dev`, e **não copia
    `phys`** (`assets/dkms/hid-playstation/hid-playstation.c:691-718`; a cópia
    do `uniq` está na 704, e não existe linha equivalente para `phys` — fonte
    conferido contra o `srcversion` do módulo carregado). Na mesa de 12/08, os
    22 nós de entrada com pai `DRIVER=playstation` (vpads, cabo e rádio) traziam
    `phys` VAZIO, contra 10 nós de `DRIVER=hid-generic` da mesma máquina com o
    `phys` preenchido — o `hidinput_allocate` genérico faz a cópia que o
    `hid_playstation` não faz.

    Arrancar a perna do `phys` das duas linhas abaixo não muda **nenhum** dos 55
    vereditos desta máquina; arrancar a do `uniq` muda 6, e todos para pior (os
    dois DualSense de rádio viram "virtual" e somem do daemon — a regressão
    BLUEZ-UHID-01 de volta). A linha fica de propósito, e por uma razão que não
    é hid_playstation: sem o driver DKMS carregado, o vpad cai no `hid-generic`,
    que preenche `phys` — e aí a regra volta a valer. É rede de outro cenário,
    não a segunda perna deste.

    **O que isto custa, e é do usuário decidir:** a redundância que o texto prometia
    não existe hoje. Se o `player_mac` mudasse de prefixo, ou se um controle de
    rádio chegasse com `uniq` ilegível, não há segunda perna — o produto
    classificaria um aparelho de VERDADE como virtual. Restaurá-la é trivial e
    já tem molde nesta casa: ler `HID_PHYS` do `uevent` do HID **pai**, que vem
    preenchido, como `core/backend_pydualsense.py:585` e
    `broker/hidraw_broker.py:236` já fazem. Não foi feito aqui porque mudaria
    comportamento sem que ninguém tenha pedido.
    """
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
    """True se o udev marcou `LIBINPUT_IGNORE_DEVICE` neste nó de entrada.

    TOUCHPAD-DO-SISTEMA-01 (2026-08-09). É a pergunta "de quem é o cursor?":
    marcado, o libinput não enxerga o nó e o hefesto é a única fonte possível de
    ponteiro; desmarcado, quem move o cursor é o SISTEMA — e o hefesto tem de
    ficar fora, senão o mesmo dedo move o cursor duas vezes (o "engasgo" medido
    em 26/06 em `assets/76-dualsense-touchpad-libinput-ignore.rules`).

    Medido no nó vivo do ensaio em 09/08/2026 (o touchpad do DualSense por USB): a
    propriedade ``LIBINPUT_IGNORE_DEVICE`` vale ``1``. Desde 08/10/2026 a
    pergunta vai à `libudev` (`core/banco_do_udev.py`), e não ao arquivo interno
    do udev, cujo formato o systemd não promete.

    Falha de leitura (sem a biblioteca, sem udev rodando, nó sumido no meio do
    caminho) devolve **False**, e isso não é um chute: sem base do udev nenhuma
    regra foi aplicada ao nó, então o libinput o está enxergando — "o sistema é
    o dono" é a resposta FISICAMENTE correta, e é também a conservadora, porque
    o pior caso dessa resposta é o hefesto não mover o cursor, nunca movê-lo em dobro.
    """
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
    """O `open_fd` do cliente do broker, criado uma vez por processo."""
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
    """O sysfs diz que o nó de entrada é de um DualSense (054c:0ce6/0df2)?

    Só leitura de dois arquivos do sysfs, sem abrir o nó. Nó ilegível é False,
    e a dúvida sai barata para os dois chamadores: no `abrir_input_device` o
    broker não é incomodado e o `PermissionError` sobe como antes; na vista
    dos externos (`discover_gamepads(especie=ESPECIE_EXTERNAL)`) o nó é aberto
    e a classificação o descarta, como antes — um externo nunca some por um
    sysfs que não se leu.
    """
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
    """O par VID/PID é de um DualSense físico."""
    return vendor == DUALSENSE_VENDOR and product in DUALSENSE_PIDS


DEV_INPUT_DIR = "/dev/input"


def _ha_broker_para_pedir() -> bool:
    """O socket do broker existe? É a mesma resolução do `HidrawBrokerClient`."""
    from hefesto_dualsense4unix.integrations.hidraw_broker_client import (
        DEFAULT_SOCKET_PATH,
        SOCKET_PATH_ENV,
    )

    return os.path.exists(os.environ.get(SOCKET_PATH_ENV, DEFAULT_SOCKET_PATH))


def _nos_de_evento(list_devices: Any) -> list[str]:
    """Os `eventN` que a descoberta percorre: os abertos E os do físico fechado.

    HIDE-SO-O-HIDRAW-02, achado pela conferência. O `list_devices()` do
    python-evdev só devolve o nó que o processo consegue abrir
    (`evdev/util.py:is_device` pede `os.access(R_OK | W_OK)`). Com os nós do
    DualSense físico nascendo `0600 root`, a descoberta nunca chegava ao
    `abrir_input_device`: o gamepad, o touchpad e os sensores de movimento
    sumiam do daemon, com o broker de pé pronto para servir o fd que ninguém
    pedia. A régua da frente não via, porque o dublê do `list_devices`
    devolvia também os nós fechados — mais frouxo que a biblioteca.

    A lista é a da biblioteca MAIS os nós que o processo não abre e que o
    sysfs diz serem de DualSense, e só quando há broker a quem pedir: sem o
    socket, nó fechado não tem porta, e a lista fica a de sempre.
    """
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


def _tecla_no_sysfs(caminho: str, tecla: int) -> bool | None:
    """O bitmap `capabilities/key` do sysfs tem o bit `tecla`? None = ilegível."""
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
    """O bitmap do sysfs tem o bit `tecla`? Ilegível é True: na dúvida, quem"""
    return _tecla_no_sysfs(caminho, tecla) is not False


def _gamepad_do_dualsense_no_sysfs(
    caminho: str,
) -> tuple[int, int, int, str, str] | None:
    """`(vendor, product, bustype, nome, uniq)` do nó de GAMEPAD de um DualSense,
    lidos no sysfs, sem abrir o nó (O-NO-DO-DUALSENSE-SE-CLASSIFICA-PELO-SYSFS-01).

    São os campos que a descoberta pedia ao `open` + ioctls (`EVIOCGID`,
    `EVIOCGNAME`, `EVIOCGUNIQ`, `EVIOCGBIT`): o kernel publica o mesmo
    `input_dev` nos dois lugares, então o registro sai igual ao que o fd
    diria. None quando o nó não é de DualSense, quando não tem o botão de
    gamepad, ou quando o sysfs não responde um dos seis arquivos: aí o nó
    segue pelo caminho de sempre, que o abre. Vazio é resposta (o `uniq` sem
    endereço é o que o fd também diria); ilegível não é.
    """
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
    """Um `evdev.InputDevice` em volta de um fd que o broker serviu."""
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
    """Abre um nó evdev pelo caminho e, se ele estiver FECHADO, pelo broker."""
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
    """Número do node evdev (`event12` → 12) para ordenação determinística."""
    import re

    m = re.search(r"(\d+)$", path.name)
    return int(m.group(1)) if m else 0


class InputDirWatch:
    """Detector barato de mudança em /dev/input (PERF-MULTI-CONTROLLER-01)."""

    def __init__(self, root: str = "/dev/input", *, dono: Any = None) -> None:
        self._root = root
        self._dono = dono
        self._last: frozenset[str] | None = None
        self._ficha: tuple[int, ...] | None = None
        self.nasceu = False

    def poll(self) -> bool:
        """True se o conteúdo de /dev/input mudou desde o último poll (ou 1ª vez)."""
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
    """Mapeia IDENTIDADE (MAC normalizado) -> node evdev de cada DualSense físico.

    FEAT-DSX-CONTROLLER-IDENTITY-01: a identidade universal de um controle no
    projeto é o MAC (o `uniq` do evdev == `serial_number` do hidapi, ambos
    normalizados via `norm_mac`). Nodes evdev são VOLÁTEIS (re-enumeração pós
    storm/replug muda `eventN`); a chave por MAC sobrevive. Nodes sem `uniq`
    legível (não deveria acontecer com hid_playstation) usam o próprio path
    como chave-fallback, prefixado com "path:" para nunca colidir com um MAC.

    Aqui o MAC pode ser tratado como identidade — diferente do inventário de
    externos, que precisa de `_external_dedup_key`. O endereço SINTÉTICO que
    colide entre aparelhos nasce no `hid-nintendo` degradado, e esta função é
    fechada em `DUALSENSE_VENDOR`/`DUALSENSE_PIDS`: quem chega até o
    `setdefault` passou pelo `hid_playstation`, cujo patch DKMS (0001, retry de
    feature report) não fabrica endereço nenhum — sem MAC do firmware o probe
    falha e o device nem aparece. Vale igual para
    `_discover_dualsense_por_nome`, que tem o mesmo filtro de vendor.

    Filtra devices virtuais (uinput, ver `_is_virtual_evdev`) e nodes sem caps
    de gamepad (touchpad/motion sensors ficam de fora).

    LUGAR-À-MESA-01/E2: passou a ser uma VISTA da descoberta única
    (`discover_gamepads`) — o laço, os filtros e a regra de chave continuam
    exatamente os mesmos, mas moram num lugar só. `com_sysfs=False` porque
    este caminho nunca leu driver/hidraw e não vai começar a pagar por eles.
    """
    return {
        gp.identidade: Path(gp.evdev_path)
        for gp in discover_gamepads(com_sysfs=False)
        if gp.especie == ESPECIE_DUALSENSE
    }


def find_all_dualsense_evdevs() -> list[Path]:
    """Todos os evdevs principais (gamepad) de DualSense FÍSICOS, ordenados.

    Compat: wrapper de `discover_dualsense_evdevs` que descarta a identidade.
    Ordena por número do node para eleição estável entre execuções.
    """
    return sorted(discover_dualsense_evdevs().values(), key=_event_num)


def find_dualsense_evdev() -> Path | None:
    """Retorna path do evdev principal do DualSense FÍSICO; None se não houver.

    Ignora devices virtuais (uinput) — ver `_is_virtual_evdev`. É o primeiro
    (ordem determinística) de `find_all_dualsense_evdevs`.
    """
    paths = find_all_dualsense_evdevs()
    return paths[0] if paths else None


_BUS_NAMES: dict[int, str] = {0x03: "usb", 0x05: "bluetooth"}

_SYSFS_WALK_MAX_LEVELS = 10


def _bus_name(bustype: int) -> str:
    """Nome legível do barramento evdev ("usb" | "bluetooth" | "0xNN")."""
    return _BUS_NAMES.get(bustype, f"0x{bustype:02x}")


def _sysfs_driver_hidraw(device_dir: str) -> tuple[str | None, str | None]:
    """(driver, hidraw) subindo o sysfs a partir do dir do input device."""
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
    """Resolve (driver, hidraw) de um node evdev via /sys/class/input."""
    import os

    try:
        name = os.path.basename(event_path)
        device_dir = os.path.realpath(f"/sys/class/input/{name}/device")
    except Exception:
        return None, None
    return _sysfs_driver_hidraw(device_dir)


def _is_synthetic_uniq(uniq_raw: str | None, vendor: int, product: int) -> bool:
    """True se o `uniq` é o endereço SINTÉTICO do `hid-nintendo`, não o do aparelho.

    O patch `0003-HID-nintendo-pad-USB-commands-and-survive-no-dev-inf.patch`
    (parâmetro `usb_probe_degrade`) FABRICA um endereço quando o controle não
    responde ao `REQ_DEV_INFO` no cabo — o caso dos clones. A receita é
    `02` + VID + PID + número do barramento: o `02` marca "administrado
    localmente" (nunca colide com OUI de fabricante) e o resto é só a tupla
    VID/PID/bus. Não há um bit do APARELHO ali, e o próprio comentário do patch
    admite: "two identical clones plugged at once would share it".

    Casamos só os cinco primeiros octetos (`02` + VID + PID). O sexto é o
    `hdev->bus` visto pelo hid-core, que não temos como reproduzir com garantia
    a partir do `bustype` do evdev — exigi-lo faria a detecção falhar em
    SILÊNCIO, que é exatamente o modo de falha que este código existe para
    impedir. Um endereço real que casasse esse prefixo por acaso teria de ser
    localmente administrado E carregar o próprio VID/PID: não acontece.
    """
    from hefesto_dualsense4unix.core.sysfs_leds import norm_mac

    hexs = norm_mac(uniq_raw)
    if hexs is None or len(hexs) != 12:
        return False
    return hexs[:10] == f"02{vendor:04x}{product:04x}"


def _evdev_owner_dir(event_path: str) -> str | None:
    """Diretório sysfs do APARELHO dono deste node evdev (None se irresolvível).

    `/sys/class/input/<eventN>/device` cai em `<dono>/input/inputN`; o dono é a
    instância HID (`0005:054C:0CE6.0008`) para tudo que passa pelo hid-core —
    USB e Bluetooth — ou a interface USB (`3-1:1.0`) para o `xpad`, que não é
    HID. Serve de identidade de aparelho por duas propriedades observadas no
    sysfs vivo:

    - é ÚNICO por construção: o hid-core numera as instâncias em sequência, então
      dois clones idênticos ligados juntos caem em dirs diferentes
      (`...:2009.0001` contra `...:2009.0006`);
    - é COMPARTILHADO pelos vários nodes evdev do MESMO aparelho — gamepad, IMU,
      touchpad e headset jack são todos filhos da mesma instância HID. É isso que
      mantém a deduplicação colapsando um controle numa entrada só.

    Deliberadamente NÃO usamos `phys` para este papel: ele vem VAZIO em TODO
    aparelho da classe DualSense, porque o `ps_allocate_input_dev` do
    `hid_playstation` não copia `hdev->phys` para o `input_dev`
    (`assets/dkms/hid-playstation/hid-playstation.c:691-718`).

    PERNA-MORTA-PHYS-01 (2026-08-12): este texto dizia "nos controles por
    Bluetooth (que o BlueZ cria via /dev/uhid) ele vem VAZIO", atribuindo a
    ausência ao TRANSPORTE. Medido na mesa de 12/08: o `phys` vem vazio também
    nos DualSense por CABO, que nem passam por uhid — nos 22 nós com pai
    `DRIVER=playstation` sem exceção. A causa é o driver, não o transporte, e a
    diferença importa: quem lesse o texto velho poderia concluir que `phys`
    serve de identidade no cabo. Não serve em lugar nenhum desta classe.
    """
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
    """Chave de IDENTIDADE DE APARELHO para deduplicar o inventário de externos.

    Ordem de preferência:

    1. o MAC (`uniq`) QUANDO ele identifica o aparelho — é a identidade universal
       do projeto (FEAT-DSX-CONTROLLER-IDENTITY-01): sobrevive a replug e casa a
       sessão USB com a sessão Bluetooth do MESMO controle;
    2. o dono no sysfs (`dev:<instância HID>`) quando o `uniq` falta ou é o
       endereço sintético do `hid-nintendo` degradado — que é a MESMA string para
       dois clones idênticos (ver `_is_synthetic_uniq`). Sem esta perna o segundo
       clone era ENGOLIDO pelo `setdefault` e sumia do inventário inteiro: não
       aparecia na GUI, não recebia número de jogador, sem uma linha de log. Com
       o alvo de quatro controles simultâneos e dois aparelhos Nintendo-class
       (Pro genuíno + 8BitDo, ambos 057e:2009), isso é rotina, não borda;
    3. o próprio node (`path:`), último recurso quando nem o sysfs responde.

    Os três espaços são disjuntos por prefixo: um MAC normalizado é só dígito hex
    minúsculo, então nunca colide com `dev:` nem com `path:`.
    """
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
    """Um controle FÍSICO visto pela descoberta única, com tudo o que se sabe.

    Um registro por PLÁSTICO (os vários nodes de um mesmo aparelho — gamepad,
    IMU, touchpad — colapsam num só), com a `identidade` já resolvida pela
    regra da própria espécie. É o que a LUGAR-À-MESA-01 chama de *um produtor
    de identidade em vez de dois*.
    """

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
        """O dict do inventário 8BIT-01, com as MESMAS oito chaves de sempre."""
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
    """`int(valor)` tolerante — devolve `reserva` se o campo não converter."""
    try:
        return int(valor)
    except Exception:
        return reserva


_INVENTARIO_PELA_GERACAO: dict[
    tuple[bool, str | None, bool], tuple[tuple[int, ...], tuple[GamepadDescoberto, ...]]
] = {}
_INVENTARIO_TRAVA = threading.Lock()


def _esquecer_o_inventario() -> None:
    """O dono desarmou: o inventário guardado não tem mais quem o invalide."""
    with _INVENTARIO_TRAVA:
        _INVENTARIO_PELA_GERACAO.clear()


_ode.ao_desarmar(_esquecer_o_inventario)


def _ficha_da_descoberta(com_sysfs: bool) -> tuple[int, ...] | None:
    """A ficha do dono que prende o inventário; None = não se guarda nada."""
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
    """Uma cópia que quem chama pode mudar sem mudar o inventário guardado."""
    return replace(gp, eixos=dict(gp.eixos))


def discover_gamepads(
    *, com_sysfs: bool = True, especie: str | None = None
) -> list[GamepadDescoberto]:
    """Descoberta ÚNICA: classifica cada node de /dev/input numa volta só.

    LUGAR-À-MESA-01/E2. Até aqui havia DOIS laços — `discover_dualsense_evdevs`
    e `discover_external_gamepads` — que abriam **todos** os nodes, cada um com
    a sua regra de identidade e o seu filtro. Quem precisava dos dois lados
    pagava a enumeração duas vezes, e a identidade de um mesmo aparelho tinha
    dois donos. Agora as duas portas antigas são VISTAS desta função, com o
    contrato de retorno intacto.

    Regras preservadas, uma a uma:

    - virtuais fora (`_is_virtual_evdev`) — cobre o vpad uhid do daemon, os
      vpads do Steam Input e o teclado virtual;
    - só nodes com caps de gamepad (`BTN_GAMEPAD`/`BTN_SOUTH`): touchpad e
      motion sensors ficam de fora;
    - espécie `dualsense` para `DUALSENSE_VENDOR` + `DUALSENSE_PIDS`,
      `external` para todo o resto;
    - **identidade por espécie, e a diferença é medida**: o DualSense usa o MAC
      direto (`norm_mac(uniq)`, `path:` como último recurso) porque esta perna é
      fechada em vendor e o `hid_playstation` não fabrica endereço; o externo
      usa `_external_dedup_key`, que sabe descartar o endereço SINTÉTICO do
      `hid-nintendo` degradado — igual para dois clones idênticos;
    - 1º node vence por espécie+identidade (ordem estável por número de node).

    `com_sysfs=False` pula a subida no sysfs (driver/hidraw): é o que o caminho
    do co-op nunca leu e não vai começar a pagar.

    `especie` devolve só aquela espécie (None = as duas, como sempre). Com
    `ESPECIE_EXTERNAL`, o nó que o sysfs diz ser de DualSense
    (`_no_de_dualsense_no_sysfs`) sai da volta ANTES de abrir, esteja ele
    aberto ou fechado (O-INVENTARIO-DOS-EXTERNOS-NAO-ABRE-O-DUALSENSE-01,
    25/09/2026). Medido no ensaio com os quatro controles: o inventário
    dos externos abria pelo broker o nó de gamepad de cada DualSense a cada
    1,3 s (o tique de 2 s e a janela, a cada 4 s), só para ler a identidade e
    descartar — duas linhas por nó, uma em cada diário. Na dúvida (sysfs
    ilegível) o nó é aberto e descartado pela classificação, como antes. Quem
    quer o DualSense não passa espécie e continua abrindo o nó.

    **O que a função NÃO faz: adotar ninguém.** Devolver um externo aqui é dizer que
    ele existe e qual a forma dos eixos dele — não é dar-lhe vpad nem lugar na
    partida. O veto de 19/07 (*"externo não ganha controle virtual"*) segue de
    pé; quem o derruba é a `E3`, e é do usuário.

    CUSTO (lição PERF-MULTI-CONTROLLER-01): touchpad, movimento, teclado,
    mouse e botão de energia ficam de fora pelo sysfs, sem abrir
    (A-DESCOBERTA-LE-O-SYSFS-E-NAO-ABRE-O-NO-01, 28/09/2026), e o nó de
    gamepad do DualSense se classifica pelo sysfs, sem abrir e sem pedido ao
    broker (`_gamepad_do_dualsense_no_sysfs`,
    O-NO-DO-DUALSENSE-SE-CLASSIFICA-PELO-SYSFS-01, 28/09/2026): até ali cada
    hotplug pedia ao broker o gamepad de cada controle, e a saída de um fazia
    os outros três pedirem. Abre (open + ioctls + close) só o gamepad externo,
    cuja faixa de eixos é dele, e o nó que o sysfs não responde; este, se for
    do físico fechado, pelo broker. Fora do event loop, sempre. **GRAU:
    SUSPEITA COM MECANISMO** sobre o delta: o caminho DualSense passa a chamar
    `capabilities()` também nos nodes de outro vendor (antes o filtro de vendor
    curto-circuitava antes) — alguns ioctls a mais por node, num caminho que já
    é gated pelo `InputDirWatch` e só roda em hotplug. Não foi medido com
    aparelho na mesa.

    **Com o dono do evento armado** (O-REPOUSO-ESPERA-O-EVENTO-01, 29/09/2026),
    o inventário de cada `(com_sysfs, especie)` fica guardado até `/dev/input`
    mudar, e cobre as sete portas desta função (o tique dos externos, o
    `controller.list`, o co-op, o `sensor_hub`, o `_locate` do leitor e o
    reencontro por identidade). Cada chamada devolve cópias: os consumidores
    mutam o que recebem. A volta em que um nó falhou ao abrir não se guarda.
    """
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
            return [_copia_do_descoberto(gp) for gp in guardado[1]]
    houve_falha = False

    encontrados: dict[tuple[str, str], GamepadDescoberto] = {}
    for path in sorted(_nos_de_evento(list_devices), key=lambda p: _event_num(Path(p))):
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
            continue
    if ficha is not None and not houve_falha:
        with _INVENTARIO_TRAVA:
            _INVENTARIO_PELA_GERACAO[chave] = (
                ficha,
                tuple(_copia_do_descoberto(gp) for gp in encontrados.values()),
            )
    return list(encontrados.values())


def localizar_node_por_identidade(identidade: str) -> Path | None:
    """Node evdev do controle de `identidade` — DualSense **ou** externo.

    É o REENCONTRO da `E2`: `EvdevReader._locate` só sabia procurar em
    `discover_dualsense_evdevs()`, então um controle externo que perdesse o
    node (replug, re-enumeração pós-storm, troca de barramento) nunca mais era
    achado — o `eventN` é volátil e a identidade é o que sobrevive.

    Não confere espécie de propósito: quem chama já escolheu O CONTROLE, e a
    identidade é única entre eles. Quem NÃO tem alvo continua caindo em
    `find_dualsense_evdev`, que segue fechado em Sony — sem alvo, adotar um
    externo seria adoção por acidente.
    """
    for gp in discover_gamepads(com_sysfs=False):
        if gp.identidade == identidade:
            return Path(gp.evdev_path)
    return None


def discover_external_gamepads() -> list[dict[str, Any]]:
    """Inventário READ-ONLY de gamepads físicos NÃO-DualSense (8BIT-01).

    Enumera os evdevs com caps de gamepad (BTN_GAMEPAD/BTN_SOUTH) SEM filtro
    de vendor — 8BitDo em modo Switch (057e:2009/hid-nintendo), X-input
    (045e:028e/xpad), qualquer marca. Exclusões, nesta ordem:

    1. Virtuais via `_is_virtual_evdev` (`/devices/virtual/`): cobre o vpad
       uhid do daemon (vive sob /devices/virtual/misc/uhid), os vpads do
       Steam Input e o teclado virtual do próprio daemon (uinput) — que, além
       de virtual, nem tem caps de gamepad.
    2. DualSense/Edge físicos (`DUALSENSE_VENDOR` + `DUALSENSE_PIDS`): são o
       domínio do caminho existente (`discover_dualsense_evdevs`); este
       inventário é SÓ dos externos — uma lista de controles com um dono só.

    Por device: name, vid/pid (hex 4 dígitos minúsculo, ex. "057e"), bus
    ("usb" | "bluetooth" | "0xNN"), uniq (MAC como o kernel reporta, ou
    None), driver do kernel (readlink no sysfs, tolerante a ausência),
    evdev_path e hidraw irmão (quando resolvível). Tudo JSON-serializável.

    Dedup pela IDENTIDADE DE APARELHO (`_external_dedup_key`): 1º node vence
    (ordem estável por número de node). A chave é o MAC quando ele identifica o
    aparelho e o dono no sysfs quando não identifica — `uniq` ausente, ou o
    endereço SINTÉTICO que o `hid-nintendo` degradado fabrica, igual para dois
    clones idênticos. Colapsar os vários nodes de um controle (gamepad, IMU,
    touchpad) numa entrada só continua sendo requisito: os dois lados têm teste.

    CUSTO (lição PERF-MULTI-CONTROLLER-01, e o custo de hoje): o nó que o
    sysfs diz ser de DualSense NÃO é aberto — nem pelo caminho, nem pelo
    broker (O-INVENTARIO-DOS-EXTERNOS-NAO-ABRE-O-DUALSENSE-01, 25/09/2026). O
    resto abre pelo caminho, um por um (open + ioctls + close), só quando o
    sysfs diz que o nó tem botão de gamepad: os 20 nós por volta que a máquina
    do usuário abria (botões de energia, entradas de áudio, HDMI, mouse e teclado)
    ficam de fora sem abrir desde a A-DESCOBERTA-LE-O-SYSFS-E-NAO-ABRE-O-NO-01
    (28/09/2026). Fora do event loop, sempre. Quem
    chama: o tique dos externos do daemon, a cada 2 s
    (`ExternalLedSync.tick`, no executor), e o `controller.list` com
    `{"external": true}`, via thread — a janela aberta pede a cada 4 s, e a
    CLI `controller list` e os seletores da `app/actions` pedem pelo mesmo
    handler.

    LUGAR-À-MESA-01/E2: virou uma VISTA da descoberta única
    (`discover_gamepads`). As oito chaves do dict e a regra de dedup são as
    mesmas; cada chamada devolve dicts NOVOS, porque os consumidores os mutam
    (o `controller.list` carimba `holders` e a identidade do aparelho).
    """
    return [
        gp.como_entrada_de_inventario()
        for gp in discover_gamepads(especie=ESPECIE_EXTERNAL)
        if gp.especie == ESPECIE_EXTERNAL
    ]


def _posicao_no_kernel(dev: Any, code: int) -> int | None:
    """O valor que o ``input_dev`` guarda para o eixo; ``None`` quando o kernel não responde."""
    try:
        return int(dev.absinfo(code).value)
    except OSError as exc:
        logger.debug("evdev_eixo_ilegivel", codigo=code, err=str(exc))
        return None


class _EvdevReconnectLoop:
    """Loop base de leitura evdev com auto-reconnect e backoff exponencial."""

    _device_path: Path | None
    _stop_flag: threading.Event
    _thread: threading.Thread | None
    _reopen_flag: threading.Event
    _wake_lock: threading.Lock
    _wake_r: int
    _wake_w: int
    _active_dev: Any = None
    _stale_watch: Any = None
    _espera_sem_no: Any = None
    _THREAD_NAME: ClassVar[str] = "hefesto-evdev-base"
    _SELECT_TIMEOUT_S: ClassVar[float] = 0.5

    _CONFERIR_MUDO_S: ClassVar[float] = 2.0

    _CONFIRMAR_MUDO: ClassVar[int] = 2

    _TOLERANCIA_MUDO: ClassVar[int] = 2

    _TETO_SEM_AVISO_S: ClassVar[float] = 60.0

    _BUSCAS_DEPOIS_DO_AVISO: ClassVar[int] = 3

    _RELE_O_KERNEL_NO_BURACO: ClassVar[bool] = False
    _no_buraco: bool = False
    _relido: bool = False

    def __init__(self) -> None:
        """Self-pipe de wake (HANG-01, padrão GYRO-FD-01/PhysicalReportReader)."""
        self._reopen_flag = threading.Event()
        self._wake_lock = threading.Lock()
        self._wake_r, self._wake_w = -1, -1
        self._grab: bool = False
        self._grab_state: str = "off"

    @staticmethod
    def _novo_wake_pipe() -> tuple[int, int]:
        r, w = os.pipe()
        os.set_blocking(r, False)
        os.set_blocking(w, False)
        return r, w

    def _wake(self) -> None:
        """1 byte no self-pipe: acorda o select da thread dona na hora."""
        with self._wake_lock:
            if self._wake_w >= 0:
                with contextlib.suppress(OSError):
                    os.write(self._wake_w, b"w")

    def _drain_wake(self) -> None:
        """Esvazia o self-pipe (não-bloqueante; bytes velhos não acumulam)."""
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
        """Espera o fd do `dev` OU o self-pipe de wake ficarem prontos."""
        return prontos_ou_acordado(dev.fd, self._wake_r, self._SELECT_TIMEOUT_S)

    def _find_device(self) -> Path | None:  # pragma: no cover
        raise NotImplementedError

    def _handle_event(self, event: Any, ecodes: Any) -> None:  # pragma: no cover
        raise NotImplementedError

    def _reset_on_disconnect(self) -> None:  # pragma: no cover
        raise NotImplementedError

    @property
    def grab_state(self) -> str:
        """Estado observável do EVIOCGRAB: off | pending | held | failed."""
        return self._grab_state

    def set_grab(self, grab: bool) -> bool:
        """Liga/desliga o EVIOCGRAB neste nó (thread-safe-ish)."""
        self._grab = grab
        dev = self._active_dev
        if dev is None:
            self._grab_state = "pending" if grab else "off"
            return True
        if grab and self._grab_state == "held":
            return True
        if not grab and self._grab_state != "held":
            self._grab_state = "off"
            return True
        try:
            if grab:
                dev.grab()
                self._grab_state = "held"
            else:
                dev.ungrab()
                self._grab_state = "off"
            return True
        except Exception as exc:
            if grab:
                self._grab_state = "failed"
                logger.warning(
                    "evdev_grab_failed",
                    path=str(self._device_path),
                    err=str(exc),
                    hint="outro leitor exclusivo? físico ficaria DOBRADO no jogo",
                )
                return False
            self._grab_state = "off"
            return True

    def _reapply_grab(self, dev: Any) -> None:
        """Reaplica o grab pedido ao (re)abrir o device, com estado observável."""
        if not self._grab:
            return
        try:
            dev.grab()
            self._grab_state = "held"
        except Exception as exc:
            self._grab_state = "failed"
            logger.warning(
                "evdev_grab_failed",
                path=str(self._device_path),
                err=str(exc),
                hint="grab falhou ao reabrir o device; o controle pode dobrar input",
            )

    def _grab_volta_a_pendente(self) -> None:
        """Grab pedido volta a "pending" quando o device cai."""
        if self._grab:
            self._grab_state = "pending"

    def _o_kernel_discorda(
        self, dev: Any, ecodes: Any
    ) -> dict[str, tuple[int, int]]:
        """Hook "o kernel ainda concorda comigo?". No-op na base (VIGIA-DO-MUDO-01)."""
        return {}

    def _fora_do_quadro(self, event: Any, dev: Any, ecodes: Any) -> bool:
        """O protocolo do ``SYN_DROPPED``: o resto do quadro não vale, e o ``SYN_REPORT`` seguinte
        relê o estado do kernel. Devolve se o evento fica de fora do ``_handle_event``.

        O que sobrou do lote foi lido antes da releitura, então é o estado de antes. Refeito depois,
        ele prende o botão: o ``EVIOCGKEY`` esvazia as teclas da fila do nó, e o soltar que estava
        ali não chega mais. Por isso ``_relido`` faz o laço largar o lote.
        """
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
        """Hook "a fila do nó transbordou, releia o kernel". Devolve se releu; a base não relê."""
        return False

    def _on_device_opened(self, dev: Any) -> None:
        """Hook genérico "o device acabou de abrir". No-op na base."""

    def _log_prefix(self) -> str:  # pragma: no cover
        raise NotImplementedError

    def is_available(self) -> bool:
        return self._device_path is not None

    def refresh_device(self) -> bool:
        """Re-procura o device de input quando ainda não há um path."""
        if self._device_path is None:
            self._device_path = _o_no_que_voltou(self, self._find_device())
        return self._device_path is not None

    def is_stale(self) -> bool:
        """True se o reader está preso num node de evdev OBSOLETO."""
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
        """Pede à thread dona que largue o device atual e reabra o canônico.

        HANG-01: NÃO fecha mais o fd de fora (era o `dev.close()` cross-thread
        do HEAD) — zera o path em cache (próximo ciclo re-localiza o node
        certo) e só SINALIZA (`_reopen_flag` + wake do self-pipe); é a própria
        thread do `_run` que larga o device, no `finally` do `_run`. Best-effort.
        """
        logger.info(f"{self._log_prefix()}_reopen_requested", reason=reason)
        self._device_path = None
        self._reopen_flag.set()
        self._wake()

    def start(self) -> bool:
        if not self.is_available():
            prefix = self._log_prefix()
            key = "evdev_reader_unavailable" if prefix == "evdev" else f"{prefix}_unavailable"
            logger.debug(key)
            return False
        if self._thread is not None and self._thread.is_alive():
            return True
        self._stop_flag.clear()
        self._reopen_flag.clear()
        if self._wake_r < 0 or self._wake_w < 0:
            self._wake_r, self._wake_w = self._novo_wake_pipe()
        self._thread = threading.Thread(target=self._run, name=self._THREAD_NAME, daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        """Para a thread; idempotente."""
        self._stop_flag.set()
        self._wake()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=2.0)
            self._thread = None
            if not thread.is_alive():
                self._close_wake_pipe()
        else:
            self._close_wake_pipe()

    def _read_until_signaled(self, dev: Any, ecodes: Any) -> str:
        """Lê eventos do `dev` até stop/reopen pedido; devolve o motivo."""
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

    def _run(self) -> None:
        """Loop com auto-reconnect; ENODEV/erro real dispara reset + reabrir."""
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
            self._device_path = path
            self._active_dev = dev
            self._reapply_grab(dev)
            self._on_device_opened(dev)
            try:
                reason = self._read_until_signaled(dev, ecodes)
            except OSError as exc:
                logger.warning(f"{prefix}_read_lost", err=str(exc), path=str(path))
                self._reset_on_disconnect()
                self._device_path = None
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
                self._active_dev = None
                with contextlib.suppress(Exception):
                    dev.close()
            if not self._stop_flag.is_set():
                time.sleep(0.1)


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
}

BOTOES_DO_EDGE: dict[str, str] = {
    "L4": "fn_esquerdo",
    "R4": "fn_direito",
    "L5": "traseira_esquerda",
    "R5": "traseira_direita",
}


class EvdevReader(_EvdevReconnectLoop):
    """Lê input do DualSense via evdev em thread dedicada.

    `start()` abre o device e inicia o loop. `snapshot()` retorna o estado
    atual (thread-safe). `stop()` encerra limpo. Montar não procura nó: quem
    procura é o `refresh_device()`, que o backend chama ao conectar e o
    `start()` chama antes de abrir.
    """

    BUTTON_MAP: ClassVar[dict[str, str]] = BOTOES_DO_LEITOR

    _THREAD_NAME: ClassVar[str] = "hefesto-evdev"
    _RELE_O_KERNEL_NO_BURACO: ClassVar[bool] = True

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
        """Re-aponta o reader para o controle de MAC `uniq` (normalizado)."""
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


    def _locate(self) -> Path | None:
        """Resolve o node do controle-alvo (por identidade) ou o 1º DualSense.

        LUGAR-À-MESA-01/E2 (reencontro): com alvo, procura na descoberta ÚNICA
        — que enxerga DualSense **e** externo. Antes só olhava
        `discover_dualsense_evdevs()`, então um externo que trocasse de `eventN`
        (replug, re-enumeração) nunca mais era reencontrado. Sem alvo, nada
        muda: continua o primeiro DualSense físico, porque adotar um externo
        sem ninguém ter pedido seria adoção por acidente — e a adoção é a `E3`.
        """
        if self._target_uniq is not None:
            return localizar_node_por_identidade(self._target_uniq)
        return find_dualsense_evdev()

    def _find_device(self) -> Path | None:
        return self._locate()

    def _on_device_opened(self, dev: Any) -> None:
        """Monta o normalizador DESTE aparelho e SEMEIA a posição de repouso."""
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
        z = getattr(ecodes, "ABS_Z", None)
        rz = getattr(ecodes, "ABS_RZ", None)
        with self._lock:
            self._eixos = eixos
            self._sintetizar_l2 = bool(eixos) and z is not None and z not in eixos
            self._sintetizar_r2 = bool(eixos) and rz is not None and rz not in eixos
            self._semear_posicao_de_repouso(posicoes, ecodes)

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
        """Escreve no snapshot a posição que o kernel já tinha no open.

        Chamado com `self._lock` seguro. Sem isto, um eixo que não emitisse
        nenhum `EV_ABS` depois do open ficaria no default do dataclass — 128
        nos sticks — para sempre (SEMENTE-DO-REPOUSO-01, medido em 15/08/2026;
        ver `posicoes_de_eixo`).

        Três decisões, e cada uma existe por causa de um jeito de errar:

        1. **Semeia pelo MESMO `normalizar_eixo` que os eventos usam**, e não
           por um "centro" qualquer. É o que mantém a semente e o primeiro
           evento com aquele mesmo valor produzindo o MESMO número — semear com
           um centro fixo seria trocar o 128 errado do DualSense por um 128
           errado no gatilho, que repousa em 0, e por um 128 errado em todo
           aparelho cujo centro não seja 128 (nenhuma das quatro unidades da
           mesa de 15/08 tem os quatro sticks em 128).
        2. **Gatilho entra na semeadura.** Ali o `absinfo.value` de repouso é 0,
           que é o default de hoje: semear não muda nada no caso comum, e
           acerta o caso que hoje erra — o gatilho já apertado quando o daemon
           sobe. Gatilho SINTETIZADO (Pro: sem `ABS_Z`/`ABS_RZ`) não aparece no
           mapa de posições e continua vindo do botão.
        3. **Stick com valor exatamente igual ao mínimo declarado NÃO é
           semeado.** É o valor que um `input_dev` recém-criado tem antes do
           primeiro report (memória zerada), e num DualSense — que declara
           `0..255` — ele é indistinguível de "talo à esquerda". Publicar um
           talo FANTASMA é o defeito que este módulo já descreve em
           `normalizar_eixo`: o personagem anda sozinho para o canto e não para,
           até alguém tocar o stick. Recusar deixa o 128 de hoje, que é
           regressão zero. Errar para o lado de guardar. Num aparelho de faixa
           com sinal (o Pro, `-32767..32767`) o mínimo é o talo de verdade e o
           valor de memória zerada é `0`, que já é o centro: lá a recusa nunca
           tem o que fazer.
        """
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
        """Os eixos em que o kernel e o nosso snapshot discordam AGORA.

        VIGIA-DO-MUDO-01 (17/08/2026), e é a cura de um defeito medido duas
        vezes: o leitor de evdev com o fd ABERTO, sem erro, sem `ENODEV`, sem
        uma linha de log — e sem entregar um evento sequer. Sintoma publicado:
        o vpad emitindo na cadência normal (1573 reports em 10 s pelo espelho
        do hidraw, que é outro leitor e estava vivo) com os sticks parados. Só
        `systemctl restart` curava.

        **Por que o kernel pode ser perguntado, e a resposta é confiável.** O
        `EVIOCGABS` lê o estado que o `input_dev` guarda, não a nossa fila de
        eventos. A distinção é o ensaio inteiro: quando a fila para de chegar —
        nó obsoleto que não deu `ENODEV`, ou grab tomado por outro processo — o
        `absinfo` **continua andando**. Medido no ensaio em 17/08, com o daemon
        segurando o grab do `event25`: um segundo leitor sem grab recebe zero
        eventos e mesmo assim vê o `absinfo` acompanhar o kernel.

        E é o mesmo fato que a `posicoes_de_eixo` já registrava desde a
        SEMENTE-DO-REPOUSO-01: *"o `EVIOCGABS` do MESMO nó, no mesmo instante,
        devolvia 124 — o kernel sabia"*. Lá isso serviu para semear o open;
        aqui serve para vigiar o resto da conexão. A casa já tinha a régua.

        **Por que compara NORMALIZADO, e não cru.** O snapshot guarda o valor
        na escala canônica da casa. Normalizar o cru do kernel pela mesma
        `normalizar_eixo`, com a mesma faixa, é o que faz a comparação ser
        entre duas leituras do mesmo eixo — e não entre duas unidades.

        Vazio significa "concordamos" **ou** "não sei conferir" (sem `absinfo`
        legível, faixa desconhecida, eixo ausente). Os dois têm de sair iguais:
        não saber nunca pode derrubar o fd.
        """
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
        """O retrato inteiro, do estado que o kernel guarda: o transbordo leva os eventos, não o
        estado. O aperto do buraco conta uma borda. Sem as teclas, o retrato fica como estava."""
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
            self._instante = time.time()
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
        """O device caiu: botões soltos, analógicos no centro e gatilhos no zero."""
        with self._lock:
            self._pressed.clear()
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
            _acordar_quem_entrega_ao_jogo()
        depois = self._snapshot.buttons_pressed
        if depois is not antes and depois != antes:
            _acordar_quem_entrega_ao_jogo()

    _CONTAGENS_QUE_ACORDAM: ClassVar[int] = 2

    def _eixos_do_quadro(self) -> tuple[int, ...]:
        """Os seis eixos do snapshot (sticks e gatilhos), na escala canônica."""
        s = self._snapshot
        return (s.lx, s.ly, s.rx, s.ry, s.l2_raw, s.r2_raw)

    def _o_quadro_andou(self) -> bool:
        """O quadro que o `EV_SYN` fecha move algum eixo `_CONTAGENS_QUE_ACORDAM` ou mais?

        Compara com os eixos do último despertar, não com o quadro anterior: o ±1 do stick
        parado nunca soma duas contagens, e uma deriva lenta acorda quando soma. Um quadro,
        um despertar, qualquer que seja o número de eixos que andaram.
        """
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
        """Valor do eixo `code` na faixa canônica da casa (0..255)."""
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
        """Gatilho DIGITAL: o botão vira 0/255 quando o eixo não existe.

        O Nintendo Pro não publica `ABS_Z`/`ABS_RZ` — o ZL/ZR dele é botão, não
        eixo (medido em 06/08/2026). Sem esta síntese o gatilho fica **0 para
        sempre** e o dedo da pessoa não chega ao jogo.

        Chamado sempre, mas só faz algo quando o open confirmou que o eixo
        FALTA neste aparelho. Num DualSense o eixo existe, a síntese fica
        desligada, e o `BTN_TL2` continua sendo só um botão — sobrescrever o
        analógico com 255 ao cruzar o limiar seria matar o gatilho adaptativo,
        que é metade do produto.
        """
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
        if self._dpad_y < 0:
            self._pressed.add("dpad_up")
        elif self._dpad_y > 0:
            self._pressed.add("dpad_down")
        if self._dpad_x < 0:
            self._pressed.add("dpad_left")
        elif self._dpad_x > 0:
            self._pressed.add("dpad_right")
        for direcao in sorted(self._pressed - antes):
            self._contar_o_aperto(direcao)
        for direcao in sorted(antes - self._pressed):
            self._anotar_a_borda(direcao, False)
        self._sync_buttons_to_snapshot()

    def _contar_o_aperto(self, nome: str) -> None:
        """Uma borda de solto a apertado (O-BOTAO-CHEGA-AO-JOGO-COMO-ELE-E-01)."""
        self._apertos = {**self._apertos, nome: self._apertos.get(nome, 0) + 1}
        self._anotar_a_borda(nome, True)

    def _anotar_a_borda(self, nome: str, apertou: bool) -> None:
        """Guarda a borda com o instante do evento que a trouxe, para quem filtra o tremor."""
        self._bordas_contadas += 1
        self._bordas = (
            *self._bordas[-(BORDAS_GUARDADAS - 1):],
            (self._bordas_contadas, nome, apertou, self._instante),
        )

    def _sync_buttons_to_snapshot(self) -> None:
        self._snapshot = self._with(
            buttons_pressed=frozenset(self._pressed), apertos=self._apertos, bordas=self._bordas
        )

    def _with(self, **changes: Any) -> EvdevSnapshot:
        current = self._snapshot
        fields = ("l2_raw", "r2_raw", "lx", "ly", "rx", "ry", "buttons_pressed", "apertos",
                  "bordas")
        values = {f: changes.get(f, getattr(current, f)) for f in fields}
        return EvdevSnapshot(**values)


def _identidade_no_sysfs(caminho: str) -> tuple[int, int, str, str] | None:
    """`(vendor, product, nome, uniq)` do nó de entrada, lidos no sysfs.

    São os mesmos quatro campos que o `open` + ioctls devolvem
    (`EVIOCGID`, `EVIOCGNAME`, `EVIOCGUNIQ`): o kernel publica o mesmo
    `input_dev` nos dois lugares. Aqui nada é aberto. Sem `vendor`/`product`
    legíveis, `None` — o nó sumiu no meio da volta, ou não é de entrada.
    """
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
    """MAC normalizado -> node evdev dos DualSense cujo nome contém `marcador`.

    Para os nodes AUXILIARES que o `hid_playstation` cria com o mesmo
    vendor/product e um sufixo no nome: "… Touchpad" e "… Motion Sensors".
    Chave por MAC (`uniq`) porque `eventN` é volátil — o mesmo contrato de
    identidade do resto do projeto (FEAT-DSX-CONTROLLER-IDENTITY-01); node sem
    `uniq` legível cai em "path:<caminho>", que nunca colide com MAC.

    **Decide tudo pelo sysfs e não abre nó nenhum**
    (A-DESCOBERTA-LE-O-SYSFS-E-NAO-ABRE-O-NO-01, 28/09/2026). Até aqui a função
    abria cada nó auxiliar de cada controle — pelo broker, porque o do físico
    nasce fechado — só para ler os quatro campos que o sysfs já publica. No
    diário de 26/09, com um controle fora da mesa, o leitor dele repetia esta
    volta a cada 5,30 s, e cada volta pedia ao broker o nó de movimento dos
    OUTROS dois: 1.933 pedidos em cada nó das 7h51 às 10h42. O broker agora só
    é chamado por quem vai LER o nó (`abrir_input_device`, no `_run`).

    Devices virtuais ficam de fora (`_is_virtual_evdev`): os vpads uhid do
    daemon publicam nodes com ESTES MESMOS nomes, e adotar um deles seria o
    daemon lendo a própria saída.
    """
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
    """MAC normalizado -> node evdev do TOUCHPAD de cada DualSense físico."""
    return _discover_dualsense_por_nome("Touchpad")


def discover_dualsense_motion_evdevs() -> dict[str, Path]:
    """MAC normalizado -> node evdev dos SENSORES DE MOVIMENTO de cada DualSense.

    É o node que `assets/78-dualsense-motion-not-joystick.rules` nomeia para
    tirá-lo da lista de joysticks. Diferente do espelho de motion do vpad
    (`core/physical_report_reader.py`), ele entrega o gyro JÁ DECODIFICADO
    pelo kernel e existe em TODOS os modos — inclusive com a emulação
    desligada, quando não há vpad nenhum para o espelho alimentar.
    """
    return _discover_dualsense_por_nome("Motion Sensors")


def _familia_pela_identidade(
    vendor: int, product: int, nome: str, versao: int | None
) -> str | None:
    """A família dona de um nó de movimento; `None` se o nó não é de movimento."""
    from hefesto_dualsense4unix.core.linhagem_nintendo import VIDS_NINTENDO

    if _e_um_dualsense(vendor, product) and "Motion Sensors" in nome:
        return FAMILIA_SONY
    if f"{vendor:04x}" in VIDS_NINTENDO and nome.endswith(_SUFIXO_DO_NO_DE_MOVIMENTO_NINTENDO):
        return FAMILIA_8BITDO if versao == _VERSAO_DO_8BITDO else FAMILIA_PRO
    return None


def _versao_no_sysfs(path: str | Path) -> int | None:
    """O `id/version` do nó, que separa o 8BitDo (`0200`) do Pro genuíno (`0210`)."""
    raiz = f"{SYS_CLASS_INPUT}/{Path(path).name}/device"
    try:
        with open(f"{raiz}/id/version", encoding="ascii") as fh:
            return int(fh.read().strip(), 16)
    except (OSError, ValueError) as erro:
        logger.debug("versao_do_no_ilegivel", no=str(path), erro=str(erro))
        return None


def familia_do_no_de_movimento(path: str | Path) -> str | None:
    """A família do nó de movimento em `path`, pelo sysfs, sem abrir o nó."""
    lido = _identidade_no_sysfs(str(path))
    if lido is None:
        return None
    vendor, product, nome, _uniq = lido
    return _familia_pela_identidade(vendor, product, nome, _versao_no_sysfs(path))


def discover_motion_evdevs() -> dict[str, Path]:
    """MAC normalizado -> node evdev de movimento de TODA família que o tem.

    O DualSense pelo «Motion Sensors» e a linhagem do `hid-nintendo` pelo « (IMU)». O 8BitDo em
    X-input não publica nó de movimento: ali o mapa não traz o controle.
    """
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
    """Retorna path do evdev do touchpad do DualSense; None se ausente.

    O touchpad é exposto pelo kernel `hid_playstation` como um event
    device separado do gamepad principal: mesmo vendor/product Sony
    DualSense, mas nome contendo "Touchpad" (ex: "Sony Interactive
    Entertainment DualSense Wireless Controller Touchpad").

    Com `target_uniq` (MAC normalizado) resolve o touchpad DAQUELE controle;
    sem ele, o primeiro por número de node — o comportamento histórico, que
    o caminho de cursor/teclado usa (lá só existe o primário).

    INFRA-EVDEV-TOUCHPAD-01 — validação empírica 2026-04-24.
    """
    mapa = discover_dualsense_touchpad_evdevs()
    if target_uniq is not None:
        return mapa.get(target_uniq)
    ordenados = sorted(mapa.values(), key=_event_num)
    return ordenados[0] if ordenados else None


@dataclass(frozen=True)
class PontoDeToque:
    """Um dedo apoiado no touchpad, nas unidades absolutas do kernel.

    `slot` é o índice do slot multitouch do kernel (0 ou 1 no DualSense) e
    NÃO é ordem de chegada: levantar o primeiro dedo e apoiar outro reusa o
    slot 0 com `identidade` nova. Quem desenha usa `slot` para não trocar as
    bolinhas de lugar entre um quadro e o seguinte; quem conta gesto usa
    `identidade` (o `ABS_MT_TRACKING_ID`), que é única por dedo.
    """

    slot: int = 0
    x: int = 0
    y: int = 0
    identidade: int = -1


@dataclass(frozen=True)
class TouchState:
    """Estado de toque do touchpad num instante (leitura NÃO-destrutiva).

    Coordenadas nas unidades absolutas do kernel (`largura`/`altura` viajam
    junto para quem desenha não precisar hardcodar 1920x1080). Sem dedo
    apoiado, `x`/`y` guardam a ÚLTIMA posição vista — quem renderiza só deve
    desenhar o ponto quando `touching` for True.

    **MULTITOQUE-01 (18/09/2026) — `pontos` é a verdade, `x`/`y` é o resumo.**
    O usuário perguntou por que o desenho mostra UM dedo num touchpad que faz
    rolagem de dois e pinça: a aba Controles mostrava um toque só no desenho
    do SVG, embora o touchpad seja multitoque e o kernel entregue os dois
    dedos.
    Medido no mesmo dia com os dedos do usuário no controle azul: o nó do kernel
    declara `ABS_MT_SLOT 0..1` — DOIS dedos, e o libinput emitiu 8 pinças e
    922 eventos de rolagem, todos com `2`. O terceiro dedo não existe para o
    aparelho (zero `GESTURE_SWIPE` em 45 s), e o zoom com três funciona
    porque pinça só precisa de dois.

    O que faltava era nosso: este reader lia `ABS_X`/`ABS_Y`/`BTN_TOUCH` — o
    caminho de UM dedo — e o segundo nunca saía do kernel. `x`/`y` continuam
    sendo o dedo que o kernel elege como principal (é o que move o cursor, e
    todo consumidor de antes depende dele); `pontos` traz os dois.
    """

    touching: bool = False
    x: int = 0
    y: int = 0
    largura: int = 1920
    altura: int = 1080
    pontos: tuple[PontoDeToque, ...] = ()


class TouchpadReader(_EvdevReconnectLoop):
    """Lê o touchpad do DualSense: click regionalizado + movimento do dedo.

    O touchpad emite `BTN_LEFT` (click firme mecânico, não toque leve) +
    `ABS_X` (0 a 1919) / `ABS_Y` (0 a 1079) + `BTN_TOUCH` (dedo presente) no
    device separado descoberto por `find_dualsense_touchpad_evdev`.

    Duas responsabilidades, ambas via o mesmo loop evdev:

    1. **Click regionalizado** (`regions_pressed()`): correlaciona o último
       `ABS_X` observado com o `BTN_LEFT` para discriminar três regiões —
       esquerda, meio, direita (limites 640 e 1280 sobre largura 1920). Vira
       teclas no `dispatch_keyboard`.

    2. **Movimento do cursor** (`consume_motion()`, FEAT-DSX-TOUCHPAD-CURSOR-B4):
       enquanto `BTN_TOUCH` está ativo, acumula o delta de `ABS_X`/`ABS_Y`
       entre frames. O poll loop drena esse delta a cada tick e o converte em
       REL_X/REL_Y via o mouse virtual — touchpad como fonte ÚNICA do cursor,
       sem briga = sem engasgo. `BTN_TOUCH` solto zera a posição de referência:
       levantar e reapoiar o dedo em outro ponto NÃO faz o cursor pular.

    TOUCHPAD-DO-SISTEMA-01 (2026-08-09) — QUEM É O DONO DO DEDO: as duas
    responsabilidades acima só valem quando o touchpad **não** é ponteiro do
    sistema. Desde 09/08 a `assets/76-dualsense-touchpad-libinput-ignore.rules`
    tira do libinput só o touchpad do VPAD; o FÍSICO volta a ser o touchpad do
    sistema em todos os modos, que foi o que o usuário pediu — *"a ideia do touchpad é
    ele voltar a funcionar assim, seja no modo nativo ou dualsense"*. Nesse
    estado o libinput já move o cursor e já entrega o clique, e o reader tem de
    ficar de fora: o mesmo dedo movendo o cursor por dois caminhos é o "engasgo"
    de 26/06, e o mesmo clique virando botão do mouse E `KEY_BACKSPACE` seria o
    mesmo defeito na tecla. Quem responde é `libinput_ignora_device`, lida UMA
    vez por (re)conexão no `_on_device_opened` — o estado real do nó, não um
    modo que o udev não conhece. `ponteiro_do_sistema` é observável de fora.

    O reader continua LENDO tudo em qualquer caso: o painel de Status desenha o
    dedo pelo `touch_state()`, e observar nunca duplicou nada.

    Threadsafe via RLock.
    """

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
        """Reader do touchpad de UM controle."""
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
        """True se o libinput é quem move o cursor com ESTE nó de touchpad."""
        with self._lock:
            return self._ponteiro_do_sistema

    def regions_pressed(self) -> frozenset[str]:
        with self._lock:
            return self._regions

    def touch_state(self) -> TouchState:
        """Dedo presente + última posição, SEM consumir nada (STATUS-S2)."""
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
        """Retorna e zera o delta acumulado do dedo (unidades do touchpad)."""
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
        """Decide de quem é o cursor deste nó (TOUCHPAD-DO-SISTEMA-01)."""
        caminho = getattr(dev, "path", None) or self._device_path
        do_sistema = libinput_ignora_device(caminho) is False
        with self._lock:
            mudou = do_sistema != self._ponteiro_do_sistema
            self._ponteiro_do_sistema = do_sistema
            if mudou:
                self._accum_dx = 0
                self._accum_dy = 0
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
            elif event.code == ecodes.BTN_TOUCH:
                with self._lock:
                    self._touching = event.value == 1
                    self._motion_last_x = None
                    self._motion_last_y = None

    def _ressincronizar(self, dev: Any, ecodes: Any) -> bool:
        """Dedo e clique do kernel. O delta do buraco não vira salto do cursor: a âncora renasce.

        O ``absinfo`` só conta o slot corrente: os dedos do multitoque saem do retrato, e o que
        continua apoiado segue em ``touching``, sem prender nenhum fantasma.
        """
        try:
            ativas = {int(code) for code in dev.active_keys()}
        except OSError as exc:
            logger.warning("touchpad_ressincronia_sem_teclas", err=str(exc))
            return False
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
        logger.info("touchpad_ressincronizado", path=str(self._device_path),
                    dedo=ecodes.BTN_TOUCH in ativas)
        return True

    def _handle_multitoque(self, event: Any, ecodes: Any) -> None:
        """Os slots MT do kernel — o SEGUNDO dedo (MULTITOQUE-01)."""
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
        """Os dedos apoiados, em ordem de slot. Chamado COM o lock tomado."""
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
        """Se este reader pode acumular movimento para o cursor do hefesto."""
        return self._acumular_movimento and not self._ponteiro_do_sistema

    def _accumulate_axis_x(self, value: int) -> None:
        """Acumula delta de X se há dedo e âncora; senão só seeda a âncora."""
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
    """Velocidade angular dos três eixos do giroscópio, em GRAUS POR SEGUNDO."""

    x: float = 0.0
    y: float = 0.0
    z: float = 0.0


def graus_por_segundo(valor: int, resolucao: int) -> float:
    """Converte o valor CRU de um eixo de giroscópio evdev em graus/s."""
    escala = resolucao if resolucao > 0 else DUALSENSE_GYRO_RES_PER_DEG_S
    return valor / escala


@dataclass(frozen=True)
class AccelSnapshot:
    """Aceleração própria dos três eixos do acelerômetro, em **g**.

    Gêmeo do `GyroSnapshot`, e do MESMO node: o "Motion Sensors" traz os SEIS
    eixos, `ABS_X/Y/Z` (acelerômetro) ao lado de `ABS_RX/RY/RZ` (giroscópio) —
    `hid-playstation.c:1051-1064`. Duas classes e não uma porque as UNIDADES
    são diferentes (g contra graus/s) e misturá-las num só snapshot faria a
    tela ter de adivinhar qual é qual.

    Com o controle parado numa mesa, o módulo `√(x²+y²+z²)` fica em ~1 g — é a
    gravidade, e é a régua absoluta que dispensa aparelho de referência.
    """

    x: float = 0.0
    y: float = 0.0
    z: float = 0.0


def g_por_unidade(valor: int, resolucao: int) -> float:
    """Converte o valor CRU de um eixo de acelerômetro evdev em **g**.

    Mesma disciplina de `graus_por_segundo`, e pelo mesmo motivo: a escala
    está no `absinfo.resolution` do próprio node (`DS_ACC_RES_PER_G`, 8192 no
    kernel atual) e dividir pelo que o node DECLARA é o único jeito que
    sobrevive a uma mudança de escala do kernel.

    Resolução ausente/zero/negativa cai no default do kernel em vez de
    devolver o valor cru. Isso é seguro AQUI por construção: este leitor só
    abre node achado por `discover_dualsense_motion_evdevs`, ou seja, sempre
    um DualSense. Devolver o cru faria a interface ler "8192 g" onde há 1 g.
    """
    escala = resolucao if resolucao > 0 else DUALSENSE_ACC_RES_PER_G
    return valor / escala


@dataclass(frozen=True)
class AmostraDoMovimento:
    """Giro, aceleração e carimbo do MESMO instante, sem arredondar.

    ``carimbo_us`` é o ``MSC_TIMESTAMP`` do kernel (u32 em microssegundos)
    desenrolado para u64; ``None`` até o primeiro carimbo da abertura.
    ``epoca`` sobe a cada abertura do nó: o relógio do kernel recomeça em cada
    ``hid_device``, e quem compara carimbos só pode subtrair dentro da mesma
    época.
    """

    giro: tuple[float, float, float] = (0.0, 0.0, 0.0)
    aceleracao: tuple[float, float, float] = (0.0, 0.0, 0.0)
    carimbo_us: int | None = None
    epoca: int = 0


class MotionSensorReader(_EvdevReconnectLoop):
    """Lê o giroscópio E o acelerômetro de UM DualSense pelo node "… Motion Sensors".

    Por que este caminho e não o `PhysicalReportReader` (GYRO-01): aquele
    fatia a janela de motion do report CRU e a repassa OPACA ao vpad — os
    bytes nunca viram número — e só existe enquanto há vpad ativo. Este lê o
    node que o kernel já decodifica, existe com a emulação desligada e
    entrega graus/s direto. São consumidores diferentes do mesmo sensor: um
    alimenta o jogo, o outro alimenta a interface.

    **Os dois sensores vêm do MESMO node**, separados só pelo código do eixo:
    `ABS_RX/RY/RZ` é o giroscópio (graus/s, `snapshot()`) e `ABS_X/Y/Z` é o
    acelerômetro (g, `accel_snapshot()`) — `hid-playstation.c:1051-1064`. A
    escala de cada um vem do `absinfo` lido no open (ver `_on_device_opened`),
    não de constante.

    ONDA-CONTROLES-04 (29/08/2026): o acelerômetro passou a ser LIDO. Esta
    docstring dizia que `ABS_X/Y/Z` "não entram aqui", e era descrição do que
    faltava, não do aparelho — o node já os entregava. Medido,
    dois DualSense no cabo, `EVIOCGABS` fora deste código: `res=8192` nos três
    eixos, e o módulo do vetor em repouso deu 0,996 g e 0,992 g.
    """

    _THREAD_NAME: ClassVar[str] = "hefesto-motion-sensors"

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
        """A família do nó aberto; `None` antes de abrir."""
        return self._familia

    def consume_angulo(self) -> tuple[tuple[float, float, float], float]:
        """Ângulo percorrido em cada eixo desde a última chamada e o tempo do kernel que ele cobre.

        ZERA os dois. Dividir um pelo outro é a média das amostras daquele trecho, em qualquer
        taxa do fio; tempo 0 é o trecho em que nenhuma amostra chegou.
        """
        with self._lock:
            valores = (self._angulo["x"], self._angulo["y"], self._angulo["z"])
            segundos = self._tempo_do_angulo
            self._angulo = {"x": 0.0, "y": 0.0, "z": 0.0}
            self._tempo_do_angulo = 0.0
            return valores, segundos

    def hz_do_movimento(self) -> float | None:
        """Pacotes por segundo que o nó de movimento recebe AGORA, ou ``None``.

        AR-MEDIDO-01 (23/09/2026). É a régua da memória da casa
        *o-poll-tick-nao-mede-o-radio*: para medir o fio do controle, conte o
        nó de MOVIMENTO — o DualSense publica um pacote por relatório de
        estado, parado ou não (o ``MSC_TIMESTAMP`` muda sempre, então o quadro
        nunca sai vazio). Com o ``hid-playstation`` da casa (patch 0003,
        padrão do install) o quadro de ÁUDIO do microfone não chega aqui: o
        número é movimento, não movimento mais voz.

        O relógio é o CARIMBO DO KERNEL de cada ``SYN_REPORT``, não o do
        processo: a nossa thread pode atrasar, o carimbo não. E o intervalo que
        atravessa um ``SYN_DROPPED`` não entra — pacote que o NOSSO buffer
        perdeu não é pacote que o rádio deixou de trazer. O silêncio do rádio
        entra, sim: um enlace parado derruba o número, que é o ponto.

        ``None`` = não sei: nó fechado, ou aberto há menos de uma janela.
        ``0.0`` = o nó está aberto e nada chegou numa janela inteira.
        """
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
        """Um ``SYN_REPORT`` chegou com este carimbo do kernel."""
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
        """Última velocidade angular conhecida (cópia sob lock)."""
        with self._lock:
            return GyroSnapshot(
                x=self._eixos["x"], y=self._eixos["y"], z=self._eixos["z"]
            )

    def accel_snapshot(self) -> AccelSnapshot:
        """Última aceleração conhecida, em g (cópia sob lock)."""
        with self._lock:
            return AccelSnapshot(
                x=self._accel["x"], y=self._accel["y"], z=self._accel["z"]
            )

    def amostra_do_movimento(self) -> AmostraDoMovimento:
        """Giro, aceleração, carimbo e época de um instante só (um lock)."""
        with self._lock:
            return AmostraDoMovimento(
                giro=(self._eixos["x"], self._eixos["y"], self._eixos["z"]),
                aceleracao=(self._accel["x"], self._accel["y"], self._accel["z"]),
                carimbo_us=self._carimbo_us,
                epoca=self._epoca,
            )

    def _registrar_o_carimbo(self, valor: int) -> None:
        """Desenrola o ``MSC_TIMESTAMP`` (u32, µs) para um contador u64 que só sobe."""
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
        """Lê a escala de cada eixo do `absinfo` do node recém-aberto."""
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
            (resolucoes, (("x", "ABS_RX"), ("y", "ABS_RY"), ("z", "ABS_RZ"))),
            (resolucoes_accel, (("x", "ABS_X"), ("y", "ABS_Y"), ("z", "ABS_Z"))),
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

    def _reset_on_disconnect(self) -> None:
        """Controle sumiu: zera os SEIS eixos — valor congelado mente movimento."""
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
        for eixo, nome in (("x", "ABS_RX"), ("y", "ABS_RY"), ("z", "ABS_RZ")):
            code = getattr(ecodes, nome, None)
            if code is not None and code == event.code:
                with self._lock:
                    self._eixos[eixo] = graus_por_segundo(
                        int(event.value), self._resolucoes.get(eixo, 0)
                    )
                return
        for eixo, nome in (("x", "ABS_X"), ("y", "ABS_Y"), ("z", "ABS_Z")):
            code = getattr(ecodes, nome, None)
            if code is not None and code == event.code:
                with self._lock:
                    self._accel[eixo] = g_por_unidade(
                        int(event.value), self._resolucoes_accel.get(eixo, 0)
                    )
                return

    def _integrar_o_angulo(self, agora: float) -> None:
        """Soma `velocidade x dt` ao ângulo de cada eixo. Nunca levanta."""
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


def _esperar_o_backoff(leitor: _EvdevReconnectLoop, segundos: float) -> bool:
    """Espera o backoff sem nó, acordando no wake. Devolve se é para PARAR."""
    try:
        pronto = prontos_para_ler([getattr(leitor, "_wake_r", -1)], segundos)
    except (OSError, ValueError):
        return leitor._stop_flag.wait(segundos)
    if pronto:
        leitor._drain_wake()
    return leitor._stop_flag.is_set()


def _o_no_que_voltou(leitor: _EvdevReconnectLoop, caminho: Path | None) -> Path | None:
    """O nó que o `refresh_device` achou — e o leitor em backoff acorda para abri-lo."""
    if caminho is not None:
        with contextlib.suppress(AttributeError):
            leitor._wake()
    return caminho


def _novo_aviso_de_entrada() -> InputDirWatch:
    """O aviso de que `/dev/input` mudou, um por leitor (o «mudou?» é de cada um)."""
    return InputDirWatch(DEV_INPUT_DIR)


@dataclass
class _EsperaSemNo:
    """O estado da espera de UM leitor sem nó. Nasce na primeira procura."""

    aviso: Any
    acomodacao: int = 0
    backoff: float = 0.5


def _a_espera_de(leitor: _EvdevReconnectLoop) -> _EsperaSemNo:
    espera = getattr(leitor, "_espera_sem_no", None)
    if espera is None:
        espera = _EsperaSemNo(aviso=_novo_aviso_de_entrada())
        leitor._espera_sem_no = espera
    return espera


def _procurar_o_no(leitor: _EvdevReconnectLoop) -> Path | None:
    """Procura o nó do leitor, com a linha de base do aviso tirada ANTES."""
    espera = _a_espera_de(leitor)
    espera.aviso.poll()
    caminho = leitor._find_device()
    if caminho is not None:
        espera.acomodacao = 0
        espera.backoff = 0.5
    return caminho


def _esperar_o_no(leitor: _EvdevReconnectLoop) -> bool:
    """Espera o nó voltar depois de uma procura vazia. Devolve se é para PARAR."""
    espera = _a_espera_de(leitor)
    if espera.acomodacao > 0:
        espera.acomodacao -= 1
        segundos = espera.backoff
        espera.backoff = min(espera.backoff * 2, 5.0)
        return _esperar_o_backoff(leitor, segundos)
    parar = _esperar_o_aviso(leitor, espera.aviso)
    espera.acomodacao = leitor._BUSCAS_DEPOIS_DO_AVISO
    espera.backoff = 0.5
    return parar


def _esperar_o_aviso(leitor: _EvdevReconnectLoop, aviso: Any) -> bool:
    """Dorme até nascer um nó em `/dev/input`, até o `_wake`, ou até o teto."""
    passo = leitor._SELECT_TIMEOUT_S
    esperado = 0.0
    while esperado < leitor._TETO_SEM_AVISO_S:
        try:
            pronto = prontos_para_ler([getattr(leitor, "_wake_r", -1)], passo)
        except (OSError, ValueError):
            if leitor._stop_flag.wait(passo):
                return True
            pronto = []
        if pronto:
            leitor._drain_wake()
            return leitor._stop_flag.is_set()
        if leitor._stop_flag.is_set():
            return True
        if aviso.poll() and getattr(aviso, "nasceu", True):
            return False
        esperado += passo
    return leitor._stop_flag.is_set()


from collections.abc import Callable  # noqa: E402

_despertador: Callable[[], None] | None = None
_pergunta_do_movimento: Callable[[str | None], bool] | None = None


def definir_o_despertador(
    acordar: Callable[[], None] | None,
    pergunta_do_movimento: Callable[[str | None], bool] | None = None,
) -> None:
    """Liga (ou desliga, com ``None``) quem o leitor acorda num aperto ou num eixo que andou.

    ``pergunta_do_movimento(uniq)`` diz se o quadro de movimento da peça ``uniq`` entra no
    analógico do jogo (o giro misturado no stick): só então o quadro acorda.
    """
    global _despertador, _pergunta_do_movimento
    _despertador = acordar
    _pergunta_do_movimento = pergunta_do_movimento


def _acordar_quem_entrega_ao_jogo() -> None:
    """O conjunto de botões mudou: acorda o laço. Nunca levanta."""
    acordar = _despertador
    if acordar is None:
        return
    try:
        acordar()
    except Exception as exc:
        logger.debug("despertador_falhou", err=str(exc))


def _acordar_pelo_movimento(uniq: str | None) -> None:
    """Fechou um quadro de movimento: acorda a entrega se ele chega ao stick. Nunca levanta."""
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
    "localizar_node_por_identidade",
    "normalizar_eixo",
]
