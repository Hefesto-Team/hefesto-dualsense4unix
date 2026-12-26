from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.integrations import pad_usb, uhid_gamepad
from hefesto_dualsense4unix.integrations.hidraw_broker_client import HidrawBrokerClient

JOGADORES = (1, 2, 3, 4)


class Gravador:
    def __init__(self) -> None:
        self.pedidos: list[dict[str, Any]] = []

    def responder(self, payload: dict[str, Any]) -> tuple[dict[str, Any], list[int]]:
        self.pedidos.append(dict(payload))
        return {"ok": False, "cmd": payload.get("cmd"), "error": "reject_bad_product"}, []


@pytest.fixture
def gravador(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Gravador:
    g = Gravador()
    monkeypatch.setattr(HidrawBrokerClient, "_request_with_fds",
                        lambda _cliente, payload: g.responder(payload))
    monkeypatch.setattr(uhid_gamepad, "PEDIR_O_PAD_USB", uhid_gamepad._pedir_ao_broker)
    monkeypatch.setattr(uhid_gamepad, "CONTRATO_QUE_FALTA", lambda **_kw: [])
    monkeypatch.setattr(uhid_gamepad, "QUIRK_DO_PAR", lambda _par: False)
    monkeypatch.setattr(pad_usb, "medir_a_marca_do_f_hid", lambda *_a: True)
    monkeypatch.setattr(pad_usb, "_MARCAS_QUE_FALTAM", [()])
    monkeypatch.setattr(uhid_gamepad, "_GADGETS_ESTACIONADOS",
                        uhid_gamepad._GadgetsEstacionados())
    uhid_falso = tmp_path / "uhid-de-mentira"
    uhid_falso.write_bytes(b"")
    monkeypatch.setattr(uhid_gamepad, "UHID_NODE", str(uhid_falso))
    return g


