"""A ajuda de todo comando da linha de comando fala só do que o comando faz.

Nenhum id de sprint (como ``MIC-USB-01`` ou ``LIGHTBAR-MEDIR-O-0X08-01``) e nenhuma «mesa» no
texto de ``--help``. O id que motivou a prova: MIC-DA-MESA-ELEICAO-01 (docstring de ``_mic_led``).

MORDIDA: devolver ``(MIC-USB-01)`` ao texto do ``mic`` em ``cli/app.py``, ou o ``0-100%%`` ao
``--brightness`` do ``led``, reprova ``test_a_ajuda_de_nenhum_comando_cita_id_de_sprint``.
"""
from __future__ import annotations

import inspect
import re
from typing import Any

import pytest
import typer
from typer.testing import CliRunner

from hefesto_dualsense4unix.cli import cmd_mic
from hefesto_dualsense4unix.cli.app import app

_ID = re.compile(r"\b[A-Z][A-Z0-9]+(?:-[A-Z0-9]+)+-0[0-9]\b")
_MESA = re.compile(r"\bmesa\b", re.IGNORECASE)


def _caminhos() -> list[list[str]]:
    achados: list[list[str]] = []

    def andar(comando: Any, caminho: list[str]) -> None:
        achados.append(caminho)
        for nome, filho in getattr(comando, "commands", {}).items():
            andar(filho, [*caminho, nome])

    andar(typer.main.get_command(app), [])
    return achados


def _ajuda(caminho: list[str]) -> str:
    resultado = CliRunner().invoke(app, [*caminho, "--help"], env={"COLUMNS": "300"})
    return resultado.output


def test_a_linha_de_comando_tem_comandos_para_percorrer() -> None:
    caminhos = _caminhos()
    assert len(caminhos) > 30
    assert ["mic"] in caminhos


@pytest.mark.parametrize("caminho", _caminhos(), ids=lambda c: " ".join(c) or "raiz")
def test_a_ajuda_de_nenhum_comando_cita_id_de_sprint(caminho: list[str]) -> None:
    texto = _ajuda(caminho)
    assert not _ID.findall(texto), _ID.findall(texto)
    assert not _MESA.findall(texto)
    assert "%%" not in texto, "o click não formata a ajuda com %: o «%%» aparece dobrado"


def test_a_ajuda_do_mic_chega_inteira() -> None:
    texto = _ajuda(["mic"])
    assert "microfone" in texto
    assert "--uniq" in texto


def test_a_docstring_do_led_do_microfone_nao_cita_id() -> None:
    doc = inspect.getdoc(cmd_mic._mic_led) or ""
    assert doc
    assert not _ID.findall(doc)
    assert not _MESA.findall(doc)
