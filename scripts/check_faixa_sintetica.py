#!/usr/bin/env python3
"""Falha se uma faixa de MAC SINTÉTICA de teste aparecer no `config_dir()` real.

Uso:
    python3 scripts/check_faixa_sintetica.py             # --arvore (default)
    python3 scripts/check_faixa_sintetica.py --casa      # o config_dir() real
    python3 scripts/check_faixa_sintetica.py --config-dir /algum/lugar
    python3 scripts/check_faixa_sintetica.py --arvore --raiz /outra/arvore
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hefesto_dualsense4unix.core.faixa_sintetica import (
    FAIXAS_SINTETICAS,
    e_endereco_sintetico,
)


def _padrao_para(faixa: str) -> re.Pattern[str]:
    a, b, c = faixa[0:2], faixa[2:4], faixa[4:6]
    return re.compile(rf"(?i){a}:?{b}:?{c}(?::?[0-9a-f]{{2}}){{0,3}}")


_PADROES = {faixa: _padrao_para(faixa) for faixa in FAIXAS_SINTETICAS}

_EXTENSOES_VARRIDAS = {".json", ".txt", ".log", ".conf", ".ini", ""}


def _vale_varrer(caminho: Path) -> bool:
    if not caminho.suffixes:
        return "" in _EXTENSOES_VARRIDAS
    return any(s.lower() in _EXTENSOES_VARRIDAS for s in caminho.suffixes)


def _config_dir() -> Path:
    from hefesto_dualsense4unix.utils.xdg_paths import config_dir

    return config_dir()


def achados(diretorio: Path) -> list[str]:
    linhas: list[str] = []
    if not diretorio.is_dir():
        return linhas
    for caminho in sorted(diretorio.rglob("*")):
        if not caminho.is_file():
            continue
        if not _vale_varrer(caminho):
            continue
        try:
            texto = caminho.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for numero, linha_texto in enumerate(texto.splitlines(), start=1):
            for faixa, padrao in _PADROES.items():
                for m in padrao.finditer(linha_texto):
                    linhas.append(
                        f"  {caminho}:{numero}: faixa sintética '{faixa}' -> {m.group(0)!r}"
                    )
    return linhas


def enderecos(diretorio: Path) -> set[str]:
    vistos: set[str] = set()
    for linha in achados(diretorio):
        cabeca, _, cauda = linha.rpartition(" -> ")
        caminho = cabeca.strip().split(":")[0]
        valor = cauda.strip().strip("'\"").replace(":", "").lower()
        vistos.add(f"{caminho}::{valor}")
    return vistos


NOMES_DE_TEMPO_DE_EXECUCAO = (
    "controllers.json",
    "controller_masks.json",
    "maquina.json",
    "gui_preferences.json",
    "session.json",
    "active_profile.txt",
    "steam_input_apps.txt",
)

_ARVORE_IGNORADA = ("tests", "docs", ".git", "captures", "examples")


def achados_na_arvore(raiz: Path) -> list[str]:
    linhas: list[str] = []
    for nome in NOMES_DE_TEMPO_DE_EXECUCAO:
        for caminho in sorted(raiz.rglob(nome + "*")):
            if not caminho.is_file():
                continue
            if not _vale_varrer(caminho):
                continue
            relativo = caminho.relative_to(raiz)
            if relativo.parts and relativo.parts[0] in _ARVORE_IGNORADA:
                continue
            try:
                texto = caminho.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for numero, linha_texto in enumerate(texto.splitlines(), start=1):
                for faixa, padrao in _PADROES.items():
                    for m in padrao.finditer(linha_texto):
                        linhas.append(
                            f"  {relativo}:{numero}: faixa sintética "
                            f"'{faixa}' -> {m.group(0)!r}"
                        )
    return linhas


def limpar(diretorio: Path) -> list[str]:
    alvo = diretorio / "controllers.json"
    if not alvo.is_file():
        return []
    try:
        dados = json.loads(alvo.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(dados, dict) or not isinstance(dados.get("order"), list):
        return []
    antes = dados["order"]
    depois = [
        e
        for e in antes
        if not (isinstance(e, dict) and e_endereco_sintetico(e.get("addr")))
    ]
    if len(depois) == len(antes):
        return []
    tirados = [
        e["addr"] for e in antes if e not in depois and isinstance(e, dict)
    ]
    dados["order"] = depois
    tmp = alvo.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(dados, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(alvo)
    return [f"  tirado da fila: {a}" for a in tirados]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config-dir",
        type=Path,
        default=None,
        help="diretório a varrer (o modo explícito; usado pelos testes)",
    )
    parser.add_argument(
        "--casa",
        action="store_true",
        help="varre o config_dir() REAL desta máquina (opt-in — ver o cabeçalho)",
    )
    parser.add_argument(
        "--arvore",
        action="store_true",
        help="varre a árvore versionada (é o DEFAULT quando nada é pedido)",
    )
    parser.add_argument(
        "--limpar",
        action="store_true",
        help="TIRA a faixa sintética da fila do controllers.json (com --casa)",
    )
    parser.add_argument(
        "--raiz",
        type=Path,
        default=None,
        help="a raiz da árvore a varrer no modo --arvore (padrão: a deste script)",
    )
    args = parser.parse_args(argv)

    if args.config_dir is None and not args.casa:
        raiz = (
            args.raiz.resolve()
            if args.raiz is not None
            else Path(__file__).resolve().parents[1]
        )
        encontrados = achados_na_arvore(raiz)
        if encontrados:
            print(f"FAIL: artefato de tempo de execução versionado em '{raiz}':")
            print("\n".join(encontrados))
            print(
                "  Estes arquivos são do `config_dir()`, não da árvore. Um "
                "deles aqui, com faixa de fixture dentro, é o mesmo vazamento "
                "de T-06 atravessando outra porta. Apague o artefato do "
                "versionamento (e ponha o caminho no .gitignore)."
            )
            return 1
        print(f"OK: nenhum artefato de tempo de execução versionado em '{raiz}'.")
        return 0

    diretorio = args.config_dir if args.config_dir is not None else _config_dir()
    if args.limpar:
        tirados = limpar(diretorio)
        if tirados:
            print(f"LIMPO: faixa sintética tirada da fila em '{diretorio}':")
            print("\n".join(tirados))
        else:
            print(f"OK: nada a limpar em '{diretorio}'.")
        return 0
    encontrados = achados(diretorio)

    if encontrados:
        print(f"FAIL: faixa sintética de teste encontrada em '{diretorio}':")
        print("\n".join(encontrados))
        print(
            "  Isto é a mesa de produção, não um fixture de teste. Um teste que "
            "escreveu aqui não está isolado do ambiente real — corrija o teste "
            "para usar um config_dir() dublê (tmp_path + XDG_CONFIG_HOME), não "
            "apague o achado às cegas: a decisão sobre o que já está gravado é "
            "de quem é dono da máquina."
        )
        return 1

    print(f"OK: nenhuma faixa sintética em '{diretorio}'.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
