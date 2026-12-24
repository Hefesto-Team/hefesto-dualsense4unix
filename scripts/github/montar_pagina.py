#!/usr/bin/env python3
"""Monta a página do produto (a que o GitHub Pages publica) a partir do README e das fotos.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import html
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[1] / "wiki"))
from qr_svg import svg_do_qr

RAIZ = Path(__file__).resolve().parents[2]
PASTAS_DE_IMAGEM = ("docs/usage/assets", "docs/usage/assets/glifos", "assets/appimage")
SUFIXOS_DE_IMAGEM = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")
TETO_DA_IMAGEM = 300 * 1024
REPO = "https://github.com/Hefesto-Team/hefesto-dualsense4unix"
FUNDING = ".github/FUNDING.yml"
REPOSITORIO = ".github/repositorio.yml"
CITACAO = "CITATION.cff"
GERAR_A_WIKI = "scripts/wiki/gerar.py"
FOTO_SOCIAL = "docs/usage/assets/aba-01-jogar.png"
ICONE = "assets/appimage/Hefesto-Dualsense4Unix.png"
SEM_PAGINA = {"_Sidebar", "_Footer"}
NO_INDICE = "Leia-me"
INICIO_DA_WIKI = "Home"
PRIVACIDADE = "Usar-privacidade"
NOME_CURTO = "Hefesto"
TETO_DO_TITULO = 70
TITULO_NA_BUSCA = {
    NO_INDICE: "Controle PS5 (DualSense) no Linux",
    INICIO_DA_WIKI: "Documentação",
    "Guia-de-uso": "Guia de uso do controle PS5 no Linux",
    "Mapa-dos-controles": "O que cada controle faz no Linux: DualSense e outros",
    "Usar-abas": "As abas do Hefesto: gatilhos, luz e vibração do DualSense",
    "Usar-bluetooth": "Controle PS5 (DualSense) por Bluetooth no Linux",
    "Usar-emuladores-pelo-dsu": "DualSense nos emuladores: toque e movimento por DSU",
    "Usar-instalacao": "Instalar o Hefesto: controle PS5 (DualSense) no Linux",
    "Usar-jogos-e-mascaras": "Que modo usar em cada jogo com o controle PS5 no Linux",
    "Usar-modos": "DualSense ou Xbox: como o jogo vê o controle no Linux",
    "Usar-mods-por-udp": "Mods por UDP para o controle PS5 no Linux",
    "Usar-troubleshooting": "Controle PS5 não funciona no Linux: soluções",
    "Protocolo-driver-hid-nintendo": "Driver hid-nintendo: Pro Controller e 8BitDo no Linux",
    "Protocolo-driver-hid-playstation": "Driver hid-playstation: o DualSense no kernel Linux",
    "Protocolo-dualsense-referencia-canonica": "Protocolo do DualSense: a referência canônica",
    "Protocolo-externos-referencia-canonica": "Protocolo do Pro Controller e do 8BitDo",
    "Protocolo-o-protocolo-dsu": "Protocolo DSU (cemuhook) do Hefesto",
    "Protocolo-trigger-modes": "Modos de gatilho do DualSense: nome e valor no fio",
    "Protocolo-udp-schema": "O protocolo UDP dos mods: os dois envelopes",
    "Protocolo-usb3-e-o-radio": "Por que o USB 3.0 atrapalha o rádio de 2,4 GHz",
}
MUDARAM_DE_ENDERECO = {bytes.fromhex("557361722d6d6f64732d646f2d6475616c73656e736578").decode(): "Usar-mods-por-udp"}
MUDOU = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<title>{titulo}</title>
<link rel="canonical" href="{url}">
<meta http-equiv="refresh" content="0; url={novo}">
</head>
<body>
<p>Esta página mudou de endereço: <a href="{novo}">{titulo}</a>.</p>
</body>
</html>
"""
CABECA = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{titulo}</title>
<meta name="description" content="{descricao}">
<link rel="canonical" href="{url}">
<link rel="icon" type="image/png" href="{base}{icone}">
<meta property="og:type" content="website">
<meta property="og:title" content="{titulo}">
<meta property="og:description" content="{descricao}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{site}{foto}">
<meta name="twitter:card" content="summary_large_image">{google}{dados}
<style>
:root {{ --fundo: #fff; --texto: #1f2328; --suave: #59636e; --borda: #d1d9e0; --link: #6a3fb4; --bloco: #f6f3fb; }}
@media (prefers-color-scheme: dark) {{
  :root {{ --fundo: #0d1117; --texto: #e6edf3; --suave: #9198a1; --borda: #3d444d; --link: #b794f4; --bloco: #181424; }}
}}
body {{ margin: 0; background: var(--fundo); color: var(--texto);
  font: 16px/1.6 system-ui, -apple-system, "Segoe UI", sans-serif; }}
main {{ max-width: 860px; margin: 0 auto; padding: 24px 16px 48px; }}
h1, h2, h3 {{ line-height: 1.3; text-wrap: balance; }}
h2 {{ margin: 48px 0 16px; padding-bottom: 8px; border-bottom: 1px solid var(--borda); }}
h3 {{ margin: 28px 0 10px; }}
h2 img, h3 img {{ vertical-align: -0.2em; }}
li > img {{ vertical-align: -0.3em; }}
li:has(> img) {{ list-style: none; margin-left: -20px; }}
a {{ color: var(--link); text-underline-offset: 3px; }}
p > a > img {{ vertical-align: middle; margin: 3px 2px; transition: transform .15s; }}
p > a:hover > img {{ transform: translateY(-2px); }}
td img {{ display: block; border-radius: 6px; }}
img {{ max-width: 100%; height: auto; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid var(--borda); padding: 8px 10px; vertical-align: top; }}
th {{ background: var(--bloco); }}
pre, code {{ background: var(--bloco); border-radius: 6px; }}
pre {{ padding: 12px; overflow-x: auto; }}
td {{ overflow-wrap: anywhere; }}
@media (max-width: 640px) {{ pre {{ white-space: pre-wrap; overflow-wrap: anywhere; }} }}
code {{ padding: 2px 5px; }}
pre code {{ padding: 0; }}
#apoie {{ margin-top: 40px; padding-top: 8px; border-top: 1px solid var(--borda); }}
#apoie ul {{ padding-left: 20px; }}
#apoie figure {{ display: inline-block; margin: 12px 24px 12px 0; text-align: center; vertical-align: top; }}
#apoie figure svg {{ width: 168px; height: 168px; border: 1px solid var(--borda); border-radius: 6px; }}
#apoie figcaption {{ color: var(--suave); font-size: 14px; max-width: 220px; }}
#apoie textarea {{ width: 100%; box-sizing: border-box; background: var(--bloco); color: var(--texto);
  border: 1px solid var(--borda); border-radius: 6px; font: 13px/1.4 ui-monospace, monospace; padding: 8px; }}
nav {{ display: flex; flex-wrap: wrap; gap: 8px 20px; padding: 12px 16px; border-bottom: 1px solid var(--borda);
  justify-content: center; background: var(--bloco); }}
nav a {{ text-decoration: none; font-weight: 600; }}
nav a:hover {{ text-decoration: underline; }}
@media (prefers-reduced-motion: reduce) {{ p > a > img {{ transition: none; }} }}
footer {{ border-top: 1px solid var(--borda); color: var(--suave); text-align: center; padding: 16px; }}
</style>
</head>
<body>
<nav>
<a href="{repo}">Código</a>
<a href="{repo}/releases">Versões</a>
<a href="{repo}/issues/new/choose">Relatar um problema</a>
<a href="{repo}/discussions">Discussões</a>
<a href="{base}wiki/Home/">Documentação</a>{apoiar}
</nav>
<main>
"""
PE = """</main>
<footer>{aviso}
<p>Quer ajudar? Veja <a href="{repo}/blob/main/.github/CONTRIBUTING.md">como contribuir</a>.{privacidade}</p></footer>
</body>
</html>
"""


@dataclass(frozen=True)
class Apoio:
    rotulo: str
    url: str | None = None
    qr: str | None = None
    codigo: str | None = None


_USUARIO = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
_URL = re.compile(r"https://[^\s\"'<>]+")
_COPIA_E_COLA = re.compile(r"000201[ -~]{20,}")


def chaves_do_funding(texto: str) -> dict[str, list[str]]:
    chaves: dict[str, list[str]] = {}
    atual: str | None = None

    def valor(cru: str) -> str:
        cru = re.sub(r"\s+#.*$", "", cru).strip()
        return cru[1:-1] if len(cru) >= 2 and cru[0] == cru[-1] and cru[0] in "\"'" else cru

    for linha in texto.splitlines():
        if not linha.strip() or linha.lstrip().startswith("#"):
            continue
        item = re.match(r"\s+-\s*(.*)$", linha)
        if item and atual is not None:
            if valor(item.group(1)):
                chaves[atual].append(valor(item.group(1)))
            continue
        chave = re.match(r"([a-z_]+):\s*(.*)$", linha)
        if not chave:
            continue
        atual = chave.group(1)
        chaves.setdefault(atual, [])
        resto = re.sub(r"\s+#.*$", "", chave.group(2)).strip()
        if resto.startswith("["):
            chaves[atual] += [valor(v) for v in resto.strip("[]").split(",") if valor(v)]
        elif resto:
            chaves[atual].append(valor(resto))
    return {k: v for k, v in chaves.items() if v}


def _usuario(chave: str, valor: str) -> str:
    if not _USUARIO.fullmatch(valor):
        raise ValueError(f"{FUNDING}: `{chave}` não é um nome de conta válido: {valor!r}")
    return valor


def _crc_do_pix_confere(codigo: str) -> bool:
    if len(codigo) < 8 or codigo[-8:-4] != "6304":
        return False
    crc = 0xFFFF
    for byte in codigo[:-4].encode("utf-8"):
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return f"{crc:04X}" == codigo[-4:].upper()


def apoios(raiz: Path) -> list[Apoio]:
    arquivo = raiz / FUNDING
    if not arquivo.is_file():
        return []
    chaves = chaves_do_funding(arquivo.read_text(encoding="utf-8"))
    saida: list[Apoio] = []
    contas = chaves.get("github", [])
    for conta in contas:
        nome = _usuario("github", conta)
        rotulo = "GitHub Sponsors" if len(contas) == 1 else f"GitHub Sponsors ({nome})"
        saida.append(Apoio(rotulo, f"https://github.com/sponsors/{nome}"))
    for conta in chaves.get("ko_fi", []):
        saida.append(Apoio("Ko-fi", f"https://ko-fi.com/{_usuario('ko_fi', conta)}"))
    for conta in chaves.get("patreon", []):
        saida.append(Apoio("Patreon", f"https://www.patreon.com/{_usuario('patreon', conta)}"))
    for alvo in chaves.get("custom", []):
        if _URL.fullmatch(alvo):
            saida.append(Apoio("PIX", alvo, svg_do_qr(alvo, "QR code do PIX")))
        elif _COPIA_E_COLA.fullmatch(alvo):
            if not _crc_do_pix_confere(alvo):
                raise ValueError(f"{FUNDING}: o código PIX não fecha com o CRC do fim (copiado pela metade?)")
            saida.append(Apoio("PIX", None, svg_do_qr(alvo, "QR code do PIX"), alvo))
        else:
            raise ValueError(f"{FUNDING}: `custom` não é um endereço https nem um código PIX: {alvo[:40]!r}")
    return saida


def secao_de_apoio(formas: list[Apoio]) -> str:
    if not formas:
        return ""
    itens, qrs = [], []
    for f in formas:
        e = html.escape
        if f.url:
            itens.append(f'<li><a href="{e(f.url, quote=True)}">{e(f.rotulo)}</a></li>')
        else:
            itens.append(f"<li>{e(f.rotulo)}: leia o QR code abaixo ou copie o código.</li>")
        if f.qr:
            leitor = "do aplicativo do banco" if f.codigo else "do celular"
            legenda = f"{e(f.rotulo)}: aponte a câmera {leitor}"
            qrs.append(f"<figure>{f.qr}<figcaption>{legenda}</figcaption></figure>")
        if f.codigo:
            qrs.append(f'<p><label>Código copia e cola do PIX<br><textarea readonly rows="3">'
                       f"{e(f.codigo)}</textarea></label></p>")
    return ('<section id="apoie">\n<h2>Apoie o Hefesto</h2>\n'
            "<p>O Hefesto é livre. Se ele te ajuda, você pode apoiar por um destes caminhos. É doação, sem "
            "contrapartida.</p>\n"
            "<ul>\n" + "\n".join(itens) + "\n</ul>\n" + "\n".join(qrs) + "\n</section>\n")


def titulo_e_descricao(markdown: str) -> tuple[str, str]:
    titulo = next((m.group(1) for m in re.finditer(r"^# (.+)$", markdown, re.MULTILINE)), "Hefesto")
    for linha in markdown.splitlines():
        texto = linha.strip()
        if texto and not texto.startswith(("#", "<", "[", "!", "|", "-", "*")):
            return titulo, texto
    return titulo, titulo


def titulo_na_busca(nome: str, da_pagina: str, produto: str) -> str:
    titulo = TITULO_NA_BUSCA.get(nome, da_pagina)
    for marca in (produto, NOME_CURTO):
        if len(completo := f"{titulo} · {marca}") <= TETO_DO_TITULO:
            return completo
    return titulo if len(titulo) <= TETO_DO_TITULO else titulo[:TETO_DO_TITULO - 1].rsplit(" ", 1)[0] + "…"


def _de_fora(alvo: str) -> bool:
    return bool(re.match(r"[a-z][a-z0-9+.-]*:|//|#", alvo))


def campo(texto: str, chave: str) -> str:
    achado = re.search(rf'^\s*{chave}:\s*"?([^"\n]*)"?\s*$', texto, re.M)
    return achado.group(1).strip() if achado else ""


def _ler(raiz: Path, caminho: str) -> str:
    arquivo = raiz / caminho
    return arquivo.read_text(encoding="utf-8") if arquivo.is_file() else ""


def site_do(raiz: Path) -> str:
    site = campo(_ler(raiz, REPOSITORIO), "site")
    if not site.startswith("https://"):
        raise ValueError(f"{REPOSITORIO}: falta o `site` em https")
    return site.rstrip("/") + "/"


def autores(raiz: Path) -> list[dict[str, str]]:
    texto = _ler(raiz, CITACAO)
    if not texto:
        return []
    import yaml

    return [{"nome": " ".join(filter(None, (a.get("given-names"), a.get("family-names")))) or a.get("name", ""),
             "perfil": a.get("website", "")} for a in (yaml.safe_load(texto) or {}).get("authors", [])]


@functools.cache
def _gerar():
    espec = importlib.util.spec_from_file_location("gerar_da_wiki", RAIZ / GERAR_A_WIKI)
    modulo = importlib.util.module_from_spec(espec)
    sys.modules[espec.name] = modulo
    espec.loader.exec_module(modulo)
    return modulo


def dados_do_programa(raiz: Path, site: str) -> dict[str, object]:
    versao = _gerar().versao

    licenca = re.search(r'^license = "([^"]+)"', _ler(raiz, "pyproject.toml"), re.M)
    dados: dict[str, object] = {
        "@context": "https://schema.org", "@type": "SoftwareApplication",
        "name": titulo_e_descricao(_ler(raiz, "README.md"))[0],
        "description": campo(_ler(raiz, REPOSITORIO), "descrição"),
        "operatingSystem": "Linux", "applicationCategory": "UtilitiesApplication",
        "license": f"https://spdx.org/licenses/{licenca.group(1) if licenca else 'GPL-3.0-or-later'}.html",
        "codeRepository": REPO, "url": site, "softwareVersion": versao(raiz),
        "image": site + FOTO_SOCIAL}
    pessoas = [{"@type": "Person", "name": a["nome"], **({"url": a["perfil"]} if a["perfil"] else {})}
               for a in autores(raiz)]
    if pessoas:
        dados["author"] = pessoas
    return dados


def dados_da_trilha(site: str, nome: str, titulo: str) -> dict[str, object]:
    degraus = [(NOME_CURTO, ""), (TITULO_NA_BUSCA[INICIO_DA_WIKI], caminho_da_pagina(INICIO_DA_WIKI))]
    if nome != INICIO_DA_WIKI:
        degraus.append((titulo, caminho_da_pagina(nome)))
    return {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i, "name": n, "item": site + c} for i, (n, c) in enumerate(degraus, 1)]}


def _json_ld(dados: dict[str, object]) -> str:
    return ('\n<script type="application/ld+json">' + json.dumps(dados, ensure_ascii=False).replace("</", "<\\/")
            + "</script>")


def aviso_do_indexnow(saida: Path, site: str, caminhos: list[str]) -> None:
    chave = hashlib.sha256(site.encode()).hexdigest()[:32]
    (saida / f"{chave}.txt").write_text(chave, encoding="utf-8")
    (saida / "indexnow.json").write_text(json.dumps({
        "host": urlsplit(site).hostname, "key": chave, "keyLocation": f"{site}{chave}.txt",
        "urlList": [site + c for c in caminhos]}), encoding="utf-8")


def _md() -> MarkdownIt:
    ancora = _gerar().ancora

    md = MarkdownIt("commonmark", {"html": True}).enable("table")

    def ids(estado) -> None:
        vistas: dict[str, int] = {}
        for i, token in enumerate(estado.tokens):
            if token.type == "heading_open":
                base = ancora(estado.tokens[i + 1].content)
                vez = vistas.get(base, 0)
                vistas[base] = vez + 1
                token.attrSet("id", base if not vez else f"{base}-{vez}")

    md.core.ruler.push("ids_dos_titulos", ids)
    return md


def gerar_a_wiki(raiz: Path, pasta: Path) -> dict[str, str]:
    r = subprocess.run([sys.executable, str(raiz / GERAR_A_WIKI), "--saida", str(pasta), "--raiz", str(raiz)],
                       capture_output=True, text=True, check=False)
    if r.returncode != 0:
        raise ValueError(f"a Wiki não se gerou (saída {r.returncode}): {(r.stderr or r.stdout).strip()[-600:]}")
    return paginas_da_wiki(pasta)


def paginas_da_wiki(pasta: Path) -> dict[str, str]:
    paginas = {p.stem: p.read_text(encoding="utf-8") for p in sorted(pasta.glob("*.md")) if p.stem not in SEM_PAGINA}
    if NO_INDICE not in paginas:
        raise ValueError(f"{pasta} não tem a Wiki gerada (falta {NO_INDICE}.md)")
    return paginas


def fonte_da_pagina(corpo: str) -> str:
    achado = re.match(r"<!-- gerado por scripts/wiki/gerar.py a partir de (\S+);", corpo)
    return achado.group(1) if achado else ""


def caminho_da_pagina(nome: str) -> str:
    return "" if nome == NO_INDICE else f"wiki/{nome}/"


def _trocar_links(pagina: str, troca) -> str:
    return re.sub(r'\b(href|src)="([^"]*)"', lambda m: f'{m.group(1)}="{troca(m.group(2))}"', pagina)


def _imagens(raiz: Path, saida: Path) -> dict[str, str]:
    por_md5: dict[str, str] = {}
    for pasta in PASTAS_DE_IMAGEM:
        for arquivo in sorted((raiz / pasta).glob("*")) if (raiz / pasta).is_dir() else ():
            if arquivo.is_file() and arquivo.suffix.lower() in SUFIXOS_DE_IMAGEM:
                destino = saida / pasta / arquivo.name
                destino.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(arquivo, destino)
                por_md5.setdefault(hashlib.md5(arquivo.read_bytes()).hexdigest(), f"{pasta}/{arquivo.name}")
    return por_md5


def _cabeca(*, titulo: str, descricao: str, site: str, caminho: str, base: str, apoiar: str, google: str = "",
            dados: str = "") -> str:
    e = html.escape
    return CABECA.format(titulo=e(titulo), descricao=e(descricao, quote=True), url=e(site + caminho, quote=True),
                         site=site, base=base, icone=ICONE, foto=FOTO_SOCIAL, repo=REPO, apoiar=apoiar,
                         google=google, dados=dados)


def _pe(raiz: Path, wiki: dict[str, str], base: str, com_aviso: bool) -> str:
    aviso = html.escape(_gerar().aviso_das_marcas(raiz)) if com_aviso else ""
    privacidade = f' <a href="{base}{caminho_da_pagina(PRIVACIDADE)}">Privacidade</a>.' if PRIVACIDADE in wiki else ""
    return PE.format(repo=REPO, aviso=f"\n<p>{aviso}</p>" if aviso else "", privacidade=privacidade)


def _descricao(raiz: Path, corpo: str, titulo: str) -> str:
    primeira_frase = _gerar().primeira_frase

    fonte = raiz / fonte_da_pagina(corpo)
    texto = fonte.read_text(encoding="utf-8") if fonte.suffix == ".md" and fonte.is_file() else corpo.partition("\n")[2]
    itens = re.findall(r"^- \[([^\]]+)\]", texto, re.M)[:6]
    frase = re.sub(r"[*`]", "", primeira_frase(texto) or f"{titulo}: {', '.join(itens)}.")
    return frase if len(frase) <= 200 else frase[:197].rsplit(" ", 1)[0] + "…"


def links_quebrados(saida: Path) -> list[str]:
    saida = saida.resolve()
    ids = {p: set(re.findall(r'\b(?:id|name)="([^"]+)"', p.read_text(encoding="utf-8")))
           for p in saida.rglob("*.html")}
    ruins = []
    for pagina in sorted(ids):
        texto = pagina.read_text(encoding="utf-8")
        for alvo in re.findall(r'\b(?:href|src)="([^"]*)"', texto):
            if re.match(r"[a-z][a-z0-9+.-]*:|//", alvo):
                continue
            caminho, _, marca = unquote(html.unescape(alvo)).partition("#")
            destino = (pagina.parent / caminho).resolve() if caminho else pagina
            if destino.is_dir():
                destino = destino / "index.html"
            ok = destino.is_file() and destino.resolve().is_relative_to(saida.resolve()) and (
                not marca or marca in ids.get(destino, set()))
            if not ok:
                ruins.append(f"{pagina.relative_to(saida)}: {alvo}")
    return ruins


def imagens_pesadas(saida: Path) -> list[str]:
    return [f"{p.relative_to(saida)} ({p.stat().st_size // 1024} KB)" for p in sorted(saida.rglob("*"))
            if p.is_file() and p.suffix.lower() in SUFIXOS_DE_IMAGEM and p.stat().st_size > TETO_DA_IMAGEM]


def _data_do_commit(raiz: Path) -> str:
    r = subprocess.run(["git", "-C", str(raiz), "log", "-1", "--format=%cs"], capture_output=True, text=True,
                       check=False)
    return r.stdout.strip() if r.returncode == 0 else ""


def arquivo_do_google(saida: Path, nome: str) -> Path | None:
    nome = nome.strip()
    if not re.fullmatch(r"google[0-9a-f]{8,32}\.html", nome):
        return None
    alvo = saida / nome
    alvo.write_text(f"google-site-verification: {nome}", encoding="utf-8")
    return alvo


def mapa_do_site(site: str, caminhos: list[str], data: str) -> str:
    quando = f"<lastmod>{data}</lastmod>" if data else ""
    linhas = [f"<url><loc>{html.escape(site + c)}</loc>{quando}</url>" for c in caminhos]
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(linhas) + "\n</urlset>\n")


def redirecionar_o_que_mudou(saida: Path, site: str, wiki: dict[str, str], produto: str) -> None:
    for antigo, novo in MUDARAM_DE_ENDERECO.items():
        if novo not in wiki:
            continue
        pagina = saida / caminho_da_pagina(antigo) / "index.html"
        pagina.parent.mkdir(parents=True, exist_ok=True)
        titulo = html.escape(titulo_na_busca(novo, _gerar().titulo_do(wiki[novo], novo), produto))
        pagina.write_text(MUDOU.format(titulo=titulo, url=html.escape(site + caminho_da_pagina(novo), quote=True),
                                       novo=f"../{novo}/"), encoding="utf-8")


def montar(raiz: Path, saida: Path, google: str = "", wiki_pronta: Path | None = None) -> list[str]:
    site = site_do(raiz)
    md = _md()
    markdown = (raiz / "README.md").read_text(encoding="utf-8")
    titulo, descricao = titulo_e_descricao(markdown)
    formas = apoios(raiz)
    saida.mkdir(parents=True, exist_ok=True)
    por_md5 = _imagens(raiz, saida)
    with tempfile.TemporaryDirectory(prefix="wiki-") as pasta:
        origem = wiki_pronta or Path(pasta) / "wiki"
        wiki = paginas_da_wiki(origem) if wiki_pronta else gerar_a_wiki(raiz, origem)
        imagens = {f"images/{p.name}": p.read_bytes() for p in sorted((origem / "images").glob("*"))}
    publicadas = {fonte_da_pagina(corpo): nome for nome, corpo in wiki.items() if fonte_da_pagina(corpo)}
    for nome, dados in sorted(imagens.items()):
        if hashlib.md5(dados).hexdigest() not in por_md5:
            (saida / "wiki" / nome).parent.mkdir(parents=True, exist_ok=True)
            (saida / "wiki" / nome).write_bytes(dados)
            por_md5[hashlib.md5(dados).hexdigest()] = f"wiki/{nome}"
    destino_da_imagem = {n: por_md5[hashlib.md5(d).hexdigest()] for n, d in imagens.items()}

    def do_leiame(alvo: str) -> str:
        if _de_fora(alvo):
            return alvo
        caminho, _, marca = alvo.removeprefix("./").partition("#")
        sufixo = f"#{marca}" if marca else ""
        if caminho in publicadas:
            return caminho_da_pagina(publicadas[caminho]) + sufixo
        if (saida / caminho).is_file() or not caminho:
            return alvo
        return f"{REPO}/{'tree' if caminho.endswith('/') else 'blob'}/main/{caminho}{sufixo}"

    def da_wiki(alvo: str) -> str:
        if _de_fora(alvo):
            return alvo
        caminho, _, marca = alvo.partition("#")
        sufixo = f"#{marca}" if marca else ""
        if caminho in destino_da_imagem:
            return "../../" + destino_da_imagem[caminho]
        if caminho in wiki:
            return "../../" + caminho_da_pagina(caminho) + sufixo
        return alvo

    apoiar = '\n<a href="#apoie">Apoiar</a>' if formas else ""
    verificacao = ""
    if google.strip() and not google.strip().endswith(".html"):
        verificacao = f'\n<meta name="google-site-verification" content="{html.escape(google.strip(), quote=True)}">'
    corpo = _trocar_links(md.render(markdown), do_leiame)
    (saida / "index.html").write_text(
        _cabeca(titulo=titulo_na_busca(NO_INDICE, titulo, titulo), descricao=descricao, site=site, caminho="", base="",
                apoiar=apoiar, google=verificacao, dados=_json_ld(dados_do_programa(raiz, site)))
        + corpo + secao_de_apoio(formas) + _pe(raiz, wiki, "", False), encoding="utf-8")
    caminhos = [""]
    titulo_do = _gerar().titulo_do

    for nome, texto in sorted(wiki.items()):
        if nome == NO_INDICE:
            continue
        nome_da_pagina = titulo_do(texto, nome)
        pagina = saida / caminho_da_pagina(nome) / "index.html"
        pagina.parent.mkdir(parents=True, exist_ok=True)
        pagina.write_text(
            _cabeca(titulo=titulo_na_busca(nome, nome_da_pagina, titulo),
                    descricao=_descricao(raiz, texto, nome_da_pagina), site=site, caminho=caminho_da_pagina(nome),
                    base="../../", apoiar="", dados=_json_ld(dados_da_trilha(site, nome, nome_da_pagina)))
            + _trocar_links(md.render(texto), da_wiki) + _pe(raiz, wiki, "../../", nome != INICIO_DA_WIKI), encoding="utf-8")
        caminhos.append(caminho_da_pagina(nome))
    redirecionar_o_que_mudou(saida, site, wiki, titulo)
    (saida / "sitemap.xml").write_text(mapa_do_site(site, caminhos, _data_do_commit(raiz)), encoding="utf-8")
    (saida / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {site}sitemap.xml\n", encoding="utf-8")
    aviso_do_indexnow(saida, site, caminhos)
    arquivo_do_google(saida, google)
    return links_quebrados(saida) + [f"imagem acima de {TETO_DA_IMAGEM // 1024} KB: {i}" for i in imagens_pesadas(saida)]


def principal(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--raiz", type=Path, default=RAIZ)
    ap.add_argument("--google", default=os.environ.get("GOOGLE_SITE_VERIFICATION", ""))
    ap.add_argument("--wiki-pronta", type=Path)
    a = ap.parse_args(argv)
    try:
        faltam = montar(a.raiz, a.saida, a.google, a.wiki_pronta)
    except ValueError as erro:
        print(f"montar_pagina: {erro}", file=sys.stderr)
        return 1
    if faltam:
        print("montar_pagina: link que não resolve no site:\n  " + "\n  ".join(faltam), file=sys.stderr)
        return 1
    print(f"montar_pagina: {a.saida / 'index.html'}")
    return 0


if __name__ == "__main__":
    sys.exit(principal())
