"""Os meus toques saíram do produto inteiro — D-3011-MEUS-TOQUES-SAI-DO-PRODUTO.

O perfil gravado antes da saída, que ainda traz a seção ``meus_toques`` (do perfil e da peça),
carrega calado e não a devolve ao arquivo; o pedido do jogo chega aos motores como sempre; nenhuma
página, método de IPC, gesto nem módulo da função sobrou.

MORDIDAS: tire o validador `_a_secao_dos_meus_toques_saiu_e_se_ignora` do `Profile` (ou da peça) e
a carga do perfil antigo reprova; devolva `toques` ao evento `jogo.vibracao` e o evento reprova;
devolva o módulo, o método de IPC ou o gesto e a régua de ausência reprova.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from hefesto_dualsense4unix.core.events import EventBus, EventTopic
from hefesto_dualsense4unix.daemon.subsystems import gamepad as gp
from hefesto_dualsense4unix.interface.pacotes import camada
from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.schema import ControllerRumbleOverride, Profile
from tests.unit.test_a_forca_da_vibracao_de_cada_controle_sai_de_um_funil_so import UNIQS, _Mesa

RAIZ = Path(__file__).resolve().parents[2]
SRC = RAIZ / "src" / "hefesto_dualsense4unix"
P1 = UNIQS[0]
NOME = "Jogo Fictício T"
PECA = "aabbcc000001"

SECAO_ANTIGA = {
    "modo": "jogo_e_meus_toques", "mistura": "somar", "forca": 55, "analogicos": "posicao",
    "botoes": False, "touchpad": {"leitura": "pelos_lados"},
}


def _antigo(**extra: Any) -> dict[str, Any]:
    return {"name": NOME, "match": {"type": "any"}, **extra}


def test_o_perfil_antigo_com_a_secao_carrega_calado_e_nao_a_devolve() -> None:
    """D-3011-MEUS-TOQUES-SAI-DO-PRODUTO: a chave antiga carrega calada e não volta ao arquivo."""
    perfil = Profile.model_validate(_antigo(meus_toques=SECAO_ANTIGA))
    assert "meus_toques" not in Profile.model_fields
    assert "meus_toques" not in perfil.model_dump()
    assert "meus_toques" not in json.dumps(perfil.model_dump(mode="json"))


def test_a_peca_do_perfil_antigo_com_a_secao_carrega_calada() -> None:
    perfil = Profile.model_validate(_antigo(controllers={
        PECA: {"rumble": {"policy": "max", "meus_toques": SECAO_ANTIGA}}}))
    assert perfil.controllers is not None
    peca = perfil.controllers[PECA]
    assert peca.rumble is not None and peca.rumble.policy == "max"
    assert "meus_toques" not in ControllerRumbleOverride.model_fields
    assert "meus_toques" not in json.dumps(perfil.model_dump(mode="json"))


def test_a_peca_so_com_a_secao_antiga_vira_um_rumble_vazio() -> None:
    perfil = Profile.model_validate(_antigo(controllers={
        PECA: {"rumble": {"meus_toques": SECAO_ANTIGA}}}))
    assert perfil.controllers is not None
    assert perfil.controllers[PECA].rumble.model_dump(exclude_none=True) == {}


def test_a_chave_desconhecida_de_verdade_segue_recusada() -> None:
    with pytest.raises(ValidationError):
        Profile.model_validate(_antigo(meus_toque={"modo": "so_o_jogo"}))
    with pytest.raises(ValidationError):
        Profile.model_validate(_antigo(controllers={PECA: {"rumble": {"toques": {}}}}))


def test_o_arquivo_antigo_no_disco_carrega_e_a_proxima_gravacao_o_limpa() -> None:
    loader.save_profile(Profile.model_validate(_antigo()), origem="régua")
    caminho = loader.arquivo_do_perfil(NOME)
    cru = json.loads(caminho.read_text(encoding="utf-8"))
    caminho.write_text(json.dumps({**cru, "meus_toques": SECAO_ANTIGA}), encoding="utf-8")

    lido = loader.load_profile(NOME)
    assert lido.name == NOME

    loader.save_profile(lido, origem="régua")
    assert "meus_toques" not in json.loads(caminho.read_text(encoding="utf-8"))


def test_o_pedido_do_jogo_chega_aos_motores_como_sempre_e_o_evento_nao_traz_toques(
    tmp_path: Path,
) -> None:
    mesa = _Mesa(tmp_path)
    bus = EventBus()
    mesa.daemon.bus = bus
    fila = bus.subscribe(EventTopic.JOGO_VIBRACAO)

    par = gp.apply_game_rumble(mesa.daemon, 200, 120, target_uniq=P1)

    assert par == (200, 120) and mesa.handles[0].par() == (200, 120)
    evento = fila.get_nowait()
    assert evento["jogo"] == [120, 200] and evento["efetivo"] == [200, 120]
    assert set(evento) == {"uniq", "jogador", "pedido", "efetivo", "jogo", "t"}


def test_nada_da_funcao_sobrou_no_codigo_no_ipc_nem_nas_camadas() -> None:
    assert not (SRC / "daemon" / "subsystems" / "meus_toques.py").exists()
    sobras = [
        str(arquivo.relative_to(RAIZ)) for arquivo in sorted(SRC.rglob("*.py"))
        if any(marca in arquivo.read_text(encoding="utf-8")
               for marca in ("subsystems.meus_toques", "perfil.meus_toques.set",
                             "_handle_perfil_meus_toques_set", "perfil_meus_toques_set_detalhado",
                             "ProfileMeusToques", "_meus_toques", "MeusToques"))
        and arquivo.name != "schema.py"
    ]
    assert sobras == [], f"a função dos meus toques ainda aparece em {sobras}"
    assert not [(p, g) for p, g in camada.CAMADA if g.startswith("meus-toques")]


def test_as_paginas_da_05_nao_tem_linha_nem_janela_nem_ancora_dos_meus_toques() -> None:
    for pagina in (RAIZ / "mockup" / "05-vibracao.html",):
        texto = pagina.read_text(encoding="utf-8")
        assert "meus-toques" not in texto and "Meus toques" not in texto, pagina.name
