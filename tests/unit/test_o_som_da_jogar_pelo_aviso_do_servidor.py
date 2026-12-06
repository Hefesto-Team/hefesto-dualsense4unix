#!/usr/bin/env python3
"""O som da Jogar se relê pelo aviso do servidor de som, não a cada 2 s.

Sprint O-SOM-DA-JOGAR-PELO-AVISO-DO-SERVIDOR-01. A camada 1 (a rota de som de cada controle e o
sono do canal) se relia a cada ``CAMADA_1_S`` = 2 s, de dois a três ``pactl`` por vez com a aba
aberta. O daemon já escuta o ``pactl subscribe``; agora conta as rajadas que importam
(``avisos_do_som``, no bloco do som do sistema), e a aba relê só quando a contagem muda, na
abertura, na poda da mesa e depois do gesto de som.

MORDIDAS: o relógio de 2 s de volta à ``_camada_1``; a contagem dos ``avisos`` fora da rajada.
"""
from __future__ import annotations

import asyncio
import pathlib
import sys
import time
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
INTERFACE = RAIZ / "src" / "hefesto_dualsense4unix" / "interface"

for _caminho in (str(RAIZ / "src"), str(INTERFACE)):
    if _caminho not in sys.path:
        sys.path.insert(0, _caminho)

from hefesto_dualsense4unix.app import audio_saida
from hefesto_dualsense4unix.daemon.subsystems import ouvinte_do_som as ods
from hefesto_dualsense4unix.integrations import retrato_do_som as rs
from pacotes import a02_controles as a02

UNIQ = "aa:bb:cc:00:00:01"


class _Bus:
    def __init__(self) -> None:
        self.publicados: list[tuple[Any, Any]] = []

    def publish(self, topico: Any, carga: Any) -> None:
        self.publicados.append((topico, carga))


class _Daemon:
    def __init__(self) -> None:
        self.bus = _Bus()
        self._tasks: list[Any] = []


class _Subscribe:
    """Um `pactl subscribe` que entrega as linhas com o intervalo dado, espera e acaba."""

    def __init__(self, linhas: list[str], entre_s: float, depois_s: float) -> None:
        self.stdout = self._linhas(linhas, entre_s, depois_s)
        self.returncode = 0

    @staticmethod
    async def _linhas(linhas: list[str], entre_s: float, depois_s: float) -> Any:
        for linha in linhas:
            yield (linha + "\n").encode()
            await asyncio.sleep(entre_s)
        await asyncio.sleep(depois_s)

    def kill(self) -> None:
        return None

    async def wait(self) -> int:
        return 0


def _uma_volta(daemon: _Daemon, linhas: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    padrao = ods.SomDoSistema(saida="hdmi", entrada="mic")

    async def _ler() -> ods.SomDoSistema:
        return padrao

    async def _abrir(*_a: Any, **_k: Any) -> Any:
        return _Subscribe(linhas, entre_s=0.003, depois_s=0.3)

    monkeypatch.setattr(rs, "RETRATO", rs.RetratoDoSom(ler=lambda _argv: ""))
    monkeypatch.setattr(ods, "ler_o_padrao", _ler)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", _abrir)
    asyncio.run(ods._uma_volta(daemon))


def test_os_avisos_do_som_sobem_por_rajada(monkeypatch: pytest.MonkeyPatch) -> None:
    daemon = _Daemon()
    _uma_volta(daemon, ["Event 'change' on sink #66580"] * 3, monkeypatch)
    assert ods.som_do_sistema_payload(daemon)["avisos"] == 2, "a subida e uma rajada"
    assert len(daemon.bus.publicados) == 1, "o padrão não mudou: nada se publica"

    _uma_volta(daemon, ["Event 'change' on sink-input #4211"], monkeypatch)
    assert ods.som_do_sistema_payload(daemon)["avisos"] == 3, (
        "a volta nova continua a contagem, e o fluxo de app não conta")


def test_sem_ouvinte_o_bloco_nao_traz_avisos() -> None:
    assert "avisos" not in ods.som_do_sistema_payload(object())


@pytest.fixture
def camada(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """A camada 1 com o PipeWire dublado, um relógio falso e o contador das voltas."""
    conta: dict[str, Any] = {"voltas": 0, "pactl": 0, "t": 1000.0}
    ler = a02._ler_a_camada_1

    def _contando(*args: Any) -> Any:
        conta["voltas"] += 1
        return ler(*args)

    def _rodar_leitura(_argv: list[str]) -> str:
        conta["pactl"] += 1
        return ""

    monkeypatch.setattr(a02, "_ler_a_camada_1", _contando)
    monkeypatch.setattr(audio_saida, "rodar_leitura", _rodar_leitura)
    monkeypatch.setattr(audio_saida, "regra_nunca_dorme_instalada", lambda: None)
    monkeypatch.setattr(time, "monotonic", lambda: conta["t"])
    monkeypatch.setattr(a02, "_CAMADA_1_QUANDO", [0.0])
    monkeypatch.setattr(a02, "_CAMADA_1_AVISOS", [None])
    monkeypatch.setattr(a02, "_CAMADA_1_EM_VOO", [False])
    monkeypatch.setattr(a02, "_CAMADA_1_SELO", [0])
    return conta


def _pintar(conta: dict[str, Any], avisos: int | None, segundos: float = 2.0) -> None:
    """Uma pintura da aba, e o relógio falso anda; espera o fio da releitura acabar."""
    a02._camada_1(((UNIQ, None),), (UNIQ,), avisos)
    fim = time.perf_counter() + 2.0
    while a02._CAMADA_1_EM_VOO[0] and time.perf_counter() < fim:
        time.sleep(0.001)
    conta["t"] += segundos


def test_a_camada_1_nao_rele_sem_aviso(camada: dict[str, Any]) -> None:
    for _ in range(30):
        _pintar(camada, avisos=7)
    assert camada["voltas"] == 1, f"60 s com a contagem parada releram {camada['voltas']} vezes"


def test_a_camada_1_rele_no_aviso_e_no_gesto(camada: dict[str, Any]) -> None:
    _pintar(camada, avisos=7)
    _pintar(camada, avisos=8)
    _pintar(camada, avisos=8)
    assert camada["voltas"] == 2, "a contagem nova relê uma vez"
    a02.reler_o_som_na_proxima_pintura()
    _pintar(camada, avisos=8)
    assert camada["voltas"] == 3, "o gesto de som relê"


def test_o_daemon_sem_avisos_rele_so_na_abertura_e_no_gesto(camada: dict[str, Any]) -> None:
    for _ in range(10):
        _pintar(camada, avisos=None)
    assert camada["voltas"] == 1
    a02.reler_o_som_na_proxima_pintura()
    _pintar(camada, avisos=None)
    assert camada["voltas"] == 2


def test_os_avisos_saem_do_bloco_do_som_do_sistema() -> None:
    assert a02.avisos_do_som({"som_do_sistema": {"saida": "x", "avisos": 4}}) == 4
    assert a02.avisos_do_som({"som_do_sistema": {"saida": "x"}}) is None
    assert a02.avisos_do_som({"som_do_sistema": {"avisos": True}}) is None
    assert a02.avisos_do_som(None) is None
