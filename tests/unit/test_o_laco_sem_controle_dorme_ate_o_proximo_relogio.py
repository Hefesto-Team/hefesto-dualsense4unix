from __future__ import annotations

import ast
import asyncio
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import connection as conn
from hefesto_dualsense4unix.daemon import lifecycle as lc
from hefesto_dualsense4unix.daemon.subsystems import coop as co
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from tests.unit.apoio_o_laco_mede_o_atraso import _Laco

SIMULADO_S = 10.0
PERIODO_S = 1.0 / 60


class _Relogio:

    def __init__(self) -> None:
        self.agora = 1000.0
        self.inicio = self.agora
        self.esperas: list[float] = []
        self.conexao_em: float | None = None
        self.conectar: Callable[[], None] = lambda: None

    def avancar(self, timeout: float, acordou: Callable[[], bool]) -> bool:
        self.esperas.append(timeout)
        fim = self.agora + timeout
        if self.conexao_em is not None and self.agora < self.conexao_em <= fim:
            self.agora = self.conexao_em
            self.conexao_em = None
            self.conectar()
            if acordou():
                return True
        self.agora = fim
        return False


def _daemon(relogio: _Relogio, *, co_op: bool = False) -> _Laco:
    daemon = _Laco(("usb",), primario_de_pe=False, posicoes=(2,))
    if not co_op:
        daemon._coop_manager._players = {}
    daemon.ligado = False  # type: ignore[attr-defined]
    daemon.leituras = []  # type: ignore[attr-defined]
    estado_de_pe = daemon.controller.read_state

    def read_state() -> Any:
        daemon.leituras.append(relogio.agora)  # type: ignore[attr-defined]
        return estado_de_pe()

    daemon.controller.is_connected = lambda: daemon.ligado  # type: ignore[attr-defined]
    daemon.controller.read_state = read_state
    daemon._is_stopping = lambda: relogio.agora - relogio.inicio >= SIMULADO_S  # type: ignore[method-assign]
    return daemon


@pytest.fixture
def relogio(monkeypatch: pytest.MonkeyPatch) -> _Relogio:
    r = _Relogio()

    async def _esperar_o_tique(_daemon: Any, _parada: Any, timeout: float) -> None:
        r.avancar(timeout, lambda: False)
        await asyncio.sleep(0)
        raise asyncio.TimeoutError

    async def _esperar_o_relogio(daemon: Any, _parada: Any, timeout: float) -> bool:
        def acordou() -> bool:
            sinal = conn.o_sinal_da_mesa(daemon)
            mudou = sinal.is_set()
            sinal.clear()
            return mudou

        r.avancar(timeout, acordou)
        await asyncio.sleep(0)
        return False

    monkeypatch.setattr(lc, "_esperar_o_tique", _esperar_o_tique)
    monkeypatch.setattr(lc, "_esperar_o_relogio", _esperar_o_relogio, raising=False)
    monkeypatch.setattr(co.CoopManager, "sync", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_recolher_os_cedidos", lambda self: None)
    monkeypatch.setattr(co.CoopManager, "_promote_pending", lambda self: None)
    monkeypatch.setattr(lc, "reconciliar_as_mascaras", lambda daemon: None)
    monkeypatch.setattr(gp, "_avisar_troca_de_modo", lambda d: None)
    monkeypatch.setattr(lc, "INPUT_GRACE_SEC", 0.0)
    return r


def _rodar(daemon: _Laco, relogio: _Relogio, monkeypatch: pytest.MonkeyPatch) -> list[float]:
    launches: list[float] = []
    monkeypatch.setattr(gp, "_reconciliar_launch", lambda _d: launches.append(relogio.agora))
    laco = asyncio.new_event_loop()
    laco.time = lambda: relogio.agora  # type: ignore[method-assign]
    try:
        laco.run_until_complete(daemon.rodar())
    finally:
        laco.close()
    return launches


def _voltas(daemon: _Laco) -> int:
    return int(daemon.contadores().get("poll.tique.medidos", 0))


def test_sem_controle_o_laco_dorme_ate_o_proximo_relogio(
    relogio: _Relogio, monkeypatch: pytest.MonkeyPatch
) -> None:
    daemon = _daemon(relogio)
    launches = _rodar(daemon, relogio, monkeypatch)
    assert _voltas(daemon) <= 50, f"{_voltas(daemon)} voltas em 10 s sem controle nenhum"
    assert len(launches) == 10, launches
    assert max(relogio.esperas) <= 1.0 + 1e-9, max(relogio.esperas)
    assert min(relogio.esperas) >= PERIODO_S - 1e-9, "a espera desceu abaixo do period"


def test_a_conexao_no_meio_da_espera_da_a_volta_seguinte_na_hora(
    relogio: _Relogio, monkeypatch: pytest.MonkeyPatch
) -> None:
    daemon = _daemon(relogio)
    relogio.conexao_em = relogio.inicio + 3.37

    def conectar() -> None:
        daemon.ligado = True  # type: ignore[attr-defined]
        assert conn.o_laco_ve_a_conexao(daemon) is True

    relogio.conectar = conectar
    _rodar(daemon, relogio, monkeypatch)
    leituras = daemon.leituras  # type: ignore[attr-defined]
    assert leituras, "o controle que conectou nunca foi lido"
    assert leituras[0] - (relogio.inicio + 3.37) < PERIODO_S, leituras[0] - relogio.inicio


@pytest.mark.parametrize("quem", ["acionador", "co-op", "p1-nascendo"])
def test_com_quem_servir_o_laco_segue_a_60_hz(
    relogio: _Relogio, monkeypatch: pytest.MonkeyPatch, quem: str
) -> None:
    daemon = _daemon(relogio, co_op=quem == "co-op")
    if quem == "p1-nascendo":
        monkeypatch.setattr(gp, "o_p1_que_nasce", lambda _d: SimpleNamespace(desfecho=None))
    if quem == "acionador":
        ponte = gp.PonteDosAcionadores()
        ponte._abertos = {"aa:bb:cc:00:00:31": object()}  # type: ignore[dict-item]
        setattr(daemon, gp._ATRIBUTO_DA_PONTE, ponte)
        monkeypatch.setattr(gp.PonteDosAcionadores, "andar", lambda self, *_a, **_k: None)
        monkeypatch.setattr(gp, "_retratar_as_maos", lambda *_a: None)
    _rodar(daemon, relogio, monkeypatch)
    assert 595 <= _voltas(daemon) <= 605, _voltas(daemon)
    assert max(relogio.esperas) <= PERIODO_S + 1e-9


def test_a_espera_de_verdade_acorda_pelo_sinal_da_mesa_e_pela_parada() -> None:

    async def _ensaio() -> tuple[float, bool, bool, bool, float]:
        daemon = _Laco(("usb",), primario_de_pe=True)
        parada = asyncio.Event()
        laco = asyncio.get_running_loop()
        comeco = time.monotonic()
        laco.call_later(0.02, lambda: conn.o_laco_ve_a_conexao(daemon))
        parou = await lc._esperar_o_relogio(daemon, parada, 1.0)
        gasto = time.monotonic() - comeco
        apagou = not conn.o_sinal_da_mesa(daemon).is_set()
        laco.call_later(0.02, parada.set)
        comeco = time.monotonic()
        parou_de_verdade = await lc._esperar_o_relogio(daemon, parada, 1.0)
        daemon._executor.shutdown(wait=True)
        return gasto, parou, apagou, parou_de_verdade, time.monotonic() - comeco

    gasto, parou, apagou, parou_de_verdade, gasto_da_parada = asyncio.run(_ensaio())
    assert gasto < 0.3, f"a espera dormiu {gasto:.2f} s com o sinal aceso"
    assert not parou and apagou, "o sinal da mesa disse parar, ou ficou aceso depois de acordar"
    assert parou_de_verdade and gasto_da_parada < 0.3, "a parada não acordou a espera"


def test_a_volta_da_reconexao_de_verdade_acende_o_sinal_da_mesa() -> None:
    from tests.unit.apoio_daemon_connect_grace import _config, _state

    from hefesto_dualsense4unix.testing import FakeController

    async def _ensaio() -> bool:
        daemon = lc.Daemon(controller=FakeController(transport="usb", states=[_state()]),
                           config=_config())
        parada = asyncio.Event()
        daemon._stop_event = parada

        async def _bloqueante(fn: Any, *args: Any) -> Any:
            return fn(*args)

        daemon._run_blocking = _bloqueante  # type: ignore[method-assign]
        daemon._is_stopping = parada.is_set  # type: ignore[method-assign]
        sinal = conn.o_sinal_da_mesa(daemon)
        tarefa = asyncio.create_task(
            conn.reconnect_loop(daemon, input_watch=SimpleNamespace(poll=lambda: False)))
        try:
            for _ in range(500):
                if sinal.is_set():
                    break
                await asyncio.sleep(0.01)
        finally:
            parada.set()
            await asyncio.wait_for(tarefa, timeout=5.0)
        return sinal.is_set()

    assert asyncio.run(_ensaio()), "a reconexão conectou e o laço não foi acordado"


def test_todo_connect_do_servico_acorda_o_laco_que_dorme() -> None:
    achados: list[str] = []
    for modulo in (lc, conn):
        fonte = Path(str(modulo.__file__)).read_text(encoding="utf-8")
        for funcao in ast.walk(ast.parse(fonte)):
            if not isinstance(funcao, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            chamadas = [n for n in ast.walk(funcao) if isinstance(n, ast.Call)]
            connect = [
                c.lineno for c in chamadas
                if any(isinstance(a, ast.Attribute) and a.attr == "connect"
                       and isinstance(a.value, ast.Attribute) and a.value.attr == "controller"
                       for a in c.args)
            ]
            if not connect:
                continue
            depois = [c for c in chamadas if c.lineno > min(connect)]
            nomes = {getattr(c.func, "id", getattr(c.func, "attr", "")) for c in depois}
            cru = [c.lineno for c in depois
                   if isinstance(c.func, ast.Attribute) and c.func.attr == "is_connected"]
            if not nomes & {"o_laco_ve_a_conexao", "_o_laco_ve_a_conexao"} or cru:
                achados.append(f"{Path(str(modulo.__file__)).name}:{funcao.name} {cru}")
    assert achados == [], achados


@pytest.mark.parametrize(
    ("vencimentos", "esperado"),
    [({}, 1.0), ({"longe": 1030.0}, 1.0), ({"retido": 999.0}, PERIODO_S), ({"agora": 1000.4}, 0.4)],
    ids=["sem-relogio", "relogio-longe", "relogio-retido", "relogio-perto"],
)
def test_a_espera_sem_controle_fica_entre_o_period_e_um_segundo(
    monkeypatch: pytest.MonkeyPatch, vencimentos: dict[str, float], esperado: float
) -> None:
    monkeypatch.setattr(lc, "_ha_quem_servir_sem_controle", lambda _d: False)
    relogios = SimpleNamespace(_proximo=vencimentos)
    espera = lc._a_espera_sem_controle(object(), relogios, 1000.0, PERIODO_S)  # type: ignore[arg-type]
    assert espera == pytest.approx(esperado), espera
