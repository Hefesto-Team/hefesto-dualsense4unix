"""pad_usb.py — o dono único de «é pad nosso», e o registro do pad em USB.

POR QUE ESTE MÓDULO EXISTE (O-PAD-VIRTUAL-E-O-SOM-DELE-NASCEM-NO-MESMO-USB-01)
-------------------------------------------------------------------------------

O pad virtual nascia só por ``/dev/uhid``: um HID sem ``usb_device`` pai. Os dois
lados do Wine (o ``winebus`` e o ``winepulse``) calculam o contêiner do aparelho
pela mesma fórmula, a partir do ``usb_device`` pai; sem esse pai comum, o jogo
com a biblioteca da Sony não acha o som do pad e não desiste de procurar (o
engasgo do Ficticio07, causa provada em 07/10/2026). A cura dá ao pad um pai USB de
verdade: um gadget ``libcomposite`` só HID na roupa do pad, preso ao
``usbip-vudc`` e ligado pelo ``vhci_hcd``; quem o separa do físico é a posse.

Com isso o pad passa a existir em DOIS lugares do sysfs:

- o uhid de hoje, em ``/sys/devices/virtual/misc/uhid/``, onde também mora o
  DualSense FÍSICO pelo rádio (o BlueZ cria o HID dele por uhid); e
- o gadget, em ``/sys/devices/platform/vhci_hcd.N/usbX/X-P/``, que tem
  ``usb_device`` pai como um controle no cabo.

Seis lugares perguntavam «é o nosso vpad?» olhando só o ``misc/uhid``, e o
gadget passaria por FÍSICO em todos: o daemon o adotaria como um quinto
controle (medido na rodada 20: o co-op criou o P5) e o broker o esconderia do
jogo. Este módulo é a resposta única; quem pergunta é o ``evdev_reader``, o
``backend_pydualsense``, o ``usb_pai``, a ``sinal_da_barra``, o
``quem_o_jogo_le`` e o ``alto_falante`` (a lista de aparelhos que ganham som).
O broker é autocontido (roda no ``python3`` do sistema, sem
o pacote) e traz um ESPELHO desta função; a régua
``tests/unit/test_o_pad_nasce_no_mesmo_usb_do_som.py`` passa a mesma tabela de
casos pelos dois e reprova a primeira divergência.

AS MARCAS QUE SÓ O PRODUTO ESCREVE
----------------------------------

- ``HID_PHYS`` começando por ``hefesto-vpad`` (o uhid; o gadget herda o ``phys``
  do USB e não a traz);
- ``HID_UNIQ`` com o prefixo ``02:fe`` (o MAC forjado da feature 0x09: o
  ``hid_playstation`` sobrescreve o ``uniq`` com ele depois do probe, nos dois);
- o serial USB começando por ``hefesto-pad-`` (o gadget; antes do probe ele é
  também o ``HID_UNIQ``);
- e um barramento que não é o do rádio (``0005``) sob ``misc/uhid``: USB de
  verdade nunca nasce por uhid.

O Edge FÍSICO (``054c:0df2`` pelo cabo, ou por um ``usbip`` de verdade) não traz
nenhuma das quatro, e continua físico.

100% stdlib de propósito, como o broker e a ``sinal_da_barra``.
"""

from __future__ import annotations

import fcntl
import os
import re
import string
import struct
import threading
import time
from collections.abc import Callable, Iterable

from hefesto_dualsense4unix.integrations.usb_pai import RAIZ_HIDRAW
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)
VENDOR_SONY = 0x054C

VPAD_HID_PHYS = "hefesto-vpad"

VPAD_UNIQ_PREFIXO = "02fe"

SERIAL_PREFIXO = "hefesto-pad-"

MAX_PADS_USB = 8

_VAGAS_DO_VUDC = "/sys/module/usbip_vudc/parameters/num"

MODULOS_DO_GADGET = ("libcomposite", "usb_f_hid", "usbip_vudc", "vhci_hcd")

CONTRATO_DO_IOCTL = "GADGET_HID_WRITE_GET_REPORT"

PARAMETROS_DO_F_HID = "/sys/module/usb_f_hid/parameters"

MARCAS_DO_F_HID = ("get_report_sized", "get_report_refuses")

BUS_USB = 0x0003
BUS_BT = 0x0005

_SOB_O_UHID = "/misc/uhid/"
_SOB_O_VHCI = "/vhci_hcd."
_RE_USB_DEVICE = re.compile(r"^\d+-[\d.]+$")


def _ler_atributo(caminho: str) -> str:
    """Um atributo do sysfs, "" em qualquer erro (o sysfs some sob a mão)."""
    try:
        with open(caminho, encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def _so_hex(valor: str) -> str:
    return "".join(ch for ch in valor.lower() if ch in "0123456789abcdef")


def sob_o_vhci(caminho: str) -> bool:
    """O nó mora sob um ``vhci_hcd`` (o lugar do gadget ligado)."""
    return _SOB_O_VHCI in caminho


def usb_device_do_caminho(caminho: str) -> str:
    """O ``usb_device`` (``X-P``) mais fundo do caminho, ou "" — só texto.

    ``/sys/devices/platform/vhci_hcd.0/usb3/3-1/3-1:1.0/0003:054C:0DF2.0010``
    dá ``/sys/devices/platform/vhci_hcd.0/usb3/3-1``. A interface (``3-1:1.0``)
    e o barramento (``usb3``) não casam o padrão: parar neles casaria o HID só
    consigo mesmo, ou todos os aparelhos da controladora entre si.
    """
    partes = caminho.rstrip("/").split("/")
    for fim in range(len(partes), 0, -1):
        if _RE_USB_DEVICE.match(partes[fim - 1]):
            return "/".join(partes[:fim])
    return ""


def interface_do_gadget(usb_device: str) -> str:
    """A interface ``<bus>-<porta>:1.0`` do gadget — onde o som dele se ancora."""
    usb_device = usb_device.rstrip("/")
    return f"{usb_device}/{os.path.basename(usb_device)}:1.0"


def serial_do_pad(mac: str, numero: int | None = None) -> str:
    """O serial USB do gadget: ``hefesto-pad-``, o número do jogador e os 12 hex do MAC.

    O jogo da Sony numera os pads na ordem do serial: o Wine guarda cada um como
    ``256&HEFESTO-PAD-<serial>&0&<n>&0`` sob o ``Enum\\HID`` do ``system.reg``,
    e nas três rodadas de 12/10/2026 o número do jogo seguiu a ordem alfabética
    deles, 4 de 4 em cada (a causa é suposta, não lida: o registro do Wine
    ordena as subchaves e o SetupDi as entrega nessa ordem).
    Com o número em dois dígitos à frente do MAC (``hefesto-pad-01-…``), o P1
    do Hefesto é o primeiro que o jogo vê. O MAC fica inteiro e segue o
    controle, não o número. Sem número, a forma antiga (``hefesto-pad-<12 hex>``).
    """
    digitos = _so_hex(mac)
    if len(digitos) != 12:
        raise ValueError(f"MAC do pad sem 12 dígitos: {mac!r}")
    if numero is None or not 1 <= numero <= 99:
        return SERIAL_PREFIXO + digitos
    return f"{SERIAL_PREFIXO}{numero:02d}-{digitos}"


def e_pad_nosso(
    caminho: str,
    *,
    phys: str = "",
    uniq: str = "",
    bus: int | None = None,
    ler: Callable[[str], str] = _ler_atributo,
) -> bool:
    """True quando o nó é um pad do Hefesto — o uhid OU o gadget.

    ``caminho`` é o caminho REAL do HID pai ou de um filho dele (o ``inputN``
    do evdev serve). ``phys``/``uniq``/``bus`` são os do uevent do HID pai
    quando quem chama já os leu; o gadget, se as marcas não bastam, é
    reconhecido pelo serial do ``usb_device`` dele (lido por ``ler``, injetável
    para a régua montar um sysfs de mentira).

    Nunca levanta. O que não se deixa ler não é pad nosso AQUI; a dúvida de
    quem chama (o daemon trata o uhid ilegível como virtual, para não se
    auto-adotar) fica com quem chama, que é quem sabe qual lado é o seguro.
    """
    p = (phys or "").strip().lower()
    u = (uniq or "").strip().lower()
    if p.startswith(VPAD_HID_PHYS):
        return True
    if u.replace(":", "").startswith(VPAD_UNIQ_PREFIXO) or u.startswith(SERIAL_PREFIXO):
        return True
    if _SOB_O_UHID in caminho and bus is not None and bus != BUS_BT:
        return True
    if sob_o_vhci(caminho):
        usb_device = usb_device_do_caminho(caminho)
        if usb_device:
            serial = ler(os.path.join(usb_device, "serial")).lower()
            return serial.startswith(SERIAL_PREFIXO)
    return False


def e_hidraw_de_pad_nosso(
    no: str,
    *,
    raiz_class_hidraw: str = RAIZ_HIDRAW,
    ler: Callable[[str], str] = _ler_atributo,
    real: Callable[[str], str] = os.path.realpath,
) -> bool:
    """A mesma pergunta para um ``hidrawN`` — pelo uevent do pai HID dele."""
    base = os.path.basename(no)
    if not base.startswith("hidraw"):
        return False
    dispositivo = os.path.join(raiz_class_hidraw, base, "device")
    try:
        caminho = real(dispositivo)
    except OSError:
        return False
    campos = campos_do_uevent(ler(os.path.join(dispositivo, "uevent")))
    return e_pad_nosso(
        caminho,
        phys=campos.get("HID_PHYS", ""),
        uniq=campos.get("HID_UNIQ", ""),
        bus=bus_do_hid_id(campos.get("HID_ID", "")),
        ler=ler,
    )


def hidraw_do_gadget(
    serial: str,
    *,
    raiz_class_hidraw: str = RAIZ_HIDRAW,
    ler: Callable[[str], str] = _ler_atributo,
    real: Callable[[str], str] = os.path.realpath,
) -> tuple[str, str] | None:
    """``(hidrawN, interface)`` do lado do jogo para o gadget de ``serial``.

    É a prova de que o ``hid_playstation`` registrou o pad pelo ``vhci``: o
    ``hidraw`` nasce sob o ``usb_device`` cujo serial é o do gadget. A
    interface volta RELATIVA a ``/sys`` (``/devices/...``), o formato do
    ``sysfs.path`` do PipeWire. None = ainda não enumerou.
    """
    alvo = (serial or "").strip().lower()
    if not alvo.startswith(SERIAL_PREFIXO):
        return None
    try:
        nomes = sorted(os.listdir(raiz_class_hidraw))
    except OSError as exc:
        logger.debug("pad_usb_classe_hidraw_ilegivel", raiz=raiz_class_hidraw, errno=exc.errno)
        return None
    for nome in nomes:
        if not nome.startswith("hidraw"):
            continue
        caminho = real(os.path.join(raiz_class_hidraw, nome, "device"))
        if not sob_o_vhci(caminho):
            continue
        usb_device = usb_device_do_caminho(caminho)
        if not usb_device:
            continue
        if ler(os.path.join(usb_device, "serial")).strip().lower() != alvo:
            continue
        interface = interface_do_gadget(usb_device)
        indice = interface.find("/devices/")
        return nome, interface[indice:] if indice >= 0 else interface
    return None


def aparelho_presente(
    identidade: str,
    *,
    raiz_class_hidraw: str = RAIZ_HIDRAW,
    raiz_class_input: str = "/sys/class/input",
    ler: Callable[[str], str] = _ler_atributo,
    real: Callable[[str], str] = os.path.realpath,
) -> bool:
    """O aparelho de ``identidade`` (o MAC) ainda está na máquina?

    É a pergunta que separa «o aparelho caiu» (o gadget espera o jogo fechar)
    de «o pad trocou de máscara ou a emulação desligou com o aparelho aqui»
    (o gadget desce, senão o jogo vê um DualSense fantasma ao lado do pad
    novo). Procura o MAC no ``HID_UNIQ`` dos ``hidraw`` que não são pad nosso e
    no ``uniq`` dos ``inputN``. Na dúvida (identidade sem os 12 hex, classe
    ilegível) responde True: o lado seguro é não deixar fantasma.
    """
    alvo = _so_hex(identidade or "")
    if len(alvo) != 12:
        return True
    try:
        hidraws = sorted(os.listdir(raiz_class_hidraw))
        inputs = sorted(os.listdir(raiz_class_input))
    except OSError:
        return True
    for nome in hidraws:
        if not nome.startswith("hidraw"):
            continue
        dispositivo = os.path.join(raiz_class_hidraw, nome, "device")
        campos = campos_do_uevent(ler(os.path.join(dispositivo, "uevent")))
        if _so_hex(campos.get("HID_UNIQ", "")) != alvo:
            continue
        if not e_hidraw_de_pad_nosso(nome, raiz_class_hidraw=raiz_class_hidraw, ler=ler,
                                     real=real):
            return True
    for nome in inputs:
        if not nome.startswith("input"):
            continue
        if _so_hex(ler(os.path.join(raiz_class_input, nome, "uniq"))) == alvo:
            return True
    return False


GADGET_HID_READ_GET_REPORT_ID = 0x80016741
GADGET_HID_WRITE_GET_REPORT = 0x40486742
_USB_HIDG_REPORT = struct.Struct("<BBH64s4x")
_MAX_REPORT_LENGTH = 64


def pacote_do_get_report(report_id: int, dados: bytes) -> bytes:
    """A ``struct usb_hidg_report`` que guarda ``dados`` para todo GET_REPORT futuro."""
    if len(dados) > _MAX_REPORT_LENGTH:
        raise ValueError(f"feature 0x{report_id:02x} com {len(dados)} bytes (> 64)")
    return _USB_HIDG_REPORT.pack(report_id & 0xFF, 0, len(dados), bytes(dados))


def escrever_get_report(
    fd: int,
    report_id: int,
    dados: bytes,
    *,
    ioctl: Callable[[int, int, bytes], object] = fcntl.ioctl,
) -> None:
    """Guarda no ``f_hid`` a resposta do GET_REPORT de ``report_id``.

    Um ``ENOTTY`` aqui é o kernel sem o ``GADGET_HID_WRITE_GET_REPORT``
    (:data:`CONTRATO_DO_IOCTL`): quem chama anota e devolve o pad ao uhid.
    """
    ioctl(fd, GADGET_HID_WRITE_GET_REPORT, pacote_do_get_report(report_id, dados))


def recusar_get_report(
    fd: int,
    report_id: int,
    *,
    ioctl: Callable[[int, int, bytes], object] = fcntl.ioctl,
) -> None:
    """Guarda no ``f_hid`` a recusa de ``report_id``: o relatório de tamanho zero.

    O ``f_hid`` da casa responde stall a todo GET_REPORT deste id, que é o ``EPIPE`` do
    aparelho ao id que ele não serve. O de fábrica responde o buffer zerado.
    """
    ioctl(fd, GADGET_HID_WRITE_GET_REPORT, pacote_do_get_report(report_id, b""))


def ler_o_id_do_get_report(
    fd: int, *, ioctl: Callable[[int, int, bytes], object] = fcntl.ioctl
) -> int:
    """O id do GET_REPORT pendente (o ``POLLPRI`` do ``/dev/hidgN``)."""
    resposta = ioctl(fd, GADGET_HID_READ_GET_REPORT_ID, b"\0")
    return bytes(resposta)[0] if isinstance(resposta, (bytes, bytearray)) else 0


def campos_do_uevent(texto: str) -> dict[str, str]:
    """Pares chave=valor de um uevent do sysfs."""
    campos: dict[str, str] = {}
    for linha in texto.splitlines():
        chave, sep, valor = linha.partition("=")
        if sep:
            campos[chave.strip()] = valor.strip()
    return campos


def bus_do_hid_id(hid_id: str) -> int | None:
    """O barramento do ``HID_ID`` (``0003:0000054C:00000DF2`` dá 3), ou None."""
    cabeca = hid_id.split(":", 1)[0]
    if not cabeca or cabeca.strip(string.hexdigits):
        return None
    return int(cabeca, 16)


_TRAVA = threading.Lock()
_INTERFACE_DO_APARELHO: dict[str, str] = {}
_SEM_PORTA: dict[str, str] = {}
SEM_GADGET = "sem_gadget"
_CONTRATO_QUE_FALTOU: list[str] = []
_MARCAS_QUE_FALTAM: list[tuple[str, ...] | None] = [None]
_A_CAMINHO: dict[str, tuple[str, float]] = {}
_CHAVE_DO_APARELHO = "aparelho:"
_A_MESA_VIU: tuple[frozenset[str], float] | None = None
_PRIMEIRA_PERGUNTA: dict[str, float] = {}
_POR_DECIDIR_S = 5.0


def registrar_gadget(identidade: str, interface: str) -> None:
    """O gadget do aparelho ``identidade`` (12 hex do controle) está de pé.

    ``interface`` é o caminho do sysfs RELATIVO a ``/sys`` (``/devices/...``),
    o mesmo formato do ``sysfs.path`` que o PipeWire publica.
    """
    chave = _so_hex(identidade)
    if not chave or not interface:
        return
    with _TRAVA:
        _INTERFACE_DO_APARELHO[chave] = interface
        _SEM_PORTA.pop(chave, None)


def esquecer_gadget(identidade: str, interface: str | None = None) -> None:
    """O gadget do aparelho desceu: o som dele fica sem endpoint até a porta voltar.

    Com ``interface``, só esquece se o registro ainda for o DESTE gadget: o
    aparelho que trocou de pad (o P1 que passou a outro controle, o cedido ao
    primário) já pode estar registrado no gadget novo, e o velho que desce não
    o apaga.
    """
    chave = _so_hex(identidade)
    with _TRAVA:
        if interface is None or _INTERFACE_DO_APARELHO.get(chave) == interface:
            _INTERFACE_DO_APARELHO.pop(chave, None)


def anotar_gadget_a_caminho(serial: str, identidade: str, prazo_s: float) -> None:
    """O gadget de ``serial`` montou e a âncora dele chega em até ``prazo_s``.

    É a ordem que faz o endpoint de háptica NASCER casado: enquanto o gadget do
    aparelho está a caminho, o som espera por ele (:func:`a_ancora_ou_a_espera`)
    e o endpoint nasce na porta própria. ``identidade`` vazia = o pad ainda
    não sabe de quem é, e espera por todos até saber ou vencer o prazo. A
    identidade que chega depois troca o dono e mantém o prazo da montagem.
    """
    if not serial:
        return
    with _TRAVA:
        ja = _A_CAMINHO.get(serial)
        prazo = ja[1] if ja is not None else time.monotonic() + max(0.0, prazo_s)
        _A_CAMINHO[serial] = (_so_hex(identidade), prazo)


def gadget_chegou(serial: str) -> None:
    """O gadget de ``serial`` deu a âncora, ou desceu: não está mais a caminho."""
    with _TRAVA:
        _A_CAMINHO.pop(serial, None)


def encurtar_a_caminho(serial: str, prazo_s: float) -> None:
    """O gadget de ``serial`` enumerou sem dono: a espera por ele cai para ``prazo_s``.

    O P1 que monta antes de saber de quem é segura o endpoint de TODO aparelho
    até a âncora dele chegar. Enumerado, ele só espera o relógio da identidade
    (uma volta, ~2 s); o que nunca ganha dono não segura o som pela montagem
    inteira.
    """
    with _TRAVA:
        ja = _A_CAMINHO.get(serial)
        if ja is not None:
            _A_CAMINHO[serial] = (ja[0], min(ja[1], time.monotonic() + max(0.0, prazo_s)))


def anotar_pad_a_caminho(identidade: str, prazo_s: float) -> None:
    """O co-op pôs o aparelho ``identidade`` na mesa, e o pad dele vai nascer.

    É o dono único de «este aparelho vai ganhar pad»: o co-op anota ao assentar
    o jogador e :func:`pad_decidido` limpa quando o pad nasce (o gadget, se
    montou, já está anotado pelo serial) ou o jogador sai. Até lá o som espera,
    como espera o gadget a caminho.
    """
    chave = _so_hex(identidade)
    if not chave:
        return
    with _TRAVA:
        _A_CAMINHO[_CHAVE_DO_APARELHO + chave] = (chave, time.monotonic() + max(0.0, prazo_s))


def pad_decidido(identidade: str) -> None:
    """O pad do aparelho nasceu (em USB ou não), ou o jogador saiu da mesa."""
    with _TRAVA:
        _A_CAMINHO.pop(_CHAVE_DO_APARELHO + _so_hex(identidade), None)


def a_mesa_viu(identidades: Iterable[str] | None, validade_s: float) -> None:
    """O co-op leu a mesa: estes aparelhos ele já viu. ``None`` só renova o prazo."""
    global _A_MESA_VIU
    prazo = time.monotonic() + max(0.0, validade_s)
    with _TRAVA:
        if identidades is None:
            if _A_MESA_VIU is None:
                return
            vistos = _A_MESA_VIU[0]
        else:
            vistos = frozenset(h for h in (_so_hex(i) for i in identidades) if h)
            for chave in vistos:
                _PRIMEIRA_PERGUNTA.pop(chave, None)
        _A_MESA_VIU = (vistos, prazo)


def a_mesa_saiu() -> None:
    """O co-op saiu do ar: nenhum aparelho espera por ele."""
    global _A_MESA_VIU
    with _TRAVA:
        _A_MESA_VIU = None
        _PRIMEIRA_PERGUNTA.clear()


def _por_decidir_locked(chave: str, momento: float) -> bool:
    """O co-op está no ar e ainda não viu este aparelho (por no máximo ``_POR_DECIDIR_S``)."""
    if not chave or _A_MESA_VIU is None:
        return False
    vistos, prazo = _A_MESA_VIU
    if momento >= prazo or chave in vistos:
        return False
    primeira = _PRIMEIRA_PERGUNTA.setdefault(chave, momento)
    return momento - primeira < _POR_DECIDIR_S


def _a_caminho_locked(chave: str, momento: float) -> bool:
    """Há gadget montado, ainda sem âncora, que pode ser o do aparelho ``chave``? Com a trava.

    True para o gadget do próprio aparelho e para o que ainda não sabe de quem
    é; o que venceu o prazo não conta (o pad que não enumera volta ao uhid, e o
    aparelho fica sem endpoint). True também enquanto o
    co-op não decidiu o pad deste aparelho: ele o pôs na mesa e o pad não
    nasceu (:func:`anotar_pad_a_caminho`), ou está no ar e ainda não o viu (o
    controle que entra com o jogo aberto, entre o sysfs e o ``sync``). Quem
    pergunta é :func:`a_ancora_ou_a_espera`.
    """
    for vencido in [s for s, (_i, prazo) in _A_CAMINHO.items() if momento >= prazo]:
        del _A_CAMINHO[vencido]
    if any(dono in ("", chave) for dono, _prazo in _A_CAMINHO.values()):
        return True
    return _por_decidir_locked(chave, momento)


def a_ancora_ou_a_espera(identidade: str, *, agora: float | None = None) -> tuple[str | None, bool]:
    """A interface do gadget do aparelho, ou se ele está a caminho, numa pergunta só.

    OS-QUATRO-EM-HARMONIA-01, item 2 (14/10/2026): duas perguntas em momentos
    diferentes da volta deixavam o gadget que enumerava no meio sem âncora e sem
    espera, e o endpoint nascia na emprestada. Sob a mesma trava não há meio
    termo: ``(interface, False)``; ``(None, True)`` = espere; ``(None, False)`` =
    o aparelho não tem gadget, e o motivo é :func:`porque_sem_porta`.
    """
    chave = _so_hex(identidade or "")
    momento = time.monotonic() if agora is None else agora
    with _TRAVA:
        interface = _INTERFACE_DO_APARELHO.get(chave) if chave else None
        if interface:
            return interface, False
        return None, _a_caminho_locked(chave, momento)


def anotar_sem_porta(identidade: str, motivo: str) -> None:
    """O pad do aparelho ficou sem a porta USB própria, por ``motivo``.

    TODO-PAD-TEM-PORTA-PROPRIA-01 (14/10/2026): o aparelho sem porta fica sem
    endpoint com o nome da Sony, e o log diz por quê. Quem sabe o porquê é o
    pad; quem diz é o som, uma vez, quando o aparelho fica sem endpoint.
    """
    chave = _so_hex(identidade or "")
    if chave and motivo:
        with _TRAVA:
            _SEM_PORTA[chave] = str(motivo)


def porque_sem_porta(identidade: str) -> str:
    """O motivo anotado pelo pad, ou :data:`SEM_GADGET` quando ele não disse nada."""
    with _TRAVA:
        return _SEM_PORTA.get(_so_hex(identidade or ""), SEM_GADGET)


def interface_do_aparelho(identidade: str) -> str | None:
    """A interface do gadget do aparelho, ou None quando ele não tem gadget."""
    with _TRAVA:
        return _INTERFACE_DO_APARELHO.get(_so_hex(identidade))


def anotar_contrato_que_faltou(contrato: str) -> None:
    """O daemon mediu, ao montar, um contrato que o kernel não cumpre."""
    with _TRAVA:
        if contrato and contrato not in _CONTRATO_QUE_FALTOU:
            _CONTRATO_QUE_FALTOU.append(contrato)


def contrato_que_faltou_ao_montar() -> list[str]:
    with _TRAVA:
        return list(_CONTRATO_QUE_FALTOU)


FALHAS_ATE_A_PORTA_SAIR = 2
_FALHAS_DA_PORTA: dict[int, int] = {}


def anotar_falha_da_porta(porta: int) -> int:
    """O gadget da ``porta`` não enumerou; devolve as falhas seguidas da porta."""
    with _TRAVA:
        _FALHAS_DA_PORTA[porta] = _FALHAS_DA_PORTA.get(porta, 0) + 1
        return _FALHAS_DA_PORTA[porta]


def porta_enumerou(porta: int) -> None:
    """O gadget da ``porta`` enumerou: as falhas da porta deixam de ser seguidas."""
    with _TRAVA:
        _FALHAS_DA_PORTA.pop(porta, None)


def porta_fora(porta: int) -> bool:
    """A ``porta`` saiu do rodízio (falhou :data:`FALHAS_ATE_A_PORTA_SAIR` seguidas)."""
    with _TRAVA:
        return _FALHAS_DA_PORTA.get(porta, 0) >= FALHAS_ATE_A_PORTA_SAIR


_POR_QUE_NO_UHID = {
    "pad_usb_nao_enumerou_fica_o_uhid": "nao_enumerou",
    "pad_usb_caiu_fica_o_uhid": "caiu",
    "pad_usb_porta_fora": "porta_fora",
    "pad_usb_features_recusadas_fica_o_uhid": "features_recusadas",
    "pad_usb_fica_o_uhid": "quirk_do_par",
}
_LINHA_DO_DAEMON = re.compile(
    r"\[\s*(?:debug|info|warning|error|critical)\s*\]\s+(\w+)(.*)$"
)
_JOGADOR = re.compile(r"\bplayer=(\d+)\b")


def quem_ficou_no_uhid(linhas: Iterable[str]) -> dict[int, str] | None:
    """``{jogador: motivo}`` dos pads no uhid desde o último ``daemon_starting``.

    O diário do daemon é a única testemunha da enumeração (a enumeração só se mede
    montando). None = o diário não tem a subida do daemon, e isso é «não sei»,
    nunca «todos em USB». Duas linhas não dizem o jogador: o
    ``pad_usb_sem_contrato_fica_o_uhid`` sai uma vez e vale para todo
    ``uhid_device_created`` sem outro motivo depois dele; o
    ``pad_usb_indisponivel_fica_o_uhid`` (o broker recusou) vale para o
    seguinte. O ``pad_usb_enumerou`` e o ``vpad_parou`` tiram o jogador da conta.
    """
    eventos: list[tuple[str, int | None]] = []
    for linha in linhas:
        achado = _LINHA_DO_DAEMON.search(linha)
        if achado is None:
            continue
        campo = _JOGADOR.search(achado.group(2))
        eventos.append((achado.group(1), int(campo.group(1)) if campo else None))
    partidas = [i for i, (evento, _j) in enumerate(eventos) if evento == "daemon_starting"]
    if not partidas:
        return None
    no_uhid: dict[int, str] = {}
    sem_contrato = False
    indisponivel = False
    for evento, jogador in eventos[partidas[-1] + 1 :]:
        if evento == "pad_usb_sem_contrato_fica_o_uhid":
            sem_contrato = True
        elif evento == "pad_usb_indisponivel_fica_o_uhid":
            indisponivel = True
        elif jogador is None:
            continue
        elif evento in ("pad_usb_enumerou", "vpad_parou"):
            no_uhid.pop(jogador, None)
        elif evento in _POR_QUE_NO_UHID:
            no_uhid[jogador] = _POR_QUE_NO_UHID[evento]
        elif evento == "uhid_device_created" and (indisponivel or sem_contrato):
            no_uhid.setdefault(jogador, "indisponivel" if indisponivel else "sem_contrato")
            indisponivel = False
    return no_uhid


def marcas_do_f_hid_que_faltam(
    parametros: str = PARAMETROS_DO_F_HID,
    *,
    ler: Callable[[str], str] = _ler_atributo,
    existe: Callable[[str], bool] = os.path.exists,
) -> tuple[str, ...] | None:
    """As marcas de `MARCAS_DO_F_HID` que o ``usb_f_hid`` carregado não tem; None = fora do ar."""
    if not existe(os.path.dirname(parametros)):
        return None
    return tuple(
        marca
        for marca in MARCAS_DO_F_HID
        if ler(os.path.join(parametros, marca)).upper() not in ("Y", "1")
    )


def f_hid_fecha_a_resposta(
    parametros: str = PARAMETROS_DO_F_HID,
    *,
    ler: Callable[[str], str] = _ler_atributo,
    existe: Callable[[str], bool] = os.path.exists,
) -> bool | None:
    """O ``usb_f_hid`` carregado é o curado, com todas as marcas? None = fora do ar."""
    faltam = marcas_do_f_hid_que_faltam(parametros, ler=ler, existe=existe)
    return None if faltam is None else not faltam


def medir_a_marca_do_f_hid(parametros: str = PARAMETROS_DO_F_HID) -> bool | None:
    """Lê as marcas e anota as que faltam, para o estado do daemon (só da memória)."""
    faltam = marcas_do_f_hid_que_faltam(parametros)
    with _TRAVA:
        _MARCAS_QUE_FALTAM[0] = faltam
    return None if faltam is None else not faltam


def marca_do_f_hid_medida() -> bool | None:
    with _TRAVA:
        faltam = _MARCAS_QUE_FALTAM[0]
    return None if faltam is None else not faltam


def marcas_do_f_hid_que_faltaram() -> tuple[str, ...] | None:
    """As marcas que faltaram na última medida; None = nenhum pad USB mediu."""
    with _TRAVA:
        return _MARCAS_QUE_FALTAM[0]


QUIRKS_DO_USBCORE = "/sys/module/usbcore/parameters/quirks"

_QUIRK_QUE_ATRASA = "n"
_ENTRADA_DA_QUIRK = re.compile(r"([0-9a-f]{1,4}):([0-9a-f]{1,4}):([a-z]*)")


def o_par_tem_a_quirk_que_atrasa(
    par: tuple[int, int],
    caminho: str = QUIRKS_DO_USBCORE,
    *,
    ler: Callable[[str], str] = _ler_atributo,
) -> bool:
    """O ``usbcore`` vivo atrasa os pedidos de controle de ``par`` (a quirk ``n``)?

    O gadget herda toda quirk do par que veste: um pad que divide o par com um
    físico que tem a ``n`` paga os 200 ms por pedido dele. Sem o arquivo (o
    ``usbcore`` não é módulo, ou o sysfs não responde), não há quirk a pagar.
    """
    alvo = (par[0] & 0xFFFF, par[1] & 0xFFFF)
    for entrada in ler(caminho).split(","):
        casou = _ENTRADA_DA_QUIRK.fullmatch(entrada.strip().lower())
        if casou is None:
            continue
        achado = (int(casou.group(1), 16), int(casou.group(2), 16))
        if achado == alvo and _QUIRK_QUE_ATRASA in casou.group(3):
            return True
    return False


def _modulo_disponivel(
    nome: str,
    *,
    raiz_modulos: str,
    lib_modules: str,
    ler: Callable[[str], str],
    existe: Callable[[str], bool],
) -> bool:
    """O módulo está carregado, embutido no kernel ou instalado para ele."""
    if existe(os.path.join(raiz_modulos, nome)):
        return True
    alvos = {nome, nome.replace("_", "-")}
    for indice in ("modules.builtin", "modules.dep"):
        texto = ler(os.path.join(lib_modules, indice))
        for linha in texto.splitlines():
            caminho = linha.split(":", 1)[0].strip()
            base = os.path.basename(caminho)
            for sufixo in (".ko.zst", ".ko.xz", ".ko.gz", ".ko"):
                if base.endswith(sufixo):
                    base = base[: -len(sufixo)]
                    break
            if base in alvos:
                return True
    return False


def vagas_do_vudc(caminho: str = _VAGAS_DO_VUDC) -> int | None:
    """As vagas do ``usbip_vudc`` carregado; None = o módulo não está no ar."""
    texto = _ler_atributo(caminho)
    return int(texto) if texto.isdigit() else None


def contrato_que_falta(
    *,
    raiz_modulos: str = "/sys/module",
    lib_modules: str | None = None,
    ler: Callable[[str], str] = _ler_atributo,
    existe: Callable[[str], bool] = os.path.exists,
    medidos: Iterable[str] | None = None,
) -> list[str]:
    """Os contratos do kernel que faltam para o pad nascer em USB; [] = todos.

    Os módulos se conferem pelo ``/sys/module`` e pelos índices do
    ``/lib/modules/<release>``. O ``GADGET_HID_WRITE_GET_REPORT`` não se confere
    sem montar um gadget: ele entra aqui quando o daemon o mediu ao montar
    (``ENOTTY`` no ioctl, :func:`anotar_contrato_que_faltou`).
    """
    if lib_modules is None:
        lib_modules = f"/lib/modules/{os.uname().release}"
    faltam = [
        nome
        for nome in MODULOS_DO_GADGET
        if not _modulo_disponivel(
            nome, raiz_modulos=raiz_modulos, lib_modules=lib_modules, ler=ler, existe=existe
        )
    ]
    for contrato in medidos if medidos is not None else contrato_que_faltou_ao_montar():
        if contrato not in faltam:
            faltam.append(contrato)
    return faltam


__all__ = [
    "CONTRATO_DO_IOCTL",
    "FALHAS_ATE_A_PORTA_SAIR",
    "GADGET_HID_READ_GET_REPORT_ID",
    "GADGET_HID_WRITE_GET_REPORT",
    "MARCAS_DO_F_HID",
    "MAX_PADS_USB",
    "MODULOS_DO_GADGET",
    "SEM_GADGET",
    "SERIAL_PREFIXO",
    "VPAD_HID_PHYS",
    "VPAD_UNIQ_PREFIXO",
    "a_ancora_ou_a_espera",
    "a_mesa_saiu",
    "a_mesa_viu",
    "anotar_contrato_que_faltou",
    "anotar_falha_da_porta",
    "anotar_gadget_a_caminho",
    "anotar_pad_a_caminho",
    "anotar_sem_porta",
    "aparelho_presente",
    "bus_do_hid_id",
    "campos_do_uevent",
    "contrato_que_falta",
    "contrato_que_faltou_ao_montar",
    "e_hidraw_de_pad_nosso",
    "e_pad_nosso",
    "encurtar_a_caminho",
    "escrever_get_report",
    "esquecer_gadget",
    "f_hid_fecha_a_resposta",
    "gadget_chegou",
    "hidraw_do_gadget",
    "interface_do_aparelho",
    "interface_do_gadget",
    "ler_o_id_do_get_report",
    "marca_do_f_hid_medida",
    "marcas_do_f_hid_que_faltam",
    "marcas_do_f_hid_que_faltaram",
    "medir_a_marca_do_f_hid",
    "pacote_do_get_report",
    "pad_decidido",
    "porque_sem_porta",
    "porta_enumerou",
    "porta_fora",
    "quem_ficou_no_uhid",
    "registrar_gadget",
    "serial_do_pad",
    "sob_o_vhci",
    "usb_device_do_caminho",
    "vagas_do_vudc",
]
