from __future__ import annotations

from collections.abc import Iterable

import pytest

from hefesto_dualsense4unix.integrations import pad_usb


def interface_da_porta(n: int) -> str:
    return f"/devices/platform/vhci_hcd.0/usb3/3-{n}/3-{n}:1.0"


def dar_porta(uniq: str, n: int) -> str:
    interface = interface_da_porta(n)
    pad_usb.registrar_gadget(uniq, interface)
    return interface


def dar_portas(uniqs: Iterable[str]) -> dict[str, str]:
    return {u: dar_porta(u, i) for i, u in enumerate(uniqs, start=1)}


class _UmaPortaParaCadaUm(dict[str, str]):
    def get(self, chave: str, default: str | None = None) -> str | None:  # type: ignore[override]
        if not chave:
            return default
        if chave not in self:
            self[chave] = interface_da_porta(len(self) + 1)
        return self[chave]


def todo_pad_tem_porta(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pad_usb, "_INTERFACE_DO_APARELHO", _UmaPortaParaCadaUm())
