#!/usr/bin/env python3
"""O pulo da suíte tem censo: cada razão de pular está em `docs/data/pulos-esperados.csv`.

Dois modos, o mesmo censo (colunas `teste`, `razão`, `ambiente`):

- sem argumento, confere a árvore: toda razão literal de `pytest.skip`, `skipif`, `skip` e
  `importorskip` em `tests/` casa uma linha, e toda linha tem arquivo e ambiente conhecidos;
- `--corrida ARQUIVO`, confere uma corrida: cada linha `SKIPPED [n] arquivo:linha: razão` do `-rs`
  casa uma linha do censo, e o ambiente que a linha cita (a falta que justifica o pulo) existe de
  fato nesta máquina. Pulo por falta de tela, de GTK, de Chrome ou por ser root numa máquina que
  tem a tela, o GTK, o Chrome ou não é root reprova: a sonda não esconde falha.

`teste` é um glob do caminho do arquivo e `razão` é uma regex procurada no texto do pulo; a primeira linha
que casa é a dona do pulo, e por isso as genéricas vêm por último.
"""

from __future__ import annotations

import argparse
import ast
import csv
import fnmatch
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
CENSO = RAIZ / "docs" / "data" / "pulos-esperados.csv"
CAMPOS = ("teste", "razão", "ambiente")

_PULO = re.compile(r"^SKIPPED \[(\d+)\] (\S+?):(\d+): (.*)$")
_CHROMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")


@lru_cache(maxsize=1)
def _gi_real() -> bool:
    codigo = "import gi; gi.require_version('Gtk', '3.0'); from gi.repository import Gtk"
    saida = subprocess.run([sys.executable, "-c", codigo], capture_output=True, timeout=60)
    return saida.returncode == 0


def _ha_chrome() -> bool:
    return Path("/usr/bin/google-chrome").exists() or any(shutil.which(n) for n in _CHROMES)


def _ha_uv() -> bool:
    """A regra do `tests/unit/o_uv_da_suite.py`: o pacote neste interpretador, ou o `uv` do PATH."""
    return importlib.util.find_spec("uv") is not None or shutil.which("uv") is not None


def sem_novos_privilegios(status: Path = Path("/proc/self/status")) -> bool:
    """A regra do `exigir_caixa_com_rede` do `tests/conftest.py`: o `NoNewPrivs: 1` deste processo."""
    try:
        linhas = status.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    return any(linha.split()[1:2] == ["1"] for linha in linhas if linha.startswith("NoNewPrivs:"))


JUSTIFICA: dict[str, Callable[[], bool]] = {
    "sem-uv": lambda: not _ha_uv(),
    "sem-novos-privilegios": sem_novos_privilegios,
    "sem-tela": lambda: not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")),
    "sem-xvfb-run": lambda: shutil.which("xvfb-run") is None,
    "sem-xvfb": lambda: shutil.which("Xvfb") is None,
    "sem-gi": lambda: not _gi_real(),
    "sem-chrome-do-sistema": lambda: not _ha_chrome(),
    "como-root": lambda: os.geteuid() == 0,
    "sem-node": lambda: shutil.which("node") is None,
    "sem-git": lambda: shutil.which("git") is None,
}

PROIBIDO = "proibido"

SEM_SONDA = frozenset(
    {
        PROIBIDO,
        "sem-playwright",
        "sem-ferramenta",
        "sem-modulo-python",
        "sem-privilegio-do-kernel",
        "sem-aparelho",
        "insumo-fora-do-git",
        "arvore-sem-o-arquivo",
        "desenho-em-trabalho",
        "opt-in",
        "ambiente-de-mentira",
        "herda-o-pulo",
    }
)


def ambientes_conhecidos() -> frozenset[str]:
    return frozenset(JUSTIFICA) | SEM_SONDA


class Linha:
    def __init__(self, teste: str, razao: str, ambiente: str, numero: int) -> None:
        self.teste, self.ambiente, self.numero = teste, ambiente, numero
        self.razao = re.compile(razao)
        self.texto = razao

    def casa(self, arquivo: str, texto: str) -> bool:
        return fnmatch.fnmatch(arquivo, self.teste) and bool(self.razao.search(texto))


def ler_o_censo(caminho: Path = CENSO) -> tuple[list[Linha], list[str]]:
    erros: list[str] = []
    linhas: list[Linha] = []
    with caminho.open(encoding="utf-8", newline="") as f:
        leitor = csv.reader(f)
        cabecalho = next(leitor, [])
        if tuple(cabecalho) != CAMPOS:
            return [], [f"{caminho.name}: o cabeçalho tem de ser {','.join(CAMPOS)}"]
        for numero, campos in enumerate(leitor, start=2):
            if len(campos) != 3 or not all(c.strip() for c in campos):
                erros.append(f"{caminho.name}:{numero}: três campos, nenhum vazio")
                continue
            try:
                linhas.append(Linha(campos[0], campos[1], campos[2], numero))
            except re.error as erro:
                erros.append(f"{caminho.name}:{numero}: regex inválida ({erro})")
    return linhas, erros


def _constantes(arvore: ast.Module) -> dict[str, str]:
    vistas: dict[str, int] = {}
    achadas: dict[str, str] = {}
    for no in arvore.body:
        if (
            isinstance(no, ast.Assign)
            and len(no.targets) == 1
            and isinstance(no.targets[0], ast.Name)
        ):
            nome = no.targets[0].id
            vistas[nome] = vistas.get(nome, 0) + 1
            texto = _texto(no.value, {})
            if texto is not None:
                achadas[nome] = texto
    return {n: t for n, t in achadas.items() if vistas[n] == 1}


def _texto(no: ast.AST | None, nomes: dict[str, str]) -> str | None:
    if isinstance(no, ast.Constant) and isinstance(no.value, str):
        return no.value
    if isinstance(no, ast.JoinedStr):
        partes = []
        for v in no.values:
            partes.append(v.value if isinstance(v, ast.Constant) else "{}")
        return "".join(str(p) for p in partes)
    if isinstance(no, ast.BinOp) and isinstance(no.op, ast.Add):
        esq, dir_ = _texto(no.left, nomes), _texto(no.right, nomes)
        return None if esq is None or dir_ is None else esq + dir_
    if isinstance(no, ast.Name):
        return nomes.get(no.id)
    return None


def _razao_do_marcador(chamada: ast.Call, nomes: dict[str, str]) -> str | None:
    for k in chamada.keywords:
        if k.arg == "reason":
            return _texto(k.value, nomes)
    return None


def pulos_do_fonte(fonte: str) -> tuple[list[tuple[int, str]], int]:
    """As razões literais de pulo de um arquivo, `(linha, texto)`, e quantas não são literais."""
    arvore = ast.parse(fonte)
    nomes = _constantes(arvore)
    achados: list[tuple[int, str]] = []
    dinamicas = 0
    for no in ast.walk(arvore):
        if not isinstance(no, ast.Call):
            continue
        nome = ast.unparse(no.func)
        if nome == "pytest.skip":
            alvo = no.args[0] if no.args else None
            texto = _texto(alvo, nomes) if alvo is not None else _razao_do_marcador(no, nomes)
        elif nome in ("pytest.mark.skipif", "pytest.mark.skip"):
            texto = _razao_do_marcador(no, nomes)
        elif nome == "pytest.importorskip":
            modulo = _texto(no.args[0], nomes) if no.args else None
            texto = None if modulo is None else f"could not import '{modulo}'"
        else:
            continue
        if texto is None:
            dinamicas += 1
        else:
            achados.append((no.lineno, texto))
    return achados, dinamicas


def conferir_a_arvore(raiz: Path, linhas: list[Linha]) -> tuple[list[str], int, int]:
    faltas: list[str] = []
    total = dinamicas = 0
    for arquivo in sorted((raiz / "tests").rglob("*.py")):
        rel = arquivo.relative_to(raiz).as_posix()
        try:
            achados, dinamica = pulos_do_fonte(arquivo.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        dinamicas += dinamica
        for numero, texto in achados:
            total += 1
            dona = next((linha for linha in linhas if linha.casa(rel, texto)), None)
            if dona is None:
                faltas.append(f"{rel}:{numero}: pulo fora do censo: «{texto[:100]}»")
            elif dona.ambiente == PROIBIDO:
                faltas.append(f"{rel}:{numero}: pulo proibido pelo censo: «{texto[:100]}»")
    return faltas, total, dinamicas


def linhas_do_censo_sem_arquivo(raiz: Path, linhas: list[Linha]) -> list[str]:
    arquivos = [p.relative_to(raiz).as_posix() for p in (raiz / "tests").rglob("*.py")]
    desconhecidas = ambientes_conhecidos()
    erros = []
    for linha in linhas:
        if linha.ambiente not in desconhecidas:
            erros.append(f"{CENSO.name}:{linha.numero}: ambiente «{linha.ambiente}» não existe")
        if not any(fnmatch.fnmatch(a, linha.teste) for a in arquivos):
            erros.append(f"{CENSO.name}:{linha.numero}: nenhum arquivo casa «{linha.teste}»")
    return erros


def conferir_a_corrida(texto: str, linhas: list[Linha]) -> tuple[list[str], int]:
    faltas: list[str] = []
    total = 0
    for bruta in texto.splitlines():
        achou = _PULO.match(bruta.strip())
        if not achou:
            continue
        quantos, arquivo, _numero, razao = int(achou[1]), achou[2], achou[3], achou[4]
        total += quantos
        dona = next((linha for linha in linhas if linha.casa(arquivo, razao)), None)
        if dona is None:
            faltas.append(f"{arquivo}: pulo fora do censo ({quantos}x): «{razao[:120]}»")
        elif dona.ambiente == PROIBIDO:
            faltas.append(f"{arquivo}: pulo proibido pelo censo ({quantos}x): «{razao[:120]}»")
        elif dona.ambiente in JUSTIFICA and not JUSTIFICA[dona.ambiente]():
            faltas.append(
                f"{arquivo}: pulou por «{dona.ambiente}» e esta máquina não tem essa falta"
                f" ({quantos}x): «{razao[:120]}»"
            )
    return faltas, total


def main(argv: list[str] | None = None) -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--corrida", type=Path, help="arquivo com a saída do `pytest -rs`")
    analisador.add_argument("--raiz", type=Path, default=RAIZ)
    args = analisador.parse_args(argv)
    censo = args.raiz / "docs" / "data" / "pulos-esperados.csv"
    linhas, erros = ler_o_censo(censo)
    if args.corrida is not None:
        faltas, total = conferir_a_corrida(
            args.corrida.read_text(encoding="utf-8", errors="replace"), linhas
        )
        resumo = f"{total} pulo(s) lido(s) na corrida"
    else:
        faltas, total, dinamicas = conferir_a_arvore(args.raiz, linhas)
        faltas = erros + linhas_do_censo_sem_arquivo(args.raiz, linhas) + faltas
        erros = []
        resumo = f"{total} razão(ões) de pulo em tests/, {dinamicas} só conferida(s) na corrida"
    faltas = erros + faltas
    if faltas:
        print(f"pulos-esperados: {len(faltas)} problema(s)")
        for f in faltas:
            print(f"  {f}")
        print(
            "  O censo é docs/data/pulos-esperados.csv: linha nova diz o teste, a razão e a falta que a justifica."
        )
        return 1
    print(f"pulos-esperados: {resumo}, todos no censo ({len(linhas)} linhas)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
