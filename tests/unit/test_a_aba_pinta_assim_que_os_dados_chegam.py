from __future__ import annotations

import threading
from types import SimpleNamespace
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa o `interface.hefesto_vivo`, que carrega o GTK")

from hefesto_dualsense4unix.interface import hefesto_vivo as hv
from hefesto_dualsense4unix.interface.janela import WebKit2
from hefesto_dualsense4unix.interface.pacotes import em_fundo

ESTA, OUTRA = "09-sistema.html", "10-perfis.html"


class _MontagemParada:
    def __init__(self) -> None:
        self.avisos = 0
        self.avisou = threading.Event()
        self.soltar = threading.Event()
        self.montagem = em_fundo.Montagem(avisar=self._avisar)

    def _avisar(self) -> None:
        self.avisos += 1
        self.avisou.set()

    def montar(self) -> dict[str, int]:
        assert self.soltar.wait(5)
        return {"valor": 1}

    def terminar(self, pagina: str) -> None:
        self.soltar.set()
        for _ in range(500):
            if not self.montagem.no_ar(pagina):
                return
            threading.Event().wait(0.01)
        raise AssertionError("a montagem não terminou")


def test_a_montagem_que_envelheceu_no_caminho_avisa_para_ser_refeita() -> None:
    parada = _MontagemParada()
    assert parada.montagem.pedir(ESTA, parada.montar) is True
    parada.montagem.esquecer()
    assert parada.montagem.pedir(ESTA, parada.montar) is False
    parada.terminar(ESTA)
    assert parada.avisou.wait(2), "a tela ficaria no giro até o próximo relógio"
    assert parada.montagem.pegar(ESTA) is None, "o dado velho não pode ir para a tela"
    parada.avisou.clear()
    assert parada.montagem.pedir(ESTA, parada.montar) is True
    assert parada.avisou.wait(2)
    assert parada.montagem.pegar(ESTA) == {"valor": 1}


def test_a_montagem_da_aba_que_ficou_para_tras_nao_avisa() -> None:
    parada = _MontagemParada()
    parada.montagem.pedir(ESTA, parada.montar)
    parada.montagem.pedir(OUTRA, lambda: None)
    parada.terminar(ESTA)
    assert not parada.avisou.wait(0.2)


class _Ponte:
    def __init__(self) -> None:
        self.instalacoes = 0

    def rodar(self, _js: str) -> None: ...

    def perguntar(self, js: str, _resposta: Any) -> None:
        self.instalacoes += js == hv.BOOTSTRAP


@pytest.fixture
def piloto(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(hv.pacotes, "largar_o_que_as_abas_seguram", lambda *_a, **_k: None)
    monkeypatch.setattr(hv, "_o_duplo_clique_do_sistema", lambda: "")
    p = hv.Piloto.__new__(hv.Piloto)
    p.args = SimpleNamespace(oculta=True, prova_de_mockup=False)
    p.view = SimpleNamespace(get_uri=lambda: f"file:///paginas/{ESTA}")
    p.ponte, p.pagina, p.pronto, p.visitadas = _Ponte(), OUTRA, False, []
    p._trocando, p._mesa_de_agora = True, []
    return p


def test_cada_carga_instala_a_pagina_uma_vez(piloto: Any) -> None:
    for carga in (1, 2):
        piloto._carregou(None, WebKit2.LoadEvent.FINISHED)
        piloto._instalar()
        assert piloto.pagina == ESTA
        assert piloto.ponte.instalacoes == carga, "a segunda instalação joga a montagem fora"


def test_a_pagina_recarregada_sozinha_volta_a_ser_instalada(piloto: Any) -> None:
    piloto._carregou(None, WebKit2.LoadEvent.FINISHED)
    piloto._instalar()
    piloto.pronto = True
    piloto._carregou(None, WebKit2.LoadEvent.FINISHED)
    piloto._instalar()
    assert piloto.ponte.instalacoes == 2
