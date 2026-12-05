"""O perfil que chega da comunidade não leva endereço nem comando, e a ponte só entra onde falta.

Sprint OS-PERFIS-DE-JOGO-SE-COMPARTILHAM-PELA-COMUNIDADE-01. Decisões:
D-3011-O-PERFIL-DE-FORA-NUNCA-LEVA-ENDERECO-NEM-COMANDO e
D-3011-A-PONTE-DA-COMUNIDADE-SO-ENTRA-EM-JOGO-SEM-PERFIL-OU-COM-O-PERFIL-DE-FABRICA.
Contrato: `recusa_do_perfil_da_comunidade` (schema) barra endereço, comando e o que não é de UM
jogo da Steam; `aplicar_a_ponte_da_comunidade` (loader) grava o `mode` só em jogo sem perfil ou
com o perfil de fábrica. As mordidas estão na seção «O que foi feito» da sprint.
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

import pytest

from hefesto_dualsense4unix.profiles import loader, schema

APPID = "42"
NOME = "Jogo Ensaio"
ENDERECO = "aabbcc00000a"


def _perfil_de_fora(**mais: Any) -> dict[str, Any]:
    dados: dict[str, Any] = {
        "name": NOME,
        "version": 1,
        "match": {"type": "criteria", "window_class": [f"steam_app_{APPID}"]},
        "ponte": {"kind": "gamepad", "gamepad_flavor": "xbox", "steam_input": True},
    }
    dados.update(mais)
    return dados


def _escrever(pasta: pathlib.Path, arquivo: str, dados: dict[str, Any]) -> bytes:
    caminho = pasta / arquivo
    caminho.write_text(json.dumps(dados, indent=2) + "\n", encoding="utf-8")
    return caminho.read_bytes()


def _perfis(pasta: pathlib.Path) -> list[str]:
    return sorted(p.name for p in pasta.glob("*.json"))


def test_o_endereco_de_controle_nao_entra() -> None:
    """D-3011-O-PERFIL-DE-FORA-NUNCA-LEVA-ENDERECO-NEM-COMANDO."""
    casos = [
        _perfil_de_fora(controllers={ENDERECO: {"leds": {"lightbar": [1, 2, 3]}}}),
        _perfil_de_fora(controllers={"aa:bb:cc:00:00:0a": {"leds": {"lightbar": [1, 2, 3]}}}),
        _perfil_de_fora(nome_do_jogo="aa:bb:cc:00:00:0a"),
        _perfil_de_fora(nome_do_jogo=ENDERECO),
        _perfil_de_fora(controllers={"aa_bb_cc_00_00_0a": {}}),
        _perfil_de_fora(controllers={"aabb.cc00.000a": {}}),
        _perfil_de_fora(nome_do_jogo="bluez_output.AA_BB_CC_00_00_0A.1"),
    ]
    for dados in casos:
        assert schema.recusa_do_perfil_da_comunidade(dados) == (
            schema.FRASE_DA_COMUNIDADE_COM_ENDERECO
        )


def test_a_chave_do_jogador_nao_e_endereco() -> None:
    dados = _perfil_de_fora(
        controllers={schema.chave_do_jogador(1): {"leds": {"lightbar": [1, 2, 3]}}}
    )
    assert schema.recusa_do_perfil_da_comunidade(dados) is None


def test_a_frase_da_recusa_nao_repete_o_endereco() -> None:
    dados = _perfil_de_fora(controllers={ENDERECO: {"leds": {"lightbar": [1, 2, 3]}}})
    frase = schema.recusa_do_perfil_da_comunidade(dados)
    assert frase is not None
    assert ENDERECO not in frase


def test_o_comando_para_rodar_nao_entra() -> None:
    """D-3011-O-PERFIL-DE-FORA-NUNCA-LEVA-ENDERECO-NEM-COMANDO."""
    dados = _perfil_de_fora(**{schema.CHAVE_DO_COMANDO_NO_ARQUIVO: "echo oi"})
    assert schema.recusa_do_perfil_da_comunidade(dados) == (
        schema.FRASE_DA_COMUNIDADE_COM_COMANDO
    )


@pytest.mark.parametrize(
    "match",
    [
        {"type": "any"},
        {"type": "manual"},
        {"type": "criteria", "window_class": ["steam_app_1", "steam_app_2"]},
        {"type": "criteria", "window_class": ["firefox"]},
        {"type": "criteria", "window_class": [f"steam_app_{APPID}"], "process_name": ["sh"]},
        {"type": "criteria", "window_class": [f"steam_app_{APPID}"], "window_title_regex": "x"},
    ],
)
def test_so_entra_o_perfil_de_um_jogo_da_steam(match: dict[str, Any]) -> None:
    assert schema.recusa_do_perfil_da_comunidade(_perfil_de_fora(match=match)) == (
        schema.FRASE_DA_COMUNIDADE_SEM_JOGO
    )


def test_o_que_nao_e_objeto_nem_perfil_se_recusa() -> None:
    assert schema.recusa_do_perfil_da_comunidade(["x"]) == schema.FRASE_DA_COMUNIDADE_SEM_OBJETO
    ponte_torta = _perfil_de_fora(ponte={"kind": "desktop", "gamepad_flavor": "xbox"})
    assert schema.recusa_do_perfil_da_comunidade(ponte_torta) == (
        schema.FRASE_DA_COMUNIDADE_ILEGIVEL
    )


def test_o_perfil_de_jogo_sem_endereco_nem_comando_entra() -> None:
    assert schema.recusa_do_perfil_da_comunidade(_perfil_de_fora()) is None
    assert schema.appid_do_perfil_da_comunidade(_perfil_de_fora()) == APPID


def test_a_recusa_nao_toca_o_disco(tmp_path: pathlib.Path) -> None:
    for dados in (
        _perfil_de_fora(**{schema.CHAVE_DO_COMANDO_NO_ARQUIVO: "echo oi"}),
        _perfil_de_fora(controllers={ENDERECO: {}}),
    ):
        resultado = loader.aplicar_a_ponte_da_comunidade(dados, tmp_path)
        assert resultado.desfecho == "recusada"
        assert resultado.motivo
    assert _perfis(tmp_path) == []


def test_a_ponte_publicada_se_aplica_a_um_jogo_sem_perfil(tmp_path: pathlib.Path) -> None:
    resultado = loader.aplicar_a_ponte_da_comunidade(_perfil_de_fora(), tmp_path)
    assert resultado.desfecho == "criada"
    assert resultado.appid == APPID
    assert resultado.steam_input is True
    assert _perfis(tmp_path) == [resultado.arquivo]
    gravado = json.loads((tmp_path / resultado.arquivo).read_text(encoding="utf-8"))
    assert gravado["mode"] == {"kind": "gamepad", "gamepad_flavor": "xbox"}
    assert gravado["match"]["window_class"] == [f"steam_app_{APPID}"]
    assert gravado["name"] == NOME


@pytest.mark.parametrize(
    ("ponte", "modo"),
    [
        ({"kind": "desktop"}, {"kind": "desktop"}),
        ({"kind": "native"}, {"kind": "native"}),
        (
            {"kind": "gamepad", "gamepad_flavor": "dualsense"},
            {"kind": "gamepad", "gamepad_flavor": "dualsense"},
        ),
        (
            {"kind": "gamepad", "gamepad_flavor": "xbox"},
            {"kind": "gamepad", "gamepad_flavor": "xbox"},
        ),
        (
            {"kind": "gamepad", "gamepad_flavor": "nintendo"},
            {"kind": "gamepad", "gamepad_flavor": "nintendo"},
        ),
    ],
)
def test_toda_ponte_publicada_vira_o_modo_do_jogo(
    tmp_path: pathlib.Path, ponte: dict[str, Any], modo: dict[str, Any]
) -> None:
    resultado = loader.aplicar_a_ponte_da_comunidade(_perfil_de_fora(ponte=ponte), tmp_path)
    assert resultado.desfecho == "criada"
    gravado = json.loads((tmp_path / resultado.arquivo).read_text(encoding="utf-8"))
    lido = schema.Profile.model_validate(gravado)
    assert lido.mode == schema.ProfileModeConfig.model_validate(modo)
    assert {k: v for k, v in gravado["mode"].items() if v is not None} == modo


def test_a_ponte_de_fora_nao_vira_carimbo_daqui(tmp_path: pathlib.Path) -> None:
    resultado = loader.aplicar_a_ponte_da_comunidade(_perfil_de_fora(), tmp_path)
    gravado = json.loads((tmp_path / resultado.arquivo).read_text(encoding="utf-8"))
    assert "ponte" not in gravado


def test_o_perfil_de_fabrica_do_jogo_ganha_o_modo(tmp_path: pathlib.Path) -> None:
    _escrever(tmp_path, "meu.json", {
        "name": "Meu", "match": {"type": "criteria", "window_class": [f"steam_app_{APPID}"]},
        "priority": 80, "criado_em": "2026-11-01T10:00:00+00:00",
    })
    resultado = loader.aplicar_a_ponte_da_comunidade(_perfil_de_fora(), tmp_path)
    assert resultado.desfecho == "aplicada"
    assert resultado.arquivo == "meu.json"
    gravado = json.loads((tmp_path / "meu.json").read_text(encoding="utf-8"))
    assert gravado["mode"] == {"kind": "gamepad", "gamepad_flavor": "xbox"}
    assert gravado["name"] == "Meu"
    assert gravado["criado_em"] == "2026-11-01T10:00:00+00:00"
    assert _perfis(tmp_path) == ["meu.json"]
    assert list((tmp_path / loader.HISTORICO_DIR_NAME / "meu").glob("*.json"))


@pytest.mark.parametrize(
    "local",
    [{"mode": {"kind": "desktop"}}, {"ponte": {"kind": "native"}}],
)
def test_a_ponte_local_nao_se_toca(tmp_path: pathlib.Path, local: dict[str, Any]) -> None:
    """D-3011-A-PONTE-DA-COMUNIDADE-SO-ENTRA-EM-JOGO-SEM-PERFIL-OU-COM-O-PERFIL-DE-FABRICA."""
    antes = _escrever(tmp_path, "meu.json", {
        "name": "Meu", "match": {"type": "criteria", "window_class": [f"steam_app_{APPID}"]},
        "priority": 80, **local,
    })
    resultado = loader.aplicar_a_ponte_da_comunidade(_perfil_de_fora(), tmp_path)
    assert resultado.desfecho == "ja_tem_ponte"
    assert (tmp_path / "meu.json").read_bytes() == antes
    assert _perfis(tmp_path) == ["meu.json"]


def test_o_perfil_que_o_usuario_mexeu_nao_se_toca(tmp_path: pathlib.Path) -> None:
    """D-3011-A-PONTE-DA-COMUNIDADE-SO-ENTRA-EM-JOGO-SEM-PERFIL-OU-COM-O-PERFIL-DE-FABRICA."""
    antes = _escrever(tmp_path, "meu.json", {
        "name": "Meu", "match": {"type": "criteria", "window_class": [f"steam_app_{APPID}"]},
        "priority": 80, "leds": {"lightbar": [1, 2, 3]},
    })
    resultado = loader.aplicar_a_ponte_da_comunidade(_perfil_de_fora(), tmp_path)
    assert resultado.desfecho == "ja_tem_perfil"
    assert (tmp_path / "meu.json").read_bytes() == antes


def test_a_segunda_vez_nao_muda_nada(tmp_path: pathlib.Path) -> None:
    primeira = loader.aplicar_a_ponte_da_comunidade(_perfil_de_fora(), tmp_path)
    antes = (tmp_path / primeira.arquivo).read_bytes()
    outra = _perfil_de_fora(ponte={"kind": "desktop"})
    segunda = loader.aplicar_a_ponte_da_comunidade(outra, tmp_path)
    assert segunda.desfecho == "ja_tem_ponte"
    assert (tmp_path / primeira.arquivo).read_bytes() == antes


def test_o_nome_de_outro_jogo_nao_e_pisado(tmp_path: pathlib.Path) -> None:
    antes = _escrever(tmp_path, "jogo_ensaio.json", {
        "name": NOME, "match": {"type": "criteria", "window_class": ["steam_app_7"]},
        "priority": 80,
    })
    resultado = loader.aplicar_a_ponte_da_comunidade(_perfil_de_fora(), tmp_path)
    assert resultado.desfecho == "criada"
    assert resultado.arquivo != "jogo_ensaio.json"
    assert (tmp_path / "jogo_ensaio.json").read_bytes() == antes
    gravado = json.loads((tmp_path / resultado.arquivo).read_text(encoding="utf-8"))
    assert gravado["name"] == f"{NOME} 2"


def test_sem_ponte_nao_cria_perfil(tmp_path: pathlib.Path) -> None:
    dados = _perfil_de_fora()
    del dados["ponte"]
    resultado = loader.aplicar_a_ponte_da_comunidade(dados, tmp_path)
    assert resultado.desfecho == "sem_ponte"
    assert _perfis(tmp_path) == []


@pytest.mark.parametrize(
    "match",
    [
        {"type": "criteria", "window_class": [f"steam_app_{APPID}", "steam_app_7"]},
        {"type": "criteria", "window_class": [f"steam_app_{APPID}"], "process_name": ["jogo"]},
    ],
)
def test_a_regra_que_o_usuario_escreveu_nao_ganha_o_modo(
    tmp_path: pathlib.Path, match: dict[str, Any]
) -> None:
    antes = _escrever(tmp_path, "regra.json", {"name": "Regra", "match": match, "priority": 80})
    resultado = loader.aplicar_a_ponte_da_comunidade(_perfil_de_fora(), tmp_path)
    assert resultado.desfecho == "ja_tem_perfil"
    assert (tmp_path / "regra.json").read_bytes() == antes
    assert _perfis(tmp_path) == ["regra.json"]


def test_dois_perfis_do_mesmo_jogo_nao_se_tocam(tmp_path: pathlib.Path) -> None:
    jogo = {"type": "criteria", "window_class": [f"steam_app_{APPID}"]}
    antes = {
        nome: _escrever(tmp_path, nome, {"name": nome, "match": jogo, "priority": 80})
        for nome in ("a.json", "b.json")
    }
    resultado = loader.aplicar_a_ponte_da_comunidade(_perfil_de_fora(), tmp_path)
    assert resultado.desfecho == "ja_tem_perfil"
    assert {nome: (tmp_path / nome).read_bytes() for nome in antes} == antes
