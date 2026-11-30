#!/usr/bin/env python3
"""O motivo da partida que falhou: um dono para quem grava, lê e apaga.

O `run.sh`, a condição do serviço e o instalador o usam: o motivo fica numa linha em
`$XDG_STATE_HOME/hefesto-dualsense4unix/partida-que-falhou`, o `doctor.sh` o lê e o
instalador o apaga quando a venv volta sã. Só biblioteca padrão (`python3 -I`), para rodar
com a venv quebrada. Não desenha nada.

Uso: `gravar <motivo>` | `ler` (imprime e sai 0; sai 1 sem motivo) | `limpar` | `caminho`.
"""
from __future__ import annotations

import contextlib
import os
import sys
from pathlib import Path

NOME_DO_PRODUTO = "hefesto-dualsense4unix"
NOME_DO_ARQUIVO = "partida-que-falhou"


def caminho_do_estado() -> Path:
    """O arquivo do motivo, na pasta de estado de quem roda."""
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    return Path(base) / NOME_DO_PRODUTO / NOME_DO_ARQUIVO


def gravar(motivo: str) -> Path:
    """Grava o motivo (uma linha, sem quebra no meio) e devolve o caminho."""
    alvo = caminho_do_estado()
    alvo.parent.mkdir(parents=True, exist_ok=True)
    linha = " ".join(motivo.split())
    provisorio = alvo.with_name(alvo.name + ".novo")
    provisorio.write_text(linha + "\n", encoding="utf-8")
    os.replace(provisorio, alvo)
    return alvo


def ler() -> str | None:
    """O motivo gravado, ou None se a partida não falhou (ou o arquivo está vazio)."""
    try:
        texto = caminho_do_estado().read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return texto or None


def limpar() -> None:
    """Apaga o motivo: a venv voltou sã."""
    with contextlib.suppress(FileNotFoundError):
        caminho_do_estado().unlink()


def main(argv: list[str]) -> int:
    if not argv:
        sys.stderr.write(__doc__ or "")
        return 2
    verbo, resto = argv[0], argv[1:]
    if verbo == "gravar" and resto:
        gravar(" ".join(resto))
        return 0
    if verbo == "ler" and not resto:
        motivo = ler()
        if motivo is None:
            return 1
        sys.stdout.write(motivo + "\n")
        return 0
    if verbo == "limpar" and not resto:
        limpar()
        return 0
    if verbo == "caminho" and not resto:
        sys.stdout.write(str(caminho_do_estado()) + "\n")
        return 0
    sys.stderr.write("uso: partida_que_falhou.py gravar <motivo> | ler | limpar | caminho\n")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
