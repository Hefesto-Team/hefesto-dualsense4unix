"""O perfil solto de um molde vai ao jogo que o aponta (D-0112-O-POINT-AND-CLICK-SOLTO-VAI-AO-JOGO).

MORDIDA: sem a migração na subida do serviço, o solto fica na lista e o jogo segue sem o arranjo.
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


def test_a_subida_do_servico_leva_o_solto_ao_jogo_e_a_leitura_nao_mexe(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A migração mora na `migrar_uma_vez`, que a subida roda por `to_thread`; a leitura, que o
    laço alcança, não grava perfil.

    MORDIDA: com a chamada de volta no `_maybe_seed_presets`, a primeira carga apaga o solto e a
    primeira asserção reprova; sem a chamada na `migrar_uma_vez`, a segunda reprova."""
    from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc

    _o_jogo()
    _o_solto()
    monkeypatch.delenv(loader.SEED_SKIP_ENV_VAR, raising=False)
    monkeypatch.setattr(loader, "_seed_attempted", False)
    monkeypatch.setattr(loader, "seed_default_presets", lambda *_a, **_kw: [])
    monkeypatch.setattr(loader, "_talvez_semear_jogos", lambda: None)
    assert SOLTO in {p.name for p in loader.load_all_profiles()}
    opc.migrar_uma_vez()
    assert SOLTO not in {p.name for p in loader.load_all_profiles()}
    assert loader.load_profile(JOGO).button_actions == ARRANJO
    assert loader.listar_historico(SOLTO)


def test_a_migracao_e_uma_vez_por_computador() -> None:
    """A passada sem solto marca; o perfil de nome de molde que nasce depois, à mão, fica.

    MORDIDA: sem a marca, o arranque seguinte leva o perfil novo ao jogo e o apaga."""
    _o_jogo()
    assert loader.o_point_and_click_solto_vai_ao_jogo() == []
    _o_solto()
    assert loader.o_point_and_click_solto_vai_ao_jogo() == []
    assert SOLTO in _nomes()


def test_a_passada_que_falha_nao_marca(monkeypatch: pytest.MonkeyPatch) -> None:
    """MORDIDA: com a marca gravada antes da passada, o solto que a falha deixou nunca vai."""
    _o_jogo()
    _o_solto()

    def _falha(*_a: Any, **_kw: Any) -> None:
        raise OSError("disco cheio")

    with monkeypatch.context() as m:
        m.setattr(loader, "save_profile", _falha)
        with pytest.raises(OSError):
            loader.o_point_and_click_solto_vai_ao_jogo()
    assert loader.o_point_and_click_solto_vai_ao_jogo() == [SOLTO]


def test_a_tabela_de_teclas_do_solto_vai_ao_jogo() -> None:
    """O Point and click que o jogo apontava lia os botões E as teclas do solto.

    MORDIDA: sem levar o `key_bindings`, o jogo segue com a tabela dele e o arranjo muda."""
    _o_jogo(key_bindings={"cross": ["KEY_A"]})
    _grava({"name": SOLTO, "match": {"type": "manual"}, "priority": 10,
            "button_actions": ARRANJO, "key_bindings": {"cross": ["KEY_ENTER"]}})
    assert loader.o_point_and_click_solto_vai_ao_jogo() == [SOLTO]
    assert loader.load_profile(JOGO).key_bindings == {"cross": ["KEY_ENTER"]}


def test_o_jogo_sem_teclas_no_solto_fica_com_as_dele() -> None:
    _o_jogo(key_bindings={"cross": ["KEY_A"]})
    _o_solto()
    assert loader.o_point_and_click_solto_vai_ao_jogo() == [SOLTO]
    assert loader.load_profile(JOGO).key_bindings == {"cross": ["KEY_A"]}


def test_as_lembrancas_do_solto_vao_ao_jogo() -> None:
    """A escolha do boot, o último jogo e o «Meu comando» que diziam o solto passam a dizer o
    jogo; sem isso o boot procuraria um perfil que saiu.

    MORDIDA: sem `_as_lembrancas_do_solto_vao_ao_jogo`, as três seguem no solto apagado."""
    from hefesto_dualsense4unix.utils import session

    _o_jogo()
    _o_solto()
    assert session.save_last_profile(SOLTO)
    session.lembrar_o_ultimo_jogo(SOLTO)
    assert maquina.gravar_os_comandos_dos_eventos({SOLTO: "/usr/bin/true"})
    assert loader.o_point_and_click_solto_vai_ao_jogo() == [SOLTO]
    assert session.load_last_profile() == JOGO
    assert session._ultimo_jogo_cru() == JOGO
    assert maquina.comando_do_evento(JOGO) == "/usr/bin/true"
    assert not maquina.comando_do_evento(SOLTO)


def test_o_meu_comando_do_jogo_fica() -> None:
    _o_jogo()
    _o_solto()
    assert maquina.gravar_os_comandos_dos_eventos(
        {SOLTO: "/usr/bin/true", JOGO: "/usr/bin/false"})
    assert loader.o_point_and_click_solto_vai_ao_jogo() == [SOLTO]
    assert maquina.comando_do_evento(JOGO) == "/usr/bin/false"
    assert not maquina.comando_do_evento(SOLTO)
