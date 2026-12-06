"""As extensões, a porta e o leitor de memória esperam o evento, não o relógio.

Medido em 06/12/2026 (processamento-06): a vigia do registro das extensões dava 1 volta por segundo
no laço principal, com o `stat` síncrono do registro; o leitor do estado (o pai do jogo) acordava
4 vezes por segundo esperando o fim do jogo; a porta tentava o soquete do leitor a cada segundo
com a extensão inscrita e sem jogo.

MORDIDAS: a vigia de volta ao `sleep(1)` relê sem o registro mudar; sem a rede da troca em curso a
troca que acaba não reconcilia; o `select(0.25)` de volta no leitor espera com prazo; a porta de
volta à tentativa de 1 s tenta sem jogo; a espera sem piso gira o laço com a conferência vencida.
"""
# ruff: noqa: F811
from __future__ import annotations

import asyncio
import os
import selectors
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any, ClassVar

import pytest

from hefesto_dualsense4unix.core import o_dono_do_evento as ode
from hefesto_dualsense4unix.core.events import EventBus, EventTopic
from hefesto_dualsense4unix.integrations import leitor_do_estado as leitor
from hefesto_dualsense4unix.mods import porta as modulo_da_porta
from hefesto_dualsense4unix.mods import supervisor as sup
from hefesto_dualsense4unix.mods.instalador import Lugares
from hefesto_dualsense4unix.mods.porta import Porta
from tests.unit.test_as_modificacoes_rodam_fora_do_daemon import (  # noqa: F401
    _supervisor,
    curto,
    lar,
)


@pytest.fixture
def dono(tmp_path: Path) -> Iterator[ode.DonoDoEvento]:
    (tmp_path / "e").mkdir()
    (tmp_path / "n").mkdir()
    assert ode.armar(entradas=str(tmp_path / "e"), nos=str(tmp_path / "n"))
    try:
        armado = ode.dono_armado()
        assert armado is not None
        yield armado
    finally:
        ode.desarmar()


def _vigia_contando(lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> tuple[Any, list[int]]:
    lar.registro.parent.mkdir(parents=True, exist_ok=True)
    lar.registro.write_text("{}", encoding="utf-8")
    supervisor = _supervisor(lar, procurar_bwrap=False, intervalo_s=0.05)
    supervisor._o_barramento_ouve = True
    reconciliadas: list[int] = []

    async def reconciliar() -> None:
        reconciliadas.append(1)
        supervisor._marca_do_registro = supervisor._marca()

    monkeypatch.setattr(supervisor, "reconciliar", reconciliar)
    return supervisor, reconciliadas


@pytest.mark.asyncio
async def test_o_registro_que_nao_muda_nao_acorda_a_vigia(
    lar: Lugares, dono: ode.DonoDoEvento, monkeypatch: pytest.MonkeyPatch,
) -> None:
    supervisor, reconciliadas = _vigia_contando(lar, monkeypatch)
    supervisor._marca_do_registro = supervisor._marca()
    marcas: list[int] = []
    marca = supervisor._marca
    def contar() -> Any:
        marcas.append(1)
        return marca()

    monkeypatch.setattr(supervisor, "_marca", contar)
    laco = asyncio.get_running_loop()
    laco.add_reader(dono.descritor, dono.drenar)
    vigia = asyncio.create_task(supervisor._vigiar_o_registro())
    try:
        await asyncio.sleep(0.1)
        marcas.clear()
        await asyncio.sleep(1.0)
        assert reconciliadas == [] and marcas == [], (
            f"{len(marcas)} stat do registro em 1 s sem escrita (a volta de 0,05 s faria 20)")
        novo = lar.registro.with_name("registro-novo.tmp")
        novo.write_text('{"mudou": 1}', encoding="utf-8")
        os.replace(novo, lar.registro)
        fim = time.monotonic() + 1.0
        while not reconciliadas and time.monotonic() < fim:
            await asyncio.sleep(0.01)
        assert reconciliadas == [1], "a escrita atômica do registro não acordou a vigia"
    finally:
        vigia.cancel()
        laco.remove_reader(dono.descritor)
        with pytest.raises(asyncio.CancelledError):
            await vigia


@pytest.mark.asyncio
async def test_a_troca_que_acaba_reconcilia_no_prazo_sem_evento(
    lar: Lugares, dono: ode.DonoDoEvento, monkeypatch: pytest.MonkeyPatch,
) -> None:
    supervisor, reconciliadas = _vigia_contando(lar, monkeypatch)
    supervisor._marca_do_registro = supervisor._marca()
    supervisor._estados["exemplo"] = sup.EstadoDaModificacao(estado="atualizando")
    vigia = asyncio.create_task(supervisor._vigiar_o_registro())
    try:
        fim = time.monotonic() + 1.0
        while not reconciliadas and time.monotonic() < fim:
            await asyncio.sleep(0.01)
        assert reconciliadas, "a troca acabou e a vigia não reconciliou no prazo"
        supervisor._estados.clear()
        await asyncio.sleep(0.1)
        antes = len(reconciliadas)
        await asyncio.sleep(0.5)
        assert len(reconciliadas) == antes
    finally:
        vigia.cancel()
        with pytest.raises(asyncio.CancelledError):
            await vigia


def test_a_conferencia_vencida_nao_gira_o_laco(
    lar: Lugares, monkeypatch: pytest.MonkeyPatch,
) -> None:
    from types import SimpleNamespace

    supervisor, _ = _vigia_contando(lar, monkeypatch)
    supervisor._registro_lido = {
        "x": SimpleNamespace(id="x", origem="git", atualiza_sozinha=True)}
    supervisor._proxima_conferencia["x"] = time.monotonic() - 10.0
    assert supervisor._ate_o_proximo_prazo() >= supervisor.intervalo_s, (
        "a conferência vencida que a volta não abriu daria espera zero no laço principal")


def test_sem_o_dono_a_vigia_segue_a_volta(lar: Lugares, monkeypatch: pytest.MonkeyPatch) -> None:
    supervisor, _ = _vigia_contando(lar, monkeypatch)
    assert supervisor._ouvir_o_registro(asyncio.new_event_loop(), asyncio.Event(), None) is None


class _Seletor(selectors.DefaultSelector):
    prazos: ClassVar[list[float | None]] = []

    def select(self, timeout: float | None = None) -> Any:
        _Seletor.prazos.append(timeout)
        return super().select(timeout)


def _servir(curto: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[int, float]:
    _Seletor.prazos = []
    monkeypatch.setattr(selectors, "DefaultSelector", _Seletor)
    filho = os.posix_spawnp("sleep", ["sleep", "0.3"], os.environ)
    inicio = time.monotonic()
    codigo = leitor._atender_enquanto_vive(filho, object(), curto / "l.sock")  # type: ignore[arg-type]
    return codigo, time.monotonic() - inicio


def test_o_leitor_acorda_no_fim_do_jogo_sem_prazo(
    curto: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    codigo, levou = _servir(curto, monkeypatch)
    assert codigo == 0
    assert set(_Seletor.prazos) == {None}, f"o leitor esperou com prazo: {_Seletor.prazos[:4]}"
    assert len(_Seletor.prazos) <= 2 and levou < 0.3 + 0.2


def test_sem_pidfd_o_leitor_pergunta_como_antes(
    curto: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def sem_pidfd(_pid: int) -> int:
        raise OSError(38, "sem pidfd")

    monkeypatch.setattr(os, "pidfd_open", sem_pidfd)
    codigo, _ = _servir(curto, monkeypatch)
    assert codigo == 0 and set(_Seletor.prazos) == {leitor.ESPERA_SEM_PIDFD_S}


@pytest.mark.asyncio
async def test_a_porta_sem_jogo_nao_tenta_o_leitor(monkeypatch: pytest.MonkeyPatch) -> None:
    tentativas: list[float] = []

    async def conectar(_caminho: str) -> Any:
        tentativas.append(time.monotonic())
        raise OSError("sem leitor")

    monkeypatch.setattr(asyncio, "open_unix_connection", conectar)
    monkeypatch.setattr(modulo_da_porta, "ESPERA_DO_LEITOR_S", 0.2)
    porta = object.__new__(Porta)
    porta.bus = EventBus()
    fila: asyncio.Queue[Any] = asyncio.Queue()
    pedido = {"entradas": [{"nome": "vida", "hz": 30}]}
    tarefa = asyncio.create_task(porta._ler_a_memoria(fila, pedido))
    try:
        await asyncio.sleep(1.0)
        assert tentativas == [], f"{len(tentativas)} tentativas em 1 s sem jogo"
        porta.bus.publish(EventTopic.JOGO_IDENTIDADE, {"chave": "steam_app_1"})
        await asyncio.sleep(0.1)
        assert len(tentativas) == 1
        await asyncio.sleep(0.3)
        assert len(tentativas) == 2
        await asyncio.sleep(0.5)
        assert len(tentativas) == 3, "o recuo não dobrou (0,2 s, depois 0,4 s)"
    finally:
        tarefa.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tarefa
