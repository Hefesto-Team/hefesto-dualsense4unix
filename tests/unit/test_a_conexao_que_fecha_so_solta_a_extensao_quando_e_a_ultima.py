from __future__ import annotations

import asyncio
import os
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.core.events import EventBus, EventTopic
from hefesto_dualsense4unix.core.roteador_de_movimento import PESO_DA_MIRA
from hefesto_dualsense4unix.daemon import ipc_rumble_policy as politica
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from hefesto_dualsense4unix.mods.porta import Porta
from tests.unit.apelidos_de_mentira import ApelidosQueLembram
from tests.unit.test_a_porta_ouve_o_jogo_e_o_microfone import _Cliente

MESA = ("aa:bb:cc:00:00:91", "aa:bb:cc:00:00:92", "02:fe:00:00:00:93", "02:fe:00:00:00:94")
EXT = "duas"
PULSO = {"golpes": [[0, 80, 60, 1.0], [180, 80, 60, 0.7]], "repete": True}
PERMISSOES = ["escrever:haptica", "escrever:corpo", "escrever:vibracao", "escrever:mira",
              "ler:acessorios.gesto", "ler:bateria"]


class _Relogio:
    def __init__(self) -> None:
        self.t = 10.0

    def __call__(self) -> float:
        return self.t


@pytest.fixture(autouse=True)
def _limpo(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(tv, "_MODO_DA_ABA_DITO", {
        u: {"uniq": u, "jogador": i, "secoes": {"controles": tv.PREFIXO_DA_EXTENSAO + EXT}}
        for i, u in enumerate(MESA, 1)})
    politica.ESCALA_DA_VIBRACAO.soltar()
    PESO_DA_MIRA.soltar()
    PESO_DA_MIRA.religar_de(EXT)
    yield
    politica.ESCALA_DA_VIBRACAO.soltar()
    PESO_DA_MIRA.soltar()
    PESO_DA_MIRA.religar_de(EXT)


def _retrato(porta: Porta, fonte: tv.FonteDeFora, uniq: str, gestos: Any) -> dict[str, Any]:
    publicados = []
    while not gestos.empty():
        publicados.append(gestos.get_nowait().get("ligado"))
    return {
        "gestos": publicados,
        "registrado": (tv.PREFIXO_DA_EXTENSAO + EXT, "pulso") in fonte.padroes,
        "corpo": fonte.corpo.de(uniq) is not None,
        "escala": politica.ESCALA_DA_VIBRACAO.de(uniq),
        "mira_desligada": PESO_DA_MIRA.desligado(uniq),
        "estado": (porta.ultimo_estado_de(EXT) or {}).get("ligado") is True,
        "assinantes": porta.bus.subscriber_count(EventTopic.BATTERY_CHANGE),
    }


async def _esperar(condicao: Any, segundos: float = 3.0) -> None:
    prazo = asyncio.get_running_loop().time() + segundos
    while not condicao() and asyncio.get_running_loop().time() < prazo:
        await asyncio.sleep(0.02)


def _corrida(uniq: str) -> dict[str, Any]:
    async def corrida() -> dict[str, Any]:
        with tempfile.TemporaryDirectory(prefix="cu") as pasta:
            caminho = Path(pasta) / "m.sock"
            fonte = tv.FonteDeFora(tv.Teto(), modo_de=lambda _u: tv.MODO_XBOX,
                                   relogio=_Relogio())

            async def escritor(_m: str, _p: dict[str, Any]) -> Any:
                return {"status": "ok"}

            bus = EventBus()
            bus.bind_loop(asyncio.get_running_loop())
            gestos = bus.subscribe(EventTopic.ACESSORIOS_ESTADO)
            porta = Porta(caminho, bus, escritor=escritor,
                          o_jogo_escreve=lambda _u, _c: False, uniq_do_posto=lambda: MESA[0],
                          arbitro=lambda: fonte, apelidos=ApelidosQueLembram())
            await porta.iniciar()
            porta.registrar("ficha", EXT, os.getpid(), PERMISSOES)
            a, b = _Cliente(caminho), _Cliente(caminho)
            r: dict[str, Any] = {}
            try:
                for cliente in (a, b):
                    ola = await asyncio.to_thread(cliente.pedir, "mod.ola", {"ficha": "ficha"})
                    assert "result" in ola, ola
                pedidos = [
                    await asyncio.to_thread(a.pedir, "haptica.registrar", {"id": "pulso", **PULSO}),
                    await asyncio.to_thread(a.pedir, "corpo.ligar", {
                        "uniq": uniq, "som_no_corpo": 0.6, "ate_ms": 5000}),
                    await asyncio.to_thread(a.pedir, "vibracao.escala", {
                        "uniq": uniq, "escala": 0.5}),
                    await asyncio.to_thread(a.pedir, "mira.ligada", {
                        "uniq": uniq, "ligada": False}),
                    await asyncio.to_thread(b.pedir, "acessorios.estado", {"ligado": True}),
                    await asyncio.to_thread(b.pedir, "eventos.assinar", {"topicos": ["bateria"]}),
                ]
                assert all("result" in p for p in pedidos), pedidos
                r["antes"] = _retrato(porta, fonte, uniq, gestos)
                b.fechar()
                await _esperar(lambda: len(porta._conexoes) == 1)
                r["b_fechou"] = _retrato(porta, fonte, uniq, gestos)
                r["tocar"] = await asyncio.to_thread(a.pedir, "haptica.tocar", {
                    "uniq": uniq, "id": "pulso", "forca": 1.0, "lado": "esquerdo",
                    "ate_ms": 1000})
                a.fechar()
                await _esperar(lambda: not porta._conexoes)
                r["a_fechou"] = _retrato(porta, fonte, uniq, gestos)
            finally:
                a.fechar()
                b.fechar()
                await porta.parar()
            return r

    return asyncio.run(corrida())


@pytest.mark.parametrize("uniq", MESA)
def test_a_conexao_auxiliar_que_fecha_nao_leva_o_que_a_extensao_pediu(uniq: str) -> None:
    r = _corrida(uniq)
    assert r["antes"] == {"gestos": [True], "registrado": True, "corpo": True, "escala": 0.5,
                          "mira_desligada": True, "estado": True, "assinantes": 1}
    assert r["b_fechou"]["registrado"], "o padrão registrado saiu com a conexão auxiliar"
    assert r["b_fechou"]["corpo"], "o Som no corpo saiu com a conexão auxiliar"
    assert r["b_fechou"]["escala"] == 0.5, "a escala da vibração voltou a 1"
    assert r["b_fechou"]["mira_desligada"], "o giro desligado voltou a mexer a mira"
    assert r["b_fechou"]["estado"], "o estado guardado virou o vazio com a extensão de pé"
    assert r["b_fechou"]["gestos"] == [], "os gestos do PS voltaram com a extensão de pé"
    assert r["b_fechou"]["assinantes"] == 0, "a assinatura da conexão que saiu ficou"
    assert "result" in r["tocar"], r["tocar"]


@pytest.mark.parametrize("uniq", MESA[:1])
def test_a_ultima_conexao_que_fecha_leva_tudo(uniq: str) -> None:
    r = _corrida(uniq)
    assert r["a_fechou"]["gestos"] == [False]
    assert r["a_fechou"]["registrado"] is False
    assert r["a_fechou"]["corpo"] is False
    assert r["a_fechou"]["escala"] == 1.0
    assert r["a_fechou"]["mira_desligada"] is False
    assert r["a_fechou"]["estado"] is False
