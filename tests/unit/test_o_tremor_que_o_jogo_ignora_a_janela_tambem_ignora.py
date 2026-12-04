"""O tremor que o jogo ignora a janela também ignora.

O-TREMOR-QUE-O-JOGO-IGNORA-A-JANELA-TAMBEM-IGNORA-01: o leitor guarda o instante de cada borda, o
`core/filtro_de_botao` (o dono da regra do pad) diz quantos apertos contam e a `NavegacaoInterna`
soma só esses. Vale para o leitor do posto, o do co-op e o passivo do hub, que chegam todos pelo
mesmo `navegacao.foco`. Relógio de mentira nos eventos; nenhum nó de verdade.
MORDIDA: o `contar` sem o filtro (`filtrados = None`) devolve 2 no controle com repique.
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from evdev import ecodes

from hefesto_dualsense4unix.core import filtro_de_botao
from hefesto_dualsense4unix.core.evdev_reader import BORDAS_GUARDADAS, EvdevReader
from hefesto_dualsense4unix.core.filtro_de_botao import Filtro
from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.sensor_hub import SensorHub
from hefesto_dualsense4unix.daemon.subsystems.navegacao_interna import NavegacaoInterna

P1, P2, P3, P4 = (f"aa:bb:cc:00:00:0{n}" for n in range(1, 5))
X = ecodes.BTN_SOUTH
REPIQUE = Filtro(repique_s=0.120)
MINIMO = Filtro(aperto_minimo_s=0.050)


class _Mesa:
    """Os quatro leitores e o relógio dos eventos: o P1 no posto (cabo), o P2 passivo no hub
    (rádio), o P3 no co-op (rádio) e o P4 passivo (cabo)."""

    def __init__(self, filtros: dict[str, Filtro]) -> None:
        self.agora = 1000.0
        self.relogio_do_foco = 0.0
        self.leitores = {
            u: EvdevReader(device_path=Path(f"/nao/existe/event-{u[-1]}"))
            for u in (P1, P2, P3, P4)}
        self.store = SimpleNamespace()
        filtro_de_botao.definir_ativo(self.store, None, filtros)
        self.interna = NavegacaoInterna(
            ligada=True, relogio=lambda: self.relogio_do_foco,
            relogio_das_bordas=lambda: self.agora)
        hub = SensorHub(auto_manutencao=False)
        hub._gamepad.update({P2: self.leitores[P2], P4: self.leitores[P4]})
        self.servidor = IpcHandlersMixin()
        self.servidor.controller = SimpleNamespace(
            _evdev=self.leitores[P1],
            describe_controllers=lambda: [
                {"uniq": P1, "connected": True, "is_primary": True, "transport": "usb"},
                {"uniq": P2, "connected": True, "transport": "bt"},
                {"uniq": P3, "connected": True, "transport": "bt"},
                {"uniq": P4, "connected": True, "transport": "usb"}])
        self.servidor.daemon = SimpleNamespace(
            _navegacao_interna=self.interna, store=self.store,
            _coop_manager=SimpleNamespace(
                live_snapshots=lambda: {P3: self.leitores[P3].snapshot()}))
        self.servidor._sensor_hub = hub
        self.foco()

    def foco(self) -> dict[str, dict[str, int]]:
        """Um tique da janela: o `navegacao.foco` de verdade, com os toques de cada controle."""
        resposta = asyncio.run(self.servidor._handle_navegacao_foco({"ativa": True}))
        toques: dict[str, dict[str, int]] = resposta["toques"]
        return toques

    def botao(self, uniq: str, apertou: bool, depois_de_ms: float = 0.0, codigo: int = X) -> None:
        self.agora += depois_de_ms / 1000.0
        self.leitores[uniq]._handle_event(
            SimpleNamespace(type=ecodes.EV_KEY, code=codigo, value=int(apertou),
                            sec=int(self.agora), usec=round((self.agora % 1) * 1e6)), ecodes)

    def repica(self, uniq: str) -> None:
        """X apertado, solto e reapertado 60 ms depois de soltar."""
        self.botao(uniq, True, 200)
        self.botao(uniq, False, 20)
        self.botao(uniq, True, 60)
        self.botao(uniq, False, 20)


def test_o_x_que_repica_conta_um_onde_ha_filtro_e_dois_onde_nao_ha() -> None:
    """O P2 (passivo, rádio) e o P3 (co-op) têm 120 ms de repique; o P1 (posto, cabo) e o P4
    (passivo, cabo) não têm filtro."""
    mesa = _Mesa({P2: REPIQUE, P3: REPIQUE})
    for uniq in (P1, P2, P3, P4):
        mesa.repica(uniq)
    toques = mesa.foco()
    assert {u: toques[u]["x"] for u in (P1, P2, P3, P4)} == {P1: 2, P2: 1, P3: 1, P4: 2}
    assert all(leitor.snapshot().apertos["cross"] == 2 for leitor in mesa.leitores.values()), (
        "o contador cru, que o pad e a luz leem, não muda")


def test_o_repique_vale_tambem_entre_dois_tiques_da_janela() -> None:
    mesa = _Mesa({P2: REPIQUE})
    mesa.botao(P2, True, 200)
    mesa.botao(P2, False, 20)
    assert mesa.foco()[P2]["x"] == 1
    mesa.botao(P2, True, 60)
    mesa.botao(P2, False, 20)
    assert mesa.foco()[P2]["x"] == 1, "o reaperto dentro do repique chegou noutro tique e contou"
    mesa.botao(P2, True, 200)
    assert mesa.foco()[P2]["x"] == 2, "passado o repique, o aperto seguinte conta na hora"


@pytest.mark.parametrize("uniq", [P1, P2, P3, P4])
def test_o_aperto_mais_curto_que_o_minimo_nao_conta_e_o_que_dura_conta_uma_vez(uniq: str) -> None:
    mesa = _Mesa({uniq: MINIMO})
    mesa.botao(uniq, True, 200)
    mesa.botao(uniq, False, 30)
    assert mesa.foco()[uniq]["x"] == 0, "o toque de 30 ms passou do mínimo de 50 ms"
    mesa.botao(uniq, True, 200)
    mesa.botao(uniq, False, 80)
    assert mesa.foco()[uniq]["x"] == 1

    mesa.botao(uniq, True, 200)
    mesa.agora += 0.020
    assert mesa.foco()[uniq]["x"] == 1, "segurado há 20 ms: ainda não conta"
    mesa.agora += 0.040
    assert mesa.foco()[uniq]["x"] == 2, "segurado há 60 ms: conta sem esperar a soltura"
    mesa.botao(uniq, False, 100)
    assert mesa.foco()[uniq]["x"] == 2, "a soltura contou de novo o aperto já contado"


def test_o_direcional_que_repica_anda_uma_caixa() -> None:
    mesa = _Mesa({P2: REPIQUE})
    for valor, espera in ((1, 200), (0, 20), (1, 60), (0, 20)):
        mesa.agora += espera / 1000.0
        mesa.leitores[P2]._handle_event(
            SimpleNamespace(type=ecodes.EV_ABS, code=ecodes.ABS_HAT0Y, value=valor,
                            sec=int(mesa.agora), usec=round((mesa.agora % 1) * 1e6)), ecodes)
    assert mesa.foco()[P2]["baixo"] == 1


def test_ligar_o_filtro_no_meio_nao_reconta_o_que_ja_se_contou() -> None:
    mesa = _Mesa({})
    mesa.repica(P2)
    assert mesa.foco()[P2]["x"] == 2
    filtro_de_botao.definir_ativo(mesa.store, REPIQUE)
    assert mesa.foco()[P2]["x"] == 2
    mesa.repica(P2)
    assert mesa.foco()[P2]["x"] == 3
    filtro_de_botao.definir_ativo(mesa.store, None)
    mesa.repica(P2)
    assert mesa.foco()[P2]["x"] == 5


def test_sem_foco_o_toque_nao_conta_e_o_filtro_segue_o_botao() -> None:
    mesa = _Mesa({P2: REPIQUE})
    mesa.relogio_do_foco += 5.0
    mesa.repica(P2)
    assert mesa.interna.foco_vivo() is False
    assert mesa.foco()[P2]["x"] == 0, "o toque dado fora do foco virou clique ao voltar"
    mesa.botao(P2, True, 200)
    assert mesa.foco()[P2]["x"] == 1


@pytest.mark.parametrize("uniq", [P1, P2, P3])
def test_o_controle_que_sai_e_volta_segue_contando_pelo_filtro(uniq: str) -> None:
    """O leitor novo recomeça a numeração das bordas. MORDIDA: sem o recomeço da vista, o toque
    depois da volta não conta."""
    mesa = _Mesa({uniq: REPIQUE})
    mesa.repica(uniq)
    assert mesa.foco()[uniq]["x"] == 1
    mesa.leitores[uniq] = EvdevReader(device_path=Path(f"/nao/existe/volta-{uniq[-1]}"))
    mesa.servidor.controller._evdev = mesa.leitores[P1]
    mesa.servidor._sensor_hub._gamepad[P2] = mesa.leitores[P2]
    mesa.botao(uniq, True, 500)
    mesa.botao(uniq, False, 80)
    assert mesa.foco()[uniq]["x"] == 2, "o toque depois da volta não contou"


def test_o_leitor_guarda_as_ultimas_bordas_com_o_instante_do_evento() -> None:
    mesa = _Mesa({})
    mesa.botao(P1, True, 200)
    mesa.botao(P1, False, 20)
    bordas = mesa.leitores[P1].snapshot().bordas
    assert [(n, nome, apertou) for n, nome, apertou, _t in bordas] == [
        (1, "cross", True), (2, "cross", False)]
    assert bordas[1][3] - bordas[0][3] == pytest.approx(0.020, abs=1e-5)
    for _ in range(BORDAS_GUARDADAS):
        mesa.botao(P1, True, 5)
        mesa.botao(P1, False, 5)
    bordas = mesa.leitores[P1].snapshot().bordas
    assert len(bordas) == BORDAS_GUARDADAS and bordas[-1][0] == 2 + 2 * BORDAS_GUARDADAS


def test_a_regra_da_janela_e_a_do_pad_e_o_estado_e_proprio() -> None:
    """O filtro da janela usa o `_um` do pad num espaço à parte: o botão preso no pad não muda a
    conta da janela, e o controle sem repique nem mínimo devolve `None` (conta como sempre)."""
    store: Any = SimpleNamespace()
    filtro_de_botao.definir_ativo(store, None, {P2: REPIQUE, P3: Filtro(travar=frozenset({"l1"}))})
    assert filtro_de_botao.apertos_das_bordas(store, P1, [], 0.0) is None
    assert filtro_de_botao.apertos_das_bordas(store, P3, [], 0.0) is None
    filtro_de_botao.traduzir(store, P2, frozenset({"cross"}), 0, 0, 5.0)
    bordas = [("cross", True, 1.0), ("cross", False, 1.02), ("cross", True, 1.08)]
    assert filtro_de_botao.apertos_das_bordas(store, P2, bordas, 1.1) == {"cross": 1}
    assert {espaco for espaco, _u in store._filtro_de_botao_estados} == {
        "", filtro_de_botao.ESPACO_DA_JANELA}
