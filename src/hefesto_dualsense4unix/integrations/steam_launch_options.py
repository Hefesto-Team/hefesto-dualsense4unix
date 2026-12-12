from __future__ import annotations

import argparse
import contextlib
import difflib
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

try:
    from . import atalhos_da_steam, fora_do_servico, steam_em_caixa
    from .ambiente_do_jogo import ambiente_limpo
    from .quem_o_jogo_le import (
        _STEAM_LAUNCH_APPID_RE,
        _STEAM_LAUNCH_RE,
        e_avaliador_do_install_script,
    )
except ImportError:  # pragma: no cover
    import atalhos_da_steam  # type: ignore[no-redef]
    import fora_do_servico  # type: ignore[no-redef]
    import steam_em_caixa  # type: ignore[no-redef]
    from ambiente_do_jogo import ambiente_limpo  # type: ignore[no-redef]
    from quem_o_jogo_le import (  # type: ignore[no-redef]
        _STEAM_LAUNCH_APPID_RE,
        _STEAM_LAUNCH_RE,
        e_avaliador_do_install_script,
    )

try:
    from ..utils.arquivo_de_terceiro import escrever as escrever_de_terceiro
except ImportError:  # pragma: no cover
    sys.path.insert(1, str(Path(__file__).resolve().parents[2]))
    from hefesto_dualsense4unix.utils.arquivo_de_terceiro import (
        escrever as escrever_de_terceiro,
    )

WRAPPER_HOME_RELPATH = ".local/share/hefesto-dualsense4unix/bin/hefesto-launch"

MOTIVO_NAO_FIRMOU = "nao_firmou"

LINHA_QUE_NAO_SE_COMPOE = "linha_que_nao_se_compoe"

_WRAPPER_INNER = (
    'W="$HOME/' + WRAPPER_HOME_RELPATH + '"; '
    '[ -x "$W" ] && exec "$W" "$@"; exec env "$@"'
)

WRAPPER_PREFIX = "sh -c '" + _WRAPPER_INNER + "' hefesto-launch"

WRAPPER_LAUNCH = WRAPPER_PREFIX + " %command%"

IGNORE_SIGNATURE = "SDL_GAMECONTROLLER_IGNORE_DEVICES=0x054c/0x0ce6"

IGNORE_VAR = "SDL_GAMECONTROLLER_IGNORE_DEVICES"
IGNORE_PAR_HEFESTO = "0x054c/0x0ce6"

_IGNORE_ASSIGN_RE = re.compile(
    r"(?<!\S)" + re.escape(IGNORE_VAR) + r"=(?P<lista>\S*)(?!\S)"
)

_COOCCURRING_TOKENS = ("SDL_JOYSTICK_HIDAPI=0", "PROTON_ENABLE_HIDRAW=1")

_PRELOAD_TOKENS = (
    "__GL_SHADER_DISK_CACHE=1",
    "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP=1",
)

RAIZES_STEAM_RELATIVAS = (
    ".steam/steam",
    ".local/share/Steam",
    ".var/app/com.valvesoftware.Steam/.steam/steam",
    "snap/steam/common/.steam/steam",
)

_VDF_GLOB_PATTERNS = tuple(
    f"{raiz}/userdata/*/config/localconfig.vdf" for raiz in RAIZES_STEAM_RELATIVAS
)

_SANDBOXED_MARKERS = ("/.var/app/", "/snap/steam/")

_LAUNCH_OPTIONS_RE = re.compile(
    r'^(?P<prefix>\s*"LaunchOptions"\s+")(?P<value>(?:\\.|[^"\\])*)(?P<suffix>"\s*)$'
)

_VDF_PAIR_RE = re.compile(
    r'^\s*"(?P<key>(?:\\.|[^"\\])*)"\s+"(?P<value>(?:\\.|[^"\\])*)"\s*$'
)
_VDF_KEY_ONLY_RE = re.compile(r'^\s*"(?P<key>(?:\\.|[^"\\])*)"\s*$')


def _vdf_unescape(value: str) -> str:
    return value.replace('\\"', '"').replace("\\\\", "\\")


def _vdf_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def _tirar_vizinhos_legados(value: str, tokens: Sequence[str]) -> str:
    out = value
    achados = [
        m for m in _IGNORE_ASSIGN_RE.finditer(out)
        if any(i.strip().lower() == IGNORE_PAR_HEFESTO for i in m.group("lista").split(","))
    ]
    for k in reversed(range(len(achados))):
        while True:
            alvo = [
                m for m in _IGNORE_ASSIGN_RE.finditer(out)
                if any(
                    i.strip().lower() == IGNORE_PAR_HEFESTO
                    for i in m.group("lista").split(",")
                )
            ]
            if k >= len(alvo):
                break
            inicio, fim = alvo[k].span()
            vizinho = _vizinho_legado(out, inicio, fim, tokens)
            if vizinho is None:
                break
            out = out[: vizinho[0]] + out[vizinho[1]:]
    return out


def _vizinho_legado(
    value: str, inicio: int, fim: int, tokens: Sequence[str]
) -> tuple[int, int] | None:
    if fim < len(value) and value[fim] == " ":
        for token in tokens:
            fim_do_token = fim + 1 + len(token)
            if value.startswith(token, fim + 1) and (
                fim_do_token == len(value) or value[fim_do_token].isspace()
            ):
                return fim, fim_do_token
    if inicio > 0 and value[inicio - 1] == " ":
        for token in tokens:
            inicio_do_token = inicio - 1 - len(token)
            if inicio_do_token >= 0 and value.startswith(token, inicio_do_token) and (
                inicio_do_token == 0 or value[inicio_do_token - 1].isspace()
            ):
                if inicio_do_token == 0:
                    return 0, inicio
                return inicio_do_token - 1, inicio - 1
    return None


def subtrair_nosso_ignore(value: str) -> str:
    out = value
    for m in reversed(list(_IGNORE_ASSIGN_RE.finditer(value))):
        itens = m.group("lista").split(",")
        restantes = [i for i in itens if i.strip().lower() != IGNORE_PAR_HEFESTO]
        if len(restantes) == len(itens):
            continue
        restantes = [i for i in restantes if i.strip()]
        start, end = m.span()
        if restantes:
            out = out[:start] + IGNORE_VAR + "=" + ",".join(restantes) + out[end:]
            continue
        if end < len(out) and out[end] == " ":
            out = out[:start] + out[end + 1:]
        elif start > 0 and out[start - 1] == " ":
            out = out[: start - 1] + out[end:]
        else:
            out = out[:start] + out[end:]
    return out


def has_poison(value: str) -> bool:
    return IGNORE_VAR in value and IGNORE_PAR_HEFESTO in value


def has_extended_ignore(value: str) -> bool:
    return has_poison(value) and subtrair_nosso_ignore(value) == value


def count_extended_ignore(text: str) -> int:
    n = 0
    for line in text.splitlines():
        m = _LAUNCH_OPTIONS_RE.match(line.rstrip("\r\n"))
        if m is None:
            continue
        if has_extended_ignore(_vdf_unescape(m.group("value"))):
            n += 1
    return n


def strip_value(value: str) -> str:
    out = sem_o_atalho(value)
    out = subtrair_nosso_ignore(_tirar_vizinhos_legados(out, _COOCCURRING_TOKENS))
    if out.strip() == "%command%":
        return ""
    return out.strip() if out != value else out


_COMANDO = "%command%"

_OPERADORES_DO_SH: tuple[str, ...] = ("&&", "||", ";", "|", "&", "\n")

_PALAVRAS_QUE_ABREM: frozenset[str] = frozenset(
    {"{", "!", "if", "then", "elif", "else", "while", "until", "do", "time", "exec", "command"}
)

_FECHA = {"'": "'", '"': '"', "`": "`", "$(": ")", "(": ")"}


def _atalho_nas_aspas(aspas: str) -> str:
    if aspas == '"':
        return "".join("\\" + c if c in '\\"$`' else c for c in WRAPPER_PREFIX)
    if aspas == "'":
        return WRAPPER_PREFIX.replace("'", "'\\''")
    return WRAPPER_PREFIX


_FORMAS_DO_ATALHO: tuple[str, ...] = tuple(_atalho_nas_aspas(a) for a in ("", '"', "'"))


def inicio_do_trecho_do_jogo(linha: str) -> tuple[int, str] | None:
    pilha: list[list[Any]] = [["", 0]]
    achado: tuple[int, str] | None = None
    i = 0
    while i < len(linha):
        tipo = pilha[-1][0]
        if linha.startswith(_COMANDO, i):
            if achado is not None or any(quadro[0] == "`" for quadro in pilha):
                return None
            achado = (pilha[-1][1], tipo)
            i += len(_COMANDO)
            continue
        c = linha[i]
        if tipo != "'" and c == "\\":
            i += 2
            continue
        if tipo and linha.startswith(_FECHA[tipo], i):
            pilha.pop()
            i += 1
            continue
        if tipo in ("'", '"'):
            abre = "$(" if tipo == '"' and linha.startswith("$(", i) else None
        else:
            abre = next((a for a in ("$(", "(", "'", '"', "`") if linha.startswith(a, i)), None)
        if abre is not None:
            pilha.append([abre, i + len(abre)])
            i += len(abre)
            continue
        operador = next((o for o in _OPERADORES_DO_SH if linha.startswith(o, i)), None)
        if operador is not None and not (operador == "&" and linha[i - 1 : i] in ("<", ">")):
            pilha[-1][1] = i + len(operador)
            i += len(operador)
            continue
        i += 1
    if achado is None or len(pilha) > 1:
        return None
    inicio, aspas = achado
    while True:
        while inicio < len(linha) and linha[inicio] in " \t":
            inicio += 1
        palavra = linha[inicio:].split(None, 1)[0] if linha[inicio:].strip() else ""
        if palavra == "eval":
            return None
        if palavra not in _PALAVRAS_QUE_ABREM:
            if aspas == "$(" and not linha.startswith(_COMANDO, inicio):
                return None
            return inicio, aspas
        inicio += len(palavra)


def sem_o_atalho(linha: str) -> str:
    for forma in _FORMAS_DO_ATALHO:
        i = linha.find(forma)
        if i >= 0:
            fim = i + len(forma)
            return linha[:i] + linha[fim + 1 if linha[fim : fim + 1] == " " else fim :]
    return linha


def tem_o_atalho(linha: str) -> bool:
    return sem_o_atalho(linha) != linha


def com_o_atalho(linha: str) -> str | None:
    limpa = linha.strip()
    if not limpa:
        return WRAPPER_LAUNCH
    if _COMANDO not in limpa:
        return WRAPPER_LAUNCH + " " + limpa
    lugar = inicio_do_trecho_do_jogo(limpa)
    if lugar is None:
        return None
    inicio, aspas = lugar
    return limpa[:inicio] + _atalho_nas_aspas(aspas) + " " + limpa[inicio:]


def atalho_no_lugar(linha: str) -> bool:
    sem = sem_o_atalho(linha)
    return sem != linha and com_o_atalho(sem) == linha


def migrate_value(value: str) -> str:
    if has_extended_ignore(value):
        return value
    out = _tirar_vizinhos_legados(value, (*_COOCCURRING_TOKENS, *_PRELOAD_TOKENS))
    out = subtrair_nosso_ignore(out).strip()
    if atalho_no_lugar(out):
        return out
    composta = com_o_atalho(sem_o_atalho(out))
    return value if composta is None else composta


def transform_vdf_text(
    text: str, mode: str, *, so_os_jogos: Collection[str] | None = None
) -> tuple[str, int]:
    if mode not in ("migrate", "strip", "recolher"):
        raise ValueError(f"modo desconhecido: {mode}")
    changed = 0
    lines = text.splitlines(keepends=True)
    pilha: list[str] = []
    pendente: str | None = None
    for i, line in enumerate(lines):
        body = line.rstrip("\r\n")
        eol = line[len(body):]
        enxuta = body.strip()
        if enxuta == "{":
            pilha.append(pendente if pendente is not None else "")
            pendente = None
            continue
        if enxuta == "}":
            if pilha:
                pilha.pop()
            pendente = None
            continue
        m = _LAUNCH_OPTIONS_RE.match(body)
        if m is None:
            so_chave = _VDF_KEY_ONLY_RE.match(enxuta)
            pendente = (
                _vdf_unescape(so_chave.group("key")) if so_chave is not None else None
            )
            continue
        pendente = None
        if so_os_jogos is not None and (not pilha or pilha[-1] not in so_os_jogos):
            continue
        na_canonica = (
            bool(pilha) and pilha[-1].isdigit() and e_a_arvore_canonica(pilha[:-1])
        )
        if mode == "recolher":
            if na_canonica:
                continue
            lines[i] = ""
            changed += 1
            continue
        value = _vdf_unescape(m.group("value"))
        if not (has_poison(value) or tem_o_atalho(value)):
            continue
        modo_aqui = mode if na_canonica else "strip"
        new_value = (
            migrate_value(value) if modo_aqui == "migrate" else strip_value(value)
        )
        if new_value == value:
            continue
        lines[i] = (
            m.group("prefix") + _vdf_escape(new_value) + m.group("suffix") + eol
        )
        changed += 1
    return "".join(lines), changed


def discover_vdfs(home: Path | None = None) -> list[Path]:
    base = home or Path.home()
    seen: set[Path] = set()
    out: list[Path] = []
    for pattern in _VDF_GLOB_PATTERNS:
        for candidate in sorted(base.glob(pattern)):
            try:
                real = candidate.resolve()
            except OSError:
                continue
            if real in seen or not real.is_file():
                continue
            seen.add(real)
            out.append(real)
    return out


def caminho_do_localconfig(raiz: Path, conta: str) -> Path:
    return raiz / "userdata" / conta / "config" / "localconfig.vdf"


def is_sandboxed_layout(vdf: Path) -> bool:
    text = str(vdf)
    return any(marker in text for marker in _SANDBOXED_MARKERS)


def a_caixa_recusa(vdf: Path) -> bool:
    return steam_em_caixa.a_caixa_recusa(vdf)


def preparar_as_caixas(vdfs: Sequence[Path]) -> tuple[list[str], list[str]]:
    feitos: list[str] = []
    falhas: list[str] = []
    vistas: set[Path] = set()
    for vdf in vdfs:
        caixa = steam_em_caixa.caixa_do_vdf(vdf)
        if caixa is None or not caixa.deixa or caixa.casa in vistas:
            continue
        vistas.add(caixa.casa)
        try:
            feitos.extend(steam_em_caixa.preparar(caixa))
        except OSError as erro:
            falhas.append(f"{caixa.casa}: {erro}")
    return feitos, falhas


def recolher_as_caixas(vdfs: Sequence[Path]) -> tuple[list[str], list[str]]:
    tirados: list[str] = []
    falhas: list[str] = []
    vistas: set[Path] = set()
    for vdf in vdfs:
        caixa = steam_em_caixa.caixa_do_vdf(vdf)
        if caixa is None or caixa.casa in vistas:
            continue
        vistas.add(caixa.casa)
        try:
            tirados.extend(steam_em_caixa.recolher(caixa))
        except OSError as erro:
            falhas.append(f"{caixa.casa}: {erro}")
    return tirados, falhas


_CAMINHO_CANONICO = ("apps", "steam", "valve", "software")


def e_a_arvore_canonica(pilha: Sequence[str]) -> bool:
    if len(pilha) < len(_CAMINHO_CANONICO):
        return False
    return all(
        pilha[-1 - i].lower() == esperado
        for i, esperado in enumerate(_CAMINHO_CANONICO)
    )


def read_apps_by_appid(text: str) -> dict[str, str | None]:
    out: dict[str, str | None] = {}
    stack: list[str] = []
    pending: str | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line == "{":
            stack.append(pending if pending is not None else "")
            pending = None
            if stack[-1].isdigit() and e_a_arvore_canonica(stack[:-1]):
                out.setdefault(stack[-1], None)
            continue
        if line == "}":
            if stack:
                stack.pop()
            pending = None
            continue
        pair = _VDF_PAIR_RE.match(line)
        if pair is not None:
            pending = None
            if _vdf_unescape(pair.group("key")).lower() != "launchoptions":
                continue
            if not stack or not e_a_arvore_canonica(stack[:-1]):
                continue
            appid = stack[-1]
            if appid.isdigit():
                out[appid] = _vdf_unescape(pair.group("value"))
            continue
        key_only = _VDF_KEY_ONLY_RE.match(line)
        if key_only is not None:
            pending = _vdf_unescape(key_only.group("key"))
    return out


def read_launch_options_by_appid(text: str) -> dict[str, str]:
    return {a: v for a, v in read_apps_by_appid(text).items() if v is not None}


def garantir_blocos_no_texto(
    text: str, appids: Sequence[str]
) -> tuple[str, list[str]]:
    pedidos = [a for a in dict.fromkeys(str(x).strip() for x in appids) if a.isdigit()]
    if not pedidos:
        return text, []
    lines = text.splitlines(keepends=True)
    stack: list[str] = []
    pending: str | None = None
    existentes: set[str] = set()
    fins: list[int] = []
    for idx, raw in enumerate(lines):
        line = raw.strip()
        if not line:
            continue
        if line == "{":
            stack.append(pending if pending is not None else "")
            pending = None
            if stack[-1].isdigit() and e_a_arvore_canonica(stack[:-1]):
                existentes.add(stack[-1])
            continue
        if line == "}":
            if stack and e_a_arvore_canonica(stack):
                fins.append(idx)
            if stack:
                stack.pop()
            pending = None
            continue
        key_only = _VDF_KEY_ONLY_RE.match(line)
        if key_only is not None:
            pending = _vdf_unescape(key_only.group("key"))
    faltam = [a for a in pedidos if a not in existentes]
    if len(fins) != 1 or not faltam:
        return text, []
    fim = fins[0]
    corpo = lines[fim].rstrip("\r\n")
    eol = lines[fim][len(corpo):] or "\n"
    recuo = corpo[: len(corpo) - len(corpo.lstrip())] + "\t"
    novos = [
        linha
        for appid in faltam
        for linha in (f'{recuo}"{appid}"{eol}', f"{recuo}{{{eol}", f"{recuo}}}{eol}")
    ]
    return "".join(lines[:fim] + novos + lines[fim:]), faltam


def apply_wrapper_vdf_text(
    text: str,
    *,
    excluir: Sequence[str] | None = None,
    instalados: Sequence[str] = (),
) -> tuple[str, list[str], list[tuple[str, str]]]:
    fora = {str(a).strip() for a in (excluir or ())}
    original = text
    text, _ = garantir_blocos_no_texto(text, [a for a in instalados if a not in fora])
    lines = text.splitlines(keepends=True)
    applied: list[str] = []
    skipped: list[tuple[str, str]] = []
    replacements: dict[int, str] = {}
    insertions: list[tuple[int, str]] = []

    stack: list[str] = []
    pending: str | None = None
    frame: tuple[str, int, int, int | None] | None = None
    for idx, raw in enumerate(lines):
        line = raw.strip()
        if not line:
            continue
        if line == "{":
            stack.append(pending if pending is not None else "")
            pending = None
            if (
                frame is None
                and stack[-1].isdigit()
                and e_a_arvore_canonica(stack[:-1])
            ):
                frame = (stack[-1], len(stack), idx, None)
            continue
        if line == "}":
            if frame is not None and len(stack) == frame[1]:
                appid, _, open_idx, lo_idx = frame
                if lo_idx is None and appid in fora:
                    skipped.append((appid, "opt_out_da_usuaria"))
                elif lo_idx is None:
                    body = lines[open_idx].rstrip("\r\n")
                    eol = lines[open_idx][len(body):] or "\n"
                    indent = body[: len(body) - len(body.lstrip())] + "\t"
                    insertions.append((
                        idx,
                        f'{indent}"LaunchOptions"\t\t'
                        f'"{_vdf_escape(WRAPPER_LAUNCH)}"{eol}',
                    ))
                    applied.append(appid)
                frame = None
            if stack:
                stack.pop()
            pending = None
            continue
        pair = _VDF_PAIR_RE.match(line)
        if pair is not None:
            pending = None
            if (
                frame is None
                or len(stack) != frame[1]
                or _vdf_unescape(pair.group("key")).lower() != "launchoptions"
            ):
                continue
            appid = frame[0]
            frame = (appid, frame[1], frame[2], idx)
            value = _vdf_unescape(pair.group("value"))
            if appid in fora:
                skipped.append((appid, "opt_out_da_usuaria"))
                continue
            if has_extended_ignore(value):
                skipped.append((appid, "ignore_estendido"))
                continue
            if atalho_no_lugar(value):
                skipped.append((appid, "ja_tem_wrapper"))
                continue
            new_value = migrate_value(value)
            if new_value == value:
                skipped.append((appid, LINHA_QUE_NAO_SE_COMPOE))
                continue
            body = lines[idx].rstrip("\r\n")
            eol = lines[idx][len(body):]
            m = _LAUNCH_OPTIONS_RE.match(body)
            if m is None:
                skipped.append((appid, "linha_fora_do_padrao"))
                continue
            replacements[idx] = (
                m.group("prefix") + _vdf_escape(new_value) + m.group("suffix") + eol
            )
            applied.append(appid)
            continue
        key_only = _VDF_KEY_ONLY_RE.match(line)
        if key_only is not None:
            pending = _vdf_unescape(key_only.group("key"))

    if not replacements and not insertions:
        return original, applied, skipped
    out: list[str] = []
    insert_by_idx = dict(insertions)
    for idx, raw in enumerate(lines):
        if idx in insert_by_idx:
            out.append(insert_by_idx[idx])
        out.append(replacements.get(idx, raw))
    return "".join(out), applied, skipped


def nao_firmaram(vdf: Path, appids: Sequence[str], *, com_wrapper: bool) -> list[str]:
    try:
        lidos = read_apps_by_appid(vdf.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return list(appids)
    return [
        a for a in appids
        if tem_o_atalho(lidos.get(a) or "") != com_wrapper
    ]


def atalhos_do_vdf(vdf: Path) -> Path | None:
    if vdf.name != "localconfig.vdf":
        return None
    return vdf.with_name(atalhos_da_steam.NOME_DO_ARQUIVO)


def atalhos_de_fora_do_arquivo(arquivo: Path) -> list[atalhos_da_steam.AtalhoDeFora]:
    return atalhos_da_steam.atalhos_do_arquivo(arquivo)


def atalhos_das_contas(home: Path | None = None) -> list[Path]:
    return [a for a in map(atalhos_do_vdf, discover_vdfs(home)) if a is not None]


def atalhos_de_fora(home: Path | None = None) -> list[atalhos_da_steam.AtalhoDeFora]:
    vistos: set[str] = set()
    achados: list[atalhos_da_steam.AtalhoDeFora] = []
    for arquivo in atalhos_das_contas(home):
        for atalho in atalhos_da_steam.atalhos_do_arquivo(arquivo):
            if atalho.appid not in vistos:
                vistos.add(atalho.appid)
                achados.append(atalho)
    return achados


def apply_wrapper_atalhos_bruto(
    bruto: bytes, *, excluir: Sequence[str] | None = None
) -> tuple[bytes, list[str], list[tuple[str, str]]]:
    fora = {str(a).strip() for a in (excluir or ())}
    novo = bruto
    aplicados: list[str] = []
    pulados: list[tuple[str, str]] = []
    vistos: set[str] = set()
    for atalho in atalhos_da_steam.atalhos_do_bruto(bruto):
        if atalho.appid in vistos:
            continue
        vistos.add(atalho.appid)
        valor = atalho.opcoes
        if atalho.appid in fora:
            pulados.append((atalho.appid, "opt_out_da_usuaria"))
        elif has_extended_ignore(valor):
            pulados.append((atalho.appid, "ignore_estendido"))
        elif atalho_no_lugar(valor):
            pulados.append((atalho.appid, "ja_tem_wrapper"))
        else:
            composta = migrate_value(valor)
            if composta == valor:
                pulados.append((atalho.appid, LINHA_QUE_NAO_SE_COMPOE))
                continue
            novo = atalhos_da_steam.com_as_opcoes(novo, atalho.appid, composta)
            aplicados.append(atalho.appid)
    return novo, aplicados, pulados


def tirar_o_atalho_bruto(
    bruto: bytes, *, so_os_jogos: Collection[str] | None = None
) -> tuple[bytes, list[str]]:
    novo = bruto
    tirados: list[str] = []
    vistos: set[str] = set()
    for atalho in atalhos_da_steam.atalhos_do_bruto(bruto):
        if atalho.appid in vistos or (so_os_jogos is not None and atalho.appid not in so_os_jogos):
            continue
        vistos.add(atalho.appid)
        limpa = strip_value(atalho.opcoes)
        if limpa != atalho.opcoes:
            novo = atalhos_da_steam.com_as_opcoes(novo, atalho.appid, limpa)
            tirados.append(atalho.appid)
    return novo, tirados


def _gravar_atalhos(arquivo: Path, bruto: bytes) -> None:
    escrever_de_terceiro(
        arquivo, bruto.decode("utf-8", "surrogateescape"), familia="hefesto-launch",
        errors="surrogateescape", conferir=False,
    )


def _atalhos_que_nao_firmaram(
    arquivo: Path, appids: Sequence[str], *, com_wrapper: bool
) -> list[str]:
    lidos = {a.appid: a.opcoes for a in atalhos_da_steam.atalhos_do_arquivo(arquivo)}
    return [a for a in appids if tem_o_atalho(lidos.get(a, "")) != com_wrapper]


def _aplicar_aos_atalhos(
    vdf: Path, result: dict[str, list[dict[str, str]]], *,
    excluir: Sequence[str] | None, dry_run: bool,
) -> None:
    arquivo = atalhos_do_vdf(vdf)
    if arquivo is None or a_caixa_recusa(vdf) or not arquivo.is_file():
        return
    try:
        original = arquivo.read_bytes()
        novo, aplicados, pulados = apply_wrapper_atalhos_bruto(original, excluir=excluir)
    except (OSError, ValueError) as exc:
        result["errors"].append({"vdf": str(arquivo), "appid": "", "reason": str(exc)})
        return
    for appid, motivo in pulados:
        result["skipped"].append({"vdf": str(arquivo), "appid": appid, "reason": motivo})
    if not aplicados:
        return
    if not dry_run:
        try:
            _gravar_atalhos(arquivo, novo)
        except OSError as exc:
            result["errors"].append({"vdf": str(arquivo), "appid": "", "reason": str(exc)})
            return
        soltos = set(_atalhos_que_nao_firmaram(arquivo, aplicados, com_wrapper=True))
        for appid in soltos:
            result["errors"].append(
                {"vdf": str(arquivo), "appid": appid, "reason": MOTIVO_NAO_FIRMOU}
            )
        aplicados = [a for a in aplicados if a not in soltos]
    for appid in aplicados:
        result["applied"].append({"vdf": str(arquivo), "appid": appid, "reason": ""})


def _tirar_dos_atalhos(
    vdf: Path, result: dict[str, list[dict[str, str]]], *,
    alvo: Collection[str] | None, dry_run: bool,
) -> None:
    arquivo = atalhos_do_vdf(vdf)
    if arquivo is None or not arquivo.is_file():
        return
    try:
        novo, tirados = tirar_o_atalho_bruto(arquivo.read_bytes(), so_os_jogos=alvo)
    except (OSError, ValueError) as exc:
        result["errors"].append({"vdf": str(arquivo), "appid": "", "reason": str(exc)})
        return
    if not tirados:
        return
    if not dry_run:
        try:
            _gravar_atalhos(arquivo, novo)
        except OSError as exc:
            result["errors"].append({"vdf": str(arquivo), "appid": "", "reason": str(exc)})
            return
        soltos = set(_atalhos_que_nao_firmaram(arquivo, tirados, com_wrapper=False))
        for appid in soltos:
            result["errors"].append(
                {"vdf": str(arquivo), "appid": appid, "reason": MOTIVO_NAO_FIRMOU}
            )
        tirados = [a for a in tirados if a not in soltos]
    for appid in tirados:
        result["removed"].append({"vdf": str(arquivo), "appid": appid, "reason": ""})


def process_atalhos(vdf: Path, *, dry_run: bool = False) -> int:
    resultado: dict[str, list[dict[str, str]]] = {"removed": [], "skipped": [], "errors": []}
    _tirar_dos_atalhos(vdf, resultado, alvo=None, dry_run=dry_run)
    if resultado["errors"]:
        raise OSError(resultado["errors"][0]["reason"])
    return len(resultado["removed"])


def apply_wrapper_to_all_games(
    home: Path | None = None,
    vdfs: list[Path] | None = None,
    *,
    dry_run: bool = False,
    excluir: Sequence[str] | None = None,
    instalados: Sequence[str] = (),
) -> dict[str, list[dict[str, str]]]:
    result: dict[str, list[dict[str, str]]] = {
        "applied": [],
        "skipped": [],
        "errors": [],
    }
    invalidar_varredura_de_proc()
    if not dry_run and steam_game_running():
        result["errors"].append(
            {"vdf": "", "appid": "", "reason": "jogo_da_steam_aberto"}
        )
        return result
    if not dry_run and steam_running():
        result["errors"].append({"vdf": "", "appid": "", "reason": "steam_aberta"})
        return result
    alvos = list(vdfs) if vdfs is not None else discover_vdfs(home)
    if not dry_run:
        for falha in preparar_as_caixas(alvos)[1]:
            result["errors"].append({"vdf": "", "appid": "", "reason": f"caixa: {falha}"})
    for vdf in alvos:
        if a_caixa_recusa(vdf):
            result["skipped"].append(
                {"vdf": str(vdf), "appid": "", "reason": "sandbox"}
            )
            continue
        try:
            original = vdf.read_text(encoding="utf-8")
        except (OSError, ValueError) as exc:
            result["errors"].append(
                {"vdf": str(vdf), "appid": "", "reason": str(exc)}
            )
            continue
        new_text, applied, skipped = apply_wrapper_vdf_text(
            original, excluir=excluir, instalados=instalados
        )
        for appid, reason in skipped:
            result["skipped"].append(
                {"vdf": str(vdf), "appid": appid, "reason": reason}
            )
        if not applied:
            continue
        if not dry_run:
            try:
                escrever_de_terceiro(vdf, new_text, familia="hefesto-launch", conferir=False)
            except OSError as exc:
                result["errors"].append(
                    {"vdf": str(vdf), "appid": "", "reason": str(exc)}
                )
                continue
        if not dry_run:
            soltos = set(nao_firmaram(vdf, applied, com_wrapper=True))
            for appid in applied:
                if appid in soltos:
                    result["errors"].append(
                        {"vdf": str(vdf), "appid": appid, "reason": MOTIVO_NAO_FIRMOU}
                    )
            applied = [a for a in applied if a not in soltos]
        for appid in applied:
            result["applied"].append({"vdf": str(vdf), "appid": appid, "reason": ""})
    for vdf in alvos:
        _aplicar_aos_atalhos(vdf, result, excluir=excluir, dry_run=dry_run)
    return result


def tirar_o_atalho_dos_jogos(
    appids: Sequence[str],
    home: Path | None = None,
    vdfs: list[Path] | None = None,
    *,
    dry_run: bool = False,
) -> dict[str, list[dict[str, str]]]:
    result: dict[str, list[dict[str, str]]] = {
        "removed": [],
        "skipped": [],
        "errors": [],
    }
    alvo = {str(a).strip() for a in appids if str(a).strip()}
    if not alvo:
        return result
    invalidar_varredura_de_proc()
    if not dry_run and steam_game_running():
        result["errors"].append(
            {"vdf": "", "appid": "", "reason": "jogo_da_steam_aberto"}
        )
        return result
    if not dry_run and steam_running():
        result["errors"].append({"vdf": "", "appid": "", "reason": "steam_aberta"})
        return result
    alvos = list(vdfs) if vdfs is not None else discover_vdfs(home)
    for vdf in alvos:
        try:
            original = vdf.read_text(encoding="utf-8")
        except (OSError, ValueError) as exc:
            result["errors"].append(
                {"vdf": str(vdf), "appid": "", "reason": str(exc)}
            )
            continue
        novo, mudadas = transform_vdf_text(original, "strip", so_os_jogos=alvo)
        if mudadas == 0:
            continue
        antes = read_apps_by_appid(original)
        depois = read_apps_by_appid(novo)
        tirados = sorted(a for a in alvo if antes.get(a) != depois.get(a))
        if not dry_run:
            try:
                escrever_de_terceiro(vdf, novo, familia="hefesto-launch", conferir=False)
            except OSError as exc:
                result["errors"].append(
                    {"vdf": str(vdf), "appid": "", "reason": str(exc)}
                )
                continue
        if not dry_run:
            soltos = set(nao_firmaram(vdf, tirados, com_wrapper=False))
            for appid in tirados:
                if appid in soltos:
                    result["errors"].append(
                        {"vdf": str(vdf), "appid": appid, "reason": MOTIVO_NAO_FIRMOU}
                    )
            tirados = [a for a in tirados if a not in soltos]
        for appid in tirados:
            result["removed"].append({"vdf": str(vdf), "appid": appid, "reason": ""})
    for vdf in alvos:
        _tirar_dos_atalhos(vdf, result, alvo=alvo, dry_run=dry_run)
    return result


_PASTAS_DO_CLIENTE = frozenset({"ubuntu12_32", "steamrt64"})


@dataclass(frozen=True)
class ProcessoDaSteam:
    pid: int
    papel: str
    lar: str
    inicio: str


def _texto(arquivo: Path) -> str:
    try:
        return arquivo.read_bytes().decode("utf-8", "replace")
    except OSError:
        return ""


def _uid_real(pasta: Path) -> int | None:
    for linha in _texto(pasta / "status").splitlines():
        if linha.startswith("Uid:"):
            campos = linha.split()
            return int(campos[1]) if len(campos) > 1 and campos[1].isdigit() else None
    return None


def _inicio(pasta: Path) -> str:
    stat_ = _texto(pasta / "stat")
    depois = stat_.rpartition(")")[2].split()
    return depois[19] if len(depois) > 19 else ""


_MARCAS_DO_LAR = ("/.var/app/", "/snap/", "/.steam/", "/.local/share/Steam/")


def _lar_pelo_binario(pasta: Path, argv: list[str]) -> str:
    caminho = argv[0] if argv and argv[0].startswith("/") else ""
    if not caminho:
        try:
            caminho = os.readlink(pasta / "exe")
        except OSError:
            return ""
    for marca in _MARCAS_DO_LAR:
        antes, achou, _ = caminho.partition(marca)
        if achou and antes.startswith("/"):
            return antes
    return ""


def _lar_do_processo(pasta: Path) -> str:
    for item in _texto(pasta / "environ").split("\0"):
        if item.startswith("HOME="):
            return item[5:]
    return _lar_pelo_binario(
        pasta, [a for a in _texto(pasta / "cmdline").split("\0") if a])


def processos_da_steam(proc: Path | None = None) -> list[ProcessoDaSteam]:
    proc = _pasta_dos_processos(proc)
    uid = os.getuid()
    achados: dict[int, ProcessoDaSteam] = {}
    referidos: set[int] = set()
    dono_do_webhelper: dict[int, int] = {}
    try:
        pastas = [x for x in proc.iterdir() if x.name.isdigit()]
    except OSError:
        return []
    for pasta in pastas:
        if _uid_real(pasta) != uid:
            continue
        comm = _texto(pasta / "comm").strip()
        argv = [a for a in _texto(pasta / "cmdline").split("\0") if a]
        if comm == "steamwebhelper":
            papel = "webhelper"
            donos = [int(a.split("=", 1)[1]) for a in argv
                     if a.startswith("-steampid=") and a.split("=", 1)[1].isdigit()]
            referidos.update(donos)
            if donos:
                dono_do_webhelper[int(pasta.name)] = donos[0]
        elif comm == "steam" and argv and Path(argv[0]).parent.name in _PASTAS_DO_CLIENTE:
            papel = "cliente"
        else:
            continue
        achados[int(pasta.name)] = ProcessoDaSteam(
            int(pasta.name), papel, _lar_do_processo(pasta), _inicio(pasta))
    for pid in referidos - set(achados):
        pasta = proc / str(pid)
        if _uid_real(pasta) == uid and _texto(pasta / "comm").strip() == "steam":
            achados[pid] = ProcessoDaSteam(pid, "cliente", _lar_do_processo(pasta),
                                           _inicio(pasta))
    for pid, cliente in dono_do_webhelper.items():
        dele = achados.get(cliente)
        if dele is not None and dele.lar and not achados[pid].lar:
            achados[pid] = replace(achados[pid], lar=dele.lar)
    return sorted(achados.values(), key=lambda x: (x.papel != "cliente", x.pid))


def do_meu_lar(lar_do_processo: str, lar: Path | None = None) -> bool:
    if not lar_do_processo:
        return False
    meu = Path.home() if lar is None else lar
    try:
        dele, meu = Path(lar_do_processo).resolve(), meu.resolve()
    except OSError:  # pragma: no cover
        return False
    return dele == meu or meu in dele.parents


def e_deste_lar(pid: int, proc: Path | None = None, lar: Path | None = None) -> bool:
    proc = _pasta_dos_processos(proc)
    pasta = proc / str(pid)
    if _uid_real(pasta) != os.getuid():
        return False
    dele = _lar_do_processo(pasta) or next(
        (x.lar for x in processos_da_steam(proc) if x.pid == pid), "")
    return do_meu_lar(dele, lar) if dele else True


def steam_deste_lar(proc: Path | None = None, lar: Path | None = None) -> list[ProcessoDaSteam]:
    return [x for x in processos_da_steam(proc) if do_meu_lar(x.lar, lar)]


def steam_de_pe(proc: Path | None = None, lar: Path | None = None) -> bool:
    return any(not x.lar or do_meu_lar(x.lar, lar) for x in processos_da_steam(proc))


def steam_running() -> bool:
    return steam_de_pe()


VALIDADE_DA_VARREDURA_S: float = 5.0

_ultima_varredura: tuple[float, int | None] | None = None

TETO_DO_NEGATIVO_DE_EXIBICAO_S: float = 60.0

_marcador_do_negativo: tuple[float, object] | None = None


def _agora() -> float:
    return time.monotonic()


def _o_dono_do_evento_armado() -> bool:
    try:
        from hefesto_dualsense4unix.core.o_dono_do_evento import armado
    except ImportError:
        return False
    return armado()


def _assinatura_do_marcador() -> object:
    try:
        from hefesto_dualsense4unix.daemon.launch_env import (
            assinatura_do_ultimo_lancamento,
        )
    except ImportError:
        return None
    try:
        return assinatura_do_ultimo_lancamento()
    except OSError:
        return None


def invalidar_varredura_de_proc() -> None:
    global _ultima_varredura
    _ultima_varredura = None


def _raiz_dos_processos() -> str:
    return os.environ.get("HEFESTO_RAIZ_PROC") or "/proc"


def _pasta_dos_processos(proc: Path | None) -> Path:
    return Path(_raiz_dos_processos()) if proc is None else proc


def cmdline_de_pid(pid: str | int, raiz: str = "/proc") -> str:
    try:
        with open(f"{raiz}/{pid}/cmdline", "rb") as fh:
            return fh.read().decode("utf-8", "replace").replace("\0", " ")
    except OSError:
        return ""


def _cmdline_na_raiz(pid: str | int) -> str:
    return cmdline_de_pid(pid, _raiz_dos_processos())


_cmdline_of = _cmdline_na_raiz


def _steam_launch_cmdline(
    *, agora: float | None = None, exibicao: bool = False
) -> str | None:
    global _ultima_varredura, _marcador_do_negativo
    try:
        from hefesto_dualsense4unix.daemon.launch_env import (
            read_last_run_marker,
            read_last_run_pid,
        )

        marker = read_last_run_marker()
        pid = read_last_run_pid()
    except (ImportError, OSError):
        marker = None
        pid = None

    if marker is not None and pid is not None:
        appid = marker[0]
        cmd = _cmdline_of(pid)
        if _STEAM_LAUNCH_RE.search(cmd) and re.search(rf"AppId={appid}\b", cmd):
            return cmd

    agora = _agora() if agora is None else float(agora)
    foto = _ultima_varredura

    if foto is not None and foto[1] is not None:
        cmd = _cmdline_of(foto[1])
        if _STEAM_LAUNCH_RE.search(cmd):
            if not e_avaliador_do_install_script(cmd):
                return cmd
            foto = None
        else:
            _ultima_varredura = foto = (foto[0], None)

    if foto is not None and (agora - foto[0]) < VALIDADE_DA_VARREDURA_S:
        return None
    armado = _o_dono_do_evento_armado()
    if (
        exibicao
        and armado
        and foto is not None
        and foto[1] is None
        and (agora - foto[0]) < TETO_DO_NEGATIVO_DE_EXIBICAO_S
    ):
        guardado = _marcador_do_negativo
        if (
            guardado is not None
            and guardado[0] == foto[0]
            and guardado[1] == _assinatura_do_marcador()
        ):
            return None

    marcador_antes = _assinatura_do_marcador() if armado else None
    try:
        entries = os.listdir(_raiz_dos_processos())
    except OSError:
        return None
    avaliador: tuple[int, str] | None = None
    for entry in entries:
        if not entry.isdigit():
            continue
        cmd = _cmdline_of(entry)
        if not _STEAM_LAUNCH_RE.search(cmd):
            continue
        if e_avaliador_do_install_script(cmd):
            if avaliador is None:
                avaliador = (int(entry), cmd)
            continue
        _ultima_varredura = (agora, int(entry))
        return cmd
    if avaliador is not None:
        _ultima_varredura = (agora, avaliador[0])
        return avaliador[1]
    _ultima_varredura = (agora, None)
    if armado:
        _marcador_do_negativo = (agora, marcador_antes)
    return None


def steam_game_running() -> bool:
    return _steam_launch_cmdline() is not None


def steam_game_running_appid() -> int | None:
    cmd = _steam_launch_cmdline(exibicao=True)
    if cmd is None or e_avaliador_do_install_script(cmd):
        return None
    achado = re.search(r"SteamLaunch AppId=(\d+)", cmd)
    return int(achado.group(1)) if achado else None


def stop_steam(
    *,
    proc: Path | None = None,
    lar: Path | None = None,
    dormir: Callable[[float], None] | None = None,
    sinalizar: Callable[[int, int], None] | None = None,
) -> bool:
    pasta = _pasta_dos_processos(proc)
    esperar = time.sleep if dormir is None else dormir
    tiro = os.kill if sinalizar is None else sinalizar

    def de_pe() -> bool:
        if proc is None and lar is None:
            return steam_running()
        return steam_de_pe(pasta, lar)

    if not de_pe():
        return True
    if shutil.which("steam") is not None:
        subprocess.Popen(
            ["steam", "-shutdown"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=ambiente_limpo(os.environ),
        )
        for _ in range(15):
            esperar(2)
            if not de_pe():
                break
    if de_pe():
        for sig in (signal.SIGTERM, signal.SIGKILL):
            for alvo in steam_deste_lar(pasta, lar):
                if _inicio(pasta / str(alvo.pid)) != alvo.inicio:
                    continue
                with contextlib.suppress(ProcessLookupError, PermissionError):
                    tiro(alvo.pid, sig)
            esperar(3)
            if not de_pe():
                break
    esperar(2)
    return not de_pe()


ESPERA_DA_STEAM_S: float = 15.0
PASSO_DA_STEAM_S: float = 0.5

_PORTAS_DE_REABRIR: tuple[tuple[str, ...], ...] = (
    ("steam",),
    ("xdg-open", "steam://open/main"),
)


def ha_porta_de_reabrir() -> bool:
    return any(shutil.which(cmd[0]) is not None for cmd in _PORTAS_DE_REABRIR)


def reopen_steam(
    *,
    de_pe: Callable[[], bool] | None = None,
    dormir: Callable[[float], None] | None = None,
    espera_s: float = ESPERA_DA_STEAM_S,
) -> bool:
    de_pe_agora = steam_running if de_pe is None else de_pe
    esperar = time.sleep if dormir is None else dormir
    for cmd in _PORTAS_DE_REABRIR:
        if shutil.which(cmd[0]) is None:
            continue
        try:
            fora_do_servico.abrir(
                list(cmd), env=ambiente_limpo(os.environ), popen=subprocess.Popen
            )
        except (OSError, subprocess.SubprocessError):
            continue
        for _ in range(max(1, int(espera_s / PASSO_DA_STEAM_S))):
            if de_pe_agora():
                return True
            esperar(PASSO_DA_STEAM_S)
        if de_pe_agora():
            return True
    return False


STEAM_JANELA_OK = "ok"
STEAM_JANELA_JOGO_ABERTO = "jogo_aberto"
STEAM_JANELA_NAO_FECHOU = "nao_fechou"


def with_steam_closed(
    tarefa: Callable[[], Any], *, reopen: bool = True
) -> tuple[str, Any]:
    invalidar_varredura_de_proc()
    if steam_game_running():
        return STEAM_JANELA_JOGO_ABERTO, None
    estava_rodando = steam_running()
    if estava_rodando and not stop_steam():
        return STEAM_JANELA_NAO_FECHOU, None
    try:
        return STEAM_JANELA_OK, tarefa()
    finally:
        if estava_rodando and reopen:
            reopen_steam()


STEAM_INPUT_ALLOWLIST_RELPATH = "hefesto-dualsense4unix/steam_input_apps.txt"

_ALLOWLIST_HEADER = """\
# hefesto-dualsense4unix — allowlist do Steam Input per-app
# (STEAM-INPUT-ALLOWLIST-01)
#
# AppIDs listados aqui NÃO têm o "UseSteamControllerConfig" revertido pelo
# guard (disable_steam_input.sh), e o Hefesto NÃO esconde o controle físico
# destes jogos. Use para jogos cuja via oficial de DualSense é o Steam Input.
# Uma linha por AppID; '#' comenta.
"""


def steam_input_allowlist_path(config_home: Path | None = None) -> Path:
    if config_home is not None:
        base = config_home
    else:
        env = os.environ.get("XDG_CONFIG_HOME")
        base = Path(env) if env else Path.home() / ".config"
    return base / STEAM_INPUT_ALLOWLIST_RELPATH


def parse_steam_input_allowlist(text: str) -> list[str]:
    out: list[str] = []
    for linha in text.splitlines():
        token = linha.split("#", 1)[0].strip()
        if token and token not in out:
            out.append(token)
    return out


_PAR_ACF = re.compile(r'^\s*"(?P<chave>[^"]+)"\s+"(?P<valor>.*)"\s*$')


def _desescapar_acf(valor: str) -> str:
    return valor.replace('\\\\', '\\').replace('\\"', '"')


def _real(caminho: Path) -> Path:
    try:
        return caminho.resolve()
    except OSError:  # pragma: no cover
        return caminho


def raizes_de_jogos(home: Path | None = None) -> list[Path]:
    base = home or Path.home()
    achadas: list[Path] = []
    vistas: set[Path] = set()
    for relativo in RAIZES_STEAM_RELATIVAS:
        caminho = base / relativo
        if not caminho.is_dir():
            continue
        real = _real(caminho)
        if real in vistas:
            continue
        vistas.add(real)
        achadas.append(caminho)
    return achadas


def pastas_steamapps(home: Path | None = None) -> list[Path]:
    return leitura_das_pastas_steamapps(home)[0]


def leitura_das_pastas_steamapps(home: Path | None = None) -> tuple[list[Path], bool]:
    try:
        from .proton_pin import default_steam_root
    except ImportError:  # pragma: no cover
        from proton_pin import default_steam_root  # type: ignore[no-redef]

    raizes = raizes_de_jogos(home)
    if not raizes:
        raizes = [default_steam_root(home)]
    pastas: list[Path] = []
    vistas: set[Path] = set()
    alcancadas = True
    for raiz in raizes:
        base_apps = raiz / "steamapps"
        if _real(base_apps) not in vistas:
            pastas.append(base_apps)
            vistas.add(_real(base_apps))
        try:
            texto = (base_apps / "libraryfolders.vdf").read_text(
                encoding="utf-8", errors="replace"
            )
        except FileNotFoundError:
            texto = ""
        except OSError:
            alcancadas = False
            texto = ""
        for linha in texto.splitlines():
            par = _PAR_ACF.match(linha)
            if par is None or par.group("chave").lower() != "path":
                continue
            candidata = Path(_desescapar_acf(par.group("valor"))) / "steamapps"
            if not candidata.is_dir():
                alcancadas = False
            elif _real(candidata) not in vistas:
                pastas.append(candidata)
                vistas.add(_real(candidata))
    return pastas, alcancadas


def nome_do_appid(appid: str, home: Path | None = None) -> str | None:
    for steamapps in pastas_steamapps(home):
        manifesto = steamapps / f"appmanifest_{appid}.acf"
        try:
            texto = manifesto.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for linha in texto.splitlines():
            par = _PAR_ACF.match(linha)
            if par is not None and par.group("chave").lower() == "name":
                nome = _desescapar_acf(par.group("valor")).strip()
                if nome:
                    return nome
    if appid.isdigit() and int(appid) >= 0x80000000:
        for atalho in atalhos_de_fora(home):
            if atalho.appid == appid and atalho.nome.strip():
                return atalho.nome.strip()
    return None


def rotulo_do_jogo(appid: object, home: Path | None = None) -> str:
    bruto = str(appid).strip()
    nome = nome_do_appid(bruto, home) if bruto else None
    return f"{nome} (appid {bruto})" if nome else f"appid {bruto}"


def juntar_rotulos(rotulos: Sequence[str]) -> str:
    lista = list(rotulos)
    if not lista:
        return ""
    if len(lista) == 1:
        return lista[0]
    return f"{', '.join(lista[:-1])} e {lista[-1]}"


def lista_de_jogos(appids: Sequence[object], home: Path | None = None) -> str:
    return juntar_rotulos([rotulo_do_jogo(a, home) for a in appids])


def add_appid_to_steam_input_allowlist(
    appid: int | str,
    *,
    path: Path | None = None,
    nota: str = "",
    cabecalho: str | None = None,
) -> str:
    alvo = str(appid).strip()
    if not alvo.isdigit():
        return "appid_invalido"
    destino = path if path is not None else steam_input_allowlist_path()
    try:
        try:
            atual = destino.read_text(encoding="utf-8")
        except FileNotFoundError:
            atual = ""
        if alvo in parse_steam_input_allowlist(atual):
            return "ja_estava"
        corpo = (
            (atual if atual.endswith("\n") else atual + "\n")
            if atual
            else (cabecalho if cabecalho is not None else _ALLOWLIST_HEADER)
        )
        if nota:
            corpo += f"# {nota}\n"
        corpo += f"{alvo}\n"
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_name(destino.name + ".hefesto-tmp")
        tmp.write_text(corpo, encoding="utf-8")
        tmp.replace(destino)
        return "adicionado"
    except OSError:
        return "erro"


def remove_appid_from_steam_input_allowlist(
    appid: int | str,
    *,
    path: Path | None = None,
) -> str:
    alvo = str(appid).strip()
    if not alvo.isdigit():
        return "appid_invalido"
    destino = path if path is not None else steam_input_allowlist_path()
    try:
        try:
            atual = destino.read_text(encoding="utf-8")
        except FileNotFoundError:
            return "nao_estava"
        if alvo not in parse_steam_input_allowlist(atual):
            return "nao_estava"
        mantidas = [
            linha
            for linha in atual.splitlines(keepends=True)
            if linha.split("#", 1)[0].strip() != alvo
        ]
        destino.parent.mkdir(parents=True, exist_ok=True)
        tmp = destino.with_name(destino.name + ".hefesto-tmp")
        tmp.write_text("".join(mantidas), encoding="utf-8")
        tmp.replace(destino)
        return "removido"
    except OSError:
        return "erro"


SEM_WRAPPER_RELPATH = "hefesto-dualsense4unix/jogos_sem_wrapper.txt"

_SEM_WRAPPER_HEADER = """\
# hefesto-dualsense4unix — jogos que NÃO devem receber o wrapper de launch
# (SENTINELA-WRAPPER-01)
#
# AppIDs listados aqui ficam de fora do "Aplicar aos jogos da Steam", do passo
# sem flag do install e do reparo automático — e o aviso de "este jogo perdeu
# as opções de inicialização" não aparece para eles. O jogo que já tinha o
# atalho o perde quando a Steam fechar; as outras opções da linha ficam.
#
# Um jogo sem o wrapper NÃO recebe as envs do Hefesto: no Bluetooth ele tende
# a não enxergar controle nenhum, com o perfil e a luz seguindo acesos.
# Uma linha por AppID; '#' comenta.
"""


def sem_wrapper_path(config_home: Path | None = None) -> Path:
    if config_home is not None:
        base = config_home
    else:
        env = os.environ.get("XDG_CONFIG_HOME")
        base = Path(env) if env else Path.home() / ".config"
    return base / SEM_WRAPPER_RELPATH


def ler_jogos_sem_wrapper(path: Path | None = None) -> list[str]:
    destino = path if path is not None else sem_wrapper_path()
    try:
        return parse_steam_input_allowlist(destino.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def marcar_jogo_sem_wrapper(
    appid: int | str, *, path: Path | None = None, nota: str = ""
) -> str:
    return add_appid_to_steam_input_allowlist(
        appid,
        path=path if path is not None else sem_wrapper_path(),
        nota=nota,
        cabecalho=_SEM_WRAPPER_HEADER,
    )


def desmarcar_jogo_sem_wrapper(appid: int | str, *, path: Path | None = None) -> str:
    return remove_appid_from_steam_input_allowlist(
        appid, path=path if path is not None else sem_wrapper_path()
    )


def process_vdf(vdf: Path, mode: str, *, dry_run: bool = False) -> tuple[int, str]:
    original = vdf.read_text(encoding="utf-8")
    new_text, changed = transform_vdf_text(original, mode)
    if changed == 0:
        return 0, ""
    diff = "".join(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            new_text.splitlines(keepends=True),
            fromfile=str(vdf),
            tofile=f"{vdf} ({mode})",
            n=0,
        )
    )
    if dry_run:
        return changed, diff
    escrever_de_terceiro(vdf, new_text, familia="hefesto-launch", conferir=False)
    _, resto = transform_vdf_text(vdf.read_text(encoding="utf-8"), mode)
    if resto:
        raise OSError(
            f"{MOTIVO_NAO_FIRMOU}: a releitura de {vdf} ainda pede {resto} LaunchOptions "
            "do que acabei de gravar"
        )
    return changed, diff


def _report_status(vdfs: list[Path]) -> int:
    poisoned = 0
    for vdf in vdfs:
        try:
            text = vdf.read_text(encoding="utf-8")
        except (OSError, ValueError) as exc:
            print(f"[launch-options] ERRO lendo {vdf}: {exc}")
            continue
        n_poison = text.count(IGNORE_SIGNATURE)
        n_wrapper = sum(map(tem_o_atalho, read_launch_options_by_appid(text).values()))
        print(f"[launch-options] {vdf}")
        print(f"    veneno estático (IGNORE 0x054c/0x0ce6): {n_poison}")
        print(f"    chamadas do wrapper hefesto-launch:     {n_wrapper}")
        _warn_extended(vdf, text)
        poisoned += n_poison
    if poisoned:
        print(
            "[launch-options] ação sugerida: --migrate (com a Steam fechada) — "
            "troca o veneno pela chamada do wrapper"
        )
    else:
        print("[launch-options] nenhum veneno estático persistido")
    return 0


def _warn_extended(vdf: Path, text: str) -> None:
    n = count_extended_ignore(text)
    if n:
        print(
            f"[launch-options] ATENÇÃO: {n} LaunchOptions com IGNORE_DEVICES "
            f"numa forma que não sei desmontar em {vdf} — não tocadas de "
            "propósito (remover só o trecho do Hefesto quebraria o launch); "
            "migre manualmente para o wrapper mantendo a sua parte da lista."
        )


_APPLY_RECUSAS = {
    "jogo_da_steam_aberto": (
        "há um JOGO da Steam em execução — fechar a Steam agora MATARIA o jogo "
        "(progresso não salvo perdido). Feche o jogo e rode de novo."
    ),
    "steam_aberta": (
        "a Steam está aberta — feche-a e rode de novo (ou use --stop-steam). "
        "Não vou editar o vdf agora porque a Steam regrava o arquivo ao sair e "
        "a edição seria perdida (ou pior, corrompida)."
    ),
}


def _report_apply(
    resultado: dict[str, list[dict[str, str]]], *, dry_run: bool
) -> int:
    for erro in resultado["errors"]:
        motivo = _APPLY_RECUSAS.get(erro["reason"])
        if motivo is not None:
            print(f"[launch-options] ERRO: {motivo}")
            return 3

    aplicados_por_vdf: dict[str, list[str]] = {}
    for item in resultado["applied"]:
        aplicados_por_vdf.setdefault(item["vdf"], []).append(item["appid"])
    pulados_por_vdf: dict[str, list[tuple[str, str]]] = {}
    for item in resultado["skipped"]:
        pulados_por_vdf.setdefault(item["vdf"], []).append(
            (item["appid"], item["reason"])
        )

    for vdf in dict.fromkeys([*aplicados_por_vdf, *pulados_por_vdf]):
        aplicados = aplicados_por_vdf.get(vdf, [])
        pulados = pulados_por_vdf.get(vdf, [])
        print(f"[launch-options] {vdf}")
        verbo = "receberiam" if dry_run else "receberam"
        detalhe = f" ({', '.join(aplicados)})" if aplicados else ""
        print(f"    jogos que {verbo} o wrapper: {len(aplicados)}{detalhe}")
        if pulados:
            dito = ", ".join(
                f"{appid or 'vdf inteiro'}: {motivo}" for appid, motivo in pulados
            )
            print(f"    pulados: {len(pulados)} ({dito})")

    total = len(resultado["applied"])
    if not total:
        print(
            "[launch-options] nada a fazer: nenhum jogo sem a chamada do wrapper"
        )
    elif dry_run:
        print(
            f"[launch-options] --dry-run: {total} jogos receberiam o wrapper "
            "(nada foi escrito)"
        )
    else:
        print(
            f"[launch-options] wrapper aplicado a {total} jogos "
            "(backup .bak.hefesto-launch-<ts> ao lado de cada vdf)"
        )

    rc = 0
    for erro in resultado["errors"]:
        if erro["reason"] == MOTIVO_NAO_FIRMOU:
            print(
                f"[launch-options] ERRO em {erro['vdf']}: o jogo {erro['appid']} não "
                "ficou como gravei (a releitura do arquivo não bate); rode de novo "
                "com a Steam fechada"
            )
        else:
            print(f"[launch-options] ERRO em {erro['vdf']}: {erro['reason']}")
        rc = 1
    return rc


RC_STEAM_FECHADA_AGORA = 0
RC_STEAM_JA_FECHADA = 4
RC_STEAM_NAO_FECHOU = 3


def _fechar_a_steam_uma_vez() -> int:
    invalidar_varredura_de_proc()
    if steam_game_running():
        print(
            "[launch-options] há um JOGO da Steam aberto — não fecho a Steam "
            "(o jogo morreria junto); os passos que editam os arquivos da Steam "
            "vão adiar, cada um com o comando para depois."
        )
        return RC_STEAM_NAO_FECHOU
    if not steam_running():
        print("[launch-options] a Steam já está fechada — nada a reabrir no fim")
        return RC_STEAM_JA_FECHADA
    if not stop_steam():
        print(
            "[launch-options] a Steam não fechou — os passos que editam os "
            "arquivos da Steam vão adiar (editar com a Steam viva seria edição perdida)."
        )
        return RC_STEAM_NAO_FECHOU
    print("[launch-options] Steam fechada — reabre no fim do install")
    return RC_STEAM_FECHADA_AGORA


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="steam_launch_options",
        description=(
            "Aplica/migra/remove as Launch Options do Hefesto nos "
            "localconfig.vdf (DEDUP-05/UX-04, JOGO-COMPLETO-01/E4). Sem "
            "argumentos, --status."
        ),
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--status", action="store_true", help="só relata (não modifica nada)"
    )
    group.add_argument(
        "--migrate",
        action="store_true",
        help="troca o veneno estático pela chamada do wrapper (exige Steam fechada)",
    )
    group.add_argument(
        "--apply",
        action="store_true",
        help=(
            "põe a chamada do wrapper em TODOS os jogos da Steam nativa, "
            "inclusive nos que nunca tiveram Launch Options (idempotente; "
            "exige Steam fechada)"
        ),
    )
    group.add_argument(
        "--strip",
        action="store_true",
        help="remove o nosso trecho — wrapper E veneno legado (uninstall; exige Steam fechada)",
    )
    group.add_argument(
        "--recolher-fora-da-arvore-viva",
        dest="recolher",
        action="store_true",
        help=(
            "APAGA as linhas LaunchOptions que estão fora de "
            "Software/Valve/Steam/apps — a Steam nunca as leu, e foi um "
            "escritor nosso sem âncora que as pôs lá (exige Steam fechada)"
        ),
    )
    group.add_argument(
        "--fechar-steam",
        action="store_true",
        help=(
            "fecha a Steam UMA vez para os passos do install que editam os "
            "arquivos da Steam (rc 0 = fechei, reabra no fim; 4 = já estava "
            "fechada; 3 = jogo aberto ou a Steam não fechou, nada foi fechado)"
        ),
    )
    group.add_argument(
        "--reabrir-steam",
        action="store_true",
        help="reabre a Steam desanexada (o par do --fechar-steam)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="imprime o diff sem tocar nos arquivos",
    )
    parser.add_argument(
        "--stop-steam",
        action="store_true",
        help="fecha a Steam antes de editar e reabre depois (fluxo do install/uninstall)",
    )
    parser.add_argument(
        "--vdf",
        action="append",
        type=Path,
        default=None,
        metavar="ARQUIVO",
        help="localconfig.vdf explícito (repetível; default: descoberta automática)",
    )
    args = parser.parse_args(argv)

    if args.fechar_steam:
        return _fechar_a_steam_uma_vez()
    if args.reabrir_steam:
        return 0 if reopen_steam() else 1

    vdfs = args.vdf if args.vdf else discover_vdfs()
    if not vdfs:
        print("[launch-options] nenhum localconfig.vdf encontrado — nada a fazer")
        return 0

    if args.migrate:
        mode = "migrate"
    elif args.strip:
        mode = "strip"
    elif args.recolher:
        mode = "recolher"
    elif args.apply:
        mode = "apply"
    else:
        return _report_status(vdfs)

    was_running = False
    if not args.dry_run:
        invalidar_varredura_de_proc()
        if steam_game_running():
            print(
                "[launch-options] ERRO: há um JOGO da Steam em execução — "
                "fechar a Steam agora MATARIA o jogo (progresso não salvo "
                "perdido). Feche o jogo e rode de novo."
            )
            return 3
        if args.stop_steam:
            was_running = steam_running()
            if was_running and not stop_steam():
                print(
                    "[launch-options] ERRO: a Steam não fechou — não vou editar "
                    "o vdf com a Steam viva (que regravaria o arquivo por cima)."
                )
                return 3
        elif steam_running():
            print(
                "[launch-options] a Steam está aberta — feche-a e rode de novo. "
                "Não vou editar o vdf agora porque a Steam regrava o arquivo ao "
                "sair e a edição seria perdida (ou pior, corrompida)."
            )
            return 3

    if mode == "apply":
        recusados = ler_jogos_sem_wrapper()
        if recusados:
            print(
                "[launch-options] fora do wrapper por escolha do usuário "
                f"(jogos_sem_wrapper.txt): {', '.join(recusados)}"
            )
        try:
            from .vigia_do_jogo_novo import jogos_novos_a_receber
        except ImportError:  # pragma: no cover
            from vigia_do_jogo_novo import jogos_novos_a_receber  # type: ignore[no-redef]
        try:
            return _report_apply(
                apply_wrapper_to_all_games(
                    vdfs=vdfs,
                    dry_run=args.dry_run,
                    excluir=recusados,
                    instalados=jogos_novos_a_receber(),
                ),
                dry_run=args.dry_run,
            )
        finally:
            if args.stop_steam and was_running and not args.dry_run:
                reopen_steam()

    rc = 0
    total = 0
    if not args.dry_run and mode == "migrate":
        for falha in preparar_as_caixas(vdfs)[1]:
            print(f"[launch-options] caixa não preparada: {falha}", file=sys.stderr)
    for vdf in vdfs:
        effective_mode = mode
        if mode == "migrate" and a_caixa_recusa(vdf):
            effective_mode = "strip"
            print(
                f"[launch-options] Steam do Snap: {vdf} — "
                f"{steam_em_caixa.FRASE_DO_SNAP} Aqui só REMOVO o veneno "
                "legado (não escrevo o wrapper)."
            )
        try:
            changed, diff = process_vdf(vdf, effective_mode, dry_run=args.dry_run)
        except (OSError, ValueError) as exc:
            print(f"[launch-options] ERRO em {vdf}: {exc}")
            rc = 1
            continue
        with contextlib.suppress(OSError):
            _warn_extended(vdf, vdf.read_text(encoding="utf-8"))
        if effective_mode == "strip":
            try:
                atalhos_tirados = process_atalhos(vdf, dry_run=args.dry_run)
            except OSError as exc:
                print(f"[launch-options] ERRO nos jogos de fora de {vdf}: {exc}")
                rc = 1
                atalhos_tirados = 0
            if atalhos_tirados:
                total += atalhos_tirados
                print(f"[launch-options] limpo: {atalhos_tirados} jogo(s) de fora em {vdf}")
        if changed == 0:
            print(f"[launch-options] ok (nada a fazer): {vdf}")
            continue
        total += changed
        verb = "migraria" if args.dry_run else "migrado"
        if effective_mode == "strip":
            verb = "limparia" if args.dry_run else "limpo"
        elif effective_mode == "recolher":
            verb = "apagaria" if args.dry_run else "apagado"
        print(f"[launch-options] {verb}: {changed} LaunchOptions em {vdf}")
        if args.dry_run and diff:
            print(diff, end="")
    if not args.dry_run and mode == "strip":
        tirados, falhas = recolher_as_caixas(vdfs)
        for tirado in tirados:
            print(f"[launch-options] caixa limpa: {tirado}")
        for falha in falhas:
            print(f"[launch-options] caixa não limpa: {falha}", file=sys.stderr)
    if not args.dry_run and total:
        print(
            f"[launch-options] {total} LaunchOptions atualizadas "
            "(backup .bak.hefesto-launch-<ts> ao lado de cada vdf)"
        )
    if args.stop_steam and was_running and not args.dry_run:
        reopen_steam()
    return rc


def appids_de_jogo_vivos(proc: Path | None = None) -> set[int]:
    vivos: set[int] = set()
    for pasta in _pasta_dos_processos(proc).iterdir():
        if not pasta.name.isdigit():
            continue
        cmd = _texto(pasta / "cmdline").replace("\0", " ")
        achado = _STEAM_LAUNCH_APPID_RE.search(cmd)
        if achado is not None and not e_avaliador_do_install_script(cmd):
            vivos.add(int(achado.group(0).rsplit("=", 1)[1]))
    vivos.discard(0)
    return vivos


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
