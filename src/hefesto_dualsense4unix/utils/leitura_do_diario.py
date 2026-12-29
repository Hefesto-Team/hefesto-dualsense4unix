from __future__ import annotations

import ast
import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from hefesto_dualsense4unix.utils.logging_config import geracoes_do_registro

A_SUBIDA = "daemon_starting"

_COM_HORA = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\S*)\s+(.*)", re.DOTALL)
_COM_NIVEL = re.compile(r"\[(\w+)\s*\]\s+(.*)", re.DOTALL)
_PEDACO = re.compile(
    r"""'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"|\s+|[^\s'"()\[\]{}]+|.""", re.DOTALL
)
_ENDERECO_SO_DE_ALGARISMOS = re.compile(r"\d{12}")
_FIM_DA_LINHA = re.compile(r"[\n\0]+")
_CAMPO = re.compile(r"([^\s=]+)=(.*)", re.DOTALL)


@dataclass(frozen=True)
class LinhaDoDiario:
    quando: str
    nivel: str | None
    evento: str
    campos: dict[str, Any] = field(default_factory=dict)

    @property
    def vezes(self) -> int:
        vezes = self.campos.get("vezes")
        return vezes if type(vezes) is int else 1


def _valor(texto: str) -> Any:
    if _ENDERECO_SO_DE_ALGARISMOS.fullmatch(texto):
        return texto
    try:
        valor = ast.literal_eval(texto)
        return json.loads(json.dumps(valor, default=repr)) if repr(valor) == texto else texto
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return texto


def _palavras(texto: str, junta: bool = True) -> Iterator[str]:
    palavra, fundo = "", 0
    for pedaco in _PEDACO.findall(texto):
        if pedaco.isspace() and not fundo:
            yield palavra
            palavra = ""
            continue
        if junta:
            fundo = max(0, fundo + (pedaco in "([{") - (pedaco in ")]}"))
        palavra += pedaco
    if fundo:
        yield from _palavras(palavra, junta=False)
    else:
        yield palavra


def _do_texto(quando: str, resto: str) -> LinhaDoDiario:
    achado = _COM_NIVEL.fullmatch(resto)
    if achado is None:
        return LinhaDoDiario(quando, None, resto.strip())
    evento: list[str] = []
    campos: dict[str, Any] = {}
    for palavra in _palavras(achado[2]):
        campo = _CAMPO.fullmatch(palavra)
        if campo is not None:
            campos[campo[1]] = _valor(campo[2])
        elif palavra and not campos:
            evento.append(palavra)
    return LinhaDoDiario(quando, achado[1], " ".join(evento), campos)


def _do_json(quando: str, texto: str) -> LinhaDoDiario | None:
    try:
        campos = json.loads(texto)
    except ValueError:
        return None
    if not isinstance(campos, dict) or "event" not in campos:
        return None
    evento, nivel = str(campos.pop("event")), campos.pop("level", None)
    return LinhaDoDiario(str(campos.pop("timestamp", quando)), nivel, evento, campos)


def ler_a_linha(texto: str) -> LinhaDoDiario | None:
    achado = _COM_HORA.fullmatch(texto.rstrip())
    quando, resto = (achado[1], achado[2]) if achado else ("", texto.strip())
    lida = _do_json(quando, resto) if resto.startswith("{") else None
    if lida is None and achado is not None:
        return _do_texto(quando, resto)
    return lida


def ler_o_diario(caminho: Path, ate: str = "") -> list[LinhaDoDiario]:
    geracoes = [c for c in geracoes_do_registro(caminho) if c.is_file()]
    if not geracoes:
        raise FileNotFoundError(caminho)
    vida: list[LinhaDoDiario] = []
    for geracao in geracoes:
        gravado = geracao.read_text(encoding="utf-8", errors="replace")
        for texto in reversed(_FIM_DA_LINHA.split(gravado)):
            linha = ler_a_linha(texto)
            if linha is None or (ate and linha.quando > ate):
                continue
            vida.append(linha)
            if linha.evento == A_SUBIDA:
                return vida[::-1]
    return vida[::-1]


__all__ = ["A_SUBIDA", "LinhaDoDiario", "ler_a_linha", "ler_o_diario"]
