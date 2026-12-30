#!/usr/bin/env python3
from __future__ import annotations

import csv
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib  # type: ignore[no-redef]

RAIZ = Path(__file__).resolve().parents[2]
API = "https://api.github.com"
MARCA_DA_CHEGADA = "<!-- hefesto-chegada -->"
POR_PAGINA, PAGINAS = 100, 10
DA_CASA = ("OWNER", "MEMBER", "COLLABORATOR")
TETO_DO_COMENTARIO = 60_000
A_CASA_FALA, O_RESTO_DO_MUNDO = "pt", "en"
SO_DELA = {
    "pt": "não uma em com dos ao aos à às foi isso isto também você pelo pela mais são há os do no num numa meu minha agora",
    "en": "the and of to is this that with it when was not are an from now which fix fixes add adds my have has",
    "es": "el los las y del es cuando esto está también más pero al lo sin mi ahora hay fue desde ya",
    "outra": "le les des et est une dans pour avec du sur pas cette der die und ist nicht ein eine mit für auf von wird "
             "il della che di per sono gli nel è het een van niet voor nie się jest że ve bir bu için och att inte",
}


class Recusa(Exception):
    pass


def api(metodo: str, caminho: str, corpo: object = None,
        aceita: str = "application/vnd.github+json") -> object:
    pedido = urllib.request.Request(
        caminho if caminho.startswith("https://") else f"{API}{caminho}", method=metodo,
        data=None if corpo is None else json.dumps(corpo).encode(),
        headers={"Accept": aceita, "Authorization": f"Bearer {os.environ['GH_TOKEN']}",
                 "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "conferencia"})
    try:
        with urllib.request.urlopen(pedido, timeout=60) as resposta:
            bruto = resposta.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as erro:
        raise Recusa(f"{metodo} {caminho}: {erro.code} {erro.read().decode('utf-8', 'replace')[:300]}") from erro
    return json.loads(bruto) if bruto and "json" in aceita else bruto


def todas(caminho: str) -> list[dict]:
    achados: list[dict] = []
    for pagina in range(1, PAGINAS + 1):
        lote = api("GET", f"{caminho}{'&' if '?' in caminho else '?'}per_page={POR_PAGINA}&page={pagina}")
        achados += lote
        if len(lote) < POR_PAGINA:
            break
    return achados


def as_falas(lingua: str = A_CASA_FALA) -> dict[str, str]:
    with (RAIZ / "docs/data/mensagens.csv").open(encoding="utf-8", newline="") as aberto:
        return {linha["id"]: linha.get(lingua) or linha["pt"] for linha in csv.DictReader(aberto)}


def as_linguas() -> dict[str, str]:
    lista = tomllib.loads((RAIZ / "docs/data/linguas.toml").read_text(encoding="utf-8"))
    nomes = {lingua["sigla"].partition("_")[0]: lingua["nome"] for lingua in lista["lingua"]}
    return {sigla: nomes[sigla] for sigla in (A_CASA_FALA, *lista["documentos"]["linguas"])}


def escrito_por_quem_enviou(pr: dict) -> str:
    modelo = RAIZ / ".github/PULL_REQUEST_TEMPLATE.md"
    do_modelo = {linha.strip() for linha in modelo.read_text(encoding="utf-8").splitlines()} if modelo.is_file() else set()
    corpo = "\n".join(linha for linha in (pr.get("body") or "").splitlines()
                      if re.sub(r"^- \[[xX]\]", "- [ ]", linha.strip()) not in do_modelo)
    return re.sub(r"<!--.*?-->|```.*?```|`[^`]*`|https?://\S+", " ", f"{pr.get('title') or ''}\n{corpo}", flags=re.S)


def lingua_do_pr(pr: dict) -> str:
    if (pr.get("user") or {}).get("type") == "Bot":
        return A_CASA_FALA
    palavras = re.findall(r"[^\W\d_]+", escrito_por_quem_enviou(pr).lower())
    letras = "".join(palavras)
    if sum(letra > "\u024f" for letra in letras) * 3 > len(letras):
        return O_RESTO_DO_MUNDO
    contas = {lingua: sum(p in dela.split() for p in palavras) for lingua, dela in SO_DELA.items()}
    segunda, primeira = sorted(contas, key=lambda lingua: contas[lingua])[-2:]
    if contas[primeira] >= 2 and contas[primeira] > contas[segunda]:
        return primeira if primeira in as_linguas() else O_RESTO_DO_MUNDO
    return O_RESTO_DO_MUNDO if len(palavras) >= 25 and not contas[primeira] else A_CASA_FALA


def nas_linguas(pr: dict, marca: str, dizer: Callable[[dict[str, str]], str]) -> str:
    nomes, lingua = as_linguas(), lingua_do_pr(pr)
    ditos = {sigla: dizer(as_falas(sigla)).removeprefix(marca).strip() for sigla in nomes}
    na_dela = f"{marca}\n\n{ditos.pop(lingua)}"
    inteiro = "\n\n".join([na_dela, *(f"<details><summary>{nomes[sigla]}</summary>\n\n{dito}\n\n</details>"
                                      for sigla, dito in ditos.items())])
    return inteiro if len(inteiro) <= TETO_DO_COMENTARIO else na_dela


def linha_do_mailmap(pr: dict) -> str:
    usuario = pr["user"]
    linha = f"{usuario['login']} <{usuario['id']}+{usuario['login']}@users.noreply.github.com>"
    mailmap = RAIZ / ".mailmap"
    ja = mailmap.read_text(encoding="utf-8") if mailmap.is_file() else ""
    return "" if linha.split("<")[1] in ja else linha


def comentar_uma_vez(repo: str, numero: int, corpo: str, marca: str) -> None:
    for c in todas(f"/repos/{repo}/issues/{numero}/comments"):
        if marca in (c.get("body") or "") and (c.get("user") or {}).get("type") == "Bot":
            return
    api("POST", f"/repos/{repo}/issues/{numero}/comments", {"body": corpo})


def chegada() -> int:
    evento = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    pr, repo = evento["pull_request"], evento["repository"]["full_name"]
    if pr.get("author_association") in DA_CASA or pr["user"].get("type") == "Bot":
        return 0
    autor = pr["user"]["login"]
    if evento.get("action") == "closed":
        if pr.get("merged"):
            corpo = nas_linguas(pr, "", lambda falas: falas["robo.entrou"].format(autor=autor))
            api("POST", f"/repos/{repo}/issues/{pr['number']}/comments", {"body": corpo.strip()})
        return 0
    donos = RAIZ / ".github/CODEOWNERS"
    equipe = sorted(set(re.findall(r"(?<!\S)@[\w./-]+", donos.read_text(encoding="utf-8")))) if donos.is_file() else []
    linha = linha_do_mailmap(pr)
    corpo = nas_linguas(pr, MARCA_DA_CHEGADA, lambda falas: "\n\n".join([
        falas["robo.ola"].format(autor=autor), falas["robo.espera"], *([falas["robo.mailmap"].format(linha=linha)] if linha else []),
        f"{' '.join(equipe)} {falas['robo.equipe']}".strip()]))
    comentar_uma_vez(repo, pr["number"], corpo, MARCA_DA_CHEGADA)
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["chegada"]:
        sys.exit(chegada())
    sys.exit("uso: robo.py chegada")
