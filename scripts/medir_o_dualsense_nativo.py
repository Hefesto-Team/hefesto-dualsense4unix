#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import re
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path

PROFUNDIDADE = 4
TETO_POR_ARQUIVO = 512 * 1024 * 1024
BLOCO = 4 * 1024 * 1024
FORA = re.compile(
    r"(?i)(^|/)(_commonredist|commonredist|redist|redistributables?|directx|vcredist|"
    r"easyanticheat|battleye|__installer|support|prerequisites?)(/|$)")
INFRA = re.compile(r"(?i)(unins|setup|crashreport|crashhandler|launcher|ueprereq|vc_?redist|"
                   r"dxsetup|dotnet|cefprocess|quicksfv|unitycrashhandler)")


def _utf16(texto: str) -> bytes:
    return texto.encode("utf-16-le")


AGULHAS: dict[str, tuple[bytes, ...]] = {
    "sdk_da_sony": (b"libScePad", _utf16("libScePad")),
    "haptica_por_audio": (b"Wireless Controller", _utf16("Wireless Controller")),
    "nome_dualsense": (b"DualSense", _utf16("DualSense")),
    "gdk": (b"GameInput", _utf16("GameInput")),
}
ORDEM = ("sdk_da_sony", "haptica_por_audio", "nome_dualsense", "gdk")
VEREDITOS = (("sdk_da_sony", "nativo_provavel"), ("haptica_por_audio", "provavel"),
             ("nome_dualsense", "talvez"))


def arquivos(raiz: Path, padrao: str) -> Iterator[Path]:
    for caminho in sorted(raiz.rglob(padrao)):
        relativo = caminho.relative_to(raiz).as_posix()
        if (caminho.is_file() and relativo.count("/") <= PROFUNDIDADE
                and not FORA.search(relativo)):
            yield caminho


def executaveis(raiz: Path) -> list[Path]:
    return [p for p in arquivos(raiz, "*.exe") if not INFRA.search(p.name)]


def achar_agulhas(caminho: Path, agulhas: dict[str, tuple[bytes, ...]]) -> set[str]:
    achadas: set[str] = set()
    sobra = max(len(a) for grupo in agulhas.values() for a in grupo) - 1
    cauda = b""
    lidos = 0
    try:
        with caminho.open("rb") as arquivo:
            while lidos < TETO_POR_ARQUIVO and len(achadas) < len(agulhas):
                bloco = arquivo.read(BLOCO)
                if not bloco:
                    break
                lidos += len(bloco)
                janela = cauda + bloco
                for nome, grupo in agulhas.items():
                    if nome not in achadas and any(a in janela for a in grupo):
                        achadas.add(nome)
                cauda = janela[-sobra:]
    except OSError:
        return set()
    return achadas


def indicios_da_pasta(raiz: Path) -> set[str]:
    indicios: set[str] = set()
    if any(arquivos(raiz, "libScePad*.dll")):
        indicios.add("sdk_da_sony")
    if any(arquivos(raiz, "MicrosoftGame.config")):
        indicios.add("gdk")
    for exe in executaveis(raiz):
        indicios |= achar_agulhas(exe, AGULHAS)
    return indicios


def veredito(indicios: Iterable[str]) -> str:
    achados = set(indicios)
    return next((v for indicio, v in VEREDITOS if indicio in achados), "sem_indicio")


def raizes_da_steam(lar: Path) -> list[Path]:
    candidatas = (lar / ".steam/steam", lar / ".local/share/Steam",
                  lar / ".var/app/com.valvesoftware.Steam/.local/share/Steam")
    vistas: dict[Path, None] = {}
    for raiz in candidatas:
        if (raiz / "steamapps").is_dir():
            vistas.setdefault(raiz.resolve(), None)
    return list(vistas)


def bibliotecas(raizes: Iterable[Path]) -> list[Path]:
    achadas: dict[Path, None] = {}
    for raiz in raizes:
        achadas.setdefault(raiz, None)
        vdf = raiz / "steamapps" / "libraryfolders.vdf"
        if vdf.is_file():
            for caminho in re.findall(r'"path"\s+"((?:\\.|[^"\\])*)"',
                                      vdf.read_text(encoding="utf-8", errors="replace")):
                achadas.setdefault(Path(caminho.replace("\\\\", "\\")), None)
    return [b for b in achadas if (b / "steamapps").is_dir()]


def jogos(bibliotecas_: Iterable[Path]) -> Iterator[tuple[str, str, Path]]:
    for biblioteca in bibliotecas_:
        for manifesto in sorted((biblioteca / "steamapps").glob("appmanifest_*.acf")):
            texto = manifesto.read_text(encoding="utf-8", errors="replace")
            campos = dict(re.findall(r'"(appid|name|installdir)"\s+"((?:\\.|[^"\\])*)"', texto))
            pasta = biblioteca / "steamapps" / "common" / campos.get("installdir", "")
            if campos.get("appid") and campos.get("installdir") and pasta.is_dir():
                yield campos["appid"], campos.get("name", "?"), pasta


def principal(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Que jogo instalado na Steam dá sinal de usar o DualSense por inteiro.")
    parser.add_argument("--lar", type=Path, default=Path.home())
    parser.add_argument("--appid")
    parser.add_argument("--csv", action="store_true")
    args = parser.parse_args(argv)
    saida = csv.writer(sys.stdout) if args.csv else None
    if saida:
        saida.writerow(["appid", "nome", "veredito", "indicios"])
    for appid, nome, pasta in jogos(bibliotecas(raizes_da_steam(args.lar))):
        if args.appid and appid != args.appid:
            continue
        indicios = indicios_da_pasta(pasta)
        lista = " ".join(i for i in ORDEM if i in indicios)
        if saida:
            saida.writerow([appid, nome, veredito(indicios), lista])
        else:
            print(f"{appid:>10}  {veredito(indicios):<15}  {lista or '-':<40}  {nome}")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
