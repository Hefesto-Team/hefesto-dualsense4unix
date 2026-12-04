"""A linha da força no automático conta só quem escolheu força própria.

Sprint A-LINHA-DA-FORCA-NO-AUTOMATICO-CONTA-SO-QUEM-ESCOLHEU-FORCA-PROPRIA-01. Com a força do
perfil em «Automático», o produto pula só a peça que escreveu ``policy`` no bloco ``rumble``
(``profiles.manager.peca_com_forca_propria``); a linha da aba 05 conta pelo mesmo predicado, e
a barra de um motor, a háptica ou o efeito háptico da peça não a acendem.
"""
from __future__ import annotations

from typing import Any

import pytest
import structlog

from hefesto_dualsense4unix.interface.pacotes import a05_vibracao as a05
from hefesto_dualsense4unix.profiles.manager import (
    _controllers_to_rumble_scales,
    peca_com_forca_propria,
)
from hefesto_dualsense4unix.profiles.schema import ControllerOverrides, RumbleConfig

UNIQ = "aa:bb:cc:00:00:01"
CHAVE = "aabbcc000001"
MESA = [{"pref": "p1", "uniq": UNIQ}]
SO_O_MOTOR = {"motor_forte_pct": 40}
SO_A_HAPTICA = {"haptica": 70, "efeito_haptico": "impacto"}
COM_FORCA = {"policy": "max"}


def _perfil(rumble_da_peca: dict[str, Any]) -> dict[str, Any]:
    return {"rumble": {"policy": "auto"}, "controllers": {CHAVE: {"rumble": rumble_da_peca}}}


def _puladas(rumble_da_peca: dict[str, Any]) -> list[str]:
    controles = {CHAVE: ControllerOverrides.model_validate({"rumble": rumble_da_peca})}
    with structlog.testing.capture_logs() as registros:
        _controllers_to_rumble_scales(controles, RumbleConfig(policy="auto"))
    return [r["uniq"] for r in registros
            if r.get("event") == "escala_de_vibracao_pulada_base_movel"]


@pytest.mark.parametrize("da_peca", [SO_O_MOTOR, SO_A_HAPTICA], ids=["motor", "haptica"])
def test_a_peca_sem_forca_propria_nao_acende_a_linha(da_peca: dict[str, Any]) -> None:
    """Mordida: devolva a conta ``isinstance(dele.get("rumble"), dict)`` na aba."""
    assert a05._ressalva_da_mesa(_perfil(da_peca), MESA) == ""
    assert _puladas(da_peca) == []


def test_a_peca_com_forca_propria_acende_a_linha_e_o_produto_a_pula() -> None:
    frase = a05._ressalva_da_mesa(_perfil({**SO_O_MOTOR, **COM_FORCA}), MESA)
    assert "1 controle" in frase, frase
    assert _puladas({**SO_O_MOTOR, **COM_FORCA}) == [CHAVE]


@pytest.mark.parametrize("da_peca", [SO_O_MOTOR, SO_A_HAPTICA, COM_FORCA,
                                     {"policy": "custom", "custom_mult": 0.5}, {}])
def test_a_aba_e_o_produto_leem_o_mesmo_predicado(da_peca: dict[str, Any]) -> None:
    """O dicionário cru e o bloco carregado dão a mesma resposta, a mesma da linha e do produto."""
    carregado = ControllerOverrides.model_validate({"rumble": da_peca}).rumble
    assert peca_com_forca_propria(da_peca) == peca_com_forca_propria(carregado)
    acende = bool(a05._ressalva_da_mesa(_perfil(da_peca), MESA))
    assert acende == peca_com_forca_propria(da_peca) == bool(_puladas(da_peca))


def test_a_mesa_de_quatro_conta_so_quem_escolheu_forca_nas_duas_grafias() -> None:
    """P1 a P4 no cabo e no rádio: conta a força própria da mesa, e o produto pula as mesmas."""
    mesa = [{"pref": f"p{n}", "uniq": f"aa:bb:cc:00:00:0{n}"} for n in range(1, 5)]
    da_peca = {"aabbcc000001": SO_O_MOTOR, "aa:bb:cc:00:00:02": COM_FORCA,
               "aabbcc000003": {**SO_A_HAPTICA, "policy": "custom", "custom_mult": 0.5},
               "aabbcc000009": COM_FORCA}
    perfil = {"rumble": {"policy": "auto"},
              "controllers": {k: {"rumble": v} for k, v in da_peca.items()}}
    assert "de 2 controle(s)" in a05._ressalva_da_mesa(perfil, mesa)
    controles = {k.replace(":", ""): ControllerOverrides.model_validate({"rumble": v})
                 for k, v in da_peca.items()}
    with structlog.testing.capture_logs() as registros:
        _controllers_to_rumble_scales(controles, RumbleConfig(policy="auto"))
    assert sorted(r["uniq"] for r in registros
                  if r.get("event") == "escala_de_vibracao_pulada_base_movel") == [
        "aabbcc000002", "aabbcc000003", "aabbcc000009"]
