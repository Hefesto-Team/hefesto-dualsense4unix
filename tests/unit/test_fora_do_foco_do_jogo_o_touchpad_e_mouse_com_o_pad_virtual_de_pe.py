"""D-2911-FORA-DO-FOCO-DO-JOGO-O-TOUCHPAD-E-DO-COMPUTADOR — o touchpad com o pad virtual de pé.

Com o pad virtual de pé e a janela em foco fora do jogo, o movimento do dedo move o cursor e o
clique do touchpad clica; com o jogo em foco o touchpad é só do pad virtual. Os botões seguem no
pad nos dois casos, o pad virtual nunca cai nem se recria, e sem foco legível nada muda.

Dois caminhos, e a régua cobre os dois. Com o sistema dono do touchpad físico (o padrão: o
libinput move e clica), quem tirava o cursor era o hub, que agarra o nó do touchpad na máscara
DualSense com jogo aberto, cego ao foco: fora do foco do jogo ele solta o nó de P1 a P4, no cabo e
no rádio. Com o leitor do Hefesto dono do cursor, o touchpad do P1 move um nó próprio.
"""
from __future__ import annotations

import ast
import asyncio
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.virtual_motion import REGISTRO
from hefesto_dualsense4unix.daemon import sensor_hub as sensor_hub_mod
from hefesto_dualsense4unix.daemon import lifecycle as lifecycle_mod
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.lifecycle import (
    FOLGA_FORA_DO_JOGO_SEC,
    LEITURA_DO_FOCO_DA_SUPRESSAO_SEC,
    Daemon,
    DaemonConfig,
)
from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub
from hefesto_dualsense4unix.daemon.subsystems import mouse
from hefesto_dualsense4unix.integrations.uinput_mouse import CursorDoToque
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils import session

JOGO = "steam_app_2455140"
AREA_DE_TRABALHO = "cosmic-files"
A_INTERFACE = "hefesto-dualsense4unix"
PRAZO_S = 5.0


class _Relogio:
    def __init__(self) -> None:
        self.agora = 1000.0

    def monotonic(self) -> float:
        return self.agora

    def passa(self, seg: float) -> None:
        self.agora += seg


@pytest.fixture
def relogio(monkeypatch: pytest.MonkeyPatch) -> _Relogio:
    falso = _Relogio()
    monkeypatch.setattr(lifecycle_mod, "time", SimpleNamespace(monotonic=falso.monotonic))
    return falso


@pytest.fixture(autouse=True)
def _sem_jogos_de_janela(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "hefesto_dualsense4unix.integrations.jogos_locais.jogos_de_janela_prontos", lambda: []
    )


def _foco(daemon: Daemon, classe: str | None) -> None:
    daemon.store.record_window_detect_read("x11", classe)


def _passa_e_segue(daemon: Daemon, relogio: _Relogio, seg: float) -> bool:
    relogio.passa(seg)
    return daemon.seguir_o_foco_no_toque()


def _fora_ate_virar(daemon: Daemon, relogio: _Relogio) -> bool:
    daemon.seguir_o_foco_no_toque()
    return _passa_e_segue(
        daemon, relogio, FOLGA_FORA_DO_JOGO_SEC + LEITURA_DO_FOCO_DA_SUPRESSAO_SEC
    )


def test_o_toque_nasce_do_pad_e_a_area_de_trabalho_o_leva_ao_computador(
    relogio: _Relogio,
) -> None:
    daemon = Daemon(controller=FakeController())
    assert daemon._toque_do_computador is False
    _foco(daemon, AREA_DE_TRABALHO)
    assert _fora_ate_virar(daemon, relogio) is True
    _foco(daemon, JOGO)
    assert _passa_e_segue(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC) is False


@pytest.mark.parametrize("fora", [AREA_DE_TRABALHO, A_INTERFACE, "firefox"])
def test_qualquer_janela_fora_do_jogo_leva_o_toque_ao_computador(
    relogio: _Relogio, fora: str
) -> None:
    daemon = Daemon(controller=FakeController())
    _foco(daemon, fora)
    assert _fora_ate_virar(daemon, relogio) is True


def test_o_pisca_do_alt_tab_nao_leva_o_toque(relogio: _Relogio) -> None:
    daemon = Daemon(controller=FakeController())
    _foco(daemon, AREA_DE_TRABALHO)
    daemon.seguir_o_foco_no_toque()
    assert _passa_e_segue(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC) is False
    _foco(daemon, JOGO)
    _passa_e_segue(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC)
    _foco(daemon, AREA_DE_TRABALHO)
    assert _passa_e_segue(daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC) is False
    assert daemon._toque_do_computador is False


@pytest.mark.parametrize("cega", [None, "unknown"])
def test_sem_leitura_do_foco_o_toque_fica_como_esta(relogio: _Relogio, cega: str | None) -> None:
    daemon = Daemon(controller=FakeController())
    _foco(daemon, AREA_DE_TRABALHO)
    _fora_ate_virar(daemon, relogio)
    daemon.store.record_window_detect_read("x11", cega, reason="sem_foco")
    assert _passa_e_segue(daemon, relogio, 5.0) is True
    assert _passa_e_segue(daemon, relogio, 5.0) is True

    outro = Daemon(controller=FakeController())
    outro.store.record_window_detect_read("x11", cega, reason="sem_foco")
    assert _fora_ate_virar(outro, relogio) is False


def test_a_janela_do_cliente_da_steam_nao_toma_o_toque(relogio: _Relogio) -> None:
    """D-1510-A-JANELA-DA-STEAM-NAO-TOMA-O-TOQUE: a Steam conta como jogo, o toque é o cursor."""
    daemon = Daemon(controller=FakeController())
    _foco(daemon, "steam")
    assert _fora_ate_virar(daemon, relogio) is True


class _Leitor:
    ponteiro_do_sistema = False

    def __init__(self) -> None:
        self.dedo = (0, 0)
        self.apertado = False

    def consume_motion(self) -> tuple[int, int]:
        dx, dy = self.dedo
        self.dedo = (0, 0)
        return dx, dy

    def regions_pressed(self) -> frozenset[str]:
        return frozenset({"touchpad_middle_press"}) if self.apertado else frozenset()


class _No:
    def __init__(self) -> None:
        self.eventos: list[tuple[str, int]] = []

    def emit(self, codigo: str, valor: int, syn: bool = True) -> None:
        self.eventos.append((codigo, valor))

    def syn(self) -> None:
        pass

    def destroy(self) -> None:
        pass

    def esquerdo(self) -> int:
        valores = [v for c, v in self.eventos if c == "BTN_LEFT"]
        return valores[-1] if valores else 0

    def andou(self) -> bool:
        return any(c in ("REL_X", "REL_Y") for c, _v in self.eventos)


class _Codigos:
    def __getattr__(self, nome: str) -> str:
        if nome.startswith(("KEY_", "BTN_", "REL_")):
            return nome
        raise AttributeError(nome)


async def _esperar(condicao: Callable[[], bool], o_que: str) -> None:
    limite = time.monotonic() + PRAZO_S
    while not condicao():
        if time.monotonic() >= limite:
            pytest.fail(f"em {PRAZO_S:.0f} s não aconteceu: {o_que}")
        await asyncio.sleep(0.01)


def _estados(n: int) -> list[ControllerState]:
    return [
        ControllerState(battery_pct=80, l2_raw=0, r2_raw=0, connected=True, transport="usb")
        for _ in range(n)
    ]


class _Mesa:
    """O laço de verdade com o pad virtual de pé, o mouse do desktop e o leitor de mentira."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, *, com_leitor: bool = True) -> None:
        monkeypatch.setattr(lifecycle_mod, "INPUT_GRACE_SEC", 0.0)
        monkeypatch.setattr(lifecycle_mod, "FOLGA_FORA_DO_JOGO_SEC", 0.05)
        monkeypatch.setattr(lifecycle_mod, "LEITURA_DO_FOCO_DA_SUPRESSAO_SEC", 0.01)
        monkeypatch.setattr(session, "load_paused_state", lambda: False)
        self.pad = MagicMock()
        self.no = _No()
        self.leitor = _Leitor()
        self.daemon = Daemon(
            controller=FakeController(transport="usb", states=_estados(4000)),
            config=DaemonConfig(
                poll_hz=200,
                ipc_enabled=False,
                udp_enabled=False,
                autoswitch_enabled=False,
                mouse_emulation_enabled=False,
                keyboard_emulation_enabled=False,
            ),
        )
        self.com_leitor = com_leitor
        self.nos_criados = 0

        def _start(cursor: CursorDoToque) -> bool:
            cursor._device, cursor._uinput_mod = self.no, _Codigos()
            self.nos_criados += 1
            return True

        monkeypatch.setattr(CursorDoToque, "start", _start)
        monkeypatch.setattr(CursorDoToque, "stop", lambda cursor: setattr(cursor, "_device", None))
        monkeypatch.setattr(self.daemon, "_evdev_buttons_once", lambda: frozenset({"cross"}))
        monkeypatch.setattr(self.daemon, "_dispatch_gamepad_emulation", lambda *a, **k: None)
        self.tarefa: asyncio.Task[Any] | None = None

    def foco(self, classe: str | None) -> None:
        _foco(self.daemon, classe)

    def dedo(self, dx: int, dy: int) -> None:
        self.leitor.dedo = (dx, dy)

    async def __aenter__(self) -> _Mesa:
        self.tarefa = asyncio.create_task(self.daemon.run())
        await _esperar(lambda: self.daemon.store.counter("poll.tick") > 5, "o laço rodar")
        self.daemon._gamepad_device = self.pad
        if self.com_leitor:
            self.daemon._touchpad_reader = self.leitor
        return self

    async def __aexit__(self, *_: object) -> None:
        self.daemon.stop()
        assert self.tarefa is not None
        await self.tarefa


@pytest.mark.asyncio
async def test_fora_do_jogo_o_dedo_move_o_cursor_e_o_clique_clica(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """D-2911-FORA-DO-FOCO-DO-JOGO-O-TOUCHPAD-E-DO-COMPUTADOR."""
    async with _Mesa(monkeypatch) as mesa:
        mesa.foco(AREA_DE_TRABALHO)
        await _esperar(lambda: mesa.daemon._toque_do_computador, "o toque virar do computador")
        mesa.dedo(40, 25)
        await _esperar(mesa.no.andou, "o cursor andar")
        mesa.leitor.apertado = True
        await _esperar(lambda: mesa.no.esquerdo() == 1, "o clique apertar")
        mesa.leitor.apertado = False
        await _esperar(lambda: mesa.no.esquerdo() == 0, "o clique soltar")
        assert mesa.daemon._gamepad_device is mesa.pad


@pytest.mark.asyncio
async def test_com_o_jogo_em_foco_nada_vai_ao_mouse_e_o_clique_solta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _Mesa(monkeypatch) as mesa:
        mesa.foco(AREA_DE_TRABALHO)
        await _esperar(lambda: mesa.daemon._toque_do_computador, "o toque virar do computador")
        mesa.leitor.apertado = True
        await _esperar(lambda: mesa.no.esquerdo() == 1, "o clique apertar")
        mesa.foco(JOGO)
        await _esperar(lambda: mesa.no.esquerdo() == 0, "o clique soltar com o jogo em foco")
        assert mesa.daemon._toque_do_computador is False
        antes = len(mesa.no.eventos)
        mesa.dedo(90, 90)
        await asyncio.sleep(0.15)
        assert len(mesa.no.eventos) == antes, "o dedo no jogo não chega ao mouse"
        assert mesa.leitor.dedo == (0, 0), "o movimento se perde, não acumula para depois"


@pytest.mark.asyncio
async def test_o_jogo_em_foco_desde_o_começo_deixa_o_toque_no_pad(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _Mesa(monkeypatch) as mesa:
        mesa.foco(JOGO)
        await asyncio.sleep(0.15)
        mesa.dedo(40, 25)
        mesa.leitor.apertado = True
        await asyncio.sleep(0.15)
        assert mesa.no.eventos == []


@pytest.mark.asyncio
async def test_so_o_touchpad_muda_de_dono_os_botoes_seguem_no_pad(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _Mesa(monkeypatch) as mesa:
        mesa.foco(AREA_DE_TRABALHO)
        await _esperar(lambda: mesa.daemon._toque_do_computador, "o toque virar do computador")
        await asyncio.sleep(0.15)
        assert mesa.no.eventos == [], "o cross do pad não vira clique do mouse"
        assert mesa.daemon._gamepad_device is mesa.pad


@pytest.mark.asyncio
async def test_sem_leitor_de_touchpad_o_toque_vira_e_o_no_nao_nasce(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _Mesa(monkeypatch, com_leitor=False) as mesa:
        mesa.foco(AREA_DE_TRABALHO)
        await _esperar(lambda: mesa.daemon.toque_do_computador, "o toque virar do computador")
        await asyncio.sleep(0.1)
        assert mesa.no.eventos == []
        assert mesa.nos_criados == 0


@pytest.mark.asyncio
async def test_o_nó_nasce_uma_vez_e_cai_com_o_pad_virtual(monkeypatch: pytest.MonkeyPatch) -> None:
    async with _Mesa(monkeypatch) as mesa:
        mesa.foco(AREA_DE_TRABALHO)
        await _esperar(lambda: mesa.daemon._toque_do_computador, "o toque virar do computador")
        mesa.leitor.apertado = True
        await _esperar(lambda: mesa.no.esquerdo() == 1, "o clique apertar")
        mesa.foco(JOGO)
        await _esperar(lambda: mesa.no.esquerdo() == 0, "o clique soltar")
        mesa.foco(AREA_DE_TRABALHO)
        await _esperar(lambda: mesa.no.esquerdo() == 1, "o clique apertar de novo")
        assert mesa.nos_criados == 1, "o alt-tab não recria o nó"
        mesa.daemon._gamepad_device = None
        await _esperar(lambda: mesa.daemon._cursor_do_desktop is None, "o nó cair com o pad")
        assert mesa.no.esquerdo() == 0
        assert mesa.daemon._toque_do_computador is False


@pytest.mark.asyncio
async def test_o_modo_jogo_ligado_pelo_gesto_cala_o_toque_do_computador(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _Mesa(monkeypatch) as mesa:
        mesa.daemon._emulation_suppressed = True
        mesa.foco(AREA_DE_TRABALHO)
        await asyncio.sleep(0.2)
        mesa.dedo(40, 25)
        mesa.leitor.apertado = True
        await asyncio.sleep(0.15)
        assert mesa.no.eventos == []
        assert mesa.daemon._toque_do_computador is False


@pytest.mark.asyncio
async def test_o_sistema_dono_do_cursor_o_no_nao_nasce_e_nada_dobra(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _Mesa(monkeypatch) as mesa:
        mesa.leitor.ponteiro_do_sistema = True
        mesa.foco(AREA_DE_TRABALHO)
        await _esperar(lambda: mesa.daemon._toque_do_computador, "o toque virar do computador")
        mesa.dedo(40, 25)
        mesa.leitor.apertado = True
        await asyncio.sleep(0.15)
        assert mesa.nos_criados == 0, "o sistema já move e clica: o nó próprio sobra"
        assert mesa.no.eventos == []


@pytest.mark.asyncio
async def test_pausado_o_toque_volta_ao_pad_e_o_clique_solta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _Mesa(monkeypatch) as mesa:
        mesa.foco(AREA_DE_TRABALHO)
        await _esperar(lambda: mesa.daemon.toque_do_computador, "o toque virar do computador")
        mesa.leitor.apertado = True
        await _esperar(lambda: mesa.no.esquerdo() == 1, "o clique apertar")
        mesa.daemon._paused = True
        await _esperar(lambda: not mesa.daemon.toque_do_computador, "o toque voltar ao pad")
        await _esperar(lambda: mesa.no.esquerdo() == 0, "o clique soltar na pausa")


def test_o_helper_do_desktop_nunca_levanta_e_nada_faz_sem_leitor() -> None:
    vazio = SimpleNamespace(_cursor_do_desktop=None, _touchpad_reader=None)
    mouse.dispatch_touchpad_no_desktop(vazio)
    mouse.soltar_o_touchpad_do_desktop(vazio, destruir=True)
    assert vazio._cursor_do_desktop is None
    quebrado = SimpleNamespace(_cursor_do_desktop=False, _touchpad_reader=SimpleNamespace())
    mouse.dispatch_touchpad_no_desktop(quebrado)


def test_o_laco_decide_o_toque_depois_da_supressao_e_nao_descarta_antes() -> None:
    raiz = Path(__file__).resolve().parents[2]
    fonte = raiz / "src" / "hefesto_dualsense4unix" / "daemon" / "lifecycle.py"
    laco = next(
        no
        for no in ast.walk(ast.parse(fonte.read_text(encoding="utf-8")))
        if isinstance(no, ast.AsyncFunctionDef) and no.name == "_poll_loop"
    )

    def linhas(attr: str) -> list[int]:
        return [
            no.lineno
            for no in ast.walk(laco)
            if isinstance(no, ast.Call)
            and isinstance(no.func, ast.Attribute)
            and no.func.attr == attr
        ]

    segue_a_supressao = linhas("seguir_o_foco_na_supressao")
    segue_o_toque = linhas("seguir_o_foco_no_toque")
    assert segue_a_supressao and segue_o_toque
    assert min(segue_a_supressao) < min(segue_o_toque)


_PECAS = (
    ("aa:bb:cc:00:00:01", "usb"),
    ("aa:bb:cc:00:00:02", "bt"),
    ("aa:bb:cc:00:00:03", "usb"),
    ("aa:bb:cc:00:00:04", "bt"),
)
_UNIQS = tuple(u for u, _ in _PECAS)


class _LeitorDoHub:
    """O leitor do nó do touchpad que o hub agarra: guarda o estado do grab."""

    def __init__(self) -> None:
        self.grab_state = "off"

    def start(self) -> bool:
        return True

    def stop(self) -> None:
        self.grab_state = "off"

    def touch_state(self) -> Any:
        return SimpleNamespace(touching=False, pontos=())

    def regions_pressed(self) -> frozenset[str]:
        return frozenset()

    def set_grab(self, querido: bool) -> bool:
        self.grab_state = "held" if querido else "off"
        return True


class _Handler(IpcHandlersMixin):
    """O handler de verdade sobre o Daemon de verdade: o que o IPC monta no primeiro uso."""

    store: Any
    daemon: Any

    def __init__(self, daemon: Daemon) -> None:
        self.daemon = daemon
        self.store = daemon.store
        self._sensor_hub = None


class _MesaDoHub:
    """O hub real, o handler real e o Daemon real: o jogo do usuário aberto, o pad virtual de pé."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, *, nativo: bool = False) -> None:
        REGISTRO.limpar()
        self.leitores: dict[str, _LeitorDoHub] = {}
        mesa = self

        class _HubDaMesa(SensorHub):
            def __init__(self) -> None:
                super().__init__(
                    motion_factory=lambda uniq, node: SimpleNamespace(
                        start=lambda: True, stop=lambda: None
                    ),
                    touch_factory=mesa._novo_leitor,
                    gamepad_factory=lambda uniq, node: SimpleNamespace(
                        start=lambda: True, stop=lambda: None
                    ),
                    descobrir_motion=dict,
                    descobrir_touch=lambda: {u: Path(f"/dev/input/event-{u}") for u in _UNIQS},
                    descobrir_gamepad=dict,
                    auto_manutencao=False,
                )

        monkeypatch.setattr(sensor_hub_mod, "SensorHub", _HubDaMesa)
        self.daemon = Daemon(
            controller=FakeController(),
            config=DaemonConfig(gamepad_emulation_enabled=True, gamepad_flavor="dualsense"),
        )
        self.daemon._game_signal = SimpleNamespace(authority="game")
        monkeypatch.setattr(self.daemon, "is_native_mode", lambda: nativo)
        self.hub = _Handler(self.daemon)._garantir_sensor_hub()
        self.hub._watch = SimpleNamespace(poll=lambda: False)
        for uniq in _UNIQS:
            self.hub.leitura(uniq)

    def _novo_leitor(self, uniq: str, _node: Any) -> _LeitorDoHub:
        self.leitores[uniq] = _LeitorDoHub()
        return self.leitores[uniq]

    def segurados(self) -> set[str]:
        self.hub.reconciliar()
        return {u for u, leitor in self.leitores.items() if leitor.grab_state == "held"}


@pytest.fixture
def mesa_do_hub(monkeypatch: pytest.MonkeyPatch) -> Any:
    yield _MesaDoHub(monkeypatch)
    REGISTRO.limpar()


def test_fora_do_foco_do_jogo_o_hub_solta_o_touchpad_de_todos_ao_sistema(
    relogio: _Relogio, mesa_do_hub: _MesaDoHub
) -> None:
    """D-2911-FORA-DO-FOCO-DO-JOGO-O-TOUCHPAD-E-DO-COMPUTADOR, com o sistema dono do cursor.

    A autoridade do jogo segue `game` (o jogo aberto atrás); de P1 a P4, no cabo e no rádio.
    """
    mesa = mesa_do_hub
    _foco(mesa.daemon, JOGO)
    mesa.daemon.seguir_o_foco_no_toque()
    assert mesa.segurados() == set(_UNIQS), "com o jogo em foco o dedo vai ao jogo"
    relogio.passa(LEITURA_DO_FOCO_DA_SUPRESSAO_SEC)
    _foco(mesa.daemon, AREA_DE_TRABALHO)
    assert _fora_ate_virar(mesa.daemon, relogio) is True
    assert mesa.segurados() == set(), "fora do foco do jogo o touchpad segue agarrado"
    _foco(mesa.daemon, JOGO)
    _passa_e_segue(mesa.daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC)
    assert mesa.segurados() == set(_UNIQS), "a volta ao jogo não devolve o dedo ao jogo"


def test_o_pisca_do_alt_tab_nao_solta_o_touchpad(
    relogio: _Relogio, mesa_do_hub: _MesaDoHub
) -> None:
    mesa = mesa_do_hub
    _foco(mesa.daemon, AREA_DE_TRABALHO)
    _passa_e_segue(mesa.daemon, relogio, LEITURA_DO_FOCO_DA_SUPRESSAO_SEC)
    assert mesa.segurados() == set(_UNIQS)


def test_sem_foco_legivel_o_touchpad_segue_com_o_jogo(
    relogio: _Relogio, mesa_do_hub: _MesaDoHub
) -> None:
    mesa = mesa_do_hub
    mesa.daemon.store.record_window_detect_read("x11", None, reason="sem_foco")
    _fora_ate_virar(mesa.daemon, relogio)
    assert mesa.segurados() == set(_UNIQS)


def test_no_nativo_o_toque_segue_do_jogo_fora_do_foco(
    relogio: _Relogio, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D-2411-NO-NATIVO-COM-JOGO-O-TOQUE-E-DO-JOGO segue como estava: sem pad, sem foco."""
    mesa = _MesaDoHub(monkeypatch, nativo=True)
    try:
        _foco(mesa.daemon, AREA_DE_TRABALHO)
        _fora_ate_virar(mesa.daemon, relogio)
        assert mesa.segurados() == set(_UNIQS)
    finally:
        REGISTRO.limpar()


class _HubDaZona:
    """O hub que a rota de zonas pergunta: o dedo na zona de cima, contando cada pedido."""

    def __init__(self) -> None:
        self.pedidos = 0

    def toque_da_peca(self, uniq: str) -> Any:
        from hefesto_dualsense4unix.core.evdev_reader import PontoDeToque, TouchState

        self.pedidos += 1
        ponto = PontoDeToque(slot=0, x=640, y=60, identidade=10)
        return TouchState(
            touching=True, x=640, y=60, largura=1920, altura=1080, pontos=(ponto,)
        ), False


@pytest.mark.parametrize("uniq", _UNIQS, ids=[f"p{n + 1}" for n in range(4)])
def test_fora_do_foco_do_jogo_a_rota_de_zonas_cede_o_touchpad(uniq: str) -> None:
    """D-2911-FORA-DO-FOCO-DO-JOGO-O-TOUCHPAD-E-DO-COMPUTADOR na rota do perfil (modo Xbox).

    A rota renova o agarre do nó a cada pedido; fora do foco do jogo a rota não pede o dedo, o
    agarre vence e o sistema move e clica. Com o jogo em foco, a zona aperta como antes.
    """
    from hefesto_dualsense4unix.core import roteador_de_movimento as rot
    from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
    from hefesto_dualsense4unix.profiles.schema import ProfileMovimentoConfig

    store = SimpleNamespace()
    rot.definir_ativo(store, rot.montar(ProfileMovimentoConfig(toque="zonas")))
    hub = _HubDaZona()
    daemon = SimpleNamespace(
        store=store, _garantir_sensor_hub=lambda: hub, _cursor_do_toque=None,
        toque_do_computador=False,
    )
    no_jogo, _l2 = gp.aplicar_o_toque(
        daemon, rot.ativo(store), uniq=uniq, botoes=frozenset(), l2=0
    )
    assert "dpad_up" in no_jogo and hub.pedidos == 1
    daemon.toque_do_computador = True
    fora, _l2 = gp.aplicar_o_toque(daemon, rot.ativo(store), uniq=uniq, botoes=frozenset(), l2=0)
    assert fora == frozenset(), "fora do jogo o dedo virou botão do pad"
    assert hub.pedidos == 1, "fora do jogo a rota renovou o agarre do touchpad"
