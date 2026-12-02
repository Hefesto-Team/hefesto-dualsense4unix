"""O gatilho conta como apertado a 30 de 255 em todo lugar: o dono é UM.

`ativacao_de_botao.LIMIAR_DO_GATILHO` (escolha de 01/12/2026); o mouse, o cartão, o pad virtual
e os gestos leem dele, e o pad e os gestos soltam na metade (`LIMIAR_DO_GATILHO_SOLTO`).

MORDIDA: devolver `L2_R2_THRESHOLD = 30` ao cartão, `LIMIAR_GATILHO_PRESSIONADO = 32` ao pad ou
`GATILHO_APERTA = 51` aos gestos reprova `test_o_limiar_so_e_definido_no_dono` e a prova do
pad e dos gestos; subir o dono a 90 reprova `test_o_dono_diz_trinta`.
"""
from __future__ import annotations

import ast
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SRC = RAIZ / "src" / "hefesto_dualsense4unix"
sys.path.insert(0, str(SRC / "interface"))

DONO = SRC / "core" / "ativacao_de_botao.py"
NOMES_DO_LIMIAR = {
    "LIMIAR_DO_GATILHO", "LIMIAR_DO_GATILHO_SOLTO", "L2_R2_THRESHOLD", "TRIGGER_PRESS_THRESHOLD",
    "LIMIAR_GATILHO_PRESSIONADO", "LIMIAR_GATILHO_SOLTO", "GATILHO_APERTA", "GATILHO_SOLTA",
}


def test_o_dono_diz_trinta() -> None:
    from hefesto_dualsense4unix.core.ativacao_de_botao import LIMIAR_DO_GATILHO

    assert LIMIAR_DO_GATILHO == 30


def test_o_mouse_e_a_tela_concordam_com_o_dono_em_todo_o_curso() -> None:
    import mesa_viva
    from hefesto_dualsense4unix.core.ativacao_de_botao import LIMIAR_DO_GATILHO
    from hefesto_dualsense4unix.integrations.uinput_mouse import gatilho_apertado

    for bruto in range(256):
        esperado = bruto >= LIMIAR_DO_GATILHO
        assert gatilho_apertado(bruto) is esperado, bruto
        entrada = {"uniq": "aa:bb:cc:00:00:01", "transport": "usb",
                   "inputs": {"buttons": [], "l2_raw": bruto, "r2_raw": bruto}}
        acesos = mesa_viva.estado_do_card(entrada)["glifos_on"]
        assert ("l2" in acesos) is esperado, bruto
        assert ("r2" in acesos) is esperado, bruto


def test_o_pad_virtual_e_os_gestos_apertam_e_soltam_pelo_dono() -> None:
    from hefesto_dualsense4unix.core.ativacao_de_botao import (
        LIMIAR_DO_GATILHO,
        LIMIAR_DO_GATILHO_SOLTO,
    )
    from hefesto_dualsense4unix.integrations.gestos_dos_acessorios import GestosDosAcessorios
    from hefesto_dualsense4unix.integrations.uinput_gamepad import UinputGamepad

    assert LIMIAR_DO_GATILHO_SOLTO == LIMIAR_DO_GATILHO // 2
    for bruto in range(256):
        assert UinputGamepad._gatilho_apertado(bruto, False) is (bruto >= LIMIAR_DO_GATILHO), bruto
        assert UinputGamepad._gatilho_apertado(bruto, True) is (
            bruto > LIMIAR_DO_GATILHO_SOLTO), bruto
        for membro, gatilhos in (("l2", (bruto, 0)), ("r2", (0, bruto))):
            assert GestosDosAcessorios._apertado(
                membro, frozenset(), gatilhos, segurando=False) is (
                bruto >= LIMIAR_DO_GATILHO), (membro, bruto)
            assert GestosDosAcessorios._apertado(
                membro, frozenset(), gatilhos, segurando=True) is (
                bruto >= LIMIAR_DO_GATILHO_SOLTO), (membro, bruto)


def test_o_limiar_so_e_definido_no_dono() -> None:
    fora = []
    for arquivo in sorted(SRC.rglob("*.py")):
        if arquivo == DONO:
            continue
        for no in ast.parse(arquivo.read_text(encoding="utf-8")).body:
            alvos = no.targets if isinstance(no, ast.Assign) else (
                [no.target] if isinstance(no, ast.AnnAssign) else [])
            for alvo in alvos:
                if isinstance(alvo, ast.Name) and alvo.id in NOMES_DO_LIMIAR:
                    fora.append(f"{arquivo.relative_to(RAIZ)}:{no.lineno} {alvo.id}")
    assert fora == [], fora
