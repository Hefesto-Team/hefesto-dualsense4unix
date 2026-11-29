"""O-EMPATE-ESCOLHE-O-MESMO-PERFIL-PELA-JANELA-E-PELO-JOGO-01 (29/11/2026).

Dois perfis empatados para o mesmo jogo: a escolha pela janela e a consulta pelo appid
respondem o mesmo nome, nas duas ordens de criação, com e sem perfil ativo, e o que se grava
«no perfil do jogo» cai nele.
"""
from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import MagicMock

import pytest

from hefesto_dualsense4unix.daemon import passos_do_laco
from hefesto_dualsense4unix.daemon.state_store import StateStore
from hefesto_dualsense4unix.profiles.loader import load_profile, save_profile
from hefesto_dualsense4unix.profiles.manager import ProfileManager, perfil_do_appid
from hefesto_dualsense4unix.profiles.schema import Profile

_APPID = "9955001"
_JANELA = {"wm_class": f"steam_app_{_APPID}"}


def _perfil(nome: str, prioridade: int = 10) -> Profile:
    return Profile(
        name=nome,
        match={"type": "criteria", "window_class": [f"steam_app_{_APPID}"]},
        priority=prioridade,
    )


@pytest.fixture
def gerente() -> Iterator[ProfileManager]:
    store = StateStore()
    antes = passos_do_laco._store_do_processo
    passos_do_laco.registrar_o_store_do_processo(store)
    try:
        yield ProfileManager(controller=MagicMock(), store=store)
    finally:
        passos_do_laco._store_do_processo = antes


def _as_tres_respostas(gerente: ProfileManager) -> tuple[str | None, ...]:
    janela, _motivo = gerente.select_for_window_ex(dict(_JANELA))
    do_gerente = gerente.perfil_do_appid(_APPID)
    do_modulo = perfil_do_appid(_APPID)
    return tuple(p.name if p is not None else None for p in (janela, do_gerente, do_modulo))


@pytest.mark.parametrize("ordem", [("zz_a", "zz_b"), ("zz_b", "zz_a")])
def test_sem_perfil_ativo_o_primeiro_pelo_arquivo_vale_nas_tres_consultas(
    gerente: ProfileManager, ordem: tuple[str, str]
) -> None:
    for nome in ordem:
        save_profile(_perfil(nome))
    assert _as_tres_respostas(gerente) == ("zz_a", "zz_a", "zz_a")


@pytest.mark.parametrize("ordem", [("zz_a", "zz_b"), ("zz_b", "zz_a")])
@pytest.mark.parametrize("ativo", ["zz_a", "zz_b"])
def test_com_perfil_ativo_o_ativo_vale_nas_tres_consultas(
    gerente: ProfileManager, ordem: tuple[str, str], ativo: str
) -> None:
    for nome in ordem:
        save_profile(_perfil(nome))
    gerente.store.set_active_profile(ativo)
    assert _as_tres_respostas(gerente) == (ativo, ativo, ativo)


def test_prioridade_maior_continua_vencendo_o_ativo(gerente: ProfileManager) -> None:
    save_profile(_perfil("zz_a", 10))
    save_profile(_perfil("zz_b", 50))
    gerente.store.set_active_profile("zz_a")
    assert _as_tres_respostas(gerente) == ("zz_b", "zz_b", "zz_b")


def test_a_ponte_confirmada_continua_na_frente_da_chave_do_appid(
    gerente: ProfileManager,
) -> None:
    save_profile(_perfil("zz_b", 0))
    gerente.confirmar_ponte(_APPID, kind="native")
    save_profile(_perfil("zz_a", 99))
    escolhido = perfil_do_appid(_APPID)
    assert escolhido is not None
    assert (escolhido.name, escolhido.ponte is not None) == ("zz_b", True)


def test_o_que_se_grava_no_perfil_do_jogo_cai_no_ativo(gerente: ProfileManager) -> None:
    save_profile(_perfil("zz_a"))
    save_profile(_perfil("zz_b"))
    gerente.store.set_active_profile("zz_b")
    salvo = gerente.confirmar_ponte(_APPID, kind="native")
    assert salvo is not None and salvo.name == "zz_b"
    assert load_profile("zz_b").ponte is not None
    assert load_profile("zz_a").ponte is None
