"""«Permitir navegação» com três interruptores (01/12/2026).

Cada pílula da aba 06 (Interna, Steam, Uso geral) acende e apaga sozinha; com mais de uma acesa, a
janela da frente decide. A pílula apagada não decide nada: a Interna apagada não toma botão de P1 a
P4, e o Uso geral apagado cala o mouse e o teclado do computador. A escolha de antes migra: a
pílula da escolha antiga e o Uso geral acesos. O lar é de mentira pelo ``tests/conftest.py``.

A MORDIDA: tire ``uso_geral_vale(self)`` do ``emu_active`` do laço, ``self.interna`` do
``age()``, o Uso geral do ``_bloqueio_da_emulacao_de_desktop`` ou do ``digita`` do PS sozinho.
"""
from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Callable
from typing import Any
from unittest.mock import MagicMock

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.daemon import lifecycle as lifecycle_mod
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.lifecycle import Daemon, DaemonConfig
from hefesto_dualsense4unix.daemon.subsystems import navegacao_interna as dono
from hefesto_dualsense4unix.testing import FakeController
from hefesto_dualsense4unix.utils import session

P1 = "aa:bb:cc:00:00:01"
P2 = "aa:bb:cc:00:00:02"
P3 = "aa:bb:cc:00:00:03"
P4 = "aa:bb:cc:00:00:04"
PRAZO_S = 5.0


class _PonteQueAnota:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    def resultado(self, metodo: str, **kw: Any) -> dict[str, Any]:
        self.chamadas.append((metodo, kw))
        return {"status": "ok"}


def _gravar(nome: str, dado: dict[str, Any]) -> None:
    pasta = session.config_dir(ensure=True)
    (pasta / nome).write_text(json.dumps(dado) + "\n", encoding="utf-8")


@pytest.mark.parametrize(
    ("navegacao", "big_picture", "esperado"),
    [
        (None, None, (True, True, True)),
        ({"ligada": True, "tipo": "interna"}, None, (True, True, False)),
        ({"ligada": False, "tipo": "computador"}, None, (False, True, False)),
        ({"ligada": True, "tipo": "interna"}, {"ligado": True}, (False, True, False)),
        (None, {"ligado": True}, (False, True, False)),
        ({"ligada": True, "tipo": "interna", "interna": False, "uso_geral": True},
         {"ligado": True}, (False, True, True)),
    ],
    ids=["de-fabrica", "era-interna", "era-uso-geral", "era-steam", "so-a-steam", "guardadas"])
def test_a_escolha_de_antes_acende_a_pilula_correspondente(
    navegacao: dict[str, Any] | None, big_picture: dict[str, Any] | None,
    esperado: tuple[bool, bool, bool],
) -> None:
    if navegacao is not None:
        _gravar("navegacao_interna.flag", navegacao)
    if big_picture is not None:
        _gravar("big_picture.flag", big_picture)
    assert session.load_permitidas() == esperado


def test_a_migracao_se_grava_uma_vez_e_a_steam_desligada_nao_migra_de_novo() -> None:
    _gravar("navegacao_interna.flag", {"ligada": True, "tipo": "interna"})
    _gravar("big_picture.flag", {"ligado": True})
    nav = dono.NavegacaoInterna.da_sessao()
    assert (nav.interna, nav.uso_geral) == (False, True)
    _gravar("big_picture.flag", {"ligado": False})
    assert session.load_permitidas() == (False, True, True), (
        "a Steam apagada depois migrou de novo para a Interna")


class _Relogio:
    def __init__(self) -> None:
        self.agora = 100.0

    def __call__(self) -> float:
        return self.agora


@pytest.mark.parametrize("interna", [True, False])
def test_a_interna_apagada_nao_toma_botao_de_controle_nenhum(interna: bool) -> None:
    nav = dono.NavegacaoInterna(ligada=True, interna=interna, relogio=_Relogio())
    nav.declarar_foco(True)
    botoes = frozenset({"r1", "l1", "cross", "dpad_up"})
    roubados = botoes - nav.roubar(botoes)
    calados = botoes - nav.calar_o_alt_tab(botoes, mouse_ligado=True)
    nav.contar({u: {} for u in (P1, P2, P3, P4)})
    nav.contar({u: {"r1": 1} for u in (P1, P2, P3, P4)})
    contados = {u: t["r1"] for u, t in nav.toques().items()}
    if interna:
        assert roubados and calados and set(contados.values()) == {1}
    else:
        assert not roubados, "a Interna apagada roubou botão com a janela na frente"
        assert not calados, "a Interna apagada calou o R1 que sai como Alt+Tab"
        assert set(contados.values()) == {0}, "a Interna apagada contou toque"


def test_o_handler_acende_e_apaga_cada_pilula_sozinha() -> None:
    handler = IpcHandlersMixin._handle_navegacao_interna_set

    class _Eu:
        daemon = Daemon(controller=FakeController(transport="bt"), config=DaemonConfig())

    eu = _Eu()
    r = asyncio.run(handler(eu, {"uso_geral": False, "origin": "manual"}))  # type: ignore[arg-type]
    assert r["navegacao"]["uso_geral"] is False and r["navegacao"]["interna"] is True
    r = asyncio.run(handler(eu, {"interna": False}))  # type: ignore[arg-type]
    assert (r["navegacao"]["interna"], r["navegacao"]["uso_geral"]) == (False, False)
    assert session.load_permitidas() == (False, False, True), "as pílulas não foram guardadas"
    for ruim in ({}, {"interna": "sim"}, {"uso_geral": 1}):
        with pytest.raises(ValueError):
            asyncio.run(handler(eu, ruim))  # type: ignore[arg-type]


def _estado(**navegacao: Any) -> dict[str, Any]:
    base = {"interna_ligada": True, "tipo": "interna", "foco": False,
            "interna": True, "uso_geral": True, "big_picture": {"ligado": False}}
    base.update(navegacao)
    return {"navegacao": base}


def test_o_clique_pede_o_contrario_do_que_o_daemon_diz() -> None:
    from hefesto_dualsense4unix.interface import pacotes
    from hefesto_dualsense4unix.interface.pacotes import a06_navegacao as a06

    fn = pacotes.gesto_da_pagina("06-navegacao.html", a06.PERMITIR)
    assert fn is not None
    casos = [
        (_estado(), a06.PERMITIR_INTERNA, ("navegacao.interna.set", {"interna": False})),
        (_estado(interna=False), a06.PERMITIR_INTERNA,
         ("navegacao.interna.set", {"interna": True})),
        (_estado(), a06.PERMITIR_USO_GERAL, ("navegacao.interna.set", {"uso_geral": False})),
        (_estado(), a06.PERMITIR_STEAM, ("navegacao.big_picture.set", {"ligado": True})),
        (_estado(big_picture={"ligado": True}), a06.PERMITIR_STEAM,
         ("navegacao.big_picture.set", {"ligado": False})),
    ]
    for estado, valor, (metodo, pedido) in casos:
        ctx = pacotes.Contexto(state=estado, mesa=[], conectados=[], estados={})
        ponte = _PonteQueAnota()
        fn(ctx, {"valor": valor}, ponte)
        assert ponte.chamadas == [(metodo, {**pedido, "origin": "manual"})], (valor, estado)
    ponte = _PonteQueAnota()
    with pytest.raises(RuntimeError):
        fn(pacotes.Contexto(state={}, mesa=[], conectados=[], estados={}),
           {"valor": a06.PERMITIR_INTERNA}, ponte)
    assert ponte.chamadas == [], "sem o bloco do daemon o gesto chutou um lado"
    with pytest.raises(ValueError):
        fn(pacotes.Contexto(state=_estado(), mesa=[], conectados=[], estados={}),
           {"valor": "talvez"}, ponte)


@pytest.mark.parametrize(
    ("navegacao", "acesas", "quem", "steam"),
    [
        ({}, {"interna", "uso-geral"}, "hefesto", "apagada"),
        ({"big_picture": {"ligado": True}}, {"interna", "steam", "uso-geral"}, "hefesto",
         "acesa"),
        ({"interna": False, "uso_geral": False, "big_picture": {"ligado": True}}, {"steam"},
         "steam", "acesa"),
        ({"uso_geral": False}, {"interna"}, "nenhum", "apagada"),
        ({"interna": False, "uso_geral": False}, set(), "nenhum", "apagada"),
    ],
    ids=["de-fabrica", "as-tres", "so-steam", "so-interna", "nenhuma"])
def test_a_tela_acende_cada_pilula_pelo_daemon(
    navegacao: dict[str, Any], acesas: set[str], quem: str, steam: str,
) -> None:
    from hefesto_dualsense4unix.interface.pacotes import a06_navegacao as a06

    campos = a06.pilulas_de_agora(_estado(**navegacao))
    assert {v for v in a06.DO_PERMITIR if campos[a06.campo_da_pilula(v)]} == acesas
    assert campos["quem-navega"] == quem
    assert campos[a06.CAMPO_DA_STEAM] == steam


def test_a_tela_sem_o_daemon_nao_acende_pilula() -> None:
    from hefesto_dualsense4unix.interface.pacotes import a06_navegacao as a06

    campos = a06.pilulas_de_agora({})
    assert not any(campos[a06.campo_da_pilula(v)] for v in a06.DO_PERMITIR)


async def _esperar(condicao: Callable[[], bool], o_que: str) -> None:
    limite = time.monotonic() + PRAZO_S
    while not condicao():
        if time.monotonic() >= limite:
            pytest.fail(f"em {PRAZO_S:.0f} s não aconteceu: {o_que}")
        await asyncio.sleep(0.01)


@pytest.mark.asyncio
async def test_o_uso_geral_apagado_cala_o_mouse_e_o_teclado_do_computador(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O laço de verdade fora do jogo: o mouse e o teclado do computador levam os botões de P1 a
    P4 (``dispatch_mouse`` e ``botoes_para_o_teclado`` somam os dos outros controles), e o Uso
    geral apagado cala os dois; aceso de novo, voltam."""
    monkeypatch.setattr(lifecycle_mod, "INPUT_GRACE_SEC", 0.0)
    monkeypatch.setattr(session, "load_paused_state", lambda: False)
    daemon = Daemon(
        controller=FakeController(transport="usb", states=[
            ControllerState(battery_pct=80, l2_raw=0, r2_raw=0, connected=True, transport="usb")
            for _ in range(4000)]),
        config=DaemonConfig(poll_hz=200, ipc_enabled=False, udp_enabled=False,
                            autoswitch_enabled=False, mouse_emulation_enabled=False,
                            keyboard_emulation_enabled=False),
    )
    mouse: list[frozenset[str]] = []
    teclado: list[frozenset[str]] = []
    monkeypatch.setattr(daemon, "_evdev_buttons_once", lambda: frozenset({"cross"}))
    monkeypatch.setattr(daemon, "_dispatch_mouse_emulation", lambda _s, b: mouse.append(b))
    monkeypatch.setattr(daemon, "_dispatch_keyboard_emulation", lambda b: teclado.append(b))
    tarefa = asyncio.create_task(daemon.run())
    try:
        await _esperar(lambda: daemon.store.counter("poll.tick") > 5, "o laço rodar")
        daemon._mouse_device = MagicMock()
        daemon._keyboard_device = MagicMock()
        await _esperar(lambda: mouse and teclado, "o mouse e o teclado receberem os botões")
        daemon.definir_a_navegacao_interna(uso_geral=False)
        await asyncio.sleep(0.05)
        mouse.clear()
        teclado.clear()
        await asyncio.sleep(0.15)
        assert not mouse, "o Uso geral apagado e o mouse do computador seguiu com os botões"
        assert not teclado, "o Uso geral apagado e o teclado do computador seguiu com os botões"
        daemon.definir_a_navegacao_interna(uso_geral=True)
        await _esperar(lambda: mouse and teclado, "o Uso geral aceso devolver o mouse e o teclado")
    finally:
        daemon.stop()
        await tarefa


class _DaemonDoBloqueio:
    def __init__(self, uso_geral: bool) -> None:
        self.config = DaemonConfig(mouse_emulation_enabled=True, keyboard_emulation_enabled=True)
        self._mouse_device = MagicMock()
        self._keyboard_device = MagicMock()
        self._emulation_suppressed = False
        self._navegacao_interna = dono.NavegacaoInterna(uso_geral=uso_geral)


@pytest.mark.parametrize("uso_geral", [True, False])
def test_o_estado_diz_que_o_mouse_e_o_teclado_param_sem_o_uso_geral(uso_geral: bool) -> None:
    class _Eu(IpcHandlersMixin):
        def __init__(self) -> None:
            self.daemon = _DaemonDoBloqueio(uso_geral)  # type: ignore[assignment]

    eu = _Eu()
    esperado = None if uso_geral else "uso_geral_apagado"
    assert eu._bloqueio_do_mouse() == esperado, "o estado diz que o mouse anda e o laço o calou"
    assert eu._bloqueio_da_emulacao_de_desktop(enabled=True, device_ativo=True) == esperado


@pytest.mark.parametrize("uso_geral", [True, False])
def test_o_ps_sozinho_nao_digita_sem_o_uso_geral(
    monkeypatch: pytest.MonkeyPatch, uso_geral: bool,
) -> None:
    from hefesto_dualsense4unix.daemon.subsystems import hotkey

    digitados: list[str] = []
    monkeypatch.setattr(hotkey, "acao_do_ps_do_perfil", lambda _d: "KEY_F13")
    monkeypatch.setattr(hotkey, "_o_ps_do_computador", lambda _d: None)
    monkeypatch.setattr(hotkey, "_a_metade_da_maquina", lambda *_a: hotkey._NADA_DO_GESTO)
    monkeypatch.setattr(hotkey, "_digitar_o_ps", lambda _d, token: digitados.append(token))
    daemon = _DaemonDoBloqueio(uso_geral)
    daemon.store = None  # type: ignore[attr-defined]
    hotkey.build_ps_solo_callback(daemon)()  # type: ignore[arg-type]
    assert digitados == (["KEY_F13"] if uso_geral else []), (
        "o PS sozinho digitou no teclado do computador com o Uso geral apagado")
