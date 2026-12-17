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
from urllib.parse import quote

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


INTERFACE = Path(__file__).resolve().parent.parent / "src" / PACOTE / "interface"


def tokens_do_topo() -> str:
    topo = INTERFACE / "topo.html"
    achado = re.search(r":root\s*\{(.*?)\}", topo.read_text(encoding="utf-8"), re.S) if topo.is_file() else None
    return achado.group(1).strip() if achado else ""


def fontes(saida: Path) -> str:
    pasta = INTERFACE / "assets/fontes"
    return "".join(f"@font-face{{font-family:'{nome}';src:url('{quote(os.path.relpath(pasta / arq, saida.parent))}') format('truetype')}}"
                   for nome, arq in (("Space Grotesk", "SpaceGrotesk-wght.ttf"), ("JetBrains Mono", "JetBrainsMono-wght.ttf"))
                   if (pasta / arq).is_file())


def barra(*partes: tuple[int, str], total: int) -> str:
    fatias = "".join(f'<i class="{c}" style="width:{100 * n / total:.1f}%"></i>' for n, c in partes if total and n)
    return f'<div class="barra">{fatias}</div>'


def numero(ident: str, rotulo: str, valor: str, cor: str, nota: str) -> str:
    return (f'<div class="quadro num" id="n-{ident}"><span>{e(rotulo)}</span>'
            f'<b data-total="{ident}" style="color:var(--{cor})">{valor}</b><small>{nota}</small></div>')


def quadro(ident: str, titulo: str, nota: str, corpo: str) -> str:
    return f'<section class="quadro {ident}" id="{ident}"><h2>{e(titulo)}<small>{nota}</small></h2>{corpo}</section>'


def dados_das_sprints(raiz: Path, frentes_tsv: Path | None) -> tuple[str, str]:
    sprints = ler_sprints(raiz)
    if sprints is None:
        return "", ""
    frentes = ler_frentes(frentes_tsv)
    grupos = agrupar(sprints, frentes)
    por_frente = bool(frentes) or any(s["frente"] for s in sprints)
    abertas = sum(s["estado"] == "aberta" for s in sprints)
    feitas = sum(s["estado"] in FEITAS for s in sprints)
    linhas = []
    for nome, lista in grupos:
        f = sum(s["estado"] in FEITAS for s in lista)
        a = sum(s["estado"] == "aberta" for s in lista)
        o = len(lista) - a - f
        if por_frente:
            linhas.append(f'<div class="fr" data-frente="{e(nome)}"><span>{e(nome.capitalize())}</span>'
                          f'{barra((f, "feita"), (a, "aberta"), (o, "outra"), total=len(lista))}'
                          f'<span class="mono"><b>{f}</b> · <b>{a}</b> · <b>{o}</b></span></div>')
        else:
            linhas.append(f'<div class="fr" data-frente="{e(nome)}"><span>{e(nome.capitalize())}</span>'
                          f'{barra((len(lista), "aberta"), total=len(sprints))}<span class="mono"><b>{len(lista)}</b></span></div>')
    legenda = ('<div class="leg"><span><i class="feita"></i>Feitas</span><span><i class="aberta"></i>Abertas</span>'
               '<span><i class="outra"></i>Outros estados</span></div>' if por_frente else "")
    nota = "feitas · abertas · outros" if por_frente else "por estado"
    num = numero("sprints", "Sprints abertas", f"<span data-abertas>{abertas}</span>", "orange",
                 f"{len(sprints) - abertas - feitas} em outros estados · {feitas} feitas")
    return num, quadro("sp", "Sprints por frente" if por_frente else "Sprints por estado", nota, legenda + "".join(linhas))


def dados_dos_portoes(raiz: Path) -> tuple[str, str]:
    saida = rodar(raiz, "bash", "scripts/portoes.sh", "--listar") if (raiz / "scripts/portoes.sh").is_file() else None
    if saida is None:
        return "", ""
    nomes = [ln.partition("|")[0] for ln in saida.splitlines() if "|" in ln]
    chips = "".join(f'<span class="chip">{e(n)}</span>' for n in nomes)
    return (numero("portoes", "Portões", str(len(nomes)), "green", "do <span class='mono'>portoes.sh</span>"),
            quadro("po", "Portões", str(len(nomes)), f'<div class="wrap">{chips}</div>'))


def dados_da_suite(raiz: Path) -> str:
    pastas = contar_testes(raiz)
    if not pastas:
        return ""
    pasta, maior = pastas.most_common(1)[0]
    return numero("suite", "Arquivos de teste", mil(sum(pastas.values())), "cyan", f"{mil(maior)} em {e(pasta)}")


def dados_do_tamanho(raiz: Path) -> tuple[str, str]:
    contas = linhas_por_area(raiz, areas_do_contributing(raiz))
    if not contas:
        return "", ""
    maior = max(contas.values())
    linhas = [f'<div class="ar" data-area="{e(a)}"><span>{e(a)}</span>{barra((n, "tamanho"), total=maior)}'
              f'<span class="mono">{mil(n)}</span></div>' for a, n in contas.most_common()]
    meio = (len(linhas) + 1) // 2
    corpo = f'<div class="cols"><div>{"".join(linhas[:meio])}</div><div>{"".join(linhas[meio:])}</div></div>'
    return (numero("tamanho", "Linhas de código", mil(sum(contas.values())), "purple", f"em {len(contas)} áreas"),
            quadro("ta", "Tamanho do código", "linhas por área", corpo))


def dados_dos_commits(raiz: Path) -> tuple[str, str]:
    saida = rodar(raiz, "git", "log", "-15", "--format=%h%x09%s")
    if not saida:
        return "", ""
    ramo = (rodar(raiz, "git", "rev-parse", "--abbrev-ref", "HEAD") or "").strip()
    linhas = [ln.split("\t", 1) for ln in saida.splitlines() if "\t" in ln]
    corpo = "".join(f'<div class="cm"><span class="mono">{e(h)}</span><span title="{e(s)}">{e(s)}</span></div>'
                    for h, s in linhas)
    return f"{e(ramo)} {e(linhas[0][0])}" if linhas else "", quadro("co", "Últimos commits", e(ramo), f'<div class="lista">{corpo}</div>')


def titulo_do_documento(arq: Path) -> str:
    return next((ln[2:].replace("`", "").strip() for ln in arq.read_text(encoding="utf-8").splitlines()
                 if ln.startswith("# ")), arq.stem)


def dados_dos_documentos(raiz: Path, saida: Path) -> tuple[str, str]:
    contrib = raiz / ".github/CONTRIBUTING.md"
    alvos = [a for a in (contrib, *sorted((raiz / "docs/protocol").glob("*.md"))) if a.is_file()]
    if not alvos:
        return "", ""
    links = "".join(f'<a class="btn" href="{e(os.path.relpath(a, saida.parent))}" title="{e(titulo_do_documento(a))}">'
                    f"{e(a.stem)}</a>" for a in alvos)
    topo = (f'<a class="btn" href="{e(os.path.relpath(contrib, saida.parent))}">Como contribuir</a>'
            if contrib.is_file() else "")
    return topo, quadro("do", "Documentos", str(len(alvos)), f'<div class="wrap">{links}</div>')


def nome_do_mapa(saida: Path) -> Path:
    return saida.with_name(f"{saida.stem}-mapa.html")


def pagina(saida: Path, titulo: str, cabeca: str, corpo: str, css: str, js: str = "") -> str:
    return (f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{e(titulo)}</title>'
            f"<style>{fontes(saida)}:root{{{tokens_do_topo()}}}{CSS}{css}</style></head>"
            f"<body><header>{cabeca}</header>{corpo}{f'<script>{js}</script>' if js else ''}</body></html>\n")


CSS = """
*{box-sizing:border-box}html,body{margin:0;height:100%;overflow:hidden}
body{background:var(--app-bg);color:var(--fg);font:13px/1.35 'Space Grotesk',system-ui,sans-serif;
display:flex;flex-direction:column}
.mono{font-family:'JetBrains Mono',ui-monospace,monospace}
header{display:flex;align-items:center;gap:16px;padding:14px 22px 10px;border-bottom:1px solid var(--border-sutil)}
header h1{margin:0;font-size:22px;color:var(--pink);font-weight:700}header h1 b{color:var(--fg)}
header .sub{color:var(--texto-mudo);font-size:12px}header .links{margin-left:auto;display:flex;gap:8px}
.btn{display:inline-flex;align-items:center;height:26px;padding:0 11px;border:1px solid var(--border-forte);
border-radius:6px;color:var(--fg);font-size:12px;text-decoration:none;background:transparent;white-space:nowrap;
transition:border-color .15s,color .15s}.btn:hover{border-color:var(--cyan);color:var(--cyan)}
.quadro{background:var(--panel);border:1px solid var(--border-sutil);border-radius:10px;padding:12px 14px;
min-width:0;min-height:0;overflow:hidden}
.quadro h2{margin:0 0 8px;font-size:13.5px;color:var(--purple);font-weight:600;display:flex;align-items:center;gap:8px}
.quadro h2 small{margin-left:auto;color:var(--texto-mudo);font-weight:400;font-size:11px}
.barra{height:8px;border-radius:4px;background:var(--fundo-da-pagina);overflow:hidden;display:flex}
.barra i{display:block;height:100%}
.feita{background:var(--green)}.aberta{background:var(--orange)}.outra{background:var(--yellow);opacity:.7}
.tamanho{background:var(--cyan)}
"""

CSS_DO_PAINEL = """
main{flex:1;min-height:0;display:grid;grid-template-columns:repeat(4,minmax(0,1fr));
grid-template-rows:auto minmax(0,1fr) auto;gap:12px;padding:14px 22px}
.num{display:flex;flex-direction:column;gap:2px}.num span{color:var(--texto-mudo);font-size:12px}
.num b{font-size:28px;font-weight:700}.num b span{color:inherit;font-size:inherit}
.num small{color:var(--texto-suave);font-size:11.5px}
.sp{grid-column:1/3}.co{grid-column:3/5}.ta{grid-column:1/3}.po{grid-column:3/4}.do{grid-column:4/5}
.fr,.ar{display:grid;grid-template-columns:110px minmax(0,1fr) 92px;align-items:center;gap:10px;padding:4px 0}
.fr .mono,.ar .mono{text-align:right;font-size:11.5px;color:var(--texto-suave)}.fr .mono b{font-weight:400}
.ar{grid-template-columns:90px minmax(0,1fr) 60px;padding:2px 0}.ta .cols{display:grid;grid-template-columns:1fr 1fr;
column-gap:24px}
.leg{display:flex;gap:14px;font-size:11.5px;color:var(--texto-mudo);margin-bottom:4px}
.leg i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
.wrap{display:flex;flex-wrap:wrap;gap:6px}.do .btn{height:22px;padding:0 8px;font-size:11px}
.chip{display:inline-flex;align-items:center;gap:6px;height:22px;padding:0 9px;border:1px solid var(--border-forte);
border-radius:11px;font-size:11.5px;color:var(--texto-suave)}
.chip::before{content:"";width:7px;height:7px;border-radius:50%;background:var(--green)}
.co{display:flex;flex-direction:column}.lista{flex:1;min-height:0;display:flex;flex-flow:column wrap;overflow:hidden}
.cm{width:100%;display:grid;grid-template-columns:86px minmax(0,1fr);gap:10px;padding:4px 0;border-bottom:1px solid var(--border-sutil);
font-size:12px}.cm .mono{color:var(--cyan);font-size:11px}
.cm span:last-child{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:var(--texto-suave)}
"""

CSS_DO_MAPA = """
main{flex:1;min-height:0;display:flex;flex-direction:column;gap:10px;padding:14px 22px}
.pacotes{display:flex;flex-wrap:wrap;gap:6px}.mapa{flex:1;min-height:0}
.mapa svg{height:100%;width:100%;display:block}
.caixa rect{fill:var(--panel);stroke:var(--purple);stroke-width:1.5}.caixa text{fill:var(--fg);font-size:12px;
text-anchor:middle;font-family:'JetBrains Mono',ui-monospace,monospace}
.seta{stroke:var(--texto-mudo);opacity:.55;transition:opacity .15s}.ponta{fill:var(--texto-mudo)}
.caixa{cursor:pointer}button.caixa{font:inherit;font-size:12px;height:26px;padding:0 11px;border:1px solid var(--border-forte);
border-radius:6px;background:transparent;color:var(--fg);transition:border-color .15s,background .15s}
.caixa.escolhida rect{fill:var(--purple)}button.caixa.escolhida{background:var(--sel-bg);border-color:var(--purple)}
.caixa.escolhida text{fill:var(--app-bg)}.foco .seta{opacity:.08}.foco .seta.ativa{opacity:1;stroke:var(--cyan)}
"""

JS = """
document.querySelectorAll('.caixa').forEach(function(c){c.addEventListener('click',function(){
var svg=document.querySelector('.mapa svg'),p=c.dataset.pacote,ligado=svg.dataset.foco!==p;svg.dataset.foco=ligado?p:'';
svg.classList.toggle('foco',ligado);svg.querySelectorAll('.seta').forEach(function(s){
s.classList.toggle('ativa',ligado&&(s.dataset.de===p||s.dataset.para===p));});
document.querySelectorAll('.caixa').forEach(function(b){b.classList.toggle('escolhida',ligado&&b.dataset.pacote===p);});});});
"""


def gerar_mapa(raiz: Path, saida: Path) -> str | None:
    pacotes, setas = mapa_de_imports(raiz)
    if not pacotes:
        return None
    cabeca = (f'<h1>Hefesto <b>Quem importa quem</b></h1><span class="sub">{len(pacotes)} pacotes · {len(setas)} ligações'
              f'</span><div class="links"><a class="btn" href="{e(saida.name)}">Painel</a></div>')
    corpo = ('<main><div class="pacotes">'
             + "".join(f'<button class="caixa" data-pacote="{e(p)}">{e(p)}</button>' for p in pacotes)
             + f'</div><div class="mapa">{svg_do_mapa(pacotes, setas)}</div></main>')
    return pagina(saida, "Quem importa quem no Hefesto", cabeca, corpo, CSS_DO_MAPA, JS)


def gerar(raiz: Path, saida: Path, frentes_tsv: Path | None = None, agora: datetime | None = None) -> str:
    hora = (agora or datetime.now()).strftime("%d/%m/%Y %H:%M")
    n_sprints, q_sprints = dados_das_sprints(raiz, frentes_tsv)
    n_portoes, q_portoes = dados_dos_portoes(raiz)
    n_tamanho, q_tamanho = dados_do_tamanho(raiz)
    onde, q_commits = dados_dos_commits(raiz)
    contribuir, q_documentos = dados_dos_documentos(raiz, saida)
    mapa = (f'<a class="btn" href="{e(nome_do_mapa(saida).name)}">Mapa de quem importa quem</a>'
            if mapa_de_imports(raiz)[0] else "")
    cabeca = (f'<h1>Hefesto <b>Painel</b></h1><span class="sub">Gerado em {hora}{f" · {onde}" if onde else ""}</span>'
              f'<div class="links">{mapa}{contribuir}</div>')
    corpo = "".join((n_sprints, n_portoes, dados_da_suite(raiz), n_tamanho, q_sprints, q_commits, q_tamanho, q_portoes,
                     q_documentos))
    return pagina(saida, "Painel do Hefesto", cabeca, f"<main>{corpo}</main>", CSS_DO_PAINEL)


def main() -> int:
    p = argparse.ArgumentParser(description="Gera o painel do projeto e o mapa de quem importa quem, lidos das fontes na hora.")
    p.add_argument("--saida", required=True, type=Path)
    p.add_argument("--frentes", type=Path, help="TSV: a frente na primeira coluna e o ID da sprint numa das outras")
    p.add_argument("--raiz", type=Path, default=Path(__file__).resolve().parent.parent)
    args = p.parse_args()
    saida = args.saida.resolve()
    raiz = args.raiz.resolve()
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(gerar(raiz, saida, args.frentes), encoding="utf-8")
    mapa = gerar_mapa(raiz, saida)
    if mapa is not None:
        nome_do_mapa(saida).write_text(mapa, encoding="utf-8")
    print(saida)
    return 0


if __name__ == "__main__":
    sys.exit(main())
