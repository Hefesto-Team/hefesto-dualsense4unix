"""O-PARAR-DO-JOGO-ANTES-DA-HAPTICA-FINA-NAO-VOLTA-01.

O jogo vibra pelo pad ``uhid`` enquanto a háptica fina ainda não tem tocador: o motor vai pelo
report e o pedido fica guardado (``_rumble_vivo``) para a volta reaplicá-lo. Quando o jogo manda
o «parar», o pedido guardado tem de sair, com ou sem tocador. Medido em 09/12/2026 no
Minecraft Dungeons II: o «parar» chegou sem tocador, o pedido ficou, o caminho do áudio subiu
depois e a volta reaplicou o rumble que o jogo já tinha parado, num tom contínuo.

MORDIDA: em ``AltoFalanteSubsystem._levar_ao_tocador``, tire o ``_esquecer_o_rumble`` da volta
antecipada (sem tocador, par zero, sem ``vivo``), e os testes reprovam.
"""

from __future__ import annotations

import pytest

from hefesto_dualsense4unix.integrations.uhid_gamepad import UhidDualSense
from tests.unit.test_a_haptica_chega_a_quem_entra_depois import mesa  # noqa: F401
from tests.unit.test_no_modo_xbox_a_haptica_fina import (
    _QUATRO,
    _no_cabo_os_quatro,
    _no_radio_os_quatro,
    _Mundo,
    _Tocador,
    mundo,  # noqa: F401
)


def _a_mesa(m: _Mundo, transporte: str) -> None:
    montar = _no_cabo_os_quatro if transporte == "cabo" else _no_radio_os_quatro
    m.mesa.volta(*montar(m))


@pytest.mark.parametrize("transporte", ["cabo", "radio"])
@pytest.mark.parametrize("uniq", _QUATRO)
def test_o_parar_sem_tocador_esquece_o_pedido_do_jogo(
    mundo: _Mundo, uniq: str, transporte: str  # noqa: F811
) -> None:
    _a_mesa(mundo, transporte)
    pad = UhidDualSense(player=_QUATRO.index(uniq) + 1)
    assert mundo.rumble(uniq, 60, 0, vpad=pad) == (60, 0)
    assert _Tocador.criados == {}, "a háptica fina já tinha tocador: a prova não mede nada"
    assert uniq in mundo.sub._rumble_vivo, "o pedido não foi guardado: a prova não mede nada"

    mundo.rumble(uniq, 0, 0, vpad=pad)

    assert uniq not in mundo.sub._rumble_vivo, "o «parar» do jogo deixou o pedido guardado"


@pytest.mark.parametrize("transporte", ["cabo", "radio"])
def test_o_caminho_que_sobe_depois_do_parar_nao_reaplica_o_rumble_velho(
    mundo: _Mundo, monkeypatch: pytest.MonkeyPatch, transporte: str  # noqa: F811
) -> None:
    uniq = _QUATRO[0]
    _a_mesa(mundo, transporte)
    pad = UhidDualSense(player=1)
    mundo.rumble(uniq, 60, 0, vpad=pad)
    mundo.rumble(uniq, 0, 0, vpad=pad)
    escritas = len(mundo.backend.do(uniq))

    monkeypatch.setattr(
        type(mundo.sub), "_retrato_do_rumble", lambda _self, _chave: ("subiu", True, True, True)
    )
    mundo.sub._conferir_o_rumble()

    assert mundo.backend.do(uniq)[escritas:] == [], "a volta reaplicou o rumble que o jogo parou"
    assert all(not any(t.nivel) for t in _Tocador.criados.values())
