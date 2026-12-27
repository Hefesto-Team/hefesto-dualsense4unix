from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from hefesto_dualsense4unix.core.backend_pydualsense import PyDualSenseController
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager
from hefesto_dualsense4unix.integrations.uhid_gamepad import player_mac

KEY_A = "AA:BB:CC:00:00:0A"
KEY_B = "AA:BB:CC:00:00:0B"
UNIQ_A = "aabbcc00000a"
UNIQ_B = "aabbcc00000b"


class _Relogio:
    def __init__(self) -> None:
        self.t = 100.0

    def agora(self) -> float:
        return self.t

    def avancar(self, segundos: float) -> None:
        self.t += segundos


class _Mesa:
    def __init__(self) -> None:
        self.nodes: dict[str, str] = {}
        self.transportes: dict[str, str] = {}
        self.dono_do_grab: dict[str, str] = {}
        self.ebusy: list[str] = []
        self._proximo = 30


    def sentar(self, uniq: str, *, transporte: str = "bt") -> str:
        node = f"/dev/input/event{self._proximo}"
        self._proximo += 1
        self.nodes[uniq] = node
        self.transportes[uniq] = transporte
        return node

    def levantar(self, uniq: str) -> None:
        node = self.nodes.pop(uniq, None)
        self.transportes.pop(uniq, None)
        if node is not None:
            self.dono_do_grab.pop(node, None)

    def transporte_de(self, uniq: str) -> str:
        return self.transportes.get(uniq, "bt")


    def grab(self, node: str, quem: str) -> bool:
        dono = self.dono_do_grab.get(node)
        if dono is not None and dono != quem:
            self.ebusy.append(
                f"EBUSY em {node}: '{quem}' pediu o grab, '{dono}' já segurava"
            )
            return False
        self.dono_do_grab[node] = quem
        return True

    def ungrab(self, node: str | None, quem: str) -> None:
        if node is not None and self.dono_do_grab.get(node) == quem:
            del self.dono_do_grab[node]


    def como_o_backend_ve(self) -> list[tuple[str, bytes, bool]]:
        return [
            (key, f"/dev/hidraw{i}".encode(), False)
            for i, key in enumerate(self._keys_presentes())
        ]

    def como_o_coop_ve(self) -> dict[str, Path]:
        return {uniq: Path(node) for uniq, node in self.nodes.items()}

    def _keys_presentes(self) -> list[str]:
        por_uniq = {UNIQ_A: KEY_A, UNIQ_B: KEY_B}
        return [por_uniq[u] for u in self.nodes]


class _LeitorDoPrimario:
    NOME = "leitor-do-P1"

    def __init__(self, mesa: _Mesa, *, solta_na_hora: bool = True) -> None:
        self._mesa = mesa
        self._alvo: str | None = None
        self.node: str | None = None
        self.solta_na_hora = solta_na_hora
        self._a_soltar: str | None = None

    def retarget(self, uniq: str | None) -> None:
        if uniq != self._alvo:
            if self.solta_na_hora:
                self._mesa.ungrab(self.node, self.NOME)
            else:
                self._a_soltar = self.node
            self.node = None
        self._alvo = uniq

    def a_thread_do_leitor_acorda(self) -> None:
        if self._a_soltar is not None:
            self._mesa.ungrab(self._a_soltar, self.NOME)
            self._a_soltar = None

    def refresh_device(self) -> None:
        self.node = self._mesa.nodes.get(self._alvo) if self._alvo else None

    def is_available(self) -> bool:
        return self.node is not None

    def start(self) -> bool:
        if self.node is None:
            return False
        return self._mesa.grab(self.node, self.NOME)

    def stop(self) -> None:
        self._mesa.ungrab(self.node, self.NOME)
        self.node = None

    def is_stale(self) -> bool:
        return False

    def request_reopen(self, reason: str = "") -> None:
        self.refresh_device()

    def snapshot(self) -> Any:  # pragma: no cover
        raise AssertionError("o ensaio não usa o input do primário")


class _LeitorDeSecundario:
    mesa: _Mesa | None = None

    def __init__(self, device_path: Any = None, target_uniq: str | None = None) -> None:
        self.node = str(device_path)
        self.target_uniq = target_uniq
        self.grab_state = "off"
        self.stopped = False
        self.snap = SimpleNamespace(
            lx=128, ly=128, rx=128, ry=128, l2_raw=0, r2_raw=0,
            buttons_pressed=frozenset(),
        )

    @property
    def _quem(self) -> str:
        return f"coop:{self.target_uniq}"

    def start(self) -> bool:
        return True

    def is_available(self) -> bool:
        return self.mesa is not None and self.node in self.mesa.nodes.values()

    def request_reopen(self, reason: str = "") -> None:
        assert self.mesa is not None
        self.mesa.ungrab(self.node, self._quem)
        self.node = self.mesa.nodes.get(self.target_uniq or "", "")

    def ouve_o_no(self, caminho: Path | None) -> bool:
        return self.is_available() and self.node == str(caminho)

    def largou_o_no(self) -> bool:
        return False

    def o_no_voltou(self, caminho: Path) -> None:
        self.node = str(caminho)

    def set_grab(self, grab: bool) -> bool:
        assert type(self).mesa is not None
        mesa = type(self).mesa
        assert mesa is not None
        if not grab:
            mesa.ungrab(self.node, self._quem)
            self.grab_state = "off"
            return True
        if not mesa.grab(self.node, self._quem):
            self.grab_state = "failed"
            return False
        self.grab_state = "held"
        return True

    def stop(self) -> None:
        assert type(self).mesa is not None
        mesa = type(self).mesa
        assert mesa is not None
        mesa.ungrab(self.node, self._quem)
        self.stopped = True

    def snapshot(self) -> Any:
        return self.snap


class _VpadFalso:
    def __init__(self, player: int) -> None:
        self.player = player
        self.mac = player_mac(player)
        self.flavor = "dualsense"
        self.backend = "uinput"
        self.vivo = True

    def stop(self) -> None:
        self.vivo = False

    def forward_analog(self, **_kw: int) -> None:
        pass

    def forward_buttons(self, _pressed: frozenset[str]) -> None:
        pass

    def pump_ff(self) -> None:
        pass


class _FakeHandle:
    def __init__(self, transporte: str = "bt") -> None:
        self.connected = True
        self.closed = False
        self.conType = type("CT", (), {"name": transporte.upper()})()

    def close(self) -> None:
        self.closed = True


class Ensaio:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.mesa = _Mesa()
        self.relogio = _Relogio()
        self.leitor_p1 = _LeitorDoPrimario(self.mesa)
        self.inst = PyDualSenseController(evdev_reader=self.leitor_p1)  # type: ignore[arg-type]
        self.inst._relogio = self.relogio.agora
        self.inst.read_calibration = lambda _uniq=None: None  # type: ignore[assignment]
        self.daemon = SimpleNamespace(
            config=SimpleNamespace(coop_enabled=True, gamepad_flavor="dualsense"),
            _gamepad_device=object(),
            controller=self.inst,
            _coop_manager=None,
            identity_registry=None,
        )
        self.coop = CoopManager(self.daemon)  # type: ignore[arg-type]
        self.daemon._coop_manager = self.coop
        self.vpads: list[_VpadFalso] = []
        self._instalar_dubles(monkeypatch)
        self.historico: list[tuple[float, str | None, int | None]] = []


    def _instalar_dubles(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _LeitorDeSecundario.mesa = self.mesa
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

    def _nascer_vpad(self, _flavor: Any, *, player: int = 1, **_kw: Any) -> _VpadFalso:
        vpad = _VpadFalso(player)
        self.vpads.append(vpad)
        return vpad


    def sentar(self, uniq: str, *, transporte: str = "bt") -> None:
        self.mesa.sentar(uniq, transporte=transporte)

    def levantar(self, uniq: str) -> None:
        self.mesa.levantar(uniq)


    def tique_do_reconnect_loop(self) -> None:
        por_path = {
            path: uniq
            for (_key, path, _edge), uniq in zip(
                self.mesa.como_o_backend_ve(), self.mesa.nodes, strict=True
            )
        }
        with patch.object(
            PyDualSenseController,
            "_enumerate_device_keys",
            return_value=self.mesa.como_o_backend_ve(),
        ), patch.object(
            PyDualSenseController,
            "_open_one",
            side_effect=lambda path, *, is_edge: _FakeHandle(
                self.mesa.transporte_de(por_path[path])
            ),
        ):
            self.inst.connect()

    def tique_do_poll_loop(self, *, sync: bool = True) -> None:
        if sync:
            self.coop.sync()
        self.coop.forward_all()

    def passo(self, segundos: float, *, sync_antes_do_connect: bool) -> None:
        self.relogio.avancar(segundos)
        if sync_antes_do_connect:
            self.tique_do_poll_loop()
            self.tique_do_reconnect_loop()
        else:
            self.tique_do_reconnect_loop()
            self.tique_do_poll_loop()
        self.tique_do_poll_loop(sync=False)
        self.anotar()
        self.conferir_invariantes()


    def jogador_2(self) -> str | None:
        for mac, numero in self.coop.player_indexes().items():
            if numero == 2:
                return mac
        return None

    def indice_de(self, uniq: str) -> int | None:
        jogador = self.coop._players.get(uniq)
        return jogador.player_index if jogador is not None else None

    def anotar(self) -> None:
        self.historico.append(
            (self.relogio.agora(), self.jogador_2(), self.indice_de(UNIQ_B))
        )

    def conferir_invariantes(self) -> None:
        assert not self.mesa.ebusy, (
            "asserção 1: dois donos do mesmo node evdev dentro do daemon — "
            + "; ".join(self.mesa.ebusy)
        )
        vivos = [v for v in self.vpads if v.vivo]
        macs = [v.mac for v in vivos]
        assert len(macs) == len(set(macs)), (
            "asserção 4: dois vpads VIVOS com o mesmo MAC — o probe do "
            f"hid_playstation recusa o segundo com -EEXIST. MACs: {macs}"
        )


@pytest.fixture
def ensaio(monkeypatch: pytest.MonkeyPatch) -> Ensaio:
    return Ensaio(monkeypatch)


