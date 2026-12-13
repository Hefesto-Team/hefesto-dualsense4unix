from __future__ import annotations

import asyncio
import os
import stat
import threading
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.events import EventBus
from hefesto_dualsense4unix.daemon import lifecycle
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import mouse
from hefesto_dualsense4unix.daemon.subsystems.big_picture import BigPicture
from hefesto_dualsense4unix.daemon.subsystems.coop import get_coop_manager
from hefesto_dualsense4unix.integrations import a_acl_do_login
from hefesto_dualsense4unix.testing import FakeController

pytestmark = pytest.mark.skipif(
    os.geteuid() == 0, reason="root grava todo nó: a saída da frente não tem o que medir"
)

_PASSOS = ("mouse", "gamepad", "keyboard")
_PRAZO_S = 3.0
_SEM_ACL = 0o000


class _NoVirtual:

    def __init__(self, nome: str, abertos: set[str]) -> None:
        self.nome = nome
        self._abertos = abertos
        abertos.add(nome)

    def stop(self) -> None:
        self._abertos.discard(self.nome)

    def clicar(self, *_args: Any) -> None:
        ...


class _Mesa:

    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.nos = (tmp_path / "uinput", tmp_path / "uhid")
        for no in self.nos:
            no.write_bytes(b"")
            no.chmod(0o600)
        monkeypatch.setattr(a_acl_do_login, "NOS_DO_LOGIN", tuple(map(str, self.nos)))
        monkeypatch.setattr(a_acl_do_login, "_estado_da_conta", lambda _uid: "active")
        monkeypatch.setattr(
            "hefesto_dualsense4unix.utils.session.load_paused_state", lambda: False
        )
        self.abertos: set[str] = set()
        self.subidas: list[str] = []
        self.tabelas = 0
        config = lifecycle.DaemonConfig(
            poll_hz=200, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False,
            mouse_emulation_enabled=True, gamepad_emulation_enabled=True,
            keyboard_emulation_enabled=True, ps_button_action="none",
            mic_button_toggles_system=False,
        )
        self.daemon = lifecycle.Daemon(
            controller=FakeController(transport="usb", states=[_estado()]),
            bus=EventBus(), store=StateStore(), config=config,
        )
        for passo, campo in (("mouse", "_mouse_device"), ("gamepad", "_gamepad_device"),
                             ("keyboard", "_keyboard_device")):
            partida = self._partida(passo, campo)
            monkeypatch.setattr(self.daemon, f"_start_{_metodo(passo)}", partida)
        monkeypatch.setattr(self.daemon, "_levar_a_tabela_ao_teclado_novo", self._tabela)

    def _partida(self, passo: str, campo: str) -> Callable[[], bool]:
        def _subir() -> bool:
            if getattr(self.daemon, campo) is None:
                self.subidas.append(passo)
                setattr(self.daemon, campo, _NoVirtual(passo, self.abertos))
            return True

        return _subir

    def _tabela(self) -> None:
        self.tabelas += 1

    def modo(self, modo: int) -> None:
        for no in self.nos:
            no.chmod(modo)

    def olhares_abertos(self) -> list[int]:
        inodes = {f"ino:{no.parent.stat().st_ino:x} " for no in self.nos}
        abertos: list[int] = []
        for nome in os.listdir("/proc/self/fdinfo"):
            try:
                with open(f"/proc/self/fdinfo/{nome}", encoding="ascii") as info:
                    linhas = info.read().splitlines()
            except OSError:
                continue
            if any(linha.startswith("inotify ") and any(i in linha for i in inodes)
                   for linha in linhas):
                abertos.append(int(nome))
        return abertos

    def subir_os_tres(self) -> None:
        for passo, campo in (("mouse", "_mouse_device"), ("gamepad", "_gamepad_device"),
                             ("keyboard", "_keyboard_device")):
            self._partida(passo, campo)()


def _metodo(passo: str) -> str:
    return {"mouse": "mouse_emulation", "gamepad": "gamepad_emulation",
            "keyboard": "keyboard_emulation"}[passo]


def _estado() -> ControllerState:
    return ControllerState(
        battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
        transport="usb", buttons_pressed=frozenset(),
    )


async def _ate(condicao: Callable[[], bool]) -> bool:
    prazo = time.monotonic() + _PRAZO_S
    while not condicao():
        if time.monotonic() >= prazo:
            return False
        await asyncio.sleep(0.02)
    return True


async def _soltar(daemon: Any) -> None:
    daemon._stop_event.set()
    tarefa = getattr(daemon, "_o_olhar_da_acl", None) or getattr(daemon, "_a_acl_que_falta", None)
    if tarefa is not None:
        await asyncio.wait_for(tarefa, _PRAZO_S)


def _quantos_fds() -> int:
    return len(os.listdir("/proc/self/fd"))


async def test_a_saida_da_frente_solta_os_tres_nos(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    mesa.subir_os_tres()
    assert mesa.abertos == set(_PASSOS)
    try:
        await asyncio.sleep(0.1)
        mesa.modo(_SEM_ACL)
        soltou = await _ate(lambda: not mesa.abertos)
        assert soltou, f"a conta saiu da frente e seguiu com os nós abertos: {sorted(mesa.abertos)}"
        assert mesa.daemon._mouse_device is None
        assert mesa.daemon._gamepad_device is None
        assert mesa.daemon._keyboard_device is None
        config = mesa.daemon.config
        assert (config.mouse_emulation_enabled, config.gamepad_emulation_enabled,
                config.keyboard_emulation_enabled) == (True, True, True), (
            "a saída da frente mudou a config: a volta não subiria os mesmos passos"
        )
    finally:
        await _soltar(mesa.daemon)


async def test_a_volta_a_frente_refaz_os_passos_que_a_config_quer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    mesa.subir_os_tres()
    try:
        await asyncio.sleep(0.1)
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: not mesa.abertos)
        mesa.subidas.clear()
        mesa.modo(0o600)
        voltou = await _ate(lambda: mesa.abertos == set(_PASSOS))
        assert voltou, f"a conta voltou à frente e só subiu {mesa.subidas}"
        assert mesa.subidas == list(_PASSOS)
        assert mesa.tabelas == 1, "o teclado que voltou não recebeu a tabela do perfil"
    finally:
        await _soltar(mesa.daemon)


async def test_cinco_trocas_sem_fd_que_vaze_e_sem_passo_dobrado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    await asyncio.sleep(0)
    fds_antes = _quantos_fds()
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    mesa.subir_os_tres()
    try:
        for troca in range(5):
            await asyncio.sleep(0.05)
            mesa.modo(_SEM_ACL)
            assert await _ate(lambda: not mesa.abertos), f"troca {troca}: não soltou"
            mesa.subidas.clear()
            mesa.modo(0o600)
            assert await _ate(lambda: mesa.abertos == set(_PASSOS)), f"troca {troca}: não voltou"
            await asyncio.sleep(0.1)
            assert mesa.subidas == list(_PASSOS), f"troca {troca}: subiu {mesa.subidas}"
        olhares = mesa.olhares_abertos()
        assert len(olhares) == 1, f"mais de um olhar no ar: {olhares}"
    finally:
        await _soltar(mesa.daemon)
    await asyncio.sleep(0.05)
    assert not mesa.olhares_abertos(), "o inotify do olhar ficou aberto"
    assert _quantos_fds() <= fds_antes, "as cinco trocas deixaram fd aberto"


async def test_a_parada_do_servico_solta_o_olhar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    daemon = mesa.daemon
    daemon.config.mouse_emulation_enabled = False
    daemon.config.gamepad_emulation_enabled = False
    daemon.config.keyboard_emulation_enabled = False
    tarefa_do_run = asyncio.create_task(daemon.run())
    assert await _ate(lambda: daemon.store.counter("poll.tick") >= 1)
    olhares = mesa.olhares_abertos()
    assert len(olhares) == 1, f"o run não ficou olhando a ACL do login: {olhares}"
    tarefa = getattr(daemon, "_o_olhar_da_acl", None)
    assert tarefa is not None and not tarefa.done()
    daemon.stop()
    await asyncio.wait_for(tarefa_do_run, 10.0)
    assert tarefa.done(), "a parada do serviço deixou o olhar no ar"
    assert not mesa.olhares_abertos(), "o fd do inotify ficou aberto"
    loop = asyncio.get_running_loop()
    for fd in olhares:
        if not os.path.exists(f"/proc/self/fd/{fd}"):
            assert not loop.remove_reader(fd), "o reader do inotify ficou no laço"


async def test_a_parada_acaba_o_olhar_com_o_passo_em_voo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    presa = asyncio.Event()

    async def _partida_presa() -> bool:
        presa.set()
        await asyncio.Event().wait()
        return True

    monkeypatch.setattr(mesa.daemon, "_start_mouse_emulation", _partida_presa)
    mesa.modo(_SEM_ACL)
    monkeypatch.setattr(a_acl_do_login, "PRAZO_DA_ACL_DO_LOGIN_S", 0.05)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    await asyncio.sleep(0.05)
    mesa.modo(0o600)
    assert await _ate(presa.is_set)
    assert len(mesa.olhares_abertos()) == 1
    await _soltar(mesa.daemon)
    assert not mesa.olhares_abertos(), "o inotify do olhar ficou aberto"


def test_o_no_que_o_grupo_abre_se_diz(tmp_path: Path) -> None:
    grupo = os.getgroups()[0] if os.getgroups() else os.getegid()

    def _estado_de(uid: int, modo: int, gid: int) -> Callable[[str], os.stat_result]:
        return lambda _no: os.stat_result((stat.S_IFCHR | modo, 0, 0, 1, uid, gid, 0, 0, 0, 0))

    outro = os.geteuid() + 1
    no = str(tmp_path / "uhid")
    assert a_acl_do_login._os_que_o_grupo_abre([no], _estado_de(outro, 0o660, grupo)) == [no]
    assert a_acl_do_login._os_que_o_grupo_abre([no], _estado_de(outro, 0o600, grupo)) == []
    assert a_acl_do_login._os_que_o_grupo_abre([no], _estado_de(os.geteuid(), 0o660, grupo)) == []


async def test_o_no_que_a_conta_nao_le_se_ve_chegar_e_sair(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    mesa.modo(_SEM_ACL)
    monkeypatch.setattr(a_acl_do_login, "PRAZO_DA_ACL_DO_LOGIN_S", 0.05)
    monkeypatch.setattr(a_acl_do_login, "SEM_OLHAR_A_CADA_S", 60.0)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    try:
        await asyncio.sleep(0.1)
        mesa.modo(0o600)
        chegou = await _ate(lambda: mesa.abertos == set(_PASSOS))
        assert chegou, f"a ACL chegou ao nó que a conta não lia e só subiu {mesa.subidas}"
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: not mesa.abertos), f"seguiu aberto: {sorted(mesa.abertos)}"
    finally:
        await _soltar(mesa.daemon)


def test_a_espera_da_subida_acorda_no_no_que_a_conta_nao_le(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    no = tmp_path / "uhid"
    no.write_bytes(b"")
    no.chmod(_SEM_ACL)
    monkeypatch.setattr(a_acl_do_login, "_estado_da_conta", lambda _uid: "active")
    threading.Timer(0.3, no.chmod, (0o600,)).start()
    comeco = time.monotonic()
    assert a_acl_do_login.esperar_a_acl_do_login([str(no)], _PRAZO_S)
    assert 0.2 < time.monotonic() - comeco < _PRAZO_S


async def test_sem_inotify_a_saida_se_ve_pela_conferencia(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    monkeypatch.setattr(a_acl_do_login, "_abrir_o_olhar", lambda _nos: -1)
    monkeypatch.setattr(a_acl_do_login, "SEM_OLHAR_A_CADA_S", 0.05)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    mesa.subir_os_tres()
    try:
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: not mesa.abertos), f"sem inotify, seguiu: {sorted(mesa.abertos)}"
        mesa.modo(0o600)
        assert await _ate(lambda: mesa.abertos == set(_PASSOS))
    finally:
        await _soltar(mesa.daemon)


async def test_a_borda_que_levanta_nao_apaga_o_olhar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    chegadas: list[bool] = []

    async def _saida_que_levanta(_daemon: Any) -> None:
        raise RuntimeError("a parada quebrou")

    async def _chegada(_daemon: Any) -> None:
        chegadas.append(True)

    monkeypatch.setattr(lifecycle, "_os_nos_virtuais_quando_a_acl_sair", _saida_que_levanta)
    monkeypatch.setattr(lifecycle, "_os_nos_virtuais_quando_a_acl_chegar", _chegada)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    try:
        await asyncio.sleep(0.1)
        mesa.modo(_SEM_ACL)
        await asyncio.sleep(0.2)
        mesa.modo(0o600)
        assert await _ate(lambda: bool(chegadas)), "a saída que levantou apagou o olhar"
    finally:
        await _soltar(mesa.daemon)


class _PedidoDoP1:
    descartado = False

    def descartar(self) -> None:
        self.descartado = True


async def test_a_saida_fecha_os_pares_privados_e_a_volta_refaz_a_tabela_do_perfil(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    daemon = mesa.daemon
    perfil = SimpleNamespace(button_actions={"cross": "BTN_LEFT"}, key_bindings={},
                             tabela_no_jogo=True, teclado_so_no_jogo=False, teclado_sempre=False)
    monkeypatch.setattr(daemon, "_perfil_do_arranjo", lambda: perfil)
    mouse.trocar_a_tabela_no_jogo(daemon, perfil)
    tabela, clique = daemon._tabela_no_jogo, getattr(daemon, "_clique_escolhido", None)
    assert tabela is not None and clique is not None and clique.ativa
    tabela._mouse = _NoVirtual("tabela_mouse", mesa.abertos)
    tabela._teclado = _NoVirtual("tabela_teclado", mesa.abertos)
    clique._mouse = _NoVirtual("clique", mesa.abertos)
    motor = mouse.TabelaNoJogo({}, {}, ligada=True)
    motor._mouse = _NoVirtual("modo_acessível", mesa.abertos)
    daemon._motor_acessivel = motor
    daemon._big_picture = BigPicture(teclado=lambda: None)
    daemon._big_picture._teclado = _NoVirtual("big_picture", mesa.abertos)
    daemon._cursor_do_desktop = _NoVirtual("cursor", mesa.abertos)
    pedido = _PedidoDoP1()
    get_coop_manager(daemon)._p1_que_nasce = SimpleNamespace(pedido=pedido)
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(daemon)
    mesa._partida("mouse", "_mouse_device")()
    mesa._partida("keyboard", "_keyboard_device")()
    try:
        await asyncio.sleep(0.1)
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: not mesa.abertos), f"seguiu aberto: {sorted(mesa.abertos)}"
        assert pedido.descartado, "o P1 que nascia nasceu depois da saída"
        mesa.modo(0o600)
        assert await _ate(lambda: mesa.abertos == set(_PASSOS))
        clique = getattr(daemon, "_clique_escolhido", None)
        assert clique is not None and clique.ativa, "a volta perdeu o clique escolhido do perfil"
        assert daemon._tabela_no_jogo is not None and daemon._tabela_no_jogo.ligada
    finally:
        await _soltar(daemon)


async def test_o_mouse_que_volta_sem_o_teclado_leva_a_tabela_do_perfil(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mesa = _Mesa(tmp_path, monkeypatch)
    mesa.daemon.config.keyboard_emulation_enabled = False
    await lifecycle._a_acl_do_login_antes_do_primeiro_no(mesa.daemon)
    mesa._partida("mouse", "_mouse_device")()
    mesa._partida("gamepad", "_gamepad_device")()
    try:
        await asyncio.sleep(0.1)
        mesa.modo(_SEM_ACL)
        assert await _ate(lambda: not mesa.abertos)
        mesa.modo(0o600)
        assert await _ate(lambda: mesa.abertos == {"mouse", "gamepad"})
        assert mesa.tabelas == 1, "o mouse que voltou não recebeu os cliques do perfil"
    finally:
        await _soltar(mesa.daemon)
