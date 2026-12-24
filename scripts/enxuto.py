#!/usr/bin/env python3
"""Mantém o repositório enxuto: conserta o que prova que não muda o programa e informa o resto.

Conserta: comentário, docstring que nenhum programa lê e arquivo de lixo.
Informa: arquivo repetido, teste que só confere texto, peso acima do normal.

uso: enxuto.py commit           o que vai no commit (o gancho)
     enxuto.py pr BASE          o que mudou desde BASE, na árvore; com --gravar, envia o conserto ao PR
     enxuto.py tudo             o repositório inteiro, na árvore
     enxuto.py ligar [PASTA...] liga o gancho nesses repositórios
     enxuto.py sem-uso          a definição sem uso e os corpos iguais em src/, contra os dois tetos;
                                o corpo igual compara só o corpo, sem o nome nem a assinatura

No .gitattributes, `ia-literal` é o arquivo que nunca se toca (como o `third_party/`) e `linguist-generated` o que não conta no peso.
"""

from __future__ import annotations

import ast
import base64
import builtins
import io
import json
import os
import re
import shlex
import subprocess
import sys
import tokenize
from collections import defaultdict
from pathlib import Path

TIPOS = {"py": "py", "sh": "sh", "bash": "sh", "gd": "gd", "c": "c", "h": "c", "cpp": "c", "hpp": "c",
         "cs": "cs", "js": "js", "mjs": "js", "ts": "js", "css": "css"}
DIRETIVA = re.compile(
    r"^(?:#|//+|/\*+!?)\s*\(?(?:type:|noqa|pragma|ruff:|mypy:|fmt:|isort|pylint|pyright|nosec|shellcheck|-\*-|SPDX|"
    r"eslint|@ts-|prettier|NOLINT|clang-format|fall\s?through|resharper|@license|@preserve)|copyright|licen[cs]e",
    re.I)
AVISO_LEGAL = re.compile(
    r"SPDX-|copyright|©|\(c\) *\d{4}|(?-i:\bNOTICE\b)|permission is hereby|modified by|sob (?:a )?licen[çc]a|"
    r"licen[cçs][ea]?d?\W+(?:under|mit|bsd|isc|zlib|apache|l?gpl|cc)\b|\b[AL]?GPL-?\d|\b(?:MPL|OFL|Apache)[- ]\d|"
    r"\b(?:(?:MIT|BSD|ISC|Apache|L?GPL|MPL)[- ]?[\d.]*|CC BY[\w. -]*)\)", re.I)
LIXO = re.compile(r"(^|/)(__pycache__/|\.DS_Store$|Thumbs\.db$|desktop\.ini$)|\.(pyc|pyo|orig|rej|bak|swp|tmp)$|~$")
LETRAS_POR_TOKEN = 4
PESO_DO_ARQUIVO = 15_000
PESO_DO_CONJUNTO = 50_000
REPETIDO_A_PARTIR_DE = 200
DE_TERCEIROS = re.compile(r"(^|/)(third_party|vendor|node_modules)/")


class NaoProvou(Exception):
    pass


def git(*a: str, entrada: bytes | None = None, ok: bool = False, env: dict[str, str] | None = None) -> bytes:
    r = subprocess.run(["git", *a], input=entrada, capture_output=True, check=False, env=env)
    if r.returncode and not ok:
        sys.exit(f"enxuto: git {a[0]}: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def lista(*a: str) -> list[str]:
    return [c for c in git(*a).decode("utf-8", "surrogateescape").split("\0") if c]


def sem_os_avisos(texto: str, trechos: list[tuple[int, int]]) -> list[tuple[int, int]]:
    linhas = texto.split("\n")
    inicio = [0]
    for linha in linhas:
        inicio.append(inicio[-1] + len(linha) + 1)
    protegidas: list[tuple[int, int]] = []
    bloco: list[int] = []
    for n, linha in enumerate([*linhas, ""]):
        if n < len(linhas) and re.match(r"\s*(?:#(?!!)|//)", linha):
            bloco.append(n)
            continue
        if bloco and AVISO_LEGAL.search("\n".join(linhas[bloco[0]:bloco[-1] + 1])):
            protegidas.append((inicio[bloco[0]], inicio[bloco[-1] + 1]))
        bloco = []
    return [(a, b) for a, b in trechos
            if not AVISO_LEGAL.search(texto[a:b]) and not any(i <= a < f for i, f in protegidas)]


def tirar(texto: str, trechos: list[tuple[int, int]]) -> str:
    saida = ""
    pos = 0
    for ini, fim in sorted(trechos):
        comeco = texto.rfind("\n", 0, ini) + 1
        final = texto.find("\n", fim)
        final = len(texto) if final < 0 else final
        if comeco >= pos and not texto[comeco:ini].strip() and not texto[fim:final].strip():
            saida += texto[pos:comeco]
            pos = min(final + 1, len(texto))
            if not saida.strip() or saida.endswith("\n\n"):
                while texto[pos:pos + 1] == "\n":
                    pos += 1
        elif not texto[fim:final].strip():
            saida += texto[pos:ini].rstrip(" \t")
            pos = final
        else:
            saida += texto[pos:ini] + ("\n" if "\n" in texto[ini:fim] else " ")
            pos = fim
    if pos == len(texto) and saida.endswith("\n\n"):
        return saida.rstrip("\n") + "\n"
    return saida + texto[pos:]


def _sem_docstring(arvore: ast.Module) -> str:
    for n in ast.walk(arvore):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            n.body = [x for x in n.body if not (isinstance(x, ast.Expr) and isinstance(x.value, ast.Constant)
                                                and (isinstance(x.value.value, str) or x.value.value is ...))]
    return ast.dump(arvore)


def _docstrings(texto: str, arvore: ast.Module) -> list[tuple[int, int, bool]]:
    linhas = texto.split("\n")
    inicio = [0]
    for linha in linhas:
        inicio.append(inicio[-1] + len(linha) + 1)

    def onde(linha: int, coluna: int) -> int:
        return inicio[linha - 1] + len(linhas[linha - 1].encode()[:coluna].decode())

    if re.search(r"__doc__|getdoc\(|doctest", texto):
        return []
    fora = []
    for n in ast.walk(arvore):
        if not isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) or not n.body:
            continue
        d = n.body[0]
        if not (isinstance(d, ast.Expr) and isinstance(d.value, ast.Constant) and isinstance(d.value.value, str)):
            continue
        if ">>>" in d.value.value or re.search(r"licen[cçs]", d.value.value, re.I) or AVISO_LEGAL.search(d.value.value):
            continue
        if getattr(n, "decorator_list", None) and not all(
                re.search(r"property|setter|staticmethod|classmethod|fixture|mark|parametrize|dataclass|cache|"
                          r"contextmanager|overload|override|wraps|abstractmethod", ast.dump(x))
                for x in n.decorator_list):
            continue
        fora.append((onde(d.lineno, d.col_offset), onde(d.end_lineno or d.lineno, d.end_col_offset or 0),
                     len(n.body) == 1 and not isinstance(n, ast.Module)))
    return fora


def limpa_py(texto: str) -> str:
    arvore = ast.parse(texto)
    protegidas: set[int] = set()
    for m in re.finditer(r"(?ms)^# /// \w+$.*?^# ///$", texto):
        protegidas |= set(range(texto.count("\n", 0, m.start()) + 1, texto.count("\n", 0, m.end()) + 2))
    inicio = [0]
    for linha in texto.split("\n"):
        inicio.append(inicio[-1] + len(linha) + 1)
    trechos = []
    for t in tokenize.generate_tokens(io.StringIO(texto).readline):
        if t.type == tokenize.COMMENT and t.start[0] not in protegidas and not DIRETIVA.search(t.string) \
                and not (t.start == (1, 0) and t.string.startswith("#!")):
            trechos.append((inicio[t.start[0] - 1] + t.start[1], inicio[t.end[0] - 1] + t.end[1]))
    trechos = sem_os_avisos(texto, trechos)
    docs = _docstrings(texto, arvore)
    novo = texto
    for ini, fim, _ in sorted((d for d in docs if d[2]), reverse=True):
        novo = novo[:ini] + "..." + novo[fim:]
        trechos = [(a - (fim - ini - 3), b - (fim - ini - 3)) if a >= fim else (a, b) for a, b in trechos]
        docs = [(a - (fim - ini - 3), b - (fim - ini - 3), s) if a >= fim else (a, b, s) for a, b, s in docs]
    novo = tirar(novo, trechos + [(a, b) for a, b, s in docs if not s])
    if _sem_docstring(ast.parse(novo)) != _sem_docstring(ast.parse(texto)):
        raise NaoProvou("o programa mudaria")
    return novo


def _bash_le(texto: str) -> str | None:
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C"}
    if subprocess.run(["bash", "--norc", "-n"], input=texto.encode(), capture_output=True, check=False, env=env).returncode:
        return None
    r = subprocess.run(["bash", "--norc", "--noprofile", "-c", 'eval "$(cat)" && declare -f __arquivo__'], check=False,
                       input=("__arquivo__() {\n:\n" + texto + "\n}\n").encode(), capture_output=True, env=env)
    return None if r.returncode else r.stdout.decode()


def limpa_sh(texto: str) -> str:
    candidatos = [(m.start(1), m.end(1)) for m in re.finditer(r"(?m)(?:^|(?<=[ \t;]))(#.*)$", texto)
                  if not DIRETIVA.search(m.group(1)) and not (m.start(1) == 0 and m.group(1).startswith("#!"))]
    candidatos = sem_os_avisos(texto, candidatos)
    if not candidatos:
        return texto
    certo = _bash_le(texto)
    if certo is None:
        raise NaoProvou("o bash não leu o arquivo")
    bons: list[tuple[int, int]] = []

    def provar(parte: list[tuple[int, int]]) -> None:
        if _bash_le(tirar(texto, bons + parte)) == certo:
            bons.extend(parte)
        elif len(parte) > 1:
            meio = len(parte) // 2
            provar(parte[:meio])
            provar(parte[meio:])

    provar(candidatos)
    if bons and re.search(r'(?m)\b(sed|grep|awk|head|tail|cat)\b.*"\$\{?(0\b|BASH_SOURCE)', texto):
        raise NaoProvou("o programa lê o próprio texto")
    return tirar(texto, bons)


def limpa_gd(texto: str) -> str:
    trechos = []
    i = 0
    while i < len(texto):
        if texto[i] in "'\"":
            fecho = texto[i] * (3 if texto.startswith(texto[i] * 3, i) else 1)
            i += len(fecho)
            while i < len(texto) and not texto.startswith(fecho, i):
                i += 2 if texto[i] == "\\" else 1
            i += len(fecho)
        elif texto[i] == "#":
            fim = texto.find("\n", i)
            fim = len(texto) if fim < 0 else fim
            if not DIRETIVA.search(texto[i:fim]):
                trechos.append((i, fim))
            i = fim
        else:
            i += 1
    trechos = sem_os_avisos(texto, trechos)
    novo = tirar(texto, trechos)

    def fluxo(t: str) -> list[tuple[int, str]]:
        return [(x.type, x.string) for x in tokenize.generate_tokens(io.StringIO(t).readline)
                if x.type not in (tokenize.COMMENT, tokenize.NL)]
    if trechos and fluxo(texto) != fluxo(novo):
        raise NaoProvou("o programa mudaria")
    return novo


def _pula_texto(t: str, i: int, lingua: str) -> int:
    n = len(t)
    if lingua == "cs" and (m := re.match(r'(\$*)("{3,})', t[i:i + 40])):
        fim = t.find(m.group(2), i + m.end())
        if fim < 0:
            raise NaoProvou("aspas sem fecho")
        return fim + len(m.group(2))
    if lingua == "cs" and (m := re.match(r'(\$@|@\$|@|\$)"', t[i:i + 3])):
        literal, buracos = "@" in m.group(1), "$" in m.group(1)
        i += m.end()
        while i < n:
            if buracos and t[i] in "{}" and t[i + 1:i + 2] == t[i]:
                i += 2
            elif buracos and t[i] == "{":
                i = _pula_chaves(t, i, lingua)
            elif t.startswith('""', i) if literal else t[i] == "\\":
                i += 2
            elif t[i] == '"':
                return i + 1
            else:
                i += 1
        raise NaoProvou("aspas sem fecho")
    aspas = t[i]
    i += 1
    while i < n:
        if t[i] == "\\":
            i += 2
        elif t[i] == aspas:
            return i + 1
        elif aspas == "`" and t.startswith("${", i):
            i = _pula_chaves(t, i + 1, lingua)
        elif t[i] == "\n" and aspas != "`":
            if lingua == "c":
                return i
            raise NaoProvou("aspas sem fecho")
        else:
            i += 1
    raise NaoProvou("aspas sem fecho")


def _abre_texto(t: str, i: int, lingua: str) -> bool:
    if lingua == "cs" and t[i] in "@$" and re.match(r'(\$@|@\$|@|\$+)"', t[i:i + 12]):
        return True
    return t[i] in "'\"" or (lingua == "js" and t[i] == "`")


def _pula_chaves(t: str, i: int, lingua: str) -> int:
    fundo = 0
    while i < len(t):
        if _abre_texto(t, i, lingua):
            i = _pula_texto(t, i, lingua)
            continue
        fundo += {"{": 1, "}": -1}.get(t[i], 0)
        i += 1
        if fundo == 0:
            return i
    raise NaoProvou("chave sem fecho")


def _expressao_regular(t: str, i: int) -> int:
    antes = t[max(0, i - 200):i].rstrip()
    if antes and antes[-1] not in "(,=:[!&|?{};+-*%<>~^" and not re.search(
            r"\b(return|typeof|instanceof|in|of|new|delete|void|throw|case|do|else|yield|await)$", antes[-12:]):
        return i
    classe, k = False, i + 1
    while k < len(t) and t[k] != "\n":
        if t[k] == "\\":
            k += 1
        elif t[k] == "[":
            classe = True
        elif t[k] == "]":
            classe = False
        elif t[k] == "/" and not classe:
            return k + 1
        k += 1
    return i


def limpa_c(texto: str, lingua: str) -> str:
    trechos = []
    i = 0
    while i < len(texto):
        if _abre_texto(texto, i, lingua):
            i = _pula_texto(texto, i, lingua)
            continue
        fim = -1
        if texto.startswith("//", i) and lingua != "css":
            fim = texto.find("\n", i)
            while lingua == "c" and fim > 0 and texto[fim - 1] == "\\":
                fim = texto.find("\n", fim + 1)
            fim = len(texto) if fim < 0 else fim
        elif texto.startswith("/*", i):
            fim = texto.find("*/", i + 2) + 2
            if fim < 2:
                raise NaoProvou("comentário sem fecho")
        elif texto[i] == "/" and lingua == "js":
            i = max(_expressao_regular(texto, i), i + 1)
            continue
        if fim < 0:
            i += 1
            continue
        if not DIRETIVA.search(texto[i:fim]):
            trechos.append((i, fim))
        i = fim
    trechos = sem_os_avisos(texto, trechos)
    if not trechos:
        return texto
    novo = tirar(texto, trechos)
    if lingua == "c":
        try:
            lidos = [subprocess.run(["gcc", "-fpreprocessed", "-dD", "-E", "-P", "-w", "-x", "c++", "-"], input=t.encode(),
                                    capture_output=True, check=True).stdout.split() for t in (texto, novo)]
        except (OSError, subprocess.CalledProcessError) as e:
            raise NaoProvou("o gcc não leu o arquivo") from e
        if lidos[0] != lidos[1]:
            raise NaoProvou("o programa mudaria")
    return novo


def tipo_de(caminho: str, inicio: str) -> str | None:
    if "." not in caminho.rsplit("/", 1)[-1]:
        primeira = inicio.split("\n", 1)[0]
        return "sh" if re.match(r"#!.*\b(ba)?sh\b", primeira) else "py" if re.match(r"#!.*python", primeira) else None
    return TIPOS.get(caminho.rsplit(".", 1)[-1].lower())


def limpar(caminho: str, texto: str) -> str:
    tipo = tipo_de(caminho, texto[:200])
    try:
        if tipo == "py":
            return limpa_py(texto)
        if tipo == "sh":
            return limpa_sh(texto)
        if tipo == "gd":
            return limpa_gd(texto)
        return limpa_c(texto, tipo) if tipo else texto
    except (SyntaxError, ValueError, tokenize.TokenError) as e:
        raise NaoProvou("o arquivo não pôde ser lido") from e


def com_atributo(nome: str, caminhos: list[str]) -> set[str]:
    if not caminhos:
        return set()
    bruto = git("check-attr", "-z", "--stdin", nome, entrada="\0".join(caminhos).encode("utf-8", "surrogateescape"))
    p = bruto.decode("utf-8", "surrogateescape").split("\0")
    return {p[i] for i in range(0, len(p) - 2, 3) if p[i + 2] not in ("unspecified", "unset")}


def intocaveis(caminhos: list[str]) -> set[str]:
    return com_atributo("ia-literal", caminhos) | {c for c in caminhos if DE_TERCEIROS.search(c)}


def _so_confere_texto(f: ast.FunctionDef, de_fora: set[str]) -> bool:
    le = False
    for n in ast.walk(f):
        if isinstance(n, ast.Name) and n.id in de_fora:
            return False
        if isinstance(n, ast.Call):
            nome = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
            if isinstance(n.func, ast.Name) and nome not in dir(builtins) and nome != "Path":
                return False
            if nome in ("run", "check_output", "check_call", "Popen", "exec", "eval", "import_module", "write_text", "raises"):
                return False
            le = le or nome in ("read_text", "read_bytes", "open", "getsource")
    return le and not f.args.args and any(isinstance(n, ast.Assert) for n in ast.walk(f))


def testes_de_texto(texto: str) -> list[tuple[int, str]]:
    arvore = ast.parse(texto)
    de_fora: set[str] = set()
    for n in ast.walk(arvore):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            raiz = (n.module or "") if isinstance(n, ast.ImportFrom) else n.names[0].name
            if raiz.split(".")[0] not in sys.stdlib_module_names or (isinstance(n, ast.ImportFrom) and n.level):
                de_fora |= {(a.asname or a.name).split(".")[0] for a in n.names} - {"pytest"}
    return [(n.lineno, n.name) for n in ast.walk(arvore)
            if isinstance(n, ast.FunctionDef) and n.name.startswith("test") and _so_confere_texto(n, de_fora)]


def informar(caminhos: list[str], ler, antes, recusados: dict[str, str]) -> list[tuple[str, int, str]]:
    avisos = [(c, 1, f"comentário não retirado: {motivo}") for c, motivo in recusados.items()]
    literais = intocaveis(caminhos)
    gerados = com_atributo("linguist-generated", caminhos)
    iguais: dict[str, list[str]] = defaultdict(list)
    for linha in lista("ls-files", "-s", "-z"):
        dados, caminho = linha.split("\t", 1)
        if dados.split()[0] != "120000":
            iguais[dados.split()[1]].append(caminho)
    donos = {c: sha for sha, cs in iguais.items() for c in cs}
    vistos: set[str] = set()
    soma = 0
    for c in caminhos:
        dado, velho = ler(c), antes(c)
        sha = donos.get(c, "")
        if not velho and len(dado) >= REPETIDO_A_PARTIR_DE and c not in literais and sha not in vistos and len(iguais[sha]) > 1:
            vistos.add(sha)
            avisos.append((c, 1, "igual a " + ", ".join([x for x in iguais[sha] if x != c][:3])))
        try:
            texto = dado.decode()
        except UnicodeDecodeError:
            continue
        if c in gerados or c in literais or "\0" in texto:
            continue
        cresceu = (len(texto) - len(velho.decode(errors="replace"))) // LETRAS_POR_TOKEN
        soma += cresceu
        if cresceu > PESO_DO_ARQUIVO:
            avisos.append((c, 1, f"soma {cresceu // 1000} mil tokens de leitura"))
        if re.search(r"(^|/)test_[^/]*\.py$", c):
            try:
                velhos = {n for _, n in testes_de_texto(velho.decode())} if velho else set()
                avisos += [(c, n, f"{nome} só confere texto, não o que o programa faz")
                           for n, nome in testes_de_texto(texto) if nome not in velhos]
            except SyntaxError:
                pass
    if soma > PESO_DO_CONJUNTO:
        avisos.append((".", 1, f"o conjunto soma {soma // 1000} mil tokens de leitura"))
    return avisos


def consertar(caminhos: list[str], ler) -> tuple[dict[str, bytes | None], dict[str, str]]:
    novos: dict[str, bytes | None] = {}
    recusados: dict[str, str] = {}
    literais = intocaveis(caminhos)
    for c in caminhos:
        if c in literais:
            continue
        if LIXO.search(c):
            novos[c] = None
            continue
        try:
            texto = ler(c).decode()
            novo = limpar(c, texto)
        except UnicodeDecodeError:
            continue
        except NaoProvou as e:
            recusados[c] = str(e)
            continue
        if novo != texto:
            novos[c] = novo.encode()
    return novos, recusados


def contar(novos: dict[str, bytes | None], avisos: list[tuple[str, int, str]]) -> None:
    no_github = os.environ.get("GITHUB_ACTIONS") == "true"
    limpos = [c for c, d in novos.items() if d is not None]
    lixo = [c for c, d in novos.items() if d is None]
    linhas = []
    if limpos:
        linhas.append(f"enxuto: comentários retirados de {len(limpos)} arquivo(s): " + ", ".join(limpos[:5])
                      + ("…" if len(limpos) > 5 else ""))
    if lixo:
        linhas.append("enxuto: fora do repositório: " + ", ".join(lixo[:5]))
    for caminho, linha, aviso in avisos[:20]:
        linhas.append(f"enxuto: olhe {caminho}:{linha}: {aviso}")
        if no_github:
            print(f"::warning file={caminho},line={linha},title=enxuto::{aviso}")
    if len(avisos) > 20:
        linhas.append(f"enxuto: e mais {len(avisos) - 20} aviso(s)")
    print("\n".join(linhas or ["enxuto: nada a consertar"]))
    if no_github and (resumo := os.environ.get("GITHUB_STEP_SUMMARY")):
        with open(resumo, "a", encoding="utf-8") as f:
            f.write("\n".join(f"- {x}" for x in linhas or ["Nada a consertar."]) + "\n")


def gravar_no_indice(novos: dict[str, bytes | None]) -> None:
    modos = {}
    for linha in lista("ls-files", "-s", "-z", "--", *novos):
        dados, caminho = linha.split("\t", 1)
        modos[caminho] = dados.split()[0]
    entrada = b""
    for c, dado in novos.items():
        sha = "0" * 40 if dado is None else git("hash-object", "-w", "--stdin", entrada=dado).decode().strip()
        entrada += f"{'0' if dado is None else modos[c]} {sha}\t{c}\0".encode("utf-8", "surrogateescape")
    git("update-index", "-z", "--index-info", entrada=entrada)
    trava = Path(git("rev-parse", "--absolute-git-dir").decode().strip()) / "index.lock"
    if "next-index" in os.environ.get("GIT_INDEX_FILE", "") and trava.is_file():
        git("update-index", "-z", "--index-info", entrada=entrada, env={**os.environ, "GIT_INDEX_FILE": str(trava)})


def modo_commit() -> int:
    caminhos = lista("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR", "--no-renames")

    def ler(c: str) -> bytes:
        return git("cat-file", "blob", f":{c}", ok=True)
    novos, recusados = consertar(caminhos, ler)
    for c, dado in novos.items():
        alvo = Path(c)
        if dado is None or alvo.is_symlink() or not alvo.is_file():
            continue
        try:
            na_pasta = alvo.read_bytes().decode()
            limpo = limpar(c, na_pasta)
        except (NaoProvou, UnicodeDecodeError):
            continue
        if limpo != na_pasta:
            alvo.write_bytes(limpo.encode())
    if novos:
        gravar_no_indice(novos)
    ficam = [c for c in caminhos if novos.get(c, b"") is not None]
    contar(novos, informar(ficam, ler, lambda c: git("cat-file", "blob", f"HEAD:{c}", ok=True), recusados))
    if novos and subprocess.run(["git", "diff", "--cached", "--quiet"], check=False).returncode == 0:
        print("enxuto: o commit só tinha comentário, e não sobrou mudança")
        return 1
    return 0


def na_arvore(caminhos: list[str], antes) -> dict[str, bytes | None]:
    caminhos = [c for c in caminhos if Path(c).is_file() and not Path(c).is_symlink()]
    novos, recusados = consertar(caminhos, lambda c: Path(c).read_bytes())
    for c, dado in novos.items():
        if dado is None:
            Path(c).unlink()
        else:
            Path(c).write_bytes(dado)
    ficam = [c for c in caminhos if Path(c).is_file()]
    contar(novos, informar(ficam, lambda c: Path(c).read_bytes(), antes, recusados))
    return novos


def _api(metodo: str, caminho: str, corpo: dict) -> dict:
    r = subprocess.run(["gh", "api", "-X", metodo, f"repos/{os.environ['GITHUB_REPOSITORY']}/git/{caminho}", "--input", "-"],
                       input=json.dumps(corpo).encode(), capture_output=True, check=False)
    if r.returncode:
        sys.exit("enxuto: o GitHub não recebeu o conserto: " + r.stderr.decode(errors="replace").strip())
    return json.loads(r.stdout)


def enviar(novos: dict[str, bytes | None], ramo: str) -> None:
    folhas = []
    for c, dado in novos.items():
        modo = git("ls-tree", "HEAD", "--", c).decode().split()[0]
        sha = None if dado is None else _api("POST", "blobs", {"content": base64.b64encode(dado).decode(),
                                                                "encoding": "base64"})["sha"]
        folhas.append({"path": c, "mode": modo, "type": "blob", "sha": sha})
    arvore = _api("POST", "trees", {"base_tree": git("rev-parse", "HEAD^{tree}").decode().strip(), "tree": folhas})["sha"]
    commit = _api("POST", "commits", {"message": "chore(enxuto): tira os comentários e o lixo que o conjunto trouxe",
                                      "tree": arvore, "parents": [git("rev-parse", "HEAD").decode().strip()]})["sha"]
    _api("PATCH", f"refs/heads/{ramo}", {"sha": commit, "force": False})
    print(f"enxuto: conserto enviado ao ramo {ramo}")


def modo_pr(base: str) -> int:
    tronco = git("merge-base", base, "HEAD").decode().strip()
    caminhos = lista("diff", "--name-only", "-z", "--diff-filter=ACMR", "--no-renames", tronco, "HEAD")
    novos = na_arvore(caminhos, lambda c: git("cat-file", "blob", f"{tronco}:{c}", ok=True))
    if novos and "--gravar" in sys.argv:
        enviar(novos, os.environ["GITHUB_HEAD_REF"])
    return 0


def modo_ligar(pastas: list[str]) -> int:
    ruim = 0
    eu = shlex.quote(str(Path(__file__).resolve()))
    for pasta in pastas or ["."]:
        comum = git("-C", pasta, "rev-parse", "--path-format=absolute", "--git-common-dir", ok=True).decode().strip()
        gancho = Path(comum) / "hooks" / "pre-commit"
        velho = gancho.read_text(errors="replace") if gancho.is_file() else "#!/bin/sh\n"
        primeira, _, resto = velho.partition("\n")
        resto = "".join(x for x in resto.splitlines(keepends=True) if "enxuto.py" not in x)
        if not comum or not re.match(r"#!.*\b(ba|da)?sh\b", primeira):
            print(f"enxuto: {pasta} " + ("tem um gancho que não é de shell; nada mudou" if comum else "não é um repositório"))
            ruim = 1
            continue
        gancho.parent.mkdir(exist_ok=True)
        gancho.write_text(f"{primeira}\n[ ! -f {eu} ] || python3 {eu} commit || exit 1\n{resto}")
        gancho.chmod(0o755)
        print(f"enxuto: ligado em {pasta}")
    return ruim


PACOTE = "src/hefesto_dualsense4unix"
CENARIOS = "scripts/bancada/cenarios"
CORPUS = ("src", "assets", "scripts", "install.sh", "uninstall.sh", "run.sh", "pyproject.toml")
REGISTRAM = {
    "gesto": "src/hefesto_dualsense4unix/interface/pacotes/__init__.py",
    "registrar": "src/hefesto_dualsense4unix/interface/pacotes/__init__.py",
    "ao_abrir": "src/hefesto_dualsense4unix/interface/pacotes/__init__.py",
    "poda": "src/hefesto_dualsense4unix/interface/pacotes/__init__.py",
    "coracao": "src/hefesto_dualsense4unix/interface/pacotes/__init__.py",
    "largada": "src/hefesto_dualsense4unix/interface/pacotes/__init__.py",
    "app.command": "typer: src/hefesto_dualsense4unix/cli/app.py",
    "daemon_app.command": "typer: src/hefesto_dualsense4unix/cli/app.py",
    "app.callback": "typer: src/hefesto_dualsense4unix/cli/app.py",
    "field_validator": "pydantic: o modelo chama na validação",
    "model_validator": "pydantic: o modelo chama na validação",
    "model_serializer": "pydantic: o modelo chama no model_dump",
    "computed_field": "pydantic: o modelo chama no model_dump",
    "on": "textual: a tela despacha a mensagem",
}
PREFIXOS_DE_FORA = {
    "ast.NodeVisitor": ("visit_",),
    "http.server.BaseHTTPRequestHandler": ("do_",),
}
TEXTUAL = ("compose", "on_")
CONTRATO_DE_FORA = ("src/hefesto_dualsense4unix/mods/kit/",)
LINHAS_DO_CORPO_IGUAL = 4
FONTE_DO_ROTEIRO = Path(__file__).name
TETO_DOS_SEM_USO = 70
TETO_DOS_CORPOS_IGUAIS = 50
IDENTIFICADOR = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def _base_do_decorador(d: ast.expr) -> str:
    return ast.unparse(d.func if isinstance(d, ast.Call) else d)


def _importados(arvore: ast.Module) -> dict[str, str]:
    nomes: dict[str, str] = {}
    for n in ast.walk(arvore):
        if isinstance(n, ast.Import):
            for a in n.names:
                nomes[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            for a in n.names:
                nomes[a.asname or a.name] = f"{n.module}.{a.name}"
    return nomes


def _classe_de_fora(caminho: str):
    import importlib

    partes = caminho.split(".")
    if partes[0] not in sys.stdlib_module_names:
        return None
    for corte in range(len(partes) - 1, 0, -1):
        try:
            alvo = importlib.import_module(".".join(partes[:corte]))
        except ImportError:
            continue
        for nome in partes[corte:]:
            alvo = getattr(alvo, nome, None)
        return alvo if isinstance(alvo, type) else None
    return None


def _sobrescreve(nome: str, bases: list[str], classes: dict[str, list[list[str]]], fundo: int = 0) -> bool:
    for base in bases:
        if base.split(".")[0] == "textual" and (nome == TEXTUAL[0] or nome.startswith(TEXTUAL[1])):
            return True
        de_fora = _classe_de_fora(base)
        if de_fora is not None:
            if hasattr(de_fora, nome):
                return True
            for classe in de_fora.__mro__:
                chave = f"{classe.__module__}.{classe.__qualname__}"
                if any(nome.startswith(p) for p in PREFIXOS_DE_FORA.get(chave, ())):
                    return True
        elif fundo < 6:
            for outras in classes.get(base.split(".")[-1], []):
                if _sobrescreve(nome, outras, classes, fundo + 1):
                    return True
    return False


def _textos(raiz: Path, onde: tuple[str, ...]) -> list[str]:
    fora_do_git = {raiz / c for c in git("-C", str(raiz), "ls-files", "-z", "--others", "--ignored", "--exclude-standard",
                                         "--", *onde, ok=True).decode("utf-8", "surrogateescape").split("\0") if c}
    textos = []
    for parte in onde:
        alvo = raiz / parte
        arquivos = [alvo] if alvo.is_file() else sorted(p for p in alvo.rglob("*") if p.is_file()) if alvo.is_dir() else []
        for arq in arquivos:
            if "__pycache__" in arq.parts or arq.name == FONTE_DO_ROTEIRO or arq in fora_do_git or raiz / CENARIOS in arq.parents \
                    or arq.stat().st_size > 4_000_000:
                continue
            try:
                textos.append(arq.read_text(encoding="utf-8"))
            except (UnicodeDecodeError, OSError):
                continue
    return textos


def _contar(textos: list[str]) -> dict[str, int]:
    conta: dict[str, int] = defaultdict(int)
    for texto in textos:
        for nome in IDENTIFICADOR.findall(texto):
            conta[nome] += 1
    return conta


def _corpo(f: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    corpo = f.body
    if corpo and isinstance(corpo[0], ast.Expr) and isinstance(getattr(corpo[0], "value", None), ast.Constant) \
            and isinstance(corpo[0].value.value, str):
        corpo = corpo[1:]
    return "|".join(ast.dump(n) for n in corpo)


def _resolver(b: str, importados: dict[str, str]) -> str:
    b = b.split("[")[0]
    cabeca = b.split(".")[0]
    return importados.get(cabeca, cabeca) + b[len(cabeca):]


def sem_uso(raiz: Path) -> dict:
    defs: list[tuple[str, ast.AST, list[str] | None]] = []
    classes: dict[str, list[list[str]]] = defaultdict(list)
    for arq in sorted((raiz / PACOTE).rglob("*.py")):
        rel = arq.relative_to(raiz).as_posix()
        arvore = ast.parse(arq.read_text(encoding="utf-8"))
        importados = _importados(arvore)
        for n in ast.walk(arvore):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                defs.append((rel, n, None))
            if isinstance(n, ast.ClassDef):
                bases = [_resolver(ast.unparse(b), importados) for b in n.bases]
                classes[n.name].append(bases)
                for f in n.body:
                    if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        defs.append((rel, f, bases))
    vistos: set[int] = set()
    defs = [d for d in sorted(defs, key=lambda d: d[2] is None) if not (id(d[1]) in vistos or vistos.add(id(d[1])))]
    conta = _contar(_textos(raiz, CORPUS))
    nos_testes = _contar(_textos(raiz, ("tests",)))
    quantas: dict[str, int] = defaultdict(int)
    for _rel, no, _bases in defs:
        quantas[no.name] += 1
    achados, iguais = [], defaultdict(list)
    for rel, no, bases in defs:
        nome, linhas = no.name, (no.end_lineno or no.lineno) - no.lineno + 1
        if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef)) and linhas >= LINHAS_DO_CORPO_IGUAL:
            iguais[_corpo(no)].append((rel, no.lineno, nome, linhas))
        if conta.get(nome, 0) > quantas[nome] or (nome.startswith("__") and nome.endswith("__")):
            continue
        if rel.startswith(CONTRATO_DE_FORA) or any(_base_do_decorador(d) in REGISTRAM for d in no.decorator_list):
            continue
        if bases is not None and _sobrescreve(nome, bases, classes):
            continue
        achados.append((rel, no.lineno, nome, linhas, "teste" if nos_testes.get(nome) else "nada"))
    grupos = [sorted(g) for g in iguais.values() if len(g) > 1]
    return {"definicoes": len(defs), "sem_uso": sorted(achados), "iguais": sorted(grupos)}


def modo_sem_uso(raiz: Path) -> int:
    r = sem_uso(raiz)
    for i, grupo in enumerate(r["iguais"], 1):
        for rel, linha, nome, _linhas in grupo:
            print(f"IGUAIS\t{i}\t{rel}:{linha}\t{nome}")
    for rel, linha, nome, linhas, onde in r["sem_uso"]:
        print(f"SEM-USO\t{rel}:{linha}\t{nome}\t{linhas}\t{onde}")
    n, g = len(r["sem_uso"]), len(r["iguais"])
    linhas = sum(a[3] for a in r["sem_uso"])
    so_teste = sum(a[4] == "teste" for a in r["sem_uso"])
    a_mais = sum(gr[0][3] * (len(gr) - 1) for gr in r["iguais"])
    print(f"sem-uso: {r['definicoes']} definições; {n} sem uso ({linhas} linhas; {so_teste} vivas só pelo teste, "
          f"{n - so_teste} sem nada), teto {TETO_DOS_SEM_USO}; {g} grupos de corpos iguais ({a_mais} linhas a mais), "
          f"teto {TETO_DOS_CORPOS_IGUAIS}")
    if n > TETO_DOS_SEM_USO or g > TETO_DOS_CORPOS_IGUAIS:
        print("sem-uso: acima do teto; quem cria tira, e quem tira baixa o teto no mesmo commit", file=sys.stderr)
        return 1
    return 0


def main(a: list[str]) -> int:
    modo, resto = (a[0] if a else ""), [x for x in a[1:] if x != "--gravar"]
    if modo == "ligar":
        return modo_ligar(resto)
    if modo == "sem-uso" and not resto:
        return modo_sem_uso(Path(git("rev-parse", "--show-toplevel").decode().strip()))
    if modo not in ("commit", "pr", "tudo") or (modo == "pr") != (len(resto) == 1):
        print(__doc__)
        return 2
    os.chdir(git("rev-parse", "--show-toplevel").decode().strip())
    if modo == "commit":
        return modo_commit()
    if modo == "pr":
        return modo_pr(resto[0])
    na_arvore(lista("ls-files", "-z"), lambda c: b"")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
