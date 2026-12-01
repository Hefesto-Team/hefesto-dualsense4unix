"""A troca atômica com ``no_disco_depois``: visível na volta, ``fsync`` no fio da durabilidade.

O caminho da resposta não chama ``fsync``; o arquivo novo inteiro já está no lugar (o que
outro processo lê, e o que sobrevive à queda do serviço); ``esperar_a_fila`` só volta com o
``fsync`` feito e o descritor fechado; e duas trocas seguidas chegam ao disco na ordem.
"""
from __future__ import annotations

import os
import threading
from pathlib import Path

import pytest

from hefesto_dualsense4unix.utils import escrita_inteira as ei


def _descritores() -> int:
    return len(os.listdir("/proc/self/fd"))


def test_a_troca_volta_visivel_sem_fsync_e_o_fio_o_faz_na_ordem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ei.esperar_a_fila(10.0)
    alvo = tmp_path / "perfil.json"
    alvo.write_text("velho")
    liberar = threading.Event()
    no_caminho: list[str] = []
    no_fio: list[str] = []
    original = os.fsync

    def contar(fd: int) -> None:
        if threading.current_thread().name == ei.FIO_DA_DURABILIDADE:
            liberar.wait(5)
            no_fio.append(os.readlink(f"/proc/self/fd/{fd}"))
        else:
            no_caminho.append(os.readlink(f"/proc/self/fd/{fd}"))
        original(fd)

    monkeypatch.setattr(os, "fsync", contar)
    antes = _descritores()
    ei.escrever_inteiro(alvo, "um", no_disco_depois=True)
    ei.escrever_inteiro(alvo, "dois", no_disco_depois=True)
    assert alvo.read_text() == "dois"
    assert no_caminho == []
    assert not ei.esperar_a_fila(0.05)
    liberar.set()
    assert ei.esperar_a_fila(10.0)
    assert len(no_fio) == 2
    assert _descritores() == antes
    assert [p.name for p in tmp_path.iterdir() if p.name.endswith(".tmp")] == []


def test_sem_a_escolha_o_fsync_segue_antes_da_troca(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ei.esperar_a_fila(10.0)
    no_caminho: list[int] = []
    original = os.fsync

    def contar(fd: int) -> None:
        if threading.current_thread().name != ei.FIO_DA_DURABILIDADE:
            no_caminho.append(fd)
        original(fd)

    monkeypatch.setattr(os, "fsync", contar)
    ei.escrever_inteiro(tmp_path / "a.json", "x")
    assert len(no_caminho) == 1


def test_o_laco_nao_para_no_fsync_da_bandeira_do_modo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """O caminho das pilhas do vigia em 01/12: `_poll_loop` → `save_gamepad_emulation`."""
    import asyncio
    import time

    from hefesto_dualsense4unix.utils import session
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir

    ei.esperar_a_fila(10.0)
    original = os.fsync
    no_laco: list[int] = []
    fio_do_laco: list[int] = []

    def disco_lento(fd: int) -> None:
        if threading.get_ident() in fio_do_laco:
            no_laco.append(fd)
        time.sleep(0.3)
        original(fd)

    monkeypatch.setattr(os, "fsync", disco_lento)

    async def cena() -> float:
        fio_do_laco.append(threading.get_ident())
        pior, batida = 0.0, time.monotonic()

        async def bater() -> None:
            nonlocal pior, batida
            for _ in range(20):
                await asyncio.sleep(0.01)
                agora = time.monotonic()
                pior, batida = max(pior, agora - batida), agora

        batidas = asyncio.create_task(bater())
        await asyncio.sleep(0.02)
        assert session.save_gamepad_emulation(True, "xbox")
        assert session.save_last_profile("Corrida")
        await batidas
        return pior

    pior = asyncio.run(cena())
    assert no_laco == []
    assert pior < 0.15, f"o laço parou {pior:.3f} s esperando o disco"
    assert (config_dir() / "gamepad_emulation.flag").read_text() == "xbox\n"
    assert ei.esperar_a_fila(10.0)
