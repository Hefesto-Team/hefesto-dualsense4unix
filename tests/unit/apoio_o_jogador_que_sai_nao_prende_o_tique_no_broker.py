from __future__ import annotations

from types import SimpleNamespace
from typing import Any


from hefesto_dualsense4unix.core.evdev_reader import EvdevReader
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager, _SecondaryPlayer
from hefesto_dualsense4unix.testing.fake_controller import FakeController
from tests.unit.test_o_pad_nasce_no_mesmo_usb_do_som import INTERFACE_DO_GADGET
from tests.unit.apoio_o_pad_que_nasce_pede_o_gadget_fora_do_tique import (
    _guardar_o_lado_do_jogo,
)
from tests.unit.apoio_o_pad_recusado_pelo_broker_tenta_de_novo import Mesa


class _Controle(FakeController):
    def force_rumble_stop(self, uniq: str | None = None) -> None: ...

    def hidraw_path(self, uniq: str | None = None) -> str | None:
        return None


class _Daemon(Daemon):
    def is_native_mode(self) -> bool:
        return False


def _o_daemon() -> _Daemon:
    d = _Daemon(controller=_Controle(), config=DaemonConfig(
        ipc_enabled=False, udp_enabled=False, gamepad_emulation_enabled=True, coop_enabled=False))
    d._hidraw_broker_client = SimpleNamespace(
        hide=lambda _n: True, restore=lambda _n: True, restore_all=lambda: True,
    )
    return d


class _Leitor(EvdevReader):
    def __init__(self) -> None:
        self._grab_state = "held"

    def set_grab(self, grab: bool) -> bool:
        return True

    def stop(self) -> None:
        return None


class _Coop(CoopManager):
    def _materialize_launch_env(self) -> None:
        return None


def _a_mesa_de_pe(m: Mesa, jogadores: tuple[int, ...]) -> tuple[list[Any], CoopManager]:
    m.sessao_aberta = True
    pads = [m.pad(j) for j in jogadores]
    for pad in pads:
        assert pad.start() and pad._gadget is not None
        _guardar_o_lado_do_jogo(m)
        m.enumerados[m.serial(pad)] = (f"hidraw{pad.player}", INTERFACE_DO_GADGET)
    assert m.b.esperar(lambda: all(p.is_bound for p in pads))
    return pads, _o_coop_de(pads)


def _o_coop_de(pads: list[Any]) -> CoopManager:
    coop = _Coop(_o_daemon())
    for pad in pads:
        if pad.player == 1:
            continue
        coop._players[pad.identity] = _SecondaryPlayer(
            identity=pad.identity, evdev_path=f"/dev/input/event9{pad.player}",
            reader=_Leitor(),
            player_index=pad.player, vpad=pad,
        )
    return coop


def _parar(coop: CoopManager, caminho: str, identidade: str) -> None:
    if caminho == "saida":
        coop._teardown_player(identidade)
    elif caminho == "troca_de_roupa":
        coop._derrubar_para_renascer(identidade)
    else:
        coop.disable()


