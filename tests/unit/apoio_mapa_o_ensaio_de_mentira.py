from __future__ import annotations

import os
from typing import Any

from hefesto_dualsense4unix.integrations.censo_do_barramento import Censo
from hefesto_dualsense4unix.integrations.mesa_de_radio import Mesa
from hefesto_dualsense4unix.utils.maquina import MapaDaMesa

RAIZ_BT = "/mentira/class/bluetooth"
RAIZ_USB = "/mentira/bus/usb/devices"

_PCI_DE_1_E_2 = "0000:0a:00.0"
_PCI_DE_3_E_4 = "0000:0c:00.3"

USB1 = f"/mentira/devices/pci0000:00/{_PCI_DE_1_E_2}/usb1"
USB2 = f"/mentira/devices/pci0000:00/{_PCI_DE_1_E_2}/usb2"
USB3 = f"/mentira/devices/pci0000:00/{_PCI_DE_3_E_4}/usb3"
USB4 = f"/mentira/devices/pci0000:00/{_PCI_DE_3_E_4}/usb4"

NOS: dict[str, str] = {
    "usb1": USB1,
    "usb2": USB2,
    "usb3": USB3,
    "usb4": USB4,
    "1-3": f"{USB1}/1-3",
    "1-6": f"{USB1}/1-6",
    "3-1": f"{USB3}/3-1",
    "3-1.1": f"{USB3}/3-1/3-1.1",
    "3-1.1.1": f"{USB3}/3-1/3-1.1/3-1.1.1",
    "3-1.1.4": f"{USB3}/3-1/3-1.1/3-1.1.4",
    "3-1.2": f"{USB3}/3-1/3-1.2",
    "4-1": f"{USB4}/4-1",
    "4-1.1": f"{USB4}/4-1/4-1.1",
    "4-1.1.2": f"{USB4}/4-1/4-1.1/4-1.1.2",
    "4-4": f"{USB4}/4-4",
}

SERIAL_DO_BT_DO_HUB = "aabbcc0000a1"
SERIAL_DO_BT_DA_EXTENSAO = "aabbcc0000c4"


SERIAL_DO_WIFI = "123456"


def _raiz(busnum: str, velocidade: str) -> dict[str, str]:
    return {
        "idVendor": "1d6b",
        "idProduct": "0002" if velocidade == "480" else "0003",
        "bDeviceClass": "09",
        "busnum": busnum,
        "devnum": "1",
        "devpath": "0",
        "speed": velocidade,
        "bMaxPower": "0mA",
        "power/control": "on",
    }


_APARELHOS: dict[str, dict[str, str]] = {
    USB1: _raiz("1", "480"),
    USB2: _raiz("2", "10000"),
    USB3: _raiz("3", "480"),
    USB4: _raiz("4", "10000"),
    NOS["1-3"]: {
        "idVendor": "3554",
        "idProduct": "fa09",
        "bDeviceClass": "00",
        "busnum": "1",
        "devnum": "4",
        "devpath": "3",
        "speed": "12",
        "bMaxPower": "98mA",
        "power/control": "on",
        "physical_location/panel": "right",
    },
    NOS["1-6"]: {
        "idVendor": "25a7",
        "idProduct": "fa07",
        "bDeviceClass": "00",
        "busnum": "1",
        "devnum": "5",
        "devpath": "6",
        "speed": "12",
        "bMaxPower": "100mA",
        "power/control": "on",
        "physical_location/panel": "right",
    },
    NOS["3-1"]: {
        "idVendor": "05e3",
        "idProduct": "0610",
        "bDeviceClass": "09",
        "busnum": "3",
        "devnum": "2",
        "devpath": "1",
        "speed": "480",
        "bMaxPower": "100mA",
        "power/control": "on",
    },
    NOS["3-1.1"]: {
        "idVendor": "05e3",
        "idProduct": "0610",
        "bDeviceClass": "09",
        "busnum": "3",
        "devnum": "3",
        "devpath": "1.1",
        "speed": "480",
        "bMaxPower": "100mA",
        "power/control": "on",
    },
    NOS["3-1.1.1"]: {
        "idVendor": "2357",
        "idProduct": "0604",
        "bDeviceClass": "e0",
        "busnum": "3",
        "devnum": "6",
        "devpath": "1.1.1",
        "speed": "12",
        "bMaxPower": "500mA",
        "bmAttributes": "e0",
        "power/control": "on",
        "serial": SERIAL_DO_BT_DO_HUB,
    },
    NOS["3-1.1.4"]: {
        "idVendor": "2357",
        "idProduct": "0604",
        "bDeviceClass": "e0",
        "busnum": "3",
        "devnum": "7",
        "devpath": "1.1.4",
        "speed": "12",
        "bMaxPower": "500mA",
        "bmAttributes": "e0",
        "power/control": "on",
        "serial": SERIAL_DO_BT_DA_EXTENSAO,
    },
    NOS["3-1.2"]: {
        "idVendor": "054c",
        "idProduct": "0ce6",
        "bDeviceClass": "00",
        "busnum": "3",
        "devnum": "8",
        "devpath": "1.2",
        "speed": "12",
        "bMaxPower": "500mA",
        "power/control": "on",
    },
    NOS["4-1"]: {
        "idVendor": "05e3",
        "idProduct": "0626",
        "bDeviceClass": "09",
        "busnum": "4",
        "devnum": "2",
        "devpath": "1",
        "speed": "5000",
        "bMaxPower": "0mA",
        "power/control": "on",
    },
    NOS["4-1.1"]: {
        "idVendor": "05e3",
        "idProduct": "0626",
        "bDeviceClass": "09",
        "busnum": "4",
        "devnum": "3",
        "devpath": "1.1",
        "speed": "5000",
        "bMaxPower": "0mA",
        "power/control": "on",
    },
}

_WIFI = {
    "idVendor": "2357",
    "idProduct": "012d",
    "bDeviceClass": "00",
    "speed": "5000",
    "bMaxPower": "504mA",
    "power/control": "on",
    "serial": SERIAL_DO_WIFI,
}

_INTERFACES: dict[str, tuple[str, str, str]] = {
    USB1: ("09", "00", "00"),
    USB2: ("09", "00", "00"),
    USB3: ("09", "00", "00"),
    USB4: ("09", "00", "00"),
    NOS["1-3"]: ("03", "01", "01"),
    NOS["1-6"]: ("03", "01", "02"),
    NOS["3-1"]: ("09", "00", "00"),
    NOS["3-1.1"]: ("09", "00", "00"),
    NOS["3-1.1.1"]: ("e0", "01", "01"),
    NOS["3-1.1.4"]: ("e0", "01", "01"),
    NOS["3-1.2"]: ("03", "00", "00"),
    NOS["4-1"]: ("09", "00", "00"),
    NOS["4-1.1"]: ("09", "00", "00"),
}

_INTERFACES_BT: dict[str, str] = {
    "hci0": f"{NOS['3-1.1.1']}/3-1.1.1:1.0",
    "hci1": f"{NOS['3-1.1.4']}/3-1.1.4:1.0",
}


class Ensaio:
    def __init__(
        self,
        *,
        aparelhos: dict[str, dict[str, str]],
        interfaces: dict[str, tuple[str, str, str]],
        interfaces_bt: dict[str, str],
    ) -> None:
        self.aparelhos = aparelhos
        self.interfaces_bt = interfaces_bt
        self.tocados: list[str] = []

        self.conteudo = {
            os.path.join(no, atributo): f"{valor}\n"
            for no, atributos in aparelhos.items()
            for atributo, valor in atributos.items()
        }
        self.reais = {
            os.path.join(RAIZ_BT, nome): destino
            for nome, destino in interfaces_bt.items()
        }
        self.reais.update(
            {os.path.join(RAIZ_USB, os.path.basename(no)): no for no in aparelhos}
        )

        nomes_de_interface: list[str] = []
        for no, (classe, subclasse, protocolo) in interfaces.items():
            if no not in aparelhos:
                continue
            busnum = aparelhos[no]["busnum"]
            devpath = aparelhos[no]["devpath"]
            nome = f"{busnum}-{devpath}:1.0"
            alvo = f"{no}/{nome}"
            nomes_de_interface.append(nome)
            self.reais[os.path.join(RAIZ_USB, nome)] = alvo
            self.conteudo[os.path.join(alvo, "bInterfaceClass")] = f"{classe}\n"
            self.conteudo[os.path.join(alvo, "bInterfaceSubClass")] = f"{subclasse}\n"
            self.conteudo[os.path.join(alvo, "bInterfaceProtocol")] = f"{protocolo}\n"

        self.listagens = {
            RAIZ_BT: sorted(interfaces_bt),
            RAIZ_USB: sorted(
                [os.path.basename(no) for no in aparelhos] + nomes_de_interface
            ),
        }

    def listar(self, raiz: str) -> list[str]:
        self.tocados.append(raiz)
        if raiz not in self.listagens:
            raise OSError(2, "não existe", raiz)
        return list(self.listagens[raiz])

    def ler(self, caminho: str) -> str:
        self.tocados.append(caminho)
        return self.conteudo.get(caminho, "")

    def existe(self, caminho: str) -> bool:
        self.tocados.append(caminho)
        return caminho in self.conteudo

    def real(self, caminho: str) -> str:
        self.tocados.append(caminho)
        return self.reais.get(caminho, caminho)

    def serial(self, no: str) -> str:
        return self.ler(os.path.join(no, "serial"))

    def fontes(self) -> dict[str, Any]:
        return {
            "raiz_bt": RAIZ_BT,
            "raiz_usb": RAIZ_USB,
            "listar": self.listar,
            "ler": self.ler,
            "existe": self.existe,
            "real": self.real,
        }

    def censo(self) -> Censo:
        from hefesto_dualsense4unix.integrations.censo_do_barramento import (
            ler_o_barramento,
        )

        return ler_o_barramento(
            raiz_usb=RAIZ_USB, listar=self.listar, ler=self.ler, real=self.real
        )

    def mesa(self) -> Mesa:
        from hefesto_dualsense4unix.integrations.mesa_de_radio import ler_a_mesa

        return ler_a_mesa(**self.fontes())

    def adaptadores(self) -> list[Any]:
        from hefesto_dualsense4unix.integrations.mesa_de_radio import (
            adaptadores_bluetooth,
        )

        fontes = self.fontes()
        fontes.pop("raiz_usb")
        return adaptadores_bluetooth(**fontes)


def _com_o_wifi_em(nome: str) -> dict[str, dict[str, str]]:
    busnum, _, devpath = nome.partition("-")
    aparelhos = {no: dict(atributos) for no, atributos in _APARELHOS.items()}
    aparelhos[NOS[nome]] = {
        **_WIFI,
        "busnum": busnum,
        "devnum": "9",
        "devpath": devpath,
    }
    return aparelhos


def _interfaces_com_o_wifi_em(nome: str) -> dict[str, tuple[str, str, str]]:
    return {**_INTERFACES, NOS[nome]: ("ff", "ff", "ff")}


def ensaio_de_agora() -> Ensaio:
    return Ensaio(
        aparelhos=_com_o_wifi_em("4-4"),
        interfaces=_interfaces_com_o_wifi_em("4-4"),
        interfaces_bt=dict(_INTERFACES_BT),
    )


def mapa_do_usuario() -> MapaDaMesa:
    return MapaDaMesa.model_validate(
        {
            "faces": [
                {"nome": "Frente", "portas": ["1", "2"]},
                {"nome": "Traseira", "portas": ["3", "4", "5", "6", "7", "8"]},
                {
                    "nome": "Hub",
                    "portas": ["9", "10", "11", "12", "13", "14", "15"],
                },
            ],
            "portas": {
                "1": {"caminho": "1-3"},
                "2": {"caminho": "1-6"},
                "4": {"caminho": "3-1"},
                "7": {"caminho": "4-4"},
                "9": {"caminho": "3-1.2"},
                "11": {"caminho": "4-1.1.2"},
                "13": {"caminho": "3-1.1.1"},
                "15a": {"caminho": "3-1.1.4", "filha_de": "15"},
            },
        }
    )


