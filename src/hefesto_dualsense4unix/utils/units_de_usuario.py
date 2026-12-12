from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path

NOME_DO_PRODUTO = "hefesto-dualsense4unix"

UNIT_DA_JANELA_AO_ENTRAR = f"{NOME_DO_PRODUTO}-gui-hotplug.service"

UNITS_DE_PACOTE: tuple[str, ...] = (
    f"{NOME_DO_PRODUTO}.service",
    UNIT_DA_JANELA_AO_ENTRAR,
    f"{NOME_DO_PRODUTO}-presenca.service",
)

_BIN_NATIVO = f"%h/.local/bin/{NOME_DO_PRODUTO}"
_PALAVRA_DO_BIN_NATIVO = re.compile(re.escape(_BIN_NATIVO) + r"(\S*)")
_PALAVRA_SEM_ASPA = re.compile(r"[A-Za-z0-9_./+:,=@-]+")
_MARCADOR = re.compile(r"__[A-Z][A-Z_]*__")
_CAMINHO_DO_NATIVO = "%h/.local/"


class UnitComMarcadorSobrandoError(ValueError):
    ...


def sobras(texto: str) -> list[str]:
    achadas: list[str] = []
    for linha in texto.splitlines():
        if linha.lstrip().startswith("#"):
            continue
        achadas.extend(_MARCADOR.findall(linha))
        if _CAMINHO_DO_NATIVO in linha:
            achadas.append(_CAMINHO_DO_NATIVO)
    return achadas


def _palavra_da_unit(palavra: str) -> str:
    if _PALAVRA_SEM_ASPA.fullmatch(palavra):
        return palavra
    for sinal, escrito in (("\\", "\\\\"), ('"', '\\"'), ("%", "%%"), ("$", "$$")):
        palavra = palavra.replace(sinal, escrito)
    return f'"{palavra}"'


def renderizar(texto: str, *, bin_dir: str | Path, python: str | Path) -> str:
    base = str(bin_dir).rstrip("/") or "/"
    produto = f"{base}/{NOME_DO_PRODUTO}".replace("//", "/")
    saida = _PALAVRA_DO_BIN_NATIVO.sub(lambda m: _palavra_da_unit(produto + m.group(1)), texto)
    saida = saida.replace("__PYTHON__", _palavra_da_unit(str(python)))
    restos = sobras(saida)
    if restos:
        raise UnitComMarcadorSobrandoError(
            "a unit renderizada ainda tem: " + ", ".join(sorted(set(restos)))
        )
    return saida


def renderizar_para(
    assets: Path,
    saida: Path,
    *,
    bin_dir: str | Path,
    python: str | Path,
    nomes: Iterable[str] = UNITS_DE_PACOTE,
) -> list[Path]:
    saida.mkdir(parents=True, exist_ok=True)
    escritas: list[Path] = []
    for nome in nomes:
        origem = assets / nome
        if not origem.is_file():
            raise FileNotFoundError(f"modelo de unit ausente: {origem}")
        destino = saida / nome
        destino.write_text(
            renderizar(origem.read_text(encoding="utf-8"), bin_dir=bin_dir, python=python),
            encoding="utf-8",
        )
        destino.chmod(0o644)
        escritas.append(destino)
    return escritas


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Renderiza as units systemd de usuário do Hefesto para um formato de pacote."
    )
    ap.add_argument("--assets", required=True, type=Path, help="a pasta assets/ com os modelos")
    ap.add_argument("--out", required=True, type=Path, help="onde gravar as units prontas")
    ap.add_argument("--bin-dir", required=True, help="onde o pacote põe os binários (/usr/bin)")
    ap.add_argument("--python", required=True, help="o Python que a unit da presença chama")
    ap.add_argument(
        "--unit", action="append", help="só esta unit (repetível); padrão: as de pacote"
    )
    args = ap.parse_args(argv)
    try:
        escritas = renderizar_para(
            args.assets,
            args.out,
            bin_dir=args.bin_dir,
            python=args.python,
            nomes=args.unit or UNITS_DE_PACOTE,
        )
    except (FileNotFoundError, UnitComMarcadorSobrandoError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    for caminho in escritas:
        print(caminho)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
