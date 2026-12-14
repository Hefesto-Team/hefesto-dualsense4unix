from __future__ import annotations

import asyncio
import threading
from types import MethodType, SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import connection as cn
from hefesto_dualsense4unix.daemon import lifecycle as lc
from hefesto_dualsense4unix.daemon.subsystems.vigia_do_laco import POOL_DE_FUNDO

_TETO_DA_ESPERA_S = 0.5
_OS_OUTROS_LACOS = ("sinal_do_jogo", "steam_jogo", "som_do_sistema", "luz_do_mic")


class _SentinelaPresa:
    def __init__(self) -> None:
        self.entrou = threading.Event()
        self.solta = threading.Event()

    def sondar(self, nos: list[str], agora: float, *, forcar: bool) -> Any:
        self.entrou.set()
        self.solta.wait(5)
        return SimpleNamespace(algum=False, pids=lambda no: []), ()


def _daemon_de_mentira() -> Any:
    controle = SimpleNamespace(
        consumir_pinturas_de_lightbar=lambda: 1,
        nos_hidraw_por_uniq=lambda: {"aa:bb:cc:00:00:01": "/dev/hidraw-de-mentira"},
    )
    daemon = SimpleNamespace(
        controller=controle,
        is_native_mode=lambda: False,
        _executor_de_fundo=None,
        _is_stopping=lambda: False,
    )
    daemon._run_fundo = MethodType(lc.Daemon._run_fundo, daemon)
    return daemon


def test_um_trabalho_lento_por_laco_nao_segura_o_resto_do_fundo(monkeypatch: pytest.MonkeyPatch) -> None:
    sentinela = _SentinelaPresa()
    monkeypatch.setattr(cn, "sentinela_de_escritor_cru_de", lambda daemon: sentinela)
    daemon = _daemon_de_mentira()

    async def _cenario() -> float:
        sonda = asyncio.create_task(cn.vigiar_escritor_cru(daemon, forcar=True))
        assert await asyncio.to_thread(sentinela.entrou.wait, 2)
        presos = [asyncio.create_task(daemon._run_fundo(sentinela.solta.wait, 5))
                  for _ in _OS_OUTROS_LACOS]
        await asyncio.sleep(0.05)
        laco = asyncio.get_running_loop()
        comeco = laco.time()
        assert await asyncio.wait_for(daemon._run_fundo(lambda: 0.5), 2) == 0.5
        espera = laco.time() - comeco
        sentinela.solta.set()
        assert await sonda == 0
        assert all(await asyncio.gather(*presos))
        return espera

    try:
        espera = asyncio.run(_cenario())
    finally:
        sentinela.solta.set()
        if daemon._executor_de_fundo is not None:
            daemon._executor_de_fundo.shutdown(wait=True)
    assert espera < _TETO_DA_ESPERA_S
    janela = daemon._executor_de_fundo.colher_a_janela()
    assert janela[f"poll.{POOL_DE_FUNDO}.lentas"] == 0
