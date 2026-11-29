#!/usr/bin/env python3
"""cortar-docstring.py: leva a docstring acima do limite de volta ao contrato.

    cortar-docstring.py [CAMINHO...]            conta o que cortaria, sem gravar (o padrão)
    cortar-docstring.py --aplicar [CAMINHO...]  grava os cortes e a linha datada da história
    cortar-docstring.py --lista ARQUIVO         escreve o que não cortou, com o motivo

Sem CAMINHO, varre src, scripts e tests. Fica o que cabe em ``LIMITE`` linhas (em módulo de teste, a primeira
frase); o id de sprint e de decisão que o corte levaria volta numa linha «Origem:». Só grava se a AST sem
docstrings ficar igual; não toca o arquivo que o git ignora; o que não corta sem perder contrato (arquivo
gerado, que lê além do começo de ``__doc__``, ou docstring que um teste lê) vai à lista.
"""

from __future__ import annotations

import argparse
import ast
import importlib.util
import re
import sys
import textwrap
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import ModuleType

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parent
sys.path.insert(0, str(AQUI))

from check_docstring_longa import LIMITE, PACOTE, ignorados_pelo_git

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
LE_O_PARAGRAFO = re.compile(r"__doc__[^\n]*\\n\\n")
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


@dataclass(frozen=True)
class Lidas:
    """O que algum teste lê de docstring: nomes de classe ou função, e módulos (caminho relativo à raiz)."""

    nomes: frozenset[str] = frozenset()
    modulos: frozenset[str] = frozenset()


def _modulo_de(raiz: Path, pontilhado: str) -> str | None:
    partes = pontilhado.split(".")
    for base in (Path("src"), Path(".")):
        for rel in (base.joinpath(*partes).with_suffix(".py"), base.joinpath(*partes, "__init__.py")):
            if (raiz / rel).is_file():
                return rel.as_posix()
    return None


def _apelidos(raiz: Path, arvore: ast.AST) -> dict[str, str]:
    """Cada nome importado que é módulo, com o arquivo dele."""
    apelidos: dict[str, str] = {}
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            for a in no.names:
                modulo = _modulo_de(raiz, a.name) if a.asname else None
                if modulo and a.asname:
                    apelidos[a.asname] = modulo
        elif isinstance(no, ast.ImportFrom) and no.module:
            for a in no.names:
                modulo = _modulo_de(raiz, f"{no.module}.{a.name}")
                if modulo:
                    apelidos[a.asname or a.name] = modulo
    return apelidos


def _alvos_lidos(arvore: ast.AST, le_por_caminho: bool) -> tuple[list[ast.expr], list[str]]:
    """``(expressões cujo __doc__ se lê, textos que nomeiam o alvo de um ast.get_docstring)``."""
    lacos: dict[str, list[ast.expr]] = {}
    for no in ast.walk(arvore):
        if isinstance(no, ast.For) and isinstance(no.target, ast.Name) and isinstance(no.iter, ast.Tuple | ast.List):
            lacos[no.target.id] = list(no.iter.elts)
    lidos: list[ast.expr] = []
    textos: list[str] = []
    for no in ast.walk(arvore):
        if isinstance(no, ast.Attribute) and no.attr == "__doc__":
            lidos.append(no.value)
        elif isinstance(no, ast.Call) and no.args and getattr(no.func, "attr", getattr(no.func, "id", "")) == "getdoc":
            lidos.append(no.args[0])
        elif le_por_caminho and isinstance(no, ast.Constant) and isinstance(no.value, str):
            textos.append(no.value)
    expandidos: list[ast.expr] = []
    for lido in lidos:
        expandidos += lacos.get(lido.id, [lido]) if isinstance(lido, ast.Name) else [lido]
    return expandidos, textos


def docstrings_lidas_por_teste(raiz: Path) -> Lidas:
    """O que os testes de ``tests/`` leem de docstring (``X.__doc__``, ``getdoc(X)``, ``ast.get_docstring``)."""
    nomes: set[str] = set()
    modulos: set[str] = set()
    ignorados = ignorados_pelo_git(raiz, ["tests"])
    base = raiz / "tests"
    for p in sorted(base.rglob("*.py")) if base.is_dir() else []:
        if p.relative_to(raiz).as_posix() in ignorados:
            continue
        try:
            fonte = p.read_text(encoding="utf-8")
            arvore = ast.parse(fonte) if any(m in fonte for m in ("__doc__", "getdoc", "get_docstring")) else None
        except (OSError, UnicodeDecodeError, SyntaxError):
            continue
        if arvore is None:
            continue
        apelidos = _apelidos(raiz, arvore)
        lidos, textos = _alvos_lidos(arvore, "get_docstring" in fonte)
        for lido in lidos:
            if isinstance(lido, ast.Name):
                nomes.add(lido.id)
                if lido.id in apelidos:
                    modulos.add(apelidos[lido.id])
            elif isinstance(lido, ast.Attribute):
                nomes.add(lido.attr)
        for texto in textos:
            if texto.endswith(".py") and (raiz / texto).is_file():
                modulos.add(Path(texto).as_posix())
            elif texto.isidentifier():
                nomes.add(texto)
    return Lidas(frozenset(nomes), frozenset(modulos))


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


def _comeco_do_doc(fonte: str) -> str:
    """O que o arquivo lê do próprio ``__doc__``: o primeiro parágrafo se parte em ``\\n\\n``, senão a primeira linha."""
    doc = ast.get_docstring(ast.parse(fonte), clean=False) or ""
    return doc.split("\n\n" if LE_O_PARAGRAFO.search(fonte) else "\n", 1)[0]


def reescrever(
    rel: str, fonte: str, limite: int = LIMITE, lidas: Lidas | None = None
) -> tuple[str, list[Corte], list[Sobra]]:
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
        lida = lidas is not None and (
            rel in lidas.modulos if nome == "<módulo>" else nome in lidas.nomes
        )
        if rel in NAO_TOCA:
            sobras.append(Sobra(rel, nome, total, "arquivo que a sprint não toca"))
        elif lida:
            sobras.append(Sobra(rel, nome, total, "um teste lê esta docstring"))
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
    if cortes and "__doc__" in fonte and _comeco_do_doc(fonte) != _comeco_do_doc(novo):
        motivo = "o arquivo lê o começo de __doc__"
        return fonte, [], [*sobras, *(Sobra(c.arquivo, c.nome, c.antes, motivo) for c in cortes)]
    return novo, cortes, sobras


def arquivos_de(raiz: Path, caminhos: list[str]) -> list[str]:
    pedidos = caminhos or list(RAIZES)
    ignorados = ignorados_pelo_git(raiz, pedidos)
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
    lidas = docstrings_lidas_por_teste(raiz)
    for rel in arquivos:
        try:
            fonte = (raiz / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        novo, feitos, restos = reescrever(rel, fonte, lidas=lidas)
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
