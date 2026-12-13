from __future__ import annotations

import asyncio
import contextlib
import os
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import lifecycle
from hefesto_dualsense4unix.daemon.subsystems import coop as coop_mod
from hefesto_dualsense4unix.daemon.subsystems.coop import get_coop_manager
from hefesto_dualsense4unix.daemon.subsystems.gamepad import OP1QueNasce
from hefesto_dualsense4unix.integrations import virtual_pad
from tests.unit.test_a_conta_que_sai_da_frente_solta_os_nos_virtuais import (
    _PASSOS,
    _PRAZO_S,
    _SEM_ACL,
    _ate,
    _Mesa,
    _soltar,
)

pytestmark = pytest.mark.skipif(
    os.geteuid() == 0, reason="root grava todo nó: a saída da frente não tem o que medir"
)

MAC_P1 = "aabbcc000011"
OS_DE_TRAS = {
    "aabbcc000022": "/dev/input/event7",
    "aabbcc000033": "/dev/input/event9",
    "aabbcc000044": "/dev/input/event11",
}


class _Leitor:

    def __init__(self, device_path: Any = None, target_uniq: str | None = None) -> None:
        self.device_path = device_path
        self.grab_state = "off"

    def start(self) -> bool:
        return True

    def set_grab(self, grab: bool) -> bool:
        self.grab_state = "held" if grab else "off"
        return True

    def stop(self) -> None:
        self.grab_state = "off"


class _Pad:

    def __init__(self, nome: str, abertos: set[str], fd: int | None = None) -> None:
        self.nome = nome
        self.flavor = "dualsense"
        self.backend = "uinput"
        self._abertos = abertos
        self._fd = fd
        abertos.add(nome)

    def stop(self) -> None:
        self._abertos.discard(self.nome)
        fd, self._fd = self._fd, None
        if fd is not None:
            os.close(fd)

    def start(self) -> bool:
        return True

    def forward_buttons(self, _apertados: frozenset[str]) -> None:
        ...

    def forward_analog(self, **_eixos: int) -> None:
        ...


def _o_coop_na_mesa(
    mesa: _Mesa, monkeypatch: pytest.MonkeyPatch, fabrica: Callable[..., Any] | None = None
) -> Any:
    daemon = mesa.daemon
    daemon.config.coop_enabled = True
    monkeypatch.setattr(daemon.controller, "primary_uniq", MAC_P1, raising=False)
    monkeypatch.setattr("hefesto_dualsense4unix.core.evdev_reader.EvdevReader", _Leitor)
    monkeypatch.setattr(
        "hefesto_dualsense4unix.core.evdev_reader.InputDirWatch.poll", lambda _self: False
    )
    monkeypatch.setattr("hefesto_dualsense4unix.core.sysfs_leds.discover", dict)
    mesa_de_pe = {MAC_P1: Path("/dev/input/event5"),
                  **{mac: Path(no) for mac, no in OS_DE_TRAS.items()}}
    monkeypatch.setattr(coop_mod, "descobrir_os_nos", lambda: (dict(mesa_de_pe), {}))
    monkeypatch.setattr(daemon, "_calibration_by_uniq",
                        {mac: bytes(41) for mac in OS_DE_TRAS}, raising=False)

    def _registra(_flavor: Any, *, identity: str | None = None, **_kw: Any) -> _Pad:
        return _Pad(f"pad:{identity}", mesa.abertos)

    monkeypatch.setattr(virtual_pad, "make_virtual_pad", fabrica or _registra)
    return get_coop_manager(daemon)


def _os_de_tras_de_pe(mesa: _Mesa) -> set[str]:
    return {nome for nome in mesa.abertos if nome.startswith("pad:")}


async def _o_tique_do_coop(coop: Any, condicao: Callable[[], bool]) -> bool:
    prazo = time.monotonic() + _PRAZO_S
    while True:
        coop.sync()
        if condicao():
            return True
        if time.monotonic() >= prazo:
            return False
        await asyncio.sleep(0.02)


def _fds_no(no: str, fds: list[int]) -> list[int]:
    abertos: list[int] = []
    for fd in fds:
        with contextlib.suppress(OSError):
            if os.readlink(f"/proc/self/fd/{fd}") == no:
                abertos.append(fd)
    return abertos


_TRES = {f"pad:{mac}" for mac in OS_DE_TRAS}


def _os_tiques(coop: Any, monkeypatch: pytest.MonkeyPatch) -> list[bool]:
    tiques: list[bool] = []
    sync = coop.sync

    def _contado(*args: Any, **kwargs: Any) -> None:
        tiques.append(True)
        sync(*args, **kwargs)

    monkeypatch.setattr(coop, "sync", _contado)
    return tiques


async def _a_mesa_de_quatro(mesa: _Mesa, coop: Any) -> list[Any]:
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    mesa.subir_os_tres()
    assert await _o_tique_do_coop(coop, lambda: _os_de_tras_de_pe(mesa) == _TRES), (
        f"a mesa de quatro não subiu: {sorted(mesa.abertos)}"
    )
    await asyncio.sleep(0.1)
    return [jogador.reader for jogador in coop._players.values()]


def _so_o_p1(mesa: _Mesa, coop: Any) -> bool:
    return coop.player_count() == 1 and not _os_de_tras_de_pe(mesa)


async def test_a_saida_desmonta_o_p2_ao_p4_na_hora_e_a_volta_os_traz(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    coop = _o_coop_na_mesa(mesa, monkeypatch)
    try:
        leitores = await _a_mesa_de_quatro(mesa, coop)
        tiques = _os_tiques(coop, monkeypatch)
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: _so_o_p1(mesa, coop)), (
            f"a conta saiu da frente e o P2 ao P4 seguiram de pé: {sorted(_os_de_tras_de_pe(mesa))}"
        )
        assert not tiques, "a mesa do co-op desceu por um tique, não pela saída"
        assert "gamepad" not in mesa.abertos, "o P1 não desceu na saída"
        assert all(leitor.grab_state == "off" for leitor in leitores), (
            "a saída deixou o grab de um controle de trás preso"
        )
        assert mesa.daemon.config.coop_enabled, "a saída desligou o co-op: a volta não o subiria"
        mesa.modo(0o600)
        assert await _ate(lambda: mesa.abertos >= set(_PASSOS)), "a volta não subiu o P1"
        assert await _o_tique_do_coop(coop, lambda: _os_de_tras_de_pe(mesa) == _TRES), (
            f"a conta voltou à frente e o co-op só trouxe {sorted(_os_de_tras_de_pe(mesa))}"
        )
        assert coop.player_count() == 4
    finally:
        await _soltar(mesa.daemon)
        coop.disable()


async def test_o_tique_com_a_conta_fora_da_frente_nao_traz_a_mesa_de_volta(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    coop = _o_coop_na_mesa(mesa, monkeypatch)
    try:
        await _a_mesa_de_quatro(mesa, coop)
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: _so_o_p1(mesa, coop)), "a saída não desmontou o co-op"
        for _ in range(10):
            coop.sync()
            await asyncio.sleep(0.03)
        assert _so_o_p1(mesa, coop), (
            f"o tique subiu a mesa com a conta fora da frente: {sorted(_os_de_tras_de_pe(mesa))}"
        )
        mesa.modo(0o600)
        assert await _ate(lambda: mesa.abertos >= set(_PASSOS)), "a volta não subiu o P1"
        assert await _o_tique_do_coop(coop, lambda: _os_de_tras_de_pe(mesa) == _TRES)
    finally:
        await _soltar(mesa.daemon)
        coop.disable()


def _o_p1_pedido(daemon: Any) -> OP1QueNasce:
    return OP1QueNasce(
        key="dualsense", flavor="dualsense", identity=MAC_P1, mascara_do_p1="dualsense",
        caminho=None, caminho_pedido=None, caminho_e_escolha=False, origin="profile", carta=1,
        kwargs={"allow_uhid": True},
    )


async def test_o_p1_que_abriu_o_no_antes_da_borda_nao_se_instala_depois_da_borda(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    daemon = mesa.daemon
    no_do_pad = str(mesa.nos[1])
    abriu, solta = threading.Event(), threading.Event()
    fds: list[int] = []
    nasceram: list[str] = []

    def _fabrica(_flavor: Any, *, identity: str | None = None, **_kw: Any) -> _Pad | None:
        try:
            fd = os.open(no_do_pad, os.O_WRONLY | os.O_CLOEXEC)
        except PermissionError:
            nasceram.append("EACCES")
            return None
        fds.append(fd)
        abriu.set()
        solta.wait(5.0)
        nasceram.append("pad")
        return _Pad("p1_do_fio", mesa.abertos, fd)

    monkeypatch.setattr(virtual_pad, "make_virtual_pad", _fabrica)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(daemon)
    assert getattr(daemon, "_o_olhar_da_acl", None) is not None, "o olhar não nasceu antes do subir"
    fio = virtual_pad.FioDeNascimento()
    daemon._fio_de_nascimento = fio
    coop = get_coop_manager(daemon)
    try:
        coop.pedir_o_p1(_o_p1_pedido(daemon))
        assert await asyncio.to_thread(abriu.wait, 3.0), "o fio não abriu o nó do P1"
        await asyncio.sleep(0.05)
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: coop._p1_que_nasce is None), "a saída não largou o P1 do fio"
        solta.set()
        assert await _ate(lambda: "p1_do_fio" not in mesa.abertos and nasceram == ["pad"]), (
            f"o P1 que abriu o nó antes da borda seguiu de pé depois: {sorted(mesa.abertos)}"
        )
        coop.forward_all()
        assert daemon._gamepad_device is None, "o P1 do fio se instalou depois da saída"
        assert not _fds_no(no_do_pad, fds), "o fd do nó que o P1 abriu antes da borda ficou aberto"
        abriu.clear()
        coop.pedir_o_p1(_o_p1_pedido(daemon))
        assert await _ate(lambda: len(nasceram) == 2), "o pedido depois da borda não voltou"
        coop.forward_all()
        assert nasceram[1] == "EACCES", f"o nó se abriu depois da borda: {nasceram}"
        assert daemon._gamepad_device is None
    finally:
        solta.set()
        fio.parar()
        await _soltar(daemon)


async def test_o_p2_que_abriu_o_no_no_fio_antes_da_borda_nunca_se_instala(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    daemon = mesa.daemon
    no_do_pad = str(mesa.nos[1])
    abriu, solta = threading.Event(), threading.Event()
    fds: list[int] = []
    pedidos: list[str | None] = []

    def _fabrica(_flavor: Any, *, identity: str | None = None, **_kw: Any) -> _Pad:
        pedidos.append(identity)
        fd = os.open(no_do_pad, os.O_WRONLY | os.O_CLOEXEC)
        fds.append(fd)
        abriu.set()
        solta.wait(5.0)
        return _Pad(f"pad:{identity}", mesa.abertos, fd)

    coop = _o_coop_na_mesa(mesa, monkeypatch, _fabrica)
    instalados: list[str] = []
    instalar = coop._instalar_o_pad

    def _instalar(jogador: Any, vpad: Any, ms: Any) -> None:
        if vpad is not None:
            instalados.append(jogador.identity)
        instalar(jogador, vpad, ms)

    monkeypatch.setattr(coop, "_instalar_o_pad", _instalar)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(daemon)
    mesa._partida("gamepad", "_gamepad_device")()
    fio = virtual_pad.FioDeNascimento()
    daemon._fio_de_nascimento = fio
    try:
        assert await _o_tique_do_coop(coop, abriu.is_set), "o P2 não foi pedido ao fio"
        assert coop.player_count() == 4 and pedidos == ["aabbcc000022"]
        await asyncio.sleep(0.05)
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: coop.player_count() == 1), "a saída não desmontou o co-op"
        solta.set()
        assert await _ate(lambda: not _fds_no(no_do_pad, fds)), (
            "o pad do P2 que abriu o nó antes da borda ficou com o fd aberto depois da borda"
        )
        coop.forward_all()
        assert not instalados, f"o pad entregue depois da borda se instalou: {instalados}"
        assert not _os_de_tras_de_pe(mesa), f"ficou de pé: {sorted(_os_de_tras_de_pe(mesa))}"
        assert pedidos == ["aabbcc000022"], f"o fio abriu o nó depois da borda para {pedidos[1:]}"
    finally:
        solta.set()
        fio.parar()
        await _soltar(daemon)
        coop.disable()
