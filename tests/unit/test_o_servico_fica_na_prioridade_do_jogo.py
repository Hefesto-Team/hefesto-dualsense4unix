"""O serviço não se rebaixa: nasce na prioridade que o sistema lhe dá (O-SERVICO-NAO-SE-REBAIXA-01).

O ``os.nice(5)`` de fábrica (13/07/2026, nunca medido) punha 69 dos 71 fios e todos os filhos do
som abaixo de qualquer programa, com o caminho da entrada do jogo dentro (06/12/2026: espera na
fila do escalonador dos espelhos 21 a 28 ms/s). Quem quiser o serviço mais baixo usa o ``Nice=``
num drop-in da unit, que vale para o processo e os filhos.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import pytest

from hefesto_dualsense4unix.daemon import main as daemon_main

_RAIZ = Path(__file__).resolve().parents[2]
_FRASE = (
    "o serviço carrega a entrada do jogo: prioridade se mede antes, O-SERVICO-NAO-SE-REBAIXA-01"
)


class _ParouError(Exception):
    pass


def _rodar_ate_o_controle(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    from hefesto_dualsense4unix.utils import chave, migrate_legacy_paths, single_instance

    chamadas: list[str] = []

    def controle() -> Any:
        raise _ParouError

    monkeypatch.setattr(os, "nice", lambda *a: chamadas.append(f"nice{a}") or 0)
    monkeypatch.setattr(os, "setpriority", lambda *a: chamadas.append(f"setpriority{a}"))
    monkeypatch.setattr(chave, "motivo_do_desligamento", lambda: None)
    monkeypatch.setattr(migrate_legacy_paths, "migrate_legacy_paths", lambda: None)
    monkeypatch.setattr(single_instance, "acquire_or_takeover", lambda nome: None)
    monkeypatch.setattr(daemon_main, "single_instance_name", lambda: "daemon-de-mentira")
    monkeypatch.setattr(daemon_main, "ajustar_a_vez_do_gil", lambda: None)
    monkeypatch.setattr(daemon_main, "ligar_a_pilha_da_queda_nativa", lambda: None)
    monkeypatch.setattr(daemon_main, "build_controller", controle)
    with pytest.raises(_ParouError):
        daemon_main.run_daemon()
    return chamadas


@pytest.mark.parametrize("ambiente", [None, "7"])
def test_o_servico_nao_muda_a_propria_prioridade(
    monkeypatch: pytest.MonkeyPatch, ambiente: str | None
) -> None:
    if ambiente is None:
        monkeypatch.delenv("HEFESTO_DUALSENSE4UNIX_NICE", raising=False)
    else:
        monkeypatch.setenv("HEFESTO_DUALSENSE4UNIX_NICE", ambiente)
    assert _rodar_ate_o_controle(monkeypatch) == [], _FRASE


def test_nenhuma_porta_rebaixa_o_servico() -> None:
    achados = []
    for arquivo in sorted((_RAIZ / "src" / "hefesto_dualsense4unix" / "daemon").rglob("*.py")):
        for n, linha in enumerate(arquivo.read_text(encoding="utf-8").splitlines(), 1):
            if re.search(r"\b(os\.nice|setpriority|sched_setscheduler)\(", linha):
                achados.append(f"{arquivo.relative_to(_RAIZ)}:{n}")
    unit = (_RAIZ / "assets" / "hefesto-dualsense4unix.service").read_text(encoding="utf-8")
    achados += [d for d in ("Nice=", "CPUSchedulingPolicy=", "CPUWeight=") if d in unit]
    assert not achados, f"{_FRASE}: {achados}"
