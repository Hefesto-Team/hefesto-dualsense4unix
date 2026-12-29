from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from hefesto_dualsense4unix.core.backend_pydualsense import (
    PyDualSenseController,
)
from hefesto_dualsense4unix.daemon.lifecycle import DaemonConfig
from hefesto_dualsense4unix.daemon.subsystems import external_identity as ei_mod
from hefesto_dualsense4unix.daemon.subsystems import identity as id_mod
from hefesto_dualsense4unix.daemon.subsystems.coop import _CHAVE_DO_P1, CoopManager
from hefesto_dualsense4unix.daemon.subsystems.identity import (
    ControllerIdentityRegistry,
    make_auto_output_provider,
)
from hefesto_dualsense4unix.integrations.uhid_gamepad import vpad_mac
from tests.unit.apoio_coop_ensaio_de_queda_do_primario import (
    _FakeHandle,
    _LeitorDeSecundario,
    _LeitorDoPrimario,
    _Mesa,
    _VpadFalso,
)

CHAVES = (
    "AA:BB:CC:00:00:01",
    "AA:BB:CC:00:00:02",
    "AA:BB:CC:00:00:03",
    "AA:BB:CC:00:00:04",
    "AA:BB:CC:00:00:05",
)
UNIQS = tuple(c.replace(":", "").lower() for c in CHAVES)
P1, P2, P3, P4, NOVO = UNIQS
CHAVE_DE = dict(zip(UNIQS, CHAVES, strict=True))

BOOT = "boot-teste-o-jogo-espera-a-carta"

TIQUE = 2.0
_MARCA = "de:"

TRANSPORTES = {
    "usb": ("usb", "usb", "usb", "usb"),
    "bt": ("bt", "bt", "bt", "bt"),
    "mista": ("usb", "bt", "usb", "bt"),
}
MATRIZ = pytest.mark.parametrize(
    ("quantos", "transporte"),
    [(n, t) for n in (2, 3, 4) for t in TRANSPORTES],
    ids=[f"{n}-controles-{t}" for n in (2, 3, 4) for t in TRANSPORTES],
)

_BOOTTIME = time.CLOCK_BOOTTIME
_MONOTONIC = time.CLOCK_MONOTONIC
_CLOCK_GETTIME_REAL = time.clock_gettime


class _MesaDeCinco(_Mesa):
    def _keys_presentes(self) -> list[str]:
        return [CHAVE_DE[u] for u in self.nodes]


class _LeitorDoP1(_LeitorDoPrimario):
    def snapshot(self) -> Any:
        dono = next((u for u, n in self._mesa.nodes.items() if n == self.node), None)
        return SimpleNamespace(
            lx=128,
            ly=128,
            rx=128,
            ry=128,
            l2_raw=0,
            r2_raw=0,
            buttons_pressed=frozenset({_MARCA + dono}) if dono else frozenset(),
        )


class Relogio:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t

    def avancar(self, segundos: float) -> None:
        self.t += segundos


class Kernel:
    def __init__(self) -> None:
        self.acordada = 5000.0
        self.dormiu = 0.0

    def avancar(self, segundos: float) -> None:
        self.acordada += segundos

    def dormir(self, segundos: float) -> None:
        self.dormiu += segundos

    def clock_gettime(self, relogio: int) -> float:
        if relogio == _BOOTTIME:
            return self.acordada + self.dormiu
        if relogio == _MONOTONIC:
            return self.acordada
        return _CLOCK_GETTIME_REAL(relogio)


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


class JogoPorFora:
    def __init__(self, aberto: Callable[[], bool]) -> None:
        self._aberto = aberto
        self._estava_aberto = False
        self.vivos: list[_VpadFalso] = []
        self.lugares: dict[int, _VpadFalso] = {}

    def _acompanhar(self) -> bool:
        aberto = self._aberto()
        if not aberto or not self._estava_aberto:
            self.lugares = dict(enumerate(self.vivos))
        self._estava_aberto = aberto
        return aberto

    def nasceu(self, vpad: _VpadFalso) -> None:
        self._acompanhar()
        self.vivos.append(vpad)
        lugar = 0
        while lugar in self.lugares:
            lugar += 1
        self.lugares[lugar] = vpad
        self._acompanhar()

    def morreu(self, vpad: _VpadFalso) -> None:
        self._acompanhar()
        self.vivos = [v for v in self.vivos if v is not vpad]
        for lugar, quem in list(self.lugares.items()):
            if quem is vpad:
                del self.lugares[lugar]
        self._acompanhar()

    def ve(self) -> tuple[bool, dict[int, _VpadFalso]]:
        return self._acompanhar(), dict(self.lugares)


class _VpadDaMesa(_VpadFalso):
    def __init__(self, player: int, jogo: JogoPorFora) -> None:
        super().__init__(player)
        self._jogo = jogo
        jogo.nasceu(self)

    def stop(self) -> None:
        if self.vivo:
            self._jogo.morreu(self)
        super().stop()


class MesaDoJogo:
    def __init__(
        self,
        monkeypatch: pytest.MonkeyPatch,
        *,
        relogio: Relogio | None,
        tempo: Relogio | Kernel,
        jogo: bool = True,
        coop: bool = True,
    ) -> None:
        self.tempo = tempo
        self.mesa = _MesaDeCinco()
        self.leitor_p1 = _LeitorDoP1(self.mesa)
        self.inst = PyDualSenseController(evdev_reader=self.leitor_p1)  # type: ignore[arg-type]
        if relogio is not None:
            self.inst._relogio = relogio
        self.inst.read_calibration = lambda _uniq=None: None  # type: ignore[assignment]
        self.reg = ControllerIdentityRegistry(clock=relogio)
        self.inst.set_auto_output_provider(make_auto_output_provider(self.reg))
        self.jogo = JogoPorFora(
            lambda: getattr(getattr(self, "daemon", None), "display_authority", None) == "game"
        )
        self.vpad_do_p1 = _VpadDaMesa(1, self.jogo)
        self.vpads: list[_VpadFalso] = [self.vpad_do_p1]
        self.daemon = SimpleNamespace(
            config=DaemonConfig(coop_enabled=coop),
            _gamepad_device=self.vpad_do_p1,
            controller=self.inst,
            _coop_manager=None,
            identity_registry=self.reg,
            display_authority="game" if jogo else "daemon",
            _last_auto_mult=0.7,
            _last_auto_change_at=0.0,
        )
        self.coop = CoopManager(self.daemon)  # type: ignore[arg-type]
        self.daemon._coop_manager = self.coop
        monkeypatch.setattr(_LeitorDeSecundario, "mesa", self.mesa)
        monkeypatch.setattr(
            "hefesto_dualsense4unix.core.evdev_reader.EvdevReader", _LeitorDeSecundario
        )
        monkeypatch.setattr(
            "hefesto_dualsense4unix.core.evdev_reader.discover_dualsense_evdevs",
            self.mesa.como_o_coop_ve,
        )
        monkeypatch.setattr(
            "hefesto_dualsense4unix.core.evdev_reader.InputDirWatch.poll",
            lambda _self: True,
        )
        monkeypatch.setattr(
            "hefesto_dualsense4unix.integrations.virtual_pad.make_virtual_pad",
            self._nascer_vpad,
        )
        monkeypatch.setattr("hefesto_dualsense4unix.core.sysfs_leds.discover", lambda: {})
        monkeypatch.setattr(
            "hefesto_dualsense4unix.core.physical_report_reader.PhysicalReportReader.start",
            lambda _self: None,
        )

    def _nascer_vpad(
        self, _flavor: Any, *, player: int = 1, identity: str | None = None, **_kw: Any
    ) -> _VpadFalso:
        vpad = _VpadDaMesa(player, self.jogo)
        vpad.mac = vpad_mac(identity, player)
        vpad.identidade = identity  # type: ignore[attr-defined]
        self.vpads.append(vpad)
        return vpad


    def connect(self) -> None:
        vistos = self.mesa.como_o_backend_ve()
        por_path = {
            path: uniq
            for (_key, path, _edge), uniq in zip(vistos, self.mesa.nodes, strict=True)
        }
        with patch.object(
            PyDualSenseController, "_enumerate_device_keys", return_value=vistos
        ), patch.object(
            PyDualSenseController,
            "_open_one",
            side_effect=lambda path, *, is_edge: _FakeHandle(
                self.mesa.transporte_de(por_path[path])
            ),
        ):
            self.inst.connect()

    def tique(self, segundos: float = TIQUE) -> None:
        self.tempo.avancar(segundos)
        self.connect()
        self.inst.read_state()
        self.reg.sync_connected(
            [u for u in self.inst.alvos_conectados().values() if isinstance(u, str)]
        )
        self.inst.seguir_a_carta()
        self.coop.sync()
        self.coop.forward_all()
        self.coop.forward_all()
        self.conferir_invariantes()

    def conferir_invariantes(self) -> None:
        assert not self.mesa.ebusy, "; ".join(self.mesa.ebusy)
        if not self.coop._jogo_com_a_autoridade():
            vestidos = [
                ident
                for v in self.vpads
                if v.vivo and (ident := getattr(v, "identidade", None))
            ]
            repetidos = sorted({i for i in vestidos if vestidos.count(i) > 1})
            assert not repetidos, f"um aparelho com dois pads vivos: {repetidos}"
        macs = [v.mac for v in self.vpads if v.vivo]
        assert len(macs) == len(set(macs)), f"dois vpads vivos com o mesmo MAC: {macs}"
        if not self.coop.should_be_active():
            return
        guardada = {
            lugar: (
                self.daemon._gamepad_device
                if chave == _CHAVE_DO_P1
                else getattr(self.coop._players.get(chave), "vpad", None)
            )
            for lugar, chave in self.coop._mesa_do_jogo.items()
        }
        aberto, por_fora = self.jogo.ve()
        if not aberto:
            guardada = dict(enumerate(v for _lugar, v in sorted(guardada.items())))
        assert {lugar: id(v) for lugar, v in guardada.items()} == {
            lugar: id(v) for lugar, v in por_fora.items()
        }, (
            "a mesa que o co-op guarda não é a que o jogo vê: guardada "
            f"{ {lugar: getattr(v, 'identidade', v) for lugar, v in guardada.items()} }, "
            f"por fora { {lugar: getattr(v, 'identidade', v) for lugar, v in por_fora.items()} }"
        )


    def dono_do_vpad_do_p1(self) -> str | None:
        from hefesto_dualsense4unix.daemon.subsystems.poll import evdev_buttons_once

        metades = (
            self.inst.read_state().buttons_pressed,
            evdev_buttons_once(self.daemon),
        )
        donos = {b[len(_MARCA):] for metade in metades for b in metade if b.startswith(_MARCA)}
        assert len(donos) <= 1, f"o vpad do P1 recebe de dois controles: {donos}"
        return next(iter(donos), None)

    def o_jogo_ve(self) -> dict[int, str | None]:
        fora: dict[int, str | None] = {}
        for lugar, vpad in sorted(self.jogo.ve()[1].items()):
            if vpad is self.daemon._gamepad_device:
                fora[lugar + 1] = self.dono_do_vpad_do_p1()
                continue
            dono = next(
                (
                    chave
                    for chave, jogador in self.coop._players.items()
                    if jogador.vpad is vpad and not jogador.cedido_ao_primario
                ),
                None,
            )
            fora[lugar + 1] = dono
        return fora

    def a_tela(self) -> dict[str, int]:
        return self.reg.numeros_da_mesa()

    def vpad_de(self, uniq: str) -> Any:
        jogador = self.coop._players.get(uniq)
        return jogador.vpad if jogador is not None else None

    def o_jogo_segue_a_tela(self) -> None:
        jogo = self.o_jogo_ve()
        for uniq, numero in self.a_tela().items():
            assert jogo.get(numero) == uniq, (
                f"a tela diz {numero} para {uniq}, e o jogador {numero} do jogo é "
                f"{jogo.get(numero)} — o jogo: {jogo}, a tela: {self.a_tela()}"
            )


def montar(
    monkeypatch: pytest.MonkeyPatch,
    quantos: int,
    transporte: str = "mista",
    *,
    relogio: Relogio | None = None,
    tempo: Relogio | Kernel | None = None,
    jogo: bool = True,
    coop: bool = True,
) -> MesaDoJogo:
    if relogio is None and tempo is None:
        relogio = Relogio()
    ensaio = MesaDoJogo(
        monkeypatch,
        relogio=relogio,
        tempo=tempo if tempo is not None else relogio,  # type: ignore[arg-type]
        jogo=jogo,
        coop=coop,
    )
    for uniq, via in zip(UNIQS[:quantos], TRANSPORTES[transporte][:quantos], strict=True):
        ensaio.mesa.sentar(uniq, transporte=via)
    for _ in range(3):
        ensaio.tique()
    assert ensaio.dono_do_vpad_do_p1() == P1
    if coop:
        esperado = {n + 1: UNIQS[n] for n in range(quantos)}
        assert ensaio.o_jogo_ve() == esperado, (
            f"o ensaio não montou a mesa: {ensaio.o_jogo_ve()}"
        )
        assert ensaio.a_tela() == {UNIQS[n]: n + 1 for n in range(quantos)}
    return ensaio


