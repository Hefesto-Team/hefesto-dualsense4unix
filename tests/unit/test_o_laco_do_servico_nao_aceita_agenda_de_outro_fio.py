"""O-LACO-DO-SERVICO-NAO-ACEITA-AGENDA-DE-OUTRO-FIO-01 — o heap dos timers não se mexe de fora.

A queda de 06/12/2026 (SIGSEGV no ``heappop`` do ``_run_once``): o ``call_later`` de outro fio
mexe no heap junto com o fio do laço, e o heap sai fora de ordem, duplicado ou com
``RuntimeError: list changed size during iteration``. O :class:`LacoDoServico` leva o pedido ao
fio do laço e diz no diário quem chamou.

MORDIDAS: sem o ``call_at`` próprio, o timer de fora entra no heap e o martelo o quebra; sem o
``loop_factory``, o serviço não confere; a régua reprova o fechamento que agenda sem ``threadsafe``.
"""

from __future__ import annotations

import ast
import asyncio
import inspect
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import laco_do_servico, main
from hefesto_dualsense4unix.daemon.laco_do_servico import AgendaDeOutroFioError, LacoDoServico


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
        no_heap_na_volta = len(laco._scheduled)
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
                quebra = _heap_inteiro(list(laco._scheduled))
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
            except AgendaDeOutroFioError as exc:
                recusa.append(exc)

        threading.Thread(target=tentar).start()
        await asyncio.sleep(0.05)
        return recusa[0] if recusa else None

    try:
        recusa = laco.run_until_complete(principal())
    finally:
        laco.close()
    assert isinstance(recusa, AgendaDeOutroFioError)
    assert [a["evento"] for a in avisos] == ["laco_agendado_de_outro_fio"]
    assert "test_o_laco_do_servico_nao_aceita_agenda_de_outro_fio.py" in avisos[0]["onde"]


def test_o_servico_roda_no_laco_que_confere_o_fio() -> None:
    """Do 3.10 em diante (o ``loop_factory`` do ``asyncio.run`` só nasceu no 3.12)."""
    fonte = inspect.getsource(main.run_daemon)
    assert "rodar_no_laco_do_servico(vigiado(daemon.run()))" in fonte

    async def qual_laco() -> type:
        return type(asyncio.get_running_loop())

    politica = asyncio.get_event_loop_policy()
    assert laco_do_servico.rodar_no_laco_do_servico(qual_laco()) is LacoDoServico
    assert asyncio.get_event_loop_policy() is politica


_AGENDA_DO_LACO = {"call_soon", "call_later", "call_at", "create_task", "add_reader",
                   "remove_reader", "add_writer", "remove_writer"}

_CALLBACKS_DO_PROPRIO_LACO = {
    ("daemon/connection.py", "laco.remove_reader"),
    ("daemon/subsystems/telemetria_do_jogo.py", "self._laco.add_reader"),
    ("daemon/subsystems/telemetria_do_jogo.py", "self._laco.remove_reader"),
    ("daemon/subsystems/vigia_do_laco.py", "self._laco.create_task"),
    ("mods/supervisor.py", "loop.remove_reader"),
}


def _agendas_suspeitas(arvore: ast.AST) -> list[tuple[int, str]]:
    """A agenda do laço num laço guardado (``self._laco``) ou num fechamento (o laço de uma
    função de fora, numa função de dentro): os dois são o que se entrega a outro fio."""
    achados: list[tuple[int, str]] = []

    def locais(no: ast.AST) -> set[str]:
        args = getattr(no, "args", None)
        nomes = {a.arg for a in (args.posonlyargs + args.args + args.kwonlyargs)} if args else set()
        for filho in ast.walk(no):
            if isinstance(filho, ast.Name) and isinstance(filho.ctx, ast.Store):
                nomes.add(filho.id)
        return nomes

    def visitar(no: ast.AST, escopos: list[set[str]]) -> None:
        if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            escopos = [*escopos, locais(no)]
        if isinstance(no, ast.Call) and isinstance(no.func, ast.Attribute) \
                and no.func.attr in _AGENDA_DO_LACO:
            alvo = no.func.value
            if isinstance(alvo, ast.Name) and escopos and alvo.id not in escopos[-1] \
                    and any(alvo.id in e for e in escopos[:-1]):
                achados.append((no.lineno, f"{alvo.id}.{no.func.attr}"))
            if isinstance(alvo, ast.Attribute) and isinstance(alvo.value, ast.Name) \
                    and alvo.value.id == "self" and ("laco" in alvo.attr or "loop" in alvo.attr):
                achados.append((no.lineno, f"self.{alvo.attr}.{no.func.attr}"))
        for filho in ast.iter_child_nodes(no):
            visitar(filho, escopos)

    visitar(arvore, [])
    return achados


def test_a_agenda_do_laco_entregue_a_outro_fio_passa_pelo_threadsafe() -> None:
    """Régua: o laço guardado ou fechado numa função de dentro só agenda pelo
    ``call_soon_threadsafe``; a exceção listada é callback do próprio laço, conferida."""
    raiz = Path(main.__file__).resolve().parents[1]
    achados = set()
    for arquivo in sorted(raiz.rglob("*.py")):
        relativo = arquivo.relative_to(raiz).as_posix()
        if relativo.startswith(("interface/", "app/", "gui/")):
            continue
        for linha, chamada in _agendas_suspeitas(ast.parse(arquivo.read_text(), relativo)):
            if (relativo, chamada) not in _CALLBACKS_DO_PROPRIO_LACO:
                achados.add(f"{relativo}:{linha} {chamada}")
    assert not achados, sorted(achados)


def test_a_regua_da_agenda_morde_o_fechamento_entregue_a_um_fio() -> None:
    errado = ast.parse(
        "def f():\n"
        "    laco = asyncio.get_running_loop()\n"
        "    def no_fio():\n"
        "        laco.call_later(1, print)\n"
        "    threading.Thread(target=no_fio).start()\n")
    certo = ast.parse(
        "def f():\n"
        "    laco = asyncio.get_running_loop()\n"
        "    def no_fio():\n"
        "        laco.call_soon_threadsafe(print)\n"
        "    laco.call_later(1, print)\n")
    assert _agendas_suspeitas(errado) == [(4, "laco.call_later")]
    assert _agendas_suspeitas(certo) == []
