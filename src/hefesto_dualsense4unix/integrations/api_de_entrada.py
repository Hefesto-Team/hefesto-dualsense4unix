from __future__ import annotations

import mmap
import os
import struct
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import BinaryIO

try:
    from .logger_do_avulso import get_logger
except ImportError:  # pragma: no cover
    from logger_do_avulso import get_logger  # type: ignore[no-redef]

logger = get_logger(__name__)

_TETO_IMPORTS = 1024
_TETO_AO_LADO = 4096

_TAM_CABECALHO = 0x400


class Familia(str, Enum):
    SDL = "sdl"
    XINPUT = "xinput"
    DINPUT = "dinput"
    RAWINPUT = "rawinput"
    DUALSHOCK = "dualshock"
    SONY_SDK = "sony_sdk"
    STEAM_INPUT_DS = "steam_input_ds"
    HAPTICA_POR_AUDIO = "haptica_por_audio"


def _ascii_e_utf16(*textos: str) -> tuple[bytes, ...]:
    return tuple(c for texto in textos for c in (texto.encode(), texto.encode("utf-16-le")))


_PREFIXO_DO_SDK_DA_SONY = "libscepad"

AGULHAS: dict[Familia, tuple[bytes, ...]] = {
    Familia.SDL: (b"SDL2.dll", b"SDL3.dll", b"libSDL2-2.0.so", b"libSDL3.so"),
    Familia.XINPUT: (b"xinput1_", b"XINPUT1_", b"XInput1_", b"Xinput1_"),
    Familia.DINPUT: (b"dinput8.dll", b"DINPUT8.dll"),
    Familia.RAWINPUT: (b"RegisterRawInputDevices",),
    Familia.DUALSHOCK: (b"WinDualShock", b"DualShock"),
    Familia.SONY_SDK: _ascii_e_utf16("libScePad", "LIBSCEPAD", _PREFIXO_DO_SDK_DA_SONY),
    Familia.STEAM_INPUT_DS: (b"SetDualSenseTriggerEffect",),
    Familia.HAPTICA_POR_AUDIO: _ascii_e_utf16("Wireless Controller"),
}

RECURSOS_DO_DUALSENSE = frozenset(
    {Familia.SONY_SDK, Familia.STEAM_INPUT_DS, Familia.HAPTICA_POR_AUDIO})


class Veredito(str, Enum):
    USA_RECURSOS_DO_DUALSENSE = "usa_recursos_do_dualsense"
    ENTENDE_DUALSENSE = "entende_dualsense"
    INDECISO = "indeciso"
    SEM_EVIDENCIA = "sem_evidencia"


@dataclass(frozen=True)
class Evidencia:
    executavel: Path | None
    imports: tuple[str, ...] = ()
    familias: frozenset[Familia] = field(default_factory=frozenset)
    carrega_xinput_dinamicamente: bool = False

    @property
    def veredito(self) -> Veredito:
        if not self.executavel or not self.familias:
            return Veredito.SEM_EVIDENCIA
        if self.familias & RECURSOS_DO_DUALSENSE:
            return Veredito.USA_RECURSOS_DO_DUALSENSE
        if Familia.SDL in self.familias or Familia.DUALSHOCK in self.familias:
            return Veredito.ENTENDE_DUALSENSE
        if Familia.XINPUT in self.familias:
            return Veredito.INDECISO
        return Veredito.SEM_EVIDENCIA


def _secoes_e_diretorio(
    fh: BinaryIO,
) -> tuple[list[tuple[int, int, int]], int] | None:
    cabecalho = fh.read(_TAM_CABECALHO)
    if cabecalho[:2] != b"MZ" or len(cabecalho) < 0x40:
        return None
    (e_lfanew,) = struct.unpack_from("<I", cabecalho, 0x3C)
    fh.seek(e_lfanew)
    assinatura = fh.read(0x18)
    if len(assinatura) < 0x18 or assinatura[:4] != b"PE\0\0":
        return None
    (n_secoes,) = struct.unpack_from("<H", assinatura, 6)
    (tam_opcional,) = struct.unpack_from("<H", assinatura, 20)
    opcional = fh.read(tam_opcional)
    if len(opcional) < 2:
        return None
    (magic,) = struct.unpack_from("<H", opcional, 0)
    base = 96 if magic == 0x10B else 112
    if len(opcional) < base + 16:
        return None
    (rva_imports,) = struct.unpack_from("<I", opcional, base + 8)
    secoes: list[tuple[int, int, int]] = []
    for _ in range(n_secoes):
        cru = fh.read(40)
        if len(cru) < 40:
            break
        tam_virtual, vaddr, tam_cru, raddr = struct.unpack_from("<IIII", cru, 8)
        secoes.append((vaddr, max(tam_virtual, tam_cru), raddr))
    return secoes, rva_imports


def ler_imports(executavel: Path) -> tuple[str, ...]:
    try:
        with executavel.open("rb") as fh:
            achado = _secoes_e_diretorio(fh)
            if achado is None:
                return ()
            secoes, rva_imports = achado
            if not rva_imports or not secoes:
                return ()

            def para_offset(rva: int) -> int | None:
                for vaddr, tamanho, raddr in secoes:
                    if vaddr <= rva < vaddr + tamanho:
                        return raddr + (rva - vaddr)
                return None

            offset = para_offset(rva_imports)
            if offset is None:
                return ()
            nomes: list[str] = []
            for i in range(_TETO_IMPORTS):
                fh.seek(offset + i * 20)
                entrada = fh.read(20)
                if len(entrada) < 20 or entrada == b"\0" * 20:
                    break
                (rva_nome,) = struct.unpack_from("<I", entrada, 12)
                if not rva_nome:
                    break
                offset_nome = para_offset(rva_nome)
                if offset_nome is None:
                    continue
                fh.seek(offset_nome)
                cru = fh.read(128).split(b"\0", 1)[0]
                if cru:
                    nomes.append(cru.decode("latin-1").lower())
            return tuple(nomes)
    except (OSError, ValueError, struct.error):
        logger.debug("api_de_entrada_imports_ilegivel", exc_info=True)
        return ()


def varrer_agulhas(executavel: Path) -> frozenset[Familia]:
    achadas: set[Familia] = set()
    try:
        if executavel.stat().st_size == 0:
            return frozenset()
        with (
            executavel.open("rb") as fh,
            mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as mapa,
        ):
            for familia, agulhas in AGULHAS.items():
                if any(mapa.find(a) != -1 for a in agulhas):
                    achadas.add(familia)
    except (OSError, ValueError):
        logger.debug("api_de_entrada_varredura_falhou", exc_info=True)
        return frozenset()
    return frozenset(achadas)


def _sdk_da_sony_ao_lado(executavel: Path) -> bool:
    try:
        with os.scandir(executavel.parent) as entradas:
            return any(
                e.name.lower().startswith(_PREFIXO_DO_SDK_DA_SONY) and e.is_file()
                for _, e in zip(range(_TETO_AO_LADO), entradas, strict=False))
    except OSError:
        return False


def examinar(executavel: Path) -> Evidencia:
    imports = ler_imports(executavel)
    familias = varrer_agulhas(executavel)
    if executavel.is_file() and _sdk_da_sony_ao_lado(executavel):
        familias = familias | {Familia.SONY_SDK}
    tem_import_xinput = any("xinput" in nome for nome in imports)
    return Evidencia(
        executavel=executavel,
        imports=imports,
        familias=familias,
        carrega_xinput_dinamicamente=(
            Familia.XINPUT in familias and not tem_import_xinput
        ),
    )


_NAO_SAO_O_JOGO = (
    "unitycrashhandler",
    "unitycrashhandler64",
    "crashreportclient",
    "crashreporter",
    "unrealcefsubprocess",
    "epicwebhelper",
    "eoshelper",
    "vc_redist",
    "dxsetup",
    "dotnetfx",
    "steamerrorreporter",
)


def parece_infraestrutura(nome: str) -> bool:
    base = nome.lower().removesuffix(".exe")
    return any(marca in base for marca in _NAO_SAO_O_JOGO)


def escolher_executavel(raiz: Path) -> Path | None:
    try:
        candidatos = [p for p in raiz.rglob("*.exe") if p.is_file()]
    except OSError:
        return None
    candidatos = [p for p in candidatos if not parece_infraestrutura(p.name)]
    if not candidatos:
        return None
    shipping = [p for p in candidatos if p.name.lower().endswith("-win64-shipping.exe")]
    alvos = shipping or candidatos

    def tamanho(p: Path) -> int:
        try:
            return p.stat().st_size
        except OSError:
            return 0

    return max(alvos, key=tamanho)


_RUNTIMES_DE_ENGINE = ("UnityPlayer.dll", "GameAssembly.dll", "fmod.dll")


def _runtimes_ao_lado(raiz: Path) -> list[Path]:
    achados: list[Path] = []
    for nome in _RUNTIMES_DE_ENGINE:
        try:
            achados.extend(p for p in raiz.rglob(nome) if p.is_file())
        except OSError:
            continue
    return achados[:4]


def examinar_pasta(raiz: Path) -> Evidencia:
    executavel = escolher_executavel(raiz)
    if executavel is None:
        return Evidencia(executavel=None)
    evidencia = examinar(executavel)
    familias = set(evidencia.familias)
    for runtime in _runtimes_ao_lado(raiz):
        familias |= varrer_agulhas(runtime)
    if familias == evidencia.familias:
        return evidencia
    tem_import_xinput = any("xinput" in nome for nome in evidencia.imports)
    return Evidencia(
        executavel=executavel,
        imports=evidencia.imports,
        familias=frozenset(familias),
        carrega_xinput_dinamicamente=(
            Familia.XINPUT in familias and not tem_import_xinput
        ),
    )


__all__ = [
    "AGULHAS",
    "RECURSOS_DO_DUALSENSE",
    "Evidencia",
    "Familia",
    "Veredito",
    "escolher_executavel",
    "examinar",
    "examinar_pasta",
    "ler_imports",
    "parece_infraestrutura",
    "varrer_agulhas",
]
