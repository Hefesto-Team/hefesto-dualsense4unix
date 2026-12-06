"""A sonda de fundo vai ao pool ``hefesto-fundo``; o da entrada fica com o controle.

O-POOL-DA-ENTRADA-SO-LEVA-ENTRADA-01. Em 2 h de jogo de quatro (06/12/2026), 60 ``pool_lento``
no ``hefesto-hid``, pior 1.207 ms, ocupado por quem segura o hidraw, o sinal de jogo e o
nascimento, enquanto o ``connect`` e a cura do evdev esperavam. O dublê conta o ``submit`` de
cada pool; a régua de texto fecha a lista do que pode ir ao ``_run_blocking``.

MORDIDA: troque um ``rodar_no_fundo`` de ``connection.py`` por ``daemon._run_blocking`` e a
primeira reprova; ponha um ``_run_blocking(_sondar)`` novo e a régua reprova.
"""

from __future__ import annotations

import ast
import asyncio
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import MethodType, SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import connection as cn
from hefesto_dualsense4unix.daemon.lifecycle import Daemon
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems.game_signal import GameSignal
from hefesto_dualsense4unix.daemon.subsystems.vigia_do_laco import nome_do_chamavel
from hefesto_dualsense4unix.integrations import steam_launch_options

_DAEMON = Path(cn.__file__).resolve().parent
_FRASE = "sonda vai ao `_run_fundo` (O-POOL-DA-ENTRADA-SO-LEVA-ENTRADA-01)"

_PODEM_IR_A_ENTRADA = frozenset({
    "activate",
    "apply_gatilhos_do_computador",
    "connect",
    "disconnect",
    "heal_evdev_if_stale",
    "reapply_mic_on_connect",
    "reapply_speaker_on_connect",
    "responder",
    "soltar",
    "tarefa",
    "_promover_vpad",
    "_reafirmar",
})


class _PoolQueConta(ThreadPoolExecutor):
    def __init__(self) -> None:
        super().__init__(max_workers=1)
        self.nomes: list[str] = []

    def submit(self, fn: Any, /, *args: Any, **kwargs: Any) -> Any:
        self.nomes.append(nome_do_chamavel(fn))
        return super().submit(fn, *args, **kwargs)


def _daemon() -> Any:
    d = SimpleNamespace()
    d._executor = _PoolQueConta()
    d._executor_de_fundo = _PoolQueConta()
    d._external_executor = None
    d._tick_executor = None
    d._tasks = []
    d._is_stopping = lambda: False
    d.is_native_mode = lambda: False
    d.store = StateStore()
    d._game_signal = GameSignal()
    d._appid_da_evidencia = None
    def disconnect() -> None: ...

    d.controller = SimpleNamespace(
        consumir_pinturas_de_lightbar=lambda: 0,
        nos_hidraw_por_uniq=lambda: {"aa:bb:cc:00:00:01": "/dev/hidraw99"},
        disconnect=disconnect,
    )

    def _sem_jogo() -> dict[str, Any]:
        raise RuntimeError("sem jogo de mentira")

    d._gather_game_signal_inputs = _sem_jogo
    for nome in ("_run_blocking", "_run_fundo", "_sync_game_signal", "_sondar_steam_jogo"):
        setattr(d, nome, MethodType(getattr(Daemon, nome), d))
    return d


def test_as_sondas_vao_ao_fundo_e_o_controle_fica_na_entrada(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sentinela = SimpleNamespace(sondar=lambda *_a, **_k: (SimpleNamespace(algum=False), ()))
    passo = SimpleNamespace(novos=(), soltos=(), a_reafirmar=(), pids={})
    vigia = SimpleNamespace(quer_sondar=lambda *_a: True, passo=lambda *_a, **_k: passo)
    monkeypatch.setattr(cn, "sentinela_de_escritor_cru_de", lambda d: sentinela)
    monkeypatch.setattr(cn, "vigia_do_sequestro_de", lambda d: vigia)
    monkeypatch.setattr(cn, "_uniqs_que_o_backend_segura", lambda d: frozenset({"x"}))

    def instancias_dualsense() -> list[Any]:
        return []

    monkeypatch.setattr(cn, "instancias_dualsense", instancias_dualsense)

    def steam_game_running_appid() -> None: ...

    monkeypatch.setattr(steam_launch_options, "steam_game_running_appid", steam_game_running_appid)
    d = _daemon()
    entrada, fundo = d._executor, d._executor_de_fundo

    async def rodar() -> None:
        await cn.vigiar_escritor_cru(d, forcar=True)
        await cn.vigiar_o_sequestro(d)
        await cn.carimbar_o_nascimento(d)
        await d._sync_game_signal()
        await d._sondar_steam_jogo()
        await cn.soltar_o_controle(d)

    asyncio.run(rodar())
    fundo.shutdown(wait=True)
    entrada.shutdown(wait=True)
    assert [n.rsplit(".", 1)[-1] for n in fundo.nomes] == [
        "_sondar", "_passo", "instancias_dualsense", "_sem_jogo", "steam_game_running_appid",
    ], _FRASE
    assert [n.rsplit(".", 1)[-1] for n in entrada.nomes] == ["disconnect"], entrada.nomes
    assert d._executor_de_fundo is None, "a parada não fechou o pool de fundo"


def _nome_do_alvo(no: ast.expr) -> str:
    if isinstance(no, ast.Call) and no.args:
        return _nome_do_alvo(no.args[0])
    if isinstance(no, ast.Attribute):
        return no.attr
    if isinstance(no, ast.Name):
        return no.id
    return ast.dump(no)


def test_so_o_controle_vai_ao_pool_da_entrada() -> None:
    novos = []
    for arquivo in ("lifecycle.py", "connection.py"):
        arvore = ast.parse((_DAEMON / arquivo).read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            chamada = isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute)
            if chamada and no.func.attr == "_run_blocking" and no.args:  # type: ignore[union-attr]
                nome = _nome_do_alvo(no.args[0])  # type: ignore[union-attr]
                if nome not in _PODEM_IR_A_ENTRADA:
                    novos.append(f"{arquivo}:{no.lineno} {nome}")
    assert not novos, f"{_FRASE}: {novos}"


def test_o_pool_lento_diz_de_qual_pool_veio() -> None:
    from hefesto_dualsense4unix.daemon.subsystems import vigia_do_laco as vl

    vl._linhas_do_pool.clear()
    fundo = vl.PoolQueDizQuem(max_workers=1, rotulo=vl.POOL_DE_FUNDO)
    solta = threading.Event()
    fundo.submit(solta.wait, 1.0)
    pedido = fundo.submit(lambda: None)
    time.sleep(vl.ESPERA_LENTA_S * 1.5)
    solta.set()
    pedido.result(timeout=2.0)
    fundo.shutdown(wait=True)
    medidas = fundo.colher_a_janela()
    assert medidas["poll.fundo.lentas"] == 1, medidas
    assert medidas["poll.tique.espera_fundo_pior_us"] >= 100_000, medidas
    assert "poll.pool.lentas" not in medidas, "a fila do fundo não entra na conta da entrada"
    assert [linha["pool"] for linha in vl._linhas_do_pool] == [vl.POOL_DE_FUNDO]
