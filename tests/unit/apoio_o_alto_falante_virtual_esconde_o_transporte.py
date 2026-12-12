from __future__ import annotations

from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.subsystems.alto_falante import (
    ControleNaLista,
)
from hefesto_dualsense4unix.integrations import alto_falante_bt as af
from hefesto_dualsense4unix.integrations import dualsense_bt_audio as mic
from tests.unit import pactl_json_de_mentira as pj


_UNIQ_P1 = "02fe0011a1b2"
_UNIQ_P2 = "02fe0011a1b3"
_UNIQ_P3 = "02fe0011a1b4"
_UNIQ_P4 = "02fe0011a1b5"
_UNIQ_NUNCA_VISTO = "aabbcc7f0e01"

_SINK_P1 = (
    "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
    "Controller-00.analog-surround-40"
)
_SINK_P2 = (
    "alsa_output.usb-Sony_Interactive_Entertainment_DualSense_Wireless_"
    "Controller-00.2.analog-surround-40"
)
_HDMI = "alsa_output.pci-0000_0c_00.4.hdmi-stereo"

_USB_P1 = "/sys/devices/pci0000:00/usb3/3-1"
_USB_P2 = "/sys/devices/pci0000:00/usb3/3-2"

_ASSENTO = {_UNIQ_P1: 1, _UNIQ_P2: 2, _UNIQ_P3: 3, _UNIQ_P4: 4, _UNIQ_NUNCA_VISTO: 4}


class ServidorDeSomDeMentira:
    def __init__(self, placas: tuple[str, ...] = (_SINK_P1, _SINK_P2)) -> None:
        self.placas = placas
        self.modulos: dict[str, tuple[str, ...]] = {}
        self._proximo = 500

    def __call__(self, argv: list[str]) -> str | None:
        if argv[:2] == ["pactl", "load-module"]:
            self._proximo += 1
            self.modulos[str(self._proximo)] = tuple(argv[2:])
            return f"{self._proximo}\n"
        if argv[:2] == ["pactl", "unload-module"]:
            self.modulos.pop(argv[2], None)
            return ""
        if argv[:4] == ["pactl", "list", "sinks", "short"]:
            linhas = [f"62\t{_HDMI}\tPipeWire\ts32le 2ch 48000Hz\tSUSPENDED"]
            linhas += [
                f"{70 + i}\t{p}\tPipeWire\ts16le 4ch 48000Hz\tSUSPENDED"
                for i, p in enumerate(self.placas)
            ]
            linhas += [
                f"{i}\t{nome}\tPipeWire\ts16le 2ch 48000Hz\tIDLE"
                for i, nome in self.nos().items()
            ]
            return "\n".join(linhas) + "\n"
        if pj.e_lista_json(argv, "sinks"):
            usb = {_SINK_P1: "3-1", _SINK_P2: "3-2"}
            return pj.texto(*(
                pj.no(70 + i, p, props={
                    "sysfs.path": f"/devices/pci0000:00/usb3/{usb.get(p, '9-9')}/"
                                  f"{usb.get(p, '9-9')}:1.0/sound/card{3 + i}"})
                for i, p in enumerate(self.placas)))
        if "get-default-sink" in argv:
            return f"{_HDMI}\n"
        if argv[:2] == ["pactl", "info"]:
            return "Server Name: PulseAudio (on PipeWire 1.0.0)\n"
        return ""

    def nos(self) -> dict[str, str]:
        saida: dict[str, str] = {}
        for ident, args in self.modulos.items():
            if args and args[0] == "module-null-sink":
                nome = next(a for a in args if a.startswith("sink_name="))
                saida[ident] = nome.split("=", 1)[1]
        return saida

    def rotulo(self, sink_name: str) -> str:
        for args in self.modulos.values():
            if args and args[0] == "module-null-sink" and f"sink_name={sink_name}" in args:
                props = next(a for a in args if a.startswith("sink_properties="))
                return props.split("device.description='", 1)[1].split("'", 1)[0]
        return ""

    def lacos(self) -> list[tuple[str, str]]:
        saida: list[tuple[str, str]] = []
        for args in self.modulos.values():
            if args and args[0] == "module-loopback":
                campos = dict(a.split("=", 1) for a in args[1:] if "=" in a)
                saida.append((campos.get("source", ""), campos.get("sink", "")))
        return saida


@pytest.fixture
def servidor(monkeypatch: pytest.MonkeyPatch) -> ServidorDeSomDeMentira:
    falso = ServidorDeSomDeMentira()
    monkeypatch.setattr(af, "_rodar", falso)
    anterior = mic.registrar_numerador_de_assento(lambda u: _ASSENTO.get(u))
    yield falso
    mic.registrar_numerador_de_assento(anterior)


@pytest.fixture
def usb_do_ensaio(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.integrations import usb_pai

    monkeypatch.setattr(
        usb_pai,
        "usb_pai_por_uniq",
        lambda uniqs, **_: {
            u: {_UNIQ_P1: _USB_P1, _UNIQ_P2: _USB_P2}.get(u, "") for u in uniqs
        },
    )
    monkeypatch.setattr(
        usb_pai,
        "usb_pai_por_no",
        lambda mapa, **_: {_SINK_P1: _USB_P1, _SINK_P2: _USB_P2},
    )


def _cabo(uniq: str) -> ControleNaLista:
    return ControleNaLista(uniq=uniq, caminho="/dev/hidraw-de-mentira", transporte="cabo")


def _radio(uniq: str) -> ControleNaLista:
    return ControleNaLista(uniq=uniq, caminho="/dev/hidraw-de-mentira", transporte="rádio")


def _ponte_de_pe(_uniq: str) -> Any:
    return lambda: True


