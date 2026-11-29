"""O clique da tela vence o pedido da extensão na fonte do alto-falante.

O-CLIQUE-DA-TELA-VENCE-O-PEDIDO-DA-EXTENSAO-NA-FONTE-DO-ALTO-FALANTE-01 (29/11/2026).

Medido: com o ``alto_falante.ligar`` da extensão valendo a fonte ``jogo`` num controle, o
``speaker.set {fonte}`` da tela gravava a escolha viva, mas ``_fonte_do_controle`` lê o pedido da
extensão antes da viva: a tela dizia uma fonte e o nó seguia na outra. O volume já cedia à tela
(o tique só escreve o que mudou no pedido).

A cura mora no ``speaker.set``: o gesto da tela solta o pedido da fonte da extensão naquele
controle. O estilo do perfil entra por ``escolher_a_fonte`` do dono do nó, sem passar pelo
``speaker.set``, e segue perdendo para a extensão.

A mesa é a do alto-falante por controle: ``AltoFalanteSubsystem`` e o tato vivo reais, o
backend de papel. O pedido novo da extensão é o que vem depois de soltar.

MORDIDAS: tratar o gesto da tela como estilo (só ``escolher_a_fonte``, sem soltar o pedido)
reprova ``test_a_fonte_da_tela_vale_so_no_controle_clicado`` e
``test_a_tela_vence_nos_dois_sentidos_e_no_radio``; soltar o pedido de todos os controles em
vez do clicado reprova o primeiro, nos vizinhos; pôr o soltar dentro de ``escolher_a_fonte`` do
dono do nó (onde o estilo entra) reprova
``test_o_estilo_do_perfil_segue_perdendo_para_a_extensao``; reescrever a fonte do pedido na volta
do controle reprova ``test_o_controle_que_sai_e_volta_segue_na_fonte_da_tela``.
"""
from __future__ import annotations

import asyncio
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo as tv
from tests.unit import test_o_gatilho_toca_o_tipo_no_lado_dele as mesa_mod
from tests.unit.test_a_porta_pede_o_corpo_o_lado_e_a_fonte import (
    _chave,
    _Cena,
    _com_caixa,
    _pedir,
)

P = mesa_mod.P
JOGO, TUDO = "sfx", "mix"


class _Handlers(IpcHandlersMixin):
    def __init__(self, cena: _Cena) -> None:
        self.controller = cena.mesa.backend  # type: ignore[assignment]
        self.daemon = cena.mesa.daemon  # type: ignore[assignment]


def _tela(cena: _Cena, **params: Any) -> dict[str, Any]:
    return asyncio.run(_Handlers(cena)._handle_speaker_set(params))


def _cena(monkeypatch: pytest.MonkeyPatch) -> _Cena:
    cena = _Cena(monkeypatch, conexoes={u: mesa_mod.CABO for u in P[:3]})
    _com_caixa(monkeypatch, cena, {u: {"volume": 255, "muted": False} for u in P[:3]})
    return cena


def test_a_fonte_da_tela_vale_so_no_controle_clicado(monkeypatch: pytest.MonkeyPatch) -> None:
    """A extensão pede «tudo» no P1, P2 e P3; a tela escolhe «jogo» no P2: o aparelho do P2
    recebe a da tela, e o P1 e o P3 seguem no pedido da extensão, no cabo e no tique seguinte."""
    cena = _cena(monkeypatch)
    alto = cena.mesa.alto
    assert [alto.fonte_escolhida(u) for u in P[:3]] == [JOGO] * 3, "o padrão deixou de ser «jogo»"
    for uniq in P[:3]:
        _pedir(cena, uniq, fonte=tv.FONTE_TUDO)
    assert [alto.fonte_escolhida(u) for u in P[:3]] == [TUDO] * 3
    corpo = _tela(cena, uniq=P[1], fonte=JOGO)
    assert corpo["status"] == "ok" and corpo["fonte"] == JOGO
    esperado = [TUDO, JOGO, TUDO]
    assert [alto.fonte_escolhida(u) for u in P[:3]] == esperado, "a tela não venceu"
    for tempo in (1.0, 2.0):
        cena.fonte.andar(tempo)
        assert [alto.fonte_escolhida(u) for u in P[:3]] == esperado, (
            "o tique devolveu o pedido da extensão por cima da tela")


def test_a_tela_vence_nos_dois_sentidos_e_no_radio(monkeypatch: pytest.MonkeyPatch) -> None:
    """A extensão pede «jogo» e a tela escolhe «tudo» (o contrário do outro teste), num controle
    de cabo e num de rádio com ponte: a tela vence nos dois."""
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO, P[3]: mesa_mod.RADIO_COM_PONTE})
    _com_caixa(monkeypatch, cena, {})
    cena.cede(P[3], False)
    alto = cena.mesa.alto
    for uniq in (P[0], P[3]):
        _pedir(cena, uniq, fonte=tv.FONTE_JOGO)
        assert alto.fonte_escolhida(uniq) == JOGO
        assert _tela(cena, uniq=uniq, fonte=TUDO)["fonte"] == TUDO
        cena.fonte.andar(1.0)
        assert alto.fonte_escolhida(uniq) == TUDO, f"{uniq}: o pedido da extensão voltou"


def test_a_extensao_que_solta_deixa_a_escolha_da_tela(monkeypatch: pytest.MonkeyPatch) -> None:
    """Soltar o pedido não devolve o que era antes da tela: fica o que a tela escolheu."""
    cena = _cena(monkeypatch)
    alto = cena.mesa.alto
    _pedir(cena, P[1], fonte=tv.FONTE_JOGO)
    _tela(cena, uniq=P[1], fonte=TUDO)
    _pedir(cena, P[1])
    assert alto.fonte_escolhida(P[1]) == TUDO
    assert alto._fonte_pedida == {}


@pytest.mark.parametrize("transporte", [mesa_mod.CABO, mesa_mod.RADIO_COM_PONTE],
                         ids=["cabo", "radio"])
def test_o_controle_que_sai_e_volta_segue_na_fonte_da_tela(
    monkeypatch: pytest.MonkeyPatch, transporte: object,
) -> None:
    """O P2 sai e volta com o pedido da extensão vivo: a fonte que a tela escolheu fica (a volta
    não é pedido novo), o volume do pedido volta a valer nele e o P1 segue no pedido."""
    cena = _Cena(monkeypatch, conexoes={P[0]: mesa_mod.CABO, P[1]: transporte})
    cena.cede(P[1], False)
    caixa, _ = _com_caixa(monkeypatch, cena, {
        P[0]: {"volume": 200, "muted": False}, P[1]: {"volume": 180, "muted": False}})
    for uniq in P[:2]:
        _pedir(cena, uniq, ate_ms=10000, fonte=tv.FONTE_JOGO, volume=0.2)
    _tela(cena, uniq=P[1], fonte=TUDO)
    jogadores = cena.mesa.daemon._coop_manager._players
    jogador = jogadores.pop(P[1])
    caixa.fora.add(_chave(P[1]))
    cena.fonte.andar(1.0)
    jogadores[P[1]] = jogador
    caixa.fora.discard(_chave(P[1]))
    caixa.poe(P[1], {"volume": 255, "muted": False})
    cena.fonte.andar(2.0)
    alto = cena.mesa.alto
    assert [alto.fonte_escolhida(u) for u in P[:2]] == [JOGO, TUDO], (
        "a volta do controle devolveu o pedido da extensão por cima da tela")
    assert [caixa.de(u)["volume"] for u in P[:2]] == [51, 51], "o volume do pedido não voltou"


def test_um_pedido_novo_da_extensao_volta_a_valer(monkeypatch: pytest.MonkeyPatch) -> None:
    """Depois de soltar, o pedido novo da extensão vale de novo por cima da tela."""
    cena = _cena(monkeypatch)
    alto = cena.mesa.alto
    _pedir(cena, P[1], fonte=tv.FONTE_JOGO)
    _tela(cena, uniq=P[1], fonte=TUDO)
    _pedir(cena, P[1])
    _pedir(cena, P[1], fonte=tv.FONTE_JOGO)
    assert alto.fonte_escolhida(P[1]) == JOGO, "o pedido novo não valeu"


def test_o_estilo_do_perfil_segue_perdendo_para_a_extensao(monkeypatch: pytest.MonkeyPatch) -> None:
    """O perfil entra pelo dono do nó (``escolher_a_fonte``), não pelo ``speaker.set``: o pedido da
    extensão segue valendo por cima dele."""
    cena = _cena(monkeypatch)
    alto = cena.mesa.alto
    _pedir(cena, P[1], fonte=tv.FONTE_JOGO)
    assert alto.escolher_a_fonte(P[1], TUDO)
    assert alto.fonte_escolhida(P[1]) == JOGO


def test_o_volume_da_tela_segue_vencendo(monkeypatch: pytest.MonkeyPatch) -> None:
    """A regra que o volume já cumpria continua: o volume da tela no meio do pedido fica."""
    cena = _cena(monkeypatch)
    _pedir(cena, P[1], fonte=tv.FONTE_JOGO, volume=0.2)
    assert _tela(cena, uniq=P[1], volume=130)["status"] == "ok"
    cena.fonte.andar(1.0)
    _pedir(cena, P[1])
    assert cena.mesa.backend.speaker_state_for(P[1])["volume"] == 130


def test_a_tela_sem_o_subsystem_nao_quebra(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sem o dono do nó de pé, o pedido responde sem controle e nada levanta."""
    cena = _cena(monkeypatch)
    cena.mesa.daemon._alto_falante_subsystem = None
    assert _tela(cena, uniq=P[1], fonte=TUDO)["status"] == "sem_controle"


def test_o_dono_do_no_sem_o_pedido_da_extensao_ainda_recebe_a_escolha(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Um dono do nó antigo, sem ``pedir_a_fonte``, segue entregando a escolha da tela."""
    escolhas: list[tuple[str, str]] = []

    class _Antigo:
        def escolher_a_fonte(self, uniq: str, fonte: str) -> bool:
            escolhas.append((uniq, fonte))
            return True

        def fonte_escolhida(self, uniq: str) -> str:
            return escolhas[-1][1]

    cena = _cena(monkeypatch)
    cena.mesa.daemon._alto_falante_subsystem = _Antigo()
    corpo = _tela(cena, uniq=P[1], fonte=TUDO)
    assert corpo["status"] == "ok" and corpo["fonte"] == TUDO and escolhas == [(P[1], TUDO)]
