from __future__ import annotations

import contextlib
import fcntl
import os
import re
import string
import struct
import threading
import time
from collections.abc import Callable, Iterable

from hefesto_dualsense4unix.core.ds_output_report import USB_REPORT_LEN
from hefesto_dualsense4unix.core.jogadores_na_mesa import VAGAS_DO_GADGET_USB
from hefesto_dualsense4unix.core.numeros_da_sony import (
    HID_PHYS_DO_PAD,
    PREFIXO_DO_UNIQ_DO_PAD,
    VENDOR_SONY,
)
from hefesto_dualsense4unix.integrations.usb_pai import RAIZ_HIDRAW
from hefesto_dualsense4unix.utils.logging_config import get_logger

logger = get_logger(__name__)
VPAD_HID_PHYS = HID_PHYS_DO_PAD

VPAD_UNIQ_PREFIXO = PREFIXO_DO_UNIQ_DO_PAD

SERIAL_PREFIXO = "hefesto-pad-"

MAX_PADS_USB = VAGAS_DO_GADGET_USB

_VAGAS_DO_VUDC = "/sys/module/usbip_vudc/parameters/num"

MODULOS_DO_GADGET = ("libcomposite", "usb_f_hid", "usbip_vudc", "vhci_hcd")

CONTRATO_DO_IOCTL = "GADGET_HID_WRITE_GET_REPORT"

PARAMETROS_DO_F_HID = "/sys/module/usb_f_hid/parameters"

EFEITO_SEM_A_MARCA = {
    "get_report_sized": "os controles virtuais ficam sem porta USB própria, "
                        "e o jogo perde o som e a vibração fina deles",
    "get_report_refuses": "o pedido de feature que o pad recusa volta zeros",
    "hid_version_0111": "o jogo que lê pelo SDL sem o hidraw troca os botões",
}

MARCAS_DO_F_HID = tuple(EFEITO_SEM_A_MARCA)

MARCA_SEM_A_QUAL_O_JOGO_CAI = "get_report_sized"

BUS_USB = 0x0003
BUS_BT = 0x0005

_SOB_O_UHID = "/misc/uhid/"
_SOB_O_VHCI = "/vhci_hcd."
_RE_USB_DEVICE = re.compile(r"^\d+-[\d.]+$")


def _ler_atributo(caminho: str) -> str:
    try:
        with open(caminho, encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def _so_hex(valor: str) -> str:
    return "".join(ch for ch in valor.lower() if ch in "0123456789abcdef")


def sob_o_vhci(caminho: str) -> bool:
    return _SOB_O_VHCI in caminho


def usb_device_do_caminho(caminho: str) -> str:
    partes = caminho.rstrip("/").split("/")
    for fim in range(len(partes), 0, -1):
        if _RE_USB_DEVICE.match(partes[fim - 1]):
            return "/".join(partes[:fim])
    return ""


def interface_do_gadget(usb_device: str) -> str:
    usb_device = usb_device.rstrip("/")
    return f"{usb_device}/{os.path.basename(usb_device)}:1.0"


def serial_do_pad(mac: str, numero: int | None = None) -> str:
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
_MAX_REPORT_LENGTH = USB_REPORT_LEN


def pacote_do_get_report(report_id: int, dados: bytes) -> bytes:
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
    ioctl(fd, GADGET_HID_WRITE_GET_REPORT, pacote_do_get_report(report_id, dados))


def recusar_get_report(
    fd: int,
    report_id: int,
    *,
    ioctl: Callable[[int, int, bytes], object] = fcntl.ioctl,
) -> None:
    ioctl(fd, GADGET_HID_WRITE_GET_REPORT, pacote_do_get_report(report_id, b""))


def ler_o_id_do_get_report(
    fd: int, *, ioctl: Callable[[int, int, bytes], object] = fcntl.ioctl
) -> int:
    resposta = ioctl(fd, GADGET_HID_READ_GET_REPORT_ID, b"\0")
    return bytes(resposta)[0] if isinstance(resposta, (bytes, bytearray)) else 0


def campos_do_uevent(texto: str) -> dict[str, str]:
    campos: dict[str, str] = {}
    for linha in texto.splitlines():
        chave, sep, valor = linha.partition("=")
        if sep:
            campos[chave.strip()] = valor.strip()
    return campos


def bus_do_hid_id(hid_id: str) -> int | None:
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
_CHAVE_DA_PORTA_QUE_SAIU = "saiu:"
_OUVEM_A_PORTA: list[Callable[[], None]] = []
_A_MESA_VIU: tuple[frozenset[str], float] | None = None
_PRIMEIRA_PERGUNTA: dict[str, float] = {}
_POR_DECIDIR_S = 5.0
ESPERA_DA_PARTIDA_S = _POR_DECIDIR_S
PORTA_QUE_SAIU_S = 8.0


def avisar_da_porta(ouvinte: Callable[[], None]) -> Callable[[], None]:
    with _TRAVA:
        _OUVEM_A_PORTA.append(ouvinte)

    def desfazer() -> None:
        with _TRAVA, contextlib.suppress(ValueError):
            _OUVEM_A_PORTA.remove(ouvinte)

    return desfazer


def registrar_gadget(identidade: str, interface: str) -> None:
    chave = _so_hex(identidade)
    if not chave or not interface:
        return
    with _TRAVA:
        nova = _INTERFACE_DO_APARELHO.get(chave) != interface
        _INTERFACE_DO_APARELHO[chave] = interface
        _SEM_PORTA.pop(chave, None)
        _A_CAMINHO.pop(_CHAVE_DA_PORTA_QUE_SAIU + chave, None)
        ouvintes = tuple(_OUVEM_A_PORTA) if nova else ()
    for ouvinte in ouvintes:
        ouvinte()


def esquecer_gadget(identidade: str, interface: str | None = None) -> None:
    chave = _so_hex(identidade)
    with _TRAVA:
        tinha = _INTERFACE_DO_APARELHO.get(chave)
        if tinha is None or interface not in (None, tinha):
            return
        _INTERFACE_DO_APARELHO.pop(chave, None)
        _A_CAMINHO[_CHAVE_DA_PORTA_QUE_SAIU + chave] = (
            chave, time.monotonic() + PORTA_QUE_SAIU_S
        )
        ouvintes = tuple(_OUVEM_A_PORTA)
    for ouvinte in ouvintes:
        ouvinte()


def anotar_gadget_a_caminho(serial: str, identidade: str, prazo_s: float) -> None:
    if not serial:
        return
    with _TRAVA:
        ja = _A_CAMINHO.get(serial)
        prazo = ja[1] if ja is not None else time.monotonic() + max(0.0, prazo_s)
        _A_CAMINHO[serial] = (_so_hex(identidade), prazo)


def gadget_chegou(serial: str) -> None:
    with _TRAVA:
        _A_CAMINHO.pop(serial, None)


def encurtar_a_caminho(serial: str, prazo_s: float) -> None:
    with _TRAVA:
        ja = _A_CAMINHO.get(serial)
        if ja is not None:
            _A_CAMINHO[serial] = (ja[0], min(ja[1], time.monotonic() + max(0.0, prazo_s)))


def anotar_pad_a_caminho(identidade: str, prazo_s: float) -> None:
    chave = _so_hex(identidade)
    if not chave:
        return
    with _TRAVA:
        _A_CAMINHO[_CHAVE_DO_APARELHO + chave] = (chave, time.monotonic() + max(0.0, prazo_s))


def pad_decidido(identidade: str) -> None:
    chave = _so_hex(identidade)
    with _TRAVA:
        esperavam = [
            _A_CAMINHO.pop(prefixo + chave, None)
            for prefixo in (_CHAVE_DO_APARELHO, _CHAVE_DA_PORTA_QUE_SAIU)
        ]
        segue = chave in _INTERFACE_DO_APARELHO or any(
            dono in ("", chave) and time.monotonic() < prazo
            for dono, prazo in _A_CAMINHO.values()
        )
        ouvintes = tuple(_OUVEM_A_PORTA) if any(esperavam) and not segue else ()
    for ouvinte in ouvintes:
        ouvinte()


def a_mesa_viu(identidades: Iterable[str] | None, validade_s: float) -> None:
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
    global _A_MESA_VIU
    with _TRAVA:
        _A_MESA_VIU = None
        _PRIMEIRA_PERGUNTA.clear()


def _por_decidir_locked(chave: str, momento: float) -> float | None:
    if not chave or _A_MESA_VIU is None:
        return None
    vistos, prazo = _A_MESA_VIU
    if momento >= prazo or chave in vistos:
        return None
    return min(prazo, _PRIMEIRA_PERGUNTA.setdefault(chave, momento) + _POR_DECIDIR_S)


def _a_caminho_locked(chave: str, momento: float) -> float | None:
    for vencido in [s for s, (_i, prazo) in _A_CAMINHO.items() if momento >= prazo]:
        del _A_CAMINHO[vencido]
    prazos = [prazo for dono, prazo in _A_CAMINHO.values() if dono in ("", chave)]
    return max(prazos) if prazos else _por_decidir_locked(chave, momento)


def a_ancora_ou_a_espera(
    identidade: str, *, agora: float | None = None, partida: float | None = None
) -> tuple[str | None, float | None]:
    chave = _so_hex(identidade or "")
    momento = time.monotonic() if agora is None else agora
    with _TRAVA:
        interface = _INTERFACE_DO_APARELHO.get(chave) if chave else None
        if interface:
            return interface, None
        prazos = [_a_caminho_locked(chave, momento)]
    if partida is not None and momento >= partida:
        prazos.append(partida + ESPERA_DA_PARTIDA_S)
    return None, max((p for p in prazos if p is not None and momento < p), default=None)


def anotar_sem_porta(identidade: str, motivo: str) -> None:
    chave = _so_hex(identidade or "")
    if chave and motivo:
        with _TRAVA:
            _SEM_PORTA[chave] = str(motivo)


def porque_sem_porta(identidade: str) -> str:
    with _TRAVA:
        return _SEM_PORTA.get(_so_hex(identidade or ""), SEM_GADGET)


def interface_do_aparelho(identidade: str) -> str | None:
    with _TRAVA:
        return _INTERFACE_DO_APARELHO.get(_so_hex(identidade))


def anotar_contrato_que_faltou(contrato: str) -> None:
    with _TRAVA:
        if contrato and contrato not in _CONTRATO_QUE_FALTOU:
            _CONTRATO_QUE_FALTOU.append(contrato)


def contrato_que_faltou_ao_montar() -> list[str]:
    with _TRAVA:
        return list(_CONTRATO_QUE_FALTOU)


FALHAS_ATE_A_PORTA_SAIR = 2
_FALHAS_DA_PORTA: dict[int, int] = {}


def anotar_falha_da_porta(porta: int) -> int:
    with _TRAVA:
        _FALHAS_DA_PORTA[porta] = _FALHAS_DA_PORTA.get(porta, 0) + 1
        return _FALHAS_DA_PORTA[porta]


def porta_enumerou(porta: int) -> None:
    with _TRAVA:
        _FALHAS_DA_PORTA.pop(porta, None)


def porta_fora(porta: int) -> bool:
    with _TRAVA:
        return _FALHAS_DA_PORTA.get(porta, 0) >= FALHAS_ATE_A_PORTA_SAIR


_POR_QUE_NO_UHID = {
    "pad_usb_nao_enumerou_fica_o_uhid": "nao_enumerou",
    "pad_usb_caiu_fica_o_uhid": "caiu",
    "pad_usb_porta_fora": "porta_fora",
    "pad_usb_features_recusadas_fica_o_uhid": "features_recusadas",
    "pad_usb_fica_o_uhid": "quirk_do_par",
    "pad_usb_f_hid_de_fabrica_fica_o_uhid": "f_hid_de_fabrica",
}
_LINHA_DO_DAEMON = re.compile(
    r"\[\s*(?:debug|info|warning|error|critical)\s*\]\s+(\w+)(.*)$"
)
_JOGADOR = re.compile(r"\bplayer=(\d+)\b")


def quem_ficou_no_uhid(linhas: Iterable[str]) -> dict[int, str] | None:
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
    if not existe(os.path.dirname(parametros)):
        return None
    return tuple(
        marca
        for marca in MARCAS_DO_F_HID
        if ler(os.path.join(parametros, marca)).upper() not in ("Y", "1")
    )


def medir_a_marca_do_f_hid(parametros: str = PARAMETROS_DO_F_HID) -> bool | None:
    faltam = marcas_do_f_hid_que_faltam(parametros)
    with _TRAVA:
        _MARCAS_QUE_FALTAM[0] = faltam
    return None if faltam is None else not faltam


def marca_do_f_hid_medida() -> bool | None:
    with _TRAVA:
        faltam = _MARCAS_QUE_FALTAM[0]
    return None if faltam is None else not faltam


def marcas_do_f_hid_que_faltaram() -> tuple[str, ...] | None:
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
    alvo = (par[0] & 0xFFFF, par[1] & 0xFFFF)
    for entrada in ler(caminho).split(","):
        casou = _ENTRADA_DA_QUIRK.fullmatch(entrada.strip().lower())
        if casou is None:
            continue
        achado = (int(casou.group(1), 16), int(casou.group(2), 16))
        if achado == alvo and _QUIRK_QUE_ATRASA in casou.group(3):
            return True
    return False


_PARES_DO_GADGET_COM_ATRASO: set[tuple[int, int]] = set()


def anotar_o_atraso_do_gadget(par: tuple[int, int]) -> None:
    with _TRAVA:
        _PARES_DO_GADGET_COM_ATRASO.add((par[0] & 0xFFFF, par[1] & 0xFFFF))


def o_gadget_do_par_atrasa(par: tuple[int, int]) -> bool:
    with _TRAVA:
        return (par[0] & 0xFFFF, par[1] & 0xFFFF) in _PARES_DO_GADGET_COM_ATRASO


def _modulo_disponivel(
    nome: str,
    *,
    raiz_modulos: str,
    lib_modules: str,
    ler: Callable[[str], str],
    existe: Callable[[str], bool],
) -> bool:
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
    "EFEITO_SEM_A_MARCA",
    "FALHAS_ATE_A_PORTA_SAIR",
    "GADGET_HID_READ_GET_REPORT_ID",
    "GADGET_HID_WRITE_GET_REPORT",
    "MARCAS_DO_F_HID",
    "MAX_PADS_USB",
    "MODULOS_DO_GADGET",
    "SEM_GADGET",
    "SERIAL_PREFIXO",
    "VENDOR_SONY",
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
