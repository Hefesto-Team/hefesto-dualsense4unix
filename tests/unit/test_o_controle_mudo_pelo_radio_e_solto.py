from __future__ import annotations

import threading
import time
from typing import Any, cast

import pytest
import structlog
from pydualsense.enums import ConnectionType

from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
from hefesto_dualsense4unix.daemon.subsystems import conexoes
from hefesto_dualsense4unix.daemon.subsystems.conexoes import ConexoesSubsystem
from hefesto_dualsense4unix.integrations.conexao_zumbi import (
    SEGUNDOS_PARA_MUDO,
    LinkDeRadio,
    PontePrivilegiada,
    VigiaDeZumbis,
)

MACS = [f"aa:bb:cc:00:00:{n:02x}" for n in range(1, 5)]
LINKS = [
    LinkDeRadio(hci=f"hci{n % 2}", adaptador=f"02:fe:00:00:00:{n % 2:02x}", controle=mac)
    for n, mac in enumerate(MACS)
]


class Ponte:
    def __init__(self) -> None:
        self.soltos: list[str] = []

    def desconectar(self, link: LinkDeRadio) -> tuple[bool, str]:
        self.soltos.append(link.controle)
        return True, ""


class Handle:
    def __init__(self, mudo_ha: float | None, *, con: Any = ConnectionType.BT) -> None:
        self._leitura_vazia_desde = None if mudo_ha is None else time.monotonic() - mudo_ha
        self.ds_thread = True
        self.connected = True
        self.conType = con


def _mesa(ponte: Ponte, handles: dict[str, Handle], monkeypatch: Any) -> ConexoesSubsystem:
    backend = PyDualSenseController.__new__(PyDualSenseController)
    backend._io_lock = threading.RLock()
    backend._handles = cast(Any, handles)
    monkeypatch.setattr(conexoes, "_gravar_o_diario", lambda _veredito: True)
    subsystem = ConexoesSubsystem(
        vigia=VigiaDeZumbis(ponte=cast(PontePrivilegiada, ponte)),
        olhador=lambda: (list(LINKS), set(MACS), {("hci0", MACS[0])}, []),
    )
    subsystem._mudos = backend.mudos_pelo_radio
    return subsystem


def test_so_o_controle_calado_ha_um_minuto_pelo_radio_e_solto(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ponte = Ponte()
    handles = {
        MACS[0]: Handle(None),
        MACS[1]: Handle(SEGUNDOS_PARA_MUDO + 5),
        MACS[2]: Handle(SEGUNDOS_PARA_MUDO / 3),
        MACS[3]: Handle(SEGUNDOS_PARA_MUDO + 5, con=ConnectionType.USB),
    }
    subsystem = _mesa(ponte, handles, monkeypatch)
    with structlog.testing.capture_logs() as registros:
        subsystem.uma_volta(100.0)
    assert ponte.soltos == [MACS[1]]
    assert [r["event"] for r in registros if r["log_level"] == "warning"] == [
        "controle_mudo_solto"
    ]


def test_o_que_volta_mudo_nao_vira_laco_de_reconexao(monkeypatch: pytest.MonkeyPatch) -> None:
    ponte = Ponte()
    subsystem = _mesa(ponte, {MACS[0]: Handle(SEGUNDOS_PARA_MUDO + 5)}, monkeypatch)
    for volta in range(10):
        subsystem.uma_volta(100.0 + volta * 5.0)
    assert ponte.soltos == [MACS[0]]
    subsystem.uma_volta(100.0 + 601.0)
    assert ponte.soltos == [MACS[0], MACS[0]]


@pytest.mark.asyncio
async def test_o_servico_entrega_ao_vigia_quem_esta_mudo() -> None:
    class Controle:
        def mudos_pelo_radio(self) -> dict[str, float]:
            return {MACS[0].replace(":", ""): SEGUNDOS_PARA_MUDO}

    class Contexto:
        controller = Controle()

    ponte = Ponte()
    subsystem = ConexoesSubsystem(
        vigia=VigiaDeZumbis(ponte=cast(PontePrivilegiada, ponte)),
        olhador=lambda: (list(LINKS), set(MACS), {("hci0", MACS[0])}, []),
        intervalo_s=0.05,
    )
    await subsystem.start(cast(Any, Contexto()))
    prazo = time.monotonic() + 5.0
    while not ponte.soltos and time.monotonic() < prazo:
        time.sleep(0.02)
    await subsystem.stop()
    assert ponte.soltos == [MACS[0]]
