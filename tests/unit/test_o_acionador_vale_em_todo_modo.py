from __future__ import annotations

import asyncio
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.evdev_reader import EvdevSnapshot
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.daemon.subsystems import mouse, poll
from hefesto_dualsense4unix.daemon.subsystems.coop import CoopManager, _SecondaryPlayer
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils.maquina import MaquinaConfig
from tests.unit.test_os_acionadores_usb_entram_como_botoes import (
    CHAVE,
    NOME,
    PEDAL,
    TECLA_1,
    UNIQS,
    _Acionador,
    _pad,
    _sys_de_mentira,
)

MODOS = ("dualsense", "xbox", "navegacao", "nativo", "steam_input")
NO_PAD = ("dualsense", "xbox")
VIAS = ("usb", "bt")
SEGURADOS = frozenset({"cross", "l2_btn"})


def _declaracao(controle: str | None) -> MaquinaConfig:
    declarado = {} if controle is None else {CHAVE: {
        "nome": NOME, "controle": controle,
        "teclas": {str(TECLA_1): "cross", str(PEDAL): "l2"}}}
    return MaquinaConfig.model_validate({"acionadores": declarado})


def _apertar_os_dois(aparelho: _Acionador) -> None:
    aparelho.apertar(TECLA_1)
    aparelho.apertar(PEDAL)


class _LeitorDoControle:

    def __init__(self) -> None:
        self.botoes: frozenset[str] = frozenset()
        self.l2 = 0

    def is_available(self) -> bool:
        return True

    def snapshot(self) -> EvdevSnapshot:
        return EvdevSnapshot(buttons_pressed=self.botoes, l2_raw=self.l2)


class _Hub:

    def __init__(self) -> None:
        self.leitores: dict[str, _LeitorDoControle] = {}

    def entradas(self, uniq: str) -> dict[str, Any] | None:
        leitor = self.leitores.get(uniq)
        if leitor is None:
            return None
        return {"buttons": sorted(leitor.botoes), "lx": 128, "ly": 128, "rx": 128, "ry": 128,
                "l2_raw": leitor.l2, "r2_raw": 0}


class _Mesa:

    def __init__(self, tmp_path: Path, modo: str, alvo: int, conectados: int = 4) -> None:
        self.aparelho = _Acionador()
        self.agora = 0.0
        self.em_jogo = True
        self.modo = modo
        self.leitores = {u: _LeitorDoControle() for u in UNIQS}
        self.hub = _Hub()
        self.ponte = gp.PonteDosAcionadores(
            raiz=_sys_de_mentira(tmp_path / "input"), abrir=lambda _e: self.aparelho,
            relogio=lambda: self.agora)
        self.daemon = SimpleNamespace(
            store=StateStore(),
            controller=SimpleNamespace(primary_uniq=UNIQS[0], alvos_conectados=self._na_mesa),
            config=SimpleNamespace(coop_enabled=True, gamepad_flavor=modo),
            identity_registry=None, _hotkey_manager=None, _coop_manager=None,
            _gamepad_device=None, _mouse_device=None, _keyboard_device=None,
            _paused=False, _native_mode=modo in ("nativo", "steam_input"),
            _emulation_suppressed=False, appid_em_cena=None,
            _maquina=_declaracao(UNIQS[alvo]), _ponte_dos_acionadores=self.ponte,
            _janela_de_jogo_em_foco=lambda: self.em_jogo,
            _garantir_sensor_hub=lambda: self.hub)
        self.conectados = list(UNIQS[:conectados])
        if modo == "steam_input":
            self.daemon.appid_em_cena = "570"
        if modo == "navegacao":
            self.daemon._mouse_device = object()
            self.daemon._keyboard_device = object()
        self.coop = CoopManager(cast(Any, self.daemon))
        self.daemon._coop_manager = self.coop
        self.ligar()

    def _na_mesa(self) -> dict[int, str]:
        return dict(enumerate(self.conectados))

    def ligar(self) -> None:
        self.coop._players.clear()
        self.hub.leitores.clear()
        self.daemon._gamepad_device = None
        for n, uniq in enumerate(self.conectados):
            if self.modo not in NO_PAD:
                if n:
                    self.hub.leitores[uniq] = self.leitores[uniq]
            elif n == 0:
                self.daemon._gamepad_device = _pad(self.modo)[0]
            else:
                self.coop._players[uniq] = _SecondaryPlayer(
                    identity=uniq, evdev_path=f"/dev/input/event{n + 10}",
                    reader=cast(Any, self.leitores[uniq]), player_index=n + 1,
                    vpad=_pad(self.modo)[0])

    def tique(self) -> None:
        self.agora += gp.OLHAR_O_FOCO_A_CADA_S
        gp.andar_os_acionadores(self.daemon)

    def preso(self) -> bool:
        return bool(self.aparelho.preso)


@pytest.fixture
def mesas(tmp_path: Path) -> Any:
    criadas: list[_Mesa] = []

    def montar(modo: str, alvo: int, conectados: int = 4) -> _Mesa:
        mesa = _Mesa(tmp_path / f"m{len(criadas)}", modo, alvo, conectados)
        criadas.append(mesa)
        return mesa

    yield montar
    for mesa in criadas:
        mesa.ponte.parar()




@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("alvo", range(4))
def test_o_aparelho_so_se_prende_com_quem_entregue(mesas: Any, modo: str, alvo: int) -> None:
    mesa = mesas(modo, alvo)
    mesa.tique()
    entrega = modo in ("dualsense", "xbox", "navegacao")
    assert mesa.preso() is entrega, f"{modo}/P{alvo + 1}: preso={mesa.preso()}"
    mesa.em_jogo = False
    mesa.tique()
    assert not mesa.preso(), "fora do jogo o aparelho é do sistema"


@pytest.mark.parametrize("modo", NO_PAD)
@pytest.mark.parametrize("alvo", (1, 2, 3))
@pytest.mark.parametrize("suspensa", (False, True))
def test_o_controle_de_fora_com_pad_do_jogo_prende_o_aparelho(
    mesas: Any, modo: str, alvo: int, suspensa: bool,
) -> None:
    mesa = mesas(modo, alvo)
    mesa.coop._players[UNIQS[alvo]].externo = True
    mesa.daemon._emulation_suppressed = suspensa
    mesa.tique()
    assert mesa.preso(), f"{modo}/P{alvo + 1} de fora: a tecla iria ao jogo e ao pad"
    mesa.coop._players[UNIQS[alvo]].a_espera = True
    mesa.tique()
    assert not mesa.preso(), "o pad à espera do lugar não entrega"


@pytest.mark.parametrize("modo", NO_PAD)
def test_o_de_fora_que_dirige_o_p1_prende_o_aparelho(mesas: Any, modo: str) -> None:
    mesa = mesas(modo, 1, conectados=1)
    mesa.daemon.controller.primary_uniq = None
    de_fora = mesa.coop._players[UNIQS[1]] = _SecondaryPlayer(
        identity=UNIQS[1], evdev_path="/dev/input/event31", reader=cast(Any, _LeitorDoControle()),
        player_index=1, vpad=mesa.daemon._gamepad_device, externo=True, no_p1=True)
    mesa.tique()
    assert mesa.preso(), f"{modo}: o de fora no P1 entrega a tecla ao pad do P1"
    de_fora.vpad = None
    mesa.tique()
    assert not mesa.preso()


@pytest.mark.parametrize("alvo", range(4))
def test_com_a_emulacao_suspensa_pelo_jogo_o_aparelho_se_solta(mesas: Any, alvo: int) -> None:
    mesa = mesas("navegacao", alvo)
    mesa.tique()
    assert mesa.preso()
    mesa.daemon._emulation_suppressed = True
    mesa.tique()
    assert not mesa.preso()
    mesa.daemon._emulation_suppressed = False
    mesa.daemon._paused = True
    mesa.tique()
    assert not mesa.preso(), "na pausa ninguém entrega"


@pytest.mark.parametrize("modo", NO_PAD)
@pytest.mark.parametrize("alvo", range(4))
def test_o_controle_que_sai_e_volta_leva_o_grab_junto(mesas: Any, modo: str, alvo: int) -> None:
    mesa = mesas(modo, alvo, conectados=alvo)
    mesa.tique()
    assert not mesa.preso(), "sem o controle (e sem o pad dele) ninguém entrega a tecla"
    for conectados, preso in ((4, True), (alvo, False), (4, True)):
        mesa.conectados = list(UNIQS[:conectados])
        mesa.ligar()
        mesa.tique()
        assert mesa.preso() is preso, f"{modo}/P{alvo + 1} com {conectados} controles"


@pytest.mark.parametrize("modo", MODOS)
def test_o_acionador_declarado_depois_do_controle_tambem_segue_a_regra(
    mesas: Any, modo: str,
) -> None:
    mesa = mesas(modo, 2)
    mesa.daemon._maquina = _declaracao(None)
    mesa.tique()
    mesa.daemon._maquina = _declaracao(UNIQS[2])
    mesa.tique()
    assert mesa.preso() is (modo in ("dualsense", "xbox", "navegacao"))




def _leituras(mesa: _Mesa, uniq: str) -> tuple[frozenset[str], int, frozenset[str]]:
    entradas = poll.entradas_de_cada_controle(mesa.daemon)[uniq]
    dos_atalhos = poll.botoes_de_cada_controle(mesa.daemon, frozenset())[uniq]
    return entradas.botoes, entradas.l2, dos_atalhos


@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize("alvo", (1, 2, 3))
def test_nos_outros_a_tecla_vale_o_botao_do_proprio_controle(
    mesas: Any, modo: str, alvo: int,
) -> None:
    uniq = UNIQS[alvo]
    pela_mao = mesas(modo, alvo)
    pela_mao.tique()
    pela_mao.leitores[uniq].botoes, pela_mao.leitores[uniq].l2 = SEGURADOS, 255
    pela_tecla = mesas(modo, alvo)
    pela_tecla.tique()
    _apertar_os_dois(pela_tecla.aparelho)
    pela_tecla.tique()
    assert _leituras(pela_tecla, uniq) == _leituras(pela_mao, uniq) == (SEGURADOS, 255, SEGURADOS)
    for outro in UNIQS[1:]:
        if outro != uniq:
            assert _leituras(pela_tecla, outro) == (frozenset(), 0, frozenset())
    assert sorted(mouse.botoes_dos_outros_controles(pela_tecla.daemon)) == sorted(
        mouse.botoes_dos_outros_controles(pela_mao.daemon))


@pytest.mark.parametrize("modo", ("navegacao", "dualsense"))
def test_o_toque_curto_chega_uma_vez_a_quem_le_fora_do_pad(mesas: Any, modo: str) -> None:
    mesa = mesas(modo, 1)
    mesa.tique()
    mesa.aparelho.apertar(TECLA_1)
    mesa.aparelho.apertar(TECLA_1, 0)
    mesa.tique()
    assert "cross" in _leituras(mesa, UNIQS[1])[0], "o toque vale o tique inteiro"
    assert "cross" in _leituras(mesa, UNIQS[1])[2], "e cada leitor do tique o vê"
    mesa.tique()
    assert "cross" not in _leituras(mesa, UNIQS[1])[0]


@pytest.mark.parametrize("modo", NO_PAD)
def test_o_controle_que_sai_perde_a_tecla_e_a_recebe_ao_voltar(mesas: Any, modo: str) -> None:
    mesa = mesas(modo, 3)
    mesa.tique()
    _apertar_os_dois(mesa.aparelho)
    mesa.tique()
    assert _leituras(mesa, UNIQS[3])[0] == SEGURADOS
    mesa.conectados = list(UNIQS[:3])
    mesa.ligar()
    mesa.tique()
    assert UNIQS[3] not in poll.entradas_de_cada_controle(mesa.daemon)
    mesa.conectados = list(UNIQS)
    mesa.ligar()
    mesa.tique()
    assert _leituras(mesa, UNIQS[3])[0] == SEGURADOS


def test_a_declaracao_que_sai_leva_o_botao_das_leituras(mesas: Any) -> None:
    mesa = mesas("navegacao", 2)
    mesa.tique()
    _apertar_os_dois(mesa.aparelho)
    mesa.tique()
    assert _leituras(mesa, UNIQS[2])[0] == SEGURADOS
    mesa.daemon._maquina = _declaracao(None)
    mesa.tique()
    assert _leituras(mesa, UNIQS[2]) == (frozenset(), 0, frozenset())




TIQUES = 4


async def _o_que_o_laco_entrega(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, modo: str, via: str, pela_tecla: bool,
) -> dict[str, Any]:
    from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig

    monkeypatch.setattr("hefesto_dualsense4unix.daemon.lifecycle.INPUT_GRACE_SEC", 0.0)
    monkeypatch.setattr("hefesto_dualsense4unix.daemon.lifecycle._a_fabrica_do_supervisor",
                        lambda: lambda daemon: None)
    monkeypatch.setattr("hefesto_dualsense4unix.utils.maquina.carregar_maquina",
                        lambda: _declaracao(UNIQS[0]))
    monkeypatch.setattr(Daemon, "_garantir_sensor_hub", lambda self: None)
    visto: dict[str, Any] = {}

    def guardar(nome: str, valor: Any) -> None:
        visto[nome] = valor

    def mouse_(self: Any, state: Any, botoes: frozenset[str]) -> None:
        guardar("mouse", botoes)

    def pad_(self: Any, state: Any, botoes: frozenset[str]) -> None:
        guardar("pad", botoes)

    teclado_original = mouse.botoes_para_o_teclado
    tabela_original = mouse.despachar_no_jogo
    atalhos_original = poll.observar_os_atalhos

    def teclado_(daemon: Any, botoes: frozenset[str], maos: Any = None) -> frozenset[str]:
        saida = teclado_original(daemon, botoes, maos)
        guardar("teclado", saida)
        return saida

    def tabela_(daemon: Any, state: Any, botoes: frozenset[str], **kw: Any) -> Any:
        guardar("tabela", (botoes, kw.get("gatilhos")))
        return tabela_original(daemon, state, botoes, **kw)

    def atalhos_(daemon: Any, botoes: frozenset[str], **kw: Any) -> Any:
        guardar("atalhos", botoes)
        return atalhos_original(daemon, botoes, **kw)

    monkeypatch.setattr(Daemon, "_dispatch_mouse_emulation", mouse_)
    monkeypatch.setattr(Daemon, "_dispatch_gamepad_emulation", pad_)
    monkeypatch.setattr(mouse, "botoes_para_o_teclado", teclado_)
    monkeypatch.setattr(mouse, "despachar_no_jogo", tabela_)
    monkeypatch.setattr(poll, "observar_os_atalhos", atalhos_)

    leitor = _LeitorDoControle()
    estado = ControllerState(battery_pct=80, l2_raw=0, r2_raw=0, connected=True,
                             transport=cast(Any, via))
    controle = FakeController(transport=cast(Any, via), states=[estado])
    controle.primary_uniq = UNIQS[0]  # type: ignore[attr-defined]
    controle._evdev = leitor  # type: ignore[attr-defined]
    daemon = Daemon(controller=controle, config=DaemonConfig(
        poll_hz=200, ipc_enabled=False, udp_enabled=False, autoswitch_enabled=False,
        mouse_emulation_enabled=False, keyboard_emulation_enabled=False))
    aparelho = _Acionador()
    ponte = gp.PonteDosAcionadores(raiz=_sys_de_mentira(tmp_path / "input"),
                                   abrir=lambda _e: aparelho)
    daemon._ponte_dos_acionadores = ponte  # type: ignore[attr-defined]
    rodando = asyncio.create_task(daemon.run())
    limite = time.monotonic() + 8.0

    async def tiques(contador: str, n: int) -> None:
        alvo = daemon.store.counter(contador) + n
        while daemon.store.counter(contador) < alvo and time.monotonic() < limite:
            await asyncio.sleep(0.005)

    try:
        await tiques("poll.tick", 1)
        daemon._gamepad_device = (
            cast(Any, SimpleNamespace(mascara_no_jogo=modo)) if modo in NO_PAD else None)
        daemon._mouse_device = cast(Any, SimpleNamespace()) if modo == "navegacao" else None
        teclado = SimpleNamespace(dispatch=lambda *_a, **_k: None, bindings={})
        daemon._keyboard_device = cast(Any, teclado) if modo == "navegacao" else None
        daemon._native_mode = modo == "nativo"
        daemon._emulation_suppressed = False
        contador = "input.settling.tick" if modo == "nativo" else "poll.tick"
        if pela_tecla:
            _apertar_os_dois(aparelho)
        else:
            leitor.botoes = SEGURADOS
            controle._states, controle._idx = [ControllerState(
                battery_pct=80, l2_raw=255, r2_raw=0, connected=True,
                transport=cast(Any, via))], 0
        visto.clear()
        await tiques(contador, TIQUES)
    finally:
        daemon.stop()
        await rodando
        ponte.parar()
    assert time.monotonic() < limite, "o laço não andou os tiques"
    return visto


CONSUMIDORES = {
    "navegacao": ("mouse", "teclado", "tabela", "atalhos"),
    "dualsense": ("tabela", "atalhos"),
    "xbox": ("tabela", "atalhos"),
    "nativo": ("atalhos",),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("via", VIAS)
@pytest.mark.parametrize("modo", tuple(CONSUMIDORES))
async def test_no_p1_a_tecla_vale_o_botao_em_cada_consumidor_do_laco(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, modo: str, via: str,
) -> None:
    pela_mao = await _o_que_o_laco_entrega(monkeypatch, tmp_path / "pela-mao", modo, via, False)
    pela_tecla = await _o_que_o_laco_entrega(monkeypatch, tmp_path / "tecla", modo, via, True)
    for nome in CONSUMIDORES[modo]:
        assert nome in pela_mao, f"{modo}/{via}: o laço não chamou {nome}"
        assert pela_tecla.get(nome) == pela_mao[nome], (
            f"{modo}/{via} {nome}: tecla={pela_tecla.get(nome)} mão={pela_mao[nome]}")
    assert "cross" in pela_tecla["atalhos"]
    if modo in NO_PAD:
        assert "cross" not in pela_tecla["pad"], (
            "o pad soma o acionador no caminho dele, não recebe a soma do laço")
