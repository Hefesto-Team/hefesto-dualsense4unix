#!/usr/bin/env python3
"""cortar-docstring.py: leva a docstring acima do limite de volta ao contrato.

    cortar-docstring.py [CAMINHO...]            conta o que cortaria, sem gravar (o padrão)
    cortar-docstring.py --aplicar [CAMINHO...]  grava os cortes e a linha datada da história
    cortar-docstring.py --lista ARQUIVO         escreve o que não cortou, com o motivo

Sem CAMINHO, varre src, scripts e tests. Fica o que cabe em ``LIMITE`` linhas (em módulo de teste, a primeira
frase); o id de sprint e de decisão que o corte levaria volta numa linha «Origem:». Só grava se a AST sem
docstrings ficar igual; não toca o arquivo que o git ignora; o que não corta sem perder contrato (arquivo gerado, ou que lê além da primeira linha de ``__doc__``) vai à lista.
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import re
import subprocess
import sys
import textwrap
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import ModuleType

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
sys.path.insert(0, str(AQUI))

from check_docstring_longa import LIMITE, PACOTE

RAIZES = (PACOTE.as_posix(), "scripts", "tests")
NAO_TOCA = ("tests/conftest.py",)
HISTORIA = Path("docs/research/o-porque-dos-modulos.md")
TITULO_DA_HISTORIA = "## Cortes de docstring"
ID_DECISAO = r"D-\d{4}-[A-Z0-9]+(?:-[A-Z0-9]+)*"
ID_SPRINT = r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+){3,}-\d{2}"
IDS = re.compile(rf"\b(?:{ID_DECISAO}|{ID_SPRINT})\b")
FIM_DE_FRASE = (".", ".)", "!", "?")
LARGURA_DA_LINHA = 100
SO_A_PRIMEIRA_LINHA = re.compile(r"__doc__[^\n]*?(?:splitlines\(\)|split\([^)]*\))\s*\[0\]")
GERADO = re.compile(r"GERADO por", re.IGNORECASE)
ABRE = re.compile(r"""^([rRuU]?)(\"\"\"|''')""")


@dataclass(frozen=True)
class Corte:
    arquivo: str
    nome: str
    antes: int
    depois: int


@dataclass(frozen=True)
class Sobra:
    arquivo: str
    nome: str
    linhas: int
    motivo: str

    def __str__(self) -> str:
        return f"{self.arquivo}\t{self.nome}\t{self.linhas}\t{self.motivo}"


def _o_texto_enxuto() -> ModuleType:
    caminho = AQUI / "o-texto-enxuto.py"
    spec = importlib.util.spec_from_file_location("cortar_docstring_o_texto_enxuto", caminho)
    assert spec is not None and spec.loader is not None
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


def ids_de(linhas: list[str]) -> list[str]:
    vistos: list[str] = []
    for achado in IDS.findall("\n".join(linhas)):
        if achado not in vistos:
            vistos.append(achado)
    return vistos


def _blocos(texto: list[str]) -> list[int]:
    """O índice, em ``texto``, da última linha de cada parágrafo (separados por linha em branco)."""
    fins: list[int] = []
    for i, linha in enumerate(texto):
        if not linha.strip():
            continue
        if i + 1 >= len(texto) or not texto[i + 1].strip():
            fins.append(i)
    return fins


def _fim_de_frase(linha: str) -> bool:
    return linha.rstrip().endswith(FIM_DE_FRASE)


def _candidato(texto: list[str], teto: int, so_a_primeira_frase: bool) -> list[str] | None:
    """As primeiras linhas de ``texto`` que cabem em ``teto`` e terminam num limite de parágrafo ou de frase."""
    fins = _blocos(texto)
    if not fins:
        return None
    if so_a_primeira_frase:
        for i in range(0, fins[0] + 1):
            if texto[i].strip() and _fim_de_frase(texto[i]):
                if i + 1 <= teto:
                    return texto[: i + 1]
                break
    inteiros = [f for f in fins if f + 1 <= teto]
    if inteiros:
        mantido = texto[: inteiros[-1] + 1]
        if len(inteiros) > 1 and mantido[-1].rstrip().endswith(":"):
            mantido = texto[: inteiros[-2] + 1]
        return mantido
    for i in range(min(teto, fins[0] + 1) - 1, -1, -1):
        if texto[i].strip() and _fim_de_frase(texto[i]):
            return texto[: i + 1]
    return None


def _linhas_da_origem(ids: list[str], recuo: str) -> list[str]:
    corpo = textwrap.wrap("Origem: " + ", ".join(ids) + ".", width=LARGURA_DA_LINHA - len(recuo), break_long_words=False,
                          break_on_hyphens=False)
    return [recuo + linha for linha in corpo]


def escolher(texto: list[str], limite: int, modulo_de_teste: bool, recuo: str = "") -> list[str] | None:
    """As linhas de texto que ficam (com a linha «Origem:» se o corte levaria ids), ou ``None`` se nada cabe.

    O total, com a linha que fecha a docstring, nunca passa de ``limite``.
    """
    for teto in range(limite - 1, 0, -1):
        mantido = _candidato(texto, teto, modulo_de_teste)
        if mantido is None:
            continue
        if len(mantido) == 1 and mantido[0].rstrip().endswith(":"):
            mantido = [mantido[0].rstrip()[:-1] + "."]
        perdidos = [i for i in ids_de(texto) if i not in ids_de(mantido)]
        extra = ["", *_linhas_da_origem(perdidos, recuo)] if perdidos else []
        if len(mantido) + len(extra) + 1 <= limite:
            return mantido + extra
    return None


def _docstring_do_no(no: ast.AST) -> ast.Constant | None:
    corpo = getattr(no, "body", None)
    if not corpo:
        return None
    primeiro = corpo[0]
    if isinstance(primeiro, ast.Expr) and isinstance(primeiro.value, ast.Constant) \
            and isinstance(primeiro.value.value, str):
        return primeiro.value
    return None


def _novo_bloco(bruto: list[str], limite: int, modulo_de_teste: bool) -> tuple[list[str] | None, str]:
    """``(linhas novas da docstring, motivo)``: o motivo só vem quando não corta."""
    if any(linha.rstrip().endswith("\\") for linha in bruto):
        return None, "linha terminada em barra"
    primeira = bruto[0].lstrip()
    recuo = bruto[0][: len(bruto[0]) - len(primeira)]
    abre = ABRE.match(primeira)
    if abre is None:
        return None, "não abre com aspas triplas"
    aspas = abre.group(2)
    ultima = bruto[-1].rstrip()
    if not ultima.endswith(aspas):
        return None, "não fecha com aspas triplas"
    texto = [primeira[abre.end():], *bruto[1:-1], ultima[: -len(aspas)]]
    ficam = escolher(texto, limite, modulo_de_teste, recuo)
    if ficam is None:
        return None, "nenhum parágrafo nem frase cabe no limite"
    novas = [recuo + abre.group(0) + ficam[0], *ficam[1:]]
    return [*novas, recuo + aspas], ""


def reescrever(rel: str, fonte: str, limite: int = LIMITE) -> tuple[str, list[Corte], list[Sobra]]:
    """``(fonte nova, cortes, sobras)``: a docstring longa vira o contrato, ou fica e é listada."""
    cortes: list[Corte] = []
    sobras: list[Sobra] = []
    try:
        arvore = ast.parse(fonte)
    except SyntaxError:
        return fonte, cortes, sobras
    modulo_de_teste = rel.startswith("tests/")
    usa_doc = "getdoc" in fonte or any(
        "__doc__" in linha and not SO_A_PRIMEIRA_LINHA.search(linha) for linha in fonte.split("\n")
    )
    gerado = bool(GERADO.search(fonte[:400]))
    linhas = fonte.split("\n")
    alvos: list[tuple[int, int, str, int]] = []
    for no in ast.walk(arvore):
        if not isinstance(no, ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        doc = _docstring_do_no(no)
        if doc is None or doc.end_lineno is None:
            continue
        total = len(str(doc.value).splitlines())
        if total <= limite:
            continue
        nome = getattr(no, "name", "<módulo>")
        if rel in NAO_TOCA:
            sobras.append(Sobra(rel, nome, total, "arquivo que a sprint não toca"))
        elif gerado:
            sobras.append(Sobra(rel, nome, total, "arquivo gerado"))
        elif usa_doc:
            sobras.append(Sobra(rel, nome, total, "o arquivo lê __doc__"))
        else:
            alvos.append((doc.lineno, doc.end_lineno, nome, total))
    for inicio, fim, nome, total in sorted(alvos, reverse=True):
        novas, motivo = _novo_bloco(linhas[inicio - 1: fim], limite, modulo_de_teste and nome == "<módulo>")
        if novas is None:
            sobras.append(Sobra(rel, nome, total, motivo))
            continue
        linhas[inicio - 1: fim] = novas
        cortes.append(Corte(rel, nome, total, len(novas)))
    novo = "\n".join(linhas)
    if cortes and not _o_texto_enxuto().mesmo_codigo(fonte, novo):
        return fonte, [], [*sobras, *(Sobra(c.arquivo, c.nome, c.antes, "a AST mudaria") for c in cortes)]
    return novo, cortes, sobras


def _fora_do_git(raiz: Path) -> set[str] | None:
    """Os arquivos que o git ignora (``None`` fora de um repositório): o corte não os toca, o git não os guarda."""
    feito = subprocess.run(
        ["git", "-C", str(raiz), "ls-files", "-z", "--others", "--ignored", "--exclude-standard"],
        capture_output=True, text=True, check=False,
    )
    if feito.returncode != 0:
        return None
    return {r for r in feito.stdout.split("\0") if r}


def arquivos_de(raiz: Path, caminhos: list[str]) -> list[str]:
    pedidos = caminhos or list(RAIZES)
    ignorados = _fora_do_git(raiz) or set()
    achados: set[str] = set()
    for pedido in pedidos:
        base = Path(pedido)
        base = base if base.is_absolute() else raiz / base
        if base.is_file() and base.suffix == ".py":
            candidatos = [base]
        elif base.is_dir():
            candidatos = sorted(base.rglob("*.py"))
        else:
            continue
        for p in candidatos:
            try:
                achados.add(p.resolve().relative_to(raiz.resolve()).as_posix())
            except ValueError:
                continue
    return sorted(achados - ignorados)


def anotar_a_historia(raiz: Path, historia: Path, cortes: list[Corte], hoje: date) -> None:
    """Uma linha datada por arquivo cortado, no fim do documento do porquê dos módulos."""
    destino = raiz / historia
    texto = destino.read_text(encoding="utf-8") if destino.is_file() else ""
    if TITULO_DA_HISTORIA not in texto:
        abertura = (
            f"\n{TITULO_DA_HISTORIA}\n\n"
            "A docstring de mais de dez linhas volta ao contrato (D-1310-A-DOCSTRING-ACIMA-DE-DEZ-LINHAS-SO-DESCE) "
            "e o texto cortado fica no git. Uma linha por arquivo, com a data do corte.\n\n"
        )
        texto = texto.rstrip("\n") + "\n" + abertura
    por_arquivo: dict[str, list[Corte]] = {}
    for c in cortes:
        por_arquivo.setdefault(c.arquivo, []).append(c)
    data = hoje.strftime("%d/%m/%Y")
    novas = []
    for rel, lista in sorted(por_arquivo.items()):
        antes, depois = sum(c.antes for c in lista), sum(c.depois for c in lista)
        novas.append(
            f"- {data}, `{rel}`: {len(lista)} docstring(s), de {antes} para {depois} linhas; "
            f"o texto anterior está em `git log -p -- {rel}`."
        )
    destino.write_text(texto.rstrip("\n") + "\n" + "\n".join(novas) + "\n", encoding="utf-8")


def varrer(raiz: Path, arquivos: list[str], aplicar: bool) -> tuple[list[Corte], list[Sobra]]:
    cortes: list[Corte] = []
    sobras: list[Sobra] = []
    for rel in arquivos:
        try:
            fonte = (raiz / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        novo, feitos, restos = reescrever(rel, fonte)
        cortes += feitos
        sobras += restos
        if aplicar and novo != fonte:
            (raiz / rel).write_text(novo, encoding="utf-8")
    return cortes, sobras


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    p.add_argument("caminhos", nargs="*", help="arquivos ou pastas (padrão: src, scripts e tests)")
    p.add_argument("--aplicar", action="store_true", help="grava os cortes")
    p.add_argument("--sem-historia", action="store_true", help="com --aplicar: não acrescenta a linha datada")
    p.add_argument("--historia", default=str(HISTORIA), help="o documento da história (relativo à raiz)")
    p.add_argument("--lista", help="escreve neste arquivo o que não cortou, com o motivo")
    p.add_argument("--raiz", help="a raiz da árvore (padrão: a deste script)")
    a = p.parse_args(argv)
    raiz = Path(a.raiz).resolve() if a.raiz else RAIZ
    cortes, sobras = varrer(raiz, arquivos_de(raiz, a.caminhos), a.aplicar)
    antes, depois = sum(c.antes for c in cortes), sum(c.depois for c in cortes)
    verbo = "cortei" if a.aplicar else "cortaria"
    print(f"cortar-docstring: {verbo} {len(cortes)} docstring(s) em {len({c.arquivo for c in cortes})} arquivo(s), "
          f"de {antes} para {depois} linhas; {len(sobras)} ficam, listadas")
    if a.aplicar and cortes and not a.sem_historia:
        anotar_a_historia(raiz, Path(a.historia), cortes, date.today())
    if a.lista:
        Path(a.lista).write_text("".join(f"{s}\n" for s in sobras), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
