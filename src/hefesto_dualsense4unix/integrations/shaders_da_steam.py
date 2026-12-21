from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

try:
    from .proton_pin import (
        _KEY_ONLY_RE,
        _PAIR_RE,
        _eol_of,
        _indent_of,
        _steam_gate,
        default_config_vdf,
        default_lock_state_path,
    )
    from .steam_launch_options import pastas_steamapps, raizes_de_jogos
except ImportError:  # pragma: no cover
    from proton_pin import (  # type: ignore[no-redef]
        _KEY_ONLY_RE,
        _PAIR_RE,
        _eol_of,
        _indent_of,
        _steam_gate,
        default_config_vdf,
        default_lock_state_path,
    )
    from steam_launch_options import (  # type: ignore[no-redef]
        pastas_steamapps,
        raizes_de_jogos,
    )

from hefesto_dualsense4unix.integrations.camadas_vulkan import tirar_as_linhas_velhas_da_escolha
from hefesto_dualsense4unix.utils.arquivo_de_terceiro import escrever as escrever_de_terceiro
from hefesto_dualsense4unix.utils.arquivo_de_terceiro import ler as ler_de_terceiro

PLACA_NVIDIA = Path("/proc/driver/nvidia/version")
LIMITE_DO_INDICE = 2**32
JUNTADOS = "shadercache/*/nvidiav1/GLCache/*/*/steamapp_merged_shader_cache.bin"
BLOCO = ["installconfigstore", "software", "valve", "steam", "shadercachemanager"]
CHAVE = "DisableShaderCache"
ESTADO_BASENAME = "shaders-da-steam.json"
FAMILIA = "hefesto-shaders"

NADA = "nada"
DESLIGADO = "desligado"
DEVOLVIDO = "devolvido"
ESCOLHA_DA_PESSOA = "escolha_da_pessoa"
RC_ADIADO = 3

LIGADO = "ligado"
DESLIGADO_PELO_HEFESTO = "desligado_pelo_hefesto"
DESLIGADO_POR_FORA = "desligado_por_fora"
ILEGIVEL = "ilegivel"

FRASES = {
    NADA: "nada a fazer",
    DESLIGADO: "pré-cache de shaders da Steam desligado: ele passou de 4 GB na placa NVIDIA "
               "e era refeito a cada abertura do jogo",
    DEVOLVIDO: "pré-cache de shaders da Steam de volta a como estava",
    ESCOLHA_DA_PESSOA: "o pré-cache foi religado na Steam, e assim fica",
    "steam_aberta": "adiado: a Steam está aberta",
    "jogo_da_steam_aberto": "adiado: há um jogo da Steam aberto",
}


def estado_path(home: Path | None = None) -> Path:
    return default_lock_state_path(home).with_name(ESTADO_BASENAME)


def _configs(home: Path | None) -> list[Path]:
    achados = [raiz / "config" / "config.vdf" for raiz in raizes_de_jogos(home)]
    return [vdf for vdf in achados or [default_config_vdf(home)] if vdf.is_file()]


def _o_bloco(linhas: Sequence[str]) -> tuple[int | None, int | None]:
    caminho: list[str] = []
    nome = ""
    abre = None
    for i, linha in enumerate(linhas):
        texto = linha.strip()
        if texto == "{":
            caminho.append(nome.lower())
            if caminho == BLOCO:
                abre = i
        elif texto == "}":
            if caminho:
                caminho.pop()
        elif so_chave := _KEY_ONLY_RE.match(linha):
            nome = so_chave["key"]
        elif caminho == BLOCO and (par := _PAIR_RE.match(linha)):
            if par["key"].lower() == CHAVE.lower():
                return abre, i
    return abre, None


def _valor(texto: str) -> str | None:
    linhas = texto.splitlines(keepends=True)
    _abre, onde = _o_bloco(linhas)
    par = _PAIR_RE.match(linhas[onde]) if onde is not None else None
    return par["value"] if par else None


def _com_o_valor(texto: str, valor: str | None) -> str:
    linhas = texto.splitlines(keepends=True)
    abre, onde = _o_bloco(linhas)
    if onde is not None:
        del linhas[onde]
    if valor is not None and abre is not None:
        chaves = linhas[abre]
        linhas.insert(
            abre + 1, f'{_indent_of(chaves)}\t"{CHAVE}"\t\t"{valor}"{_eol_of(chaves)}')
    return "".join(linhas)


def estourados(home: Path | None = None) -> list[Path]:
    if not PLACA_NVIDIA.exists():
        return []
    achados = []
    for pasta in pastas_steamapps(home):
        for arquivo in pasta.glob(JUNTADOS):
            try:
                if arquivo.stat().st_size >= LIMITE_DO_INDICE:
                    achados.append(arquivo)
            except OSError:
                continue
    return achados


def _estado(home: Path | None) -> dict[str, str | None] | None:
    try:
        lido = json.loads(estado_path(home).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        return {}
    return lido if isinstance(lido, dict) else {}


@dataclass(frozen=True)
class ComoEsta:
    arquivos: tuple[tuple[Path, str, str], ...]
    estourados: int


def como_esta(home: Path | None = None) -> ComoEsta:
    registro = _estado(home) or {}
    arquivos = []
    for vdf in _configs(home):
        lido = ler_de_terceiro(vdf)
        if lido.texto is None:
            arquivos.append((vdf, ILEGIVEL, lido.motivo or "não abre"))
        elif _valor(lido.texto) != "1":
            arquivos.append((vdf, LIGADO, ""))
        elif str(vdf) in registro:
            arquivos.append((vdf, DESLIGADO_PELO_HEFESTO, ""))
        else:
            arquivos.append((vdf, DESLIGADO_POR_FORA, ""))
    return ComoEsta(tuple(arquivos), len(estourados(home)))


def aplicar(home: Path | None = None) -> str:
    ligados = []
    for vdf in _configs(home):
        texto = ler_de_terceiro(vdf).texto
        if texto is not None and _o_bloco(texto.splitlines())[0] is not None \
                and _valor(texto) != "1":
            ligados.append((vdf, texto))
    if not ligados:
        return NADA
    if _estado(home) is not None:
        return ESCOLHA_DA_PESSOA
    if not estourados(home):
        return NADA
    if recusa := _steam_gate():
        return recusa
    estado = estado_path(home)
    estado.parent.mkdir(parents=True, exist_ok=True)
    estado.write_text(
        json.dumps({str(vdf): _valor(texto) for vdf, texto in ligados}), encoding="utf-8")
    try:
        for vdf, texto in ligados:
            escrever_de_terceiro(vdf, _com_o_valor(texto, "1"), familia=FAMILIA)
    except OSError:
        estado.unlink(missing_ok=True)
        raise
    return DESLIGADO


def devolver(home: Path | None = None) -> str:
    antes = _estado(home)
    if antes is None:
        return NADA
    if antes and (recusa := _steam_gate()):
        return recusa
    presos: dict[str, str | None] = {}
    motivos = []
    for nome, valor in antes.items():
        lido = ler_de_terceiro(nome)
        if lido.ilegivel:
            presos[nome] = valor
            motivos.append(lido.motivo)
        elif lido.texto is not None and _valor(lido.texto) == "1":
            escrever_de_terceiro(nome, _com_o_valor(lido.texto, valor), familia=FAMILIA)
    if presos:
        estado_path(home).write_text(json.dumps(presos), encoding="utf-8")
        raise OSError("; ".join(motivos))
    estado_path(home).unlink(missing_ok=True)
    return DEVOLVIDO


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="shaders_da_steam")
    gesto = parser.add_mutually_exclusive_group(required=True)
    gesto.add_argument("--aplicar", action="store_true")
    gesto.add_argument("--devolver", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.devolver and tirar_as_linhas_velhas_da_escolha():
            print("[shaders-da-steam] o gravador de shaders volta a chegar ao jogo")
        desfecho = aplicar() if args.aplicar else devolver()
    except OSError as exc:
        print(f"[shaders-da-steam] não consegui escrever: {exc}", file=sys.stderr)
        return 1
    if desfecho != NADA:
        print(f"[shaders-da-steam] {FRASES[desfecho]}")
    return RC_ADIADO if desfecho in ("steam_aberta", "jogo_da_steam_aberto") else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
