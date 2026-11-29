"""O pedido acima do teto do IPC recebe o erro JSON-RPC, e o diário não ganha defeito."""
from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
import structlog

from hefesto_dualsense4unix.daemon.ipc_server import (
    CODE_INVALID_REQUEST,
    MAX_PAYLOAD_BYTES,
    IpcServer,
)
from hefesto_dualsense4unix.daemon.state_store import StateStore


def _linha(tamanho: int) -> bytes:
    base = {"jsonrpc": "2.0", "id": 7, "method": "daemon.status", "padding": ""}
    vazio = len(json.dumps(base)) + 1
    base["padding"] = "a" * (tamanho - vazio)
    linha = (json.dumps(base) + "\n").encode("utf-8")
    assert len(linha) == tamanho
    return linha


@pytest.fixture
async def servidor(tmp_path: Path) -> AsyncIterator[tuple[IpcServer, Path]]:
    caminho = tmp_path / "s.sock"
    srv = IpcServer(
        controller=None,  # type: ignore[arg-type]
        store=StateStore(),
        profile_manager=None,  # type: ignore[arg-type]
        socket_path=caminho,
    )
    await srv.start()
    try:
        yield srv, caminho
    finally:
        await srv.stop()


async def _enviar(caminho: Path, linha: bytes) -> bytes:
    leitor, escritor = await asyncio.open_unix_connection(str(caminho))
    try:
        escritor.write(linha)
        await escritor.drain()
        return await asyncio.wait_for(leitor.readline(), timeout=5)
    finally:
        escritor.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "tamanho",
    [MAX_PAYLOAD_BYTES + 1, 70_000, 200_000, 2_000_000],
)
async def test_pedido_acima_do_teto_recebe_o_erro(
    servidor: tuple[IpcServer, Path], tamanho: int
) -> None:
    """O erro chega a quem pediu, e o diário do serviço (o structlog) fica sem defeito."""
    _srv, caminho = servidor
    with structlog.testing.capture_logs() as registros:
        leitor, escritor = await asyncio.open_unix_connection(str(caminho))
        try:
            escritor.write(_linha(tamanho))
            await escritor.drain()
            resposta = await asyncio.wait_for(leitor.readline(), timeout=5)
            if tamanho > MAX_PAYLOAD_BYTES + 1024:
                assert await asyncio.wait_for(leitor.read(), timeout=5) == b""
            else:
                escritor.write(b'{"jsonrpc": "2.0", "id": 8, "method": "daemon.status"}\n')
                await escritor.drain()
                assert "result" in json.loads(await asyncio.wait_for(leitor.readline(), timeout=5))
        finally:
            escritor.close()
        await asyncio.sleep(0.05)
    assert resposta, "a conexão fechou sem resposta"
    corpo = json.loads(resposta)
    assert corpo["error"]["code"] == CODE_INVALID_REQUEST
    assert str(MAX_PAYLOAD_BYTES) in corpo["error"]["message"]
    eventos = [r["event"] for r in registros]
    assert "ipc_payload_excede_limite" in eventos, f"o diário não viu o pedido: {eventos}"
    assert "ipc_client_error" not in eventos, f"o pedido grande virou defeito no diário: {eventos}"


@pytest.mark.asyncio
async def test_pedido_de_60_mil_segue_atendido(servidor: tuple[IpcServer, Path]) -> None:
    _srv, caminho = servidor
    resposta = await _enviar(caminho, _linha(60_000))
    corpo = json.loads(resposta)
    assert corpo.get("error", {}).get("code") != CODE_INVALID_REQUEST
    assert "result" in corpo


@pytest.mark.asyncio
async def test_a_conexao_fecha_depois_do_erro_e_a_seguinte_e_atendida(
    servidor: tuple[IpcServer, Path],
) -> None:
    _srv, caminho = servidor
    leitor, escritor = await asyncio.open_unix_connection(str(caminho))
    escritor.write(_linha(300_000))
    await escritor.drain()
    erro = json.loads(await asyncio.wait_for(leitor.readline(), timeout=5))
    assert erro["error"]["code"] == CODE_INVALID_REQUEST
    assert await asyncio.wait_for(leitor.readline(), timeout=5) == b""
    escritor.close()
    seguinte = json.loads(await _enviar(caminho, _linha(1_000)))
    assert "result" in seguinte


@pytest.mark.asyncio
async def test_a_porta_da_caixa_tambem_responde(servidor: tuple[IpcServer, Path]) -> None:
    srv, _caminho = servidor
    resposta = await _enviar(srv.socket_da_caixa, _linha(70_000))
    assert json.loads(resposta)["error"]["code"] == CODE_INVALID_REQUEST


@pytest.mark.asyncio
async def test_as_duas_portas_abrem_com_o_limite_do_teto_mais_a_folga(tmp_path: Path) -> None:
    """MORDIDA: tirar o ``limit=`` de uma das duas ``start_unix_server`` reprova este teste."""
    limites: list[int] = []
    srv = IpcServer(
        controller=None,  # type: ignore[arg-type]
        store=StateStore(),
        profile_manager=None,  # type: ignore[arg-type]
        socket_path=tmp_path / "s.sock",
    )
    original = srv._serve_client

    async def espiao(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter, *args: Any, **kwargs: Any
    ) -> None:
        limites.append(getattr(reader, "_limit"))  # noqa: B009
        await original(reader, writer, *args, **kwargs)

    srv._serve_client = espiao  # type: ignore[method-assign]
    await srv.start()
    try:
        for caminho in (tmp_path / "s.sock", srv.socket_da_caixa):
            leitor, escritor = await asyncio.open_unix_connection(str(caminho))
            escritor.write(_linha(1_000))
            await escritor.drain()
            await asyncio.wait_for(leitor.readline(), timeout=5)
            escritor.close()
    finally:
        await srv.stop()
    assert limites == [MAX_PAYLOAD_BYTES + 1024] * 2
