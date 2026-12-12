#!/usr/bin/env python3

from __future__ import annotations

import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime

_AQUI = os.path.dirname(os.path.abspath(__file__))
if _AQUI not in sys.path:
    sys.path.insert(0, _AQUI)

from comum import (
    CABO,
    RADIO,
    Aparelho,
    abrir_no_hidraw,
    descobrir_aparelhos,
    fisicos,
)
from hefesto_dualsense4unix.core.ds_output_report import (
    BT_REPORT_LEN,
    COMMON_LEN,
    USB_REPORT_LEN,
    build_bt_report,
    build_usb_report,
)

COLUNAS_DO_CADERNO = (
    "id",
    "linha_id",
    "transporte",
    "degrau",
    "ponte",
    "quando",
    "suspeito",
    "presente",
    "resultado",
    "resultado_da_feature",
    "observado_por",
    "fonte",
    "nota",
    "linha_id_v1",
)


def mascarar(mac: str) -> str:
    from hefesto_dualsense4unix.core.formas_do_endereco import mascarar as pelo_dono

    return pelo_dono(mac)


def alvos_da_mesa() -> list[Aparelho]:
    return fisicos(descobrir_aparelhos())


def escolher_alvo(aparelhos: list[Aparelho], chave: str) -> Aparelho | None:
    chave = (chave or "").strip().lower()
    for a in aparelhos:
        if chave in (a.mac.lower(), mascarar(a.mac).lower(), a.hidraw.lower()):
            return a
    return None


def common_vazio() -> bytearray:
    return bytearray(COMMON_LEN)


def report_para(transporte: str, common: bytes | bytearray, seq: int = 0) -> bytes:
    if transporte == CABO:
        return bytes(build_usb_report(common))
    if transporte == RADIO:
        return bytes(build_bt_report(common, seq=seq))
    raise ValueError(f"transporte sem report de saída conhecido: {transporte!r}")


def tamanho_esperado(transporte: str) -> int:
    return USB_REPORT_LEN if transporte == CABO else BT_REPORT_LEN


@dataclass
class Escritor:
    alvo: Aparelho
    escritas: int = 0
    bytes_no_fio: int = 0
    _seq: int = 0
    _no: object = field(default=None, repr=False)

    def abrir(self) -> str:
        self._no = abrir_no_hidraw(self.alvo.caminho_hidraw, escrita=True)
        return getattr(self._no, "linha_de_relatorio", "porta: broker")

    def escrever(self, common: bytes | bytearray) -> int:
        if self._no is None:
            raise RuntimeError("Escritor.abrir() antes de escrever")
        self._seq = (self._seq + 1) & 0x0F
        pacote = report_para(self.alvo.transporte, common, self._seq)
        escritos = os.write(self._no.fd, pacote)
        self.escritas += 1
        self.bytes_no_fio += escritos
        return escritos

    def martelar(self, common: bytes | bytearray, segundos: float, hz: float = 10.0) -> int:
        intervalo = 1.0 / max(hz, 0.1)
        fim = time.monotonic() + max(segundos, 0.0)
        feitas = 0
        while True:
            self.escrever(common)
            feitas += 1
            if time.monotonic() >= fim:
                return feitas
            time.sleep(intervalo)

    def fechar(self) -> None:
        if self._no is not None:
            fechar = getattr(self._no, "fechar", None)
            if callable(fechar):
                fechar()
            self._no = None


def listar(aparelhos: list[Aparelho], *, so_transporte: str | None = None) -> str:
    linhas = []
    for a in aparelhos:
        if so_transporte and a.transporte != so_transporte:
            continue
        linhas.append(f"  {mascarar(a.mac):<20} {a.transporte:<6} {a.caminho_hidraw}")
    if not linhas:
        linhas.append("  nenhum DualSense físico na mesa")
    return "\n".join(linhas)


def linha_do_caderno(**campos: str) -> str:
    campos.setdefault("quando", datetime.now().strftime("%Y-%m-%dT%H:%M:%S"))
    valores = []
    for coluna in COLUNAS_DO_CADERNO:
        v = str(campos.get(coluna, "")).replace('"', "'")
        valores.append(f'"{v}"' if ("," in v or "\n" in v) else v)
    return ",".join(valores)


def perguntar(texto: str) -> str:
    try:
        return input(texto).strip()
    except EOFError:
        return ""
