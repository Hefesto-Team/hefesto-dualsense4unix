from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import entrada_a_entrada as ee
from hefesto_dualsense4unix.utils.maquina import (
    caminho_da_maquina,
    lugar_de,
)

PCI_A = "0000:0a:00.0"
PCI_B = "0000:0b:00.0"

_ENTRADAS: dict[str, tuple[str, str, str, list[str]]] = {
    "1": (PCI_A, "4", "1-4", ["usb1-port4"]),
    "2": (PCI_A, "3", "1-3", ["usb1-port3"]),
    "3": (PCI_B, "1", "3-1", ["usb3-port1", "usb4-port1"]),
    "4": (PCI_B, "2", "3-2", ["usb3-port2", "usb4-port2"]),
    "5": (PCI_B, "3", "3-3", ["usb3-port3", "usb4-port3"]),
    "6": (PCI_B, "4", "3-4", ["usb3-port4", "usb4-port4"]),
    "7": (PCI_A, "5", "1-5", ["usb1-port5"]),
    "8": (PCI_A, "6", "1-6", ["usb1-port6"]),
    "9": (PCI_B, "1.1.4", "3-1.1.4", ["3-1.1-port4", "4-1.1-port4"]),
    "10": (PCI_B, "1.1.3", "3-1.1.3", ["3-1.1-port3", "4-1.1-port3"]),
    "11": (PCI_B, "1.1.2", "3-1.1.2", ["3-1.1-port2", "4-1.1-port2"]),
    "12": (PCI_B, "1.1.1", "3-1.1.1", ["3-1.1-port1", "4-1.1-port1"]),
    "13": (PCI_B, "1.4", "3-1.4", ["3-1-port4", "4-1-port4"]),
    "14": (PCI_B, "1.3", "3-1.3", ["3-1-port3", "4-1-port3"]),
    "15": (PCI_B, "1.2", "3-1.2", ["3-1-port2", "4-1-port2"]),
}

_ORFAOS = {
    lugar_de(PCI_B, "4.1.1"): "Centro",
    lugar_de(PCI_B, "4.1.2"): "Esquerda",
    lugar_de(PCI_B, "4.1.3"): "Direita",
}


def _a_maquina_do_usuario() -> dict[str, Any]:
    lugares: dict[str, Any] = {
        lugar_de(pci, devpath): {
            "entrada": numero,
            "caminho": caminho,
            "nome": "Meio" if numero == "1" else numero,
        }
        for numero, (pci, devpath, caminho, _nos) in _ENTRADAS.items()
    }
    lugares.update({lugar: {"nome": nome} for lugar, nome in _ORFAOS.items()})
    return {
        "mapa": {
            "faces": [
                {"nome": ee.FACE_FRENTE, "portas": ["1", "2"], "perto": True},
                {"nome": ee.FACE_ATRAS, "portas": ["3", "4", "5", "6", "7", "8"]},
                {"nome": ee.FACE_HUB, "portas": [str(n) for n in range(9, 16)], "alto": True},
            ],
            "portas": {
                numero: {"caminho": caminho, "nos": nos}
                for numero, (_pci, _devpath, caminho, nos) in _ENTRADAS.items()
            },
        },
        "lugares": lugares,
        "adaptadores": {"aabbcc00001a": {"nome": "Rádio da mesa"}},
    }


def gravar_o_arquivo_de_antes(tmp_path: Path, documento: dict[str, Any]) -> Path:
    alvo = caminho_da_maquina()
    assert alvo.is_relative_to(tmp_path), f"o maquina.json da régua não está desviado: {alvo}"
    corpo = {"version": 1, **documento}
    alvo.write_text(
        json.dumps(corpo, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8"
    )
    return alvo


@pytest.fixture()
def disco(tmp_path: Path) -> Path:
    return gravar_o_arquivo_de_antes(tmp_path, _a_maquina_do_usuario())


