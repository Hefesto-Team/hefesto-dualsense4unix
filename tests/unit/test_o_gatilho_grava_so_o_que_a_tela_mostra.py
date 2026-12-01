"""O gatilho grava só o que a tela mostra (D-0112-O-GATILHO-GRAVA-ONDE-A-ABA-MOSTRA).

A coluna sem peça mostra o perfil, e o gesto naquela coluna grava a seção global e leva o efeito
a todo controle que mostra o mesmo lado; a coluna da peça grava na peça; «Do estilo» só aparece
com o lado do perfil na receita. A régua roda o gesto do produto com o disco de mentira e
confere, de P1 a P4, cabo e rádio, em toda ordem: o aparelho vivo é o que a coluna mostra, a
próxima ativação (`perfil_no_modo`, `_controllers_to_specs`) também, e o lugar gravado é o que
a coluna mostrava. O modo do controle (DualSense ou Xbox) não entra aqui.
"""
from __future__ import annotations

import pathlib
import sys
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "src/hefesto_dualsense4unix/interface"))

DECISAO = "D-0112-O-GATILHO-GRAVA-ONDE-A-ABA-MOSTRA"
PERFIL = "Jogo de prova"
P = tuple(f"aa:bb:cc:00:00:0{i}" for i in range(1, 5))
TRANSPORTES = {
    "cabos": ("usb",) * 4, "radios": ("bt",) * 4, "misturada": ("usb", "bt", "bt", "usb")}
LADOS = {"e": "left", "d": "right"}


class _Ponte:
    """O daemon que aceita tudo e guarda, por controle e lado, o último efeito mandado."""

    def __init__(self) -> None:
        self.vivo: dict[tuple[str, str], tuple[str, list[int]]] = {}

    def trigger_set_detalhado(self, lado: str, modo: str, params: list[int],
                              uniq: str = "") -> Any:
        assert uniq, "o efeito saiu sem controle (o broadcast dos quatro)"
        self.vivo[(uniq, lado)] = (modo, list(params))
        return True

    def trigger_reset_detalhado(self, lado: str, uniq: str = "") -> Any:
        assert uniq, "o efeito saiu sem controle (o broadcast dos quatro)"
        self.vivo[(uniq, lado)] = ("Off", [])
        return True

    def chamar(self, _metodo: str, **_: Any) -> bool:
        return True


@pytest.fixture
def a03():
    from pacotes import a03_gatilhos

    a03_gatilhos.esquecer_o_rascunho()
    yield a03_gatilhos
    a03_gatilhos.esquecer_o_rascunho()


@pytest.fixture
def disco(monkeypatch, a03):
    """O perfil de verdade num disco de mentira, lido pela aba como o produto lê."""
    from hefesto_dualsense4unix.profiles import loader
    from hefesto_dualsense4unix.profiles.schema import Profile
    from pacotes import perfil

    estado: dict[str, Any] = {PERFIL: Profile(name=PERFIL, match={"type": "any"})}

    def _grava(prof: Any, **_: Any) -> None:
        estado[prof.name] = prof

    def _cru(nome: Any = None) -> dict[str, Any]:
        return estado[PERFIL].model_dump(mode="json", exclude_unset=True)

    monkeypatch.setattr(loader, "load_profile", lambda n: estado[n], raising=False)
    monkeypatch.setattr(loader, "save_profile", _grava, raising=False)
    monkeypatch.setattr(perfil, "ativo", _cru)
    monkeypatch.setattr(perfil, "ativo_que_vale", _cru)
    monkeypatch.setattr(perfil, "nome_do_ativo", lambda _state=None: PERFIL)
    return estado


def _ctx(quantos: int, transportes: tuple[str, ...]) -> Any:
    import pacotes

    dels = [{"uniq": P[i], "transport": transportes[i], "connected": True}
            for i in range(quantos)]
    mesa = [{"uniq": P[i], "pref": f"p{i + 1}"} for i in range(quantos)]
    return pacotes.Contexto(state={"active_profile": PERFIL, "controllers": dels},
                            mesa=mesa, conectados=dels, estados={})


def _bloco(modo: str, params: list[int]) -> bytes:
    from hefesto_dualsense4unix.core.trigger_effects import build_from_name

    efeito = build_from_name(modo, list(params))
    return bytes([efeito.mode, *efeito.forces])


def _o_que_a_ativacao_manda(estado: dict[str, Any], uniq: str, disco: str) -> bytes:
    from hefesto_dualsense4unix.profiles import manager
    from hefesto_dualsense4unix.profiles.schema import perfil_no_modo

    vista = perfil_no_modo(estado[PERFIL], frozenset())
    chave = uniq.replace(":", "").lower()
    spec = manager._controllers_to_specs(vista.controllers, None).get(chave)
    efeito = getattr(spec, f"trigger_{disco}", None) if spec is not None else None
    if efeito is None:
        lado = getattr(vista.triggers, disco)
        return _bloco(lado.mode, list(lado.params))
    return bytes([efeito.mode, *efeito.forces])


def _ligar(estado: dict[str, Any], ponte: _Ponte, quantos: int) -> None:
    """A ativação do perfil: cada controle da mesa recebe o que o perfil dá a ele."""
    from hefesto_dualsense4unix.profiles import manager
    from hefesto_dualsense4unix.profiles.schema import perfil_no_modo

    vista = perfil_no_modo(estado[PERFIL], frozenset())
    specs = manager._controllers_to_specs(vista.controllers, None)
    for uniq in P[:quantos]:
        for disco in LADOS.values():
            spec = specs.get(uniq.replace(":", "").lower())
            efeito = getattr(spec, f"trigger_{disco}", None) if spec is not None else None
            lado = getattr(vista.triggers, disco)
            ponte.vivo[(uniq, disco)] = (
                (lado.mode, list(lado.params)) if efeito is None else ("__bloco__", [
                    efeito.mode, *efeito.forces]))


def _vivo(ponte: _Ponte, uniq: str, disco: str) -> bytes:
    modo, params = ponte.vivo[(uniq, disco)]
    return bytes(params) if modo == "__bloco__" else _bloco(modo, params)


def _a_regua(a03: Any, estado: dict[str, Any], ponte: _Ponte, quantos: int) -> None:
    """O aparelho de cada controle é o que a coluna dele mostra, agora e na próxima ativação."""
    cru = estado[PERFIL].model_dump(mode="json", exclude_unset=True)
    for uniq in P[:quantos]:
        for disco in LADOS.values():
            na_sessao = a03._o_que_o_controle_recebe(cru, uniq, disco)
            assert _vivo(ponte, uniq, disco) == _bloco(
                na_sessao.get("mode", "Off"), na_sessao.get("params", [])), (
                f"{uniq} {disco}: o controle faz outra coisa que a coluna mostra")
    rascunho = dict(a03._RASCUNHO)
    a03.esquecer_o_rascunho()
    try:
        for uniq in P[:quantos]:
            for disco in LADOS.values():
                no_disco = a03._o_que_o_controle_recebe(cru, uniq, disco)
                assert _o_que_a_ativacao_manda(estado, uniq, disco) == _bloco(
                    no_disco.get("mode", "Off"), no_disco.get("params", [])), (
                    f"{uniq} {disco}: a próxima ativação manda outra coisa que a coluna mostra")
                assert _vivo(ponte, uniq, disco) == _o_que_a_ativacao_manda(
                    estado, uniq, disco), f"{uniq} {disco}: o disco não guardou o que vale"
                if a03._a_escolha_e_do_estilo(cru, uniq, disco):
                    receita = a03._receita_do_lado(str(cru.get("estilo") or ""), disco)
                    if receita is not None:
                        assert _vivo(ponte, uniq, disco) == _bloco(
                            receita["mode"], receita["params"]), (
                            f"{uniq} {disco}: a coluna diz «Do estilo» e o controle faz outra")
    finally:
        a03._RASCUNHO.update(rascunho)


def _clicar(a03: Any, ctx: Any, ponte: _Ponte, uniq: str, sig: str, valor: str) -> None:
    import pacotes

    gesto = pacotes.gesto_da_pagina("03-gatilhos.html", "imersao")
    gesto(ctx, {"uniq": uniq, "lado": sig, "valor": valor}, ponte)


def _com_peca(estado: dict[str, Any], uniq: str, disco: str) -> None:
    from hefesto_dualsense4unix.profiles.schema import (
        ControllerOverrides,
        TriggerConfig,
        TriggersConfig,
    )

    peca = TriggersConfig(**{disco: TriggerConfig(mode="Bow", params=[0, 8, 4, 4])})
    estado[PERFIL] = estado[PERFIL].model_copy(update={"controllers": {
        uniq.replace(":", "").lower(): ControllerOverrides(triggers=peca)}})


CASOS = [
    (quantos, clicado, peca)
    for quantos in (1, 2, 4)
    for clicado in range(quantos)
    for peca in ("nenhuma", "no-clicado", "no-vizinho")
    if not (peca == "no-vizinho" and quantos == 1)
]


@pytest.mark.parametrize("sig", ["e", "d"])
@pytest.mark.parametrize("transportes", list(TRANSPORTES), ids=list(TRANSPORTES))
@pytest.mark.parametrize(("quantos", "clicado", "peca"), CASOS)
def test_o_gesto_grava_onde_a_coluna_mostra_e_o_controle_faz_o_que_a_coluna_mostra(
    a03: Any, disco: dict[str, Any], quantos: int, clicado: int, peca: str,
    transportes: str, sig: str,
) -> None:
    """D-0112-O-GATILHO-GRAVA-ONDE-A-ABA-MOSTRA, de P1 a P4, cabo e rádio.

    MORDIDA: devolver ao `_guardar_no_perfil` a peça em todo clique e a coluna que mostrava
    o perfil ganha uma peça; tirar o `_levar_aos_que_seguem` e o vizinho que mostra o perfil
    novo segue com o efeito velho no aparelho."""
    disco_ = LADOS[sig]
    alvo = P[clicado]
    vizinho = P[(clicado + 1) % quantos]
    if peca == "no-clicado":
        _com_peca(disco, alvo, disco_)
    elif peca == "no-vizinho":
        _com_peca(disco, vizinho, disco_)
    ponte = _Ponte()
    _ligar(disco, ponte, quantos)
    ctx = _ctx(quantos, TRANSPORTES[transportes])
    global_antes = getattr(disco[PERFIL].triggers, disco_)
    _clicar(a03, ctx, ponte, alvo, sig, "acionamento:Rigid")
    depois = disco[PERFIL]
    pecas = {k: v.triggers for k, v in (depois.controllers or {}).items()}
    chave = alvo.replace(":", "").lower()
    if peca == "no-clicado":
        assert pecas[chave] is not None and getattr(pecas[chave], disco_).mode == "Rigid"
        assert getattr(depois.triggers, disco_) == global_antes, "a coluna da peça mexeu no perfil"
    else:
        assert chave not in pecas, "nasceu uma peça na coluna que mostrava o perfil"
        assert getattr(depois.triggers, disco_).mode == "Rigid", "o perfil não guardou o clique"
    _a_regua(a03, disco, ponte, quantos)


@pytest.mark.parametrize("transportes", list(TRANSPORTES), ids=list(TRANSPORTES))
@pytest.mark.parametrize("ordem", [(0, 3), (3, 0), (1, 2)], ids=["p1-e-p4", "p4-e-p1", "p2-e-p3"])
def test_o_do_estilo_volta_o_perfil_a_receita_em_toda_coluna_que_o_mostra(
    a03: Any, disco: dict[str, Any], transportes: str, ordem: tuple[int, int],
) -> None:
    """Num perfil com estilo, o clique numa coluna sem peça tira o lado da receita, e a coluna
    deixa de dizer «Do estilo»; o «Do estilo» noutra coluna devolve a receita a todas.

    MORDIDA: tirar a comparação com a receita do `_a_escolha_e_do_estilo` e a coluna diz «Do
    estilo» com o controle fazendo o Rígido.
    """
    from hefesto_dualsense4unix.profiles.schema import TriggerConfig, TriggersConfig

    receita = {d: a03._receita_do_lado("souls", d) for d in LADOS.values()}
    disco[PERFIL] = disco[PERFIL].model_copy(update={
        "estilo": "souls",
        "triggers": TriggersConfig(**{d: TriggerConfig(**r) for d, r in receita.items()})})
    ponte = _Ponte()
    _ligar(disco, ponte, 4)
    ctx = _ctx(4, TRANSPORTES[transportes])
    cru = disco[PERFIL].model_dump(mode="json", exclude_unset=True)
    assert all(a03._a_escolha_e_do_estilo(cru, u, "right") for u in P)
    primeiro, segundo = (P[i] for i in ordem)
    _clicar(a03, ctx, ponte, primeiro, "d", "acionamento:Rigid")
    cru = disco[PERFIL].model_dump(mode="json", exclude_unset=True)
    a03.esquecer_o_rascunho()
    assert not any(a03._a_escolha_e_do_estilo(cru, u, "right") for u in P), (
        "a coluna diz «Do estilo» com o perfil no Rígido")
    _a_regua(a03, disco, ponte, 4)
    _clicar(a03, ctx, ponte, segundo, "d", a03.DO_ESTILO)
    cru = disco[PERFIL].model_dump(mode="json", exclude_unset=True)
    assert all(a03._a_escolha_e_do_estilo(cru, u, "right") for u in P)
    _a_regua(a03, disco, ponte, 4)


def test_a_decisao_esta_no_registro() -> None:
    import csv

    with (RAIZ / "docs/data/decisoes-de-produto.csv").open(encoding="utf-8") as f:
        linhas = {linha["id"]: linha for linha in csv.DictReader(f)}
    assert DECISAO in linhas
    assert pathlib.Path(__file__).name in linhas[DECISAO]["prova"]
