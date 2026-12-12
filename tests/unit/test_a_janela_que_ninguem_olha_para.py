from __future__ import annotations

import threading
import time
from types import SimpleNamespace
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")

from hefesto_dualsense4unix.interface import hefesto_vivo as hv


SEM_FOCO_S = 1.3


def _piloto(leitor: Any) -> Any:
    piloto = object.__new__(hv.Piloto)
    piloto._escondida = False
    piloto._escondida_desde = 0.0
    piloto._pintada = "algo"
    piloto._mesa_de_agora = []
    piloto._estado_vivo = leitor
    piloto.pronto = True
    piloto._repouso_pintado = True
    piloto._tiques_em_repouso = 0
    piloto._tique_armado = False
    piloto.agendados = []
    piloto._agendar_o_tique = lambda ms, fn: piloto.agendados.append((ms, fn))
    piloto._vista = hv.AVistaDaJanela(mudou=piloto._a_vista_mudou)
    _foco(piloto, True)
    return piloto


def _foco(piloto: Any, ativa: bool) -> None:
    piloto._o_foco_mudou(SimpleNamespace(is_active=lambda: ativa), None)


@pytest.fixture()
def sem_largada(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    largadas: list[str] = []
    monkeypatch.setattr(hv, "_soltar_as_ondas", lambda: None)
    monkeypatch.setattr(hv.pacotes, "largar_o_que_as_abas_seguram",
                        lambda *_a, **_k: largadas.append("largou"))
    return largadas


def _leitor_que_conta() -> tuple[Any, list[float]]:
    lidas: list[float] = []

    def ler() -> dict[str, Any]:
        lidas.append(time.monotonic())
        return {"controllers": []}

    leitor = hv.LeitorDoEstado(ler, intervalo=0.02, declarar_foco=lambda _a: None)
    return leitor, lidas


def _esperar(condicao: Any, teto_s: float = 5.0) -> bool:
    fim = time.monotonic() + teto_s
    while time.monotonic() < fim:
        if condicao():
            return True
        time.sleep(0.01)
    return False


def test_a_janela_sem_foco_nao_le(sem_largada: list[str]) -> None:
    leitor, lidas = _leitor_que_conta()
    piloto = _piloto(leitor)
    leitor.comecar()
    try:
        assert _esperar(lambda: len(lidas) >= 3), "o leitor com foco não leu"
        _foco(piloto, False)
        assert piloto._escondida, "a janela sem foco não parou"
        time.sleep(0.1)
        marca = len(lidas)
        time.sleep(SEM_FOCO_S)
        assert len(lidas) == marca, (
            f"{len(lidas) - marca} leitura(s) em {SEM_FOCO_S} s com a janela sem foco: parada, "
            "o leitor espera a volta, sem prazo")
        assert sem_largada == ["largou"], "a janela que parou não largou o que as abas seguram"
        _foco(piloto, True)
        assert _esperar(lambda: len(lidas) > marca, 1.0), "o foco que voltou não leu já"
    finally:
        leitor.parar()


def test_o_tique_da_janela_parada_se_desarma_e_o_foco_o_rearma(sem_largada: list[str]) -> None:
    leitor = SimpleNamespace(pausar=lambda: None, retomar=lambda: None,
                             ultimo=lambda: (None, None, 0), definir_ativa=lambda _a: None)
    piloto = _piloto(leitor)
    hv._armar_o_tique(piloto)
    hv._armar_o_tique(piloto)
    assert [ms for ms, _ in piloto.agendados] == [hv.ms_do_relogio_do_tique(piloto)], (
        "o tique se armou duas vezes")
    _foco(piloto, False)
    piloto._repouso_pintado = True
    assert piloto._tique_do_relogio() is False, "o tique da janela parada seguiu armado"
    assert piloto._tique_armado is False
    _foco(piloto, True)
    assert len(piloto.agendados) == 2, "o foco que voltou não rearmou o tique"
    _foco(piloto, True)
    assert len(piloto.agendados) == 2


def test_a_janela_dos_instrumentos_nunca_para() -> None:
    janela = SimpleNamespace(is_active=lambda: False)
    base = dict(oculta=False, na_frente=False, conta_tamanho=0, conta_mutacoes=0,
                prova_clique="", prova_no_aparelho=False, prova_de_mockup=False)

    def para(**k: Any) -> bool:
        return hv.a_janela_para_sem_foco(SimpleNamespace(**{**base, **k}),
                                         SimpleNamespace(janela=janela, oculta=k.get("oculta",
                                                                                    False)))

    assert para(), "a janela de quem usa não para sem foco"
    for chave, valor in (("oculta", True), ("na_frente", True), ("conta_tamanho", 5),
                         ("conta_mutacoes", 5), ("prova_clique", "x"),
                         ("prova_de_mockup", True), ("prova_no_aparelho", True)):
        assert not para(**{chave: valor}), f"a janela de {chave} pararia sem foco"
    vista = hv.AVistaDaJanela(mudou=lambda: None, com_foco=False)
    vista.focou(False)
    assert not vista.parada, "a janela oculta parou por falta de foco"
    vista.pagina(True)
    assert vista.parada, "a página escondida da janela oculta não parou"


def test_o_foco_que_vai_e_volta_avisa_uma_vez_por_mudanca() -> None:
    avisos: list[bool] = []
    vista = hv.AVistaDaJanela(mudou=lambda: avisos.append(vista.parada))
    assert vista.parada, "a janela nasce parada até o foco chegar"
    for foco in (True, True, False, False, True):
        vista.focou(foco)
    vista.pagina(True)
    vista.focou(True)
    vista.pagina(False)
    assert avisos == [False, True, False, True, False]


def test_o_leitor_parado_nao_tem_prazo() -> None:
    assert not hasattr(hv.LeitorDoEstado, "SEGUNDOS_ENTRE_LEITURAS_ESCONDIDA")
    lidas = threading.Event()
    contagem = [0]

    def ler() -> dict[str, Any]:
        contagem[0] += 1
        lidas.set()
        return {}

    leitor = hv.LeitorDoEstado(ler, intervalo=0.01, declarar_foco=lambda _a: None)
    leitor.pausar()
    leitor.comecar()
    try:
        assert lidas.wait(5)
        time.sleep(SEM_FOCO_S)
        assert contagem[0] == 1, f"o leitor pausado leu {contagem[0]} vezes"
    finally:
        leitor.parar()


class _JanelaComFoco:
    def __init__(self, ativa: bool) -> None:
        self.ativa = ativa
        self.ligados: dict[str, list[Any]] = {}

    def is_active(self) -> bool:
        return self.ativa

    def connect(self, sinal: str, fn: Any) -> int:
        self.ligados.setdefault(sinal, []).append(fn)
        return len(self.ligados[sinal])

    def mudar(self, ativa: bool) -> None:
        self.ativa = ativa
        for fn in self.ligados.get("notify::is-active", []):
            fn(self, None)


def test_o_foco_de_verdade_chega_pelo_notify_is_active(sem_largada: list[str]) -> None:
    leitor = SimpleNamespace(pausar=lambda: None, retomar=lambda: None,
                             ultimo=lambda: (None, None, 0), definir_ativa=lambda _a: None)
    piloto = _piloto(leitor)
    piloto.tela = SimpleNamespace(oculta=False, janela=None)
    janela = _JanelaComFoco(ativa=True)
    piloto.tela.janela = janela
    args = SimpleNamespace(oculta=False, na_frente=False, conta_tamanho=0, conta_mutacoes=0,
                           prova_clique="", prova_no_aparelho=False, prova_de_mockup=False)
    piloto._ligar_o_foco(args, janela)
    assert not piloto._escondida, "a janela que nasce com foco parou"
    janela.mudar(False)
    assert piloto._escondida, "o foco que saiu pelo notify::is-active não parou a janela"
    assert sem_largada == ["largou"], "a janela que perdeu o foco não largou o teste"
    janela.mudar(True)
    assert not piloto._escondida, "o foco que voltou pelo notify::is-active não acordou a janela"
