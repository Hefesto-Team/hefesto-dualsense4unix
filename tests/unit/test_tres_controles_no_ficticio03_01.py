"""TRES-CONTROLES-01 — o jogo via três controles, e um deles era espelho de espelho.

A história (o que se mediu, por que explica o que já funcionava e o que não se fez) mora em
`docs/research/o-porque-dos-modulos.md`.
"""

from __future__ import annotations

import pytest

from hefesto_dualsense4unix.daemon.launch_env import (
    PAR_DUALSENSE_FISICO,
    PAR_STEAM_INPUT_VIRTUAL,
    compose_env,
)

_IGNORE = "SDL_GAMECONTROLLER_IGNORE_DEVICES"
_DISABLE = "PROTON_DISABLE_HIDRAW"

_ESPELHO = "0x28de/0x11ff"
_FISICO = "0x054c/0x0ce6"
_NOSSO_VPAD = "0x054c/0x0df2"


def _env(**kw: object) -> dict[str, str]:
    base: dict[str, object] = {
        "native_mode": False,
        "emulation_enabled": True,
        "flavor": "dualsense",
        "backends": ["uhid"],
    }
    base.update(kw)
    return compose_env(**base)  # type: ignore[arg-type]


@pytest.mark.parametrize("flavor", ["dualsense", "xbox"])
def test_o_espelho_do_steam_input_e_escondido_do_jogo(flavor: str) -> None:
    """O caso medido, nas DUAS máscaras. Morde em `PAR_STEAM_INPUT_VIRTUAL`."""
    backends = ["uhid"] if flavor == "dualsense" else ["uinput"]
    env = _env(flavor=flavor, backends=backends)
    assert _ESPELHO in env[_IGNORE].split(",")


def test_o_fisico_continua_escondido_junto() -> None:
    """A cura ACRESCENTA, não substitui — a razão do par original não mudou."""
    assert _FISICO in _env()[_IGNORE].split(",")


def test_o_nosso_vpad_nunca_entra_em_lista_nenhuma() -> None:
    """O contraponto que impede a cura de virar o defeito oposto."""
    env = _env()
    assert _NOSSO_VPAD not in env[_IGNORE].lower()
    assert _NOSSO_VPAD not in env[_DISABLE].lower()


def test_o_disable_hidraw_nao_ganhou_o_espelho() -> None:
    """Só o IGNORE cresceu, e a diferença é de mecanismo, não de descuido."""
    env = _env()
    assert env[_DISABLE].lower() == _FISICO
    assert "0x28de" not in env[_DISABLE].lower()


def test_sem_cobertura_o_espelho_tambem_nao_e_escondido() -> None:
    """Duplicado > zero controles, e o espelho obedece ao MESMO invariante.

    Com dois DualSense físicos e um vpad vivo (o que o `EBUSY` de 02/08 produzia
    o tempo todo) o IGNORE inteiro é omitido — e tem de ser, senão um dos dois
    controles do usuário some do jogo. O espelho da Valve sai junto: é melhor ver
    um controle a mais do que jogar com um a menos.

    Morde: dar ao espelho um ramo PRÓPRIO, fora do `cobertura_total`, faz este
    teste reprovar. Foi por isso que o par entrou no valor, e não num `if` novo.
    """
    env = _env(fisicos=2, backends=["uhid"])
    assert _IGNORE not in env


def test_no_modo_nativo_nao_se_esconde_nada() -> None:
    """A Conexão Nativa expõe o físico de propósito — nada de IGNORE ali."""
    assert _IGNORE not in _env(native_mode=True)


def test_com_a_emulacao_desligada_nao_se_esconde_nada() -> None:
    """Sem vpad para devolver o controle, esconder é ficar sem controle."""
    assert _IGNORE not in _env(emulation_enabled=False)
    assert _IGNORE not in _env(backends=[])


def test_o_except_mataria_os_externos_do_usuario() -> None:
    """Por que não `SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT`."""
    env = _env()
    assert "SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT" not in env


def test_o_par_da_valve_nao_e_o_steam_controller_fisico_do_usuario() -> None:
    """`28de:11ff` é o espelho virtual; o aparelho físico da Valve é outro PID."""
    from hefesto_dualsense4unix.app.actions.external_controllers import (
        _TYPE_BY_VIDPID,
    )

    assert PAR_STEAM_INPUT_VIRTUAL == (0x28DE, 0x11FF)
    assert PAR_STEAM_INPUT_VIRTUAL != PAR_DUALSENSE_FISICO
    valor = _env()[_IGNORE].lower()
    for chave in _TYPE_BY_VIDPID:
        if not chave.startswith("28de:"):
            continue
        vid, _, pid = chave.partition(":")
        assert f"0x{vid}/0x{pid}" not in valor, (
            f"{chave} é um controle FÍSICO da Valve e não pode ser escondido"
        )
