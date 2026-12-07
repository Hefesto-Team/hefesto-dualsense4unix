"""A janela que ninguém olha para — A-JANELA-QUE-NINGUEM-OLHA-PARA-01.

Medido em 06/12/2026, antes da cura: 0 linhas `[janela] escondida` em 134 aberturas (o
`visibilitychange` não chega com o jogo na frente, no GTK3 sob Wayland), e a janela atrás do jogo
lia o serviço 10 vezes por segundo na aba viva. A cura, pela decisão de 06/12/2026 («só atualiza
com foco»): sem foco ou com a página escondida, o leitor não lê até a volta, o tique pinta uma
última vez em repouso e se desarma, e o que as abas seguravam se larga; o foco que volta lê já.
"""
from __future__ import annotations

import copy
import json
import pathlib
import threading
import time
from types import SimpleNamespace
from typing import Any

import pytest

from tests.conftest import exigir_gi_real

exigir_gi_real("importa `interface.hefesto_vivo`, que carrega o GTK")

from hefesto_dualsense4unix.interface import hefesto_vivo as hv

RAIZ = pathlib.Path(__file__).resolve().parents[2]
FIXTURE = RAIZ / "tests/fixtures/state_full_quatro_controles.json"

SEM_FOCO_S = 1.3


def _piloto(leitor: Any) -> Any:
    """O `Piloto` sem GTK, com o foco: o leitor, o foco e o tique de verdade."""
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
    """Sem foco, nenhuma leitura em mais de um segundo (antes: uma por segundo, escondida, e dez
    por segundo com o jogo na frente). A mordida: o leitor parado com prazo volta a ler."""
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
    """Parada e com o repouso pintado, o temporizador cai; a volta o rearma uma vez só."""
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


def test_parada_pinta_uma_vez_com_as_entradas_em_repouso(sem_largada: list[str]) -> None:
    """A última carga antes de parar sai do estado em repouso, sem perguntar à máquina."""
    st = json.loads(FIXTURE.read_text(encoding="utf-8"))
    for c in st["controllers"]:
        c["inputs"] = {"lx": 0, "ly": 255, "rx": 3, "ry": 9, "l2_raw": 255, "r2_raw": 200,
                       "buttons": ["cross", "l1"], "gyro": {"x": 9, "y": 9, "z": 9},
                       "touchpad": {"touching": True, "x": 1, "y": 1}}
    st["buttons"] = ["cross"]
    st["l2_raw"] = 255
    original = copy.deepcopy(st)
    leitor = SimpleNamespace(pausar=lambda: None, retomar=lambda: None,
                             ultimo=lambda: (st, None, 5), definir_ativa=lambda _a: None,
                             definir_intervalo=lambda _s: None, ativa=lambda: False)
    piloto = _piloto(leitor)
    piloto._geracao_vista = 0
    piloto._st_de_agora = {}
    piloto._pintura_no_ar = False
    piloto._pular = 0
    piloto.args = SimpleNamespace(prova_de_mockup=False)
    piloto._folga = hv.FolgaDoServicoMudo()
    piloto._mudo_no_diario = hv.UmaLinhaPorMudanca("[daemon mudo]")
    piloto.pagina = "05-vibracao.html"
    vistos: list[tuple[dict[str, Any], bool]] = []

    def contexto(estado: dict[str, Any], *, perguntar: bool = True) -> Any:
        vistos.append((estado, perguntar))
        raise RuntimeError("a régua para aqui")

    piloto._contexto = contexto
    _foco(piloto, False)
    assert piloto._repouso_pintado is False
    assert piloto._tique() is True
    estado, perguntar = vistos[-1]
    assert perguntar is False, "a pintura da janela parada perguntou à máquina"
    assert estado["buttons"] == [] and estado["l2_raw"] == 0
    for c in estado["controllers"]:
        ent = c["inputs"]
        assert ent["buttons"] == [] and ent["l2_raw"] == 0 and ent["r2_raw"] == 0
        assert (ent["lx"], ent["ly"], ent["rx"], ent["ry"]) == (128, 128, 128, 128)
        assert "gyro" not in ent and "touchpad" not in ent, "peça acesa na janela parada"
    assert st == original, "o repouso mexeu no estado lido"
    piloto._tiques_em_repouso = hv.TIQUES_ATE_O_REPOUSO
    assert piloto._tique() is False, "o tique parado sem pintar não desistiu no teto"


def test_a_janela_dos_instrumentos_nunca_para() -> None:
    """`--oculta`, `--na-frente`, as provas e as contas não têm o foco do gerente de janelas."""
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
    """O leitor pausado não lê nem uma vez: a constante de 1 s da janela escondida saiu."""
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
    """A `Gtk.Window` de mentira: guarda quem se ligou a cada sinal e o foco de agora."""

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
    """A porta que o `Piloto.__init__` usa: o `notify::is-active` da janela de quem usa para e
    volta a janela. A mordida: sem a ligação do sinal, a janela nunca para."""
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
