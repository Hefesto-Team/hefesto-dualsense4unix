from __future__ import annotations

import hashlib
import os
import re
import stat
from collections.abc import Sequence
from pathlib import Path

INTEIRAS = ("/home", "/var/lib/hefesto-dualsense4unix", "/etc/polkit-1/rules.d",
            "/var/lib/systemd/linger")
CAMADAS = ("/etc", "/usr", "/usr/lib", "/var", "/opt")


def a_marca(caminho: Path) -> str:
    s = caminho.lstat()
    if stat.S_ISLNK(s.st_mode):
        return f"-> {os.readlink(caminho)}"
    if stat.S_ISCHR(s.st_mode):
        return "apagado"
    if stat.S_ISREG(s.st_mode):
        miolo = hashlib.sha256(caminho.read_bytes()).hexdigest()
        return f"{miolo} {s.st_mode:o} {s.st_uid}:{s.st_gid}"
    return f"{s.st_mode:o} {s.st_uid}:{s.st_gid}"


def da_pasta(raiz: Path, mostra: str) -> dict[str, str]:
    visto = {}
    for pasta, pastas, arquivos in os.walk(raiz):
        aqui = Path(pasta)
        nomes = arquivos + [p for p in pastas if (aqui / p).is_symlink()]
        if not (pastas or arquivos):
            visto[mostra + pasta[len(str(raiz)):] + "/"] = a_marca(aqui)
        for nome in nomes:
            caminho = aqui / nome
            visto[mostra + str(caminho)[len(str(raiz)):]] = a_marca(caminho)
    return visto


def retrato(montagens: str) -> dict[str, str]:
    visto: dict[str, str] = {}
    for linha in montagens.splitlines():
        campos = linha.split()
        if campos[2] == "overlay" and campos[1] in CAMADAS:
            de_cima = re.search(r"upperdir=([^,]+)", campos[3])
            assert de_cima is not None
            visto |= da_pasta(Path(de_cima.group(1)), campos[1])
    for pasta in INTEIRAS:
        visto |= da_pasta(Path(pasta), pasta)
    return visto



def mudou(antes: dict[str, str], agora: dict[str, str], ruido: Sequence[str] = ()) -> list[str]:
    fora = re.compile("|".join(ruido) or r"(?!)")
    return [f"{'-' if agora.get(c, 'apagado') == 'apagado' else '~' if c in antes else '+'} {c}"
            for c in sorted(antes.keys() | agora.keys())
            if antes.get(c) != agora.get(c) and not fora.search(c)]
