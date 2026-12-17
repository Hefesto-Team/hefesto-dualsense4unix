from __future__ import annotations

import asyncio
import itertools
import threading
import time
from collections.abc import Callable
from types import MethodType, SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.daemon import lifecycle as lc
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import coop as co
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems import vigia_do_laco as vl
from hefesto_dualsense4unix.daemon.subsystems.vigia_do_laco import PoolQueDizQuem
from hefesto_dualsense4unix.utils import logging_config as lg

_TETO_DO_INTERVALO_S = 0.1


@pytest.fixture(autouse=True)
def _o_laco_sem_a_maquina(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(co.CoopManager, "sync", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_recolher_os_cedidos", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_promote_pending", lambda self: None)
    monkeypatch.setattr(lc, "reconciliar_as_mascaras", lambda daemon: None)
    monkeypatch.setattr(gp, "_reconciliar_launch", lambda d: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    monkeypatch.setattr(lc, "INPUT_GRACE_SEC", 0.0)
    monkeypatch.setattr(lc, "RELOGIOS_LENTOS", ())


class _Dono:
    def __init__(self) -> None:
        self.ouvintes: list[Callable[[], None]] = []

    def ouvir(self, ouvinte: Callable[[], None]) -> Callable[[], None]:
        self.ouvintes.append(ouvinte)
        return lambda: self.ouvintes.remove(ouvinte)

    def tocar(self) -> None:
        fio = threading.Thread(target=lambda: [o() for o in list(self.ouvintes)])
        fio.start()
        fio.join()


class _Pad:
    def forward_analog(self, **_kw: int) -> None: ...
    def forward_buttons(self, _pressed: frozenset[str]) -> None: ...


class _DaemonDeLaco:
    def __init__(self, *, tiques: int, cura_s: float = 0.0) -> None:
        estado = ControllerState(
            battery_pct=80, l2_raw=0, r2_raw=0, connected=True, transport="usb"
        )
        self.curas: list[int] = []
        self._cura_s = cura_s
        self.config = SimpleNamespace(poll_hz=60)
        self.controller: Any = SimpleNamespace(
            is_connected=lambda: True, read_state=lambda: estado,
            heal_evdev_if_stale=self._curar,
        )
        self.store = StateStore()
        self.bus = SimpleNamespace(publish=lambda *_a, **_k: None)
        self._stop_event: asyncio.Event | None = None
        self._input_ready_at = 0.0
        self._external_tick_task: Any = None
        self._steam_jogo_task: Any = None
        self._game_signal_task: Any = None
        self._last_state: Any = None
        self._gamepad_device: Any = _Pad()
        self._mouse_device: Any = None
        self._cursor_do_desktop: Any = None
        self._toque_do_computador = False
        self._keyboard_device: Any = None
        self._touchpad_reader: Any = None
        self._hotkey_manager: Any = None
        self._paused = False
        self._native_mode = False
        self._emulation_suppressed = False
        self._emu_calada_motivo: Any = None
        self._executor = PoolQueDizQuem(max_workers=2)
        self._tick_executor: Any = None
        self._coop_manager = co.CoopManager.__new__(co.CoopManager)
        self._coop_manager._players = {}
        self._coop_manager._daemon = self  # type: ignore[assignment]
        self._poll_loop = Daemon._poll_loop.__get__(self)
        self._run_blocking = MethodType(Daemon._run_blocking, self)
        self._run_tick_blocking = MethodType(Daemon._run_tick_blocking, self)
        self._evdev_buttons_once: Callable[[], frozenset[str]] = frozenset
        self._restantes = tiques
        self.numero_do_tique = 0
        self.no_tique: dict[int, Callable[[], None]] = {}
        self.despachos: list[float] = []
        self.voltas: list[float] = []
        self.fio_do_laco = 0

    def _curar(self) -> bool:
        self.curas.append(threading.get_ident())
        time.sleep(self._cura_s)
        return False

    def _is_stopping(self) -> bool:
        self.voltas.append(time.perf_counter())
        self.numero_do_tique += 1
        acao = self.no_tique.get(self.numero_do_tique)
        if acao is not None:
            acao()
        self._restantes -= 1
        return self._restantes < 0

    def _dispatch_gamepad_emulation(self, *_a: Any) -> None:
        self.despachos.append(time.perf_counter())

    def _reassert_rumble(self, _agora: float) -> None: ...
    def _sync_identity_registry(self, **_k: object) -> None: ...
    def _seguir_a_carta(self, **_k: object) -> None: ...
    def aplicar_gamepad_para_multiplos_controles(self, **_k: object) -> None: ...
    def _amostrar_bateria(self, **_k: object) -> None: ...
    def _schedule_external_tick(self, **_k: object) -> None: ...
    def _schedule_steam_jogo_tick(self, **_k: object) -> None: ...
    def _reconciliar_exposicao_do_modo_nativo(self, **_k: object) -> None: ...
    def _drenar_modo_pendente(self, **_k: object) -> None: ...
    def _jogo_no_controle_do_desktop(self) -> None:
        return None

    def seguir_o_foco_no_toque(self) -> bool:
        return False

    def seguir_o_foco_na_supressao(self) -> str:
        return lc.SEGUIU_SEM_OPINIAO

    def _calar_emulacao_de_desktop(self, *_a: Any) -> None: ...
    def _liberar_emulacao_de_desktop(self, *_a: Any) -> None: ...
    def _prime_keyboard_emulation(self, *_a: Any) -> None: ...
    def _dispatch_keyboard_emulation(self, *_a: Any) -> None: ...
    def _dispatch_mouse_emulation(self, *_a: Any) -> None: ...

    def maior_intervalo(self, desde: int = 0) -> float:
        d = self.voltas[desde:]
        return max((b - a for a, b in itertools.pairwise(d)), default=0.0)

    async def rodar(self) -> None:
        self._stop_event = asyncio.Event()
        self.fio_do_laco = threading.get_ident()
        try:
            await self._poll_loop()
        finally:
            self._executor.shutdown(wait=True)
            if self._tick_executor is not None:
                self._tick_executor.shutdown(wait=True)


def _com_dono(monkeypatch: pytest.MonkeyPatch, dono: _Dono | None) -> None:
    monkeypatch.setattr(lc._ode, "dono_armado", lambda: dono)


def test_sem_evento_nao_ha_cura_e_o_evento_cura_fora_do_laco(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dono = _Dono()
    _com_dono(monkeypatch, dono)
    daemon = _DaemonDeLaco(tiques=45, cura_s=0.3)
    curas_antes: list[int] = []
    daemon.no_tique[11] = lambda: curas_antes.extend(daemon.curas)
    daemon.no_tique[12] = dono.tocar
    asyncio.run(daemon.rodar())
    assert curas_antes == [], "a cura rodou sem /dev/input mudar"
    assert len(daemon.curas) == 1, daemon.curas
    assert daemon.curas[0] != daemon.fio_do_laco
    assert daemon.maior_intervalo(desde=10) < _TETO_DO_INTERVALO_S, (
        f"o tique esperou a cura {daemon.maior_intervalo(desde=10) * 1000:.0f} ms"
    )
    assert dono.ouvintes == [], "o laço que parou não soltou o ouvinte"


def test_dois_eventos_durante_a_cura_pedem_so_mais_uma(monkeypatch: pytest.MonkeyPatch) -> None:
    dono = _Dono()
    _com_dono(monkeypatch, dono)
    daemon = _DaemonDeLaco(tiques=45, cura_s=0.2)
    daemon.no_tique[3] = dono.tocar
    daemon.no_tique[5] = dono.tocar
    daemon.no_tique[6] = dono.tocar
    asyncio.run(daemon.rodar())
    assert len(daemon.curas) == 2, daemon.curas


def test_o_trabalho_demorado_sai_com_o_nome_e_a_demora() -> None:
    def demorado() -> None:
        time.sleep(vl.ESPERA_LENTA_S + 0.05)

    def ligeiro() -> None:
        return None

    rotulo = "medida-do-trabalho"
    pool = PoolQueDizQuem(max_workers=1, rotulo=rotulo)
    try:
        pool.submit(ligeiro).result(timeout=5)
        pool.submit(demorado).result(timeout=5)
    finally:
        pool.shutdown(wait=True)
    linhas = [linha for linha in vl._linhas_do_trabalho if linha["pool"] == rotulo]
    assert [linha["trabalho"] for linha in linhas] == [demorado.__qualname__]
    assert linhas[0]["ms"] >= round(vl.ESPERA_LENTA_S * 1000)


def test_o_vigia_escreve_o_trabalho_lento_no_diario() -> None:
    ditas: list[tuple[str, dict[str, Any]]] = []
    vl._linhas_do_pool.clear()
    vl._linhas_do_trabalho.clear()
    vl._linhas_do_trabalho.append({"ms": 350, "trabalho": "ler", "pool": vl.POOL_DE_FUNDO})
    vigia = vl.VigiaDoLaco(avisar=lambda evento, **campos: ditas.append((evento, campos)))
    vigia._dizer_o_pool()
    assert ditas == [("trabalho_lento", {"ms": 350, "trabalho": "ler", "pool": vl.POOL_DE_FUNDO})]
    assert not vl._linhas_do_trabalho


def test_o_trabalho_lento_repetido_vira_uma_linha_com_a_conta() -> None:
    assert lg.EVENTOS_AGREGADOS["trabalho_lento"] == ("trabalho", "pool")
    assert "trabalho_lento" in lg.EVENTOS_COM_MEDIDA
