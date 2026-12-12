from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import external_identity as ei_mod
from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod
from hefesto_dualsense4unix.daemon.subsystems.external_identity import (
    ExternalIdentityRegistry,
)
from hefesto_dualsense4unix.daemon.subsystems.identity import (
    ControllerIdentityRegistry,
)
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.testing import FakeController

UNIQ_BRANCO = "aabbcc000001"
UNIQ_ROXO = "aabbcc000002"
MAC_8BITDO = "aabbcc0000fe"

BOOT = "boot-teste-r15"


@pytest.fixture
def isolated_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from hefesto_dualsense4unix.utils import xdg_paths

    def fake_config_dir(ensure: bool = False) -> Path:
        if ensure:
            tmp_path.mkdir(parents=True, exist_ok=True)
        return tmp_path

    monkeypatch.setattr(xdg_paths, "config_dir", fake_config_dir)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: BOOT)
    monkeypatch.setattr(ei_mod, "_read_boot_id", lambda: BOOT)
    return tmp_path


class _FakeDaemon:
    def __init__(self, ds: Any, ext: Any) -> None:
        self.display_authority = "daemon"
        self.identity_registry = ds
        self.external_registry = ext


def _server(tmp_path: Path, ds: Any, ext: Any) -> IpcServer:
    fc = FakeController(transport="usb")
    fc.connect()
    store = StateStore()
    store.update_controller_state(
        ControllerState(
            battery_pct=100, l2_raw=0, r2_raw=0, connected=True, transport="usb"
        )
    )
    return IpcServer(
        controller=fc,
        store=store,
        profile_manager=ProfileManager(controller=fc, store=store),
        socket_path=tmp_path / "r15.sock",
        daemon=_FakeDaemon(ds, ext),
    )


class TestRenumerarNaoPresoNaReservaOffline:
    @pytest.mark.asyncio
    async def test_conectados_descem_para_1_a_n_e_reserva_vai_para_o_fim(
        self, isolated_config: Path
    ) -> None:
        ds = ControllerIdentityRegistry()
        ds._ordem[UNIQ_BRANCO] = 2
        ds._ordem[UNIQ_ROXO] = 3
        ds.sync_connected({UNIQ_BRANCO, UNIQ_ROXO})

        ext = ExternalIdentityRegistry()
        ext._ordem[MAC_8BITDO] = 1
        ext.sync_connected([])

        server = _server(isolated_config, ds, ext)
        resultado = await server._handle_identity_renumber({})

        assert resultado["ok"] is True
        assert ds.snapshot() == {UNIQ_BRANCO: 1, UNIQ_ROXO: 2}
        assert ext.snapshot() == {MAC_8BITDO: 3}
        assert resultado["renumbered"] == {
            UNIQ_BRANCO: 1,
            UNIQ_ROXO: 2,
            MAC_8BITDO: 3,
        }

    @pytest.mark.asyncio
    async def test_ja_compacto_responde_vazio(self, isolated_config: Path) -> None:
        ds = ControllerIdentityRegistry()
        ds.slot_for(UNIQ_BRANCO)
        ds.slot_for(UNIQ_ROXO)
        ds.sync_connected({UNIQ_BRANCO, UNIQ_ROXO})

        server = _server(isolated_config, ds, ExternalIdentityRegistry())
        resultado = await server._handle_identity_renumber({})
        assert resultado == {"ok": True, "renumbered": {}}

    @pytest.mark.asyncio
    async def test_registro_sem_snapshot_connected_degrada(
        self, isolated_config: Path
    ) -> None:

        class _RegistroAntigo:
            def __init__(self) -> None:
                self.mapa = {MAC_8BITDO: 4}

            def snapshot(self) -> dict[str, int]:
                return dict(self.mapa)

            def compact(self, mapping: dict[str, int]) -> None:
                self.mapa.update(mapping)

        antigo = _RegistroAntigo()
        server = _server(isolated_config, None, antigo)
        resultado = await server._handle_identity_renumber({})
        assert resultado == {"ok": True, "renumbered": {MAC_8BITDO: 1}}
        assert antigo.mapa == {MAC_8BITDO: 1}


class TestSnapshotConnected:
    def test_dualsense_e_externos_expoem_os_conectados(
        self, isolated_config: Path
    ) -> None:
        ds = ControllerIdentityRegistry()
        ds.slot_for(UNIQ_BRANCO)
        ds.slot_for(UNIQ_ROXO)
        ds.sync_connected({UNIQ_BRANCO})
        assert ds.snapshot_connected() == {UNIQ_BRANCO}
        assert set(ds.snapshot()) == {UNIQ_BRANCO, UNIQ_ROXO}

        ext = ExternalIdentityRegistry()
        ext.slot_for(MAC_8BITDO, reserve=2)
        ext.sync_connected([MAC_8BITDO])
        assert ext.snapshot_connected() == {MAC_8BITDO}
        ext.sync_connected([])
        assert ext.snapshot_connected() == set()
        assert ext.snapshot() == {MAC_8BITDO: 3}


class TestNumeracaoGlobalComAutoDesligado:
    def test_dualsense_ganha_slot_com_a_cor_desligada(
        self, isolated_config: Path
    ) -> None:
        ds = ControllerIdentityRegistry()
        ds.configure(enabled=False)
        provider = id_mod.make_auto_output_provider(ds)
        ext = ExternalIdentityRegistry()
        ds.set_external_reserve_provider(lambda: set(ext.snapshot().values()))

        provider(UNIQ_BRANCO)
        provider(UNIQ_ROXO)
        piso = max(ds.snapshot().values())
        assert piso == 2
        assert ext.slot_for(MAC_8BITDO, reserve=piso) == 3
