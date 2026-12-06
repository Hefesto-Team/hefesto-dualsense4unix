"""O canal do microfone se relê pelo retrato do som e pela mesa, não a cada 2 s.

Sprint A-LUZ-DO-MICROFONE-ACORDA-PELO-QUE-MUDA-01, item 5: o ``canal_do_microfone_loop`` relia o
canal de cada controle a cada ``CANAL_TTL_S`` = 2 s, dois pedidos ao pool por controle, e eram
os ocupantes ``_ler_o_canal`` e ``saida_muda_do_controle`` do ``pool_lento``. Agora lê na
subida, na marca do retrato (fontes e padrão), na mesa que muda e na conferência armada; os
pedidos vão ao ``_run_fundo`` quando o serviço o tem.

MORDIDAS: ``CANAL_TTL_S`` de volta a 2 s (o prazo pedido ao retrato); a mesa fora do sino;
o ``_run_blocking`` direto.
"""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus, EventTopic
from hefesto_dualsense4unix.daemon.subsystems import hotkey
from hefesto_dualsense4unix.integrations import alto_falante_bt
from hefesto_dualsense4unix.integrations import retrato_do_som as rs

MESA = ["aa:bb:cc:00:00:c1", "aa:bb:cc:00:00:c2"]


class _Servico:
    def __init__(self) -> None:
        self.bus = EventBus()
        self.parar = False
        self.fundo: list[str] = []
        self.entrada: list[str] = []

    def _is_stopping(self) -> bool:
        return self.parar

    async def _run_fundo(self, fn: Any, *args: Any) -> Any:
        self.fundo.append(fn.__name__)
        return fn(*args)

    async def _run_blocking(self, fn: Any, *args: Any) -> Any:
        self.entrada.append(fn.__name__)
        return fn(*args)


@pytest.fixture
def lidas(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    lidas: list[str] = []

    def _ler_o_canal(uniq: str) -> dict[str, Any]:
        lidas.append(uniq)
        return {"fonte": None, "canal_ativo": False, "canal_mudo": None, "volume_captura": None}

    def saida_muda_do_controle(_uniq: str, _mesa: tuple[str, ...] = ()) -> bool | None:
        return None

    monkeypatch.setattr(hotkey, "_ler_o_canal", _ler_o_canal)
    monkeypatch.setattr(alto_falante_bt, "saida_muda_do_controle", saida_muda_do_controle)
    monkeypatch.setattr(hotkey, "_uniqs_conectados", lambda _d: list(MESA))
    monkeypatch.setattr(hotkey, "_CANAL_POR_UNIQ", {})
    monkeypatch.setattr(hotkey, "_MARCA_DO_CANAL", [None])
    return lidas


async def _ate(condicao: Any, prazo: float) -> bool:
    laco = asyncio.get_running_loop()
    fim = laco.time() + prazo
    while not condicao() and laco.time() < fim:
        await asyncio.sleep(0.005)
    return bool(condicao())


def test_parado_le_na_subida_e_depois_so_pelo_retrato_e_pela_mesa(
    lidas: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A espera do canal parado é a rede inteira (o prazo que ele pede ao retrato)."""
    servico = _Servico()
    marcos: dict[str, int] = {}
    prazos: list[float] = []
    esperar = rs.RETRATO.esperar_async

    async def _esperar_anotando(desde: int, prazo: float, tipos: Any = None) -> int:
        prazos.append(prazo)
        return await esperar(desde, prazo, tipos)

    monkeypatch.setattr(rs.RETRATO, "esperar_async", _esperar_anotando)

    async def cenario() -> None:
        servico.bus.bind_loop(asyncio.get_running_loop())
        tarefa = asyncio.create_task(hotkey.canal_do_microfone_loop(servico))  # type: ignore[arg-type]
        try:
            assert await _ate(lambda: bool(prazos), 0.5)
            await asyncio.sleep(0.3)
            marcos["parado"] = len(lidas)
            assert min(prazos) >= 30.0, f"o canal parado esperou só {min(prazos)} s"
            rs.RETRATO._avisar({"sources"})
            assert await _ate(lambda: len(lidas) >= 4, 0.5)
            await asyncio.sleep(0.1)
            marcos["retrato"] = len(lidas)
            servico.bus.publish(EventTopic.CONTROLLER_CONNECTED, {"uniq": MESA[1]})
            assert await _ate(lambda: len(lidas) >= 6, 0.2), "a mesa que mudou esperou a rede"
            marcos["mesa"] = len(lidas)
        finally:
            servico.parar = True
            tarefa.cancel()
            await asyncio.gather(tarefa, return_exceptions=True)

    asyncio.run(cenario())
    assert marcos == {"parado": 2, "retrato": 4, "mesa": 6}, marcos
    assert set(servico.fundo) == {"_ler_o_canal", "saida_muda_do_controle"}
    assert servico.entrada == []


def test_a_conferencia_pulada_arma_a_hora_e_a_espera_a_respeita(
    lidas: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """O evento dentro do `CONFERE_O_AR_S` não confere; a hora armada confere sem evento."""
    conferencias: list[float] = []

    async def conferir(_d: Any, _uniqs: list[str]) -> list[str]:
        conferencias.append(asyncio.get_running_loop().time())
        return []

    monkeypatch.setattr(hotkey, "_conferir_quem_saiu_do_ar", conferir)
    monkeypatch.setattr(hotkey, "CONFERE_O_AR_S", 0.4)
    servico = _Servico()

    async def cenario() -> None:
        tarefa = asyncio.create_task(hotkey.canal_do_microfone_loop(servico))  # type: ignore[arg-type]
        try:
            assert await _ate(lambda: len(conferencias) == 1, 0.5)
            rs.RETRATO._avisar({"sources"})
            assert await _ate(lambda: len(lidas) >= 4, 0.5)
            assert len(conferencias) == 1
            assert await _ate(lambda: len(conferencias) == 2, 1.0)
            await asyncio.sleep(0.6)
        finally:
            servico.parar = True
            tarefa.cancel()
            await asyncio.gather(tarefa, return_exceptions=True)

    asyncio.run(cenario())
    assert 0.38 <= conferencias[1] - conferencias[0] < 0.6
    assert len(conferencias) == 2, "sem falta pendente, a conferência não se rearma sozinha"
