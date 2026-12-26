#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import importlib.util
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

MAPA = "docs/data/mapa-da-suite.csv"
MORDIDAS = "tests/mordidas"
TETO_DE_LETRAS = 60_000
RODADOR = "bash scripts/rodar-a-suite.sh"
NAO_MEDIDO = 75
VEZ = "docs/process/ferramentas-da-leva/vez-do-pytest.sh"
NA_VAGA = "TROCA_NA_VAGA"
VERMELHO = re.compile(r"^(?:FAILED|ERROR) (tests/[^\s:]+)", re.M)
TESTE_VERMELHO = re.compile(r"^(?:FAILED|ERROR) (tests/.+?)(?: - .*)?$", re.M)
INSTAVEL = re.compile(r"^INSTÁVEL, passou na segunda vez: (.+)$", re.M)


def arquivo_da_area(area: str) -> str:
    return f"tests/unit/test_{area.replace('-', '_')}.py"


def antigos_da_area(raiz: Path, area: str) -> list[str]:
    with (raiz / MAPA).open(encoding="utf-8", newline="") as aberto:
        return sorted(
            linha["arquivo"] for linha in csv.DictReader(aberto)
            if linha["area"] == area and linha["arquivo"] != arquivo_da_area(area)
            and (raiz / linha["arquivo"]).is_file()
        )


def _mapa():
    caminho = Path(__file__).resolve().with_name("mapa_da_suite.py")
    molde = importlib.util.spec_from_file_location("mapa_da_suite", caminho)
    modulo = importlib.util.module_from_spec(molde)
    molde.loader.exec_module(modulo)
    return modulo


def sobras(raiz: Path) -> list[str]:
    pasta = raiz / "tests" / "unit"
    do_git = _mapa().arquivos_dos_testes(raiz)
    da_pasta = [a for a in do_git if a.parent == pasta]
    citados: set[str] = set()
    for arquivo in [*da_pasta, *(a for a in do_git if a == raiz / "tests" / "conftest.py")]:
        try:
            arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for no in ast.walk(arvore):
            if isinstance(no, ast.ImportFrom) and no.module:
                citados.add(no.module.rsplit(".", 1)[-1])
                citados.update(a.name for a in no.names)
            elif isinstance(no, ast.Import):
                citados.update(a.name.rsplit(".", 1)[-1] for a in no.names)
            elif isinstance(no, ast.Constant) and isinstance(no.value, str):
                citados.update(re.findall(r"[a-z0-9_]+", no.value) if len(no.value) < 200 else ())
    return sorted(
        a.relative_to(raiz).as_posix() for a in da_pasta
        if not a.name.startswith("test_") and a.name != "__init__.py" and a.stem not in citados
    )


def repetidos(texto: str) -> list[str]:
    achados: list[str] = []
    modulo = ast.parse(texto)
    corpos: list[ast.Module | ast.ClassDef] = [modulo]
    corpos += [n for n in ast.walk(modulo) if isinstance(n, ast.ClassDef)]
    for corpo in corpos:
        vistos: set[str] = set()
        for no in corpo.body:
            if isinstance(no, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if no.name in vistos:
                    achados.append(f"{getattr(corpo, 'name', 'módulo')}.{no.name}")
                vistos.add(no.name)
    return sorted(achados)


def copiar(raiz: Path, destino: Path, fora: str = "") -> None:
    def listar(*opcoes: str) -> list[bytes]:
        feito = subprocess.run(["git", "-C", str(raiz), "ls-files", "-z", *opcoes], check=True, capture_output=True)
        return [nome for nome in feito.stdout.split(b"\0") if nome]

    rastreados = set(listar("--cached"))
    nomes = [*rastreados, *listar("--others", "--exclude-standard"),
             *listar("--others", "--exclude-standard", "--ignored", "--", "scripts")]
    copiados: list[bytes] = []
    for nome in nomes:
        origem = raiz / os.fsdecode(nome)
        atalho = origem.is_symlink() and nome in rastreados
        if os.fsdecode(nome) == fora or b"__pycache__" in nome:
            continue
        if not atalho and (not origem.is_file() or origem.is_symlink()):
            continue
        alvo = destino / os.fsdecode(nome)
        alvo.parent.mkdir(parents=True, exist_ok=True)
        if atalho:
            alvo.symlink_to(os.readlink(origem))
        else:
            shutil.copy2(origem, alvo)
        copiados.append(nome)
    subprocess.run(["git", "init", "-q", str(destino)], check=True)
    indice = b"\0".join(sorted(nome for nome in set(copiados) if nome in rastreados))
    if indice:
        subprocess.run(["git", "-C", str(destino), "add", "-f", "--pathspec-from-file=-", "--pathspec-file-nul"],
                       input=indice, check=True)
    if (raiz / ".venv").is_dir():
        (destino / ".venv").symlink_to(raiz / ".venv")


def correr(copia: Path, arquivos: list[str], rodador: str, python: str) -> tuple[int, str]:
    feito = subprocess.run(
        [*shlex.split(rodador), *arquivos], cwd=copia, capture_output=True, text=True, errors="replace", check=False,
        env={**{k: v for k, v in os.environ.items() if k != "PULADOS_EM"}, "HEFESTO_PY": python,
             "PYTHONPATH": str(copia / "src"), "PYTHONDONTWRITEBYTECODE": "1"},
    )
    dito = feito.stdout + feito.stderr
    so_pulou = feito.returncode == NAO_MEDIDO and re.search(r"^NÃO MEDIDO ", dito, re.M)
    return 0 if so_pulou else feito.returncode, dito


def rodar(copia: Path, arquivos: list[str], rodador: str, python: str) -> tuple[int, set[str]]:
    codigo, dito = correr(copia, arquivos, rodador, python)
    return codigo, set(VERMELHO.findall(dito))


def vermelhos_com_o_erro(dito: str) -> dict[str, str]:
    logs = [Path(nome) for nome in re.findall(r"^FALHA (\S+)$", dito, re.M)]
    texto = "\n".join([dito, *(a.read_text(encoding="utf-8", errors="replace") for a in logs if a.is_file())])
    partes = re.split(r"^_+ (?:ERROR (?:at \w+ of|collecting) )?([^_\s].*?) _+$", texto, flags=re.M)
    erros = {titulo: re.search(r"^E +(\S.*)$", corpo, re.M)
             for titulo, corpo in zip(partes[1::2], partes[2::2], strict=True)}
    achados: dict[str, str] = {}
    for nome in TESTE_VERMELHO.findall(dito):
        erro = erros.get(nome.partition("::")[2].replace("::", ".") or nome)
        achados[nome] = erro[1][:300] if erro else "sem linha de erro no log"
    return achados


def base_verde(copia: Path, arquivos: list[str], rodador: str, python: str) -> tuple[bool, list[str]]:
    instaveis: list[str] = []
    for volta in ("sem arrancar nada já reprova", "a segunda volta da base também reprova"):
        codigo, dito = correr(copia, arquivos, rodador, python)
        instaveis += INSTAVEL.findall(dito)
        if codigo == 0:
            print("".join(f"troca: {linha}\n" for linha in dito.splitlines() if linha.startswith("NÃO MEDIDO ")), end="")
            return True, instaveis
        vermelhos = vermelhos_com_o_erro(dito)
        print(f"troca: {volta} (rc {codigo}):")
        for nome, erro in vermelhos.items():
            print(f"  {nome}: {erro}")
        if not vermelhos:
            print("\n".join(f"  {linha[:300]}" for linha in dito.strip().splitlines()[-8:]))
        instaveis += vermelhos or [f"a base, sem nome de teste (rc {codigo})"]
    return False, []


def md5(raiz: Path, arquivos: list[str]) -> str:
    soma = hashlib.md5()
    for nome in sorted(set(arquivos)):
        soma.update(nome.encode() + (raiz / nome).read_bytes())
    return soma.hexdigest()


def provar(raiz: Path, area: str, rodador: str, python: str, so: int | None) -> int:
    novo = arquivo_da_area(area)
    ficha_do_disco = raiz / MORDIDAS / f"{area}.json"
    if not (raiz / novo).is_file() or not ficha_do_disco.is_file():
        print(f"troca: falta {novo} ou {ficha_do_disco.relative_to(raiz)}")
        return 2
    ficha = json.loads(ficha_do_disco.read_text(encoding="utf-8"))
    mordidas = ficha.get("mordidas", [])
    antigos = antigos_da_area(raiz, area)
    fora = sorted({a for m in mordidas for a in m.get("antigos", [])} - set(antigos))
    fora = [a for a in fora if (raiz / a).is_file()]
    for nome in fora:
        print(f"FORA DA ÁREA {nome}: a ficha o chama de antigo e o mapa o põe noutra área, e ele ficaria na árvore")
    if fora:
        return 1
    alvos = [m["arquivo"] for m in mordidas]
    antes = md5(raiz, alvos)
    ruins = 0
    cobertos: set[str] = set()
    base = os.path.realpath(tempfile.gettempdir())
    copia = Path(tempfile.mkdtemp(prefix="troca-", dir=base if base.startswith("/tmp") else "/tmp"))
    try:
        copiar(raiz, copia, fora=f"{MORDIDAS}/{area}.json")
        verde, instaveis = base_verde(copia, [novo, *antigos], rodador, python)
        if not verde:
            return 1
        for numero, mordida in enumerate(mordidas):
            if so is not None and numero != so:
                continue
            alvo = copia / mordida["arquivo"]
            inteiro = alvo.read_text(encoding="utf-8")
            if mordida["de"] not in inteiro:
                print(f"FALHOU #{numero} {mordida['o_que']}: o trecho não existe mais")
                ruins += 1
                continue
            alvo.write_text(inteiro.replace(mordida["de"], mordida["para"], 1), encoding="utf-8")
            pedidos = [a for a in mordida.get("antigos", []) if (copia / a).is_file()]
            pegaram = rodar(copia, pedidos, rodador, python)[1] if pedidos else set()
            codigo_do_novo = rodar(copia, [novo], rodador, python)[0]
            alvo.write_text(inteiro, encoding="utf-8")
            calados = sorted(set(pedidos) - pegaram)
            if codigo_do_novo == 0 or calados:
                quem = "o arquivo novo passou" if codigo_do_novo == 0 else "antigo que não reprova"
                print(f"FALHOU #{numero} {mordida['o_que']}: {quem} {' '.join(calados)}".rstrip())
                ruins += 1
                continue
            cobertos |= pegaram & set(pedidos)
            print(f"ok     #{numero} {mordida['o_que']}: o novo reprova, {len(pedidos)} antigos reprovam")
    finally:
        shutil.rmtree(copia, ignore_errors=True)
    dispensados = {d["arquivo"] for d in ficha.get("nao_mordem", []) if d.get("porque")}
    descobertos = sorted(set(antigos) - cobertos - dispensados) if so is None else []
    for nome in descobertos:
        print(f"SEM MORDIDA {nome}")
    for nome in sorted(dispensados & set(antigos)):
        print(f"NÃO MORDE (a conferir por quem coordena) {nome}")
    texto_do_novo = (raiz / novo).read_text(encoding="utf-8")
    letras = len(texto_do_novo)
    dobrados = repetidos(texto_do_novo)
    for nome in dobrados:
        print(f"NOME REPETIDO {nome}: o segundo esconde o primeiro e o teste some calado")
    teto = int(ficha.get("teto_de_letras", {}).get("valor", TETO_DE_LETRAS))
    if letras > teto:
        print(f"ACIMA DO TETO {novo}: {letras} letras, teto {teto}")
    for nome in dict.fromkeys(instaveis):
        print(f"instável: {nome} (caiu na base e passou na segunda volta)")
    igual = md5(raiz, alvos) == antes
    print(f"---- {area}: {len(mordidas)} mordidas, {ruins} ruins, {len(descobertos)} antigos sem "
          f"mordida, {letras} letras; o md5 da árvore {'é o mesmo' if igual else 'MUDOU'}")
    return 0 if not (ruins or descobertos or dobrados) and letras <= teto and igual else 1


def queixas_da_ficha(nome: str, ficha: object) -> list[str]:
    if not isinstance(ficha, dict):
        return [f"{nome}: a ficha não é um mapa"]
    queixas: list[str] = []
    for lista, entradas in ficha.items():
        for numero, entrada in enumerate(entradas if isinstance(entradas, list) else [entradas]):
            campos = entrada if isinstance(entrada, dict) else {}
            faltam = [c for c in ("arquivo", "de") if not campos.get(c)] + ["para"] * ("para" not in campos)
            if lista == "mordidas" and faltam:
                queixas.append(f"{nome} {lista} #{numero}: a mordida não traz {', '.join(faltam)}")
            elif lista != "mordidas" and campos.keys() & {"de", "para"}:
                queixas.append(f"{nome} {lista} #{numero}: a mordida está fora da lista `mordidas`, e ninguém a roda")
            elif lista == "nao_mordem" and not campos.get("porque"):
                queixas.append(f"{nome} {lista} #{numero}: a dispensa não diz o `porque`")
    return queixas


def queixas_das_fichas(raiz: Path) -> tuple[int, list[str]]:
    fichas = sorted((raiz / MORDIDAS).glob("*.json"))
    queixas: list[str] = [] if fichas else [f"{MORDIDAS}: nenhuma ficha a ler"]
    for ficha in fichas:
        nome = ficha.relative_to(raiz).as_posix()
        try:
            queixas += queixas_da_ficha(nome, json.loads(ficha.read_text(encoding="utf-8")))
        except (OSError, ValueError) as erro:
            queixas.append(f"{nome}: a ficha não se lê ({type(erro).__name__})")
    return len(fichas), queixas


def ja_na_vaga() -> bool:
    if any(os.environ.get(nome) for nome in ("VEZ_COM_AS_VAGAS", "VEZ_NA_ILHA")):
        return True
    try:
        return re.search(r"/vaga-\d+$", os.readlink("/proc/self/fd/9")) is not None
    except OSError:
        return False


def pedir_a_vaga(raiz: Path) -> None:
    vez = raiz / VEZ
    pedida = os.environ.pop(NA_VAGA, "")
    if vez.is_file() and not pedida and not ja_na_vaga():
        os.environ[NA_VAGA] = "1"
        os.execvp("bash", ["bash", str(vez), sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]])


def main() -> int:
    analise = argparse.ArgumentParser()
    analise.add_argument("gesto", choices=("listar", "provar", "sobras", "fichas"))
    analise.add_argument("area", nargs="?", default="")
    analise.add_argument("--raiz", type=Path, default=Path(__file__).resolve().parents[1])
    analise.add_argument("--rodador", default=RODADOR)
    analise.add_argument("--python", default="")
    analise.add_argument("--so", type=int)
    opcoes = analise.parse_args()
    raiz = opcoes.raiz.resolve()
    if opcoes.gesto == "sobras":
        print("\n".join(sobras(raiz)))
        return 0
    if opcoes.gesto == "fichas":
        lidas, queixas = queixas_das_fichas(raiz)
        print("\n".join([*(f"FICHA ERRADA {q}" for q in queixas), f"fichas: {lidas} lidas, {len(queixas)} erradas"]))
        return 1 if queixas else 0
    if not opcoes.area:
        analise.error("falta a área")
    if opcoes.gesto == "listar":
        print("\n".join(antigos_da_area(raiz, opcoes.area)))
        return 0
    pedir_a_vaga(raiz)
    da_arvore = raiz / ".venv" / "bin" / "python"
    do_ambiente = os.environ.get("HEFESTO_PY", "")
    python = opcoes.python or do_ambiente or (str(da_arvore) if da_arvore.exists() else sys.executable)
    return provar(raiz, opcoes.area, opcoes.rodador, python, opcoes.so)


if __name__ == "__main__":
    sys.exit(main())
