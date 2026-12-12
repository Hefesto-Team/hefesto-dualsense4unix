from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from hefesto_dualsense4unix.daemon.subsystems import luz_animada as luz
from hefesto_dualsense4unix.profiles import o_padrao_do_computador as opc
from hefesto_dualsense4unix.profiles.schema import ler_o_efeito_da_luz

STARLIGHT = "aa:bb:cc:00:00:01"
BRANCO = "aa:bb:cc:00:00:02"
RESPIRAR = "respirar;ff0000;4"
CHAMA = "chama;00ff00;6"


def _daemon(nome: str | None = None) -> Any:
    return SimpleNamespace(store=SimpleNamespace(active_profile=nome))


def _escolhe(efeito: str | None, uniq: str | None = None) -> None:
    onde = opc.gravar("luz", {"leds": {"efeito": efeito}}, uniq=uniq)
    assert onde == opc.COMPUTADOR, "sem perfil o gesto grava no computador"


def test_sem_perfil_o_efeito_do_computador_chega_a_luz() -> None:
    _escolhe(RESPIRAR)

    perfil = luz.perfil_ativo(_daemon(None))

    assert perfil is not None
    assert perfil.leds.efeito == RESPIRAR
    plano = luz.plano_do_perfil(perfil, [STARLIGHT, BRANCO])
    esperado = ler_o_efeito_da_luz(RESPIRAR)
    assert {u: p.efeito for u, p in plano.items()} == {STARLIGHT: esperado, BRANCO: esperado}


def test_nome_vazio_e_nome_ausente_valem_o_mesmo() -> None:
    _escolhe(RESPIRAR)
    for nome in (None, ""):
        perfil = luz.perfil_ativo(_daemon(nome))
        assert perfil is not None and perfil.leds.efeito == RESPIRAR


def test_cada_controle_fica_com_o_efeito_dele() -> None:
    _escolhe(RESPIRAR)
    _escolhe(CHAMA, uniq=BRANCO)

    perfil = luz.perfil_ativo(_daemon(None))

    assert perfil is not None
    plano = luz.plano_do_perfil(perfil, [STARLIGHT, BRANCO])
    assert plano[STARLIGHT].efeito.base == "respirar"
    assert plano[BRANCO].efeito.base == "chama"


def test_o_computador_vazio_continua_sem_efeito() -> None:
    perfil = luz.perfil_ativo(_daemon(None))

    assert perfil is None or luz.plano_do_perfil(perfil, [STARLIGHT]) == {}


def test_o_computador_que_esvaziou_nao_deixa_resto() -> None:
    _escolhe(RESPIRAR)
    assert luz.perfil_ativo(_daemon(None)) is not None
    _escolhe(None)

    perfil = luz.perfil_ativo(_daemon(None))

    assert perfil is None or luz.plano_do_perfil(perfil, [STARLIGHT]) == {}


def _daemon_com_dois_controles() -> Any:
    p2 = SimpleNamespace(vpad=SimpleNamespace(backend="uinput", visto_ha_s={}, game_open=False),
                         reader=None, motion_reader=None)
    return SimpleNamespace(
        store=SimpleNamespace(active_profile=None),
        controller=SimpleNamespace(primary_uniq=STARLIGHT), _last_state=None,
        _gamepad_device=SimpleNamespace(backend="uhid", visto_ha_s={}, game_open=False),
        _coop_manager=SimpleNamespace(_players={BRANCO: p2}),
        display_authority="unknown")


def test_o_passo_do_laco_pinta_o_efeito_do_computador() -> None:
    _escolhe(RESPIRAR)
    escritos: list[tuple[str, tuple[int, int, int]]] = []
    animada = luz.LuzAnimada(lambda u, c: escritos.append((u, c)), lambda u: None)

    assert luz.Passo(_daemon_com_dois_controles(), animada)(10.0) == 2
    assert {u for u, _c in escritos} == {STARLIGHT, BRANCO}


def test_o_perfil_ativo_continua_mandando_sobre_o_computador(
    monkeypatch: Any,
) -> None:
    _escolhe(RESPIRAR)
    chamadas: list[str] = []

    def _sem_arquivo(nome: str) -> None:
        chamadas.append(nome)

    monkeypatch.setattr("hefesto_dualsense4unix.profiles.loader.perfil_em_disco", _sem_arquivo)

    assert luz.perfil_ativo(_daemon("Ficticio07")) is None
    assert chamadas == ["Ficticio07"]


