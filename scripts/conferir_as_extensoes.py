#!/usr/bin/env python3
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SECOES_MINIMAS: tuple[tuple[str, ...], ...] = (
    ("Instalar",),
    ("Testes", "A suíte", "Provas"),
    ("Licença",),
)
SPDX_DO_TEXTO: tuple[tuple[tuple[str, ...], frozenset[str]], ...] = (
    (("mit license",), frozenset({"MIT"})),
    (("gnu general public license", "version 3"),
     frozenset({"GPL-3.0-only", "GPL-3.0-or-later"})),
)
PRAZO_DA_SONDA_S = 10


def _entrar_no_hefesto(raiz: Path) -> None:
    fonte = str(raiz / "src")
    if (raiz / "src").is_dir() and fonte not in sys.path:
        sys.path.insert(0, fonte)


def versao_do_changelog(texto: str) -> str | None:
    achado = re.search(r"^##\s+\[?v?(\d+(?:\.\d+)+)", texto, re.MULTILINE)
    return achado.group(1) if achado else None


def versao_do_pyproject(texto: str) -> str | None:
    tabela = re.search(r"^\[project\]\s*$(.*?)(?=^\[|\Z)", texto, re.MULTILINE | re.DOTALL)
    if tabela is None:
        return None
    achado = re.search(r'^version\s*=\s*"([^"]+)"', tabela.group(1), re.MULTILINE)
    return achado.group(1) if achado else None


def licencas_do_arquivo(texto: str) -> frozenset[str]:
    cabeca = " ".join(texto[:400].split()).casefold()
    for marcas, ids in SPDX_DO_TEXTO:
        if all(marca in cabeca for marca in marcas):
            return ids
    return frozenset()


def secoes_do_readme(texto: str) -> list[str]:
    return [m.group(1).strip() for m in re.finditer(r"^##\s+(.+?)\s*$", texto, re.MULTILINE)]


def _ler(arquivo: Path) -> str | None:
    try:
        return arquivo.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def conferir_a_versao(pasta: Path, versao: str) -> list[str]:
    achadas = {"hefesto-mod.json": versao}
    changelog = _ler(pasta / "CHANGELOG.md")
    topo = None if changelog is None else versao_do_changelog(changelog)
    if topo is None:
        return ["o CHANGELOG.md não tem versão numerada no topo"]
    achadas["CHANGELOG.md"] = topo
    pyproject = _ler(pasta / "pyproject.toml")
    numero = None if pyproject is None else versao_do_pyproject(pyproject)
    if numero is not None:
        achadas["pyproject.toml"] = numero
    if len(set(achadas.values())) == 1:
        return []
    dizem = ", ".join(f"{arquivo} {numero}" for arquivo, numero in achadas.items())
    return [f"a versão diverge: {dizem}"]


def conferir_a_licenca(pasta: Path, licenca: str) -> list[str]:
    recusas: list[str] = []
    arquivo = _ler(pasta / "LICENSE")
    if arquivo is None:
        recusas.append("falta o arquivo LICENSE")
    elif licenca not in licencas_do_arquivo(arquivo):
        recusas.append(f"o LICENSE não é o da licença {licenca} do manifesto")
    readme = _ler(pasta / "README.md")
    if readme is not None and not re.search(rf"(?<![\w.-]){re.escape(licenca)}(?![\w-])", readme):
        recusas.append(f"o README.md não diz a licença {licenca} do manifesto")
    return recusas


def conferir_o_readme(pasta: Path) -> list[str]:
    readme = _ler(pasta / "README.md")
    if readme is None:
        return ["falta o README.md"]
    titulos = [t.casefold() for t in secoes_do_readme(readme)]
    return [f"o README.md não tem a seção «{nomes[0]}»" for nomes in SECOES_MINIMAS
            if not any(t.startswith(n.casefold()) for t in titulos for n in nomes)]


def caixa_que_abre() -> str | bool:
    bwrap = shutil.which("bwrap")
    if bwrap is None:
        return False
    try:
        aberta = subprocess.run([bwrap, "--ro-bind", "/", "/", "true"], check=False,
                                capture_output=True, timeout=PRAZO_DA_SONDA_S)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return bwrap if aberta.returncode == 0 else False


def conferir_o_leitor(pasta: Path, manifesto: Any, caixa: str | bool) -> list[str]:
    from hefesto_dualsense4unix.integrations import censo_dos_lancadores as censo

    from hefesto_dualsense4unix.mods.instalador import InstalacaoRecusadaError, na_casa

    if manifesto.lancador is None:
        return []
    try:
        lancador = censo.lancador_da_modificacao(manifesto.id, manifesto.lancador, pasta)
    except ValueError:
        return []
    if lancador.leitor is None:
        return []
    with tempfile.TemporaryDirectory(prefix="ce-") as vazia:
        try:
            with na_casa(Path(vazia), na_caixa=bool(caixa)):
                biblioteca = censo.ler_por_processo(lancador.leitor, bwrap=caixa)
        except InstalacaoRecusadaError as recusa:
            return [recusa.frase]
    if biblioteca.estado == censo.LIDO:
        return []
    motivo = "; ".join(biblioteca.erros) or biblioteca.estado
    return [f"o leitor não entrega uma biblioteca que o Hefesto leia: {motivo}"]


def conferir(pasta: Path, caixa: str | bool) -> tuple[str, list[str], list[str]]:
    from hefesto_dualsense4unix.mods.instalador import os_defeitos_da_pasta
    from hefesto_dualsense4unix.mods.manifesto import ManifestoRecusadoError

    try:
        manifesto, defeitos, avisos = os_defeitos_da_pasta(pasta)
    except ManifestoRecusadoError as erro:
        return pasta.name, [erro.frase], []
    recusas = [*defeitos,
               *conferir_a_versao(pasta, manifesto.versao),
               *conferir_a_licenca(pasta, manifesto.licenca),
               *conferir_o_readme(pasta),
               *conferir_o_leitor(pasta, manifesto, caixa)]
    return f"{manifesto.id} {manifesto.versao}", recusas, avisos


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Confere a pasta de cada extensão pela régua do mod validar, mais a versão, "
                    "a licença, o README e o leitor; sai com 1 se alguma recusar.")
    ap.add_argument("pastas", nargs="+", type=Path, help="a pasta de cada extensão")
    ap.add_argument("--hefesto", type=Path, default=Path(__file__).resolve().parents[1],
                    help="a árvore do Hefesto (a deste script, por padrão)")
    ap.add_argument("--sem-caixa", action="store_true", help="roda o leitor sem o bwrap")
    args = ap.parse_args(argv)
    _entrar_no_hefesto(args.hefesto.resolve())
    caixa = False if args.sem_caixa else caixa_que_abre()
    if caixa is False and not args.sem_caixa:
        print("aviso: o bwrap não abre aqui; o leitor roda sem a caixa")
    falhou = False
    for pasta in args.pastas:
        nome, recusas, avisos = conferir(pasta.resolve(), caixa)
        for frase in avisos:
            print(f"aviso {nome}: {frase}")
        if not recusas:
            print(f"ok {nome}")
            continue
        falhou = True
        for frase in recusas:
            print(f"recusa {nome}: {frase}")
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())
