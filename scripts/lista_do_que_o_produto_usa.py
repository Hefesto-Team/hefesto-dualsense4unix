#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from importlib import metadata
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
LINHA = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==([^\s;\\]+)\s*(?:;\s*(.+?))?\s*\\?$")
LICENCA_SOLTA_MAXIMA = 100


def _canonico(nome: str) -> str:
    return re.sub(r"[-_.]+", "-", nome).lower()


def ler_a_trava(caminho: Path) -> list[tuple[str, str, str]]:
    travadas = []
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        casou = LINHA.match(linha.strip())
        if casou:
            travadas.append((casou.group(1), casou.group(2), casou.group(3) or ""))
    return travadas


def _licenca_instalada(nome: str, versao: str) -> list[dict]:
    try:
        distribuicao = metadata.distribution(nome)
    except metadata.PackageNotFoundError:
        return []
    if distribuicao.version != versao:
        return []
    dados = distribuicao.metadata
    expressao = (dados.get("License-Expression") or "").strip()
    if expressao:
        return [{"expression": expressao}]
    solta = (dados.get("License") or "").strip()
    if solta and "\n" not in solta and len(solta) <= LICENCA_SOLTA_MAXIMA:
        return [{"license": {"name": solta}}]
    for classificador in dados.get_all("Classifier") or []:
        if classificador.startswith("License ::") and classificador.count("::") >= 2:
            return [{"license": {"name": classificador.rsplit("::", 1)[1].strip()}}]
    return []


def _componente(nome: str, versao: str, marcador: str) -> dict:
    canonico = _canonico(nome)
    componente = {
        "type": "library",
        "bom-ref": f"pkg:pypi/{canonico}@{versao}" + (f"?marcador={marcador}" if marcador else ""),
        "name": canonico,
        "version": versao,
        "purl": f"pkg:pypi/{canonico}@{versao}",
        "externalReferences": [
            {"type": "distribution", "url": f"https://pypi.org/project/{canonico}/{versao}/"}],
    }
    licencas = _licenca_instalada(nome, versao)
    if licencas:
        componente["licenses"] = licencas
    if marcador:
        componente["properties"] = [{"name": "python:marcador", "value": marcador}]
    return componente


def montar(trava: Path, pyproject: Path) -> dict:
    projeto = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]
    linhas = ler_a_trava(trava)
    produto = {"type": "application", "name": projeto["name"], "version": projeto["version"]}
    if projeto.get("license"):
        produto["licenses"] = [{"expression": projeto["license"]}]
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {"component": produto},
        "components": [_componente(*linha) for linha in linhas],
    }


def main(argv: list[str] | None = None) -> int:
    partes = argparse.ArgumentParser(description="lista CycloneDX do que o produto usa, lida da trava")
    partes.add_argument("--trava", type=Path, default=RAIZ / "travas-python.txt")
    partes.add_argument("--pyproject", type=Path, default=RAIZ / "pyproject.toml")
    partes.add_argument("--saida", type=Path, required=True)
    args = partes.parse_args(argv)
    if not args.trava.is_file():
        print(f"a trava {args.trava} não existe", file=sys.stderr)
        return 2
    lista = montar(args.trava, args.pyproject)
    if not lista["components"]:
        print(f"a trava {args.trava} não tem nenhuma linha nome==versão", file=sys.stderr)
        return 2
    args.saida.parent.mkdir(parents=True, exist_ok=True)
    args.saida.write_text(json.dumps(lista, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(lista['components'])} componentes em {args.saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
