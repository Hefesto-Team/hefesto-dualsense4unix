from __future__ import annotations

import fcntl
import os
import socket
import struct
from dataclasses import dataclass

_RAIZ_HIDRAW = "/sys/class/hidraw"
_RAIZ_BLUETOOTH = "/sys/class/bluetooth"

_HCIGETDEVINFO = 0x800448D3
_HCIGETCONNINFO = 0x800448D5
_TAMANHO_DO_ADAPTADOR = 96
_BDADDR_DO_ADAPTADOR = slice(10, 16)
_ACL_RECEBIDOS = 72
_ELO_ACL = 1

_HCI_FILTER = 2
_PACOTE_DE_COMANDO = 1
_PACOTE_DE_EVENTO = 4
_COMANDO_COMPLETO = 0x0E
_LER_O_SINAL = (0x05 << 10) | 0x0005
ESPERA_DO_SINAL_S = 0.04


@dataclass(frozen=True)
class Pulso:
    recebidos: int | None = None
    sinal: int | None = None


SEM_PULSO = Pulso()


def _octetos(endereco: str) -> bytes | None:
    try:
        cru = bytes.fromhex(endereco.strip().replace(":", ""))
    except ValueError:
        return None
    return cru[::-1] if len(cru) == 6 else None


def _pontas_do_no(no: str) -> tuple[bytes, bytes] | None:
    campos: dict[str, str] = {}
    caminho = os.path.join(_RAIZ_HIDRAW, os.path.basename(no), "device", "uevent")
    try:
        with open(caminho, encoding="utf-8", errors="replace") as arquivo:
            for linha in arquivo:
                chave, _, valor = linha.partition("=")
                campos[chave] = valor
    except OSError:
        return None
    adaptador = _octetos(campos.get("HID_PHYS", ""))
    controle = _octetos(campos.get("HID_UNIQ", ""))
    return None if adaptador is None or controle is None else (adaptador, controle)


def _recebidos_do_adaptador(tomada: socket.socket, adaptador: bytes) -> tuple[int, int] | None:
    for nome in sorted(os.listdir(_RAIZ_BLUETOOTH)):
        if not nome.startswith("hci") or not nome[3:].isdigit():
            continue
        ficha = bytearray(struct.pack("<H", int(nome[3:])) + bytes(_TAMANHO_DO_ADAPTADOR - 2))
        fcntl.ioctl(tomada.fileno(), _HCIGETDEVINFO, ficha)
        if bytes(ficha[_BDADDR_DO_ADAPTADOR]) == adaptador:
            return int(nome[3:]), struct.unpack_from("<I", ficha, _ACL_RECEBIDOS)[0]
    return None


def _sinal_do_elo(tomada: socket.socket, indice: int, controle: bytes) -> int | None:
    tomada.bind((indice,))
    ficha = bytearray(controle + bytes([_ELO_ACL]) + bytes(25))
    fcntl.ioctl(tomada.fileno(), _HCIGETCONNINFO, ficha)
    elo = struct.unpack_from("<H", ficha, 8)[0]
    tomada.setsockopt(
        socket.SOL_HCI, _HCI_FILTER,
        struct.pack("<IIIH2x", 1 << _PACOTE_DE_EVENTO, 1 << _COMANDO_COMPLETO, 0, _LER_O_SINAL))
    tomada.settimeout(ESPERA_DO_SINAL_S)
    tomada.send(struct.pack("<BHBH", _PACOTE_DE_COMANDO, _LER_O_SINAL, 2, elo))
    resposta = tomada.recv(64)
    if len(resposta) < 10 or resposta[6] != 0:
        return None
    return int(struct.unpack_from("<b", resposta, 9)[0])


def pulso_do_radio(no: str, *, com_sinal: bool = False) -> Pulso:
    pontas = _pontas_do_no(no)
    if pontas is None:
        return SEM_PULSO
    recebidos: int | None = None
    try:
        with socket.socket(socket.AF_BLUETOOTH, socket.SOCK_RAW, socket.BTPROTO_HCI) as tomada:
            achado = _recebidos_do_adaptador(tomada, pontas[0])
            if achado is None:
                return SEM_PULSO
            indice, recebidos = achado
            sinal = _sinal_do_elo(tomada, indice, pontas[1]) if com_sinal else None
    except (OSError, AttributeError):
        return Pulso(recebidos=recebidos)
    return Pulso(recebidos=recebidos, sinal=sinal)


__all__ = ["SEM_PULSO", "Pulso", "pulso_do_radio"]
