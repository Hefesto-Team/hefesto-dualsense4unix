"""D-3011-O-GIRO-SEGUE-O-PERFIL-NOVO: na troca, os sensores seguem o perfil novo."""
from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from hefesto_dualsense4unix.core.virtual_motion import (
    REGISTRO,
    EstadoDosSensores,
    RegistroDeSensores,
    chave_de_sensor,
)
from hefesto_dualsense4unix.profiles.manager import ProfileManager
from hefesto_dualsense4unix.profiles.schema import (
    ControllerOverrides,
    ControllerSensoresOverride,
    MatchAny,
    Profile,
)

P1 = "aa:bb:cc:00:00:01"
P2 = "aa:bb:cc:00:00:02"
P3 = "aa:bb:cc:00:00:03"


@pytest.fixture(autouse=True)
def _registro_limpo() -> Any:
    REGISTRO.limpar()
    yield
    REGISTRO.limpar()


def _gerente() -> ProfileManager:
    return ProfileManager(controller=object(), store=SimpleNamespace())  # type: ignore[arg-type]


def _perfil(nome: str, **por_peca: ControllerSensoresOverride | None) -> Profile:
    chaves = {"p1": P1, "p2": P2, "p3": P3}
    return Profile(
        name=nome,
        match=MatchAny(),
        controllers={
            chaves[k]: ControllerOverrides(sensores=v) for k, v in por_peca.items()
        }
        or None,
    )


def _estado(uniq: str) -> tuple[bool, bool, bool]:
    e = REGISTRO.estado(uniq)
    return (e.giroscopio, e.acelerometro, REGISTRO.touchpad_ligado(uniq))


def test_o_perfil_sem_controllers_religa_o_que_o_anterior_desligou() -> None:
    """D-3011-O-GIRO-SEGUE-O-PERFIL-NOVO: O perfil sem a seção religa o que o anterior desligou."""
    gerente = _gerente()
    gerente.apply_controller_sensores(
        _perfil("Jogo", p1=ControllerSensoresOverride(giroscopio=False, touchpad="desligado"))
    )
    assert _estado(P1) == (False, True, False)

    gerente.apply_controller_sensores(_perfil("Outro"))

    assert _estado(P1) == (True, True, True)
    assert REGISTRO.desligados() == {}
    assert REGISTRO.touchpad_desligados() == frozenset()


def test_a_peca_que_o_perfil_novo_nao_cita_volta_ao_padrao() -> None:
    """D-3011-O-GIRO-SEGUE-O-PERFIL-NOVO: A peça que o perfil novo não cita volta ao padrão."""
    gerente = _gerente()
    gerente.apply_controller_sensores(
        _perfil(
            "Jogo",
            p1=ControllerSensoresOverride(acelerometro=False),
            p2=ControllerSensoresOverride(giroscopio=False),
        )
    )

    gerente.apply_controller_sensores(
        _perfil("Meio", p2=ControllerSensoresOverride(giroscopio=False))
    )

    assert _estado(P1) == (True, True, True)
    assert _estado(P2) == (False, True, True)


def test_a_troca_e_por_peca_e_nao_vaza_para_a_vizinha() -> None:
    gerente = _gerente()
    gerente.apply_controller_sensores(
        _perfil(
            "Jogo",
            p1=ControllerSensoresOverride(giroscopio=False),
            p2=ControllerSensoresOverride(touchpad="desligado"),
            p3=ControllerSensoresOverride(acelerometro=False),
        )
    )
    assert _estado(P1) == (False, True, True)
    assert _estado(P2) == (True, True, False)
    assert _estado(P3) == (True, False, True)

    gerente.apply_controller_sensores(
        _perfil("Outro", p3=ControllerSensoresOverride(giroscopio=False))
    )

    assert _estado(P1) == (True, True, True)
    assert _estado(P2) == (True, True, True)
    assert _estado(P3) == (False, True, True)


def test_a_secao_so_com_um_campo_leva_os_outros_ao_padrao() -> None:
    gerente = _gerente()
    REGISTRO.definir(P1, giroscopio=False, acelerometro=False)
    REGISTRO.definir_touchpad(P1, ligado=False)

    gerente.apply_controller_sensores(
        _perfil("So toque", p1=ControllerSensoresOverride(touchpad="desligado"))
    )

    assert _estado(P1) == (True, True, False)


def test_a_peca_fora_do_perfil_e_fora_da_mesa_tambem_volta() -> None:
    """O registro é por endereço: a peça desligada que não está conectada não guarda o antigo."""
    REGISTRO.definir("aa:bb:cc:00:00:99", acelerometro=False)

    _gerente().apply_controller_sensores(_perfil("Outro"))

    assert REGISTRO.desligados() == {}


def test_o_relatorio_diz_o_que_voltou() -> None:
    gerente = _gerente()
    gerente.apply_controller_sensores(
        _perfil("Jogo", p1=ControllerSensoresOverride(giroscopio=False))
    )

    relato = gerente.apply_controller_sensores(_perfil("Outro"))

    assert relato == {f"sensores:{chave_de_sensor(P1)}": "giro=on accel=on"}


def test_a_ativacao_passa_pelo_apply_emulation() -> None:
    """O perfil sem `controllers` também atravessa: é aqui que toda troca de perfil passa."""
    gerente = _gerente()
    REGISTRO.definir(P1, giroscopio=False)

    gerente.apply_emulation(_perfil("Outro"))

    assert _estado(P1) == (True, True, True)


def test_o_registro_troca_tudo_e_devolve_quem_estava_fora_do_padrao() -> None:
    reg = RegistroDeSensores()
    reg.definir(P1, giroscopio=False)
    reg.definir_touchpad(P2, ligado=False)

    fora = reg.trocar_os_sensores({P3: (True, False, True)})

    assert fora == frozenset({chave_de_sensor(P1), chave_de_sensor(P2)})
    assert reg.desligados() == {chave_de_sensor(P3): EstadoDosSensores(True, False)}
    assert reg.touchpad_desligados() == frozenset()


@pytest.fixture
def perfis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    from hefesto_dualsense4unix.profiles import loader as loader_module

    alvo = tmp_path / "profiles"
    alvo.mkdir()
    monkeypatch.setattr(loader_module, "profiles_dir", lambda ensure=False: alvo)
    return alvo


def _sensor_set(ativo: str, **params: Any) -> dict[str, Any]:
    from hefesto_dualsense4unix.daemon.ipc_handlers import IpcHandlersMixin

    class _H(IpcHandlersMixin):
        def __init__(self) -> None:
            self.store = SimpleNamespace(active_profile=ativo)
            self.controller = SimpleNamespace(
                describe_controllers=lambda: [
                    {"connected": True, "uniq": u} for u in (P1, P2, P3)
                ]
            )
            self.daemon = SimpleNamespace(
                is_native_mode=lambda: False, _steam_input_excecao=False
            )
            self._sensor_hub = SimpleNamespace(
                reconciliar=lambda: None,
                grab_do_movimento=lambda u: "off",
                grab_do_toque=lambda u: "held",
            )

    return asyncio.run(_H()._handle_sensor_set(params))


def test_o_gesto_da_tela_fica_no_perfil_dele_e_volta_com_ele(perfis: Path) -> None:
    from hefesto_dualsense4unix.profiles.loader import save_profile
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import carregar_o_que_vale

    save_profile(Profile(name="Jogo", match=MatchAny()))
    save_profile(Profile(name="Outro", match=MatchAny()))
    gerente = _gerente()
    assert _sensor_set("Jogo", uniq=P3, giroscopio=False, touchpad="desligado")["gravado"]

    gerente.apply_controller_sensores(carregar_o_que_vale("Outro"))
    assert _estado(P3) == (True, True, True), "o gesto do Jogo vazou para o Outro"

    gerente.apply_controller_sensores(carregar_o_que_vale("Jogo"))
    assert _estado(P3) == (False, True, False), "a troca apagou o gesto gravado no Jogo"


def test_o_padrao_do_computador_fica_por_baixo_do_perfil_sem_a_secao(perfis: Path) -> None:
    from hefesto_dualsense4unix.profiles.loader import save_profile
    from hefesto_dualsense4unix.profiles.o_padrao_do_computador import carregar_o_que_vale
    from hefesto_dualsense4unix.utils.maquina import gravar_o_computador

    gravar_o_computador(
        {"controles": {chave_de_sensor(P2): {"sensores": {"giroscopio": False}}}}
    )
    save_profile(Profile(name="Outro", match=MatchAny()))
    REGISTRO.definir(P1, acelerometro=False)

    _gerente().apply_controller_sensores(carregar_o_que_vale("Outro"))

    assert _estado(P1) == (True, True, True)
    assert _estado(P2) == (False, True, True), "o padrão do computador sumiu na troca"
