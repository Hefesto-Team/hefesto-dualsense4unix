#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import csv
import fnmatch
import hashlib
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
DADOS = RAIZ / "docs" / "data"
PACOTE = "hefesto_dualsense4unix"
MOMENTOS = ("commit", "pr", "entrada")
NAO_MEDIDO = 75
DESTINOS = ("conserta", "avisa", "sai", "trava")
TRAVA_POR = ("teste", "pacote", "segurança", "segredo", "dado pessoal")
IMAGEM = "ubuntu:24.04"
LINHAS_DO_DETALHE = 25
NOMES_POR_GRUPO = 300
VALIDADE_DO_RECIBO_S = 14 * 86400
PONTILHADO = re.compile(rf"{PACOTE}(?:\.\w+)+")
CAMPO = re.compile(r"\{(py|alcance|arquivos(?::[^}]*)?)\}")
ESCAPE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
RESUMO = re.compile(r"testes verdes|^(FAILED|ERROR|FALHA|CORTADO|NÃO MEDIDO|E  )")
NAO_RODOU = (3, NAO_MEDIDO)
ONDE = re.compile(r"(?<![\w/.-])([\w.-]+(?:/[\w.-]+)+\.\w+):\d+")
REGISTRO = re.compile(r"\*\*Registro:\*\* `([a-z0-9-]+)`")


def tabela(nome: str) -> list[dict[str, str]]:
    with (DADOS / nome).open(encoding="utf-8", newline="") as aberto:
        return list(csv.DictReader(aberto))


def as_falas() -> dict[str, dict[str, str]]:
    return {linha["id"]: linha for linha in tabela("mensagens.csv")}


def fala(falas: dict[str, dict[str, str]], qual: str, lingua: str = "pt", **campos: object) -> str:
    linha = falas.get(qual, {})
    texto = linha.get(lingua) or linha.get("pt") or qual
    return texto.format(**campos) if campos else texto


def git(*a: str, entrada: str | None = None) -> str:
    r = subprocess.run(["git", *a], cwd=RAIZ, capture_output=True, text=True, input=entrada, check=False)
    return r.stdout if r.returncode == 0 else ""


def casa(nome: str, globs: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(nome, g) for g in globs)


def o_python() -> str:
    for candidato in (os.environ.get("HEFESTO_PY"), RAIZ / ".venv" / "bin" / "python"):
        if candidato and Path(candidato).is_file():
            return str(candidato)
    return sys.executable


def a_base(pedida: str | None) -> tuple[str, str]:
    for ref in (pedida, os.environ.get("HEFESTO_BASE"), "upstream/dev", "origin/dev", "dev", "origin/main", "main"):
        if ref and (tronco := git("merge-base", ref, "HEAD").strip()):
            return ref, tronco
    return "", ""


def os_mudados(momento: str, tronco: str) -> list[str]:
    if momento == "commit":
        nomes = git("diff", "--cached", "--name-only", "-z", "--no-renames")
    elif tronco:
        nomes = git("diff", "--name-only", "-z", "--no-renames", tronco) + git("ls-files", "-o", "--exclude-standard", "-z")
    else:
        nomes = git("ls-files", "-z")
    return sorted({n for n in nomes.split("\0") if n})


def o_estado() -> dict[str, str]:
    estado = {}
    for linha in git("ls-files", "-s", "-z").split("\0"):
        if linha:
            meta, nome = linha.split("\t", 1)
            estado[nome] = meta.split()[1]
    sujos = {n for n in (git("diff", "--name-only", "-z") + git("ls-files", "-o", "--exclude-standard", "-z")).split("\0") if n}
    vivos = sorted(n for n in sujos if (RAIZ / n).is_file() and "\n" not in n)
    for n in sujos - set(vivos):
        estado.pop(n, None)
    if vivos:
        estado.update(zip(vivos, git("hash-object", "--stdin-paths", entrada="\n".join(vivos) + "\n").split(), strict=False))
    return estado


def as_faixas() -> int:
    nucleos = len(os.sched_getaffinity(0))
    try:
        mib = int(re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())[1]) // 1024
    except (OSError, TypeError):
        mib = nucleos * 1500
    return max(1, min(nucleos, mib // 1500))


@dataclass
class Volta:
    momento: str
    py: str
    base: str = ""
    tronco: str = ""
    mudados: list[str] = field(default_factory=list)
    estado: dict[str, str] = field(default_factory=dict)
    estrito: bool = False
    sem_recibo: bool = False
    parciais: set[str] = field(default_factory=set)

    @property
    def vivos(self) -> list[str]:
        return [n for n in self.mudados if (RAIZ / n).is_file() and n not in self.parciais]

    def alcance(self) -> str:
        if self.momento == "commit":
            return "commit"
        return f"pr {self.tronco}" if self.tronco else "tudo"


@dataclass
class Item:
    id: str
    estado: str
    regra: str = ""
    detalhe: list[str] = field(default_factory=list)
    nota: str = ""


def preencher(texto: str, v: Volta) -> str | None:
    vazio = False

    def troca(m: re.Match[str]) -> str:
        nonlocal vazio
        chave, _, globs = m.group(1).partition(":")
        if chave == "py":
            return shlex.quote(v.py)
        if chave == "alcance":
            return v.alcance()
        alvo = [n for n in v.vivos if not globs or casa(n, globs.split())]
        vazio = vazio or not alvo
        return " ".join(map(shlex.quote, alvo))

    pronto = CAMPO.sub(troca, texto)
    return None if vazio else pronto


def rodar(comando: str, v: Volta, ambiente: dict[str, str] | None = None) -> tuple[int, str]:
    env = {**os.environ, "HEFESTO_PY": v.py, "PYTHONPATH": str(RAIZ / "src"), **(ambiente or {})}
    r = subprocess.run(["bash", "-c", comando], cwd=RAIZ, capture_output=True, text=True, errors="replace", env=env,
                       check=False)
    return r.returncode, ESCAPE.sub("", r.stdout + r.stderr)


def _tem(opcao: str, py: str) -> bool:
    tipo, _, nome = opcao.partition(":")
    if tipo == "env":
        return bool(os.environ.get(nome, "").strip())
    if tipo == "file":
        return Path(nome).expanduser().is_file()
    if tipo == "git":
        caminho = git("config", "--get", nome).strip()
        return bool(caminho) and Path(caminho).expanduser().is_file()
    return bool(shutil.which(nome) or (Path(py).parent / nome).is_file())


def o_que_falta(precisa: str, py: str) -> str:
    for item in precisa.split():
        if not any(_tem(opcao, py) for opcao in item.split("|")):
            return item
    return ""


def toca(linha: dict[str, str], v: Volta) -> bool:
    globs = linha["caminhos"].split()
    if not globs:
        return True
    if not v.tronco and v.momento != "commit":
        return "commit:fix" not in globs
    if "commit:fix" in globs and re.search(r"^fix\b", git("log", "--format=%s", f"{v.tronco}..HEAD"), re.M):
        return True
    return any(casa(n, globs) for n in v.mudados)


def _pasta_dos_recibos() -> Path:
    comum = git("rev-parse", "--path-format=absolute", "--git-common-dir").strip()
    return Path(comum or RAIZ / ".git") / "hefesto-conferencia"


def a_chave(partes: list[str]) -> str:
    return hashlib.sha256("\0".join(partes).encode("utf-8", "surrogateescape")).hexdigest()


def chave_da_linha(linha: dict[str, str], comando: str, v: Volta) -> str:
    globs = linha["caminhos"].split()
    fixos = ("docs/data/conferencia.csv", "scripts/conferir.py", "scripts/portoes.sh")
    partes = [linha["id"], comando, sys.version.split()[0]]
    for opcao in linha["precisa"].replace("|", " ").split():
        tipo, _, nome = opcao.partition(":")
        if tipo == "env":
            partes.append(hashlib.sha256(os.environ.get(nome, "").encode()).hexdigest())
        elif tipo == "file" and Path(nome).expanduser().is_file():
            partes.append(hashlib.sha256(Path(nome).expanduser().read_bytes()).hexdigest())
    partes += [f"{n}:{h}" for n, h in sorted(v.estado.items()) if not globs or n in fixos or casa(n, globs)]
    return a_chave(partes)


def tem_recibo(chave: str, v: Volta) -> bool:
    alvo = _pasta_dos_recibos() / chave
    return not v.sem_recibo and alvo.is_file() and time.time() - alvo.stat().st_mtime < VALIDADE_DO_RECIBO_S


def dar_recibo(chaves: list[str]) -> None:
    pasta = _pasta_dos_recibos()
    try:
        pasta.mkdir(exist_ok=True)
        for chave in chaves:
            (pasta / chave).touch()
        for velho in pasta.iterdir():
            if time.time() - velho.stat().st_mtime > VALIDADE_DO_RECIBO_S:
                velho.unlink()
    except OSError:
        return


def _modulos() -> dict[str, str]:
    mods = {}
    for p in (RAIZ / "src" / PACOTE).rglob("*.py"):
        rel = p.relative_to(RAIZ / "src").with_suffix("")
        mods[".".join(rel.parts[:-1] if rel.name == "__init__" else rel.parts)] = p.relative_to(RAIZ).as_posix()
    return mods


def _importa(no: ast.AST, mods: dict[str, str]) -> dict[str, set[str]]:
    saida: dict[str, set[str]] = {}
    for n in ast.walk(no):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name in mods:
                    saida.setdefault((a.asname or a.name).split(".")[0], set()).add(mods[a.name])
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            for a in n.names:
                alvo = mods.get(f"{n.module}.{a.name}") or mods.get(n.module)
                if alvo:
                    saida.setdefault(a.asname or a.name, set()).add(alvo)
    return saida


def _do_texto(no: ast.AST, mods: dict[str, str], nomes: dict[str, str]) -> set[str]:
    achados = set()
    for n in ast.walk(no):
        if not (isinstance(n, ast.Constant) and isinstance(n.value, str)):
            continue
        for m in PONTILHADO.findall(n.value):
            partes = m.split(".")
            for i in range(len(partes), 1, -1):
                if ".".join(partes[:i]) in mods:
                    achados.add(mods[".".join(partes[:i])])
                    break
        achados.update(caminho for chave, caminho in nomes.items() if chave in n.value)
    return achados


def _citados(arvore: ast.Module, mods: dict[str, str], nomes: dict[str, str],
             apoios: dict[str, set[str]]) -> tuple[dict[str, set[str]], set[str]]:
    topo = _importa(ast.Module(body=[n for n in arvore.body if isinstance(n, (ast.Import, ast.ImportFrom))],
                               type_ignores=[]), mods)
    for n in arvore.body:
        if isinstance(n, ast.ImportFrom):
            apoio = (n.module or "").split(".")[-1]
            for a in n.names:
                for chave in (apoio, a.name):
                    if chave in apoios:
                        topo.setdefault(a.asname or a.name, set()).update(apoios[chave])
        elif isinstance(n, ast.Import):
            for a in n.names:
                if a.name.split(".")[-1] in apoios:
                    topo.setdefault((a.asname or a.name).split(".")[-1], set()).update(apoios[a.name.split(".")[-1]])
    locais: dict[str, ast.AST] = {}
    for n in arvore.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            locais[n.name] = n
        elif isinstance(n, (ast.Assign, ast.AnnAssign)):
            for alvo in ([n.target] if isinstance(n, ast.AnnAssign) else n.targets):
                if isinstance(alvo, ast.Name):
                    locais[alvo.id] = n
    memo: dict[str, set[str]] = {}

    def alcance(nome: str, pilha: tuple[str, ...] = ()) -> set[str]:
        if nome in memo:
            return memo[nome]
        if nome in pilha:
            return set()
        no = locais[nome]
        r = _do_texto(no, mods, nomes)
        for alvos in _importa(no, mods).values():
            r |= alvos
        for x in {n.id for n in ast.walk(no) if isinstance(n, ast.Name)} | {n.arg for n in ast.walk(no)
                                                                           if isinstance(n, ast.arg)}:
            r |= topo.get(x, set())
            if x in locais and x != nome:
                r |= alcance(x, (*pilha, nome))
        if not pilha:
            memo[nome] = r
        return r

    testes = {}
    for n in arvore.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_"):
            testes[n.name] = alcance(n.name)
        elif isinstance(n, ast.ClassDef) and n.name.startswith("Test"):
            for f in n.body:
                if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name.startswith("test_"):
                    testes[f.name] = testes.get(f.name, set()) | alcance(n.name)
    tudo = set().union(*topo.values(), *(alcance(nome) for nome in locais)) if topo or locais else set()
    return testes, tudo


def _ler(caminho: Path) -> ast.Module | None:
    try:
        return ast.parse(caminho.read_text(encoding="utf-8"))
    except (SyntaxError, OSError, UnicodeDecodeError):
        return None


def _testes_do_arquivo(arvore: ast.Module) -> dict[str, str]:
    testes = {}
    for n in arvore.body:
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_"):
            testes[n.name] = ast.dump(n)
        elif isinstance(n, ast.ClassDef) and n.name.startswith("Test"):
            for f in n.body:
                if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef)) and f.name.startswith("test_"):
                    testes[f.name] = ast.dump(n)
    return testes


def _o_resto(arvore: ast.Module) -> str:
    return "|".join(ast.dump(n) for n in arvore.body
                    if not (isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                            and n.name.lower().startswith("test")))


def _testes_mudados(rel: str, tronco: str) -> set[str]:
    nova = _ler(RAIZ / rel)
    if nova is None:
        return set()
    agora = _testes_do_arquivo(nova)
    try:
        velha = ast.parse(git("show", f"{tronco}:{rel}")) if tronco else None
    except SyntaxError:
        velha = None
    if velha is None or not velha.body or _o_resto(velha) != _o_resto(nova):
        return set(agora)
    antes = _testes_do_arquivo(velha)
    return {nome for nome, corpo in agora.items() if antes.get(nome) != corpo}


def arquivos_de_teste() -> list[Path]:
    return sorted(p for p in (RAIZ / "tests").rglob("test_*.py") if "fixtures" not in p.parts)


def escolher(mudados: list[str], tronco: str) -> dict[str, dict[str, set[str]]]:
    mods = _modulos()
    nomes = {}
    for n in mudados:
        if n.startswith("tests/") and Path(n).name.startswith("test_"):
            continue
        nomes[n] = n
        if len(Path(n).name) >= 6 and Path(n).name != "__init__.py":
            nomes[Path(n).name] = n
    alvo = set(mudados)
    apoios = {}
    for p in sorted((RAIZ / "tests").rglob("*.py")):
        if not p.name.startswith("test_") and p.name not in ("__init__.py", "conftest.py") and (arv := _ler(p)):
            apoios[p.stem] = _citados(arv, mods, nomes, {})[1] | {p.relative_to(RAIZ).as_posix()}
    escolha: dict[str, dict[str, set[str]]] = {}
    for p in arquivos_de_teste():
        rel = p.relative_to(RAIZ).as_posix()
        arvore = _ler(p)
        if arvore is None:
            continue
        por_teste = {nome: citados & alvo for nome, citados in _citados(arvore, mods, nomes, apoios)[0].items()}
        if rel in alvo:
            for nome in _testes_mudados(rel, tronco):
                por_teste.setdefault(nome, set()).add(rel)
        por_teste = {nome: citados for nome, citados in por_teste.items() if citados}
        if por_teste:
            escolha[rel] = por_teste
    return escolha


def o_filtro(nomes: set[str]) -> str:
    fila = sorted(nomes)
    grupos = [" or ".join(fila[i:i + NOMES_POR_GRUPO]) for i in range(0, len(fila), NOMES_POR_GRUPO)]
    return " or ".join(f"({grupo})" for grupo in grupos)


def os_testes(linha: dict[str, str], v: Volta, falas: dict[str, dict[str, str]]) -> Item:
    avisos = _pasta_dos_recibos().parent / f"hefesto-avisos-{os.getpid()}.txt"
    ambiente = {"FAIXAS": str(as_faixas()), "HEFESTO_REGRAS_DA_CASA": "avisa", "HEFESTO_AVISOS": str(avisos)}
    chaves: list[str] = []
    if linha["comando"] == "testes:tudo" or "tests/conftest.py" in v.mudados or not v.tronco:
        comando, nota = "bash scripts/rodar-a-suite.sh --tudo", "a suíte inteira"
    else:
        escolha = escolher(v.mudados, v.tronco)
        falta: dict[str, set[str]] = {}
        for rel, por_teste in escolha.items():
            for nome, citados in por_teste.items():
                chave = a_chave(["teste", rel, nome, v.estado.get(rel, ""), *sorted(f"{c}:{v.estado.get(c, '')}" for c in citados)])
                if not tem_recibo(chave, v):
                    falta.setdefault(rel, set()).add(nome)
                    chaves.append(chave)
        quantos, todos = sum(map(len, falta.values())), sum(map(len, escolha.values()))
        nota = f"{quantos} de {todos} funções de teste citam o que mudou e ainda não tinham recibo"
        if not falta:
            return Item(linha["id"], "recibo" if todos else "ok", linha["regra"], nota=nota)
        ambiente["PYTEST_ADDOPTS"] = (os.environ.get("PYTEST_ADDOPTS", "") + " -k "
                                      + shlex.quote(o_filtro(set().union(*falta.values())))).strip()
        comando = "bash scripts/rodar-a-suite.sh " + " ".join(map(shlex.quote, sorted(falta)))
    rc, saida = rodar(comando, v, ambiente)
    da_casa = avisos.read_text(encoding="utf-8").splitlines() if avisos.is_file() else []
    avisos.unlink(missing_ok=True)
    if rc == 0:
        dar_recibo(chaves)
    resumo = [x for x in saida.splitlines() if RESUMO.search(x)]
    pulou = rc == NAO_MEDIDO or (rc == 0 and any(x.startswith("NÃO MEDIDO ") for x in resumo))
    item = Item(linha["id"], "nao-medido" if pulou else "trava" if rc else "ok", linha["regra"],
                (resumo or saida.splitlines())[-LINHAS_DO_DETALHE:] if rc or pulou else resumo[-1:], nota)
    item.da_casa = da_casa
    return item


def so_da_mudanca(linhas: list[str], v: Volta, falas: dict[str, dict[str, str]]) -> list[str]:
    mudados = set(v.mudados)
    if not any(set(ONDE.findall(linha)) & mudados for linha in linhas):
        return linhas
    ficam = [linha for linha in linhas if not (onde := set(ONDE.findall(linha))) or onde & mudados]
    fora = len(linhas) - len(ficam)
    return [*ficam, fala(falas, "fala.de-outros", n=fora)] if fora else ficam


def conferir_uma(linha: dict[str, str], v: Volta, falas: dict[str, dict[str, str]]) -> Item | None:
    destino = (v.momento == "entrada" and linha["na_entrada"]) or linha["destino"]
    comando = linha["comando"]
    if not toca(linha, v):
        return None
    if not comando:
        return Item(linha["id"], "lembrete", linha["regra"]) if v.tronco and linha["regra"] and destino == "avisa" else None
    if comando.startswith("github:"):
        return Item(linha["id"], "nao-medido", linha["regra"], nota=fala(falas, "fala.so-no-github", onde=comando[7:]))
    if falta := o_que_falta(linha["precisa"], v.py):
        tipo, _, nome = falta.split("|")[0].partition(":")
        nota = fala(falas, "fala.falta-lista") if tipo in ("env", "git", "file") else fala(falas, "fala.falta-ferramenta", o_que=nome)
        return Item(linha["id"], "nao-medido", linha["regra"], nota=nota)
    if comando.startswith("testes:"):
        return os_testes(linha, v, falas)
    pronto = f"bash scripts/portoes.sh --so {comando[7:]}" if comando.startswith("portao:") else preencher(comando, v)
    if pronto is None:
        return None
    chave = chave_da_linha(linha, pronto, v)
    if tem_recibo(chave, v):
        return Item(linha["id"], "recibo", linha["regra"])
    rc, saida = rodar(pronto, v)
    if rc == 0:
        dar_recibo([chave])
        return Item(linha["id"], "ok", linha["regra"])
    trava, linhas = destino == "trava" or v.estrito, saida.splitlines()
    return Item(linha["id"], "trava" if trava else "aviso", linha["regra"],
                (linhas if trava else so_da_mudanca(linhas, v, falas))[-LINHAS_DO_DETALHE:])


def no_indice(nomes: list[str]) -> None:
    if not nomes:
        return
    subprocess.run(["git", "add", "--", *nomes], cwd=RAIZ, check=False)
    trava = Path(git("rev-parse", "--absolute-git-dir").strip()) / "index.lock"
    if "next-index" in os.environ.get("GIT_INDEX_FILE", "") and trava.is_file():
        subprocess.run(["git", "add", "--", *nomes], cwd=RAIZ, check=False,
                       env={**os.environ, "GIT_INDEX_FILE": str(trava)})


def consertar(linhas: list[dict[str, str]], v: Volta) -> dict[str, list[str]]:
    feitos: dict[str, list[str]] = {}
    for linha in linhas:
        if not linha["conserto"] or not toca(linha, v) or o_que_falta(linha["precisa"], v.py):
            continue
        pronto = preencher(linha["conserto"], v)
        if pronto is None:
            continue
        antes = o_estado()
        rodar(pronto, v)
        depois = o_estado()
        tocados = sorted(n for n in antes.keys() | depois.keys() if antes.get(n) != depois.get(n))
        if tocados:
            feitos[linha["id"]] = tocados
            if v.momento == "commit" and "{alcance}" not in linha["conserto"]:
                no_indice([n for n in tocados if (RAIZ / n).exists()])
    return feitos


def o_registro() -> list[str]:
    linhas, falas, ruins = tabela("conferencia.csv"), as_falas(), []
    adr = RAIZ / "docs" / "ADR.md"
    registros = set(REGISTRO.findall(adr.read_text(encoding="utf-8"))) if adr.is_file() else set()
    portoes = {x.split("|")[0] for x in subprocess.run(["bash", "scripts/portoes.sh", "--listar"], cwd=RAIZ, text=True,
                                                       capture_output=True, check=False).stdout.split("\n") if x}
    ids = [linha["id"] for linha in linhas]
    ruins += [f"{i}: o id se repete" for i in sorted({i for i in ids if ids.count(i) > 1})]
    com_linha = {linha["comando"][7:] for linha in linhas if linha["comando"].startswith("portao:")}
    ruins += [f"{p}: o portão do scripts/portoes.sh não tem linha em docs/data/conferencia.csv" for p in sorted(portoes - com_linha)]
    ruins += [f"{p}: a linha cita um portão que o scripts/portoes.sh não tem" for p in sorted(com_linha - portoes)]
    for linha in linhas:
        i = linha["id"]
        if linha["destino"] not in DESTINOS or linha["na_entrada"] not in ("", *DESTINOS):
            ruins.append(f"{i}: o destino é um de {', '.join(DESTINOS)}")
        if linha["momento"] not in ("", *MOMENTOS):
            ruins.append(f"{i}: o momento é um de {', '.join(MOMENTOS)}")
        if linha["adr"] not in registros:
            ruins.append(f"{i}: falta o registro `{linha['adr']}` em docs/ADR.md (o modelo está no fim dele)")
        if linha["destino"] != "sai" and i not in falas:
            ruins.append(f"{i}: falta a mensagem em docs/data/mensagens.csv (a causa e o comando que resolve)")
        if linha["destino"] == "conserta" and linha["momento"] and not linha["conserto"]:
            ruins.append(f"{i}: o destino é «conserta» e não há roteiro que conserte; sem roteiro, a regra entra como «avisa»")
        trava = "trava" in (linha["destino"], linha["na_entrada"])
        if trava != (linha["trava_por"] in TRAVA_POR):
            ruins.append(f"{i}: só trava o que é {', '.join(TRAVA_POR)}; diga qual na coluna trava_por, ou mude o destino")
    return ruins


def no_conteiner(resto: list[str]) -> int:
    motor = shutil.which("podman") or shutil.which("docker")
    if not motor:
        print("conferir: nem podman nem docker nesta máquina; sem --conteiner a conferência roda direto aqui")
        return 2
    _base, tronco = a_base(None)
    passos = ("set -e; export DEBIAN_FRONTEND=noninteractive; "
              "apt-get update -qq; apt-get install -y -qq git > /dev/null; "
              "git config --global --add safe.directory '*'; git clone -q /fonte /w; cd /w; "
              "bash scripts/ci/preparar_ubuntu.sh --completo > /tmp/preparo.log 2>&1 || { tail -n 30 /tmp/preparo.log; exit 2; }; "
              "bash scripts/dev_bootstrap.sh --with-tray --sem-perguntar > /tmp/bootstrap.log 2>&1 "
              "|| { tail -n 30 /tmp/bootstrap.log; exit 2; }; "
              f".venv/bin/python scripts/conferir.py {' '.join(map(shlex.quote, resto))}"
              + (f" --base {tronco}" if tronco and "--base" not in resto and "--tudo" not in resto else ""))
    print(f"conferir: no contêiner ({IMAGEM}) confere-se o commit do HEAD; o que não está em commit fica de fora")
    return subprocess.run([motor, "run", "--rm", "-v", f"{RAIZ}:/fonte:ro", IMAGEM, "bash", "-c", passos], check=False).returncode


def a_matriz() -> tuple[list[str], list[str]]:
    texto = (RAIZ / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    tarefa = re.search(r"^  lint-test:\n((?:(?:    .*)?\n)+)", f"{texto}\n", re.M)
    corpo = tarefa[1] if tarefa else ""
    versoes = re.search(r"^ +python: *\[(.+)\]", corpo, re.M)
    pedido = re.search(r"^ +(?:run: *)?pip install (.*-e .*)$", corpo, re.M)
    return re.findall(r"\d+\.\d+", versoes[1]) if versoes else [], shlex.split(pedido[1]) if pedido else []


def na_versao(uv: str, versao: str, pedido: list[str], pasta: Path) -> Item:
    def chamar(*a: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([uv, *a], cwd=RAIZ, capture_output=True, text=True, errors="replace", check=False,
                              env={**os.environ, "UV_PYTHON_DOWNLOADS": "never"})

    nome, so_do_uv = f"Python {versao}", ("--python-preference", "only-managed")
    if chamar("python", "find", "--system", *so_do_uv, versao).returncode:
        return Item(nome, "não rodou", nota=f"o uv não guarda esta versão; para instalar: {uv} python install {versao}")
    py = pasta / versao / "bin" / "python"
    for passo in (("venv", "--seed", *so_do_uv, "--python", versao, str(pasta / versao)),
                  ("pip", "install", "--python", str(py), *pedido)):
        if (r := chamar(*passo)).returncode:
            return Item(nome, "não rodou", nota="o ambiente não montou (a primeira vez pede internet)",
                        detalhe=r.stderr.splitlines()[-LINHAS_DO_DETALHE:])
    rc, saida = rodar("env -u DISPLAY -u WAYLAND_DISPLAY bash scripts/rodar-a-suite.sh --tudo", Volta("entrada", str(py)),
                      {"FAIXAS": str(as_faixas())})
    linhas = [x for x in saida.splitlines() if RESUMO.search(x) and not (rc == 0 and x.startswith("NÃO MEDIDO"))] or saida.splitlines()
    return Item(nome, "não rodou" if rc in NAO_RODOU else "vermelho" if rc else "verde",
                nota=linhas[-1] if linhas else f"código {rc}", detalhe=linhas[:-1][-LINHAS_DO_DETALHE:] if rc else [])


def na_matriz() -> int:
    versoes, pedido = a_matriz()
    if not versoes or not pedido:
        print("conferir: a tarefa lint-test do .github/workflows/ci.yml não traz a matriz «python:» e a linha «pip install … -e …»")
        return 2
    ao_lado = Path(o_python()).parent / "uv"
    uv = str(ao_lado) if ao_lado.is_file() else shutil.which("uv")
    if not uv:
        print("conferir: sem o uv nesta máquina; o scripts/dev_bootstrap.sh o instala na .venv")
        return 2
    precisa = next((x["precisa"] for x in tabela("conferencia.csv") if x["comando"] == "testes:tudo"), "")
    if falta := o_que_falta(precisa, o_python()):
        print("conferir: " + fala(as_falas(), "fala.falta-ferramenta", o_que=falta.split("|")[0].partition(":")[2]))
        return 2
    print(f"conferir: a suíte inteira em {len(versoes)} versões de Python, uma de cada vez, sem o GTK do sistema", flush=True)
    estados, guarda = [], Path(git("rev-parse", "--absolute-git-dir").strip() or tempfile.gettempdir())
    for velha in guarda.glob("hefesto-matriz-*"):
        if time.time() - velha.stat().st_mtime > 86400:
            shutil.rmtree(velha, ignore_errors=True)
    with tempfile.TemporaryDirectory(prefix="hefesto-matriz-", dir=guarda) as pasta:
        for versao in versoes:
            item = na_versao(uv, versao, pedido, Path(pasta))
            shutil.rmtree(Path(pasta) / versao, ignore_errors=True)
            print("\n".join([f"{item.estado:<10} {item.id}: {item.nota}", *(f"      {x}" for x in item.detalhe)]), flush=True)
            estados.append(item.estado)
    return 1 if "vermelho" in estados else NAO_MEDIDO if "não rodou" in estados else 0


def principal(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Confere tudo, conserta o que dá e mostra de uma vez o que falta.")
    ap.add_argument("--momento", choices=MOMENTOS, default="pr", help="commit (gancho), pr (o padrão) ou entrada (tudo)")
    ap.add_argument("--base", help="o ramo ou commit contra o qual se compara (padrão: o dev)")
    ap.add_argument("--tudo", action="store_true", help="a árvore inteira e a suíte inteira")
    ap.add_argument("--estrito", action="store_true", help="aviso conta como falta (é como a equipe fecha uma versão)")
    ap.add_argument("--sem-recibo", action="store_true", help="roda de novo o que já tinha dado verde")
    ap.add_argument("--so", default="", help="só estas linhas da tabela, separadas por vírgula")
    ap.add_argument("--envio", action="store_true", help="gancho de push: conserto fora do commit segura o envio")
    ap.add_argument("--sem-testes", action="store_true", help="deixa os testes para a conferência inteira")
    ap.add_argument("--conteiner", action="store_true", help="roda num Ubuntu limpo, com podman ou docker")
    ap.add_argument("--matriz", action="store_true", help="a suíte inteira em cada Python da matriz do ci.yml, e só ela")
    ap.add_argument("--registro", action="store_true", help="confere a própria tabela das regras")
    o = ap.parse_args(argv)
    if o.conteiner and o.matriz:
        ap.error("o --matriz usa os Pythons que o uv guarda nesta máquina; rode-o sem o --conteiner")
    if o.conteiner:
        return no_conteiner([a for a in argv if a != "--conteiner"])
    if o.matriz and set(o.so.split(",")) - {"", "testes", "suite"}:
        ap.error("o --matriz roda só a suíte; as outras linhas da tabela rodam sem ele")
    if o.matriz:
        return na_matriz()
    if o.registro:
        ruins = o_registro()
        print("\n".join(ruins) if ruins else "registro: toda regra tem registro, mensagem e quem a cumpra")
        return 1 if ruins else 0
    inicio = time.monotonic()
    falas = as_falas()
    momento = "entrada" if o.tudo else o.momento
    v = Volta(momento, o_python(), estrito=o.estrito, sem_recibo=o.sem_recibo)
    if not o.tudo and momento != "commit":
        v.base, v.tronco = a_base(o.base)
        if not v.tronco:
            print(fala(falas, "fala.sem-base"))
    v.mudados = os_mudados(momento, v.tronco)
    if momento == "commit":
        v.parciais = {n for n in git("diff", "--name-only", "-z").split("\0") if n in v.mudados}
        for n in sorted(v.parciais):
            print(fala(falas, "fala.parcial", arquivo=n))
    so = {x for x in o.so.split(",") if x}
    linhas = [linha for linha in tabela("conferencia.csv") if (not so or linha["id"] in so)
              and not (o.sem_testes and linha["comando"].startswith("testes:"))]
    print(fala(falas, "fala.cabecalho", mudados=len(v.mudados),
               base=v.base or ("o commit anterior" if momento == "commit" else "a árvore inteira"),
               nucleos=len(os.sched_getaffinity(0))), flush=True)
    feitos = consertar(linhas, v)
    if momento == "commit" and v.mudados and not git("diff", "--cached", "--name-only").strip():
        print("conferir: depois do conserto não sobrou mudança para o commit")
        return 1
    v.estado = o_estado()
    valem = MOMENTOS[:MOMENTOS.index(momento) + 1]
    itens: list[Item] = []
    aguardam = [linha for linha in linhas if linha["momento"] in valem and linha["destino"] != "sai"]
    with ThreadPoolExecutor(max_workers=max(2, len(os.sched_getaffinity(0)))) as fila:
        for feito in as_completed([fila.submit(conferir_uma, linha, v, falas) for linha in aguardam]):
            item = feito.result()
            if item is None:
                continue
            if item.id in feitos and item.estado in ("ok", "recibo"):
                item.estado, item.detalhe = "consertado", feitos[item.id][:LINHAS_DO_DETALHE]
            itens.append(item)
            if da_casa := getattr(item, "da_casa", []):
                itens.append(Item("regras-da-casa", "aviso", "10", da_casa[:LINHAS_DO_DETALHE]))
    itens += [Item(i, "consertado", detalhe=tocados[:LINHAS_DO_DETALHE]) for i, tocados in feitos.items()
              if i not in {item.id for item in itens}]
    ordem = {linha["id"]: n for n, linha in enumerate(linhas)}
    itens.sort(key=lambda item: ordem.get(item.id, 999))
    for item in itens:
        rotulo = fala(falas, f"fala.{item.estado}")
        print(f"{rotulo:<10} {item.id}" + (f": {item.nota}" if item.nota else ""))
        if item.estado in ("trava", "aviso", "lembrete", "consertado"):
            print(f"    {fala(falas, item.id)}")
        if item.estado in ("trava", "aviso", "lembrete", "consertado", "nao-medido"):
            for x in item.detalhe:
                print(f"      {x}")
    travas = [item for item in itens if item.estado == "trava"]
    segundos = int(time.monotonic() - inicio)
    sujo_do_conserto = bool(feitos) and momento != "commit"
    if travas:
        print(fala(falas, "fala.vermelho", quantos=len(travas)))
    elif sujo_do_conserto and o.envio:
        print(fala(falas, "fala.push-consertou"))
    else:
        print(fala(falas, "fala.verde-com-conserto" if sujo_do_conserto else "fala.verde", segundos=segundos))
    if momento != "commit":
        print(fala(falas, "fala.fora-do-ar"))
    return 1 if travas or (sujo_do_conserto and o.envio) else 0


if __name__ == "__main__":
    sys.exit(principal(sys.argv[1:]))
