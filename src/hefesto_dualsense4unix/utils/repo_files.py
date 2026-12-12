from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from pathlib import Path

from hefesto_dualsense4unix.utils import xdg_paths

NOME_NO_SHARE = "hefesto-dualsense4unix"
ESCOLHAS_DO_INSTALL = "install-escolhas"
FLAGS_SEM_A_REGRA_DO_SUDO = ("--sem-sudo-sem-senha", "--no-udev")


def bases_de_instalacao() -> tuple[Path, ...]:
    candidatas = (
        Path(__file__).resolve().parents[3],
        Path(sys.prefix) / "share" / NOME_NO_SHARE,
        Path("/app/share") / NOME_NO_SHARE,
        xdg_paths.data_dir(),
        Path("/usr/share") / NOME_NO_SHARE,
        Path("/usr/local/share") / NOME_NO_SHARE,
    )
    vistas: set[str] = set()
    ordenadas: list[Path] = []
    for base in candidatas:
        chave = str(base)
        if chave in vistas:
            continue
        vistas.add(chave)
        ordenadas.append(base)
    return tuple(ordenadas)


def encontrar_arquivo_do_repo(
    relpath: str, bases: Sequence[Path] | None = None
) -> Path | None:
    for base in bases if bases is not None else bases_de_instalacao():
        candidato = base / relpath
        if candidato.is_file():
            return candidato
    return None


def ler_arquivo_do_repo(relpath: str, bases: Sequence[Path] | None = None) -> str | None:
    achado = encontrar_arquivo_do_repo(relpath, bases)
    return achado.read_text(encoding="utf-8") if achado is not None else None


PASTAS_DOS_GLIFOS = ("assets/glyphs", "glyphs")


def encontrar_glifo(arquivo: str, bases: Sequence[Path] | None = None) -> Path | None:
    for pasta in PASTAS_DOS_GLIFOS:
        achado = encontrar_arquivo_do_repo(f"{pasta}/{arquivo}", bases)
        if achado is not None:
            return achado
    return None


FRASE_DE_ATUALIZAR: dict[bool, str] = {
    True: "rode ./install.sh para atualizar o Hefesto",
    False: "atualize o Hefesto pelo mesmo caminho por onde você o instalou",
}


def esta_instalacao_e_um_checkout(bases: Sequence[Path] | None = None) -> bool:
    lista = bases if bases is not None else bases_de_instalacao()
    return (lista[0] / "install.sh").is_file()


def como_atualizar_esta_instalacao(e_checkout: bool | None = None) -> str:
    if e_checkout is None:
        e_checkout = esta_instalacao_e_um_checkout()
    return FRASE_DE_ATUALIZAR[bool(e_checkout)]


def flag_que_dispensou_a_regra_do_sudo() -> str:
    try:
        escolhidas = (xdg_paths.state_dir() / ESCOLHAS_DO_INSTALL).read_text(
            encoding="utf-8").split()
    except (OSError, ValueError):
        return ""
    return next((flag for flag in FLAGS_SEM_A_REGRA_DO_SUDO if flag in escolhidas), "")


def conselho_de_quem_recusou_o_sudo(de_sempre: str, o_que_fica_de_fora: str) -> str:
    flag = flag_que_dispensou_a_regra_do_sudo()
    if not flag:
        return de_sempre
    return (f"o install foi feito com {flag}: para autorizar, rode-o de novo sem essa opção; "
            f"até lá, {o_que_fica_de_fora}")


FORMA_CLONE, FORMA_DEB, FORMA_FLATPAK, FORMA_APPIMAGE, FORMA_OUTRA = (
    "clone", "deb", "flatpak", "appimage", "outra")
MARCA_DO_FLATPAK = Path("/.flatpak-info")
PREFIXO_DO_DEB = Path("/opt") / NOME_NO_SHARE

GESTO_DE_SUBIR: dict[str, str] = {
    FORMA_DEB: "Abra o .deb novo no instalador do sistema",
    FORMA_FLATPAK: "Baixe o .flatpak novo na página da versão",
    FORMA_APPIMAGE: "Baixe o AppImage novo na página da versão",
    FORMA_OUTRA: "Atualize o Hefesto pelo mesmo caminho por onde você o instalou",
}


def forma_da_instalacao(raiz: Path | None = None) -> str:
    base = raiz if raiz is not None else bases_de_instalacao()[0]
    if (base / ".git").exists():
        return FORMA_CLONE
    if MARCA_DO_FLATPAK.is_file() or os.environ.get("FLATPAK_ID"):
        return FORMA_FLATPAK
    if os.environ.get("APPIMAGE"):
        return FORMA_APPIMAGE
    if Path(sys.prefix).is_relative_to(PREFIXO_DO_DEB):
        return FORMA_DEB
    return FORMA_OUTRA


def gesto_de_subir_a_versao_nova(forma: str | None = None) -> str:
    return GESTO_DE_SUBIR.get(forma if forma is not None else forma_da_instalacao(), "")


__all__ = [
    "FORMA_CLONE",
    "FRASE_DE_ATUALIZAR",
    "GESTO_DE_SUBIR",
    "NOME_NO_SHARE",
    "PASTAS_DOS_GLIFOS",
    "bases_de_instalacao",
    "como_atualizar_esta_instalacao",
    "conselho_de_quem_recusou_o_sudo",
    "encontrar_arquivo_do_repo",
    "encontrar_glifo",
    "esta_instalacao_e_um_checkout",
    "flag_que_dispensou_a_regra_do_sudo",
    "forma_da_instalacao",
    "gesto_de_subir_a_versao_nova",
    "ler_arquivo_do_repo",
]
