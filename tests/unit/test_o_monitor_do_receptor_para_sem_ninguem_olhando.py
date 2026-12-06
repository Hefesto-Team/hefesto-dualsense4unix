"""O monitor do receptor 2.4G só lê com alguém olhando (fundo-06 da leva de otimização).

Medido em 06/12/2026, antes da cura: o fio `receptores-2-4g` nascia na primeira pergunta da janela
e nada o parava; esperava os nós com prazo de 0,25 s (50 trocas/s com o mouse quase parado)
e refazia o censo do barramento a cada 10 s. A cura: cada pergunta renova um prazo de 60 s e o prazo
vencido para o fio; o censo se refaz só quando o dono do evento diz que `/dev/input` mudou; a espera
não tem prazo, e o `parar` acorda o fio por um despertador.
"""
from __future__ import annotations

import asyncio
import contextlib
import os
import time
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.integrations import receptor_sem_fio as rx
from hefesto_dualsense4unix.utils import espera

CHAVE = "usb:aaaa:bbbb"
OUTRA = "usb:cccc:dddd"
MOUSE = "/dev/input/event8"
TECLADO = "/dev/input/event9"
NOVO = "/dev/input/event12"


class _Pipes:
    """Um pipe por caminho: o evdev de mentira, e quem fechou o quê."""

    def __init__(self) -> None:
        self.por_caminho: dict[str, tuple[int, int]] = {}
        self.fechados: list[int] = []

    def abrir(self, caminho: str) -> int:
        if caminho not in self.por_caminho:
            r, w = os.pipe()
            os.set_blocking(r, False)
            self.por_caminho[caminho] = (r, w)
        return self.por_caminho[caminho][0]

    def fechar(self, fd: int) -> None:
        self.fechados.append(fd)

    def escrever(self, caminho: str, *eventos: tuple[int, int, int, float]) -> None:
        os.write(self.por_caminho[caminho][1], b"".join(
            rx._EVENTO.pack(int(t), int((t % 1) * 1_000_000), tipo, codigo, valor)
            for tipo, codigo, valor, t in eventos))

    def leitor(self, caminho: str) -> int:
        return self.por_caminho[caminho][0]

    def fechar_tudo(self) -> None:
        for r, w in self.por_caminho.values():
            for fd in (r, w):
                with contextlib.suppress(OSError):
                    os.close(fd)


class _Dono:
    """O dono do evento de mentira: a geração dos nomes de `/dev/input` e quem a ouve."""

    def __init__(self) -> None:
        self.geracao = 0
        self.ouvintes: list[Any] = []

    def ficha(self, *_pedidos: Any) -> tuple[int, ...]:
        return (1, self.geracao)

    def ouvir(self, ouvinte: Any) -> Any:
        self.ouvintes.append(ouvinte)
        return lambda: self.ouvintes.remove(ouvinte)

    def subir(self) -> None:
        self.geracao += 1
        for ouvinte in list(self.ouvintes):
            ouvinte()


@pytest.fixture
def pipes() -> Any:
    p = _Pipes()
    yield p
    p.fechar_tudo()


MONITOR = rx.MonitorDosReceptores


def _monitor(pipes: _Pipes, varrer: Any, dono: Any) -> rx.MonitorDosReceptores:
    return MONITOR(varrer, abrir=pipes.abrir, fechar=pipes.fechar, relogio=lambda: 500.0,
                   dono=dono)


def _esperar(condicao: Any, segundos: float = 2.0) -> bool:
    fim = time.monotonic() + segundos
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.005)
    return condicao()


class _Handlers(IpcHandlersMixin):
    pass


def test_o_fio_vive_so_enquanto_alguem_pergunta(
    monkeypatch: pytest.MonkeyPatch, pipes: _Pipes
) -> None:
    agora = [0.0]
    agendados: list[float] = []
    monkeypatch.setattr(rx, "MonitorDosReceptores", lambda varrer: _monitor(pipes, varrer, _Dono()))
    h = _Handlers()
    h._varrer_os_receptores = lambda: {CHAVE: (MOUSE, TECLADO)}
    h._relogio_dos_receptores = lambda: agora[0]  # type: ignore[method-assign]
    h._agendar_o_prazo_dos_receptores = (  # type: ignore[method-assign]
        lambda s: agendados.append(s) or object())

    h._os_receptores_publicam()
    monitor = h._monitor_de_receptores
    try:
        assert monitor.vivo, "a pergunta não ligou o monitor"
        assert _esperar(lambda: len(monitor._abertos) == 2)
        assert agendados == [60.0]
        agora[0] = 30.0
        h._os_receptores_publicam()
        assert agendados == [60.0], "cada pergunta agendou um prazo novo, em vez de renovar"
        agora[0] = 61.0
        h._o_prazo_dos_receptores_venceu()
        assert monitor.vivo and agendados == [60.0, 29.0], "o prazo renovado não se rearmou"
        agora[0] = 91.0
        abertos = sorted(monitor._abertos)
        h._o_prazo_dos_receptores_venceu()
        assert not monitor.vivo, "61 s sem pergunta e o fio do receptor segue vivo"
        assert sorted(pipes.fechados) == abertos and monitor._despertador is None
        h._os_receptores_publicam()
        assert monitor.vivo, "a pergunta depois do prazo não religou o monitor"
    finally:
        monitor.parar()


@pytest.mark.asyncio
async def test_o_prazo_e_um_disparo_do_laco() -> None:
    h = _Handlers()
    h._monitor_de_receptores = SimpleNamespace(publicar=dict, iniciar=lambda: None)
    h._os_receptores_publicam()
    prazo = h._prazo_dos_receptores
    assert prazo is not None, "a pergunta no laço não armou o prazo"
    try:
        restante = prazo.when() - asyncio.get_running_loop().time()
        assert 59.0 < restante <= 60.0
        h._os_receptores_publicam()
        assert h._prazo_dos_receptores is prazo
    finally:
        prazo.cancel()


@pytest.mark.asyncio
async def test_sem_saude_o_state_full_nao_liga_nem_renova() -> None:
    from tests.unit.test_o_estado_que_a_aba_pede import _handlers

    h = _handlers()[0]
    agora = [10.0]
    h._relogio_dos_receptores = lambda: agora[0]  # type: ignore[method-assign]
    await h._handle_daemon_state_full({"saude": False})
    assert h._receptores_olhados_em == float("-inf"), "`saude: false` renovou o monitor"
    await h._handle_daemon_state_full({})
    assert h._receptores_olhados_em == 10.0
    agora[0] = 50.0
    await h._handle_daemon_state_full({"saude": False})
    assert h._receptores_olhados_em == 10.0
    if h._prazo_dos_receptores is not None:
        h._prazo_dos_receptores.cancel()


def test_o_censo_so_se_refaz_quando_o_dono_diz_que_mudou(
    monkeypatch: pytest.MonkeyPatch, pipes: _Pipes
) -> None:
    relogio = [0.0]
    monkeypatch.setattr(rx, "time", SimpleNamespace(monotonic=lambda: relogio[0], time=time.time))
    censos: list[float] = []
    onde = {CHAVE: (MOUSE, TECLADO)}

    def varrer() -> dict[str, tuple[str, ...]]:
        censos.append(relogio[0])
        return dict(onde)

    dono = _Dono()
    m = _monitor(pipes, varrer, dono)
    for segundo in range(31):
        relogio[0] = float(segundo)
        m.passo(0.0)
    assert censos == [0.0], f"30 s sem hotplug e o censo rodou {len(censos)} vezes"

    onde[OUTRA] = (NOVO,)
    dono.subir()
    m.passo(0.0)
    assert len(censos) == 2, "o receptor que entrou não refez o censo"
    pipes.escrever(NOVO, (rx.EV_KEY, 30, 1, 100.0), (rx.EV_KEY, 30, 2, 101.5))
    m.passo(0.0)
    assert m.publicar()[OUTRA]["teclas_presas"] == 1, "o nó novo não passou a ser lido"

    del onde[CHAVE]
    onde[OUTRA] = (MOUSE,)
    dono.subir()
    m.passo(0.0)
    assert {pipes.leitor(TECLADO), pipes.leitor(NOVO)} <= set(pipes.fechados), (
        "o receptor que saiu e o nó que trocou de porta seguem abertos")
    assert set(m.publicar()) == {OUTRA} and m.publicar()[OUTRA]["lendo"]
    m.passo(0.0)
    assert len(censos) == 3


def test_a_espera_nao_tem_prazo_e_o_parar_acorda_o_fio(
    monkeypatch: pytest.MonkeyPatch, pipes: _Pipes
) -> None:
    prazos: list[float | None] = []
    original = espera.prontos_para_ler

    def anotar(alvos: Any, prazo_s: float | None) -> Any:
        prazos.append(prazo_s)
        return original(alvos, prazo_s)

    monkeypatch.setattr(espera, "prontos_para_ler", anotar)
    censos: list[int] = []
    dono = _Dono()
    m = _monitor(pipes, lambda: censos.append(1) or {CHAVE: (MOUSE, TECLADO)}, dono)
    m.iniciar()
    try:
        assert _esperar(lambda: len(prazos) >= 1 and len(m._abertos) == 2)
        time.sleep(0.3)
        assert len(prazos) == 1, f"o fio acordou {len(prazos)} vezes sem evento nenhum"
        assert prazos == [None], f"a espera tem prazo: {prazos}"
        dono.subir()
        assert _esperar(lambda: len(censos) == 2), "o hotplug não acordou o fio"
    finally:
        t0 = time.monotonic()
        m.parar()
        gasto = time.monotonic() - t0
    assert gasto < 0.05, f"o parar levou {gasto * 1000:.0f} ms: o fio não acordou"
    assert not m.vivo and dono.ouvintes == []


def test_sem_dono_o_censo_segue_o_relogio(pipes: _Pipes) -> None:
    """Sem `inotify` (o dono desarmado), o censo volta ao relógio de `varredura_s`."""
    censos: list[int] = []
    m = rx.MonitorDosReceptores(lambda: censos.append(1) or {}, abrir=pipes.abrir,
                                fechar=pipes.fechar, varredura_s=0.0)
    m._dono = lambda: None  # type: ignore[method-assign]
    m.passo(0.0)
    m.passo(0.0)
    assert len(censos) == 2
