#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import html
import math
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

PACOTE = "hefesto_dualsense4unix"
FEITAS = {"feita", "absorvida", "caducou"}
ID_DE_SPRINT = re.compile(r"^[A-Z0-9][A-Z0-9-]*-\d{2}$")


def e(texto: object) -> str:
    return html.escape(str(texto))


def mil(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def rodar(raiz: Path, *cmd: str) -> str | None:
    try:
        r = subprocess.run(cmd, cwd=raiz, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def frontmatter(texto: str) -> tuple[dict[str, str], str]:
    if not texto.startswith("---\n"):
        return {}, texto
    cabeca, _, corpo = texto[4:].partition("\n---")
    campos = {}
    for linha in cabeca.splitlines():
        m = re.match(r"^([a-z_]+):\s*(.*)$", linha)
        if m:
            campos[m.group(1)] = m.group(2).split("#")[0].strip()
    return campos, corpo


def ler_sprints(raiz: Path) -> list[dict[str, str]] | None:
    pasta = raiz / "docs/process/sprints"
    if not pasta.is_dir():
        return None
    sprints = []
    for arq in sorted(pasta.glob("*.md")):
        campos, corpo = frontmatter(arq.read_text(encoding="utf-8", errors="replace"))
        if not campos.get("sprint"):
            continue
        titulo = next((ln[2:].strip() for ln in corpo.splitlines() if ln.startswith("# ")), campos["sprint"])
        sprints.append({"id": campos["sprint"], "estado": campos.get("estado") or "sem estado",
                        "frente": campos.get("frente", ""), "titulo": titulo, "arquivo": arq.name})
    return sprints


def ler_frentes(arquivo: Path | None) -> dict[str, tuple[int, str]]:
    if arquivo is None or not arquivo.is_file():
        return {}
    frentes: dict[str, tuple[int, str]] = {}
    ordem: dict[str, int] = {}
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        colunas = [c.strip() for c in linha.split("\t")]
        ident = next((c for c in colunas[1:] if ID_DE_SPRINT.match(c)), None)
        if not colunas[0] or ident is None:
            continue
        ordem.setdefault(colunas[0], len(ordem))
        frentes[ident] = (ordem[colunas[0]], colunas[0])
    return frentes


def agrupar(sprints: list[dict[str, str]], frentes: dict[str, tuple[int, str]]) -> list[tuple[str, list[dict[str, str]]]]:
    grupos: dict[tuple[int, str], list[dict[str, str]]] = defaultdict(list)
    for s in sprints:
        if s["frente"]:
            chave = (0, s["frente"])
        elif frentes:
            chave = frentes.get(s["id"], (10**6, "sem frente"))
        else:
            chave = (0, s["estado"])
        grupos[chave].append(s)
    return [(nome, grupos[(o, nome)]) for o, nome in sorted(grupos)]


def contar_testes(raiz: Path) -> Counter[str]:
    pastas: Counter[str] = Counter()
    base = raiz / "tests"
    for arq in base.rglob("test_*.py") if base.is_dir() else []:
        if "fixtures" not in arq.parts:
            pastas[str(arq.parent.relative_to(raiz))] += 1
    return pastas


def areas_do_contributing(raiz: Path) -> list[str]:
    arq = raiz / ".github/CONTRIBUTING.md"
    if not arq.is_file():
        return []
    areas: list[str] = []
    for linha in arq.read_text(encoding="utf-8").splitlines():
        if linha.startswith("| ") and "`" in linha:
            for caminho in re.findall(r"`([a-z_]+)/[^`]*`", linha):
                if caminho not in areas and (raiz / "src" / PACOTE / caminho).is_dir():
                    areas.append(caminho)
    return areas


def linhas_por_area(raiz: Path, areas: list[str]) -> Counter[str]:
    contas: Counter[str] = Counter()
    base = raiz / "src" / PACOTE
    for arq in base.rglob("*.py") if base.is_dir() else []:
        topo = arq.relative_to(base).parts[0]
        area = topo if topo in areas else "o resto"
        contas[area] += sum(1 for _ in arq.open(encoding="utf-8", errors="replace"))
    return contas


def mapa_de_imports(raiz: Path) -> tuple[list[str], Counter[tuple[str, str]]]:
    base = raiz / "src" / PACOTE
    if not base.is_dir():
        return [], Counter()
    pacotes = sorted(p.name for p in base.iterdir() if (p / "__init__.py").is_file())
    setas: Counter[tuple[str, str]] = Counter()
    for origem in pacotes:
        for arq in (base / origem).rglob("*.py"):
            try:
                arvore = ast.parse(arq.read_text(encoding="utf-8", errors="replace"))
            except SyntaxError:
                continue
            fundo = len(arq.relative_to(base).parts) - 1
            for no in ast.walk(arvore):
                nomes: list[str] = []
                if isinstance(no, ast.Import):
                    nomes = [a.name for a in no.names]
                elif isinstance(no, ast.ImportFrom):
                    if no.level == 0:
                        nomes = [f"{no.module or ''}.{a.name}" for a in no.names]
                    elif no.level <= fundo:
                        caminho = arq.relative_to(base).parts[: fundo - no.level + 1]
                        nomes = [".".join((PACOTE, *caminho, no.module or a.name)) for a in no.names]
                    elif no.level == fundo + 1:
                        nomes = [f"{PACOTE}.{no.module or a.name}" for a in no.names]
                for nome in nomes:
                    partes = nome.split(".")
                    if len(partes) > 1 and partes[0] == PACOTE and partes[1] in pacotes and partes[1] != origem:
                        setas[(origem, partes[1])] += 1
    return pacotes, setas


def svg_do_mapa(pacotes: list[str], setas: Counter[tuple[str, str]]) -> str:
    if not pacotes:
        return ""
    lado, raio = 720, 290
    pos = {p: (lado / 2 + raio * math.cos(2 * math.pi * i / len(pacotes) - math.pi / 2),
               lado / 2 + raio * math.sin(2 * math.pi * i / len(pacotes) - math.pi / 2))
           for i, p in enumerate(pacotes)}
    partes = [f'<svg viewBox="0 0 {lado} {lado}" role="img" aria-label="Quem importa quem">',
              '<defs><marker id="ponta" viewBox="0 0 10 10" refX="10" refY="5" markerWidth="9" markerHeight="9" '
              'markerUnits="userSpaceOnUse" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="ponta"/></marker></defs>']
    for (a, b), n in sorted(setas.items()):
        (x1, y1), (x2, y2) = pos[a], pos[b]
        d = math.hypot(x2 - x1, y2 - y1) or 1
        dx, dy = (x2 - x1) / d, (y2 - y1) / d
        partes.append(f'<line class="seta" data-de="{e(a)}" data-para="{e(b)}" x1="{x1 + dx * 40:.0f}" '
                      f'y1="{y1 + dy * 18:.0f}" x2="{x2 - dx * 44:.0f}" y2="{y2 - dy * 20:.0f}" '
                      f'stroke-width="{min(1 + math.log2(n), 5):.1f}" marker-end="url(#ponta)">'
                      f'<title>{e(a)} importa {e(b)} ({n})</title></line>')
    for p, (x, y) in pos.items():
        partes.append(f'<g class="caixa" data-pacote="{e(p)}"><rect x="{x - 48:.0f}" y="{y - 16:.0f}" width="96" '
                      f'height="32" rx="6"/><text x="{x:.0f}" y="{y + 5:.0f}">{e(p)}</text></g>')
    return "".join(partes) + "</svg>"


def barra(feitas: int, total: int) -> str:
    pct = round(100 * feitas / total) if total else 0
    return f'<div class="barra" title="{pct}%"><span style="width:{pct}%"></span></div>'


def secao(ident: str, titulo: str, fonte: str, corpo: str) -> str:
    return (f'<section id="{ident}"><h2>{e(titulo)}</h2><p class="fonte">Lido de {fonte}</p>{corpo}</section>')


def secao_sprints(raiz: Path, frentes_tsv: Path | None) -> str:
    sprints = ler_sprints(raiz)
    if sprints is None:
        return ""
    frentes = ler_frentes(frentes_tsv)
    grupos = agrupar(sprints, frentes)
    por_frente = bool(frentes) or any(s["frente"] for s in sprints)
    linhas = []
    for nome, lista in grupos:
        feitas = sum(s["estado"] in FEITAS for s in lista)
        em_aberto = sum(s["estado"] == "aberta" for s in lista)
        if por_frente:
            linhas.append(f'<tr data-frente="{e(nome)}"><td>{e(nome)}</td><td class="n">{em_aberto}</td>'
                          f'<td class="n">{len(lista) - em_aberto - feitas}</td>'
                          f'<td class="n">{feitas}</td><td>{barra(feitas, len(lista))}</td></tr>')
        else:
            linhas.append(f'<tr data-frente="{e(nome)}"><td>{e(nome)}</td><td class="n">{len(lista)}</td>'
                          f'<td>{barra(len(lista), len(sprints))}</td></tr>')
    cabeca = ("<tr><th>Frente</th><th>Abertas</th><th>Outros estados</th><th>Feitas</th><th>Progresso</th></tr>" if por_frente
              else "<tr><th>Estado</th><th>Sprints</th><th>Parte do total</th></tr>")
    abertas = [s for s in sprints if s["estado"] == "aberta"]
    itens = "".join(f'<li><code>{e(s["id"])}</code> {e(s["titulo"])}</li>' for s in abertas)
    fonte = "<code>docs/process/sprints/*.md</code>" + (f" e <code>{e(frentes_tsv.name)}</code>"
                                                         if frentes and frentes_tsv else "")
    corpo = (f'<p class="total">{len(sprints)} sprints, <b data-abertas>{len(abertas)}</b> abertas</p>'
             f"<table>{cabeca}{''.join(linhas)}</table>"
             f'<details><summary>As abertas ({len(abertas)})</summary><ul class="abertas">{itens}</ul></details>')
    return secao("sprints", "Sprints", fonte, corpo)


def secao_portoes(raiz: Path) -> str:
    saida = rodar(raiz, "bash", "scripts/portoes.sh", "--listar") if (raiz / "scripts/portoes.sh").is_file() else None
    if saida is None:
        return ""
    itens = [ln.partition("|") for ln in saida.splitlines() if "|" in ln]
    corpo = (f'<p class="total">{len(itens)} portões</p><table><tr><th>Portão</th><th>Comando</th></tr>'
             + "".join(f"<tr><td>{e(i)}</td><td><code>{e(c)}</code></td></tr>" for i, _, c in itens) + "</table>")
    return secao("portoes", "Portões", "<code>bash scripts/portoes.sh --listar</code>", corpo)


def secao_suite(raiz: Path) -> str:
    pastas = contar_testes(raiz)
    if not pastas:
        return ""
    maior = max(pastas.values())
    corpo = (f'<p class="total">{sum(pastas.values())} arquivos de teste</p><table>'
             + "".join(f"<tr><td><code>{e(p)}</code></td><td class='n'>{n}</td><td>{barra(n, maior)}</td></tr>"
                       for p, n in sorted(pastas.items())) + "</table>")
    return secao("suite", "Suíte", "<code>tests/**/test_*.py</code>", corpo)


def secao_tamanho(raiz: Path) -> str:
    contas = linhas_por_area(raiz, areas_do_contributing(raiz))
    if not contas:
        return ""
    maior = max(contas.values())
    corpo = (f'<p class="total">{mil(sum(contas.values()))} linhas de Python em <code>src/{PACOTE}</code></p><table>'
             + "".join(f"<tr><td>{e(a)}</td><td class='n'>{mil(n)}</td><td>{barra(n, maior)}</td></tr>"
                       for a, n in contas.most_common()) + "</table>")
    return secao("tamanho", "Tamanho do código", "<code>src/**/*.py</code>, nas áreas de <code>.github/CONTRIBUTING.md</code>",
                 corpo)


def secao_commits(raiz: Path) -> str:
    saida = rodar(raiz, "git", "log", "-15", "--date=short", "--format=%h%x09%ad%x09%s")
    if not saida:
        return ""
    ramo = (rodar(raiz, "git", "rev-parse", "--abbrev-ref", "HEAD") or "").strip()
    linhas = [ln.split("\t", 2) for ln in saida.splitlines() if ln.count("\t") >= 2]
    corpo = "<table>" + "".join(f"<tr><td><code>{e(h)}</code></td><td>{e(d)}</td><td>{e(s)}</td></tr>"
                                for h, d, s in linhas) + "</table>"
    return secao("commits", f"Últimos commits ({ramo})", "<code>git log -15</code>", corpo)


def secao_mapa(raiz: Path) -> str:
    pacotes, setas = mapa_de_imports(raiz)
    if not pacotes:
        return ""
    corpo = (f'<p class="total">{len(pacotes)} pacotes, {len(setas)} ligações; a seta vai de quem importa a quem é '
             f'importado; clique num pacote para ver só as ligações dele</p><p class="pacotes">'
             + "".join(f'<button class="caixa" data-pacote="{e(p)}">{e(p)}</button>' for p in pacotes)
             + f'</p><div class="mapa">{svg_do_mapa(pacotes, setas)}</div>')
    return secao("mapa", "Quem importa quem", f"<code>src/{PACOTE}/*/</code>, pelo <code>ast</code>", corpo)


def secao_links(raiz: Path, saida: Path) -> str:
    alvos = [raiz / ".github/CONTRIBUTING.md", *sorted((raiz / "docs/protocol").glob("*.md"))]
    itens = "".join(f'<li><a href="{e(os.path.relpath(a, saida.parent))}">{e(a.relative_to(raiz))}</a></li>'
                    for a in alvos if a.is_file())
    if not itens:
        return ""
    return secao("documentos", "Documentos", "<code>.github/</code> e <code>docs/protocol/</code>",
                 f'<ul class="docs">{itens}</ul>')


CSS = """
:root{color-scheme:light dark;--fundo:#f7f7f4;--cartao:#fff;--texto:#1f2328;--fraco:#5c6370;--linha:#d8dbe0;
--cor:#2f6fb5;--cor2:#2a9d8f;--trilho:#e6e8eb}
@media (prefers-color-scheme:dark){:root{--fundo:#16181c;--cartao:#1f2228;--texto:#e6e6e6;--fraco:#9aa1ab;
--linha:#343842;--cor:#6aa6e8;--cor2:#4fc1b3;--trilho:#2c3038}}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,sans-serif;background:var(--fundo);color:var(--texto)}
header{padding:20px 28px;border-bottom:1px solid var(--linha)}h1{margin:0;font-size:22px}
nav{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}nav a{color:var(--cor);text-decoration:none;font-size:14px}
main{display:grid;grid-template-columns:repeat(auto-fill,minmax(440px,1fr));gap:18px;padding:20px 28px}
section{background:var(--cartao);border:1px solid var(--linha);border-radius:10px;padding:16px 18px}
section#mapa,section#sprints{grid-column:1/-1}h2{margin:0 0 4px;font-size:17px}
.fonte,.hora{color:var(--fraco);font-size:13px;margin:0 0 10px}.total{font-weight:600}
table{border-collapse:collapse;width:100%}td,th{padding:4px 8px;border-bottom:1px solid var(--linha);text-align:left;
vertical-align:top}.n{text-align:right;font-variant-numeric:tabular-nums}
.barra{background:var(--trilho);border-radius:4px;height:10px;min-width:120px}
.barra span{display:block;height:100%;border-radius:4px;background:var(--cor2)}
code{font-size:13px}a{color:var(--cor)}.mapa svg{width:100%;max-width:760px;display:block;margin:auto}
.caixa rect{fill:var(--cartao);stroke:var(--cor);stroke-width:1.5}.caixa text{fill:var(--texto);font-size:12px;
text-anchor:middle}.seta{stroke:var(--fraco);opacity:.55}.ponta{fill:var(--fraco)}
.caixa{cursor:pointer}button.caixa{font:inherit;font-size:13px;margin:0 6px 6px 0;padding:3px 10px;
border:1px solid var(--cor);border-radius:6px;background:var(--cartao);color:var(--texto)}
.caixa.escolhida rect,button.caixa.escolhida{fill:var(--cor);background:var(--cor);color:var(--cartao)}
.caixa.escolhida text{fill:var(--cartao)}.foco .seta{opacity:.08}.foco .seta.ativa{opacity:1;stroke:var(--cor)}
"""

JS = """
document.querySelectorAll('.caixa').forEach(function(c){c.addEventListener('click',function(){
var svg=document.querySelector('.mapa svg'),p=c.dataset.pacote,ligado=svg.dataset.foco!==p;svg.dataset.foco=ligado?p:'';
svg.classList.toggle('foco',ligado);svg.querySelectorAll('.seta').forEach(function(s){
s.classList.toggle('ativa',ligado&&(s.dataset.de===p||s.dataset.para===p));});
document.querySelectorAll('.caixa').forEach(function(b){b.classList.toggle('escolhida',ligado&&b.dataset.pacote===p);});});});
"""


def gerar(raiz: Path, saida: Path, frentes_tsv: Path | None = None, agora: datetime | None = None) -> str:
    hora = (agora or datetime.now()).strftime("%d/%m/%Y %H:%M")
    secoes = [s for s in (secao_sprints(raiz, frentes_tsv), secao_portoes(raiz), secao_suite(raiz),
                          secao_tamanho(raiz), secao_commits(raiz), secao_mapa(raiz), secao_links(raiz, saida)) if s]
    ancoras = re.findall(r'<section id="([^"]+)"><h2>([^<]+)</h2>', "".join(secoes))
    nav = "".join(f'<a href="#{m}">{t}</a>' for m, t in ancoras)
    return (f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>Painel do Hefesto</title><style>{CSS}</style></head>'
            f'<body><header><h1>Painel do Hefesto</h1><p class="hora">Gerado em {hora}, de <code>{e(raiz.name)}</code>'
            f'</p><nav>{nav}</nav></header><main>{"".join(secoes)}</main><script>{JS}</script></body></html>\n')


def main() -> int:
    p = argparse.ArgumentParser(description="Gera o painel do projeto num HTML só, lido das fontes na hora.")
    p.add_argument("--saida", required=True, type=Path)
    p.add_argument("--frentes", type=Path, help="TSV: a frente na primeira coluna e o ID da sprint numa das outras")
    p.add_argument("--raiz", type=Path, default=Path(__file__).resolve().parent.parent)
    args = p.parse_args()
    saida = args.saida.resolve()
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(gerar(args.raiz.resolve(), saida, args.frentes), encoding="utf-8")
    print(saida)
    return 0


if __name__ == "__main__":
    sys.exit(main())
