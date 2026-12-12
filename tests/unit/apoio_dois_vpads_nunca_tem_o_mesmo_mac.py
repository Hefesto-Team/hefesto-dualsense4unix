from __future__ import annotations

import errno
import os
import struct
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import uhid_gamepad, uinput_gamepad
from hefesto_dualsense4unix.integrations.uhid_gamepad import (
    DUALSENSE_VENDOR,
    UHID_CLOSE,
    UHID_CREATE2,
    UHID_DESTROY,
    UHID_GET_REPORT,
    UHID_GET_REPORT_REPLY,
    UHID_INPUT2,
    UHID_NODE,
    UHID_OPEN,
    UHID_SET_REPORT_REPLY,
    UHID_START,
    UHID_STOP,
)

_PIDS_DUALSENSE = (0x0CE6, 0x0DF2)

_PAREAMENTO, _PAREAMENTO_TAMANHO = 0x09, 20
_FIRMWARE, _FIRMWARE_TAMANHO = 0x20, 64
_CALIBRACAO, _CALIBRACAO_TAMANHO = 0x05, 41

_UHID_FEATURE_REPORT = 0

_PRIMEIRO_FD = 40_000


def mac_impresso(mac_no_report: bytes) -> str:
    return ":".join(f"{b:02x}" for b in reversed(mac_no_report))


def mac_no_report(mac: str) -> bytes:
    return bytes(reversed(bytes.fromhex(mac.replace(":", ""))))


@dataclass
class _Device:
    fila: list[bytes] = field(default_factory=list)
    criado: bool = False
    nome: str = ""
    uniq: str = ""
    mac: bytes | None = None
    na_lista: bool = False
    recusado: bool = False
    pedidos: dict[int, int] = field(default_factory=dict)
    inputs: int = 0


class KernelDoHidPlaystation:
    def __init__(self, fisicos: tuple[str, ...] = ()) -> None:
        self.devices: dict[int, _Device] = {}
        self.lista: dict[bytes, int | None] = {mac_no_report(f): None for f in fisicos}
        self.recusas: list[str] = []
        self.diario: list[str] = []
        self.recusar_aberturas = 0
        self._proximo_fd = _PRIMEIRO_FD
        self._proximo_pedido = 1


    def abrir(self, caminho: str) -> int:
        if caminho != UHID_NODE:
            raise PermissionError(errno.EACCES, f"o kernel de mentira só tem {UHID_NODE}")
        if self.recusar_aberturas:
            self.recusar_aberturas -= 1
            raise PermissionError(errno.EACCES, "sem ACL no /dev/uhid")
        fd = self._proximo_fd
        self._proximo_fd += 1
        self.devices[fd] = _Device()
        return fd

    def escrever(self, fd: int, dados: bytes) -> int:
        device = self._device(fd)
        tipo = struct.unpack("<I", dados[:4])[0]
        if tipo == UHID_CREATE2:
            self._criar(device, dados)
        elif tipo == UHID_GET_REPORT_REPLY:
            self._resposta(fd, device, dados)
        elif tipo == UHID_INPUT2:
            if not device.criado:
                raise OSError(errno.EINVAL, "INPUT2 antes do CREATE2")
            device.inputs += 1
        elif tipo == UHID_DESTROY:
            self._destruir(fd, device)
        elif tipo != UHID_SET_REPORT_REPLY:
            raise OSError(errno.EINVAL, f"evento uhid {tipo} que o kernel de mentira não conhece")
        return len(dados)

    def ler(self, fd: int, _tamanho: int) -> bytes:
        device = self._device(fd)
        if not device.fila:
            raise BlockingIOError(errno.EAGAIN, "nada na fila")
        return device.fila.pop(0)

    def fechar(self, fd: int) -> None:
        device = self.devices.pop(fd, None)
        if device is not None:
            self._destruir(fd, device)


    def _device(self, fd: int) -> _Device:
        device = self.devices.get(fd)
        if device is None:
            raise OSError(errno.EBADF, f"fd {fd} não é do /dev/uhid de mentira")
        return device

    def _criar(self, device: _Device, dados: bytes) -> None:
        device.criado = True
        device.nome = dados[4:132].split(b"\0", 1)[0].decode("utf-8", "replace")
        device.uniq = dados[196:260].split(b"\0", 1)[0].decode("ascii", "replace")
        vendor, product = struct.unpack("<II", dados[264:272])
        if vendor != DUALSENSE_VENDOR or product not in _PIDS_DUALSENSE:
            return
        device.fila.append(struct.pack("<IQ", UHID_START, 0))
        device.fila.append(struct.pack("<I", UHID_OPEN))
        self._pedir(device, _PAREAMENTO)

    def _pedir(self, device: _Device, report: int) -> None:
        pedido = self._proximo_pedido
        self._proximo_pedido += 1
        device.pedidos[pedido] = report
        device.fila.append(
            struct.pack("<IIBB", UHID_GET_REPORT, pedido, report, _UHID_FEATURE_REPORT)
        )

    def _desistir(self, device: _Device, motivo: str) -> None:
        self.diario.append(motivo)
        self.diario.append(f"{device.nome}: Failed to create dualsense.")
        device.fila.append(struct.pack("<I", UHID_CLOSE))
        device.fila.append(struct.pack("<I", UHID_STOP))

    def _resposta(self, fd: int, device: _Device, dados: bytes) -> None:
        pedido, err, tamanho = struct.unpack("<IHH", dados[4:12])
        report = device.pedidos.pop(pedido, None)
        if report is None:
            return
        corpo = dados[12 : 12 + tamanho]
        esperado = {
            _PAREAMENTO: _PAREAMENTO_TAMANHO,
            _FIRMWARE: _FIRMWARE_TAMANHO,
            _CALIBRACAO: _CALIBRACAO_TAMANHO,
        }[report]
        if err:
            self._desistir(device, f"Failed to retrieve feature with reportID {report}: -5")
            return
        if len(corpo) < esperado:
            self._desistir(
                device,
                f"Invalid byte count transferred, expected {esperado} got {len(corpo)}",
            )
            return
        if corpo[0] != report:
            self._desistir(
                device, f"Invalid reportID received, expected {report} got {corpo[0]}"
            )
            return
        if report == _PAREAMENTO:
            device.mac = bytes(corpo[1:7])
            self._pedir(device, _FIRMWARE)
        elif report == _FIRMWARE:
            assert device.mac is not None
            if device.mac in self.lista:
                recusa = f"Duplicate device found for MAC address {mac_impresso(device.mac)}."
                self.recusas.append(recusa)
                device.recusado = True
                self._desistir(device, recusa)
                self.diario.append(f"{device.nome}: probe failed with error -17")
                return
            self.lista[device.mac] = fd
            device.na_lista = True
            self._pedir(device, _CALIBRACAO)

    def _destruir(self, fd: int, device: _Device) -> None:
        if device.na_lista and device.mac is not None and self.lista.get(device.mac) == fd:
            del self.lista[device.mac]
        device.na_lista = False
        device.criado = False
        device.fila.clear()


    def macs_na_lista(self) -> list[str]:
        return sorted(mac_impresso(m) for m, dono in self.lista.items() if dono is not None)

    def instalar(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            uhid_gamepad, "_MACS_DOS_VPADS_VIVOS", uhid_gamepad._MacsDosVpadsVivos()
        )
        monkeypatch.setattr(uhid_gamepad, "os", _OsDoKernel(self))
        monkeypatch.setattr(
            uinput_gamepad.UinputGamepad,
            "_create_device",
            lambda _self, *, with_ff: _UinputDeMentira(),
        )


class _OsDoKernel:
    def __init__(self, kernel: KernelDoHidPlaystation) -> None:
        self._kernel = kernel

    def open(self, caminho: str, _flags: int, *_a: Any, **_k: Any) -> int:
        return self._kernel.abrir(caminho)

    def write(self, fd: int, dados: bytes) -> int:
        return self._kernel.escrever(fd, bytes(dados))

    def read(self, fd: int, tamanho: int) -> bytes:
        return self._kernel.ler(fd, tamanho)

    def close(self, fd: int) -> None:
        self._kernel.fechar(fd)

    def set_blocking(self, fd: int, _bloqueante: bool) -> None:
        self._kernel._device(fd)

    def access(self, caminho: str, modo: int) -> bool:
        return True if caminho == UHID_NODE else os.access(caminho, modo)

    def __getattr__(self, nome: str) -> Any:
        return getattr(os, nome)


class _UinputDeMentira:
    def write(self, *_a: Any) -> None:
        pass

    def syn(self) -> None:
        pass

    def close(self) -> None:
        pass

    def read_one(self) -> None:
        return None


FISICOS_DOS_ENSAIOS = tuple(f"aa:bb:cc:00:00:0{n}" for n in range(1, 6))


@contextmanager
def kernel_de_mentira(monkeypatch: pytest.MonkeyPatch) -> Iterator[KernelDoHidPlaystation]:
    k = KernelDoHidPlaystation(fisicos=FISICOS_DOS_ENSAIOS)
    k.instalar(monkeypatch)
    yield k


@pytest.fixture
def kernel(monkeypatch: pytest.MonkeyPatch) -> Iterator[KernelDoHidPlaystation]:
    with kernel_de_mentira(monkeypatch) as k:
        yield k


P1, P2, P3, P4 = (f"aabbcc00000{n}" for n in range(1, 5))


def nascer(identity: str | None, player: int) -> Any:
    from hefesto_dualsense4unix.integrations.virtual_pad import make_virtual_pad

    return make_virtual_pad("dualsense", identity=identity, player=player, allow_uhid=True)


