"""O perfil solto de um molde vai ao jogo que o aponta (D-0112-O-POINT-AND-CLICK-SOLTO-VAI-AO-JOGO).

MORDIDA: sem a migração na leitura, o solto fica na lista e o jogo segue sem o arranjo.
"""

from __future__ import annotations

from typing import Any

import pytest

from hefesto_dualsense4unix.profiles import loader
from hefesto_dualsense4unix.profiles.schema import Profile
from hefesto_dualsense4unix.utils import maquina

JOGO = "Jogo de clicar"
SOLTO = "Point and click 3"
ARRANJO = {"cross": "BTN_LEFT", "r2": "KEY_J", "l2": "KEY_SPACE"}


def _grava(corpo: dict[str, Any]) -> None:
    loader.save_profile(Profile.model_validate(corpo))


def _o_jogo(nome: str = JOGO, aponta: str = SOLTO, **extra: Any) -> None:
    _grava({"name": nome, "match": {"type": "manual"}, "priority": 80,
            "estilo": "point_and_click", "mode": {"kind": "desktop", "arranjo": "point_and_click"},
            "mouse": {"enabled": True, "speed": 5, "point_and_click": f"perfil:{aponta}"},
            **extra})


def _o_solto(nome: str = SOLTO) -> None:
    _grava({"name": nome, "match": {"type": "manual"}, "priority": 10,
            "button_actions": ARRANJO, "mouse": {"enabled": True, "speed": 8}})


def _nomes() -> set[str]:
    return {p.name for p in loader._ler_todos_os_perfis(copiar=True)}


def test_o_solto_que_o_jogo_aponta_vira_o_arranjo_do_jogo_e_sai_com_a_copia() -> None:
    """D-0112-O-POINT-AND-CLICK-SOLTO-VAI-AO-JOGO."""
    _o_jogo(button_actions={"triangle": "KEY_ESC"})
    _o_solto()
    assert loader.o_point_and_click_solto_vai_ao_jogo() == [SOLTO]
    assert SOLTO not in _nomes()
    assert loader.listar_historico(SOLTO), "o solto sai com a cópia"
    jogo = loader.load_profile(JOGO)
    assert jogo.button_actions == {"triangle": "KEY_ESC", **ARRANJO}
    assert jogo.mouse is not None and jogo.mouse.point_and_click == f"perfil:{JOGO}"
    assert jogo.mouse.speed == 5, "a velocidade do jogo fica"
    assert loader.o_point_and_click_solto_vai_ao_jogo() == [], "a segunda leitura não mexe"


@pytest.mark.parametrize("caso", ["dois_jogos", "o_computador", "nome_proprio", "sem_jogo"])
def test_o_solto_que_nao_e_so_de_um_jogo_fica(caso: str) -> None:
    nome = "Meu clique" if caso == "nome_proprio" else SOLTO
    _o_solto(nome)
    if caso != "sem_jogo":
        _o_jogo(aponta=nome)
    if caso == "dois_jogos":
        _o_jogo("Outro jogo")
    if caso == "o_computador":
        assert maquina.gravar_o_computador(
            {"global": {"mouse": {"point_and_click": f"perfil:{SOLTO}"}}})
    if caso == "sem_jogo":
        _grava({"name": JOGO, "match": {"type": "manual"}, "priority": 80,
                "estilo": "point_and_click"})
    assert loader.o_point_and_click_solto_vai_ao_jogo() == []
    assert nome in _nomes()


def test_a_primeira_carga_dos_perfis_leva_o_solto_ao_jogo(monkeypatch: pytest.MonkeyPatch) -> None:
    _o_jogo()
    _o_solto()
    monkeypatch.delenv(loader.SEED_SKIP_ENV_VAR, raising=False)
    monkeypatch.setattr(loader, "_seed_attempted", False)
    monkeypatch.setattr(loader, "seed_default_presets", lambda *_a, **_kw: [])
    monkeypatch.setattr(loader, "_talvez_semear_jogos", lambda: None)
    assert SOLTO not in {p.name for p in loader.load_all_profiles()}
