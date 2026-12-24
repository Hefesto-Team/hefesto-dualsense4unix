#!/usr/bin/env python3
from __future__ import annotations

import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
MODULO = re.compile(r"^  - assets/dkms/(?P<nome>[\w-]+)/ +(?P<licenca>GPL.+)$", re.M)
SPDX = re.compile(r"GPL-\d\.\d(?:-or-later)?|BSD-3-Clause")
NOME_CURTO = {"GPL-3.0-or-later": "GPL-3+", "GPL-2.0-or-later": "GPL-2+", "GPL-2.0": "GPL-2", "BSD-3-Clause": "BSD-3-clause"}
TITULAR = re.compile(r"copyright\s*\(c\)\s*(.+)", re.I)
NO_SISTEMA = "O texto completo da {} está em /usr/share/common-licenses/{} nos sistemas Debian."
TEXTOS = {"GPL-3+": NO_SISTEMA.format("GPL-3.0", "GPL-3"), "GPL-2+": NO_SISTEMA.format("GPL-2.0", "GPL-2"),
          "GPL-2": NO_SISTEMA.format("GPL-2.0", "GPL-2")}


def recuar(texto: str) -> str:
    return "\n".join(f" {ln.rstrip()}" if ln.strip() else " ." for ln in texto.strip("\n").splitlines())


def titulares(pasta: Path) -> list[str]:
    achados = {re.sub(r"\s*<[^>]*>|\s*\*/", "", m).strip() for fonte in sorted(pasta.rglob("*.[ch]"))
               for m in TITULAR.findall(fonte.read_text(encoding="utf-8"))}
    return sorted(achados) or ["os autores do driver no Linux, nomeados no cabeçalho de cada arquivo"]


def copyright_do(raiz: Path) -> str:
    notice = (raiz / "NOTICE").read_text(encoding="utf-8")
    dono = re.search(r"^ *Copyright \(C\) (.+)$", notice, re.M)
    modulos = {m["nome"]: SPDX.findall(m["licenca"]) for m in MODULO.finditer(notice)}
    na_arvore = {p.name for p in (raiz / "assets/dkms").iterdir() if p.is_dir()}
    if dono is None or set(modulos) != na_arvore:
        raise SystemExit(f"copyright_do_pacote: o NOTICE não diz a licença de {sorted(na_arvore ^ set(modulos))}")
    partes = ["Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/\n"
              "Upstream-Name: Hefesto - DualSense4Unix\n"
              "Source: https://github.com/Hefesto-Team/hefesto-dualsense4unix\n"
              f"Comment:\n{recuar(notice)}",
              f"Files: *\nCopyright: {dono[1]}\nLicense: GPL-3+"]
    usadas = {"GPL-3+"}
    for nome, licencas in modulos.items():
        curtas = [NOME_CURTO[x] for x in licencas]
        usadas |= set(curtas)
        junta = " or " if "BSD-3-clause" in curtas else " and "
        partes.append(f"Files: */dkms/{nome}/*\nCopyright: " + "\n           ".join(titulares(raiz / "assets/dkms" / nome))
                      + f"\nLicense: {junta.join(curtas)}")
    textos = {**TEXTOS, "BSD-3-clause": (raiz / "LICENSES/BSD-3-Clause.txt").read_text(encoding="utf-8")}
    partes += [f"License: {n}\n{recuar(textos[n])}" for n in sorted(usadas)]
    return "\n\n".join(partes) + "\n"


if __name__ == "__main__":
    saida = Path(sys.argv[1])
    saida.parent.mkdir(parents=True, exist_ok=True)
    saida.write_text(copyright_do(RAIZ), encoding="utf-8")
