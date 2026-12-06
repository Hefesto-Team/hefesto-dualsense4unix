"""O botão do microfone avisa; ninguém pergunta a 20 Hz.

Sprint O-BOTAO-DO-MIC-AVISA-NINGUEM-PERGUNTA-01 (fundo-05). O laço das bordas lia o contador a
cada 50 ms, tomando o ``_io_lock`` (20 idas ao fio por segundo, sempre). Agora o fio do report
toca o sino do backend no aperto, no bit de mudo que muda (o primeiro report inclusive) e no
controle que entra ou sai, e o laço lê só depois dele.

MORDIDAS: devolver o ``asyncio.sleep`` ao laço (40 leituras em 2 s); tirar o sino do
``_registrar_borda_do_mic``; tirar o sino do primeiro report (o primeiro aperto do controle
recém-chegado é engolido).
"""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Any

import pytest

from hefesto_dualsense4unix.core import backend_pydualsense as bp
from hefesto_dualsense4unix.core.events import EventBus, EventTopic
from hefesto_dualsense4unix.daemon import lifecycle
from hefesto_dualsense4unix.daemon.subsystems import hotkey, mic_da_mesa
from hefesto_dualsense4unix.integrations.dualsense_bt_audio import STATUS_MIC_MUDO
from tests.unit.sino_do_mic_de_mentira import ComSinoDoMic

P1, P2 = "aabbcc000001", "aabbcc000002"


class _Backend(ComSinoDoMic):
    def __init__(self) -> None:
        self.bordas: dict[str, tuple[int, bool, float | None]] = {P1: (0, False, None)}
        self.leituras = 0

    def bordas_do_mic(self) -> dict[str, tuple[int, bool, float | None]]:
        self.leituras += 1
        return dict(self.bordas)

    def apertar(self, uniq: str) -> None:
        seq, mudo, _ = self.bordas[uniq]
        self.bordas[uniq] = (seq + 1, not mudo, time.monotonic())


class _Daemon:
    def __init__(self, backend: Any) -> None:
        self.bus = EventBus()
        self.controller = backend
        self._parando = False

    def _is_stopping(self) -> bool:
        return self._parando


@pytest.fixture(autouse=True)
def _guardas_curtas(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lifecycle, "INPUT_GRACE_SEC", 0.1)
    monkeypatch.setattr(hotkey, "MIC_SOSSEGO_S", 0.3)


async def _com_o_laco(daemon: _Daemon, corpo: Any) -> list[dict[str, Any]]:
    daemon.bus.bind_loop(asyncio.get_running_loop())
    fila = daemon.bus.subscribe(EventTopic.MIC_DA_MESA)
    tarefa = asyncio.create_task(mic_da_mesa.mic_da_mesa_loop(daemon))  # type: ignore[arg-type]
    try:
        await corpo()
    finally:
        tarefa.cancel()
        await asyncio.gather(tarefa, return_exceptions=True)
    publicados = []
    while not fila.empty():
        publicados.append(fila.get_nowait())
    return publicados


def _de_outro_fio(acao: Any) -> None:
    fio = threading.Thread(target=acao)
    fio.start()
    fio.join()


def test_parado_o_laco_le_uma_vez_e_o_aperto_chega_na_hora() -> None:
    backend = _Backend()
    daemon = _Daemon(backend)
    tempos: dict[str, float] = {}

    async def corpo() -> None:
        await asyncio.sleep(2.0)
        tempos["leituras_paradas"] = backend.leituras
        backend.apertar(P1)
        tempos["apertou"] = time.monotonic()
        _de_outro_fio(backend.tocar_o_sino_do_mic)
        for _ in range(200):
            await asyncio.sleep(0.001)
            if daemon.bus.contagem_por_topico().get(EventTopic.MIC_DA_MESA):
                tempos["chegou"] = time.monotonic()
                break

    publicados = asyncio.run(_com_o_laco(daemon, corpo))
    assert tempos["leituras_paradas"] <= 1, "o laço pergunta sem aperto"
    assert [p["uniq"] for p in publicados] == [P1]
    assert tempos["chegou"] - tempos["apertou"] < 0.02
    assert backend.leituras == 2


def test_o_controle_que_chega_com_o_contador_em_7_so_conta_o_aperto_seguinte() -> None:
    backend = _Backend()
    daemon = _Daemon(backend)

    async def corpo() -> None:
        await asyncio.sleep(0.2)
        backend.bordas[P2] = (7, False, None)
        backend.tocar_o_sino_do_mic()
        await asyncio.sleep(0.05)
        backend.apertar(P2)
        backend.tocar_o_sino_do_mic()
        await asyncio.sleep(0.05)

    publicados = asyncio.run(_com_o_laco(daemon, corpo))
    assert [(p["uniq"], p["seq"]) for p in publicados] == [(P2, 8)]


def test_o_repique_de_cem_sinos_le_pouco_e_vira_um_gesto() -> None:
    backend = _Backend()
    daemon = _Daemon(backend)

    async def corpo() -> None:
        await asyncio.sleep(0.2)
        backend.apertar(P1)

        def _rajada() -> None:
            for _ in range(100):
                backend.tocar_o_sino_do_mic()

        _de_outro_fio(_rajada)
        await asyncio.sleep(0.1)

    publicados = asyncio.run(_com_o_laco(daemon, corpo))
    assert len(publicados) == 1
    assert backend.leituras <= 3, "o Event junta os sinos de um despertar"


def test_a_parada_derruba_os_tres_lacos_sem_prazo_de_fila() -> None:
    from hefesto_dualsense4unix.daemon.subsystems.hotkey import mic_button_loop, mic_do_jogo_loop

    daemon = _Daemon(_Backend())

    async def cena() -> float:
        daemon.bus.bind_loop(asyncio.get_running_loop())
        tarefas = [
            asyncio.create_task(laco(daemon))  # type: ignore[arg-type]
            for laco in (mic_da_mesa.mic_da_mesa_loop, mic_button_loop, mic_do_jogo_loop)
        ]
        await asyncio.sleep(0.1)
        inicio = time.monotonic()
        daemon._parando = True
        for tarefa in tarefas:
            tarefa.cancel()
        await asyncio.gather(*tarefas, return_exceptions=True)
        return time.monotonic() - inicio

    assert asyncio.run(cena()) < 1.0


def test_o_fio_do_report_toca_o_sino_no_aperto_no_mudo_e_no_primeiro_report() -> None:
    controle = bp.PyDualSenseController.__new__(bp.PyDualSenseController)
    toques: list[int] = []
    desfazer = controle.ouvir_o_mic(lambda: toques.append(1))
    handle = bp._PinnedPyDualSense.__new__(bp._PinnedPyDualSense)
    try:
        handle._registrar_borda_do_mic(0, False)
        assert len(toques) == 1, "o primeiro report é a foto do contador"
        handle._registrar_borda_do_mic(0, False)
        assert len(toques) == 1, "report igual não toca"
        handle._registrar_borda_do_mic(0, True)
        assert len(toques) == 2 and handle._mic_mudo_seq == 1
        handle._registrar_borda_do_mic(STATUS_MIC_MUDO, True)
        assert len(toques) == 3, "o bit de mudo mudou por fora do aperto"
    finally:
        desfazer()
    handle._registrar_borda_do_mic(0, False)
    assert len(toques) == 3
