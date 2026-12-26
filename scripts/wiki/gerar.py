#!/usr/bin/env python3
"""A Wiki nasce do que o repositório já sabe: lida na hora das fontes, nunca escrita à mão.

  gerar.py --saida DIR              escreve as páginas (o mesmo commit gera os mesmos bytes)
  gerar.py --saida DIR --conferir   diz o que mudaria e sai 1 se mudaria alguma coisa
  gerar.py --saida DIR --previa     monta sem as listas do CI, com cada página marcada «prévia, não publicável»

Saídas: 0 limpo; 1 houve página segurada pelos filtros, ou o --conferir achou diferença;
2 a saída foi recusada; 3 um filtro não pôde medir (nada é escrito).
"""
from __future__ import annotations

import argparse
import csv
import functools
import os
import re
import subprocess
import sys
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

AQUI = Path(__file__).resolve().parent
SCRIPTS = AQUI.parent
RAIZ = SCRIPTS.parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import filtros_de_publicacao as filtros


def _repo_da_pagina_publica() -> str:
    achado = re.search(r'^REPO = "([^"]+)"', (SCRIPTS / "github/montar_pagina.py").read_text(encoding="utf-8"), re.M)
    if not achado:
        raise SystemExit("gerar.py: scripts/github/montar_pagina.py não diz o REPO")
    return achado.group(1)


REPO = os.environ.get("WIKI_REPO") or _repo_da_pagina_publica()
REF = "main"
LEIAME = "README.md"
REPOSITORIO = ".github/repositorio.yml"
MAPA = "docs/data/mapa-controles.csv"
CONTRIBUIR = ".github/CONTRIBUTING.md"
REGRAS = "docs/REGRAS.md"
PROJETO = "pyproject.toml"
UNICAS = ((LEIAME, "Leia-me"), (CONTRIBUIR, "Contribuir"), (REGRAS, "Regras"))
GRUPOS = (("docs/usage", "Usar", "Guia-de-uso", "Guia de uso", ""),
          ("docs/protocol", "Protocolo", "O-protocolo", "O protocolo", "docs/protocol/dualsense-referencia-canonica.md"))
ENTRADAS = (("Instalar", "docs/usage/instalacao.md"), ("Parear pelo Bluetooth", "docs/usage/bluetooth.md"),
            ("Quando algo não funciona", "docs/usage/troubleshooting.md"), ("O que é", LEIAME),
            ("Guia de uso", "Guia-de-uso"), ("Contribuir", CONTRIBUIR), ("Regras", REGRAS),
            ("O protocolo", "O-protocolo"), ("O mapa dos controles", "Mapa-dos-controles"),
            ("Mapa da Wiki", "Mapa-da-Wiki"))
ALEM = (("O painel do projeto", "scripts/painel.py", "python3 scripts/painel.py --saida painel.html"),
        ("A lista do que o produto usa", "scripts/lista_do_que_o_produto_usa.py",
         "python3 scripts/lista_do_que_o_produto_usa.py --saida lista.json"))
LINKAVEIS = ("src/", "assets/", "examples/", ".github/", "flatpak/", "docs/", "scripts/", "packaging/", "tests/")
LINKAVEIS_NA_RAIZ = ("README.md", "LICENSE", "NOTICE", "CHANGELOG.md")
FORA_DO_LINK = ("docs/process/", "docs/research/")
SUFIXOS_DE_IMAGEM = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")
CONTROLES = {"dualsense": "DualSense", "pro": "Nintendo Pro", "sn30": "8BitDo SN30 Pro"}
FAMILIAS = {"gatilho": "Gatilhos", "luz": "Luz", "audio": "Som", "vibracao": "Vibração", "movimento": "Movimento",
            "toque": "Toque", "entrada": "Entrada", "energia": "Energia", "identidade": "Identidade",
            "plataforma": "Plataforma", "combinacao": "Vários controles"}
LEGENDA = {"sim": "o Hefesto faz o recurso funcionar nesse caminho, e isso foi medido",
           "parcial": "funciona em parte nesse caminho, ou só em parte dos casos",
           "não": "o Hefesto ainda não o aciona nesse caminho, ou ninguém o mediu de novo; não quer dizer que seja "
                  "impossível",
           "desconhecido": "ninguém mediu ainda"}
PONTES = {"gamepad/dualsense": "pelo modo DualSense"}
SECOES_PARA_O_SUMARIO = 6
DERIVADAS = {"Home", "Mapa-da-Wiki", "_Sidebar", "_Footer", *(g[2] for g in GRUPOS)}
CABECA = "<!-- gerado por scripts/wiki/gerar.py a partir de {}; não edite aqui -->\n"
PREVIA = "> Prévia, não publicável: gerada sem as listas que seguram o que não pode subir.\n\n"
DIRETIVAS = re.compile(r"[ \t]*<!--\s*(?:(?:ref-externa|noqa-acento|sem-mapa)\b[^>]*?)?\s*-->")


@dataclass
class Pagina:
    nome: str
    titulo: str
    fonte: str
    corpo: str = ""


@dataclass
class Wiki:
    paginas: dict[str, Pagina] = field(default_factory=dict)
    imagens: dict[str, str] = field(default_factory=dict)
    avisos: list[str] = field(default_factory=list)


def ascii_minusculo(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")


def titulo_do(markdown: str, padrao: str) -> str:
    em_codigo = False
    for linha in markdown.splitlines():
        if linha.lstrip().startswith(("```", "~~~")):
            em_codigo = not em_codigo
        elif not em_codigo and linha.startswith("# "):
            return re.sub(r"[*_`]", "", linha[2:]).strip() or padrao
    return padrao


def url_do(caminho: str, *, pasta: bool = False) -> str:
    return f"{REPO}/{'tree' if pasta else 'blob'}/{REF}/{caminho}"


def _cabeca(fonte: str) -> str:
    return CABECA.format(fonte)


def _pe(fonte: str) -> str:
    return f"\n\n---\nEsta página nasce de [`{fonte}`]({url_do(fonte)}).\n"


def _sem_marcas(texto: str) -> str:
    texto = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", DIRETIVAS.sub("", texto))
    return re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", texto).strip()


LINHA_DAS_LINGUAS = re.compile(r"\[[^\]]+\]\([^)]+\)(?: · \[[^\]]+\]\([^)]+\))+$")


def primeira_frase(markdown: str) -> str:
    paragrafo: list[str] = []
    for linha, prosa in _fora_do_codigo(markdown):
        limpa = linha.strip()
        if not prosa or not limpa or limpa.startswith(("#", "|", ">", "<", "!", "- ", "* ", "---", "[![")) or re.match(
                r"\d+\.\s", limpa) or LINHA_DAS_LINGUAS.match(limpa) or (not paragrafo and linha[:1].isspace()):
            if paragrafo:
                break
            continue
        paragrafo.append(limpa)
    texto = " ".join(_sem_marcas(" ".join(paragrafo)).split())
    sem_codigo = re.sub(r"`+[^`]*`+", lambda m: "x" * len(m.group(0)), texto)
    fim = re.search(r"[.!?](?=\s|$)", sem_codigo)
    return texto[:fim.end()] if fim else texto


def ancora(titulo: str) -> str:
    texto = re.sub(r"[`*]", "", re.sub(r"<[^>]+>", "", _sem_marcas(titulo))).strip().lower()
    return re.sub(r"[^\w\- ]", "", texto).replace(" ", "-")


def ancoras(markdown: str) -> list[tuple[int, str, str]]:
    vistas: dict[str, int] = {}
    saida = []
    for linha, prosa in _fora_do_codigo(markdown):
        achado = re.match(r"^(?:>\s*)*(#{1,6})\s+(.*?)(?:\s+#+)?\s*$", linha) if prosa else None
        if not achado:
            continue
        base = ancora(achado.group(2))
        vez = vistas.get(base, 0)
        vistas[base] = vez + 1
        saida.append((len(achado.group(1)), achado.group(2), base if not vez else f"{base}-{vez}"))
    return saida


def ancoras_da_pagina(markdown: str) -> set[str]:
    explicitas = re.findall(r'<a\s+(?:id|name)="([^"]+)"', markdown)
    return {a for _, _, a in ancoras(markdown)} | {a.lower() for a in explicitas}


def com_sumario(markdown: str) -> str:
    secoes = [(t, a) for nivel, t, a in ancoras(markdown) if nivel == 2]
    if len(secoes) < SECOES_PARA_O_SUMARIO:
        return markdown
    linhas = markdown.split("\n")
    titulo = next((i for i, (ln, prosa) in enumerate(_fora_do_codigo(markdown)) if prosa and ln.startswith("# ")), -1)
    sumario = ["", "**Nesta página:**", "", *(f"- [{_sem_marcas(t)}](#{a})" for t, a in secoes)]
    return "\n".join(linhas[:titulo + 1] + sumario + linhas[titulo + 1:])


_ESQUEMA = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//)", re.I)
_LINK = re.compile(r'(?P<img>!?)\[(?P<txt>[^\[\]]*)\]\((?P<t>[^)\s]+)(?P<ti>\s+"[^"]*")?\)'
                   r'|\]\((?P<t2>[^)\s]+)(?P<ti2>\s+"[^"]*")?\)')
_CODIGO_OU_LINK_DE_CODIGO = re.compile(r'(\[`+[^`\[\]]*`+\]\([^)\s]+(?:\s+"[^"]*")?\)|`+[^`]*`+)')
_ATRIBUTO = re.compile(r'\b(?P<a>src|href)="(?P<t>[^"]*)"')


@functools.cache
def rastreados(raiz: Path) -> frozenset[str]:
    r = subprocess.run(["git", "-C", str(raiz), "ls-files", "-z"], capture_output=True, check=False)
    if r.returncode != 0:
        return frozenset()
    return frozenset(r.stdout.decode("utf-8", "surrogateescape").split("\0")) - {""}


@dataclass
class Contexto:
    raiz: Path
    publicados: dict[str, str]
    wiki: Wiki
    origem: str = ""
    seguradas: set[str] = field(default_factory=set)
    titulos: dict[str, str] = field(default_factory=dict)

    def recusa_da_imagem(self, relativo: str) -> str | None:
        if os.path.isabs(relativo) or relativo.startswith(".."):
            return "imagem fora da árvore"
        if not os.path.lexists(self.raiz / relativo):
            return "link para arquivo que não existe"
        partes = Path(relativo).parts
        if any(self.raiz.joinpath(*partes[:i]).is_symlink() for i in range(1, len(partes) + 1)):
            return "imagem por link simbólico"
        if not (self.raiz / relativo).resolve().is_relative_to(self.raiz.resolve()):
            return "imagem fora da árvore"
        if relativo not in rastreados(self.raiz):
            return "imagem que o git não rastreia"
        return None

    def destino(self, alvo: str) -> str | None:
        if not alvo or alvo.startswith("#") or _ESQUEMA.match(alvo):
            return alvo
        caminho, _, ancora = alvo.partition("#")
        relativo = os.path.normpath(os.path.join(os.path.dirname(self.origem), unquote(caminho))).replace(os.sep, "/")
        sufixo = f"#{ancora}" if ancora else ""
        if relativo in self.publicados:
            return self.publicados[relativo] + sufixo
        if relativo.lower().endswith(SUFIXOS_DE_IMAGEM):
            recusa = self.recusa_da_imagem(relativo)
            nome = f"images/{Path(relativo).name}"
            if recusa:
                self.wiki.avisos.append(f"{self.origem}: {recusa}: {relativo}")
            if recusa or nome in self.seguradas:
                return None
            if self.wiki.imagens.setdefault(nome, relativo) != relativo:
                raise ValueError(f"duas imagens com o mesmo nome na Wiki: {nome}")
            return nome
        existe = not relativo.startswith("..") and (self.raiz / relativo).exists()
        pasta = existe and (self.raiz / relativo).is_dir()
        comparado = relativo + "/" if pasta else relativo
        if existe and not comparado.startswith(FORA_DO_LINK) and (
                relativo in LINKAVEIS_NA_RAIZ or comparado.startswith(LINKAVEIS)):
            return url_do(relativo, pasta=pasta) + sufixo
        if not existe:
            self.wiki.avisos.append(f"{self.origem}: link para arquivo que não existe: {relativo}")
        else:
            self.wiki.avisos.append(f"{self.origem}: link que vira texto, o caminho não se publica: {relativo}")
        return None


def _sem_link(trecho: str, ctx: Contexto) -> str:
    def troca(m: re.Match[str]) -> str:
        if m.group("t2") is not None:
            novo = ctx.destino(m.group("t2"))
            return f"]({novo if novo is not None else REPO}{m.group('ti2') or ''})"
        novo = ctx.destino(m.group("t"))
        if novo is None:
            return m.group("txt")
        texto = m.group("txt")
        pagina = novo.partition("#")[0]
        caminho = unquote(m.group("t").partition("#")[0])
        nomes = {Path(caminho).name, caminho, os.path.normpath(os.path.join(os.path.dirname(ctx.origem), caminho))}
        if not m.group("img") and pagina in ctx.titulos and texto.strip("` ") in nomes:
            texto = ctx.titulos[pagina]
        if not m.group("img") and not _ESQUEMA.match(m.group("t")) and texto.strip("` ").lower().endswith(".md"):
            ctx.wiki.avisos.append(f"{ctx.origem}: texto de link com nome de arquivo: {texto}")
        return f"{m.group('img')}[{texto}]({novo}{m.group('ti') or ''})"

    def atributo(m: re.Match[str]) -> str:
        novo = ctx.destino(m.group("t"))
        return f'{m.group("a")}="{novo}"' if novo is not None else ""

    return _ATRIBUTO.sub(atributo, _LINK.sub(troca, trecho))


def _fora_do_codigo(texto: str) -> Iterator[tuple[str, bool]]:
    em_codigo = False
    for linha in texto.split("\n"):
        if linha.lstrip().startswith(("```", "~~~")):
            em_codigo = not em_codigo
            yield linha, False
        else:
            yield linha, not em_codigo


def reescrever(texto: str, origem: str, ctx: Contexto) -> str:
    ctx.origem = origem
    saida = []
    for linha, prosa in _fora_do_codigo(texto):
        if prosa:
            partes = _CODIGO_OU_LINK_DE_CODIGO.split(DIRETIVAS.sub("", linha))
            linha = "".join(_sem_link(p, ctx) if not i % 2 or p.startswith("[") else p for i, p in enumerate(partes))
        saida.append(linha)
    return "\n".join(saida)


def _celula(texto: str) -> str:
    return " ".join(texto.replace("|", "\\|").split()) or "—"


def _prova(raiz: Path, wiki: Wiki, prova: str) -> str:
    prova = prova.strip()
    if not prova:
        return "—"
    if prova == "a-provar":
        return "a provar"
    if not (raiz / prova).is_file():
        wiki.avisos.append(f"{MAPA}: a prova não existe: {prova}")
        return _celula(prova)
    return f"[{Path(prova).name}]({url_do(prova)})"


def _legenda(valores: set[str], pontes: set[str], wiki: Wiki) -> list[str]:
    for valor in sorted(valores - set(LEGENDA)):
        wiki.avisos.append(f"{MAPA}: valor sem legenda: {valor}")
    for ponte in sorted(pontes - set(PONTES)):
        wiki.avisos.append(f"{MAPA}: ponte sem legenda: {ponte}")
    linhas = ["## Como ler", "", "Cabo é o USB; Rádio é o Bluetooth. Em cada um:", ""]
    linhas += [f"- **{v}**: {LEGENDA[v]}." for v in LEGENDA if v in valores]
    linhas += [f"- **{PONTES[p]}**, ao lado do recurso: ele chega ao jogo só quando o jogo enxerga um DualSense, o modo "
               "escolhido na aba Jogar." for p in sorted(pontes & set(PONTES))]
    linhas += ["", "O nome em `código` é a chave do recurso, a mesma que o código e os testes usam. A Prova é o teste "
               "que garante a linha; «a provar», a linha que ainda espera a prova no aparelho.", ""]
    return linhas


def _paginas_do_mapa(raiz: Path, wiki: Wiki, seguradas: set[str]) -> None:
    with open(raiz / MAPA, encoding="utf-8", newline="") as fh:
        linhas = list(csv.DictReader(fh))
    familia = {ln["chave"]: ln["chave"].partition(".")[0] for ln in linhas}
    posicao = {f: i for i, f in enumerate(FAMILIAS)}
    familias = sorted(set(familia.values()), key=lambda f: (posicao.get(f, len(posicao)), f))
    nomes = {f: f"Mapa-{ascii_minusculo(FAMILIAS.get(f, f))}" for f in familias}
    ordem = list(CONTROLES)
    valores = {ln[c].strip() for ln in linhas for c in ln if c.endswith("_aciona")}
    pontes = {(ln.get("ponte_alcanca") or "").strip() for ln in linhas} - {""}
    indice = ["# O mapa dos controles", "", "Cada recurso de cada controle, no cabo e no rádio, lado a lado.", "",
              *_legenda(valores, pontes, wiki), "## As famílias", "", "| Família | Recursos |", "| --- | ---: |"]
    for fam in familias:
        rotulo = FAMILIAS.get(fam, fam)
        quantos = len({c for c, f in familia.items() if f == fam})
        indice.append(f"| {rotulo if nomes[fam] in seguradas else f'[{rotulo}]({nomes[fam]})'} | {quantos} |")
        if nomes[fam] in seguradas:
            continue
        texto = [f"# O mapa dos controles: {rotulo}", "",
                 f"Cada recurso de {rotulo.lower()} em cada controle, no cabo e no rádio; a legenda está no "
                 "[mapa dos controles](Mapa-dos-controles).", "",
                 "| Recurso | Controle | Cabo | Rádio | Prova |", "| --- | --- | --- | --- | --- |"]
        deles = sorted((ln for ln in linhas if familia[ln["chave"]] == fam),
                       key=lambda ln: (ln["chave"], ordem.index(ln["controle"]) if ln["controle"] in ordem else 99))
        for ln in deles:
            ponte = (ln.get("ponte_alcanca") or "").strip()
            marca = f" · {PONTES.get(ponte, ponte)}" if ponte else ""
            recurso = f"{_celula(ln['rotulo'])} `{ln['chave']}`{marca}"
            texto.append("| " + " | ".join((recurso, *(_celula(c) for c in (
                CONTROLES.get(ln["controle"], ln["controle"]), ln["cabo_aciona"], ln["radio_aciona"])),
                _prova(raiz, wiki, ln.get("prova") or ""))) + " |")
        wiki.paginas[nomes[fam]] = Pagina(nomes[fam], rotulo, MAPA, _cabeca(MAPA) + "\n".join(texto) + _pe(MAPA))
    wiki.paginas["Mapa-dos-controles"] = Pagina("Mapa-dos-controles", "O mapa dos controles", MAPA,
                                                _cabeca(MAPA) + "\n".join(indice) + _pe(MAPA))


def _descricao(raiz: Path) -> str:
    arquivo = raiz / REPOSITORIO
    texto = arquivo.read_text(encoding="utf-8") if arquivo.is_file() else ""
    achado = re.search(r'^\s*descrição:\s*"([^"]+)"', texto, re.M)
    return achado.group(1) if achado else ""


@functools.cache
def commit_curto(raiz: Path) -> str:
    r = subprocess.run(["git", "-C", str(raiz), "rev-parse", "--short=10", "HEAD"], capture_output=True, text=True,
                       check=False)
    return r.stdout.strip() if r.returncode == 0 else ""


def versao(raiz: Path) -> str:
    arquivo = raiz / PROJETO
    achado = re.search(r'^version = "([^"]+)"', arquivo.read_text(encoding="utf-8"), re.M) if arquivo.is_file() else None
    return achado.group(1) if achado else ""


def _de_onde(raiz: Path) -> str:
    partes = [f"commit `{commit_curto(raiz)}`" if commit_curto(raiz) else "",
              f"versão {versao(raiz)}" if versao(raiz) else ""]
    return ", ".join(p for p in partes if p)


def aviso_das_marcas(raiz: Path) -> str:
    achado = re.search(r"^## (?:<img[^>]*>)?Marcas\n\n(.+?)(?:\n\n|\Z)", (raiz / LEIAME).read_text(encoding="utf-8"), re.M | re.S)
    return " ".join(achado.group(1).split()) if achado else ""


def _entradas(wiki: Wiki, publicados: dict[str, str], vira: set[str]) -> list[str]:
    nomes = ((rotulo, publicados.get(alvo, alvo)) for rotulo, alvo in ENTRADAS)
    return [f"- [{rotulo}]({nome})" for rotulo, nome in nomes if nome in wiki.paginas or nome in vira]


def _inicio(raiz: Path, wiki: Wiki, publicados: dict[str, str], vira: set[str]) -> None:
    titulo = titulo_do((raiz / LEIAME).read_text(encoding="utf-8"), "Início")
    itens = _entradas(wiki, publicados, vira)
    for rotulo, caminho, comando in ALEM:
        if (raiz / caminho).is_file():
            itens.append(f"- [{rotulo}]({url_do(caminho)})" + (f": `{comando}`" if comando else ""))
    corpo = [f"# {titulo}", "", _descricao(raiz), "", *itens, "", aviso_das_marcas(raiz)]
    wiki.paginas["Home"] = Pagina("Home", "Início", LEIAME, _cabeca(LEIAME) + "\n".join(corpo) + _pe(LEIAME))


def _ordem_dos_links(raiz: Path, fonte: str) -> list[str]:
    if not (raiz / fonte).is_file():
        return []
    vistos: dict[str, None] = {}
    for linha, prosa in _fora_do_codigo((raiz / fonte).read_text(encoding="utf-8")):
        for parte in re.split(r"`+[^`]*`+", linha) if prosa else ():
            for m in _LINK.finditer(parte):
                alvo = (m.group("t") or m.group("t2") or "").partition("#")[0]
                if alvo and not _ESQUEMA.match(alvo):
                    vistos.setdefault(os.path.normpath(os.path.join(os.path.dirname(fonte), unquote(alvo))), None)
    return list(vistos)


def _indice(raiz: Path, wiki: Wiki, grupo: tuple[str, str, str, str, str], deles: dict[str, Pagina],
            frases: dict[str, str]) -> str:
    pasta, _, _, rotulo, porta = grupo
    do_leiame = [porta, *_ordem_dos_links(raiz, LEIAME)]
    de_quem_desenvolve = _ordem_dos_links(raiz, CONTRIBUIR)
    primeiro = [f for f in dict.fromkeys(do_leiame) if f in deles]
    depois = [f for f in de_quem_desenvolve if f in deles and f not in primeiro]
    resto = sorted((f for f in deles if f not in primeiro and f not in depois),
                   key=lambda f: ascii_minusculo(deles[f].titulo))

    def item(f: str) -> str:
        return f"- [{deles[f].titulo}]({deles[f].nome})" + (f": {frases[f]}" if frases.get(f) else "")

    partes = [f"# {rotulo}", ""] + [item(f) for f in primeiro]
    for titulo, lista in (("Para quem desenvolve", depois), ("Mais", resto)):
        if lista:
            partes += ["", f"## {titulo}", "", *(item(f) for f in lista)]
    return f"{_cabeca(pasta + '/')}" + "\n".join(partes) + "\n"


def _mapa_da_wiki(raiz: Path, wiki: Wiki, frases: dict[str, str]) -> None:
    linhas = ["# Mapa da Wiki", "", f"Uma linha por página, gerada do {_de_onde(raiz) or 'repositório'}.", "",
              "| Página | Título | O que é | Fonte | Linhas |", "| --- | --- | --- | --- | ---: |"]
    for nome, p in sorted(wiki.paginas.items(), key=lambda par: ascii_minusculo(par[0])):
        if nome.startswith("_"):
            continue
        frase = frases[nome] if nome in frases else primeira_frase(p.corpo.partition("\n")[2])
        fonte = f"`{p.fonte}`" if p.fonte else "—"
        linhas.append(f"| [{nome}]({nome}) | {_celula(p.titulo)} | {_celula(frase)} | {fonte} | "
                      f"{p.corpo.count(chr(10))} |")
    wiki.paginas["Mapa-da-Wiki"] = Pagina("Mapa-da-Wiki", "Mapa da Wiki", "", _cabeca("docs/") + "\n".join(linhas) + "\n")


def montar(raiz: Path, *, seguradas: set[str] | None = None, previa: bool = False) -> Wiki:
    seguradas = seguradas or set()
    wiki = Wiki()
    fontes: dict[str, tuple[str, str]] = {}
    for pasta, prefixo, indice, _, _ in GRUPOS:
        for arquivo in sorted((raiz / pasta).glob("*.md")):
            fontes[f"{pasta}/{arquivo.name}"] = (f"{prefixo}-{ascii_minusculo(arquivo.stem)}", indice)
    for fonte, nome in UNICAS:
        if (raiz / fonte).is_file():
            fontes[fonte] = (nome, "")
    publicados = {f: nome for f, (nome, _) in fontes.items() if nome not in seguradas}
    textos = {f: (raiz / f).read_text(encoding="utf-8") for f in publicados}
    titulos = {publicados[f]: titulo_do(t, Path(f).stem) for f, t in textos.items()}
    frases = {f: primeira_frase(t) for f, t in textos.items()}
    wiki.avisos += [f"{f}: a primeira frase não diz o que a página é: {frases[f]}" for f in publicados
                    if frases[f].endswith(":")]
    ctx =Contexto(raiz, publicados, wiki, seguradas=seguradas, titulos=titulos)
    for fonte, nome in publicados.items():
        corpo = com_sumario(reescrever(textos[fonte].rstrip("\n"), fonte, ctx))
        wiki.paginas[nome] = Pagina(nome, titulos[nome], fonte, _cabeca(fonte) + corpo + _pe(fonte))
    for grupo in GRUPOS:
        deles = {f: wiki.paginas[n] for f, (n, i) in fontes.items() if i == grupo[2] and n in wiki.paginas}
        if deles and grupo[2] not in seguradas:
            wiki.paginas[grupo[2]] = Pagina(grupo[2], grupo[3], grupo[0], _indice(raiz, wiki, grupo, deles, frases))
    if (raiz / MAPA).is_file():
        _paginas_do_mapa(raiz, wiki, seguradas)
    vira = {"Mapa-da-Wiki"} - seguradas
    if (raiz / LEIAME).is_file() and "Home" not in seguradas:
        _inicio(raiz, wiki, publicados, vira)
    if "Mapa-da-Wiki" not in seguradas:
        _mapa_da_wiki(raiz, wiki, {publicados[f]: fr for f, fr in frases.items()})
    barra = ["**[Início](Home)**", "", *_entradas(wiki, publicados, set())]
    wiki.paginas["_Sidebar"] = Pagina("_Sidebar", "", "", _cabeca("docs/") + "\n".join(barra) + "\n")
    de_onde = _de_onde(raiz)
    wiki.paginas["_Footer"] = Pagina("_Footer", "", "", _cabeca("docs/") + (
        f"Gerada do [repositório]({REPO})" + (f", {de_onde}" if de_onde else "")
        + f". Achou um erro? [Abra uma issue]({REPO}/issues/new/choose).\n"))
    if previa:
        for p in wiki.paginas.values():
            cabeca, _, resto = p.corpo.partition("\n")
            p.corpo = f"{cabeca}\n{PREVIA}{resto}"
    return wiki


def links_que_nao_resolvem(wiki: Wiki, raiz: Path) -> list[str]:
    paginas = set(wiki.paginas)
    prefixo = re.compile(rf"^{re.escape(REPO)}/(?:blob|tree)/{REF}/(?P<c>[^#?]+)")
    marcas = {n: ancoras_da_pagina(p.corpo) for n, p in wiki.paginas.items()}
    ruins = []
    for nome, pagina in sorted(wiki.paginas.items()):
        for linha, prosa in _fora_do_codigo(pagina.corpo):
            for parte in re.split(r"`+[^`]*`+", linha) if prosa else ():
                alvos = [m.group("t") or m.group("t2") for m in _LINK.finditer(parte)]
                for alvo in alvos + [m.group("t") for m in _ATRIBUTO.finditer(parte)]:
                    do_repo = prefixo.match(alvo)
                    if do_repo:
                        ok = (raiz / unquote(do_repo.group("c"))).exists()
                    elif _ESQUEMA.match(alvo):
                        ok = True
                    else:
                        destino, _, marca = unquote(alvo).partition("#")
                        destino = destino or nome
                        ok = destino in paginas | set(wiki.imagens) and (
                            not marca or marca.lower() in marcas.get(destino, set()))
                    if not ok:
                        ruins.append(f"{nome}: {alvo}")
    return ruins


def paginas_sem_fonte(wiki: Wiki) -> list[str]:
    return [n for n, p in sorted(wiki.paginas.items()) if not p.corpo.startswith(CABECA.split("{}")[0])]


@dataclass
class Resultado:
    wiki: Wiki
    seguradas: dict[str, list[str]]
    nao_medido: list[str]


def gerar(raiz: Path, *, conhecidos: list[str] | None = None, previa: bool = False) -> Resultado:
    seguradas: dict[str, list[str]] = {}
    if previa and conhecidos is None and not filtros.conhecidos_do_ambiente():
        conhecidos = []
    for _ in range(4):
        wiki = montar(raiz, seguradas=set(seguradas), previa=previa)
        textos = {n: p.corpo for n, p in wiki.paginas.items()}
        textos.update({n: (raiz / o).read_bytes().decode("utf-8", "replace")
                       for n, o in wiki.imagens.items() if n.lower().endswith(".svg")})
        veredito = filtros.medir(textos, conhecidos=conhecidos)
        if veredito.nao_medido and not previa:
            return Resultado(wiki, {}, veredito.nao_medido)
        novas = {n: m for n, m in veredito.seguradas.items() if n not in seguradas}
        if not novas:
            return Resultado(wiki, seguradas, veredito.nao_medido)
        de_fonte = {n: m for n, m in novas.items() if n not in DERIVADAS}
        seguradas.update(de_fonte or novas)
    raise RuntimeError("os filtros não estabilizaram em quatro voltas")


def conteudo(wiki: Wiki, raiz: Path) -> dict[str, bytes]:
    saida = {f"{n}.md": p.corpo.encode("utf-8") for n, p in wiki.paginas.items()}
    saida.update({destino: (raiz / origem).read_bytes() for destino, origem in wiki.imagens.items()})
    return saida


def do_disco(pasta: Path) -> dict[str, bytes]:
    if not pasta.is_dir():
        return {}
    return {p.relative_to(pasta).as_posix(): p.read_bytes() for p in sorted(pasta.rglob("*"))
            if p.is_file() and p.relative_to(pasta).parts[0] != ".git"}


def diferenca(esperado: dict[str, bytes], no_disco: dict[str, bytes]) -> list[str]:
    return sorted([f"falta {n}" for n in esperado if n not in no_disco]
                  + [f"a mais {n}" for n in no_disco if n not in esperado]
                  + [f"muda {n}" for n in esperado if n in no_disco and esperado[n] != no_disco[n]])


def recusa_da_saida(pasta: Path, raiz: Path) -> str | None:
    alvo, origem = pasta.resolve(), raiz.resolve()
    if alvo == origem or alvo in origem.parents or origem in alvo.parents:
        return f"{pasta} está dentro da árvore de origem, ou a contém"
    no_disco = do_disco(pasta)
    if no_disco and not {"Home.md", "_Sidebar.md"} & set(no_disco):
        return f"{pasta} tem arquivos e não é uma Wiki (sem Home.md nem _Sidebar.md)"
    return None


def escrever(esperado: dict[str, bytes], pasta: Path) -> None:
    pasta.mkdir(parents=True, exist_ok=True)
    for n in set(do_disco(pasta)) - set(esperado):
        (pasta / n).unlink()
    for n, dados in esperado.items():
        alvo = pasta / n
        alvo.parent.mkdir(parents=True, exist_ok=True)
        if not alvo.is_file() or alvo.read_bytes() != dados:
            alvo.write_bytes(dados)


def principal(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--raiz", type=Path, default=RAIZ)
    modo = ap.add_mutually_exclusive_group()
    modo.add_argument("--conferir", action="store_true")
    modo.add_argument("--previa", action="store_true")
    a = ap.parse_args(argv)
    raiz = a.raiz.resolve()
    r = gerar(raiz, previa=a.previa)
    if r.nao_medido and not a.previa:
        print(f"wiki: NÃO MEDIDO, nada escrito ({'; '.join(r.nao_medido)})", file=sys.stderr)
        return 3
    for falta in r.nao_medido:
        print(f"  prévia sem medir: {falta}", file=sys.stderr)
    for aviso in r.wiki.avisos:
        print(f"  aviso: {aviso}", file=sys.stderr)
    for motivo in (m for ms in r.seguradas.values() for m in ms):
        print(f"  segurada: {motivo}", file=sys.stderr)
    esperado = conteudo(r.wiki, raiz)
    marcas = f"{len(r.wiki.paginas)} páginas, {len(r.wiki.imagens)} imagens, {len(r.seguradas)} seguradas"
    if a.conferir:
        dif = diferenca(esperado, do_disco(a.saida))
        print(f"wiki: {marcas}; conferir: {'igual' if not dif else f'{len(dif)} diferença(s)'}")
        for d in dif[:40]:
            print(f"  {d}")
        return 1 if dif or r.seguradas else 0
    recusa = recusa_da_saida(a.saida, raiz)
    if recusa:
        print(f"wiki: RECUSADO, nada escrito ({recusa})", file=sys.stderr)
        return 2
    escrever(esperado, a.saida)
    print(f"wiki: {marcas}; escrito em {a.saida}")
    return 1 if r.seguradas else 0


if __name__ == "__main__":
    sys.exit(principal())
