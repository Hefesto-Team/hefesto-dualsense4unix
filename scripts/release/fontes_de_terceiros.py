#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import json
import re
import shutil
import sys
from email.parser import HeaderParser
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
TERCEIROS = RAIZ / "packaging" / "terceiros"
NOME = "FONTES-DE-TERCEIROS.txt"
DOC = "usr/share/doc/hefesto-dualsense4unix"
CABECALHO = """Onde está o fonte de cada peça de terceiros que viaja nos pacotes do Hefesto.
O fonte do Hefesto e dos módulos de kernel está no .tar.gz de cada versão, em
https://github.com/Hefesto-Team/hefesto-dualsense4unix/releases
"""
PECA_DO_FLATPAK = re.compile(
    r"^  - name: (?P<nome>\S+)$(?:(?!^  - name:).)*?url: (?P<url>\S+)\n\s+sha256: (?P<sha>[0-9a-f]{64})", re.M | re.S)
VERSAO_NA_URL = re.compile(r"v?(\d+(?:\.\d+)+)\.tar")


def bloco(nome: str, versao: str, licenca: str, fonte: str, sha256: str = "", texto: str = "") -> str:
    linhas = [f"{nome} {versao}", f"  licença: {licenca}", f"  fonte: {fonte}"]
    linhas += [f"  sha256 do fonte: {sha256}"] if sha256 else []
    linhas += [f"  texto da licença: {texto}"] if texto else []
    return "\n".join(linhas)


def _licenca_de(meta) -> str:
    if meta.get("License-Expression"):
        return meta["License-Expression"]
    curta = (meta.get("License") or "").strip().splitlines()
    if curta and len(curta) == 1 and curta[0] != "UNKNOWN":
        return curta[0]
    selos = [c.rsplit(" :: ", 1)[-1] for c in meta.get_all("Classifier", []) if c.startswith("License ::")]
    return ", ".join(selos) or "no texto que acompanha o pacote"


def blocos_do_python(site: Path) -> list[str]:
    blocos, sem_texto = [], []
    for info in sorted(site.glob("*.dist-info"), key=lambda p: p.name.lower()):
        meta = HeaderParser().parsestr((info / "METADATA").read_text(encoding="utf-8"))
        nome, versao = meta["Name"], meta["Version"]
        if nome.lower().replace("_", "-") == "hefesto-dualsense4unix":
            continue
        textos = sorted(p.relative_to(site).as_posix() for p in info.rglob("*")
                        if p.is_file() and re.match(r"(licen[cs]e|copying)", p.name, re.I))
        if not textos:
            sem_texto.append(nome)
            continue
        blocos.append(bloco(nome, versao, _licenca_de(meta), f"https://pypi.org/project/{nome}/{versao}/#files",
                            texto=textos[0]))
    if sem_texto or not blocos:
        raise SystemExit(f"fontes_de_terceiros: sem o texto da licença em {site}: {', '.join(sem_texto) or 'pacote algum'}")
    return blocos


def _importa_no_topo(arq: Path, fora: set[str]) -> set[str]:
    nomes: set[str] = set()
    for no in ast.parse(arq.read_bytes()).body:
        if isinstance(no, ast.Import):
            nomes |= {a.name.split(".")[0] for a in no.names}
        elif isinstance(no, ast.ImportFrom) and no.module and not no.level:
            nomes.add(no.module.split(".")[0])
    return nomes & fora


def enxugar_o_appimage(appdir: Path, pecas: dict) -> Path:
    lib = next(appdir.glob("opt/python*/lib/python*"))
    fora = {m.lstrip("_") for m in pecas["modulos_fora"]} | {Path(p).stem for p in pecas["pastas_fora"]}
    usam = {str(a.relative_to(lib)): n for a in (lib / "site-packages").rglob("*.py")
            if "tests" not in a.parts and (n := _importa_no_topo(a, fora))}
    if usam:
        raise SystemExit(f"fontes_de_terceiros: o pacote usa o que sairia do AppImage: {usam}")
    for modulo in pecas["modulos_fora"]:
        for so in (lib / "lib-dynload").glob(f"{modulo}.cpython-*.so"):
            so.unlink()
    for nome in pecas["pastas_fora"]:
        alvo = lib / nome
        if alvo.is_dir():
            shutil.rmtree(alvo)
        else:
            alvo.unlink(missing_ok=True)
    shutil.rmtree(appdir / "usr/share/tcltk", ignore_errors=True)
    ficam = {a for b in pecas["bibliotecas"] for a in b["arquivos"]}
    saem = set(pecas["bibliotecas_fora"])
    for so in sorted((appdir / "usr/lib").glob("*.so*")):
        if so.name in saem:
            so.unlink()
        elif so.name not in ficam:
            raise SystemExit(f"fontes_de_terceiros: {so.name} não está em packaging/terceiros/pecas.json")
    faltam = ficam - {p.name for p in (appdir / "usr/lib").iterdir()}
    if faltam:
        raise SystemExit(f"fontes_de_terceiros: o AppImage não leva mais {sorted(faltam)}")
    return lib / "site-packages"


def escrever(saida: Path, blocos: list[str]) -> None:
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(CABECALHO + "\n" + "\n\n".join(blocos) + "\n", encoding="utf-8")


def cmd_appimage(a: argparse.Namespace) -> None:
    pecas = json.loads((TERCEIROS / "pecas.json").read_text(encoding="utf-8"))["appimage"]
    site = enxugar_o_appimage(a.appdir, pecas)
    doc, blocos = a.appdir / DOC, []
    (doc / "licencas").mkdir(parents=True, exist_ok=True)
    for b in pecas["bibliotecas"]:
        if b.get("texto"):
            origem = next(p for p in (TERCEIROS / "licencas" / b["texto"], RAIZ / "LICENSES" / b["texto"]) if p.is_file())
            shutil.copyfile(origem, doc / "licencas" / b["texto"])
        blocos.append(bloco(b["nome"], b["versao"], b["licenca"], b["fonte"], b.get("sha256", ""),
                            f"licencas/{b['texto']}" if b.get("texto") else ""))
    escrever(doc / NOME, blocos + blocos_do_python(site))


def cmd_python(a: argparse.Namespace) -> None:
    escrever(a.saida, blocos_do_python(a.site))


def cmd_flatpak(a: argparse.Namespace) -> None:
    licencas = json.loads((TERCEIROS / "pecas.json").read_text(encoding="utf-8"))["flatpak"]
    blocos = [bloco(m["nome"], VERSAO_NA_URL.search(m["url"])[1], licencas[m["nome"]], m["url"], m["sha"],
                    f"/app/share/licenses/{m['nome']}")
              for m in PECA_DO_FLATPAK.finditer(a.manifesto.read_text(encoding="utf-8"))]
    if len(blocos) != len(licencas):
        raise SystemExit("fontes_de_terceiros: o manifesto e o packaging/terceiros/pecas.json não falam das mesmas peças")
    escrever(a.saida, blocos + blocos_do_python(a.site))


def cmd_juntar(a: argparse.Namespace) -> None:
    onde: dict[str, list[str]] = {}
    for lista in sorted(a.pasta.glob("*.txt")):
        for b in lista.read_text(encoding="utf-8").removeprefix(CABECALHO).strip().split("\n\n"):
            onde.setdefault(re.sub(r"\n  texto da licença: .*", "", b), []).append(lista.stem)
    if not onde:
        raise SystemExit(f"fontes_de_terceiros: nenhuma lista em {a.pasta}")
    escrever(a.saida, [f"{b}\n  vai em: {', '.join(p)}" for b, p in sorted(onde.items(), key=lambda i: i[0].lower())])


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(required=True)
    for nome, feito, argumentos in (("appimage", cmd_appimage, ["appdir"]), ("python", cmd_python, ["site", "saida"]),
                                    ("flatpak", cmd_flatpak, ["manifesto", "site", "saida"]),
                                    ("juntar", cmd_juntar, ["pasta", "saida"])):
        p = sub.add_parser(nome)
        p.set_defaults(feito=feito)
        for arg in argumentos:
            p.add_argument(arg, type=Path)
    a = ap.parse_args()
    a.feito(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
