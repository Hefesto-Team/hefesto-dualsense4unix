from __future__ import annotations

import pathlib
import sys
import threading
import time
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")

from hefesto_dualsense4unix.interface import hefesto_vivo as hv
from hefesto_dualsense4unix.interface import pacotes
from hefesto_dualsense4unix.interface.pacotes import a05_vibracao as a05

P1 = "aa:bb:cc:00:00:01"
P2 = "02:fe:00:00:00:02"
P3 = "aa:bb:cc:00:00:03"


class PonteQueAnota:
    def __init__(self) -> None:
        self.chamadas: list[tuple[str, tuple[Any, ...]]] = []

    def rumble_stop(self, uniq: str | None = None) -> bool:
        self.chamadas.append(("rumble_stop", (uniq,)))
        return True

    def rumble_passthrough(self, enabled: bool = True, uniq: str | None = None) -> bool:
        self.chamadas.append(("rumble_passthrough", (enabled, uniq)))
        return True

    def haptica_testar(self, uniq: str, ligado: bool) -> tuple[bool, dict[str, Any] | None]:
        self.chamadas.append(("haptica_testar", (uniq, ligado)))
        return True, {"status": "ok"}


@pytest.fixture(autouse=True)
def _mesa_limpa():
    a05.parar_o_teste()
    a05.parar_o_teste_da_haptica()
    yield
    a05.parar_o_teste()
    a05.parar_o_teste_da_haptica()


def test_sair_da_janela_devolve_cada_controle_em_teste(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ponte = PonteQueAnota()
    monkeypatch.setattr(hv, "ponte", ponte)
    a05._EM_TESTE.update({P1, P2})
    a05._EM_TESTE_DA_HAPTICA.add(P3)

    with hv._o_processo_da_janela():
        assert ponte.chamadas == [], "a janela largou antes de sair"

    for uniq in (P1, P2):
        assert ("rumble_stop", (uniq,)) in ponte.chamadas, (
            f"fechar a janela não parou os motores de {uniq}: {ponte.chamadas}")
        assert ("rumble_passthrough", (True, uniq)) in ponte.chamadas, (
            f"fechar a janela não devolveu a vibração de {uniq} ao jogo: "
            f"{ponte.chamadas}")
        parou = ponte.chamadas.index(("rumble_stop", (uniq,)))
        devolveu = ponte.chamadas.index(("rumble_passthrough", (True, uniq)))
        assert parou < devolveu, "o passthrough veio antes do stop: o par fixo cala o jogo"
    assert ("haptica_testar", (P3, False)) in ponte.chamadas, (
        f"fechar a janela não calou o teste da háptica de {P3}: {ponte.chamadas}")
    assert a05.em_teste() == frozenset()
    assert a05.em_teste_da_haptica() == frozenset()


def test_sair_da_janela_por_erro_tambem_devolve(monkeypatch: pytest.MonkeyPatch) -> None:
    ponte = PonteQueAnota()
    monkeypatch.setattr(hv, "ponte", ponte)
    a05._EM_TESTE.add(P1)

    with pytest.raises(RuntimeError), hv._o_processo_da_janela():
        raise RuntimeError("a janela caiu")

    assert ("rumble_passthrough", (True, P1)) in ponte.chamadas


def test_sair_sem_teste_ligado_nao_fala_com_o_servico(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ponte = PonteQueAnota()
    monkeypatch.setattr(hv, "ponte", ponte)
    with hv._o_processo_da_janela():
        pass
    assert ponte.chamadas == []


DEMORA_DO_SET_S = 0.3


class PonteLenta(PonteQueAnota):
    def rumble_set_checked(self, weak: int, strong: int, uniq: str | None = None
                           ) -> tuple[bool, str | None]:
        time.sleep(DEMORA_DO_SET_S)
        self.chamadas.append(("rumble_set", (uniq,)))
        return True, None

    def rumble_stop_checked(self, uniq: str | None = None) -> tuple[bool, str | None]:
        self.chamadas.append(("rumble_stop", (uniq,)))
        return True, None


def _ctx() -> pacotes.Contexto:
    mesa = [{"uniq": P1, "pref": "p1", "jogador": 1, "nome": "Prova", "cor": "",
             "transporte": "bt", "via": "bt", "alvo": True, "mascara": "dualsense"}]
    conectados = [{"uniq": P1, "connected": True, "player": 1, "transport": "bt",
                   "index": 0}]
    return pacotes.Contexto(
        state={"controllers": conectados, "rumble_motor_pct_padrao": 100},
        mesa=mesa, conectados=conectados, estados={}, externos=[])


def _testar_pela_porta_do_clique(p: Any) -> threading.Thread:
    acao = pacotes.gesto_da_pagina("05-vibracao.html", "testar")
    assert acao is not None
    ctx = _ctx()
    return pacotes.despachar("05-vibracao.html", "testar", {"uniq": P1},
                             lambda: acao(ctx, {"uniq": P1}, p))


def _esperar(*fios: threading.Thread | None) -> None:
    for fio in fios:
        if fio is not None:
            fio.join(5)
            assert not fio.is_alive(), "a fila não andou em 5 s"


def test_a_troca_de_pagina_larga_o_testar_que_ainda_estava_no_ar() -> None:
    ponte = PonteLenta()
    testar = _testar_pela_porta_do_clique(ponte)
    time.sleep(0.05)
    largada = pacotes.largar_o_que_as_abas_seguram(ponte)
    _esperar(testar, largada)
    assert a05.em_teste() == frozenset(), (
        "a largada da troca de página passou à frente do «Testar» no ar, e o "
        f"controle ficou em teste: {sorted(a05.em_teste())} — o coração o rebate "
        "na aba seguinte")
    assert ("rumble_passthrough", (True, P1)) in ponte.chamadas, ponte.chamadas


def test_a_saida_da_janela_espera_o_testar_que_ainda_estava_no_ar(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ponte = PonteLenta()
    monkeypatch.setattr(hv, "ponte", ponte)
    with hv._o_processo_da_janela():
        testar = _testar_pela_porta_do_clique(ponte)
        time.sleep(0.05)
    nomes = [n for n, _ in ponte.chamadas]
    assert nomes[-2:] == ["rumble_stop", "rumble_passthrough"], (
        f"a saída da janela não esperou a largada atrás do «Testar»: {nomes}")
    _esperar(testar)
    assert a05.em_teste() == frozenset(), sorted(a05.em_teste())


def test_a_largada_nao_passa_a_frente_do_batimento_no_ar() -> None:
    ponte = PonteLenta()
    a05._EM_TESTE.add(P1)
    pacotes.bater_os_coracoes(_ctx(), ponte)
    largada = pacotes.largar_o_que_as_abas_seguram(ponte)
    _esperar(largada)
    nomes = [n for n, _ in ponte.chamadas]
    assert nomes == ["rumble_set", "rumble_stop", "rumble_passthrough"], (
        f"a largada cruzou o batimento no ar: {nomes} — o par chega ao serviço "
        "depois do `rumble.stop` e o motor fica ligado até o teto")
