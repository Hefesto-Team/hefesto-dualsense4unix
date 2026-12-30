#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import csv
import difflib
import gettext
import hashlib
import io
import json
import math
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib  # type: ignore[no-redef]

RAIZ = Path(__file__).resolve().parents[1]
LISTA = RAIZ / "docs/data/linguas.toml"
PO = RAIZ / "po"
FONTE = RAIZ / "src/hefesto_dualsense4unix"
PAGINAS = FONTE / "interface/paginas"
COMPILADA = FONTE / "locale/linguas.json"
ROTULOS_DO_TRIPODE = RAIZ / "docs/data/rotulos-do-tripode.csv"
GRUPOS_DO_TRIPODE = RAIZ / "docs/data/mapa-da-bancada.csv"
DEFEITOS_DO_TRIPODE = RAIZ / "docs/data/defeitos-da-bancada.csv"
LUGAR_DO_TRIPODE = "Trípode"
NOME_DA_LINGUA = "o nome desta língua, escrito nela mesma"
EXPLICA_O_NOME = "O nome desta língua, escrito nela mesma (exemplo: Français). Aparece na lista de línguas."
PLURAL_DE_QUEM_CHEGA = "nplurals=2; plural=(n != 1);"
FALSA = "xx"
FATOR_DA_FALSA = 1.4
MODULO_DO_MOLDE = "hefesto_dualsense4unix.utils.i18n"
MOLDES = ("_", "t", "tn")
SEMELHANCA = 0.75

CAMPO = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]*\}")
BRANCO = re.compile(r"[ \t\n\r\f]+")
LETRA = re.compile(r"[^\W\d_]")
ACENTO = re.compile(r"[À-ÖØ-öø-ÿ]")
MARCACAO = re.compile(r"<[A-Za-z/!]")
DE_CODIGO = re.compile(r"[{}<>=;\\|^~@#$_\x00]|://|^[.\[#]|\w:\w")
FRASE_SEM_ACENTO = re.compile(r"[A-ZÀ-Ý][a-zà-ÿ]+(?:,? [^\s]+)+")
CHAMADA_DA_PAGINA = re.compile(r"\bhefesto\.(tn?)\(\s*")
VAZIOS = frozenset({"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source",
                    "track", "wbr"})
MUDOS = frozenset({"script", "style", "textarea"})
AGUDO = str.maketrans("aeiouAEIOU", "áéíóúÁÉÍÓÚ")
VOGAL = re.compile(r"[aeiouáéíóúâêôãõAEIOUÁÉÍÓÚ]")

LUGAR_DO_ATRIBUTO = {
    "title": "dica", "data-dica": "dica", "data-dica-aceso": "dica", "data-dica-apagado": "dica",
    "data-dica-do-canal": "dica",
    "aria-label": "nome lido pelo leitor de tela", "label": "grupo de opções",
    "placeholder": "exemplo dentro do campo", "alt": "descrição da imagem", "data-titulo": "título da janela",
}
LUGAR_DO_ELEMENTO = {
    "button": "botão", "option": "opção de lista", "th": "cabeçalho de tabela", "label": "rótulo",
    "h1": "título", "h2": "título", "h3": "título", "h4": "título", "summary": "título", "title": "dica",
    "a": "atalho",
}
AREA_DO_PYTHON = (
    ("app/tray.py", "Menu da bandeja"), ("app/", "Janela e avisos"), ("cli/", "Terminal"),
    ("daemon/", "Serviço"), ("interface/", "Tela"), ("mods/", "Extensões"),
)


class Recusa(Exception):
    pass


def lista() -> dict[str, Any]:
    return tomllib.loads(LISTA.read_text(encoding="utf-8"))


def chave(texto: str) -> str:
    return BRANCO.sub(" ", texto).strip(" ")


def _sem_o_que_fica(texto: str, ficam: Iterable[str]) -> str:
    for palavra in sorted(ficam, key=len, reverse=True):
        texto = re.sub(rf"(?<![^\W_]){re.escape(palavra)}(?![^\W_])", " ", texto)
    return texto


def e_frase(texto: str, ficam: Iterable[str]) -> bool:
    return len(LETRA.findall(_sem_o_que_fica(texto, ficam))) >= 2


def parece_frase(texto: str) -> bool:
    texto = texto.strip()
    if len(texto) < 4 or DE_CODIGO.search(texto):
        return False
    if ACENTO.search(texto):
        return bool(re.search(r"[a-zà-ÿ]{2}", texto))
    return bool(FRASE_SEM_ACENTO.fullmatch(texto.rstrip(".!?…:"))) and bool(re.search(r" [a-zà-ÿ]", texto))


@dataclass
class Frase:
    texto: str
    plural: str = ""
    contexto: str = ""
    lugares: dict[str, list[str]] = field(default_factory=dict)
    arquivos: list[str] = field(default_factory=list)
    do_molde: bool = False

    def anotar(self, lugar: str, pagina: str, arquivo: str) -> None:
        onde = self.lugares.setdefault(lugar, [])
        if pagina not in onde:
            onde.append(pagina)
        if arquivo not in self.arquivos:
            self.arquivos.append(arquivo)

    def explicacao(self) -> str:
        partes = []
        for lugar, paginas in self.lugares.items():
            nomes = ", ".join(paginas[:3]) + (f" e mais {len(paginas) - 3}" if len(paginas) > 3 else "")
            partes.append(f"{nomes}: {lugar}" if nomes else lugar)
        return "; ".join(partes)


Catalogo = dict[tuple[str, str], Frase]


class Colheita:
    def __init__(self, conf: dict[str, Any]) -> None:
        self.conf = conf
        self.ficam: list[str] = list(conf["nao_se_traduz"])
        self.contexto: dict[str, list[str]] = conf.get("contexto", {})
        self.frases: Catalogo = {}
        self.fora_da_lista: list[tuple[str, str, str]] = []

    def por(self, texto: str, lugar: str, pagina: str, arquivo: str, *, plural: str = "",
            do_molde: bool = False) -> None:
        texto = texto if do_molde else chave(texto)
        if not e_frase(texto, self.ficam):
            return
        contexto = arquivo if arquivo in self.contexto.get(texto, ()) else ""
        frase = self.frases.setdefault((contexto, texto), Frase(texto, plural, contexto, do_molde=do_molde))
        frase.plural = frase.plural or plural
        frase.do_molde = frase.do_molde or do_molde
        frase.anotar(lugar, pagina, arquivo)


class LeitorDaPagina(HTMLParser):
    def __init__(self, colheita: Colheita, pagina: str, arquivo: str, *, no_corpo: bool = False,
                 do_script: bool = False) -> None:
        super().__init__(convert_charrefs=True)
        self.c, self.pagina, self.arquivo = colheita, pagina, arquivo
        self.no_corpo, self.do_script = no_corpo, do_script
        conf = colheita.conf
        self.atributos = frozenset(conf["atributos"])
        self.ficam = frozenset(conf["atributos_que_ficam"])
        marca, _, valor = conf["marca_do_intacto"].partition("=")
        self.marca = (marca, valor)
        self.pilha: list[tuple[str, bool]] = []
        self.script: list[str] = []

    def _intacto(self) -> bool:
        return any(intacto for _, intacto in self.pilha)

    def _mudo(self) -> str:
        return next((nome for nome, _ in reversed(self.pilha) if nome in MUDOS), "")

    def _lugar(self) -> str:
        for nome, _ in reversed(self.pilha):
            if nome in LUGAR_DO_ELEMENTO:
                return LUGAR_DO_ELEMENTO[nome]
        return "texto"

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._abrir(tag, attrs)
        if tag not in VAZIOS:
            self.pilha.append((tag, self._intacto() or (self.marca[0], self.marca[1]) in attrs))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._abrir(tag, attrs)

    def _abrir(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "body":
            self.no_corpo = True
        if not self.no_corpo or self._intacto() or (self.marca[0], self.marca[1]) in attrs:
            return
        for nome, valor in attrs:
            if not valor or "\x00" in valor:
                continue
            if nome in self.atributos:
                self.c.por(valor, self._do_script(LUGAR_DO_ATRIBUTO.get(nome, "texto do botão")),
                           self.pagina, self.arquivo)
            elif nome not in self.ficam and not self.do_script and parece_frase(valor) \
                    and e_frase(valor, self.c.ficam):
                self.c.fora_da_lista.append((self.arquivo, nome, valor))

    def _do_script(self, lugar: str) -> str:
        return f"{lugar} que a página escreve" if self.do_script else lugar

    def handle_endtag(self, tag: str) -> None:
        nomes = [nome for nome, _ in self.pilha]
        if tag not in nomes:
            return
        while self.pilha.pop()[0] != tag:
            pass
        if tag == "script" and self.script:
            texto, self.script = "".join(self.script), []
            ler_o_script(self.c, texto, self.pagina, self.arquivo)

    def handle_data(self, data: str) -> None:
        mudo = self._mudo()
        if mudo == "script":
            self.script.append(data)
        if mudo or not self.no_corpo or self._intacto() or "\x00" in data:
            return
        self.c.por(data, self._do_script(self._lugar()), self.pagina, self.arquivo)


def _fim_da_expressao(js: str, i: int) -> int:
    fundo = 1
    while i < len(js) and fundo:
        c = js[i]
        if c in "'\"`":
            i = _fim_do_literal(js, i)[1]
            continue
        fundo += (c == "{") - (c == "}")
        i += 1
    return i


ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "b": "\b", "f": "\f", "v": "\v", "\n": ""}


def _fim_do_literal(js: str, i: int) -> tuple[str, int]:
    aspa, partes = js[i], []
    i += 1
    while i < len(js):
        c = js[i]
        if c == "\\" and i + 1 < len(js):
            d = js[i + 1]
            if d in "ux" and (m := re.match(r"u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})", js[i + 1:])):
                partes.append(chr(int(m.group(1) or m.group(2), 16)))
                i += 1 + m.end()
                continue
            partes.append(ESCAPES.get(d, d))
            i += 2
        elif c == aspa:
            return "".join(partes), i + 1
        elif aspa == "`" and js.startswith("${", i):
            partes.append("\x00")
            i = _fim_da_expressao(js, i + 2)
        elif c == "\n" and aspa != "`":
            return "".join(partes), i
        else:
            partes.append(c)
            i += 1
    return "".join(partes), i


ANTES_DA_REGEX = frozenset("(,=:[!&|?{};\n")


def literais_do_script(js: str) -> Iterator[tuple[int, str]]:
    i, ultimo = 0, "\n"
    while i < len(js):
        c = js[i]
        if js.startswith("//", i):
            i = js.find("\n", i) if "\n" in js[i:] else len(js)
        elif js.startswith("/*", i):
            fim = js.find("*/", i + 2)
            i = len(js) if fim < 0 else fim + 2
        elif c in "'\"`":
            inicio = i
            texto, i = _fim_do_literal(js, i)
            yield inicio, texto
            ultimo = "x"
        elif c == "/" and ultimo in ANTES_DA_REGEX:
            i += 1
            na_classe = False
            while i < len(js) and js[i] != "\n" and (na_classe or js[i] != "/"):
                na_classe = (na_classe or js[i] == "[") and js[i] != "]"
                i += 2 if js[i] == "\\" else 1
            i += 1
            ultimo = "x"
        else:
            if not c.isspace() or c == "\n":
                ultimo = c
            i += 1


PEDACO_DE_ETIQUETA = re.compile(r'^[^<>]*"\s*/?>|=\s*"[^"<>]*$')
ATRIBUTO_INTEIRO = re.compile(r'([A-Za-z][\w-]*)="([^"]*)"')


def _so_os_atributos(pedaco: str) -> str:
    return "<i " + " ".join(f'{nome}="{valor}"' for nome, valor in ATRIBUTO_INTEIRO.findall(pedaco)) + "></i>"


def marcacao_inteira(texto: str) -> str:
    if "<" not in texto and ">" not in texto:
        return _so_os_atributos(re.sub(r'[A-Za-z][\w-]*="[^"]*$', "", texto))
    abre, fecha = texto.find("<"), texto.find(">")
    if fecha >= 0 and (abre < 0 or fecha < abre):
        texto = _so_os_atributos(texto[:fecha]) + texto[fecha + 1:]
    abre, fecha = texto.rfind("<"), texto.rfind(">")
    if abre > fecha:
        texto = texto[:abre] + _so_os_atributos(re.sub(r'[A-Za-z][\w-]*="[^"]*$', "", texto[abre:]))
    return texto


def ler_o_script(colheita: Colheita, js: str, pagina: str, arquivo: str) -> None:
    das_chamadas: dict[int, str] = {}
    for achado in CHAMADA_DA_PAGINA.finditer(js):
        das_chamadas[achado.end()] = achado.group(1)
    pendente = ""
    for inicio, texto in literais_do_script(js):
        molde = das_chamadas.get(inicio, "")
        if pendente:
            colheita.por(pendente, "texto que a página escreve", pagina, arquivo, plural=texto, do_molde=True)
            pendente = ""
        elif molde == "tn":
            pendente = texto
        elif molde == "t":
            colheita.por(texto, "texto que a página escreve", pagina, arquivo, do_molde=True)
        elif MARCACAO.search(texto) or PEDACO_DE_ETIQUETA.search(texto):
            leitor = LeitorDaPagina(colheita, pagina, arquivo, no_corpo=True, do_script=True)
            leitor.feed(marcacao_inteira(texto))
            leitor.close()
        elif parece_frase(texto):
            colheita.por(texto, "texto que a página escreve", pagina, arquivo)


ABA_ATIVA = re.compile(r'<a class="aba ativa"[^>]*>([^<]+)</a>')


def nome_da_pagina(arquivo: str, doc: str) -> str:
    aba = ABA_ATIVA.search(doc)
    if aba:
        return f"Aba {aba.group(1).strip()}"
    titulo = re.search(r"<title>([^<]*)</title>", doc)
    cru = (titulo.group(1) if titulo else arquivo).split("—")[-1].strip()
    return cru[:1].upper() + cru[1:]


def paginas_geradas(pasta: Path = PAGINAS) -> list[Path]:
    from hefesto_dualsense4unix.interface import gerar

    return [pasta / nome for nome in sorted(gerar.PAGINAS.values()) if (pasta / nome).is_file()]


def ler_as_paginas(colheita: Colheita, pasta: Path = PAGINAS) -> None:
    for arquivo in paginas_geradas(pasta):
        doc = arquivo.read_text(encoding="utf-8")
        leitor = LeitorDaPagina(colheita, nome_da_pagina(arquivo.name, doc), arquivo.name)
        leitor.feed(doc)
        leitor.close()


def _moldes_importados(arvore: ast.Module) -> tuple[set[str], set[str]]:
    nomes: set[str] = set()
    modulos: set[str] = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.ImportFrom) and no.module == MODULO_DO_MOLDE:
            nomes.update(a.asname or a.name for a in no.names if a.name in MOLDES)
        elif isinstance(no, ast.ImportFrom) and no.module == MODULO_DO_MOLDE.rpartition(".")[0]:
            modulos.update(a.asname or a.name for a in no.names if a.name == "i18n")
    return nomes, modulos


def _area_do_molde(rel: str) -> str:
    dentro = rel.split("hefesto_dualsense4unix/", 1)[-1]
    return next((nome for prefixo, nome in AREA_DO_PYTHON if dentro.startswith(prefixo)), "Programa")


def ler_o_python(colheita: Colheita, pasta: Path = FONTE) -> None:
    for arquivo in sorted(pasta.rglob("*.py")):
        fonte = arquivo.read_text(encoding="utf-8")
        if "i18n" not in fonte:
            continue
        arvore = ast.parse(fonte)
        nomes, modulos = _moldes_importados(arvore)
        if arquivo == FONTE / "utils/i18n.py" or not (nomes or modulos):
            continue
        rel = arquivo.relative_to(RAIZ).as_posix() if arquivo.is_relative_to(RAIZ) else arquivo.name
        for no in ast.walk(arvore):
            if not isinstance(no, ast.Call) or not no.args:
                continue
            f = no.func
            nome = f.id if isinstance(f, ast.Name) and f.id in nomes else (
                f.attr if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name)
                and f.value.id in modulos and f.attr in MOLDES else "")
            textos = [a.value for a in no.args[:2] if isinstance(a, ast.Constant) and isinstance(a.value, str)]
            if not nome or not textos:
                continue
            plural = textos[1] if nome.endswith("tn") and len(textos) > 1 else ""
            colheita.por(textos[0], _area_do_molde(rel), "", rel, plural=plural, do_molde=True)


def ler_o_tripode(colheita: Colheita, rotulos: Path = ROTULOS_DO_TRIPODE, grupos: Path = GRUPOS_DO_TRIPODE,
                  defeitos: Path = DEFEITOS_DO_TRIPODE) -> None:
    for arquivo, coluna in ((grupos, "grupo"), (rotulos, "rotulo"), (defeitos, "nome")):
        rel = arquivo.relative_to(RAIZ).as_posix() if arquivo.is_relative_to(RAIZ) else arquivo.name
        with arquivo.open(encoding="utf-8", newline="") as aberto:
            linhas = list(csv.DictReader(aberto))
        for texto in dict.fromkeys(x[coluna] for x in linhas if x[coluna] not in x.get("chave", "")):
            colheita.por(texto, LUGAR_DO_TRIPODE, "", rel)


def garantir_as_paginas() -> None:
    from hefesto_dualsense4unix.interface import gerar

    gerar.garantir(em_dia=True)


def extrair(conf: dict[str, Any] | None = None, *, paginas: Path = PAGINAS, python: Path | None = FONTE,
            ) -> Colheita:
    colheita = Colheita(conf or lista())
    ler_as_paginas(colheita, paginas)
    if python is not None:
        ler_o_python(colheita, python)
        ler_o_tripode(colheita)
    return colheita


@dataclass
class Entrada:
    msgid: str = ""
    msgstr: list[str] = field(default_factory=lambda: [""])
    plural: str = ""
    contexto: str = ""
    difusa: bool = False
    antes: str = ""
    explica: str = ""
    arquivos: list[str] = field(default_factory=list)
    campos: bool = False
    linha: int = 0

    @property
    def chave(self) -> tuple[str, str]:
        return (self.contexto, self.msgid)

    def traduzida(self) -> bool:
        return all(self.msgstr) and not self.difusa


def _cru(texto: str) -> str:
    return texto.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t")


def _lido(texto: str) -> str:
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), texto)


LINHA_DE_CAMPO = re.compile(r'(msgctxt|msgid_plural|msgid|msgstr(?:\[(\d+)\])?)[ \t]+(.*)$')


def ler_po(texto: str, nome: str = "") -> tuple[dict[str, str], list[Entrada], list[str]]:
    entradas: list[Entrada] = []
    erros: list[str] = []
    atual = Entrada()
    campo = ""
    indice = 0

    def fechar() -> None:
        nonlocal atual, campo
        if campo:
            entradas.append(atual)
        atual, campo = Entrada(), ""

    def por(valor: str) -> None:
        if campo == "msgctxt":
            atual.contexto += valor
        elif campo == "msgid":
            atual.msgid += valor
        elif campo == "msgid_plural":
            atual.plural += valor
        elif campo.startswith("msgstr"):
            while len(atual.msgstr) <= indice:
                atual.msgstr.append("")
            atual.msgstr[indice] += valor

    for numero, linha in enumerate(texto.splitlines(), 1):
        limpa = linha.strip()
        if not limpa:
            fechar()
            continue
        if limpa.startswith("#"):
            if campo.startswith("msgstr"):
                fechar()
            if limpa.startswith("#,") and "fuzzy" in limpa:
                atual.difusa = True
            elif limpa.startswith("#| msgid "):
                atual.antes = _lido(limpa[len("#| msgid "):].strip('"'))
            continue
        achado = LINHA_DE_CAMPO.match(limpa)
        resto = achado.group(3) if achado else limpa
        if len(resto) < 2 or not resto.startswith('"') or not resto.endswith('"') \
                or re.search(r'(?<!\\)(?:\\\\)*"', resto[1:-1]):
            erros.append(f"{nome}, linha {numero}: o texto tem de ficar entre aspas, uma no começo e uma no fim "
                         f'da linha; aspas no meio do texto se escrevem \\"')
            continue
        if achado:
            nome_do_campo = achado.group(1)
            if nome_do_campo in ("msgctxt", "msgid") and campo.startswith("msgstr"):
                fechar()
            if nome_do_campo == "msgid" or (nome_do_campo == "msgctxt" and not campo):
                atual.linha = atual.linha or numero
            campo = nome_do_campo
            indice = int(achado.group(2) or 0)
        elif not campo:
            erros.append(f"{nome}, linha {numero}: a linha não começa com msgid nem com msgstr")
            continue
        por(_lido(resto[1:-1]))
    fechar()
    cabecalho: dict[str, str] = {}
    if entradas and not entradas[0].msgid:
        for linha in entradas.pop(0).msgstr[0].splitlines():
            nome_do_campo, _, valor = linha.partition(":")
            cabecalho[nome_do_campo.strip()] = valor.strip()
    return cabecalho, entradas, erros


def quantas_formas(regra: str) -> int:
    achado = re.search(r"nplurals\s*=\s*(\d+)", regra)
    return int(achado.group(1)) if achado else 2


def escrever_po(codigo: str, nome: str, regra: str, entradas: list[Entrada], conf: dict[str, Any]) -> str:
    linhas = [
        f"# Hefesto - DualSense4Unix: {nome or codigo} ({codigo})" if codigo else
        "# Hefesto - DualSense4Unix: as frases do programa, em português.",
        "# A linha msgid é o português e não muda; a tradução vai na linha msgstr, entre as aspas.",
        "# O que fica entre chaves, como {n}, se copia igual. Este bloco do alto é refeito sozinho.",
        'msgid ""',
        'msgstr ""',
        f'"Project-Id-Version: {conf["dominio"]}\\n"',
    ]
    if codigo:
        linhas.append(f'"Language: {codigo}\\n"')
    linhas += ['"MIME-Version: 1.0\\n"', '"Content-Type: text/plain; charset=UTF-8\\n"',
               '"Content-Transfer-Encoding: 8bit\\n"']
    if codigo:
        linhas.append(f'"Plural-Forms: {regra}\\n"')
    for e in entradas:
        linhas.append("")
        if e.explica:
            linhas.append(f"#. {e.explica}")
        if e.arquivos:
            linhas.append("#: " + " ".join(e.arquivos))
        marcas = (["fuzzy"] if e.difusa else []) + (["python-brace-format"] if e.campos else [])
        if marcas:
            linhas.append("#, " + ", ".join(marcas))
        if e.antes:
            linhas.append(f'#| msgid "{_cru(e.antes)}"')
        if e.contexto:
            linhas.append(f'msgctxt "{_cru(e.contexto)}"')
        linhas.append(f'msgid "{_cru(e.msgid)}"')
        if e.plural:
            linhas.append(f'msgid_plural "{_cru(e.plural)}"')
            formas = (e.msgstr + [""] * 6)[:quantas_formas(regra)]
            linhas += [f'msgstr[{i}] "{_cru(forma)}"' for i, forma in enumerate(formas)]
        else:
            linhas.append(f'msgstr "{_cru(e.msgstr[0])}"')
    return "\n".join(linhas) + "\n"


def entradas_do_catalogo(frases: Catalogo) -> list[Entrada]:
    return [Entrada(msgid=f.texto, plural=f.plural, contexto=f.contexto, explica=f.explicacao(),
                    arquivos=list(f.arquivos), campos=f.do_molde and bool(CAMPO.search(f.texto)))
            for f in frases.values()]


def linguas_da_lista(conf: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {lingua["sigla"]: lingua for lingua in conf["lingua"]}


def fundir(codigo: str, antigo: str, frases: Catalogo, conf: dict[str, Any]) -> tuple[str, list[Entrada]]:
    conhecidas = linguas_da_lista(conf)
    _cabecalho, antigas, _erros = ler_po(antigo, f"po/{codigo}.po")
    por_chave = {e.chave: e for e in antigas}
    regra = conhecidas.get(codigo, {}).get("plural", PLURAL_DE_QUEM_CHEGA)
    novas = entradas_do_catalogo(frases)
    vivas = {e.chave for e in novas}
    orfas = {e.msgid: e for e in antigas if e.chave not in vivas and any(e.msgstr) and e.msgid != NOME_DA_LINGUA}
    comparar = len(orfas) * sum(e.chave not in por_chave for e in novas) < 2_000_000
    for e in novas:
        velha = por_chave.get(e.chave)
        if velha is not None:
            e.msgstr, e.difusa, e.antes = list(velha.msgstr), velha.difusa, velha.antes
        elif orfas and comparar:
            perto = difflib.get_close_matches(e.msgid, list(orfas), n=1, cutoff=SEMELHANCA)
            if perto:
                velha = orfas.pop(perto[0])
                e.msgstr, e.difusa, e.antes = list(velha.msgstr), True, velha.msgid
    do_nome = por_chave.get(("", NOME_DA_LINGUA))
    nome = conhecidas[codigo]["nome"] if codigo in conhecidas else (do_nome.msgstr[0] if do_nome else "")
    if codigo not in conhecidas and nome in {lingua["nome"] for lingua in conhecidas.values()}:
        nome = ""
    novas.insert(0, Entrada(msgid=NOME_DA_LINGUA, msgstr=[nome], explica=EXPLICA_O_NOME))
    return escrever_po(codigo, nome, regra, novas, conf), novas


def o_pot(frases: Catalogo, conf: dict[str, Any]) -> str:
    entradas = [Entrada(msgid=NOME_DA_LINGUA, explica=EXPLICA_O_NOME), *entradas_do_catalogo(frases)]
    return escrever_po("", "", "", entradas, conf)


def a_compilada(conf: dict[str, Any]) -> str:
    seco = {k: conf[k] for k in ("dominio", "partida", "sem_a_sua", "atributos", "marca_do_intacto", "nao_se_traduz")}
    seco["linguas"] = conf["lingua"]
    return json.dumps(seco, ensure_ascii=False, indent=1) + "\n"


def o_plano(entradas: list[Entrada]) -> str:
    return "".join(f"{_cru(e.msgid)}\t{_cru(e.msgstr[0])}\n" for e in entradas
                   if e.traduzida() and not e.plural and not e.contexto and e.msgid != NOME_DA_LINGUA)


def codigos_a_sincronizar(po: Path, conf: dict[str, Any]) -> list[str]:
    da_lista = [c for c in linguas_da_lista(conf) if c != conf["partida"]]
    return da_lista + sorted(p.stem for p in po.glob("*.po") if p.stem not in da_lista and p.stem != conf["partida"])


def arquivos_gerados(conf: dict[str, Any], frases: Catalogo, po: Path = PO) -> dict[Path, str]:
    gerados = {po / f"{conf['dominio']}.pot": o_pot(frases, conf)}
    for codigo in codigos_a_sincronizar(po, conf):
        arquivo = po / f"{codigo}.po"
        antigo = arquivo.read_text(encoding="utf-8") if arquivo.is_file() else ""
        gerados[arquivo], entradas = fundir(codigo, antigo, frases, conf)
        gerados[po / "plano" / f"{codigo}.tsv"] = o_plano(entradas)
    if po == PO:
        gerados[COMPILADA] = a_compilada(conf)
    return gerados


def sincronizar(po: Path = PO, *, compilar: bool = True, colheita: Colheita | None = None) -> list[Path]:
    conf = lista()
    if colheita is None:
        garantir_as_paginas()
        colheita = extrair(conf)
    mudados = []
    for arquivo, texto in arquivos_gerados(conf, colheita.frases, po).items():
        if not arquivo.is_file() or arquivo.read_text(encoding="utf-8") != texto:
            arquivo.parent.mkdir(parents=True, exist_ok=True)
            arquivo.write_text(texto, encoding="utf-8")
            mudados.append(arquivo)
    if compilar and po == PO:
        feito = subprocess.run(["bash", str(RAIZ / "scripts/i18n_compile.sh")], capture_output=True, text=True,
                               check=False)
        if feito.returncode:
            raise Recusa(f"a compilação parou:\n{(feito.stdout + feito.stderr).strip()[-800:]}")
    return mudados


def falta(po: Path = PO) -> dict[str, tuple[int, int, int]]:
    conf = lista()
    conta = {}
    for codigo in codigos_a_sincronizar(po, conf):
        arquivo = po / f"{codigo}.po"
        entradas = ler_po(arquivo.read_text(encoding="utf-8"))[1] if arquivo.is_file() else []
        frases = [e for e in entradas if e.msgid != NOME_DA_LINGUA]
        conta[codigo] = (len(frases), sum(not all(e.msgstr) for e in frases),
                         sum(e.difusa and all(e.msgstr) for e in frases))
    return conta


def esticar(texto: str, ficam: Iterable[str] = (), fator: float = FATOR_DA_FALSA) -> str:
    guardados = "|".join([CAMPO.pattern, *(re.escape(p) for p in sorted(ficam, key=len, reverse=True))])
    partes = re.split(f"({guardados})", texto)
    vogais = [(i, m.start()) for i, parte in enumerate(partes) if not i % 2 for m in VOGAL.finditer(parte)]
    if not vogais:
        return texto
    a_mais: dict[tuple[int, int], int] = {}
    for n in range(max(2, math.ceil(len(texto.strip()) * (fator - 1)))):
        onde = vogais[n % len(vogais)]
        a_mais[onde] = a_mais.get(onde, 0) + 1
    return "".join(
        parte if i % 2 else "".join(c * (1 + a_mais.get((i, j), 0)) for j, c in enumerate(parte)).translate(AGUDO)
        for i, parte in enumerate(partes))


def tabela_do_plural(regra: str) -> list[int]:
    expressao = regra.split("plural=", 1)[1].rstrip("; ") if "plural=" in regra else "n != 1"
    funcao = gettext.c2py(expressao)
    return [int(funcao(n)) for n in range(200)]


def falsa(colheita: Colheita | None = None) -> dict[str, Any]:
    conf = lista()
    if colheita is None:
        garantir_as_paginas()
        colheita = extrair(conf)
    ficam = conf["nao_se_traduz"]
    frases: dict[str, Any] = {}
    for (contexto, texto), frase in colheita.frases.items():
        nome = f"{contexto}\x04{texto}" if contexto else texto
        frases[nome] = [esticar(texto, ficam), esticar(frase.plural, ficam)] if frase.plural else esticar(texto, ficam)
    partida = linguas_da_lista(conf)[conf["partida"]]
    return {"codigo": FALSA, "frases": frases, "plural": tabela_do_plural(partida["plural"])}


def _palavras_que_ficam(texto: str, ficam: Iterable[str]) -> list[str]:
    return [p for p in ficam if re.search(rf"(?<![^\W_]){re.escape(p)}(?![^\W_])", texto)]


def erros_da_traducao(nome: str, entradas: list[Entrada], ficam: list[str]) -> list[str]:
    erros = []
    for e in entradas:
        fontes = [e.msgid, e.plural] if e.plural else [e.msgid]
        for i, forma in enumerate(e.msgstr):
            if not forma or e.msgid == NOME_DA_LINGUA:
                continue
            fonte = fontes[min(i, len(fontes) - 1)]
            pedidos, postos = set(CAMPO.findall(fonte)), set(CAMPO.findall(forma))
            erros += [f"{nome}, na linha {e.linha} falta o campo {c}: copie {c} do português para a tradução"
                      for c in sorted(pedidos - postos)]
            erros += [f"{nome}, na linha {e.linha} o campo {c} não existe no português: os campos são "
                      f"{', '.join(sorted(pedidos)) or 'nenhum'}" for c in sorted(postos - pedidos)]
            erros += [f"{nome}, na linha {e.linha}: «{p}» não se traduz: escreva igual ao português"
                      for p in _palavras_que_ficam(fonte, ficam) if not _palavras_que_ficam(forma, [p])]
    return erros


def erros_do_compilado(codigo: str, entradas: list[Entrada], conf: dict[str, Any]) -> list[str]:
    esperado: dict[Any, str] = {}
    for e in entradas:
        if not e.traduzida():
            continue
        nome = f"{e.contexto}\x04{e.msgid}" if e.contexto else e.msgid
        if e.plural:
            esperado.update({(nome, i): forma for i, forma in enumerate(e.msgstr)})
        else:
            esperado[nome] = e.msgstr[0]
    erros = []
    for pasta in (RAIZ / "locale", FONTE / "locale"):
        mo = pasta / codigo / "LC_MESSAGES" / f"{conf['dominio']}.mo"
        if not mo.is_file():
            erros.append(f"falta o compilado {mo.relative_to(RAIZ)}")
            continue
        with mo.open("rb") as aberto:
            lido = dict(gettext.GNUTranslations(aberto)._catalog)  # type: ignore[attr-defined]
        lido.pop("", None)
        if lido != esperado:
            erros.append(f"o compilado {mo.relative_to(RAIZ)} não é o de po/{codigo}.po")
    return erros


def conferir(po: Path = PO, *, colheita: Colheita | None = None) -> list[str]:
    conf = lista()
    if colheita is None:
        garantir_as_paginas()
        colheita = extrair(conf)
    erros = [f"a página {arquivo} tem o atributo {nome} com frase («{valor[:60]}»): ponha o atributo em "
             f"docs/data/linguas.toml, em atributos (se a tela mostra) ou em atributos_que_ficam (se é chave)"
             for arquivo, nome, valor in colheita.fora_da_lista]
    fora = []
    for arquivo, texto in arquivos_gerados(conf, colheita.frases, po).items():
        if not arquivo.is_file() or arquivo.read_text(encoding="utf-8") != texto:
            fora.append(arquivo.relative_to(RAIZ).as_posix() if arquivo.is_relative_to(RAIZ) else arquivo.name)
    if fora:
        erros.append(f"o catálogo está fora de sincronia com a tela ({', '.join(fora)}): "
                     "rode python3 scripts/linguas.py sincronizar")
    for codigo in codigos_a_sincronizar(po, conf):
        arquivo = po / f"{codigo}.po"
        if not arquivo.is_file():
            continue
        nome = f"po/{codigo}.po"
        _cabecalho, entradas, do_arquivo = ler_po(arquivo.read_text(encoding="utf-8"), nome)
        erros += do_arquivo
        erros += erros_da_traducao(nome, entradas, conf["nao_se_traduz"])
        if po == PO and not fora:
            erros += erros_do_compilado(codigo, entradas, conf)
    return erros


LINHA_DAS_LINGUAS = re.compile(r"\[[^\]]+\]\([^)]+\)(?: · \[[^\]]+\]\([^)]+\))+")
MARCA_DO_ORIGINAL = re.compile(r"<!-- original: (\S+) (\S+) -->")
BLOCO_DA_LINGUA = re.compile(r"^<!-- lingua: (\w+)(?: (\S+))? -->$", re.M)
ENTRE_CRASES = re.compile(r"`([^`]+)`")
LIGACAO = re.compile(r"\]\(([^)\s]+)\)")
ENTRE_LINGUAS = " · "
CAMPOS_COM_FRASE = ("name", "description", "about", "label", "placeholder", "value")


def _sem_a_linha_das_linguas(texto: str) -> str:
    primeira, _, resto = texto.partition("\n")
    return resto if LINHA_DAS_LINGUAS.match(primeira) else texto


def marca(texto: str) -> str:
    corrido = " ".join(_sem_a_linha_das_linguas(texto).split())
    return hashlib.sha256(corrido.encode()).hexdigest()[:10]


def _ligacao(alvo: str) -> str:
    alvo = re.sub(r"(docs\.github\.com/)\w\w/", r"\1", alvo.partition("#")[0])
    return re.sub(r"\.\w\w(?=\.md$)", "", alvo)


def _sinais(texto: str) -> tuple[list[str], ...]:
    codigos = sorted(re.sub(r"<[^>]*>", "<>", c) for c in ENTRE_CRASES.findall(texto))
    prosa = ENTRE_CRASES.sub(" ", texto)
    return (codigos, sorted(map(_ligacao, LIGACAO.findall(prosa))),
            sorted(re.findall(r"\d+(?:\.\d+)*", LIGACAO.sub("]", prosa))))


def unidades(texto: str) -> list[tuple[str, str]]:
    achadas: list[tuple[str, str]] = []
    cerca = False
    for crua in _sem_a_linha_das_linguas(texto).splitlines():
        linha, antes = crua.strip(), achadas[-1][0] if achadas else ""
        item = re.match(r"(#+|[-*]|\d+\.) ", linha)
        if linha.startswith("```"):
            cerca = not cerca
            achadas.append(("codigo", linha))
        elif cerca or (crua.startswith("    ") and antes in ("", "codigo")):
            achadas.append(("codigo", re.sub(r"(^|\s+)# .*", "", linha)))
        elif not linha:
            achadas.append(("", ""))
        elif item or linha.startswith("|"):
            achadas.append((item.group(1) if item else "|" * linha.count("|"), linha))
        elif antes in ("", "codigo") or antes[0] in "#|":
            achadas.append(("texto", linha))
        else:
            achadas[-1] = (antes, f"{achadas[-1][1]} {linha}")
    return [u for u in achadas if u[0]]


def diferenca(original: str, traducao: str) -> str:
    um, outro = unidades(original), unidades(traducao)
    for n in range(max(len(um), len(outro))):
        if n >= len(um):
            return f"sobra «{outro[n][1][:70]}»"
        if n >= len(outro):
            return f"falta o que diz «{um[n][1][:70]}»"
        (tipo, dito), (tipo_da_outra, da_outra) = um[n], outro[n]
        iguais = dito == da_outra if tipo == "codigo" else _sinais(dito) == _sinais(da_outra)
        if tipo != tipo_da_outra or not iguais:
            return f"«{da_outra[:70]}» não acompanha «{dito[:70]}» (parágrafo, comando, link ou número)"
    return ""


def _blocos(texto: str) -> dict[str, tuple[str, str]]:
    achados = list(BLOCO_DA_LINGUA.finditer(texto))
    fins = [a.start() for a in achados[1:]] + [len(texto)]
    return {a.group(1): (a.group(2) or "", texto[a.end():fim]) for a, fim in zip(achados, fins, strict=True)}


def _textos_do_formulario(no: Any) -> Iterator[str]:
    if isinstance(no, list):
        for filho in no:
            yield from _textos_do_formulario(filho)
    elif isinstance(no, dict):
        for nome, valor in no.items():
            if nome == "options":
                yield from (str(v) for v in valor)
            elif nome in CAMPOS_COM_FRASE and isinstance(valor, str):
                yield valor
            else:
                yield from _textos_do_formulario(valor)


def grupos_de_linhas(texto: str, nomes: dict[str, str]) -> list[dict[str, list[str]]]:
    grupos: list[dict[str, list[str]]] = []
    aberto: dict[str, list[str]] = {}
    for crua in texto.splitlines():
        linha = crua.strip()
        if linha in ("", "<!--", "-->"):
            continue
        partes = linha.split(ENTRE_LINGUAS)
        if len(partes) == len(nomes) + 1:
            grupos.append({s: [p] for s, p in zip(["pt", *nomes], partes, strict=True)})
            aberto = {}
            continue
        sigla = next((s for s, nome in nomes.items() if linha.startswith(f"{nome}: ")), "pt")
        if not aberto or (sigla == "pt" and set(aberto) != {"pt"}):
            aberto = {}
            grupos.append(aberto)
        aberto.setdefault(sigla, []).append(linha if sigla == "pt" else linha.partition(": ")[2])
    return grupos


def _das_linhas(arquivo: Path, nomes: dict[str, str], ficam: list[str]) -> tuple[str, list[str]]:
    texto = arquivo.read_text(encoding="utf-8")
    if arquivo.suffix == ".yml":
        import yaml

        textos = [t for t in _textos_do_formulario(yaml.safe_load(texto)) if t not in ficam]
    else:
        textos = [texto]
    portugues, erros = [], []
    for grupo in (g for t in textos for g in grupos_de_linhas(t, nomes)):
        dito = " ".join(grupo.get("pt", []))
        portugues.append(dito)
        for sigla, nome in nomes.items():
            if _sinais(" ".join(grupo.get(sigla, []))) != _sinais(dito) or len(grupo.get(sigla, [])) != len(grupo.get("pt", [])):
                erros.append(f"{nome}: falta ou não acompanha «{dito[:70]}»")
    return "\n".join(portugues), erros


def _das_colunas(arquivo: Path, siglas: list[str]) -> tuple[str, list[str], list[str]]:
    linhas = list(csv.DictReader(io.StringIO(arquivo.read_text(encoding="utf-8"))))
    erros, vazias = [], []
    for linha in linhas:
        for sigla in siglas:
            dito, traducao = linha["pt"], linha.get(sigla) or ""
            if not traducao:
                vazias.append(f"{linha['id']}: sem tradução em {sigla}")
            elif (set(CAMPO.findall(dito)), _sinais(dito)) != (set(CAMPO.findall(traducao)), _sinais(traducao)):
                erros.append(f"{linha['id']}, coluna {sigla}: o campo entre chaves, o comando ou o número não é o do português")
    return "\n".join(linha["pt"] for linha in linhas), erros, vazias


def documentos(raiz: Path = RAIZ) -> tuple[list[str], list[str]]:
    conf = tomllib.loads((raiz / LISTA.relative_to(RAIZ)).read_text(encoding="utf-8"))
    docs, da_lista = conf["documentos"], linguas_da_lista(conf)
    nomes = {sigla: da_lista[sigla]["nome"] for sigla in docs["linguas"]}
    tortos: list[str] = []
    atrasadas: list[str] = []

    def comparar(nome: str, original: str, traducao: str, marcada: str) -> None:
        hoje = marca(original)
        if marcada != hoje:
            atrasadas.append(f"{nome}: o português mudou; traduza o que mudou e troque a marca para {hoje}")
        elif dito := diferenca(original, traducao):
            tortos.append(f"{nome}: {dito}")

    for rel in docs["ao_lado"]:
        original = (raiz / rel).read_text(encoding="utf-8")
        primeira = original.partition("\n")[0]
        for sigla in nomes:
            nome = f"{rel.removesuffix('.md')}.{sigla}.md"
            if not (raiz / nome).is_file():
                tortos.append(f"{nome}: o arquivo falta")
                continue
            traducao = (raiz / nome).read_text(encoding="utf-8")
            alto = traducao.partition("\n")[0]
            achado = MARCA_DO_ORIGINAL.search(alto)
            if not achado or achado.group(1) != rel or alto[:achado.start()].strip() != primeira:
                tortos.append(f"{nome}: a primeira linha é a do português, mais <!-- original: {rel} {marca(original)} -->")
            else:
                comparar(nome, original, traducao, achado.group(2))
    for rel in docs["em_blocos"]:
        blocos = _blocos((raiz / rel).read_text(encoding="utf-8"))
        for sigla, nome_da_lingua in nomes.items():
            if "pt" not in blocos or sigla not in blocos:
                tortos.append(f"{rel}: falta o bloco <!-- lingua: {sigla} --> ({nome_da_lingua}) ou o do português")
            else:
                comparar(f"{rel}, bloco {sigla}", blocos["pt"][1], blocos[sigla][1], blocos[sigla][0])
    for rel in (*docs["em_linhas"], *docs["em_colunas"]):
        if rel in docs["em_linhas"]:
            portugues, erros = _das_linhas(raiz / rel, nomes, docs["ficam_iguais"])
        else:
            portugues, erros, vazias = _das_colunas(raiz / rel, list(nomes))
            atrasadas += [f"{rel}, {v}" for v in vazias]
        tortos += [f"{rel}, {e}" for e in erros]
        if docs["marcas"].get(rel) != marca(portugues):
            atrasadas.append(f"{rel}: o português mudou; traduza o que mudou e ponha {marca(portugues)} em "
                             "docs/data/linguas.toml, em documentos.marcas")
    return tortos, atrasadas


def main(argv: list[str]) -> int:
    sys.path.insert(0, str(RAIZ / "src"))
    p = argparse.ArgumentParser(description="As línguas do Hefesto: o catálogo sai da tela e do programa.")
    sub = p.add_subparsers(dest="comando", required=True)
    sub.add_parser("extrair", help="lê as páginas geradas e o programa e grava o catálogo em po/")
    s = sub.add_parser("sincronizar", help="põe a frase nova em todo po/, tira a que sumiu e marca a que mudou")
    s.add_argument("--sem-compilar", action="store_true")
    sub.add_parser("falta", help="diz quanto falta por língua")
    f = sub.add_parser("falsa", help="monta a língua falsa, cada frase 1,4 vez mais comprida")
    f.add_argument("--saida", default="")
    sub.add_parser("conferir", help="reprova o catálogo fora de sincronia e a tradução com campo trocado")
    sub.add_parser("documentos", help="diz a tradução de documento que ficou atrás do português ou não diz o mesmo")
    args = p.parse_args(argv)
    try:
        if args.comando == "extrair":
            conf = lista()
            garantir_as_paginas()
            frases = extrair(conf).frases
            pot = PO / f"{conf['dominio']}.pot"
            pot.write_text(o_pot(frases, conf), encoding="utf-8")
            print(f"{len(frases)} frases em {pot.relative_to(RAIZ)}")
        elif args.comando == "sincronizar":
            mudados = sincronizar(compilar=not args.sem_compilar)
            print("\n".join(m.relative_to(RAIZ).as_posix() for m in mudados) or "nada mudou")
        elif args.comando == "falta":
            for codigo, (total, vazias, a_revisar) in falta().items():
                print(f"{codigo}: {total} frases, {vazias} sem tradução, {a_revisar} a revisar")
        elif args.comando == "falsa":
            texto = json.dumps(falsa(), ensure_ascii=False)
            if args.saida:
                Path(args.saida).write_text(texto, encoding="utf-8")
            else:
                print(texto)
        elif args.comando == "documentos":
            tortos, atrasadas = documentos()
            print("\n".join([*tortos, *atrasadas]) or "os documentos estão em dia nas três línguas")
            return 1 if tortos or atrasadas else 0
        else:
            erros = conferir()
            print("\n".join(erros))
            return 1 if erros else 0
    except Recusa as recusa:
        print(recusa, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
