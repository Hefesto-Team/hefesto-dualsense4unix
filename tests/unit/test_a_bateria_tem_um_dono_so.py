"""A bateria baixa e a crítica têm um dono só: `core/bateria.py`.

O aviso do microfone e a luz piscavam «bateria baixa» a 29 %, o status (linha de comando e TUI)
ainda mostrava amarelo até 40 e a vibração `auto` já caía a 0,7 a 50: cada tela tinha o seu
corte. Decisão por delegação de 01/12/2026, a validar: baixa abaixo de 30 %, crítica abaixo de
15 %, em toda parte; o `auto` da vibração e a cor da carga da luz seguem as escalas próprias,
nomeadas onde moram.

MORDIDA: voltar `> 40`/`> 15` ao `cmd_status`, ou `LIMIAR_DE_BATERIA_PCT = 30` à luz ou ao
microfone, reprova as provas abaixo.
"""
from __future__ import annotations

import ast
import io
import pathlib
import re

import pytest
from rich.console import Console

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SRC = RAIZ / "src" / "hefesto_dualsense4unix"


@pytest.mark.parametrize(
    ("pct", "faixa"),
    [(100, "normal"), (40, "normal"), (30, "normal"), (29, "baixa"), (15, "baixa"),
     (14, "crítica"), (1, "crítica")],
)
def test_as_faixas_do_dono(pct: int, faixa: str) -> None:
    from hefesto_dualsense4unix.core.bateria import e_baixa, faixa_da_bateria

    assert faixa_da_bateria(pct) == faixa
    assert e_baixa(pct) is (faixa != "normal")


@pytest.mark.parametrize("pct", range(0, 101))
def test_o_microfone_a_luz_e_o_status_concordam_em_todo_o_curso(
    pct: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hefesto_dualsense4unix.cli import cmd_status
    from hefesto_dualsense4unix.core.bateria import COR_NO_TERMINAL, faixa_da_bateria
    from hefesto_dualsense4unix.daemon.subsystems.luz_do_mic import (
        PISCANDO,
        PISCANDO_LENTO,
        decidir,
    )
    from hefesto_dualsense4unix.profiles.efeitos_de_luz import bateria_acabando

    baixa = faixa_da_bateria(pct) != "normal"
    assert decidir(mudo=False, captando=True, bateria_pct=pct) == (
        PISCANDO_LENTO if baixa else PISCANDO)
    assert bateria_acabando(pct, "descarregando") is (baixa and pct > 0)

    saida = io.StringIO()
    monkeypatch.setattr(
        cmd_status, "console",
        Console(file=saida, force_terminal=True, color_system="standard", no_color=False,
                width=80))
    monkeypatch.setattr(cmd_status, "_status_ou_sair", lambda: {})
    monkeypatch.setattr(cmd_status, "_os_dados_dos_controles", lambda _d: [{"bateria": pct}])
    monkeypatch.setattr(cmd_status, "_o_rotulo", lambda _d: "pad")
    cmd_status.battery_cmd()
    codigo = {"green": "32", "yellow": "33", "red": "31"}[COR_NO_TERMINAL[faixa_da_bateria(pct)]]
    pintado = re.search(rf"\x1b\[(?:1;)?{codigo}m(?:\x1b\[1m)?{pct}", saida.getvalue())
    assert pintado, saida.getvalue()


@pytest.mark.parametrize("pct", range(0, 101))
def test_a_tui_pinta_pela_faixa_do_dono(pct: int) -> None:
    from hefesto_dualsense4unix.core.bateria import COR_NO_TERMINAL, faixa_da_bateria
    from hefesto_dualsense4unix.tui.app import _resumo_do_controle
    from hefesto_dualsense4unix.tui.widgets import BatteryMeter, _color_for_battery

    cor = COR_NO_TERMINAL[faixa_da_bateria(pct)]
    assert _color_for_battery(pct) == cor
    assert f"[{cor}]{pct}%" in _resumo_do_controle({"battery_pct": pct, "transport": "usb"})
    assert f"[{cor}]" in BatteryMeter(pct).render()


def test_o_vigia_do_auto_declara_os_degraus_onde_mora() -> None:
    from hefesto_dualsense4unix.core import rumble

    assert (rumble.NIVEL_PLENO_DO_AUTO_PCT, rumble.NIVEL_POUPADOR_DO_AUTO_PCT) == (50, 20)


def test_nenhum_modulo_escreve_o_limiar_de_bateria_baixa() -> None:
    fora = []
    for arquivo in sorted(SRC.rglob("*.py")):
        if arquivo == SRC / "core" / "bateria.py":
            continue
        for no in ast.parse(arquivo.read_text(encoding="utf-8")).body:
            alvos = no.targets if isinstance(no, ast.Assign) else (
                [no.target] if isinstance(no, ast.AnnAssign) else [])
            fora += [f"{arquivo.relative_to(RAIZ)}:{no.lineno}" for alvo in alvos
                     if isinstance(alvo, ast.Name) and alvo.id == "LIMIAR_DE_BATERIA_PCT"]
    assert fora == [], fora
