from __future__ import annotations

import os
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

from hefesto_dualsense4unix.core.numeros_da_sony import (
    VID_MICROSOFT_TEXTO,
    VID_NINTENDO_TEXTO,
    VID_SONY_TEXTO,
)
from hefesto_dualsense4unix.integrations.censo_do_barramento import (
    LIGADO_COMO_BLUETOOTH,
    LIGADO_COMO_WIFI,
    _o_que_o_kernel_ligou,
)
from hefesto_dualsense4unix.integrations.usb_pai import dispositivo_usb_pai
from hefesto_dualsense4unix.utils.texto_do_sysfs import ler_texto

_INTERFACE_BT = re.compile(r"^hci[0-9]+$")

_HUB_RAIZ = re.compile(r"^usb[0-9]+$")

_CLASSE_HUB = "09"

_CONTROLADOR_PCI = re.compile(r"0000:[0-9a-f]{2}:[0-9a-f]{2}\.[0-9a-f]")

_VELOCIDADE_USB3 = 5000.0

_VIDS_DE_CONTROLE = frozenset(
    {
        VID_SONY_TEXTO,
        VID_NINTENDO_TEXTO,
        VID_MICROSOFT_TEXTO,
        "2dc8",
        "0f0d",
        "20d6",
        "28de",
    }
)


@dataclass(frozen=True)
class Adaptador:
    interface: str
    no: str = ""
    vid: str = ""
    pid: str = ""
    busnum: int = 0
    devpath: str = ""
    painel: str = ""
    atras_de_hub: bool = False
    controlador_pci: str = ""

    @property
    def caminho(self) -> str:
        return _caminho_de_barramento(self.busnum, self.devpath)

    @property
    def lugar(self) -> str:
        return _lugar(self.controlador_pci, self.devpath)


@dataclass(frozen=True)
class RadioUsb:
    no: str
    vid: str
    pid: str
    busnum: int = 0
    devpath: str = ""
    painel: str = ""
    atras_de_hub: bool = False
    controlador_pci: str = ""
    usb3: bool = False
    ligado_como: str = ""

    @property
    def caminho(self) -> str:
        return _caminho_de_barramento(self.busnum, self.devpath)

    @property
    def lugar(self) -> str:
        return _lugar(self.controlador_pci, self.devpath)


@dataclass(frozen=True)
class Mesa:
    adaptadores: tuple[Adaptador, ...] = ()
    radios: tuple[RadioUsb, ...] = ()
    apertadas: tuple[tuple[str, str], ...] = ()


def ler_a_mesa(
    *,
    raiz_bt: str = "/sys/class/bluetooth",
    raiz_usb: str = "/sys/bus/usb/devices",
    listar: Callable[[str], list[str]] = os.listdir,
    ler: Callable[[str], str] | None = None,
    existe: Callable[[str], bool] = os.path.exists,
    real: Callable[[str], str] = os.path.realpath,
    tipos_declarados: Mapping[str, str] | None = None,
) -> Mesa:
    leitor = ler_texto if ler is None else ler
    adaptadores = adaptadores_bluetooth(
        raiz_bt=raiz_bt, listar=listar, ler=leitor, existe=existe, real=real
    )
    radios = radios_do_barramento(
        adaptadores, raiz_usb=raiz_usb, listar=listar, ler=leitor, real=real
    )
    tipos = tipos_declarados or {}
    irradiam = [
        r for r in radios
        if irradia(
            bluetooth=r.ligado_como == LIGADO_COMO_BLUETOOTH,
            ligado_como=r.ligado_como,
            tipo_declarado=tipos.get(f"{r.vid}:{r.pid}", ""),
        )
    ]
    nos_bt = {a.no for a in adaptadores}
    return Mesa(
        adaptadores=tuple(adaptadores),
        radios=tuple(radios),
        apertadas=tuple(
            par for par in vizinhancas_apertadas([*adaptadores, *irradiam])
            if nos_bt.intersection(par)
        ),
    )


def irradia(*, bluetooth: bool, ligado_como: str, tipo_declarado: str) -> bool:
    if bluetooth or ligado_como == LIGADO_COMO_WIFI:
        return True
    return bool(tipo_declarado) and tipo_declarado != "webcam"


def adaptadores_bluetooth(
    *,
    raiz_bt: str = "/sys/class/bluetooth",
    listar: Callable[[str], list[str]] = os.listdir,
    ler: Callable[[str], str] | None = None,
    existe: Callable[[str], bool] = os.path.exists,
    real: Callable[[str], str] = os.path.realpath,
) -> list[Adaptador]:
    leitor = ler_texto if ler is None else ler
    try:
        nomes = sorted(listar(raiz_bt))
    except OSError:
        return []

    achados: list[Adaptador] = []
    for nome in nomes:
        if not _INTERFACE_BT.match(nome):
            continue
        no = dispositivo_usb_pai(
            os.path.join(raiz_bt, nome), existe=existe, real=real
        )
        if not no:
            achados.append(Adaptador(interface=nome))
            continue
        achados.append(
            Adaptador(
                interface=nome,
                no=no,
                vid=_campo(no, "idVendor", leitor),
                pid=_campo(no, "idProduct", leitor),
                busnum=_inteiro(_campo(no, "busnum", leitor)),
                devpath=_campo(no, "devpath", leitor),
                painel=_painel(no, leitor),
                atras_de_hub=_atras_de_hub(no, leitor),
                controlador_pci=_controlador_pci(no, real),
            )
        )
    return achados


def radios_do_barramento(
    adaptadores: Sequence[Adaptador] = (),
    *,
    raiz_usb: str = "/sys/bus/usb/devices",
    listar: Callable[[str], list[str]] = os.listdir,
    ler: Callable[[str], str] | None = None,
    real: Callable[[str], str] = os.path.realpath,
) -> list[RadioUsb]:
    leitor = ler_texto if ler is None else ler
    try:
        nomes = sorted(listar(raiz_usb))
    except OSError:
        return []

    nos_dos_adaptadores = {a.no for a in adaptadores if a.no}
    interfaces = [nome for nome in nomes if ":" in nome]
    achados: list[RadioUsb] = []
    for nome in nomes:
        if ":" in nome:
            continue
        no = real(os.path.join(raiz_usb, nome))
        if no in nos_dos_adaptadores:
            continue
        vid = _campo(no, "idVendor", leitor).lower()
        pid = _campo(no, "idProduct", leitor).lower()
        if not vid or not pid:
            continue
        if _e_hub(_campo(no, "bDeviceClass", leitor)):
            continue
        if vid in _VIDS_DE_CONTROLE:
            continue
        busnum = _campo(no, "busnum", leitor)
        devpath = _campo(no, "devpath", leitor)
        achados.append(
            RadioUsb(
                no=no,
                vid=vid,
                pid=pid,
                busnum=_inteiro(busnum),
                devpath=devpath,
                painel=_painel(no, leitor),
                atras_de_hub=_atras_de_hub(no, leitor),
                controlador_pci=_controlador_pci(no, real),
                usb3=_usb3(_campo(no, "speed", leitor)),
                ligado_como=_o_que_o_kernel_ligou(
                    nome, busnum, devpath, raiz_usb, interfaces,
                    leitor=leitor, real=real, listar=listar,
                ),
            )
        )
    return achados


def vizinhancas_apertadas(
    aparelhos: Sequence[Adaptador | RadioUsb],
) -> list[tuple[str, str]]:
    ordenados = sorted(
        (a for a in aparelhos if a.no and a.devpath), key=lambda a: a.no
    )
    pares: list[tuple[str, str]] = []
    for indice, primeiro in enumerate(ordenados):
        for segundo in ordenados[indice + 1 :]:
            if primeiro.busnum != segundo.busnum:
                continue
            if primeiro.controlador_pci != segundo.controlador_pci:
                continue
            if not _portas_vizinhas(primeiro.devpath, segundo.devpath):
                continue
            pares.append((primeiro.no, segundo.no))
    return pares


def controladores_dos_barramentos(
    *,
    raiz_usb: str = "/sys/bus/usb/devices",
    listar: Callable[[str], list[str]] = os.listdir,
    real: Callable[[str], str] = os.path.realpath,
) -> dict[int, str]:
    try:
        nomes = listar(raiz_usb)
    except OSError:
        return {}
    achados: dict[int, str] = {}
    for nome in nomes:
        raiz = _HUB_RAIZ.match(nome)
        if raiz is None:
            continue
        controlador = _controlador_pci(os.path.join(raiz_usb, nome), real)
        if controlador:
            achados[int(nome[3:])] = controlador
    return achados


def _lugar(controlador_pci: str, devpath: str) -> str:
    from hefesto_dualsense4unix.utils.lugar import lugar_de

    return lugar_de(controlador_pci, devpath)


def _caminho_de_barramento(busnum: int, devpath: str) -> str:
    if not busnum or not devpath:
        return ""
    return f"{busnum}-{devpath}"


def _portas_vizinhas(uma: str, outra: str) -> bool:
    prefixo_uma, _, cauda_uma = uma.rpartition(".")
    prefixo_outra, _, cauda_outra = outra.rpartition(".")
    if prefixo_uma != prefixo_outra:
        return False
    try:
        return abs(int(cauda_uma) - int(cauda_outra)) == 1
    except ValueError:
        return False


def _e_hub(classe: str) -> bool:
    return classe == _CLASSE_HUB


def _atras_de_hub(no: str, ler: Callable[[str], str]) -> bool:
    pai = os.path.dirname(no)
    if not pai:
        return False
    if _HUB_RAIZ.match(os.path.basename(pai)):
        return False
    return _e_hub(_campo(pai, "bDeviceClass", ler))


def _painel(no: str, ler: Callable[[str], str]) -> str:
    valor = _campo(no, "physical_location/panel", ler)
    return "" if valor == "unknown" else valor


def _controlador_pci(no: str, real: Callable[[str], str]) -> str:
    achados = _CONTROLADOR_PCI.findall(real(no))
    return achados[-1] if achados else ""


def _usb3(velocidade: str) -> bool:
    try:
        return float(velocidade) >= _VELOCIDADE_USB3
    except ValueError:
        return False


def _inteiro(valor: str) -> int:
    try:
        return int(valor)
    except ValueError:
        return 0


def _campo(no: str, atributo: str, ler: Callable[[str], str]) -> str:
    return ler(os.path.join(no, atributo)).strip()


__all__ = [
    "Adaptador",
    "Mesa",
    "RadioUsb",
    "adaptadores_bluetooth",
    "controladores_dos_barramentos",
    "irradia",
    "ler_a_mesa",
    "radios_do_barramento",
    "vizinhancas_apertadas",
]
