"""O gatilho conta como apertado a 30 de 255, na tela e no controle: o dono é UM.

Escolha de 01/12/2026 (a validar): o desenho do cartão e a ação (clique do mouse, toque longo,
duplo) liam três limiares, 30, 35 % (90) e 90. Hoje `ativacao_de_botao.LIMIAR_DO_GATILHO` é o
único; o `uinput_mouse` e o cartão do controle leem dele.

MORDIDA: devolver `LIMIAR_DO_GATILHO = 0.35` (ou `L2_R2_THRESHOLD = 30`) a `uinput_mouse` ou a
`cartao_do_controle` reprova `test_o_limiar_so_e_definido_no_dono`; subir o dono a 90 reprova
`test_o_dono_diz_trinta`.
"""
from __future__ import annotations

import ast
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SRC = RAIZ / "src" / "hefesto_dualsense4unix"
sys.path.insert(0, str(SRC / "interface"))

DONO = SRC / "core" / "ativacao_de_botao.py"
NOMES_DO_LIMIAR = {"LIMIAR_DO_GATILHO", "L2_R2_THRESHOLD", "TRIGGER_PRESS_THRESHOLD"}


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
