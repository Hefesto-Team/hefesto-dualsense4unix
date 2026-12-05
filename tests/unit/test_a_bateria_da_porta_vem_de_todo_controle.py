"""A-BATERIA-DA-PORTA-VEM-DE-TODO-CONTROLE-01: o ``battery.change`` sai por controle.

Dublê do backend (``describe_controllers`` com contador) e do registro dos números; o barramento é o
de verdade. Cada controle conectado, de P1 a P4 em toda combinação de cabo e rádio, publica
``{uniq, jogador, transporte, pct, estado}`` com o debouncer dele; a mesa se relê no máximo uma vez
por segundo; o backend que não enumera publica o primário com o mesmo envelope; a extensão
assinante recebe cada carga com o ``uniq`` do controle no envelope.

MORDIDA (04/12/2026, md5 conferido): devolver ao laço a publicação de ``state.battery_pct`` (um
número, um debouncer para a mesa) cala o P3 e a régua reprova.
"""
from __future__ import annotations

import asyncio
import itertools
import os
import pathlib
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.controller import ControllerState
from hefesto_dualsense4unix.core.events import EventBus, EventTopic
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.daemon.subsystems.bateria_da_mesa import (
    RELEITURA_DA_MESA_S,
    BateriaDaMesa,
)
from hefesto_dualsense4unix.mods.porta import Apelidos, Porta, chave_dos_apelidos
from tests.unit.test_a_coluna_agora_e_o_parar_tudo_vem_do_servico import curto  # noqa: F401
from tests.unit.test_a_porta_entrega_as_entradas_de_cada_controle import _drenar, _Extensao
from tests.unit.test_o_movimento_chega_as_extensoes import UNIQS

P1, P2, P3, P4 = UNIQS
VIAS = {"usb": "usb", "bt": "bt"}


class _Backend:
    """O backend de mentira: a mesa que o ``describe_controllers`` devolve, com o contador."""

    def __init__(self, mesa: dict[str, dict[str, Any]]) -> None:
        self.mesa = mesa
        self.lidas = 0

    def describe_controllers(self) -> list[dict[str, object]]:
        self.lidas += 1
        return [{"index": i, "connected": True, "transport": c["via"], "is_primary": i == 0,
                 "uniq": uniq, "battery_pct": c["pct"], "battery_state": c["estado"]}
                for i, (uniq, c) in enumerate(self.mesa.items())]


class _Registro:
    def __init__(self, numeros: dict[str, int]) -> None:
        self.numeros = numeros

    def numero_da_lampada(self, uniq: str, assign: bool = False) -> int | None:
        return self.numeros.get(uniq)


def _daemon(controller: Any, bus: EventBus | None = None,
            numeros: dict[str, int] | None = None) -> Any:
    return SimpleNamespace(controller=controller, bus=bus or EventBus(), store=StateStore(),
                           identity_registry=_Registro(numeros or {}),
                           _plugins_subsystem=None)


def _estado(pct: int = 80) -> ControllerState:
    return ControllerState(battery_pct=pct, l2_raw=0, r2_raw=0, connected=True, transport="usb")


def _cargas(fila: asyncio.Queue[Any]) -> list[dict[str, Any]]:
    saida = []
    while not fila.empty():
        saida.append(fila.get_nowait())
    return saida


def _mesa(vias: tuple[str, ...], pct: int = 60) -> dict[str, dict[str, Any]]:
    return {UNIQS[i]: {"via": via, "pct": pct, "estado": "descarregando"}
            for i, via in enumerate(vias)}


COMBINACOES = [vias for n in range(1, 5) for vias in itertools.product(("usb", "bt"), repeat=n)]


@pytest.mark.parametrize("vias", COMBINACOES, ids=lambda v: "-".join(v))
def test_cada_controle_de_p1_a_p4_publica_a_propria_carga(vias: tuple[str, ...]) -> None:
    backend = _Backend(_mesa(vias))
    numeros = {UNIQS[i]: i + 1 for i in range(len(vias))}
    daemon = _daemon(backend, numeros=numeros)
    fila = daemon.bus.subscribe(EventTopic.BATTERY_CHANGE)
    bateria = BateriaDaMesa()
    bateria.publicar(daemon, _estado(), 0.0)
    primeiras = _cargas(fila)
    assert primeiras == [
        {"uniq": UNIQS[i], "jogador": i + 1, "transporte": VIAS[via], "pct": 60,
         "estado": "descarregando"} for i, via in enumerate(vias)]
    for vez, uniq in enumerate(backend.mesa, start=1):
        backend.mesa[uniq]["pct"] = 40
        bateria.publicar(daemon, _estado(), vez * RELEITURA_DA_MESA_S)
        assert [(c["uniq"], c["pct"]) for c in _cargas(fila)] == [(uniq, 40)]
    assert daemon.store.counter("battery.change.emitted") == 2 * len(vias)


def test_dois_controles_com_a_mesma_carga_nao_se_calam_e_o_novo_posto_nao_herda() -> None:
    backend = _Backend(_mesa(("usb", "bt", "bt"), pct=50))
    daemon = _daemon(backend)
    fila = daemon.bus.subscribe(EventTopic.BATTERY_CHANGE)
    bateria = BateriaDaMesa()
    bateria.publicar(daemon, _estado(50), 0.0)
    assert sorted(c["uniq"] for c in _cargas(fila)) == [P1, P2, P3]
    del backend.mesa[P1]
    backend.mesa[P3]["pct"] = 5
    bateria.publicar(daemon, _estado(50), 1.0)
    assert [(c["uniq"], c["pct"]) for c in _cargas(fila)] == [(P3, 5)]
    backend.mesa[P2]["pct"] = 49
    bateria.publicar(daemon, _estado(49), 2.0)
    assert [(c["uniq"], c["pct"]) for c in _cargas(fila)] == [(P2, 49)]


def test_o_controle_que_sai_e_volta_recebe_a_primeira_carga_na_hora() -> None:
    backend = _Backend(_mesa(("usb", "bt")))
    daemon = _daemon(backend)
    fila = daemon.bus.subscribe(EventTopic.BATTERY_CHANGE)
    bateria = BateriaDaMesa()
    bateria.publicar(daemon, _estado(), 0.0)
    _cargas(fila)
    volta = backend.mesa.pop(P2)
    bateria.publicar(daemon, _estado(), 1.0)
    assert _cargas(fila) == []
    backend.mesa[P2] = volta
    bateria.publicar(daemon, _estado(), 2.0)
    assert [(c["uniq"], c["pct"]) for c in _cargas(fila)] == [(P2, 60)]


def test_o_backend_que_nao_enumera_publica_o_primario_com_o_mesmo_envelope() -> None:
    daemon = _daemon(SimpleNamespace(primary_uniq=P1), numeros={P1: 1})
    fila = daemon.bus.subscribe(EventTopic.BATTERY_CHANGE)
    bateria = BateriaDaMesa()
    bateria.publicar(daemon, ControllerState(
        battery_pct=80, l2_raw=0, r2_raw=0, connected=True, transport="bt",
        battery_state="carregando"), 0.0)
    assert _cargas(fila) == [{"uniq": P1, "jogador": 1, "transporte": "bt", "pct": 80,
                              "estado": "carregando"}]
    bateria.publicar(daemon, _estado(79), 0.2)
    assert [c["pct"] for c in _cargas(fila)] == [79]


def test_o_controle_sem_endereco_e_a_mesa_ilegivel_nao_calam_a_carga() -> None:
    backend = _Backend(_mesa(("usb", "bt")))
    sem_endereco = backend.describe_controllers

    def descrever() -> list[dict[str, object]]:
        lidos = sem_endereco()
        lidos.append({"index": 2, "connected": True, "transport": "usb", "is_primary": False,
                      "uniq": None, "battery_pct": 30, "battery_state": "descarregando"})
        lidos.append({"index": 3, "connected": True, "transport": "usb", "is_primary": False,
                      "uniq": None, "battery_pct": 20, "battery_state": "descarregando"})
        return lidos

    daemon = _daemon(SimpleNamespace(describe_controllers=descrever, primary_uniq=P1),
                     numeros={P1: 1})
    fila = daemon.bus.subscribe(EventTopic.BATTERY_CHANGE)
    bateria = BateriaDaMesa()
    bateria.publicar(daemon, _estado(), 0.0)
    assert [(c["uniq"], c["pct"]) for c in _cargas(fila)] == [
        (P1, 60), (P2, 60), (None, 30), (None, 20)]

    def quebrado() -> list[dict[str, object]]:
        raise OSError("o backend caiu")

    daemon.controller.describe_controllers = quebrado
    bateria.publicar(daemon, _estado(55), 1.0)
    assert [(c["uniq"], c["pct"]) for c in _cargas(fila)] == [(P1, 55)]


def test_o_tique_nao_rele_a_mesa_mais_de_uma_vez_por_segundo() -> None:
    backend = _Backend(_mesa(("usb", "bt", "bt", "usb")))
    daemon = _daemon(backend)
    bateria = BateriaDaMesa()
    for tique in range(3 * 120):
        bateria.publicar(daemon, _estado(), tique / 120)
    assert backend.lidas <= 3


def test_os_plugins_de_antes_seguem_com_a_carga_do_primario() -> None:
    recebidas: list[int] = []
    daemon = _daemon(_Backend(_mesa(("usb", "bt"))))
    daemon._plugins_subsystem = SimpleNamespace(dispatch_battery_change=recebidas.append)
    bateria = BateriaDaMesa()
    bateria.publicar(daemon, _estado(70), 0.0)
    bateria.publicar(daemon, _estado(70), 0.5)
    bateria.publicar(daemon, _estado(69), 1.0)
    assert recebidas == [70, 69]


def _eventos_na_extensao(pasta: pathlib.Path, backend: Any,
                         mesa: tuple[str, ...]) -> tuple[list[dict[str, Any]], Apelidos]:
    apelidos = Apelidos(lambda: chave_dos_apelidos(pasta / "config" / "mods-apelidos.chave"),
                        lambda: mesa)

    async def corrida() -> list[dict[str, Any]]:
        async def escritor(metodo: str, pedido: dict[str, Any]) -> Any:
            return {"status": "ok"}

        porta = Porta(pasta / "mods.sock", EventBus(), escritor=escritor,
                      o_jogo_escreve=lambda uniq, canal: False, uniq_do_posto=lambda: P1,
                      apelidos=apelidos)
        await porta.iniciar()
        porta.registrar("ficha", "exemplo", os.getpid(), ["ler:bateria"])
        ext = _Extensao(pasta / "mods.sock")
        try:
            await asyncio.to_thread(ext.pedir, "mod.ola", {"ficha": "ficha"})
            assinou = await asyncio.to_thread(
                ext.pedir, "eventos.assinar", {"topicos": ["bateria"]})
            assert "result" in assinou, assinou
            daemon = _daemon(backend, bus=porta.bus)
            BateriaDaMesa().publicar(daemon, _estado(), 0.0)
            return await asyncio.to_thread(_drenar, ext, 0.5)
        finally:
            ext.fechar()
            await porta.parar()

    return asyncio.run(corrida()), apelidos


def test_a_extensao_assinante_recebe_cada_carga_com_o_uniq_do_controle(
        curto: pathlib.Path) -> None:  # noqa: F811
    mesa = (P1, P2, P3)
    eventos, apelidos = _eventos_na_extensao(curto, _Backend(_mesa(("usb", "bt", "bt"))), mesa)
    assert [e["topico"] for e in eventos] == ["bateria"] * 3
    assert all(e["uniq"] == e["dados"]["uniq"] for e in eventos), "o envelope perdeu o uniq"
    assert [apelidos.uniq_de("exemplo", e["uniq"]) for e in eventos] == list(mesa), (
        "a carga saiu com o controle errado")
    assert not {e["uniq"] for e in eventos} & set(mesa), "o endereço saiu pela porta"
    assert [e["dados"]["transporte"] for e in eventos] == ["usb", "bt", "bt"]


def test_o_controle_sem_endereco_nao_sai_com_o_uniq_do_posto(
        curto: pathlib.Path) -> None:  # noqa: F811
    """O controle cujo endereço o serviço não sabe sai com ``uniq`` nulo também no envelope: com o
    do posto, a extensão leria a carga dele como a do P1."""
    backend = _Backend(_mesa(("usb",)))
    descrever = backend.describe_controllers

    def com_um_sem_endereco() -> list[dict[str, object]]:
        return [*descrever(), {"index": 1, "connected": True, "transport": "usb",
                               "is_primary": False, "uniq": None, "battery_pct": 20,
                               "battery_state": "descarregando"}]

    backend.describe_controllers = com_um_sem_endereco  # type: ignore[method-assign]
    eventos, apelidos = _eventos_na_extensao(curto, backend, (P1,))
    assert [(apelidos.uniq_de("exemplo", e["uniq"]) if e["uniq"] else None, e["dados"]["pct"])
            for e in eventos] == [(P1, 60), (None, 20)], "a carga sem endereço saiu como a do P1"
