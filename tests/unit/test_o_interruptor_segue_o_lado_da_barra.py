"""O interruptor da Jogar segue o lado de cada botão da barra (desenho de 01/12/2026).

Ligado: Sony DualSense, Xbox e Navegação; Desligado: Nativo, Steam Input e Nintendo Pro. A
Navegação acende o «Ligado» e o Nintendo Pro o «Desligado», na tela e na bandeja (o mesmo
`painel.hefesto_ligado`). O clique na posição já acesa mantém o botão aceso; o «Ligado»
vindo do Nintendo Pro acende o Sony DualSense (`painel.plano_do_interruptor`). O modo vale para
os quatro jogadores, no cabo e no rádio: a mesa não entra na conta.
"""
from __future__ import annotations

import pathlib
import sys
from typing import Any

import pytest

RAIZ = pathlib.Path(__file__).resolve().parents[2]
for _caminho in (str(RAIZ / "src"), str(RAIZ / "src/hefesto_dualsense4unix/interface")):
    if _caminho not in sys.path:
        sys.path.insert(0, _caminho)

from hefesto_dualsense4unix.app.actions.jogar import painel
from hefesto_dualsense4unix.app.actions.mode_transition import (
    MODE_DESKTOP,
    MODE_GAMEPAD,
    MODE_NATIVE,
)
from pacotes import Contexto
from pacotes import a01_jogar as aba


def _estado(native: bool, enabled: bool, caminho: str, flavor: str) -> dict[str, Any]:
    return {
        "connected": True,
        "native_mode": native,
        "gamepad_emulation": {"enabled": enabled, "caminho": caminho, "flavor": flavor,
                              "wrapper_used": None, "mascara_divergente": None},
        "paused": False,
        "controllers": [{"uniq": f"aa:bb:cc:00:00:0{n}", "connected": True, "player_slot": n}
                        for n in (1, 2, 3, 4)],
    }


DUALSENSE = _estado(False, True, "dualsense", "dualsense")
XBOX = _estado(False, True, "xbox", "xbox")
NINTENDO = _estado(False, True, "dualsense", "nintendo")
NAVEGACAO = _estado(False, False, "dualsense", "dualsense")
NATIVO = _estado(True, False, "xbox", "xbox")
NATIVO_DEPOIS_DO_NINTENDO = _estado(True, False, "dualsense", "nintendo")


def test_os_estados_de_mentira_sao_os_modos_que_dizem_ser() -> None:
    assert painel.modo_unico_vivo(NINTENDO) == "nintendo"
    assert painel.modo_unico_vivo(XBOX) == "xbox"
    assert painel.modo_vivo(NAVEGACAO) == MODE_DESKTOP
    assert painel.modo_vivo(NATIVO) == MODE_NATIVE


@pytest.mark.parametrize(("estado", "posicao", "aceso"), [
    (DUALSENSE, "ligado", "dualsense"),
    (XBOX, "ligado", "xbox"),
    (NAVEGACAO, "ligado", "navegacao"),
    (NINTENDO, "desligado", "nintendo"),
    (NATIVO, "desligado", aba.CHIP_DO_NATIVO),
], ids=["dualsense", "xbox", "navegacao", "nintendo", "nativo"])
def test_cada_botao_acende_a_posicao_do_lado_dele(estado: dict[str, Any], posicao: str,
                                                  aceso: str) -> None:
    tela = aba._estado_da_tela(estado)
    assert (tela["hef-posicao"], tela["modo-aceso"]) == (posicao, aceso)
    assert painel.hefesto_ligado(estado) is (posicao == "ligado")


def test_o_lado_dos_botoes_e_o_da_barra() -> None:
    assert set(aba.CHIPS_DO_DESLIGADO) == {aba.CHIP_DO_NATIVO, aba.CHIP_DO_STEAM_INPUT, "nintendo"}
    assert {"nintendo"} == painel.NO_DESLIGADO


@pytest.mark.parametrize(("ligado", "estado", "esperado"), [
    (True, NINTENDO, painel.plano_do_modo(MODE_GAMEPAD, caminho="dualsense")),
    (True, NATIVO_DEPOIS_DO_NINTENDO, painel.plano_do_modo(MODE_GAMEPAD, caminho="dualsense")),
    (True, NAVEGACAO, painel.plano_do_modo(MODE_DESKTOP)),
    (True, NATIVO, painel.plano_do_modo(MODE_GAMEPAD)),
    (True, XBOX, painel.plano_do_modo(MODE_GAMEPAD)),
    (False, NINTENDO, painel.plano_do_modo(MODE_GAMEPAD, "nintendo")),
    (False, DUALSENSE, painel.plano_do_modo(MODE_NATIVE)),
    (False, NAVEGACAO, painel.plano_do_modo(MODE_NATIVE)),
    (True, None, painel.plano_do_modo(MODE_GAMEPAD)),
    (False, None, painel.plano_do_modo(MODE_NATIVE)),
], ids=["ligado-do-nintendo", "ligado-do-nativo-depois-do-nintendo", "ligado-na-navegacao",
        "ligado-do-nativo", "ligado-no-xbox", "desligado-no-nintendo", "desligado-do-dualsense",
        "desligado-da-navegacao", "ligado-sem-leitura", "desligado-sem-leitura"])
def test_o_plano_do_interruptor(ligado: bool, estado: dict[str, Any] | None,
                                esperado: list[Any]) -> None:
    assert painel.plano_do_interruptor(ligado, estado) == esperado


@pytest.mark.parametrize(("modo", "estado"), [
    (MODE_GAMEPAD, NINTENDO), (MODE_GAMEPAD, NAVEGACAO), (MODE_NATIVE, NINTENDO),
    (MODE_NATIVE, DUALSENSE),
])
def test_o_clique_na_jogar_despacha_o_plano_do_interruptor(monkeypatch: pytest.MonkeyPatch,
                                                            modo: str,
                                                            estado: dict[str, Any]) -> None:
    planos: list[Any] = []
    monkeypatch.setattr(aba, "_aplicar", lambda _p, plano: planos.append(plano) or True)
    monkeypatch.setattr(aba, "_lembrar", lambda *a, **k: None)
    ctx = Contexto(state=estado, mesa=[], conectados=[], estados={})
    aba._hefesto_o_modo(ctx, {"modo": modo, "texto": "X"}, object())
    assert planos == [painel.plano_do_interruptor(modo in painel.MODOS_LIGADOS, estado)]
