from __future__ import annotations

import json
from pathlib import Path

import pytest

from hefesto_dualsense4unix.daemon.subsystems import external_mask as em
from hefesto_dualsense4unix.utils import session as session_mod
from hefesto_dualsense4unix.utils.session import load_gamepad_emulation, save_gamepad_emulation

MACS = ("aa:bb:cc:00:00:01", "aa:bb:cc:00:00:02", "aa:bb:cc:00:00:03", "aa:bb:cc:00:00:04")
IDENTIDADE_VOLATIL = "dev:0003:057E:2009.0001"


@pytest.fixture(autouse=True)
def _casa(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from hefesto_dualsense4unix.utils import xdg_paths

    alvo = tmp_path / "config"

    def _config_dir(ensure: bool = False) -> Path:
        if ensure:
            alvo.mkdir(parents=True, exist_ok=True)
        return alvo

    monkeypatch.setattr(xdg_paths, "config_dir", _config_dir)
    monkeypatch.setattr(session_mod, "config_dir", _config_dir)
    return alvo


def _arquivo_de_antes(casa: Path, mascaras: list[str]) -> Path:
    casa.mkdir(parents=True, exist_ok=True)
    arquivo = casa / em.ARQUIVO_DE_MASCARAS_DE_ANTES
    entradas = [
        {"identity": mac.replace(":", ""), "flavor": mascara}
        for mac, mascara in zip(MACS, mascaras, strict=False)
    ]
    arquivo.write_text(json.dumps({"version": 1, "masks": entradas}), encoding="utf-8")
    return arquivo


def test_as_mascaras_validas_sao_as_tres() -> None:
    assert set(em.mascaras_validas()) == {"dualsense", "xbox", "nintendo"}
    assert em.normalizar_mascara(" XBOX ") == "xbox"
    assert em.normalizar_mascara("wiimote") is None


@pytest.mark.parametrize("modo", ["dualsense", "xbox", "nintendo"])
def test_a_mascara_e_a_mesma_para_todo_controle(modo: str) -> None:
    for quem in (*MACS, IDENTIDADE_VOLATIL, None):
        assert em.mascara_efetiva(quem, modo) == modo, quem


def test_sem_arquivo_nada_acontece(_casa: Path) -> None:
    assert em.o_arquivo_de_mascaras_vira_o_modo(None) is None
    assert not (_casa / em.ARQUIVO_DE_MASCARAS_DE_ANTES).exists()


def test_com_perfil_ativo_o_arquivo_so_sai(_casa: Path) -> None:
    save_gamepad_emulation(True, "dualsense")
    arquivo = _arquivo_de_antes(_casa, ["xbox", "xbox"])

    assert em.o_arquivo_de_mascaras_vira_o_modo("Jogo") is None
    assert not arquivo.exists()
    assert load_gamepad_emulation() == (True, "dualsense"), "o computador não muda"


@pytest.mark.parametrize(
    ("mascaras", "fica"),
    [
        (["xbox"], "xbox"),
        (["nintendo", "nintendo", "xbox"], "nintendo"),
        (["xbox", "dualsense"], "xbox"),
    ],
)
def test_o_arquivo_sem_perfil_vai_ao_computador_e_sai(
    _casa: Path, mascaras: list[str], fica: str
) -> None:
    save_gamepad_emulation(True, "dualsense")
    arquivo = _arquivo_de_antes(_casa, mascaras)

    assert em.o_arquivo_de_mascaras_vira_o_modo(None) == fica
    assert not arquivo.exists()
    assert load_gamepad_emulation() == (True, fica)
    assert em.o_arquivo_de_mascaras_vira_o_modo(None) is None, "uma vez só"
    assert load_gamepad_emulation() == (True, fica)


def test_com_o_pad_desligado_o_arquivo_espera(_casa: Path) -> None:
    save_gamepad_emulation(False, None)
    arquivo = _arquivo_de_antes(_casa, ["xbox"])
    antes = arquivo.read_bytes()

    assert em.o_arquivo_de_mascaras_vira_o_modo(None) is None
    assert arquivo.read_bytes() == antes
    assert load_gamepad_emulation()[0] is False


def test_o_arquivo_vazio_so_sai(_casa: Path) -> None:
    save_gamepad_emulation(True, "dualsense")
    arquivo = _arquivo_de_antes(_casa, [])

    assert em.o_arquivo_de_mascaras_vira_o_modo(None) is None
    assert not arquivo.exists()
    assert load_gamepad_emulation() == (True, "dualsense")


@pytest.mark.parametrize("conteúdo", ["{", "[]", '{"masks": "sei lá"}'])
def test_o_arquivo_ilegivel_fica_intocado(_casa: Path, conteúdo: str) -> None:
    save_gamepad_emulation(True, "dualsense")
    _casa.mkdir(parents=True, exist_ok=True)
    arquivo = _casa / em.ARQUIVO_DE_MASCARAS_DE_ANTES
    arquivo.write_text(conteúdo, encoding="utf-8")

    assert em.o_arquivo_de_mascaras_vira_o_modo(None) is None
    assert arquivo.read_text(encoding="utf-8") == conteúdo
    assert load_gamepad_emulation() == (True, "dualsense")
