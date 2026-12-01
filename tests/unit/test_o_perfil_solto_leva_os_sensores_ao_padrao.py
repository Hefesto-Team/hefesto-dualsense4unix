"""D-3011-O-GIRO-SEGUE-O-PERFIL-NOVO: sem perfil ativo, o giro e o toque voltam ao padrão."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.virtual_motion import REGISTRO, chave_de_sensor
from hefesto_dualsense4unix.profiles.manager import ProfileManager

MESA = {
    "P1 DualSense cabo": "aa:bb:cc:00:00:01",
    "P2 Edge rádio": "aa:bb:cc:00:00:02",
    "P3 DualSense rádio": "aa:bb:cc:00:00:03",
    "P4 Edge cabo": "aa:bb:cc:00:00:04",
}


@pytest.fixture(autouse=True)
def _registro_limpo() -> Any:
    REGISTRO.limpar()
    yield
    REGISTRO.limpar()


@pytest.fixture
def perfis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from hefesto_dualsense4unix.profiles import loader as loader_module

    alvo = tmp_path / "profiles"
    alvo.mkdir()
    monkeypatch.setattr(loader_module, "profiles_dir", lambda ensure=False: alvo)
    return alvo


def _gerente() -> ProfileManager:
    store = SimpleNamespace(set_active_profile=lambda nome: None)
    return ProfileManager(controller=object(), store=store)  # type: ignore[arg-type]


def _estado(uniq: str) -> tuple[bool, bool, bool]:
    e = REGISTRO.estado(uniq)
    return (e.giroscopio, e.acelerometro, REGISTRO.touchpad_ligado(uniq))


def _desligar_o_que_o_perfil_deixou() -> None:
    REGISTRO.definir(MESA["P1 DualSense cabo"], giroscopio=False)
    REGISTRO.definir(MESA["P2 Edge rádio"], acelerometro=False)
    REGISTRO.definir_touchpad(MESA["P3 DualSense rádio"], ligado=False)
    REGISTRO.definir(MESA["P4 Edge cabo"], giroscopio=False, acelerometro=False)
    REGISTRO.definir_touchpad(MESA["P4 Edge cabo"], ligado=False)


def test_o_perfil_solto_leva_cada_controle_ao_padrao_na_mesa_misturada(perfis: Path) -> None:
    """D-3011-O-GIRO-SEGUE-O-PERFIL-NOVO: P1 a P4, cabo e rádio, cada um sem vazar."""
    _desligar_o_que_o_perfil_deixou()

    _gerente().soltar_o_perfil()

    for nome, uniq in MESA.items():
        assert _estado(uniq) == (True, True, True), nome
    assert REGISTRO.desligados() == {}
    assert REGISTRO.touchpad_desligados() == frozenset()


def test_o_perfil_solto_deixa_o_padrao_do_computador_por_baixo(perfis: Path) -> None:
    """D-3011-O-GIRO-SEGUE-O-PERFIL-NOVO: o computador que desliga o giro de P2 vale solto."""
    from hefesto_dualsense4unix.utils.maquina import gravar_o_computador

    gravar_o_computador(
        {"controles": {chave_de_sensor(MESA["P2 Edge rádio"]): {"sensores": {"giroscopio": False}}}}
    )
    _desligar_o_que_o_perfil_deixou()

    _gerente().soltar_o_perfil()

    assert _estado(MESA["P1 DualSense cabo"]) == (True, True, True)
    assert _estado(MESA["P2 Edge rádio"]) == (False, True, True)
    assert _estado(MESA["P3 DualSense rádio"]) == (True, True, True)
    assert _estado(MESA["P4 Edge cabo"]) == (True, True, True)


def test_o_freestyle_apagado_sem_perfil_para_voltar_leva_ao_padrao(perfis: Path) -> None:
    """D-3011-O-GIRO-SEGUE-O-PERFIL-NOVO: o Modo Freestyle desligado sem volta solta o perfil."""
    _desligar_o_que_o_perfil_deixou()

    volta = _gerente().apagar_o_freestyle(None)

    assert volta is None
    for nome, uniq in MESA.items():
        assert _estado(uniq) == (True, True, True), nome


def test_o_freestyle_apagado_com_o_perfil_de_volta_ausente_leva_ao_padrao(perfis: Path) -> None:
    """D-3011-O-GIRO-SEGUE-O-PERFIL-NOVO: o perfil de volta que não existe cai no solto."""
    _desligar_o_que_o_perfil_deixou()

    volta = _gerente().apagar_o_freestyle("Desinstalado")

    assert volta is None
    for nome, uniq in MESA.items():
        assert _estado(uniq) == (True, True, True), nome


def test_o_perfil_de_jogo_desinstalado_sem_volta_leva_ao_padrao(perfis: Path) -> None:
    """D-3011-O-GIRO-SEGUE-O-PERFIL-NOVO: o autoswitch que solta o perfil sem volta também."""
    from hefesto_dualsense4unix.profiles.autoswitch import AutoSwitcher, _ODesinstaladoSai

    _desligar_o_que_o_perfil_deixou()
    gerente = _gerente()
    sw = AutoSwitcher(manager=gerente, window_reader=lambda: {})

    sw._o_desinstalado_sai(_ODesinstaladoSai("Ativo fora", None))

    for nome, uniq in MESA.items():
        assert _estado(uniq) == (True, True, True), nome
