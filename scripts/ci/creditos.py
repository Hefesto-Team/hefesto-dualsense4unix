#!/usr/bin/env python3
from __future__ import annotations

import argparse
import base64
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import robo

ARQUIVO = "docs/CONTRIBUIDORES.md"
RAMO = "robo/creditos"


def quem_faz() -> set[str]:
    citacao = robo.RAIZ / "CITATION.cff"
    texto = citacao.read_text(encoding="utf-8") if citacao.is_file() else ""
    return {nome.casefold() for nome in re.findall(r"https://github\.com/([A-Za-z\d-]+)", texto)}


def humanos(prs: list[dict], desde: str = "", fora: set[str] | None = None) -> dict[str, list[int]]:
    gente: dict[str, list[int]] = {}
    fora = quem_faz() if fora is None else fora
    desde = desde if re.fullmatch(r"\d{4}-\d\d-\d\dT[\d:]+Z", desde) else ""
    for pr in prs:
        quem = pr.get("user") or {}
        nome = str(quem.get("login") or "")
        if not nome or not pr.get("merged_at") or str(pr["merged_at"]) <= desde:
            continue
        if quem.get("type") != "User" or nome.endswith("[bot]") or nome.casefold() in fora:
            continue
        gente.setdefault(nome, []).append(int(pr["number"]))
    return {nome: sorted(numeros) for nome, numeros in sorted(gente.items(), key=lambda par: par[0].casefold())}


def linhas(repo: str, gente: dict[str, list[int]]) -> list[str]:
    return [f"- [{nome}](https://github.com/{nome}): "
            + ", ".join(f"[#{n}](https://github.com/{repo}/pull/{n})" for n in numeros)
            for nome, numeros in gente.items()]


def o_arquivo(repo: str, gente: dict[str, list[int]], falas: dict[str, str]) -> str:
    return "\n".join([f"# {falas['robo.creditos-titulo']}", "", falas["robo.creditos-abre"], "", *linhas(repo, gente), ""])


def as_notas(repo: str, gente: dict[str, list[int]], falas: dict[str, str]) -> str:
    if not gente:
        return ""
    return "\n".join(["", f"### {falas['robo.creditos-na-versao']}", "", *linhas(repo, gente), ""])


def os_que_entraram(repo: str) -> list[dict]:
    return robo.todas(f"/repos/{repo}/pulls?state=closed&sort=created&direction=asc")


def propor(repo: str, texto: str, falas: dict[str, str]) -> int:
    base = robo.api("GET", f"/repos/{repo}")["default_branch"]
    topo = robo.api("GET", f"/repos/{repo}/git/ref/heads/{base}")["object"]["sha"]
    folha = robo.api("POST", f"/repos/{repo}/git/blobs",
                     {"content": base64.b64encode(texto.encode()).decode(), "encoding": "base64"})["sha"]
    arvore = robo.api("POST", f"/repos/{repo}/git/trees",
                      {"base_tree": topo, "tree": [{"path": ARQUIVO, "mode": "100644", "type": "blob", "sha": folha}]})["sha"]
    commit = robo.api("POST", f"/repos/{repo}/git/commits",
                      {"message": falas["robo.creditos-commit"], "tree": arvore, "parents": [topo]})["sha"]
    try:
        robo.api("POST", f"/repos/{repo}/git/refs", {"ref": f"refs/heads/{RAMO}", "sha": commit})
    except robo.Recusa:
        robo.api("PATCH", f"/repos/{repo}/git/refs/heads/{RAMO}", {"sha": commit, "force": True})
    dono = repo.split("/")[0]
    if not robo.api("GET", f"/repos/{repo}/pulls?state=open&head={dono}:{RAMO}"):
        robo.api("POST", f"/repos/{repo}/pulls", {"title": falas["robo.creditos-commit"], "head": RAMO, "base": base,
                                                  "body": falas["robo.creditos-abre"]})
    return 0


def principal(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    modo = ap.add_mutually_exclusive_group()
    modo.add_argument("--propor", action="store_true")
    modo.add_argument("--gravar", action="store_true")
    modo.add_argument("--notas-desde", metavar="DATA")
    a = ap.parse_args(argv)
    falas = robo.as_falas()
    try:
        prs = os_que_entraram(a.repo)
    except (robo.Recusa, OSError, KeyError) as erro:
        print(f"creditos: não li os pull requests ({erro})", file=sys.stderr)
        return 0 if a.notas_desde is not None else 1
    if a.notas_desde is not None:
        sys.stdout.write(as_notas(a.repo, humanos(prs, a.notas_desde), falas))
        return 0
    texto = o_arquivo(a.repo, humanos(prs), falas)
    destino = robo.RAIZ / ARQUIVO
    if destino.is_file() and destino.read_text(encoding="utf-8") == texto:
        print(falas["robo.creditos-em-dia"])
        return 0
    if a.gravar:
        destino.write_text(texto, encoding="utf-8")
        return 0
    if a.propor:
        return propor(a.repo, texto, falas)
    sys.stdout.write(texto)
    return 0


if __name__ == "__main__":
    sys.exit(principal())
