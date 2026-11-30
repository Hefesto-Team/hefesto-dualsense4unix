"""O manual cita só o que o `status` imprime (30/11/2026).

A sprint O-STATUS-DO-MANUAL-E-O-QUE-O-COMANDO-IMPRIME-01. A régua roda o comando pelo `CliRunner`
com o serviço de mentira (nenhum controle; um no cabo e um no rádio, P1 e P2) e guarda a saída.
Cada trecho entre crases que uma página de `docs/usage/` põe na mesma frase depois de
«`hefesto-dualsense4unix status`» com «mostra» tem de estar na saída do caso que a página descreve;
a frase sem trecho entre crases reprova (a régua não passa vazia). A fonte viva é a saída do
comando, nunca outra página.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from hefesto_dualsense4unix.cli import cmd_status
from hefesto_dualsense4unix.cli.app import app

_RAIZ = Path(__file__).resolve().parents[2]
_USAGE = _RAIZ / "docs" / "usage"

_CHAMADA = re.compile(r"`hefesto-dualsense4unix\s+status`")
_FIM_DA_FRASE = re.compile(r"(?<=[.!?])\s")
_TRECHO = re.compile(r"`([^`]+)`")

_CASO_DA_FOLHA = {
    "troubleshooting.md": "sem_controle",
    "bluetooth.md": "cabo_e_radio",
}

_FORMATO_ANTIGO = ("connected: False", "transport = bt")


def _controle(posicao: int, transporte: str, bateria: int) -> dict[str, Any]:
    return {
        "index": posicao,
        "connected": True,
        "transport": transporte,
        "battery_pct": bateria,
        "battery_state": "discharging",
    }


_SERVICO: dict[str, dict[str, Any]] = {
    "sem_controle": {"active_profile": "viajante", "controllers": []},
    "cabo_e_radio": {
        "active_profile": "viajante",
        "controllers": [_controle(0, "usb", 100), _controle(1, "bt", 80)],
    },
}


def _a_saida_do_status(monkeypatch: pytest.MonkeyPatch, caso: str) -> str:
    monkeypatch.setenv("COLUMNS", "160")
    monkeypatch.setattr(cmd_status, "_status_ou_sair", lambda: dict(_SERVICO[caso]))
    resultado = CliRunner().invoke(app, ["status"])
    assert resultado.exit_code == 0, resultado.output
    return " ".join(resultado.output.split())


def _as_frases_do_status(folha: Path) -> list[tuple[int, str]]:
    """As frases «`hefesto-dualsense4unix status` … mostra …» da página, com a linha onde abrem."""
    texto = folha.read_text(encoding="utf-8")
    achadas: list[tuple[int, str]] = []
    for chamada in _CHAMADA.finditer(texto):
        resto = texto[chamada.end():]
        fim = _FIM_DA_FRASE.search(resto)
        frase = resto[: fim.start()] if fim else resto
        if "mostra" in frase:
            achadas.append((texto.count("\n", 0, chamada.start()) + 1, frase))
    return achadas


def _as_folhas_do_manual() -> list[Path]:
    return sorted(_USAGE.glob("*.md"))


def test_a_regua_enxerga_as_duas_frases_do_manual() -> None:
    for nome in _CASO_DA_FOLHA:
        frases = _as_frases_do_status(_USAGE / nome)
        assert frases, f"docs/usage/{nome}: nenhuma frase «status mostra …»: a régua passaria vazia"


@pytest.mark.parametrize("folha", _as_folhas_do_manual(), ids=lambda p: p.name)
def test_o_que_o_manual_cita_depois_do_status_o_comando_imprime(
    folha: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    frases = _as_frases_do_status(folha)
    if not frases:
        return
    caso = _CASO_DA_FOLHA.get(folha.name)
    assert caso is not None, (
        f"docs/usage/{folha.name}:{frases[0][0]} cita o `status` sem caso na régua"
    )
    saida = _a_saida_do_status(monkeypatch, caso)
    for linha, frase in frases:
        trechos = _TRECHO.findall(frase)
        assert trechos, (
            f"docs/usage/{folha.name}:{linha}: «status mostra» sem trecho entre crases: {frase!r}"
        )
        for trecho in trechos:
            assert " ".join(trecho.split()) in saida, (
                f"docs/usage/{folha.name}:{linha}: o manual cita `{trecho}` e o `status` "
                f"({caso}) imprime:\n{saida}"
            )


def test_o_status_imprime_o_cabo_e_o_radio_na_mesma_tabela(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saida = _a_saida_do_status(monkeypatch, "cabo_e_radio")
    assert "Controle 1" in saida and "USB — bateria 100%" in saida, saida
    assert "Controle 2" in saida and "BT — bateria 80%" in saida, saida


@pytest.mark.parametrize("folha", _as_folhas_do_manual(), ids=lambda p: p.name)
def test_o_formato_antigo_do_status_saiu_do_manual(folha: Path) -> None:
    if folha.name == "metrics.md":
        return
    texto = folha.read_text(encoding="utf-8")
    for antigo in _FORMATO_ANTIGO:
        assert antigo not in texto, (
            f"docs/usage/{folha.name}: «{antigo}» não é o que o status imprime"
        )
