#!/usr/bin/env python3
from __future__ import annotations

import base64
import csv
import fnmatch
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib  # type: ignore[no-redef]

RAIZ = Path(__file__).resolve().parents[2]
API = "https://api.github.com"
MARCA = "<!-- hefesto-conferencia -->"
MARCA_DA_CHEGADA = "<!-- hefesto-chegada -->"
STATUS_DAS_LISTAS = "Listas em segredo"
TETO_DE_ARQUIVOS = 80
TETO_DE_BYTES = 2_000_000
LINHAS_POR_ITEM = 15
POR_PAGINA, PAGINAS = 100, 10
ARQUIVO_VAZIO = "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"
GERADOS = ("docs/data/mapa-da-suite.csv", "docs/data/mapa-da-bancada.csv", "docs/data/passos-da-bancada.csv",
           "docs/CONTRIBUIDORES.md")
VEDADOS = (".github/", ".git/")
DE_DEPENDENCIA = ("pyproject.toml", "constraints.txt", "travas-python.txt", "requirements*.txt")
DEPENDABOT = "dependabot[bot]"
GRAVADO_PELO_GITHUB = "web-flow"
DA_CASA = ("OWNER", "MEMBER", "COLLABORATOR")
PEQUENA = re.compile(r"^\s*update-type:\s*version-update:semver-(patch|minor|major)\s*$", re.M)
JA_PODE_ENTRAR = re.compile(r"\b(clean|unstable) status\b", re.I)
ESTADOS = ("ok", "recibo", "consertado", "aviso", "trava", "lembrete", "nao-medido")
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


def api(metodo: str, caminho: str, corpo: object = None, token: str | None = None,
        aceita: str = "application/vnd.github+json") -> object:
    pedido = urllib.request.Request(
        caminho if caminho.startswith("https://") else f"{API}{caminho}", method=metodo,
        data=None if corpo is None else json.dumps(corpo).encode(),
        headers={"Accept": aceita, "Authorization": f"Bearer {token or os.environ['GH_TOKEN']}",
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


def limpar(texto: object, teto: int = 200) -> str:
    texto = re.sub(r"[\x00-\x08\x0a-\x1f\x7f\u2028\u2029]", " ", str(texto))
    return texto.replace("`", "'").replace("@", "(a)").replace("<", "‹").replace(">", "›")[:teto]


def no_endereco(texto: str) -> str:
    return urllib.parse.quote(texto, safe="/:")


def achar_o_pr(repo: str, corrida: dict) -> dict | None:
    dono = (corrida.get("head_repository") or {}).get("full_name", "")
    ramo, sha = corrida.get("head_branch") or "", corrida.get("head_sha") or ""
    if not dono or not ramo or not sha:
        return None
    abertos = api("GET", f"/repos/{repo}/pulls?state=open&head={no_endereco(dono.split('/')[0] + ':' + ramo)}&per_page=100")
    for pr in abertos:
        if pr["head"]["sha"] == sha and (pr["head"].get("repo") or {}).get("full_name") == dono:
            return pr
    return None


def validar_manifesto(manifesto: object, pasta: Path, do_pr: set[str], modos: dict[str, str]) -> dict[str, bytes | None]:
    if not isinstance(manifesto, list) or len(manifesto) > TETO_DE_ARQUIVOS:
        raise Recusa("o manifesto não é uma lista ou passa do teto de arquivos")
    if (pasta / "arquivos").is_symlink():
        raise Recusa("a pasta do conserto não é uma pasta comum")
    raiz = (pasta / "arquivos").resolve()
    aceitos: dict[str, bytes | None] = {}
    for entrada in manifesto:
        caminho = entrada.get("caminho") if isinstance(entrada, dict) else None
        if not isinstance(caminho, str) or not caminho or caminho != os.path.normpath(caminho):
            raise Recusa("caminho que não é texto ou não está na forma direta")
        if caminho.startswith(("/", "..")) or "\\" in caminho or "\n" in caminho or ".." in caminho.split("/"):
            raise Recusa(f"caminho que sai da árvore: {limpar(caminho)}")
        if caminho.startswith(VEDADOS) or caminho in aceitos:
            raise Recusa(f"caminho que o robô não grava: {limpar(caminho)}")
        if caminho not in do_pr and not any(fnmatch.fnmatchcase(caminho, g) for g in GERADOS):
            raise Recusa(f"arquivo que o pull request não mexe e que não é gerado: {limpar(caminho)}")
        if modos.get(caminho, "100644") not in ("100644", "100755"):
            raise Recusa(f"o caminho não é um arquivo comum: {limpar(caminho)}")
        if entrada.get("apagar") is True:
            if caminho not in do_pr:
                raise Recusa(f"o robô só apaga arquivo que o pull request trouxe: {limpar(caminho)}")
            aceitos[caminho] = None
            continue
        alvo = raiz / caminho
        if alvo.is_symlink() or not alvo.is_file() or raiz not in alvo.resolve().parents:
            raise Recusa(f"o arquivo do conserto não é um arquivo comum: {limpar(caminho)}")
        dados = alvo.read_bytes()
        if len(dados) > TETO_DE_BYTES or hashlib.sha256(dados).hexdigest() != entrada.get("sha256"):
            raise Recusa(f"tamanho ou resumo que não confere: {limpar(caminho)}")
        aceitos[caminho] = dados
    return aceitos


def gravar(repo: str, ramo: str, sha: str, arquivos: dict[str, bytes | None], modos: dict[str, str], token: str) -> str:
    folhas = []
    for caminho, dados in sorted(arquivos.items()):
        folha = {"path": caminho, "mode": modos.get(caminho, "100644"), "type": "blob"}
        if dados is None:
            folha["sha"] = None
        else:
            folha["sha"] = api("POST", f"/repos/{repo}/git/blobs",
                               {"content": base64.b64encode(dados).decode(), "encoding": "base64"}, token)["sha"]
        folhas.append(folha)
    arvore = api("POST", f"/repos/{repo}/git/trees", {"base_tree": sha, "tree": folhas}, token)["sha"]
    commit = api("POST", f"/repos/{repo}/git/commits",
                 {"message": "style(conferência): o conserto automático do que o robô sabe corrigir", "tree": arvore,
                  "parents": [sha]}, token)["sha"]
    api("PATCH", f"/repos/{repo}/git/refs/heads/{no_endereco(ramo)}", {"sha": commit, "force": False}, token)
    return commit


def pequeno_do_dependabot(pr: dict, commits: list[dict], arquivos: list[str]) -> bool:
    if pr["user"]["login"] != DEPENDABOT or pr["user"].get("type") != "Bot" or not commits or not arquivos:
        return False
    tipos: list[str] = []
    for c in commits:
        if (c.get("author") or {}).get("login") != DEPENDABOT:
            return False
        if not ((c.get("commit") or {}).get("verification") or {}).get("verified"):
            return False
        if ((c.get("committer") or {}).get("login") != GRAVADO_PELO_GITHUB
                or (c["commit"].get("committer") or {}).get("email") != "noreply@github.com"):
            return False
        tipos += PEQUENA.findall(c["commit"].get("message", ""))
    if not tipos or "major" in tipos:
        return False
    return all(any(fnmatch.fnmatchcase(a, g) for g in DE_DEPENDENCIA) for a in arquivos)


def trechos_que_nao_vieram(mudados: list[dict]) -> list[str]:
    faltam = [f"{a.get('filename')}: o trecho mudado" for a in mudados
              if a.get("patch") is None and a.get("status") != "removed" and a.get("sha") != ARQUIVO_VAZIO
              and not (a.get("status") == "renamed" and a.get("changes") == 0)]
    return faltam + ["o resto da lista de arquivos"] * (len(mudados) >= POR_PAGINA * PAGINAS)


def campos_que_nao_vieram(commits: list[dict]) -> list[str]:
    faltam = []
    for c in commits:
        dentro = c.get("commit") or {}
        campos = {"o autor": (c.get("author") or {}).get("login"), "quem gravou": (c.get("committer") or {}).get("login"),
                  "o endereço de quem gravou": (dentro.get("committer") or {}).get("email"),
                  "a assinatura": (dentro.get("verification") or {}).get("verified"), "a mensagem": dentro.get("message")}
        faltam += [f"{str(c.get('sha'))[:10]}: {campo}" for campo, valor in campos.items() if valor is None]
    return faltam


def os_rotulos(arquivos: list[str]) -> list[str]:
    alvo = RAIZ / ".github/labeler.yml"
    if not alvo.is_file():
        return []
    achados, rotulo = [], ""
    for linha in alvo.read_text(encoding="utf-8").splitlines():
        if m := re.match(r'^"(.+)":\s*$', linha):
            rotulo = m.group(1)
        elif ((m := re.match(r'^\s+- "(.+)"\s*$', linha)) and rotulo and rotulo not in achados
              and any(fnmatch.fnmatchcase(a, m.group(1).replace("**", "*")) for a in arquivos)):
            achados.append(rotulo)
    return achados


def linha_do_mailmap(pr: dict) -> str:
    usuario = pr["user"]
    if pr.get("author_association") in DA_CASA or usuario.get("type") == "Bot":
        return ""
    linha = f"{usuario['login']} <{usuario['id']}+{usuario['login']}@users.noreply.github.com>"
    mailmap = RAIZ / ".mailmap"
    ja = mailmap.read_text(encoding="utf-8") if mailmap.is_file() else ""
    return "" if linha.split("<")[1] in ja else linha


def os_itens(relato: object) -> list[dict]:
    itens = relato.get("itens") if isinstance(relato, dict) else None
    return [item for item in itens if isinstance(item, dict)] if isinstance(itens, list) else []


def compor(relato: object, falas: dict[str, str], conserto: str, mailmap: str = "", listas: str = "",
           conclusao: str = "success", faltam: list[str] | None = None) -> str:
    grupos: dict[str, list[str]] = {}
    vistos: set[str] = set()
    for item in os_itens(relato):
        if item.get("id") not in falas or item.get("estado") not in ESTADOS or item["id"] in vistos:
            continue
        vistos.add(item["id"])
        linhas = item.get("detalhe") if isinstance(item.get("detalhe"), list) else []
        if item.get("nota") and item["estado"] == "nao-medido":
            linhas = [item["nota"], *linhas]
        detalhe = [limpar(x) for x in linhas[:LINHAS_POR_ITEM] if isinstance(x, str)]
        bloco = f"- **{item['id']}**: {falas[item['id']]}"
        if detalhe:
            bloco += "\n\n  ```\n" + "\n".join(f"  {x}" for x in detalhe) + "\n  ```"
        grupos.setdefault(item["estado"], []).append(bloco)
    partes = [MARCA]
    if listas == "vermelho":
        grupos.setdefault("trava", []).append(f"- **autoria**: {falas['autoria']}")
    if conclusao != "success" and not grupos.get("trava"):
        grupos["trava"] = [f"- {falas['robo.inacabada']}"]
    if grupos.get("trava"):
        partes += [f"### {falas['robo.falta']}", *grupos["trava"]]
    if grupos.get("consertado"):
        titulo = {"gravado": "robo.consertei", "gravado-sem-corrida": "robo.consertei"}.get(conserto, "robo.conserte")
        partes += [f"### {falas[titulo]}", *grupos["consertado"]]
        if conserto == "gravado-sem-corrida":
            partes.append(falas["robo.consertei-espera"])
    if faltam:
        vistas = "\n".join(f"  {limpar(x)}" for x in faltam[:LINHAS_POR_ITEM])
        partes.append(f"### {falas['robo.nao-conferido']}\n\n  ```\n{vistas}\n  ```")
    if not grupos.get("trava") and not faltam and (not grupos.get("consertado") or conserto.startswith("gravado")):
        partes.insert(1, f"### {falas['robo.verde']}")
    for estado, titulo in (("lembrete", "robo.revisao"), ("aviso", "robo.avisos"), ("nao-medido", "robo.nao-medido")):
        if grupos.get(estado):
            partes += [f"<details><summary>{falas[titulo]}</summary>\n", *grupos[estado], "\n</details>"]
    if mailmap:
        partes.append(falas["robo.mailmap"].format(linha=mailmap))
    partes.append(f"<sub>{falas['robo.rodape']}</sub>")
    return "\n\n".join(partes)


def comentar(repo: str, numero: int, corpo: str, marca: str = MARCA, so_uma_vez: bool = False) -> None:
    for c in todas(f"/repos/{repo}/issues/{numero}/comments"):
        if marca in (c.get("body") or "") and (c.get("user") or {}).get("type") == "Bot":
            if not so_uma_vez and c["body"] != corpo:
                api("PATCH", f"/repos/{repo}/issues/comments/{c['id']}", {"body": corpo})
            return
    api("POST", f"/repos/{repo}/issues/{numero}/comments", {"body": corpo})


def as_listas(repo: str, sha: str, remendos: list[str], faltam: list[str]) -> str:
    if not os.environ.get("AUTORIA_VEDADOS", "").strip():
        return ""
    novas = "\n".join(linha[1:] for remendo in remendos for linha in remendo.splitlines()
                      if linha.startswith("+") and not linha.startswith("+++"))
    feito = subprocess.run([sys.executable, "-I", str(RAIZ / "scripts/check_autoria.py"), "texto", "--conteudo"],
                           input=novas, text=True, capture_output=True, cwd=RAIZ, check=False)
    estado = "vermelho" if feito.returncode else "nao-conferido" if faltam else "verde"
    situacao, dito = {"verde": ("success", "nenhum termo das listas"),
                      "vermelho": ("failure", "há termo de uma lista guardada em segredo"),
                      "nao-conferido": ("error", "não conferido: o GitHub não mandou todo o trecho mudado")}[estado]
    try:
        api("POST", f"/repos/{repo}/statuses/{sha}", {
            "state": situacao, "context": STATUS_DAS_LISTAS, "description": dito})
    except Recusa as erro:
        print(f"robo: o status das listas não foi gravado: {erro}")
    return estado


def aprovado_pela_equipe(repo: str, pr: dict) -> bool:
    ultima: dict[str, dict] = {}
    for r in todas(f"/repos/{repo}/pulls/{pr['number']}/reviews"):
        quem = (r.get("user") or {}).get("login") or ""
        if (quem and quem != pr["user"]["login"] and r.get("author_association") in DA_CASA
                and r.get("state") in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED")):
            ultima[quem] = r
    if any(r["state"] == "CHANGES_REQUESTED" for r in ultima.values()):
        return False
    return any(r["state"] == "APPROVED" and r.get("commit_id") == pr["head"]["sha"] for r in ultima.values())


def entrar(repo: str, pr: dict, pequeno: bool, token_do_app: str) -> str:
    if pequeno and token_do_app:
        try:
            api("PUT", f"/repos/{repo}/pulls/{pr['number']}/merge",
                {"merge_method": "squash", "sha": pr["head"]["sha"]}, token_do_app)
            return "entrou (atualização pequena, pelo aplicativo)"
        except Recusa as erro:
            print(f"robo: a entrada direta não passou, segue a entrada automática: {erro}")
    consulta = ("mutation($id: ID!) { enablePullRequestAutoMerge(input: {pullRequestId: $id, mergeMethod: SQUASH}) "
                "{ clientMutationId } }")
    try:
        resposta = api("POST", "/graphql", {"query": consulta, "variables": {"id": pr["node_id"]}},
                       token_do_app or None)
    except Recusa as erro:
        return f"entrada automática não ligada: {erro}"
    if isinstance(resposta, dict) and resposta.get("errors"):
        motivo = str(resposta["errors"][0].get("message", ""))
        if JA_PODE_ENTRAR.search(motivo) and aprovado_pela_equipe(repo, pr):
            try:
                api("PUT", f"/repos/{repo}/pulls/{pr['number']}/merge", {"merge_method": "squash", "sha": pr["head"]["sha"]})
                return "entrou (a aprovação da equipe chegou antes do verde)"
            except Recusa as erro:
                return f"a entrada não passou: {erro}"
        return f"entrada automática não ligada: {limpar(motivo)}"
    return "entrada automática ligada (squash)"


def aplicar(entrada: Path) -> int:
    evento = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    corrida, repo = evento["workflow_run"], evento["repository"]["full_name"]
    token_do_app = os.environ.get("APP_TOKEN", "").strip()
    pr = achar_o_pr(repo, corrida)
    if pr is None:
        print("robo: nenhum pull request aberto com esta cabeça; outra corrida cuida do commit novo")
        return 0
    numero, sha, ramo = pr["number"], pr["head"]["sha"], pr["head"]["ref"]
    do_ramo = pr["head"]["repo"]["full_name"]
    conclusao = corrida.get("conclusion") or ""
    if conclusao == "action_required":
        comentar(repo, numero, nas_linguas(pr, MARCA, lambda falas: falas["robo.espera"]))
        return 0
    mudados = todas(f"/repos/{repo}/pulls/{numero}/files")
    nomes = [a["filename"] for a in mudados]
    commits = todas(f"/repos/{repo}/pulls/{numero}/commits")
    try:
        relato = json.loads((entrada / "relato.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        relato = {}
    faltam = trechos_que_nao_vieram(mudados)
    listas = as_listas(repo, sha, [a.get("patch") or "" for a in mudados], faltam)
    if pr["user"]["login"] == DEPENDABOT:
        faltam += campos_que_nao_vieram(commits)
    conserto = ""
    try:
        manifesto = json.loads((entrada / "conserto/manifesto.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        manifesto = []
    if manifesto:
        ultimo = ((commits[-1].get("author") or {}).get("login") or "") if commits else ""
        try:
            arvore = api("GET", f"/repos/{repo}/git/trees/{sha}?recursive=1")
            modos = {folha["path"]: folha["mode"] for folha in arvore.get("tree", [])}
            arquivos = validar_manifesto(manifesto, entrada / "conserto", set(nomes), modos)
            if ultimo.endswith("[bot]"):
                conserto = "freio"
            elif not token_do_app and do_ramo != repo:
                conserto = "fork"
            else:
                gravar(do_ramo, ramo, sha, arquivos, modos, token_do_app or os.environ["GH_TOKEN"])
                conserto = "gravado" if token_do_app else "gravado-sem-corrida"
        except Recusa as erro:
            print(f"robo: o conserto não foi gravado: {erro}")
            conserto = "recusado"
    comentar(repo, numero, nas_linguas(pr, MARCA, lambda falas: compor(
        relato, falas, conserto, linha_do_mailmap(pr), listas, conclusao, faltam)))
    rotulos = [r for r in os_rotulos(nomes) if r not in {x["name"] for x in pr.get("labels", [])}]
    if rotulos:
        try:
            api("POST", f"/repos/{repo}/issues/{numero}/labels", {"labels": rotulos})
        except Recusa as erro:
            print(f"robo: os rótulos não entraram: {erro}")
    travas = [i for i in os_itens(relato) if i.get("estado") == "trava"]
    verde = conclusao == "success" and not travas and listas != "vermelho" and not faltam
    if verde and not pr.get("draft") and not conserto.startswith("gravado"):
        pequeno = pequeno_do_dependabot(pr, commits, nomes)
        if pr["user"]["login"] == DEPENDABOT and not pequeno:
            comentar(repo, numero, nas_linguas(pr, MARCA_DA_CHEGADA, lambda falas: falas["robo.dependabot-grande"]),
                     MARCA_DA_CHEGADA, True)
        else:
            print(f"robo: {entrar(repo, pr, pequeno, token_do_app)}")
    return 1 if listas == "vermelho" else 0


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
    corpo = nas_linguas(pr, MARCA_DA_CHEGADA, lambda falas: "\n\n".join([
        falas["robo.ola"].format(autor=autor), falas["robo.espera"], f"{' '.join(equipe)} {falas['robo.equipe']}".strip()]))
    comentar(repo, pr["number"], corpo, MARCA_DA_CHEGADA, True)
    return 0


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "aplicar":
        sys.exit(aplicar(Path(sys.argv[2])))
    if sys.argv[1:] == ["chegada"]:
        sys.exit(chegada())
    sys.exit("uso: robo.py aplicar <pasta do artefato> | robo.py chegada")
