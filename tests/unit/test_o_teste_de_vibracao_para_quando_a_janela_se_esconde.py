"""O teste de vibração para quando a janela para.

A sprint: O-TESTE-DE-VIBRACAO-PARA-QUANDO-A-JANELA-SE-ESCONDE-01. Medido em 19/11/2026, antes da
cura: esconder só pausava o leitor, e o teste «Vibração» (e o padrão em repetição) mantinha o
controle tremendo com a janela fora de vista. A régua liga três controles (barras, padrão em
repetição e háptica), tira o foco pelo `notify::is-active` (A-JANELA-QUE-NINGUEM-OLHA-PARA-01: sem
foco a janela para) ou esconde a página, e exige a largada de cada um e zero `rumble_set_checked`
depois, com os corações batendo.
"""
from __future__ import annotations

import pathlib
import sys
import threading
import time
from types import SimpleNamespace
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")

from hefesto_dualsense4unix.daemon.subsystems import padroes_de_vibracao
from hefesto_dualsense4unix.interface import hefesto_vivo as hv
from hefesto_dualsense4unix.interface import pacotes
from hefesto_dualsense4unix.interface.pacotes import a05_vibracao as a05

P1 = "aa:bb:cc:00:00:01"
P2 = "02:fe:00:00:00:02"
P3 = "aa:bb:cc:00:00:03"


class PonteQueAnota:
    """A ponte de mentira, com a assinatura de `app/ipc_bridge`."""

    def __init__(self) -> None:
        self.chamadas: list[tuple[str, tuple[Any, ...]]] = []
        self._trava = threading.Lock()

    def _anotar(self, nome: str, *args: Any) -> None:
        with self._trava:
            self.chamadas.append((nome, args))

    def rumble_set_checked(self, weak: int, strong: int, uniq: str | None = None
                           ) -> tuple[bool, str | None]:
        self._anotar("rumble_set_checked", uniq)
        return True, None

    def rumble_stop(self, uniq: str | None = None) -> bool:
        self._anotar("rumble_stop", uniq)
        return True

    def rumble_passthrough(self, enabled: bool = True, uniq: str | None = None) -> bool:
        self._anotar("rumble_passthrough", enabled, uniq)
        return True

    def haptica_testar(self, uniq: str, ligado: bool) -> tuple[bool, dict[str, Any] | None]:
        self._anotar("haptica_testar", uniq, ligado)
        return True, {"status": "ok"}

    def nomes(self) -> list[str]:
        with self._trava:
            return [n for n, _ in self.chamadas]


def _ctx() -> pacotes.Contexto:
    mesa = [{"uniq": u, "pref": f"p{i}", "jogador": i, "nome": "Prova", "cor": "",
             "transporte": t, "via": t, "alvo": True, "mascara": "dualsense"}
            for i, (u, t) in enumerate(((P1, "bt"), (P2, "usb"), (P3, "bt")), start=1)]
    conectados = [{"uniq": m["uniq"], "connected": True, "player": m["jogador"],
                   "transport": m["transporte"], "index": m["jogador"] - 1} for m in mesa]
    return pacotes.Contexto(
        state={"controllers": conectados, "rumble_motor_pct_padrao": 100},
        mesa=mesa, conectados=conectados, estados={}, externos=[])


@pytest.fixture(autouse=True)
def _mesa_limpa():
    a05.parar_o_teste()
    a05.parar_o_teste_da_haptica()
    yield
    a05.parar_o_teste()
    a05.parar_o_teste_da_haptica()


def _piloto() -> Any:
    """O `Piloto` sem GTK, com o foco na janela: só o que o foco e a visibilidade tocam."""
    piloto = object.__new__(hv.Piloto)
    piloto._escondida = False
    piloto._escondida_desde = 0.0
    piloto._pintada = "algo"
    piloto._mesa_de_agora = _ctx().mesa
    piloto._estado_vivo = SimpleNamespace(
        pausar=lambda: None, retomar=lambda: None, ultimo=lambda: (None, None, 0),
        definir_ativa=lambda _a: None)
    piloto._vista = hv.AVistaDaJanela(mudou=piloto._a_vista_mudou)
    _foco(piloto, True)
    return piloto


def _foco(piloto: Any, ativa: bool) -> None:
    """O `notify::is-active` da janela, pela porta que o `Piloto` liga."""
    piloto._o_foco_mudou(SimpleNamespace(is_active=lambda: ativa), None)


def _esperar(condicao: Any, motivo: str) -> None:
    limite = time.monotonic() + 5
    while time.monotonic() < limite:
        if condicao():
            return
        time.sleep(0.02)
    pytest.fail(motivo)


def _ligar_os_tres(ponte: PonteQueAnota) -> None:
    ctx = _ctx()
    a05._EM_TESTE.add(P1)
    padrao = next(iter(padroes_de_vibracao.PADROES))
    a05._repetir_o_padrao(ctx, ponte, P2, padrao, padroes_de_vibracao.AMBOS)
    a05._EM_TESTE_DA_HAPTICA.add(P3)
    _esperar(lambda: "rumble_set_checked" in ponte.nomes(),
             "o padrão em repetição não começou a mandar")


@pytest.mark.parametrize("como", ["sem foco", "página escondida"])
def test_esconder_a_janela_larga_o_teste_de_cada_controle(
        monkeypatch: pytest.MonkeyPatch, como: str) -> None:
    """D-2511-ESCONDER-A-JANELA-LARGA-O-TESTE-DE-VIBRACAO: barras, padrão em repetição e
    háptica voltam ao jogo, cada um, e nada renova depois."""
    ponte = PonteQueAnota()
    monkeypatch.setattr(hv, "ponte", ponte)
    monkeypatch.setattr(hv, "_soltar_as_ondas", lambda: None)
    _ligar_os_tres(ponte)
    piloto = _piloto()

    if como == "sem foco":
        _foco(piloto, False)
    else:
        piloto._gesto({"visibilidade": "escondida"})

    _esperar(lambda: a05.em_teste() == frozenset() and a05.em_teste_da_haptica() == frozenset(),
             f"esconder a janela não largou o teste: {sorted(a05.em_teste())}")
    _esperar(lambda: ("haptica_testar", (P3, False)) in ponte.chamadas,
             "a háptica do terceiro controle não calou")
    for uniq in (P1, P2):
        _esperar(lambda u=uniq: ("rumble_passthrough", (True, u)) in ponte.chamadas,
                 f"a vibração de {uniq} não voltou ao jogo: {ponte.chamadas}")
        assert ("rumble_stop", (uniq,)) in ponte.chamadas
    marca = len(ponte.chamadas)
    for _ in range(4):
        pacotes.bater_os_coracoes(_ctx(), ponte)
        time.sleep(a05.SEGUNDOS_ENTRE_BATIMENTOS / 8)
    depois = [n for n, _ in ponte.chamadas[marca:]]
    assert "rumble_set_checked" not in depois, (
        f"o controle seguiu recebendo vibração com a janela escondida: {depois}")


def test_voltar_a_janela_nao_religa_o_teste(monkeypatch: pytest.MonkeyPatch) -> None:
    """A janela que volta à vista não retoma o teste que a escondida largou."""
    ponte = PonteQueAnota()
    monkeypatch.setattr(hv, "ponte", ponte)
    monkeypatch.setattr(hv, "_soltar_as_ondas", lambda: None)
    _ligar_os_tres(ponte)
    piloto = _piloto()
    _foco(piloto, False)
    _esperar(lambda: a05.em_teste() == frozenset(), "o teste não foi largado")
    _foco(piloto, True)
    assert a05.em_teste() == frozenset()
    assert a05.em_teste_da_haptica() == frozenset()


def test_o_gesto_de_visibilidade_repetido_nao_larga_de_novo(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Perder o foco e depois esconder a página é um só parar: a largada não roda a cada aviso."""
    ponte = PonteQueAnota()
    monkeypatch.setattr(hv, "ponte", ponte)
    monkeypatch.setattr(hv, "_soltar_as_ondas", lambda: None)
    piloto = _piloto()
    _foco(piloto, False)
    _esperar(lambda: piloto._escondida is True, "a janela não parou")
    a05._EM_TESTE.add(P1)
    piloto._gesto({"visibilidade": "escondida"})
    _foco(piloto, False)
    time.sleep(0.2)
    assert a05.em_teste() == frozenset({P1}), "o aviso repetido largou o que outro pedido ligou"
