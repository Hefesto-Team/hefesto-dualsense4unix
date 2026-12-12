from __future__ import annotations

import os
import select
import struct
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from pydualsense.pydualsense import DSAudio, DSLight, DSTrigger

from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core.led_control import player_led_pattern, player_slot_color
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp_mod
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager
from hefesto_dualsense4unix.integrations import uhid_gamepad
from hefesto_dualsense4unix.integrations.quem_segura_o_pad import varredura_dos_pads
from hefesto_dualsense4unix.integrations.uhid_gamepad import (
    _GAME_REPLICA_GRACE_S,
    HID_MAX_DESCRIPTOR_SIZE,
    UHID_OPEN,
    UHID_OUTPUT,
    UHID_START,
    UhidDualSense,
    _GadgetDoPad,
)

MACS = {n: f"AA:BB:CC:00:00:0{n}" for n in (1, 2, 3, 4)}
PID_DA_STEAM = 100
PID_DO_JOGO = 200
COR_DO_JOGO = (0, 200, 40)

COMBINACOES = [
    (player, via, caminho)
    for player in (1, 2, 3, 4)
    for via in ("cabo", "radio")
    for caminho in ("uhid", "gadget")
]


_RELOGIOS: dict[int, Any] = {}


class _NoDeLed:
    def __init__(self) -> None:
        self.rgb_calls: list[tuple[int, int, int]] = []
        self.player_calls: list[tuple[bool, ...]] = []

    def set_rgb(self, r: int, g: int, b: int) -> bool:
        self.rgb_calls.append((r, g, b))
        return True

    def set_players(self, bits: tuple[bool, ...]) -> bool:
        self.player_calls.append(tuple(bits))
        return True

    def invalidate_cache(self) -> None:
        return None


class _Proc:
    def __init__(self, raiz: Path) -> None:
        self.proc = raiz / "proc"
        self.dev = raiz / "dev"
        self.dev.mkdir(parents=True)
        self.nos = {n: self.dev / f"hidraw1{n}" for n in MACS}
        for no in self.nos.values():
            no.write_bytes(b"")
        self._criar(PID_DA_STEAM, "steam", "/home/u/.steam/ubuntu12_32/steam")
        self._criar(PID_DO_JOGO, "Jogo.exe", "Z:\\jogo\\Jogo.exe")

    def _criar(self, pid: int, nome: str, cmdline: str) -> None:
        pasta = self.proc / str(pid)
        (pasta / "fd").mkdir(parents=True)
        (pasta / "comm").write_text(nome + "\n")
        (pasta / "cmdline").write_bytes(cmdline.encode() + b"\0")

    def segura(self, pid: int, segura: bool, players: tuple[int, ...] = tuple(MACS)) -> None:
        for n in players:
            link = self.proc / str(pid) / "fd" / f"1{n}"
            if segura and not link.is_symlink():
                link.symlink_to(self.nos[n])
            elif not segura and link.is_symlink():
                link.unlink()

    def leitor(self) -> Any:
        vpads = {MACS[n]: SimpleNamespace(mac=f"02:fe:00:00:00:0{n}", name="pad") for n in MACS}
        nos = {
            f"02:fe:00:00:00:0{n}": (str(self.nos[n]), os.stat(self.nos[n]).st_ino) for n in MACS
        }
        return lambda: varredura_dos_pads(
            vpads,
            raiz_proc=str(self.proc),
            resolver=lambda uniq, **_k: {"hidraw": nos[uniq][0], "hidraw_ino": nos[uniq][1]},
            raiz_dev=str(self.dev),
            meu_pid=1,
        )[0]


def _handle(via: str) -> SimpleNamespace:
    handle = SimpleNamespace(
        triggerL=DSTrigger(),
        triggerR=DSTrigger(),
        light=DSLight(),
        audio=DSAudio(),
        _raw_trigger_left=None,
        _raw_trigger_right=None,
        is_edge=False,
        connected=True,
        escritos=[],
    )
    if via == "radio":
        handle.conType = SimpleNamespace(name="BT")
        handle.writeReport = handle.escritos.append
    return handle


def _mesa(via: str, proc: _Proc) -> tuple[bp.PyDualSenseController, dict[int, _NoDeLed], Any]:
    ctl = bp.PyDualSenseController()
    nos = {n: _NoDeLed() for n in MACS}
    ctl._handles = {MACS[n]: _handle(via) for n in MACS}
    ctl._sysfs = {MACS[n]: nos[n] for n in MACS}
    ctl._primary_key = MACS[1]
    for n in MACS:
        uniq = MACS[n].replace(":", "").lower()
        ctl._desired_by_uniq[uniq] = bp._DesiredOutput(
            led=player_slot_color(n), player_leds=player_led_pattern(n)
        )
        ctl._desired_owner_by_uniq[uniq] = {
            "led": bp._LAYER_PROFILE,
            "player_leds": bp._LAYER_PROFILE,
        }
    sinal = SimpleNamespace(valor="daemon")
    ctl.set_game_authority_provider(lambda: sinal.valor)
    leitor = proc.leitor()
    ctl.set_quem_segura_o_pad(leitor)
    daemon = SimpleNamespace(
        controller=ctl, display_authority="daemon", sinal=sinal, leitor=leitor
    )
    return ctl, nos, daemon


def _pad(daemon: Any, player: int, caminho: str) -> UhidDualSense:
    relogio = SimpleNamespace(t=0.0)
    _RELOGIOS[player] = relogio
    if player == 1:
        ralos = gp_mod.make_primary_replica_sinks(daemon)
    else:
        ralos = CoopManager(daemon)._make_player_replica_sinks(MACS[player])
    pad = UhidDualSense(
        player=player,
        identity=MACS[player],
        product=0x0CE6,
        time_fn=lambda: relogio.t,
        sleep_fn=lambda _s: None,
        **ralos,
    )
    if caminho == "gadget":
        pad._gadget = _GadgetDoPad(cliente=None, fd=-1, gadget="g", serial=f"hefesto-pad-{player}")
    pad._handle_event(struct.pack("<I", UHID_START))
    relogio.t = _GAME_REPLICA_GRACE_S + 0.5
    pad._handle_event(struct.pack("<I", UHID_OPEN))
    return pad


def _escreve(pad: UhidDualSense, caminho: str, numero: int, cor: tuple[int, int, int]) -> None:
    _RELOGIOS[pad.player].t += 1.0
    corpo = bytearray(47)
    corpo[1] = uhid_gamepad._PLAYER_INDICATOR_CONTROL_ENABLE | uhid_gamepad._LIGHTBAR_CONTROL_ENABLE
    corpo[43] = sum(1 << i for i, b in enumerate(player_led_pattern(numero)) if b)
    corpo[44:47] = bytes(cor)
    report = bytes([0x02]) + bytes(corpo)
    if caminho == "uhid":
        pad._handle_event(
            struct.pack("<I", UHID_OUTPUT)
            + report.ljust(HID_MAX_DESCRIPTOR_SIZE, b"\0")[:HID_MAX_DESCRIPTOR_SIZE]
            + struct.pack("<HB", len(report), 1)
        )
        return
    leitura, escrita = os.pipe()
    try:
        os.set_blocking(leitura, False)
        os.write(escrita, report)
        uhid_gamepad._drenar_o_gadget(pad, leitura, select.POLLIN)
    finally:
        os.close(leitura)
        os.close(escrita)


def _espera_os_autores(ctl: bp.PyDualSenseController) -> None:
    prazo = time.monotonic() + 5.0
    while ctl._fio_dos_autores is not None or ctl._retido_sem_autor:
        assert time.monotonic() < prazo, "o fio de fundo não resolveu o autor das escritas retidas"
        time.sleep(0.005)


def _abre_o_portao(ctl: bp.PyDualSenseController, daemon: Any) -> None:
    ctl.set_jogos_nos_pads(daemon.leitor())
    daemon.sinal.valor = "game"
    ctl.replay_retained_game_outputs()


def _o_que_vale(ctl: bp.PyDualSenseController, player: int) -> tuple[Any, Any]:
    with ctl._io_lock:
        merged = ctl._merged_desired_for_key(MACS[player])
    return merged.player_leds, merged.led


def _numero(player: int) -> int:
    return player % 4 + 1


