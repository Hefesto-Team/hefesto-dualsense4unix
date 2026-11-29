"""A taxa do serviço tem uma porta só: a opção `--poll-hz` do `daemon start`.

A variável de ambiente da taxa nunca valeu (o único chamador do `run_daemon` passa a opção, de
padrão 60) e saiu de `daemon/main.py`, do documento de uso e da casa-sabe
(D-2911-A-TAXA-DO-SERVICO-TEM-UMA-PORTA-SO).

MORDIDA: devolver a leitura da variável em `montar_a_configuracao` reprova a régua do ambiente e
a do grep.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

RAIZ = Path(__file__).resolve().parents[2]
CHAVE = "HEFESTO_DUALSENSE4UNIX_" + "POLL_HZ"


def _o_run_daemon_de_mentira(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    from hefesto_dualsense4unix.daemon import main as principal

    chamadas: list[dict[str, Any]] = []

    def _run(poll_hz: int | None = None) -> int:
        chamadas.append({"poll_hz": poll_hz})
        return 0

    monkeypatch.setattr(principal, "run_daemon", _run)
    return chamadas


def test_a_opcao_entrega_a_taxa_pedida_ao_servico(monkeypatch: pytest.MonkeyPatch) -> None:
    from hefesto_dualsense4unix.cli.app import app
    from hefesto_dualsense4unix.daemon.main import montar_a_configuracao

    chamadas = _o_run_daemon_de_mentira(monkeypatch)
    monkeypatch.delenv(CHAVE, raising=False)

    resultado = CliRunner().invoke(app, ["daemon", "start", "--poll-hz", "120"])

    assert resultado.exit_code == 0, resultado.output
    assert chamadas == [{"poll_hz": 120}]
    assert montar_a_configuracao(120).poll_hz == 120


def test_sem_a_opcao_vale_o_padrao_mesmo_com_a_variavel_no_ambiente(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Prova da D-2911-A-TAXA-DO-SERVICO-TEM-UMA-PORTA-SO."""
    from hefesto_dualsense4unix.cli.app import app
    from hefesto_dualsense4unix.daemon.lifecycle import DEFAULT_POLL_HZ
    from hefesto_dualsense4unix.daemon.main import montar_a_configuracao

    chamadas = _o_run_daemon_de_mentira(monkeypatch)
    monkeypatch.setenv(CHAVE, "250")

    resultado = CliRunner().invoke(app, ["daemon", "start"])

    assert resultado.exit_code == 0, resultado.output
    assert chamadas == [{"poll_hz": DEFAULT_POLL_HZ}]
    assert montar_a_configuracao().poll_hz == DEFAULT_POLL_HZ
    assert montar_a_configuracao(None).poll_hz == DEFAULT_POLL_HZ


def test_a_chave_nao_aparece_em_src_nem_em_docs_de_uso() -> None:
    achados = []
    for pasta in ("src", "docs/usage"):
        for arquivo in (RAIZ / pasta).rglob("*"):
            if not arquivo.is_file() or arquivo.suffix not in {".py", ".md", ".html", ".toml"}:
                continue
            if CHAVE in arquivo.read_text(encoding="utf-8", errors="ignore"):
                achados.append(str(arquivo.relative_to(RAIZ)))
    assert achados == []
