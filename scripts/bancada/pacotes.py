from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name, parse_wheel_filename

AQUI = Path(__file__).resolve().parent
LISTA = AQUI / "pacotes.txt"
TRAVAS = AQUI.parents[1] / "travas-python.txt"
SO_EM_FONTE = frozenset({"evdev", "python-uinput"})
PLATAFORMAS = ("any", "x86_64")
PYTHONS = ("py2", "py3", "cp312", "cp313", "cp314")
NA_MAQUINA = {"sys_platform": "linux", "extra": "", "python_version": "3.12", "python_full_version": "3.12.0"}


def fixados(texto: str) -> dict[str, str]:
    linhas = [li.split(" --hash=")[0].strip(" \\") for li in texto.splitlines() if li.strip() and li[0] not in " #-"]
    pedidos = [Requirement(li) for li in linhas]
    vale = [p for p in pedidos if p.marker is None or p.marker.evaluate(NA_MAQUINA)]
    return {canonicalize_name(p.name): str(p.specifier).removeprefix("==") for p in vale}


def rodas(nome: str, versao: str) -> list[str]:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{nome}/{versao}/json", timeout=30) as resposta:
        arquivos = json.load(resposta)["urls"]
    servem = []
    for arquivo in arquivos:
        if arquivo["packagetype"] != "bdist_wheel":
            continue
        marcas = parse_wheel_filename(arquivo["filename"])[3]
        if any(m.platform.endswith(PLATAFORMAS) and "musl" not in m.platform and "macos" not in m.platform
               and m.interpreter in PYTHONS and not m.abi.endswith("t") for m in marcas):
            servem.append(arquivo["digests"]["sha256"])
    if not servem:
        raise RuntimeError(f"{nome} {versao} não tem roda pronta: ele só entra construído dentro da máquina virtual")
    return sorted(servem)


def main() -> int:
    antes = fixados(LISTA.read_text(encoding="utf-8"))
    quais = {**antes, **fixados(TRAVAS.read_text(encoding="utf-8"))}
    linhas = [" \\\n".join([f"{nome}=={versao}", *(f"    --hash=sha256:{h}" for h in rodas(nome, versao))])
              for nome, versao in sorted(quais.items()) if nome not in SO_EM_FONTE]
    LISTA.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
