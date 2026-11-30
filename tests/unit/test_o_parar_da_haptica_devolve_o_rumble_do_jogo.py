"""O-PARAR-DO-TESTE-DA-HAPTICA-NAO-CALA-O-RUMBLE-DO-JOGO-NA-HAPTICA-FINA-01.

O rumble do jogo que vai como áudio e o teste do botão «Háptica» usam o MESMO tocador do aparelho,
que tem um nível só. O «Parar» (e o teste sem rebate) cala só o que o teste pôs, o laço da forma e o
par de reserva, e o jogo, que não reenvia o pedido que não mudou, segue vibrando.

MORDIDA: devolva ``self.levar_o_rumble(chave, 0, 0)`` incondicional ao fim de
``AltoFalanteSubsystem._soltar_o_teste_da_haptica`` (no lugar de ``_tirar_o_par_do_teste``), e os
testes do laço reprovam; devolva o par de reserva por ``levar_o_rumble`` (no lugar de
``_levar_ao_tocador(..., do_jogo=False)``), e os testes do par reprovam.
"""

from __future__ import annotations

import time
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon.subsystems import alto_falante as af_sub
from hefesto_dualsense4unix.daemon.subsystems import tato_vivo
from hefesto_dualsense4unix.daemon.subsystems.rumble import TETO_DO_RUMBLE_FIXADO_S
from hefesto_dualsense4unix.integrations.uhid_gamepad import UhidDualSense
from hefesto_dualsense4unix.profiles import formas_de_haptica as formas
from tests.unit.test_a_aba_vibracao_tem_o_sensor_haptico_e_dois_testes import (
    _sem_teste_ligado,  # noqa: F401
    com_toque,  # noqa: F401
)
from tests.unit.test_a_haptica_chega_a_quem_entra_depois import mesa  # noqa: F401
from tests.unit.test_no_modo_xbox_a_haptica_fina import (
    _QUATRO,
    _no_cabo_os_quatro,
    _no_radio_os_quatro,
    _Mundo,
    mundo,  # noqa: F401
)

_JOGO = (100, 200)


def _escolher(monkeypatch: pytest.MonkeyPatch, por_controle: dict[str, str]) -> None:
    vista = {"controllers": {u: {"rumble": {"efeito_haptico": e}} for u, e in por_controle.items()}}
    monkeypatch.setattr(tato_vivo, "_VISTA_LIDA", ("prova", vista))


def _a_mesa(m: _Mundo, transporte: str) -> list[Any]:
    controles = _no_cabo_os_quatro(m) if transporte == "cabo" else _no_radio_os_quatro(m)
    m.mesa.volta(*controles)
    return controles


def _jogo_vibrando(m: _Mundo, controles: list[Any], uniq: str) -> tuple[int, int]:
    """O jogo pede o rumble ao pad Xbox de ``uniq``; devolve o nível que o tocador toca."""
    m.rumble(uniq, *_JOGO)
    m.mesa.volta(*controles)
    nivel = m.tocador(uniq).nivel
    assert any(nivel), "o rumble do jogo não chegou ao tocador: a prova não mede nada"
    assert uniq in m.sub._rumble_vivo
    return nivel


def _zeros_depois(m: _Mundo, uniq: str, desde: int) -> list[tuple[int, int, str, str]]:
    return [p for p in m.tocador(uniq).pedidos[desde:] if p[:2] == (0, 0)]


@pytest.mark.parametrize("transporte", ["cabo", "radio"])
@pytest.mark.parametrize("uniq", _QUATRO)
def test_o_parar_do_laco_deixa_o_rumble_do_jogo_onde_estava(
    com_toque: _Mundo, uniq: str, transporte: str  # noqa: F811
) -> None:
    """A forma em laço não põe par nenhum: o «Parar» solta o laço e não escreve no nível do jogo."""
    controles = _a_mesa(com_toque, transporte)
    nivel_do_jogo = _jogo_vibrando(com_toque, controles, uniq)
    tocador = com_toque.tocador(uniq)
    antes = len(tocador.pedidos)
    reaplicar = com_toque.sub._rumble_vivo[uniq][0]

    resposta = com_toque.sub.testar_a_haptica(uniq, True)
    assert resposta["status"] == "ok" and "par" not in resposta
    assert tocador.tocando_em_laco and tocador.nivel == nivel_do_jogo
    com_toque.sub.testar_a_haptica(uniq, False)

    assert not tocador.tocando_em_laco, "o Parar não soltou o laço"
    assert tocador.nivel == nivel_do_jogo, "o Parar calou o rumble do jogo"
    assert _zeros_depois(com_toque, uniq, antes) == []
    assert com_toque.sub._rumble_vivo[uniq][0] is reaplicar, "o Parar apagou o pedido do jogo"
    assert dict(com_toque.sub._teste_da_haptica) == {}


@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_o_parar_de_um_controle_nao_cala_o_rumble_dos_outros(
    com_toque: _Mundo, transporte: str  # noqa: F811
) -> None:
    """Quatro jogadores vibrando e dois testando: soltar o teste de P1 não mexe em P2, P3, P4."""
    controles = _a_mesa(com_toque, transporte)
    niveis = {u: _jogo_vibrando(com_toque, controles, u) for u in _QUATRO}
    com_toque.sub.testar_a_haptica(_QUATRO[0], True)
    com_toque.sub.testar_a_haptica(_QUATRO[1], True)
    com_toque.sub.testar_a_haptica(_QUATRO[0], False)
    for uniq, nivel in niveis.items():
        assert com_toque.tocador(uniq).nivel == nivel, uniq
    assert com_toque.tocador(_QUATRO[1]).tocando_em_laco, "o Parar de um soltou o laço do outro"


@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_o_teste_sem_rebate_solta_sem_calar_o_rumble_do_jogo(
    com_toque: _Mundo, transporte: str  # noqa: F811
) -> None:
    """A janela que parou de rebater: a soltura do teto é a mesma do «Parar»."""
    uniq = _QUATRO[1]
    controles = _a_mesa(com_toque, transporte)
    nivel_do_jogo = _jogo_vibrando(com_toque, controles, uniq)
    tocador = com_toque.tocador(uniq)
    antes = len(tocador.pedidos)
    com_toque.sub.testar_a_haptica(uniq, True)
    com_toque.sub._teste_da_haptica = {uniq: time.monotonic() - TETO_DO_RUMBLE_FIXADO_S - 1}

    com_toque.sub._conferir_o_teste_da_haptica()

    assert dict(com_toque.sub._teste_da_haptica) == {}, "o teste sem rebate não foi solto"
    assert not tocador.tocando_em_laco
    assert tocador.nivel == nivel_do_jogo, "a soltura do teto calou o rumble do jogo"
    assert _zeros_depois(com_toque, uniq, antes) == []


def _sem_fatia_para_a_guarda(
    m: _Mundo, monkeypatch: pytest.MonkeyPatch, uniq: str
) -> list[Any]:
    controles = _a_mesa(m, "radio")
    _escolher(monkeypatch, {uniq: formas.GUARDA})
    m.sub._esperando_vaga = [(uniq, "haptica")]
    return controles


def test_o_par_de_reserva_nao_troca_o_pedido_do_jogo_e_o_parar_o_devolve(
    com_toque: _Mundo, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """O rádio sem fatia livre toca o par; o «Parar» devolve o nível do jogo, não o zero."""
    uniq = _QUATRO[2]
    controles = _a_mesa(com_toque, "radio")
    nivel_do_jogo = _jogo_vibrando(com_toque, controles, uniq)
    reaplicar = com_toque.sub._rumble_vivo[uniq][0]
    _escolher(monkeypatch, {uniq: formas.GUARDA})
    com_toque.sub._esperando_vaga = [(uniq, "haptica")]
    tocador = com_toque.tocador(uniq)

    resposta = com_toque.sub.testar_a_haptica(uniq, True)
    assert resposta["par"] == list(af_sub.PAR_DO_TESTE_DA_HAPTICA)
    assert tocador.nivel == af_sub.PAR_DO_TESTE_DA_HAPTICA
    assert com_toque.sub._rumble_vivo[uniq][0] is reaplicar, "o par trocou o pedido do jogo"

    com_toque.sub.testar_a_haptica(uniq, False)
    assert tocador.nivel == nivel_do_jogo, "o Parar do par de reserva calou o jogo"
    assert com_toque.sub._teste_no_par == frozenset()
    assert uniq in com_toque.sub._rumble_vivo


def test_a_forma_que_volta_a_tocar_tira_o_par_e_devolve_o_nivel_do_jogo(
    com_toque: _Mundo, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """Com a fatia de volta a forma toca, o par de reserva sai e o jogo volta, sem zero no meio."""
    uniq = _QUATRO[2]
    controles = _a_mesa(com_toque, "radio")
    nivel_do_jogo = _jogo_vibrando(com_toque, controles, uniq)
    _escolher(monkeypatch, {uniq: formas.GUARDA})
    com_toque.sub._esperando_vaga = [(uniq, "haptica")]
    tocador = com_toque.tocador(uniq)
    com_toque.sub.testar_a_haptica(uniq, True)
    assert tocador.nivel == af_sub.PAR_DO_TESTE_DA_HAPTICA
    antes = len(tocador.pedidos)

    com_toque.sub._esperando_vaga = []
    resposta = com_toque.sub.testar_a_haptica(uniq, True)

    assert "par" not in resposta and tocador.tocando_em_laco
    assert tocador.nivel == nivel_do_jogo, "o par do rebate anterior ficou por baixo da forma"
    assert _zeros_depois(com_toque, uniq, antes) == []
    com_toque.sub.testar_a_haptica(uniq, False)
    assert tocador.nivel == nivel_do_jogo


def test_o_par_de_reserva_com_o_jogo_calado_cala_o_tocador_como_antes(
    com_toque: _Mundo, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """Sem rumble do jogo vivo, a soltura segue como era: o nível do tocador vai a zero."""
    uniq = _QUATRO[3]
    _sem_fatia_para_a_guarda(com_toque, monkeypatch, uniq)
    resposta = com_toque.sub.testar_a_haptica(uniq, True)
    assert resposta["par"] == list(af_sub.PAR_DO_TESTE_DA_HAPTICA)
    assert uniq not in com_toque.sub._rumble_vivo, "o par do teste virou rumble do jogo"
    tocador = com_toque.tocador(uniq)
    assert tocador.nivel == af_sub.PAR_DO_TESTE_DA_HAPTICA
    com_toque.sub.testar_a_haptica(uniq, False)
    assert tocador.nivel == (0, 0)
    assert com_toque.sub._teste_no_par == frozenset()


def test_o_pedido_do_jogo_sem_reaplicar_so_perde_o_par_e_fica_registrado(
    com_toque: _Mundo, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """Sem ``reaplicar`` não há como devolver o pedido: o par cala e o registro do jogo fica."""
    uniq = _QUATRO[0]
    controles = _a_mesa(com_toque, "radio")
    com_toque.sub.levar_o_rumble(uniq, *_JOGO, vivo=True)
    com_toque.mesa.volta(*controles)
    assert uniq in com_toque.sub._rumble_vivo
    _escolher(monkeypatch, {uniq: formas.GUARDA})
    com_toque.sub._esperando_vaga = [(uniq, "haptica")]
    tocador = com_toque.tocador(uniq)
    com_toque.sub.testar_a_haptica(uniq, True)
    assert tocador.nivel == af_sub.PAR_DO_TESTE_DA_HAPTICA

    com_toque.sub.testar_a_haptica(uniq, False)

    assert tocador.nivel == (0, 0)
    assert uniq in com_toque.sub._rumble_vivo, "o Parar esqueceu o rumble do jogo"


def test_o_reaplicar_que_levanta_nao_derruba_o_parar(
    com_toque: _Mundo, monkeypatch: pytest.MonkeyPatch  # noqa: F811
) -> None:
    """O pedido do jogo que falha ao voltar não deixa o teste preso na lista."""
    uniq = _QUATRO[2]
    controles = _a_mesa(com_toque, "radio")
    _jogo_vibrando(com_toque, controles, uniq)
    _escolher(monkeypatch, {uniq: formas.GUARDA})
    com_toque.sub._esperando_vaga = [(uniq, "haptica")]
    com_toque.sub.testar_a_haptica(uniq, True)

    def _quebra() -> None:
        raise RuntimeError("o pedido do jogo caiu")

    _antes, retrato = com_toque.sub._rumble_vivo[uniq]
    com_toque.sub._rumble_vivo = {**com_toque.sub._rumble_vivo, uniq: (_quebra, retrato)}
    resposta = com_toque.sub.testar_a_haptica(uniq, False)

    assert resposta["status"] == "ok" and resposta["ligado"] is False
    assert dict(com_toque.sub._teste_da_haptica) == {}
    assert com_toque.sub._teste_no_par == frozenset()
    assert com_toque.tocador(uniq).nivel == (0, 0), "o par do teste ficou preso no tocador"


@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_o_parar_com_o_pad_dualsense_deixa_o_rumble_do_jogo_onde_estava(
    com_toque: _Mundo, transporte: str  # noqa: F811
) -> None:
    """O pad ``uhid`` com o caminho da háptica de pé converte como o Xbox: o «Parar» o deixa."""
    uniq = _QUATRO[3]
    controles = _a_mesa(com_toque, transporte)
    _jogo_vibrando(com_toque, controles, uniq)
    assert com_toque.backend.do(uniq)[-1] == (0, 0), "o caminho da háptica não abriu"
    com_toque.rumble(uniq, 90, 90, vpad=UhidDualSense(player=4))
    tocador = com_toque.tocador(uniq)
    assert tocador.nivel == (90, 90), "o pad uhid não converteu: a prova não mede nada"
    reaplicar = com_toque.sub._rumble_vivo[uniq][0]

    com_toque.sub.testar_a_haptica(uniq, True)
    assert tocador.tocando_em_laco
    com_toque.sub.testar_a_haptica(uniq, False)

    assert tocador.nivel == (90, 90), "o Parar calou o rumble do pad DualSense"
    assert com_toque.sub._rumble_vivo[uniq][0] is reaplicar
