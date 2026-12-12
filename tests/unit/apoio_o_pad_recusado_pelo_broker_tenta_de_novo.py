from __future__ import annotations

import contextlib
import socket
import threading
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import hidraw_broker_client as hbc
from hefesto_dualsense4unix.integrations import pad_usb
from hefesto_dualsense4unix.integrations.hidraw_broker_client import SOCKET_PATH_ENV
from tests.unit.test_o_pad_nasce_no_mesmo_usb_do_som import (
    EnsaioDoGadget,
    _EspiaoDoDiario,
)

MESA_MISTA = {
    1: ("aa:bb:cc:00:00:11", "usb"),
    2: ("aa:bb:cc:00:00:22", "bt"),
    3: ("aa:bb:cc:00:00:33", "usb"),
    4: ("aa:bb:cc:00:00:44", "bt"),
}


class BrokerAntesDoLogin:
    def __init__(self, caminho: Path, modo: str) -> None:
        self.caminho = caminho
        self.modo = modo
        self.conexoes = 0
        self._pare = threading.Event()
        self._sock: socket.socket | None = None
        self._fio: threading.Thread | None = None
        self._presas: list[socket.socket] = []
        if modo == "broker_ausente":
            return
        self._sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self._sock.bind(str(caminho))
        self._sock.listen(8)
        self._sock.settimeout(0.05)
        self._fio = threading.Thread(target=self._atender, daemon=True)
        self._fio.start()

    def _atender(self) -> None:
        assert self._sock is not None
        while not self._pare.is_set():
            try:
                conn, _ = self._sock.accept()
            except (TimeoutError, OSError):
                continue
            self.conexoes += 1
            if self.modo == "travado":
                self._presas.append(conn)
                continue
            with conn:
                if self.modo == "atende":
                    conn.settimeout(2.0)
                    with contextlib.suppress(OSError):
                        conn.recv(65536)
                        conn.sendall(b'{"ok": true}\n')
                if self.modo == "sem_sessao_ativa":
                    conn.settimeout(2.0)
                    with contextlib.suppress(OSError):
                        conn.recv(65536)
                        conn.sendall(b'{"ok": false, "cmd": "pad_usb_montar", '
                                     b'"error": "sem_sessao_ativa"}\n')

    def fechar(self) -> None:
        self._pare.set()
        if self._fio is not None:
            self._fio.join(timeout=2.0)
        for conn in self._presas:
            conn.close()
        if self._sock is not None:
            self._sock.close()


class Mesa:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, modo: str) -> None:
        self.b = EnsaioDoGadget(monkeypatch, tmp_path)
        self.ug = self.b.ug
        self.relogio = [100.0]
        self.sessao_aberta = False
        self.pedidos_ao_broker = 0
        self.enumerados: dict[str, tuple[str, str]] = {}
        self.broker = BrokerAntesDoLogin(tmp_path / "broker.sock", modo)
        monkeypatch.setenv(SOCKET_PATH_ENV, str(self.broker.caminho))
        monkeypatch.setattr(self.ug, "HIDRAW_DO_GADGET", self.enumerados.get)
        monkeypatch.setattr(self.ug, "QUIRK_DO_PAR", lambda _par: False)
        monkeypatch.setattr(self.ug, "_RECUSAS_DO_BROKER", {}, raising=False)
        monkeypatch.setattr(self.ug, "_CLIENTES_RECUSADOS", {}, raising=False)
        monkeypatch.setattr(pad_usb, "_SEM_PORTA", {})
        do_gadget = self.ug.PEDIR_O_PAD_USB
        de_verdade = self.ug._pedir_ao_broker

        def pedir(serial: str, descritor: bytes, identidade: str, par: tuple[int, int]) -> Any:
            if self.sessao_aberta:
                return do_gadget(serial, descritor, identidade, par)
            self.pedidos_ao_broker += 1
            return de_verdade(serial, descritor, identidade, par)

        monkeypatch.setattr(self.ug, "PEDIR_O_PAD_USB", pedir)
        self.espiao = _EspiaoDoDiario(self.ug.logger)
        monkeypatch.setattr(self.ug, "logger", self.espiao)
        self.espiao_do_cliente = _EspiaoDoDiario(hbc.logger)
        monkeypatch.setattr(hbc, "logger", self.espiao_do_cliente)
        self.pads: list[Any] = []
        self.pedidos_vistos: list[Any] = []

    def pad(self, jogador: int) -> Any:
        identidade, _transporte = MESA_MISTA[jogador]
        pad = self.b.pad(player=jogador, identity=identidade,
                         time_fn=lambda: self.relogio[0])
        self.pads.append(pad)
        return pad

    def serial(self, pad: Any) -> str:
        return str(pad_usb.serial_do_pad(pad.mac, pad.player))

    def passar(self, segundos: float, pads: list[Any], *, assentar: bool = True) -> None:
        self.relogio[0] += segundos
        for pad in pads:
            pad.pump_ff()
            pedido = getattr(pad, "_pedido_ao_broker", None)
            if pedido is not None and pedido not in self.pedidos_vistos:
                self.pedidos_vistos.append(pedido)
        if assentar and self.esperar_os_pedidos(pads):
            for pad in pads:
                pad.pump_ff()

    def esperar_os_pedidos(self, pads: list[Any], segundos: float = 5.0) -> bool:
        em_voo = [p for p in (getattr(pad, "_pedido_ao_broker", None) for pad in pads) if p]
        for pedido in em_voo:
            assert pedido.esperar(segundos), "o pedido ao broker não voltou"
        return bool(em_voo)

    def eventos(self, nome: str) -> int:
        return sum(1 for _nivel, evento in self.espiao.eventos if evento == nome)

    def linhas_do_cliente(self) -> int:
        return sum(1 for nivel, evento in self.espiao_do_cliente.eventos
                   if nivel == "info" and evento in ("hidraw_broker_lease_open",
                                                     "hidraw_broker_unavailable"))


TETO_DO_TIQUE_S = 0.05


