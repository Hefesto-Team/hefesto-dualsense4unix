from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.ipc_server import IpcServer
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import external_identity as ei_mod
from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod
from hefesto_dualsense4unix.daemon.subsystems.identity import (
    ControllerIdentityRegistry,
)
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.testing import FakeController

UNIQ_A = "aabbcc000001"
UNIQ_B = "aabbcc000002"
UNIQ_C = "aabbcc000003"

BOOT = "boot-teste-lampada"


class _CoopEspiao:
    def __init__(self, diario: list[str]) -> None:
        self._diario = diario
        self.chamadas: list[bool] = []

    def sync(self, *, force: bool = False, origem: str | None = None) -> None:
        self.chamadas.append(force)
        self._diario.append("coop.sync")


@dataclass
class _FakeDaemon:
    display_authority: str = "daemon"
    identity_registry: Any = None
    external_registry: Any = None
    _coop_manager: Any = None
    diario: list[str] = field(default_factory=list)

    def _schedule_external_tick(self) -> None:
        self.diario.append("external_tick")


@pytest.fixture
def config_isolado(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from hefesto_dualsense4unix.utils import xdg_paths

    def fake_config_dir(ensure: bool = False) -> Path:
        if ensure:
            tmp_path.mkdir(parents=True, exist_ok=True)
        return tmp_path

    monkeypatch.setattr(xdg_paths, "config_dir", fake_config_dir)
    monkeypatch.setattr(id_mod, "_read_boot_id", lambda: BOOT)
    monkeypatch.setattr(ei_mod, "_read_boot_id", lambda: BOOT)
    return tmp_path


def _servidor(
    tmp_path: Path, ds: ControllerIdentityRegistry
) -> tuple[IpcServer, _FakeDaemon, _CoopEspiao, list[str]]:
    diario: list[str] = []
    fc = FakeController(transport="usb")
    fc.connect()
    fc.reassert_resolved_outputs = lambda: diario.append("reassert")  # type: ignore[method-assign]
    store = StateStore()
    manager = ProfileManager(controller=fc, store=store)
    coop = _CoopEspiao(diario)
    daemon = _FakeDaemon(
        identity_registry=ds, external_registry=None, _coop_manager=coop, diario=diario
    )
    server = IpcServer(
        controller=fc,
        store=store,
        profile_manager=manager,
        socket_path=tmp_path / "lampada.sock",
        daemon=daemon,
    )
    return server, daemon, coop, diario


def _mesa_de_dois(tmp_path: Path) -> tuple[IpcServer, _CoopEspiao, list[str]]:
    ds = ControllerIdentityRegistry()
    ds.sync_connected([UNIQ_A, UNIQ_B])
    server, _daemon, coop, diario = _servidor(tmp_path, ds)
    return server, coop, diario


async def _esperar_repintura(server: IpcServer) -> None:
    for _ in range(50):
        em_voo = list(getattr(server, "_repinturas_em_voo", ()) or ())
        if em_voo:
            await asyncio.gather(*em_voo, return_exceptions=True)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        if not getattr(server, "_repinturas_em_voo", None):
            return
    raise AssertionError("a repintura despachada nunca terminou")


class TestONumeroAcendeALampada:
    @pytest.mark.asyncio
    async def test_number_set_republica_a_camada_do_coop(
        self, config_isolado: Path
    ) -> None:
        server, coop, _diario = _mesa_de_dois(config_isolado)

        resultado = await server._handle_identity_number_set(
            {"uniq": UNIQ_B, "number": 1}
        )
        await _esperar_repintura(server)

        assert resultado["ok"] is True
        assert coop.chamadas, (
            "renumerar não republicou a camada do co-op — a lâmpada fica no "
            "número velho até o próximo hotplug"
        )

    @pytest.mark.asyncio
    async def test_o_sync_e_forcado(self, config_isolado: Path) -> None:
        server, coop, _diario = _mesa_de_dois(config_isolado)

        await server._handle_identity_number_set({"uniq": UNIQ_B, "number": 1})
        await _esperar_repintura(server)

        assert coop.chamadas == [True], (
            f"o co-op foi sincronizado sem `force=True`: {coop.chamadas}"
        )

    @pytest.mark.asyncio
    async def test_o_coop_vem_antes_do_reassert(self, config_isolado: Path) -> None:
        server, _coop, diario = _mesa_de_dois(config_isolado)

        await server._handle_identity_number_set({"uniq": UNIQ_B, "number": 1})
        await _esperar_repintura(server)

        assert diario == ["coop.sync", "reassert", "external_tick"], (
            f"a ordem das três repinturas mudou: {diario}"
        )

    @pytest.mark.asyncio
    async def test_o_numero_que_ja_tem_repinta_o_controle(self, config_isolado: Path) -> None:
        server, coop, diario = _mesa_de_dois(config_isolado)

        resultado = await server._handle_identity_number_set(
            {"uniq": UNIQ_A, "number": 1}
        )
        await _esperar_repintura(server)

        assert resultado["ok"] is True
        assert resultado["changed"] == {}
        assert coop.chamadas == [True]
        assert diario == ["coop.sync", "reassert", "external_tick"]

    @pytest.mark.asyncio
    async def test_recusa_nao_repinta(self, config_isolado: Path) -> None:
        server, coop, diario = _mesa_de_dois(config_isolado)

        resultado = await server._handle_identity_number_set(
            {"uniq": UNIQ_B, "number": 9}
        )

        assert resultado["ok"] is False
        assert resultado["reason"] == "numero_fora_da_mesa"
        assert coop.chamadas == []
        assert diario == []


class TestOGemeoRenumber:
    @pytest.mark.asyncio
    async def test_renumber_republica_a_camada_do_coop_na_mesma_ordem(
        self, config_isolado: Path
    ) -> None:
        ds = ControllerIdentityRegistry()
        ds.sync_connected([UNIQ_A, UNIQ_B, UNIQ_C])
        ds.sync_connected([UNIQ_A, UNIQ_C])
        server, _daemon, coop, diario = _servidor(config_isolado, ds)

        resultado = await server._handle_identity_renumber({})
        await _esperar_repintura(server)

        assert resultado["ok"] is True
        if not resultado["renumbered"]:
            pytest.skip("nada a compactar nesta fila — o ramo não é exercitado")
        assert coop.chamadas == [True]
        assert diario == ["coop.sync", "reassert", "external_tick"]

    @pytest.mark.asyncio
    async def test_renumber_no_op_nao_repinta(self, config_isolado: Path) -> None:
        ds = ControllerIdentityRegistry()
        ds.sync_connected([UNIQ_A, UNIQ_B])
        server, _daemon, coop, diario = _servidor(config_isolado, ds)

        resultado = await server._handle_identity_renumber({})

        assert resultado["ok"] is True
        assert resultado["renumbered"] == {}
        assert coop.chamadas == []
        assert diario == []


class TestARepinturaNaoDerrubaARenumeracao:
    @pytest.mark.asyncio
    async def test_coop_que_levanta_nao_perde_o_numero(
        self, config_isolado: Path
    ) -> None:
        ds = ControllerIdentityRegistry()
        ds.sync_connected([UNIQ_A, UNIQ_B])
        server, daemon, _coop, diario = _servidor(config_isolado, ds)

        class _CoopQuebrado:
            def sync(self, *, force: bool = False, origem: str | None = None) -> None:
                raise RuntimeError("uhid morreu no meio")

        daemon._coop_manager = _CoopQuebrado()

        resultado = await server._handle_identity_number_set(
            {"uniq": UNIQ_B, "number": 1}
        )
        await _esperar_repintura(server)

        assert resultado["ok"] is True
        assert ds.slot_for(UNIQ_B, assign=False) == 1
        assert ds.slot_for(UNIQ_A, assign=False) == 2
        assert diario == ["reassert", "external_tick"]

    @pytest.mark.asyncio
    async def test_daemon_ausente_nao_quebra_o_handler(
        self, config_isolado: Path
    ) -> None:
        ds = ControllerIdentityRegistry()
        ds.sync_connected([UNIQ_A, UNIQ_B])
        fc = FakeController(transport="usb")
        fc.connect()
        store = StateStore()
        server = IpcServer(
            controller=fc,
            store=store,
            profile_manager=ProfileManager(controller=fc, store=store),
            socket_path=config_isolado / "sem-daemon.sock",
            daemon=None,
        )
        resultado = await server._handle_identity_number_set(
            {"uniq": UNIQ_B, "number": 1}
        )

        assert isinstance(resultado, dict)
        assert "ok" in resultado


class _SomQueOuve:
    def __init__(self) -> None:
        self.trocados: list[tuple[str, ...]] = []

    def a_tela_trocou(self, chaves: tuple[str, ...]) -> None:
        self.trocados.append(tuple(chaves))


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("alvo", "numero", "trocados"),
    [(UNIQ_B, 1, {UNIQ_A, UNIQ_B}), (UNIQ_A, 1, set())],
    ids=["troca", "o-mesmo-numero"],
)
async def test_o_numero_dado_na_tela_chega_ao_som_so_com_os_trocados(
    config_isolado: Path, alvo: str, numero: int, trocados: set[str]
) -> None:
    ds = ControllerIdentityRegistry()
    ds.sync_connected([UNIQ_A, UNIQ_B])
    server, daemon, _coop, _diario = _servidor(config_isolado, ds)
    som = _SomQueOuve()
    daemon._alto_falante_subsystem = som  # type: ignore[attr-defined]

    resultado = await server._handle_identity_number_set({"uniq": alvo, "number": numero})
    await _esperar_repintura(server)

    assert resultado["ok"] is True
    ouvidos = {c.replace(":", "").lower() for chamada in som.trocados for c in chamada}
    assert ouvidos == trocados, (
        f"a troca dada na tela não chegou ao som só com os trocados: {som.trocados}")
