"""O perfil do jogo tem uma chave só no Mapa, o topo, e as âncoras apontam o lugar dele.

O-PERFIL-DO-JOGO-APARECE-UMA-VEZ-NO-MAPA-01 (14/11/2026): com o jogo ativo, o nome dele saía no topo
(a chave `nav`, o perfil que vale) e de novo em «Meus perfis», e o `#trocar` escolhia a segunda.
Desde 02/12/2026 o Mapa não tem seletor de perfil: a chave é a da porta, e o cabeçalho diz onde
grava.

MORDIDA: tirar o `_chave_no_seletor` do `mapa_perfil` (o `_chave_de_agora`) reprova o caso do jogo;
devolver o `_chave_das_trocas` a `PERFIL + nome` reprova o caso da âncora.
"""

from __future__ import annotations

from tests.conftest import exigir_gi_real

exigir_gi_real("o pacote do mapa do controle carrega o GTK")

from typing import Any

import pytest

from hefesto_dualsense4unix.interface.pacotes import Contexto
from hefesto_dualsense4unix.interface.pacotes import a06_navegacao as a06
from hefesto_dualsense4unix.interface.pacotes import a13_mapa_do_controle as a13
from hefesto_dualsense4unix.profiles import loader

JOGO = "Thicc Magic"
OUTRO = "Corrida"
FREESTYLE = loader.NOME_DO_PADRAO
MESAS = {
    "p1-cabo": [("p1", "USB")],
    "p1-radio": [("p1", "BT")],
    "p1-a-p4-mista": [("p1", "USB"), ("p2", "BT"), ("p3", "USB"), ("p4", "BT")],
}


def _ctx(ativo: str, mesa: list[tuple[str, str]]) -> Contexto:
    linhas = [{"pref": pref, "uniq": f"aa:bb:cc:00:00:0{n}", "nome": "Cosmic Red", "via": via,
               "jogador": n, "cor": "cosmic-red"} for n, (pref, via) in enumerate(mesa, 1)]
    return Contexto(state={"active_profile": ativo}, mesa=linhas,
                    conectados=[{"uniq": x["uniq"], "inputs": {"buttons": ["cross"]}}
                                for x in linhas])


@pytest.fixture(autouse=True)
def _disco(monkeypatch: pytest.MonkeyPatch) -> None:
    perfis: dict[str, dict[str, Any]] = {
        nome: {"name": nome, "remapeamento": {"triangle": "cross"}}
        for nome in (JOGO, OUTRO, FREESTYLE)}
    monkeypatch.setattr(a13.perfil, "lista", lambda: [{"nome": n} for n in perfis])
    monkeypatch.setattr(a13.perfil, "ativo", lambda nome=None: dict(perfis.get(str(nome), {})))
    monkeypatch.setattr(a06, "_o_point_and_click_de_hoje", lambda ativo=None: f"perfil:{JOGO}")
    a13._largar()


@pytest.mark.parametrize("mesa", MESAS, ids=list(MESAS))
def test_com_o_jogo_ativo_a_chave_dele_e_o_topo(mesa: str) -> None:
    ctx = _ctx(JOGO, MESAS[mesa])
    assert a13._chave_no_seletor(ctx, f"perfil:{JOGO}") == a13.NAV, "o perfil do jogo mora no topo"
    assert a13._chave_no_seletor(ctx, f"perfil:{OUTRO}") == f"perfil:{OUTRO}"
    assert a13._mesa_da_edicao(ctx)["guarda-em"] == JOGO


@pytest.mark.parametrize("mesa", MESAS, ids=list(MESAS))
def test_as_ancoras_apontam_uma_chave_que_o_gesto_aceita(mesa: str) -> None:
    for ativo in (JOGO, OUTRO, FREESTYLE):
        ctx = _ctx(ativo, MESAS[mesa])
        mesa_da_edicao = a13._mesa_da_edicao(ctx)
        for campo in ("ancora-trocar", "ancora-pac"):
            assert a13._chave_valida(ctx, mesa_da_edicao[campo]), (ativo, campo, mesa_da_edicao)


def test_o_trocar_abre_o_perfil_do_jogo_com_as_trocas_dele() -> None:
    ctx = _ctx(JOGO, MESAS["p1-a-p4-mista"])
    chave = a13._mesa_da_edicao(ctx)["ancora-trocar"]
    assert chave == a13.NAV
    a13.mapa_perfil(ctx, {"valor": chave}, None)
    aberto = a13._mesa_da_edicao(ctx)
    assert (aberto["guarda-em"], aberto["mc-tipo"]) == (JOGO, "troca"), aberto


def test_o_gesto_com_a_chave_do_disco_do_jogo_cai_no_topo() -> None:
    ctx = _ctx(JOGO, MESAS["p1-cabo"])
    a13.mapa_perfil(ctx, {"valor": f"perfil:{JOGO}"}, None)
    assert a13._mesa_da_edicao(ctx)["perfil"] == a13.NAV


def test_fora_do_jogo_o_freestyle_com_botao_proprio_abre_pelo_trocar() -> None:
    ctx = _ctx(FREESTYLE, MESAS["p1-radio"])
    assert a13._mesa_da_edicao(ctx)["ancora-trocar"] == f"perfil:{FREESTYLE}"
    a13.mapa_perfil(ctx, {"valor": f"perfil:{FREESTYLE}"}, None)
    aberto = a13._mesa_da_edicao(ctx)
    assert (aberto["perfil"], aberto["guarda-em"]) == (
        f"perfil:{FREESTYLE}", a13.GUARDA_NO_FREESTYLE), aberto


@pytest.mark.parametrize("mesa", MESAS, ids=list(MESAS))
def test_o_perfil_aberto_antes_do_jogo_subir_segue_numa_chave_valida(mesa: str) -> None:
    fora = _ctx(FREESTYLE, MESAS[mesa])
    a13.mapa_perfil(fora, {"valor": f"perfil:{JOGO}"}, None)
    assert a13._mesa_da_edicao(fora)["perfil"] == f"perfil:{JOGO}"
    no_jogo = _ctx(JOGO, MESAS[mesa])
    aberto = a13._mesa_da_edicao(no_jogo)
    assert a13._chave_valida(no_jogo, aberto["perfil"]), aberto["perfil"]
    assert aberto["guarda-em"] == JOGO, aberto


@pytest.mark.parametrize("mesa", MESAS, ids=list(MESAS))
def test_o_que_nao_se_guardou_no_topo_fica_com_o_jogo_quando_ele_fecha(mesa: str) -> None:
    no_jogo = _ctx(JOGO, MESAS[mesa])
    a13.mapa_perfil(no_jogo, {"valor": a13._mesa_da_edicao(no_jogo)["ancora-trocar"]}, None)
    a13._estado()["edicoes"] = {"cross": ("troca", "circle")}
    fora = _ctx(FREESTYLE, MESAS[mesa])
    aberto = a13._mesa_da_edicao(fora)
    assert (aberto["perfil"], aberto["guarda-em"]) == (f"perfil:{JOGO}", JOGO), aberto
    assert a13._estado()["edicoes"] == {"cross": ("troca", "circle")}


def test_sem_lugar_no_seletor_o_que_nao_se_guardou_no_topo_se_larga() -> None:
    no_jogo = _ctx("Sem botão", MESAS["p1-a-p4-mista"])
    a13._mesa_da_edicao(no_jogo)
    a13._estado()["edicoes"] = {"cross": ("troca", "circle")}
    aberto = a13._mesa_da_edicao(_ctx(FREESTYLE, MESAS["p1-a-p4-mista"]))
    assert aberto["perfil"] == a13.NAV and a13._estado()["edicoes"] == {}
