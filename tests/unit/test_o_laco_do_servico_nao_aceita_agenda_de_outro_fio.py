"""O-LACO-DO-SERVICO-NAO-ACEITA-AGENDA-DE-OUTRO-FIO-01 — o heap dos timers não se mexe de fora.

A queda de 06/12/2026 (SIGSEGV no ``heappop`` do ``_run_once``): o ``call_later`` de outro fio
mexe no heap junto com o fio do laço, e o heap sai fora de ordem, duplicado ou com
``RuntimeError: list changed size during iteration``. O :class:`LacoDoServico` leva o pedido ao
fio do laço e diz no diário quem chamou.

MORDIDAS: sem o ``call_at`` próprio, o timer de outro fio entra no heap na hora, o martelo de
quatro fios quebra o heap e o estrito não recusa; sem o ``loop_factory``, o serviço não confere.
"""

from __future__ import annotations

import asyncio
import inspect
import threading
import time
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import laco_do_servico, main
from hefesto_dualsense4unix.daemon.laco_do_servico import AgendaDeOutroFio, LacoDoServico


def _de_outro_fio(chamar: Any) -> Any:
    resultado: list[Any] = []
    fio = threading.Thread(target=lambda: resultado.append(chamar()))
    fio.start()
    fio.join()
    return resultado[0]


def _heap_inteiro(heap: list[asyncio.TimerHandle]) -> str | None:
    for i in range(len(heap)):
        for filho in (2 * i + 1, 2 * i + 2):
            if filho < len(heap) and heap[filho].when() < heap[i].when():
                return f"fora de ordem na posição {i}"
    if len({id(h) for h in heap}) != len(heap):
        return "o mesmo timer duas vezes"
    return None


def test_o_timer_de_outro_fio_entra_no_heap_pelo_fio_do_laco() -> None:
    laco = LacoDoServico()
    chegou = threading.Event()

    async def principal() -> tuple[int, bool]:
        timer = _de_outro_fio(lambda: laco.call_later(0.01, chegou.set))
        no_heap_na_volta = len(laco._scheduled)  # type: ignore[attr-defined]
        await asyncio.sleep(0.1)
        return no_heap_na_volta, isinstance(timer, asyncio.TimerHandle)

    try:
        no_heap, e_timer = laco.run_until_complete(principal())
    finally:
        laco.close()
    assert no_heap == 0, "o timer de outro fio entrou no heap fora do fio do laço"
    assert e_timer and chegou.is_set()


def test_o_timer_de_outro_fio_cancelado_antes_da_volta_nao_roda() -> None:
    laco = LacoDoServico()
    rodou = threading.Event()

    async def principal() -> None:
        timer = _de_outro_fio(lambda: laco.call_later(0.01, rodou.set))
        timer.cancel()
        await asyncio.sleep(0.05)

    try:
        laco.run_until_complete(principal())
    finally:
        laco.close()
    assert not rodou.is_set()


def test_quatro_fios_martelando_nao_quebram_o_heap() -> None:
    laco = LacoDoServico()
    erros: list[BaseException] = []

    async def principal() -> str | None:
        parar = threading.Event()

        def martelar() -> None:
            try:
                while not parar.is_set():
                    laco.call_later(0.0005, lambda: None)
            except BaseException as exc:
                erros.append(exc)

        fios = [threading.Thread(target=martelar, daemon=True) for _ in range(4)]
        for fio in fios:
            fio.start()
        quebra = None
        fim = time.monotonic() + 1.5
        try:
            while time.monotonic() < fim and quebra is None:
                for _ in range(50):
                    laco.call_later(0.0003, lambda: None)
                await asyncio.sleep(0)
                quebra = _heap_inteiro(list(laco._scheduled))  # type: ignore[attr-defined]
        finally:
            parar.set()
            for fio in fios:
                fio.join(2.0)
        return quebra

    try:
        quebra = laco.run_until_complete(principal())
    finally:
        laco.close()
    assert quebra is None, quebra
    assert erros == []


def test_o_estrito_recusa_e_o_do_servico_diz_quem_chamou_uma_vez(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    avisos: list[dict[str, Any]] = []
    monkeypatch.setattr(laco_do_servico.logger, "error",
                        lambda evento, **campos: avisos.append({"evento": evento, **campos}))
    laco = LacoDoServico()

    def agendar() -> None:
        laco.call_soon(lambda: None)

    async def principal() -> BaseException | None:
        _de_outro_fio(agendar)
        _de_outro_fio(agendar)
        laco.estrito = True
        recusa: list[BaseException] = []

        def tentar() -> None:
            try:
                agendar()
            except AgendaDeOutroFio as exc:
                recusa.append(exc)

        threading.Thread(target=tentar).start()
        await asyncio.sleep(0.05)
        return recusa[0] if recusa else None

    try:
        recusa = laco.run_until_complete(principal())
    finally:
        laco.close()
    assert isinstance(recusa, AgendaDeOutroFio)
    assert [a["evento"] for a in avisos] == ["laco_agendado_de_outro_fio"]
    assert "test_o_laco_do_servico_nao_aceita_agenda_de_outro_fio.py" in avisos[0]["onde"]


def test_o_servico_roda_no_laco_que_confere_o_fio() -> None:
    fonte = inspect.getsource(main.run_daemon)
    assert "loop_factory=LacoDoServico" in fonte
