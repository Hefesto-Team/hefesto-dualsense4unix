"""O servidor DSU sem cliente não trabalha (O-DSU-SEM-CLIENTE-DORME-01).

Medido em 06/12/2026, DSU ligado e nenhum emulador aberto: a tabela se montava 10 vezes por
segundo no laço do serviço (``describe_controllers`` com o ``_io_lock``) e o fio ``hefesto-dsu``
acordava a cada 100 ms (24 trocas de contexto por segundo). Agora o fio dorme no socket sem prazo
e a tabela só vive com emulador pedindo; o ``parar`` acorda o fio pelo despertador.

MORDIDAS: o prazo ocioso de 0,1 s de volta no ``_laco``; a tarefa da tabela ligada no
``start_dsu`` sem esperar cliente; o aviso do último cliente tirado do ``_limpar``.
"""

from __future__ import annotations

import asyncio
import socket
import struct
import time
import zlib
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus, EventTopic
from hefesto_dualsense4unix.daemon import servidor_dsu as sd
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems import dsu
from hefesto_dualsense4unix.utils.espera import prontos_ou_acordado


def _pedido(tipo: int, corpo: bytes) -> bytes:
    pacote = bytearray(b"DSUC")
    pacote += struct.pack("<HHII", 1001, 4 + len(corpo), 0, 24872)
    pacote += struct.pack("<I", tipo) + corpo
    struct.pack_into("<I", pacote, 8, zlib.crc32(bytes(pacote)) & 0xFFFFFFFF)
    return bytes(pacote)


_INSCRICAO = _pedido(0x100002, bytes([1, 0]) + b"\0" * 6)


class _Esperas:
    def __init__(self) -> None:
        self.prazos: list[float | None] = []

    def __call__(self, sock: Any, despertador: int, prazo: float | None) -> list[Any]:
        self.prazos.append(prazo)
        return prontos_ou_acordado(sock, despertador, prazo)


def _mandar(porta: int, pacote: bytes) -> None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.sendto(pacote, ("127.0.0.1", porta))


def test_o_fio_sem_cliente_espera_uma_vez_sem_prazo_e_o_parar_o_acorda() -> None:
    esperas = _Esperas()
    servidor = sd.ServidorDsu(porta=0, esperar=esperas)
    servidor.iniciar()
    try:
        time.sleep(1.0)
    finally:
        comeco = time.monotonic()
        servidor.parar()
        parou_em = time.monotonic() - comeco
    assert esperas.prazos == [None], esperas.prazos[:5]
    assert parou_em < 0.2, f"o parar esperou o fio {parou_em * 1000:.0f} ms"


async def _espera(condicao: Any, limite: float = 2.0) -> bool:
    fim = time.monotonic() + limite
    while time.monotonic() < fim:
        if condicao():
            return True
        await asyncio.sleep(0.005)
    return bool(condicao())


@pytest.mark.asyncio
async def test_a_tabela_so_vive_com_o_emulador(monkeypatch: pytest.MonkeyPatch) -> None:
    montagens: list[float] = []

    def montar(_daemon: Any, entradas: Any = None) -> dict[int, sd.SlotDsu]:
        montagens.append(time.monotonic())
        return {}

    monkeypatch.setattr(dsu, "montar_a_tabela", montar)
    monkeypatch.setattr(dsu, "hub_do_laco", lambda _d: None)
    monkeypatch.setattr(sd, "PRAZO_DA_INSCRICAO_S", 0.3)
    monkeypatch.setattr(sd, "LIMPEZA_S", 0.05)
    esperas = _Esperas()
    original = sd.ServidorDsu.__init__

    def com_esperas(self: Any, **ajustes: Any) -> None:
        original(self, esperar=esperas, **ajustes)

    monkeypatch.setattr(sd.ServidorDsu, "__init__", com_esperas)
    bus = EventBus()
    bus.bind_loop(asyncio.get_running_loop())
    daemon: Any = SimpleNamespace(
        config=SimpleNamespace(dsu_port=0), store=StateStore(), bus=bus,
        _servidor_dsu=None, _tarefa_dsu=None,
    )
    await dsu.start_dsu(daemon)
    tabela = daemon._tarefa_dsu
    try:
        await asyncio.sleep(1.0)
        assert len(montagens) <= 1, f"{len(montagens)} montagens sem emulador"
        assert not tabela.viva

        antes = len(montagens)
        pediu = time.monotonic()
        _mandar(daemon._servidor_dsu.porta, _INSCRICAO)
        assert await _espera(lambda: len(montagens) > antes)
        assert montagens[antes] - pediu < 0.05, "a tabela demorou a nascer com o cliente"
        assert tabela.viva

        antes = len(montagens)
        bus.publish(EventTopic.CONTROLLER_CONNECTED, {"uniq": "aa:bb:cc:00:00:01"})
        assert await _espera(lambda: len(montagens) > antes, limite=0.3)

        assert await _espera(lambda: not tabela.viva, limite=2.0), "o último cliente saiu"
        quietas = len(montagens)
        await asyncio.sleep(0.3)
        assert len(montagens) == quietas
        assert esperas.prazos[-1] is None, "o fio não voltou à espera sem prazo"
    finally:
        await dsu.stop_dsu(daemon)
    assert daemon._tarefa_dsu is None and daemon._servidor_dsu is None
