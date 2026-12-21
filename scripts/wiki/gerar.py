#!/usr/bin/env python3
"""A Wiki nasce do que o repositório já sabe: lida na hora das fontes, nunca escrita à mão.

  gerar.py --saida DIR              escreve as páginas (o mesmo commit gera os mesmos bytes)
  gerar.py --saida DIR --conferir   diz o que mudaria e sai 1 se mudaria alguma coisa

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
GRUPOS = (("docs/usage", "Usar", "Guia-de-uso", "Guia de uso"),
          ("docs/protocol", "Protocolo", "O-protocolo", "O protocolo"))
ALEM = (("As regras do projeto", "docs/REGRAS.md", ""),
        ("O painel do projeto", "scripts/painel.py", "python3 scripts/painel.py --saida painel.html"),
        ("A lista do que o produto usa", "scripts/lista_do_que_o_produto_usa.py",
         "python3 scripts/lista_do_que_o_produto_usa.py --saida lista.json"))
LINKAVEIS = ("src/", "assets/", "examples/", ".github/", "flatpak/", "docs/", "scripts/", "packaging/")
LINKAVEIS_NA_RAIZ = ("README.md", "LICENSE", "NOTICE", "CHANGELOG.md")
FORA_DO_LINK = ("docs/process/", "docs/research/")
SUFIXOS_DE_IMAGEM = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")
CONTROLES = {"dualsense": "DualSense", "pro": "Nintendo Pro", "sn30": "8BitDo SN30 Pro"}
FAMILIAS = {"gatilho": "Gatilhos", "luz": "Luz", "audio": "Som", "vibracao": "Vibração", "movimento": "Movimento",
            "toque": "Toque", "entrada": "Entrada", "energia": "Energia", "identidade": "Identidade",
            "plataforma": "Plataforma", "combinacao": "Vários controles"}
CABECA = "<!-- gerado por scripts/wiki/gerar.py a partir de {}; não edite aqui -->\n"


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
    return f"\n\n---\nEsta página é gerada de [`{fonte}`]({url_do(fonte)}); corrija lá.\n"


_ESQUEMA = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//)", re.I)
_LINK = re.compile(r'(?P<img>!?)\[(?P<txt>[^\[\]]*)\]\((?P<t>[^)\s]+)(?P<ti>\s+"[^"]*")?\)'
                   r'|\]\((?P<t2>[^)\s]+)(?P<ti2>\s+"[^"]*")?\)')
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
        if existe and not relativo.startswith(FORA_DO_LINK) and (
                relativo in LINKAVEIS_NA_RAIZ or relativo.startswith(LINKAVEIS)):
            return url_do(relativo, pasta=(self.raiz / relativo).is_dir()) + sufixo
        if not existe:
            self.wiki.avisos.append(f"{self.origem}: link para arquivo que não existe: {relativo}")
        return None


def _sem_link(trecho: str, ctx: Contexto) -> str:
    def troca(m: re.Match[str]) -> str:
        if m.group("t2") is not None:
            novo = ctx.destino(m.group("t2"))
            return f"]({novo if novo is not None else REPO}{m.group('ti2') or ''})"
        novo = ctx.destino(m.group("t"))
        if novo is None:
            return m.group("txt")
        return f"{m.group('img')}[{m.group('txt')}]({novo}{m.group('ti') or ''})"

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
            partes = re.split(r"(`+[^`]*`+)", linha)
            linha = "".join(p if i % 2 else _sem_link(p, ctx) for i, p in enumerate(partes))
        saida.append(linha)
    return "\n".join(saida)


def _celula(texto: str) -> str:
    return " ".join(texto.replace("|", "\\|").split()) or "—"


def _paginas_do_mapa(raiz: Path, wiki: Wiki, seguradas: set[str]) -> None:
    with open(raiz / MAPA, encoding="utf-8", newline="") as fh:
        linhas = list(csv.DictReader(fh))
    familia = {ln["chave"]: ln["chave"].partition(".")[0] for ln in linhas}
    posicao = {f: i for i, f in enumerate(FAMILIAS)}
    familias = sorted(set(familia.values()), key=lambda f: (posicao.get(f, len(posicao)), f))
    nomes = {f: f"Mapa-{ascii_minusculo(FAMILIAS.get(f, f))}" for f in familias}
    ordem = list(CONTROLES)
    indice = ["# O mapa dos controles", "", "Cada recurso de cada controle, no cabo e no rádio, lado a lado.", "",
              "| Família | Recursos |", "| --- | ---: |"]
    for fam in familias:
        rotulo = FAMILIAS.get(fam, fam)
        quantos = len({c for c, f in familia.items() if f == fam})
        indice.append(f"| {rotulo if nomes[fam] in seguradas else f'[{rotulo}]({nomes[fam]})'} | {quantos} |")
        if nomes[fam] in seguradas:
            continue
        texto = [f"# O mapa dos controles: {rotulo}", "", "[Voltar ao mapa dos controles](Mapa-dos-controles)", "",
                 "| Recurso | Controle | Cabo | Rádio | Pela ponte |", "| --- | --- | --- | --- | --- |"]
        deles = sorted((ln for ln in linhas if familia[ln["chave"]] == fam),
                       key=lambda ln: (ln["chave"], ordem.index(ln["controle"]) if ln["controle"] in ordem else 99))
        for ln in deles:
            texto.append("| " + " | ".join(_celula(c) for c in (
                ln["rotulo"], CONTROLES.get(ln["controle"], ln["controle"]), ln["cabo_aciona"], ln["radio_aciona"],
                ln.get("ponte_alcanca", ""))) + " |")
        wiki.paginas[nomes[fam]] = Pagina(nomes[fam], rotulo, MAPA, _cabeca(MAPA) + "\n".join(texto) + _pe(MAPA))
    wiki.paginas["Mapa-dos-controles"] = Pagina("Mapa-dos-controles", "O mapa dos controles", MAPA,
                                                _cabeca(MAPA) + "\n".join(indice) + _pe(MAPA))


def _descricao(raiz: Path) -> str:
    arquivo = raiz / REPOSITORIO
    texto = arquivo.read_text(encoding="utf-8") if arquivo.is_file() else ""
    achado = re.search(r'^\s*descrição:\s*"([^"]+)"', texto, re.M)
    return achado.group(1) if achado else ""


def _inicio(raiz: Path, wiki: Wiki) -> None:
    titulo = titulo_do((raiz / LEIAME).read_text(encoding="utf-8"), "Início")
    itens = []
    if "Leia-me" in wiki.paginas:
        itens.append("- [O que é, como instalar e usar](Leia-me)")
    for _, _, indice, rotulo in GRUPOS:
        if indice in wiki.paginas:
            itens.append(f"- [{rotulo}]({indice})")
    if "Mapa-dos-controles" in wiki.paginas:
        itens.append("- [O mapa dos controles](Mapa-dos-controles)")
    for rotulo, caminho, comando in ALEM:
        if (raiz / caminho).is_file():
            if caminho.endswith(".md"):
                rotulo = titulo_do((raiz / caminho).read_text(encoding="utf-8"), rotulo)
            itens.append(f"- [{rotulo}]({url_do(caminho)})" + (f": `{comando}`" if comando else ""))
    corpo = [f"# {titulo}", "", _descricao(raiz), "", *itens]
    wiki.paginas["Home"] = Pagina("Home", "Início", LEIAME, _cabeca(LEIAME) + "\n".join(corpo) + _pe(LEIAME))


def montar(raiz: Path, *, seguradas: set[str] | None = None) -> Wiki:
    seguradas = seguradas or set()
    wiki = Wiki()
    fontes: dict[str, tuple[str, str]] = {}
    for pasta, prefixo, indice, _ in GRUPOS:
        for arquivo in sorted((raiz / pasta).glob("*.md")):
            fontes[f"{pasta}/{arquivo.name}"] = (f"{prefixo}-{ascii_minusculo(arquivo.stem)}", indice)
    if (raiz / LEIAME).is_file():
        fontes[LEIAME] = ("Leia-me", "")
    publicados = {f: nome for f, (nome, _) in fontes.items() if nome not in seguradas}
    ctx = Contexto(raiz, publicados, wiki, seguradas=seguradas)
    for fonte, nome in publicados.items():
        texto = (raiz / fonte).read_text(encoding="utf-8")
        wiki.paginas[nome] = Pagina(nome, titulo_do(texto, Path(fonte).stem), fonte,
                                    _cabeca(fonte) + reescrever(texto.rstrip("\n"), fonte, ctx) + _pe(fonte))
    for pasta, _, indice, rotulo in GRUPOS:
        deles = [wiki.paginas[n] for f, (n, i) in fontes.items() if i == indice and n in wiki.paginas]
        if deles and indice not in seguradas:
            lista = "\n".join(f"- [{p.titulo}]({p.nome})" for p in deles)
            wiki.paginas[indice] = Pagina(indice, rotulo, pasta, f"{_cabeca(pasta + '/')}# {rotulo}\n\n{lista}\n")
    if (raiz / MAPA).is_file():
        _paginas_do_mapa(raiz, wiki, seguradas)
    if (raiz / LEIAME).is_file() and "Home" not in seguradas:
        _inicio(raiz, wiki)
    barra = ["**[Início](Home)**", ""] + [f"- [{p.titulo}]({p.nome})" for p in (
        wiki.paginas.get(n) for n in ("Leia-me", *(g[2] for g in GRUPOS), "Mapa-dos-controles")) if p]
    wiki.paginas["_Sidebar"] = Pagina("_Sidebar", "", "", _cabeca("docs/") + "\n".join(barra) + "\n")
    wiki.paginas["_Footer"] = Pagina("_Footer", "", "", _cabeca("docs/") + (
        f"Esta Wiki é gerada do [repositório]({REPO}): cada página diz de qual arquivo nasce, e a correção se faz lá.\n"))
    return wiki


def links_que_nao_resolvem(wiki: Wiki, raiz: Path) -> list[str]:
    paginas = set(wiki.paginas)
    prefixo = re.compile(rf"^{re.escape(REPO)}/(?:blob|tree)/{REF}/(?P<c>[^#?]+)")
    ruins = []
    for nome, pagina in sorted(wiki.paginas.items()):
        for linha, prosa in _fora_do_codigo(pagina.corpo):
            for parte in re.split(r"`+[^`]*`+", linha) if prosa else ():
                alvos = [m.group("t") or m.group("t2") for m in _LINK.finditer(parte)]
                for alvo in alvos + [m.group("t") for m in _ATRIBUTO.finditer(parte)]:
                    do_repo = prefixo.match(alvo)
                    if do_repo:
                        ok = (raiz / unquote(do_repo.group("c"))).exists()
                    else:
                        ok = alvo.startswith("#") or bool(_ESQUEMA.match(alvo)) or (
                            unquote(alvo.partition("#")[0]) in paginas | set(wiki.imagens))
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


def gerar(raiz: Path, *, conhecidos: list[str] | None = None) -> Resultado:
    seguradas: dict[str, list[str]] = {}
    for _ in range(4):
        wiki = montar(raiz, seguradas=set(seguradas))
        textos = {n: p.corpo for n, p in wiki.paginas.items()}
        textos.update({n: (raiz / o).read_bytes().decode("utf-8", "replace")
                       for n, o in wiki.imagens.items() if n.lower().endswith(".svg")})
        veredito = filtros.medir(textos, conhecidos=conhecidos)
        if veredito.nao_medido:
            return Resultado(wiki, {}, veredito.nao_medido)
        novas = {n: m for n, m in veredito.seguradas.items() if n not in seguradas}
        if not novas:
            return Resultado(wiki, seguradas, [])
        seguradas.update(novas)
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
    ap.add_argument("--conferir", action="store_true")
    a = ap.parse_args(argv)
    raiz = a.raiz.resolve()
    r = gerar(raiz)
    if r.nao_medido:
        print(f"wiki: NÃO MEDIDO, nada escrito ({'; '.join(r.nao_medido)})", file=sys.stderr)
        return 3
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
