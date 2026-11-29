"""O cliente mudo não prende as métricas nem a parada (O-CLIENTE-MUDO-NAO-PRENDE-AS-METRICAS-01).

O servidor das métricas atendia um pedido por vez, sem prazo de leitura, e o ``stop()`` chamava
``shutdown()`` direto no laço do serviço: um processo local que abre a porta e não diz nada
tirava as métricas do ar e prendia a parada do serviço até o SIGKILL. Agora o servidor é
``ThreadingTCPServer`` de threads de fundo, o handler tem prazo de leitura e o ``stop()`` roda o
``shutdown()`` fora do laço, com teto. Tudo em porta efêmera de 127.0.0.1.
"""

from __future__ import annotations

import asyncio
import socket
import threading
import time
import urllib.request
from unittest.mock import MagicMock

import pytest

from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import metrics
from hefesto_dualsense4unix.daemon.subsystems.metrics import MetricsSubsystem


def _porta_livre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _ctx(porta: int) -> MagicMock:
    store = StateStore()
    store.bump("poll.tick", 3)
    ctx = MagicMock()
    ctx.store = store
    ctx.controller = MagicMock()
    ctx.config = MagicMock(metrics_enabled=True, metrics_port=porta)
    return ctx


def _pedir(porta: int) -> tuple[int, str]:
    url = f"http://127.0.0.1:{porta}/metrics"
    with urllib.request.urlopen(url, timeout=5) as resp:
        return resp.status, resp.read().decode("utf-8")


def _cliente_mudo(porta: int) -> socket.socket:
    mudo = socket.create_connection(("127.0.0.1", porta), timeout=5)
    threading.Timer(8.0, mudo.close).start()
    return mudo


@pytest.mark.asyncio
async def test_o_segundo_pedido_responde_com_o_cliente_mudo_conectado() -> None:
    porta = _porta_livre()
    subsistema = MetricsSubsystem()
    await subsistema.start(_ctx(porta))
    mudo = _cliente_mudo(porta)
    try:
        await asyncio.sleep(0.2)
        status, corpo = await asyncio.wait_for(asyncio.to_thread(_pedir, porta), timeout=4.0)
        assert status == 200
        assert "hefesto_poll_ticks_total" in corpo
    finally:
        mudo.close()
        await subsistema.stop()


@pytest.mark.asyncio
async def test_a_parada_volta_logo_com_o_cliente_mudo_conectado() -> None:
    porta = _porta_livre()
    subsistema = MetricsSubsystem()
    await subsistema.start(_ctx(porta))
    mudo = _cliente_mudo(porta)
    try:
        await asyncio.sleep(0.2)
        inicio = time.monotonic()
        await subsistema.stop()
        assert time.monotonic() - inicio < 3.0
    finally:
        mudo.close()


@pytest.mark.asyncio
async def test_a_conexao_muda_cai_sozinha_no_prazo() -> None:
    porta = _porta_livre()
    subsistema = MetricsSubsystem()
    await subsistema.start(_ctx(porta))
    mudo = _cliente_mudo(porta)
    try:
        mudo.settimeout(metrics.PRAZO_DO_CLIENTE_S + 3.0)
        recebido = await asyncio.to_thread(mudo.recv, 64)
        assert recebido == b""
    finally:
        mudo.close()
        await subsistema.stop()


class _ServidorQueNaoParaLogo:
    def __init__(self) -> None:
        self.solto = threading.Event()
        self.fechado = False

    def shutdown(self) -> None:
        self.solto.wait(timeout=3.0)

    def server_close(self) -> None:
        self.fechado = True


@pytest.mark.asyncio
async def test_a_parada_tem_teto_e_nao_trava_o_laco(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(metrics, "PRAZO_DA_PARADA_S", 0.3)
    falso = _ServidorQueNaoParaLogo()
    subsistema = MetricsSubsystem()
    subsistema._server = falso  # type: ignore[assignment]
    batidas = 0

    async def marcapasso() -> None:
        nonlocal batidas
        while True:
            await asyncio.sleep(0.02)
            batidas += 1

    tarefa = asyncio.create_task(marcapasso())
    inicio = time.monotonic()
    try:
        await subsistema.stop()
    finally:
        decorrido = time.monotonic() - inicio
        tarefa.cancel()
        falso.solto.set()
    assert decorrido < 1.5, "a parada esperou o servidor além do teto"
    assert batidas >= 5, "o laço do serviço ficou preso durante a parada"
    assert falso.fechado
    assert subsistema._server is None


def test_o_servidor_e_de_threads_de_fundo_e_o_handler_tem_prazo() -> None:
    servidor = metrics._ServidorDeMetricas
    assert issubclass(servidor, metrics.socketserver.ThreadingTCPServer)
    assert servidor.daemon_threads is True
    assert servidor.block_on_close is False
    assert servidor.allow_reuse_address is True
    handler = metrics._make_handler(MagicMock())
    assert 0 < handler.timeout <= 2.0
