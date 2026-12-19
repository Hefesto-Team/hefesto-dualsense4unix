from __future__ import annotations

import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import pad_usb

IDENTIDADE = "aa:bb:cc:00:00:11"


INTERFACE_DO_GADGET = "/devices/platform/vhci_hcd.0/usb3/3-1/3-1:1.0"


class ClienteDeMentira:
    def __init__(self, atraso_s: float = 0.0) -> None:
        self.desmontados: list[str] = []
        self.fechado = False
        self.atraso_s = atraso_s

    def desmontar_pad_usb(self, gadget: str) -> bool:
        time.sleep(self.atraso_s)
        self.desmontados.append(gadget)
        return True

    def close(self) -> None:
        self.fechado = True


class EnsaioDoGadget:
    def __init__(self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
        import socket

        from hefesto_dualsense4unix.integrations import uhid_gamepad

        self.ug = uhid_gamepad
        self.pedidos: list[tuple[str, bytes, str]] = []
        self.pares: list[tuple[int, int]] = []
        self.clientes: list[ClienteDeMentira] = []
        self.guardadas: dict[int, bytes] = {}
        self.enumerado: tuple[str, str] | None = None
        self.jogo_aberto = False
        self.aparelho_presente = False
        self.falta: list[str] = []
        self.jogo: socket.socket | None = None
        self.ioctl_erro: int | None = None
        self.atraso_da_descida_s = 0.0

        def pedir(serial: str, descritor: bytes, identidade: str, par: tuple[int, int]) -> Any:
            self.pedidos.append((serial, descritor, identidade))
            self.pares.append(par)
            nosso, jogo = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
            jogo.settimeout(2.0)
            self.jogo = jogo
            os.set_blocking(nosso.fileno(), False)
            cliente = ClienteDeMentira(self.atraso_da_descida_s)
            self.clientes.append(cliente)
            return uhid_gamepad._GadgetDoPad(
                cliente=cliente, fd=nosso.detach(), gadget=f"hefesto-pad-{len(self.pedidos) - 1}",
                serial=serial, identidade=identidade,
            )

        def escrever(fd: int, report_id: int, dados: bytes, **_k: Any) -> None:
            if self.ioctl_erro is not None:
                raise OSError(self.ioctl_erro, "ioctl")
            self.guardadas[report_id] = bytes(dados)

        monkeypatch.setattr(uhid_gamepad, "PEDIR_O_PAD_USB", pedir)
        monkeypatch.setattr(uhid_gamepad, "HIDRAW_DO_GADGET", lambda _s: self.enumerado)
        monkeypatch.setattr(uhid_gamepad, "JOGO_ABERTO", lambda: self.jogo_aberto)
        monkeypatch.setattr(
            uhid_gamepad, "APARELHO_PRESENTE", lambda _i: self.aparelho_presente
        )
        monkeypatch.setattr(uhid_gamepad, "CONTRATO_QUE_FALTA", lambda: list(self.falta))
        monkeypatch.setattr(pad_usb, "escrever_get_report", escrever)
        monkeypatch.setattr(pad_usb, "_INTERFACE_DO_APARELHO", {})
        monkeypatch.setattr(pad_usb, "_CONTRATO_QUE_FALTOU", [])
        monkeypatch.setattr(pad_usb, "_FALHAS_DA_PORTA", {})
        monkeypatch.setattr(uhid_gamepad, "_FILA_DA_ENUMERACAO", set())
        monkeypatch.setattr(
            uhid_gamepad, "_GADGETS_ESTACIONADOS", uhid_gamepad._GadgetsEstacionados()
        )
        uhid_falso = tmp_path / "uhid-de-mentira"
        uhid_falso.write_bytes(b"")
        monkeypatch.setattr(uhid_gamepad, "UHID_NODE", str(uhid_falso))

    def pad(self, **kw: Any) -> Any:
        from hefesto_dualsense4unix.integrations.uhid_blueprint import canonical_blueprint

        kw.setdefault("identity", IDENTIDADE)
        kw.setdefault("player", 1)
        return self.ug.UhidDualSense(blueprint=canonical_blueprint(), **kw)

    def esperar(self, condicao: Callable[[], bool], segundos: float = 3.0) -> bool:
        import time

        fim = time.monotonic() + segundos
        while time.monotonic() < fim:
            if condicao():
                return True
            time.sleep(0.02)
        return condicao()


class _EspiaoDoDiario:
    def __init__(self, real: Any) -> None:
        self.real = real
        self.eventos: list[tuple[str, str]] = []

    def __getattr__(self, nivel: str) -> Callable[..., Any]:
        alvo = getattr(self.real, nivel)

        def anotar(evento: str, *args: Any, **kw: Any) -> Any:
            self.eventos.append((nivel, evento))
            return alvo(evento, *args, **kw)

        return anotar
